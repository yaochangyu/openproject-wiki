# op-wiki

[English](README.md) | [繁體中文](README.zh-TW.md)

`op-wiki` is a command-line interface (CLI) for reading and writing OpenProject Wiki pages.

Because OpenProject's official REST API v3 `wiki_pages` endpoint is currently a stub (without full content write or page management support), `op-wiki` uses:
1. **Browser-based authentication**: Launches a real Chromium window via Playwright so you can complete login (supporting SSO, 2FA, and standard credentials).
2. **Encrypted credential storage (OS Keyring by default)**: Session cookies are encrypted with AES-256-GCM using keys derived via PBKDF2-SHA256 (600,000 iterations). By default, a random encryption key is stored in the OS Keyring (Windows Credential Manager / macOS Keychain / Linux Secret Service) so you don't need to re-enter a password on every command. Pass `--passphrase` to `auth login` if you prefer an interactive TTY passphrase instead.
3. **Fast HTTP operations**: Subsequent commands use `httpx` with the decrypted session cookies and dynamically extracted Rails CSRF tokens.

## Requirements
- Python 3.12+
- [uv](https://docs.astral.sh/uv/)
- Chromium (for `op-wiki auth login`; install via `uvx playwright install chromium` or point `CHROMIUM_PATH` to an existing binary)

## Installation

### Option 1: Install directly from GitHub (Recommended, no clone required)

```bash
# Install op-wiki globally
uv tool install git+https://github.com/yaochangyu/openproject-wiki

# Before first auth login, install Playwright Chromium (if not already installed)
uvx playwright install chromium
```

> Or run without installing: `uvx --from git+https://github.com/yaochangyu/openproject-wiki op-wiki --help`

### Option 2: Local development install

```bash
git clone https://github.com/yaochangyu/openproject-wiki.git
cd openproject-wiki
uv sync
uv run playwright install chromium
uv tool install --editable .
```

## Update & Uninstall

### Update

```bash
# Upgrade installed op-wiki to the latest version
uv tool upgrade op-wiki

# Or force reinstall from GitHub
uv tool install --reinstall git+https://github.com/yaochangyu/openproject-wiki
```

### Uninstall

```bash
# Uninstall the global CLI tool
uv tool uninstall op-wiki
```

To also remove local configuration and encrypted credentials, delete the config directory:
- **Linux / macOS**: `rm -rf ~/.config/op-wiki`
- **Windows (PowerShell)**: `Remove-Item -Recurse -Force "$env:USERPROFILE\.config\op-wiki"`

## Quick Start

```bash
# 1. Authenticate and configure default project (stores key in OS Keyring by default; add --passphrase for manual password)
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

## Command Reference

### Auth & Profiles (`op-wiki auth`)
| Command | Description |
|---|---|
| `op-wiki auth login --url <URL> [--profile <name>] [-p <project>] [--passphrase]` | Log in via browser and store encrypted cookies (OS Keyring by default) |
| `op-wiki auth list [--json]` | List configured profiles (no decryption required) |
| `op-wiki auth use <profile>` | Switch the active profile |
| `op-wiki auth status [--profile <name>] [--verify] [--json]` | Show profile metadata; add `--verify` to test remote session |
| `op-wiki auth logout [--profile <name>]` | Delete profile metadata and encrypted credentials |

### Wiki Operations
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

## Storage Locations
- Profile metadata: `~/.config/op-wiki/config.json` (`0600`)
- Encrypted cookies: `~/.config/op-wiki/credentials/<profile>.enc` (`0600`, AES-256-GCM)

## Development & Testing

```bash
uv run pytest -v
```
