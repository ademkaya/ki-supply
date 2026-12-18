# Bölme planı ve V7.11'den çıkarılan özet (28.11.2026)

Kaynak: `docs/kicad_parca_ekleyici_V7_11.pyw` (7820 satır). `kicad_parca_ekleyici_ozet.md` depoda olmadığı için eksik bilgiler doğrudan koddan çıkarıldı. Özet md gelirse çelişkide o geçerlidir.

## 1. 22 alan (TEMPLATE_LIB, satır 873–946; sıra korunur)
Reference, Value, Footprint, Datasheet, Description, Distributor, Distributor Number, Manufacturer Product Number, Distributor 2 / Distributor Number 2 / Manufacturer Product Number 2, aynısı 3 ve 4 için, Sim.Device, Sim.Params, Sim.Pins, ki_keywords, ki_fp_filters (Adem kararı 02.12.2026: distribütör grupları bitişik; Sim.* alanları onlardan sonra. V7.11'de Sim.* 1. distribütörle 2. arasındaydı).
Dağıtımcı yuvaları: Mouser, Digikey, LCSC, Farnell (`dist_order` ayarıyla sıralanır). Şablonda sabit kalan: `Distributor*` adları (`KEEP_TEMPLATE_VALUE`).

## 2. Kod haritası
| Satır | İçerik | Hedef |
| --- | --- | --- |
| 44–840 | i18n (tr/en/de), `tr()`, `_TrProxy`, `tr_widgets` | `gui.py` (+ `i18n.py`); `tr` MCP'de gerekmez |
| 844–857 | `center_on` | `gui.py` |
| 858–864 | `APP_DIR`, `CONFIG_PATH`, `PKG_DIR`, `LOG_PATH` | `core.py` → `platformdirs` (bkz. §4) |
| 873–1330 | S-ifade ayrıştırıcı, şablon sembol, yerleşik çizim şablonları | `core.py` |
| 1394–1640 | footprint listeleme/eşleştirme, kütüphane tamamlama | `core.py` |
| 1642–1790 | LCSC/EasyEDA indirme (`easyeda_fetch`, JLC2KiCadLib) | `core.py` |
| 1791–2950 | courtyard, 3D model, shapely, `save_to_library` | `core.py` (`draw_courtyard` tk.Canvas kullanır → `gui.py`) |
| 2955–3520 | `Api` (Mouser, Digi-Key, Farnell, LCSC), seçim fonksiyonları | `core.py` |
| 3516–3720 | `search_part(api, query, mode, choose, status, ...)` | `core.py`; `choose` geri çağrısı MCP'de ilk/en iyi aday |
| 3720–4500 | alan üretimi `build_values`, bakım planları (`plan_*`) | `core.py` |
| 4504–4845 | BOM tarama | `core.py` (MCP'ye alınmaz) |
| 4846–4868 | `load_config` / `save_config` | `core.py`, yeni yol |
| 4873–4940 | `ImageTip` (tk) | `gui.py` |
| 4941–7676 | `App` (tkinter) | `gui.py` |
| 7677–7820 | `log_error`, `ensure_package`, `main` | `gui.py`; `ensure_package` pip/uv'de kapalı |

Çıkarım: 4941'den önceki kod büyük ölçüde arayüzsüzdür (tk yalnızca i18n proxy'si, `center_on`, `draw_courtyard`, `ImageTip`). Bu yüzden bölme düşünüldüğünden kolay.

## 3. Asıl iş: kayıt akışı App içinde
`App.save`, `_confirm_mpns`, `_save_inner`, `_easyeda`, `_fp_match`, `_courtyard_fix`, `conflict_dialog`, `fp_match_dialog`, `courtyard_dialog` (satır 6214–6940) arayüze ve iletişim kutularına gömülü. MCP için bunlar `core.py`'ye şu biçimde çıkarılacak:
- `plan_save(cfg, name, values, ...) -> plan` (yazmaz): çakışmalar (sembol/footprint/3D), uyarılar, çizim kaynağı. Satır 6761–6890 mantığı; kutu yerine **varsayılan seçim** (`default`) uygulanır. Önizleme (`preview_add`) bu planı gösterir.
- `apply_save(plan) -> result` (yazar): yedek (`.bak`) + `save_to_library`, `write_footprint`, 3D kopyalama (satır 6890–6925).
- GUI aynı iki işlevi kullanır; kutular `plan` içindeki `rows` ile gösterilir (mevcut `conflict_dialog` formatı korunur).
- `.kicad_sym` yedeği: V7.11'de `save_to_library` zaten yazmadan önce `.bak` yedeği alıyor (önceki not yanlıştı, düzeltildi 28.11.2026). Yedek yolu sonuçta `symbol_backup`/`backups` olarak döner.
- Varsayılan seçimler (kodda zaten var): sembol çakışması → "Yeni adla ekle" ya da "Atla"; footprint → pad aynıysa "Mevcut olanı kullan", değilse "Yeni adla ekle"; 3D → "Yeni adla ekle".

## 4. Ayar dosyası (kod → yeni)
- Bugün: `APP_DIR/kicad_parca_ekleyici_ayar.json`, düz metin. Anahtarlar (`load_config` varsayılanları): mouser_key, dk_id, dk_secret, farnell_key, farnell_store, lcsc_enabled, dk_site, currency, mouser_site, lang, model_dir, model_var, easyeda_enabled, library, pretty_dir, dist_order, bom_*; ayrıca crt_density, dist_first, skip_missing_prompt.
- Yeni: `platformdirs.user_config_dir("ki-supply")/ayar.json`; programın yanında `ayar.json` varsa o (taşınabilir). Eski `kicad_parca_ekleyici_ayar.json` ilk açılışta bulunursa kopyalanır. `ayar.example.json` değerleri boş.
- `ensure_package`/`PKG_DIR`: pip/uv kurulumunda bağımlılıklar `pyproject.toml`'dan gelir; `.pyw` modunda kalabilir. Hazır dosyada kapalı.

## 5. MCP araçlarının koddaki karşılıkları
| Araç | Karşılık | Not |
| --- | --- | --- |
| `search_part` | `search_part(api, query, mode, choose, status)` | `mode`: "Otomatik" vb. (`SEARCH_MODES`); `choose` = ilk aday |
| `get_part` | `search_part` + `build_values(res, order)` | 22 alan `values` sözlüğü; `info_text(res)` insan okur özet |
| `list_libraries` | `cfg["library"]`, `["pretty_dir"]`, `["model_dir"]` | yalnız yollar |
| `preview_add` | `plan_save` | yazmaz |
| `add_part` | `apply_save` | `confirm: true` şart |
Eksik işlev: yok. Yerel sürümün BOM, bakım (courtyard, sıra, simülasyon, yeniden adlandırma) ve footprint karşılaştırma özellikleri MCP kapsamı dışında kalır (devir belgesi §5 yalnız 5 araç ister).

## 6. Sıra
1. `ki_supply/` iskeleti + `pyproject.toml` + `.gitignore` + `ayar.example.json`.
2. Mekanik bölme: `core.py` ve `gui.py` (davranış değişmez), yeni ayar yolu.
3. `plan_save`/`apply_save` çıkarımı + sembol yedeği; GUI bunları kullanır.
4. `server.py` (SDK sürümü kurmadan önce kontrol edilecek) + `--install`.
5. Testler (`test/`: s-ifade, `build_values`, `plan_save` geçici dizinle), `test.yml`, `release.yml`, README.

## 7. Uygulanan (28.11.2026)
- `ki_supply/core.py` (arayüzsüz mantık), `gui.py`, `i18n.py`, `service.py`, `server.py`. V7.11 kodu `docs/eski/` altında.
- Kayıt akışı `core.SaveFlow` sınıfına taşındı. Diyalog, günlük ve alan erişimi `ui` nesnesiyle: arayüzde `App`, MCP'de `service.HeadlessUI`. `dry_run=True` önizleme (`preview_add`), `False` yazma (`add_part`). Bu, plandaki `plan_save`/`apply_save` ayrımının karşılığıdır; aynı kod iki yolda çalıştığı için davranış farkı çıkmaz.
- Ayar: `platformdirs` + taşınabilir mod + eski dosyanın taşınması (`core.config_dir`, `migrate_legacy_config`). `KI_SUPPLY_CONFIG_DIR` ortam değişkeni testler için.
- Şablon klasörü (`sembol_sablonlari`) kullanıcı ayar klasörüne yazılır; yerleşik şablonlar koddan üretilir. Paket içinde ayrıca şablon klasörü tutulmadı (gereksiz çift bakım).
- MCP SDK: `mcp` 2.x (`MCPServer`; 1.x'teki `FastMCP` artık yok). Python en az 3.10 (eski program 3.8 diyordu).
- `ensure_package` hazır dosyada (PyInstaller) kapalı; pip/uv kurulumunda bağımlılıklar `pyproject.toml`'dan gelir.
- Hazır dosyalar: arayüz (`ki-supply`) ve MCP sunucusu (`ki-supply-mcp`) ayrı ayrı derlenir; ikincisi Python'suz LM Studio kullanımı içindir.
