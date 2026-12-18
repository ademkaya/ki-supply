# ki-supply – Devir Belgesi (MCP sunucusu ve GitHub paketi)

Nov 28, 2026 · @Adem

KiCad Parça Ekleyici V7.11, `ki-supply` adıyla bir Python paketine dönüştürülecek: masaüstü arayüzü + MCP sunucusu, `pip`/`uv` ile kurulum ve GitHub Releases'te Windows ve Linux için hazır dosya. Bu belge, 28.11.2026 tarihli eski devir belgesinin ("KiCad Parça Ekleyici – MCP Sunucusu ve Yerel Model Kurulumu") yerine geçer. Hedef okuyucu: işi devralacak Claude Code.

## 1. Çalışma şekli

Adem işe fazla karışmak istemiyor. Claude Code işi kendisi yürütür ve kararlarını gerekçesiyle `docs/` klasörüne yazar.

| Kural | Ayrıntı | Etki |
| --- | --- | --- |
| Onay gereken adımlar | PyPI'a ilk yayın, deponun herkese açılması, ücretli hizmetler, geri dönüşü olmayan silme işlemleri | Bunların dışında sormadan ilerle |
| Esas kaynak | `docs/` altındaki özet md (`kicad_parca_ekleyici_ozet.md`); çelişki olursa özet md'deki karar geçerlidir | Program davranışı V7.11'deki gibi kalır |
| Başlangıç kodu | `kicad_parca_ekleyici_V7_11.pyw` (\~7800 satır). Eski belgede V7.0 yazıyordu, bu yanlıştı | Bölme işlemi V7.11'den yapılır |
| Dil ve rapor | Türkçe, kısa. Büyük kod sohbete yapıştırılmaz, depoya yazılır |  |
| İlk iş | Bu belgeye göre `CLAUDE.md` dosyasını oluştur | Sonraki oturumlar bağlamı oradan alır |

## 2. Ad ve kimlik

| Öğe | Değer | Not |
| --- | --- | --- |
| Proje / PyPI adı | `ki-supply` | Tire bilerek konuldu: "Ki" (KiCad) ile "supply" ayrı okunsun. Adem PyPI'da adın boş olduğunu kontrol etti (28.11.2026) |
| GitHub deposu | `ki-supply` |  |
| Python paketi (klasör) | `ki_supply/` |  |
| Arayüz komutu | `ki-supply` | `[project.gui-scripts]`: Windows'ta konsolsuz açılır |
| MCP sunucusu komutu | `ki-supply-mcp` | `[project.scripts]`; `--install` seçeneği LM Studio kaydını ekler |
| Ad hakkı | PyPI'da ad ancak ilk yayınla alınır. "Pending publisher" kaydı adı ayırmaz, başkası önce yayınlarsa kayıt geçersiz olur (PyPI resmî belgesi) | İlk sürüm makul bir sürede yayınlanmalı |
| Marka | "KiCad" adı Linux Foundation'a kayıtlı bir marka; proje adında kullanılmadı | README'de "KiCad için" demek yeterli |

## 3. Amaç ve kullanıcı şartları

- Program, parça numarasıyla Mouser, Digi-Key, Farnell ve LCSC'den veri çekip parçayı KiCad sembol kütüphanesine 22 alanlı yapıyla ekler (ayrıntılar özet md'de). Bu iş, aynı işlevi bir MCP sunucusu olarak da sunar. Böylece Claude, LM Studio ve Goose gibi MCP destekleyen her yapay zeka aracı kullanabilir.
- Kurulum tek başına çalışmalı ve az uğraş gerektirmeli. Yerel bir modelle (ör. Qwen, LM Studio) de kullanılabilmeli. Distribütör aramaları için internet yine gerekir.
- İşletim sistemleri: Windows ve Linux.

| Kullanıcı türü | Kurulum | Etki |
| --- | --- | --- |
| Python'u olan | `pip install ki-supply` | README'de ilk sırada |
| Python'u olmayan | `uv tool install ki-supply`: uv Python'u kendisi indirir ve paketi ayrı bir ortama kurar | Güncelleme: `uv tool upgrade ki-supply` |
| Komut satırı kullanmayan | GitHub Releases'ten kendi işletim sistemine uygun hazır dosyayı indirir | Bölüm 6 |

## 4. Mimari kararlar

