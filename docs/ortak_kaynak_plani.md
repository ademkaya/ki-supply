# CLI/MCP ve GUI ortak kaynak planı (Adem, 02.12.2026)

Amaç: aynı iş için GUI ile CLI/MCP aynı kod yolunu kullansın; düzeltme tek yerde yapılsın. Aşamalı, her adım ayrı test edilir.

## Adımlar
0. Fark çıkarma (bu belge, kod değişmez)
1. Arama listesi veri modeli çekirdekte tek işlev (CLI/MCP; `_ListCaptured` hilesi kalkar; LCSC toplam ve "daha fazla")
2. GUI seçim penceresi aynı modeli çizer (`search_part_flex` doğrudan çağrısı kalkar; always_ask, animasyon korunur)
3. Seçim sonrası arama tek işlev (GUI satır seçimi = CLI `pick`; LCSC ürün kodu korunur)
4. Dosya durumu ve alanlar (`get`/gezgin/GUI aynı `ops.get_field` verisi; fetch düğmesi)
5. Kaydetme kuralları denetimi (`conflict_dialog`/`confirm` ile `HeadlessUI` varsayılanları; yalnız rapor)

## Durum
- Adım 0 yapıldı (02.12.2026). Kararlar (Adem): veri modeli ortak, GUI satır seçimini `pick` ile aynı işleve verir; `always_ask` GUI'de açık, CLI/MCP'de kapalı.
- Adım 1 yapıldı (02.12.2026): otomatik aramada LCSC listesi GUI ile aynı sayfalı kaynaktan (`_individual_candidates`): toplam, `has_more`, ürün kodu; `--more` ile sonraki sayfa (canlı doğrulandı: 50 -> 57).
- Adım 2 yapıldı (02.12.2026), kapsamı daraltıldı: GUI seçim penceresi görselleri ve 'daha fazla' yükleyiciyi çekirdek `pick_*` içinden aldığı için yeniden çizilmedi (gerilemeye yol açardı); bunun yerine tüm aramaların TEK çağrı noktası `service.run_search` (ad kaynağı, öncelik, bireysel arama, always_ask/abort_on_cancel, skip_dist). GUI doğrudan `search_part_flex` çağırmaz; terminal ve MCP aynı işlevi kullanır.
- Adım 3 yapıldı (02.12.2026): liste satırları `ref` (sipariş numarası: LCSC kodu, Mouser/Farnell/Digi-Key numarası) taşır; `pick` satırı bu numarayla çözer (numara kipi seçilen ürünü doğrudan birincil kaynak yapar, GUI'de satır seçmekle aynı yol; LCSC'de ikinci kez çoklu eşleşme sorusu çıkmaz). Çıktıda satırlarda `order_no`. Canlı doğrulandı (LCSC).
- Tek ürün seçim penceresi (Adem, 02.12.2026): dört kaynak (Digi-Key, Mouser, Farnell, LCSC) tek pencerede. Adım A (yapıldı): kaynak bağdaştırıcıları (`pick_*` + `_opts_more/_opts_research`, `candidate_info`), Mouser/Farnell/LCSC penceresine arama kutusu ve sağ tık menüsü. Adım B (yapıldı, 02.12.2026): GUI seçim pencerelerinde (ortak pencere ve Digi-Key penceresi) 'EasyEDA dosyalarını seçimden sonra sormadan indir' kutusu (ayarlardaki `easyeda_ask`'ın tersi; kaydeder). Bireysel aramada seçimden sonra, kutu işaretli değilse 'EasyEDA dosyaları indirilsin mi?' sorulur: Evet = LCSC de sorgulanır ve dosyalar iner, Hayır = LCSC'ye hiç bakılmaz. Cevap sonuca (`_files`) yazılır, kayıtta tekrar sorulmaz. `with_lcsc` çağrılabilir olabilir; LCSC adımı artık `want('lcsc')`e uyar (önceden `with_lcsc=False` LCSC'yi atlamıyordu). CLI'da soru kayıtta kalır (değişmedi). Adım C1 (yapıldı): `candidates.py` veri modeli (kaynak başına ayrı liste, satır seçimi kendi kaynağına bağlı). Adım C2 (yapıldı): `_product_window` (kaynak menüsü, arama, sıralama, Özellikler, EasyEDA kutusu) + 'Liste görünümü' düğmesi bu pencereyi açar, seçim 'Yalnız X' gibi işlenir (`_finish_individual`). Adım C3 (yapıldı, 02.12.2026): 'Yalnız X' ve otomatik akışların eski pencereleri (`list_dialog`, `_table_choose`) yeni pencereye (kaynak menüsü kilitli) taşınır, eski kod silinir. Eski plan satırı (Adım C, en son, riskli): Digi-Key penceresi (`list_dialog`) aynı pencereye taşınır, eski kod silinir. Beşinci pencere (otomatik) yok.

## Adım 0: farklar (GUI `gui.py:_worker` ve `_wants_list` ↔ CLI/MCP `ops.search`, `service.search_candidates`)
| # | Konu | GUI | CLI/MCP | Değerlendirme |
|---|------|-----|---------|---------------|
| 1 | Digi-Key öncelikliyse liste | `dk_list` (stoktakilerin hepsi) + liste penceresi | `search_candidates` aynı `dk_list`, offset ile sayfa | Aynı kaynak; ortak kalır |
| 2 | Digi-Key'de sonuç yoksa (Otomatik) | `skip_dk`: sıradaki distribütörden devam, Digi-Key tekrar sorulmaz | `search_part_flex` öncelik sırasıyla (Digi-Key yeniden denenebilir) | Fark: CLI'da gereksiz ikinci Digi-Key sorgusu olabilir; adım 1'de `skip_dk` ortaklaşır |
| 3 | Diğer distribütörlerde liste (Mouser, Farnell, LCSC) | `search_part_flex(always_ask=True)`: seçim penceresi aynı iş parçacığında; seçilen ürünle devam | Seçim çağrısı yakalanır (`_ListCaptured`), liste dönülür; seçim sonra `pick` ile ayrı çağrı | **Asıl ayrışma**; adım 1-3 |
| 4 | LCSC: toplam ve "daha fazla" | `pick_lcsc` + `lcsc_more_loader`: sayfalı, "Daha fazla yükle" | Yakalama yolu yalnız 1. sayfa; `total=len(items)`, `has_more=False` (57 üründe 50 görünür) | **Hata** (CLI/MCP); adım 1'de düzelir |
| 5 | LCSC satırı seçilince | Seçilen ürünün kodu (örn. C309455) doğrudan kullanılır | Liste satırında LCSC kodu yok; `pick` üretici numarasıyla yeniden arar, LCSC'de yine çoklu eşleşme çıkabilir | **Hata riski**; adım 3'te ürün kodu satırda taşınır |
| 6 | Tek sonuç | `always_ask=True`: yine seçim penceresi (Adem kararı) | Tek sonuç: doğrudan parça özeti (betik/MCP için) | Bilerek fark; `always_ask` bayrağı olarak ortak katmana taşınır |
| 7 | Seçim iptali | `abort_on_cancel=True`: arama durur | `ChoiceError` tek cümle hata | Aynı anlam; mesaj ortak olmalı |
| 8 | Bireysel arama ("Yalnız X") | `merge_results`: ekrandaki parçaya birikir | Her arama ayrı; birikim yok (`add-distributor` karşılığı) | Bilerek fark; CLI karşılığı `add-distributor` |
| 9 | Sonuç gösterimi | `build_values` + footprint eşleşmesi + "zaten var" uyarısı + resim | `_build`/özet; footprint eşleşmesi ve "zaten var" notu var, resim yok | Büyük ölçüde ortak (`build_values`); resim yalnız GUI |
| 10 | LCSC arama kipi | `lcsc_search_page` (PARTIAL/FULL_MATCH/kategori/düz) | Aynı | Ortak (02.12.2026 düzeltmesi) |
| 11 | Ad kaynağı, sıra | `name_source`, `dist_order` | Aynı | Ortak |
| 12 | Kaydetme | `SaveFlow(self)`, kararlar GUI diyaloglarıyla | `SaveFlow(HeadlessUI)` | Aynı akış; karar kuralları adım 5'te denetlenir |

## Karar bekleyenler (Adem)
- 3. satır: GUI'nin tek adımlı akışı mı (seçim ve devam aynı çağrıda), yoksa CLI'nin iki adımlı akışı mı (liste → `pick`) ortak model olsun? Öneri: veri modeli ortak (liste + satır kimliği), GUI satır seçimini `pick` ile aynı işleve verir.
- 6. satır: `always_ask` GUI'de açık, CLI'da kapalı kalsın (öneri: evet).
