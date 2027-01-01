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

You don't need to install Python yourself: the ready-made files include it, and uv downloads it if needed. Go to your system: [Windows](#windows) or [Linux](#linux).

### Minimum operating system

| Way | Windows | Linux |
| --- | --- | --- |
| Ready-made files | Windows 10, 64-bit | x86_64 with glibc 2.35 (Ubuntu 22.04, Debian 12) |
| uv | Windows 10 | Ubuntu 22.04 or Debian 12 recommended |
| pipx | — | Ubuntu 23.04 or Debian 12 |
| pip | Windows 10 | Any distribution with Python 3.10 |

Windows 7 and 8 are not supported. The browser interface starts on macOS 15 and 26 (checked automatically), but no ready-made macOS file is provided.

## Windows

Choose **one** way.

### Windows: installer (no Python, no terminal)

- **Install:** download `ki-supply-<version>-x64.msi` from [Releases](https://github.com/ademkaya/ki-supply/releases) and run it (no admin rights). It is unsigned: if SmartScreen warns, choose **More info**, then **Run anyway**. It makes its own shortcuts.
- **Update:** run the newer installer.
- **Uninstall:** **Settings → Apps → Installed apps → ki-supply → Uninstall**.

### Windows: uv

Install [uv](https://docs.astral.sh/uv/) once, in PowerShell:

```powershell
powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"
```

Open a new terminal:

```powershell
uv tool install ki-supply
uv tool update-shell
```

Open a new terminal again and run `ki-supply`.

To have the shortcut as soon as the installation ends (without starting ki-supply first), run this one line instead:

```powershell
$env:Path = "$HOME\.local\bin;$env:Path"; uv tool install ki-supply; if ($?) { ki-supply-cli shortcut }
```

- **Update:** `uv tool upgrade ki-supply`
- **Uninstall:** close ki-supply, then `uv tool uninstall ki-supply`, then [remove the shortcut](#windows-remove-shortcut-and-settings).

### Windows: pip

Only if you already have Python 3.10 or newer, preferably in a virtual environment.

- **Install:** `pip install ki-supply`, or with the shortcut right away: `pip install ki-supply; if ($?) { ki-supply-cli shortcut }`
- **Update:** `pip install --upgrade ki-supply`
- **Uninstall:** `pip uninstall ki-supply`, then [remove the shortcut](#windows-remove-shortcut-and-settings).

### Windows: remove shortcut and settings

The shortcut made by uv or pip stays after uninstalling:

```powershell
Remove-Item "$([Environment]::GetFolderPath('Desktop'))\ki-supply.lnk"
```

Optional and **not reversible**: this deletes your settings and API keys. Your libraries are not touched.

```powershell
Remove-Item -Recurse -Force "$env:LOCALAPPDATA\ki-supply"
Remove-Item -Recurse "HKCU:\Software\ki-supply"
```

## Linux

Choose **one** way.

### Linux: pipx (uses the system Python)

For Ubuntu 23.04 or newer and other Debian-based systems with Python 3.10 or newer.

- **Install:**

  ```bash
  sudo apt install pipx
  pipx ensurepath
  ```

  Open a new terminal, then `pipx install ki-supply` and run `ki-supply`. If the terminal says `ki-supply: command not found`, run `export PATH="$HOME/.local/bin:$PATH"` and check `pipx list`.

  To have the menu entry as soon as the installation ends, run this one line instead of `pipx install ki-supply`:

  ```bash
  pipx install ki-supply && export PATH="$HOME/.local/bin:$PATH" && ki-supply-cli shortcut
  ```
- **Update:** `pipx upgrade ki-supply`
- **Uninstall:** close ki-supply, then `pipx uninstall ki-supply`, then [remove the shortcut](#linux-remove-shortcut-and-settings).

### Linux: uv (downloads Python if needed)

Install [uv](https://docs.astral.sh/uv/) once (if `curl` is missing: `sudo apt install curl`):

```bash
curl -LsSf https://astral.sh/uv/install.sh | sh
```

Open a new terminal:

```bash
uv tool install ki-supply
uv tool update-shell
```

Open a new terminal again and run `ki-supply`.

To have the menu entry as soon as the installation ends, run this one line instead:

```bash
uv tool install ki-supply && export PATH="$HOME/.local/bin:$PATH" && ki-supply-cli shortcut
```

- **Update:** `uv tool upgrade ki-supply`
- **Uninstall:** close ki-supply, then `uv tool uninstall ki-supply`, then [remove the shortcut](#linux-remove-shortcut-and-settings).

### Linux: ready-made files (no Python)

- **Install:** download `ki-supply-linux-x64` (and, if wanted, `ki-supply-cli-linux-x64`, `ki-supply-mcp-linux-x64`) from [Releases](https://github.com/ademkaya/ki-supply/releases). Make the file executable and run it: `chmod +x ki-supply-linux-x64`, then `./ki-supply-linux-x64`. Keep it in a fixed folder: the shortcut points to it.
- **Update:** replace the file with the newer one.
- **Uninstall:** delete the downloaded files, then [remove the shortcut](#linux-remove-shortcut-and-settings).

### Linux: pip

Only inside a virtual environment. If pip fails with `externally-managed-environment`, use pipx or uv.

- **Install:** `pip install ki-supply`, or with the menu entry right away: `pip install ki-supply && ki-supply-cli shortcut`
- **Update:** `pip install --upgrade ki-supply`
- **Uninstall:** `pip uninstall ki-supply`, then [remove the shortcut](#linux-remove-shortcut-and-settings).

### Linux: remove shortcut and settings

```bash
rm -f ~/.local/share/applications/ki-supply.desktop ~/.local/share/icons/hicolor/scalable/apps/ki-supply.svg
```

Optional and **not reversible**: this deletes your settings and API keys. Your libraries are not touched.

```bash
rm -rf ~/.config/ki-supply
```

## Shortcut

The first time `ki-supply` starts, it adds a shortcut with the program icon (Linux: application menu, under Development; Windows: desktop). If you delete it, or reinstall with your old settings, it isn't added again; run `ki-supply-cli shortcut` to get it back.

If you connected an AI assistant, also remove the `ki-supply` entry from its MCP settings when you uninstall.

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
