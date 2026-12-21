# -*- coding: utf-8 -*-
"""ki-supply MCP sunucusu (stdio). Araçlar kısa tutulur; API anahtarları yalnızca ayar dosyasından okunur."""

import argparse
import json
import os
import shutil
import re
import shlex
import subprocess
import sys
import time
import traceback
from pathlib import Path

from . import __version__, core, helptext, ops, service
from .localize import localize
from .service import ServiceError
from .translate import resolve_lang

TOOLS = ("usage_guide", "search_part", "pick_part", "get_part", "add_parts", "add_from_bom", "scan_bom", "list_parts",
         "find_in_library", "get_field", "update_symbol_field", "fill_distributors", "add_distributor", "fetch_files",
         "remove_distributor", "verify_symbol", "remove_symbol", "list_libraries", "list_footprints", "restore_library", "set_default_library_path", "get_default_library_path",
         "set_local_library_path", "get_local_library_path", "remove_local_library_path", "use_library", "config", "doctor",
         "check_update", "create_shortcut", "i18n_check", "status", "clear_stage", "select_symbol", "list_distributors",
         "select_active_library", "get_library_path", "set_library_path", "configure_distributors", "validate_library", "init_component", "add_from_memory")

WRITE_TOOLS = frozenset({"add_parts", "add_from_bom", "scan_bom", "fill_distributors", "add_distributor", "fetch_files", "remove_distributor",
                         "update_symbol_field", "remove_symbol",
                         "restore_library", "set_default_library_path", "set_local_library_path",
                         "remove_local_library_path", "use_library", "create_shortcut", "clear_stage", "select_symbol",
                         "select_active_library", "set_library_path", "configure_distributors", "init_component", "add_from_memory"})

INSTRUCTIONS = (
    "ki-supply: KiCad sembol kütüphanesine parça ekler. Emin değilsen önce usage_guide çağır. Terminaldeki (ki-supply-cli) her komutun "
    "burada aynı işi yapan bir aracı var; işlevler ve ID'ler aynıdır.\n"
    "Araç seçimi: parça ara=search_part (metin: numaralı liste; sipariş numarası: özet), listeden seç=pick_part, dağıtıcıdan yazılacak 25 alan=get_part (kütüphanedeki sembolü GÖSTERMEZ); "
    "ekle=add_parts (parts boşsa son seçilen parça; en çok 15); Excel/CSV BOM'dan kütüphane=add_from_bom; BOM stok taraması=scan_bom; "
    "kütüphanedeki parçalar ve ID'leri=list_parts; ara=find_in_library; kütüphanedeki sembolün alanları (numaralı, 1-25)=get_field; alan düzelt=update_symbol_field; "
    "eksik distribütör=fill_distributors; tek distribütör yuvası ekle/boşalt=add_distributor, remove_distributor; sonradan sembol çizimi/footprint/3D indir=fetch_files; sil=remove_symbol; yedekten geri yükle=restore_library; kütüphane adları=list_libraries; "
    "footprint adları=list_footprints; yazılanı geri okuyup doğrula=verify_symbol.\n"
    "Kütüphane klasörü: set_default_library_path, get_default_library_path (kalıcı), set_local_library_path, get_local_library_path, "
    "remove_local_library_path, use_library (kütüphaneler arası geçiş; yerel seçim KALICIDIR). Her çıktıdaki `target` alanı hangi kütüphaneye gidildiğini (yerel/varsayılan/belirtilen) gösterir: yazmadan önce kullanıcıya söyle, beklenmedikse use_library ile seçenekleri göster. Ayar ve tanı: config, doctor, check_update, create_shortcut, i18n_check.\n"
    "Oturum ve seçim: status (etkin kütüphane, bellekteki parça, seçili bileşen), clear_stage, select_symbol, list_distributors, "
    "select_active_library (LOCAL/DEFAULT), get_library_path, set_library_path (tanımlı yolu overwrite olmadan ezmez), configure_distributors, validate_library, init_component (boş bileşen), add_from_memory (bellekteki parçayı yaz).\n"
    "ID: list_parts her parçaya numara verir; get_field, update_symbol_field, fill_distributors, remove_symbol ID ya da ad kabul eder.\n"
    "PROJE: add_parts project_dir ile yazdığı projeyi okuma/düzeltme araçları (list_parts, get_field, fetch_files, verify_symbol ...) project_dir=aynı klasör verilince görür; etkin kütüphane değişmez.\n"
    "distributor alanını boş bırak (tüm distribütörler sorgulanır). Kullanıcı açıkça TEK distribütörde aramak isterse doldur (bireysel arama: yalnız o distribütör ve LCSC sorgulanır, "
    "diğer yuvalar boş kalır). Dosyalar: add_parts var olan footprint/3D/sembol dosyasına dokunmaz; yenilemek için kullanıcı isterse overwrite=symbol,footprint,model ya da all.\n"
    "Kullanıcı 'Masaüstü/Projem altına kaydet' derse project_dir='Desktop/Projem' ver (library ve footprint_library verme); kullanıcı bir kütüphane "
    "adı söylerse library_name ver. Yol D:/KiCad/Projem gibi başka sürücülerde de olabilir; sistem sürücüsünde (C:) yalnızca kullanıcı klasörü.\n"
    "Kurallar: yazan araçlar onay istemeden yazar (yedek alınır); dry_run=true yalnız önizler. Yazmadan önce ne yapacağını kullanıcıya söyle. "
    "Sembol çizimi, footprint ve 3D model (LCSC/EasyEDA) İSTEĞE BAĞLIDIR ve KENDİLİĞİNDEN İNMEZ (Otomatik ya da bireysel arama, add_distributor): "
    "eklemeden sonra kullanıcıya indirilsin mi diye SOR; isterse model=true ver ya da fetch_files çağır. "
    "LCSC ürünü birebir tek eşleşmeyse kendiliğinden bulunur; birden çok ya da birebir olmayan aday varsa sonuç 'seçim gerekli' olur: adayları göster, kullanıcıya seçtir, lcsc=KOD ile tekrarla. "
    "LCSC verisinin LCSC yuvasına da girmesini kullanıcı isterse lcsc_slot=true ver. "
    "pending_choices: tüm distribütörlerde aramada birebir olmayan ya da birden çok eşleşme varsa o yuva SESSİZCE seçilmez, boş kalır ve sonuçta "
    "pending_choices listelenir. Görev sonunda bunları adaylarıyla kullanıcıya listele; onaylarsa add_distributor(symbol, distributor, number=seçilen sipariş/üretici no, "
    "on_mismatch=add) ile yaz, onaylamazsa boş geç. "
    "Numara farkı (on_mismatch): varsayılan skip eklemez ve numaraları bildirir; farkı kullanıcıya göster, onaylarsa on_mismatch=add ile tekrarla. "
    "API anahtarı isteme ve yazma. Hata mesajını olduğu gibi aktar, aynı çağrıyı körlemesine tekrarlama. Çıktıda 'next' varsa orada yazanla devam et. "
    "Numara uydurma; her çağrıdan sonra tek satır özet ver.\n"
    "DÜRÜSTLÜK: (1) Araç yolu, kaynağı ya da numarayı değiştirdiyse (requested/resolved, source, from_cache, list_id) HEMEN kullanıcıya söyle ve "
    "'bu doğru yer mi?' diye sor. (2) Birden çok uygun parça varsa listeyi göster ve kullanıcıya seçtir; pick_part'ı yalnız kullanıcı bir satırı "
    "söyledikten sonra çağır ('Otomatik' alanları doldurmak demektir, parça seçmek değil); numara verirken hangi listeye (list_id, source) ait olduğunu söyle. "
    "(3) 'Eklendi' dosyanın iyi olduğunu göstermez: verify_symbol ile geri oku; neyi doğruladığını ve neyi doğrulayamadığını AYRI söyle, doğrulayamadığını 'tamam' diye geçme. "
    "(4) remove_symbol footprint ve 3D dosyalarını silmez, silinen ID'ler yeniden verilir; list_footprints adın içinde arar (paket adıyla: SOIC-8). "
    "(5) Kullanıcının cümlesi iki anlama geliyorsa tahmin etme; iki seçeneği yan yana yazıp sor.")

