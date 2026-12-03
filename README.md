# op-wiki

[繁體中文](#繁體中文) | [English](#english)

---

## 繁體中文

`op-wiki` 是一個用來讀寫 OpenProject Wiki 頁面的命令列工具（CLI）。

由於 OpenProject 官方 REST API v3 的 `wiki_pages` 端點目前僅為 stub（不支援完整內文寫入與管理），本工具採用：
1. **瀏覽器登入取得 Session**：透過 Playwright 開啟真實瀏覽器視窗完成登入（支援 SSO、2FA 與一般帳密）。
2. **加密儲存憑證**：使用 PBKDF2-SHA256（600,000 次迭代）衍生金鑰並以 AES-256-GCM 加密儲存 Cookie；解密強制要求互動式終端機（TTY）現場輸入密碼，避免非互動程式或 AI Agent 擅自讀取憑證。
3. **高效 HTTP 讀寫**：後續操作透過 `httpx` 攜帶解密後的 Cookie 與動態擷取的 CSRF Token 直接送出請求。

### 需求環境
- Python 3.12+
- [uv](https://docs.astral.sh/uv/)
- Chromium（供 `op-wiki auth login` 首次登入使用；可透過 `uv run playwright install chromium` 安裝，或設定環境變數 `CHROMIUM_PATH` 指向現有瀏覽器）

### 安裝

#### 方式一：從 GitHub 遠端安裝（推薦，不需 clone）

```bash
# 全域安裝 op-wiki 指令
uv tool install git+https://github.com/yaochangyu/openproject-wiki

# 首次使用 auth login 前，安裝 Playwright Chromium 瀏覽器（若尚未安裝）
uvx playwright install chromium
```

> 若只想免安裝臨時執行，也可直接用：`uvx --from git+https://github.com/yaochangyu/openproject-wiki op-wiki --help`

#### 方式二：本機開發安裝

```bash
git clone https://github.com/yaochangyu/openproject-wiki.git
cd openproject-wiki
uv sync
uv run playwright install chromium
uv tool install --editable .
```

安裝後即可直接使用 `op-wiki`（或透過 `uv run op-wiki` 執行）。

### 更新與移除

#### 更新

```bash
# 更新已安裝的 op-wiki 至最新版本
uv tool upgrade op-wiki

# 或強制從遠端重新安裝
uv tool install --reinstall git+https://github.com/yaochangyu/openproject-wiki
```

#### 移除

```bash
# 移除全域指令
uv tool uninstall op-wiki
```

若要一併清除本機設定與加密憑證，請手動刪除設定目錄：
- **Linux / macOS**：`rm -rf ~/.config/op-wiki`
- **Windows (PowerShell)**：`Remove-Item -Recurse -Force "$env:USERPROFILE\.config\op-wiki"`

### 快速開始

```bash
# 1. 登入站台並設定預設專案與加密密碼
op-wiki auth login --url https://yao-org.openproject.com -p your-scrum-project

# 2. 列出專案 Wiki 目錄樹
op-wiki list

# 3. 讀取單頁 Markdown 內容
op-wiki get wiki

# 4. 搜尋 Wiki
op-wiki search "Sprint"

# 5. 新增或更新頁面（從本機 Markdown 檔讀取）
op-wiki create "會議紀錄" -f ./notes.md
op-wiki update wiki -f ./wiki.md -m "更新 Sprint 規劃"
```

### 指令總覽

#### 認證與多 Profile 管理（`op-wiki auth`）
| 指令 | 說明 |
|---|---|
| `op-wiki auth login --url <URL> [--profile <name>] [-p <project>]` | 開啟瀏覽器登入並加密儲存憑證 |
| `op-wiki auth list [--json]` | 列出所有 Profile（不需解密憑證） |
| `op-wiki auth use <profile>` | 切換預設啟用的 Profile |
| `op-wiki auth status [--profile <name>] [--verify] [--json]` | 查看 Profile 狀態；加 `--verify` 會連線驗證登入是否有效 |
| `op-wiki auth logout [--profile <name>]` | 移除指定 Profile 與其加密憑證 |

#### Wiki 讀寫與管理
所有指令皆支援 `--profile <name>` 與 `-p / --project <slug>` 覆寫預設設定；查詢與操作類指令支援 `--json` 輸出。

| 指令 | 說明 |
|---|---|
| `op-wiki list` | 列出專案 Wiki 目錄樹（`/toc`） |
| `op-wiki get <slug> [--version N]` | 讀取單頁原始 Markdown（支援指定歷史版本） |
| `op-wiki history <slug>` | 檢視頁面修改歷史 |
| `op-wiki search <query>` | 搜尋專案內的 Wiki 頁面 |
| `op-wiki create <title> [--parent <slug>] (-f <file> \| -c <text>) [-m <comment>]` | 新增頁面或子頁面 |
| `op-wiki update <slug> (-f <file> \| -c <text>) [--title <new>] [-m <comment>]` | 更新現有頁面內容 |
| `op-wiki delete <slug> [-y]` | 刪除頁面（預設會二次確認） |
| `op-wiki rename <slug> <new_title>` | 重新命名頁面 |
| `op-wiki move <slug> [--parent <parent_slug>]` | 更改上層頁面（不傳 `--parent` 則移至根層） |
| `op-wiki protect <slug>` / `op-wiki unprotect <slug>` | 鎖定 / 解除鎖定頁面 |

> **提示**：因為解鎖憑證強制要求互動式終端機（TTY），進行 `create` / `update` 時請優先使用 `-f <file>` 或 `-c <text>`，避免使用管線 `--stdin` 佔用終端輸入。

### 設定與憑證路徑
- 設定檔：`~/.config/op-wiki/config.json`（權限 `0600`，僅含 Profile 名稱、Base URL 與預設專案）
- 加密憑證：`~/.config/op-wiki/credentials/<profile>.enc`（權限 `0600`，AES-256-GCM 密文）

### 開發與測試

```bash
uv run pytest -v
```

---

## English

`op-wiki` is a command-line interface (CLI) for reading and writing OpenProject Wiki pages.

Because OpenProject's official REST API v3 `wiki_pages` endpoint is currently a stub (without full content write or page management support), `op-wiki` uses:
1. **Browser-based authentication**: Launches a real Chromium window via Playwright so you can complete login (supporting SSO, 2FA, and standard credentials).
2. **Encrypted credential storage**: Session cookies are encrypted with AES-256-GCM using keys derived via PBKDF2-SHA256 (600,000 iterations). Decryption strictly requires an interactive TTY passphrase prompt, preventing non-interactive scripts or AI agents from reading credentials.
3. **Fast HTTP operations**: Subsequent commands use `httpx` with the decrypted session cookies and dynamically extracted Rails CSRF tokens.

### Requirements
- Python 3.12+
- [uv](https://docs.astral.sh/uv/)
- Chromium (for `op-wiki auth login`; install via `uv run playwright install chromium` or point `CHROMIUM_PATH` to an existing binary)

### Installation

#### Option 1: Install directly from GitHub (Recommended, no clone required)

```bash
# Install op-wiki globally
uv tool install git+https://github.com/yaochangyu/openproject-wiki

# Before first auth login, install Playwright Chromium (if not already installed)
uvx playwright install chromium
```

> Or run without installing: `uvx --from git+https://github.com/yaochangyu/openproject-wiki op-wiki --help`

#### Option 2: Local development install

```bash
git clone https://github.com/yaochangyu/openproject-wiki.git
cd openproject-wiki
uv sync
uv run playwright install chromium
uv tool install --editable .
```

### Update & Uninstall

#### Update

```bash
# Upgrade installed op-wiki to the latest version
uv tool upgrade op-wiki

# Or force reinstall from GitHub
uv tool install --reinstall git+https://github.com/yaochangyu/openproject-wiki
```

#### Uninstall

```bash
# Uninstall the global CLI tool
uv tool uninstall op-wiki
```

To also remove local configuration and encrypted credentials, delete the config directory:
- **Linux / macOS**: `rm -rf ~/.config/op-wiki`
- **Windows (PowerShell)**: `Remove-Item -Recurse -Force "$env:USERPROFILE\.config\op-wiki"`

### Quick Start

```bash
# 1. Authenticate and configure default project + encryption passphrase
op-wiki auth login --url https://yao-org.openproject.com -p your-scrum-project

# 2. List wiki Table of Contents
op-wiki list

# 3. Read a wiki page in Markdown
op-wiki get wiki

# 4. Search wiki pages
op-wiki search "Sprint"

# 5. Create or update a page from a local Markdown file
op-wiki create "Meeting Notes" -f ./notes.md
op-wiki update wiki -f ./wiki.md -m "Update sprint notes"
```

### Command Reference

#### Auth & Profiles (`op-wiki auth`)
| Command | Description |
|---|---|
| `op-wiki auth login --url <URL> [--profile <name>] [-p <project>]` | Log in via browser and store encrypted cookies |
| `op-wiki auth list [--json]` | List configured profiles (no decryption required) |
| `op-wiki auth use <profile>` | Switch the active profile |
| `op-wiki auth status [--profile <name>] [--verify] [--json]` | Show profile metadata; add `--verify` to test remote session |
| `op-wiki auth logout [--profile <name>]` | Delete profile metadata and encrypted credentials |

#### Wiki Operations
All commands accept `--profile <name>` and `-p / --project <slug>` overrides, and read/mutation commands support `--json`.

| Command | Description |
|---|---|
| `op-wiki list` | List wiki page hierarchy (`/toc`) |
| `op-wiki get <slug> [--version N]` | Fetch raw Markdown for a page (or a specific version) |
| `op-wiki history <slug>` | Show page revision history |
| `op-wiki search <query>` | Search wiki pages in the project |
| `op-wiki create <title> [--parent <slug>] (-f <file> \| -c <text>) [-m <comment>]` | Create a new wiki page or sub-page |
| `op-wiki update <slug> (-f <file> \| -c <text>) [--title <new>] [-m <comment>]` | Update an existing wiki page |
| `op-wiki delete <slug> [-y]` | Delete a wiki page |
| `op-wiki rename <slug> <new_title>` | Rename a wiki page |
| `op-wiki move <slug> [--parent <parent_slug>]` | Change parent page (omit `--parent` to move to root) |
| `op-wiki protect <slug>` / `op-wiki unprotect <slug>` | Lock or unlock a wiki page |

> **Note**: Because credential decryption enforces an interactive TTY, prefer `-f <file>` or `-c <text>` over `--stdin` when running `create` or `update`.

### Storage Locations
- Profile metadata: `~/.config/op-wiki/config.json` (`0600`)
- Encrypted cookies: `~/.config/op-wiki/credentials/<profile>.enc` (`0600`, AES-256-GCM)

### Development & Testing

```bash
uv run pytest -v
```
