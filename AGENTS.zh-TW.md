# AGENTS.md

[English](AGENTS.md) | [繁體中文](AGENTS.zh-TW.md)

## 專案定位與核心架構
- **為何不走 REST API v3**：OpenProject API v3 的 `wiki_pages` 僅為 stub，不支援完整讀寫。本專案以 Playwright 瀏覽器登入取得 Session Cookie，再由 `httpx` 搭配 Rails CSRF Token（`authenticity_token`）對網頁端點執行讀寫。
- **表單動態適配**：不同 OpenProject 版本的 Wiki 表單欄位名稱可能差異（例如 `page[title]` vs `wiki_page[title]`）。新增、編輯、重新命名與移動頁面時，一律透過 `parser.extract_form()` 先 GET 表單頁面並動態解析欄位，不要寫死表單 payload。

## 安全邊界（不可違反）
- 憑證加密存放於 `~/.config/op-wiki/credentials/<profile>.enc`（AES-256-GCM + PBKDF2-SHA256）。
- `crypto.prompt_passphrase()` 強制檢查 `sys.stdin.isatty()`。**維持此互動式 TTY 限制**：不加入環境變數、命令列旗標或非 TTY 管線讀取密碼的途徑；不要嘗試讀取或解密 `~/.config/op-wiki/credentials/`。
- 不需解密即可執行的指令：`auth list`、`auth status`（不加 `--verify`）、`--help`。需要遠端請求的指令由人類在互動終端執行。

## 模組索引
- `src/op_wiki/crypto.py`：AES-GCM 加解密與 TTY 密碼輸入驗證。
- `src/op_wiki/config.py`：XDG 設定路徑、`0600` 權限原子寫入與多 Profile 管理。
- `src/op_wiki/auth.py`：Playwright 有介面瀏覽器登入與 Cookie 擷取。
- `src/op_wiki/parser.py`：BeautifulSoup 解析 CSRF Token、表單、TOC、歷史與搜尋結果。
- `src/op_wiki/client.py`：`OpenProjectWikiClient` 封裝所有 HTTP 讀寫操作與 Session 過期偵測。
- `src/op_wiki/cli.py`：Typer CLI 指令進入點與 Windows UTF-8 主控台設定。

## 開發與驗證規範
- 套件與環境一律使用 `uv`（不用 `pip` 或 `venv`）。
- 變更後執行 `uv run pytest -v` 確認全數測試通過，並執行 `uv run op-wiki --help` 確認 CLI 正常載入。
- 工作區內的 `wiki.md` 為使用者先前提及並儲存的範例資料，請勿覆寫或刪除。