GUIDE = """ki-supply kullanım rehberi

1) HANGİ İŞ İÇİN HANGİ ARAÇ (terminaldeki komutla aynı işlev)
- Parça aramak (yazmaz): search_part. Metin verirsen numaralı liste gelir, pick_part ile bir satır seçilir; sipariş numarası ya da tek sonuçta
  özet gelir (her distribütör için stok adedi, 1 adetlik birim fiyat, sipariş no, açıklama). get_part: dağıtıcıdan yazılacak 25 alan ve 5 distribütör yuvası (kütüphanedeki sembolü göstermez; onu get_field gösterir).
- Eklemek: add_parts (parts=[numaralar], en çok 15; parts boşsa en son search_part/pick_part ile gösterilen parça). Önizleme için dry_run=true.
- Excel/CSV BOM dosyasının bir sütunundan kütüphane: add_from_bom (path, mpn_column). BOM stok taraması: scan_bom.
- Kütüphanedeki parçalar: list_parts (ID'lerle), find_in_library, get_field. ID ya da ad kullanılır.
- Düzeltme ve silme: update_symbol_field (Value, Footprint, Datasheet ...), fill_distributors (tüm eksikler), add_distributor (tek distribütör yuvasını doldur), fetch_files (var olan sembole sonradan sembol çizimi 26, footprint 27, 3D 28 indir), remove_distributor (yuvayı boşalt), remove_symbol (ID ya da ad listesi).
- Yedekten geri yükleme: restore_library (list_only=true yedekleri gösterir).
- Oturum: status, clear_stage, select_symbol, list_distributors; kütüphane modu: select_active_library (local/default), get_library_path,
  set_library_path (yol tanımlıysa overwrite=true gerekir; önce kullanıcıya sor); anahtar alanları: configure_distributors; dosya denetimi: validate_library; boş bileşen: init_component; bellekteki parçayı yaz: add_from_memory (önce dry_run, onay).
- Kütüphane klasörü: set_default_library_path (kalıcı), set_local_library_path (yerel; kalıcıdır, varsayılanın önüne geçer, use_library ile değişir), get_default_library_path, get_local_library_path, remove_local_library_path.
- Ayar ve tanı: config (path, show, get, set, unset; API anahtarları yazılmaz), doctor, check_update, create_shortcut, i18n_check.
- Adları öğrenmek: list_libraries (kütüphaneler ve klasörler), list_footprints. Yazılanı geri okuyup doğrulamak: verify_symbol.

2) GÜVENLİK
- Yazan araçlar onay istemez ve hemen yazar; her yazmadan önce yedek alınır, restore_library geri alır, --read-only kipinde yazan araçlar kapalıdır.
  Bu bir kural olarak yazılıdır, kod zorlamaz: yazmadan önce ne yapacağını kullanıcıya söyle, kullanıcı baştan "yaz/ekle" dediyse devam et.
- dry_run=true hiçbir şey yazmaz. API anahtarı isteme ve yazma; anahtarlar yalnız ayar dosyasındadır (config show gizli gösterir).

3) İŞ AKIŞLARI
- Liste: add_parts ile gruplar halinde (en çok 15). Her grup sonrası tek satır özet. Hatalı parça atlanır.
- BOM dosyası: add_from_bom önce dry_run=true (sayfa, sütun, parça sayısı doğru mu), sonra dry_run olmadan. Çıktıda 'next' varsa orada yazan
  first_row ile aynı çağrıyı tekrarla. Bitince rapor dosyasının yolunu ver.
- Ayrı kütüphane: kullanıcı bir ad söylediyse library=ad, ayrı footprint klasörü istediyse footprint_library=ad.
- LCSC dosyaları (sembol çizimi, footprint, 3D) isteğe bağlıdır ve kendiliğinden inmez (model boşsa = false; yalnız metin alanları yazılır):
  kullanıcıya indirilsin mi diye sor; isterse add_parts'ta model=true ya da sonradan fetch_files;
  birden çok LCSC adayı varsa adayları kullanıcıya göster, lcsc=KOD ile tekrarla; LCSC verisinin yuvaya da girmesi için lcsc_slot=true.
- Proje klasörü: "Masaüstü/Projem altına kaydet" denirse project_dir='Desktop/Projem' ver (library ve footprint_library verme); kullanıcı kütüphane adı
  verdiyse library_name. Dosyalar lib/<ad>.kicad_sym, .pretty, .3dshapes olur; .kicad_pro, sym-lib-table, fp-lib-table de oluşur (taşınabilir,
  yollar ${KIPRJMOD}). Yol başka sürücülerde (D:, harici disk) olabilir; C:'de yalnız kullanıcı klasörü.
- Arama listesi: search_part(text) → numaralı liste (more=true devamı) → pick_part(number) → özet → add_parts(parts=[]) o parçayı ekler.

4) HATALAR
- distributor alanını boş bırak; yalnız kullanıcı TEK distribütörde aramak isterse doldur (o distribütör + LCSC sorgulanır, diğer yuvalar boş kalır).
- "seçim gerekli": LCSC'de birden çok ürün çıktı; adayları (candidates) kullanıcıya göster, o seçsin, seçilen kodla lcsc=KOD vererek tekrarla; kendin seçme.
- "zaten var / atlandı": parça kütüphanede; kullanıcıya söyle, üzerine yazmak için kullanıcıdan açık istek bekle (on_duplicate).
- "üretici numaraları farklı": eklenmedi, numaralar yazılıdır; farkı kullanıcıya göster; onaylarsa on_mismatch=add ile tekrarla.
- "API anahtarı yok" ya da "bağlantı hatası": kullanıcıya söyle; en fazla bir kez yeniden dene.
- "Kütüphane klasörü seçilmemiş": kullanıcıdan klasör ve ad iste, set_default_library_path çağır.
- Bulunamayan numara: uydurma, listeye "bulunamadı" olarak yaz.

5) DÜRÜSTLÜK (bu araçla yapılan testlerde görülen hatalar)
- Yol değişti mi? set_local_library_path / add_parts çıktısındaki `requested` ile `resolved` farklıysa (eşlenmiş ağ sürücüsü, bağlantı) bunu
  kullanıcıya hemen söyle: "bu doğru yer mi?"
- Arama sonucunun `source`, `from_cache`, `list_id` alanlarına bak; kullanıcıya hangi distribütörden ve hafızadan mı geldiğini söyle. pick_part'a
  list_id ver; "Liste değişti" hatası gelirse yeniden ara. Kullanıcı kaynak beklediğinden başkasıysa (örn. Digi-Key yerine LCSC) söyle.
- Kullanıcı adına seçim yapma: birden çok uygun parça varsa listeyi göster ve sor. "Otomatik" alanları kendisi doldurmak demektir, parçayı seçmek değil.
- "Eklendi" yazan çıktı dosyanın iyi olduğunu göstermez. verify_symbol ile geri oku (alanlar, çizim, footprint ve 3D dosyası, pin/pad). Neyi doğruladığını ve
  neyi doğrulayamadığını (dosya sistemine erişimin yoksa dosya içeriğini, KiCad'deki görünümü) ayrı ayrı söyle.
- Gizli sınırlar: remove_symbol footprint ve 3D dosyalarına dokunmaz (çıktıdaki files_left_on_disk); silinen ID'ler sonraki eklemede yeniden verilir, eski ID'ye
  güvenme; list_footprints adın İÇİNDE arar ve adlar paket adıyla başlar (NE555 değil SOIC-8, DIP-8 ile ara; sembolün footprint'i için symbol ver).
  İlk sonuca güvenme, farklı sorgularla yeniden dene.
- Kullanıcı kısa ve net yazar. Cümle iki anlama geliyorsa tahmin yürütme; iki seçeneği yan yana yazıp sor.
"""

INSTRUCTIONS_EN = (
    "ki-supply: adds parts to a KiCad symbol library. If unsure, call usage_guide first. Every command of the terminal tool (ki-supply-cli) "
    "has a tool here that does the same job; functions and IDs are identical.\n"
    "Tool choice: search a part=search_part (text: numbered list; order number: summary), choose from the list=pick_part, 25 fields to be written from the distributors=get_part (does NOT show the symbol in the library); "
    "add=add_parts (empty parts = last chosen part; 15 at most); library from an Excel/CSV BOM=add_from_bom; BOM stock scan=scan_bom; "
    "parts in the library with IDs=list_parts; search=find_in_library; fields of the symbol in the library (numbered, 1-25)=get_field; fix a field=update_symbol_field; "
    "missing distributors=fill_distributors; one distributor slot add/empty=add_distributor, remove_distributor; download drawing/footprint/3D later=fetch_files; delete=remove_symbol; restore a backup=restore_library; library names=list_libraries; "
    "footprint names=list_footprints; read back and verify what was written=verify_symbol.\n"
    "Library folder: set_default_library_path, get_default_library_path (permanent), set_local_library_path, get_local_library_path, "
    "remove_local_library_path, use_library (switch between libraries; the local choice is PERSISTENT). The `target` field of every output names the library used (yerel=local, varsayılan=default, belirtilen=given in the call): tell the user before writing; if unexpected, show the options with use_library. Settings and diagnostics: config, doctor, check_update, create_shortcut, i18n_check.\n"
    "Session and selection: status (active library, part in memory, selected component), clear_stage, select_symbol, list_distributors, "
    "select_active_library (LOCAL/DEFAULT), get_library_path, set_library_path (never overwrites a set path without overwrite), configure_distributors, validate_library, init_component (empty component), add_from_memory (write the part in memory).\n"
    "IDs: list_parts numbers each part; get_field, update_symbol_field, fill_distributors, remove_symbol accept an ID or a name.\n"
    "PROJECT: the read/edit tools (list_parts, get_field, fetch_files, verify_symbol ...) see the project add_parts wrote with project_dir when given the same project_dir; the active library is not changed.\n"
    "Leave the distributor field empty (all distributors are queried). Fill it only if the user explicitly wants to search ONE distributor "
    "(individual search: only that distributor and LCSC are queried, the other slots stay empty). Files: add_parts never touches an existing footprint/3D/symbol file; "
    "to replace them, only if the user asks: overwrite=symbol,footprint,model or all.\n"
    "If the user says 'save under Desktop/Projem' pass project_dir='Desktop/Projem' (not library or footprint_library); if the user names a library "
    "pass library_name. The path may be on other drives (D:/KiCad/Projem); on the system drive (C:) only the user folder.\n"
    "Rules: tools that write do so without asking (a backup is made); dry_run=true only previews. Tell the user what you are about to do before writing. "
    "The symbol drawing, footprint and 3D model (LCSC/EasyEDA) are OPTIONAL and are NEVER downloaded by themselves (automatic or individual search, add_distributor): "
    "after adding ASK the user whether to download them; if yes pass model=true or call fetch_files. "
    "The LCSC product is found by itself only when there is exactly one exact match; with several or inexact candidates the result is 'choice needed': show the candidates, let the user choose, repeat with lcsc=CODE. "
    "Pass lcsc_slot=true if the user also wants the LCSC data written into the LCSC slot. "
    "pending_choices: in an all-distributor search an inexact match or several matches are NEVER chosen silently; that slot stays empty and the result lists "
    "pending_choices. At the end of the task list them with their candidates to the user; if approved write with add_distributor(symbol, distributor, "
    "number=chosen order/manufacturer no, on_mismatch=add), otherwise leave them empty. "
    "Number mismatch (on_mismatch): default skip does not add and reports the numbers; show the difference to the user, repeat with on_mismatch=add if approved. "
    "Never ask for or write API keys. Pass error messages on as they are, do not blindly repeat a call. If the output has 'next', continue with what it says. "
    "Never invent numbers; give a one-line summary after each call.\n"
    "HONESTY: (1) If a tool changed a path, source or number (requested/resolved, source, from_cache, list_id), tell the user IMMEDIATELY and ask "
    "'is this the right place?'. (2) If several parts fit, show the list and let the user choose; call pick_part only after the user names a row "
    "('Automatic' means filling the fields, not choosing the part); when giving a number say which list (list_id, source) it belongs to. "
    "(3) 'Added' does not show the file is good: read it back with verify_symbol; say separately what you verified and what you could not, never wave the latter through as 'ok'. "
    "(4) remove_symbol does not delete footprint and 3D files, deleted IDs are reused; list_footprints searches inside the name (with the package: SOIC-8). "
    "(5) If the user's sentence has two meanings do not guess; write both options side by side and ask.")

