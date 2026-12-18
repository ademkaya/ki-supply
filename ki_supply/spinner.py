# -*- coding: utf-8 -*-
"""Uzun işlemlerde (arama, ekleme) terminalde dönen gösterge. stderr'e yazar (JSON çıktısı bozulmaz); terminal değilse
(yönlendirme, betik, MCP) hiçbir şey yazmaz. KI_SUPPLY_NO_SPINNER=1 ile kapatılır."""
import os
import sys
import threading
import time

FRAMES = "|/-\\"          # ASCII: eski Windows konsollarında da görünür


class Spinner:
    def __init__(self, text="", stream=None, interval=0.1):
        self.stream = stream or sys.stderr
        self.text = text
        self.interval = interval
        self._stop = threading.Event()
        self._idle = threading.Event()          # duraklatıldı: satır silinmiş, yazılmıyor
        self._lock = threading.Lock()
        self._thread = None
        self._t0 = 0.0
        self._width = 0
        try:
            self.enabled = bool(self.stream.isatty()) and not os.environ.get("KI_SUPPLY_NO_SPINNER")
        except (AttributeError, ValueError):
            self.enabled = False

    def update(self, text):
        self.text = text

    def _clear(self):
        if self._width:
            self.stream.write("\r" + " " * self._width + "\r")
            self.stream.flush()
            self._width = 0

    def _run(self):
        i = 0
        while not self._stop.wait(self.interval):
            if self._idle.is_set():
                continue
            with self._lock:
                if self._idle.is_set() or self._stop.is_set():
                    continue
                line = f"{FRAMES[i % len(FRAMES)]} {self.text} ({int(time.time() - self._t0)} s)"
                self.stream.write("\r" + line.ljust(self._width))
                self.stream.flush()
                self._width = max(self._width, len(line))
            i += 1

    def __enter__(self):
        if self.enabled:
            self._t0 = time.time()
            self._thread = threading.Thread(target=self._run, daemon=True)
            self._thread.start()
        return self

    def __exit__(self, *exc):
        self._stop.set()
        if self._thread:
            self._thread.join(1)
            with self._lock:
                self._clear()
        return False

    def pause(self):
        """Soru sorulurken satırı siler ve yazmayı durdurur."""
        if self.enabled:
            self._idle.set()
            with self._lock:
                self._clear()

    def resume(self):
        self._idle.clear()
