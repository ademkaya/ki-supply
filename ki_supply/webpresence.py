# -*- coding: utf-8 -*-
"""Açık tarayıcı sayfalarını izler; hepsi kapanınca programın (konsol penceresinin) de kapanmasını sağlar."""
import threading
import time


class Presence:
    """Sayfalar açılınca `opened`, düzenli aralıkla `ping`, kapanırken `closed` bildirir.

    - Hiçbir sayfa hiç bağlanmadıysa sunucu beklemeye devam eder (tarayıcı geç açılabilir).
    - Son sayfa kapanınca `grace` saniye beklenir: sayfa yenilenirse yenisi bu sürede açılır.
    - Sayfa kapanış bildirimi göndermeden kaybolursa (tarayıcı çöktü, işlem öldürüldü) `stale` saniye
      ping gelmeyen sayfa kapalı sayılır. Bilgisayar uyku modundan dönünce sayfalara ping atmaları için
      süre tanınır (uyku, kayıp sayfa sayılmaz).
    """

    SLEEP_GAP = 30.0                                   # iki izleme arası bu kadar uzunsa bilgisayar uyumuştur

    def __init__(self, grace=6.0, stale=180.0, clock=time.monotonic):
        self.grace, self.stale, self.clock = grace, stale, clock
        self.pages = {}                                # sayfa kimliği -> son görülme
        self.ever = False
        self.empty_since = None
        self.last_tick = clock()
        self.lock = threading.Lock()

    def opened(self, page):
        with self.lock:
            self.pages[page] = self.clock()
            self.ever, self.empty_since = True, None

    def ping(self, page):
        with self.lock:
            self.pages[page] = self.clock()
            self.ever, self.empty_since = True, None

    def closed(self, page):
        with self.lock:
            self.pages.pop(page, None)
            if not self.pages and self.empty_since is None:
                self.empty_since = self.clock()

    def tick(self):
        """İzleme döngüsü her saniye çağırır: uyku sonrası sayfalara yeniden süre verir."""
        with self.lock:
            now = self.clock()
            if now - self.last_tick > self.SLEEP_GAP:
                for page in self.pages:
                    self.pages[page] = now
            self.last_tick = now

    def should_exit(self):
        with self.lock:
            if not self.ever:
                return False
            now = self.clock()
            for page in [p for p, seen in self.pages.items() if now - seen > self.stale]:
                del self.pages[page]
            if self.pages:
                return False
            if self.empty_since is None:
                self.empty_since = now
            return now - self.empty_since >= self.grace