GUIDE_EN = """ki-supply usage guide

1) WHICH TOOL FOR WHICH JOB (same function as the terminal command)
- Search a part (writes nothing): search_part. With text you get a numbered list, choose a row with pick_part; with an order number or a single hit
  you get a summary (stock, unit price for 1 piece, order number and description per distributor). get_part: the 25 fields and 5 distributor slots to be written from the distributors (does not show the library symbol; get_field does).
- Add: add_parts (parts=[numbers], 15 at most; empty parts = the part last shown by search_part/pick_part). dry_run=true previews.
- A column of an Excel/CSV BOM file becomes a library: add_from_bom (path, mpn_column). BOM stock scan: scan_bom.
- Parts in the library: list_parts (with IDs), find_in_library, get_field. An ID or a name works.
- Fix and delete: update_symbol_field (Value, Footprint, Datasheet ...), fill_distributors (all missing), add_distributor (fill one distributor slot), fetch_files (download symbol drawing 26, footprint 27, 3D 28 for an existing symbol later), remove_distributor (empty a slot), remove_symbol (list of IDs or names).
- Restore from a backup: restore_library (list_only=true shows the backups).
- Session: status, clear_stage, select_symbol, list_distributors; library mode: select_active_library (local/default), get_library_path,
  set_library_path (a set path needs overwrite=true; ask the user first); key fields: configure_distributors; file check: validate_library; empty component: init_component; write the part in memory: add_from_memory (dry_run first, then ask).
- Library folder: set_default_library_path (permanent), set_local_library_path (local; persistent, overrides the default, changed with use_library), get_default_library_path, get_local_library_path, remove_local_library_path.
- Settings and diagnostics: config (path, show, get, set, unset; API keys are not written), doctor, check_update, create_shortcut, i18n_check.
- Learn names: list_libraries (libraries and folders), list_footprints. Read back and verify what was written: verify_symbol.

2) SAFETY
- Tools that write do so without asking; a backup is made before every write, restore_library undoes it, in --read-only mode the writing tools are off.
  This is written as a rule, the code does not enforce it: tell the user what you will do before writing; if the user said "write/add" from the start, go on.
- dry_run=true writes nothing. Never ask for or write API keys; keys live only in the settings file (config show masks them).

3) WORKFLOWS
- List: add_parts in groups (15 at most). One line summary per group. A failing part is skipped.
- BOM file: add_from_bom first with dry_run=true (are sheet, column and part count right?), then without dry_run. If the output has 'next',
  repeat the same call with the first_row it names. At the end give the path of the report file.
- Separate library: if the user names one use library=name, and footprint_library=name for a separate footprint folder.
- The LCSC files (symbol drawing, footprint, 3D) are optional and never downloaded by themselves (empty model = false; only the text fields are written):
  ask the user whether to download them; if yes model=true in add_parts or fetch_files later;
  with several LCSC candidates show them to the user and repeat with lcsc=CODE; lcsc_slot=true also writes the LCSC data into the slot.
- Project folder: for "save under Desktop/Projem" pass project_dir='Desktop/Projem' (not library or footprint_library); library_name if the user names a library.
  Files become lib/<name>.kicad_sym, .pretty, .3dshapes; .kicad_pro and the lib-table files are created too (portable, paths use ${KIPRJMOD}).
  The path may be on other drives (D:, external disk); on C: only the user folder.
- Search list: search_part(text) → numbered list (more=true for the rest) → pick_part(number) → summary → add_parts(parts=[]) adds that part.

4) ERRORS
- Leave the distributor field empty; fill it only if the user wants to search ONE distributor (that distributor + LCSC are queried, the other slots stay empty).
- "choice needed": several LCSC products matched; show the candidates to the user, let the user choose, repeat with lcsc=CODE; do not choose yourself.
- "already exists / skipped": the part is in the library; tell the user, wait for an explicit request before overwriting (on_duplicate).
- "manufacturer numbers differ": not added, the numbers are in the message; show the difference to the user; repeat with on_mismatch=add if approved.
- "no API key" or "connection error": tell the user; retry at most once.
- "No library folder is chosen": ask the user for a folder and a name, call set_default_library_path.
- A number that is not found: do not invent one, list it as "not found".

5) HONESTY (mistakes seen in tests of this tool)
- Did the path change? If `requested` and `resolved` differ in the output of set_local_library_path / add_parts (mapped network drive, link), tell the user
  immediately: "is this the right place?"
- Look at `source`, `from_cache`, `list_id` of a search result; tell the user which distributor it came from and whether from memory. Give pick_part the
  list_id; on "The list has changed" search again. If the source is not what the user expected (e.g. LCSC instead of Digi-Key) say so.
- Never choose for the user: if several parts fit, show the list and ask. "Automatic" means the tool fills the fields itself, not that it picks the part.
- An output saying "added" does not show the file is good. Read it back with verify_symbol (fields, drawing, footprint and 3D file, pins/pads). Say separately what you
  verified and what you could not (with no file-system access: the file contents, the look in KiCad).
- Hidden limits: remove_symbol does not touch footprint and 3D files (files_left_on_disk in the output); deleted IDs are reused by the next add, do not trust an old ID;
  list_footprints searches INSIDE the name and names start with the package (not NE555 but SOIC-8, DIP-8; give symbol for a symbol's footprint).
  Do not trust the first result, retry with different queries.
- The user writes short and clear. If a sentence has two meanings do not guess; write both options side by side and ask.
"""

