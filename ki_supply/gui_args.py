# -*- coding: utf-8 -*-
"""ki-supply (arayüz) komut satırı argümanları. tkinter içermez, tek başına test edilebilir."""
import argparse
import os

from . import __version__, helptext
from .translate import resolve_lang

MODES = {"auto": "Otomatik", "only-digikey": "Yalnız Digi-Key", "only-mouser": "Yalnız Mouser",
         "only-farnell": "Yalnız Farnell", "only-lcsc": "Yalnız LCSC",
         # eski değerler hata vermesin (kısayol/betik): Otomatik'e çevrilir
         "list": "Otomatik", "mpn": "Otomatik", "mouser": "Otomatik", "digikey": "Otomatik", "farnell": "Otomatik",
         "lcsc": "Otomatik"}


class ArgsError(Exception):
    pass


class _Parser(argparse.ArgumentParser):
    def error(self, message):
        raise ArgsError(message)


def early_lang(argv):
    """--lang değeri (yardım metnini doğru dilde göstermek için); yoksa ortam değişkeni, o da yoksa ''."""
    for i, a in enumerate(argv):
        if a == "--lang" and i + 1 < len(argv):
            return argv[i + 1]
        if a.startswith("--lang="):
            return a.split("=", 1)[1]
    return os.environ.get("KI_SUPPLY_LANG", "")


def build_parser():
    p = _Parser(prog="ki-supply", add_help=False)
    p.add_argument("--lang", choices=("tr", "en", "de"))
    p.add_argument("--config-dir")
    p.add_argument("--library")
    p.add_argument("--footprint-library")
    p.add_argument("--models-dir")
    p.add_argument("--part")
    p.add_argument("--mode", choices=sorted(MODES))
    p.add_argument("--bom")
    p.add_argument("--column")
    p.add_argument("--window", action="store_true")
    p.add_argument("--version", action="store_true")
    p.add_argument("-h", "--help", action="store_true")
    return p


def parse(argv, config_path=""):
    """Dönüş: (argümanlar, gösterilecek metin | None). Metin doluysa (yardım/sürüm) program açılmadan çıkılır."""
    lang = early_lang(argv)
    args = build_parser().parse_args(argv)
    if args.help:
        return args, helptext.pick(helptext.GUI_HELP, resolve_lang(lang)).format(version=__version__, config=config_path)
    if args.version:
        return args, f"ki-supply {__version__}"
    if args.mode and not args.part:
        raise ArgsError("--mode yalnız --part ile birlikte kullanılır.")
    if args.column and not args.bom:
        raise ArgsError("--column yalnız --bom ile birlikte kullanılır.")
    return args, None


def overrides(args):
    """Çekirdek ayarına bu oturum için uygulanacak değerler."""
    return {"lang": args.lang, "library": args.library, "pretty_dir": args.footprint_library,
            "model_dir": args.models_dir}
