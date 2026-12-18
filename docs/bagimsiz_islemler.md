# Bağımsız işlemler: distribütör, LCSC ve model dosyaları (03.12.2026, Adem kararı)

Önceki davranış (02.12): "Yalnız X" aramasında LCSC arka planda sorulur, EasyEDA dosyaları iner, ad için üçüncü bir distribütöre gidilirdi. Yanlış parça riski
ve gizli sorgular nedeniyle kaldırıldı (CH340G -> TEL0070 kartı, NE555DR'de ilk LCSC adayının sessiz seçilmesi).

## Kurallar
- `add NUMARA --distributor X` (GUI: "Yalnız X") yalnız X'i sorgular ve yalnız onun yuvasını doldurur. LCSC'ye gidilmez, dosya inmez, ad için başka distribütör sorulmaz.
- Otomatik mod değişmez: dört distribütör, dosyalar varsayılan iner (sorulur; `--model/--no-model`, `easyeda_ask`).
- `--model` (MCP: `model`; eski `easyeda`/`--no-easyeda` kalktı): sembol çizimi, footprint ve 3D (LCSC/EasyEDA). Bireysel aramada kapalı, istenince açılır.
- `add ID --distributor X` / `add ID --model`: kütüphanedeki sembole işlem (`add-distributor`, `fetch` ile aynı iş). `fetch` CLI'da gizli; MCP `fetch_files` kalır.
- LCSC kodu model için şöyle temin edilir (`service._ensure_lcsc`): `lcsc=KOD` verilmişse o; yuvada varsa o; yoksa üretici numarasıyla aranır, üretici ipucuyla
  birebir TEK ürünse otomatik; birden çok ya da birebir olmayan aday varsa SESSİZCE SEÇİLMEZ (GUI: LCSC seçim penceresi, CLI: menü, MCP: `seçim gerekli` + adaylar, `lcsc=KOD`).
- İndirme sonrası `verify_symbol` otomatik çalışır. LCSC verisi LCSC yuvasına yalnız istenirse girer (`--lcsc-slot`, MCP `lcsc_slot`; terminalde ve GUI'de sorulur; betikte/MCP'de varsayılan: girmez).
- GUI: "Model indir (çizim, footprint, 3D)" düğmesi (hedef kutusunun altında); LCSC kodu alanlarda yoksa LCSC seçim penceresi açılır, sonra yuva sorusu, sonra kayıt (dosyalarla).
  Bireysel aramadaki "EasyEDA dosyalarını sormadan indir" kutusu ve seçimden sonraki soru kaldırıldı (kutu yalnız Otomatik aramada).
- `get` ve `list` çıktılarının mavi `->` satırları model (`add ID --model`) ve boş distribütör yuvası (`add ID --distributor X`) komutlarını söyler.

## Doğrulanmadı
- GUI bu ortamda çalıştırılamadı (kaynak düzeyinde test). Windows'ta denenmeli: Model indir düğmesi, LCSC seçim penceresi, yuva sorusu, bireysel aramada sorunun kalkması.
