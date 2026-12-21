# -*- coding: utf-8 -*-
"""Yardım metinleri (Türkçe ve English; Deutsch için English gösterilir)."""

GUI_HELP = {
    "tr": """ki-supply {version}
KiCad kütüphanenize elektronik parça ekler: parça numarasını yazarsınız,
program tedarikçilerde arar; seçtiğiniz parçanın sembolü, footprint'i ve
3D modeli sizin için hazırlanır.

Başlatmak için yazmanız yeterli:   ki-supply
Program tarayıcınızda açılır; ayarları ve API anahtarlarını orada girersiniz.

Sık kullanılanlar
  --part NUMARA      Açılır açılmaz bu parça numarasını arar
  --lang tr|en|de    Programı bu dilde açar (yalnız bu açılış için)
  --window           Tarayıcı yerine kendi penceresinde açar
                     (pywebview paketi gerekir)

Başka bir kütüphane ya da ayar kullanmak için (yalnız bu açılış için)
  --library DOSYA             Sembol kütüphanesi (.kicad_sym)
  --footprint-library KLASÖR  Footprint klasörü (.pretty)
  --models-dir KLASÖR         3D model klasörü
  --config-dir KLASÖR         Ayrı bir ayar klasörü
                              (örneğin her proje için bir tane)
  --mode MOD                  Hangi tedarikçilerde aranacağı: auto
                              (varsayılan), only-digikey, only-mouser,
                              only-farnell, only-lcsc

Örnekler
  ki-supply --part GRM155R60J475ME87
  ki-supply --library D:\\projeA\\projeA.kicad_sym --lang tr

Ayarlarınız şurada durur:
  {config}
Sürüm: ki-supply --version

Aynı işi terminalden yapmak için ki-supply-cli ('ki-supply-cli help'),
bir yapay zekâ asistanına kullandırmak için ki-supply-mcp
('ki-supply-mcp --help') vardır.
""",
    "en": """ki-supply {version}
Adds electronic parts to your KiCad library: type a part number and the
program looks it up at the suppliers; for the part you pick, the symbol,
footprint and 3D model are prepared for you.

To start, just run:   ki-supply
The program opens in your browser; that is where you enter your settings
and API keys.

Handy options
  --part NUMBER      Start with this part number already searched
  --lang tr|en|de    Open the program in this language (this start only)
  --window           Open in its own window instead of the browser
                     (needs pywebview)

Use another library or settings (this start only)
  --library FILE              Symbol library (.kicad_sym)
  --footprint-library FOLDER  Footprint folder (.pretty)
  --models-dir FOLDER         3D model folder
  --config-dir FOLDER         A separate settings folder
                              (for example one per project)
  --mode MODE                 Which suppliers to search: auto (default),
                              only-digikey, only-mouser, only-farnell,
                              only-lcsc

Examples
  ki-supply --part GRM155R60J475ME87
  ki-supply --library D:\\projectA\\projectA.kicad_sym --lang tr

Your settings are kept in:
  {config}
Version: ki-supply --version

To do the same from a terminal use ki-supply-cli ('ki-supply-cli help');
to let an AI assistant use it, use ki-supply-mcp ('ki-supply-mcp --help').
""",
}

