"""AES-GCM credential encryption with strict interactive TTY passphrase enforcement."""

from __future__ import annotations

import base64
import getpass
import json
import os
import sys
from typing import Any

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC

PBKDF2_ITERATIONS = 600_000
SALT_BYTES = 16
NONCE_BYTES = 12
KEY_BYTES = 32


class CryptoError(Exception):
    """Base error for credential encryption/decryption."""


class NonInteractiveTerminalError(CryptoError):
    """Raised when passphrase input is attempted outside an interactive TTY."""


class InvalidPassphraseError(CryptoError):
    """Raised when decryption fails due to wrong passphrase or corrupted data."""


def ensure_interactive_tty() -> None:
    """Verify stdin is an interactive TTY so automated/non-TTY callers cannot pass secrets."""
    if not sys.stdin.isatty():
        raise NonInteractiveTerminalError(
            "憑證解鎖僅限於互動式終端機 (TTY) 輸入密碼，不支援管線或非互動環境。"
        )


def prompt_passphrase(prompt: str = "請輸入憑證密碼: ", confirm: bool = False) -> str:
    """Prompt user for a passphrase strictly over an interactive TTY."""
    ensure_interactive_tty()
    passphrase = getpass.getpass(prompt)
    if not passphrase:
        raise CryptoError("密碼不可為空。")
    if confirm:
        confirm_pw = getpass.getpass("請再次確認密碼: ")
        if passphrase != confirm_pw:
            raise CryptoError("兩次輸入的密碼不一致。")
    return passphrase


def _derive_key(passphrase: str, salt: bytes, iterations: int = PBKDF2_ITERATIONS) -> bytes:
    kdf = PBKDF2HMAC(
        algorithm=hashes.SHA256(),
        length=KEY_BYTES,
        salt=salt,
        iterations=iterations,
    )
    return kdf.derive(passphrase.encode("utf-8"))


def encrypt_json(data: Any, passphrase: str) -> bytes:
    """Encrypt JSON-serializable data with AES-256-GCM using a PBKDF2-derived key."""
    if not passphrase:
        raise CryptoError("密碼不可為空。")
    salt = os.urandom(SALT_BYTES)
    nonce = os.urandom(NONCE_BYTES)
    key = _derive_key(passphrase, salt, PBKDF2_ITERATIONS)
    plaintext = json.dumps(data, ensure_ascii=False).encode("utf-8")
    ciphertext = AESGCM(key).encrypt(nonce, plaintext, None)
    envelope = {
        "v": 1,
        "kdf": "pbkdf2-sha256",
        "iter": PBKDF2_ITERATIONS,
        "salt": base64.b64encode(salt).decode("ascii"),
        "nonce": base64.b64encode(nonce).decode("ascii"),
        "ct": base64.b64encode(ciphertext).decode("ascii"),
    }
    return json.dumps(envelope, indent=2).encode("utf-8")


def decrypt_json(blob: bytes, passphrase: str) -> Any:
    """Decrypt an AES-256-GCM envelope back into Python data."""
    if not passphrase:
        raise CryptoError("密碼不可為空。")
    try:
        envelope = json.loads(blob.decode("utf-8"))
        if envelope.get("v") != 1 or envelope.get("kdf") != "pbkdf2-sha256":
            raise InvalidPassphraseError("不支援的憑證加密格式。")
        salt = base64.b64decode(envelope["salt"])
        nonce = base64.b64decode(envelope["nonce"])
        ciphertext = base64.b64decode(envelope["ct"])
        iterations = int(envelope["iter"])
    except (KeyError, ValueError, TypeError, json.JSONDecodeError) as exc:
        raise InvalidPassphraseError("憑證檔案格式毀損。") from exc

    key = _derive_key(passphrase, salt, iterations)
    try:
        plaintext = AESGCM(key).decrypt(nonce, ciphertext, None)
    except InvalidTag as exc:
        raise InvalidPassphraseError("密碼錯誤或憑證已毀損。") from exc
    return json.loads(plaintext.decode("utf-8"))
