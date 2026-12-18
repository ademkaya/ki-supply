import multiprocessing

import sys

from ki_supply.launch import cli_main

if __name__ == "__main__":
    multiprocessing.freeze_support()          # tek dosyalık sürümde alt işlemler programı yeniden açmasın
    cli_main()
