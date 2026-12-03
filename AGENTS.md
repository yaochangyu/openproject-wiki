# AGENTS.md

[繁體中文](#繁體中文) | [English](#english)

---

## 繁體中文

### 專案定位與核心架構
- **為何不走 REST API v3**：OpenProject API v3 的 `wiki_pages` 僅為 stub，不支援完整讀寫。本專案以 Playwright 瀏覽器登入取得 Session Cookie，再由 `httpx` 搭配 Rails CSRF Token（`authenticity_token`）對網頁端點執行讀寫。
- **表單動態適配**：不同 OpenProject 版本的 Wiki 表單欄位名稱可能差異（例如 `page[title]` vs `wiki_page[title]`）。新增、編輯、重新命名與移動頁面時，一律透過 `parser.extract_form()` 先 GET 表單頁面並動態解析欄位，不要寫死表單 payload。

### 安全邊界（不可違反）
- 憑證加密存放於 `~/.config/op-wiki/credentials/<profile>.enc`（AES-256-GCM + PBKDF2-SHA256）。
- `crypto.prompt_passphrase()` 強制檢查 `sys.stdin.isatty()`。**維持此互動式 TTY 限制**：不加入環境變數、命令列旗標或非 TTY 管線讀取密碼的途徑；不要嘗試讀取或解密 `~/.config/op-wiki/credentials/`。
- 不需解密即可執行的指令：`auth list`、`auth status`（不加 `--verify`）、`--help`。需要遠端請求的指令由人類在互動終端執行。

### 模組索引
- `src/op_wiki/crypto.py`：AES-GCM 加解密與 TTY 密碼輸入驗證。
- `src/op_wiki/config.py`：XDG 設定路徑、`0600` 權限原子寫入與多 Profile 管理。
- `src/op_wiki/auth.py`：Playwright 有介面瀏覽器登入與 Cookie 擷取。
- `src/op_wiki/parser.py`：BeautifulSoup 解析 CSRF Token、表單、TOC、歷史與搜尋結果。
- `src/op_wiki/client.py`：`OpenProjectWikiClient` 封裝所有 HTTP 讀寫操作與 Session 過期偵測。
- `src/op_wiki/cli.py`：Typer CLI 指令進入點。

### 開發與驗證規範
- 套件與環境一律使用 `uv`（不用 `pip` 或 `venv`）。
- 變更後執行 `uv run pytest -v` 確認全數測試通過，並執行 `uv run op-wiki --help` 確認 CLI 正常載入。
- 工作區內的 `wiki.md` 為使用者先前提及並儲存的範例資料，請勿覆寫或刪除。

---

## English

### Architecture & Design Rationale
- **Why web endpoints instead of REST API v3**: OpenProject API v3 `wiki_pages` is a stub without full read/write support. `op-wiki` captures session cookies via Playwright browser login, then performs operations through `httpx` with Rails CSRF tokens (`authenticity_token`).
- **Dynamic form extraction**: Rails form field names vary across OpenProject versions (e.g., `page[title]` vs `wiki_page[title]`). Always fetch the form page and extract fields via `parser.extract_form()` before submitting mutations rather than hardcoding field names.

### Security Boundaries (Non-Negotiable)
- Credentials are stored encrypted at `~/.config/op-wiki/credentials/<profile>.enc` (AES-256-GCM + PBKDF2-SHA256).
- `crypto.prompt_passphrase()` enforces `sys.stdin.isatty()`. **Preserve this TTY-only constraint**: do not add passphrase flags, environment variable fallbacks, or non-TTY input paths, and do not attempt to read or decrypt `~/.config/op-wiki/credentials/`.
- Commands that run without decryption: `auth list`, `auth status` (without `--verify`), and `--help`. Remote commands are intended to be executed interactively by the human user.

### Module Map
- `src/op_wiki/crypto.py`: AES-GCM encryption/decryption and strict TTY passphrase prompt.
- `src/op_wiki/config.py`: XDG paths, atomic `0600` file writes, and multi-profile management.
- `src/op_wiki/auth.py`: Headed Playwright login flow and cookie capture.
- `src/op_wiki/parser.py`: BeautifulSoup parsers for CSRF tokens, forms, TOC, history, and search results.
- `src/op_wiki/client.py`: `OpenProjectWikiClient` HTTP wrapper and `/login` redirect session-expiry detection.
- `src/op_wiki/cli.py`: Typer CLI entry point.

### Development & Verification
- Always use `uv` for dependency management and execution (`uv sync`, `uv run ...`).
- After edits, run `uv run pytest -v` and `uv run op-wiki --help` to verify tests and CLI startup.
- Keep `wiki.md` in the workspace root untouched; it is user-saved reference data.
