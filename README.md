# ki-supply

Type a part number; ki-supply looks it up at the suppliers, collects stock, prices and technical data, and adds the part
to your KiCad symbol library as a ready-made entry (symbol, footprint, 3D model, datasheet and distributor numbers).

**Five sources, all optional:** Mouser, Digi-Key, Farnell, TME and LCSC. Enter the API key of whichever you want to use and
data is fetched only from those. A source without a key is not queried, and the program works without it. LCSC needs no key.

## What it does

- **Part search:** Search by manufacturer part number or by text. For every source it shows stock, unit price breaks, lifecycle status and equivalent (substitute) parts.
- **Add to your KiCad library:** Writes the symbol with a 22-field layout. Each distributor's order number, manufacturer part number and manufacturer name go into separate fields.
- **Drawings and model:** Downloads the symbol drawing, the footprint and the 3D model (EasyEDA) from the LCSC number.
- **BOM:** Scans an Excel BOM and adds the parts that are missing from your library in one go.
- **Library maintenance:** Footprint review, filling in missing data, checking, restoring from a backup.
- **Three interfaces:** Browser, terminal command and MCP server (for AI tools such as Claude and LM Studio). English by default; Turkish and German are built in, and you can add your own language (see [Languages](#languages)).

## Installation

```bash
pip install ki-supply
```

If you don't have Python, install [uv](https://docs.astral.sh/uv/) and run `uv tool install ki-supply`. On Windows you can instead
download the MSI installer (`ki-supply-<version>-x64.msi`) from the [Releases](https://github.com/ademkaya/ki-supply/releases) page. It installs
for your user without admin rights, lets you pick the folder, adds a Start menu shortcut (and optionally a desktop shortcut) and puts
`ki-supply`, `ki-supply-cli` and `ki-supply-mcp` on your PATH. It is unsigned, so Windows SmartScreen shows a warning the first time
(More info, then Run anyway). Linux has a single ready-made file on the same page.
Python 3.10 or newer is required.

## Getting started

1. Run `ki-supply`. The interface opens in your browser (`--window` opens it in its own window: `pip install "ki-supply[window]"`).
2. Enter the keys of the sources you want to use in **Settings** (see below).
3. Choose your library folder, type the part number, press **Search**, then press **Save**.

| Command | What it does |
| --- | --- |
| `ki-supply` | Browser interface |
| `ki-supply-cli` | The same operations from the terminal (`ki-supply-cli help`) |
| `ki-supply-mcp` | MCP server (`ki-supply-mcp --help`) |

All of them have `--help`. `--lang tr|en|de` sets the language, `--config-dir FOLDER` selects a separate profile and `--library FILE`
selects the library for that session only. `ki-supply --part NUMBER` searches for that part as soon as it opens. `ki-supply-cli doctor` checks your installation.

## Sources and API keys

| Source | Key | Setting names |
| --- | --- | --- |
| Mouser | API key | `mouser_key` |
| Digi-Key | Client ID and secret | `dk_id`, `dk_secret` |
| Farnell | API key | `farnell_key` |
| TME | Token and secret | `tme_token`, `tme_secret` |
| LCSC | Not needed (can be turned off in Settings) | `lcsc_enabled` |

You get the keys from your own accounts; check each site's terms of service. LCSC endpoints are unofficial and can change without notice.
The source order (which source supplies the name, which comes first) is changed in Settings.

Settings live in a single file that all three interfaces read: `%LOCALAPPDATA%\ki-supply\ayar.json` on Windows and
`~/.config/ki-supply/ayar.json` on Linux. Run `ki-supply-mcp --config` to see the path, and see [`ayar.example.json`](ayar.example.json) for an example.
On Windows the API keys and the chosen browser are kept in your user registry (`HKEY_CURRENT_USER\Software\ki-supply`, no admin rights
needed) instead of that file. If the registry cannot be written, the API keys stay in that file and the browser choice goes to a separate `tarayici.json` next to it. Uninstalling the MSI removes the browser choice (registry value and `tarayici.json`) but leaves your API keys in the registry, so a reinstall
finds them again (delete `HKEY_CURRENT_USER\Software\ki-supply` in regedit to remove them). A separate settings folder (`--config-dir`) keeps everything in its own file. Keys are **stored as plain text**
(registry or file) and stay on that computer; they are never passed to MCP tools as parameters.

## Languages

The interface is in English by default. Turkish and German are built in: choose one in **Settings** (Language) or per session with `--lang tr|de`.

To add another language, start from the ready-made [`languages/template.json`](languages/template.json): it lists every interface text with an empty translation (the MSI install has it in `_internal\languages` inside the install folder).
Copy it, name the copy after the language code, and fill in `name` and the translations you want. Put the file in the `languages` folder next to your settings file
(`%LOCALAPPDATA%\ki-supply\languages\es.json` on Windows, `~/.config/ki-supply/languages/es.json` on Linux):

```json
{
  "name": "Español",
  "texts": {
    "Library": "Biblioteca",
    "Dark theme": "Tema oscuro"
  }
}
```

Each key is an English text exactly as the interface shows it, and the value is your translation. Anything you leave empty or out stays in English.
The language then appears in the Settings menu. Custom languages work in the browser interface; the terminal and the
MCP server offer the built-in languages. Files with a bad format, or with the code `tr`, `en` or `de`, are ignored.

## MCP server

```bash
ki-supply-mcp --install     # registers it in LM Studio (makes a backup, leaves other entries alone)
```

For other clients the server command is `ki-supply-mcp` (stdio). Every terminal command has an MCP tool that does the same job.
`--read-only` turns off the tools that write. Tools that write don't ask for confirmation, but they make a `.kicad_sym` backup first; `restore` brings it back.
If you want a real human confirmation, use your client's tool approval.

## Development

```bash
pip install -e ".[test]"
python -m pytest
```

Pushing a `vX.Y.Z` tag runs the tests, the PyPI release and the ready-made files.

KiCad is a trademark of the KiCad project and the Linux Foundation; this project is not affiliated with them.

## License

[MIT](LICENSE)