| Karar | Seçim | Gerekçe | Etki |
| --- | --- | --- | --- |
| Bölme | `core.py` (arama, ekleme, bakım mantığı; arayüzsüz), `gui.py` (tkinter arayüzü), `server.py` (MCP sunucusu + `--install`) | Arayüz ve MCP aynı mantığı kullanır | Mantığın arayüzden ayrılıp ayrılamayacağı doğrulanmadı; gerekirse önce yeniden yapılandır |
| MCP SDK | Resmî Python MCP SDK'sı | Kod Python | Güncel sürümü ve kullanım şeklini kurmadan önce kontrol et |
| Ayar ve anahtarlar | Ayar dosyası, hata kaydı ve şablon klasörü programın yanından kullanıcı klasörüne taşınır (Windows'ta AppData, Linux'ta `~/.config`; ör. `platformdirs`). Arayüz ve MCP sunucusu aynı ayar dosyasını okur. API anahtarları bu tek dosyada tutulur: kullanıcı elle yazar ya da arayüzde girilenler oraya kaydedilir. Taşınabilir mod: programın yanında ayar dosyası varsa o kullanılır, yoksa kullanıcı klasöründeki. Böylece anahtarlar yalnız o bilgisayarda ya da o kopyada kalır (Adem kararı, 28.11.2026) | Kurulan paketin klasörü yazılabilir değil. Tek anahtar yeri çift bakımı önler. Eski belgedeki ayrı `.env` kararı bununla değişti | Eski ayar dosyası ilk açılışta bulunursa taşınmalı. Anahtarlar MCP aracına parametre olarak geçmez, `mcp.json` dosyasına yazılmaz |
| Depo güvenliği | Ayar dosyası ve anahtarlar asla depoya girmez; `.gitignore` + örnek ayar dosyası (değerler boş) | Anahtar sızmasın |  |
| Yazma güvenliği | Ekleme iki adımlı: önce önizleme, onaydan sonra yazma; yazmadan önce `.kicad_sym` dosyasının yedeği alınır | Yerel modeller yanlış parça seçebilir | Geri alma mümkün |
| Yollar | `pathlib`; kodda sabit `C:/` ya da `/` yolu yok | Windows ve Linux |  |

## 5. MCP araçları (taslak)

Adlar öneridir. V7.11'deki fonksiyonlarla eşleştir; eksik işlev varsa Adem'e sor.

| Araç | Girdi | Çıktı | Yazar mı? |
| --- | --- | --- | --- |
| `search_part` | `mpn` (parça numarası), isteğe bağlı `distributor` | Eşleşen parçalar: üretici, açıklama, kılıf, stok, datasheet bağlantısı | Hayır |
| `get_part` | `mpn`, `distributor` | Tek parçanın 22 alanı (kütüphaneye yazılacak hâliyle) | Hayır |
| `list_libraries` | — | Ayarlardaki sembol ve footprint kütüphaneleri, 3D klasörü | Hayır |
| `preview_add` | `mpn`, `library` | Eklenecek sembolün ve alanların önizlemesi + çakışma uyarısı | Hayır |
| `add_part` | `mpn`, `library`, `confirm: true` | Sonuç ve yedek dosyanın yolu | **Evet** |

Kurallar: araç açıklamaları kısa olmalı (yerel modellerin bağlam penceresi küçük). `confirm` true değilse `add_part` hiçbir şey yazmaz. Her hata modelin anlayacağı tek cümleyle döner. Kayıt sırasında açılan pencereler (footprint karşılaştırma, courtyard) MCP'de açılmaz: önizlemede bilgi olarak döner, varsayılan seçim uygulanır.

## 6. Paketleme ve yayın

| Konu | Karar | Etki |
| --- | --- | --- |
| PyPI | GitHub Actions: sürüm etiketi (`v1.0.0`) atılınca testler çalışır, paket PyPI'a yüklenir. Trusted publishing kullanılır, şifre ya da token gerekmez | İlk yayından önce Adem'den onay al; PyPI hesabını ve pending publisher kaydını Adem açar |
| Hazır dosyalar | PyInstaller; Actions'ta Windows ve Linux için ayrı işler (matrix) | PyInstaller çapraz derleme yapmaz, her işletim sistemi kendi makinesinde derlenir |
| Hazır dosyadaki paketler | requests, openpyxl, Pillow, JLC2KiCadLib, shapely dosyanın içine gömülür. Programın eksik paketi çalışırken kurma özelliği (`ensure_package`, `PKG_DIR`) hazır dosyada kapatılır | Hazır dosyada pip yok; bu özellik orada çalışmaz |
| İsteğe bağlı OpenCascade | `cadquery-ocp` hazır dosyaya konmaz, isteğe bağlı bağımlılık (extra) olur | Dosya boyutu çok büyür |
| İmzasız exe | Windows SmartScreen uyarı verebilir | README'de belirt |
| Pip ve uv kurulumu | Eksik paket penceresi pip/uv kurulumunda da gereksizleşir, çünkü bağımlılıklar `pyproject.toml` dosyasından gelir | Yalnız `.pyw` olarak çalıştırmada kalabilir |