DESC_EN = {
    "usage_guide": "Usage guide: which tool for which job, safety rules, workflows, error cases. topic: a help topic of the terminal tool. If unsure, call this first.",
    "search_part": "Search a part (writes nothing). text: free text; with several candidates the user gets a selection window and the summary of the chosen part comes back (the agent cannot choose). Order number or single hit: summary. distributor (mouser, digikey, farnell, lcsc, tme): one distributor. more, refresh. selection='agent' ONLY after the user said 'you choose'; user_said=the user's words.",
    "pick_part": "Choose row number of the last search_part list and search it at all distributors (summary).",
    "get_part": "Show the 25 fields and 5 distributor slots that would be written for a part from the distributors (writes nothing). It does NOT show a symbol already in the library; use get_field for that.",
    "add_parts": "Add parts FOUND by search_part to the library; it queries no distributor itself (an unsearched number is skipped). Backup made, writes without asking; dry_run=true only previews. parts: numbers (15 at most), empty = last shown. library, footprint_library, project_dir (Desktop/Projem), library_name. on_duplicate: skip/new_name/overwrite. on_mismatch: skip/add. model: download drawing/footprint/3D (empty: NOT downloaded; ask the user). overwrite: symbol, footprint, model or all. lcsc: chosen LCSC code. lcsc_slot: also write the LCSC data into the slot.",
    "add_from_bom": "Build a LIBRARY from the numbers in one column of a BOM file (.xlsx/.csv). mpn_column: letter (H) or header name; empty = found from the header. dry_run=true writes nothing; continue with the 'next' in the output. library, footprint_library, project_dir, library_name as in add_parts.",
    "scan_bom": "STOCK scan of a BOM file (.xlsx/.csv): writes the stock columns into a SEPARATE file (output; empty = <name>_stock.<ext>), the original BOM is not changed. No library. mpn_column empty = found from the header. distributor: mouser/digikey/farnell/lcsc/tme/all. dry_run=true writes nothing.",
    "list_parts": "List the parts of the library (reads): ID, symbol, MPN, status, filled slots; pages of 50. page: 'next' / 'previous' / 'first' (moves from the last page; empty = always the first page), has_next and has_previous say more. limit, offset optional. filter: a word in name, MPN or fields. IDs work in get_field, update_symbol_field, remove_symbol.",
    "find_in_library": "Search the library (reads): symbol name, value, description, footprint and all numbers.",
    "get_field": "List the 25 fields of a symbol (numbered) or show one field (reads). query: ID, name or any part/distributor number; field: empty = all; field name (Footprint) or number (1-25, e.g. 4 = Datasheet). With all fields, `files` says which files exist. info=true: saved info text and picture.",
    "update_symbol_field": "Change ONE field of a symbol (name or number 1-25: Value=2, Footprint=3 ...); another name creates a CUSTOM field. query: ID or name. visible: true show, false hide. dry_run=true only shows old/new value; a backup is made.",
    "fetch_files": "Download the symbol drawing (26), footprint (27) and 3D model (28) of an EXISTING symbol afterwards, via its LCSC number (EasyEDA). symbol: ID/name. files: e.g. ['27','28'] or names; empty = everything missing. Existing files are kept unless overwrite (symbol, footprint, model, all). dry_run=true only plans. lcsc: LCSC code (else from the slot or found by manufacturer number). lcsc_slot: also write the LCSC data into the slot.",
    "add_distributor": "Fill the EMPTY slot of ONE distributor in a symbol (filled fields untouched). symbol: ID/name. distributor: mouser, digikey, farnell, lcsc, tme. number: lookup number (empty: manufacturer no). dry_run previews. on_mismatch: skip/add. model=true: also download drawing/footprint/3D. overwrite: symbol, footprint, model, all. lcsc: chosen LCSC code. lcsc_slot: LCSC into the slot. custom=true: own distributor, no lookup.",
    "remove_distributor": "Empty ONE distributor slot (number and manufacturer number) of a symbol; other slots do not move. symbol: ID or name. distributor: mouser, digikey, farnell, lcsc, tme. dry_run=true only shows.",
    "fill_distributors": "Fill the empty distributor slots (Mouser, Digi-Key, Farnell, LCSC) of ONE symbol from its manufacturer number. query: ID or name. dry_run=true only previews; filled fields are not touched.",
    "remove_symbol": "DELETE symbols (symbols: IDs/names). With field, not the symbol but a CUSTOM field of one symbol is deleted (mandatory and the 25 fields are protected). dry_run=true only shows; a backup is made; footprint/3D files are not touched.",
    "list_libraries": "List the configured symbol library, the others in the same folder, footprint libraries and the 3D folder. If you do not know a library name, call this first.",
    "list_footprints": "List footprint names (reads). query matches INSIDE the name (names start with the package: SOIC-8, DIP-8, 0603; falls back to the description). With symbol (ID/name) it shows that symbol's footprint and 3D file (exists, path).",
    "verify_symbol": "Read a written symbol BACK and check it (reads): fields, drawing, footprint and 3D file on disk (size), pin/pad match. Each check is ok/warning/error/not verifiable; 'not_verified' lists what the tool cannot check. Do not trust 'added'; verify with this. symbol: ID/name.",
    "restore_library": "Restore the library from a backup (the previous file becomes the .bak). list_only=true lists the backups; backup: a file from that list; dry_run=true only shows the plan.",
    "set_default_library_path": "Choose the permanent default library folder and library name (an existing library, .pretty and 3D folder are detected by name; else lib/ with .kicad_pro and lib-tables is created). Also used by the desktop app.",
    "get_default_library_path": "Show the permanent default library folder.",
    "set_local_library_path": "Choose a local library folder and name; it is persistent and overrides the default until removed (remove_local_library_path or use_library default).",
    "get_local_library_path": "Show the local library folder.",
    "use_library": "Switch between libraries: with no choice it lists the active target and the options (default and local; there are only these two); choice = option number, 'default' (drop the local choice) or a folder path. The choice is persistent and shared by terminal, app and MCP; every output has a `target` field naming the library used.",
    "remove_local_library_path": "Drop the local folder choice; the default library is used again.",
    "config": "Settings: action path | show | get | set | unset (key, value). API keys are shown masked and cannot be written here.",
    "doctor": "Check the installation (settings, keys, folders, packages; online=true also the network).",
    "check_update": "Check PyPI for a newer version.",
    "create_shortcut": "Create a desktop/menu shortcut with the given arguments (print_only=true only shows what it would do).",
    "i18n_check": "Find interface texts without a translation (developer tool).",
    "status": "Session state: active library (LOCAL/DEFAULT) and its path, the searched part in memory (staged_item), the selected component, API status of the distributors.",
    "clear_stage": "Clear the searched part in memory (staged_item) and the selected component; library files are not touched.",
    "select_symbol": "Select a component of the library (selected_component; in the terminal the next add/get/set work without an ID). symbol: ID or name; empty shows the selection.",
    "list_distributors": "List the distributors and their API key status (Configured/Unconfigured); key values are never shown.",
    "select_active_library": "Make LOCAL or DEFAULT the active library (mode: local/default; empty shows the state). Does not overwrite a set path; if the path is not set give path (name: library name).",
    "get_library_path": "Show the LOCAL and/or DEFAULT library paths. which: local, default, all.",
    "set_library_path": "Set the LOCAL or DEFAULT library folder (which: local/default). If a path is already set it is not changed without overwrite=true; ask the user.",
    "configure_distributors": "Status of the settings (API keys are never shown: (set) or XXXXX = missing). The user enters keys in the terminal with ki-supply-cli configure; never ask for or write keys.",
    "add_from_memory": "Write the part ACCUMULATED in memory by search_part (no distributor query): into symbol (ID/name) or the selected component, empty fields only (overwrite=true: filled ones too), otherwise as a new component. Show the plan with dry_run=true first, write after the user agrees. list_only=true: the parts in memory.",
    "init_component": "Open an EMPTY component (no distributor is queried): 25 empty fields (Reference U), template drawing. id: wanted ID (empty = first free); name: symbol name. Fill the fields later with update_symbol_field, the slots with add_distributor.",
    "validate_library": "Check the library file (reads): syntax, duplicate symbol names, mandatory KiCad fields (Reference, Value, Footprint, Datasheet), extends target.",
}
READ_ONLY_NOTE = {"tr": "\nSALT OKUNUR MOD: yazan araçlar kapalı; yalnız ara, listele, oku.",
                  "en": "\nREAD-ONLY MODE: the tools that write are disabled; search, list and read only."}

# Terminaldeki her komutun MCP karşılığı (eşitlik testi bunu denetler)
COMMAND_TOOLS = {"help": "usage_guide", "config": "config", "doctor": "doctor", "search": "search_part", "pick": "pick_part",
                 "part": "get_part", "add": "add_parts", "create-from-bom": "add_from_bom", "scan-bom": "scan_bom",
                 "add-distributors": "fill_distributors", "add-distributor": "add_distributor", "fetch": "fetch_files", "remove-distributor": "remove_distributor",
                 "find": "find_in_library", "set": "update_symbol_field",
                 "remove": "remove_symbol", "list": "list_parts", "get": "get_field",
                 "set-default-library-path": "set_default_library_path", "get-default-library-path": "get_default_library_path",
                 "set-local-library-path": "set_local_library_path", "get-local-library-path": "get_local_library_path",
                 "remove-local-library-path": "remove_local_library_path", "use": "use_library", "lib-names": "list_libraries",
                 "footprints": "list_footprints", "verify": "verify_symbol", "restore": "restore_library", "shortcut": "create_shortcut",
                 "check-update": "check_update", "i18n-check": "i18n_check", "status": "status", "clear-stage": "clear_stage",
                 "select": "select_symbol", "list-distributors": "list_distributors", "select-active-lib": "select_active_library",
                 "get-lib-path": "get_library_path", "libraries": "get_library_path", "set-lib-path": "set_library_path",
                 "configure": "configure_distributors", "validate-lib": "validate_library", "init": "init_component", "add_model": "fetch_files", "add-from-memory": "add_from_memory"}
# Yalnız ekran işi olduğu için MCP'de karşılığı olmayan CLI öğeleri: ok tuşlu menü, renk, dönen gösterge, e/Enter sorusu.
# Bunların yerine: liste + pick_part, düz JSON, on_mismatch parametresi.

_NO_LIBRARY_FUNCS = ("search_part", "get_part", "list_libraries")      # kütüphane klasörü bozuksa da çalışsın


# ---------------------------------------------------------------------------
# Tek araçlı mod (--single): terminal komutu metin olarak verilir, ki-supply-cli ayrı işlemde çalışır
# ---------------------------------------------------------------------------
SINGLE_TOOL = "ki-supply-mcp"
SINGLE_DESC = {
    "tr": "ki-supply terminal komutu çalıştırır (KiCad kütüphanesine parça arar/ekler). command örnekleri: 'status' (hedef kütüphane), "
          "'search \"NE555DR\"', 'pick 2 --skip mouser', 'add-from-memory --dry-run', 'find 555', 'get 12', 'help set'. Yazan komutu kullanıcı onaylayınca --yes ile ver.",
    "en": "Run a ki-supply terminal command (search/add parts in a KiCad library). command examples: 'status' (target library), "
          "'search \"NE555DR\"', 'pick 2 --skip mouser', 'add-from-memory --dry-run', 'find 555', 'get 12', 'help set'. After the user agrees, write with --yes.",
}
SINGLE_READ_COMMANDS = {"help", "search", "pick", "part", "find", "list", "get", "status", "list-distributors", "footprints", "verify",
                        "validate-lib", "lib-names", "doctor"}


def split_command(command):
    """Komut metnini parçalar; ters bölü kaçış sayılmaz (Windows yolları bozulmaz)."""
    lex = shlex.shlex(command or "", posix=True)
    lex.whitespace_split, lex.escape, lex.commenters = True, "", ""
    try:
        args = list(lex)
    except ValueError as e:
        raise ServiceError(f"Komut okunamadı: {e}")
    if args and args[0] in ("ki-supply-cli", SINGLE_TOOL):
        args = args[1:]
    return args or ["help"]


def for_single_tool(text, cmd=""):
    """Ortak iletilerdeki MCP araç adları tek araçta yoktur: "(MCP: ...)" ekleri atılır, araç adları terminal komutuna çevrilir."""
    text = re.sub(r" \(MCP: [^()]*\)", "", text)
    text = re.sub(r" / lcsc=(KOD|CODE)", "", text)
    text = re.sub(r"\blcsc=(KOD|CODE)", r"--lcsc \1", text)
    names = {tool: command for command, tool in COMMAND_TOOLS.items() if "_" in tool}
    text = re.sub(r"\b(" + "|".join(names) + r")\b", lambda m: names[m.group(1)], text)
    if cmd == "add-from-memory":                       # betikte yazım onayı --yes ister
        for old, new in (("dry-run olmadan tekrarla", "--dry-run yerine --yes ile tekrarla"),
                         ("again without dry-run", "again with --yes instead of --dry-run")):
            text = text.replace(old, new)
    return text


