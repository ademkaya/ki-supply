"""ki-supply: KiCad için parça ekleyici (arayüz + MCP sunucusu)."""
__version__ = "1.3.0"

# shapely ile gelen numpy her işlemde çekirdek başına tampon ayırır (işlem başına ~450 MB taahhüt); burada o hesaplar
# kullanılmıyor. numpy yüklenmeden ayarlanmalı; kullanıcının kendi değeri korunur. Alt işlemler de devralır.
import os as _os

_os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")