MCP_HELP = {
    "tr": """ki-supply-mcp {version} – ki-supply MCP sunucusu (stdio)

Kullanım: ki-supply-mcp [seçenekler]

Seçenekler:
  --install [İSTEMCİ]  Sunucuyu kaydeder: lmstudio (varsayılan), claude-desktop, claude-code, codex (ChatGPT
                       masaüstü de). Aşağıdaki seçeneklerle birlikte verilirse sunucu komutuna aynen yazılır
  --config             Ayar dosyasının yolunu yazar
  --config-dir KLASÖR  Başka bir ayar klasörü (profil) kullanır
  --read-only          Yazan araçları kapatır (yalnız ara, listele, oku)
  --all                Bütün araçlar (varsayılan: günlük işe yeten 18 araç)
  --single             Tek araç (ki-supply-mcp): terminal komutu metin olarak verilir
  --lang tr|en|de      Araç çıktılarının ve model yönergesinin dili (varsayılan: tr)
  --log-file DOSYA     Araç çağrılarını bu dosyaya kaydeder
  --version            Sürümü yazar
  -h, --help           Bu yardım

Örnekler:
  ki-supply-mcp --install
  ki-supply-mcp --install --read-only --lang en
  ki-supply-mcp --config-dir D:\\projeA\\ayar

Araçlar (42): terminaldeki her komutun aynı işi yapan bir aracı vardır: search_part, pick_part, get_part, add_parts, add_from_bom,
scan_bom, list_parts, find_in_library, get_field, update_symbol_field, fill_distributors, add_distributor, fetch_files, remove_distributor, verify_symbol, remove_symbol, list_libraries,
list_footprints, restore_library, set/get_default_library_path, set/get/remove_local_library_path, use_library, config, doctor, check_update,
create_shortcut, i18n_check, status, clear_stage, select_symbol, list_distributors, select_active_library,
get_library_path, set_library_path, configure_distributors, validate_library, init_component, add_from_memory, usage_guide. Yazan araçlar onay istemez; dry_run=true yalnız önizler.
Ayrıntı: 'ki-supply-cli help mcp'
""",
    "en": """ki-supply-mcp {version} – ki-supply MCP server (stdio)

Usage: ki-supply-mcp [options]

Options:
  --install [CLIENT]   Register the server: lmstudio (default), claude-desktop, claude-code, codex (also the
                       ChatGPT desktop app). Options given together are written into the server command
  --config             Print the settings file path
  --config-dir FOLDER  Use another settings folder (profile)
  --read-only          Disable the tools that write (search, list and read only)
  --all                All tools (default: the 18 everyday ones)
  --single             One tool (ki-supply-mcp) that takes a terminal command as text
  --lang tr|en|de      Language of tool output and model instructions (default: tr)
  --log-file FILE      Log tool calls to this file
  --version            Print version
  -h, --help           This help

Examples:
  ki-supply-mcp --install
  ki-supply-mcp --install --read-only --lang en
  ki-supply-mcp --config-dir D:\\projectA\\cfg

Tools (42): every terminal command has a tool that does the same job: search_part, pick_part, get_part, add_parts, add_from_bom,
scan_bom, list_parts, find_in_library, get_field, update_symbol_field, fill_distributors, add_distributor, fetch_files, remove_distributor, verify_symbol, remove_symbol, list_libraries,
list_footprints, restore_library, set/get_default_library_path, set/get/remove_local_library_path, use_library, config, doctor, check_update,
create_shortcut, i18n_check, status, clear_stage, select_symbol, list_distributors, select_active_library,
get_library_path, set_library_path, configure_distributors, validate_library, init_component, add_from_memory, usage_guide. Tools that write do not ask; dry_run=true only previews.
Details: 'ki-supply-cli help mcp'
""",
}


def pick(table, lang):
    return table.get(lang) or table["en"] if lang != "tr" else table["tr"]