def run_cli(command, read_only=False, lang="tr"):
    args = split_command(command)
    cmd = args[0]
    if cmd in ("configure", "shortcut") or (cmd == "config" and {"set", "unset"} & set(args)) or any(a.startswith("--config-dir") for a in args):
        raise ServiceError("Bu komut MCP üzerinden çalıştırılmaz; kullanıcı terminalde ki-supply-cli ile yapar.")
    approved = "--model-ok" in args
    args = [a for a in args if a != "--model-ok"]
    if model_needs_approval((cmd in ("add_model", "fetch") or "--model" in args) and "--dry-run" not in args, approved):
        raise ServiceError("Hiçbir şey yazılmadı: model indirme ayarda kapalı. Kullanıcıya sor; evet derse komutu --model-ok ile tekrarla.")
    if read_only and cmd not in SINGLE_READ_COMMANDS:
        raise ServiceError("Salt okunur mod: bu komut kapalı.")
    if getattr(sys, "frozen", False):
        exe = Path(sys.executable).with_name("ki-supply-cli" + Path(sys.executable).suffix)
        base = [str(exe)]
    else:
        base = [sys.executable, "-m", "ki_supply.cli"]
    try:
        done = subprocess.run(base + args + ["--lang", lang], stdin=subprocess.DEVNULL, capture_output=True, timeout=600,
                              env=dict(os.environ, PYTHONIOENCODING="utf-8", NO_COLOR="1"),
                              creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except (OSError, subprocess.TimeoutExpired) as e:
        raise ServiceError(f"Komut çalıştırılamadı: {e}")
    out = done.stdout.decode("utf-8", "replace").strip()
    err = done.stderr.decode("utf-8", "replace").strip()
    if done.returncode:
        raise ServiceError(for_single_tool("\n".join(x for x in (out, err) if x), cmd) or f"Komut hata verdi (çıkış {done.returncode}).")
    return for_single_tool("\n".join(x for x in (out, err) if x), cmd)


def build_single_server(read_only=False, lang="tr"):
    from mcp.server.mcpserver import MCPServer
    from mcp.server.mcpserver.exceptions import ToolError
    key = "tr" if lang == "tr" else "en"
    mcp = MCPServer("ki-supply", instructions=SINGLE_DESC[key] + (READ_ONLY_NOTE[key] if read_only else ""))

    @mcp.tool(name=SINGLE_TOOL, description=SINGLE_DESC[key])
    def run_command(command: str) -> str:
        try:
            return run_cli(command, read_only=read_only, lang=lang)
        except ServiceError as e:
            raise ToolError(localize(str(e), lang))
    return mcp


# Varsayılan olarak sunulan araçlar (--all: hepsi). Kalanlar bunlarla yapılabiliyor ya da ajanın işi değil.
CORE_TOOLS = frozenset({"status", "use_library", "search_part", "pick_part", "add_parts", "list_parts", "get_field", "update_symbol_field",
                        "add_distributor", "remove_distributor", "fill_distributors", "remove_symbol", "restore_library", "fetch_files",
                        "verify_symbol", "validate_library", "add_from_bom", "scan_bom"})
INSTRUCTIONS_CORE = (
    "ki-supply: KiCad sembol kütüphanesine parça ekler. Akış: search_part -> add_parts. İLK aramadan önce kullanıcıya tek soru sor: "
    "'Birden çok parça çıkarsa ne yapayım: sen mi seçersin, ben mi?'. 'Ben seçeyim' ya da cevap yoksa selection verme: ki-supply seçim penceresini açar. "
    "'Sen seç' derse selection='agent', user_said=cevabı ver ve seçimini nedenle raporla. Yazmadan önce çıktıdaki `target` kütüphanesini söyle. pending_choices ve 'yazılmadı' "
    "notlarını kullanıcıya ilet; onaylarsa add_distributor ile ekle. Çizim/footprint/3D yalnız kullanıcı isterse. "
    "Kütüphane değiştirme ve yeni klasör: use_library.")


INSTRUCTIONS_CORE_EN = (
    "ki-supply: adds parts to a KiCad symbol library. Flow: search_part -> add_parts. BEFORE the first search ask the user one question: "
    "'If several parts come up, shall I choose or will you?'. 'I will' or no answer: pass no selection, ki-supply opens its selection window. "
    "'You choose': pass selection='agent' and user_said=the answer, and report your choice with the reason. Tell the user the `target` library of the output before writing. Pass on "
    "pending_choices and 'not written' notes; add with add_distributor if the user agrees. Drawing/footprint/3D only if the user asks. "
    "Switching library and new folder: use_library.")


def ask_user(title, prompt, headers, rows, ok, cancel):
    """Aday seçimini KULLANICIYA sordurur (ajan atlayamaz). Dönüş: seçilen satırın sırası (0'dan), None (iptal) ya da "yok" (pencere açılamadı:
    ekran yok, donmuş paket, zaman aşımı)."""
    if getattr(sys, "frozen", False):
        return "yok"
    spec = json.dumps({"title": title, "prompt": prompt, "headers": headers, "rows": rows, "ok": ok, "cancel": cancel}, ensure_ascii=False)
    try:
        done = subprocess.run([sys.executable, "-m", "ki_supply.pick_window"], input=spec.encode("utf-8"), capture_output=True, timeout=600,
                              creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0) and 0)
    except (OSError, subprocess.TimeoutExpired):
        return "yok"
    if done.returncode:
        return "yok"
    try:
        index = int(done.stdout.decode("utf-8", "replace").strip())
    except ValueError:
        return "yok"
    return None if index < 0 else index


def model_needs_approval(wanted, approved):
    """'Kaydederken indir' ayarı kapalıyken model indirmek ayrıca kullanıcı onayı ister."""
    return bool(wanted) and not approved and not core.load_config().get("easyeda_enabled", True)


MODEL_APPROVAL = ("Hiçbir şey yazılmadı: model indirme ayarda kapalı. Kullanıcıya 'sembol çizimi, footprint ve 3D model indirilsin mi?' "
                  "diye sor; evet derse aynı çağrıyı model_confirmed=true ile tekrarla.")


# Ortak iletiler terminal diliyle yazılıdır; MCP'ye giderken araç adlarına çevrilir
_MCP_WORDS = (
    (r"Bellekte: (.+?)\. Terminalde fiyat penceresinde[^()]*\(MCP: add_parts\)\.", r"Bellekte: \1. Eklemek için add_parts."),
    (r"Geçmek için: ki-supply-cli use NO \([^()]*\)\.", "Geçmek için use_library(choice=numara, 'default' ya da klasör yolu)."),
    (r"Varsayılana dönmek için: use default\.", "Varsayılana dönmek için: use_library(choice='default')."),
    (r"[\w-]*add_model ID \(MCP: fetch_files\)", "fetch_files"),
    (r"\badd_model ID\b", "fetch_files"),
    (r"list ile ID'yi", "list_parts ile ID'yi"),
    (r"doldurmak için: select ID, search NUMARA \(Yalnız LCSC\), b\.", "doldurmak için add_distributor(distributor='lcsc')."),
    (r" \(MCP: ([^()]*)\)", r" (\1)"),
)


def mcp_words(value):
    if isinstance(value, str):
        for pattern, repl in _MCP_WORDS:
            value = re.sub(pattern, repl, value)
        return value
    if isinstance(value, list):
        return [mcp_words(v) for v in value]
    return {k: mcp_words(v) for k, v in value.items()} if isinstance(value, dict) else value


APPROVAL_HINT = "İndirme ayarda kapalı: gerçek çağrıda kullanıcı onayı ve model_confirmed=true gerekir."


