"""Configuration and encrypted credential storage for op-wiki profiles."""

from __future__ import annotations

import json
import os
import re
import secrets
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

import keyring
from keyring.errors import KeyringError, PasswordDeleteError

from op_wiki.crypto import decrypt_json, encrypt_json

PROFILE_NAME_RE = re.compile(r"^[a-zA-Z0-9][a-zA-Z0-9._-]{0,63}$")
KEYRING_SERVICE = "op-wiki"
STORAGE_KEYRING = "keyring"
STORAGE_PASSPHRASE = "passphrase"


class ConfigError(Exception):
    """Raised on configuration or profile errors."""


@dataclass
class ProfileConfig:
    """Non-secret metadata for an OpenProject profile."""

    base_url: str
    default_project: str | None = None
    credential_storage: str = STORAGE_PASSPHRASE


def get_config_dir() -> Path:
    """Return XDG-compliant config directory (~/.config/op-wiki) with 0700 permissions."""
    xdg_home = os.environ.get("XDG_CONFIG_HOME")
    base = Path(xdg_home).expanduser() if xdg_home else Path.home() / ".config"
    config_dir = base / "op-wiki"
    config_dir.mkdir(parents=True, exist_ok=True)
    os.chmod(config_dir, 0o700)
    return config_dir


def get_credentials_dir() -> Path:
    """Return encrypted credentials directory with 0700 permissions."""
    cred_dir = get_config_dir() / "credentials"
    cred_dir.mkdir(parents=True, exist_ok=True)
    os.chmod(cred_dir, 0o700)
    return cred_dir


def validate_profile_name(name: str) -> str:
    """Validate profile name to prevent path traversal."""
    if not PROFILE_NAME_RE.match(name):
        raise ConfigError("Profile 名稱僅允許英數字、'.'、'_'、'-'，且長度 1~64 字元。")
    return name


def _config_path() -> Path:
    return get_config_dir() / "config.json"


def _credential_path(profile: str) -> Path:
    validate_profile_name(profile)
    return get_credentials_dir() / f"{profile}.enc"


def _write_secure_bytes(path: Path, content: bytes) -> None:
    """Write file atomically with 0600 permissions."""
    tmp_path = path.with_suffix(path.suffix + ".tmp")
    fd = os.open(tmp_path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(content)
    except Exception:
        tmp_path.unlink(missing_ok=True)
        raise
    os.chmod(tmp_path, 0o600)
    tmp_path.replace(path)


def load_config() -> dict[str, Any]:
    """Load config.json or return empty structure."""
    path = _config_path()
    if not path.exists():
        return {"active_profile": None, "profiles": {}}
    return json.loads(path.read_text(encoding="utf-8"))


def save_config(data: dict[str, Any]) -> None:
    """Persist config.json with 0600 permissions."""
    raw = json.dumps(data, indent=2, ensure_ascii=False).encode("utf-8")
    _write_secure_bytes(_config_path(), raw)


def upsert_profile(
    profile: str,
    base_url: str,
    default_project: str | None = None,
    set_active: bool = True,
    credential_storage: str | None = None,
) -> None:
    """Create or update profile metadata."""
    validate_profile_name(profile)
    cfg = load_config()
    normalized_url = base_url.rstrip("/")
    existing = cfg["profiles"].get(profile, {})
    project = default_project if default_project is not None else existing.get("default_project")
    storage = (
        credential_storage
        if credential_storage is not None
        else existing.get("credential_storage", STORAGE_PASSPHRASE)
    )
    cfg["profiles"][profile] = asdict(
        ProfileConfig(base_url=normalized_url, default_project=project, credential_storage=storage)
    )
    if set_active or not cfg.get("active_profile"):
        cfg["active_profile"] = profile
    save_config(cfg)


def set_active_profile(profile: str) -> None:
    """Switch active profile."""
    validate_profile_name(profile)
    cfg = load_config()
    if profile not in cfg["profiles"]:
        raise ConfigError(f"找不到 Profile '{profile}'。")
    cfg["active_profile"] = profile
    save_config(cfg)


def resolve_profile(profile: str | None = None) -> tuple[str, ProfileConfig]:
    """Resolve target profile name and metadata."""
    cfg = load_config()
    target = profile or cfg.get("active_profile")
    if not target:
        raise ConfigError("尚未設定任何 Profile，請先執行 `op-wiki auth login`。")
    validate_profile_name(target)
    raw = cfg["profiles"].get(target)
    if not raw:
        raise ConfigError(f"找不到 Profile '{target}'，請先執行 `op-wiki auth login --profile {target}`。")
    return target, ProfileConfig(**raw)


def has_credentials(profile: str) -> bool:
    """Check whether encrypted credential file exists for profile."""
    return _credential_path(profile).exists()


def save_cookies(profile: str, cookies: list[dict[str, Any]], passphrase: str) -> Path:
    """Encrypt and save browser cookies for a profile."""
    path = _credential_path(profile)
    encrypted = encrypt_json({"cookies": cookies}, passphrase)
    _write_secure_bytes(path, encrypted)
    return path


def load_cookies(profile: str, passphrase: str) -> list[dict[str, Any]]:
    """Decrypt and load cookies for a profile."""
    path = _credential_path(profile)
    if not path.exists():
        raise ConfigError(f"Profile '{profile}' 尚未登入或憑證已刪除，請先執行 `op-wiki auth login`。")
    data = decrypt_json(path.read_bytes(), passphrase)
    cookies = data.get("cookies")
    if not isinstance(cookies, list):
        raise ConfigError("憑證內容格式不正確。")
    return cookies


def _keyring_username(profile: str) -> str:
    validate_profile_name(profile)
    return f"profile:{profile}"


def save_cookies_keyring(profile: str, cookies: list[dict[str, Any]]) -> Path:
    """Generate a random key, store it in the OS keyring, and encrypt cookies on disk."""
    secret = secrets.token_urlsafe(32)
    try:
        keyring.set_password(KEYRING_SERVICE, _keyring_username(profile), secret)
    except KeyringError as exc:
        raise ConfigError(
            f"無法寫入作業系統鑰匙圈 ({exc})。若在無桌面環境使用，請改加 `--passphrase`。"
        ) from exc
    return save_cookies(profile, cookies, secret)


def get_keyring_passphrase(profile: str) -> str | None:
    """Fetch the profile encryption secret from the OS keyring, if available."""
    try:
        return keyring.get_password(KEYRING_SERVICE, _keyring_username(profile))
    except KeyringError:
        return None


def delete_keyring_passphrase(profile: str) -> None:
    """Remove the profile encryption secret from the OS keyring if present."""
    try:
        keyring.delete_password(KEYRING_SERVICE, _keyring_username(profile))
    except (PasswordDeleteError, KeyringError):
        pass


def delete_profile(profile: str) -> None:
    """Remove encrypted credentials, keyring secret, and profile metadata."""
    validate_profile_name(profile)
    cred_path = _credential_path(profile)
    cred_path.unlink(missing_ok=True)
    delete_keyring_passphrase(profile)
    cfg = load_config()
    cfg["profiles"].pop(profile, None)
    if cfg.get("active_profile") == profile:
        remaining = list(cfg["profiles"].keys())
        cfg["active_profile"] = remaining[0] if remaining else None
    save_config(cfg)
