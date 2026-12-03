"""Tests for AES-GCM credential encryption and TTY enforcement."""

from __future__ import annotations

import pytest

from op_wiki.crypto import (
    InvalidPassphraseError,
    NonInteractiveTerminalError,
    decrypt_json,
    encrypt_json,
    prompt_passphrase,
)


def test_encrypt_decrypt_roundtrip() -> None:
    payload = {"cookies": [{"name": "_open_project_session", "value": "secret-token"}]}
    encrypted = encrypt_json(payload, "correct-horse-battery")
    assert b"secret-token" not in encrypted
    decrypted = decrypt_json(encrypted, "correct-horse-battery")
    assert decrypted == payload


def test_decrypt_with_wrong_passphrase_fails() -> None:
    encrypted = encrypt_json({"cookies": []}, "right-password")
    with pytest.raises(InvalidPassphraseError):
        decrypt_json(encrypted, "wrong-password")


def test_prompt_passphrase_rejects_non_tty(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("sys.stdin.isatty", lambda: False)
    with pytest.raises(NonInteractiveTerminalError):
        prompt_passphrase()
