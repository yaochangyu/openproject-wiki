"""Typer CLI entry point for op-wiki."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

import typer
from rich.console import Console
from rich.table import Table

from op_wiki.auth import AuthError, login_with_browser
from op_wiki.client import ClientError, OpenProjectWikiClient
from op_wiki.config import (
    STORAGE_KEYRING,
    STORAGE_PASSPHRASE,
    ConfigError,
    ProfileConfig,
    delete_profile,
    get_keyring_passphrase,
    has_credentials,
    load_config,
    load_cookies,
    resolve_profile,
    save_cookies,
    save_cookies_keyring,
    set_active_profile,
    upsert_profile,
)
from op_wiki.crypto import CryptoError, prompt_passphrase

def _configure_stdio_utf8() -> None:
    """Ensure UTF-8 output on Windows consoles using legacy code pages (e.g. cp950/cp1252)."""
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if callable(reconfigure):
            try:
                reconfigure(encoding="utf-8", errors="replace")
            except Exception:
                pass


_configure_stdio_utf8()

HELP_CONTEXT_SETTINGS = {"help_option_names": ["-h", "--help"]}

app = typer.Typer(
    name="op-wiki",
    help="OpenProject Wiki CLI（支援加密憑證、多 Profile 與完整 Wiki 讀寫管理）",
    no_args_is_help=True,
    context_settings=HELP_CONTEXT_SETTINGS,
)
auth_app = typer.Typer(
    help="管理登入狀態與多 Profile 設定",
    no_args_is_help=True,
    context_settings=HELP_CONTEXT_SETTINGS,
)
app.add_typer(auth_app, name="auth")

console = Console()
err_console = Console(stderr=True)


def _fail(message: str, code: int = 1) -> None:
    err_console.print(f"[red]錯誤：[/red]{message}")
    raise typer.Exit(code=code)


def _emit_json(data: Any) -> None:
    typer.echo(json.dumps(data, indent=2, ensure_ascii=False))


def _load_profile_cookies(profile_name: str, cfg: ProfileConfig) -> list[dict[str, Any]]:
    if cfg.credential_storage == STORAGE_KEYRING:
        secret = get_keyring_passphrase(profile_name)
        if not secret:
            raise ConfigError(
                f"無法從系統鑰匙圈讀取 Profile '{profile_name}' 的金鑰，請重新執行 `op-wiki auth login --profile {profile_name}`。"
            )
        return load_cookies(profile_name, secret)
    passphrase = prompt_passphrase(f"請輸入 Profile [{profile_name}] 的憑證密碼: ")
    return load_cookies(profile_name, passphrase)


def _open_client_for_profile(profile: str | None) -> tuple[OpenProjectWikiClient, str | None]:
    try:
        profile_name, cfg = resolve_profile(profile)
        cookies = _load_profile_cookies(profile_name, cfg)
        return OpenProjectWikiClient(cfg.base_url, cookies), cfg.default_project
    except (ConfigError, CryptoError) as exc:
        _fail(str(exc))
    raise AssertionError("unreachable")


def _open_client(profile: str | None, project: str | None) -> tuple[OpenProjectWikiClient, str]:
    client, default_project = _open_client_for_profile(profile)
    target_project = project or default_project
    if not target_project:
        _fail("未指定專案代碼，請加上 `-p <project>` 或在 `auth login` 時設定 `--project`。")
    return client, target_project


def _read_content_input(file: Path | None, content: str | None, use_stdin: bool) -> str:
    chosen = sum([file is not None, content is not None, use_stdin])
    if chosen != 1:
        _fail("請擇一指定內容來源：`--file`、`--content` 或 `--stdin`。")
    if file is not None:
        if not file.exists():
            _fail(f"找不到檔案：{file}")
        return file.read_text(encoding="utf-8")
    if use_stdin:
        if sys.stdin.isatty():
            _fail("`--stdin` 需要從管線讀取輸入；若需互動輸入密碼請改用 `--file`。")
        return sys.stdin.read()
    assert content is not None
    return content


@auth_app.command("login")
def auth_login(
    url: str = typer.Option(..., "--url", help="OpenProject 站台網址，例如 https://yao-org.openproject.com"),
    profile: str = typer.Option("default", "--profile", help="Profile 名稱"),
    project: str | None = typer.Option(None, "-p", "--project", help="預設專案代碼 (slug)"),
    timeout: int = typer.Option(300, "--timeout", help="等待瀏覽器登入逾時秒數"),
    use_passphrase: bool = typer.Option(
        False, "--passphrase", help="改用互動式密碼加密（不使用系統鑰匙圈）"
    ),
) -> None:
    """開啟瀏覽器完成登入，並將 Session Cookie 加密儲存（預設使用系統鑰匙圈）。"""
    try:
        console.print(f"正在開啟瀏覽器前往 {url}，請完成登入...")
        cookies = login_with_browser(url, timeout_seconds=timeout)
        if use_passphrase:
            console.print("[green]瀏覽器登入成功！[/green]請設定一組密碼以加密儲存憑證：")
            passphrase = prompt_passphrase("請設定憑證密碼: ", confirm=True)
            cred_path = save_cookies(profile, cookies, passphrase)
            upsert_profile(
                profile=profile,
                base_url=url,
                default_project=project,
                set_active=True,
                credential_storage=STORAGE_PASSPHRASE,
            )
            console.print(f"[green]已儲存加密憑證至 {cred_path}[/green]（啟用 Profile: {profile}）")
        else:
            cred_path = save_cookies_keyring(profile, cookies)
            upsert_profile(
                profile=profile,
                base_url=url,
                default_project=project,
                set_active=True,
                credential_storage=STORAGE_KEYRING,
            )
            console.print(
                f"[green]瀏覽器登入成功！[/green]已儲存加密憑證至 {cred_path}（金鑰已存入系統鑰匙圈，啟用 Profile: {profile}）"
            )
    except (AuthError, ConfigError, CryptoError) as exc:
        _fail(str(exc))


@auth_app.command("list")
def auth_list(
    json_output: bool = typer.Option(False, "--json", help="輸出 JSON 格式"),
) -> None:
    """列出所有已設定的 Profile（不解密憑證）。"""
    cfg = load_config()
    active = cfg.get("active_profile")
    profiles = cfg.get("profiles", {})
    if json_output:
        _emit_json({"active_profile": active, "profiles": profiles})
        return
    if not profiles:
        console.print("尚未設定任何 Profile，請先執行 `op-wiki auth login`。")
        return
    table = Table(title="OpenProject Profiles")
    table.add_column("啟用", justify="center")
    table.add_column("Profile")
    table.add_column("Base URL")
    table.add_column("預設專案")
    table.add_column("憑證狀態")
    for name, info in profiles.items():
        mark = "✔" if name == active else ""
        if not has_credentials(name):
            cred = "未登入"
        elif info.get("credential_storage") == STORAGE_KEYRING:
            cred = "已儲存（系統鑰匙圈）"
        else:
            cred = "已加密（密碼保護）"
        table.add_row(mark, name, info.get("base_url", ""), info.get("default_project") or "-", cred)
    console.print(table)


@auth_app.command("use")
def auth_use(profile: str = typer.Argument(..., help="要切換的 Profile 名稱")) -> None:
    """切換預設啟用的 Profile。"""
    try:
        set_active_profile(profile)
        console.print(f"[green]已切換至 Profile: {profile}[/green]")
    except ConfigError as exc:
        _fail(str(exc))


@auth_app.command("status")
def auth_status(
    profile: str | None = typer.Option(None, "--profile", help="指定 Profile 名稱"),
    verify: bool = typer.Option(False, "--verify", help="連線驗證 Session 是否有效"),
    json_output: bool = typer.Option(False, "--json", help="輸出 JSON 格式"),
) -> None:
    """查看目前 Profile 狀態（加 --verify 可驗證遠端登入是否仍有效）。"""
    try:
        name, cfg = resolve_profile(profile)
        result: dict[str, Any] = {
            "profile": name,
            "base_url": cfg.base_url,
            "default_project": cfg.default_project,
            "credential_storage": cfg.credential_storage,
            "has_credentials": has_credentials(name),
        }
        if verify:
            cookies = _load_profile_cookies(name, cfg)
            with OpenProjectWikiClient(cfg.base_url, cookies) as client:
                result["user"] = client.check_auth()
        if json_output:
            _emit_json(result)
            return
        console.print(f"Profile: [bold]{name}[/bold]")
        console.print(f"Base URL: {cfg.base_url}")
        console.print(f"預設專案: {cfg.default_project or '-'}")
        storage_label = "系統鑰匙圈" if cfg.credential_storage == STORAGE_KEYRING else "互動式密碼"
        console.print(
            f"憑證檔案: {'存在（已加密，' + storage_label + '）' if result['has_credentials'] else '不存在'}"
        )
        if "user" in result:
            u = result["user"]
            console.print(f"[green]遠端驗證有效[/green]：{u.get('name')} ({u.get('login')})")
    except (ConfigError, CryptoError, ClientError) as exc:
        _fail(str(exc))


@auth_app.command("logout")
def auth_logout(
    profile: str | None = typer.Option(None, "--profile", help="要登出並移除的 Profile 名稱"),
) -> None:
    """移除指定 Profile 與其加密憑證。"""
    try:
        name, _ = resolve_profile(profile)
        delete_profile(name)
        console.print(f"[green]已移除 Profile '{name}' 與其憑證。[/green]")
    except ConfigError as exc:
        _fail(str(exc))


@app.command("list")
def list_wiki(
    profile: str | None = typer.Option(None, "--profile", help="Profile 名稱"),
    project: str | None = typer.Option(None, "-p", "--project", help="專案代碼"),
    all_projects: bool = typer.Option(False, "-a", "--all", help="列出全站所有專案的 Wiki"),
    json_output: bool = typer.Option(False, "--json", help="輸出 JSON 格式"),
) -> None:
    """列出專案 Wiki 目錄樹（未指定專案或加上 --all 時列出全站所有專案）。"""
    client, default_project = _open_client_for_profile(profile)
    target_project = None if all_projects else (project or default_project)
    try:
        with client:
            pages = client.list_all_pages() if not target_project else client.list_pages(target_project)
    except ClientError as exc:
        _fail(str(exc))
    if json_output:
        _emit_json(pages)
        return
    if not pages:
        console.print("找不到任何 Wiki 頁面。")
        return
    if not target_project:
        current_project: str | None = None
        for page in pages:
            proj_slug = str(page.get("project", ""))
            if proj_slug != current_project:
                current_project = proj_slug
                proj_name = page.get("project_name") or proj_slug
                console.print(f"[bold cyan]{proj_name}[/bold cyan] ([dim]{proj_slug}[/dim])")
            indent = "  " * (int(page.get("depth", 0)) + 1)
            console.print(f"{indent}- [bold]{page['title']}[/bold] ([dim]{page['slug']}[/dim])")
        return
    for page in pages:
        indent = "  " * int(page.get("depth", 0))
        console.print(f"{indent}- [bold]{page['title']}[/bold] ([dim]{page['slug']}[/dim])")


@app.command("get")
def get_wiki(
    slug: str = typer.Argument(..., help="Wiki 頁面 slug（例如 wiki）"),
    version: int | None = typer.Option(None, "--version", help="指定版本號"),
    profile: str | None = typer.Option(None, "--profile", help="Profile 名稱"),
    project: str | None = typer.Option(None, "-p", "--project", help="專案代碼"),
    json_output: bool = typer.Option(False, "--json", help="輸出 JSON 格式"),
) -> None:
    """讀取 Wiki 頁面內容（Markdown）。"""
    client, target_project = _open_client(profile, project)
    try:
        with client:
            page = client.get_page(target_project, slug, version=version)
    except ClientError as exc:
        _fail(str(exc))
    if json_output:
        _emit_json(page)
        return
    typer.echo(page["content"])


@app.command("history")
def history_wiki(
    slug: str = typer.Argument(..., help="Wiki 頁面 slug"),
    profile: str | None = typer.Option(None, "--profile", help="Profile 名稱"),
    project: str | None = typer.Option(None, "-p", "--project", help="專案代碼"),
    json_output: bool = typer.Option(False, "--json", help="輸出 JSON 格式"),
) -> None:
    """檢視 Wiki 頁面修改歷史。"""
    client, target_project = _open_client(profile, project)
    try:
        with client:
            versions = client.get_history(target_project, slug)
    except ClientError as exc:
        _fail(str(exc))
    if json_output:
        _emit_json(versions)
        return
    if not versions:
        console.print("查無歷史紀錄。")
        return
    table = Table(title=f"Wiki 歷史：{slug}")
    table.add_column("版本", justify="right")
    table.add_column("更新時間")
    table.add_column("作者")
    table.add_column("備註")
    for v in versions:
        table.add_row(
            str(v.get("version") or "-"),
            str(v.get("updated_at") or ""),
            str(v.get("author") or ""),
            str(v.get("comment") or ""),
        )
    console.print(table)


@app.command("search")
def search_wiki(
    query: str = typer.Argument(..., help="搜尋關鍵字"),
    profile: str | None = typer.Option(None, "--profile", help="Profile 名稱"),
    project: str | None = typer.Option(None, "-p", "--project", help="專案代碼"),
    json_output: bool = typer.Option(False, "--json", help="輸出 JSON 格式"),
) -> None:
    """搜尋專案內的 Wiki 頁面。"""
    client, target_project = _open_client(profile, project)
    try:
        with client:
            results = client.search_pages(target_project, query)
    except ClientError as exc:
        _fail(str(exc))
    if json_output:
        _emit_json(results)
        return
    if not results:
        console.print(f"找不到符合「{query}」的 Wiki 頁面。")
        return
    for item in results:
        console.print(f"- [bold]{item['title']}[/bold] ([dim]{item['slug']}[/dim])")
        if item.get("snippet"):
            console.print(f"  {item['snippet']}")


@app.command("create")
def create_wiki(
    title: str = typer.Argument(..., help="新頁面標題"),
    parent: str | None = typer.Option(None, "--parent", help="上層頁面 slug"),
    file: Path | None = typer.Option(None, "-f", "--file", help="從 Markdown 檔案讀取內容"),
    content: str | None = typer.Option(None, "-c", "--content", help="直接傳入內容字串"),
    use_stdin: bool = typer.Option(False, "--stdin", help="從標準輸入讀取內容"),
    comment: str | None = typer.Option(None, "-m", "--comment", help="變更備註"),
    profile: str | None = typer.Option(None, "--profile", help="Profile 名稱"),
    project: str | None = typer.Option(None, "-p", "--project", help="專案代碼"),
    json_output: bool = typer.Option(False, "--json", help="輸出 JSON 格式"),
) -> None:
    """新增 Wiki 頁面。"""
    body = _read_content_input(file, content, use_stdin)
    client, target_project = _open_client(profile, project)
    try:
        with client:
            result = client.create_page(target_project, title, body, parent=parent, comment=comment)
    except ClientError as exc:
        _fail(str(exc))
    if json_output:
        _emit_json(result)
        return
    console.print(f"[green]已建立頁面：[/green]{result['title']} ({result['url']})")


@app.command("update")
def update_wiki(
    slug: str = typer.Argument(..., help="Wiki 頁面 slug"),
    file: Path | None = typer.Option(None, "-f", "--file", help="從 Markdown 檔案讀取新內容"),
    content: str | None = typer.Option(None, "-c", "--content", help="直接傳入新內容"),
    use_stdin: bool = typer.Option(False, "--stdin", help="從標準輸入讀取新內容"),
    title: str | None = typer.Option(None, "--title", help="同時更新頁面標題"),
    comment: str | None = typer.Option(None, "-m", "--comment", help="變更備註"),
    profile: str | None = typer.Option(None, "--profile", help="Profile 名稱"),
    project: str | None = typer.Option(None, "-p", "--project", help="專案代碼"),
    json_output: bool = typer.Option(False, "--json", help="輸出 JSON 格式"),
) -> None:
    """更新現有 Wiki 頁面內容。"""
    body = _read_content_input(file, content, use_stdin)
    client, target_project = _open_client(profile, project)
    try:
        with client:
            result = client.update_page(target_project, slug, body, title=title, comment=comment)
    except ClientError as exc:
        _fail(str(exc))
    if json_output:
        _emit_json(result)
        return
    console.print(f"[green]已更新頁面：[/green]{result['url']}")


@app.command("delete")
def delete_wiki(
    slug: str = typer.Argument(..., help="Wiki 頁面 slug"),
    yes: bool = typer.Option(False, "-y", "--yes", help="略過確認直接刪除"),
    profile: str | None = typer.Option(None, "--profile", help="Profile 名稱"),
    project: str | None = typer.Option(None, "-p", "--project", help="專案代碼"),
) -> None:
    """刪除 Wiki 頁面。"""
    if not yes:
        typer.confirm(f"確定要刪除 Wiki 頁面 '{slug}' 嗎？", abort=True)
    client, target_project = _open_client(profile, project)
    try:
        with client:
            client.delete_page(target_project, slug)
    except ClientError as exc:
        _fail(str(exc))
    console.print(f"[green]已刪除頁面 '{slug}'。[/green]")


@app.command("rename")
def rename_wiki(
    slug: str = typer.Argument(..., help="原 Wiki 頁面 slug"),
    new_title: str = typer.Argument(..., help="新頁面標題"),
    profile: str | None = typer.Option(None, "--profile", help="Profile 名稱"),
    project: str | None = typer.Option(None, "-p", "--project", help="專案代碼"),
    json_output: bool = typer.Option(False, "--json", help="輸出 JSON 格式"),
) -> None:
    """重新命名 Wiki 頁面。"""
    client, target_project = _open_client(profile, project)
    try:
        with client:
            result = client.rename_page(target_project, slug, new_title)
    except ClientError as exc:
        _fail(str(exc))
    if json_output:
        _emit_json(result)
        return
    console.print(f"[green]已重新命名：[/green]{result['new_title']} ({result['url']})")


@app.command("move")
def move_wiki(
    slug: str = typer.Argument(..., help="Wiki 頁面 slug"),
    parent: str | None = typer.Option(None, "--parent", help="目標上層頁面標題或 ID（留空代表移至根層）"),
    profile: str | None = typer.Option(None, "--profile", help="Profile 名稱"),
    project: str | None = typer.Option(None, "-p", "--project", help="專案代碼"),
    json_output: bool = typer.Option(False, "--json", help="輸出 JSON 格式"),
) -> None:
    """更改 Wiki 頁面的上層頁面。"""
    client, target_project = _open_client(profile, project)
    try:
        with client:
            result = client.move_page(target_project, slug, parent)
    except ClientError as exc:
        _fail(str(exc))
    if json_output:
        _emit_json(result)
        return
    console.print(f"[green]已移動頁面 '{slug}'[/green] -> {result['url']}")


@app.command("protect")
def protect_wiki(
    slug: str = typer.Argument(..., help="Wiki 頁面 slug"),
    profile: str | None = typer.Option(None, "--profile", help="Profile 名稱"),
    project: str | None = typer.Option(None, "-p", "--project", help="專案代碼"),
) -> None:
    """鎖定 Wiki 頁面。"""
    client, target_project = _open_client(profile, project)
    try:
        with client:
            client.set_protected(target_project, slug, protected=True)
    except ClientError as exc:
        _fail(str(exc))
    console.print(f"[green]已鎖定頁面 '{slug}'。[/green]")


@app.command("unprotect")
def unprotect_wiki(
    slug: str = typer.Argument(..., help="Wiki 頁面 slug"),
    profile: str | None = typer.Option(None, "--profile", help="Profile 名稱"),
    project: str | None = typer.Option(None, "-p", "--project", help="專案代碼"),
) -> None:
    """解除鎖定 Wiki 頁面。"""
    client, target_project = _open_client(profile, project)
    try:
        with client:
            client.set_protected(target_project, slug, protected=False)
    except ClientError as exc:
        _fail(str(exc))
    console.print(f"[green]已解除鎖定頁面 '{slug}'。[/green]")
