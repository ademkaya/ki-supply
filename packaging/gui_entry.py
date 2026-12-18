import multiprocessing

from ki_supply.launch import gui_main

if __name__ == "__main__":
    multiprocessing.freeze_support()          # tek dosyalık sürümde alt işlemler programı yeniden açmasın
    gui_main()
