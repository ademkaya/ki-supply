import multiprocessing
import traceback

from ki_supply import core
from ki_supply.console import attach_parent_console
from ki_supply.launch import gui_main

if __name__ == "__main__":
    multiprocessing.freeze_support()          # tek dosyalık sürümde alt işlemler programı yeniden açmasın
    attach_parent_console()                   # konsolsuz derleme: terminalden açıldıysa çıktı (--help) o terminale gider
    try:
        gui_main()
    except Exception:                         # konsol yok, hata kimseye görünmez: hata.log'a yazılır
        core.log_error("ki-supply çöktü:\n" + traceback.format_exc())
        raise
