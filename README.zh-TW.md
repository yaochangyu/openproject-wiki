# op-wiki

[English](README.md) | [繁體中文](README.zh-TW.md)

`op-wiki` 是一個用來讀寫 OpenProject Wiki 頁面的命令列工具（CLI）。

由於 OpenProject 官方 REST API v3 的 `wiki_pages` 端點目前僅為 stub（不支援完整內文寫入與管理），本工具採用：
1. **瀏覽器登入取得 Session**：透過 Playwright 開啟真實瀏覽器視窗完成登入（支援 SSO、2FA 與一般帳密）。
2. **加密儲存憑證（預設使用系統鑰匙圈）**：使用 PBKDF2-SHA256（600,000 次迭代）衍生金鑰並以 AES-256-GCM 加密儲存 Cookie。預設將隨機產生的金鑰交由作業系統鑰匙圈（Windows 認證管理員 / macOS Keychain / Linux Secret Service）管理，日常操作不需每次輸入密碼；若在無桌面環境使用，可在 `auth login` 加上 `--passphrase` 改為互動式密碼（強制要求 TTY）。
3. **高效 HTTP 讀寫**：後續操作透過 `httpx` 攜帶解密後的 Cookie 與動態擷取的 CSRF Token 直接送出請求。

## 需求環境
- Python 3.12+
- [uv](https://docs.astral.sh/uv/)
- Chromium（供 `op-wiki auth login` 首次登入使用；可透過 `uvx playwright install chromium` 安裝，或設定環境變數 `CHROMIUM_PATH` 指向現有瀏覽器）

## 安裝

### 方式一：從 GitHub 遠端安裝（推薦，不需 clone）

```bash
# 全域安裝 op-wiki 指令
uv tool install git+https://github.com/yaochangyu/openproject-wiki

# 首次使用 auth login 前，安裝 Playwright Chromium 瀏覽器（若尚未安裝）
uvx playwright install chromium
```

> 若只想免安裝臨時執行，也可直接用：`uvx --from git+https://github.com/yaochangyu/openproject-wiki op-wiki --help`

### 方式二：本機開發安裝

```bash
git clone https://github.com/yaochangyu/openproject-wiki.git
cd openproject-wiki
uv sync
uv run playwright install chromium
uv tool install --editable .
```

安裝後即可直接使用 `op-wiki`（或透過 `uv run op-wiki` 執行）。

### Windows（應用程式控制原則 / `os error 4551`）

若 Windows 應用程式控制原則（Application Control）阻擋 `uv` 或 `uvx` 產生的 `.exe` 執行檔（如 `op-wiki.exe`、`playwright.exe`），請**不要**直接執行 `op-wiki` 或 `uv run op-wiki`，改由 PowerShell 直接透過 `python.exe` 執行所有指令：

```powershell
# 1. 安裝 op-wiki 套件與虛擬環境
uv tool install git+https://github.com/yaochangyu/openproject-wiki

# 2. 使用該虛擬環境內的 python.exe 安裝 Playwright Chromium
$py = Join-Path (uv tool dir) "op-wiki\Scripts\python.exe"
& $py -m playwright install chromium

# 3. 透過 python.exe 執行指令（例如 --help 或 auth login）
& $py -c "from op_wiki.cli import app; app()" --help
& $py -c "from op_wiki.cli import app; app()" auth login --url https://your-openproject-url
```

若使用本機開發環境，也可透過 `uv run python` 執行：

```powershell
# 於專案目錄內執行
uv run python -c "from op_wiki.cli import app; app()" auth login --url https://your-openproject-url

# 於任意目錄執行
uv run --project path\to\openproject-wiki python -c "from op_wiki.cli import app; app()" auth login --url https://your-openproject-url
```

若希望在 PowerShell 直接輸入 `op-wiki`，請先在目前工作階段執行以下函式定義，或加入 `$PROFILE` 後執行 `. $PROFILE` 使其生效：

```powershell
function op-wiki {
    $py = Join-Path (uv tool dir) "op-wiki\Scripts\python.exe"
    & $py -c "from op_wiki.cli import app; app()" @args
}
```

### Linux / WSL（系統鑰匙圈 / `gnome-keyring`）

在 WSL 或精簡版 Linux（如 Ubuntu/Debian）環境中，若系統尚未安裝 Secret Service 守護程式，執行 `op-wiki auth login` 時會出現 `No recommended backend was available` 錯誤。請安裝 `gnome-keyring` 以啟用 `SecretService` 鑰匙圈後端：

```bash
sudo apt-get update && sudo apt-get install -y gnome-keyring
```

首次使用系統鑰匙圈時，桌面環境（含 WSLg）可能會跳出建立或解鎖預設鑰匙圈的視窗，依提示完成即可。若是在無桌面環境的純終端機使用，請改加 `--passphrase`（`op-wiki auth login --url <URL> --passphrase`）。

## 更新與移除

### 更新

```bash
# 更新已安裝的 op-wiki 至最新版本
uv tool upgrade op-wiki

# 或強制從遠端重新安裝
uv tool install --reinstall git+https://github.com/yaochangyu/openproject-wiki
```

### 移除

```bash
# 移除全域指令
uv tool uninstall op-wiki
```

若要一併清除本機設定與加密憑證，請手動刪除設定目錄：
- **Linux / macOS**：`rm -rf ~/.config/op-wiki`
- **Windows (PowerShell)**：`Remove-Item -Recurse -Force "$env:USERPROFILE\.config\op-wiki"`

## 快速開始

```bash
# 1. 登入站台並設定預設專案（預設使用系統鑰匙圈；若要改用密碼請加 --passphrase）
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

## 指令總覽

### 認證與多 Profile 管理（`op-wiki auth`）
| 指令 | 說明 |
|---|---|
| `op-wiki auth login --url <URL> [--profile <name>] [-p <project>] [--passphrase]` | 開啟瀏覽器登入並加密儲存憑證（預設使用系統鑰匙圈） |
| `op-wiki auth list [--json]` | 列出所有 Profile（不需解密憑證） |
| `op-wiki auth use <profile>` | 切換預設啟用的 Profile |
| `op-wiki auth status [--profile <name>] [--verify] [--json]` | 查看 Profile 狀態；加 `--verify` 會連線驗證登入是否有效 |
| `op-wiki auth logout [--profile <name>]` | 移除指定 Profile 與其加密憑證 |

### Wiki 讀寫與管理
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

## 設定與憑證路徑
- 設定檔：`~/.config/op-wiki/config.json`（權限 `0600`，非機密 Profile 中繼資料：名稱、Base URL、預設專案、金鑰模式與目前啟用 Profile）
- 加密憑證：`~/.config/op-wiki/credentials/<profile>.enc`（權限 `0600`，AES-256-GCM 加密的 Session Cookie 密文；加密金鑰預設存於系統鑰匙圈，或於 `--passphrase` 模式下由互動式密碼衍生）
- 支援透過環境變數 `XDG_CONFIG_HOME` 覆寫設定根目錄（預設為 `~/.config`）

## 開發與測試

```bash
uv run pytest -v
```
