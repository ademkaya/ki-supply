"""Çok çekirdekli hesap: ağır footprint işleri ayrı İŞLEMLERDE yapılır (iş parçacığı Python kilidi yüzünden hızlandırmıyor).

Arayüz, terminal ve MCP aynı havuzu kullanır. Her işletim sisteminde 'spawn' ile başlatılır; alt işlemler hiçbir çıktı yazmaz
(MCP'nin stdio bağlantısı bozulmasın). Kapatmak için KI_SUPPLY_WORKERS=1. Havuz kurulamazsa ya da bozulursa sessizce tek
çekirdeğe dönülür. Bu modül yalnız standart kütüphaneyi içe aktarır (alt işlemler hızlı açılsın)."""
import atexit
import multiprocessing
import os
import sys
import threading
import warnings
from concurrent.futures import ProcessPoolExecutor

MAX_WORKERS = 8
TIMEOUT = 180                      # saniye: bundan uzun süren iş için tek çekirdeğe dönülür
IDLE_SECONDS = 300                 # bu kadar süre iş istenmezse alt işlemler kapatılır (bellek bırakılır)
_lock = threading.Lock()
_pool = None
_broken = False
_idle = None


def workers():
    """Kullanılacak işlem sayısı; 1 = paralel yok."""
    if _broken or multiprocessing.parent_process() is not None:        # alt işlem yeni havuz açmaz
        return 1
    try:
        return max(1, min(32, int(os.environ["KI_SUPPLY_WORKERS"])))
    except (KeyError, ValueError):
        cpus = os.cpu_count() or 1
        return min(MAX_WORKERS, cpus - 2) if cpus >= 4 else 1


def _init(paths):
    for p in paths:
        if p not in sys.path:
            sys.path.append(p)                     # sonradan kurulan paketler (python_paketleri) de bulunsun
    try:
        null = os.open(os.devnull, os.O_WRONLY)
        os.dup2(null, 1)
        os.dup2(null, 2)
        sys.stdout = sys.stderr = open(os.devnull, "w")
    except OSError:
        pass
    warnings.filterwarnings("ignore")


def get():
    """Ortak havuz (ilk istekte kurulur) ya da None."""
    global _pool, _broken
    n = workers()
    if n <= 1:
        return None
    with _lock:
        if _pool is None:
            try:
                _pool = ProcessPoolExecutor(n, mp_context=multiprocessing.get_context("spawn"), initializer=_init,
                                            initargs=(list(sys.path),))
            except (OSError, ValueError, ImportError):
                _broken = True
        _restart_idle_timer()
        return _pool


def _restart_idle_timer():
    global _idle
    if _idle is not None:
        _idle.cancel()
    _idle = threading.Timer(IDLE_SECONDS, shutdown)
    _idle.daemon = True
    _idle.start()


def fail():
    """Havuz kullanılamıyor: kapat ve bu oturumda tek çekirdekle devam et."""
    global _broken
    _broken = True
    shutdown()


def shutdown():
    global _pool, _idle
    with _lock:
        pool, _pool = _pool, None
        if _idle is not None:
            _idle.cancel()
            _idle = None
    if pool is not None:
        pool.shutdown(wait=False, cancel_futures=True)


atexit.register(shutdown)


def union_faces(faces):
    """Alt işlem işi: yüz çokgenlerinin birleşimi."""
    import shapely
    from shapely.geometry import Polygon
    polys = [p if p.is_valid else p.buffer(0) for p in map(Polygon, faces)]
    return shapely.union_all([p for p in polys if p.area > 1e-9])