## 7. Klasör yapısı

```
ki-supply/
  CLAUDE.md                  ← oturum bağlamı, bu belgeden üretilir
  README.md                  ← kurulum (pip, uv, Releases), kullanım
  LICENSE
  pyproject.toml             ← bağımlılıklar, gui-scripts + scripts
  uv.lock
  pytest.ini
  .gitignore                 ← ayar dosyası, .env, derleme çıktıları
  ayar.example.json          ← anahtar adları, değerler boş
  docs/
    devir_belgesi.md         ← bu belge
    kicad_parca_ekleyici_ozet.md
    eski/kicad_parca_ekleyici_V7_11.pyw   ← bölme bitince silinebilir (Git geçmişinde kalır)
  ki_supply/
    __init__.py
    core.py
    gui.py
    server.py
    sembol_sablonlari/       ← yedek çizim şablonları
  test/
  .github/workflows/
    test.yml
    release.yml
```

## 8. LM Studio ve MCP kaydı

- `ki-supply-mcp --install`, LM Studio'nun `mcp.json` dosyasını bulur, yedeğini alır ve mevcut kayıtları koruyarak `ki-supply` kaydını ekler. Yol: Windows'ta `%USERPROFILE%\.lmstudio\mcp.json`, Linux'ta `~/.lmstudio/mcp.json`. Dosya bulunamazsa uygulama içi düzenleyiciyi (Program sekmesi → Install → Edit mcp.json) kullanmayı söyler.
- LM Studio'da MCP desteği 0.3.17 sürümünden beri var. Adem'in Windows bilgisayarında LM Studio kurulu ve bir model indirilmiş; Linux'ta durum bilinmiyor.
- Model, araç çağırmayı desteklemeli. Q2/Q3 gibi aşırı sıkıştırılmış modeller hata yapar; bağlam uzunluğu artırılmalı.
- LM Studio her araç çağrısında onay penceresi gösterir. Bu, `add_part` için ikinci bir güvenlik katmanıdır.

## 9. Kabul kriterleri

1. Temiz bir Windows'ta ve temiz bir Linux'ta (ör. Ubuntu): `uv tool install ki-supply` ve `ki-supply-mcp --install` sonrasında LM Studio aracı görüyor.
2. `pip install ki-supply` ile kurulumda `ki-supply` arayüzü V7.11 ile aynı davranıyor.
3. Releases'teki Windows ve Linux dosyaları Python kurulu olmayan bir makinede açılıyor ve parça ekleyebiliyor.
4. Yerel modelle "şu parça numarasını bul ve kütüphaneye ekle" isteği önizleme, onay ve yazma adımlarıyla çalışıyor; yazmadan önce yedek alınıyor.
5. Depoda hiçbir API anahtarı yok.
6. Her kriter için nasıl test edildiği kısaca raporlanır.

## 10. Açık sorular

- Lisans: JLC2KiCadLib MIT lisanslı. ki-supply'ın lisansı ne olacak? Adem'e sor.
- Distribütörlerin API kullanım koşulları, programın başkalarıyla paylaşılmasına izin veriyor mu? Paylaşılacaksa her kullanıcı kendi anahtarını kullanmalı (kontrol edilmedi). LCSC uç noktaları resmî değil.
- KiCad açıkken `.kicad_sym` dosyasına yazılırsa KiCad değişikliği görüyor mu, yoksa kendi kopyasıyla üzerine mi yazıyor? Test edilmeli.
- Windows ve Linux'ta KiCad kütüphane yolları farklı. Her makinenin kendi ayar dosyası olması öneriliyor; Adem'e teyit ettir.
- Bilgisayarın ekran kartı belleği (VRAM) bilinmiyor; yerel model boyutunu belirler.
