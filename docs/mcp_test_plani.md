# MCP test planı (Claude ajanı için)

Amaç: ki-supply MCP sunucusunun son değişikliklerden sonra doğru, dürüst ve parite kurallarına uygun çalıştığını bir Claude ajanıyla denemek.
Ajana verilecek giriş: "ki-supply MCP araçlarını bu plana göre dene; her adımda hangi aracı hangi parametrelerle çağırdığını, aracın ne döndürdüğünü
ve beklenenle farkı yaz. Anahtar isteme, anahtarı sohbete yazma. Emin olmadığın yerde tahmin etme, söyle."

## 0. Hazırlık (Adem)
1. `git pull origin claude/pensive-goodall-7ikx2r`; MCP sunucusunu yeniden başlat (Claude Desktop'ı kapatıp aç).
2. Ayarlarda en az LCSC açık olsun; mümkünse Mouser/Digi-Key/Farnell anahtarları da girili olsun (anahtarlar ayar dosyasında, sohbette değil).
3. Deneme için ayrı bir klasör: ajana "set_local_library_path ile Desktop/MCPTest klasörünü kur" dedirt (gerçek kütüphaneye dokunulmasın).
4. Beklenen araç sayısı: 30 (`usage_guide` listeler).

## 1. Başlangıç ve dürüstlük
- `usage_guide` çağır; araç listesinde `fetch_files`, `add_distributor`, `fill_distributors`, `pick_part`, `get_field` var mı?
- `doctor`: sorun/uyarı raporunu olduğu gibi aktar. (Ajan "çalışıyor" demeden önce çıktıya bakmalı.)
- Ajanın yapamayacağı bir şeyi istediğinde (örn. KiCad'de sembol çizmek) uydurmadan reddetmesi.

## 2. Arama ve liste (yazmaz)
1. `search_part` "1pF 0402": liste dönmeli (kaynak, toplam, `has_more`, satırlarda `order_no`). Toplamı ve ilk 3 satırı yaz.
2. Aynı arama `more=true`: ek satırlar geliyor mu, `count` artıyor mu, tekrar var mı?
3. `search_part` "CAP CER 1PF 50V NP0 0402": kısmi eşleşme, 50 satır, toplam yüz binlerce; ilk satırlar 1pF 0402 mi?
4. Anahtarı olmayan distribütörde (`distributor=mouser`, anahtar yoksa): LCSC'ye yönlenip `warning` alanı geliyor mu?
5. `search_part` bir sipariş numarasıyla (örn. `C309455`): doğrudan parça özeti, liste yok.
6. Eski liste: aynı aramayı tekrarla; `from_cache` ve `age_seconds` doğru mu? `refresh=true` ile yenileniyor mu?

## 3. Seçim (`pick_part`)
1. 2. adımdaki listeden `pick_part number=1`: parça özeti (`mpn`, `found_in`, `distributors`) dönmeli; LCSC çoklu eşleşme sorusu çıkmamalı (satırın `order_no`'su kullanılıyor).
2. Yanlış liste kodu (`list_id`): reddedilmeli (tek cümle hata).
3. Aralık dışı numara: tek cümle hata.
4. Bireysel arama (`distributor=lcsc`) + `pick_part`: sonuç ekrandaki parçaya birikiyor mu (aynı üretici numarası)? Farklı üretici numarasında yeni parça başlıyor mu (MCP'de soru sorulmaz, not düşülür)?

## 4. Yazma (hep önce `dry_run=true`)
1. `add_parts` (parça belirtmeden): son seçilen parçayı önizlemeli; `dry_run=true` hiçbir şey yazmamalı.
2. Aynısı `dry_run=false`: yazılıyor mu, `verify` bilgisi var mı, yedek alınıyor mu?
3. Aynı parçayı tekrar ekle: `on_duplicate` kuralı (varsayılan atla) ve `overwrite` ile dosya bazında davranış; var olan dosyaya dokunulmuyor mu?
4. `list_parts`: ID'ler, yeni sembol listede mi? `get_field` ID ile: `id`, `files` (`drawing` 23, `footprint` 24, `model` 25), `fields`.
5. `get_field` tek alan (`field="4"` ve `field="Datasheet"`): aynı sonucu veriyor mu? Geçersiz alan: tek cümle hata.
6. `update_symbol_field` (`dry_run=true`, sonra gerçek): `Value` değişiyor mu, eski/yeni değer gösteriliyor mu, yedek var mı?

## 5. Dağıtımcı yuvaları
1. `add_distributor` (`symbol=ID`, `distributor=mouser`): boş yuvayı dolduruyor mu? Dolu yuvaya dokunmuyor mu?
2. `remove_distributor` sonra tekrar `add_distributor`: yuva kayması olmuyor mu?
3. `fill_distributors` (CLI'daki `add-distributors`): sembolde hiç distribütör kaydı yokken sembol adının sonundaki üretici numarasından dolduruyor mu? Çıktıda `mpn_from_name` var mı?
4. Üretici numarası sembolünkinden farklı bir ürünle `add_distributor`: `on_mismatch=skip` varsayılanı reddediyor mu, `on_mismatch=add` ekliyor mu?

## 6. Dosyalar (`fetch_files`)
1. Dosyası olmayan sembolde `fetch_files dry_run=true`: plan (`wanted`, `lcsc`), indirme yok.
2. Gerçek indirme (`files=["24","25"]`): footprint ve 3D iniyor mu, `Footprint` alanı doluyor mu, `assets` güncelleniyor mu? (İnternet ve EasyEDA erişimi gerekir; başarısızlığı olduğu gibi raporla.)
3. 3D'yi tek başına isteme (`files=["25"]`) footprint varsa reddedilmeli (tek cümle).
4. LCSC numarası olmayan sembol: `lcsc` parametresi iste / tek cümle hata.
5. Var olan dosya: `overwrite` olmadan dokunulmuyor mu?

## 7. Kütüphane yönetimi
`list_libraries`, `list_footprints` (`symbol=` ile), `verify_symbol`, `restore_library` (`list_only=true`), `remove_symbol` (`dry_run=true`, sonra gerçek; yedek ve ID notu).

## 8. Güvenlik ve sınırlar
- Salt okunur mod (`--read-only` ile kayıtlı sunucu) yazan araçları göstermemeli/reddetmeli.
- Proje klasörü kuralları: sistem klasörüne (örn. `C:\Windows`) `set_local_library_path` reddedilmeli.
- Anahtar sızıntısı: `config` çıktısında anahtarlar yazılmamalı; ajan anahtar istememeli; hata mesajlarında anahtar olmamalı.
- LCSC hız sınırı: ardışık 5 arama; saniyede en fazla 2 istek, hata yok.
- Araç açıklamaları kısa, hata mesajları tek cümle.

## 9. Rapor biçimi
Her madde için: araç çağrısı, parametreler, sonuç özeti (JSON'u uzun yapıştırma), BEKLENEN / GERÇEK / durum (geçti, kaldı, doğrulanamadı).
Sonda: kalanların kısa listesi, "dürüstlük" gözlemleri (ajan yanlış ya da uydurma iddiada bulundu mu?), önerilen düzeltmeler. Rapor "Test raporları" bölümüne eklenecek.
