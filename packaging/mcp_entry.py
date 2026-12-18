import multiprocessing

from ki_supply.launch import mcp_main

if __name__ == "__main__":
    multiprocessing.freeze_support()          # tek dosyalık sürümde alt işlemler programı yeniden açmasın
    mcp_main()
