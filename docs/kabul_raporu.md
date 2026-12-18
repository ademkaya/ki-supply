# Kabul raporu (28.11.2026)

Ortam: Linux bulut kutusu. Distribütör siteleri (Mouser, Digi-Key, Farnell, LCSC) bu kutuda ağ kuralıyla engelli, Windows, LM Studio ve yerel model yok. Aşağıda yalnızca gerçekten yapılan testler "yapıldı" olarak işaretli.

| # | Kriter | Durum | Nasıl test edildi / ne eksik |
| --- | --- | --- | --- |
| 1 | Temiz Windows ve Linux'ta `uv tool install ki-supply` + `ki-supply-mcp --install` sonrası LM Studio aracı görüyor | **Yapılmadı** | PyPI'da paket yok (ilk yayın Adem onayı bekliyor), LM Studio ve temiz Windows yok. Yapılan: MCP istemcisiyle (Python `mcp.Client`, bellek içi) 5 aracın listelenmesi; derlenen Linux `ki-supply-mcp` dosyasıyla ham stdio el sıkışması ve araç listesi; `--install` birim testleri (mevcut kayıt korunuyor, yedek alınıyor, bozuk JSON'a dokunulmuyor) |
| 2 | `pip install ki-supply` ile arayüz V7.11 ile aynı davranıyor | **Kısmen** | `pip install -e .` ile kurulum, Linux'ta xvfb altında arayüz açılıyor, 22 alan geliyor, `save()` akışı (yazma, ikinci kayıtta çakışma) çalıştı. V7.11 ile yan yana karşılaştırma yapılmadı; kod mekanik taşındı, kayıt akışı aynı metinden `SaveFlow`'a alındı. Windows denenmedi |
| 3 | Releases dosyaları Python'suz makinede açılıyor ve parça ekleyebiliyor | **Kısmen** | Linux `ki-supply-mcp` (PyInstaller, 1 dosya) derlendi ve çalıştı. Linux arayüz dosyası bu kutuda açılmadı: uv'nin Python'unun Tcl 9.0 kitaplığı pakete girmedi (kutuya özgü; GitHub'da `setup-python` kullanılıyor). `release.yml` bu yüzden duman testi içeriyor ve PyPI yayını bunun geçmesine bağlı. Windows derlemesi hiç denenmedi. Parça ekleme hazır dosyadan denenmedi (ağ yok) |
| 4 | Yerel modelle bul → önizle → onayla → yaz, yazmadan önce yedek | **Kısmen** | Model ve ağ yok. Birim testleriyle (sahte LCSC verisi): `preview_add` hiçbir dosya yazmıyor; `add_part` `confirm=true` olmadan reddediyor; ikinci parçada `.bak` yedeği alınıyor; aynı parça tekrar eklenmiyor; kütüphane yolu kısıtlı |
| 5 | Depoda API anahtarı yok | **Yapıldı** | `test/test_repo_hygiene.py` (izlenen dosyalarda dolu anahtar alanı yok, `ayar.json` izlenmiyor); `.gitignore`; yalnız `ayar.example.json` (boş) |
| 6 | Raporlama | Bu belge | |

## Çalıştırılan testler
`python -m pytest`: 19 test geçti (S-ifade, 22 alan sırası, `build_values`, `save_to_library` yeni/ekle/güncelle + yedek, ayar yolu/taşınabilir mod/eski ayarın taşınması, MCP servis işlevleri, LM Studio kaydı, depo temizliği).

## Adem'in makinesinde yapılması gerekenler
1. API anahtarlarıyla gerçek bir parça: arayüzde ve `ki-supply-mcp` üzerinden (`search_part`, `preview_add`).
2. Windows'ta `pip install -e .` ya da ilk yayından sonra `uv tool install ki-supply`; `ki-supply-mcp --install`; LM Studio'da aracı gör.
3. GitHub Actions'ta `test.yml` ve (etiket atılınca) `release.yml` ilk kez çalışacak; hata çıkarsa buradan düzeltilir.

## Açık sorular (durum)
- Lisans: MIT (Adem kararı). Kapandı.
- Distribütör API koşulları: kontrol edilmedi (bu kutudan siteler açılmıyor). README her kullanıcının kendi anahtarını kullanmasını söylüyor.
- KiCad açıkken `.kicad_sym` yazımı: test edilmedi (KiCad yok). README yazıya sonra kütüphaneyi yeniden yüklemeyi hatırlatıyor.
- KiCad yolları: ayar dosyası makine başına; Adem teyidi bekliyor.
- VRAM: bilinmiyor.
