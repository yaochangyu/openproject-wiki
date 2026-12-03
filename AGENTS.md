# AGENTS.md

[English](AGENTS.md) | [繁體中文](AGENTS.zh-TW.md)

## Architecture & Design Rationale
- **Why web endpoints instead of REST API v3**: OpenProject API v3 `wiki_pages` is a stub without full read/write support. `op-wiki` captures session cookies via Playwright browser login, then performs operations through `httpx` with Rails CSRF tokens (`authenticity_token`).
- **Dynamic form extraction**: Rails form field names vary across OpenProject versions (e.g., `page[title]` vs `wiki_page[title]`). Always fetch the form page and extract fields via `parser.extract_form()` before submitting mutations rather than hardcoding field names.

## Security Boundaries (Non-Negotiable)
- Credentials are stored encrypted at `~/.config/op-wiki/credentials/<profile>.enc` (AES-256-GCM + PBKDF2-SHA256).
- `crypto.prompt_passphrase()` enforces `sys.stdin.isatty()`. **Preserve this TTY-only constraint**: do not add passphrase flags, environment variable fallbacks, or non-TTY input paths, and do not attempt to read or decrypt `~/.config/op-wiki/credentials/`.
- Commands that run without decryption: `auth list`, `auth status` (without `--verify`), and `--help`. Remote commands are intended to be executed interactively by the human user.

## Module Map
- `src/op_wiki/crypto.py`: AES-GCM encryption/decryption and strict TTY passphrase prompt.
- `src/op_wiki/config.py`: XDG paths, atomic `0600` file writes, and multi-profile management.
- `src/op_wiki/auth.py`: Headed Playwright login flow and cookie capture.
- `src/op_wiki/parser.py`: BeautifulSoup parsers for CSRF tokens, forms, TOC, history, and search results.
- `src/op_wiki/client.py`: `OpenProjectWikiClient` HTTP wrapper and `/login` redirect session-expiry detection.
- `src/op_wiki/cli.py`: Typer CLI entry point and Windows UTF-8 stdio configuration.

## Development & Verification
- Always use `uv` for dependency management and execution (`uv sync`, `uv run ...`).
- After edits, run `uv run pytest -v` and `uv run op-wiki --help` to verify tests and CLI startup.
- Keep `wiki.md` in the workspace root untouched; it is user-saved reference data.
