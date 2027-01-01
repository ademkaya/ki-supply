<p align="center"><img src="https://raw.githubusercontent.com/ademkaya/ki-supply/main/images/icon.png" width="96" alt="ki-supply"></p>

<h1 align="center">ki-supply</h1>

<p align="center">Type a part number and get a ready-made KiCad library entry:<br>symbol, footprint, 3D model, datasheet, distributor numbers, stock and prices.</p>

<p align="center"><a href="#install">Install</a> · <a href="#start">Start</a> · <a href="#sources">Sources</a> · <a href="#languages">Languages</a> · <a href="#mcp-server">MCP</a></p>

![ki-supply in the browser](https://raw.githubusercontent.com/ademkaya/ki-supply/main/images/ui.png)

## Features

- **Search** by part number or text: stock, price breaks, lifecycle status and substitutes.
- **Add to your KiCad library**, with each distributor's order number in its own field.
- **Footprint and 3D model** download (EasyEDA, via the LCSC number).
- **BOM:** add all parts of an Excel BOM that your library is missing.
- **Maintenance:** footprint review, filling in missing data, checking, restoring backups.
- **Use it** in the browser, in the terminal, or from AI tools (MCP).

Every field of a part is editable in one place:

![Fields of one library part](https://raw.githubusercontent.com/ademkaya/ki-supply/main/images/fields.png)

## Install

You don't need to install Python yourself: choose one of the first two ways.

### Minimum operating system

| Way | Windows | Linux |
| --- | --- | --- |
| Ready-made files | Windows 10, 64-bit | x86_64 with glibc 2.35 (Ubuntu 22.04, Debian 12) |
| uv | Windows 10 | Ubuntu 22.04 or Debian 12 recommended |
| pipx | — | Ubuntu 23.04 or Debian 12 |
| pip | Windows 10 | Any distribution with Python 3.10 |

Windows 7 and 8 are not supported. The browser interface starts on macOS 15 and 26 (checked automatically), but no ready-made macOS file is provided. All tests pass on macOS 26 with Python 3.14; with Python 3.12 one test of the old desktop window hangs there.

### Ready-made files (no Python, no terminal)

Download from [Releases](https://github.com/ademkaya/ki-supply/releases):

- **Windows:** `ki-supply-<version>-x64.msi` (no admin rights). It is unsigned: if SmartScreen warns, choose **More info**, then **Run anyway**.
- **Linux:** `ki-supply-linux-x64`, `ki-supply-cli-linux-x64` and `ki-supply-mcp-linux-x64`. Make a file executable first: `chmod +x ki-supply-linux-x64`.

### uv (downloads Python if needed)

Install [uv](https://docs.astral.sh/uv/) once. Windows PowerShell:

```bash
powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"
```

Linux (if `curl` is missing: `sudo apt install curl`):

```bash
curl -LsSf https://astral.sh/uv/install.sh | sh
```

Open a new terminal, then on both systems:

```bash
uv tool install ki-supply
uv tool update-shell
```

Open a new terminal again and run `ki-supply`. Update with `uv tool upgrade ki-supply`.

### pipx (Linux, uses the system Python)

For Ubuntu 23.04 or newer and other Debian-based systems with Python 3.10 or newer:

```bash
sudo apt install pipx
pipx ensurepath
```

Open a new terminal, then `pipx install ki-supply`. Update with `pipx upgrade ki-supply`.

If the terminal says `ki-supply: command not found`, run `export PATH="$HOME/.local/bin:$PATH"` and check `pipx list`.

### pip

If you already have Python 3.10 or newer: `pip install ki-supply`, preferably in a virtual environment. If it fails with `externally-managed-environment`, use uv or pipx.

### Menu or desktop shortcut

The first time `ki-supply` starts, it adds a shortcut with the program icon (Linux: application menu, Windows: desktop). If you delete it, it isn't added again; run `ki-supply-cli shortcut` to get it back. The MSI makes its own shortcuts.

## Start

1. Run `ki-supply`. It opens in your browser (`--window` for its own window: install `"ki-supply[window]"` instead of `ki-supply`; Linux may need [extra system packages](https://pywebview.pages.dev/guide/installation)).
2. In **Settings**, enter the keys of the sources you want.
3. Choose your library folder, type a part number, press **Search**, then **Save**.

| Command | |
| --- | --- |
| `ki-supply` | Browser interface (`--part NUMBER` searches at once) |
| `ki-supply-cli` | Terminal (`ki-supply-cli help`; `doctor` checks the installation) |
| `ki-supply-mcp` | MCP server |

Common options: `--lang tr|en|de`, `--config-dir FOLDER` (separate profile), `--library FILE` (this session only).

## Terminal and AI assistants

| Terminal | AI assistant via MCP (illustration) |
| :---: | :---: |
| [![Terminal session](https://raw.githubusercontent.com/ademkaya/ki-supply/main/images/cli.png)](https://raw.githubusercontent.com/ademkaya/ki-supply/main/images/cli.png) | [![Using ki-supply from an AI assistant](https://raw.githubusercontent.com/ademkaya/ki-supply/main/images/mcp.png)](https://raw.githubusercontent.com/ademkaya/ki-supply/main/images/mcp.png) |

## Sources

All optional; only the ones you have a key for are queried.

| Source | Key | Setting names |
| --- | --- | --- |
| Mouser | API key | `mouser_key` |
| Digi-Key | Client ID and secret | `dk_id`, `dk_secret` |
| Farnell | API key | `farnell_key` |
| TME | Token and secret | `tme_token`, `tme_secret` |
| LCSC | Not needed | `lcsc_enabled` |

Get the keys from your own accounts and check each site's terms. LCSC endpoints are unofficial and can change.

## Settings

All interfaces share one file: `%LOCALAPPDATA%\ki-supply\settings.json` (Windows) or `~/.config/ki-supply/settings.json` (Linux). See [`settings.example.json`](settings.example.json). Version 1.3.0 and earlier named it `ayar.json`; newer versions copy it to `settings.json` on first start.

Keys are **stored as plain text** on your computer: on Windows in the registry (`HKEY_CURRENT_USER\Software\ki-supply`), otherwise in the settings file. With `--config-dir` they stay in that folder's file. Uninstalling the MSI keeps your keys; delete the registry key to remove them.

## Languages

English (default), Turkish and German are built in. To add one:

1. Copy [`languages/template.json`](languages/template.json) (MSI: `_internal\languages` in the install folder) and name it after the language code, e.g. `es.json`.
2. Fill in `name` and the translations. Empty entries stay in English.
3. Put it in the `languages` folder next to your settings file, then pick it in **Settings**.

Custom languages work in the browser interface only.

## MCP server

```bash
ki-supply-mcp --install                  # LM Studio
ki-supply-mcp --install claude-desktop   # Claude Desktop
ki-supply-mcp --install claude-code      # Claude Code
ki-supply-mcp --install codex            # OpenAI Codex, also the ChatGPT desktop app
```

For other clients the server command is `ki-supply-mcp` (stdio). Writing tools don't ask for confirmation but back up the library first (`restore` undoes). Use `--read-only` to disable them.

## Development

```bash
pip install -e ".[test]"
python -m pytest
```

Pushing a `vX.Y.Z` tag publishes to PyPI and Releases.

## License

[MIT](LICENSE). KiCad is a trademark of the KiCad project and the Linux Foundation; this project is not affiliated with them.
