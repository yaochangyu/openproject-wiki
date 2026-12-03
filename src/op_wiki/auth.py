"""Browser-based interactive authentication using Playwright."""

from __future__ import annotations

import os
import time
from typing import Any
from urllib.parse import urlparse

from playwright.sync_api import sync_playwright


class AuthError(Exception):
    """Raised when browser authentication fails or times out."""


def _find_chromium_executable() -> str | None:
    """Locate an existing Chromium binary if CHROMIUM_PATH or Playwright cache exists."""
    env_path = os.environ.get("CHROMIUM_PATH")
    if env_path and os.path.exists(env_path):
        return env_path
    return None


def login_with_browser(base_url: str, timeout_seconds: int = 300) -> list[dict[str, Any]]:
    """Open a headed Chromium window for interactive login and capture session cookies."""
    normalized = base_url.rstrip("/")
    target_host = urlparse(normalized).netloc
    login_url = f"{normalized}/login"

    executable_path = _find_chromium_executable()
    launch_kwargs: dict[str, Any] = {
        "headless": False,
        "args": ["--disable-blink-features=AutomationControlled"],
    }
    if executable_path:
        launch_kwargs["executable_path"] = executable_path

    with sync_playwright() as p:
        browser = p.chromium.launch(**launch_kwargs)
        context = browser.new_context()
        page = context.new_page()
        page.goto(login_url, timeout=30_000)

        deadline = time.monotonic() + timeout_seconds
        try:
            while time.monotonic() < deadline:
                if page.is_closed():
                    raise AuthError("瀏覽器視窗已關閉，登入中斷。")

                current = urlparse(page.url)
                cookies = context.cookies()
                has_session = any(
                    c.get("name") == "_open_project_session" and c.get("value")
                    for c in cookies
                )
                on_target_host = current.netloc == target_host
                left_login_page = not current.path.startswith("/login")

                if on_target_host and left_login_page and has_session:
                    # Wait briefly for any post-login redirects/cookies to settle.
                    page.wait_for_timeout(1000)
                    return context.cookies()

                time.sleep(0.5)
        finally:
            browser.close()

    raise AuthError(f"登入逾時（超過 {timeout_seconds} 秒）。")
