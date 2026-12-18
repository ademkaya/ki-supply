# -*- coding: utf-8 -*-
"""Giriş noktaları. `ki-supply` tarayıcı arayüzünü açar (--window: kendi penceresinde); masaüstü (tkinter) arayüzü açılmaz. --config-dir, çekirdek modül içe aktarılmadan önce işlenir (ayar yolları içe aktarmada belirlenir)."""
import os
import sys


def early_config_dir(argv):
    """argv içinde --config-dir varsa KI_SUPPLY_CONFIG_DIR olarak ayarlar."""
    for i, a in enumerate(argv):
        if a == "--config-dir" and i + 1 < len(argv):
            os.environ["KI_SUPPLY_CONFIG_DIR"] = argv[i + 1]
        elif a.startswith("--config-dir="):
            os.environ["KI_SUPPLY_CONFIG_DIR"] = a.split("=", 1)[1]


def gui_main():
    argv = sys.argv[1:]
    early_config_dir(argv)
    from . import core, gui_args
    from .emit import emit
    try:
        _args, text = gui_args.parse(argv, core.CONFIG_PATH)
    except gui_args.ArgsError as e:
        emit(f"ki-supply: {e}\n\nYardım / help: ki-supply --help")
        sys.exit(2)
    if text:                                   # --help / --version: pencere ve tkinter gerekmez
        emit(text)
        return
    ov = {k: v for k, v in gui_args.overrides(_args).items() if v}      # --lang, --library ... yalnız bu oturum için
    if not ov.get("lang") and os.environ.get("KI_SUPPLY_LANG") in ("tr", "en", "de"):
        ov["lang"] = os.environ["KI_SUPPLY_LANG"]
    core.OVERRIDES.update(ov)
    if _args.bom or _args.column:
        emit("ki-supply: --bom ve --column tarayıcı arayüzünde yok; BOM'u sayfadaki BOM penceresinden aç. / "
             "not available in the browser UI; open the BOM from the BOM window.")
    from . import webapp                       # tarayıcı arayüzü; tkinter gerekmez. --window: kendi penceresi (pywebview)
    webapp.main(argv)


def mcp_main():
    early_config_dir(sys.argv[1:])
    from .server import main
    sys.exit(main())


def cli_main():
    early_config_dir(sys.argv[1:])
    from .cli import main
    sys.exit(main())
