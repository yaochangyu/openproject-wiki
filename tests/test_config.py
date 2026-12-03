"""Tests for multi-profile config and encrypted cookie storage."""

from __future__ import annotations

import os
import stat
from pathlib import Path

import pytest
from keyring.errors import KeyringError, PasswordDeleteError

from op_wiki.config import (
    STORAGE_KEYRING,
    STORAGE_PASSPHRASE,
    ConfigError,
    delete_profile,
    get_keyring_passphrase,
    has_credentials,
    load_cookies,
    resolve_profile,
    save_cookies,
    save_cookies_keyring,
    set_active_profile,
    upsert_profile,
)


def test_multi_profile_and_encrypted_cookies(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))

    upsert_profile("work", "https://yao-org.openproject.com/", "your-scrum-project")
    upsert_profile("personal", "https://personal.openproject.com", "demo", set_active=False)

    name, cfg = resolve_profile()
    assert name == "work"
    assert cfg.base_url == "https://yao-org.openproject.com"
    assert cfg.default_project == "your-scrum-project"

    set_active_profile("personal")
    name, cfg = resolve_profile()
    assert name == "personal"

    cookies = [{"name": "_open_project_session", "value": "abc123"}]
    cred_path = save_cookies("work", cookies, "pw-123")
    assert has_credentials("work")
    assert not has_credentials("personal")

    # Verify 0600 file permissions on POSIX systems (Windows uses ACLs rather than POSIX mode bits)
    if os.name != "nt":
        mode = stat.S_IMODE(cred_path.stat().st_mode)
        assert mode == 0o600
    assert load_cookies("work", "pw-123") == cookies

    delete_profile("work")
    assert not has_credentials("work")


def test_invalid_profile_name_rejected(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    with pytest.raises(ConfigError):
        upsert_profile("../escape", "https://example.com")


def test_keyring_cookie_roundtrip_and_delete(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    store: dict[tuple[str, str], str] = {}

    def fake_set(service: str, username: str, password: str) -> None:
        store[(service, username)] = password

    def fake_get(service: str, username: str) -> str | None:
        return store.get((service, username))

    def fake_delete(service: str, username: str) -> None:
        if (service, username) not in store:
            raise PasswordDeleteError("missing")
        del store[(service, username)]

    monkeypatch.setattr("op_wiki.config.keyring.set_password", fake_set)
    monkeypatch.setattr("op_wiki.config.keyring.get_password", fake_get)
    monkeypatch.setattr("op_wiki.config.keyring.delete_password", fake_delete)

    cookies = [{"name": "_open_project_session", "value": "keyring-secret"}]
    upsert_profile(
        "work",
        "https://yao-org.openproject.com",
        "demo",
        credential_storage=STORAGE_KEYRING,
    )
    save_cookies_keyring("work", cookies)

    _, cfg = resolve_profile("work")
    assert cfg.credential_storage == STORAGE_KEYRING

    secret = get_keyring_passphrase("work")
    assert secret is not None
    assert load_cookies("work", secret) == cookies

    delete_profile("work")
    assert get_keyring_passphrase("work") is None
    assert not has_credentials("work")


def test_keyring_unavailable_raises_config_error(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))

    def fail_set(service: str, username: str, password: str) -> None:
        raise KeyringError("No recommended backend was available.")

    monkeypatch.setattr("op_wiki.config.keyring.set_password", fail_set)
    with pytest.raises(ConfigError, match="--passphrase"):
        save_cookies_keyring("work", [{"name": "s", "value": "v"}])


def test_legacy_profile_defaults_to_passphrase(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    upsert_profile("legacy", "https://example.com")
    _, cfg = resolve_profile("legacy")
    assert cfg.credential_storage == STORAGE_PASSPHRASE