# ---------------------------------------------------------------------------
# ki-supply-cli help <konu>
# ---------------------------------------------------------------------------
TOPICS = {
    "overview": {
        "tr": """ki-supply-cli {version} – terminalden kullanım (pencere açmaz)
Kullanım: <komut> <zorunlu> [isteğe bağlı] [--bayrak]     Ayrıntı: ki-supply-cli help <komut>
1. GÜNLÜK İŞ AKIŞI (en sık kullanılanlar)
  search "<arama>" [--distributor <ad|all>]        Parça arar; sonra e = ekle, b = seçiliye yaz
  add-from-memory [<id>] [--part <no>] [--list]   Bellekteki parçayı onayla yazar  *
  add_model [<id|"sembol">]                        Bileşene çizim, footprint, 3D indirir  *
  list [--filter "<sözcük>"]                       Etkin kütüphanedeki bileşenleri listeler/süzer
  status                                           Etkin kütüphane, bellekteki arama, seçili bileşen
  help [<komut>]                                   Bu liste ya da komutun kullanım ayrıntısı
2. BİLEŞEN OKUMA VE DÜZENLEME
  get <id|"sembol"> ["<alan>"|<no>]                Tüm alanları ya da tek alanın değerini okur
  set <id|"sembol"> "<alan>" "<değer>" [--hide|--show]
                                                   Alanı günceller ya da özel alan açar  *
  select <id|"sembol">                             Sonraki işlemler için bir bileşen seçer
  init [<id>] [--name "<ad>"]                      Boş bileşen açar (distribütöre sorulmaz)  *
  clear-stage                                      Bellekteki aramayı ve seçili bileşeni temizler
3. SİLME VE DOĞRULAMA
  remove <id|"sembol"> [--yes]                     Bileşeni onay alarak siler  *
  remove <id|"sembol"> "<alan>"                    Özel alanı siler (zorunlu alanlar korunur)  *
  validate-lib                                     .kicad_sym sözdizimini ve alanları denetler
4. KÜTÜPHANELER VE BOM
  libraries [<local|default>]                      Yollar: etkin yap, yol değiştir, klasör aç
  scan-bom "<dosya>" [--output "<çıktı>"] [--distributor <ad>]
                                                   Stok sütunlarını ayrı dosyaya yazar
  create-from-bom "<dosya>" [--mpn-col "<sütun>"]  BOM numaralarından toplu kütüphane oluşturur  *
5. İLK KURULUM VE YAPILANDIRMA (en az kullanılanlar)
  list-distributors                                Distribütörleri ve API anahtar durumunu listeler
  configure                                        API anahtarı ve ayarları menüden düzenler
  doctor                                           Kurulumu denetler (--online ile ağ)

* = kütüphane dosyalarını değiştirir (önce yedek alınır; yalnız önizleme için --dry-run)
Her komutta: --json, --lang tr|en|de, --config-dir KLASÖR. Çıkış: 0 başarılı, 1 hata, 2 kullanım
""",
        "en": """ki-supply-cli {version} – use from the terminal (opens no window)
Usage: <command> <required> [optional] [--flag]     Details: ki-supply-cli help <command>
1. DAILY WORKFLOW (most used)
  search "<query>" [--distributor <name|all>]      Search parts; then y = add, b = write to selected
  add-from-memory [<id>] [--part <no>] [--list]   Write the part in memory (asks)  *
  add_model [<id|"symbol">]                        Download drawing, footprint, 3D  *
  list [--filter "<keyword>"]                      List/filter the components of the active library
  status                                           Active library, searched part, selected component
  help [<command>]                                 This list or the usage of one command
2. READ AND EDIT COMPONENTS
  get <id|"symbol"> ["<field>"|<index>]            Read all fields or the value of one field
  set <id|"symbol"> "<field>" "<val>" [--hide|--show]
                                                   Update a field or create a custom one  *
  select <id|"symbol_name">                        Select a component for the next commands
  init [<id>] [--name "<name>"]                    Open an empty component (no query)  *
  clear-stage                                      Clear the searched part and the selection
3. DELETE AND VALIDATE
  remove <id|"symbol_name"> [--yes]                Delete a component after confirmation  *
  remove <id|"symbol_name"> "<field_name>"         Delete a custom field (core fields kept)  *
  validate-lib                                     Check the .kicad_sym syntax and field integrity
4. LIBRARIES AND BOM
  libraries [<local|default>]                      Paths: make active, change path, open folder
  scan-bom "<file>" [--output "<out>"] [--distributor <name>]
                                                   Write stock columns to a new file (BOM unchanged)
  create-from-bom "<file>" [--mpn-col "<col>"]     Build a library from the BOM numbers  *
5. FIRST SETUP AND CONFIGURATION (least used)
  list-distributors                                List the distributors and their API key status
  configure                                        Edit API keys and settings from a menu
  doctor                                           Check the installation (--online for network)

* = changes library files (a backup is made first; --dry-run only previews)
Every command: --json, --lang tr|en|de, --config-dir FOLDER. Exit: 0 ok, 1 error, 2 usage
""",
    },
    "config": {
        "tr": """Ayarlar
Ayar dosyası tek dosyadır; arayüz, MCP sunucusu ve terminal aynısını okur.
  Windows : %LOCALAPPDATA%\\ki-supply\\settings.json     Linux: ~/.config/ki-supply/settings.json
  Taşınabilir: programın yanında settings.json varsa o kullanılır.
  Profil: --config-dir KLASÖR (ya da KI_SUPPLY_CONFIG_DIR ortam değişkeni). Her klasör ayrı bir ayar seti olur.

Komutlar
  ki-supply-cli config path                     Dosya yolunu yazar
  ki-supply-cli config show                     Tüm ayarlar (anahtarlar gizli)
  ki-supply-cli config get library
  ki-supply-cli config set library D:\\kutuphane\\projem.kicad_sym
  ki-supply-cli config set mouser_key -         Anahtarı terminale yazılmadan, gizli sorar
  ki-supply-cli config unset pretty_dir

Önemli anahtarlar: library (sembol kütüphanesi), pretty_dir (footprint klasörü), model_dir, model_var (3D yolu değişkeni),
mouser_key, dk_id, dk_secret, farnell_key, lcsc_enabled, easyeda_enabled, easyeda_ask, dist_order, name_source, lang.
Anahtarlar düz metin saklanır ve yalnız o bilgisayarda kalır; depoya girmez.
""",
        "en": """Settings
There is a single settings file; the desktop app, the MCP server and the terminal read the same one.
  Windows : %LOCALAPPDATA%\\ki-supply\\settings.json     Linux: ~/.config/ki-supply/settings.json
  Portable: if an settings.json sits next to the program it is used.
  Profile : --config-dir FOLDER (or the KI_SUPPLY_CONFIG_DIR environment variable). Each folder is a separate settings set.

Commands
  ki-supply-cli config path                     Print the file path
  ki-supply-cli config show                     All settings (keys masked)
  ki-supply-cli config get library
  ki-supply-cli config set library D:\\libs\\mine.kicad_sym
  ki-supply-cli config set mouser_key -         Ask for the key without typing it on the command line

Important keys: library (symbol library), pretty_dir (footprint folder), model_dir, model_var (3D path variable),
mouser_key, dk_id, dk_secret, farnell_key, lcsc_enabled, easyeda_enabled, easyeda_ask, dist_order, name_source, lang.
Keys are stored as plain text and stay on that computer; they never go into the repository.
""",
    },
    "search": {
        "tr": """Arama
  ki-supply-cli search NE555                      metin araması: numaralı liste (Digi-Key varsa stoktaki ürünlerin hepsi, 50'lik sayfa)
  ki-supply-cli search NE555 --more               listenin devamı (hafızadaki liste distribütöre yeniden sorulmaz; --refresh ile yenilenir)
  ki-supply-cli search 1pF 0402                   önce arama modu sorulur (Otomatik, Yalnız Digi-Key/Mouser/Farnell/LCSC/TME); yalnız aramalar parçaya birikir
  ki-supply-cli search GRM155R60J475ME87          tam numara: doğrudan arar
  ki-supply-cli search C76996 --distributor lcsc
  ki-supply-cli part GRM155R60J475ME87            25 alanı gösterir

Terminalde liste yukarı/aşağı ok tuşlarıyla gezilir: Enter seçer ve parçayı tüm distribütörlerde arar, Esc çıkar,
en alttaki "Daha fazla ürün yükle" satırı sonraki 50 ürünü getirir. Betikte ya da --json ile liste numaralı gelir (MCP'de `pick_part`).

Otomatik tanıma: C+rakamlar LCSC, -ND ile bitenler Digi-Key, 81-... gibi Mouser, 5-8 rakam Farnell numarası sayılır;
diğer her şey üretici numarasıdır. --distributor YALNIZ numara o distribütörün sipariş numarasıysa verilir
(mouser, digikey, farnell, lcsc, tme); üretici numarası için verme. Bulunamazsa program üretici numarası olarak yeniden dener.
Mouser, Digi-Key, Farnell için ayarda API anahtarı olmalı; LCSC anahtarsız çalışır.
""",
        "en": """Search
  ki-supply-cli search NE555                      text search: numbered list (with Digi-Key: all in-stock products, 50 per page)
  ki-supply-cli search NE555 --more               rest of the list (the remembered list is not asked from the distributor again; --refresh renews it)
  ki-supply-cli search 1pF 0402                   asks the search mode first (Automatic, Digi-Key/Mouser/Farnell/LCSC/TME only); single-distributor searches accumulate on the part
  ki-supply-cli search GRM155R60J475ME87          exact number: searches directly
  ki-supply-cli search C76996 --distributor lcsc
  ki-supply-cli part GRM155R60J475ME87            show the 25 fields

In a terminal the list is browsed with the Up/Down arrow keys: Enter chooses and searches the part at all distributors, Esc quits,
the last row "Load more products" fetches the next 50. In scripts or with --json the list is numbered (MCP: `pick_part`).

Automatic recognition: C+digits is LCSC, ending in -ND is Digi-Key, 81-... style is Mouser, 5-8 digits is a Farnell number;
everything else is a manufacturer number. Give --distributor ONLY if the number is that distributor's order number
(mouser, digikey, farnell, lcsc, tme); never for a manufacturer number. If nothing is found the program retries as a manufacturer number.
Mouser, Digi-Key and Farnell need an API key in the settings; LCSC works without one.
""",
    },
    "add": {
        "tr": """Parça ekleme
  ki-supply-cli add GRM155R60J475ME87 C76996 --library PROJEM            önizleme
  ki-supply-cli add GRM155R60J475ME87 C76996 --library PROJEM   yazar

--library        Sembol kütüphanesi adı (ayardaki kütüphanenin klasöründe .kicad_sym olarak oluşur) ya da yolu
--footprint-library  Ayrı footprint klasörü adı (.pretty; ayardaki footprint klasörüyle aynı üst klasörde oluşur)
--on-duplicate   Kütüphanede zaten varsa: skip (varsayılan), new_name, overwrite
--project-dir    Bir proje klasörü (örn. Desktop/Projem ya da D:/KiCad/Projem): Projem.kicad_pro, sym-lib-table, fp-lib-table ve lib/ altında Projem.kicad_sym, Projem.pretty, Projem.3dshapes
                 orada oluşturulur. Sistem sürücüsünde (C:) yalnızca kullanıcı klasörü; başka sürücülere serbest (Windows, Program Files, gizli klasörler reddedilir)
--distributor    Bireysel arama: mouser, digikey, farnell, lcsc ya da tme. YALNIZ o distribütör sorgulanır ve yalnız onun yuvası dolar (LCSC'ye gidilmez, dosya inmez)
--model          ÇİZİM, FOOTPRINT ve 3D MODEL'i de indir (LCSC/EasyEDA). Verilmezse inmez; terminalde eklemeden sonra sorulur
--no-model       Hiçbir dosya indirme (yalnız metin alanları)
--lcsc-slot      --model için bulunan LCSC verisi LCSC distribütör yuvasına da girsin (--no-lcsc-slot: girmesin; verilmezse terminalde sorulur)
--lcsc KOD       LCSC'de birden çok ürün eşleşirse seçilecek kod (örn. C25804)

Var olan sembole işlem: add ID --distributor X (yuva) ve/veya add ID --model (dosyalar). ID, `list` çıktısındaki numaradır.
  ki-supply-cli add 2 --distributor mouser          2 numaralı sembolün Mouser yuvası (LCSC'ye gidilmez)
  ki-supply-cli add 2 --model                       2 numaralı sembole eksik çizim/footprint/3D indirir; LCSC kodu yuvadan, yoksa üretici
                                                    numarasıyla bulunur: birebir tek ürünse otomatik, belirsizse sorulur (sessiz seçim yok)
Model indirildikten sonra dosyalar geri okunur (verify) ve LCSC verisi yuvaya da girsin mi diye sorulur.
Yazmadan önce kütüphanenin yedeği (.bak) alınır (geri almak için: ki-supply-cli help backup).
Yeni kütüphane ve footprint klasörünü KiCad'de ayrıca tanıtmak gerekir.
""",
        "en": """Adding parts
  ki-supply-cli add GRM155R60J475ME87 C76996 --library PROJECT            preview
  ki-supply-cli add GRM155R60J475ME87 C76996 --library PROJECT   writes

--library        Symbol library name (created as .kicad_sym in the folder of the configured library) or a path
--footprint-library  Separate footprint folder name (.pretty; created next to the configured footprint folder)
--on-duplicate   If it is already in the library: skip (default), new_name, overwrite
--project-dir    A project folder (e.g. Desktop/Projem or D:/KiCad/Projem): Projem.kicad_pro, sym-lib-table, fp-lib-table and, under lib/, Projem.kicad_sym, Projem.pretty, Projem.3dshapes
                 are created there. On the system drive (C:) only the user folder; other drives are free (Windows, Program Files, hidden folders are refused)
--distributor    Individual search: mouser, digikey, farnell, lcsc or tme. ONLY that distributor is queried and only its slot is filled (no LCSC, no files)
--model          Also download the DRAWING, FOOTPRINT and 3D MODEL (LCSC/EasyEDA). Not downloaded unless given; asked in the terminal after adding
--no-model       Download no files (text fields only)
--lcsc-slot      Also write the LCSC data found for --model into the LCSC distributor slot (--no-lcsc-slot: do not; asked in the terminal if omitted)
--lcsc CODE      LCSC code to use when several LCSC products match (e.g. C25804)

On an existing symbol: add ID --distributor X (slot) and/or add ID --model (files). The ID is the number shown by `list`.
  ki-supply-cli add 2 --distributor mouser          Mouser slot of symbol 2 (LCSC is not queried)
  ki-supply-cli add 2 --model                       download the missing drawing/footprint/3D of symbol 2; the LCSC code comes from the slot, else
                                                    from the manufacturer number: one exact match is automatic, otherwise you are asked (never silent)
After a model download the files are read back (verify) and you are asked whether the LCSC data should also go into the slot.
A backup (.bak) of the library is made before writing (to undo: ki-supply-cli help backup).
A new library and footprint folder must be added to KiCad separately.
""",
    },
    "bom": {
        "tr": """BOM dosyası (.xlsx, .xlsm, .csv, .txt)
  ki-supply-cli add-bom bom.xlsx --column H --sheet BOM --library PROJEM            önizleme
  ki-supply-cli add-bom bom.xlsx --column H --sheet BOM --library PROJEM   kütüphaneyi oluşturur
  ki-supply-cli scan-bom bom.xlsx --column H                                  stok sütunları ekler

--column         Üretici numarası sütunu (harf, örn. H). Üretici numarası ya da distribütör numarası olabilir, karışık olabilir
--number-column  İsteğe bağlı ikinci sütun (distribütör numarası); üretici no boşsa kullanılır
--sheet          Excel sayfası adı (boşsa etkin sayfa), --no-header başlık satırı yoksa
--first-row, --last-row   Satır aralığı
Terminalde komut kalan parçalara kendisi devam eder (yapay zekadaki 15'erli sınır yoktur).
add-bom: mükerrerleri eler, yazmadan önce toplu yedek alır, rapor-<ad>.txt dosyası yazar.
scan-bom BOM dosyasını değiştirir (yedeği .bak). Excel dosyası kapalı olmalıdır.
""",
        "en": """BOM file (.xlsx, .xlsm, .csv, .txt)
  ki-supply-cli add-bom bom.xlsx --column H --sheet BOM --library PROJECT            preview
  ki-supply-cli add-bom bom.xlsx --column H --sheet BOM --library PROJECT   builds the library
  ki-supply-cli scan-bom bom.xlsx --column H                                   adds stock columns

--column         Manufacturer-number column (letter, e.g. H). May hold manufacturer or distributor numbers, mixed is fine
--number-column  Optional second column (distributor number), used when the manufacturer number is empty
--sheet          Excel sheet name (active sheet if empty), --no-header if there is no header row
--first-row, --last-row   Row range
In the terminal the command continues through the remaining parts by itself (no 15-part limit as with an AI).
add-bom: removes duplicates, makes one backup before writing, writes a rapor-<name>.txt report.
scan-bom changes the BOM file (backup .bak). The Excel file must be closed.
""",
    },
    "library": {
        "tr": """Kütüphane yönetimi
  ki-supply-cli lib-names                     ayardaki sembol/footprint kütüphaneleri ve 3D klasörü
  ki-supply-cli footprints --query 0603
  ki-supply-cli get GRM155R60J475ME87   sembolün 25 alanı (numaralı), boş olanlar ve eksik distribütörler
  ki-supply-cli find 4.7uF
  ki-supply-cli add-distributors 3      sembolün boş yuvalarını doldurur; kaydı yoksa numara sembol adının sonundan alınır
  ki-supply-cli set GRM155R60J475ME87 Footprint udmu:C_0402_1005Metric
  ki-supply-cli get 2 4                sembol 2'nin 4 numaralı alanı (Datasheet); alan adı da olur: get 2 Datasheet
  ki-supply-cli set 2 3 udmu:SOT-23-5  3 numaralı alanı (Footprint) değiştirir; numaralar get çıktısında
  ki-supply-cli remove GRM155R60J475ME87     (footprint ve 3D dosyalarına dokunmaz; çıktı geride kalanları söyler)
  ki-supply-cli verify GRM155R60J475ME87     yazılanı geri okur: footprint ve 3D dosyası diskte var mı, pin/pad uyumu
  ki-supply-cli footprints --symbol 3        sembolün footprint ve 3D dosyası (var mı, yol); --query ad içinde arar (SOIC-8)
  ki-supply-cli add-distributor 3 --distributor mouser   boş Mouser yuvasını doldurur (yalnız Mouser sorgulanır; --model: dosyalar da)
  ki-supply-cli add-distributor 3 C25804 --distributor lcsc --overwrite footprint
  ki-supply-cli add-distributor 3 RB-1 --custom Robotistan   kendi dağıtıcın (arama yok; kaldırma: remove-distributor --custom)
  ki-supply-cli remove-distributor 3 --distributor lcsc  yuvayı boşaltır; LCSC verisini yenilemek için sonra add-distributor
  ki-supply-cli get 3                                    'Dosyalar' bölümünde eksikler (26 çizim, 27 footprint, 28 3D) görünür
  ki-supply-cli add 3 --model                            çizim, footprint ve 3D'yi indirir (gizli takma ad: fetch 3 27 28 yalnız seçilenleri indirir)
  (diskte var olan sembol/footprint/3D dosyası korunur; --overwrite symbol,footprint,model ya da all ile üstüne yazılır)
  LCSC'de birden çok ürün eşleşirse terminalde liste açılır; betikte/--json'da "seçim gerekli" döner, --lcsc C25804 ile seçilir

Sembol adı ya da herhangi bir parça/distribütör numarasıyla bulunur. Hepsinde --library KÜTÜPHANE verilebilir.
""",
        "en": """Library management
  ki-supply-cli lib-names                     configured symbol/footprint libraries and 3D folder
  ki-supply-cli footprints --query 0603
  ki-supply-cli get GRM155R60J475ME87   the 25 fields of a symbol (numbered), empty ones and missing distributors
  ki-supply-cli find 4.7uF
  ki-supply-cli add-distributors 3      fill the empty slots; with no record the number is taken from the end of the symbol name
  ki-supply-cli set GRM155R60J475ME87 Footprint udmu:C_0402_1005Metric
  ki-supply-cli get 2 4                field number 4 of symbol 2 (Datasheet); the field name works too: get 2 Datasheet
  ki-supply-cli set 2 3 udmu:SOT-23-5  changes field number 3 (Footprint); the numbers are in the get output
  ki-supply-cli remove GRM155R60J475ME87     (does not touch footprint or 3D files; the output lists what stays)
  ki-supply-cli verify GRM155R60J475ME87     read back what was written: footprint and 3D file on disk, pin/pad match
  ki-supply-cli footprints --symbol 3        a symbol's footprint and 3D file (exists, path); --query searches inside the name (SOIC-8)
  ki-supply-cli add-distributor 3 --distributor mouser   fill the empty Mouser slot (only Mouser is queried; --model: files too)
  ki-supply-cli add-distributor 3 C25804 --distributor lcsc --overwrite footprint
  ki-supply-cli add-distributor 3 RB-1 --custom Robotistan   your own distributor (no lookup; remove: remove-distributor --custom)
  ki-supply-cli remove-distributor 3 --distributor lcsc  empty the slot; to refresh LCSC data run add-distributor afterwards
  ki-supply-cli get 3                                    the 'Files' section shows what is missing (26 drawing, 27 footprint, 28 3D)
  ki-supply-cli add 3 --model                            download drawing, footprint and 3D (hidden alias: fetch 3 27 28 downloads only the chosen ones)
  (an existing symbol/footprint/3D file on disk is kept; --overwrite symbol,footprint,model or all replaces it)
  If several LCSC products match, a list opens in the terminal; in scripts/--json "choice needed" is returned, pick with --lcsc C25804

A symbol is found by name or by any part/distributor number. --library LIBRARY works on all of them.
""",
    },
    "backup": {
        "tr": """Yedekler ve geri yükleme
Yazan her komut önce yedek alır: KÜTÜPHANE.kicad_sym.bak. Tek yedek vardır ve her yazımda üstüne yazılır;
toplu işlemde işin başındaki hâl kalır.
  ki-supply-cli restore PROJEM --list           yedekleri listeler
  ki-supply-cli restore PROJEM            yedeği geri yükler
  ki-supply-cli restore PROJEM --backup DOSYA
Geri yüklerken mevcut dosya .bak olur; yeniden geri yüklersen eski hâline döner.
""",
        "en": """Backups and restore
Every command that writes makes a backup first: LIBRARY.kicad_sym.bak. There is one backup, overwritten on every write;
during a batch it keeps the state from before the batch.
  ki-supply-cli restore PROJECT --list          list backups
  ki-supply-cli restore PROJECT           restore the backup
  ki-supply-cli restore PROJECT --backup FILE
Restoring turns the current file into the .bak; restore again to go back.
""",
    },
    "shortcut": {
        "tr": """Kısayol
  ki-supply-cli shortcut --name "ki-supply (İngilizce)" --args "--lang en"
  ki-supply-cli shortcut --name "Proje A" --args "--config-dir D:\\projeA\\ayar --library D:\\projeA\\projeA.kicad_sym"
Windows'ta masaüstüne .lnk, Linux'ta uygulama menüsüne .desktop dosyası oluşturur. --args arayüz argümanlarıdır
(ki-supply --help). --cli verilirse terminal komutu (ki-supply-cli) için kısayol yapar. Elle de yapabilirsiniz:
kısayolun "Hedef" alanına: "C:\\...\\ki-supply.exe" --lang en
""",
        "en": """Shortcut
  ki-supply-cli shortcut --name "ki-supply (English)" --args "--lang en"
  ki-supply-cli shortcut --name "Project A" --args "--config-dir D:\\projectA\\cfg --library D:\\projectA\\projectA.kicad_sym"
Creates a .lnk on the Windows desktop, a .desktop file in the Linux application menu. --args are the desktop app arguments
(ki-supply --help). With --cli it makes a shortcut for the terminal command (ki-supply-cli). You can also do it by hand:
put "C:\\...\\ki-supply.exe" --lang en into the shortcut's Target field.
""",
    },
    "mcp": {
        "tr": """MCP sunucusu (yapay zeka araçları için)
  ki-supply-mcp --install                       LM Studio mcp.json'a ekler
  ki-supply-mcp --install --read-only --lang en  salt okunur ve İngilizce çıktıyla kaydeder
  ki-supply-mcp --config-dir D:\\projeA\\ayar    profil seçer
Araçlar (41): terminaldeki her komutun aynı işi yapan bir aracı vardır: search_part, pick_part, get_part, add_parts, add_from_bom,
scan_bom, list_parts, find_in_library, get_field, update_symbol_field, fill_distributors, add_distributor, fetch_files, remove_distributor, verify_symbol, remove_symbol, list_libraries,
list_footprints, restore_library, set/get_default_library_path, set/get/remove_local_library_path, use_library, config, doctor, check_update,
create_shortcut, i18n_check, status, clear_stage, select_symbol, list_distributors, select_active_library,
get_library_path, set_library_path, configure_distributors, validate_library, init_component, usage_guide. Yazan araçlar onay istemez; dry_run=true yalnız önizler.
--read-only ile yazan araçlar hiç görünmez. Gerçek insan onayı için istemcinin araç çağrısı onayını kullanın.
Model ilk iş usage_guide aracını çağırabilir: rehber araç seçimini ve iş akışlarını anlatır.
""",
        "en": """MCP server (for AI tools)
  ki-supply-mcp --install                       add it to LM Studio's mcp.json
  ki-supply-mcp --install --read-only --lang en  register it read-only with English output
  ki-supply-mcp --config-dir D:\\projectA\\cfg    choose a profile
Tools (41): every terminal command has a tool that does the same job: search_part, pick_part, get_part, add_parts, add_from_bom,
scan_bom, list_parts, find_in_library, get_field, update_symbol_field, fill_distributors, add_distributor, fetch_files, remove_distributor, verify_symbol, remove_symbol, list_libraries,
list_footprints, restore_library, set/get_default_library_path, set/get/remove_local_library_path, use_library, config, doctor, check_update,
create_shortcut, i18n_check, status, clear_stage, select_symbol, list_distributors, select_active_library,
get_library_path, set_library_path, configure_distributors, validate_library, init_component, usage_guide. Tools that write do not ask; dry_run=true only previews.
With --read-only the writing tools do not appear at all. For a real human approval use the client's tool-call approval.
The model can call usage_guide first: the guide explains tool choice and workflows.
""",
    },
    "lmstudio": {
        "tr": """LM Studio ile kullanım
1. ki-supply-mcp --install   (olmazsa LM Studio'da Program > Install > Edit mcp.json'a komutu elle yapıştırın)
2. LM Studio'yu yeniden başlatın; MCP bölümünde ki-supply ve araçları görünmeli.
3. Araç çağırmayı destekleyen, Q4 ve üstü bir model seçin; bağlam uzunluğunu en az 16000 yapın.
4. Örnek istek: "bom.xlsx dosyasındaki H sütunundaki üretici numaralarından PROJEM adında sembol ve footprint kütüphanesi oluştur.
   Önce önizle." Model usage_guide ile aracı seçer; yazmak için sizden onay bekler.
İpuçları: distributor alanını model üretici numarası için doldurmamalı. Küçük modeller her çağrıda yanlış araç seçebilir:
--read-only ile başlayıp güvenli denemek mümkündür.
""",
        "en": """Use with LM Studio
1. ki-supply-mcp --install   (if that fails, paste the command by hand in LM Studio: Program > Install > Edit mcp.json)
2. Restart LM Studio; ki-supply and its tools should appear in the MCP section.
3. Choose a model with tool calling, Q4 or higher; set the context length to at least 16000.
4. Example request: "Build a symbol and footprint library named PROJECT from the manufacturer numbers in column H of bom.xlsx.
   Preview first." The model uses usage_guide to pick the tool and waits for your approval to write.
Tips: leave the distributor field empty unless you want to search ONE distributor. Small models can pick the wrong tool:
you can start safely with --read-only.
""",
    },
    "languages": {
        "tr": """Diller
Arayüz: Türkçe, English, Deutsch. Ayarlar penceresinden ya da ayar dosyasındaki "lang" değerinden seçilir.
Bu açılış için: ki-supply --lang en  (ayar dosyası değişmez). Ortam değişkeni: KI_SUPPLY_LANG=en.
Terminal ve MCP çıktısı: --lang tr|en|de. Çevirisi olmayan iletiler Türkçe kalır. Yardım metinleri Türkçe ve English'tir,
Deutsch için English gösterilir.
Başka dil eklemek için: languages/template.json şablonunu kopyala (GitHub deposunda; MSI kurulumunda kurulum klasöründeki
_internal/languages), dil koduyla adlandır (örn. es.json), çevirileri doldurup ayar klasöründeki languages klasörüne koy. Kendi dilin tarayıcı arayüzünde çalışır.
""",
        "en": """Languages
Desktop app: Türkçe, English, Deutsch. Chosen in the Settings window or by "lang" in the settings file.
For one start: ki-supply --lang en  (settings file unchanged). Environment variable: KI_SUPPLY_LANG=en.
Terminal and MCP output: --lang tr|en|de. Messages without a translation stay Turkish. Help texts are Turkish and English;
German shows English.
To add another language: copy languages/template.json (in the GitHub repository; with the MSI install, in
_internal/languages inside the install folder), name it after the language code (e.g. es.json), fill in the
translations and put it in the languages folder next to your settings file. A custom language works in the browser
interface.
""",
    },
}
TOPIC_ALIASES = {"genel": "overview", "ayar": "config", "ayarlar": "config", "arama": "search", "ekle": "add",
                 "kütüphane": "library", "kutuphane": "library", "yedek": "backup", "kısayol": "shortcut",
                 "kisayol": "shortcut", "lm-studio": "lmstudio", "dil": "languages", "diller": "languages"}