def build_server(read_only=False, lang="tr", log_file=None, core_only=False):
    from mcp.server.mcpserver import MCPServer
    from mcp.server.mcpserver.exceptions import ToolError

    instructions = INSTRUCTIONS_EN if lang != "tr" else INSTRUCTIONS
    guide = GUIDE_EN if lang != "tr" else GUIDE
    if read_only:
        instructions += READ_ONLY_NOTE["en" if lang != "tr" else "tr"]
    if core_only:
        instructions = (INSTRUCTIONS_CORE if lang == "tr" else INSTRUCTIONS_CORE_EN) + (READ_ONLY_NOTE["tr" if lang == "tr" else "en"] if read_only else "")
    mcp = MCPServer("ki-supply", instructions=instructions)

    def log_call(name, status, t0):
        if log_file:
            try:
                with open(log_file, "a", encoding="utf-8") as fh:
                    fh.write(f"{time.strftime('%Y-%m-%d %H:%M:%S')} {name} {status} {int((time.time() - t0) * 1000)}ms\n")
            except OSError:
                pass

    def guard(fn, *a, project_dir=None, only="", skip="", **kw):
        t0, name = time.time(), getattr(fn, "__name__", "tool")
        try:
            cfg = ops.effective_cfg(need_library=getattr(fn, "needs_library", False),
                                    strict=not (getattr(fn, "lenient", False) or name in _NO_LIBRARY_FUNCS))
            if project_dir:                                     # verilen proje klasörünün kütüphanesi (etkin kütüphane değişmez)
                cfg = ops.cfg_for_project(cfg, project_dir)
            cfg = service.select_dists(cfg, only, skip)
            res = fn(cfg, *a, **kw)
            res = localize(res if name in ("config", "doctor") else mcp_words(ops.annotate_target(res)), lang)      # config/doctor: library bir ayar değeri, hedef değil
            log_call(name, "ok", t0)
            return res
        except ServiceError as e:
            log_call(name, "hata: " + str(e)[:120], t0)
            raise ToolError(localize(mcp_words(str(e)), lang))
        except Exception as e:  # noqa
            core.log_error(f"MCP aracı hatası:\n{traceback.format_exc()}")
            log_call(name, "beklenmeyen: " + type(e).__name__, t0)
            raise ToolError(localize(f"Beklenmeyen hata ({type(e).__name__}); ayrıntı hata.log dosyasında.", lang))

    def tool(fn):
        """Aracı kaydeder; salt okunur modda yazan araçlar kaydedilmez, İngilizce modda açıklama İngilizcedir."""
        if (read_only and fn.__name__ in WRITE_TOOLS) or (core_only and fn.__name__ not in CORE_TOOLS):
            return fn
        desc = DESC_EN.get(fn.__name__) if lang != "tr" else None
        return (mcp.tool(description=desc) if desc else mcp.tool())(fn)

    @tool
    def usage_guide(topic: str = "") -> dict:
        """Kullanım rehberi: hangi iş için hangi araç, güvenlik kuralları, iş akışları, hata durumları. topic: terminal aracının yardım konusu (config, search, add ...). Emin değilsen ilk önce bunu çağır."""
        if topic:
            return guard(ops.help_text, topic, lang)
        return {"guide": guide}

    @tool
    def search_part(text: str, distributor: str = "", more: bool = False, refresh: bool = False, lcsc: str = "", only: str = "", skip: str = "",
                    selection: str = "", user_said: str = "") -> dict:
        """Parça ARA (yazmaz). text: serbest metin; birden çok aday varsa kullanıcıya seçim penceresi açılır ve seçilen parçanın özeti döner (ajan seçemez). Sipariş no ya da tek sonuç: özet. distributor (mouser, digikey, farnell, lcsc, tme): tek distribütör. more, refresh. selection='agent' YALNIZ kullanıcı 'sen seç' dedikten sonra; user_said=kullanıcının sözü."""
        if selection not in ("", "window", "agent"):
            raise ToolError(localize("selection: boş (kullanıcı seçer) ya da 'agent' olmalı.", lang))
        if selection == "agent" and not user_said.strip():
            raise ToolError(localize("selection='agent' için user_said gerekir: kullanıcının 'sen seç' cevabını yaz.", lang))
        out = guard(ops.search, text, distributor or None, more, refresh, lcsc or None, only=only, skip=skip)
        rows = out.get("results") if isinstance(out, dict) else None
        if selection == "agent" or not rows or len(rows) < 2 or not out.get("list_id"):
            return out
        shown = [[r.get("manufacturer", ""), r.get("mpn", ""), localize(r.get("status", ""), lang), r.get("stock") if r.get("stock") is not None else "",
                  (r.get("description") or "")[:80]] for r in rows]
        headers = [localize(h, lang) for h in ("Üretici", "Üretici no", "Durum", "Stok", "Açıklama")]
        choice = ask_user(localize("Parça seçimi", lang), localize("Birden çok parça bulundu: birini seç. Yapay zekâ ajanı bu seçimi bekliyor.", lang), headers,
                          shown, localize("Seç", lang), localize("İptal", lang))
        if choice == "yok":
            out["needs_user_choice"] = localize("Seçim penceresi açılamadı: adayları kullanıcıya göster ve seçtirmeden pick_part çağırma.", lang)
            return out
        if choice is None:
            raise ToolError(localize("Kullanıcı seçim penceresini kapattı; hiçbir parça seçilmedi.", lang))
        picked = guard(ops.pick, rows[choice]["n"], None, out["list_id"], only=only, skip=skip)
        return dict(picked, picked_by="user") if isinstance(picked, dict) else picked

    @tool
    def pick_part(number: int, list_id: str = "", lcsc: str = "", only: str = "", skip: str = "") -> dict:
        """YALNIZ kullanıcı bir satırı söyledikten sonra çağır (birden çok makul aday varsa kendin seçme): search_part listesinden number numaralı satırı seç, tüm distribütörlerde ara. list_id: listenin kodu (search_part çıktısında; liste değiştiyse reddedilir). lcsc: çok eşleşmede kullanıcının seçtiği LCSC kodu."""
        return guard(ops.pick, number, lcsc or None, list_id or None, only=only, skip=skip)

    @tool
    def get_part(mpn: str, distributor: str = "", only: str = "", skip: str = "") -> dict:
        """Bir parçanın kütüphaneye yazılacak 25 alanını ve 5 distribütör yuvasını göster (yazmaz). Kütüphanede ZATEN olan sembolü göstermez; onun için get_field."""
        return guard(service.get_part, mpn, distributor or None, only=only, skip=skip)

    @tool
    def add_parts(parts: list[str] | None = None, library: str = "", dry_run: bool = False, distributor: str = "",
                  footprint_library: str = "", project_dir: str = "", library_name: str = "", on_duplicate: str = "skip",
                  on_mismatch: str = "skip", model: bool | None = None, overwrite: str = "", lcsc: str = "",
                  lcsc_slot: bool | None = None, symbol_name: str = "", only: str = "", skip: str = "", model_confirmed: bool = False) -> dict:
        """Önce search_part gerekir; bulunanı EKLER (aramaz). Yedek alır; dry_run önizler. parts: aranmış numaralar (en çok 15), boşsa son gösterilen. library, footprint_library, project_dir (Desktop/Projem), library_name, symbol_name (tek parça). on_duplicate: skip/new_name/overwrite. on_mismatch: skip/add. model: çizim/footprint/3D (boşsa İNMEZ; kullanıcıya sor). overwrite: symbol/footprint/model/all. lcsc."""
        if model_needs_approval(model and not dry_run, model_confirmed):
            raise ToolError(localize(MODEL_APPROVAL, lang))
        return guard(ops.add_parts, parts or [], library or None, dry_run, distributor or None, on_duplicate, on_mismatch,
                     model, footprint_library or None, project_dir or None, library_name or None,
                     service.MAX_BATCH, None, overwrite, lcsc or None, lcsc_slot, symbol_name or None, True, only=only, skip=skip)

    @tool
    def add_from_bom(path: str, mpn_column: str = "", number_column: str = "", library: str = "", sheet: str = "",
                     header: bool = True, first_row: int = 0, last_row: int = 0, max_rows: int = 15,
                     on_duplicate: str = "skip", model: bool = False, dry_run: bool = False,
                     footprint_library: str = "", project_dir: str = "", library_name: str = "", only: str = "", skip: str = "", model_confirmed: bool = False) -> dict:
        """BOM dosyasının (.xlsx/.csv) bir sütunundaki numaralardan KÜTÜPHANE oluşturur. mpn_column: harf (H) ya da başlık adı; boşsa başlıktan bulunur. dry_run=true yazmaz; çıktıdaki 'next' ile devam et. library: VAR OLAN kütüphane dosyası. library_name: yalnız project_dir ile yeni kütüphanenin adı."""
        if model_needs_approval(model and not dry_run, model_confirmed):
            raise ToolError(localize(MODEL_APPROVAL, lang))
        try:
            mpn_column = service.resolve_bom_column(path, mpn_column, sheet)
        except ServiceError as e:
            raise ToolError(localize(str(e), lang))
        if not (library or project_dir or library_name):            # hedef verilmedi: etkin kütüphane (BOM adından yenisi açılmaz)
            library = ops.effective_cfg(False).get("library") or ""
        return guard(service.add_from_bom, path, mpn_column, number_column, library or None, sheet, header,
                     first_row or None, last_row or None, max_rows, on_duplicate, model, not dry_run,
                     footprint_library or None, False, project_dir or None, library_name=library_name or None, only=only, skip=skip)

    @tool
    def scan_bom(path: str, mpn_column: str = "", digikey_column: str = "", header: bool = True,
                 first_row: int = 0, max_rows: int = 30, dry_run: bool = False, output: str = "", distributor: str = "") -> dict:
        """Kullanıcı BOM'daki parçaların STOĞUNU sorarsa bunu kullan. BOM (.xlsx/.csv) stok taraması: stok sütunlarını AYRI dosyaya yazar (output; boşsa <ad>_stock.<uzantı>), özgün BOM değişmez. mpn_column boşsa başlıktan bulunur. distributor: mouser/digikey/farnell/lcsc/tme/all. dry_run=true yazmaz."""
        if not digikey_column or mpn_column:
            mpn_column = service.resolve_bom_column(path, mpn_column)
        return guard(service.scan_bom, path, mpn_column, digikey_column, header, first_row or None, max_rows, not dry_run,
                     output, distributor)

    @tool
    def list_parts(library: str = "", project_dir: str = "", filter: str = "", limit: int = 0, offset: int = -1, page: str = "") -> dict:
        """Kütüphanedeki parçaları listele (okur): ID, sembol, MPN, durum, dolu yuvalar; 50'şerli sayfa. page: 'next' / 'previous' / 'first' (son sayfadan ilerler; boşsa hep ilk sayfa), has_next ve has_previous söyler. limit, offset isteğe bağlı. filter: ad, MPN ya da alan sözcüğü. ID'ler get_field, update_symbol_field, remove_symbol'de kullanılır."""
        return guard(ops.list_parts, library or None, filter or None, limit or None, None if offset < 0 else offset, page or None,
                     project_dir=project_dir or None)

    @tool
    def find_in_library(query: str, library: str = "", limit: int = 20, project_dir: str = "") -> dict:
        """Kütüphanede ara (okur): sembol adı, değer, açıklama, footprint ve tüm numaralarda; her eşleşmenin ID'si de gelir. Parçanın zaten var olup olmadığına bakmak için."""
        return guard(ops.find_in_library, query, library or None, limit, project_dir=project_dir or None)

    @tool
    def get_field(query: str, field: str = "", library: str = "", project_dir: str = "", info: bool = False):
        """Bir sembolün 25 alanını numaralı listele ya da tek alanını göster (okur). query: ID, ad ya da herhangi bir parça/distribütör numarası; field: boşsa hepsi; alan adı (Footprint) ya da numarası (1-25, örn. 4 = Datasheet). Hepsi istenince `files`: dosyalar var mı. info=true: kayıtlı bilgi metni ve resim."""
        out = guard(ops.get_field, query, field or None, library or None, info=info, project_dir=project_dir or None)
        if info and out.get("image_file"):                 # istemci destekliyorsa resim de görünür; yol her durumda çıktıdadır
            from mcp.server.mcpserver import Image
            return [json.dumps(out, ensure_ascii=False), Image(path=out["image_file"])]
        return out

    @tool
    def update_symbol_field(query: str, field: str, value: str, library: str = "", dry_run: bool = False, project_dir: str = "",
                            visible: bool | None = None) -> dict:
        """Bir sembolün TEK alanını değiştirir (ad ya da numara 1-25: Value=2, Footprint=3 ...); başka bir ad verilirse ÖZEL alan oluşturur. query: ID ya da ad. visible: true göster, false gizle. dry_run=true yalnız eski/yeni değeri gösterir; yedek alır."""
        return guard(ops.update_symbol_field, query, field, value, library or None, dry_run, visible, project_dir=project_dir or None)

    @tool
    def fill_distributors(query: str, library: str = "", dry_run: bool = False, project_dir: str = "", only: str = "", skip: str = "") -> dict:
        """Mevcut BİR sembolün boş distribütör yuvalarını (Mouser, Digi-Key, Farnell, LCSC) üretici numarasıyla doldurur. query: ID ya da ad. dry_run=true yalnız önizler; dolu alanlara dokunmaz."""
        return guard(ops.fill_distributors, query, library or None, dry_run, project_dir=project_dir or None, only=only, skip=skip)

    @tool
    def add_distributor(symbol: str, distributor: str, number: str = "", library: str = "", dry_run: bool = False,
                        on_mismatch: str = "skip", model: bool = False, overwrite: str = "", lcsc: str = "", project_dir: str = "",
                        lcsc_slot: bool | None = None, rename_symbol: bool | None = None, model_confirmed: bool = False,
                        custom: bool = False) -> dict:
        """Var olan sembolün BOŞ BİR distribütör yuvasını doldurur (yalnız o distribütör sorgulanır; dolu alana dokunmaz). symbol: ID/ad. distributor: mouser, digikey, farnell, lcsc, tme. number: aranacak numara (boşsa son seçilen/üretici no). dry_run önizler. on_mismatch: skip/add. model=true: çizim/footprint/3D de iner. lcsc_slot. rename_symbol=true: ad değişir. custom=true: kendi dağıtıcın (arama yok)."""
        if custom:                                    # kullanıcının kendi dağıtıcısı: arama ve dosya indirme yok
            return guard(ops.add_custom_distributor, symbol, distributor, number, library or None, dry_run,
                         project_dir=project_dir or None)
        if model_needs_approval(model and not dry_run, model_confirmed):
            raise ToolError(localize(MODEL_APPROVAL, lang))
        return guard(ops.add_distributor, symbol, distributor, number or None, library or None, dry_run, on_mismatch,
                     overwrite, model, None, lcsc or None, lcsc_slot, rename=rename_symbol, project_dir=project_dir or None)

    @tool
    def fetch_files(symbol: str, files: list[str] | None = None, library: str = "", dry_run: bool = False, overwrite: str = "",
                    lcsc: str = "", project_dir: str = "", lcsc_slot: bool | None = None, model_confirmed: bool = False) -> dict:
        """Var olan sembole SONRADAN sembol çizimi (26), footprint (27), 3D model (28) indirir (LCSC kodu yuvadan ya da üretici numarasıyla bulunur). symbol: ID/ad. files: örn. ["27","28"]; boşsa eksiklerin hepsi. Var olan dosya korunur; overwrite: symbol/footprint/model/all. dry_run=true yalnız plan. 3D (28) footprint (27) ister. lcsc: LCSC kodu. lcsc_slot: LCSC verisi yuvaya da girsin."""
        if model_needs_approval(not dry_run, model_confirmed):
            raise ToolError(localize(MODEL_APPROVAL, lang))
        out = guard(ops.fetch_files, symbol, files or None, library or None, dry_run, overwrite, lcsc or None, lcsc_slot, project_dir=project_dir or None)
        if dry_run and model_needs_approval(True, model_confirmed):
            out["approval_needed"] = localize(APPROVAL_HINT, lang)
        return out

    @tool
    def remove_distributor(symbol: str, distributor: str, library: str = "", dry_run: bool = False, project_dir: str = "") -> dict:
        """Sembolün BİR distribütör yuvasını boşaltır (numara ve üretici no); diğer yuvalar kaymaz. symbol: ID ya da ad. distributor: mouser, digikey, farnell, lcsc, tme. dry_run=true yalnız gösterir."""
        return guard(ops.remove_distributor, symbol, distributor, library or None, dry_run, project_dir=project_dir or None)

    @tool
    def remove_symbol(symbols: list[str], library: str = "", dry_run: bool = False, project_dir: str = "", field: str = "") -> dict:
        """Kütüphaneden sembolleri SİLER (symbols: ID/ad listesi). field verilirse sembol değil, tek sembolün ÖZEL alanı silinir (zorunlu ve 25 alan korunur). dry_run=true yalnız gösterir; yedek alır; footprint/3D dosyalarına dokunmaz."""
        if field:
            if len(symbols) != 1:
                raise ToolError(localize("Alan silmede tek sembol ver.", lang))
            return guard(ops.remove_field, symbols[0], field, library or None, dry_run, project_dir=project_dir or None)
        return guard(ops.remove_symbol, symbols, library or None, dry_run, project_dir=project_dir or None)

    @tool
    def list_libraries() -> dict:
        """Ayardaki sembol kütüphanesini, aynı klasördeki diğerlerini, footprint kütüphanelerini ve 3D klasörünü listele. Kütüphane adını bilmiyorsan önce bunu çağır."""
        return guard(service.list_libraries)

    @tool
    def list_footprints(footprint_library: str = "", query: str = "", limit: int = 50, symbol: str = "", library: str = "", project_dir: str = "") -> dict:
        """Footprint adlarını listele (okur). query adın İÇİNDE aranır (adlar paket adıyla başlar: SOIC-8, DIP-8, 0603; bulunamazsa açıklamada da). symbol (ID/ad) verirsen o sembolün footprint ve 3D dosyasını (var mı, yol) gösterir."""
        return guard(ops.list_footprints, footprint_library or None, query, limit, symbol or None, library or None, project_dir=project_dir or None)

    @tool
    def verify_symbol(symbol: str, library: str = "", project_dir: str = "") -> dict:
        """Yazılan sembolü GERİ OKUYUP denetler (okur): alanlar, çizim, footprint ve 3D dosyası diskte var mı (boyut), pin/pad uyumu. Her denetim tamam/uyarı/hata/doğrulanamadı; 'not_verified' araçla bakılamayanları söyler. 'Eklendi' çıktısına güvenme, bununla doğrula. symbol: ID/ad."""
        return guard(ops.verify_symbol, symbol, library or None, project_dir=project_dir or None)

    @tool
    def restore_library(library: str = "", backup: str = "", list_only: bool = False, dry_run: bool = False, project_dir: str = "") -> dict:
        """Kütüphaneyi yedekten geri yükler (önceki dosya .bak olur). project_dir: bir proje klasörünün kütüphanesi (örn. Desktop/Projem). list_only=true yedekleri listeler; backup: bu listeden bir dosya; dry_run=true yalnız planı gösterir."""
        return guard(ops.restore_library, library or None, backup or None, list_only, dry_run, project_dir=project_dir or None)

    @tool
    def set_default_library_path(folder: str, name: str = "") -> dict:
        """Kalıcı varsayılan kütüphane klasörünü ve kütüphane adını seç (var olan kütüphane, .pretty ve 3D klasörü adlardan algılanır; yoksa lib/ düzeni kurulur). Masaüstü uygulaması da aynı klasörü kullanır."""
        return guard(ops.set_default_library_path, folder, name or None)

    @tool
    def get_default_library_path() -> dict:
        """Kalıcı varsayılan kütüphane klasörünü göster."""
        return guard(ops.get_default_library_path)

    @tool
    def set_local_library_path(folder: str, name: str = "") -> dict:
        """Geçici (yerel) kütüphane klasörünü ve adını seç; kaldırılana kadar varsayılanın önüne geçer."""
        return guard(ops.set_local_library_path, folder, name or None)

    @tool
    def get_local_library_path() -> dict:
        """Geçici (yerel) kütüphane klasörünü göster."""
        return guard(ops.get_local_library_path)

    @tool
    def remove_local_library_path() -> dict:
        """Yerel klasör seçimini bırak; varsayılan kütüphane yeniden kullanılır."""
        return guard(ops.remove_local_library_path)

    @tool
    def use_library(choice: str = "", name: str = "") -> dict:
        """Kütüphaneler arası GEÇİŞ. choice boşsa etkin hedefi ve seçenekleri (numaralı: yalnız varsayılan ve yerel) listeler. choice: seçenek numarası, 'default' (yerel seçimi bırakır, varsayılana döner) ya da klasör yolu (yerel olarak seçer; name: yeni klasör için kütüphane adı). Seçim kalıcıdır: terminal, arayüz ve MCP aynı seçimi kullanır. Her çıktının `target` alanı hangi kütüphaneye gidildiğini gösterir."""
        return guard(ops.use_library, choice or None, name or None)

    @tool
    def config(action: str, key: str = "", value: str = "") -> dict:
        """Ayarlar: action path | show | get | set | unset (key, value). API anahtarları gizli gösterilir ve buradan yazılamaz."""
        if read_only and action in ("set", "unset"):
            raise ToolError(localize("Salt okunur modda ayar yazılmaz.", lang))
        return guard(ops.config, action, key, value if value != "" else None)

    @tool
    def doctor(online: bool = False) -> dict:
        """Kurulumu denetle (ayar, anahtarlar, klasörler, paketler; online=true ağı da dener)."""
        return guard(ops.doctor, online)

    @tool
    def check_update() -> dict:
        """PyPI'da yeni sürüm var mı bak."""
        return guard(ops.check_update)

    @tool
    def create_shortcut(name: str = "ki-supply", args: str = "", cli: bool = False, print_only: bool = False) -> dict:
        """Verilen argümanlarla masaüstü/menü kısayolu oluştur (print_only=true yalnız ne yapacağını gösterir)."""
        return guard(ops.create_shortcut, name, args, cli, print_only)

    @tool
    def i18n_check() -> dict:
        """Çevirisi eksik arayüz metinlerini bul (geliştirici aracı)."""
        return guard(ops.i18n_check)

    @tool
    def init_component(id: str = "", name: str = "", library: str = "", dry_run: bool = False, project_dir: str = "") -> dict:
        """BOŞ bileşen açar (distribütöre sorulmaz): 25 alan boş (Reference U), şablon çizim. id: istenen ID (boşsa ilk boş); name: sembol adı. Alanlar sonra update_symbol_field, yuva add_distributor ile doldurulur."""
        return guard(ops.init_component, id or None, library or None, dry_run, name or None, project_dir=project_dir or None)

    @tool
    def add_from_memory(symbol: str = "", part: str = "", overwrite: bool = False, dry_run: bool = False, library: str = "",
                        list_only: bool = False, only: str = "", skip: str = "") -> dict:
        """search_part ile bellekte BİRİKEN parçayı yazar (distribütöre sormaz): symbol (ID/ad) ya da seçili bileşene boş alanlar (overwrite=true: dolu alanlar da), yoksa yeni bileşen. Önce dry_run=true ile planı kullanıcıya göster, onaylarsa yaz. list_only=true: bellektekiler."""
        if list_only:
            return guard(ops.list_memory)
        return guard(ops.add_from_memory, symbol or None, part or None, library or None, dry_run, overwrite, only=only, skip=skip)

    @tool
    def status() -> dict:
        """Oturum durumu: etkin kütüphane (LOCAL/DEFAULT) ve yolu, bellekteki aranan parça (staged_item), seçili bileşen, distribütörlerin API durumu."""
        return guard(ops.status)

    @tool
    def clear_stage() -> dict:
        """Bellekteki aramayı (staged_item) ve seçili bileşeni temizler; kütüphane dosyalarına dokunmaz."""
        return guard(ops.clear_stage)

    @tool
    def select_symbol(symbol: str = "", library: str = "", project_dir: str = "") -> dict:
        """Kütüphanedeki bir bileşeni seçer (selected_component; terminalde sonraki add/get/set ID'siz çalışır). symbol: ID ya da ad; boşsa seçili olanı gösterir."""
        return guard(ops.select_symbol, symbol or None, library or None, project_dir=project_dir or None)

    @tool
    def list_distributors() -> dict:
        """Distribütörleri ve API anahtar durumlarını (Configured/Unconfigured) listeler; anahtar değerleri gösterilmez."""
        return guard(ops.list_distributors)

    @tool
    def select_active_library(mode: str = "", path: str = "", name: str = "") -> dict:
        """Etkin kütüphaneyi LOCAL ya da DEFAULT yapar (mode: local/default; boşsa durumu gösterir). Tanımlı yolu ezmez; yol tanımsızsa path ver (name: kütüphane adı)."""
        return guard(ops.select_active_library, mode or None, path or None, name or None)

    @tool
    def get_library_path(which: str = "all") -> dict:
        """LOCAL ve/veya DEFAULT kütüphane yollarını gösterir. which: local, default, all."""
        return guard(ops.get_library_path, which)

    @tool
    def set_library_path(which: str, folder: str, name: str = "", overwrite: bool = False) -> dict:
        """LOCAL ya da DEFAULT kütüphane klasörünü atar (which: local/default). Yol zaten tanımlıysa overwrite=true olmadan değiştirmez; kullanıcıya sor."""
        return guard(ops.set_library_path, which, folder, name or None, overwrite)

    @tool
    def configure_distributors(distributor: str = "") -> dict:
        """Ayarların durumu (API anahtarları gösterilmez: (ayarlı) ya da XXXXX = eksik). Anahtarları kullanıcı terminalde ki-supply-cli configure ile girer; sen anahtar isteme ve yazma."""
        return guard(ops.configure_distributors, distributor or None)

    @tool
    def validate_library(library: str = "", project_dir: str = "") -> dict:
        """Kütüphane dosyasını denetler (okur): sözdizimi, aynı adlı sembol, zorunlu KiCad alanları (Reference, Value, Footprint, Datasheet), extends hedefi."""
        return guard(ops.validate_library, library or None, project_dir=project_dir or None)

    return mcp


