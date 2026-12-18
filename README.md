# ki-supply

Parça numarasından Mouser, Digi-Key, Farnell ve LCSC verisini çeker, parçayı KiCad sembol kütüphanesine ekler.
Üç yüzü var: **tarayıcı arayüzü**, **terminal komutu** ve **MCP sunucusu** (Claude, LM Studio gibi yapay zeka araçları için).
Windows ve Linux, Python 3.10 ve üstü.

## Kurulum

```bash
pip install ki-supply
```

Python'unuz yoksa [uv](https://docs.astral.sh/uv/) kurup `uv tool install ki-supply` yazın. Hazır Windows ve Linux dosyaları
[Releases](https://github.com/ademkaya/ki-supply/releases) sayfasında (imzasızdır; SmartScreen uyarı verebilir).

## Kullanım

| Komut | Ne yapar |
| --- | --- |
| `ki-supply` | Arayüzü tarayıcıda açar. `--window` ile kendi penceresinde açılır (`pip install "ki-supply[window]"`) |
| `ki-supply-cli` | Terminalden aynı işler (`ki-supply-cli help`) |
| `ki-supply-mcp` | MCP sunucusu (`ki-supply-mcp --help`) |

Hepsinde `--help` vardır. Yararlı seçenekler: `--lang tr|en|de`, `--config-dir KLASÖR` (ayrı profil), `--library DOSYA` (yalnız o oturum için).
`ki-supply --part NUMARA` açılır açılmaz o parçayı arar. `ki-supply-cli doctor` kurulumu denetler.

## Ayarlar ve API anahtarları

Ayarlar tek dosyada durur, üç yüz de aynı dosyayı okur: Windows'ta `%LOCALAPPDATA%\ki-supply\ayar.json`, Linux'ta `~/.config/ki-supply/ayar.json`.
Yolu görmek için `ki-supply-mcp --config`, örnek dosya için [`ayar.example.json`](ayar.example.json). Anahtarlar arayüzde Ayarlar'dan girilir.
**Düz metin saklanır**, yalnız o bilgisayarda kalır. MCP araçlarına parametre olarak geçmez.

Mouser, Digi-Key ve Farnell için kendi API anahtarınızı almalısınız. LCSC için gerekmez; uç noktaları resmî değildir, haber verilmeden değişebilir.

## MCP sunucusu

```bash
ki-supply-mcp --install     # LM Studio'ya kaydeder (yedek alır, diğer kayıtlara dokunmaz)
```

Diğer istemciler için sunucu komutu `ki-supply-mcp` (stdio). Her terminal komutunun aynı işi yapan bir MCP aracı vardır.
`--read-only` yazan araçları kapatır. Yazan araçlar onay istemez ama yazmadan önce `.kicad_sym` yedeği alır; `restore` geri alır.
Gerçek insan onayı için istemcinin araç onayını kullanın.

## Geliştirme

```bash
pip install -e ".[test]"
python -m pytest
```

Karar ve plan notları [`docs/`](docs) içinde. `vX.Y.Z` etiketi atılınca testler, PyPI yayını ve hazır dosyalar çalışır.

KiCad, KiCad projesinin ve Linux Foundation'ın markasıdır; bu proje onlarla bağlantılı değildir.

## Lisans

[MIT](LICENSE)
