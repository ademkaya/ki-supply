# CLI komut seti (04.12.2026, Adem kararı: "AI_Ajan_Komut_Inceleme_ve_Tavsiyeler.xlsx" dosyasındaki gibi)

`ki-supply-cli help` yalnız Excel'deki komutları ve `doctor`'u gösterir (5 grup). Listede olmayan komutlar
yardımdan çıkarıldı ama çalışmaya devam eder (betikler ve MCP araç eşitliği için): pick, part, find, add-distributors,
add-distributor, fetch, remove-distributor, verify, restore, footprints, libraries, use, set/get-default-library-path,
set/get/remove-local-library-path, config, shortcut, check-update, i18n-check.

| Komut | Not | MCP |
|---|---|---|
| `search "<arama>" [--distributor <ad\|auto>]` | --distributor verilmezse terminalde ok tuşlu mod menüsü: Otomatik + her distribütör için "Yalnız X". Otomatik: tüm distribütörler, çok sonuçta seçim listesi. Yalnız X: yalnız X'te aranır; eklenince yalnız X'in yuvası (Distributor N, Distributor Number N, Manufacturer Product Number N) yazılır; parça kütüphanede zaten varsa yeni sembol açılmaz, yalnız X yuvası doldurulur, dolu yuvaya dokunulmaz | search_part |
| `status` | yeni: LOCAL/DEFAULT, yol, bellekteki parça, seçili bileşen, distribütör durumu | status |
| `clear-stage` | yeni: bellekteki parça ve seçim temizlenir | clear_stage |
| `list [--filter]` | MPN ve dolu yuvalar sütunları eklendi | list_parts (filter) |
| `list-distributors` | yeni: Configured/Unconfigured (anahtar gösterilmez) | list_distributors |
| `select-active-lib [local\|default]` | yeni: boşsa menü; tanımlı yolu ezmez; DEFAULT'a geçince yerel yol saklanır | select_active_library |
| `select <id\|ad>` | yeni: sonraki add --distributor/--model, get, set ID'siz | select_symbol |
| `add ["no"] [--overwrite]` | add ARAMA YAPMAZ: yalnız search ile belleğe alınan parçaları (son 20) ekler; aranmamış numara 'atlandı' (önce search). LCSC'de çok aday seçimi search'te yapılır (--lcsc KOD; terminalde menü). --overwrite tek başına = all. Model kendiliğinden inmez, terminalde sorulur | add_parts |
| `add <id> --model [--distributor <ad>]` | var olan bileşenin dosyaları; --distributor ile X yuvası da aynı komutta | add_parts / fetch_files, add_distributor |
| `init [<id>] [--name]` | BOŞ bileşen (distribütöre sorulmaz): Yeni_Bilesen_N, Reference U; ID boşsa ilk boş ID | init_component |
| `create-from-bom "<dosya>" [--mpn-col]` | eski add-bom; sütun harf ya da başlık adı, boşsa başlıktan bulunur | add_from_bom |
| `scan-bom "<dosya>" [--output] [--distributor]` | sonuç ayrı dosyaya (<ad>_stock.<uzantı>); özgün BOM değişmez | scan_bom |
| `get <id> [alan\|no]` | özel alan da okunur; ID yoksa seçili bileşen | get_field |
| `set <id> "alan" "değer" [--hide\|--show]` | 22 alan dışındaki ad = yeni özel alan (gizli başlar) | update_symbol_field (visible) |
| `remove <id> [--yes]` | terminalde onay sorar; betikte --yes gerekir | remove_symbol |
| `remove <id> "alan"` | özel alanı siler; KiCad zorunlu alanları ve 22 alan korunur | remove_symbol (field) |
| `get-lib-path`, `set-lib-path <local\|default> "<yol>" [--overwrite]` | yeni | get_library_path, set_library_path |
| `configure-distributors [--distributor]` | ayar dosyasında anahtar alanlarını hazırlar ve açar | configure_distributors |
| `validate-lib` | sözdizimi, aynı ad, zorunlu alanlar, extends | validate_library |

## Yapılmayanlar (karar bekliyor)
- `add --model --source snapeda|ultralibrarian`: yeni sağlayıcı entegrasyonu gerekir; şimdilik yalnız LCSC/EasyEDA.
- `scan-bom` birim fiyat, MOQ, termin sütunları: çekirdek tarama yalnız numara ve stok yazıyor.
- `list-distributors` "Auth Error": anahtar ancak gerçek sorguda denenir (doctor --online).
- Yeni distribütörler (TME, Arrow/Verical, Nexar) ve `settings.json` adı/şablonu: ayar dosyası `ayar.json` olarak kaldı.

## Doğrulanmadı
- Etkileşimli menü ve sorular (select-active-lib menüsü, silme onayı, set-lib-path üstüne yazma sorusu) gerçek Windows terminalinde denenmedi.
- configure-distributors'ın düzenleyiciyi açması denenmedi.
