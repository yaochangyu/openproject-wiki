"""HTTP client for reading and writing OpenProject Wiki pages."""

from __future__ import annotations

from typing import Any
from urllib.parse import quote, urljoin, urlparse

import httpx

from op_wiki.parser import (
    FormSpec,
    extract_csrf_token,
    extract_form,
    parse_history,
    parse_search_results,
    parse_toc,
    parse_wiki_text_fallback,
)


class ClientError(Exception):
    """Base error for OpenProject HTTP operations."""


class SessionExpiredError(ClientError):
    """Raised when session cookies are invalid or expired (redirected to /login)."""


class NotFoundError(ClientError):
    """Raised when a wiki page or project is not found (404)."""


class OpenProjectWikiClient:
    """Authenticated HTTP client using decrypted browser cookies and CSRF tokens."""

    def __init__(self, base_url: str, cookies: list[dict[str, Any]]) -> None:
        self.base_url = base_url.rstrip("/")
        jar = httpx.Cookies()
        for c in cookies:
            name = c.get("name")
            value = c.get("value")
            if not name or value is None:
                continue
            jar.set(
                name=str(name),
                value=str(value),
                domain=c.get("domain"),
                path=c.get("path") or "/",
            )
        self._client = httpx.Client(
            base_url=self.base_url,
            cookies=jar,
            follow_redirects=True,
            timeout=30.0,
            headers={
                "User-Agent": "op-wiki-cli/0.1.0",
                "Accept-Language": "zh-TW,zh;q=0.9,en;q=0.8",
            },
        )

    def close(self) -> None:
        self._client.close()

    def __enter__(self) -> OpenProjectWikiClient:
        return self

    def __exit__(self, *args: object) -> None:
        self.close()

    def _request(self, method: str, path: str, **kwargs: Any) -> httpx.Response:
        resp = self._client.request(method, path, **kwargs)
        final_path = urlparse(str(resp.url)).path
        if final_path.startswith("/login"):
            raise SessionExpiredError("登入階段已過期或無效，請重新執行 `op-wiki auth login`。")
        if resp.status_code == 404:
            raise NotFoundError(f"找不到資源：{path}")
        if resp.status_code >= 400:
            raise ClientError(f"請求失敗 ({resp.status_code})：{path}")
        return resp

    def check_auth(self) -> dict[str, Any]:
        """Verify session against /api/v3/users/me."""
        resp = self._request("GET", "/api/v3/users/me")
        data = resp.json()
        return {
            "id": data.get("id"),
            "name": data.get("name"),
            "login": data.get("login"),
            "email": data.get("email"),
        }

    def list_projects(self) -> list[dict[str, str]]:
        """List accessible projects via OpenProject API v3."""
        projects: list[dict[str, str]] = []
        offset = 1
        page_size = 100
        while True:
            resp = self._request(
                "GET",
                "/api/v3/projects",
                params={"offset": offset, "pageSize": page_size},
            )
            payload = resp.json()
            elements = payload.get("_embedded", {}).get("elements", [])
            for item in elements:
                identifier = item.get("identifier")
                if identifier:
                    projects.append(
                        {
                            "identifier": str(identifier),
                            "name": str(item.get("name") or identifier),
                        }
                    )
            total = int(payload.get("total", len(projects)))
            if not elements or len(projects) >= total or len(elements) < page_size:
                break
            offset += 1
        return projects

    def list_pages(self, project: str) -> list[dict[str, Any]]:
        """List wiki pages in a project via the TOC page."""
        resp = self._request("GET", f"/projects/{quote(project)}/wiki/wiki/toc")
        return parse_toc(resp.text)

    def list_all_pages(self) -> list[dict[str, Any]]:
        """List wiki pages across all accessible projects."""
        all_pages: list[dict[str, Any]] = []
        for proj in self.list_projects():
            identifier = proj["identifier"]
            try:
                pages = self.list_pages(identifier)
            except NotFoundError:
                continue
            for page in pages:
                all_pages.append(
                    {
                        "project": identifier,
                        "project_name": proj["name"],
                        **page,
                    }
                )
        return all_pages

    def get_page(self, project: str, slug: str, version: int | None = None) -> dict[str, Any]:
        """Fetch raw Markdown content for a wiki page."""
        encoded_slug = quote(slug)
        params = {"version": version} if version is not None else None
        md_path = f"/projects/{quote(project)}/wiki/{encoded_slug}.markdown"
        try:
            resp = self._request("GET", md_path, params=params)
            content = resp.text.replace("{{opSetting:base_url}}", self.base_url)
            return {
                "slug": slug,
                "version": version,
                "format": "markdown",
                "content": content,
                "url": f"{self.base_url}/projects/{quote(project)}/wiki/{encoded_slug}",
            }
        except ClientError as exc:
            if isinstance(exc, (SessionExpiredError, NotFoundError)):
                raise
            html_resp = self._request(
                "GET",
                f"/projects/{quote(project)}/wiki/{encoded_slug}",
                params=params,
            )
            return {
                "slug": slug,
                "version": version,
                "format": "text",
                "content": parse_wiki_text_fallback(html_resp.text),
                "url": str(html_resp.url),
            }

    def get_history(self, project: str, slug: str) -> list[dict[str, Any]]:
        """Fetch revision history for a wiki page."""
        resp = self._request("GET", f"/projects/{quote(project)}/wiki/{quote(slug)}/history")
        return parse_history(resp.text)

    def search_pages(self, project: str, query: str) -> list[dict[str, Any]]:
        """Search wiki pages inside a project."""
        resp = self._request(
            "GET",
            f"/projects/{quote(project)}/search",
            params={"q": query, "wiki_pages": "1", "scope": "current_project"},
        )
        return parse_search_results(resp.text)

    def _submit_form(
        self,
        form: FormSpec,
        updates: dict[str, str],
        fallback_action: str,
        referer: str,
    ) -> httpx.Response:
        payload = dict(form.fields)
        payload.update(updates)
        action = form.action or fallback_action
        target_url = urljoin(self.base_url + "/", action.lstrip("/"))
        return self._request(
            "POST",
            target_url,
            data=payload,
            headers={"Referer": referer, "Origin": self.base_url},
        )

    @staticmethod
    def _find_field(fields: dict[str, str], candidates: list[str], default: str) -> str:
        for candidate in candidates:
            if candidate in fields:
                return candidate
        for key in fields:
            for candidate in candidates:
                suffix = candidate.split("[")[-1].rstrip("]")
                if key.endswith(f"[{suffix}]"):
                    return key
        return default

    def create_page(
        self,
        project: str,
        title: str,
        content: str,
        parent: str | None = None,
        comment: str | None = None,
    ) -> dict[str, Any]:
        """Create a new wiki page (optionally under a parent page)."""
        base_slug = quote(parent) if parent else "wiki"
        new_path = f"/projects/{quote(project)}/wiki/{base_slug}/new"
        resp = self._request("GET", new_path)
        form = extract_form(resp.text, action_hint="/wiki")
        if form is None:
            raise ClientError("無法解析新增 Wiki 頁面表單。")

        title_key = self._find_field(form.fields, ["page[title]", "wiki_page[title]"], "page[title]")
        text_key = self._find_field(
            form.fields,
            ["content[text]", "page[content_attributes][text]", "wiki_page[content_attributes][text]"],
            "content[text]",
        )
        updates: dict[str, str] = {title_key: title, text_key: content}
        if comment is not None:
            comment_key = self._find_field(
                form.fields,
                ["content[comments]", "page[content_attributes][comments]"],
                "content[comments]",
            )
            updates[comment_key] = comment

        post_resp = self._submit_form(form, updates, f"/projects/{quote(project)}/wiki", str(resp.url))
        final_slug = urlparse(str(post_resp.url)).path.rstrip("/").split("/")[-1]
        return {"title": title, "slug": final_slug, "url": str(post_resp.url)}

    def update_page(
        self,
        project: str,
        slug: str,
        content: str,
        title: str | None = None,
        comment: str | None = None,
    ) -> dict[str, Any]:
        """Update an existing wiki page."""
        edit_path = f"/projects/{quote(project)}/wiki/{quote(slug)}/edit"
        resp = self._request("GET", edit_path)
        form = extract_form(resp.text, action_hint="/wiki/")
        if form is None:
            raise ClientError("無法解析編輯 Wiki 頁面表單。")

        text_key = self._find_field(
            form.fields,
            ["content[text]", "page[content_attributes][text]", "wiki_page[content_attributes][text]"],
            "content[text]",
        )
        updates: dict[str, str] = {text_key: content}
        if title is not None:
            title_key = self._find_field(form.fields, ["page[title]", "wiki_page[title]"], "page[title]")
            updates[title_key] = title
        if comment is not None:
            comment_key = self._find_field(
                form.fields,
                ["content[comments]", "page[content_attributes][comments]"],
                "content[comments]",
            )
            updates[comment_key] = comment

        post_resp = self._submit_form(
            form,
            updates,
            f"/projects/{quote(project)}/wiki/{quote(slug)}",
            str(resp.url),
        )
        return {"slug": slug, "url": str(post_resp.url)}

    def delete_page(self, project: str, slug: str) -> None:
        """Delete a wiki page via Rails DELETE request with CSRF token."""
        page_path = f"/projects/{quote(project)}/wiki/{quote(slug)}"
        resp = self._request("GET", page_path)
        token = extract_csrf_token(resp.text)
        if not token:
            raise ClientError("無法取得 CSRF Token，刪除失敗。")
        self._request(
            "POST",
            page_path,
            data={"_method": "delete", "authenticity_token": token},
            headers={"Referer": str(resp.url), "Origin": self.base_url},
        )

    def rename_page(self, project: str, slug: str, new_title: str) -> dict[str, Any]:
        """Rename a wiki page."""
        rename_path = f"/projects/{quote(project)}/wiki/{quote(slug)}/rename"
        resp = self._request("GET", rename_path)
        form = extract_form(resp.text, action_hint="/rename")
        if form is None:
            raise ClientError("無法解析重新命名表單。")
        title_key = self._find_field(
            form.fields,
            ["wiki_page[title]", "page[title]"],
            "wiki_page[title]",
        )
        post_resp = self._submit_form(form, {title_key: new_title}, rename_path, str(resp.url))
        final_slug = urlparse(str(post_resp.url)).path.rstrip("/").split("/")[-1]
        return {"old_slug": slug, "new_title": new_title, "slug": final_slug, "url": str(post_resp.url)}

    def move_page(self, project: str, slug: str, parent_slug: str | None) -> dict[str, Any]:
        """Change parent page of a wiki page (empty parent moves to root)."""
        parent_path = f"/projects/{quote(project)}/wiki/{quote(slug)}/parent_page"
        resp = self._request("GET", parent_path)
        form = extract_form(resp.text, action_hint="/parent_page")
        if form is None:
            raise ClientError("無法解析更改上層頁面表單。")
        parent_key = self._find_field(
            form.fields,
            ["wiki_page[parent_id]", "page[parent_id]"],
            "wiki_page[parent_id]",
        )
        parent_val = ""
        if parent_slug:
            # Resolve parent_id from select options matching slug or text
            from bs4 import BeautifulSoup

            soup = BeautifulSoup(resp.text, "html.parser")
            select = soup.find("select", attrs={"name": parent_key})
            if select:
                for opt in select.find_all("option"):
                    opt_text = opt.get_text(strip=True)
                    opt_val = str(opt.get("value") or "")
                    if opt_text.lower() == parent_slug.lower() or opt_val == parent_slug:
                        parent_val = opt_val
                        break
            if not parent_val:
                raise ClientError(f"在選單中找不到上層頁面 '{parent_slug}'。")

        post_resp = self._submit_form(form, {parent_key: parent_val}, parent_path, str(resp.url))
        return {"slug": slug, "parent": parent_slug, "url": str(post_resp.url)}

    def set_protected(self, project: str, slug: str, protected: bool) -> None:
        """Protect or unprotect a wiki page."""
        page_path = f"/projects/{quote(project)}/wiki/{quote(slug)}"
        resp = self._request("GET", page_path)
        token = extract_csrf_token(resp.text)
        if not token:
            raise ClientError("無法取得 CSRF Token，設定鎖定狀態失敗。")
        protect_path = f"{page_path}/protect"
        self._request(
            "POST",
            protect_path,
            params={"protected": "1" if protected else "0"},
            data={"authenticity_token": token},
            headers={"Referer": str(resp.url), "Origin": self.base_url},
        )
