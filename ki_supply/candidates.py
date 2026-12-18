# -*- coding: utf-8 -*-
"""Ürün seçim penceresinin veri modeli (arayüzsüz, test edilebilir). Tek pencere, dört kaynak: Digi-Key, Mouser, Farnell, LCSC.
Her kaynağın son listesi KENDİ durumunda saklanır; satır seçimi (`pick`) o kaynağın durumundan yapılır ve seçimin kaynağı satırın
kendisinden gelir (menünün o anki değerinden ya da son kaydedilenden değil): bir kaynağın listesi başkasına karışmaz."""
from . import core

KEYS = ("digikey", "mouser", "farnell", "lcsc", "tme")
LABELS = {"digikey": "Digi-Key", "mouser": "Mouser", "farnell": "Farnell", "lcsc": "LCSC", "tme": "TME"}
_OK = {"digikey": "dk_ok", "mouser": "mouser_ok", "farnell": "farnell_ok", "lcsc": "lcsc_ok", "tme": "tme_ok"}
SHORT = {"digikey": "dk", "mouser": "mouser", "farnell": "farnell", "lcsc": "lcsc", "tme": "tme"}       # core'daki kısa adlar (only, part_image_urls)


def available_keys(api):
    """Bilgisi girilmiş (kullanılabilir) kaynaklar, KEYS sırasıyla."""
    return [k for k in KEYS if getattr(api, _OK[k], lambda: False)()]


def _first_key(key, p):
    """Aynı ürünü yinelemeden ayırt eden anahtar (daha fazla yüklerken tekrarları atmak için)."""
    c = core
    if key == "digikey":
        return c.norm(p.get("ManufacturerProductNumber")) + "|" + c.dk_manufacturer(p)
    if key == "mouser":
        return c.clean(p.get("MouserPartNumber")) + "|" + c.clean(p.get("ManufacturerPartNumber"))
    if key == "farnell":
        return c.clean(p.get("sku"))
    if key == "tme":
        return c.clean(p.get("symbol"))
    return c.clean(p.get("productCode"))


def search_page(api, key, query):
    """Bir kaynakta metin araması: (ürünler, toplam, daha_fazla_yükleyici | None, ek bilgi). Tam eşleşenler başta; Digi-Key stoğa göre
    sıralı gelir (ek bilgi 'sorted': sıralamayı Digi-Key mi yaptı); Mouser'da satılmayan kayıtlar elenir."""
    c = core
    if key == "digikey":
        prods, total, srt, _exact = core.dk_list_with_exact(api, query)
        got = {"n": len(prods)}

        def more():
            new, _t, _s, _e = core.dk_list_with_exact(api, query, got["n"])
            got["n"] += len(new)
            return new
        return prods, total, more, {"sorted": srt}
    if key == "mouser":
        parts = [p for p in api.mouser_search(query) if c.mouser_orderable(p)]
        return (c._exact_first(parts, query, ("MouserPartNumber", "ManufacturerPartNumber"))[:50], getattr(api, "mouser_total", 0),
                c.mouser_more_loader(api, query), {})
    if key == "farnell":
        prods = api.farnell_search("any:" + query, 0, 50)
        return (c._exact_first(prods, query, ("translatedManufacturerPartNumber", "sku"))[:50], getattr(api, "farnell_total", 0),
                c.farnell_more_loader(api, "any:" + query), {})
    if key == "tme":
        prods = api.tme_search(query)
        return c._exact_first(prods, query, ("symbol",))[:50], getattr(api, "tme_total", 0), c.tme_more_loader(api, query), {}
    prods = api.lcsc_search(query)
    return (c._exact_first(prods, query, ("productModel", "productCode"))[:50], getattr(api, "lcsc_total", 0),
            c.lcsc_more_loader(api, query), {})


def more_loader(api, key, query, have=0):
    """Bir kaynağın sonraki sayfa yükleyicisi (have: şimdiye kadar yüklenen ürün sayısı; yalnız Digi-Key'de kullanılır)."""
    c = core
    if key == "digikey":
        got = {"n": have}

        def more():
            new, _t, _s, _e = core.dk_list_with_exact(api, query, got["n"])
            got["n"] += len(new)
            return new
        return more
    return {"mouser": lambda: c.mouser_more_loader(api, query), "farnell": lambda: c.farnell_more_loader(api, "any:" + query),
            "lcsc": lambda: c.lcsc_more_loader(api, query), "tme": lambda: c.tme_more_loader(api, query)}[key]()


