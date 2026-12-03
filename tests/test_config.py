"""Tests for multi-profile config and encrypted cookie storage."""

from __future__ import annotations

import os
import stat
from pathlib import Path

import pytest

from op_wiki.config import (
    ConfigError,
    delete_profile,
    has_credentials,
    load_cookies,
    resolve_profile,
    save_cookies,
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
