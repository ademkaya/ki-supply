# ki-supply

Bir parça numarası yazarsınız; ki-supply onu tedarikçilerde arar, stok, fiyat ve teknik bilgiyi toplar ve parçayı
KiCad sembol kütüphanenize hazır bir kayıt olarak ekler (sembol, footprint, 3D model, datasheet ve dağıtıcı numaraları).

**Beş kaynak, hepsi isteğe bağlı:** Mouser, Digi-Key, Farnell, TME ve LCSC. Hangisinin API anahtarını girerseniz
yalnız oradan veri çekilir. Anahtarını girmediğiniz kaynak sorgulanmaz, program onsuz da çalışır. LCSC için anahtar gerekmez.

## Neler yapar

- **Parça arama:** Üretici numarasıyla ya da metinle arar. Her kaynaktan stok, birim fiyat kademeleri, yaşam döngüsü ve eşdeğer (muadil) parçaları gösterir.
- **KiCad kütüphanesine ekleme:** Sembolü 22 alanlı düzenle yazar; her dağıtıcının sipariş numarasını, üretici numarasını ve üretici adını ayrı alanlara koyar.
- **Çizimler ve model:** LCSC numarası üzerinden sembol çizimini, footprint'i ve 3D modeli (EasyEDA) indirir.
- **BOM:** Excel BOM dosyasını tarar, kütüphanede olmayan parçaları toplu ekler.
- **Kütüphane bakımı:** Footprint inceleme, eksik bilgileri tamamlama, denetim, yedekten geri yükleme.
- **Üç arayüz:** Tarayıcı, terminal komutu ve MCP sunucusu (Claude, LM Studio gibi yapay zeka araçları için). Türkçe, English, Deutsch.

## Kurulum

```bash
pip install ki-supply
```

Python'unuz yoksa [uv](https://docs.astral.sh/uv/) kurup `uv tool install ki-supply` yazın. Hazır Windows ve Linux dosyaları
[Releases](https://github.com/ademkaya/ki-supply/releases) sayfasında (imzasızdır; Windows SmartScreen uyarı verebilir).
Python 3.10 ve üstü gerekir.

## Başlarken

1. `ki-supply` yazın. Arayüz tarayıcıda açılır (`--window` ile kendi penceresinde: `pip install "ki-supply[window]"`).
2. **Ayarlar**'dan kullanmak istediğiniz kaynakların anahtarlarını girin (aşağıda).
3. Kütüphane klasörünüzü seçin, parça numarasını yazın, **Ara**'ya basın, **Kaydet**'e basın.

| Komut | Ne yapar |
| --- | --- |
| `ki-supply` | Tarayıcı arayüzü |
| `ki-supply-cli` | Aynı işler terminalden (`ki-supply-cli help`) |
| `ki-supply-mcp` | MCP sunucusu (`ki-supply-mcp --help`) |

Hepsinde `--help` vardır. `--lang tr|en|de` dili, `--config-dir KLASÖR` ayrı bir profili, `--library DOSYA` yalnız o oturum için
kütüphaneyi seçer. `ki-supply --part NUMARA` açılır açılmaz o parçayı arar. `ki-supply-cli doctor` kurulumu denetler.

## Kaynaklar ve API anahtarları

| Kaynak | Anahtar | Ayar adları |
| --- | --- | --- |
| Mouser | API anahtarı | `mouser_key` |
| Digi-Key | Client ID ve secret | `dk_id`, `dk_secret` |
| Farnell | API anahtarı | `farnell_key` |
| TME | Token ve secret | `tme_token`, `tme_secret` |
| LCSC | Gerekmez (Ayarlar'dan kapatılabilir) | `lcsc_enabled` |

Anahtarları kendi hesabınızdan siz alırsınız; hizmet koşulları için ilgili sitenin kurallarına bakın. LCSC uç noktaları resmî değildir,
haber verilmeden değişebilir. Kaynak sırası (adı hangi kaynaktan alınsın, hangisi önce gelsin) Ayarlar'da değiştirilir.

Ayarlar tek dosyada durur, üç arayüz de aynı dosyayı okur: Windows'ta `%LOCALAPPDATA%\ki-supply\ayar.json`, Linux'ta
`~/.config/ki-supply/ayar.json`. Yolu görmek için `ki-supply-mcp --config`, örnek için [`ayar.example.json`](ayar.example.json).
Anahtarlar **düz metin saklanır**, yalnız o bilgisayarda kalır; MCP araçlarına parametre olarak geçmez.

## MCP sunucusu

```bash
ki-supply-mcp --install     # LM Studio'ya kaydeder (yedek alır, diğer kayıtlara dokunmaz)
```

Diğer istemciler için sunucu komutu `ki-supply-mcp` (stdio). Her terminal komutunun aynı işi yapan bir MCP aracı vardır.
`--read-only` yazan araçları kapatır. Yazan araçlar onay istemez ama yazmadan önce `.kicad_sym` yedeği alır; `restore` geri yükler.
Gerçek bir insan onayı istiyorsanız istemcinin araç onayını kullanın.

## Geliştirme

```bash
pip install -e ".[test]"
python -m pytest
```

Karar ve plan notları [`docs/`](docs) içinde. `vX.Y.Z` etiketi atılınca testler, PyPI yayını ve hazır dosyalar çalışır.

KiCad, KiCad projesinin ve Linux Foundation'ın markasıdır; bu proje onlarla bağlantılı değildir.

## Lisans

[MIT](LICENSE)
