---
name: op-wiki
description: 當使用者需要讀取、列出、搜尋、新增、編輯、刪除、重新命名、移動、鎖定或查詢 OpenProject Wiki 頁面歷史，或提及 `op-wiki`、提供 OpenProject wiki 網址（例如 `/projects/<slug>/wiki/...`）時使用；同時支援中文與英文請求。
---

# op-wiki

使用 `op-wiki` CLI 操作 OpenProject Wiki 頁面。**不要寫死或憑記憶猜測任何子指令與參數**，一律透過 `-h` 動態取得用法。

## 1. 環境與相依檢查（必要前置閘門）

開始任何操作前，依目前作業系統與終端環境檢查是否已安裝 `op-wiki`：

- **Linux / macOS（bash / zsh）**：
  ```bash
  command -v op-wiki
  ```
- **Windows（PowerShell）**：
  ```powershell
  Get-Command op-wiki -ErrorAction SilentlyContinue
  ```
  （若為 `cmd.exe`，改用 `where op-wiki`）

接著依檢查結果處理：

- **若找到 `op-wiki`**：進入第 2 步。
- **若找不到 `op-wiki`**：依同樣方式檢查環境是否安裝 `uv`（Linux / macOS 用 `command -v uv`；Windows PowerShell 用 `Get-Command uv -ErrorAction SilentlyContinue`，`cmd.exe` 用 `where uv`）。
  - **若沒有 `uv`**：立即停止執行，向使用者說明缺少必要執行環境（`uv` 與 `op-wiki`），無法繼續。
  - **若有 `uv`**：停止執行並引導使用者先安裝 `op-wiki`：
    ```bash
    uv tool install git+https://github.com/yaochangyu/openproject-wiki
    uvx playwright install chromium
    ```
    請使用者安裝完成後再回覆確認，才繼續後續操作。

## 2. 透過 `-h` 探索 CLI 用法

不要憑空假設子指令名稱、選項或輸入輸出旗標，請直接查詢 CLI：

1. 先執行 `op-wiki -h` 取得頂層指令與全域選項。
2. 再針對要執行的指令查詢詳細參數，例如 `op-wiki <command> -h`（若有巢狀群組則執行 `op-wiki <group> <subcommand> -h`）。
3. 嚴格依據 `-h` 回傳的實際規格組合並執行指令。

## 3. 執行注意事項

- 若指令需要瀏覽器互動登入或終端機（TTY）輸入密碼，請引導使用者自行在互動式終端機執行，不要嘗試在非互動環境繞過。
- 若遇到未設定 Profile 或登入狀態過期，請透過 `op-wiki auth -h` 查詢對應的認證指令並引導使用者處理。