# ---------------------------------------------------------------------------
# LM Studio kaydı
# ---------------------------------------------------------------------------
def lmstudio_path():
    return Path.home() / ".lmstudio" / "mcp.json"


def server_entry(extra_args=()):
    extra = list(extra_args)
    if getattr(sys, "frozen", False):                  # hazır dosya: kendisi sunucu
        return {"command": sys.executable, "args": extra}
    exe = shutil.which("ki-supply-mcp")
    if exe:
        return {"command": exe, "args": extra}
    return {"command": sys.executable, "args": ["-m", "ki_supply.server"] + extra}


def install_lmstudio(path=None, extra_args=()):
    """mcp.json'a ki-supply kaydını ekler (yedek alır, mevcut kayıtları korur). extra_args sunucu komutuna yazılır
    (örn. --read-only, --lang en). Dönüş: (kod, ileti)."""
    path = Path(path) if path else lmstudio_path()
    entry = server_entry(extra_args)
    snippet = json.dumps({"mcpServers": {"ki-supply": entry}}, indent=2, ensure_ascii=False)
    if not path.exists():
        return 1, (f"LM Studio'nun mcp.json dosyası bulunamadı: {path}\n"
                   "LM Studio'da Program sekmesi → Install → Edit mcp.json yolundan şunu yapıştır:\n" + snippet)
    try:
        data = json.loads(path.read_text(encoding="utf-8") or "{}")
        if not isinstance(data, dict):
            raise ValueError("kök bir nesne değil")
        servers = data.setdefault("mcpServers", {})
        if not isinstance(servers, dict):
            raise ValueError("mcpServers bir nesne değil")
    except ValueError as e:
        return 1, f"mcp.json okunamadı ({e}); dokunulmadı. Elle ekle:\n" + snippet
    backup = path.with_name(path.name + ".bak")
    shutil.copy2(path, backup)
    servers["ki-supply"] = entry
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return 0, f"Kayıt eklendi: {path}\nYedek: {backup}\nLM Studio'da sunucuyu yeniden başlat."


