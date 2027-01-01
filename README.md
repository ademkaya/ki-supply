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

```bash
pip install ki-supply        # or: uv tool install ki-supply
```

**Linux, from a clone:** `sh install.sh` installs for your user without `sudo`. If there is no usable Python, it asks before downloading one. Use it also when `pip` fails with `externally-managed-environment`.

For `pip`, Python 3.10 or newer is required. Without Python, you can also download from [Releases](https://github.com/ademkaya/ki-supply/releases):

- **Windows:** `ki-supply-<version>-x64.msi` (no admin rights). It is unsigned: if SmartScreen warns, choose **More info**, then **Run anyway**.
- **Linux:** ready-made files `ki-supply-linux-x64`, `ki-supply-cli-linux-x64` and `ki-supply-mcp-linux-x64`.

## Start

1. Run `ki-supply`. It opens in your browser (`--window` for its own window: `pip install "ki-supply[window]"`).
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
