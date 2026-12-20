"""Konsolsuz (pencere uygulaması) Windows derlemesinde, program bir terminalden açıldıysa çıktıyı o terminale bağlar."""
import os
import sys


def attach_parent_console(kernel32=None, opener=open):
    """Başlatan bir terminal varsa ona bağlanır ve stdout/stderr'i oraya yönlendirir (ki-supply --help görünsün).
    Kısayoldan açıldıysa ya da zaten konsol varsa bir şey yapmaz. Bağlandıysa True."""
    if sys.stdout is not None and sys.stderr is not None:
        return False
    if kernel32 is None and os.name != "nt":
        return False
    try:
        if kernel32 is None:
            import ctypes
            kernel32 = ctypes.windll.kernel32
        if not kernel32.AttachConsole(-1):                 # -1: ATTACH_PARENT_PROCESS
            return False
        sys.stdout = opener("CONOUT$", "w", encoding="utf-8", errors="replace")
        sys.stderr = sys.stdout
        return True
    except Exception:  # noqa: BLE001  (konsol bağlanamazsa program yine de çalışmalı)
        return False