def new_states():
    """Kaynak başına boş durumlar: pencereler arasında paylaşılabilir (Liste görünümü ile 'Yalnız X' pencereleri aynı kayıtları kullanır)."""
    return {k: State(k) for k in KEYS}


class Pick:
    """Seçilen satır: kaynak anahtarı satırın bulunduğu listeden, ürün ham kayıt, ref sipariş numarası (pick/numara kipi için)."""

    def __init__(self, key, product, ref):
        self.key, self.product, self.ref = key, product, ref

    def __repr__(self):
        return f"Pick({self.key}, {self.ref})"


class State:
    def __init__(self, key):
        self.key = key
        self.query = ""
        self.products = []
        self.total = 0
        self.more = None
        self.extra = {}
        self.loaded = False


class CandidateModel:
    """Pencerenin durumu. locked=True: kaynak menüsü kilitli (ana ekranda 'Yalnız X' ile açıldı), değiştirilemez."""

    def __init__(self, api, key="digikey", query="", locked=False, states=None):
        if key not in KEYS:
            raise ValueError(f"bilinmeyen kaynak: {key}")
        self.api, self.key, self.locked = api, key, locked
        self.states = states if states is not None else new_states()
        if query and not self.states[key].loaded:
            self.states[key].query = query

    def available(self, key=None):
        return bool(getattr(self.api, _OK[key or self.key])())

    @property
    def state(self):
        return self.states[self.key]

    def switch(self, key):
        """Kaynağı değiştirir; önceki kaynağın listesi kendi durumunda kalır. Kilitliyse ValueError."""
        if key not in KEYS:
            raise ValueError(f"bilinmeyen kaynak: {key}")
        if self.locked and key != self.key:
            raise ValueError("kaynak kilitli")
        if key != self.key:
            q = self.state.query
            self.key = key
            if not self.state.query:
                self.state.query = q                      # yeni kaynakta ilk açılışta aynı metin önerilir
        return self.state

    def search(self, query):
        """Geçerli kaynakta ara; sonuç yalnız bu kaynağın durumuna yazılır."""
        st = self.state
        prods, total, more, extra = search_page(self.api, st.key, query)
        st.query, st.products, st.total, st.more, st.extra, st.loaded = query, list(prods), total, more, extra, True
        return st

    def load_more(self):
        """Geçerli kaynağın sonraki sayfası (tekrarsız eklenir). Dönüş: eklenen ürün sayısı."""
        st = self.state
        if not st.more:
            return 0
        have = {_first_key(st.key, p) for p in st.products}
        new = [p for p in st.more() if _first_key(st.key, p) not in have]
        if st.key == "mouser":
            new = [p for p in new if core.mouser_orderable(p)]
        st.products.extend(new)
        return len(new)

    def prefill(self, key, query, products, total, extra=None):
        """Dışarıdan gelen ilk sayfayı (örn. otomatik aramanın Digi-Key listesi, seçim akışının Mouser listesi) o kaynağın durumuna koyar;
        'daha fazla' kaldığı yerden sürer. products listesi AYNI nesne olarak saklanır."""
        st = self.states[key]
        st.query, st.products, st.total, st.extra, st.loaded = query, products, total, dict(extra or {}), True
        st.more = more_loader(self.api, key, query, len(products))
        return st

    def prefill_digikey(self, query, items, total, srt=True):
        return self.prefill("digikey", query, list(items), total, {"sorted": srt})

    def infos(self):
        return [core.candidate_info(LABELS[self.key], p) for p in self.state.products]

    def pick(self, index):
        """Geçerli kaynağın listesindeki satırı seç. Seçimin kaynağı bu listenin kaynağıdır (menü değerine bakılmaz)."""
        st = self.state
        p = st.products[index]
        return Pick(st.key, p, core.candidate_info(LABELS[st.key], p)["order"])