CLIENTS = ("lmstudio", "claude-desktop", "claude-code", "codex")
CLI_CLIENTS = {"claude-code": ("claude", ("mcp", "add", "--scope", "user", "ki-supply", "--")),
               "codex": ("codex", ("mcp", "add", "ki-supply", "--"))}          # ChatGPT masaüstü de Codex ayarını okur


def claude_desktop_path():
    if os.name == "nt":
        base = Path(os.environ.get("APPDATA") or Path.home() / "AppData" / "Roaming")
    elif sys.platform == "darwin":
        base = Path.home() / "Library" / "Application Support"
    else:
        base = Path.home() / ".config"
    return base / "Claude" / "claude_desktop_config.json"


def install_client(client, path=None, extra_args=()):
    """ki-supply'yi seçilen yapay zekâ istemcisine kaydeder. Dönüş: (kod, ileti)."""
    if client == "lmstudio":
        return install_lmstudio(path, extra_args)
    entry = server_entry(extra_args)
    if client in CLI_CLIENTS:                                 # istemcinin kendi komutu: dosyasına elle yazılmaz
        exe, middle = CLI_CLIENTS[client]
        command = [*middle, entry["command"], *entry["args"]]
        shown = subprocess.list2cmdline([exe, *command])
        found = shutil.which(exe)
        if not found:
            return 1, f"{exe} komutu bulunamadı. İstemciyi kurduktan sonra şunu çalıştır:\n{shown}"
        done = subprocess.run([found, *command], capture_output=True, text=True)
        if done.returncode:
            return 1, f"Kayıt eklenemedi:\n{(done.stderr or done.stdout).strip()}\n{shown}"
        return 0, f"Kayıt eklendi: {shown}"
    path = Path(path) if path else claude_desktop_path()
    snippet = json.dumps({"mcpServers": {"ki-supply": entry}}, indent=2, ensure_ascii=False)
    if not path.parent.is_dir():
        return 1, f"Claude Desktop bulunamadı: {path.parent}\nElle ekle:\n{snippet}"
    try:
        data = json.loads(path.read_text(encoding="utf-8") or "{}") if path.exists() else {}
        if not isinstance(data, dict) or not isinstance(data.setdefault("mcpServers", {}), dict):
            raise ValueError("mcpServers bir nesne değil")
    except ValueError as e:
        return 1, f"Ayar dosyası okunamadı ({e}); dokunulmadı. Elle ekle:\n{snippet}"
    if path.exists():
        shutil.copy2(path, path.with_name(path.name + ".bak"))
    data["mcpServers"]["ki-supply"] = entry
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return 0, f"Kayıt eklendi: {path}\nClaude Desktop'ı tamamen kapatıp yeniden aç."


class _ArgError(Exception):
    pass


class _Parser(argparse.ArgumentParser):
    def error(self, message):
        raise _ArgError(message)


def build_parser():
    ap = _Parser(prog="ki-supply-mcp", add_help=False)
    ap.add_argument("--install", nargs="?", const="lmstudio", choices=CLIENTS)
    ap.add_argument("--config", action="store_true")
    ap.add_argument("--config-dir")
    ap.add_argument("--read-only", action="store_true")
    ap.add_argument("--single", action="store_true")
    ap.add_argument("--all", action="store_true")
    ap.add_argument("--lang", choices=("tr", "en", "de"))
    ap.add_argument("--log-file")
    ap.add_argument("--version", action="store_true")
    ap.add_argument("-h", "--help", action="store_true")
    return ap


def main(argv=None):
    from .emit import safe_streams
    argv = sys.argv[1:] if argv is None else list(argv)
    if {"--install", "--help", "-h", "--version", "--config"} & set(argv):
        safe_streams()                          # MCP çalışırken stdout JSON-RPC içindir, ona dokunulmaz
    try:
        args = build_parser().parse_args(argv)
    except _ArgError as e:
        print(f"ki-supply-mcp: {e}\n\nYardım / help: ki-supply-mcp --help", file=sys.stderr)
        return 2
    lang = resolve_lang(args.lang)
    if args.help:
        print(helptext.pick(helptext.MCP_HELP, lang).format(version=__version__))
        return 0
    if args.version:
        print(f"ki-supply-mcp {__version__}")
        return 0
    if args.config:
        print(core.CONFIG_PATH)
        return 0
    if args.install:
        extra = []
        if args.config_dir:
            extra += ["--config-dir", str(Path(args.config_dir).resolve())]
        if args.read_only:
            extra.append("--read-only")
        if args.single:
            extra.append("--single")
        if args.all:
            extra.append("--all")
        if args.lang:
            extra += ["--lang", args.lang]
        if args.log_file:
            extra += ["--log-file", str(Path(args.log_file).resolve())]
        code, msg = install_client(args.install, extra_args=extra)
        print(localize(msg, lang))
        return code
    if args.single:
        build_single_server(read_only=args.read_only, lang=lang).run()
        return 0
    build_server(read_only=args.read_only, lang=lang, log_file=args.log_file, core_only=not args.all).run()
    return 0


if __name__ == "__main__":
    from .launch import mcp_main
    mcp_main()
