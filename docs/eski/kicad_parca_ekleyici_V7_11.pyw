#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
KiCad Parça Ekleyici
--------------------
Mouser, Digi-Key, Farnell ve LCSC'den parça bilgisini çeker, senin şablonundaki
alan yapısını (22 alan, aynı sıra) koruyarak KiCad sembol kütüphanesine
(.kicad_sym) ekler.

LCSC: resmî ve anahtar gerektirmeyen bir API yok; burada LCSC'nin kendi web
arayüzünün kullandığı genel uç noktalar kullanılır. Haber verilmeden
değişebilir. Ayarlar'dan kapatılabilir.

Çalıştırma : dosyaya çift tıkla (Windows'ta .pyw konsolsuz açılır)
Gereksinim : Python 3.8+, requests (yoksa program yüklemeyi önerir)
Ayarlar    : API bilgileri bu dosyanın yanındaki
             kicad_parca_ekleyici_ayar.json içinde düz metin saklanır.
"""

import contextlib
import csv
import io
import json
import logging
import os
import queue
import math
import re
import shutil
import sys
import threading
import time
import traceback
import webbrowser
from urllib.parse import quote

import tkinter as tk
from tkinter import ttk, messagebox as _tk_messagebox, filedialog as _tk_filedialog


# ---------------------------------------------------------------------------
# Dil (Türkçe / English / Deutsch). Metinler kodda Türkçe; ekrana çıkmadan çevrilir.
# ---------------------------------------------------------------------------
LANG = "tr"
LANGS = {"tr": "Türkçe", "en": "English", "de": "Deutsch"}
# Çeviri tablosu: (Türkçe, English, Deutsch) — "{}" = değişken; çevirilerde {0}, {1}... sırası değiştirilebilir
I18N_ROWS = [
# --- pencere, üst satır, alt satır
("KiCad Parça Ekleyici", "KiCad Part Adder", "KiCad Bauteil-Assistent"),
("Parça no:", "Part no:", "Teilenr.:"),
("Otomatik", "Automatic", "Automatisch"),
("Üretici no", "Manufacturer no", "Herstellernr."),
("Mouser no", "Mouser no", "Mouser-Nr."),
("Digi-Key no", "Digi-Key no", "Digi-Key-Nr."),
("Farnell no", "Farnell no", "Farnell-Nr."),
("Ara", "Search", "Suchen"),
("Temizle", "Clear", "Leeren"),
("Ayarlar", "Settings", "Einstellungen"),
("◀ Önceki", "◀ Previous", "◀ Zurück"),
("Sonraki ▶", "Next ▶", "Weiter ▶"),
("Kütüphane:", "Library:", "Bibliothek:"),
("Seç...", "Browse...", "Auswählen..."),
("Çizim şablonu:", "Drawing template:", "Zeichnungsvorlage:"),
("Dosyadan seç...", "From file...", "Aus Datei..."),
("Klasörü aç", "Open folder", "Ordner öffnen"),
("Kütüphaneye kaydet", "Save to library", "In Bibliothek speichern"),
("BOM:", "BOM:", "Stückliste:"),
("Üretici no sütunu:", "Mfr no column:", "Spalte Herstellernr.:"),
("Digi-Key no sütunu:", "Digi-Key no column:", "Spalte Digi-Key-Nr.:"),
("Stok tara", "Scan stock", "Bestand prüfen"),
("Durdur", "Stop", "Stopp"),
("Sembol adı", "Symbol name", "Symbolname"),
("Stok ve teknik bilgi (kütüphaneye yazılmaz)", "Stock and technical info (not written to library)",
 "Bestand und technische Daten (nicht in Bibliothek)"),
("Hazır.", "Ready.", "Bereit."),
("Aranıyor...", "Searching...", "Suche..."),
("Hata.", "Error.", "Fehler."),
# --- resim
("(resim yok)", "(no image)", "(kein Bild)"),
("resim yok", "no image", "kein Bild"),
("yükleniyor…", "loading…", "lädt…"),
("resim alınamadı", "image not available", "Bild nicht abrufbar"),
("(gezinmede yüklenir)", "(loads when browsing)", "(lädt beim Blättern)"),
("Pillow yüklü değil", "Pillow not installed", "Pillow nicht installiert"),
("{} resmi (temsilî)", "{} image (representative)", "Bild von {} (symbolisch)"),
("Resim: üstünde dur = büyüt, tıkla = tarayıcıda aç", "Image: hover = enlarge, click = open in browser",
 "Bild: darüberfahren = vergrößern, klicken = im Browser öffnen"),
("(Parça resimlerini göstermek için gerekiyor.)", "(Needed to show part images.)", "(Für Bauteilbilder erforderlich.)"),
("Fareyle bir satırın üstünde durunca parçanın resmi görünür (distribütör resmi, temsilî olabilir).",
 "Hover over a row to see the part image (distributor image, may be representative).",
 "Maus über eine Zeile halten zeigt das Bauteilbild (Distributorbild, ggf. symbolisch)."),
# --- datasheet, sağ tık
("Datasheet bağlantısını tarayıcıda aç", "Open datasheet link in browser", "Datenblatt-Link im Browser öffnen"),
("Datasheet alanında açılabilecek bir bağlantı yok (http:// veya https:// ile başlamalı).",
 "The Datasheet field has no link to open (must start with http:// or https://).",
 "Das Feld Datasheet enthält keinen Link (muss mit http:// oder https:// beginnen)."),
("Kes", "Cut", "Ausschneiden"),
("Kopyala", "Copy", "Kopieren"),
("Tümünü kopyala", "Copy all", "Alles kopieren"),
("Yapıştır", "Paste", "Einfügen"),
("Tümünü seç", "Select all", "Alles auswählen"),
("Bağlantıyı tarayıcıda aç", "Open link in browser", "Link im Browser öffnen"),
# --- seçim penceresi
("{} (çift tıkla veya Seç)", "{} (double-click or Select)", "{} (Doppelklick oder Auswählen)"),
("Mouser: doğru parçayı seç", "Mouser: select the correct part", "Mouser: richtiges Bauteil wählen"),
("Digi-Key: doğru parçayı seç", "Digi-Key: select the correct part", "Digi-Key: richtiges Bauteil wählen"),
("Farnell: doğru parçayı seç", "Farnell: select the correct part", "Farnell: richtiges Bauteil wählen"),
("Çizimi alınacak sembolü seç", "Select the symbol to take the drawing from", "Symbol für die Zeichnung wählen"),
("Seç", "Select", "Auswählen"),
("Vazgeç", "Cancel", "Abbrechen"),
("satılmıyor (N/A)", "not sold (N/A)", "nicht lieferbar (N/A)"),
("stok {}", "stock {}", "Bestand {}"),
("{} (makara)", "{} (reel)", "{} (Rolle)"),
# --- notlar
("NOTLAR", "NOTES", "HINWEISE"),
("Mouser: sonuç bulunamadı.", "Mouser: no results.", "Mouser: keine Ergebnisse."),
("Mouser: satılmayan (N/A) {} kayıt elendi.", "Mouser: {} non-orderable (N/A) record(s) removed.",
 "Mouser: {} nicht lieferbare (N/A) Einträge entfernt."),
("Mouser: bulunan kayıtların hiçbiri Mouser'da satılmıyor (numara N/A).",
 "Mouser: none of the records found are sold by Mouser (number N/A).",
 "Mouser: keiner der Einträge wird von Mouser verkauft (Nr. N/A)."),
("Mouser: seçim yapılmadı.", "Mouser: nothing selected.", "Mouser: keine Auswahl."),
("Digi-Key: sonuç bulunamadı.", "Digi-Key: no results.", "Digi-Key: keine Ergebnisse."),
("Digi-Key: seçim yapılmadı.", "Digi-Key: nothing selected.", "Digi-Key: keine Auswahl."),
("Digi-Key: aynı üretici no {} kayıtta ({}); {} kayıt ({}) seçildi.",
 "Digi-Key: same mfr no in {} records ({}); {} record ({}) selected.",
 "Digi-Key: gleiche Herstellernr. in {} Einträgen ({}); {} Eintrag ({}) gewählt."),
("Digi-Reel sunan", "Digi-Reel-offering", "Digi-Reel-fähiger"),
("Cut Tape sunan", "Cut-Tape-offering", "Cut-Tape-fähiger"),
("ilk çıkan", "first listed", "erster"),
("Farnell: sonuç bulunamadı.", "Farnell: no results.", "Farnell: keine Ergebnisse."),
("Farnell: makara (RL) numarası elendi, kesik bant seçildi.",
 "Farnell: reel (RL) number removed, cut tape selected.",
 "Farnell: Rollen-Nr. (RL) entfernt, Gurtabschnitt gewählt."),
("Farnell: aynı üretici no ile {} kayıt ({}); en yüksek stoklu {} seçildi.",
 "Farnell: {} records with the same mfr no ({}); highest stock {} selected.",
 "Farnell: {} Einträge mit gleicher Herstellernr. ({}); höchster Bestand {} gewählt."),
("Farnell: seçim yapılmadı.", "Farnell: nothing selected.", "Farnell: keine Auswahl."),
("Mouser anahtarı girilmemiş, Mouser atlandı.", "No Mouser key, Mouser skipped.", "Kein Mouser-Schlüssel, Mouser übersprungen."),
("Digi-Key bilgileri girilmemiş, Digi-Key atlandı.", "No Digi-Key credentials, Digi-Key skipped.",
 "Keine Digi-Key-Zugangsdaten, Digi-Key übersprungen."),
("Farnell anahtarı girilmemiş, Farnell atlandı.", "No Farnell key, Farnell skipped.", "Kein Farnell-Schlüssel, Farnell übersprungen."),
("Digi-Key numarası için Ayarlar'dan Digi-Key bilgilerini gir.", "Enter Digi-Key credentials in Settings to use a Digi-Key number.",
 "Für Digi-Key-Nummern die Digi-Key-Zugangsdaten in den Einstellungen eintragen."),
("Digi-Key sorgulanıyor...", "Querying Digi-Key...", "Digi-Key wird abgefragt..."),
("Mouser sorgulanıyor...", "Querying Mouser...", "Mouser wird abgefragt..."),
("Farnell sorgulanıyor...", "Querying Farnell...", "Farnell wird abgefragt..."),
("Digi-Key tam üretici numarasıyla sorgulanıyor...", "Querying Digi-Key with the exact mfr no...",
 "Digi-Key wird mit exakter Herstellernr. abgefragt..."),
("Mouser tam üretici numarasıyla sorgulanıyor...", "Querying Mouser with the exact mfr no...",
 "Mouser wird mit exakter Herstellernr. abgefragt..."),
("Digi-Key'de '{}' bulunamadı.", "'{}' not found at Digi-Key.", "'{}' bei Digi-Key nicht gefunden."),
("DİKKAT: Girilen Digi-Key numarası bir Marketplace ürünü (Digi-Key'in değil, üçüncü satıcının stoğu).",
 "WARNING: The Digi-Key number entered is a Marketplace product (third-party stock, not Digi-Key's).",
 "ACHTUNG: Die Digi-Key-Nummer ist ein Marketplace-Produkt (Bestand eines Drittanbieters)."),
("Mouser numarası çözülemedi; diğerlerinde girilen metinle aranıyor.",
 "Mouser number not resolved; searching the others with the entered text.",
 "Mouser-Nummer nicht aufgelöst; Suche bei den anderen mit dem eingegebenen Text."),
("Farnell hatası: {}", "Farnell error: {}", "Farnell-Fehler: {}"),
("'{}' hiçbir distribütörde bulunamadı.", "'{}' not found at any distributor.", "'{}' bei keinem Distributor gefunden."),
("Footprint klasörü seçilmemiş (Ayarlar), footprint eşleştirilmedi.",
 "No footprint folder selected (Settings), footprint not matched.",
 "Kein Footprint-Ordner gewählt (Einstellungen), Footprint nicht zugeordnet."),
("Footprint eşleşti: {}", "Footprint matched: {}", "Footprint zugeordnet: {}"),
("Footprint için kesin eşleşme yok; adaylar listenin başında: {}",
 "No exact footprint match; candidates at the top of the list: {}",
 "Kein eindeutiger Footprint; Kandidaten oben in der Liste: {}"),
("Kütüphanende uygun footprint bulunamadı, alan boş bırakıldı.",
 "No suitable footprint in your library, field left empty.",
 "Kein passender Footprint in deiner Bibliothek, Feld bleibt leer."),
("DİKKAT: Bu parça kütüphanende zaten var: {}", "WARNING: This part is already in your library: {}",
 "ACHTUNG: Dieses Bauteil ist bereits in deiner Bibliothek: {}"),
("Digi-Key no '{}' bulunamadı", "Digi-Key no '{}' not found", "Digi-Key-Nr. '{}' nicht gefunden"),
("üretici no ile arandı", "searched by mfr no", "per Herstellernr. gesucht"),
("UYUŞMAZLIK: Excel'deki üretici no '{}', Digi-Key'e göre '{}' (Digi-Key esas alındı)",
 "MISMATCH: mfr no in Excel '{}', per Digi-Key '{}' (Digi-Key used)",
 "ABWEICHUNG: Herstellernr. in Excel '{}', laut Digi-Key '{}' (Digi-Key verwendet)"),
("hata: {}", "error: {}", "Fehler: {}"),
# --- bilgi paneli
("MOUSER", "MOUSER", "MOUSER"), ("DIGI-KEY", "DIGI-KEY", "DIGI-KEY"), ("FARNELL", "FARNELL", "FARNELL"),
("Mouser no      : {}", "Mouser no      : {}", "Mouser-Nr.     : {}"),
("Üretici        : {}", "Manufacturer   : {}", "Hersteller     : {}"),
("Stok           : {}", "Availability   : {}", "Verfügbarkeit  : {}"),
("Stok (adet)    : {}", "Stock (pcs)    : {}", "Bestand (Stk.) : {}"),
("Siparişte      : {} adet / {}", "On order       : {} pcs / {}", "In Bestellung  : {} Stk. / {}"),
("tarih yok", "no date", "kein Datum"),
("Temin süresi   : {}", "Lead time      : {}", "Lieferzeit     : {}"),
("Temin süresi   : {} gün", "Lead time      : {} days", "Lieferzeit     : {} Tage"),
("Min. sipariş   : {}", "Min. order     : {}", "Mindestmenge   : {}"),
("Yaşam döngüsü  : {}", "Lifecycle      : {}", "Lebenszyklus   : {}"),
("Sayfa          : {}", "Page           : {}", "Seite          : {}"),
("Durum          : {}", "Status         : {}", "Status         : {}"),
("Toplam stok    : {}", "Total stock    : {}", "Gesamtbestand  : {}"),
("Kategori       : {}", "Category       : {}", "Kategorie      : {}"),
("{} | {} | stok {} | min {}", "{} | {} | stock {} | min {}", "{} | {} | Bestand {} | min {}"),
("TEKNİK ÖZELLİKLER (Digi-Key)", "TECHNICAL SPECIFICATIONS (Digi-Key)", "TECHNISCHE DATEN (Digi-Key)"),
("Farnell no     : {}", "Farnell no     : {}", "Farnell-Nr.    : {}"),
("Ambalaj        : {}", "Packaging      : {}", "Verpackung     : {}"),
("Ambalaj adedi  : {}", "Pack size      : {}", "Packungsgröße  : {}"),
("Açıklama       : {}", "Description    : {}", "Beschreibung   : {}"),
("makara (RL)", "reel (RL)", "Rolle (RL)"),
# --- durum çubuğu, arama
("Bulundu: {}.  ({} sn)", "Found: {}.  ({} s)", "Gefunden: {}.  ({} s)"),
("Bulundu: {}.  ({} sn)  UYARI: kütüphanede zaten var!", "Found: {}.  ({} s)  WARNING: already in library!",
 "Gefunden: {}.  ({} s)  ACHTUNG: bereits in der Bibliothek!"),
("Arama hatası", "Search error", "Suchfehler"),
("Bağlantı hatası: {}", "Connection error: {}", "Verbindungsfehler: {}"),
("Ayar eksik", "Missing settings", "Einstellungen fehlen"),
("Önce Ayarlar'dan API bilgilerini gir.", "Enter the API credentials in Settings first.",
 "Zuerst die API-Zugangsdaten in den Einstellungen eintragen."),
("Parça zaten var", "Part already exists", "Bauteil existiert bereits"),
("Bu parça kütüphanende zaten kayıtlı:", "This part is already in your library:", "Dieses Bauteil ist bereits in deiner Bibliothek:"),
("BOM parçası {}/{}  —  Excel satırı {}: {}", "BOM part {}/{}  —  Excel row {}: {}", "Stücklistenteil {}/{}  —  Excel-Zeile {}: {}"),
("BOM parça {}/{}: {} → {}", "BOM part {}/{}: {} → {}", "Stücklistenteil {}/{}: {} → {}"),
("Datasheet'i tarayıcıda aç", "Open datasheet in browser", "Datenblatt im Browser öffnen"),
# --- dosya seçimi
("Kütüphane seç veya yeni oluştur", "Select or create a library", "Bibliothek wählen oder neu anlegen"),
("KiCad sembol kütüphanesi", "KiCad symbol library", "KiCad-Symbolbibliothek"),
("Tümü", "All", "Alle"),
("BOM dosyası", "BOM file", "Stücklistendatei"),
("Çizimin alınacağı .kicad_sym dosyası (örn. JLC2KiCadLib çıktısı)",
 ".kicad_sym file to take the drawing from (e.g. JLC2KiCadLib output)",
 ".kicad_sym-Datei mit der Zeichnung (z. B. JLC2KiCadLib-Ausgabe)"),
("Çizimlerin alınacağı kütüphane (.kicad_sym)", "Library to take the drawings from (.kicad_sym)",
 "Bibliothek mit den Zeichnungen (.kicad_sym)"),
("Footprint kütüphanesi (.pretty klasörü)", "Footprint library (.pretty folder)", "Footprint-Bibliothek (.pretty-Ordner)"),
("Tamamlanacak kütüphane (.kicad_sym)", "Library to complete (.kicad_sym)", "Zu vervollständigende Bibliothek (.kicad_sym)"),
# --- BOM
("BOM: durduruluyor (sürmekte olan satır bitince)...", "BOM: stopping (after the current row)...",
 "Stückliste: wird angehalten (nach der aktuellen Zeile)..."),
("BOM", "BOM", "Stückliste"),
("Önce BOM dosyasını seç.", "Select the BOM file first.", "Zuerst die Stücklistendatei wählen."),
("Üretici no veya Digi-Key no sütunundan en az birini gir (ör. A, J). Diğeri boş kalabilir.",
 "Enter at least one of the Mfr no or Digi-Key no columns (e.g. A, J). The other may stay empty.",
 "Mindestens eine Spalte angeben, Herstellernr. oder Digi-Key-Nr. (z. B. A, J). Die andere darf leer bleiben."),
("Üretici no veya Digi-Key no sütunundan en az birini gir.", "Enter at least one of the Mfr no or Digi-Key no columns.",
 "Mindestens eine Spalte angeben: Herstellernr. oder Digi-Key-Nr."),
("Üretici no ve Digi-Key no sütunu aynı olamaz.", "Mfr no and Digi-Key no columns cannot be the same.",
 "Spalten Herstellernr. und Digi-Key-Nr. dürfen nicht gleich sein."),
("Geçersiz sütun: '{}'. Harf (A, J, AB) veya numara gir.", "Invalid column: '{}'. Enter a letter (A, J, AB) or a number.",
 "Ungültige Spalte: '{}'. Buchstabe (A, J, AB) oder Zahl eingeben."),
("Desteklenen BOM biçimleri: .xlsx, .xlsm, .csv (eski .xls dosyasını Excel'de .xlsx olarak kaydet).",
 "Supported BOM formats: .xlsx, .xlsm, .csv (save old .xls files as .xlsx in Excel).",
 "Unterstützte Formate: .xlsx, .xlsm, .csv (alte .xls-Dateien in Excel als .xlsx speichern)."),
("Dosya başka bir programda açık (Excel?). Kapatıp tekrar dene.", "The file is open in another program (Excel?). Close it and try again.",
 "Die Datei ist in einem anderen Programm geöffnet (Excel?). Schließen und erneut versuchen."),
("BOM okunamadı", "Could not read BOM", "Stückliste nicht lesbar"),
("(boş)", "(empty)", "(leer)"),
("Başlık satırı", "Header row", "Kopfzeile"),
("1. satır → {}", "Row 1 → {}", "Zeile 1 → {}"),
("Bu satır başlık mı?  (Tahminim: {})", "Is this row a header?  (My guess: {})", "Ist diese Zeile eine Kopfzeile?  (Vermutung: {})"),
("evet", "yes", "ja"), ("hayır", "no", "nein"),
("Evet: 1. satır atlanır, yeni sütunların adları buraya yazılır.", "Yes: row 1 is skipped, the new column names are written here.",
 "Ja: Zeile 1 wird übersprungen, die neuen Spaltennamen kommen hierhin."),
("Hayır: 1. satırdan itibaren taranır, sütun adı yazılmaz.", "No: scanning starts at row 1, no column names are written.",
 "Nein: Suche ab Zeile 1, keine Spaltennamen."),
("Seçilen sütunlarda dolu hücre bulunamadı.", "No filled cells in the selected columns.", "Keine gefüllten Zellen in den gewählten Spalten."),
("{} satır taranacak (iki hücresi de boş olan satırlar atlanır).", "{} rows will be scanned (rows with both cells empty are skipped).",
 "{} Zeilen werden geprüft (Zeilen mit zwei leeren Zellen werden übersprungen)."),
("Tahmini süre: en az ~{} dk (Mouser sınırı: dakikada 30 sorgu).", "Estimated time: at least ~{} min (Mouser limit: 30 queries per minute).",
 "Geschätzte Dauer: mindestens ~{} min (Mouser-Limit: 30 Abfragen pro Minute)."),
("Günlük sınır: Mouser ve Digi-Key ~1000, Farnell planına göre.", "Daily limit: Mouser and Digi-Key ~1000, Farnell per your plan.",
 "Tageslimit: Mouser und Digi-Key ~1000, Farnell je nach Tarif."),
("Sonuçlar en sağdaki ilk boş sütunlara yazılır:", "Results are written to the first empty columns on the right:",
 "Ergebnisse kommen in die ersten leeren Spalten rechts:"),
("Boş üretici no ve Digi-Key no hücreleri doldurulur (dolu hücrelere dokunulmaz).",
 "Empty Mfr no and Digi-Key no cells are filled in (filled cells are left untouched).",
 "Leere Zellen für Herstellernr. und Digi-Key-Nr. werden gefüllt (gefüllte bleiben unverändert)."),
("Digi-Key no: Digi-Reel öncelikli; Farnell no: kesik bant öncelikli.", "Digi-Key no: Digi-Reel preferred; Farnell no: cut tape preferred.",
 "Digi-Key-Nr.: Digi-Reel bevorzugt; Farnell-Nr.: Gurtabschnitt bevorzugt."),
("Önce .bak yedeği alınır. Dosya Excel'de açıksa kapat.", "A .bak backup is made first. Close the file if it is open in Excel.",
 "Zuerst wird eine .bak-Sicherung erstellt. Datei in Excel schließen, falls geöffnet."),
("Tarama sırasında ekran her parçayla güncellenir, kutular kilitli kalır; bitince Önceki/Sonraki ile gezebilirsin.",
 "During the scan the screen updates with each part and the fields stay locked; afterwards browse with Previous/Next.",
 "Während der Prüfung wird die Anzeige je Bauteil aktualisiert, die Felder sind gesperrt; danach mit Zurück/Weiter blättern."),
("Not: Excel dosyasındaki resim ve grafikler kaydederken kaybolabilir (.bak yedeğinde kalır).",
 "Note: images and charts in the Excel file may be lost on saving (they remain in the .bak backup).",
 "Hinweis: Bilder und Diagramme in der Excel-Datei können beim Speichern verloren gehen (bleiben in der .bak-Sicherung)."),
("Başlatılsın mı?", "Start?", "Starten?"),
("BOM taraması", "BOM scan", "Stücklistenprüfung"),
("BOM {}/{}: {} → {}   (kalan ~{} dk)", "BOM {}/{}: {} → {}   (~{} min left)", "Stückliste {}/{}: {} → {}   (noch ~{} min)"),
("BOM {}/{}: {} ...   (kalan ~{} dk)", "BOM {}/{}: {} ...   (~{} min left)", "Stückliste {}/{}: {} ...   (noch ~{} min)"),
("BOM {}/{}: {} → {}", "BOM {}/{}: {} → {}", "Stückliste {}/{}: {} → {}"),
("BOM {}/{}: {} ...", "BOM {}/{}: {} ...", "Stückliste {}/{}: {} ..."),
("Sorgu sınırı aşıldı, 60 sn bekleniyor...", "Query limit reached, waiting 60 s...", "Abfragelimit erreicht, 60 s Wartezeit..."),
("BOM: hata.", "BOM: error.", "Stückliste: Fehler."),
("Taranan: {} / {}  ({} dk)", "Scanned: {} / {}  ({} min)", "Geprüft: {} / {}  ({} min)"),
("Tüm distribütörlerde stokta: {}", "In stock at all distributors: {}", "Bei allen Distributoren vorrätig: {}"),
("Doldurulan boş hücre (üretici no / Digi-Key no): {}", "Empty cells filled (mfr no / Digi-Key no): {}",
 "Gefüllte leere Zellen (Herstellernr. / Digi-Key-Nr.): {}"),
("Üretici no uyuşmazlığı (Not sütununa bak): {}", "Mfr no mismatches (see Note column): {}", "Abweichende Herstellernr. (siehe Spalte Hinweis): {}"),
("Hata: {}", "Errors: {}", "Fehler: {}"),
("Sütunlar: {}", "Columns: {}", "Spalten: {}"),
("Ekranda gezilebilecek parça: {} (Önceki / Sonraki)", "Parts to browse on screen: {} (Previous / Next)",
 "Bauteile zum Blättern: {} (Zurück / Weiter)"),
("Dosya: {}  (yedek: .bak)", "File: {}  (backup: .bak)", "Datei: {}  (Sicherung: .bak)"),
("Yarıda kaldı: {}", "Stopped early: {}", "Abgebrochen: {}"),
("kullanıcı durdurdu", "stopped by user", "vom Benutzer gestoppt"),
("art arda 5 hata (bağlantı veya günlük sorgu sınırı)", "5 errors in a row (connection or daily query limit)",
 "5 Fehler hintereinander (Verbindung oder Tageslimit)"),
("İlk hatalar:", "First errors:", "Erste Fehler:"),
("BOM bitti: {}/{} satır.", "BOM done: {}/{} rows.", "Stückliste fertig: {}/{} Zeilen."),
# Excel başlık ve hücre değerleri
("Digikey no", "Digikey no", "Digikey-Nr."), ("Digikey stok", "Digikey stock", "Digikey Bestand"),
("Mouser stok", "Mouser stock", "Mouser Bestand"), ("Farnell stok", "Farnell stock", "Farnell Bestand"),
("Not", "Note", "Hinweis"),
("yok", "none", "keine"), ("hata", "error", "Fehler"), ("birden fazla", "multiple", "mehrere"),
("anahtar yok", "no key", "kein Schlüssel"),
# --- çizim, kaydetme
("Dosyada çizimi olan sembol yok.", "No symbol with a drawing in the file.", "Kein Symbol mit Zeichnung in der Datei."),
("Çizim yüklenemedi", "Could not load drawing", "Zeichnung nicht ladbar"),
("Şablon klasörü", "Template folder", "Vorlagenordner"),
("Şablon klasörü oluşturulamadı:", "Could not create the template folder:", "Vorlagenordner konnte nicht angelegt werden:"),
("Klasör: {}", "Folder: {}", "Ordner: {}"),
("Eksik", "Missing", "Fehlt"),
("Sembol adı boş olamaz.", "Symbol name cannot be empty.", "Symbolname darf nicht leer sein."),
("Çizim şablonu okunamadı", "Could not read drawing template", "Zeichnungsvorlage nicht lesbar"),
("Pinsiz çizim", "Drawing without pins", "Zeichnung ohne Pins"),
("Seçili çizimde hiç pin yok. Entegreler için 'Dosyadan seç...' ile doğru çizimi seçmen gerekir.",
 "The selected drawing has no pins. For ICs choose the correct drawing with 'From file...'.",
 "Die gewählte Zeichnung hat keine Pins. Für ICs die richtige Zeichnung über 'Aus Datei...' wählen."),
("Yine de pinsiz kaydedilsin mi?", "Save without pins anyway?", "Trotzdem ohne Pins speichern?"),
("Pin / pad uyuşmazlığı", "Pin / pad mismatch", "Pin-/Pad-Abweichung"),
("Yine de kaydedilsin mi?", "Save anyway?", "Trotzdem speichern?"),
("Kütüphane okunamadı", "Could not read library", "Bibliothek nicht lesbar"),
("Bu ad kütüphanede zaten var:", "This name already exists in the library:", "Dieser Name existiert bereits in der Bibliothek:"),
("Üretici numarası eklenmiş hali de zaten var:", "The name with the mfr number appended also exists:",
 "Auch der Name mit angehängter Herstellernr. existiert bereits:"),
("Büyük ihtimalle aynı parça daha önce eklenmiş; yeniden eklenmeyecek.", "Most likely the same part was added before; it will not be added again.",
 "Wahrscheinlich wurde dasselbe Bauteil schon hinzugefügt; es wird nicht erneut hinzugefügt."),
("'{}' sembolünün üzerine yazılsın mı? (Eski dosya .bak olarak yedeklenir.)", "Overwrite symbol '{}'? (The old file is backed up as .bak.)",
 "Symbol '{}' überschreiben? (Alte Datei wird als .bak gesichert.)"),
("Kaydetme iptal edildi (parça zaten var).", "Save cancelled (part already exists).", "Speichern abgebrochen (Bauteil existiert bereits)."),
("Aynı ad var", "Name already exists", "Name existiert bereits"),
("Kütüphanede bu adla bir sembol var:", "A symbol with this name exists in the library:", "In der Bibliothek gibt es ein Symbol mit diesem Namen:"),
("Önerilen yeni ad (sonuna üretici numarası eklendi):", "Suggested new name (mfr number appended):", "Vorgeschlagener neuer Name (Herstellernr. angehängt):"),
("Evet: yeni adla ekle", "Yes: add with the new name", "Ja: mit neuem Namen hinzufügen"),
("Hayır: eski '{}' sembolünün üzerine yaz (.bak yedeği alınır)", "No: overwrite the old symbol '{}' (.bak backup is made)",
 "Nein: altes Symbol '{}' überschreiben (.bak-Sicherung)"),
("İptal: kaydetme", "Cancel: don't save", "Abbrechen: nicht speichern"),
("'{}' kütüphanede zaten var ve ada eklenecek üretici numarası yok.", "'{}' already exists in the library and there is no mfr number to append.",
 "'{}' existiert bereits und es gibt keine Herstellernr. zum Anhängen."),
("Üzerine yazılsın mı? (Eski dosya .bak olarak yedeklenir.)", "Overwrite? (The old file is backed up as .bak.)",
 "Überschreiben? (Alte Datei wird als .bak gesichert.)"),
("Kaydetme iptal edildi.", "Save cancelled.", "Speichern abgebrochen."),
("Kaydedilemedi", "Could not save", "Speichern fehlgeschlagen"),
("Kaydedildi", "Saved", "Gespeichert"),
("Yeni kütüphane oluşturuldu ve parça eklendi", "New library created and part added", "Neue Bibliothek angelegt und Bauteil hinzugefügt"),
("Parça kütüphaneye eklendi", "Part added to library", "Bauteil zur Bibliothek hinzugefügt"),
("Parça güncellendi", "Part updated", "Bauteil aktualisiert"),
("Yeni kütüphane oluşturuldu ve parça eklendi: {}  →  {}", "New library created and part added: {}  →  {}",
 "Neue Bibliothek angelegt und Bauteil hinzugefügt: {}  →  {}"),
("Parça kütüphaneye eklendi: {}  →  {}", "Part added to library: {}  →  {}", "Bauteil zur Bibliothek hinzugefügt: {}  →  {}"),
("Parça güncellendi: {}  →  {}", "Part updated: {}  →  {}", "Bauteil aktualisiert: {}  →  {}"),
("KiCad açıksa kütüphaneyi yeniden yükle (Sembol Düzenleyici'yi kapatıp aç).",
 "If KiCad is open, reload the library (close and reopen the Symbol Editor).",
 "Falls KiCad geöffnet ist, Bibliothek neu laden (Symbol-Editor schließen und öffnen)."),
("Footprint dosyası bulunamadı: {}.kicad_mod", "Footprint file not found: {}.kicad_mod", "Footprint-Datei nicht gefunden: {}.kicad_mod"),
("Sembol pinleri ile '{}' pad'leri aynı değil.", "Symbol pins and the pads of '{}' do not match.", "Symbolpins und Pads von '{}' stimmen nicht überein."),
("Sadece sembolde: {}", "Only in symbol: {}", "Nur im Symbol: {}"),
("Sadece footprint'te: {}", "Only in footprint: {}", "Nur im Footprint: {}"),
# --- şablonlar
("Okunamadı", "Could not read", "Nicht lesbar"),
("Şablon", "Template", "Vorlage"),
("Kütüphanede şablona uygun çizim bulunamadı.", "No drawings suitable as templates found in the library.",
 "Keine als Vorlage geeigneten Zeichnungen in der Bibliothek."),
("{}  ←  {}  ({} sembol bu çizimi kullanıyor)", "{}  ←  {}  ({} symbols use this drawing)", "{}  ←  {}  ({} Symbole nutzen diese Zeichnung)"),
("Şu şablonlar senin kütüphanendeki çizimlerle değiştirilecek:", "These templates will be replaced with drawings from your library:",
 "Diese Vorlagen werden durch Zeichnungen aus deiner Bibliothek ersetzt:"),
("Değişmeyecekler (uygun çizim yok): {}", "Unchanged (no suitable drawing): {}", "Unverändert (keine passende Zeichnung): {}"),
("Eski dosyalar .bak olarak saklanır. Devam edilsin mi?", "Old files are kept as .bak. Continue?", "Alte Dateien bleiben als .bak erhalten. Fortfahren?"),
("Şablonları kütüphaneden al", "Import templates from library", "Vorlagen aus Bibliothek übernehmen"),
("{} şablon kütüphanenden güncellendi.", "{} templates updated from your library.", "{} Vorlagen aus deiner Bibliothek aktualisiert."),
("Şablon: {}", "Template: {}", "Vorlage: {}"),
("Dosyadan: {} → {}", "From file: {} → {}", "Aus Datei: {} → {}"),
("Varsayılan (şablondaki direnç çizimi)", "Default (resistor drawing from template)", "Standard (Widerstandszeichnung der Vorlage)"),
("Direnç", "Resistor", "Widerstand"), ("Kondansatör", "Capacitor", "Kondensator"),
("Kondansatör (kutuplu)", "Capacitor (polarized)", "Kondensator (gepolt)"),
("Bobin", "Inductor", "Spule"), ("Ferrit boncuk", "Ferrite bead", "Ferritperle"), ("Sigorta", "Fuse", "Sicherung"),
("Diyot", "Diode", "Diode"), ("Schottky diyot", "Schottky diode", "Schottky-Diode"),
("Zener / tek yönlü TVS", "Zener / unidirectional TVS", "Zener / unidirektionale TVS"),
("TVS (çift yönlü)", "TVS (bidirectional)", "TVS (bidirektional)"),
("Çift N-MOSFET", "Dual N-MOSFET", "Dual-N-MOSFET"), ("Çift P-MOSFET", "Dual P-MOSFET", "Dual-P-MOSFET"),
("NPN transistör", "NPN transistor", "NPN-Transistor"), ("PNP transistör", "PNP transistor", "PNP-Transistor"),
("Kristal (2 pin)", "Crystal (2 pin)", "Quarz (2 Pins)"), ("Genel (pinsiz kutu)", "Generic (box without pins)", "Allgemein (Kasten ohne Pins)"),
# --- ayarlar
("Mouser Search API anahtarı", "Mouser Search API key", "Mouser Search API-Schlüssel"),
("Farnell (element14) API anahtarı", "Farnell (element14) API key", "Farnell (element14) API-Schlüssel"),
("Farnell mağazası", "Farnell store", "Farnell-Shop"),
("Stok ve fiyat bu mağazanın verisinden gelir.", "Stock and price come from this store's data.", "Bestand und Preis stammen aus diesem Shop."),
("Footprint klasörü (.pretty)", "Footprint folder (.pretty)", "Footprint-Ordner (.pretty)"),
("Kütüphane takma adı klasör adından alınır (udmu.pretty → udmu:).", "The library nickname is taken from the folder name (udmu.pretty → udmu:).",
 "Der Bibliotheks-Spitzname kommt aus dem Ordnernamen (udmu.pretty → udmu:)."),
("1. distribütör sütunu", "1st distributor column", "1. Distributorspalte"),
("Çizim şablonları", "Drawing templates", "Zeichnungsvorlagen"),
("Şablonları kütüphanemden al...", "Import templates from my library...", "Vorlagen aus meiner Bibliothek..."),
("Kütüphane alanları", "Library fields", "Bibliotheksfelder"),
("Tüm sembolleri {} alana tamamla...", "Complete all symbols to {} fields...", "Alle Symbole auf {} Felder ergänzen..."),
("Bilgiler düz metin olarak şuraya kaydedilir:", "Credentials are stored as plain text in:", "Zugangsdaten werden als Klartext gespeichert in:"),
("Ayarlar kaydedildi.", "Settings saved.", "Einstellungen gespeichert."),
("Kaydet", "Save", "Speichern"),
("Dil / Language / Sprache", "Dil / Language / Sprache", "Dil / Language / Sprache"),
("Dil değişikliği program yeniden başlatılınca geçerli olur. Şimdi yeniden başlatılsın mı?",
 "The language change takes effect after a restart. Restart now?",
 "Die Sprachänderung wird nach einem Neustart wirksam. Jetzt neu starten?"),
("Dil", "Language", "Sprache"),
("{} sembolün hepsinde {} alan zaten var.", "All {} symbols already have {} fields.", "Alle {} Symbole haben bereits {} Felder."),
("{}: {} sembol", "{}: {} symbols", "{}: {} Symbole"),
("{} sembolden {} tanesine eksik alan eklenecek:", "Missing fields will be added to {1} of {0} symbols:",
 "Bei {1} von {0} Symbolen werden fehlende Felder ergänzt:"),
("Alanlar boş ve gizli eklenir (Distributor 3 = LCSC, Distributor 4 = Farnell). Mevcut değerlere ve çizimlere dokunulmaz.",
 "Fields are added empty and hidden (Distributor 3 = LCSC, Distributor 4 = Farnell). Existing values and drawings are not touched.",
 "Felder werden leer und verborgen ergänzt (Distributor 3 = LCSC, Distributor 4 = Farnell). Vorhandene Werte und Zeichnungen bleiben."),
("Önce yedek alınır: {}.bak", "A backup is made first: {}.bak", "Zuerst wird gesichert: {}.bak"),
("KiCad'de bu kütüphane açıksa önce kapat.", "Close this library in KiCad first if it is open.", "Diese Bibliothek in KiCad zuerst schließen, falls geöffnet."),
("Devam edilsin mi?", "Continue?", "Fortfahren?"),
("Kütüphane alanlarını tamamla", "Complete library fields", "Bibliotheksfelder ergänzen"),
("Yazılamadı", "Could not write", "Schreiben fehlgeschlagen"),
("{} sembol {} alana tamamlandı: {}", "{} symbols completed to {} fields: {}", "{} Symbole auf {} Felder ergänzt: {}"),
("Tamamlandı", "Done", "Fertig"),
("{} sembol güncellendi.", "{} symbols updated.", "{} Symbole aktualisiert."),
("Yedek: {}.bak", "Backup: {}.bak", "Sicherung: {}.bak"),
("Eksik API bilgisi", "Missing API credentials", "Fehlende API-Zugangsdaten"),
("Kayıtlı anahtarların korunuyor. Şu distribütörün bilgisi eksik:", "Your saved keys are kept. Credentials missing for:",
 "Deine gespeicherten Schlüssel bleiben erhalten. Es fehlen Zugangsdaten für:"),
("Şimdi Ayarlar'dan girmek ister misin?", "Enter them in Settings now?", "Jetzt in den Einstellungen eintragen?"),
("Evet: Ayarlar açılır (diğer alanlar dolu gelir)", "Yes: Settings open (other fields stay filled)", "Ja: Einstellungen öffnen (andere Felder bleiben gefüllt)"),
("Hayır: şimdilik geç", "No: skip for now", "Nein: vorerst überspringen"),
("İptal: bunun için bir daha sorma", "Cancel: don't ask again for this", "Abbrechen: nicht mehr fragen"),
("Eksik paket", "Missing package", "Fehlendes Paket"),
("'{}' paketi yüklü değil.", "Package '{}' is not installed.", "Paket '{}' ist nicht installiert."),
("'{}' paketi yüklü değil.{}", "Package '{}' is not installed.{}", "Paket '{}' ist nicht installiert.{}"),
("Şimdi pip ile yüklensin mi?", "Install it now with pip?", "Jetzt mit pip installieren?"),
("Yüklenemedi", "Installation failed", "Installation fehlgeschlagen"),
("{} yüklenemedi:", "{} could not be installed:", "{} konnte nicht installiert werden:"),
("Terminalde şunu çalıştır:", "Run this in a terminal:", "Im Terminal ausführen:"),
("Beklenmeyen hata", "Unexpected error", "Unerwarteter Fehler"),
("Ayrıntı: {}", "Details: {}", "Details: {}"),
# --- V6.7: liste araması, LCSC, site / para birimi
("Liste araması", "List search", "Listensuche"),
("Liste görünümü", "List view", "Listenansicht"),
("Kütüphane bakımı", "Library maintenance", "Bibliothekspflege"),
("Boş distribütör kayıtlarını doldur...", "Fill empty distributor entries...", "Leere Distributor-Einträge füllen..."),
("Boş distribütör kayıtlarını doldur", "Fill empty distributor entries", "Leere Distributor-Einträge füllen"),
("Boş distribütör kayıtları taranıyor", "Scanning empty distributor entries", "Leere Distributor-Einträge werden geprüft"),
("Başlıyor...", "Starting...", "Startet..."), ("Ekle", "Add", "Hinzufügen"),
("Distribütör sırasını düzenle...", "Reorder distributors...", "Distributoren neu ordnen..."),
("Distribütör sırasını düzenle", "Reorder distributors", "Distributoren neu ordnen"),
("Simülasyon bilgilerini tamamla (R, C, L)...", "Complete simulation data (R, C, L)...", "Simulationsdaten ergänzen (R, C, L)..."),
("Simülasyon bilgilerini tamamla", "Complete simulation data", "Simulationsdaten ergänzen"),
("Distribütör önceliği (sembol alanlarının sırası)", "Distributor priority (order of symbol fields)",
 "Distributor-Priorität (Reihenfolge der Symbolfelder)"),
("{}. distribütör", "Distributor {}", "{}. Distributor"),
("Uygula", "Apply", "Anwenden"), ("Kapat", "Close", "Schließen"), ("Vazgeç", "Cancel", "Abbrechen"),
("Liste görünümü için Ayarlar'dan Digi-Key bilgilerini gir.", "Enter Digi-Key credentials in Settings to use the list view.",
 "Für die Listenansicht Digi-Key-Zugangsdaten in den Einstellungen eintragen."),
("Paket kuruluyor: {}...", "Installing package: {}...", "Paket wird installiert: {}..."),
("Distribütörler", "Distributors", "Distributoren"), ("Kütüphaneler", "Libraries", "Bibliotheken"),
("Genel", "General", "Allgemein"), ("Araçlar", "Tools", "Werkzeuge"),
("Kayıt yerleri", "Save locations", "Speicherorte"), ("Sembol alanları", "Symbol fields", "Symbolfelder"),
("Dosyalar", "Files", "Dateien"), ("Program klasörünü aç", "Open program folder", "Programmordner öffnen"),
("Şablon klasörünü aç", "Open template folder", "Vorlagenordner öffnen"),
("Search API anahtarı", "Search API key", "Search-API-Schlüssel"), ("Site", "Site", "Website"),
("Para birimi", "Currency", "Währung"), ("API anahtarı", "API key", "API-Schlüssel"), ("Mağaza", "Store", "Shop"),
("LCSC'yi de sorgula", "Also query LCSC", "Auch LCSC abfragen"),
("Footprint kütüphanesi (.pretty)", "Footprint library (.pretty)", "Footprint-Bibliothek (.pretty)"),
("Kaydederken sembol, footprint ve 3D modeli indir", "Download symbol, footprint and 3D model on save",
 "Beim Speichern Symbol, Footprint und 3D-Modell laden"),
# --- V7.0
("Sembol kütüphanesi:", "Symbol library:", "Symbolbibliothek:"),
("Footprint kütüphanesi:", "Footprint library:", "Footprint-Bibliothek:"),
("3D model klasörü:", "3D model folder:", "3D-Modellordner:"),
("(Ayarlar'dan seçilmemiş)", "(not set in Settings)", "(nicht in Einstellungen gesetzt)"),
("Kütüphane seçilmemiş", "No library selected", "Keine Bibliothek gewählt"),
("Sembol kütüphanesi seçilmemiş. Ayarlar'dan seç; boşken kayıt yapılmaz.",
 "No symbol library selected. Choose one in Settings; nothing is saved while it is empty.",
 "Keine Symbolbibliothek gewählt. In den Einstellungen wählen; ohne sie wird nichts gespeichert."),
("EasyEDA'dan indiriliyor: {} ...", "Downloading from EasyEDA: {} ...", "Lade von EasyEDA: {} ..."),
("Kütüphanede çakışma var", "Library conflict", "Konflikt in der Bibliothek"),
("Kaydetmeden önce üç yer kontrol edildi. Her satır için ne yapılacağını seç:",
 "Three places were checked before saving. Choose what to do for each row:",
 "Vor dem Speichern wurden drei Stellen geprüft. Für jede Zeile wählen:"),
("Parça", "Item", "Element"), ("Eklenecek", "To add", "Hinzuzufügen"),
("Kütüphanede olan", "In library", "In der Bibliothek"), ("Ne yapılsın?", "Action", "Aktion"),
("Sembol", "Symbol", "Symbol"), ("Footprint", "Footprint", "Footprint"), ("3D model", "3D model", "3D-Modell"),
("Mevcut olanı kullan", "Use existing", "Vorhandenes verwenden"),
("Üzerine yaz", "Overwrite", "Überschreiben"), ("Yeni adla ekle", "Add with new name", "Mit neuem Namen hinzufügen"),
("Atla", "Skip", "Überspringen"), ("Atla (kaydetme)", "Skip (don't save)", "Überspringen (nicht speichern)"),
("İptal", "Cancel", "Abbrechen"),
("3D model klasörü", "3D model folder", "3D-Modellordner"),
("3D yol değişkeni (isteğe bağlı)", "3D path variable (optional)", "3D-Pfadvariable (optional)"),
("Sembol kütüphanesi (.kicad_sym)", "Symbol library (.kicad_sym)", "Symbolbibliothek (.kicad_sym)"),
("Kaydederken LCSC numarasıyla sembol, footprint ve 3D modeli EasyEDA'dan indir",
 "On save, download symbol, footprint and 3D model from EasyEDA by LCSC number",
 "Beim Speichern Symbol, Footprint und 3D-Modell per LCSC-Nr. von EasyEDA laden"),

("Henüz bir liste araması yapılmadı.", "No list search has been made yet.", "Noch keine Listensuche durchgeführt."),
("LCSC no", "LCSC no", "LCSC-Nr."),
("Seçim iptal edildi.", "Selection cancelled.", "Auswahl abgebrochen."),
("Digi-Key liste araması...", "Digi-Key list search...", "Digi-Key-Listensuche..."),
("Digi-Key liste araması: {}", "Digi-Key list search: {}", "Digi-Key-Listensuche: {}"),
("Digi-Key'de stokta '{}' için sonuç yok.", "No in-stock results at Digi-Key for '{}'.", "Keine lagernden Ergebnisse bei Digi-Key für '{}'."),
("Çift tıkla / Enter = seç ve ana ekrana aktar.  Sağ tık = kopyala / tarayıcıda aç.  Fareyle satırın üstünde dur = resim.",
 "Double-click / Enter = select and transfer.  Right-click = copy / open in browser.  Hover over a row = image.",
 "Doppelklick / Enter = auswählen und übernehmen.  Rechtsklick = kopieren / im Browser öffnen.  Maus über Zeile = Bild."),
("Özellikler", "Specifications", "Eigenschaften"),
("Üretici", "Manufacturer", "Hersteller"),
("Stok", "Stock", "Bestand"),
("Birim fiyat ({})", "Unit price ({})", "Stückpreis ({})"),
("Açıklama", "Description", "Beschreibung"),
("stoğa göre sıralı", "sorted by stock", "nach Bestand sortiert"),
("UYARI: Digi-Key sıralamayı kabul etmedi, sadece yüklenen sayfalar sıralı",
 "WARNING: Digi-Key did not accept sorting, only loaded pages are sorted",
 "ACHTUNG: Digi-Key hat die Sortierung nicht akzeptiert, nur geladene Seiten sind sortiert"),
("{} / {} ürün gösteriliyor ({}).", "Showing {} / {} products ({}).", "{} / {} Produkte angezeigt ({})."),
("Sonraki 50 ürün yükleniyor (1 sorgu)...", "Loading next 50 products (1 query)...", "Nächste 50 Produkte werden geladen (1 Abfrage)..."),
("Daha fazla (50)", "More (50)", "Mehr (50)"),
("Üretici numarasını kopyala", "Copy manufacturer number", "Herstellernummer kopieren"),
("Digi-Key numarasını kopyala", "Copy Digi-Key number", "Digi-Key-Nummer kopieren"),
("Satırı kopyala", "Copy row", "Zeile kopieren"),
("Digi-Key sayfasını tarayıcıda aç", "Open Digi-Key page in browser", "Digi-Key-Seite im Browser öffnen"),
("Datasheet'i aç", "Open datasheet", "Datenblatt öffnen"),
("{}'da tarayıcıda aç (test)", "Open at {} in browser (test)", "Bei {} im Browser öffnen (Test)"),
("Kopyalandı: {}", "Copied: {}", "Kopiert: {}"),
("Digi-Key sitesi", "Digi-Key site", "Digi-Key-Website"),
("Para birimi (Digi-Key)", "Currency (Digi-Key)", "Währung (Digi-Key)"),
("Mouser sitesi", "Mouser site", "Mouser-Website"),
("Fiyat bu para biriminde gelir; seçilen site desteklemiyorsa Digi-Key hata verir.",
 "Prices come in this currency; Digi-Key returns an error if the site does not support it.",
 "Preise in dieser Währung; Digi-Key meldet einen Fehler, wenn die Website sie nicht unterstützt."),
("LCSC'yi de sorgula (anahtar gerekmez; resmî olmayan API)", "Also query LCSC (no key needed; unofficial API)",
 "Auch LCSC abfragen (kein Schlüssel nötig; inoffizielle API)"),
("LCSC kapalı, LCSC atlandı.", "LCSC disabled, LCSC skipped.", "LCSC deaktiviert, LCSC übersprungen."),
("LCSC sorgulanıyor...", "Querying LCSC...", "LCSC wird abgefragt..."),
("LCSC: sonuç bulunamadı.", "LCSC: no results.", "LCSC: keine Ergebnisse."),
("LCSC: seçim yapılmadı.", "LCSC: nothing selected.", "LCSC: keine Auswahl."),
("LCSC: doğru parçayı seç", "LCSC: select the correct part", "LCSC: richtiges Bauteil wählen"),
("LCSC'de '{}' bulunamadı.", "'{}' not found at LCSC.", "'{}' bei LCSC nicht gefunden."),
("Mouser'da '{}' bulunamadı.", "'{}' not found at Mouser.", "'{}' bei Mouser nicht gefunden."),
("Farnell'de '{}' bulunamadı.", "'{}' not found at Farnell.", "'{}' bei Farnell nicht gefunden."),
("Digi-Key sorgulanıyor (birincil)...", "Querying Digi-Key (primary)...", "Digi-Key wird abgefragt (primär)..."),
("Üretici numarası Digi-Key'den alındı: {}", "Manufacturer number taken from Digi-Key: {}", "Herstellernummer von Digi-Key übernommen: {}"),
("TEKNİK ÖZELLİKLER (LCSC)", "TECHNICAL SPECIFICATIONS (LCSC)", "TECHNISCHE DATEN (LCSC)"),
("Fiyat (USD)    : {}", "Price (USD)    : {}", "Preis (USD)    : {}"),
("Kılıf          : {}", "Package        : {}", "Gehäuse        : {}"),
("LCSC no        : {}", "LCSC no        : {}", "LCSC-Nr.       : {}"),
# --- V7.7: sembol adına üretici no
("Sembol adlarına üretici no ekle...", "Add manufacturer no to symbol names...", "Herstellernr. an Symbolnamen anhängen..."),
("Sembol adlarına üretici no ekle", "Add manufacturer no to symbol names", "Herstellernr. an Symbolnamen anhängen"),
("Adında üretici numarası olmayan sembollerin sonuna ekler (Digi-Key numarası, yoksa LCSC, Mouser, Farnell). İstersen şemalardaki bağlantıları da yeni ada çevirir.",
 "Appends the manufacturer number to symbols whose name lacks it (Digi-Key number, else LCSC, Mouser, Farnell). Optionally updates the links in your schematics.",
 "Hängt die Herstellernummer an Symbolnamen ohne Nummer an (Digi-Key, sonst LCSC, Mouser, Farnell). Auf Wunsch werden auch die Verknüpfungen in den Schaltplänen umbenannt."),
("Üretici numaraları farklı", "Manufacturer numbers differ", "Herstellernummern unterschiedlich"),
("Distribütörlerdeki üretici numaraları farklı:", "Manufacturer numbers differ between distributors:", "Herstellernummern der Distributoren unterscheiden sich:"),
("{}: {}  (sembol adında kullanılan)", "{}: {}  (used in the symbol name)", "{}: {}  (im Symbolnamen verwendet)"),
("Sembol yine de {} numarasıyla kaydedilecek:", "The symbol will still be saved with the {} number:", "Das Symbol wird trotzdem mit der {}-Nummer gespeichert:"),
("(Sembol adında bu numara yok; ad elle değiştirilmiş.)", "(The symbol name does not contain this number; it was edited manually.)", "(Der Symbolname enthält diese Nummer nicht; er wurde manuell geändert.)"),
("DİKKAT: Sembol çizimi, footprint ve 3D model LCSC parçasından ({}) indirilecek.", "WARNING: Symbol drawing, footprint and 3D model will be downloaded from the LCSC part ({}).", "ACHTUNG: Symbolzeichnung, Footprint und 3D-Modell werden vom LCSC-Teil ({}) geladen."),
("Bu farklı bir parça olabilir; kılıf ve pin düzenini kontrol et.", "This may be a different part; check the package and pinout.", "Das kann ein anderes Teil sein; Gehäuse und Pinbelegung prüfen."),
("Kaydedilsin mi?", "Save?", "Speichern?"),
("Yeniden adlandırılacak: {}   Adında zaten var: {}   Atlanan: {}   Dikkat (numaralar farklı): {}",
 "To rename: {}   Already in name: {}   Skipped: {}   Attention (numbers differ): {}",
 "Umzubenennen: {}   Bereits im Namen: {}   Übersprungen: {}   Achtung (Nummern verschieden): {}"),
("Numara: Digi-Key yuvası, yoksa LCSC, Mouser, Farnell. Alanlar ve çizim değişmez.", "Number: Digi-Key slot, else LCSC, Mouser, Farnell. Fields and drawing stay unchanged.", "Nummer: Digi-Key-Platz, sonst LCSC, Mouser, Farnell. Felder und Zeichnung bleiben unverändert."),
("DİKKAT: Bu sembolleri kullanan şemalar eski adı arar. Uygulamadan sonra şema klasörünü seçersen bağlantılar da çevrilir.",
 "WARNING: Schematics using these symbols look for the old name. Select the project folder after applying to update the links too.",
 "ACHTUNG: Schaltpläne mit diesen Symbolen suchen den alten Namen. Nach dem Anwenden den Projektordner wählen, um die Verknüpfungen mit umzubenennen."),
("ATLANDI – üretici numarası yok", "SKIPPED – no manufacturer number", "ÜBERSPRUNGEN – keine Herstellernummer"),
("ATLANDI – yeni ad kütüphanede zaten var (elle düzelt)", "SKIPPED – new name already exists in the library (fix manually)", "ÜBERSPRUNGEN – neuer Name existiert bereits (manuell korrigieren)"),
("DİKKAT – yuvalardaki üretici numaraları farklı (adda ilk numara kullanıldı)", "ATTENTION – manufacturer numbers differ between slots (first number used in name)", "ACHTUNG – Herstellernummern der Plätze verschieden (erste Nummer im Namen verwendet)"),
("Yeniden adlandırılacak", "To rename", "Umzubenennen"),
("{} sembol yeniden adlandırıldı.", "{} symbols renamed.", "{} Symbole umbenannt."),
("Şemaları güncelle", "Update schematics", "Schaltpläne aktualisieren"),
("Şemalardaki '{}:...' bağlantıları da yeni adlara çevrilsin mi?", "Also rename the '{}:...' links in your schematics?", "Auch die '{}:...'-Verknüpfungen in den Schaltplänen umbenennen?"),
("Proje klasörünü seç; alt klasörlerdeki tüm .kicad_sch dosyaları taranır.", "Select the project folder; all .kicad_sch files in subfolders are scanned.", "Projektordner wählen; alle .kicad_sch-Dateien in Unterordnern werden geprüft."),
("KiCad'de proje açıksa önce kapat.", "Close the project in KiCad first if it is open.", "Projekt in KiCad vorher schließen, falls geöffnet."),
("Ad listesi: {}", "Name list: {}", "Namensliste: {}"),
("Proje klasörünü seç", "Select project folder", "Projektordner wählen"),
("Başka bir proje klasörü de güncellensin mi?", "Update another project folder?", "Einen weiteren Projektordner aktualisieren?"),
("Klasör: {}", "Folder: {}", "Ordner: {}"),
("Şema dosyası: {}   Değişecek: {}   Yerleşik sembol: {}", "Schematic files: {}   To change: {}   Placed symbols: {}", "Schaltplandateien: {}   Zu ändern: {}   Platzierte Symbole: {}"),
("Takma ad: {} (kütüphane dosyasının adı)", "Nickname: {} (library file name)", "Spitzname: {} (Name der Bibliotheksdatei)"),
("OKUNAMADI", "COULD NOT READ", "NICHT LESBAR"),
("DEĞİŞTİRİLMEDİ – başka takma adla bağlı (sym-lib-table'daki adı kontrol et)", "NOT CHANGED – linked with another nickname (check the name in sym-lib-table)", "NICHT GEÄNDERT – mit anderem Spitznamen verknüpft (Namen in sym-lib-table prüfen)"),
("Değişecek", "To change", "Zu ändern"),
("{} şema dosyası güncellendi (yedekler: .bak).", "{} schematic files updated (backups: .bak).", "{} Schaltplandateien aktualisiert (Sicherungen: .bak)."),
# --- V7.8: footprint courtyard / attr
("Footprint courtyard kontrolü", "Footprint courtyard check", "Footprint-Courtyard-Prüfung"),
("Footprint'te courtyard yok.", "The footprint has no courtyard.", "Der Footprint hat keinen Courtyard."),
("Gelen courtyard pad'leri / gövdeyi yeterli payla içine almıyor.", "The incoming courtyard does not enclose the pads / body with enough clearance.", "Der gelieferte Courtyard umschließt Pads / Gehäuse nicht mit genug Abstand."),
("Gelen courtyard gereğinden büyük (1 mm'den fazla).", "The incoming courtyard is larger than needed (more than 1 mm).", "Der gelieferte Courtyard ist größer als nötig (mehr als 1 mm)."),
("Gelen courtyard (kırmızı)", "Incoming courtyard (red)", "Gelieferter Courtyard (rot)"),
("Önerilen courtyard (yeşil)", "Proposed courtyard (green)", "Vorgeschlagener Courtyard (grün)"),
("pay {} mm (KLC F5.3)", "clearance {} mm (KLC F5.3)", "Abstand {} mm (KLC F5.3)"),
("3D model sınırı (turuncu kesik): hizalı, hesaba katıldı", "3D model outline (orange dashed): aligned, included", "3D-Modell-Umriss (orange gestrichelt): ausgerichtet, berücksichtigt"),
("3D model sınırı (gri kesik): kullanılmadı – {}", "3D model outline (grey dashed): not used – {}", "3D-Modell-Umriss (grau gestrichelt): nicht verwendet – {}"),
("Model KiCad'in 3D görünümünde de kayık duracak; gerekirse footprint düzenleyicide 3D model ofsetini düzelt.",
 "The model will also look shifted in KiCad's 3D viewer; if needed, fix the 3D model offset in the footprint editor.",
 "Das Modell erscheint auch im 3D-Viewer von KiCad verschoben; ggf. den 3D-Modell-Versatz im Footprint-Editor korrigieren."),
("Gri: pad, mavi: gövde (F.Fab / Cmts.User), sarı: silkscreen. Önerilen = bunların ve hizalı 3D modelin birleşimi + pay.",
 "Grey: pad, blue: body (F.Fab / Cmts.User), yellow: silkscreen. Proposed = union of these and the aligned 3D model + clearance.",
 "Grau: Pad, blau: Gehäuse (F.Fab / Cmts.User), gelb: Bestückungsdruck. Vorschlag = Vereinigung davon und des ausgerichteten 3D-Modells + Abstand."),
("Önerilen courtyard'ı kullan", "Use the proposed courtyard", "Vorgeschlagenen Courtyard verwenden"),
("Montaj türünü düzelt (attr): {} → {}", "Fix the mounting type (attr): {} → {}", "Montageart korrigieren (attr): {} → {}"),
("Gelen hâliyle bırak", "Keep as delivered", "Unverändert lassen"),
("Çizilecek bir şey yok", "Nothing to draw", "Nichts zu zeichnen"),
("3D model pad'lerin üzerinde değil (hizasız)", "3D model is not over the pads (misaligned)", "3D-Modell liegt nicht über den Pads (verschoben)"),
("3D model pad/gövde ölçüsünden çok büyük", "3D model is much larger than pads/body", "3D-Modell ist viel größer als Pads/Gehäuse"),
("3D model okunamadı", "3D model could not be read", "3D-Modell nicht lesbar"),
("3D model dosyası bulunamadı", "3D model file not found", "3D-Modelldatei nicht gefunden"),
("3D model ölçüsü okunamadı (WRL yok; STEP için OpenCascade kurulu değil)", "3D model size unreadable (no WRL; OpenCascade not installed for STEP)", "3D-Modellgröße nicht lesbar (kein WRL; OpenCascade für STEP nicht installiert)"),
("Footprint courtyard ve montaj türünü denetle...", "Check footprint courtyard and mounting type...", "Footprint-Courtyard und Montageart prüfen..."),
("Footprint kütüphanesindeki courtyard'ı pad, gövde, silkscreen ve hizalı 3D model sınırından yeniden hesaplar (KLC F5.3 payı); eksik/yanlış montaj türünü (attr smd / through_hole) düzeltir.",
 "Recalculates the courtyard in the footprint library from pads, body, silkscreen and the aligned 3D model (KLC F5.3 clearance); fixes missing/wrong mounting type (attr smd / through_hole).",
 "Berechnet den Courtyard in der Footprint-Bibliothek aus Pads, Gehäuse, Bestückungsdruck und ausgerichtetem 3D-Modell neu (KLC-F5.3-Abstand); korrigiert fehlende/falsche Montageart (attr smd / through_hole)."),
("Footprint courtyard ve montaj türü", "Footprint courtyard and mounting type", "Footprint-Courtyard und Montageart"),
("Önce Ayarlar → Kütüphaneler'den footprint kütüphanesini seç.", "First select the footprint library in Settings → Libraries.", "Zuerst unter Einstellungen → Bibliotheken die Footprint-Bibliothek wählen."),
("Footprint denetleniyor: {}/{} {}", "Checking footprint: {}/{} {}", "Prüfe Footprint: {}/{} {}"),
("Footprint: {}   Düzeltilecek: {}   Okunamadı: {}", "Footprints: {}   To fix: {}   Unreadable: {}", "Footprints: {}   Zu korrigieren: {}   Nicht lesbar: {}"),
("Önerilen courtyard = pad + gövde (F.Fab, Cmts.User) + silkscreen + hizalı 3D model + KLC F5.3 payı.",
 "Proposed courtyard = pads + body (F.Fab, Cmts.User) + silkscreen + aligned 3D model + KLC F5.3 clearance.",
 "Vorgeschlagener Courtyard = Pads + Gehäuse (F.Fab, Cmts.User) + Bestückungsdruck + ausgerichtetes 3D-Modell + KLC-F5.3-Abstand."),
("Montaj türü (attr): delikli pad varsa through_hole, yalnız SMD pad varsa smd.", "Mounting type (attr): through_hole if there are plated holes, smd if only SMD pads.", "Montageart (attr): through_hole bei Durchsteck-Pads, smd bei nur SMD-Pads."),
("Courtyard yok", "No courtyard", "Kein Courtyard"),
("Courtyard yetersiz (bir şey dışarı taşıyor ya da pay yarıdan az)", "Courtyard insufficient (something sticks out or clearance below half)", "Courtyard unzureichend (etwas ragt heraus oder Abstand unter der Hälfte)"),
("Courtyard gereğinden büyük (1 mm'den fazla)", "Courtyard larger than needed (more than 1 mm)", "Courtyard größer als nötig (mehr als 1 mm)"),
("Montaj türü (attr) eksik / yanlış", "Mounting type (attr) missing / wrong", "Montageart (attr) fehlt / falsch"),
("Bilgi – 3D model kullanılamadı (courtyard pad ve gövdeden hesaplanır)", "Info – 3D model not usable (courtyard computed from pads and body)", "Info – 3D-Modell nicht verwendbar (Courtyard aus Pads und Gehäuse berechnet)"),
("Her footprint'i çizimle tek tek göster ve sor", "Show each footprint with a drawing and ask", "Jeden Footprint mit Zeichnung einzeln zeigen und fragen"),
("{} footprint güncellendi (yedekler: .bak).", "{} footprints updated (backups: .bak).", "{} Footprints aktualisiert (Sicherungen: .bak)."),
("KiCad açıksa footprint kütüphanesini yeniden yükle.", "If KiCad is open, reload the footprint library.", "Falls KiCad geöffnet ist, die Footprint-Bibliothek neu laden."),
("Courtyard: uygun ({})", "Courtyard: OK ({})", "Courtyard: in Ordnung ({})"),
("Courtyard: düzeltildi ({} → {})", "Courtyard: fixed ({} → {})", "Courtyard: korrigiert ({} → {})"),
("Courtyard: gelen hâliyle bırakıldı ({})", "Courtyard: kept as delivered ({})", "Courtyard: unverändert gelassen ({})"),
("Montaj türü (attr): {} → {}", "Mounting type (attr): {} → {}", "Montageart (attr): {} → {}"),
("Montaj türü (attr): değiştirilmedi ({})", "Mounting type (attr): unchanged ({})", "Montageart (attr): unverändert ({})"),
("Courtyard denetlenemedi: {}", "Courtyard could not be checked: {}", "Courtyard konnte nicht geprüft werden: {}"),
# --- V7.8: kart yoğunluğu önerileri
("Gelen courtyard kapalı bir şekil değil (çizgi uçları birleşmiyor).", "The incoming courtyard is not a closed shape (line ends do not meet).", "Der gelieferte Courtyard ist nicht geschlossen (Linienenden treffen sich nicht)."),
("Gelen courtyard pad'leri / gövdeyi en sıkı yoğunluğun payıyla bile içine almıyor.", "The incoming courtyard does not enclose pads / body even with the tightest density clearance.", "Der gelieferte Courtyard umschließt Pads / Gehäuse nicht einmal mit dem Abstand der dichtesten Stufe."),
("Gelen courtyard seyrek (el dizgisi) önerisinden de büyük.", "The incoming courtyard is larger than even the low-density (hand assembly) proposal.", "Der gelieferte Courtyard ist größer als selbst der Vorschlag für geringe Dichte (Handbestückung)."),
("Kart yoğunluğu", "Board density", "Leiterplattendichte"),
("Mevcut courtyard'ı koru", "Keep the existing courtyard", "Vorhandenen Courtyard behalten"),
("en dar pay {} mm", "narrowest clearance {} mm", "engster Abstand {} mm"),
("dikdörtgen", "rectangle", "Rechteck"),
("kontur", "contour", "Kontur"),
("pay {} mm", "clearance {} mm", "Abstand {} mm"),
("Seyrek – el dizgisi", "Low density – hand assembly", "Gering – Handbestückung"),
("Orta", "Medium", "Mittel"),
("Sıkı – makine dizgisi", "High density – machine assembly", "Hoch – Maschinenbestückung"),
("Kontur için shapely paketi gerekli; öneriler dikdörtgen.", "Contours need the shapely package; proposals are rectangles.", "Für Konturen wird das Paket shapely benötigt; Vorschläge sind Rechtecke."),
("3D model (turuncu kesik): hizalı", "3D model (orange dashed): aligned", "3D-Modell (orange gestrichelt): ausgerichtet"),
("3D model (gri kesik): kullanılmadı – {}", "3D model (grey dashed): not used – {}", "3D-Modell (grau gestrichelt): nicht verwendet – {}"),
("Gelen courtyard çizgilerinde {} mm uç boşluğu var; KiCad DRC 'malformed courtyard' verebilir.", "The incoming courtyard lines have a {} mm gap at their ends; KiCad DRC may report 'malformed courtyard'.", "Die Courtyard-Linien haben {} mm Lücke an den Enden; KiCad-DRC kann 'malformed courtyard' melden."),
("Gri: pad, mavi: gövde (F.Fab / Cmts.User), sarı: silkscreen, kırmızı: gelen courtyard, yeşil: seçilen öneri. Öneri yüzeye değen yapıdan (pad + gövde tabanı ve bacaklar) hesaplanır; silkscreen hesaba girmez. Seyrek ≈ IPC-7351 A, orta ≈ B, sıkı ≈ C seviyesi.",
 "Grey: pad, blue: body (F.Fab / Cmts.User), yellow: silkscreen, red: incoming courtyard, green: selected proposal. The proposal is computed from what touches the board (pads + body base and leads); silkscreen is ignored. Low ≈ IPC-7351 level A, medium ≈ B, high ≈ C.",
 "Grau: Pad, blau: Gehäuse (F.Fab / Cmts.User), gelb: Bestückungsdruck, rot: gelieferter Courtyard, grün: gewählter Vorschlag. Der Vorschlag ergibt sich aus dem, was die Platine berührt (Pads + Gehäuseboden und Anschlüsse); Bestückungsdruck zählt nicht. Gering ≈ IPC-7351 Stufe A, mittel ≈ B, hoch ≈ C."),
("Hiçbir şeyi değiştirme", "Change nothing", "Nichts ändern"),
("Toplu uygulamada kart yoğunluğu: {} (son seçimin; tek tek gösterimde her biri için seçilir).", "Board density for batch apply: {} (your last choice; chosen per footprint when shown one by one).", "Dichte bei Sammelanwendung: {} (letzte Wahl; bei Einzelanzeige je Footprint wählbar)."),
("Mevcut courtyard, pad + gövdeyi en sıkı yoğunluğun payıyla içine alıyorsa (konturlu olsa da) dokunulmaz.", "An existing courtyard that encloses pads + body with the tightest density clearance (even if contoured) is left untouched.", "Ein vorhandener Courtyard, der Pads + Gehäuse mit dem Abstand der dichtesten Stufe umschließt (auch konturiert), bleibt unverändert."),
("Courtyard kapalı değil (çizgi uçları birleşmiyor)", "Courtyard not closed (line ends do not meet)", "Courtyard nicht geschlossen (Linienenden treffen sich nicht)"),
("Courtyard yetersiz (pad / gövde en sıkı payla bile içinde değil)", "Courtyard insufficient (pads / body not inside even with the tightest clearance)", "Courtyard unzureichend (Pads / Gehäuse selbst mit engstem Abstand nicht innen)"),
("Courtyard gereğinden büyük (seyrek öneriden de büyük)", "Courtyard larger than needed (larger than the low-density proposal)", "Courtyard größer als nötig (größer als der Vorschlag für geringe Dichte)"),
("Bilgi (değiştirilmez)", "Info (not changed)", "Info (wird nicht geändert)"),
("Footprint kütüphanesindeki eksik, açık ya da yetersiz courtyard'lar için kart yoğunluğuna göre (seyrek / orta / sıkı) öneri getirir; eksik/yanlış montaj türünü (attr smd / through_hole) düzeltir.",
 "Proposes courtyards by board density (low / medium / high) for missing, open or insufficient courtyards in the footprint library; fixes missing/wrong mounting type (attr smd / through_hole).",
 "Schlägt für fehlende, offene oder unzureichende Courtyards der Footprint-Bibliothek Courtyards nach Leiterplattendichte vor (gering / mittel / hoch); korrigiert fehlende/falsche Montageart (attr smd / through_hole)."),
("Courtyard: {} önerisi yazıldı ({} → {})", "Courtyard: {} proposal written ({} → {})", "Courtyard: Vorschlag {} geschrieben ({} → {})"),
# --- V7.9: 3D model yerleşimi ve footprint karşılaştırması
("3D model yerleşimi", "3D model placement", "3D-Modell-Platzierung"),
("Delikli (THT): bacaklar pad deliklerine, gövde tabanı karta (z = 0) oturtulur; parça dik kabul edilir.", "Through-hole (THT): leads are fitted into the pad holes, body base onto the board (z = 0); the part is assumed upright.", "Durchsteck (THT): Anschlüsse in die Pad-Bohrungen, Gehäuseboden auf die Platine (z = 0); Bauteil gilt als stehend."),
("SMD: modelin alt noktası karta (z = 0) oturtulur; X/Y yalnız belirgin kaymada düzeltilir.", "SMD: the lowest point of the model is placed on the board (z = 0); X/Y is corrected only for a clear offset.", "SMD: der tiefste Punkt des Modells liegt auf der Platine (z = 0); X/Y wird nur bei deutlichem Versatz korrigiert."),
("Üstten (X–Y)", "Top (X–Y)", "Oben (X–Y)"),
("Önden (X–Z)", "Front (X–Z)", "Vorne (X–Z)"),
("Yandan (Y–Z)", "Side (Y–Z)", "Seite (Y–Z)"),
("Kaydırma (mm)", "Offset (mm)", "Versatz (mm)"),
("Adım", "Step", "Schritt"),
("Döndürme (°)", "Rotation (°)", "Drehung (°)"),
("Gelen konumu da göster (gri)", "Also show the incoming position (grey)", "Gelieferte Lage auch zeigen (grau)"),
("Turuncu: model (öneri / senin ayarın), gri: gelen konum, yeşil şerit: kart (1,6 mm), gri dolgu: pad. Değerler KiCad'in Footprint Özellikleri → 3D Modeller penceresindekiyle aynıdır.",
 "Orange: model (proposal / your setting), grey: incoming position, green band: board (1.6 mm), grey fill: pad. The values are the same as in KiCad's Footprint Properties → 3D Models.",
 "Orange: Modell (Vorschlag / deine Einstellung), grau: gelieferte Lage, grünes Band: Platine (1,6 mm), graue Füllung: Pad. Die Werte entsprechen KiCads Footprint-Eigenschaften → 3D-Modelle."),
("Bacak–pad: {}/{} bacak deliğe oturuyor, en büyük sapma {} mm", "Lead–pad: {}/{} leads sit in the holes, largest deviation {} mm", "Anschluss–Pad: {}/{} Anschlüsse in den Bohrungen, größte Abweichung {} mm"),
("Gövde tabanı z = {} mm, bacak ucu z = {} mm (kart alt yüzü −{} mm)", "Body base z = {} mm, lead tip z = {} mm (board bottom −{} mm)", "Gehäuseboden z = {} mm, Anschlussende z = {} mm (Platinenunterseite −{} mm)"),
("Modelin alt noktası z = {} mm", "Lowest point of the model z = {} mm", "Tiefster Modellpunkt z = {} mm"),
("Öneriye dön", "Back to proposal", "Zurück zum Vorschlag"),
("Gelen değerlere dön", "Back to incoming values", "Zurück zu den gelieferten Werten"),
("Kaydırma / döndürme değerleri sayı olmalı.", "Offset / rotation values must be numbers.", "Versatz- / Drehwerte müssen Zahlen sein."),
("3D model X/Y'de pad ve gövdeden kaymıştı; ortalandı.", "The 3D model was shifted in X/Y from pads and body; it was centred.", "Das 3D-Modell war in X/Y gegenüber Pads und Gehäuse verschoben; es wurde zentriert."),
("Bacaklar kartın altına 1 mm'den az iniyor; model bacakları kısa olabilir.", "The leads go less than 1 mm below the board; the model leads may be short.", "Die Anschlüsse ragen weniger als 1 mm unter die Platine; die Modellanschlüsse sind evtl. kurz."),
("Bacaklar delikli pad'lere tam oturtulamadı ({}/{}); duruş ve X/Y gelen hâliyle bırakıldı.", "The leads could not all be fitted into the plated pads ({}/{}); orientation and X/Y were left as delivered.", "Die Anschlüsse passten nicht alle in die Bohrungen ({}/{}); Lage und X/Y bleiben wie geliefert."),
("Kütüphanede aynı pad düzeninde footprint var", "The library has a footprint with the same pad layout", "Die Bibliothek enthält einen Footprint mit gleichem Pad-Layout"),
("İndirilen footprint'in pad düzeni kütüphanendeki footprint'lerle karşılaştırıldı. Hangisini kullanmak istediğini seç.", "The pad layout of the downloaded footprint was compared with your library footprints. Choose which one to use.", "Das Pad-Layout des geladenen Footprints wurde mit deinen Bibliotheks-Footprints verglichen. Wähle, welcher verwendet wird."),
("İndirilen (EasyEDA)", "Downloaded (EasyEDA)", "Geladen (EasyEDA)"),
("Kütüphanende", "In your library", "In deiner Bibliothek"),
("Kütüphanede eşleşenler", "Matches in the library", "Treffer in der Bibliothek"),
("aynı", "same", "gleich"),
("benzer (pad ölçüsü/yeri farklı)", "similar (pad size/position differs)", "ähnlich (Pad-Größe/-Lage weicht ab)"),
("konum aynı, PAD NUMARALARI FARKLI", "same positions, PAD NUMBERS DIFFER", "gleiche Lage, PAD-NUMMERN VERSCHIEDEN"),
("Pad: {}", "Pads: {}", "Pads: {}"),
("Montaj türü (attr): {}", "Mounting type (attr): {}", "Montageart (attr): {}"),
("Courtyard: {}", "Courtyard: {}", "Courtyard: {}"),
("3D model: {}", "3D model: {}", "3D-Modell: {}"),
("var", "yes", "ja"),
("Pad'ler aynı yerde ama numaraları farklı: bu footprint sembol pinleriyle yanlış bağlanır. Önerilmez.", "Pads are in the same places but numbered differently: this footprint would connect wrongly to the symbol pins. Not recommended.", "Pads liegen gleich, sind aber anders nummeriert: dieser Footprint würde falsch mit den Symbolpins verbunden. Nicht empfohlen."),
("Pad yerleri en çok {} mm, ölçüleri %{} farklı (farklı yoğunluk seviyesi olabilir).", "Pad positions differ by up to {} mm, sizes by {}% (may be a different density level).", "Pad-Lagen weichen bis {} mm, Größen um {} % ab (evtl. andere Dichtestufe)."),
("Kütüphanedeki footprint {}° döndürülmüş: dizgi (pick-and-place) dosyasında açı farkı çıkar.", "The library footprint is rotated by {}°: the pick-and-place file will show an angle difference.", "Der Bibliotheks-Footprint ist um {}° gedreht: in der Bestückungsdatei entsteht ein Winkelversatz."),
("Delik çapı farkı: {} mm.", "Drill diameter difference: {} mm.", "Bohrdurchmesser-Differenz: {} mm."),
("Kütüphanedekini seçersen indirilen footprint ve 3D model yazılmaz; sembol onu kullanır.", "If you choose the library one, the downloaded footprint and 3D model are not written; the symbol uses it.", "Wählst du den aus der Bibliothek, werden geladener Footprint und 3D-Modell nicht geschrieben; das Symbol nutzt ihn."),
("İndirileni kullan", "Use the downloaded one", "Geladenen verwenden"),
("Kütüphanedekini kullan", "Use the library one", "Bibliotheks-Footprint verwenden"),
("3D model yerleşimi: kaydırma {} mm, döndürme {}°", "3D model placement: offset {} mm, rotation {}°", "3D-Modell-Platzierung: Versatz {} mm, Drehung {}°"),
("3D model yerleşimi: gelen hâliyle bırakıldı", "3D model placement: kept as delivered", "3D-Modell-Platzierung: unverändert"),
("3D model yerleşimi: uygun", "3D model placement: OK", "3D-Modell-Platzierung: in Ordnung"),
("3D model yerleşimi denetlenemedi: {}", "3D model placement could not be checked: {}", "3D-Modell-Platzierung nicht prüfbar: {}"),
("Footprint: kütüphanedeki kullanıldı ({}); indirilen footprint ve 3D model yazılmadı", "Footprint: library one used ({}); downloaded footprint and 3D model not written", "Footprint: Bibliotheks-Footprint verwendet ({}); geladener Footprint und 3D-Modell nicht geschrieben"),
# --- V7.10: gövde (3D) karşılaştırması
("gövde aynı", "body same", "Gehäuse gleich"),
("GÖVDE FARKLI", "BODY DIFFERS", "GEHÄUSE VERSCHIEDEN"),
("gövde ?", "body ?", "Gehäuse ?"),
("Gövde (3D): {}", "Body (3D): {}", "Gehäuse (3D): {}"),
("Gövde ölçüsü farklı: kütüphanedekini kullanırsan 3D model (ve STEP dışa aktarımı, sığma kontrolü) yanlış ölçüyü gösterir. Önerilen: kopya + bu parçanın modeli.",
 "Body size differs: using the library one makes the 3D model (and STEP export, fit check) show the wrong size. Recommended: copy + this part's model.",
 "Gehäusegröße weicht ab: mit dem Bibliotheks-Footprint zeigt das 3D-Modell (und STEP-Export, Passprüfung) die falsche Größe. Empfohlen: Kopie + Modell dieses Teils."),
("Gövde ölçüsü karşılaştırılamadı (3D model yok ya da okunamadı).", "Body size could not be compared (no or unreadable 3D model).", "Gehäusegröße nicht vergleichbar (kein oder unlesbares 3D-Modell)."),
("Kütüphanedeki: pad düzeni ve 3D modeli onunki. Kopya + bu modelle: pad düzeni kütüphanedekinin, 3D model bu parçanın (yeni footprint, adına yükseklik eklenir).",
 "Library one: its pad layout and 3D model. Copy + this model: library pad layout, this part's 3D model (new footprint, height added to the name).",
 "Bibliothek: dessen Pad-Layout und 3D-Modell. Kopie + dieses Modell: Pad-Layout der Bibliothek, 3D-Modell dieses Teils (neuer Footprint, Höhe im Namen)."),
("Kopya + bu parçanın modeli", "Copy + this part's model", "Kopie + Modell dieses Teils"),
("Footprint: {} kopyalandı ({}), bu parçanın 3D modeli bağlandı", "Footprint: {} copied ({}), this part's 3D model attached", "Footprint: {} kopiert ({}), 3D-Modell dieses Teils verknüpft"),
("Footprint kopyası oluşturulamadı ({}); indirilen kullanıldı", "Footprint copy could not be created ({}); the downloaded one was used", "Footprint-Kopie nicht erstellt ({}); der geladene wurde verwendet"),
# --- V7.11: sadeleştirme
("Kütüphanede uygun footprint var", "A suitable footprint exists in the library", "Passender Footprint in der Bibliothek"),
("İndirilen", "Downloaded", "Geladen"),
("Digi-Key: {}, en çok {} mm", "Digi-Key: {}, max {} mm", "Digi-Key: {}, max. {} mm"),
("Pad ölçüsü %{} farklı.", "Pad size differs by {}%.", "Pad-Größe weicht um {} % ab."),
("{}° dönük (dizgi açısı farkı).", "Rotated {}° (pick-and-place angle differs).", "Um {}° gedreht (Bestückwinkel weicht ab)."),
("Delik çapı {} mm farklı.", "Drill differs by {} mm.", "Bohrung weicht um {} mm ab."),
("3D ölçüsü karşılaştırılamadı.", "3D size could not be compared.", "3D-Größe nicht vergleichbar."),
("Kopyala, bu parçanın 3D'siyle", "Copy with this part's 3D", "Kopieren mit 3D dieses Teils"),
("Bunu kullan", "Use this", "Diesen verwenden"),
("3D model yerleşimi düzeltildi: kaydırma {} mm, döndürme {}°", "3D model placement corrected: offset {} mm, rotation {}°", "3D-Modell-Platzierung korrigiert: Versatz {} mm, Drehung {}°"),
("Uyarı: EasyEDA 3D modeli {} mm, Digi-Key en çok {} mm", "Warning: EasyEDA 3D model {} mm, Digi-Key max {} mm", "Warnung: EasyEDA-3D-Modell {} mm, Digi-Key max. {} mm"),
]


def _build_i18n():
    exact, pats = {"en": {}, "de": {}}, {"en": [], "de": []}
    for row in I18N_ROWS:
        src = row[0]
        for li, lang in ((1, "en"), (2, "de")):
            tgt = row[li]
            if "{}" in src:
                rx = re.compile("^" + "(.*?)".join(re.escape(x) for x in src.split("{}")) + "$", re.S)
                if "{}" in tgt:
                    n = iter(range(99))
                    tgt = re.sub(r"\{\}", lambda _m: "{%d}" % next(n), tgt)
                pats[lang].append((rx, tgt))
            else:
                exact[lang][src] = tgt
    for lang in pats:           # daha uzun (daha özel) kalıplar önce
        pats[lang].sort(key=lambda x: -len(x[0].pattern))
    return exact, pats


_I18N = _build_i18n()


def tr_to(text, lang):
    """Türkçe metni (çok satırlı olabilir) seçili dile çevirir; bilinmeyen satırlar aynen kalır."""
    if lang == "tr" or not isinstance(text, str) or not text:
        return text
    exact, pats = _I18N[0][lang], _I18N[1][lang]

    def line(s, depth=0):
        core = s.strip()
        if not core or depth > 2:
            return s
        lead = s[:len(s) - len(s.lstrip())]
        if core in exact:
            return lead + exact[core]
        if core.endswith(".") and core[:-1] in exact:
            return lead + exact[core[:-1]] + "."
        for rx, tgt in pats:
            m = rx.match(core) or rx.match(core + " ")     # "Sayfa          : " (boş değer)
            if m:
                groups = [line(g, depth + 1) for g in m.groups()]
                try:
                    return lead + tgt.format(*groups)
                except (IndexError, KeyError, ValueError):
                    return s
        return s
    return "\n".join(line(x) for x in text.split("\n"))


def tr(text):
    return tr_to(text, LANG)


class _TrProxy:
    """messagebox / filedialog çağrılarındaki başlık ve metinleri çevirir."""
    def __init__(self, mod):
        self._mod = mod

    def __getattr__(self, name):
        f = getattr(self._mod, name)
        if not callable(f):
            return f

        def wrapped(*a, **k):
            a = [tr(x) if isinstance(x, str) else x for x in a]
            for key in ("title", "message", "detail"):
                if isinstance(k.get(key), str):
                    k[key] = tr(k[key])
            if k.get("filetypes"):
                k["filetypes"] = [(tr(d), pat) for d, pat in k["filetypes"]]
            return f(*a, **k)
        return wrapped


messagebox = _TrProxy(_tk_messagebox)
filedialog = _TrProxy(_tk_filedialog)


def tr_widgets(w):
    """Bir pencere ve alt bileşenlerinin yazılarını (text) ve başlığını çevirir."""
    if LANG == "tr":
        return
    try:
        if isinstance(w, (tk.Tk, tk.Toplevel)):
            w.title(tr(w.title()))
    except tk.TclError:
        pass
    try:
        t = w.cget("text")
        if isinstance(t, str) and t:
            w.configure(text=tr(t))
    except (tk.TclError, AttributeError):
        pass
    for c in w.winfo_children():
        tr_widgets(c)


def center_on(win, parent):
    """Pencereyi ana pencerenin ortasına (biraz yukarı) yerleştirir."""
    try:
        win.update_idletasks()
        pw, ph = parent.winfo_width(), parent.winfo_height()
        ww, wh = win.winfo_reqwidth(), win.winfo_reqheight()
        x = parent.winfo_rootx() + max(0, (pw - ww) // 2)
        y = parent.winfo_rooty() + max(0, (ph - wh) // 3)
        win.geometry(f"+{max(0, x)}+{max(0, y)}")
    except tk.TclError:
        pass



APP_DIR = os.path.dirname(os.path.abspath(__file__))
CONFIG_PATH = os.path.join(APP_DIR, "kicad_parca_ekleyici_ayar.json")
# Ek Python paketleri program klasörüne kurulur (kullanıcı nereye kurulduğunu görür)
PKG_DIR = os.path.join(APP_DIR, "python_paketleri")
if os.path.isdir(PKG_DIR) and PKG_DIR not in sys.path:
    sys.path.append(PKG_DIR)
LOG_PATH = os.path.join(APP_DIR, "kicad_parca_ekleyici_hata.log")

requests = None  # main() içinde yüklenir


# ---------------------------------------------------------------------------
# Şablon: senin kütüphanendeki örnek parça. Alan adları, sırası, konumları
# ve görünürlükleri buradan okunur. Çizim kaynağı seçilmezse çizim de buradan.
# ---------------------------------------------------------------------------
TEMPLATE_LIB = r'''
(kicad_symbol_lib
    (version 20251024)
    (generator "kicad_symbol_editor")
    (generator_version "10.0")
    (symbol "RES THICK  0 OHM JUMPER 1/8W 0805"
        (pin_numbers (hide yes))
        (pin_names (offset 0))
        (exclude_from_sim no)
        (in_bom yes)
        (on_board yes)
        (in_pos_files yes)
        (duplicate_pin_numbers_are_jumpers no)
        (property "Reference" "R" (at -12.954 -7.874 0) (show_name no) (do_not_autoplace no)
            (effects (font (size 1.27 1.27))))
        (property "Value" "0 OHM Jumper" (at 1.27 -10.414 0) (show_name no) (do_not_autoplace no)
            (effects (font (size 1.27 1.27))))
        (property "Footprint" "udmu:R_0805_2012Metric" (at 3.81 -7.62 0) (show_name no) (do_not_autoplace no) (hide yes)
            (effects (font (size 1.27 1.27))))
        (property "Datasheet" "https://www.vishay.com/doc?20037" (at 3.048 -14.986 0) (show_name no) (do_not_autoplace no) (hide yes)
            (effects (font (size 1.27 1.27))))
        (property "Description" "Resistor" (at 0 0 0) (show_name no) (do_not_autoplace no) (hide yes)
            (effects (font (size 1.27 1.27))))
        (property "Distributor" "Mouser" (at 0.508 -19.558 0) (show_name no) (do_not_autoplace no) (hide yes)
            (effects (font (size 1.27 1.27))))
        (property "Distributor Number" "71-RCA08050000ZSEA" (at 1.778 -17.526 0) (show_name no) (do_not_autoplace no) (hide yes)
            (effects (font (size 1.27 1.27))))
        (property "Manufacturer Product Number" "RCA08050000ZSEA" (at 1.778 -12.954 0) (show_name no) (do_not_autoplace no) (hide yes)
            (effects (font (size 1.27 1.27))))
        (property "Sim.Device" "R" (at 0 0 0) (show_name no) (do_not_autoplace no) (hide yes)
            (effects (font (size 1.27 1.27))))
        (property "Sim.Params" "r=0" (at 0 0 0) (show_name no) (do_not_autoplace no) (hide yes)
            (effects (font (size 1.27 1.27))))
        (property "Sim.Pins" "1=+ 2=-" (at 0 0 0) (show_name no) (do_not_autoplace no) (hide yes)
            (effects (font (size 1.27 1.27))))
        (property "Distributor 2" "Digikey" (at 0 0 0) (show_name no) (do_not_autoplace no) (hide yes)
            (effects (font (size 1.27 1.27))))
        (property "Distributor Number 2" "" (at 0 0 0) (show_name no) (do_not_autoplace no) (hide yes)
            (effects (font (size 1.27 1.27))))
        (property "Manufacturer Product Number 2" "" (at 0 0 0) (show_name no) (do_not_autoplace no) (hide yes)
            (effects (font (size 1.27 1.27))))
        (property "Distributor 3" "LCSC" (at 0 0 0) (show_name no) (do_not_autoplace no) (hide yes)
            (effects (font (size 1.27 1.27))))
        (property "Distributor Number 3" "" (at 0 0 0) (show_name no) (do_not_autoplace no) (hide yes)
            (effects (font (size 1.27 1.27))))
        (property "Manufacturer Product Number 3" "" (at 0 0 0) (show_name no) (do_not_autoplace no) (hide yes)
            (effects (font (size 1.27 1.27))))
        (property "Distributor 4" "Farnell" (at 0 0 0) (show_name no) (do_not_autoplace no) (hide yes)
            (effects (font (size 1.27 1.27))))
        (property "Distributor Number 4" "" (at 0 0 0) (show_name no) (do_not_autoplace no) (hide yes)
            (effects (font (size 1.27 1.27))))
        (property "Manufacturer Product Number 4" "" (at 0 0 0) (show_name no) (do_not_autoplace no) (hide yes)
            (effects (font (size 1.27 1.27))))
        (property "ki_keywords" "R res resistor" (at 0 0 0) (show_name no) (do_not_autoplace no) (hide yes)
            (effects (font (size 1.27 1.27))))
        (property "ki_fp_filters" "R_*" (at 0 0 0) (show_name no) (do_not_autoplace no) (hide yes)
            (effects (font (size 1.27 1.27))))
        (symbol "RES THICK  0 OHM JUMPER 1/8W 0805_0_1"
            (rectangle (start -1.016 -2.54) (end 1.016 2.54)
                (stroke (width 0.254) (type default))
                (fill (type none))))
        (symbol "RES THICK  0 OHM JUMPER 1/8W 0805_1_1"
            (pin passive line (at 0 3.81 270) (length 1.27)
                (name "" (effects (font (size 1.27 1.27))))
                (number "1" (effects (font (size 1.27 1.27)))))
            (pin passive line (at 0 -3.81 90) (length 1.27)
                (name "" (effects (font (size 1.27 1.27))))
                (number "2" (effects (font (size 1.27 1.27))))))
        (embedded_fonts no)
    )
)
'''

# Her yeni parçada değeri korunan alanlar (distribütör adları)
KEEP_TEMPLATE_VALUE = ("Distributor", "Distributor 2", "Distributor 3", "Distributor 4")

REF_KEYWORDS = {
    "R": "R res resistor", "C": "C cap capacitor", "L": "L inductor",
    "D": "D diode", "Q": "Q transistor", "U": "U ic", "J": "J connector",
    "Y": "Y crystal oscillator", "F": "F fuse", "FB": "FB ferrite bead", "SW": "SW switch", "K": "K relay",
}
REF_FP_FILTERS = {"R": "R_*", "C": "C_*", "L": "L_*", "D": "D_*"}


# ---------------------------------------------------------------------------
# S-ifadesi (KiCad dosya biçimi) okuma / yazma
# ---------------------------------------------------------------------------
class QStr(str):
    """Tırnaklı metin."""


class SList(list):
    """Liste düğümü; dosyadaki başlangıç/bitiş karakter konumlarını tutar."""
    start = 0
    end = 0


def parse_sexpr(text):
    stack, root, i, n = [], None, 0, len(text)
    while i < n:
        c = text[i]
        if c == "(":
            node = SList()
            node.start = i
            if stack:
                stack[-1].append(node)
            stack.append(node)
            i += 1
        elif c == ")":
            if not stack:
                raise ValueError("Dosya yapısı bozuk: fazladan ')'.")
            node = stack.pop()
            node.end = i
            if not stack and root is None:
                root = node
            i += 1
        elif c == '"':
            j, buf = i + 1, []
            while j < n:
                ch = text[j]
                if ch == "\\" and j + 1 < n:
                    nx = text[j + 1]
                    buf.append({"n": "\n", "t": "\t"}.get(nx, nx))
                    j += 2
                    continue
                if ch == '"':
                    break
                buf.append(ch)
                j += 1
            if stack:
                stack[-1].append(QStr("".join(buf)))
            i = j + 1
        elif c.isspace():
            i += 1
        else:
            j = i
            while j < n and not text[j].isspace() and text[j] not in '()"':
                j += 1
            if stack:
                stack[-1].append(text[i:j])
            i = j
    if stack or root is None:
        raise ValueError("Dosya yapısı bozuk: parantezler dengesiz.")
    return root


def q(s):
    s = str(s).replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n")
    return '"' + s + '"'


def atom_str(a):
    return q(a) if isinstance(a, QStr) else str(a)


def fmt(node, ind=0):
    """KiCad 10 düzeninde yazar: atomlar aynı satırda, alt listeler alt satırda."""
    if not isinstance(node, list):
        return atom_str(node)
    head, i = [], 0
    while i < len(node) and not isinstance(node[i], list):
        head.append(atom_str(node[i]))
        i += 1
    rest = node[i:]
    if not rest:
        return "(" + " ".join(head) + ")"
    out = "(" + " ".join(head)
    for child in rest:
        out += "\n" + "\t" * (ind + 1) + fmt(child, ind + 1)
    out += "\n" + "\t" * ind + ")"
    return out


def is_node(x, name):
    return isinstance(x, list) and len(x) > 0 and x[0] == name


def top_symbols(root):
    return [c for c in root if is_node(c, "symbol") and len(c) > 1]


# ---------------------------------------------------------------------------
# Şablon ve çizim
# ---------------------------------------------------------------------------
TEMPLATE_ROOT = parse_sexpr(TEMPLATE_LIB)
TEMPLATE_SYM = top_symbols(TEMPLATE_ROOT)[0]
FIELD_NAMES = [str(c[1]) for c in TEMPLATE_SYM if is_node(c, "property")]
TEMPLATE_VALUES = {str(c[1]): str(c[2]) for c in TEMPLATE_SYM if is_node(c, "property")}


def gfx_from_symbol(sym, label):
    if any(is_node(c, "extends") for c in sym):
        raise ValueError("Bu sembol başka bir sembolden türetilmiş (extends); "
                         "kendi çizimi yok. Ana sembolü seç.")
    subs = [c for c in sym if is_node(c, "symbol")]
    if not subs:
        raise ValueError("Seçilen sembolde çizim bulunamadı.")
    return {
        "pin_numbers": next((c for c in sym if is_node(c, "pin_numbers")), None),
        "pin_names": next((c for c in sym if is_node(c, "pin_names")), None),
        "subs": subs,
        "label": label,
    }


# ---------------------------------------------------------------------------
# Çizim şablonları (her parça türü için ayrı .kicad_sym dosyası)
# ---------------------------------------------------------------------------
TEMPLATE_DIR = os.path.join(APP_DIR, "sembol_sablonlari")


def _num(x):
    s = f"{round(x, 4):g}"
    return "0" if s == "-0" else s


def _n(*a):
    return SList(a)


def _font():
    return _n("effects", _n("font", _n("size", "1.27", "1.27")))


def _stroke(w):
    return _n("stroke", _n("width", _num(w)), _n("type", "default"))


def _fill(t):
    return _n("fill", _n("type", t))


def poly(pts, w=0.254, fill="none"):
    return _n("polyline", _n("pts", *[_n("xy", _num(x), _num(y)) for x, y in pts]),
              _stroke(w), _fill(fill))


def rect(x1, y1, x2, y2, w=0.254, fill="none"):
    return _n("rectangle", _n("start", _num(x1), _num(y1)), _n("end", _num(x2), _num(y2)),
              _stroke(w), _fill(fill))


def arc(s, m, e, w=0.254):
    return _n("arc", _n("start", _num(s[0]), _num(s[1])), _n("mid", _num(m[0]), _num(m[1])),
              _n("end", _num(e[0]), _num(e[1])), _stroke(w), _fill("none"))


def pin(number, name, x, y, ang, length=2.54, etype="passive", hide=False):
    items = ["pin", etype, "line", _n("at", _num(x), _num(y), str(ang)), _n("length", _num(length))]
    if hide:
        items.append(_n("hide", "yes"))
    items += [_n("name", QStr(name), _font()), _n("number", QStr(number), _font())]
    return SList(items)


def _vpins(length, n1="1", n2="2", name1="", name2=""):
    """Dikey iki pin: 1 üstte, 2 altta (pin uçları ±3.81)."""
    return [pin(n1, name1, 0, 3.81, 270, length), pin(n2, name2, 0, -3.81, 90, length)]


def _diode_pins():
    """KiCad kuralı: 1 = Katot (sağ), 2 = Anot (sol)."""
    return [pin("1", "K", 3.81, 0, 180), pin("2", "A", -3.81, 0, 0)]


_TRI = [(-1.27, 1.27), (-1.27, -1.27), (1.27, 0), (-1.27, 1.27)]


def _mos_body(p_channel):
    g = [poly([(-2.54, 0), (-1.778, 0)]), poly([(-1.778, 1.778), (-1.778, -1.778)])]
    for y1, y2 in ((1.905, 1.143), (0.381, -0.381), (-1.143, -1.905)):
        g.append(poly([(-1.27, y1), (-1.27, y2)]))
    g.append(poly([(-1.27, 1.524), (0, 1.524), (0, 2.54)]))
    g.append(poly([(-1.27, -1.524), (0, -1.524), (0, -2.54)]))
    if p_channel:   # kaynak üstte, ok dışarı
        g.append(poly([(-1.27, 0), (0, 0), (0, 1.524)]))
        g.append(poly([(-0.381, 0), (-1.016, 0.381), (-1.016, -0.381), (-0.381, 0)], fill="outline"))
    else:           # kaynak altta, ok içeri
        g.append(poly([(-1.27, 0), (0, 0), (0, -1.524)]))
        g.append(poly([(-1.27, 0), (-0.635, 0.381), (-0.635, -0.381), (-1.27, 0)], fill="outline"))
    return g


def _mos_pins(p_channel, g, s, d, d_extra=None):
    top, bot = (s, "S"), (d, "D")
    if not p_channel:
        top, bot = (d, "D"), (s, "S")
    pins = [pin(g, "G", -5.08, 0, 0), pin(top[0], top[1], 0, 5.08, 270), pin(bot[0], bot[1], 0, -5.08, 90)]
    if d_extra:   # aynı yere yığılmış ikinci dren pini (gizli)
        y, ang = (5.08, 270) if not p_channel else (-5.08, 90)
        pins.append(pin(d_extra, "D", 0, y, ang, hide=True))
    return pins


def _bjt(pnp):
    g = [poly([(-2.54, 0), (-1.27, 0)]), poly([(-1.27, 1.905), (-1.27, -1.905)], w=0.508)]
    if not pnp:     # NPN: kollektör üstte, emiter altta, ok dışarı
        g += [poly([(-1.27, 0.635), (0, 1.905), (0, 2.54)]),
              poly([(-1.27, -0.635), (0, -1.905), (0, -2.54)]),
              poly([(-0.127, -1.778), (-0.62, -0.747), (-1.158, -1.285), (-0.127, -1.778)], fill="outline")]
        pins = [pin("1", "B", -5.08, 0, 0), pin("3", "C", 0, 5.08, 270), pin("2", "E", 0, -5.08, 90)]
    else:           # PNP: emiter üstte, kollektör altta, ok içeri
        g += [poly([(-1.27, 0.635), (0, 1.905), (0, 2.54)]),
              poly([(-1.27, -0.635), (0, -1.905), (0, -2.54)]),
              poly([(-0.889, 1.016), (0.142, 1.509), (-0.396, 2.047), (-0.889, 1.016)], fill="outline")]
        pins = [pin("1", "B", -5.08, 0, 0), pin("2", "E", 0, 5.08, 270), pin("3", "C", 0, -5.08, 90)]
    return {0: g, 1: pins}


def _builtin_templates():
    """anahtar: (etiket, Reference, ki_fp_filters, açıklama, {birim: [çizim/pin]})"""
    t = {}
    t["direnc"] = ("Direnç", "R", "R_*", "Direnç. 1-2 dikey.",
                   {0: [rect(-1.016, -2.54, 1.016, 2.54)], 1: _vpins(1.27)})
    t["kondansator"] = ("Kondansatör", "C", "C_*", "Kutupsuz kondansatör. 1-2 dikey.",
                        {0: [poly([(-2.032, 0.762), (2.032, 0.762)], w=0.508),
                             poly([(-2.032, -0.762), (2.032, -0.762)], w=0.508)],
                         1: _vpins(3.048)})
    t["kondansator_kutuplu"] = ("Kondansatör (kutuplu)", "C", "CP_* C_*",
                                "Elektrolitik/polimer/tantal. 1 = +, 2 = -.",
                                {0: [rect(-2.286, 1.016, 2.286, 0.508),
                                     rect(-2.286, -0.508, 2.286, -1.016, fill="outline"),
                                     poly([(-1.778, 2.286), (-0.762, 2.286)]),
                                     poly([(-1.27, 2.794), (-1.27, 1.778)])],
                                 1: _vpins(2.794, name1="+", name2="-")})
    t["bobin"] = ("Bobin", "L", "L_*", "Bobin. 1-2 dikey.",
                  {0: [arc((0, 2.54 - 1.27 * i), (0.635, 1.905 - 1.27 * i), (0, 1.27 - 1.27 * i))
                       for i in range(4)],
                   1: _vpins(1.27)})
    t["ferrit"] = ("Ferrit boncuk", "FB", "L_* R_*", "Ferrit boncuk. 1-2 dikey.",
                   {0: [rect(-1.016, -2.54, 1.016, 2.54, fill="outline")], 1: _vpins(1.27)})
    t["sigorta"] = ("Sigorta", "F", "Fuse*", "Sigorta. 1-2 dikey.",
                    {0: [rect(-0.762, -2.54, 0.762, 2.54), poly([(0, 2.54), (0, -2.54)])],
                     1: _vpins(1.27)})
    t["diyot"] = ("Diyot", "D", "D_*", "Diyot. 1 = Katot, 2 = Anot.",
                  {0: [poly(_TRI), poly([(1.27, 1.27), (1.27, -1.27)])], 1: _diode_pins()})
    t["schottky"] = ("Schottky diyot", "D", "D_*", "Schottky. 1 = Katot, 2 = Anot.",
                     {0: [poly(_TRI), poly([(0.635, 0.762), (0.635, 1.27), (1.27, 1.27),
                                            (1.27, -1.27), (1.905, -1.27), (1.905, -0.762)])],
                      1: _diode_pins()})
    t["zener"] = ("Zener / tek yönlü TVS", "D", "D_*", "Zener veya tek yönlü TVS. 1 = Katot, 2 = Anot.",
                  {0: [poly(_TRI), poly([(0.762, 1.778), (1.27, 1.27), (1.27, -1.27), (1.778, -1.778)])],
                   1: _diode_pins()})
    t["tvs_cift_yonlu"] = ("TVS (çift yönlü)", "D", "D_*", "Çift yönlü TVS. Pinler 1-2 simetrik.",
                           {0: [poly([(-2.54, 1.27), (-2.54, -1.27), (0, 0), (-2.54, 1.27)]),
                                poly([(2.54, 1.27), (2.54, -1.27), (0, 0), (2.54, 1.27)]),
                                poly([(-0.508, 1.778), (0, 1.27), (0, -1.27), (0.508, -1.778)])],
                            1: [pin("1", "", -5.08, 0, 0), pin("2", "", 5.08, 0, 180)]})
    t["led"] = ("LED", "D", "LED_*", "LED. 1 = Katot, 2 = Anot.",
                {0: [poly(_TRI), poly([(1.27, 1.27), (1.27, -1.27)]),
                     poly([(-0.508, 1.778), (0.762, 3.048)]), poly([(0.254, 3.048), (0.762, 3.048), (0.762, 2.54)]),
                     poly([(0.508, 1.778), (1.778, 3.048)]), poly([(1.27, 3.048), (1.778, 3.048), (1.778, 2.54)])],
                 1: _diode_pins()})
    t["nmos"] = ("N-MOSFET", "Q", "SOT?23* TO?252* TO?220* SOT?223*",
                 "N-kanal MOSFET. SOT-23 düzeni: 1 = G, 2 = S, 3 = D. Kılıfa göre değişir!",
                 {0: _mos_body(False), 1: _mos_pins(False, "1", "2", "3")})
    t["pmos"] = ("P-MOSFET", "Q", "SOT?23* TO?252* TO?220* SOT?223*",
                 "P-kanal MOSFET. SOT-23 düzeni: 1 = G, 2 = S, 3 = D. Kılıfa göre değişir!",
                 {0: _mos_body(True), 1: _mos_pins(True, "1", "2", "3")})
    t["cift_nmos"] = ("Çift N-MOSFET", "Q", "SOIC*8* SO*8* TSSOP*8* DFN*",
                      "Çift N-kanal, 2 birim (A/B). SO-8 düzeni: 1 = S1, 2 = G1, 3 = S2, 4 = G2, "
                      "5,6 = D2, 7,8 = D1. Kılıfa göre değişir!",
                      {0: _mos_body(False), 1: _mos_pins(False, "2", "1", "8", "7"),
                       2: _mos_pins(False, "4", "3", "5", "6")})
    t["cift_pmos"] = ("Çift P-MOSFET", "Q", "SOIC*8* SO*8* TSSOP*8* DFN*",
                      "Çift P-kanal, 2 birim (A/B). SO-8 düzeni: 1 = S1, 2 = G1, 3 = S2, 4 = G2, "
                      "5,6 = D2, 7,8 = D1. Kılıfa göre değişir!",
                      {0: _mos_body(True), 1: _mos_pins(True, "2", "1", "8", "7"),
                       2: _mos_pins(True, "4", "3", "5", "6")})
    t["npn"] = ("NPN transistör", "Q", "SOT?23* TO?92* SOT?223*",
                "NPN. SOT-23 düzeni: 1 = B, 2 = E, 3 = C. Kılıfa göre değişir!", _bjt(False))
    t["pnp"] = ("PNP transistör", "Q", "SOT?23* TO?92* SOT?223*",
                "PNP. SOT-23 düzeni: 1 = B, 2 = E, 3 = C. Kılıfa göre değişir!", _bjt(True))
    t["kristal"] = ("Kristal (2 pin)", "Y", "Crystal*", "2 pinli kristal. 1-2 yatay.",
                    {0: [rect(-0.635, 1.778, 0.635, -1.778),
                         poly([(-1.27, 1.27), (-1.27, -1.27)], w=0.508),
                         poly([(1.27, 1.27), (1.27, -1.27)], w=0.508)],
                     1: [pin("1", "1", -3.81, 0, 0), pin("2", "2", 3.81, 0, 180)]})
    t["genel"] = ("Genel (pinsiz kutu)", "U", "",
                  "Pinsiz kutu. Entegreler için 'Seç...' ile kendi çizimini kullan veya pin ekle.",
                  {0: [rect(-5.08, 5.08, 5.08, -5.08, fill="background")]})
    return t


BUILTIN_TEMPLATES = _builtin_templates()


def template_root(key, spec):
    label, ref, _fp, desc, units = spec
    sym = SList(["symbol", QStr(key)])
    sym.append(_n("pin_numbers", _n("hide", "yes")))
    sym.append(_n("pin_names", _n("offset", "0"), _n("hide", "yes")))
    sym += [_n("exclude_from_sim", "no"), _n("in_bom", "yes"), _n("on_board", "yes")]
    for name, val, hide in (("Reference", ref, False), ("Value", label, False),
                            ("Footprint", "", True), ("Datasheet", "", True),
                            ("Description", desc, True)):
        p = _n("property", QStr(name), QStr(val), _n("at", "0", "0", "0"))
        if hide:
            p.append(_n("hide", "yes"))
        p.append(_font())
        sym.append(p)
    for unit in sorted(units):
        sym.append(SList(["symbol", QStr(f"{key}_{unit}_1")] + units[unit]))
    sym.append(_n("embedded_fonts", "no"))
    return SList([c for c in TEMPLATE_ROOT if not is_node(c, "symbol")] + [sym])


README_TEXT = """KiCad Parça Ekleyici - çizim şablonları
=======================================
Her .kicad_sym dosyası bir parça türünün çizimidir. Program kayıt sırasında
çizimi (gövde + pinler) buradan okur; alanlar (Reference, Value, ...) her zaman
ana şablondaki 19 alan yapısıyla yazılır.

- Bir dosyayı KiCad Sembol Düzenleyici'de açıp değiştirebilirsin.
- Kendi çiziminle değiştirmek için aynı dosya adıyla üzerine kaydet.
  Dosyada birden fazla sembol varsa ilki kullanılır.
- Yeni bir .kicad_sym eklersen listede dosya adıyla görünür.
- Bir dosyayı silersen program bir sonraki açılışta varsayılanını yeniden yazar.

DİKKAT: Pin numaraları footprint ile eşleşmelidir. Transistör ve MOSFET
şablonları SOT-23 (çiftler SO-8) düzenine göredir; kılıf farklıysa
(ör. TO-252'de 1 = G, 2 = D, 3 = S) şablonu düzelt veya kendi çizimini seç.
"""


def ensure_templates():
    os.makedirs(TEMPLATE_DIR, exist_ok=True)
    for key, spec in BUILTIN_TEMPLATES.items():
        path = os.path.join(TEMPLATE_DIR, key + ".kicad_sym")
        if not os.path.exists(path):
            with open(path, "w", encoding="utf-8", newline="\n") as f:
                f.write(fmt(template_root(key, spec), 0) + "\n")
    readme = os.path.join(TEMPLATE_DIR, "BENIOKU.txt")
    if not os.path.exists(readme):
        with open(readme, "w", encoding="utf-8") as f:
            f.write(README_TEXT)


def list_templates():
    """[(anahtar, etiket)] — önce yerleşikler, sonra klasöre eklenen diğer dosyalar."""
    files = []
    if os.path.isdir(TEMPLATE_DIR):
        files = sorted(f[:-len(".kicad_sym")] for f in os.listdir(TEMPLATE_DIR)
                       if f.lower().endswith(".kicad_sym"))
    out = [(k, BUILTIN_TEMPLATES[k][0]) for k in BUILTIN_TEMPLATES if k in files]
    out += [(k, k) for k in files if k not in BUILTIN_TEMPLATES]
    return out


def load_template_gfx(key):
    path = os.path.join(TEMPLATE_DIR, key + ".kicad_sym")
    names = list_gfx_symbols(path)
    if not names:
        raise ValueError(f"'{key}' şablon dosyasında çizimi olan sembol yok.")
    label = BUILTIN_TEMPLATES[key][0] if key in BUILTIN_TEMPLATES else key
    return load_gfx(path, names[0], label=f"Şablon: {label}")


def select_template(res):
    """API sonucundan parça türünü tahmin eder; şablon anahtarı döndürür."""
    d, m, l = (res.get("dk") or {}, res.get("mouser") or {},
               res.get("lcsc") or {})
    params = lcsc_params(l)
    params.update(dk_params(d))   # aynı ad varsa Digi-Key değeri öncelikli
    cats = " ".join(dk_category_names(d) + [
        clean(l.get("parentCatalogName")), clean(l.get("catalogName")),
        clean(l.get("wmCatalogNameEn"))]).lower()
    desc = (clean((d.get("Description") or {}).get("ProductDescription")) + " "
            + clean(m.get("Description")) + " "
            + clean(l.get("productNameEn")) + " "
            + clean(l.get("productDescEn"))).lower()
    text = " ".join([cats, desc, clean(m.get("Category")).lower(),
                     " ".join(f"{k} {v}" for k, v in params.items()).lower()])

    def has(*words, where=None):
        src = text if where is None else where
        return any(re.search(r"\b" + re.escape(w), src) for w in words)

    if "integrated circuit" in cats or desc.startswith("ic "):
        return "genel"
    if has("mosfet", "fet"):
        fet = (params.get("FET Type", "") + " " + desc + " " + cats).lower()
        if re.search(r"\bn\s*(/|and|&|\+)\s*p\b|complementary", fet):
            return "genel"   # N+P tamamlayıcı çift: hazır şablon yok
        dual = bool(re.search(r"\b(dual|array)|\b2\s*[np]-ch", fet))
        has_p = bool(re.search(r"(?<![a-z])p-?ch", fet))
        has_n = bool(re.search(r"(?<![a-z])n-?ch", fet))
        p = has_p and not has_n
        return ("cift_pmos" if p else "cift_nmos") if dual else ("pmos" if p else "nmos")
    if has("bipolar", "bjt", "npn", "pnp") or params.get("Transistor Type"):
        return "pnp" if has("pnp") else "npn"
    if has("tvs"):
        bi = params.get("Bidirectional Channels", "")
        return "tvs_cift_yonlu" if (bi not in ("", "-", "0") or has("bidir")) else "zener"
    if has("zener"):
        return "zener"
    if has("led"):
        return "led"
    if has("schottky"):
        return "schottky"
    if has("diode", "rectifier"):
        return "diyot"
    if has("ferrite"):
        return "ferrit"
    if has("inductor", "choke"):
        return "bobin"
    if has("capacitor") or desc.startswith("cap "):
        return ("kondansator_kutuplu" if has("electrolytic", "tant", "polymer", "alum")
                else "kondansator")
    if has("resistor", "jumper") or desc.startswith("res "):
        return "direnc"
    if has("crystal", "resonator"):
        return "kristal"
    if has("fuse"):
        return "sigorta"
    return "genel"


# ---------------------------------------------------------------------------
# Footprint klasörü (.pretty): eşleştirme ve pin/pad kontrolü
# ---------------------------------------------------------------------------
def pretty_nickname(pretty_dir):
    base = os.path.basename(os.path.normpath(pretty_dir))
    return base[:-len(".pretty")] if base.lower().endswith(".pretty") else base


def list_footprints(pretty_dir):
    if not pretty_dir or not os.path.isdir(pretty_dir):
        return []
    return sorted(f[:-len(".kicad_mod")] for f in os.listdir(pretty_dir)
                  if f.lower().endswith(".kicad_mod"))


def footprint_pads(pretty_dir, fp_name):
    """Footprint'teki elektriksel pad numaraları (mekanik/NPTH hariç)."""
    path = os.path.join(pretty_dir, fp_name + ".kicad_mod")
    with open(path, encoding="utf-8") as f:
        root = parse_sexpr(f.read())
    return {str(c[1]) for c in root if is_node(c, "pad") and len(c) > 2
            and str(c[1]) != "" and str(c[2]) != "np_thru_hole"}


def symbol_pins(gfx):
    return {str(x[1]) for sub in gfx["subs"] for c in sub if is_node(c, "pin")
            for x in c if is_node(x, "number")}


def _fp_norm(s):
    return re.sub(r"[^A-Z0-9]", "", str(s).upper())


SIZE_RE = re.compile(r"(?<!\d)(0201|0402|0603|0805|1206|1210|1806|1812|2010|2512|2816)(?!\d)")
PKG_RE = re.compile(r"(?<![A-Z])((?:SOT|SOD|SOIC|SOP|SO|SC|TSOT|QFN|VQFN|WQFN|UQFN|UFQFPN|DFN|WSON|SON|"
                    r"X2SON|TO|SMA|SMB|SMC|MSOP|TSSOP|SSOP|DPAK|PowerPAK)[- ]?\d+[A-Z]?(?:-\d+[A-Z]?)?)",
                    re.I)
SIZE_PREFIX = {"direnc": "R_", "kondansator": "C_", "bobin": "L_", "ferrit": "L_",
               "led": "LED_", "sigorta": "Fuse_"}


def match_footprints(res, tkey, fps):
    """En iyi eşleşmeden başlayan aday listesi ve tek kesin eşleşme (yoksa '')."""
    if not fps:
        return [], ""
    d, m, l = (res.get("dk") or {}, res.get("mouser") or {},
               res.get("lcsc") or {})
    params = dk_params(d)
    lp = lcsc_params(l)
    texts = [params.get("Package / Case", ""), params.get("Supplier Device Package", ""),
             lp.get("Package / Case", ""), clean(l.get("encapStandard")),
             clean((d.get("Description") or {}).get("ProductDescription")),
             clean(m.get("Description")), clean(l.get("productNameEn"))]
    text = " ".join(texts)
    scored = {}
    # 1) Pasifler: boyut kodu + önek (R_0805..., C_0402...)
    prefix = SIZE_PREFIX.get(tkey)
    sizes = SIZE_RE.findall(params.get("Package / Case", "")) or SIZE_RE.findall(text)
    if prefix and sizes:
        for fp in fps:
            if fp.upper().startswith((prefix + sizes[0]).upper()):
                scored[fp] = 100
    # 2) Kılıf adı (SOT-23-3, SOIC-8, SOD-123, ...); "8-SOIC" gibi ters yazımları da çevir
    keys = set()
    for t in texts:
        for a, b in re.findall(r"(\d+)-(SOIC|SOP|TSSOP|MSOP|SSOP|QFN|VQFN|DFN|SON)", t, re.I):
            keys.add(_fp_norm(b + a))
            if b.upper() == "SOP":      # LCSC'de SOP-8, KiCad'de çoğunlukla SOIC-8
                keys.add(_fp_norm("SOIC" + a))
        for k in PKG_RE.findall(t):
            keys.add(_fp_norm(k))
        # Diyot kılıfları: DO-214AC = SMA, DO-214AA = SMB, DO-214AB = SMC (KiCad: D_SMA, D_SMB, D_SMC)
        for a, b in re.findall(r"\bDO-?214A([ABC])\b|\bSM([ABC])\b", t, re.I):
            keys.add("DSM" + ({"C": "A", "A": "B", "B": "C"}[a.upper()] if a else b.upper()))
    # Parçada açıkta pad (EP) yoksa EP'li footprint kesin eşleşme sayılmaz
    has_ep = bool(re.search(r"exposed|thermal pad|powerpad|\bEP\b|-1EP", text, re.I))
    ep_mismatch = set()
    for fp in fps:
        nf = _fp_norm(fp)
        best = max((len(k) for k in keys if k and k in nf), default=0)
        if best >= 4:
            if re.search(r"1EP|_EP\d", fp) and not has_ep:
                ep_mismatch.add(fp)
                best -= 0.5
            scored[fp] = max(scored.get(fp, 0), best)
    if not scored:
        return [], ""
    ranked = sorted(scored, key=lambda f: (-scored[f], len(f)))
    top = scored[ranked[0]]
    sure = ranked[0] if [f for f in ranked if scored[f] == top] == [ranked[0]] else ""
    if sure in ep_mismatch:
        sure = ""
    return ranked, sure


# ---------------------------------------------------------------------------
# Mevcut kütüphane: aynı parça kontrolü ve şablon alma
# ---------------------------------------------------------------------------
PART_NUMBER_FIELDS = ("Manufacturer Product Number", "Manufacturer Product Number 2",
                      "Manufacturer Product Number 3", "Manufacturer Product Number 4",
                      "Distributor Number", "Distributor Number 2", "Distributor Number 3",
                      "Distributor Number 4")


def find_existing(lib_path, numbers):
    """Kütüphanede bu numaralardan birini taşıyan sembollerin adları."""
    wanted = {norm(n) for n in numbers if clean(n)}
    if not wanted or not lib_path or not os.path.exists(lib_path):
        return []
    with open(lib_path, encoding="utf-8") as f:
        root = parse_sexpr(f.read())
    hits = []
    for s in top_symbols(root):
        vals = {norm(c[2]) for c in s if is_node(c, "property") and len(c) > 2
                and str(c[1]) in PART_NUMBER_FIELDS}
        if vals & wanted:
            hits.append(str(s[1]))
    return hits


def fill_missing_fields(text):
    """Kütüphanedeki her sembole eksik alanları (şablondaki sırayla, boş ve gizli)
    ekler. Dosyanın geri kalanına dokunmaz; yalnızca araya metin yerleştirir.
    Dönüş: (yeni_metin, {sembol_adı: [eklenen alanlar]})."""
    root = parse_sexpr(text)
    tmpl = {str(c[1]): c for c in TEMPLATE_SYM if is_node(c, "property")}
    default = {"Distributor 3": "LCSC", "Distributor 4": "Farnell"}
    inserts, report = [], {}
    for s in top_symbols(root):
        props = [c for c in s if is_node(c, "property") and len(c) > 1]
        if not props:
            continue
        have = {str(c[1]): c for c in props}
        missing = [f for f in FIELD_NAMES if f not in have]
        if not missing:
            continue
        report[str(s[1])] = missing
        groups = {}   # bağlantı alanı -> arkasına eklenecek alanlar (sırayla)
        for f in missing:
            prev = next((g for g in reversed(FIELD_NAMES[:FIELD_NAMES.index(f)]) if g in have), None)
            groups.setdefault(prev, []).append(f)
        for prev, fields in groups.items():
            anchor = have[prev] if prev else props[0]
            line0 = text.rfind("\n", 0, anchor.start) + 1
            indent = text[line0:anchor.start]
            if indent.strip():          # alan satır başında değilse
                indent = "\t\t"
            blocks = []
            for f in fields:
                node = SList(tmpl[f])
                node[2] = QStr(default.get(f, ""))
                blocks.append(fmt(node, 0).replace("\n", "\n" + indent))
            if prev:
                inserts.append((anchor.end + 1, "".join("\n" + indent + b for b in blocks)))
            else:
                inserts.append((anchor.start, "".join(b + "\n" + indent for b in blocks)))
    for pos, add in sorted(inserts, key=lambda x: -x[0]):
        text = text[:pos] + add + text[pos:]
    return text, report


def complete_library(path):
    """fill_missing_fields uygulanmış metni yazar (önce .bak yedeği, sonra doğrulama)."""
    with open(path, encoding="utf-8") as f:
        text = f.read()
    new_text, report = fill_missing_fields(text)
    if not report:
        return report
    root = parse_sexpr(new_text)        # yapı sağlam mı?
    for s in top_symbols(root):
        names = [str(c[1]) for c in s if is_node(c, "property") and len(c) > 1]
        if names and set(FIELD_NAMES) - set(names):
            raise ValueError(f"'{s[1]}' tamamlanamadı; dosyaya yazılmadı.")
    shutil.copy2(path, path + ".bak")
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(new_text)
    return report


def classify_library_symbol(sym):
    props = {str(c[1]): str(c[2]) for c in sym if is_node(c, "property") and len(c) > 2}
    text = " ".join([str(sym[1]), props.get("Description", ""), props.get("Value", "")])
    key = select_template({"dk": {"Description": {"ProductDescription": text}}})
    # Kanal tipi yazmayan MOSFET'te N/P ayrımı tahmin olur; şablon için kullanma
    if key in ("nmos", "pmos", "cift_nmos", "cift_pmos") and \
            not re.search(r"(?<![a-z])[np]-?ch", text.lower()):
        return "genel"
    return key


def _gfx_signature(sym):
    subs = []
    for sub in sym:
        if is_node(sub, "symbol"):
            m = re.search(r"_(\d+_\d+)$", str(sub[1]))
            subs.append((m.group(1) if m else "") + fmt(SList(list(sub[2:])), 0))
    return "\n".join(sorted(subs))


def propose_templates_from_library(lib_path):
    """Her şablon türü için kütüphanedeki en sık kullanılan, pin numaraları
    yerleşik şablonla aynı olan çizimi önerir: {anahtar: (sembol_adı, adet)}."""
    with open(lib_path, encoding="utf-8") as f:
        root = parse_sexpr(f.read())
    groups = {}
    for s in top_symbols(root):
        if any(is_node(c, "extends") for c in s):
            continue
        key = classify_library_symbol(s)
        if key == "genel" or key not in BUILTIN_TEMPLATES:
            continue
        try:
            want_g = gfx_from_symbol(template_root(key, BUILTIN_TEMPLATES[key])[-1], "")
            have_g = gfx_from_symbol(s, "")
        except ValueError:
            continue
        # Pin numaraları ve pin sayısı aynı olmalı (gizli fazladan pinli çizimler alınmaz)
        count = lambda g: sum(1 for sub in g["subs"] for c in sub if is_node(c, "pin"))
        if symbol_pins(have_g) != symbol_pins(want_g) or count(have_g) != count(want_g):
            continue
        groups.setdefault(key, {}).setdefault(_gfx_signature(s), []).append(str(s[1]))
    out = {}
    for key, sigs in groups.items():
        names = max(sigs.values(), key=len)
        out[key] = (names[0], len(names))
    return out


def apply_template_from_library(lib_path, sym_name, key):
    """Kütüphanedeki sembolün çizimini şablon dosyasına yazar (eskisini .bak yapar)."""
    with open(lib_path, encoding="utf-8") as f:
        root = parse_sexpr(f.read())
    src = next(s for s in top_symbols(root) if str(s[1]) == sym_name)
    sym = SList(["symbol", QStr(key)])
    for c in src[2:]:
        if is_node(c, "symbol"):
            m = re.search(r"_(\d+_\d+)$", str(c[1]))
            sym.append(SList([c[0], QStr(f"{key}_{m.group(1) if m else '0_1'}")] + list(c[2:])))
        else:
            sym.append(c)
    new_root = SList([c for c in TEMPLATE_ROOT if not is_node(c, "symbol")] + [sym])
    path = os.path.join(TEMPLATE_DIR, key + ".kicad_sym")
    if os.path.exists(path):
        shutil.copy2(path, path + ".bak")
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(fmt(new_root, 0) + "\n")


# ---------------------------------------------------------------------------
# EasyEDA (JLC2KiCadLib): LCSC numarasıyla sembol çizimi, footprint, 3D model
# ---------------------------------------------------------------------------
LCSC_NO_RE = re.compile(r"^C\d{2,}$")


def find_lcsc(values):
    """LCSC numarasını, hangi distribütör yuvasında olursa olsun bulur.
    Dönüş: (numara, yuva_no) ya da ("", 0). Distribütör adı LCSC olan yuva önceliklidir."""
    cands = []
    for i, (dn, nn, _m) in enumerate(DIST_SLOTS, start=1):
        num = re.sub(r"\s+", "", str(values.get(nn, "") or "")).upper()
        if LCSC_NO_RE.match(num):
            cands.append((0 if canon_dist(values.get(dn)) == "LCSC" else 1, i, num))
    if not cands:
        return "", 0
    cands.sort()
    return cands[0][2], cands[0][1]


class _LogHandler(logging.Handler):
    """logging kayıtlarını bir geri çağırmaya (ekrandaki günlük paneline) yollar."""
    def __init__(self, cb):
        super().__init__(logging.INFO)
        self.cb = cb
        self.setFormatter(logging.Formatter("%(message)s"))

    def emit(self, record):
        try:
            self.cb(self.format(record))
        except Exception:  # noqa
            pass


class _LogStream(io.TextIOBase):
    """print() / stderr çıktısını satır satır geri çağırmaya yollar."""
    def __init__(self, cb):
        self.cb, self.buf = cb, ""

    def writable(self):
        return True

    def write(self, s):
        self.buf += str(s).replace("\r", "\n")
        while "\n" in self.buf:
            line, self.buf = self.buf.split("\n", 1)
            if line.strip():
                self.cb(line.rstrip())
        return len(s)

    def flush(self):
        if self.buf.strip():
            self.cb(self.buf.rstrip())
        self.buf = ""


def easyeda_fetch(lcsc, tmpdir, log=None):
    """JLC2KiCadLib ile geçici klasöre indirir. log: satır alan geri çağırma (canlı günlük).
    Dönüş: {"sym": dosya, "fp": dosya, "fp_name": ad, "model": dosya} (olmayan '')."""
    import argparse
    import glob
    from JLC2KiCadLib.JLC2KiCadLib import add_component
    log = log or (lambda s: None)
    args = argparse.Namespace(
        output_dir=tmpdir, footprint_creation=True, symbol_creation=True,
        symbol_lib="easyeda", symbol_lib_dir="symbol", footprint_lib="fp",
        models=["STEP", "WRL"], model_dir="packages3d", skip_existing=False, model_base_variable="")   # WRL yalnız courtyard ölçüsü için (V7.8)
    root_log = logging.getLogger()
    handler, old_level = _LogHandler(log), root_log.level
    root_log.addHandler(handler)
    root_log.setLevel(logging.INFO)
    try:
        with contextlib.redirect_stdout(_LogStream(log)), contextlib.redirect_stderr(_LogStream(log)):
            add_component(lcsc, args)
    finally:
        root_log.removeHandler(handler)
        root_log.setLevel(old_level)
    sym = os.path.join(tmpdir, "symbol", "easyeda.kicad_sym")
    fps = sorted(glob.glob(os.path.join(tmpdir, "fp", "*.kicad_mod")))
    models = sorted(glob.glob(os.path.join(tmpdir, "fp", "packages3d", "*.step")))
    return {"sym": sym if os.path.exists(sym) else "",
            "fp": fps[0] if fps else "",
            "fp_name": os.path.basename(fps[0])[:-len(".kicad_mod")] if fps else "",
            "model": models[0] if models else ""}


class _LogList(list):
    """report listesi: eklenen her satır aynı zamanda günlük paneline de yazılır."""
    def __init__(self, cb):
        super().__init__()
        self.cb = cb

    def append(self, x):
        super().append(x)
        self.cb(x)


def _norm_hide(node):
    """Eski biçim '(pin_names hide)' -> KiCad 10 biçimi '(pin_names (hide yes))'."""
    if node is None:
        return None
    out = SList([x for x in node if x != "hide"])
    if "hide" in node:
        out.append(_n("hide", "yes"))
    return out


def easyeda_gfx(sym_path, lcsc):
    names = list_gfx_symbols(sym_path)
    if not names:
        return None
    g = load_gfx(sym_path, names[0], label=f"EasyEDA: {lcsc}")
    g["pin_numbers"], g["pin_names"] = _norm_hide(g["pin_numbers"]), _norm_hide(g["pin_names"])
    return g


def model_ref(model_dir, model_var, fname):
    """Footprint'e yazılacak 3D model yolu: değişkenli (${X}/a.step) veya tam yol."""
    var = re.sub(r"^\$\{?|\}$", "", (model_var or "").strip())
    if var:
        return "${" + var + "}/" + fname
    return os.path.join(model_dir, fname).replace("\\", "/")


def write_footprint(src, dst, new_name, model, fix=None):
    """EasyEDA footprint'ini hedefe yazar: modül adı ve 3D model yolu güncellenir.
    model=None ise model satırı silinir. fix: {"density": yoğunluk | None, "attr": bool, "bb3": 3D sınır, "desc": metin}
    (V7.8: courtyard / attr düzeltmesi). Dönüş: uygulanan analiz sonucu (fix yoksa None)."""
    with open(src, encoding="utf-8") as f:
        text = f.read()
    text = re.sub(r'^\((module|footprint)\s+"?[^"\s]+"?', lambda m: f'({m.group(1)} "{new_name}"', text, count=1)
    if model is None:
        text = re.sub(r"\n\s*\(model\s[^\n]*(?:\n\s+[^\n]*)*?\n\s*\)", "", text)
    else:
        text = re.sub(r"\(model\s+(\"[^\"]*\"|\S+)", lambda m: '(model "' + model + '"', text, count=1)
    r = None
    if fix and fix.get("model_xf") and model is not None:
        text = set_model_xf(text, *fix["model_xf"])          # V7.9: 3D yerleşimi
    if fix and (fix.get("density") or fix.get("attr")):
        r = analyze_courtyard(text, fix.get("bb3"), fix.get("desc", ""), new_name)
        text = apply_courtyard(text, r, fix.get("density"), fix.get("attr"))
    parse_sexpr(text)          # yapı sağlam mı
    with open(dst, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)
    return r


# ---------------------------------------------------------------------------
# Footprint courtyard ve attr denetimi (V7.8)
# ---------------------------------------------------------------------------
# Courtyard = pad'ler + gövde çizgileri (F.Fab, Cmts.User; EasyEDA gövdeyi Cmts.User'a çizer) + silkscreen çizgileri
# + (doğrulanırsa) 3D model sınırı; dikdörtgen, payı KLC F5.3'e göre. Yazılar (fp_text) hariç.
CRT_LAYERS = {"F.CrtYd", "F.Courtyard"}
BODY_LAYERS = {"F.Fab", "Cmts.User", "Dwgs.User"}
SILK_LAYERS = {"F.SilkS", "F.Silkscreen"}
CRT_WIDTH = 0.05


def _xy(node, key):
    c = next((x for x in node if is_node(x, key) and len(x) > 2), None)
    return (float(c[1]), float(c[2])) if c else None


def _layer(node):
    c = next((x for x in node if is_node(x, "layer") and len(x) > 1), None)
    return str(c[1]) if c else ""


def _rot(pt, deg, about=(0.0, 0.0)):
    if not deg:
        return pt
    a = math.radians(-deg)                 # KiCad: y aşağı, pozitif açı saat yönünün tersi (ekranda)
    x, y = pt[0] - about[0], pt[1] - about[1]
    return (about[0] + x * math.cos(a) - y * math.sin(a), about[1] + x * math.sin(a) + y * math.cos(a))


def _arc_pts(c, p0, sweep, n=24):
    r = math.hypot(p0[0] - c[0], p0[1] - c[1])
    a0 = math.atan2(p0[1] - c[1], p0[0] - c[0])
    return [(c[0] + r * math.cos(a0 + math.radians(sweep) * i / n),
             c[1] + r * math.sin(a0 + math.radians(sweep) * i / n)) for i in range(n + 1)]


def _arc3_pts(p0, pm, p1):
    """Başlangıç-orta-bitiş noktalarından yay noktaları."""
    ax, ay = p0
    bx, by = pm
    cx, cy = p1
    d = 2 * (ax * (by - cy) + bx * (cy - ay) + cx * (ay - by))
    if abs(d) < 1e-12:
        return [p0, pm, p1]
    ux = ((ax * ax + ay * ay) * (by - cy) + (bx * bx + by * by) * (cy - ay) + (cx * cx + cy * cy) * (ay - by)) / d
    uy = ((ax * ax + ay * ay) * (cx - bx) + (bx * bx + by * by) * (ax - cx) + (cx * cx + cy * cy) * (bx - ax)) / d
    ang = lambda p: math.atan2(p[1] - uy, p[0] - ux)            # noqa: E731
    a0, am, a1 = ang(p0), ang(pm), ang(p1)
    s = (a1 - a0) % (2 * math.pi)
    if (am - a0) % (2 * math.pi) > s:                         # orta nokta diğer yönde
        s -= 2 * math.pi
    return _arc_pts((ux, uy), p0, math.degrees(s))


def _shape_pts(node):
    """fp_line/rect/circle/arc/poly/curve düğümünün sınır noktaları (footprint koordinatı, mm)."""
    k = node[0]
    if k in ("fp_line", "fp_rect"):
        a, b = _xy(node, "start"), _xy(node, "end")
        if not (a and b):
            return []
        return [a, b] if k == "fp_line" else [a, b, (a[0], b[1]), (b[0], a[1])]
    if k == "fp_circle":
        c, e = _xy(node, "center"), _xy(node, "end")
        if not (c and e):
            return []
        r = math.hypot(e[0] - c[0], e[1] - c[1])
        return [(c[0] - r, c[1] - r), (c[0] + r, c[1] + r)]
    if k == "fp_arc":
        s, m, e = _xy(node, "start"), _xy(node, "mid"), _xy(node, "end")
        if s and m and e:                                     # KiCad 6+: başlangıç, orta, bitiş
            return _arc3_pts(s, m, e)
        ang = next((float(x[1]) for x in node if is_node(x, "angle") and len(x) > 1), None)
        if s and e and ang is not None:                       # KiCad 5: start = merkez, end = başlangıç noktası
            return _arc_pts(s, e, ang)
        return [p for p in (s, e) if p]
    if k in ("fp_poly", "fp_curve"):
        pts = next((x for x in node if is_node(x, "pts")), [])
        return [(float(p[1]), float(p[2])) for p in pts if is_node(p, "xy") and len(p) > 2]
    return []


def _pad_pts(pad):
    """Pad'in köşe noktaları (döndürme dahil); özel (custom) pad'lerde ilkel şekiller de."""
    at = next((x for x in pad if is_node(x, "at") and len(x) > 2), None)
    size = next((x for x in pad if is_node(x, "size") and len(x) > 2), None)
    if not at or not size:
        return []
    cx, cy = float(at[1]), float(at[2])
    rot = float(at[3]) if len(at) > 3 else 0.0
    w, h = float(size[1]) / 2, float(size[2]) / 2
    pts = [(cx - w, cy - h), (cx + w, cy - h), (cx + w, cy + h), (cx - w, cy + h)]
    prim = next((x for x in pad if is_node(x, "primitives")), None)
    for g in (prim or []):
        if isinstance(g, list) and g:
            k = str(g[0]).replace("gr_", "fp_")
            pts += [(cx + x, cy + y) for x, y in _shape_pts(SList([k] + list(g[1:])))]
    return [_rot(p, rot, (cx, cy)) for p in pts]


def _bbox(pts):
    if not pts:
        return None
    xs, ys = [p[0] for p in pts], [p[1] for p in pts]
    return (min(xs), min(ys), max(xs), max(ys))


def _bunion(*boxes):
    boxes = [b for b in boxes if b]
    if not boxes:
        return None
    return (min(b[0] for b in boxes), min(b[1] for b in boxes), max(b[2] for b in boxes), max(b[3] for b in boxes))


def wrl_bbox(path):
    """VRML (.wrl) köşe noktalarının sınır kutusu (mm; KiCad VRML birimi 0,1 inç = 2,54 mm)."""
    with open(path, encoding="latin-1", errors="replace") as f:
        t = f.read()
    lo, hi = [math.inf] * 3, [-math.inf] * 3
    for blk in re.findall(r"\bpoint\s*\[([^\]]*)\]", t):
        v = [float(x) for x in re.findall(r"[-+]?\d*\.?\d+(?:[eE][-+]?\d+)?", blk)]
        for i in range(0, len(v) - 2, 3):
            for k in range(3):
                lo[k], hi[k] = min(lo[k], v[i + k]), max(hi[k], v[i + k])
    if lo[0] == math.inf:
        return None
    return tuple(x * 2.54 for x in lo + hi)


def _occ_bbox(path):
    """STEP sınır kutusu; yalnız OpenCascade (cadquery-ocp) kuruluysa. Yoksa None."""
    try:
        from OCP.STEPControl import STEPControl_Reader
        from OCP.Bnd import Bnd_Box
        from OCP.BRepBndLib import BRepBndLib
    except Exception:  # noqa
        return None
    r = STEPControl_Reader()
    if r.ReadFile(path) != 1:
        return None
    r.TransferRoots()
    b = Bnd_Box()
    BRepBndLib.Add_s(r.OneShape(), b, True)
    lo, hi = b.CornerMin(), b.CornerMax()
    return (lo.X(), lo.Y(), lo.Z(), hi.X(), hi.Y(), hi.Z())


def model_bbox3(path):
    """3D modelin kendi koordinatında sınır kutusu (mm): aynı adlı .wrl varsa ondan (hızlı, tam),
    yoksa STEP'ten OpenCascade ile (kuruluysa). STEP'i ham okumak güvenilmez: eğri kontrol noktaları gövde dışına taşar."""
    if not path:
        return None
    stem = os.path.splitext(path)[0]
    for wrl in (stem + ".wrl", stem + ".WRL"):
        if os.path.exists(wrl):
            try:
                return wrl_bbox(wrl)
            except Exception:  # noqa
                pass
    if path.lower().endswith((".wrl", ".vrml")) and os.path.exists(path):
        return wrl_bbox(path)
    if path.lower().endswith((".step", ".stp")) and os.path.exists(path):
        try:
            return _occ_bbox(path)
        except Exception:  # noqa
            return None
    return None


def _model_xf(model):
    """(model ...) düğümünden ölçek, döndürme, kaydırma (mm). KiCad 5 '(at (xyz))' inç, KiCad 6+ '(offset (xyz))' mm."""
    def xyz(key):
        n = next((x for x in model if is_node(x, key)), None)
        p = next((x for x in (n or []) if is_node(x, "xyz") and len(x) > 3), None)
        return tuple(float(v) for v in p[1:4]) if p else None
    off = xyz("offset")
    if off is None:
        at = xyz("at")
        off = tuple(v * 25.4 for v in at) if at else (0.0, 0.0, 0.0)
    return xyz("scale") or (1.0, 1.0, 1.0), xyz("rotate") or (0.0, 0.0, 0.0), off


def model_footprint_bbox(model, bb3):
    """STEP sınır kutusunu footprint düzlemine taşır (KiCad 3D görüntüleyicinin sırası: ölçek, X, Y, Z döndürme
    (eksi açıyla), kaydırma; 3D'de y yukarı, footprint'te aşağı). Dönüş: (x0, y0, x1, y1)."""
    (sx, sy, sz), (rx, ry, rz), (ox, oy, oz) = _model_xf(model)
    out = []
    for x in (bb3[0], bb3[3]):
        for y in (bb3[1], bb3[4]):
            for z in (bb3[2], bb3[5]):
                p = [x * sx, y * sy, z * sz]
                for ax, deg in ((0, rx), (1, ry), (2, rz)):
                    a = math.radians(-deg)
                    c, s = math.cos(a), math.sin(a)
                    i, j = [(1, 2), (2, 0), (0, 1)][ax]
                    p[i], p[j] = p[i] * c - p[j] * s, p[i] * s + p[j] * c
                out.append((p[0] + ox, -(p[1] + oy)))
    return _bbox(out)


def fp_geometry(text):
    """Footprint metninden: pad kutuları, gövde/silkscreen/courtyard şekilleri, attr, model düğümleri."""
    root = parse_sexpr(text)
    g = {"root": root, "pads": [], "pad_types": [], "body": [], "silk": [], "crt": [], "crt_nodes": [],
         "attr": None, "attr_node": None, "models": [], "shapes": [], "pad_nodes": []}
    for c in root:
        if not isinstance(c, list) or not c:
            continue
        k = c[0]
        if k == "pad" and len(c) > 2:
            g["pad_nodes"].append(c)
            pts = _pad_pts(c)
            if pts:
                g["pads"].append(pts)
            g["pad_types"].append(str(c[2]))
        elif k in ("fp_line", "fp_rect", "fp_circle", "fp_arc", "fp_poly", "fp_curve"):
            lay, pts = _layer(c), _shape_pts(c)
            cls = "crt" if lay in CRT_LAYERS else "body" if lay in BODY_LAYERS else "silk" if lay in SILK_LAYERS else ""
            if cls and pts:
                closed = k in ("fp_rect", "fp_poly")
                if k == "fp_rect":
                    a, b = pts[0], pts[1]
                    pts = [a, (b[0], a[1]), b, (a[0], b[1])]
                g["shapes"].append((cls, "oval" if k == "fp_circle" else "line", pts, closed))
            if lay in CRT_LAYERS:
                g["crt"] += pts
                g["crt_nodes"].append(c)
            elif lay in BODY_LAYERS:
                g["body"] += pts
            elif lay in SILK_LAYERS:
                g["silk"] += pts
        elif k == "attr":
            g["attr"], g["attr_node"] = [str(x) for x in c[1:]], c
        elif k == "model" and len(c) > 1:
            g["models"].append(c)
    return g


def expected_attr(pad_types):
    """Pad türlerinden beklenen attr: delikli pad varsa through_hole, yalnız smd varsa smd."""
    if "thru_hole" in pad_types:
        return "through_hole"
    if "smd" in pad_types:
        return "smd"
    return ""


def _round_out(b, grid=0.01):
    f = lambda v, up: (math.ceil if up else math.floor)(round(v / grid, 6)) * grid   # noqa: E731
    return (round(f(b[0], False), 2), round(f(b[1], False), 2), round(f(b[2], True), 2), round(f(b[3], True), 2))


# Kart yoğunluğu profilleri (V7.8): IPC-7351 yoğunluk seviyelerine yakın paylar (mm).
# pay = (küçük: en büyük kenar < 1,6 mm, normal, büyük: konnektör / kutu kondansatör / kristal / BGA / kenar ≥ 10 mm)
DENSITIES = [
    ("seyrek", "Seyrek – el dizgisi", "rect", (0.25, 0.50, 1.00)),
    ("orta", "Orta", "contour", (0.15, 0.25, 0.50)),
    ("siki", "Sıkı – makine dizgisi", "contour", (0.10, 0.15, 0.25)),
]
DENSITY_KEYS = [d[0] for d in DENSITIES]


def part_class(fp_name, desc, size):
    """'kucuk' | 'normal' | 'buyuk' (pay tablosundaki sütun)."""
    t = f"{fp_name} {desc}".upper()
    if re.search(r"BGA|CONN|USB|HDR|HEADER|PINHEADER|JST|TERMINAL|SOCKET|CRYSTAL|XTAL|OSC|CP_ELEC|CAP[-_ ]SMD_BD|"
                 r"CAP[-_ ]TH_BD|ELEC|ALUM", t) or (size and max(size) >= 10):
        return "buyuk"
    if size and max(size) < 1.6:
        return "kucuk"
    return "normal"


def density_clearance(key, cls):
    d = next(x for x in DENSITIES if x[0] == key)
    return d[3][("kucuk", "normal", "buyuk").index(cls)]


def _shapely():
    try:
        from shapely import geometry, ops
        return geometry, ops
    except Exception:  # noqa
        return None


def _ring_gaps(segs):
    """Courtyard çizgilerinde her uç noktanın en yakın başka uca uzaklığından en büyüğü (mm)."""
    ends = [(i, p) for i, s in enumerate(segs) for p in s]
    gap = 0.0
    for i, p in ends:
        d = min((math.dist(p, q) for j, q in ends if j != i), default=0.0)
        gap = max(gap, d)
    return gap


def _old_polygon(G, O, g, join=0.01):
    """Mevcut courtyard şekillerinden kapalı alan (uçları 'join' mm'ye kadar birleştirerek). Yoksa None."""
    polys, lines = [], []
    for cls, kind, pts, closed in g["shapes"]:
        if cls != "crt":
            continue
        if kind == "oval":
            c = ((pts[0][0] + pts[1][0]) / 2, (pts[0][1] + pts[1][1]) / 2)
            polys.append(G.Point(c).buffer((pts[1][0] - pts[0][0]) / 2))
        elif closed and len(pts) > 2:
            polys.append(G.Polygon(pts).buffer(0))
        elif len(pts) > 1:
            lines.append(G.LineString(pts))
    if lines:
        merged = O.unary_union([ln.buffer(join, cap_style=1) for ln in lines])
        for part in getattr(merged, "geoms", [merged]):
            for ring in part.interiors:
                polys.append(G.Polygon(ring).buffer(join))         # çizgi merkezine geri büyüt
    polys = [p for p in polys if p.area > 1e-6]
    if not polys:
        return None
    u = O.unary_union(polys)
    return max(getattr(u, "geoms", [u]), key=lambda p: p.area)


def _body_geometry(G, O, g, model_bb=None):
    """Yüzeye değen gövde: gövde katmanlarındaki kapalı şekiller + kapalı alan oluşturan çizgiler;
    bunların dışında kalan gövde noktaları varsa dışbükey örtü eklenir. Gövde çizimi yoksa silkscreen, o da
    yoksa hizalı 3D modelin izdüşümü kullanılır."""
    def collect(cls):
        polys, lines, pts_all = [], [], []
        for c, kind, pts, closed in g["shapes"]:
            if c != cls:
                continue
            pts_all += pts
            if kind == "oval":
                rad = (pts[1][0] - pts[0][0]) / 2
                if rad < 0.3:                                # küçük işaret daireleri (kutup / pin 1) gövde değil
                    pts_all = pts_all[:-len(pts)]
                    continue
                ctr = ((pts[0][0] + pts[1][0]) / 2, (pts[0][1] + pts[1][1]) / 2)
                polys.append(G.Point(ctr).buffer(rad))
            elif closed and len(pts) > 2:
                polys.append(G.Polygon(pts).buffer(0))
            elif len(pts) > 1:
                lines.append(G.LineString(pts))
        if lines:
            polys += list(O.polygonize(O.unary_union(lines)))
        polys = [p for p in polys if p.area > 1e-6]
        geo = O.unary_union(polys) if polys else None
        if pts_all:
            out = [p for p in pts_all if geo is None or not geo.buffer(0.02).contains(G.Point(p))]
            if len(out) >= 3:
                hull = G.MultiPoint(pts_all).convex_hull
                geo = hull if geo is None else O.unary_union([geo, hull])
        return geo if geo is not None and geo.area > 1e-6 else None
    body = collect("body")
    src = "gövde"
    if body is None:
        body, src = collect("silk"), "silkscreen"
    if model_bb:
        mb = G.box(*model_bb)
        if body is None:
            body, src = mb, "3D model"
        elif any(d > 0.3 for d in (body.bounds[0] - mb.bounds[0], body.bounds[1] - mb.bounds[1],
                                    mb.bounds[2] - body.bounds[2], mb.bounds[3] - body.bounds[3])):
            body = O.unary_union([body, mb])                 # model gövde çiziminden belirgin büyük: model de eklenir
            src += " + 3D model"
    return body, src


def _snap_ring(G, poly, grid=0.01, simplify=0.005):
    """Çokgeni sadeleştirip 0,01 mm ızgaraya oturtur, gereksiz noktaları atar. Dönüş: nokta listesi (kapalı değil)."""
    poly = G.Polygon(poly.exterior).simplify(simplify, preserve_topology=True)
    pts, out = [(round(x / grid) * grid, round(y / grid) * grid) for x, y in poly.exterior.coords[:-1]], []
    for p in pts:
        p = (round(p[0], 2), round(p[1], 2))
        if not out or p != out[-1]:
            out.append(p)
    if len(out) > 1 and out[0] == out[-1]:
        out.pop()
    clean = []                                               # aynı doğru üzerindeki ara noktalar
    n = len(out)
    for i in range(n):
        a, b, c = out[i - 1], out[i], out[(i + 1) % n]
        if abs((b[0] - a[0]) * (c[1] - b[1]) - (b[1] - a[1]) * (c[0] - b[0])) > 1e-9:
            clean.append(b)
    return clean


def _rect_ring(b):
    return [(b[0], b[1]), (b[2], b[1]), (b[2], b[3]), (b[0], b[3])]


def analyze_courtyard(text, model_bbox3=None, desc="", fp_name=""):
    """Gelen courtyard'ı değerlendirir ve üç kart yoğunluğu için öneri üretir (V7.8).
    Önerinin temeli yüzeye değen yapı: pad'ler (gerçek şekliyle) + gövde tabanı (gövde katmanları; bacaklar dahil)
    + gerekirse hizalı 3D model. Seyrek = dikdörtgen, orta/sıkı = kontur (shapely gerekir; yoksa dikdörtgen).
    Dönüş: status ('ok' | 'yok' | 'açık' | 'küçük' | 'büyük'), props {yoğunluk: öneri}, old, new, clearance, ..."""
    g = fp_geometry(text)
    pads_bb = _bbox([p for pad in g["pads"] for p in pad])
    body_bb, silk_bb, old = _bbox(g["body"]), _bbox(g["silk"]), _bbox(g["crt"])
    ref = _bunion(pads_bb, body_bb)
    model_bb, model_ok, note = None, False, ""
    if model_bbox3 and g["models"] and ref:
        model_bb = model_footprint_bbox(g["models"][0], model_bbox3)
        mw, mh = model_bb[2] - model_bb[0], model_bb[3] - model_bb[1]
        rw, rh = ref[2] - ref[0], ref[3] - ref[1]
        mcx, mcy = (model_bb[0] + model_bb[2]) / 2, (model_bb[1] + model_bb[3]) / 2
        # Hizalı sayılır: merkez pad+gövde merkezine yakın (kenarın %15'i, en az 0,3 mm) ve ölçü makul
        inside = (abs(mcx - (ref[0] + ref[2]) / 2) <= max(0.3, 0.15 * rw) and
                  abs(mcy - (ref[1] + ref[3]) / 2) <= max(0.3, 0.15 * rh))
        sane = mw <= 2 * rw + 2 and mh <= 2 * rh + 2
        model_ok = inside and sane
        if not model_ok:
            note = ("3D model pad'lerin üzerinde değil (hizasız)" if not inside
                    else "3D model pad/gövde ölçüsünden çok büyük")
    elif model_bbox3 is None and g["models"]:
        note = "3D model okunamadı"
    r = {"old": old, "new": None, "clearance": 0.0, "pads_bb": pads_bb, "body_bb": body_bb, "silk_bb": silk_bb,
         "model_bb": model_bb, "model_ok": model_ok, "model_note": note, "status": "ok", "props": {},
         "attr_old": " ".join(g["attr"]) if g["attr"] else "", "attr_new": "", "geo": g, "gap": 0.0,
         "min_pay": None, "contour": False, "body_src": "", "cls": "normal"}
    exp = expected_attr(g["pad_types"])
    cur = (g["attr"] or [""])[0]
    if exp and cur != exp and cur != "virtual":
        r["attr_new"] = " ".join([exp] + [x for x in (g["attr"] or [])[1:]])
    crt_segs = [s[2] for s in g["shapes"] if s[0] == "crt" and s[1] == "line" and not s[3] and len(s[2]) == 2]
    r["gap"] = _ring_gaps(crt_segs) if crt_segs else 0.0
    mb = model_bb if model_ok else None
    sh = _shapely()
    if sh:
        G, O = sh
        # Pad'ler dikdörtgen sınırlarıyla (döndürme dahil): oval/daire uçlarının yuvarlağı konturu tırtıklı yapmasın
        pads = [G.MultiPoint(pts).convex_hull for pts in g["pads"] if len(pts) > 2]
        body, r["body_src"] = _body_geometry(G, O, g, mb)
        parts = [x for x in pads + [body] if x is not None and x.area > 1e-6]
        if not parts:
            return r
        phys = O.unary_union(parts)
        # Kapama: pin araları gibi 1 mm'den dar girintiler doldurulur (courtyard her pine girmesin)
        closed = phys.buffer(0.5, join_style=2, mitre_limit=2.0).buffer(-0.5, join_style=2, mitre_limit=2.0)
        closed = O.unary_union([closed, phys])
        bx0, by0, bx1, by1 = (body or phys).bounds
        r["cls"] = cls = part_class(fp_name, desc, (bx1 - bx0, by1 - by0))
        for key, label, kind, _ in DENSITIES:
            cl = density_clearance(key, cls)
            if kind == "rect":
                b = _round_out(_grow(phys.bounds, cl))
                ring = _rect_ring(b)
            else:
                u = closed.buffer(cl + 0.02, join_style=2, mitre_limit=2.0)
                if u.geom_type != "Polygon":
                    u = u.convex_hull
                ring = _snap_ring(G, u, simplify=0.015)
            poly = G.Polygon(ring)
            r["props"][key] = {"label": label, "kind": kind, "cl": cl, "pts": ring, "bbox": poly.bounds,
                               "area": poly.area}
        r["contour"] = True
        oldp = _old_polygon(G, O, g, join=0.02) if g["crt"] else None
        if oldp is not None:
            r["min_pay"] = oldp.exterior.distance(phys) if oldp.buffer(0.01).contains(phys) else -1.0
        tight = density_clearance("siki", cls)
        if not g["crt"]:
            r["status"] = "yok"
        elif oldp is None or r["gap"] > 0.02:
            r["status"] = "açık"
        elif r["min_pay"] < tight - 0.02:
            r["status"] = "küçük"
        elif any(abs(a - b) > 1.0 for a, b in zip(oldp.bounds, r["props"]["seyrek"]["bbox"])) and \
                (oldp.bounds[2] - oldp.bounds[0]) * (oldp.bounds[3] - oldp.bounds[1]) > \
                1.3 * r["props"]["seyrek"]["area"]:
            r["status"] = "büyük"
    else:                                                    # shapely yok: dikdörtgen kutularla
        phys_bb = _bunion(ref, mb)
        if not phys_bb:
            return r
        size = (phys_bb[2] - phys_bb[0], phys_bb[3] - phys_bb[1])
        r["cls"] = cls = part_class(fp_name, desc, size if not body_bb else
                                    (body_bb[2] - body_bb[0], body_bb[3] - body_bb[1]))
        for key, label, kind, _ in DENSITIES:
            cl = density_clearance(key, cls)
            b = _round_out(_grow(phys_bb, cl))
            r["props"][key] = {"label": label, "kind": "rect", "cl": cl, "pts": _rect_ring(b), "bbox": b,
                               "area": (b[2] - b[0]) * (b[3] - b[1])}
        tight = density_clearance("siki", cls)
        if not old:
            r["status"] = "yok"
        elif r["gap"] > 0.02:
            r["status"] = "açık"
        elif not _contains(old, _grow(phys_bb, tight - 0.02)):
            r["status"] = "küçük"
        elif max(abs(n - o) for n, o in zip(r["props"]["seyrek"]["bbox"], old)) > 1.0 and \
                (old[2] - old[0]) * (old[3] - old[1]) > 1.3 * r["props"]["seyrek"]["area"]:
            r["status"] = "büyük"
    d = r["props"]["orta"]
    r["new"], r["clearance"] = _round_out(d["bbox"]), d["cl"]
    return r


def _grow(b, d):
    return (b[0] - d, b[1] - d, b[2] + d, b[3] + d) if b else None


def _contains(outer, inner, tol=0.01):
    return not inner or (outer[0] <= inner[0] + tol and outer[1] <= inner[1] + tol and
                         outer[2] >= inner[2] - tol and outer[3] >= inner[3] - tol)



# ---------------------------------------------------------------------------
# 3D model yerleşimi: bacak–pad eşleştirmesi ve Z oturtma (V7.9)
# ---------------------------------------------------------------------------
# KiCad 3D dönüşümü (3d_math.cpp CalcModelMatrix): M = kaydırma · Rz(−z) · Ry(−y) · Rx(−x) · ölçek;
# 3D'de y yukarı, footprint'te aşağı. Kart üst yüzeyi z = 0, kalınlık varsayımı 1,6 mm.
BOARD_T = 1.6
_NUM_RX = re.compile(r"[-+]?\d*\.?\d+(?:[eE][-+]?\d+)?")


def wrl_shapes(path):
    """VRML dosyasındaki her şeklin köşe noktaları (mm, modelin kendi koordinatı)."""
    with open(path, encoding="latin-1", errors="replace") as f:
        t = f.read()
    out = []
    for blk in re.findall(r"\bpoint\s*\[([^\]]*)\]", t):
        v = [float(x) for x in _NUM_RX.findall(blk)]
        pts = [(v[i] * 2.54, v[i + 1] * 2.54, v[i + 2] * 2.54) for i in range(0, len(v) - 2, 3)]
        if pts:
            out.append(pts)
    return out


def _rotmat(rx, ry, rz):
    def R(ax, deg):
        a = math.radians(-deg)
        c, s = round(math.cos(a), 12), round(math.sin(a), 12)
        if ax == 0:
            return [[1, 0, 0], [0, c, -s], [0, s, c]]
        if ax == 1:
            return [[c, 0, s], [0, 1, 0], [-s, 0, c]]
        return [[c, -s, 0], [s, c, 0], [0, 0, 1]]

    def mul(a, b):
        return [[sum(a[i][k] * b[k][j] for k in range(3)) for j in range(3)] for i in range(3)]
    return mul(R(2, rz), mul(R(1, ry), R(0, rx)))


def xf_points(pts, rot, off=(0.0, 0.0, 0.0), scale=(1.0, 1.0, 1.0)):
    """Model noktalarını footprint düzlemine taşır: (x, y aşağı, z yukarı)."""
    M = _rotmat(*rot)
    (a, b, c), (d, e, f), (g, h, i) = M
    sx, sy, sz = scale
    ox, oy, oz = off
    out = []
    for x, y, z in pts:
        x, y, z = x * sx, y * sy, z * sz
        out.append((a * x + b * y + c * z + ox, -(d * x + e * y + f * z + oy), g * x + h * y + i * z + oz))
    return out


def _clusters(pts, link=0.25):
    """Düzlemdeki noktaları 'link' mm komşulukla gruplar. Dönüş: [(merkez x, merkez y, x0, y0, x1, y1)]."""
    cells = {}
    for p in pts:
        cells.setdefault((math.floor(p[0] / link), math.floor(p[1] / link)), []).append(p)
    seen, out = set(), []
    for c0 in cells:
        if c0 in seen:
            continue
        seen.add(c0)
        stack, grp = [c0], []
        while stack:
            c = stack.pop()
            grp += cells[c]
            for dx in (-1, 0, 1):
                for dy in (-1, 0, 1):
                    n = (c[0] + dx, c[1] + dy)
                    if n in cells and n not in seen:
                        seen.add(n)
                        stack.append(n)
        xs, ys = [p[0] for p in grp], [p[1] for p in grp]
        out.append(((min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2, min(xs), min(ys), max(xs), max(ys)))
    return out


def _register(targets, clusters, tol=0.3):
    """Hedef (pad merkezleri) ile küme merkezlerini en çok eşleştiren kaydırma. Dönüş: (eşleşen, en büyük hata, tx, ty)."""
    best = (0, 1e9, 0.0, 0.0)
    for px, py in targets:
        for c in clusters:
            tx, ty = px - c[0], py - c[1]
            errs = []
            for qx, qy in targets:
                d = min((math.hypot(qx - (k[0] + tx), qy - (k[1] + ty)) for k in clusters), default=1e9)
                if d <= tol:
                    errs.append((qx, qy, d))
            n = len(errs)
            if n > best[0] or (n == best[0] and n and max(e[2] for e in errs) < best[1]):
                if n:                                        # eşleşenlerle kaydırmayı inceltir
                    pairs = []
                    for qx, qy, _ in errs:
                        k = min(clusters, key=lambda k: math.hypot(qx - (k[0] + tx), qy - (k[1] + ty)))
                        pairs.append((qx - k[0], qy - k[1]))
                    tx = sum(p[0] for p in pairs) / n
                    ty = sum(p[1] for p in pairs) / n
                    err = max(min(math.hypot(qx - (k[0] + tx), qy - (k[1] + ty)) for k in clusters)
                              for qx, qy, _ in errs)
                    best = (n, err, tx, ty)
    return best


def _pad_centers(g, kinds):
    out = []
    for p in g["pad_nodes"]:
        if len(p) > 2 and str(p[2]) in kinds:
            at = next((x for x in p if is_node(x, "at") and len(x) > 2), None)
            if at:
                out.append((float(at[1]), float(at[2])))
    return out


def _rot_candidates():
    """90°'nin katı 24 farklı duruş; her biri için en küçük açılı (rx, ry, rz) temsilcisi."""
    seen, out = set(), []
    angs = (0, 90, 180, 270)
    for rx in angs:
        for ry in angs:
            for rz in angs:
                key = tuple(round(v, 6) for row in _rotmat(rx, ry, rz) for v in row)
                if key not in seen:
                    seen.add(key)
                    out.append((rx, ry, rz))
    return out


def _rot_distance(a, b):
    """İki duruş arasındaki fark (0 = aynı): değişen eksen sayısı."""
    return sum(1 for x, y in zip(a, b) if (x - y) % 360)


def placement_metrics(pts, g, off, tht):
    """Verilen (döndürülmüş, kaydırılmış) model noktaları için ölçüler: bacak–pad sapması, gövde tabanı, alt nokta."""
    if not pts:
        return {}
    zmin = min(p[2] for p in pts)
    low = [(p[0], p[1]) for p in pts if p[2] <= zmin + (0.8 if tht else 0.15)]
    cl = _clusters(low)
    targets = _pad_centers(g, ("thru_hole",) if tht else ("smd",))
    errs = [min((math.hypot(t[0] - c[0], t[1] - c[1]) for c in cl), default=1e9) for t in targets]
    m = {"zmin": zmin, "pads": len(targets), "matched": sum(1 for e in errs if e <= 0.3),
         "pin_err": max((e for e in errs if e <= 0.3), default=None), "body_bottom": zmin}
    if tht and cl:
        pins = [c for c in cl if c[4] - c[2] <= 2.0 and c[5] - c[3] <= 2.0]
        body = [p[2] for p in pts if not any(c[2] - 0.3 <= p[0] <= c[4] + 0.3 and c[3] - 0.3 <= p[1] <= c[5] + 0.3
                                             for c in pins)]
        m["body_bottom"] = min(body) if body else zmin
    return m


def propose_placement(shapes, g, model):
    """Modelin footprint'e oturması için döndürme ve kaydırma önerir.
    THT: 24 duruş denenir; bacak uçları (en alttaki ince kümeler) delikli pad merkezlerine oturan ve gelen
    duruşa en yakın olan seçilir; gövde tabanı z = 0'a. SMD: gelen duruş korunur; alttaki uç/bacak kümeleri pad'lere
    tam oturuyorsa X/Y buna göre, model alt noktası z = 0'a. Dönüş sözlüğü: rot, off (KiCad offset, mm), metrikler,
    notlar; 'changed' = gelen değerlerden belirgin farklı mı."""
    scale, rot0, off0 = _model_xf(model)
    pts = [p for s in shapes for p in s]
    step = max(1, len(pts) // 20000)                        # çok büyük modellerde hız için seyrekleştir
    pts = pts[::step]
    tht = bool(_pad_centers(g, ("thru_hole",)))
    notes = []

    def score_rot(rot):
        P = xf_points(pts, rot, (0, 0, 0), scale)
        zmin = min(p[2] for p in P)
        if tht:
            low = [(p[0], p[1]) for p in P if p[2] <= zmin + 0.8]
            cl = [c for c in _clusters(low) if c[4] - c[2] <= 2.0 and c[5] - c[3] <= 2.0]
            targets = _pad_centers(g, ("thru_hole",))
        else:
            low = [(p[0], p[1]) for p in P if p[2] <= zmin + 0.15]
            cl = _clusters(low)
            targets = _pad_centers(g, ("smd",))
        n, err, tx, ty = _register(targets, cl) if (targets and cl) else (0, 1e9, 0.0, 0.0)
        ok = 1
        if tht and cl:                                       # bacaklar gövdenin altından en az 0,5 mm çıkmalı
            body = [p[2] for p in P if not any(c[2] - 0.3 <= p[0] <= c[4] + 0.3 and c[3] - 0.3 <= p[1] <= c[5] + 0.3
                                               for c in cl)]
            ok = int(bool(body) and min(body) - zmin >= 0.5)
        return P, zmin, n * ok, len(targets), err, tx, ty
    cands = _rot_candidates() if tht else [rot0]
    results = []
    for rot in cands:
        P, zmin, n, nt, err, tx, ty = score_rot(rot)
        results.append((n, -_rot_distance(rot, rot0), -err, rot, P, zmin, nt, tx, ty))
    results.sort(key=lambda r: (r[0], r[1], r[2]), reverse=True)
    n, _, nerr, rot, P, zmin, nt, tx, ty = results[0]
    full = nt and n == nt
    if not full:
        if tht:
            notes.append(f"Bacaklar delikli pad'lere tam oturtulamadı ({n}/{nt}); duruş ve X/Y gelen hâliyle bırakıldı.")
            rot = rot0
            P = xf_points(pts, rot, (0, 0, 0), scale)
            zmin = min(p[2] for p in P)
        tx = ty = None
    if not tht:
        # SMD: alt yüzeydeki kümeler belirsiz olabilir; X/Y yalnız model pad+gövde merkezinden belirgin saparsa düzeltilir
        ref = _bunion(_bbox([q for pad in g["pads"] for q in pad]), _bbox(g["body"]))
        cur = _bbox([(p[0] + off0[0], p[1] - off0[1]) for p in P])
        if ref and cur:
            rw, rh = ref[2] - ref[0], ref[3] - ref[1]
            dx = (ref[0] + ref[2]) / 2 - (cur[0] + cur[2]) / 2
            dy = (ref[1] + ref[3]) / 2 - (cur[1] + cur[3]) / 2
            if abs(dx) > max(0.3, 0.15 * rw) or abs(dy) > max(0.3, 0.15 * rh):
                ok_reg = tx is not None and abs((cur[0] + cur[2]) / 2 - off0[0] + tx - (ref[0] + ref[2]) / 2) \
                    <= max(0.3, 0.15 * rw)
                if not ok_reg:                              # kümeler güvenilmez: model merkezi pad+gövde merkezine
                    tx = (ref[0] + ref[2]) / 2 - (cur[0] + cur[2]) / 2 + off0[0]
                    ty = (ref[1] + ref[3]) / 2 - (cur[1] + cur[3]) / 2 - off0[1]
                notes.append("3D model X/Y'de pad ve gövdeden kaymıştı; ortalandı.")
            else:
                tx = ty = None                              # hizalı: X/Y'ye dokunma
    # X/Y: eşleşme yoksa gelen kaydırma korunur
    if tx is None:
        ox, oy = off0[0], off0[1]
        P2 = xf_points(pts, rot, (ox, oy, 0), scale)
    else:
        ox, oy = tx, -ty                                    # footprint +y = 3D −y
        P2 = [(p[0] + tx, p[1] + ty, p[2]) for p in P]
    m = placement_metrics(P2, g, (ox, oy, 0), tht)
    oz = -(m["body_bottom"] if tht else m["zmin"])          # THT: gövde tabanı, SMD: alt nokta z = 0
    if abs(oz - off0[2]) <= 0.05 and not (tht and full):
        oz = off0[2]                                        # küçük farkları değiştirme
    if tht and full and m["zmin"] + oz > -1.0:
        notes.append("Bacaklar kartın altına 1 mm'den az iniyor; model bacakları kısa olabilir.")
    if _rot_distance(rot, rot0) == 0:
        rot = rot0                                          # aynı duruş: gelen yazımı koru (−180 = 180)
    off = (round(ox, 4) + 0.0, round(oy, 4) + 0.0, round(oz, 4) + 0.0)   # + 0.0: eksi sıfır yazılmasın
    rot = tuple(float(r) + 0.0 for r in rot)
    changed = _rot_distance(rot, rot0) != 0 or any(abs(a - b) > 0.05 for a, b in zip(off, off0))
    return {"rot": rot, "off": off, "rot0": tuple(float(r) for r in rot0), "off0": tuple(off0), "scale": scale,
            "tht": tht, "matched": n, "pads": nt, "changed": changed, "notes": notes}


def _f2(v):
    """İki ondalık; −0,00 yerine 0,00."""
    return "0.00" if abs(v) < 0.005 else f"{v:.2f}"

def _hull2(pts):
    """2B dışbükey örtü (monotone chain). Dönüş: nokta listesi."""
    pts = sorted(set((round(p[0], 4), round(p[1], 4)) for p in pts))
    if len(pts) < 3:
        return pts

    def cross(o, a, b):
        return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])
    lo, hi = [], []
    for p in pts:
        while len(lo) >= 2 and cross(lo[-2], lo[-1], p) <= 0:
            lo.pop()
        lo.append(p)
    for p in reversed(pts):
        while len(hi) >= 2 and cross(hi[-2], hi[-1], p) <= 0:
            hi.pop()
        hi.append(p)
    return lo[:-1] + hi[:-1]

def set_model_xf(text, off, rot):
    """İlk (model ...) düğümünün kaydırma ve döndürmesini yazar. Kaydırma her zaman '(offset (xyz ...))' mm
    olarak yazılır (KiCad 5'in '(at ...)' inç etiketi de okunur ama yazılmaz)."""
    root = parse_sexpr(text)
    model = next((c for c in root if is_node(c, "model")), None)
    if model is None:
        return text
    f = lambda v: f"{v:.4f}".rstrip("0").rstrip(".") if abs(v) > 1e-9 else "0"     # noqa: E731
    new_off = f"(offset (xyz {f(off[0])} {f(off[1])} {f(off[2])}))"
    new_rot = f"(rotate (xyz {f(rot[0])} {f(rot[1])} {f(rot[2])}))"
    edits = []
    o = next((c for c in model if is_node(c, "offset") or is_node(c, "at")), None)
    r = next((c for c in model if is_node(c, "rotate")), None)
    if o is not None:
        edits.append((o.start, o.end + 1, new_off))
    if r is not None:
        edits.append((r.start, r.end + 1, new_rot))
    add = " ".join(x for x, n in ((new_off, o), (new_rot, r)) if n is None)
    if add:
        edits.append((model.end, model.end, " " + add + " "))
    for a, b, s in sorted(edits, key=lambda e: -e[0]):
        text = text[:a] + s + text[b:]
    parse_sexpr(text)
    return text


# ---------------------------------------------------------------------------
# Footprint pad imzası ve kütüphanedekilerle karşılaştırma (V7.9)
# ---------------------------------------------------------------------------
def pad_signature(text):
    """[(numara, tür, x, y, genişlik, yükseklik, delik)] — pad merkezlerinin ortası (0, 0) olacak şekilde."""
    root = parse_sexpr(text)
    pads = []
    for p in root:
        if not (is_node(p, "pad") and len(p) > 2):
            continue
        at = next((x for x in p if is_node(x, "at") and len(x) > 2), None)
        size = next((x for x in p if is_node(x, "size") and len(x) > 2), None)
        if not at or not size:
            continue
        rot = float(at[3]) if len(at) > 3 else 0.0
        w, h = float(size[1]), float(size[2])
        if rot % 180 == 90:
            w, h = h, w
        elif rot % 90:
            b = _bbox([_rot(q, rot) for q in ((-w / 2, -h / 2), (w / 2, -h / 2), (w / 2, h / 2), (-w / 2, h / 2))])
            w, h = b[2] - b[0], b[3] - b[1]
        dr = next((x for x in p if is_node(x, "drill") and len(x) > 1), None)
        try:
            drill = float(dr[2] if str(dr[1]) == "oval" else dr[1]) if dr is not None else 0.0
        except (ValueError, IndexError):
            drill = 0.0
        pads.append((str(p[1]), str(p[2]), float(at[1]), float(at[2]), w, h, drill))
    if pads:
        b = _bbox([(q[2], q[3]) for q in pads])
        cx, cy = (b[0] + b[2]) / 2, (b[1] + b[3]) / 2
        pads = [(n, t, x - cx, y - cy, w, h, d) for n, t, x, y, w, h, d in pads]
    return pads


def compare_signatures(a, b, tol=0.25, max_size=0.35):
    """İki pad imzasını karşılaştırır (b, 0/90/180/270° döndürülerek). Aynı: pad merkezleri ≤ 0,1 mm, ölçü farkı ≤ %10,
    delik farkı ≤ 0,05 mm. Benzer (ör. farklı yoğunluk seviyesi): merkezler ≤ 0,25 mm, ölçü farkı ≤ %35 (0603 ile 0805
    bu yüzden eşleşmez). Dönüş: None ya da {"kind": 'aynı' | 'benzer' | 'numara farklı', "rot": derece,
    "size": en büyük pad ölçüsü farkı (%), "pos": en büyük merkez farkı (mm), "drill": mm}."""
    if len(a) != len(b) or not a:
        return None
    best = None
    for k in range(4):
        bb = []
        for n, t, x, y, w, h, d in b:
            for _ in range(k):                               # 90° döndür
                x, y, w, h = y, -x, h, w
            bb.append((n, t, x, y, w, h, d))
        for use_num in (True, False):
            used, diff, ddiff, pos, ok = set(), 0.0, 0.0, 0.0, True
            for n, t, x, y, w, h, d in a:
                js = [j for j, q in enumerate(bb) if j not in used and q[1] == t and (q[0] == n or not use_num)
                      and math.hypot(q[2] - x, q[3] - y) <= tol]
                if not js:
                    ok = False
                    break
                j = min(js, key=lambda j: math.hypot(bb[j][2] - x, bb[j][3] - y))
                used.add(j)
                q = bb[j]
                pos = max(pos, math.hypot(q[2] - x, q[3] - y))
                diff = max(diff, abs(q[4] - w) / max(w, 1e-6), abs(q[5] - h) / max(h, 1e-6))
                ddiff = max(ddiff, abs(q[6] - d))
            if ok and diff <= max_size:
                if not use_num:
                    kind = "numara farklı"
                elif pos <= 0.1 and diff <= 0.10 and ddiff <= 0.05:
                    kind = "aynı"
                else:
                    kind = "benzer"
                cand = {"kind": kind, "rot": k * 90, "size": round(diff * 100), "pos": round(pos, 2),
                        "drill": round(ddiff, 2)}
                rank = (("aynı", "benzer", "numara farklı").index(kind), k != 0, pos)
                if best is None or rank < best[0]:
                    best = (rank, cand)
                break
    return best[1] if best else None

def _cut_spans(text, nodes):
    """Düğümleri metinden siler; düğüm satırda yalnızsa satırı da siler."""
    for n in sorted(nodes, key=lambda x: -x.start):
        a, b = n.start, n.end + 1
        ls = text.rfind("\n", 0, a) + 1
        le = text.find("\n", b)
        le = len(text) if le < 0 else le
        if not text[ls:a].strip() and not text[b:le].strip():
            a, b = ls, min(le + 1, len(text))
        text = text[:a] + text[b:]
    return text


# ---------------------------------------------------------------------------
# Gövde (3D) ölçüsü karşılaştırması ve footprint kopyası (V7.10)
# ---------------------------------------------------------------------------
def model_points(path):
    """3D modelin noktaları (mm, modelin kendi koordinatı): aynı adlı .wrl varsa şekil noktaları,
    yoksa STEP sınır kutusunun 8 köşesi (OpenCascade kuruluysa). Bulunamazsa []."""
    if not path:
        return []
    stem = os.path.splitext(path)[0]
    for w in (stem + ".wrl", stem + ".WRL", path if path.lower().endswith(".wrl") else ""):
        if w and os.path.exists(w):
            try:
                return [p for s in wrl_shapes(w) for p in s]
            except Exception:  # noqa
                pass
    b = model_bbox3(path)
    if not b:
        return []
    return [(x, y, z) for x in (b[0], b[3]) for y in (b[1], b[4]) for z in (b[2], b[5])]


def body_dims(pts, rot, off, scale=(1.0, 1.0, 1.0)):
    """Footprint düzlemine taşınmış modelin ölçüsü: (genişlik X, uzunluk Y, kartın üstündeki yükseklik)."""
    if not pts:
        return None
    P = xf_points(pts, rot, off, scale)
    xs, ys, zs = [p[0] for p in P], [p[1] for p in P], [p[2] for p in P]
    return (max(xs) - min(xs), max(ys) - min(ys), max(zs))


def same_body(a, b, rot=0):
    """Gövde ölçüleri aynı mı (±0,2 mm ya da %3). rot: footprint'ler arası 90/270° fark varsa X–Y yer değiştirir."""
    if not a or not b:
        return None
    if rot % 180 == 90:
        b = (b[1], b[0], b[2])
    return all(abs(x - y) <= max(0.2, 0.03 * max(x, y)) for x, y in zip(a, b))


def part_body_ref(params):
    """Digi-Key parametrelerinden gövde: 'Size / Dimension' (ör. 0.394" Dia (10.00mm) ya da (6.60mm x 6.60mm)) ve
    'Height - Seated (Max)' (ör. 0.866" (22.00mm)). Dönüş: (en, boy, en büyük yükseklik) — bilinmeyen None; hiçbiri yoksa None."""
    p = params or {}
    size = [float(x) for x in re.findall(r"(\d+(?:\.\d+)?)\s*mm", str(p.get("Size / Dimension", "")))]
    hmax = [float(x) for x in re.findall(r"(\d+(?:\.\d+)?)\s*mm", str(p.get("Height - Seated (Max)", "")))]
    w = l = None
    if size:
        w, l = (size[0], size[0]) if ("Dia" in str(p.get("Size / Dimension")) or len(size) == 1) else size[:2]
    h = hmax[0] if hmax else None
    return (w, l, h) if (w or h) else None


def body_fits(cand, ref, ref_is_max=False, rot=0):
    """Kütüphanedeki modelin gövdesi parçaya uyuyor mu. X–Y: her kenar ±1,5 mm ya da %15 (kılıf/tolerans payı; yatay
    duran gövde elenir). Yükseklik: referans Digi-Key en büyük yükseklikse en büyük −3 mm … +0,5 mm (16 mm'lik gövde
    22 mm'lik yerine geçmez), referans model yüksekliğiyse ±1 mm ya da %8. Dönüş: True / False / None (bilinmiyor)."""
    if not cand or not ref:
        return None
    cw, cl, ch = cand
    if rot % 180 == 90:
        cw, cl = cl, cw
    rw, rl, rh = ref
    if rw and rl:
        a, b = sorted((cw, cl)), sorted((rw, rl))
        if any(abs(x - y) > max(1.5, 0.15 * y) for x, y in zip(a, b)):
            return False
    if rh:
        if ref_is_max:
            if not (rh - 3.0 <= ch <= rh + 0.5):
                return False
        elif abs(ch - rh) > max(1.0, 0.08 * rh):
            return False
    return True


def dims_text(d):
    return "?" if not d else f"{d[0]:.1f} × {d[1]:.1f} × {d[2]:.1f} mm"


def _pad_center(text):
    pads = []
    for p in parse_sexpr(text):
        if is_node(p, "pad") and len(p) > 2:
            at = next((x for x in p if is_node(x, "at") and len(x) > 2), None)
            if at:
                pads.append((float(at[1]), float(at[2])))
    b = _bbox(pads)
    return ((b[0] + b[2]) / 2, (b[1] + b[3]) / 2) if b else (0.0, 0.0)


def make_variant(lib_text, new_name, dl_text, model_ref, rot, off):
    """Kütüphanedeki footprint'in kopyası: ad yeni, 3D model indirilen parçanınki. Model, indirilen footprint'te bulunduğu
    yerden kütüphanedekinin pad düzenine taşınır (pad merkezleri ortası + 0/90/180/270° fark, pad numaralarına göre)."""
    sa, sb = pad_signature(dl_text), pad_signature(lib_text)
    extra = 0
    for e in (0, 90, 180, 270):                             # indirilen pad'ler e° döndürülünce kütüphanedekine oturuyor mu
        R = _rotmat(0, 0, e)
        ok = True
        for n, t, x, y, *_ in sa:
            X, Y = R[0][0] * x + R[0][1] * -y, -(R[1][0] * x + R[1][1] * -y)
            if not any(q[0] == n and math.hypot(q[2] - X, q[3] - Y) <= 0.25 for q in sb):
                ok = False
                break
        if ok:
            extra = e
            break
    cd, cl = _pad_center(dl_text), _pad_center(lib_text)
    R = _rotmat(0, 0, extra)
    ox, oy = off[0] - cd[0], off[1] + cd[1]                 # 3D koordinatı (y yukarı)
    nx, ny = R[0][0] * ox + R[0][1] * oy, R[1][0] * ox + R[1][1] * oy
    new_off = (nx + cl[0], ny - cl[1], off[2])
    new_rot = (rot[0], rot[1], (rot[2] + extra + 180) % 360 - 180)
    text = re.sub(r'^\((module|footprint)\s+"?[^"\s]+"?', lambda m: f'({m.group(1)} "{new_name}"', lib_text, count=1)
    root = parse_sexpr(text)
    for mnode in sorted([c for c in root if is_node(c, "model")], key=lambda c: -c.start):
        text = _cut_spans(text, [mnode])
        root = parse_sexpr(text)
    end = text.rstrip().rfind(")")
    text = text[:end].rstrip() + f'\n  (model "{model_ref}" (offset (xyz 0 0 0)) (scale (xyz 1 1 1)) (rotate (xyz 0 0 0)))\n' \
        + text[end:]
    text = set_model_xf(text, new_off, new_rot)
    parse_sexpr(text)
    return text

def apply_courtyard(text, r, density=None, attr=True):
    """analyze_courtyard sonucunu footprint metnine uygular: density ('seyrek' | 'orta' | 'siki') verilirse eski
    F.CrtYd şekilleri silinir, o yoğunluğun önerisi kapalı çizgi olarak eklenir; attr düzeltilir.
    Dosya biçimi korunur (KiCad 5 'module' / KiCad 6+ 'footprint')."""
    g = r["geo"]
    old5 = str(g["root"][0]) == "module"
    prop = r["props"].get(density) if density else None
    attr = attr and r.get("attr_new")
    cut = list(g["crt_nodes"]) if prop else []
    if attr and g["attr_node"] is not None:
        cut.append(g["attr_node"])
    text = _cut_spans(text, cut)
    if attr:
        line = f"  (attr {r['attr_new']})\n"
        lay = next((c for c in parse_sexpr(text) if is_node(c, "layer")), None)   # kök (layer ...) satırından sonra
        nl = text.find("\n", lay.end if lay is not None else 0) + 1
        text = text[:nl] + line + text[nl:]
    if prop:
        pts = prop["pts"]
        f = lambda v: f"{v:.2f}".rstrip("0").rstrip(".")           # noqa: E731
        if old5:
            tail = f"(layer F.CrtYd) (width {CRT_WIDTH})"
        else:
            tail = f'(stroke (width {CRT_WIDTH}) (type solid)) (layer "F.CrtYd")'
        lines = "".join(f"  (fp_line (start {f(a[0])} {f(a[1])}) (end {f(b[0])} {f(b[1])}) {tail})\n"
                        for a, b in zip(pts, pts[1:] + pts[:1]))
        end = text.rstrip().rfind(")")
        text = text[:end].rstrip() + "\n" + lines + text[end:]
    parse_sexpr(text)                     # yapı sağlam mı
    return text

def draw_courtyard(cv, r, W, H, sel=None, pad=16, fit=None):
    """analyze_courtyard sonucunu tk.Canvas'a çizer (footprint koordinatı, y aşağı). sel: gösterilecek öneri.
    fit: çizim alanına sığdırılacak kutu (verilmezse içerikten hesaplanır; iki çizimi aynı ölçekte göstermek için)."""
    g = r["geo"]
    prop = r.get("props", {}).get(sel) if sel else None
    boxes = [r.get("old"), r.get("pads_bb"), r.get("body_bb"), prop["bbox"] if prop else None,
             r["props"]["seyrek"]["bbox"] if "seyrek" in r.get("props", {}) else None,
             r["model_bb"] if r.get("model_bb") else None]
    bb = fit or _bunion(*boxes)
    if not bb:
        cv.create_text(W / 2, H / 2, text=tr("Çizilecek bir şey yok"))
        return
    sc = min((W - 2 * pad) / max(bb[2] - bb[0], 1e-3), (H - 2 * pad) / max(bb[3] - bb[1], 1e-3))
    ox = pad + ((W - 2 * pad) - (bb[2] - bb[0]) * sc) / 2 - bb[0] * sc
    oy = pad + ((H - 2 * pad) - (bb[3] - bb[1]) * sc) / 2 - bb[1] * sc
    P = lambda p: (ox + p[0] * sc, oy + p[1] * sc)              # noqa: E731
    for pts in g["pads"]:
        cv.create_polygon(*[c for p in pts[:4] for c in P(p)], fill="#c8c8c8", outline="#888888")
    col = {"body": "#3b6fb6", "silk": "#c9a400", "crt": "#d03030"}
    for cls, kind, pts, closed in g["shapes"]:
        if kind == "oval" and len(pts) == 2:
            cv.create_oval(*P(pts[0]), *P(pts[1]), outline=col[cls], width=2 if cls == "crt" else 1)
        elif len(pts) > 1:
            q = [c for p in (pts + [pts[0]] if closed else pts) for c in P(p)]
            cv.create_line(*q, fill=col[cls], width=2 if cls == "crt" else 1)
    if r.get("model_bb"):
        b = r["model_bb"]
        cv.create_rectangle(*P((b[0], b[1])), *P((b[2], b[3])),
                            outline="#e08000" if r["model_ok"] else "#999999", dash=(4, 3))
    if prop:
        q = [c for p in prop["pts"] + prop["pts"][:1] for c in P(p)]
        cv.create_line(*q, fill="#1a9a3a", width=2)
    cv.create_oval(*P((-0.15, -0.15)), *P((0.15, 0.15)), outline="#444444")      # orijin
    return P

def free_name(folder, stem, ext, suffix):
    """Klasörde olmayan ad: stem_suffix, gerekirse stem_suffix_2 ..."""
    base = f"{stem}_{suffix}" if suffix else stem
    name, i = base, 2
    while os.path.exists(os.path.join(folder, name + ext)):
        name, i = f"{base}_{i}", i + 1
    return name


def library_symbol_names(path):
    """Kütüphanedeki sembol adları (dosya yoksa boş küme)."""
    if not path or not os.path.exists(path):
        return set()
    with open(path, encoding="utf-8") as f:
        return {str(s[1]) for s in top_symbols(parse_sexpr(f.read()))}


def list_gfx_symbols(path):
    with open(path, encoding="utf-8") as f:
        root = parse_sexpr(f.read())
    return [str(s[1]) for s in top_symbols(root) if not any(is_node(c, "extends") for c in s)]


def load_gfx(path, sym_name, label=None):
    with open(path, encoding="utf-8") as f:
        root = parse_sexpr(f.read())
    for s in top_symbols(root):
        if str(s[1]) == sym_name:
            return gfx_from_symbol(s, label or f"Dosyadan: {os.path.basename(path)} → {sym_name}")
    raise ValueError(f"'{sym_name}' sembolü dosyada bulunamadı.")


def sanitize_name(name):
    name = (name or "").replace(":", "-").replace("\n", " ").strip()
    return name


def build_symbol_node(name, values, gfx):
    """Şablonun yapısını aynen kopyalar; sadece değerleri ve çizimi değiştirir."""
    sym = SList(["symbol", QStr(name)])
    subs_done = False
    for child in TEMPLATE_SYM[2:]:
        if is_node(child, "property"):
            new = SList(child)
            new[2] = QStr(values.get(str(child[1]), ""))
            sym.append(new)
        elif is_node(child, "pin_numbers") or is_node(child, "pin_names"):
            repl = gfx.get(child[0])
            if repl is not None:
                sym.append(repl)
        elif is_node(child, "symbol"):
            if not subs_done:
                for sub in gfx["subs"]:
                    old = str(sub[1])
                    m = re.search(r"_(\d+_\d+)$", old)
                    suffix = m.group(1) if m else "0_1"
                    sym.append(SList([sub[0], QStr(f"{name}_{suffix}")] + list(sub[2:])))
                subs_done = True
        else:
            sym.append(child)
    return sym


def save_to_library(path, name, values, gfx, ask_overwrite):
    """Kütüphaneye ekler. Dönüş: 'yeni', 'eklendi', 'güncellendi' veya None (iptal)."""
    name = sanitize_name(name)
    sym = build_symbol_node(name, values, gfx)
    if not os.path.exists(path):
        root = SList([c for c in TEMPLATE_ROOT if not is_node(c, "symbol")] + [sym])
        with open(path, "w", encoding="utf-8", newline="\n") as f:
            f.write(fmt(root, 0) + "\n")
        return "yeni"

    with open(path, encoding="utf-8") as f:
        text = f.read()
    root = parse_sexpr(text)
    if not root or root[0] != "kicad_symbol_lib":
        raise ValueError("Seçilen dosya bir KiCad sembol kütüphanesi değil.")
    sym_text = fmt(sym, 1)
    existing = [s for s in top_symbols(root) if str(s[1]) == name]
    if existing:
        if not ask_overwrite():
            return None
        s = existing[0]
        new_text = text[:s.start] + sym_text + text[s.end + 1:]
        result = "güncellendi"
    else:
        before = text[:root.end].rstrip()
        new_text = before + "\n\t" + sym_text + "\n" + text[root.end:]
        result = "eklendi"
    parse_sexpr(new_text)  # yazmadan önce yapının sağlam olduğunu kontrol et
    shutil.copy2(path, path + ".bak")
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(new_text)
    return result


# ---------------------------------------------------------------------------
# API
# ---------------------------------------------------------------------------
class ApiError(Exception):
    pass


class SearchCancelled(Exception):
    """Kullanıcı, hassas parça seçimi penceresini iptal etti."""
    pass


class Api:
    MOUSER_URL = "https://api.mouser.com/api/v1.0/search/partnumber"
    DK_TOKEN_URL = "https://api.digikey.com/v1/oauth2/token"
    DK_BASE = "https://api.digikey.com/products/v4/search"

    FARNELL_URL = "https://api.element14.com/catalog/products"

    # LCSC: anahtar gerekmez, LCSC'nin web arayüzünün kullandığı genel uç noktalar.
    LCSC_DETAIL_URL = "https://wmsc.lcsc.com/ftps/wm/product/detail"
    LCSC_SEARCH_URL = "https://wmsc.lcsc.com/ftps/wm/search/v3/global"
    LCSC_HEADERS = {
        "User-Agent": ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                       "(KHTML, like Gecko) Chrome/131.0 Safari/537.36"),
        "Accept": "application/json, text/plain, */*",
        "Accept-Language": "en-US,en;q=0.9",
        "Content-Type": "application/json",
        "Origin": "https://www.lcsc.com",
        "Referer": "https://www.lcsc.com/",
    }

    MOUSER_GAP = 2.0   # Mouser: dakikada en fazla 30 istek
    DK_GAP = 0.5       # Digi-Key: dakikada en fazla 120 istek
    FARNELL_GAP = 0.25  # Farnell: saniyede en fazla 5 istek (hesabındaki plan)
    LCSC_GAP = 0.5      # LCSC: belgelenmiş sınır yok; nazik bir aralık

    def __init__(self, cfg):
        self.cfg = cfg
        self._tok = None
        self._tok_exp = 0
        self._lock = threading.Lock()
        self._last = {"mouser": 0.0, "dk": 0.0, "farnell": 0.0, "lcsc": 0.0}
        self._local = threading.local()

    @property
    def http(self):
        """İş parçacığı başına bir oturum: bağlantı (TLS) her sorguda yeniden kurulmaz."""
        s = getattr(self._local, "s", None)
        if s is None:
            s = self._local.s = requests.Session()
        return s

    def _throttle(self, which, gap):
        """İki istek arasında en az 'gap' saniye bırakır (hız sınırı)."""
        with self._lock:
            wait = self._last[which] + gap - time.time()
            if wait > 0:
                time.sleep(wait)
            self._last[which] = time.time()

    def mouser_ok(self):
        return bool(self.cfg.get("mouser_key"))

    def dk_ok(self):
        return bool(self.cfg.get("dk_id") and self.cfg.get("dk_secret"))

    def farnell_ok(self):
        return bool(self.cfg.get("farnell_key"))

    def lcsc_ok(self):
        """LCSC anahtarsız çalışır; yalnızca ayarlardan kapatılabilir."""
        return bool(self.cfg.get("lcsc_enabled", True))

    def lcsc_detail(self, code):
        """LCSC ürün ayrıntısı. code: 'C25804' gibi LCSC numarası.
        Ürün yoksa None döner."""
        if not self.lcsc_ok():
            return None
        self._throttle("lcsc", self.LCSC_GAP)
        r = self.http.get(self.LCSC_DETAIL_URL, params={"productCode": code},
                          headers=self.LCSC_HEADERS, timeout=30)
        if r.status_code != 200:
            raise ApiError(f"LCSC HTTP {r.status_code}: {r.text[:200]}")
        try:
            d = r.json()
        except ValueError:
            raise ApiError("LCSC: JSON olmayan yanıt (bot koruması olabilir).")
        if d.get("code") != 200:
            if d.get("code") == 404:
                return None
            raise ApiError(f"LCSC: {d.get('msg') or d.get('code')}")
        return d.get("result")

    def lcsc_search(self, term):
        """LCSC'de anahtar kelime/üretici no araması. Ürün listesi döner."""
        if not self.lcsc_ok():
            return []
        body = {"keyword": term, "secondKeyword": "", "brandIdList": [],
                "catalogIdList": [], "isStock": False, "isAsianBrand": False,
                "isDeals": False, "isEnvironment": False}
        self._throttle("lcsc", self.LCSC_GAP)
        r = self.http.post(self.LCSC_SEARCH_URL, json=body,
                           headers=self.LCSC_HEADERS, timeout=30)
        if r.status_code != 200:
            raise ApiError(f"LCSC HTTP {r.status_code}: {r.text[:200]}")
        try:
            d = r.json()
        except ValueError:
            raise ApiError("LCSC: JSON olmayan yanıt (bot koruması olabilir).")
        if d.get("code") != 200:
            raise ApiError(f"LCSC: {d.get('msg') or d.get('code')}")
        rr = d.get("result") or {}
        found = list(rr.get("exactMatchResult") or [])
        found += list((rr.get("productSearchResultVO") or {}).get("productList") or [])
        seen, out = set(), []
        for p in found:
            key = clean(p.get("productCode"))
            if key and key not in seen:
                seen.add(key)
                out.append(p)
        return out

    def farnell_search(self, term):
        """term: 'manuPartNum:XXX' (üretici no) veya 'id:1234567' (Farnell no).
        Ürün listesi döner (stok bilgisiyle)."""
        store = self.cfg.get("farnell_store") or "de.farnell.com"
        params = {"term": term, "storeInfo.id": store,
                  "resultsSettings.offset": 0, "resultsSettings.numberOfResults": 10,
                  "resultsSettings.responseGroup": "large",
                  "callInfo.responseDataFormat": "JSON", "callInfo.omitXmlSchema": "true",
                  "callInfo.apiKey": self.cfg["farnell_key"]}
        self._throttle("farnell", self.FARNELL_GAP)
        r = self.http.get(self.FARNELL_URL, params=params, timeout=30)
        if r.status_code != 200:
            raise ApiError(f"Farnell HTTP {r.status_code}: {r.text[:200]}")
        d = r.json()
        if d.get("Fault") or d.get("fault"):
            raise ApiError("Farnell: " + str(d.get("Fault") or d.get("fault"))[:200])
        # sarmalayıcı adı arama türüne göre değişir (keywordSearchReturn,
        # manufacturerPartNumberSearchReturn, premierFarnellPartNumberReturn)
        for v in d.values():
            if isinstance(v, dict) and "products" in v:
                prods = v.get("products") or []
                for pr in prods:
                    if isinstance(pr, dict):
                        pr["_store"] = store
                return prods
        return []

    def reset(self):
        self._tok = None

    def mouser_search(self, pn):
        body = {"SearchByPartRequest": {"mouserPartNumber": pn, "partSearchOptions": "None"}}
        self._throttle("mouser", self.MOUSER_GAP)
        r = self.http.post(self.MOUSER_URL, params={"apiKey": self.cfg["mouser_key"]},
                          json=body, timeout=30)
        if r.status_code != 200:
            raise ApiError(f"Mouser HTTP {r.status_code}: {r.text[:200]}")
        d = r.json()
        errs = d.get("Errors") or []
        if errs:
            raise ApiError("Mouser: " + "; ".join(str(e.get("Message", e)) for e in errs))
        return (d.get("SearchResults") or {}).get("Parts") or []

    def _dk_headers(self):
        if not self._tok or time.time() > self._tok_exp - 30:
            r = self.http.post(self.DK_TOKEN_URL, data={
                "client_id": self.cfg["dk_id"],
                "client_secret": self.cfg["dk_secret"],
                "grant_type": "client_credentials",
            }, timeout=30)
            if r.status_code != 200:
                raise ApiError(f"Digi-Key token alınamadı (HTTP {r.status_code}): {r.text[:200]}")
            j = r.json()
            self._tok = j["access_token"]
            self._tok_exp = time.time() + int(j.get("expires_in", 600))
        return {
            "Authorization": "Bearer " + self._tok,
            "X-DIGIKEY-Client-Id": self.cfg["dk_id"],
            "Content-Type": "application/json",
            # Site ve para birimi Ayarlar'dan (stok, fiyat ve ürün sayfası bu siteye göre)
            "X-DIGIKEY-Locale-Site": self.cfg.get("dk_site") or "DE",
            "X-DIGIKEY-Locale-Currency": self.cfg.get("currency") or "EUR",
            "X-DIGIKEY-Locale-Language": "en",
        }

    def dk_details(self, pn):
        url = f"{self.DK_BASE}/{quote(pn, safe='')}/productdetails"
        headers = self._dk_headers()
        self._throttle("dk", self.DK_GAP)
        r = self.http.get(url, headers=headers, timeout=30)
        if r.status_code == 404:
            return None
        if r.status_code != 200:
            raise ApiError(f"Digi-Key HTTP {r.status_code}: {r.text[:200]}")
        d = r.json()
        if d.get("Product"):
            return d["Product"]
        prods = d.get("Products") or []
        return prods[0] if prods else None

    def dk_keyword(self, kw):
        headers = self._dk_headers()
        body = {"Keywords": kw, "Limit": 10,
                "FilterOptionsRequest": {"MarketPlaceFilter": "ExcludeMarketPlace"}}
        self._throttle("dk", self.DK_GAP)
        r = self.http.post(f"{self.DK_BASE}/keyword", headers=headers, json=body, timeout=30)
        if r.status_code == 400:      # filtre kabul edilmezse filtresiz tekrar dene
            body.pop("FilterOptionsRequest")
            self._throttle("dk", self.DK_GAP)
            r = self.http.post(f"{self.DK_BASE}/keyword", headers=headers, json=body, timeout=30)
        if r.status_code != 200:
            raise ApiError(f"Digi-Key HTTP {r.status_code}: {r.text[:200]}")
        d = r.json()
        seen, out = set(), []
        for p in (d.get("ExactMatches") or []) + (d.get("Products") or []):
            if dk_is_marketplace(p):
                continue
            key = norm(p.get("ManufacturerProductNumber")) + "|" + dk_manufacturer(p)
            if key not in seen:
                seen.add(key)
                out.append(p)
        return out


    DK_PAGE = 50     # Digi-Key v4 KeywordSearch tek istekte en çok 50 ürün döndürür

    def dk_list(self, kw, offset=0):
        """Liste araması (V6.x): stoktaki ürünler, stoğa göre azalan, 50'lik sayfa.
        Bir sayfa = bir sorgu. Dönüş: (ürünler, toplam sayı, sıralamayı Digi-Key mi yaptı)."""
        headers = self._dk_headers()
        base = {"Keywords": kw, "Limit": self.DK_PAGE, "Offset": offset}
        filt = {"MarketPlaceFilter": "ExcludeMarketPlace", "MinimumQuantityAvailable": 1,
                "SearchOptions": ["InStock"]}
        sort = {"Field": "QuantityAvailable", "SortOrder": "Descending"}
        tries = [dict(base, FilterOptionsRequest=filt, SortOptions=sort),
                 dict(base, FilterOptionsRequest=filt),
                 dict(base)]
        r, used = None, 0
        for used, body in enumerate(tries):
            self._throttle("dk", self.DK_GAP)
            r = self.http.post(f"{self.DK_BASE}/keyword", headers=headers, json=body, timeout=30)
            if r.status_code != 400:    # 400: alan kabul edilmedi, daha sade dene
                break
        if r.status_code != 200:
            raise ApiError(f"Digi-Key HTTP {r.status_code}: {r.text[:200]}")
        d = r.json()
        seen, out = set(), []
        for p in (d.get("ExactMatches") or []) + (d.get("Products") or []):
            if dk_is_marketplace(p):
                continue
            key = norm(p.get("ManufacturerProductNumber")) + "|" + dk_manufacturer(p)
            if key not in seen:
                seen.add(key)
                out.append(p)
        qs = [p.get("QuantityAvailable") or 0 for p in out]
        if qs != sorted(qs, reverse=True):   # alan sessizce yok sayılmış olabilir
            used = used or 1
        if used:     # Digi-Key sıralamadı: yalnız yüklenen sayfa sıralanabilir
            out.sort(key=lambda p: -(p.get("QuantityAvailable") or 0))
        total = d.get("ProductsCount") or len(out)
        return out, total, used == 0, len(d.get("ExactMatches") or [])


def dk_open_url(kind, mpn, cfg=None):
    """Tarayıcıda arama adresi (TEST). Farnell çıkarıldı: bot koruması 403 veriyor."""
    q = quote(mpn, safe="")
    site = ((cfg or {}).get("mouser_site") or "www.mouser.de").strip("/ ")
    return {"mouser": f"https://{site}/c/?q={q}",
            "lcsc": f"https://www.lcsc.com/search?q={q}"}[kind]


# ---------------------------------------------------------------------------
# Arama ve alan doldurma
# ---------------------------------------------------------------------------
def norm(s):
    return re.sub(r"\s", "", str(s or "")).upper()


def clean(v):
    v = "" if v is None else str(v).strip()
    return "" if v.upper() == "N/A" else v


def dk_manufacturer(p):
    return clean((p.get("Manufacturer") or {}).get("Name"))


def dk_is_marketplace(p):
    """Marketplace ürünü mü? (Digi-Key'in değil, üçüncü bir satıcının stoğu.)
    Ürünün tüm ambalajları Marketplace işaretliyse True."""
    vs = p.get("ProductVariations") or []
    if p.get("MarketPlace") is True or p.get("Marketplace") is True:
        return True
    return bool(vs) and all(v.get("MarketPlace") is True or v.get("Marketplace") is True for v in vs)


def _dk_vars(p):
    """Marketplace olmayan ambalajlar (hepsi Marketplace ise hepsi)."""
    vs = p.get("ProductVariations") or []
    own = [v for v in vs if not (v.get("MarketPlace") is True or v.get("Marketplace") is True)]
    return own or vs


def dk_variation_numbers(p):
    return [clean(v.get("DigiKeyProductNumber")) for v in _dk_vars(p)
            if clean(v.get("DigiKeyProductNumber"))]


def mfr_match(a, b):
    wa = re.sub(r"[^a-z0-9]", "", (str(a or "").lower().split() or [""])[0])
    wb = re.sub(r"[^a-z0-9]", "", (str(b or "").lower().split() or [""])[0])
    return bool(wa and wb and (wa in wb or wb in wa))


# ---------------------------------------------------------------------------
# Ürün resimleri
# ---------------------------------------------------------------------------
HTTP_UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
           "(KHTML, like Gecko) Chrome/120.0 Safari/537.36")
FARNELL_LOCALE = {"de.farnell.com": "de_DE", "uk.farnell.com": "en_GB", "at.farnell.com": "de_AT",
                  "ch.farnell.com": "de_CH", "nl.farnell.com": "nl_NL", "fr.farnell.com": "fr_FR"}


class OptList(list):
    """Seçim penceresi seçenekleri; .images = her satırın resim adresi (yoksa None)."""
    images = None


def _abs_url(u):
    u = clean(u)
    if u.startswith("//"):
        u = "https:" + u
    return u if re.match(r"https?://", u, re.I) else ""


def part_image_urls(kind, p):
    """Bir distribütör kaydından (küçük, büyük) resim adresi. Yoksa ('', '')."""
    if not p:
        return "", ""
    if kind == "dk":
        u = _abs_url(p.get("PhotoUrl"))
        return u, u
    if kind == "mouser":
        u = _abs_url(p.get("ImagePath"))
        return u, u
    if kind == "farnell":
        img = p.get("image") or {}
        big, small = _abs_url(img.get("mainImageURL")), _abs_url(img.get("thumbNailImageURL"))
        base = clean(img.get("baseName"))
        if not big and base:      # Farnell'in tarifiyle adres kur
            store = clean(p.get("_store")) or "de.farnell.com"
            loc = "en_US" if clean(img.get("vrntPath")) == "nio/" else FARNELL_LOCALE.get(store, "en_GB")
            big = f"https://{store}/productimages/standard/{loc}/{base.lstrip('/')}"
        if not small and big:
            small = big.replace("/productimages/standard/", "/productimages/thumbnail/")
        return small or big, big or small
    if kind == "lcsc":
        imgs = [_abs_url(u) for u in (p.get("productImages") or [])]
        imgs = [u for u in imgs if u]
        big = imgs[0] if imgs else _abs_url(p.get("productImageUrlBig")
                                            or p.get("productImageUrl"))
        small = _abs_url(p.get("productImageUrl")) or big
        return small or big, big or small
    return "", ""


def best_image(res):
    """Gösterilecek resim: Digi-Key > LCSC > Mouser > Farnell. (küçük, büyük, kaynak)"""
    for k, name in (("dk", "Digi-Key"), ("lcsc", "LCSC"),
                    ("mouser", "Mouser"), ("farnell", "Farnell")):
        small, big = part_image_urls(k, (res or {}).get(k))
        if small or big:
            return small or big, big or small, name
    return "", "", ""


def mouser_orderable(p):
    """Mouser'ın sattığı kayıt mı? Satılmayan kayıtlarda Mouser numarası 'N/A' gelir."""
    return bool(clean(p.get("MouserPartNumber")))


def pick_mouser(parts, key, mfr_hint, choose, notes):
    if not parts:
        notes.append("Mouser: sonuç bulunamadı.")
        return None
    # Mouser'ın satmadığı (numarası N/A) kayıtları, satılan alternatif varsa ele
    sold = [p for p in parts if mouser_orderable(p)]
    if sold and len(sold) < len(parts):
        notes.append(f"Mouser: satılmayan (N/A) {len(parts) - len(sold)} kayıt elendi.")
        parts = sold
    elif not sold:
        notes.append("Mouser: bulunan kayıtların hiçbiri Mouser'da satılmıyor (numara N/A).")
    nk = norm(key)
    exact = [p for p in parts if nk in (norm(p.get("MouserPartNumber")),
                                        norm(p.get("ManufacturerPartNumber")))]
    cands = exact or parts
    if mfr_hint and len(cands) > 1:
        same = [p for p in cands if mfr_match(p.get("Manufacturer"), mfr_hint)]
        if len(same) == 1:
            return same[0]
        cands = same or cands
    if len(cands) == 1 and exact:
        return cands[0]
    cands = cands[:20]
    opts = OptList(" | ".join([clean(p.get("Manufacturer")), clean(p.get("ManufacturerPartNumber")),
                        clean(p.get("MouserPartNumber")) or "satılmıyor (N/A)",
                        f"stok {_to_int(p.get('AvailabilityInStock')):,}".replace(",", "."),
                        clean(p.get("Description"))])
            for p in cands)
    opts.images = [part_image_urls("mouser", p)[1] for p in cands]
    i = choose("Mouser: doğru parçayı seç", opts)
    if i is None:
        notes.append("Mouser: seçim yapılmadı.")
        return None
    return cands[i]


def pick_dk(prods, key, mfr_hint, choose, notes):
    if not prods:
        notes.append("Digi-Key: sonuç bulunamadı.")
        return None
    nk = norm(key)
    exact = [p for p in prods if norm(p.get("ManufacturerProductNumber")) == nk
             or nk in [norm(x) for x in dk_variation_numbers(p)]]
    if len(exact) > 1 and len({norm(p.get("ManufacturerProductNumber")) for p in exact}) == 1:
        if mfr_hint:
            same = [p for p in exact if mfr_match(dk_manufacturer(p), mfr_hint)]
            if len(same) >= 1:
                exact = same
        if len(exact) > 1:
            # Aynı parça farklı kayıtlarda: biri CT/Digi-Reel sunarken diğeri yalnızca
            # yüksek asgari adetli tam makara olabilir. Digi-Reel > Cut Tape > ilk çıkan.
            def rank(p):
                packs = [clean((v.get("PackageType") or {}).get("Name")).lower()
                         for v in _dk_vars(p)]
                return (0 if any(x.startswith("digi-reel") for x in packs) else
                        1 if any(x.startswith("cut tape") for x in packs) else 2)
            best = min(exact, key=rank)     # eşitlikte ilk çıkan kalır
            why = {0: "Digi-Reel sunan", 1: "Cut Tape sunan", 2: "ilk çıkan"}[rank(best)]
            notes.append(f"Digi-Key: aynı üretici no {len(exact)} kayıtta "
                         f"({', '.join(dk_manufacturer(p) for p in exact)}); {why} kayıt "
                         f"({dk_manufacturer(best)}) seçildi.")
            return best
        return exact[0]
    cands = exact or prods
    if mfr_hint and len(cands) > 1:
        same = [p for p in cands if mfr_match(dk_manufacturer(p), mfr_hint)]
        if len(same) == 1:
            return same[0]
        cands = same or cands
    if len(cands) == 1 and exact:
        return cands[0]
    cands = cands[:20]
    opts = OptList(" | ".join([dk_manufacturer(p), clean(p.get("ManufacturerProductNumber")),
                               f"stok {_to_int(p.get('QuantityAvailable')):,}".replace(",", "."),
                               clean((p.get("Description") or {}).get("ProductDescription"))])
                   for p in cands)
    opts.images = [part_image_urls("dk", p)[1] for p in cands]
    i = choose("Digi-Key: doğru parçayı seç", opts)
    if i is None:
        notes.append("Digi-Key: seçim yapılmadı.")
        return None
    return cands[i]


def farnell_mfr(p):
    return clean(p.get("brandName")) or clean(p.get("vendorName"))


def farnell_stock(p):
    return _to_int((p.get("stock") or {}).get("level"))


def farnell_is_reel(p):
    """Farnell makara (re-reel) numarası mı? Sipariş kodu 'RL' ile biter; API'de
    'reeling' / 'packageName' alanları da bunu söyler."""
    return (norm(p.get("sku")).endswith("RL") or p.get("reeling") is True
            or "reel" in clean(p.get("packageName")).lower())


def pick_farnell(prods, key, mfr_hint, choose, notes):
    if not prods:
        notes.append("Farnell: sonuç bulunamadı.")
        return None
    nk = norm(key)
    exact = [p for p in prods if nk in (norm(p.get("translatedManufacturerPartNumber")),
                                        norm(p.get("sku")))]
    if exact:
        # Makara (RL) kayıtlarını ele: kesik bant tercih edilir (makara asgari adet istiyor)
        cut = [p for p in exact if not farnell_is_reel(p)]
        if cut and len(cut) < len(exact):
            notes.append("Farnell: makara (RL) numarası elendi, kesik bant seçildi.")
            exact = cut
        if len(exact) > 1 and all(norm(p.get("translatedManufacturerPartNumber")) == nk for p in exact):
            best = max(exact, key=farnell_stock)
            notes.append(f"Farnell: aynı üretici no ile {len(exact)} kayıt "
                         f"({', '.join(clean(p.get('sku')) for p in exact)}); "
                         f"en yüksek stoklu {clean(best.get('sku'))} seçildi.")
            return best
    cands = exact or prods
    if mfr_hint and len(cands) > 1:
        same = [p for p in cands if mfr_match(farnell_mfr(p), mfr_hint)]
        if len(same) == 1:
            return same[0]
        cands = same or cands
    if len(cands) == 1 and exact:
        return cands[0]
    cands = cands[:20]
    opts = OptList(" | ".join([farnell_mfr(p), clean(p.get("translatedManufacturerPartNumber")),
                               clean(p.get("sku")) + (" (makara)" if farnell_is_reel(p) else ""),
                               f"stok {farnell_stock(p):,}".replace(",", "."),
                               clean(p.get("displayName"))]) for p in cands)
    opts.images = [part_image_urls("farnell", p)[1] for p in cands]
    i = choose("Farnell: doğru parçayı seç", opts)
    if i is None:
        notes.append("Farnell: seçim yapılmadı.")
        return None
    return cands[i]


def pick_lcsc(prods, key, mfr_hint, choose, notes):
    if not prods:
        notes.append("LCSC: sonuç bulunamadı.")
        return None
    nk = norm(key)
    exact = [p for p in prods if nk in (norm(p.get("productModel")),
                                        norm(p.get("productCode")))]
    if exact:
        # Stoklu kayıt varsa stoksuzları ele
        stocked = [p for p in exact if _to_int(p.get("stockNumber")) > 0]
        if stocked:
            exact = stocked
        if mfr_hint:
            same = [p for p in exact if mfr_match(lcsc_manufacturer(p), mfr_hint)]
            if same:
                exact = same
        if len(exact) == 1:
            return exact[0]
    cands = exact or prods
    if mfr_hint and len(cands) > 1:
        same = [p for p in cands if mfr_match(lcsc_manufacturer(p), mfr_hint)]
        if len(same) == 1:
            return same[0]
        cands = same or cands
    cands = cands[:20]
    opts = OptList(" | ".join([lcsc_manufacturer(p), clean(p.get("productModel")),
                               clean(p.get("productCode")),
                               f"stok {_to_int(p.get('stockNumber')):,}".replace(",", "."),
                               clean(p.get("productNameEn"))]) for p in cands)
    opts.images = [part_image_urls("lcsc", p)[1] for p in cands]
    i = choose("LCSC: doğru parçayı seç", opts)
    if i is None:
        notes.append("LCSC: seçim yapılmadı.")
        return None
    return cands[i]


FARNELL_NO_RE = re.compile(r"^\d{5,8}(RL)?$")
MOUSER_NO_RE = re.compile(r"^\d{2,4}-\S+$")     # Mouser numarası: 595-NE555P, 603-RC0603...


def search_part(api, query, mode, choose, status, dk_product=None,
                abort_on_cancel=False):
    """Girilen numarayla (üretici / Mouser / Digi-Key / Farnell / LCSC) arar.

    Akış:
      1) Numara modları (Digi-Key no / Mouser no / Farnell no / LCSC no):
         numara kendi distribütöründe çözülür, üretici numarası oradan alınır.
      2) Anahtar kelime / üretici no: üretici numarası TEK kaynaktan alınır.
         Önce Digi-Key; birden çok sonuç varsa kullanıcı hassas seçim yapar.
         Digi-Key yoksa veya sonuç vermezse sırasıyla LCSC ve Mouser denenir.
      3) Üretici numarası netleşince diğer distribütörler yalnızca bu numarayla
         sorgulanır; hiçbirinde yeniden anahtar kelime araması yapılmaz.

    dk_product: Digi-Key ayrıntısı önceden çekildiyse (BOM taraması) onun sonucu.
    abort_on_cancel: Seçim penceresi iptal edilirse aramayı durdur (arayüz).
                     BOM taramasında False: belirsizlik not olarak geçilir."""
    res = {"query": query, "mouser": None, "dk": None, "farnell": None,
           "lcsc": None, "mpn": "", "mpn_source": "", "notes": []}
    notes = res["notes"]
    nq = norm(query)
    mfr_hint = None
    cancelled = []

    def pick_primary(title, opts):
        i = choose(title, opts)
        if i is None and abort_on_cancel:
            cancelled.append(title)
        return i

    if not api.mouser_ok():
        notes.append("Mouser anahtarı girilmemiş, Mouser atlandı.")
    if not api.dk_ok():
        notes.append("Digi-Key bilgileri girilmemiş, Digi-Key atlandı.")
    if not api.farnell_ok():
        notes.append("Farnell anahtarı girilmemiş, Farnell atlandı.")
    if not api.lcsc_ok():
        notes.append("LCSC kapalı, LCSC atlandı.")

    is_lcsc = mode == "LCSC no" or (mode == "Otomatik"
                                    and re.match(r"^C\d{2,}$", nq))
    is_dk = mode == "Digi-Key no" or (mode == "Otomatik" and nq.endswith("-ND"))
    is_mouser = (mode == "Mouser no" or
                 (mode == "Otomatik" and bool(MOUSER_NO_RE.match(query.strip()))))
    is_farnell = mode == "Farnell no" or (mode == "Otomatik" and FARNELL_NO_RE.match(nq))

    # --- 1) Numara modları: numarayı kendi distribütöründe çöz --------------
    if is_lcsc:
        if not api.lcsc_ok():
            raise ApiError("LCSC kapalı. Ayarlar'dan 'LCSC'yi de sorgula' seçeneğini aç.")
        status("LCSC sorgulanıyor...")
        p = api.lcsc_detail(query.strip().upper())
        if not p:
            raise ApiError(f"LCSC'de '{query}' bulunamadı.")
        res["lcsc"] = p
        res["mpn"] = clean(p.get("productModel")) or query
        res["mpn_source"] = "lcsc"
        mfr_hint = lcsc_manufacturer(p)
    elif is_dk:
        if not api.dk_ok():
            raise ApiError("Digi-Key numarası için Ayarlar'dan Digi-Key bilgilerini gir.")
        status("Digi-Key sorgulanıyor...")
        p = dk_product if dk_product is not None else api.dk_details(query)
        if not p:
            raise ApiError(f"Digi-Key'de '{query}' bulunamadı.")
        res["dk"] = p
        res["mpn"] = clean(p.get("ManufacturerProductNumber")) or query
        res["mpn_source"] = "dk"
        mfr_hint = dk_manufacturer(p)
        if dk_is_marketplace(p):
            notes.append("DİKKAT: Girilen Digi-Key numarası bir Marketplace ürünü "
                         "(Digi-Key'in değil, üçüncü satıcının stoğu).")
    elif is_mouser:
        if not api.mouser_ok():
            raise ApiError("Mouser numarası için Ayarlar'dan Mouser anahtarını gir.")
        status("Mouser sorgulanıyor...")
        m = pick_mouser(api.mouser_search(query), query, None, pick_primary, notes)
        if m:
            res["mouser"] = m
            res["mpn"] = clean(m.get("ManufacturerPartNumber")) or query
            res["mpn_source"] = "mouser"
            mfr_hint = clean(m.get("Manufacturer")) or None
        elif cancelled:
            raise SearchCancelled()
        elif mode == "Mouser no":
            raise ApiError(f"Mouser'da '{query}' bulunamadı.")
    elif is_farnell:
        if api.farnell_ok():
            status("Farnell sorgulanıyor...")
            f = pick_farnell(api.farnell_search("id:" + query), query, None,
                             pick_primary, notes)
            if f:
                res["farnell"] = f
                res["mpn"] = clean(f.get("translatedManufacturerPartNumber")) or query
                res["mpn_source"] = "farnell"
                mfr_hint = farnell_mfr(f)
            elif cancelled:
                raise SearchCancelled()
            elif mode == "Farnell no":
                raise ApiError(f"Farnell'de '{query}' bulunamadı.")
        elif mode == "Farnell no":
            raise ApiError("Farnell numarası için Ayarlar'dan Farnell API anahtarını gir.")

    # --- 2) Üretici numarası: tek kaynak (Digi-Key -> LCSC -> Mouser) -------
    if not res["mpn"]:
        if api.dk_ok():
            status("Digi-Key sorgulanıyor (birincil)...")
            p = pick_dk(api.dk_keyword(query), query, mfr_hint,
                        pick_primary, notes)
            if p:
                res["dk"] = p
                res["mpn"] = clean(p.get("ManufacturerProductNumber")) or query
                res["mpn_source"] = "dk"
                mfr_hint = dk_manufacturer(p)
                notes.append(f"Üretici numarası Digi-Key'den alındı: {res['mpn']}")
            if cancelled:
                raise SearchCancelled()

        if not res["mpn"] and api.lcsc_ok():
            status("LCSC sorgulanıyor (yedek)...")
            picked = None
            try:
                picked = pick_lcsc(api.lcsc_search(query), query, mfr_hint,
                                   pick_primary, notes)
            except Exception as e:  # noqa
                if _rate_limited(str(e)):
                    raise
                notes.append(f"LCSC hatası: {str(e)[:150]}")
            if picked:
                try:
                    full = api.lcsc_detail(clean(picked.get("productCode")))
                except Exception:   # noqa
                    full = None
                res["lcsc"] = full or picked
                res["mpn"] = clean(picked.get("productModel")) or query
                res["mpn_source"] = "lcsc"
                mfr_hint = lcsc_manufacturer(picked)
                notes.append(f"Üretici numarası LCSC'den alındı: {res['mpn']}")
            if cancelled:
                raise SearchCancelled()

        if not res["mpn"] and api.mouser_ok():
            status("Mouser sorgulanıyor (yedek)...")
            m = pick_mouser(api.mouser_search(query), query, mfr_hint,
                            pick_primary, notes)
            if m:
                res["mouser"] = m
                res["mpn"] = clean(m.get("ManufacturerPartNumber")) or query
                res["mpn_source"] = "mouser"
                mfr_hint = clean(m.get("Manufacturer")) or None
                notes.append(f"Üretici numarası Mouser'dan alındı: {res['mpn']}")
            if cancelled:
                raise SearchCancelled()

        if not res["mpn"]:
            raise ApiError(f"'{query}' için üretici numarası bulunamadı; "
                           "diğer distribütörler sorgulanmadı.\n" + "\n".join(notes))

    mpn = res["mpn"]

    # --- 3) Diğer distribütörler: yalnızca üretici numarası ile -------------
    if api.mouser_ok() and not res["mouser"]:
        status("Mouser sorgulanıyor...")
        res["mouser"] = pick_mouser(api.mouser_search(mpn), mpn,
                                    mfr_hint, choose, notes)

    if api.dk_ok() and not res["dk"] and norm(mpn) != nq:
        status("Digi-Key tam üretici numarasıyla sorgulanıyor...")
        p = pick_dk(api.dk_keyword(mpn), mpn, mfr_hint, choose, notes)
        if p:
            res["dk"] = p

    if api.farnell_ok() and not res["farnell"]:
        status("Farnell sorgulanıyor...")
        try:    # Farnell hatası diğer distribütörlerin sonucunu bozmasın
            res["farnell"] = pick_farnell(api.farnell_search("manuPartNum:" + mpn),
                                          mpn, mfr_hint, choose, notes)
        except Exception as e:  # noqa
            if _rate_limited(str(e)):
                raise
            res["farnell_error"] = str(e)[:150]
            notes.append(f"Farnell hatası: {str(e)[:150]}")

    if api.lcsc_ok() and not res["lcsc"]:
        status("LCSC sorgulanıyor...")
        try:    # LCSC hatası diğer distribütörlerin sonucunu bozmasın
            picked = pick_lcsc(api.lcsc_search(mpn), mpn, mfr_hint, choose, notes)
            if picked:
                # Arama sonucu teknik parametrelerin tamamını içermeyebilir
                try:
                    full = api.lcsc_detail(clean(picked.get("productCode")))
                except Exception:   # noqa
                    full = None
                res["lcsc"] = full or picked
        except Exception as e:  # noqa
            if _rate_limited(str(e)):
                raise
            res["lcsc_error"] = str(e)[:150]
            notes.append(f"LCSC hatası: {str(e)[:150]}")

    if not (res["mouser"] or res["dk"] or res["farnell"] or res["lcsc"]):
        raise ApiError(f"'{query}' hiçbir distribütörde bulunamadı.\n" + "\n".join(notes))
    return res

def dk_category_names(p):
    names, c = [], p.get("Category") or {}
    while c:
        if c.get("Name"):
            names.append(c["Name"])
        ch = c.get("ChildCategories") or []
        c = ch[0] if ch else None
    return names


def dk_params(p):
    return {clean(x.get("ParameterText")): clean(x.get("ValueText"))
            for x in (p or {}).get("Parameters") or [] if x.get("ParameterText")}


def lcsc_params(p):
    """LCSC paramVOList -> {İngilizce parametre adı: değer}."""
    raw = (p or {}).get("paramVOList") or []
    if isinstance(raw, str):
        try:
            raw = json.loads(raw)
        except ValueError:
            raw = []
    out = {}
    for x in raw:
        k = clean(x.get("paramNameEn"))
        v = clean(x.get("paramValueEn"))
        if k and v and v != "-":
            out[k] = v
    return out


def lcsc_manufacturer(p):
    return clean((p or {}).get("brandNameEn"))


def lcsc_url(p):
    code = clean((p or {}).get("productCode"))
    return clean((p or {}).get("url")) or (
        f"https://www.lcsc.com/product-detail/{code}.html" if code else "")


def guess_ref(text):
    t = text.lower()
    rules = [
        ("SW", ("switch",)), ("K", ("relay",)), ("F", ("fuse",)),
        ("Y", ("crystal", "oscillator", "resonator")),
        ("J", ("connector", "header", "terminal block", "socket")),
        ("R", ("resistor", "jumper")), ("C", ("capacitor",)),
        ("L", ("inductor", "ferrite", "choke")),
        ("D", ("diode", "led", "rectifier", "zener", "tvs")),
        ("Q", ("transistor", "mosfet", "fet", "bjt", "igbt")),
    ]
    for ref, words in rules:
        if any(re.search(r"\b" + re.escape(w) + r"s?\b", t) for w in words):
            return ref
    return "U"


def si_value(s):
    m = re.match(r"\s*([\d.]+)\s*([pnuµμmkKMG]?)", s or "")
    if not m:
        return ""
    num, pre = m.groups()
    return num + {"µ": "u", "μ": "u", "K": "k"}.get(pre, pre)


_VOLT_RX = re.compile(r"(?<![\w.])(\d+(?:\.\d+)?)\s*(k?)V(AC|DC)?(?![A-Za-z])", re.I)


def volt_text(s):
    """'25 V' -> '25V', '1 kV' -> '1kV', '275VAC' -> '275VAC' (DC eki yazılmaz). Bulunamazsa ''."""
    m = _VOLT_RX.search(str(s or ""))
    if not m:
        return ""
    num, k, ac = m.groups()
    return f"{num}{'k' if k else ''}V{'AC' if (ac or '').upper() == 'AC' else ''}"


def cap_value(cap, params, desc=""):
    """Kondansatör Value'su: kapasite + birim F + boşluk + anma voltajı ('100uF 25V').
    Voltaj: parametrelerde adı 'voltage' + 'rated' içeren alan (Digi-Key 'Voltage - Rated'), yoksa açıklamadan."""
    v = cap if cap.upper().endswith("F") else cap + "F"
    volt = next((volt_text(val) for k, val in params.items()
                 if re.search(r"voltage", k, re.I) and re.search(r"rated|working", k, re.I) and volt_text(val)), "")
    volt = volt or volt_text(desc)
    return f"{v} {volt}" if volt else v


# Distribütör yuvaları: (ad, numara, üretici no) üçlüsü hiç ayrılmadan taşınır
DIST_NAMES = ("Mouser", "Digikey", "LCSC", "Farnell")      # kodun ürettiği varsayılan sıra
DIST_SLOTS = [("Distributor" + s, "Distributor Number" + s, "Manufacturer Product Number" + s)
              for s in ("", " 2", " 3", " 4")]


def canon_dist(name):
    """Yazım farklarını tek biçime çevirir (Digi-Key / DigiKey / Digi Key -> Digikey). Bilinmiyorsa None."""
    k = re.sub(r"[^a-z0-9]", "", str(name or "").lower())
    return {"mouser": "Mouser", "digikey": "Digikey", "lcsc": "LCSC", "jlcpcb": "LCSC",
            "farnell": "Farnell", "element14": "Farnell"}.get(k)


def dist_by_number(num):
    """Numaranın biçiminden distribütör tahmini (yalnızca uyarı için)."""
    n = norm(num)
    if not n:
        return None
    if n.endswith("-ND"):
        return "Digikey"
    if re.match(r"^C\d{2,}$", n):
        return "LCSC"
    if MOUSER_NO_RE.match(n):
        return "Mouser"
    if FARNELL_NO_RE.match(n):
        return "Farnell"
    return None


def dist_order(cfg):
    o = cfg.get("dist_order")
    if isinstance(o, list) and sorted(o) == sorted(DIST_NAMES):
        return list(o)
    if cfg.get("dist_first") == "Digikey":          # eski ayardan geçiş
        return ["Digikey", "Mouser", "LCSC", "Farnell"]
    return list(DIST_NAMES)


def place_dists(v, order):
    """v: build_values çıktısı (yuvalar DIST_NAMES sırasında). Yuvaları 'order' sırasına dizer."""
    data = {DIST_NAMES[i]: (v[s[1]], v[s[2]]) for i, s in enumerate(DIST_SLOTS)}
    for i, s in enumerate(DIST_SLOTS):
        name = order[i]
        v[s[0]], (v[s[1]], v[s[2]]) = name, data[name]
    return v


# ---------------------------------------------------------------------------
# Sembol adına üretici numarası (V7.7)
# ---------------------------------------------------------------------------
MPN_SOURCE = ("Digikey", "LCSC", "Mouser", "Farnell")     # ada eklenecek numaranın kaynak sırası
DIST_LABEL = {"Digikey": "Digi-Key"}                       # ekranda gösterilen yazım


def mpn_key(s):
    """Karşılaştırma için: yalnız harf ve rakam, büyük harf (EEE-FK1E101P = eeefk1e101p)."""
    return re.sub(r"[^0-9A-Z]", "", str(s or "").upper())


def slot_mpns(values):
    """{distribütör: üretici no} — yuva sırasından bağımsız, yuvanın adına göre."""
    out = {}
    for sl in DIST_SLOTS:
        c, mpn = canon_dist(values.get(sl[0], "")), clean(values.get(sl[2], ""))
        if c and mpn and c not in out:
            out[c] = mpn
    return out


def name_mpn(values, fallback=""):
    """Ada eklenecek numara ve kaynağı: Digi-Key > (arama sonucu) > LCSC > Mouser > Farnell."""
    m = slot_mpns(values)
    if m.get("Digikey"):
        return m["Digikey"], "Digikey"
    if clean(fallback):
        return clean(fallback), next((d for d in MPN_SOURCE if mpn_key(m.get(d)) == mpn_key(fallback)), "")
    return next(((m[d], d) for d in MPN_SOURCE if m.get(d)), ("", ""))


def name_has_mpn(name, mpn):
    k = mpn_key(mpn)
    return bool(k) and (any(mpn_key(t) == k for t in str(name).split())
                        or mpn_key(name).endswith(k))


def name_with_mpn(name, mpn):
    """'CAP ALUM 100UF 20% 25V SMD' + 'EEE-FK1E101P' -> 'CAP ALUM 100UF 20% 25V SMD EEE-FK1E101P'.
    Numara adda zaten varsa ad değişmez."""
    name, mpn = sanitize_name(name), sanitize_name(mpn)
    if not mpn or name_has_mpn(name, mpn):
        return name or mpn
    return f"{name} {mpn}".strip()


def mpn_mismatches(values, ref):
    """Numarası 'ref'ten farklı yuvalar: [(distribütör, üretici no)]."""
    k = mpn_key(ref)
    return [(d, n) for d, n in slot_mpns(values).items() if k and mpn_key(n) != k]


def spice_value(s, ref="R"):
    """Value alanından SPICE değeri. Büyük/küçük harf yazımları tanınır (0.1UF, 22NF, 1000PF, 4.7UH).
    R: M = mega -> bin katı 'k' yazılır (SPICE'ta M = mili). C/L: M = mili (1MH = 1 mH).
    C ve L'de önek yoksa (0.1, 10F) '' döner: birimsiz değer farad/henry sayılacağı için yazılmaz."""
    m = re.match(r"\s*(\d+(?:\.\d+)?|\.\d+)\s*([A-Za-zµμΩ]*)", s or "")
    if not m:
        return ""
    num, word = m.groups()
    p = word[:1]
    ref = (ref or "R").upper()
    if ref == "R":
        if p == "M":                      # büyük M = mega (miliohm küçük m ile yazılır)
            return f"{float(num) * 1000:g}k"
        if p in ("k", "K"):
            return num + "k"
        if p == "m":
            return num + "m"
        if p in ("G", "g"):
            return num + "G"
        if p in ("", "R", "r", "Ω", "o", "O"):
            return num
        return ""
    # C, L
    pre = {"p": "p", "n": "n", "u": "u", "µ": "u", "μ": "u", "m": "m"}.get(p.lower() if p not in "µμ" else p)
    if not pre:
        return ""
    return num + pre


def _prop_nodes(sym):
    return {str(c[1]): c for c in sym if is_node(c, "property") and len(c) > 2}


def _set_prop_values(text, edits):
    """edits: [(property düğümü, yeni değer)]. Yalnızca değer metni değişir; biçim korunur."""
    rx = re.compile(r'^(\(property\s+"(?:[^"\\]|\\.)*"\s+)"(?:[^"\\]|\\.)*"')
    for node, val in sorted(edits, key=lambda x: -x[0].start):
        seg = text[node.start:node.end + 1]
        new = rx.sub(lambda m: m.group(1) + q(val), seg, count=1)
        text = text[:node.start] + new + text[node.end + 1:]
    return text


def plan_dist_order(text, order):
    """Kütüphanedeki her sembolde 4 distribütör yuvasını 'order' sırasına dizer.
    Dönüş: (yeni metin, rapor sözlüğü)."""
    root = parse_sexpr(text)
    rep = {"ok": [], "changed": [], "missing": [], "dup": [], "unknown": [], "mismatch": []}
    edits = []
    for s in top_symbols(root):
        name = str(s[1])
        props = _prop_nodes(s)
        need = [f for sl in DIST_SLOTS for f in sl]
        if any(f not in props for f in need):
            if any(is_node(c, "property") for c in s):
                rep["missing"].append(name)
            continue
        trip = [tuple(str(props[f][2]) for f in sl) for sl in DIST_SLOTS]
        data, bad = {}, None
        for nm, num, mpn in trip:
            c = canon_dist(nm)
            if not c:
                if nm.strip() or num.strip() or mpn.strip():
                    bad = ("unknown", f"{name}: '{nm or '(ad boş)'}' {num}")
                    break
                continue
            if c in data and (num.strip() or mpn.strip()) and any(data[c]):
                bad = ("dup", f"{name}: {c} iki yuvada ({data[c][0]} / {num})")
                break
            if c not in data or not any(data[c]):
                data[c] = (num, mpn)
            g = dist_by_number(num)
            if g and g != c:
                rep["mismatch"].append(f"{name}: adı {c}, numarası {num} ({g} biçiminde)")
        if bad:
            rep[bad[0]].append(bad[1])
            continue
        new = [(o, *data.get(o, ("", ""))) for o in order]
        if new == trip:
            rep["ok"].append(name)
            continue
        rep["changed"].append(name)
        for sl, old, nw in zip(DIST_SLOTS, trip, new):
            for f, a, b in zip(sl, old, nw):
                if a != b:
                    edits.append((props[f], b))
    return _set_prop_values(text, edits), rep


def plan_sim_fill(text):
    """R/C/L sembollerinde boş Sim alanlarını Value'dan doldurur. Dönüş: (yeni metin, rapor)."""
    root = parse_sexpr(text)
    rep = {"filled": [], "fixed": [], "has": [], "missing": [], "novalue": [], "pins": []}
    edits = []
    for s in top_symbols(root):
        name = str(s[1])
        props = _prop_nodes(s)
        ref = str(props["Reference"][2]).strip().upper() if "Reference" in props else ""
        if ref not in ("R", "C", "L"):
            continue
        if any(f not in props for f in ("Sim.Device", "Sim.Params", "Sim.Pins")):
            rep["missing"].append(name)
            continue
        val = spice_value(str(props.get("Value", ["", "", ""])[2]), ref)
        cur = str(props["Sim.Params"][2]).strip()
        if str(props["Sim.Device"][2]).strip() or cur:
            # Önceki sürümün hatası: C/L için öneksiz değer (c=0.1 = 0,1 F). Doğrusu bulunursa onar.
            if ref in ("C", "L") and re.fullmatch(r"[cl]=[\d.]+", cur.lower()) and val \
                    and cur.lower() != f"{ref.lower()}={val}":
                edits.append((props["Sim.Params"], f"{ref.lower()}={val}"))
                rep["fixed"].append(f"{name}: {cur} → {ref.lower()}={val}")
            else:
                rep["has"].append(name)
            continue
        if not val:
            rep["novalue"].append(f"{name}: Value = '{props.get('Value', ['', '', ''])[2]}' "
                                  "(önek yok veya okunamadı)")
            continue
        try:
            pins = symbol_pins(gfx_from_symbol(s, ""))
        except ValueError:
            pins = set()
        if pins != {"1", "2"}:
            rep["pins"].append(f"{name}: pinler {', '.join(sorted(pins)) or 'yok'}")
            continue
        edits += [(props["Sim.Device"], ref), (props["Sim.Params"], f"{ref.lower()}={val}"),
                  (props["Sim.Pins"], "1=+ 2=-")]
        rep["filled"].append(f"{name}: {ref.lower()}={val}")
    return _set_prop_values(text, edits), rep


# ---------------------------------------------------------------------------
# Kütüphane bakımı: eski sembollerin adına üretici no ekleme (V7.7)
# ---------------------------------------------------------------------------
_HEAD_RX = re.compile(r'\((symbol|extends|lib_id)\s+"(?:[^"\\]|\\.)*"')


def _rename_heads(text, edits):
    """edits: [(düğüm, yeni ad)]. Yalnız düğümün başındaki adı değiştirir; geri kalan biçim aynen kalır."""
    for node, new in sorted(edits, key=lambda x: -x[0].start):
        m = _HEAD_RX.match(text, node.start)
        if not m:
            raise ValueError(f"Beklenmeyen yapı (konum {node.start}).")
        text = text[:node.start] + f"({m.group(1)} {q(new)}" + text[m.end():]
    return text


def _sub_renames(sym, old, new):
    """Sembolün çizim alt birimleri (ESKİ_0_1 -> YENİ_0_1)."""
    out = []
    for c in sym:
        if is_node(c, "symbol") and len(c) > 1:
            sub = str(c[1])
            m = re.search(r"_(\d+_\d+)$", sub)
            if sub.startswith(old + "_") or m:
                out.append((c, new + (sub[len(old):] if sub.startswith(old + "_") else "_" + m.group(1))))
    return out


def plan_rename_mpn(text):
    """Adında üretici no olmayan sembollerin sonuna ekler. Numara: Digi-Key > LCSC > Mouser > Farnell
    yuvası (yoksa ilk dolu üretici no alanı). Dönüş: (yeni metin, rapor, {eski ad: yeni ad})."""
    root = parse_sexpr(text)
    syms = top_symbols(root)
    taken = {str(s[1]) for s in syms}
    rep = {"renamed": [], "has": [], "nompn": [], "clash": [], "mismatch": []}
    plan = {}
    for s in syms:
        name = str(s[1])
        props = {k: str(v[2]) for k, v in _prop_nodes(s).items()}
        mpn, src = name_mpn(props)
        if not mpn:
            mpn = next((clean(props.get(sl[2])) for sl in DIST_SLOTS if clean(props.get(sl[2]))), "")
        if not mpn:
            rep["nompn"].append(name)
            continue
        for d, n in mpn_mismatches(props, mpn):
            rep["mismatch"].append(f"{name}: {DIST_LABEL.get(src, src or '?')} {mpn} ≠ {DIST_LABEL.get(d, d)} {n}")
        if name_has_mpn(name, mpn):
            rep["has"].append(name)
            continue
        new = name_with_mpn(name, mpn)
        if new in taken:
            rep["clash"].append(f"{name} → {new} (bu ad zaten var)")
            continue
        taken.add(new)
        plan[name] = new
        rep["renamed"].append(f"{name}  →  {new}")
    edits = []
    for s in syms:
        name = str(s[1])
        if name in plan:
            edits.append((s, plan[name]))
            edits += _sub_renames(s, name, plan[name])
        for c in s:                                   # türetilmiş semboller: (extends "ESKİ")
            if is_node(c, "extends") and len(c) > 1 and str(c[1]) in plan:
                edits.append((c, plan[str(c[1])]))
    return _rename_heads(text, edits), rep, plan


def plan_sch_rename(text, nick, plan):
    """Şema dosyasında 'TAKMA_AD:ESKİ' bağlantılarını ve şema içindeki sembol kopyalarını yeni ada çevirir.
    Dönüş: (yeni metin, değişen yerleşik sembol sayısı, başka takma adla bulunanlar)."""
    root = parse_sexpr(text)
    edits, placed, other = [], 0, set()

    def split(lid):
        return lid.split(":", 1) if ":" in lid else ("", lid)

    def walk(node):
        nonlocal placed
        for c in node:
            if not isinstance(c, list):
                continue
            if is_node(c, "lib_id") and len(c) > 1:
                lib, nm = split(str(c[1]))
                if nm in plan:
                    if lib == nick:
                        edits.append((c, f"{nick}:{plan[nm]}"))
                        placed += 1
                    else:
                        other.add(f"{lib}:{nm}")
            elif is_node(c, "lib_symbols"):
                for s in c:
                    if is_node(s, "symbol") and len(s) > 1:
                        lib, nm = split(str(s[1]))
                        if lib == nick and nm in plan:
                            edits.append((s, f"{nick}:{plan[nm]}"))
                            edits.extend(_sub_renames(s, nm, plan[nm]))
                continue
            walk(c)
    walk(root)
    return (_rename_heads(text, edits) if edits else text), placed, sorted(other)


# ---------------------------------------------------------------------------
# Kütüphane bakımı: boş distribütör yuvalarını doldurma (V7.4)
# ---------------------------------------------------------------------------
def scan_slots(sym):
    """Sembolün 4 yuvası. Dönüş: (props, {ad: (yuva no, numara, üretici no)}, boş yuvalar, hata metni)."""
    props = _prop_nodes(sym)
    if any(f not in props for sl in DIST_SLOTS for f in sl):
        return props, None, None, "distribütör alanları eksik (önce 22 alana tamamla)"
    have, empty = {}, []
    for i, sl in enumerate(DIST_SLOTS):
        nm, num, mpn = (str(props[f][2]).strip() for f in sl)
        c = canon_dist(nm)
        if not c:
            if nm or num or mpn:
                return props, None, None, f"bilinmeyen distribütör adı '{nm or '(boş)'}'"
            empty.append(i)
            continue
        if not (num or mpn):          # adı yazılı ama boş yuva
            empty.append(i)
            continue
        if c in have:
            return props, None, None, f"{c} iki yuvada"
        have[c] = (i, num, mpn)
    return props, have, empty, ""


def _best(cands, stock):
    return max(cands, key=stock) if cands else None


def find_at(api, dist, mpn):
    """Tam üretici numarasıyla bir distribütörde arar; birden fazla aday varsa en yüksek stoklu.
    Dönüş: (numara, o distribütördeki üretici no, stok, üretici) veya None."""
    nk = norm(mpn)
    if dist == "Mouser":
        if not api.mouser_ok():
            return None
        c = [x for x in api.mouser_search(mpn)
             if mouser_orderable(x) and norm(x.get("ManufacturerPartNumber")) == nk]
        b = _best(c, lambda x: _to_int(x.get("AvailabilityInStock")))
        return b and (clean(b.get("MouserPartNumber")), clean(b.get("ManufacturerPartNumber")),
                      _to_int(b.get("AvailabilityInStock")), clean(b.get("Manufacturer")))
    if dist == "Digikey":
        if not api.dk_ok():
            return None
        c = [x for x in api.dk_keyword(mpn) if norm(x.get("ManufacturerProductNumber")) == nk]
        b = _best(c, lambda x: _to_int(x.get("QuantityAvailable")))
        return b and (choose_variation(b), clean(b.get("ManufacturerProductNumber")),
                      _to_int(b.get("QuantityAvailable")), dk_manufacturer(b))
    if dist == "Farnell":
        if not api.farnell_ok():
            return None
        c = [x for x in api.farnell_search("manuPartNum:" + mpn)
             if norm(x.get("translatedManufacturerPartNumber")) == nk]
        c = [x for x in c if not farnell_is_reel(x)] or c
        b = _best(c, farnell_stock)
        return b and (clean(b.get("sku")), clean(b.get("translatedManufacturerPartNumber")),
                      farnell_stock(b), farnell_mfr(b))
    if dist == "LCSC":
        if not api.lcsc_ok():
            return None
        c = [x for x in api.lcsc_search(mpn) if norm(x.get("productModel")) == nk]
        b = _best(c, lambda x: _to_int(x.get("stockNumber")))
        return b and (clean(b.get("productCode")), clean(b.get("productModel")),
                      _to_int(b.get("stockNumber")), lcsc_manufacturer(b))
    return None


def mpn_from_number(api, dist, num):
    """Üretici no boşsa distribütör numarasından bulur."""
    n = num.strip()
    if dist == "Digikey" and api.dk_ok():
        p = api.dk_details(n)
        return clean(p.get("ManufacturerProductNumber")) if p else ""
    if dist == "Mouser" and api.mouser_ok():
        x = [p for p in api.mouser_search(n) if norm(p.get("MouserPartNumber")) == norm(n)]
        return clean(x[0].get("ManufacturerPartNumber")) if x else ""
    if dist == "Farnell" and api.farnell_ok():
        x = api.farnell_search("id:" + n)
        return clean(x[0].get("translatedManufacturerPartNumber")) if x else ""
    if dist == "LCSC" and api.lcsc_ok():
        p = api.lcsc_detail(n)
        return clean(p.get("productModel")) if p else ""
    return ""


def is_generic_desc(s):
    """Boş veya genel yer tutucu açıklama mı? ('Resistor', 'Unpolarized capacitor', 'Ceramic Capacitors')"""
    s = (s or "").strip()
    return not s or (len(s) <= 30 and not re.search(r"\d", s))


def plan_fill_dists(api, text, order, progress, stop):
    """Boş yuvaları diğer distribütörlerden doldurur (dolu alanlara dokunmaz).
    progress(i, n, ad); stop: threading.Event. Dönüş: (yeni metin, rapor)."""
    root = parse_sexpr(text)
    syms = top_symbols(root)
    rep = {"add": [], "notfound": [], "skip": [], "nompn": [], "err": [], "full": 0,
           "stopped": False, "n_add": 0, "ds": [], "desc": [], "desc_auto": []}
    edits, desc_edits = [], []
    for i, s in enumerate(syms, start=1):
        name = str(s[1])
        if not any(is_node(c, "property") for c in s):
            continue
        if stop.is_set():
            rep["stopped"] = True
            break
        props, have, empty, err = scan_slots(s)
        if err:
            rep["skip"].append(f"{name}: {err}")
            continue
        missing = [d for d in order if d not in have]
        if not missing:
            rep["full"] += 1
        if not have:
            rep["nompn"].append(f"{name}: hiçbir distribütör kaydı yok")
            continue
        progress(i, len(syms), name)
        # Üretici no: öncelik sırasındaki ilk dolu kayıttan
        mpn = next((have[d][2] for d in order if d in have and have[d][2]), "")
        from_dist = ""
        try:
            if not mpn:
                for d in order:
                    if d in have and have[d][1]:
                        mpn = mpn_from_number(api, d, have[d][1])
                        if mpn:
                            from_dist = d
                            break
        except Exception as e:  # noqa
            if _rate_limited(str(e)):
                rep["err"].append(f"{name}: sorgu sınırı aşıldı, tarama durdu")
                rep["stopped"] = True
                break
        if not mpn:
            rep["nompn"].append(f"{name}: üretici numarası bulunamadı")
            continue
        lines, nf, dk_new = [], [], ""
        if from_dist:      # dolu yuvanın boş üretici no alanı, kendi numarasından bulundu
            edits.append((props[DIST_SLOTS[have[from_dist][0]][2]], mpn))
            lines.append(f"    {from_dist:<8} ← üretici no {mpn}   (kendi numarasından)")
            rep["n_add"] += 1
        for d in missing:
            if stop.is_set():
                break
            try:
                hit = find_at(api, d, mpn)
            except Exception as e:  # noqa
                if _rate_limited(str(e)):
                    rep["err"].append(f"{name}: {d} sorgu sınırı aşıldı, tarama durdu")
                    stop.set()
                    rep["stopped"] = True
                    break
                rep["err"].append(f"{name}: {d} hatası: {str(e)[:120]}")
                continue
            if not hit or not hit[0]:
                nf.append(d)
                continue
            num, dmpn, stock, mfr = hit
            if d == "Digikey":
                dk_new = num
            # yuva: aynı adlı boş yuva, yoksa ilk boş yuva
            slot = next((j for j in empty if canon_dist(str(props[DIST_SLOTS[j][0]][2])) == d), None)
            if slot is None:
                slot = next((j for j in empty if not str(props[DIST_SLOTS[j][0]][2]).strip()), None)
            if slot is None:
                rep["skip"].append(f"{name}: {d} için boş yuva yok")
                continue
            empty.remove(slot)
            sl = DIST_SLOTS[slot]
            edits += [(props[sl[0]], d), (props[sl[1]], num), (props[sl[2]], dmpn)]
            st = f"{stock:,}".replace(",", ".")
            lines.append(f"    {d:<8} ← {num}   (üretici no {dmpn}, {mfr}, stok {st})")
            rep["n_add"] += 1
        # Datasheet ve Description yalnızca Digi-Key kaydından (Footprint/Value/Reference değişmez)
        dk_num = have["Digikey"][1] if "Digikey" in have else dk_new
        if dk_num and api.dk_ok() and not stop.is_set():
            try:
                p = api.dk_details(dk_num)
            except Exception as e:  # noqa
                p = None
                rep["err"].append(f"{name}: Digi-Key ayrıntısı alınamadı: {str(e)[:100]}")
            if p:
                ds = clean(p.get("DatasheetUrl"))
                ds = "https:" + ds if ds.startswith("//") else ds
                if ds and "Datasheet" in props and str(props["Datasheet"][2]).strip() != ds:
                    edits.append((props["Datasheet"], ds))
                    old = str(props["Datasheet"][2]).strip() or "(boş)"
                    rep["ds"].append(f"{name}\n    eski: {old}\n    yeni: {ds}")
                dd = clean((p.get("Description") or {}).get("DetailedDescription"))
                old = str(props.get("Description", ["", "", ""])[2]).strip()
                if dd and "Description" in props and old != dd:
                    if is_generic_desc(old):   # boş / şablon metni: onaysız yazılır
                        edits.append((props["Description"], dd))
                        rep["desc_auto"].append(f"{name}: '{old or '(boş)'}' → {dd}")
                    else:
                        desc_edits.append((props["Description"], dd))
                        rep["desc"].append(f"{name}\n    eski: {old}\n    yeni: {dd}")
        if lines:
            rep["add"].append(f"{name}   [{mpn}]\n" + "\n".join(lines))
        if nf:
            rep["notfound"].append(f"{name}   [{mpn}]: {', '.join(nf)}")
    return edits, desc_edits, rep


def choose_variation(p):
    vs = _dk_vars(p)
    prefs = ("Digi-Reel", "Cut Tape", "Bulk", "Tube", "Tray", "Bag", "Box", "Tape & Reel")
    for pref in prefs:
        for v in vs:
            if clean((v.get("PackageType") or {}).get("Name")).startswith(pref):
                return clean(v.get("DigiKeyProductNumber"))
    return dk_variation_numbers(p)[0] if dk_variation_numbers(p) else ""


def build_values(res, order=None):
    v = {f: "" for f in FIELD_NAMES}
    for f in KEEP_TEMPLATE_VALUE:
        v[f] = TEMPLATE_VALUES.get(f, "")
    m, d = res.get("mouser") or {}, res.get("dk") or {}
    fa = res.get("farnell") or {}
    l = res.get("lcsc") or {}
    mpn = clean(res.get("mpn"))
    params = lcsc_params(l)
    params.update(dk_params(d))   # aynı ad varsa Digi-Key değeri öncelikli
    desc = (clean((d.get("Description") or {}).get("ProductDescription")) or clean(m.get("Description"))
            or clean(fa.get("displayName")) or clean(l.get("productNameEn"))
            or clean(l.get("productDescEn")))
    tkey = select_template(res)
    if tkey == "genel":
        ref = guess_ref(" ".join(dk_category_names(d) + [
            desc, clean(m.get("Category")), clean(l.get("parentCatalogName")),
            clean(l.get("catalogName")), clean(l.get("productNameEn"))]))
        if ref in ("R", "C", "L", "D", "Q"):   # tür tanınmadıysa sınıflandırmaya güvenme
            ref = "U"
    else:
        ref = BUILTIN_TEMPLATES[tkey][1]

    value = {"R": params.get("Resistance"), "C": params.get("Capacitance"),
             "L": params.get("Inductance")}.get(ref) or ""
    if ref in ("R", "C", "L") and value:
        value = si_value(value) or value      # 10kΩ -> 10k, 100nF -> 100n (KiCad değeri)
    sim = spice_value(value, ref) if ref in ("R", "C", "L") and value else ""   # Sim, Value'dan bağımsız
    if ref == "C" and value:
        value = cap_value(value, params, desc)    # 100n -> "100nF 50V" (V7.7: voltaj şemada görünsün)
    ds = (clean(d.get("DatasheetUrl")) or clean(m.get("DataSheetUrl"))
          or next((clean(x.get("url")) for x in fa.get("datasheets") or [] if clean(x.get("url"))), "")
          or clean(l.get("pdfUrl")))
    if ds.startswith("//"):
        ds = "https:" + ds

    v["Reference"] = ref
    v["Value"] = value or mpn
    v["Datasheet"] = ds
    # Description alanı: Digi-Key detaylı açıklaması > Mouser > Farnell > LCSC
    v["Description"] = (clean((d.get("Description") or {}).get("DetailedDescription"))
                        or clean(m.get("Description")) or clean(fa.get("displayName"))
                        or clean(l.get("productDescEn")) or clean(l.get("productNameEn")) or desc)
    v["Distributor Number"] = clean(m.get("MouserPartNumber"))
    v["Manufacturer Product Number"] = clean(m.get("ManufacturerPartNumber"))
    v["Distributor Number 2"] = choose_variation(d) if d else ""
    v["Manufacturer Product Number 2"] = clean(d.get("ManufacturerProductNumber"))
    v["Distributor Number 3"] = clean(l.get("productCode"))
    v["Manufacturer Product Number 3"] = clean(l.get("productModel"))
    v["Distributor Number 4"] = clean(fa.get("sku"))
    v["Manufacturer Product Number 4"] = clean(fa.get("translatedManufacturerPartNumber"))
    if sim:
        v["Sim.Device"] = ref
        v["Sim.Params"] = f"{ref.lower()}={sim}"
        v["Sim.Pins"] = "1=+ 2=-"
    v["ki_keywords"] = (REF_KEYWORDS.get(ref, "") + " " + mpn).strip()
    v["ki_fp_filters"] = (BUILTIN_TEMPLATES[tkey][2] if tkey != "genel"
                          else REF_FP_FILTERS.get(ref, ""))
    for i, s in enumerate(DIST_SLOTS):      # kodun sırası: Mouser, Digikey, LCSC, Farnell
        v[s[0]] = DIST_NAMES[i]
    place_dists(v, order or list(DIST_NAMES))
    # Sembol adı = Digi-Key kısa açıklaması + üretici no (V7.7; numara Digi-Key'den, yoksa tek kaynaktan)
    name = name_with_mpn(desc.upper(), clean(d.get("ManufacturerProductNumber")) or mpn)
    return name, v, tkey


def info_text(res):
    L = []
    m, d = res.get("mouser"), res.get("dk")
    if res.get("notes"):
        L += ["NOTLAR", "-" * 40] + res["notes"] + [""]
    if m:
        L += ["MOUSER", "-" * 40,
              f"Mouser no      : {clean(m.get('MouserPartNumber'))}",
              f"Üretici        : {clean(m.get('Manufacturer'))}",
              f"Stok           : {clean(m.get('Availability')) or '-'}",
              f"Stok (adet)    : {clean(m.get('AvailabilityInStock')) or '0'}"]
        for o in m.get("AvailabilityOnOrder") or []:
            L.append(f"Siparişte      : {o.get('Quantity')} adet / {o.get('Date', 'tarih yok')}")
        L += [f"Temin süresi   : {clean(m.get('LeadTime')) or '-'}",
              f"Min. sipariş   : {clean(m.get('Min')) or '-'}",
              f"Yaşam döngüsü  : {clean(m.get('LifecycleStatus')) or '-'}",
              f"Sayfa          : {clean(m.get('ProductDetailUrl'))}", ""]
    if d:
        L += ["DIGI-KEY", "-" * 40,
              f"Üretici        : {dk_manufacturer(d)}",
              f"Durum          : {clean((d.get('ProductStatus') or {}).get('Status')) or '-'}",
              f"Toplam stok    : {d.get('QuantityAvailable', '-')}",
              f"Kategori       : {' > '.join(dk_category_names(d)) or '-'}",
              f"Sayfa          : {clean(d.get('ProductUrl'))}"]
        for var in d.get("ProductVariations") or []:
            L.append(f"  {clean(var.get('DigiKeyProductNumber'))} | "
                     f"{clean((var.get('PackageType') or {}).get('Name'))} | "
                     f"stok {var.get('QuantityAvailableforPackageType', '?')} | "
                     f"min {var.get('MinimumOrderQuantity', '?')}")
        params = dk_params(d)
        if params:
            L += ["", "TEKNİK ÖZELLİKLER (Digi-Key)", "-" * 40]
            L += [f"{k}: {val}" for k, val in params.items()]
        L.append("")
    fa = res.get("farnell")
    if fa:
        st = fa.get("stock") or {}
        L += ["FARNELL", "-" * 40,
              f"Farnell no     : {clean(fa.get('sku'))}",
              f"Üretici        : {farnell_mfr(fa)}",
              f"Durum          : {clean(fa.get('productStatus')) or '-'}",
              f"Stok (adet)    : {st.get('level', '-')}",
              f"Temin süresi   : {st.get('leastLeadTime', '-')} gün",
              f"Ambalaj        : {clean(fa.get('packageName')) or ('makara (RL)' if farnell_is_reel(fa) else '-')}",
              f"Ambalaj adedi  : {fa.get('packSize', '-')}",
              f"Açıklama       : {clean(fa.get('displayName'))}", ""]
    l = res.get("lcsc")
    if l:
        cat = " > ".join(x for x in (clean(l.get("parentCatalogName")),
                                     clean(l.get("catalogName"))) if x)
        L += ["LCSC", "-" * 40,
              f"LCSC no        : {clean(l.get('productCode'))}",
              f"Üretici        : {lcsc_manufacturer(l)}",
              f"Üretici no     : {clean(l.get('productModel'))}",
              f"Stok (adet)    : {_to_int(l.get('stockNumber')):,}".replace(",", "."),
              f"Kategori       : {cat or '-'}",
              f"Kılıf          : {clean(l.get('encapStandard')) or '-'}",
              f"Ambalaj        : {clean(l.get('productArrange')) or '-'}",
              f"Min. sipariş   : {clean(l.get('minBuyNumber')) or '-'}",
              f"Yaşam döngüsü  : {clean(l.get('productCycle')) or '-'}",
              f"Sayfa          : {lcsc_url(l)}"]
        prices = l.get("productPriceList") or []
        if prices:
            L.append("Fiyat (USD)    : " + ", ".join(
                f"{p.get('ladder')}+: {p.get('usdPrice')}" for p in prices[:5]
                if p.get("usdPrice") is not None))
        lp = lcsc_params(l)
        if lp:
            L += ["", "TEKNİK ÖZELLİKLER (LCSC)", "-" * 40]
            L += [f"{k}: {val}" for k, val in lp.items()]
        L.append("")
    return "\n".join(L)


# ---------------------------------------------------------------------------
# BOM: toplu stok taraması
# ---------------------------------------------------------------------------
openpyxl = None  # BOM taramasında yüklenir
# Sonuç sütunları (en sağdaki ilk boş sütunlara, bu sırayla). Önceki sürümlerin
# "… stok" sütunları başlıklarından tanınıp yeniden kullanılır.
BOM_OUT = (("dk_no", "Digikey no"), ("dk", "Digikey stok"),
           ("mouser_no", "Mouser no"), ("mouser", "Mouser stok"),
           ("farnell_no", "Farnell no"), ("farnell", "Farnell stok"),
           ("lcsc_no", "LCSC no"), ("lcsc", "LCSC stok"), ("not", "Not"))
BOM_OUT_V5 = (("dk_no", "Digikey no"), ("dk", "Digikey stok"),
              ("mouser_no", "Mouser no"), ("mouser", "Mouser stok"),
              ("farnell_no", "Farnell no"), ("farnell", "Farnell stok"), ("not", "Not"))
BOM_HEADERS = ("Digikey stok", "Mouser stok", "Farnell stok", "LCSC stok")
PART_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9\-_./#+,() ]{1,59}$")


def col_index(s):
    """'A' -> 1, 'J' -> 10, 'AB' -> 28; '10' -> 10."""
    s = str(s or "").strip().upper()
    if s.isdigit():
        n = int(s)
    elif re.fullmatch(r"[A-Z]{1,3}", s):
        n = 0
        for ch in s:
            n = n * 26 + ord(ch) - 64
    else:
        n = 0
    if n < 1:
        raise ValueError(f"Geçersiz sütun: '{s}'. Harf (A, J, AB) veya numara gir.")
    return n


def cell_text(v):
    if isinstance(v, float) and v.is_integer():
        v = int(v)
    return clean(v)


def looks_like_part(v):
    """Parça numarası gibi mi? En az bir rakam, 2–60 karakter, en fazla 4 parça
    (boşluklu numaralara izin verilir: 'BPW 34 FAS-Z', 'SFH 4555-CWDW')."""
    s = cell_text(v)
    return bool(PART_RE.match(s)) and any(ch.isdigit() for ch in s) and len(s.split()) <= 4


class BomTable:
    """.xlsx/.xlsm (etkin sayfa) veya .csv dosyasını satır/sütun (1'den) ile okur/yazar."""

    def __init__(self, path):
        self.path = path
        ext = os.path.splitext(path)[1].lower()
        if ext in (".xlsx", ".xlsm"):
            self.kind = "xlsx"
            self.wb = openpyxl.load_workbook(path, keep_vba=(ext == ".xlsm"))
            self.ws = self.wb.active
        elif ext in (".csv", ".txt"):
            self.kind = "csv"
            with open(path, "rb") as fh:
                raw = fh.read()
            self.enc = "utf-8-sig" if raw.startswith(b"\xef\xbb\xbf") else "utf-8"
            try:
                text = raw.decode(self.enc)
            except UnicodeDecodeError:
                self.enc = "cp1254"
                text = raw.decode(self.enc, errors="replace")
            try:
                self.dialect = csv.Sniffer().sniff(text[:4096], delimiters=",;\t")
            except csv.Error:
                self.dialect = csv.excel
            self.rows = [list(r) for r in csv.reader(io.StringIO(text), self.dialect)]
        else:
            raise ValueError("Desteklenen BOM biçimleri: .xlsx, .xlsm, .csv "
                             "(eski .xls dosyasını Excel'de .xlsx olarak kaydet).")

    def max_row(self):
        return self.ws.max_row if self.kind == "xlsx" else len(self.rows)

    def get(self, r, c):
        if self.kind == "xlsx":
            return self.ws.cell(row=r, column=c).value
        row = self.rows[r - 1] if r <= len(self.rows) else []
        return row[c - 1] if c <= len(row) else None

    def set(self, r, c, v):
        if self.kind == "xlsx":
            self.ws.cell(row=r, column=c).value = v
            return
        while len(self.rows) < r:
            self.rows.append([])
        row = self.rows[r - 1]
        row += [""] * (c - len(row))
        row[c - 1] = "" if v is None else str(v)

    def last_used_col(self):
        """İçinde değer olan en sağdaki sütun."""
        it = (self.ws.iter_rows(values_only=True) if self.kind == "xlsx" else self.rows)
        last = 0
        for row in it:
            for j, v in enumerate(row, start=1):
                if v not in (None, "") and j > last:
                    last = j
        return last

    def save(self):
        if self.kind == "xlsx":
            self.wb.save(self.path)
            return
        width = max((len(r) for r in self.rows), default=0)
        with open(self.path, "w", encoding=self.enc, newline="") as f:
            w = csv.writer(f, delimiter=self.dialect.delimiter, quotechar='"', lineterminator="\r\n")
            for r in self.rows:
                w.writerow(r + [""] * (width - len(r)))


def bom_part_rows(tbl, mpn_col, dk_col, header):
    """Taranacak satırlar: [(satır, üretici no, Digi-Key no)].
    İki hücre de boşsa satır atlanır; dolu hücre içeriği süzülmeden olduğu gibi sorgulanır."""
    out = []
    for r in range(2 if header else 1, tbl.max_row() + 1):
        m = cell_text(tbl.get(r, mpn_col)) if mpn_col else ""
        d = cell_text(tbl.get(r, dk_col)) if dk_col else ""
        if m or d:
            out.append((r, m, d))
    return out


def _to_int(v):
    digits = re.sub(r"\D", "", str(v or ""))
    return int(digits) if digits else 0


def bom_lookup(api, q_mpn, q_dk, prefetch=None):
    """Bir BOM satırı için üç distribütörde arama. Soru sormaz.
    q_dk doluysa esas odur (tek ürünü gösterir); yoksa üretici numarasıyla aranır.
    Dönüş: (değerler, sonuç, notlar)."""
    amb, notes = set(), []

    def choose(title, _opts):
        amb.add("dk" if title.startswith("Digi") else
                "farnell" if title.startswith("Farnell") else
                "lcsc" if title.startswith("LCSC") else "mouser")
        return None

    def run(q, mode, **kw):
        try:
            return search_part(api, q, mode, choose, lambda s: None, **kw)
        except ApiError as e:
            if "bulunamadı" not in str(e):
                raise
            return None

    res = None
    if q_dk and api.dk_ok():
        p = prefetch.result() if prefetch is not None else api.dk_details(q_dk)
        if p:
            res = run(q_dk, "Digi-Key no", dk_product=p)
        else:
            notes.append(f"Digi-Key no '{q_dk}' bulunamadı")
            if q_mpn:
                notes.append("üretici no ile arandı")
                res = run(q_mpn, "Üretici no")
    elif q_mpn:
        res = run(q_mpn, "Üretici no")
    elif q_dk:
        res = run(q_dk, "Otomatik")   # Digi-Key anahtarı yok: diğerlerinde dene
    if res is None:
        res = {"dk": None, "mouser": None, "farnell": None, "lcsc": None,
               "mpn": "", "notes": []}

    found_mpn = clean(res.get("mpn"))
    if q_mpn and q_dk and res.get("dk"):
        dk_mpn = clean(res["dk"].get("ManufacturerProductNumber"))
        if dk_mpn and norm(dk_mpn) != norm(q_mpn):
            notes.append(f"UYUŞMAZLIK: Excel'deki üretici no '{q_mpn}', "
                         f"Digi-Key'e göre '{dk_mpn}' (Digi-Key esas alındı)")
    notes += [n for n in res.get("notes") or [] if "girilmemiş" not in n]

    def val(key, ok, part, qty):
        if not ok:
            return "kapalı" if key == "lcsc" else "anahtar yok"
        if part:
            return qty
        return "birden fazla" if key in amb else "yok"

    d, m, fa, l = res.get("dk"), res.get("mouser"), res.get("farnell"), res.get("lcsc")
    vals = {
        "dk_no": (choose_variation(d) or "yok") if d else val("dk", api.dk_ok(), None, 0),
        "dk": val("dk", api.dk_ok(), d, _to_int(d.get("QuantityAvailable")) if d else 0),
        "mouser_no": clean(m.get("MouserPartNumber")) if m else val("mouser", api.mouser_ok(), None, 0),
        "mouser": val("mouser", api.mouser_ok(), m, _to_int(m.get("AvailabilityInStock")) if m else 0),
        "farnell_no": (clean(fa.get("sku")) if fa else "hata" if res.get("farnell_error")
                       else val("farnell", api.farnell_ok(), None, 0)),
        "farnell": ("hata" if res.get("farnell_error") else
                    val("farnell", api.farnell_ok(), fa, farnell_stock(fa) if fa else 0)),
        "lcsc_no": (clean(l.get("productCode")) if l else "hata" if res.get("lcsc_error")
                    else val("lcsc", api.lcsc_ok(), None, 0)),
        "lcsc": ("hata" if res.get("lcsc_error") else
                 val("lcsc", api.lcsc_ok(), l, _to_int(l.get("stockNumber")) if l else 0)),
        "not": "; ".join(dict.fromkeys(notes)),
        "_mpn": found_mpn,
    }
    res = dict(res, notes=list(dict.fromkeys(notes)))   # ekranda da aynı notlar görünsün
    return vals, res, notes


def _rate_limited(msg):
    """Yalnızca gerçek sorgu sınırı hataları (HTTP 429 / 'too many requests')."""
    m = msg.lower()
    return "http 429" in m or "too many requests" in m or "maximum calls per minute" in m


BOM_KEYS = ("dk", "mouser", "farnell", "lcsc")   # stok değerleri (BOM_HEADERS ile aynı sıra)


def _find_result_cols(tbl):
    """Daha önceki bir taramanın sonuç sütunlarını yalnızca BLOK olarak tanır; kullanıcının
    kendi 'Mouser no' gibi sütunlarını sonuç sütunu sanıp üstüne yazmamak için:
    - V6 bloğu: LCSC dahil BOM_OUT başlıkları yan yana ve aynı sırada,
    - V5 bloğu: LCSC'siz BOM_OUT başlıkları yan yana,
    - V3/V4 bloğu: 'Digikey stok', 'Mouser stok', 'Farnell stok' yan yana,
    - V2 bloğu: 'Digikey stok', 'Mouser stok' yan yana (eksik sütunlar sona eklenir)."""
    heads = [cell_text(tbl.get(1, j)).lower() for j in range(1, tbl.last_used_col() + 1)]
    blocks = (([k for k, _n in BOM_OUT], [n for _k, n in BOM_OUT]),          # V6
              ([k for k, _n in BOM_OUT_V5], [n for _k, n in BOM_OUT_V5]),    # V5
              (list(BOM_KEYS[:3]), list(BOM_HEADERS[:3])),                   # V3/V4
              (["dk", "mouser"], ["Digikey stok", "Mouser stok"]))           # V2
    for keys, names in blocks:
        blk = [n.lower() for n in names]
        for j in range(len(heads) - len(blk) + 1):
            if heads[j:j + len(blk)] == blk:
                cols = {k: j + 1 + i for i, k in enumerate(keys)}
                # Eski bloğa önceki V5 taramasının sona eklediği sütunlar (bloğun sağında)
                for k, n in BOM_OUT:
                    if k not in cols:
                        for jj in range(j + len(blk), len(heads)):
                            if heads[jj] == n.lower() and (jj + 1) not in cols.values():
                                cols[k] = jj + 1
                                break
                return cols
    return {}


def scan_bom(api, path, mpn_col, dk_col, header, progress, stop, sleep=time.sleep, on_result=None):
    """BOM'daki her satırı üç distribütörde arar.
    - Boş üretici no / Digi-Key no hücrelerini doldurur (dolu hücrelere dokunmaz).
    - Sonuçları en sağdaki ilk boş sütunlara yazar (BOM_OUT); daha önce taranmışsa
      başlıklardan aynı sütunları bulur.
    Dosyanın .bak yedeğini alır, 20 satırda bir kaydeder.
    on_result(i, n, satır, etiket, değerler, sonuç): her satırdan sonra çağrılır."""
    mc = col_index(mpn_col) if str(mpn_col or "").strip() else None
    dc = col_index(dk_col) if str(dk_col or "").strip() else None
    if not (mc or dc):
        raise ValueError("Üretici no veya Digi-Key no sütunundan en az birini gir.")
    if mc and mc == dc:
        raise ValueError("Üretici no ve Digi-Key no sütunu aynı olamaz.")
    try:
        open(path, "r+b").close()
    except PermissionError:
        raise ValueError("Dosya başka bir programda açık (Excel?). Kapatıp tekrar dene.")
    tbl = BomTable(path)
    rows = bom_part_rows(tbl, mc, dc, header)

    cols = _find_result_cols(tbl) if header else {}
    last = tbl.last_used_col()
    for k, _ in BOM_OUT:
        if k not in cols:
            last += 1
            cols[k] = last
    if header:
        for k, name in BOM_OUT:
            tbl.set(1, cols[k], name)

    shutil.copy2(path, path + ".bak")
    st = {"toplam": len(rows), "tarandı": 0, "hepsinde_stokta": 0, "hata": 0, "atlanan": 0,
          "dolduruldu": 0, "uyuşmazlık": 0, "sütunlar": cols, "durdu": "", "hatalar": []}
    # Digi-Key ayrıntıları arka planda önceden çekilir (Mouser'ı bekletmesin)
    from concurrent.futures import ThreadPoolExecutor
    pool = ThreadPoolExecutor(max_workers=1)
    futs = {}
    if api.dk_ok():
        futs = {r: pool.submit(api.dk_details, d) for r, _m, d in rows if d}
    try:
        _scan_rows(api, tbl, rows, futs, cols, mc, dc, st, progress, stop, sleep, on_result)
    finally:
        for f in futs.values():
            f.cancel()
        pool.shutdown(wait=False)
    tbl.save()
    return st


def _scan_rows(api, tbl, rows, futs, cols, mc, dc, st, progress, stop, sleep, on_result):
    errors_in_row = 0
    active = [k for k, ok in (("dk", api.dk_ok()), ("mouser", api.mouser_ok()),
                              ("farnell", api.farnell_ok()), ("lcsc", api.lcsc_ok())) if ok]
    for i, (r, qm, qd) in enumerate(rows, start=1):
        if stop.is_set():
            st["durdu"] = "kullanıcı durdurdu"
            break
        label = qd or qm
        progress(i, len(rows), label, None)
        res = None
        for attempt in (1, 2):
            try:
                # ikinci denemede Digi-Key'e de yeniden sor
                vals, res, _n = bom_lookup(api, qm, qd, futs.get(r) if attempt == 1 else None)
                break
            except Exception as e:   # noqa  (bağlantı, HTTP, sınır aşımı)
                msg = str(e)
                if attempt == 1 and _rate_limited(msg):
                    progress(i, len(rows), label, "Sorgu sınırı aşıldı, 60 sn bekleniyor...")
                    sleep(60)
                    continue
                vals = {k: "hata" for k, _ in BOM_OUT}
                vals["not"] = "hata: " + msg[:150]
                st["hata"] += 1
                st["hatalar"].append(f"{label}: {msg[:150]}")
        # Boş giriş hücrelerini doldur (dolu hücrelere dokunma)
        if mc and not qm and vals.get("_mpn"):
            tbl.set(r, mc, vals["_mpn"])
            st["dolduruldu"] += 1
        if dc and not qd and isinstance(vals.get("dk"), int) and vals.get("dk_no") not in ("", "yok"):
            tbl.set(r, dc, vals["dk_no"])
            st["dolduruldu"] += 1
        if "UYUŞMAZLIK" in str(vals.get("not")):
            st["uyuşmazlık"] += 1
        for k, _ in BOM_OUT:
            tbl.set(r, cols[k], vals.get(k, ""))
        st["tarandı"] += 1
        if active and all(isinstance(vals.get(k), int) and vals[k] > 0 for k in active):
            st["hepsinde_stokta"] += 1
        errors_in_row = errors_in_row + 1 if vals.get("dk") == "hata" else 0
        progress(i, len(rows), label, ", ".join(f"{n.split()[0]} {vals.get(k)}"
                                               for k, n in zip(BOM_KEYS, BOM_HEADERS)))
        if on_result:
            on_result(i, len(rows), r, label, vals, res)
        if errors_in_row >= 5:
            st["durdu"] = "art arda 5 hata (bağlantı veya günlük sorgu sınırı)"
            break
        if i % 20 == 0:
            tbl.save()
    return st


# ---------------------------------------------------------------------------
# Ayarlar
# ---------------------------------------------------------------------------
def load_config():
    cfg = {"mouser_key": "", "dk_id": "", "dk_secret": "", "farnell_key": "",
           "farnell_store": "de.farnell.com", "lcsc_enabled": True,
           "dk_site": "DE", "currency": "EUR", "mouser_site": "www.mouser.de", "lang": "tr",
           "model_dir": "", "model_var": "", "easyeda_enabled": True, "library": "",
           "pretty_dir": "", "dist_order": ["Mouser", "Digikey", "LCSC", "Farnell"], "bom_path": "", "bom_col": "",
           "bom_mpn_col": "", "bom_dk_col": ""}
    try:
        with open(CONFIG_PATH, encoding="utf-8") as f:
            cfg.update(json.load(f))
    except (OSError, ValueError):
        pass
    return cfg


def save_config(cfg):
    with open(CONFIG_PATH, "w", encoding="utf-8") as f:
        json.dump(cfg, f, indent=2, ensure_ascii=False)


# ---------------------------------------------------------------------------
# Arayüz
# ---------------------------------------------------------------------------
SEARCH_MODES = ("Otomatik", "Liste araması", "Üretici no", "Mouser no", "Digi-Key no",
                "Farnell no", "LCSC no")


class ImageTip:
    """Fareyle üstüne gelince imlecin yanında açılan küçük resim penceresi."""
    SIZE = 300

    def __init__(self, app):
        self.app, self.win, self.job, self.key = app, None, None, None

    def schedule(self, key, url, x, y, delay=400, left_of=None):
        """left_of: verilirse pencere bu bileşenin soluna, üst kenarı hizalı açılır."""
        if key == self.key and (self.win or self.job):
            return      # aynı satır: açık kalsın
        self.hide()
        self.key = key
        self.job = self.app.root.after(delay, lambda: self._show(key, url, x, y, left_of))

    def _place(self, w, x, y, left_of):
        if left_of is None:
            w.geometry(f"+{x + 18}+{y + 14}")
            return
        w.update_idletasks()
        gx = max(0, left_of.winfo_rootx() - w.winfo_reqwidth() - 8)
        w.geometry(f"+{gx}+{left_of.winfo_rooty()}")

    def _show(self, key, url, x, y, left_of=None):
        self.job = None
        if key != self.key:
            return
        w = tk.Toplevel(self.app.root)
        w.overrideredirect(True)
        try:
            w.attributes("-topmost", True)
        except tk.TclError:
            pass
        lab = tk.Label(w, text=tr("yükleniyor…" if url else "resim yok"), bg="white",
                       relief="solid", bd=1, padx=4, pady=4)
        lab.pack()
        self._place(w, x, y, left_of)
        self.win = w
        if not url:
            return

        def got(photo):
            if self.win is not w:
                return
            if photo:
                lab.configure(image=photo, text="")
                lab.image = photo
            else:
                lab.configure(text=tr("resim alınamadı"))
            self._place(w, x, y, left_of)     # boyut değişti: yeniden hizala
        self.app.load_image(url, self.SIZE, got)

    def hide(self):
        if self.job:
            try:
                self.app.root.after_cancel(self.job)
            except tk.TclError:
                pass
            self.job = None
        if self.win:
            try:
                self.win.destroy()
            except tk.TclError:
                pass
            self.win = None
        self.key = None


class App:
    def __init__(self, root):
        self.root = root
        self.cfg = load_config()
        self.api = Api(self.cfg)
        self.busy = False
        self.vars = {}
        self.combos = {}
        self.custom_gfx = None      # "Dosyadan seç" ile seçilen çizim (bu parça için)
        try:
            ensure_templates()
        except OSError as e:
            messagebox.showwarning("Şablon klasörü", f"Şablon klasörü oluşturulamadı:\n{e}")
        self._img_cache, self._img_waiting, self._pil = {}, {}, None
        self._img_urls = ("", "", "")      # (küçük, büyük, kaynak) — ekrandaki parçanın
        self.img_tip = ImageTip(self)
        self._build_ui()
        tr_widgets(self.root)
        self._install_context_menu()
        self.clear()
        self.root.after(300, self.check_missing_keys)

    def check_missing_keys(self):
        """Kayıtlı anahtarlara dokunmaz; yalnızca eksik olanı sorar."""
        missing = [n for n, ok in (("Mouser", self.api.mouser_ok()), ("Digi-Key", self.api.dk_ok()),
                                   ("Farnell", self.api.farnell_ok())) if not ok]
        if not missing:
            return
        if len(missing) == 3:
            if self.api.lcsc_ok():
                return      # LCSC anahtarsız çalışıyor; yine de kullanılabilir
            self.open_settings()
            return
        if self.cfg.get("skip_missing_prompt") == ",".join(missing):
            return      # kullanıcı bu eksikler için "bir daha sorma" dedi
        ans = messagebox.askyesnocancel(
            "Eksik API bilgisi",
            "Kayıtlı anahtarların korunuyor. Şu distribütörün bilgisi eksik:\n\n  "
            + ", ".join(missing)
            + "\n\nŞimdi Ayarlar'dan girmek ister misin?\n\n"
              "Evet: Ayarlar açılır (diğer alanlar dolu gelir)\n"
              "Hayır: şimdilik geç\nİptal: bunun için bir daha sorma")
        if ans:
            self.open_settings()
        elif ans is None:
            self.cfg["skip_missing_prompt"] = ",".join(missing)
            save_config(self.cfg)

    # --- düzen ---
    def _build_ui(self):
        r = self.root
        r.title(tr("KiCad Parça Ekleyici") + " V7.11")
        r.geometry("1200x820")
        r.minsize(950, 620)

        top = ttk.Frame(r, padding=8)
        top.pack(side="top", fill="x")
        self._top = top
        ttk.Label(top, text="Parça no:").pack(side="left")
        self.q_var = tk.StringVar()
        L = self.lockables = []      # BOM taraması sırasında kilitlenen kutular/düğmeler
        e = ttk.Entry(top, textvariable=self.q_var, width=42)
        e.pack(side="left", padx=4)
        e.bind("<Return>", lambda ev: self.search())
        e.focus_set()
        self.mode_var = tk.StringVar(value=tr("Otomatik"))
        mc = ttk.Combobox(top, textvariable=self.mode_var, state="readonly", width=14,
                          values=[tr(x) for x in SEARCH_MODES])
        mc.pack(side="left", padx=4)
        self.search_btn = ttk.Button(top, text="Ara", command=self.search)
        self.search_btn.pack(side="left", padx=4)
        b_clear = ttk.Button(top, text="Temizle", command=self.clear)
        b_clear.pack(side="left")
        self.list_btn = ttk.Button(top, text="Liste görünümü", command=self.open_last_list)
        self.list_btn.pack(side="left", padx=4)
        self.last_list = None       # son liste araması (kayıt): yeniden açınca sorgu harcanmaz
        b_set = ttk.Button(top, text="Ayarlar", command=self.open_settings)
        b_set.pack(side="right")
        L += [e, mc, b_clear, b_set, self.list_btn]
        # BOM sonuçları arasında gezinme (tarama bitince görünür)
        self.nav = ttk.Frame(r, padding=(8, 0, 8, 4))   # üst satırın altında, kendi satırı
        ttk.Button(self.nav, text="◀ Önceki", command=lambda: self.nav_go(-1)).pack(side="left")
        self.nav_var = tk.StringVar()
        ttk.Button(self.nav, text="Sonraki ▶", command=lambda: self.nav_go(1)).pack(side="left", padx=(4, 0))
        ttk.Label(self.nav, textvariable=self.nav_var, anchor="w").pack(side="left", padx=8)
        self.bom_items, self.bom_idx = [], -1

        self.status_var = tk.StringVar(value="Hazır.")
        ttk.Label(r, textvariable=self.status_var, relief="sunken", anchor="w",
                  padding=(6, 2)).pack(side="bottom", fill="x")

        bottom = ttk.Frame(r, padding=8)
        bottom.pack(side="bottom", fill="x")
        # V7.0: kütüphane yolları sadece bilgi (gri); Ayarlar'dan atanır
        self.lib_var = tk.StringVar(value=self.cfg.get("library", ""))
        self.lib_info = {}
        for i, (key, label) in enumerate((("library", "Sembol kütüphanesi:"),
                                          ("pretty_dir", "Footprint kütüphanesi:"),
                                          ("model_dir", "3D model klasörü:"))):
            ttk.Label(bottom, text=label, foreground="#555555").grid(row=i, column=0, sticky="w")
            v = tk.StringVar()
            ttk.Label(bottom, textvariable=v, foreground="#555555",
                      font=("Consolas", 9)).grid(row=i, column=1, sticky="w", padx=4)
            self.lib_info[key] = v
        # Çizim şablonu artık ekranda yok; LCSC'den çizim gelmezse yedek olarak kullanılır
        self.tpl_var = tk.StringVar()
        self.tpl_combo = ttk.Combobox(bottom, textvariable=self.tpl_var, state="readonly")
        self.refresh_templates()
        self.set_template("direnc")
        self.save_btn = ttk.Button(bottom, text="Kütüphaneye kaydet", command=self.save)
        self.save_btn.grid(row=0, column=3, rowspan=3, sticky="ns", padx=(12, 0))
        L += [self.save_btn]
        self._update_lib_info()

        # BOM stok taraması
        ttk.Label(bottom, text="BOM:").grid(row=3, column=0, sticky="w", pady=(4, 0))
        bomf = ttk.Frame(bottom)
        bomf.grid(row=3, column=1, sticky="ew", padx=4, pady=(4, 0))
        self.bom_var = tk.StringVar(value=self.cfg.get("bom_path", ""))
        w5 = ttk.Entry(bomf, textvariable=self.bom_var)
        w5.pack(side="left", fill="x", expand=True)
        ttk.Label(bomf, text="Üretici no sütunu:").pack(side="left", padx=(8, 2))
        self.bom_mpn_var = tk.StringVar(value=self.cfg.get("bom_mpn_col", ""))
        w6 = ttk.Entry(bomf, textvariable=self.bom_mpn_var, width=4)
        w6.pack(side="left")
        ttk.Label(bomf, text="Digi-Key no sütunu:").pack(side="left", padx=(8, 2))
        self.bom_dk_var = tk.StringVar(value=self.cfg.get("bom_dk_col") or self.cfg.get("bom_col", ""))
        w6b = ttk.Entry(bomf, textvariable=self.bom_dk_var, width=4)
        w6b.pack(side="left")
        L.append(w6b)
        bomb = ttk.Frame(bottom)
        bomb.grid(row=3, column=2, sticky="w", pady=(4, 0))
        w7 = ttk.Button(bomb, text="Seç...", command=self.pick_bom)
        w7.pack(side="left")
        L += [w5, w6, w7]
        self.bom_btn = ttk.Button(bomb, text="Stok tara", command=self.bom_toggle)
        self.bom_btn.pack(side="left")
        self.bom_stop = None
        bottom.columnconfigure(1, weight=1)

        pw = ttk.Panedwindow(r, orient="horizontal")
        pw.pack(side="top", fill="both", expand=True, padx=8)
        left = ttk.Frame(pw, padding=(0, 0, 8, 0))
        right = ttk.Frame(pw)
        pw.add(left, weight=3)
        pw.add(right, weight=2)
        self.pw, self.left = pw, left

        ttk.Label(left, text="Sembol adı", font=("TkDefaultFont", 9, "bold")
                  ).grid(row=0, column=0, sticky="w", pady=2)
        self.name_var = tk.StringVar()
        w8 = ttk.Entry(left, textvariable=self.name_var)
        w8.grid(row=0, column=1, sticky="ew", pady=2)
        L.append(w8)
        IMG_ROWS = 7     # resmin yanındaki satırlar kısa; altındakiler resim sütununa da uzanır
        for i, f in enumerate(FIELD_NAMES, start=1):
            span = 1 if i < IMG_ROWS else 2
            ttk.Label(left, text=f).grid(row=i, column=0, sticky="w", padx=(0, 8))
            v = tk.StringVar()
            self.vars[f] = v
            if f in ("Footprint", "Distributor Number", "Distributor Number 2"):
                w = ttk.Combobox(left, textvariable=v)
                self.combos[f] = w
                w.grid(row=i, column=1, columnspan=span, sticky="ew", pady=1)
            elif f == "Datasheet":
                # KiCad'deki gibi: kutunun sağında tıklanınca bağlantıyı açan dünya ikonu
                cell = ttk.Frame(left)
                cell.grid(row=i, column=1, columnspan=span, sticky="ew", pady=1)
                self._globe = self._globe_icon(cell)
                self._globe.pack(side="right", padx=(4, 0))
                w = ttk.Entry(cell, textvariable=v)
                w.pack(side="left", fill="x", expand=True)
            else:
                w = ttk.Entry(left, textvariable=v)
                w.grid(row=i, column=1, columnspan=span, sticky="ew", pady=1)
            L.append(w)
        left.columnconfigure(1, weight=1)

        # Kaydederken açılan "terminal" paneli (son alanın altı); işlem bitince kaybolur
        self._log_q = queue.Queue()
        self._log_on, self._log_has_err, self._log_last = False, False, None
        self.log_frame = ttk.Frame(left)
        self.log_frame.grid(row=len(FIELD_NAMES) + 1, column=0, columnspan=3, sticky="ew", pady=(10, 0))
        hdr = ttk.Frame(self.log_frame)
        hdr.pack(fill="x")
        self.log_title = tk.StringVar(value="")
        ttk.Label(hdr, textvariable=self.log_title, font=("TkDefaultFont", 9, "bold")).pack(side="left")
        ttk.Button(hdr, text="✕", width=3, command=self.log_close).pack(side="right")
        lf = ttk.Frame(self.log_frame)
        lf.pack(fill="x")
        self.log_text = tk.Text(lf, height=8, width=20, wrap="word", bg="#1e1e1e", fg="#d4d4d4",
                                insertbackground="#d4d4d4", font=("Consolas", 9), relief="flat",
                                state="disabled", padx=6, pady=4)
        lsb = ttk.Scrollbar(lf, command=self.log_text.yview)
        self.log_text.configure(yscrollcommand=lsb.set)
        lsb.pack(side="right", fill="y")
        self.log_text.pack(side="left", fill="x", expand=True)
        self.log_text.tag_configure("step", foreground="#4fc1ff")
        self.log_text.tag_configure("ok", foreground="#89d185")
        self.log_text.tag_configure("err", foreground="#f48771")
        self.log_text.tag_configure("warn", foreground="#e5c07b")
        self.log_frame.grid_remove()

        # Parça resmi: alanların sağında, üstte. Üstüne gelince büyür, tıklayınca tarayıcıda açılır
        imgcol = ttk.Frame(left)
        imgcol.grid(row=0, column=2, rowspan=IMG_ROWS, sticky="n", padx=(10, 0), pady=2)
        box = tk.Frame(imgcol, width=132, height=132, bg="white", highlightthickness=1,
                       highlightbackground="#b0b0b0")
        box.pack()
        box.pack_propagate(False)
        self.img_label = tk.Label(box, text="(resim yok)", bg="white", fg="gray", cursor="hand2")
        self.img_label.pack(fill="both", expand=True)
        self.img_src_var = tk.StringVar(value="")
        ttk.Label(imgcol, textvariable=self.img_src_var, foreground="gray", justify="center",
                  wraplength=135).pack(pady=(4, 0))
        self.img_label.bind("<Button-1>", lambda e: self._open_part_image())
        self.img_label.bind("<Enter>", lambda e: (
            self.set_status("Resim: üstünde dur = büyüt, tıkla = tarayıcıda aç"),
            self.img_tip.schedule("panel", self._img_urls[1], e.x_root, e.y_root, delay=250)
            if self._img_urls[1] else None))
        self.img_label.bind("<Leave>", lambda e: self.img_tip.hide())

        ttk.Label(right, text="Stok ve teknik bilgi (kütüphaneye yazılmaz)").pack(anchor="w")
        tf = ttk.Frame(right)
        tf.pack(fill="both", expand=True)
        self.info = tk.Text(tf, wrap="word", font=("Consolas", 9))
        sb = ttk.Scrollbar(tf, command=self.info.yview)
        self.info.configure(yscrollcommand=sb.set, state="disabled")
        sb.pack(side="right", fill="y")
        self.info.pack(side="left", fill="both", expand=True)

    # --- ürün resimleri ---
    def _need_pil(self):
        """JPG resimler için Pillow gerekir; yoksa bir kez yüklemeyi önerir."""
        if self._pil is None:
            mod = ensure_package("PIL", "pillow", "\n(Parça resimlerini göstermek için gerekiyor.)")
            if mod is None:
                self._pil = False
            else:
                from PIL import Image, ImageTk
                self._pil = (Image, ImageTk)
        return self._pil or None

    def load_image(self, url, size, cb):
        """Resmi (önbellekten ya da arka planda indirerek) size×size içine sığdırır;
        cb(PhotoImage veya None) ana iş parçacığında çağrılır."""
        if not url or not self._need_pil():
            cb(None)
            return
        Image, ImageTk = self._pil

        def deliver(img):
            if img is None:
                cb(None)
                return
            im = img.copy()
            im.thumbnail((size, size))
            cb(ImageTk.PhotoImage(im))

        if url in self._img_cache:
            deliver(self._img_cache[url])
            return
        waiting = self._img_waiting.setdefault(url, [])
        waiting.append(deliver)
        if len(waiting) > 1:
            return      # aynı resim zaten iniyor

        def work():
            img = None
            try:
                r = self.api.http.get(url, timeout=15, headers={"User-Agent": HTTP_UA,
                                                               "Accept": "image/*,*/*;q=0.8"})
                if r.status_code == 200 and r.content:
                    im = Image.open(io.BytesIO(r.content))
                    im.load()
                    img = im if im.mode in ("RGB", "RGBA") else im.convert("RGBA")
                else:
                    log_error(f"Resim alınamadı: {url}  HTTP {r.status_code}, "
                              f"{r.headers.get('Content-Type', '?')}, {len(r.content or b'')} bayt")
            except Exception:  # noqa
                log_error(f"Resim alınamadı: {url}\n" + traceback.format_exc())

            def done():
                self._img_cache[url] = img
                for fn in self._img_waiting.pop(url, []):
                    try:
                        fn(img)
                    except Exception:  # noqa
                        log_error(traceback.format_exc())
            self.root.after(0, done)
        threading.Thread(target=work, daemon=True).start()

    def set_part_image(self, urls, load=True):
        """Ana paneldeki resmi ayarlar. urls = (küçük, büyük, kaynak)."""
        self._img_urls = urls
        small, big, src = urls
        self.img_label.configure(image="", text=tr("(resim yok)" if not big else
                                 ("yükleniyor…" if load else "(gezinmede yüklenir)")))
        self.img_label.image = None
        self.img_src_var.set(tr(f"{src} resmi (temsilî)") if big else "")
        if not big or not load:
            return

        def got(photo):
            if self._img_urls is not urls:
                return      # bu arada başka parçaya geçildi
            if photo:
                self.img_label.configure(image=photo, text="")
                self.img_label.image = photo
            else:
                self.img_label.configure(text=tr("resim alınamadı" if self._pil is not False
                                         else "Pillow yüklü değil"))
        self.load_image(big, 124, got)

    def _open_part_image(self):
        if self._img_urls[1]:
            webbrowser.open(self._img_urls[1])

    # --- fare: sağ tık menüsü, datasheet bağlantısı ---
    def _globe_icon(self, parent, size=18):
        """Küçük dünya ikonu (çizim; emoji Windows'taki Tk'de düzgün görünmeyebilir)."""
        try:
            bg = ttk.Style().lookup("TFrame", "background") or parent.winfo_toplevel().cget("bg")
        except tk.TclError:
            bg = None
        c = tk.Canvas(parent, width=size, height=size, highlightthickness=0, bd=0,
                      cursor="hand2", **({"bg": bg} if bg else {}))
        p, e = 2, size - 2                     # dış daire sınırı
        mid, col = size / 2, "#1a5fb4"
        c.create_oval(p, p, e, e, outline=col, width=1.5)                       # dünya
        c.create_oval(mid - 3.5, p, mid + 3.5, e, outline=col, width=1)          # boylam
        c.create_line(mid, p, mid, e, fill=col)                                  # başlangıç meridyeni
        c.create_line(p, mid, e, mid, fill=col)                                  # ekvator
        c.create_line(p + 1.6, mid - 4, e - 1.6, mid - 4, fill=col)              # enlemler
        c.create_line(p + 1.6, mid + 4, e - 1.6, mid + 4, fill=col)
        c.bind("<Button-1>", lambda ev: self.open_datasheet())
        c.bind("<Enter>", lambda ev: self.set_status("Datasheet bağlantısını tarayıcıda aç"))
        return c

    def open_datasheet(self):
        url = self.vars["Datasheet"].get().strip()
        if url.startswith("//"):
            url = "https:" + url
        if not re.match(r"https?://", url, re.I):
            messagebox.showinfo("Datasheet", "Datasheet alanında açılabilecek bir bağlantı yok "
                                             "(http:// veya https:// ile başlamalı).")
            return
        webbrowser.open(url)

    def _install_context_menu(self):
        """Tüm metin kutularında sağ tık: Kes / Kopyala / Yapıştır / Tümünü seç."""
        self._ctx = tk.Menu(self.root, tearoff=0)
        for cls in ("TEntry", "TCombobox", "Text"):
            self.root.bind_class(cls, "<Button-3>", self._show_ctx, add="+")
        for cls in ("TEntry", "TCombobox"):
            self.root.bind_class(cls, "<Control-a>", self._select_all_event, add="+")

    @staticmethod
    def _select_all_event(e):
        try:
            e.widget.select_range(0, "end")
            e.widget.icursor("end")
        except tk.TclError:
            pass
        return "break"

    def _show_ctx(self, e):
        w = e.widget
        is_text = isinstance(w, tk.Text)

        def selected():
            try:
                if is_text:
                    return w.get("sel.first", "sel.last")
                if w.selection_present():
                    return w.selection_get()
            except tk.TclError:
                pass
            return ""

        def whole():
            try:
                return w.get("1.0", "end-1c") if is_text else w.get()
            except tk.TclError:
                return ""

        def editable():
            try:
                if is_text:
                    return str(w.cget("state")) == "normal"
                return not (w.instate(["disabled"]) or w.instate(["readonly"]))
            except tk.TclError:
                return False

        def copy():
            txt = selected() or whole()     # seçim yoksa kutunun tamamı
            if txt:
                self.root.clipboard_clear()
                self.root.clipboard_append(txt)

        def select_all():
            try:
                if is_text:
                    w.tag_add("sel", "1.0", "end-1c")
                else:
                    w.select_range(0, "end")
                    w.icursor("end")
            except tk.TclError:
                pass

        try:
            has_clip = bool(self.root.clipboard_get())
        except tk.TclError:
            has_clip = False
        can_edit, sel = editable(), selected()
        m = self._ctx
        m.delete(0, "end")
        m.add_command(label=tr("Kes"), command=lambda: w.event_generate("<<Cut>>"),
                      state="normal" if (can_edit and sel) else "disabled")
        m.add_command(label=tr("Kopyala" if sel else "Tümünü kopyala"), command=copy,
                      state="normal" if (sel or whole()) else "disabled")
        m.add_command(label=tr("Yapıştır"), command=lambda: w.event_generate("<<Paste>>"),
                      state="normal" if (can_edit and has_clip) else "disabled")
        m.add_separator()
        m.add_command(label=tr("Tümünü seç"), command=select_all)
        if w is getattr(self, "_ds_widget", None) or (not is_text and re.match(r"(https?:)?//", whole())):
            m.add_separator()
            m.add_command(label=tr("Bağlantıyı tarayıcıda aç"),
                          command=lambda: webbrowser.open(("https:" + whole()) if whole().startswith("//")
                                                          else whole()))
        try:
            w.focus_set()
        except tk.TclError:
            pass
        try:
            m.tk_popup(e.x_root, e.y_root)
        finally:
            m.grab_release()

    # --- yardımcılar ---
    def set_status(self, text):
        self.status_var.set(tr(text))

    def set_info(self, text):
        self.info.configure(state="normal")
        self.info.delete("1.0", "end")
        self.info.insert("1.0", tr(text))
        self.info.configure(state="disabled")

    def run_on_main(self, func, *args):
        """İş parçacığından ana pencerede bir işlem çalıştırıp sonucunu bekler."""
        ev, box = threading.Event(), {}

        def runner():
            try:
                box["r"] = func(*args)
            finally:
                ev.set()
        self.root.after(0, runner)
        ev.wait()
        return box.get("r")

    def choose_dialog(self, title, options):
        d = tk.Toplevel(self.root)
        d.title(title)
        d.transient(self.root)
        ttk.Label(d, text=title + " (çift tıkla veya Seç)", padding=6).pack(anchor="w")
        lb = tk.Listbox(d, width=110, height=min(15, max(3, len(options))))
        for o in options:
            lb.insert("end", o)
        lb.pack(fill="both", expand=True, padx=6)
        lb.selection_set(0)
        res = {"i": None}
        imgs = getattr(options, "images", None)
        if imgs:
            ttk.Label(d, text="Fareyle bir satırın üstünde durunca parçanın resmi görünür "
                              "(distribütör resmi, temsilî olabilir).",
                      foreground="gray", padding=(6, 2)).pack(anchor="w")

            def motion(e):
                i = lb.nearest(e.y)
                bb = lb.bbox(i)
                if bb and bb[1] <= e.y <= bb[1] + bb[3] and i < len(imgs):
                    self.img_tip.schedule(("liste", i), imgs[i] or "", e.x_root, e.y_root)
                else:
                    self.img_tip.hide()
            lb.bind("<Motion>", motion)
            lb.bind("<Leave>", lambda e: self.img_tip.hide())
            d.bind("<Destroy>", lambda e: self.img_tip.hide() if e.widget is d else None, add="+")

        def ok(*_):
            sel = lb.curselection()
            res["i"] = sel[0] if sel else None
            d.destroy()
        bf = ttk.Frame(d, padding=6)
        bf.pack(fill="x")
        ttk.Button(bf, text="Seç", command=ok).pack(side="right")
        ttk.Button(bf, text="Vazgeç", command=d.destroy).pack(side="right", padx=4)
        lb.bind("<Double-Button-1>", ok)
        d.bind("<Return>", ok)
        d.bind("<Escape>", lambda e: d.destroy())
        tr_widgets(d)
        center_on(d, self.root)
        d.grab_set()
        lb.focus_set()
        self.root.wait_window(d)
        return res["i"]

    LIST_COLS = (("mfr", "Üretici", 130), ("mpn", "Üretici no", 170),
                 ("stock", "Stok", 80), ("price", "Birim fiyat", 80),
                 ("desc", "Açıklama", 330))

    def list_dialog(self, query, prods, total, dk_sorted):
        """V6.x liste araması penceresi. Seçilen Digi-Key ürününü (dict) ya da None döndürür."""
        d = tk.Toplevel(self.root)
        d.title(tr(f"Digi-Key liste araması: {query}"))
        d.withdraw()
        d.transient(self.root)
        # ana pencerenin üstünde, ortalı açılır (ekran dışına taşmaz)
        self.root.update_idletasks()
        W, H = 1250, 620
        x = self.root.winfo_rootx() + (self.root.winfo_width() - W) // 2
        y = self.root.winfo_rooty() + (self.root.winfo_height() - H) // 3
        x = min(max(0, x), max(0, self.root.winfo_screenwidth() - W))
        y = min(max(0, y), max(0, self.root.winfo_screenheight() - H - 40))
        d.geometry(f"{W}x{H}+{x}+{y}")
        items = list(prods)
        state = {"total": total, "busy": False, "pick": None, "q": query, "sorted": dk_sorted,
                 "items": items}
        self.last_list = state      # sayfalar ve yeni aramalar bu kayda işlenir

        # Yeni arama: pencereyi kapatmadan başka ürün aranır (ana ekrandaki gibi)
        sbar = ttk.Frame(d, padding=(6, 6, 6, 0))
        sbar.pack(fill="x")
        ttk.Label(sbar, text="Parça no:").pack(side="left")
        q_var = tk.StringVar(value=query)
        q_ent = ttk.Entry(sbar, textvariable=q_var, width=42)
        q_ent.pack(side="left", padx=4)
        s_btn = ttk.Button(sbar, text="Ara")
        s_btn.pack(side="left", padx=4)

        head = ttk.Frame(d, padding=6)
        head.pack(fill="x")
        info_var = tk.StringVar()
        ttk.Label(head, textvariable=info_var).pack(side="left")
        ttk.Label(d, text="Çift tıkla / Enter = seç ve ana ekrana aktar.  Sağ tık = kopyala / "
                          "tarayıcıda aç.  Fareyle satırın üstünde dur = resim.",
                  foreground="gray", padding=(6, 0)).pack(anchor="w")

        pw = ttk.Panedwindow(d, orient="horizontal")
        pw.pack(fill="both", expand=True, padx=6, pady=4)
        lf, rf = ttk.Frame(pw), ttk.Frame(pw)
        pw.add(lf, weight=3)
        pw.add(rf, weight=1)
        tv = ttk.Treeview(lf, columns=[c[0] for c in self.LIST_COLS], show="headings",
                          selectmode="browse")
        sb = ttk.Scrollbar(lf, command=tv.yview)
        tv.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        tv.pack(side="left", fill="both", expand=True)
        ttk.Label(rf, text="Özellikler").pack(anchor="w")
        props = tk.Text(rf, wrap="word", font=("Consolas", 9), width=44, state="disabled")
        props.pack(fill="both", expand=True)

        def price(p):
            v = p.get("UnitPrice")
            return f"{v:.4f}" if isinstance(v, (int, float)) and v else ""

        def row(p):
            desc = clean((p.get("Description") or {}).get("ProductDescription"))
            return (dk_manufacturer(p), clean(p.get("ManufacturerProductNumber")),
                    f"{p.get('QuantityAvailable') or 0:,}".replace(",", "."), price(p), desc)

        def fill():
            tv.delete(*tv.get_children())
            for i, p in enumerate(items):
                tv.insert("", "end", iid=str(i), values=row(p))
            s = tr("stoğa göre sıralı" if state["sorted"] else
                   "UYARI: Digi-Key sıralamayı kabul etmedi, sadece yüklenen sayfalar sıralı")
            info_var.set(tr(f"{len(items)} / {state['total']} ürün gösteriliyor ({s})."))
            more.state(["!disabled"] if len(items) < state["total"] else ["disabled"])
            if items and not tv.selection():
                tv.selection_set("0")
                tv.focus("0")

        sort_dir = {}

        def sort_by(col):
            rev = sort_dir[col] = not sort_dir.get(col, col == "stock")
            keyf = {"stock": lambda p: p.get("QuantityAvailable") or 0,
                    "price": lambda p: p.get("UnitPrice") or 0}.get(
                col, lambda p: row(p)[[c[0] for c in self.LIST_COLS].index(col)].lower())
            items.sort(key=keyf, reverse=rev)
            fill()
        cur_code = self.cfg.get("currency") or "EUR"
        for c, label, w in self.LIST_COLS:
            label = tr(f"Birim fiyat ({cur_code})") if c == "price" else tr(label)
            tv.heading(c, text=label, command=lambda c=c: sort_by(c))
            tv.column(c, width=w, anchor="e" if c in ("stock", "price") else "w",
                      stretch=(c == "desc"))

        def cur():
            sel = tv.selection()
            return items[int(sel[0])] if sel else None

        def show_props(p):
            lines = [f"Üretici    : {dk_manufacturer(p)}",
                     f"Üretici no : {clean(p.get('ManufacturerProductNumber'))}",
                     f"Digi-Key no: {', '.join(dk_variation_numbers(p))}",
                     f"Stok       : {p.get('QuantityAvailable') or 0}",
                     f"Durum      : {clean((p.get('ProductStatus') or {}).get('Status'))}",
                     f"Kategori   : {' > '.join(dk_category_names(p))}", ""]
            for k, v in dk_params(p).items():
                lines.append(f"{k}: {v}")
            dd = clean((p.get("Description") or {}).get("DetailedDescription"))
            if dd:
                lines += ["", dd]
            props.configure(state="normal")
            props.delete("1.0", "end")
            props.insert("1.0", "\n".join(lines))
            props.configure(state="disabled")
        tv.bind("<<TreeviewSelect>>", lambda e: cur() and show_props(cur()))

        hover = {"iid": None}

        def motion(e):
            iid = tv.identify_row(e.y)
            if not iid:
                self.img_tip.hide()
                return
            p = items[int(iid)]
            if hover["iid"] != iid:
                hover["iid"] = iid
                show_props(p)           # fareyle gezerken özellikler de güncellenir
            self.img_tip.schedule(("dklist", iid), part_image_urls("dk", p)[1],
                                  e.x_root, e.y_root)
        tv.bind("<Motion>", motion)
        tv.bind("<Leave>", lambda e: (self.img_tip.hide(), hover.update(iid=None),
                                      cur() and show_props(cur())))

        def copy(text):
            if text:
                d.clipboard_clear()
                d.clipboard_append(text)
                self.set_status(f"Kopyalandı: {text}")

        def open_url(u):
            if u:
                webbrowser.open(u)
        menu = tk.Menu(d, tearoff=0)

        def popup(e):
            iid = tv.identify_row(e.y)
            if not iid:
                return
            tv.selection_set(iid)
            p = items[int(iid)]
            mpn = clean(p.get("ManufacturerProductNumber"))
            dks = dk_variation_numbers(p)
            menu.delete(0, "end")
            menu.add_command(label=tr("Üretici numarasını kopyala"), command=lambda: copy(mpn))
            menu.add_command(label=tr("Digi-Key numarasını kopyala"),
                             command=lambda: copy(dks[0] if dks else ""),
                             state="normal" if dks else "disabled")
            menu.add_command(label=tr("Satırı kopyala"), command=lambda: copy("\t".join(row(p))))
            menu.add_separator()
            menu.add_command(label=tr("Digi-Key sayfasını tarayıcıda aç"),
                             command=lambda: open_url(clean(p.get("ProductUrl"))),
                             state="normal" if p.get("ProductUrl") else "disabled")
            menu.add_command(label=tr("Datasheet'i aç"),
                             command=lambda: open_url(clean(p.get("DatasheetUrl"))),
                             state="normal" if p.get("DatasheetUrl") else "disabled")
            menu.add_separator()
            for kind, name in (("mouser", "Mouser"), ("lcsc", "LCSC")):
                menu.add_command(label=tr(f"{name}'da tarayıcıda aç (test)"),
                                 command=lambda k=kind: open_url(dk_open_url(k, mpn, self.cfg)))
            menu.tk_popup(e.x_root, e.y_root)
        tv.bind("<Button-3>", popup)
        tv.bind("<Control-c>", lambda e: cur() and copy(clean(cur().get("ManufacturerProductNumber"))))

        def ok(*_):
            p = cur()
            if p:
                state["pick"] = p
                d.destroy()
        tv.bind("<Double-Button-1>", lambda e: tv.identify_row(e.y) and ok())
        tv.bind("<Return>", ok)
        d.bind("<Escape>", lambda e: d.destroy())
        d.bind("<Destroy>", lambda e: self.img_tip.hide() if e.widget is d else None, add="+")

        def load_more():
            if state["busy"]:
                return
            state["busy"] = True
            more.state(["disabled"])
            info_var.set(tr("Sonraki 50 ürün yükleniyor (1 sorgu)..."))

            def work():
                try:
                    new, tot, _s, _e = self.api.dk_list(state["q"], len(items))
                    err = None
                except Exception as ex:  # noqa
                    new, tot, err = [], state["total"], str(ex)

                def done():
                    state["busy"] = False
                    if not d.winfo_exists():
                        return
                    if err:
                        messagebox.showerror("Digi-Key", err, parent=d)
                    have = {norm(p.get("ManufacturerProductNumber")) + "|" + dk_manufacturer(p)
                            for p in items}
                    items.extend(p for p in new if norm(p.get("ManufacturerProductNumber"))
                                 + "|" + dk_manufacturer(p) not in have)
                    state["total"] = tot if new else len(items)
                    fill()
                self.root.after(0, done)
            threading.Thread(target=work, daemon=True).start()

        def new_search(*_):
            q = q_var.get().strip()
            if not q or state["busy"]:
                return "break"
            state["busy"] = True
            s_btn.state(["disabled"])
            more.state(["disabled"])
            info_var.set(tr("Digi-Key liste araması..."))

            def work():
                try:
                    res, err = self.api.dk_list(q), None
                except Exception as ex:  # noqa
                    res, err = None, str(ex)

                def done():
                    state["busy"] = False
                    if not d.winfo_exists():
                        return
                    s_btn.state(["!disabled"])
                    if err or not res[0]:
                        messagebox.showerror("Digi-Key", err or
                                             tr(f"Digi-Key'de stokta '{q}' için sonuç yok."), parent=d)
                        fill()
                        return
                    new, tot, srt, _e = res
                    items[:] = new
                    state.update(q=q, total=tot, sorted=srt)
                    sort_dir.clear()
                    d.title(tr(f"Digi-Key liste araması: {q}"))
                    tv.selection_remove(tv.selection())
                    fill()
                    tv.yview_moveto(0)
                    if items:
                        show_props(items[0])
                self.root.after(0, done)
            threading.Thread(target=work, daemon=True).start()
            return "break"      # Enter, pencerenin "seç" kısayolunu tetiklemesin
        s_btn.configure(command=new_search)
        q_ent.bind("<Return>", new_search)

        bf = ttk.Frame(d, padding=6)
        bf.pack(fill="x")
        more = ttk.Button(bf, text="Daha fazla (50)", command=load_more)
        more.pack(side="left")
        ttk.Button(bf, text="Seç", command=ok).pack(side="right")
        ttk.Button(bf, text="Vazgeç", command=d.destroy).pack(side="right", padx=4)
        fill()
        tr_widgets(d)
        d.deiconify()
        d.grab_set()
        tv.focus_set()
        self.root.wait_window(d)
        return state["pick"]

    # --- işlemler ---
    def clear(self):
        for f in FIELD_NAMES:
            self.vars[f].set(TEMPLATE_VALUES[f] if f in KEEP_TEMPLATE_VALUE else "")
        for i, nm in enumerate(dist_order(self.cfg)):
            self.vars[DIST_SLOTS[i][0]].set(nm)
        self.name_var.set("")
        self.combos["Distributor Number"]["values"] = []
        self.combos["Distributor Number 2"]["values"] = []
        self.combos["Footprint"]["values"] = self.fp_values(self.fp_list())
        self.set_info("")
        self.set_part_image(("", "", ""))
        self.set_status("Hazır.")

    def fp_list(self):
        return list_footprints(self.cfg.get("pretty_dir", ""))

    def fp_values(self, names):
        nick = pretty_nickname(self.cfg.get("pretty_dir", "")) if self.cfg.get("pretty_dir") else ""
        return [f"{nick}:{n}" for n in names]

    def search(self):
        query = self.q_var.get().strip()
        if not query or self.busy:
            return
        if not (self.api.mouser_ok() or self.api.dk_ok() or self.api.farnell_ok()
                or self.api.lcsc_ok()):
            messagebox.showwarning("Ayar eksik", "Önce Ayarlar'dan API bilgilerini gir.")
            return
        self.busy = True
        self.search_btn.state(["disabled"])
        self.set_status("Aranıyor...")
        threading.Thread(target=self._worker, args=(query, {tr(x): x for x in SEARCH_MODES}.get(self.mode_var.get(), "Otomatik")),
                         daemon=True).start()

    def _finish_pick(self, p):
        """Listeden seçilen Digi-Key ürününü ana ekrana aktarır (diğerleri üretici no ile)."""
        dkno = (dk_variation_numbers(p) or [clean(p.get("ManufacturerProductNumber"))])[0]
        res = search_part(
            self.api, dkno, "Digi-Key no",
            lambda t, o: self.run_on_main(self.choose_dialog, t, o),
            lambda s: self.root.after(0, self.set_status, s), dk_product=p)
        self.root.after(0, self._apply, res)

    def open_last_list(self):
        """Liste görünümünü açar. Son liste araması varsa kayıttan (sorgu harcamadan) gelir."""
        if self.busy:
            return
        if not self.api.dk_ok():
            messagebox.showwarning("Ayar eksik", "Liste görünümü için Ayarlar'dan Digi-Key bilgilerini gir.")
            return
        # Bu oturumda arama yapıldıysa yüklenen tüm sayfalarıyla geri gelir; yoksa boş açılır
        c = self.last_list or {"q": self.q_var.get().strip(), "items": [], "total": 0, "sorted": True}
        self.busy = True
        self.search_btn.state(["disabled"])
        self._t0 = time.time()

        def work():
            try:
                p = self.run_on_main(self.list_dialog, c["q"], c["items"], c["total"], c["sorted"])
                if p is None:
                    raise SearchCancelled()
                self._finish_pick(p)
            except SearchCancelled:
                self.root.after(0, self._cancelled)
            except Exception as e:  # noqa
                msg = str(e) if isinstance(e, ApiError) else f"{type(e).__name__}: {e}"
                self.root.after(0, self._fail, msg)
        threading.Thread(target=work, daemon=True).start()

    def _wants_list(self, query, mode):
        """Liste penceresi açılsın mı? Numara biçimindeki girişler doğrudan aranır."""
        if not self.api.dk_ok():
            return False
        if mode == "Liste araması":
            return True
        if mode != "Otomatik":
            return False
        nq = norm(query)
        return not (re.match(r"^C\d{2,}$", nq) or nq.endswith("-ND")
                    or MOUSER_NO_RE.match(query.strip()) or FARNELL_NO_RE.match(nq))

    def _worker(self, query, mode):
        self._t0 = time.time()
        try:
            if self._wants_list(query, mode):
                self.root.after(0, self.set_status, "Digi-Key liste araması...")
                prods, total, dk_sorted, exact = self.api.dk_list(query)
                if not prods:
                    raise ApiError(f"Digi-Key'de stokta '{query}' için sonuç yok.")
                # Otomatik modda tek tam eşleşme varsa pencere açılmaz
                if mode == "Otomatik" and exact == 1:
                    p = prods[0]
                else:
                    p = self.run_on_main(self.list_dialog, query, prods, total, dk_sorted)
                    if p is None:
                        raise SearchCancelled()
                self._finish_pick(p)
                return
            res = search_part(
                self.api, query, mode,
                lambda t, o: self.run_on_main(self.choose_dialog, t, o),
                lambda s: self.root.after(0, self.set_status, s))
            self.root.after(0, self._apply, res)
        except SearchCancelled:
            self.root.after(0, self._cancelled)
        except Exception as e:  # noqa
            msg = str(e) if isinstance(e, ApiError) else f"{type(e).__name__}: {e}"
            if requests and isinstance(e, requests.RequestException):
                msg = "Bağlantı hatası: " + str(e)
            self.root.after(0, self._fail, msg)

    def _cancelled(self):
        self.busy = False
        self.search_btn.state(["!disabled"])
        self.set_status("Seçim iptal edildi.")

    def _apply(self, res):
        self.busy = False
        self.search_btn.state(["!disabled"])
        self.nav_hide()            # yeni tek arama: BOM gezinmesi kapanır
        existing = self._show_result(res)
        found = [x for x, k in (("Mouser", "mouser"), ("Digi-Key", "dk"),
                                ("Farnell", "farnell"), ("LCSC", "lcsc"))
                 if res.get(k)]
        msg = f"Bulundu: {', '.join(found)}.  ({time.time() - getattr(self, '_t0', time.time()):.1f} sn)"
        if existing:
            msg += "  UYARI: kütüphanede zaten var!"
            messagebox.showwarning("Parça zaten var",
                                   "Bu parça kütüphanende zaten kayıtlı:\n" + "\n".join(existing))
        self.set_status(msg)

    def _show_result(self, res):
        """Arama sonucunu ekrandaki kutulara ve bilgi paneline yazar.
        Kütüphanede aynı parça varsa sembol adlarını döndürür (uyarı penceresi açmaz)."""
        order = dist_order(self.cfg)
        name, values, tkey = build_values(res, order)
        self._last_res = res                     # V7.11: kayıtta Digi-Key gövde ölçüleri için
        self.clear()
        self.refresh_templates()
        self.set_template(tkey)
        self.name_var.set(name)

        # Footprint: .pretty klasöründen eşleştir; tek kesin eşleşme varsa doldur
        fps = self.fp_list()
        ranked, sure = match_footprints(res, tkey, fps)
        if sure:
            values["Footprint"] = self.fp_values([sure])[0]
        self.combos["Footprint"]["values"] = self.fp_values(ranked + [f for f in fps if f not in ranked])

        for f, val in values.items():
            self.vars[f].set(val)
        dk_field = DIST_SLOTS[order.index("Digikey")][1]
        if dk_field in self.combos:
            self.combos[dk_field]["values"] = dk_variation_numbers(res["dk"]) if res.get("dk") else []

        notes = []
        if not self.cfg.get("pretty_dir"):
            notes.append("Footprint klasörü seçilmemiş (Ayarlar), footprint eşleştirilmedi.")
        elif sure:
            notes.append(f"Footprint eşleşti: {sure}")
        elif ranked:
            notes.append("Footprint için kesin eşleşme yok; adaylar listenin başında: "
                         + ", ".join(ranked[:4]))
        else:
            notes.append("Kütüphanende uygun footprint bulunamadı, alan boş bırakıldı.")
        try:
            existing = find_existing(self.lib_var.get().strip(),
                                     [values[f] for f in PART_NUMBER_FIELDS])
        except Exception:
            existing = []
        if existing:
            notes.append("DİKKAT: Bu parça kütüphanende zaten var: " + "; ".join(existing))
        self.set_info(info_text(dict(res, notes=notes + list(res.get("notes") or []))))
        # Resim: BOM taraması sürerken indirilmez (gezinirken yüklenir)
        self.set_part_image(best_image(res), load=not self.bom_stop)
        return existing

    # --- BOM sonuçları: ekran durumu, kilitleme, gezinme ---
    def _snapshot(self):
        return {"name": self.name_var.get(),
                "values": {f: self.vars[f].get() for f in FIELD_NAMES},
                "tpl_key": self.tpl_key, "custom_gfx": self.custom_gfx,
                "tpl_label": self.tpl_var.get(),
                "combo_values": {f: list(w["values"] or []) for f, w in self.combos.items()},
                "info": self.info.get("1.0", "end-1c"),
                "img": self._img_urls}

    def _restore(self, snap):
        self.refresh_templates()
        self.set_template(snap["tpl_key"])
        self.custom_gfx = snap["custom_gfx"]
        self.tpl_var.set(snap["tpl_label"])
        self.name_var.set(snap["name"])
        for f, v in snap["values"].items():
            self.vars[f].set(v)
        for f, vals in snap["combo_values"].items():
            self.combos[f]["values"] = vals
        self.set_info(snap["info"])
        self.set_part_image(snap.get("img") or ("", "", ""), load=not self.bom_stop)

    def set_locked(self, locked):
        for w in self.lockables:
            try:
                w.state(["disabled"] if locked else ["!disabled"])
            except tk.TclError:
                pass
        self.search_btn.state(["disabled"] if locked else ["!disabled"])

    def nav_hide(self):
        self.bom_items, self.bom_idx = [], -1
        self.nav.pack_forget()

    def nav_update(self):
        if not self.bom_items:
            self.nav.pack_forget()
            return
        it = self.bom_items[self.bom_idx]
        self.nav_var.set(tr(f"BOM parçası {self.bom_idx + 1}/{len(self.bom_items)}  —  Excel satırı {it['row']}: {it['q']}"))
        if not self.nav.winfo_ismapped():
            self.nav.pack(side="top", fill="x", after=self._top)

    def nav_go(self, step):
        if not self.bom_items or self.busy:
            return
        # o anki düzenlemeleri sakla
        self.bom_items[self.bom_idx]["snap"] = self._snapshot()
        self.bom_idx = (self.bom_idx + step) % len(self.bom_items)
        it = self.bom_items[self.bom_idx]
        self._restore(it["snap"])
        self.nav_update()
        stok = ", ".join(f"{n.split()[0]} {it['vals'][k]}" for k, n in zip(BOM_KEYS, BOM_HEADERS))
        self.set_status(f"BOM parça {self.bom_idx + 1}/{len(self.bom_items)}: {it['q']} → {stok}")

    def _bom_show(self, i, n, row, q, vals, res):
        """Tarama sırasında: her parça bulunduğunda ekranı günceller (kutular kilitli)."""
        if not res or not (res.get("dk") or res.get("mouser") or res.get("farnell")
                           or res.get("lcsc")):
            return
        try:
            self._show_result(res)
        except Exception:
            log_error(traceback.format_exc())
            return
        self.bom_items.append({"row": row, "q": q, "vals": vals, "snap": self._snapshot()})
        self.bom_idx = len(self.bom_items) - 1

    def _fail(self, msg):
        self.busy = False
        self.search_btn.state(["!disabled"])
        self.set_status("Hata.")
        messagebox.showerror("Arama hatası", msg)

    # --- BOM stok taraması ---
    def pick_bom(self):
        path = filedialog.askopenfilename(
            title="BOM dosyası",
            filetypes=[("Excel / CSV", "*.xlsx *.xlsm *.csv"), ("Tümü", "*.*")])
        if path:
            self.bom_var.set(path)

    def bom_toggle(self):
        if self.bom_stop:   # tarama sürüyor: durdur
            self.bom_stop.set()
            self.set_status("BOM: durduruluyor (sürmekte olan satır bitince)...")
            return
        if self.busy:
            return
        path = self.bom_var.get().strip()
        mcol, dcol = self.bom_mpn_var.get().strip().upper(), self.bom_dk_var.get().strip().upper()
        if not path or not os.path.exists(path):
            messagebox.showwarning("BOM", "Önce BOM dosyasını seç.")
            return
        if not (mcol or dcol):
            messagebox.showwarning("BOM", "Üretici no veya Digi-Key no sütunundan en az birini gir "
                                          "(ör. A, J). Diğeri boş kalabilir.")
            return
        try:
            mc = col_index(mcol) if mcol else None
            dc = col_index(dcol) if dcol else None
        except ValueError as e:
            messagebox.showwarning("BOM", str(e))
            return
        if mc and mc == dc:
            messagebox.showwarning("BOM", "Üretici no ve Digi-Key no sütunu aynı olamaz.")
            return
        if not (self.api.mouser_ok() or self.api.dk_ok() or self.api.farnell_ok()
                or self.api.lcsc_ok()):
            messagebox.showwarning("Ayar eksik", "Önce Ayarlar'dan API bilgilerini gir.")
            return
        global openpyxl
        if path.lower().endswith((".xlsx", ".xlsm")) and openpyxl is None:
            openpyxl = ensure_package("openpyxl")
            if openpyxl is None:
                return
        self.cfg.update({"bom_path": path, "bom_mpn_col": mcol, "bom_dk_col": dcol})
        save_config(self.cfg)
        try:
            tbl = BomTable(path)
        except Exception as e:
            messagebox.showerror("BOM okunamadı", str(e))
            return

        # 1. satır başlık mı? Tahmin et, kullanıcıya onaylat
        firsts = [(c, cell_text(tbl.get(1, n))) for c, n in ((mcol, mc), (dcol, dc)) if n]
        shown = ", ".join(f"{c}: '{v or '(boş)'}'" for c, v in firsts)
        guess = any(v and not looks_like_part(v) for _c, v in firsts)
        ans = messagebox.askyesnocancel(
            "Başlık satırı",
            f"1. satır → {shown}\n\n"
            f"Bu satır başlık mı?  (Tahminim: {'evet' if guess else 'hayır'})\n\n"
            "Evet: 1. satır atlanır, yeni sütunların adları buraya yazılır.\n"
            "Hayır: 1. satırdan itibaren taranır, sütun adı yazılmaz.",
            default="yes" if guess else "no")
        if ans is None:
            return
        rows = bom_part_rows(tbl, mc, dc, ans)
        if not rows:
            messagebox.showinfo("BOM", "Seçilen sütunlarda dolu hücre bulunamadı.")
            return
        per_row = max(Api.MOUSER_GAP if self.api.mouser_ok() else 0,
                      Api.DK_GAP * 2 if self.api.dk_ok() else 0,
                      Api.LCSC_GAP if self.api.lcsc_ok() else 0)
        mins = max(1, round(len(rows) * per_row / 60))
        fill = []
        if mc and dc:
            fill.append("Boş üretici no ve Digi-Key no hücreleri doldurulur (dolu hücrelere dokunulmaz).")
        msg = (f"{len(rows)} satır taranacak (iki hücresi de boş olan satırlar atlanır).\n"
               f"Tahmini süre: en az ~{mins} dk (Mouser sınırı: dakikada 30 sorgu).\n"
               "Günlük sınır: Mouser ve Digi-Key ~1000, Farnell planına göre, LCSC belgelenmemiş.\n\n"
               "Sonuçlar en sağdaki ilk boş sütunlara yazılır:\n  "
               + " | ".join(n for _k, n in BOM_OUT) + "\n"
               + "".join(f + "\n" for f in fill)
               + "Digi-Key no: Digi-Reel öncelikli; Farnell no: kesik bant öncelikli.\n"
               "Önce .bak yedeği alınır. Dosya Excel'de açıksa kapat.\n"
               "Tarama sırasında ekran her parçayla güncellenir, kutular kilitli kalır; "
               "bitince Önceki/Sonraki ile gezebilirsin.")
        if tbl.kind == "xlsx":
            msg += ("\n\nNot: Excel dosyasındaki resim ve grafikler kaydederken kaybolabilir "
                    "(.bak yedeğinde kalır).")
        if not messagebox.askyesno("BOM taraması", msg + "\n\nBaşlatılsın mı?"):
            return
        del tbl

        self.busy = True
        self.nav_hide()
        self.set_locked(True)
        self.bom_btn.configure(text="Durdur")
        self.bom_stop = threading.Event()
        threading.Thread(target=self._bom_worker, args=(path, mcol, dcol, ans, self.bom_stop),
                         daemon=True).start()

    def _bom_worker(self, path, mcol, dcol, header, stop):
        t0 = time.time()

        def progress(i, n, q, result):
            left = (time.time() - t0) / max(i - 1, 1) * (n - i + 1) / 60 if i > 1 else 0
            txt = f"BOM {i}/{n}: {q}" + (f" → {result}" if result else " ...")
            if i > 1:
                txt += f"   (kalan ~{left:.0f} dk)"
            self.root.after(0, self.set_status, txt)
        try:
            st = scan_bom(self.api, path, mcol, dcol, header, progress, stop,
                          on_result=lambda *a: self.root.after(0, self._bom_show, *a))
            self.root.after(0, self._bom_done, path, st, None, time.time() - t0)
        except Exception as e:  # noqa
            log_error(traceback.format_exc())
            self.root.after(0, self._bom_done, path, None, str(e), time.time() - t0)

    def _bom_done(self, path, st, err, secs):
        self.busy = False
        self.bom_stop = None
        self.set_locked(False)
        self.bom_btn.configure(text="Stok tara")
        if self.bom_items:            # ilk bulunan parçadan gezinmeye başla
            self.bom_items[self.bom_idx]["snap"] = self._snapshot()
            self.bom_idx = 0
            self._restore(self.bom_items[0]["snap"])
            self.nav_update()
        if err:
            self.set_status("BOM: hata.")
            messagebox.showerror("BOM taraması", err)
            return
        letter = lambda n: (letter((n - 1) // 26) if n > 26 else "") + chr(65 + (n - 1) % 26)
        lines = [f"Taranan: {st['tarandı']} / {st['toplam']}  ({secs / 60:.1f} dk)",
                 f"Tüm distribütörlerde stokta: {st['hepsinde_stokta']}",
                 f"Doldurulan boş hücre (üretici no / Digi-Key no): {st['dolduruldu']}",
                 f"Üretici no uyuşmazlığı (Not sütununa bak): {st['uyuşmazlık']}",
                 f"Hata: {st['hata']}",
                 "Sütunlar: " + ", ".join(f"{letter(st['sütunlar'][k])} = {n}" for k, n in BOM_OUT),
                 f"Ekranda gezilebilecek parça: {len(self.bom_items)} (Önceki / Sonraki)",
                 f"Dosya: {path}  (yedek: .bak)"]
        if st["durdu"]:
            lines.insert(0, f"Yarıda kaldı: {st['durdu']}")
        if st["hatalar"]:
            lines += ["", "İlk hatalar:"] + st["hatalar"][:5]
        self.set_status(f"BOM bitti: {st['tarandı']}/{st['toplam']} satır.")
        messagebox.showinfo("BOM taraması", "\n".join(lines))

    # --- çizim şablonu ---
    def refresh_templates(self):
        self.tpl_list = list_templates()
        self.tpl_combo["values"] = [label for _, label in self.tpl_list]

    def set_template(self, key):
        self.custom_gfx = None
        self.tpl_key = key
        label = next((lb for k, lb in self.tpl_list if k == key), key)
        self.tpl_var.set(label)

    def current_gfx(self):
        if self.custom_gfx:
            return self.custom_gfx
        try:
            return load_template_gfx(self.tpl_key)
        except FileNotFoundError:
            ensure_templates()   # silinmişse varsayılanı yeniden yaz
            self.refresh_templates()
            return load_template_gfx(self.tpl_key)

    def open_template_dir(self):
        ensure_templates()
        open_folder(TEMPLATE_DIR)

    def _update_lib_info(self):
        for key, v in self.lib_info.items():
            v.set(self.cfg.get(key) or tr("(Ayarlar'dan seçilmemiş)"))
        lib = self.cfg.get("library") or ""
        self.lib_var.set(lib)
        try:
            self.save_btn.state(["!disabled"] if lib else ["disabled"])
        except tk.TclError:
            pass

    # --- Kaydetme günlüğü ("terminal" paneli) ---
    def log_open(self, title="İşlem kaydı"):
        self._log_on, self._log_has_err, self._log_last = True, False, None
        while not self._log_q.empty():
            try:
                self._log_q.get_nowait()
            except queue.Empty:
                break
        self.log_title.set(tr(title))
        self.log_text.configure(state="normal")
        self.log_text.delete("1.0", "end")
        self.log_text.configure(state="disabled")
        self.log_frame.grid()
        self._fit_for_log()
        self.root.update_idletasks()

    def log_close(self):
        self._log_on = False
        try:
            self.log_frame.grid_remove()
        except tk.TclError:
            pass

    def _fit_for_log(self):
        """Panel sığsın diye gerekirse pencereyi yalnızca aşağı doğru büyütür."""
        try:
            self.root.update_idletasks()
            if self.root.state() == "zoomed":
                return
            need = self.left.winfo_reqheight() - self.pw.winfo_height()
            if need > 0:
                h = min(self.root.winfo_height() + need + 4, self.root.winfo_screenheight() - 80)
                self.root.geometry(f"{self.root.winfo_width()}x{h}")
        except tk.TclError:
            pass

    def log_write(self, text, tag=None):
        """Her iş parçacığından çağrılabilir. Panel açık değilse yok sayılır."""
        if not self._log_on:
            return
        for line in str(text).splitlines():
            if line.strip():
                self._log_q.put((line.rstrip(), tag))
        if threading.current_thread() is threading.main_thread():
            self._log_drain()

    def _log_drain(self):
        """Kuyruktaki satırları panele yazar (yalnızca ana iş parçacığında)."""
        try:
            while True:
                line, tag = self._log_q.get_nowait()
                if line == self._log_last:
                    continue
                self._log_last = line
                if tag == "err":
                    self._log_has_err = True
                self.log_text.configure(state="normal")
                self.log_text.insert("end", "> " + tr(line) + "\n", tag or "")
                self.log_text.see("end")
                self.log_text.configure(state="disabled")
        except queue.Empty:
            pass
        except tk.TclError:
            pass

    def _easyeda(self, lcsc):
        """EasyEDA'dan indirir (geçici klasör). Dönüş: (sonuç sözlüğü, tmpdir) veya (None, None)."""
        self.log_write("JLC2KiCadLib paketi kontrol ediliyor ...", "step")
        if ensure_package("JLC2KiCadLib", "JLC2KiCadLib",
                          "\n(LCSC numarasıyla sembol, footprint ve 3D model indirmek için.)") is None:
            self.log_write("JLC2KiCadLib yok; EasyEDA indirmesi atlandı.", "err")
            return None, None
        import tempfile
        tmp = tempfile.mkdtemp(prefix="easyeda_")
        self.set_status(f"EasyEDA'dan indiriliyor: {lcsc} ...")
        self.log_write(f"EasyEDA'dan indiriliyor: {lcsc} (sembol, footprint, 3D model)", "step")
        self.root.config(cursor="watch")
        box = {}

        def work():
            try:
                box["r"] = easyeda_fetch(lcsc, tmp, self.log_write)
            except BaseException as ex:  # noqa  (SystemExit dahil: iş parçacığı sessizce ölmesin)
                box["e"] = ex
                box["tb"] = traceback.format_exc()
        th = threading.Thread(target=work, daemon=True)
        th.start()
        try:
            if not wait_responsive(lambda: (self._log_drain(), not th.is_alive())[1], timeout=90):
                raise TimeoutError("90 sn içinde cevap gelmedi")
            self._log_drain()
            if "e" in box:
                log_error("EasyEDA:\n" + box.get("tb", ""))
                ex = box["e"]
                raise ex if isinstance(ex, Exception) else RuntimeError(f"indirme kütüphanesi çıktı ({ex!r})")
            r = box["r"]
        except Exception as e:  # noqa
            shutil.rmtree(tmp, ignore_errors=True)
            self.log_write(f"HATA: {e}", "err")
            self.log_write("Yedek şablonla devam ediliyor.", "step")
            messagebox.showwarning("EasyEDA", f"EasyEDA'dan alınamadı ({lcsc}):\n{e}\n\n"
                                              "Yedek şablonla devam ediliyor.")
            return None, None
        finally:
            self.root.config(cursor="")
        self.log_write("İndirme tamamlandı:", "ok")
        self.log_write("  Sembol    : " + ("indirildi" if r["sym"] else "EasyEDA'da yok"))
        self.log_write("  Footprint : " + (r["fp_name"] if r["fp"] else "EasyEDA'da yok"))
        self.log_write("  3D model  : " + (os.path.basename(r["model"]) if r["model"] else "EasyEDA'da yok"))
        try:
            r["gfx"] = easyeda_gfx(r["sym"], lcsc) if r["sym"] else None
            if r["gfx"]:
                self.log_write("Sembol çizimi okundu.")
        except Exception:  # noqa
            log_error("EasyEDA sembolü okunamadı:\n" + traceback.format_exc())
            self.log_write("Sembol çizimi okunamadı; yedek şablon kullanılacak.", "err")
            r["gfx"] = None
        return r, tmp

    def conflict_dialog(self, rows):
        """rows: [{"key","label","new","old","options":[...], "default"}]. Dönüş: {key: seçim} / None."""
        d = tk.Toplevel(self.root)
        d.withdraw()
        d.title(tr("Kütüphanede çakışma var"))
        d.transient(self.root)
        frm = ttk.Frame(d, padding=12)
        frm.pack(fill="both", expand=True)
        ttk.Label(frm, text=tr("Kaydetmeden önce üç yer kontrol edildi. Her satır için ne yapılacağını seç:")
                  ).grid(row=0, column=0, columnspan=4, sticky="w", pady=(0, 8))
        for j, h in enumerate(("Parça", "Eklenecek", "Kütüphanede olan", "Ne yapılsın?")):
            ttk.Label(frm, text=tr(h), font=("TkDefaultFont", 9, "bold")).grid(row=1, column=j, sticky="w", padx=4)
        vars_ = {}
        for i, r in enumerate(rows, start=2):
            ttk.Label(frm, text=tr(r["label"])).grid(row=i, column=0, sticky="nw", padx=4, pady=4)
            ttk.Label(frm, text=r["new"], wraplength=260).grid(row=i, column=1, sticky="nw", padx=4, pady=4)
            ttk.Label(frm, text=tr(r["old"]), wraplength=300, foreground="#8a4b00"
                      ).grid(row=i, column=2, sticky="nw", padx=4, pady=4)
            labels = [tr(o) for o in r["options"]]
            v = tk.StringVar(value=tr(r["default"]))
            ttk.Combobox(frm, textvariable=v, values=labels, state="readonly", width=34
                         ).grid(row=i, column=3, sticky="nw", padx=4, pady=4)
            vars_[r["key"]] = (v, dict(zip(labels, r["options"])))
        ttk.Label(frm, foreground="#555555", justify="left", text=tr(
            "Mevcut olanı kullan: dosyaya dokunulmaz.  Üzerine yaz: eskisi .bak olarak yedeklenir.\n"
            "Yeni adla ekle: sembolde sona üretici no, footprint ve 3D'de LCSC no eklenir.  "
            "Atla: eklenmez.")).grid(row=len(rows) + 2, column=0, columnspan=4, sticky="w", pady=(8, 0))
        res = {"v": None}

        def ok():
            res["v"] = {k: m[v.get()] for k, (v, m) in vars_.items()}
            d.destroy()
        bf = ttk.Frame(frm)
        bf.grid(row=len(rows) + 3, column=0, columnspan=4, sticky="e", pady=(10, 0))
        ttk.Button(bf, text=tr("İptal"), command=d.destroy).pack(side="right")
        ttk.Button(bf, text=tr("Kaydet"), command=ok).pack(side="right", padx=4)
        d.bind("<Escape>", lambda e: d.destroy())
        center_on(d, self.root)
        d.deiconify()
        d.grab_set()
        self.root.wait_window(d)
        return res["v"]

    def _courtyard_fix(self, fp_src, fp_name, model_src, values, name, report):
        """Kayıttan önce EasyEDA footprint'i denetlenir: önce 3D model yerleşimi (V7.9: bacak–pad eşleştirmesi, Z oturtma,
        üç görünümlü ince ayar), sonra courtyard ve attr (V7.8). Dönüş: write_footprint için fix sözlüğü ya da None."""
        try:
            with open(fp_src, encoding="utf-8") as f:
                text = f.read()
        except OSError as e:
            report.append(f"Footprint okunamadı: {e}")
            return None
        xf = None
        wrl = os.path.splitext(model_src)[0] + ".wrl" if model_src else ""
        if wrl and os.path.exists(wrl):
            try:
                g = fp_geometry(text)
                if g["models"]:
                    shapes = wrl_shapes(wrl)
                    prop = propose_placement(shapes, g, g["models"][0])
                    for n in prop["notes"]:
                        self.log_write(f"3D model: {n}", "warn")
                    if prop["changed"]:                      # V7.11: sormadan uygulanır, kayda yazılır
                        xf = (prop["off"], prop["rot"])
                        text = set_model_xf(text, *xf)
                        msg = "3D model yerleşimi düzeltildi: kaydırma {} mm, döndürme {}°".format(
                            " / ".join(_f2(v) for v in prop["off"]), " / ".join(f"{v:g}" for v in prop["rot"]))
                        report.append(msg)
                        self.log_write(msg, "step")
                    else:
                        report.append("3D model yerleşimi: uygun")
            except Exception as e:  # noqa
                log_error(traceback.format_exc())
                report.append(f"3D model yerleşimi denetlenemedi: {e}")
        fix = {"density": None, "attr": False, "bb3": None, "desc": "", "model_xf": xf}
        try:
            self._need_shapely()
            bb3 = model_bbox3(model_src) if model_src else None
            desc = f"{name} {values.get('Description', '')}"
            r = analyze_courtyard(text, bb3, desc, fp_name)
            fix.update(bb3=bb3, desc=desc)
        except Exception as e:  # noqa
            log_error(traceback.format_exc())
            report.append(f"Courtyard denetlenemedi: {e}")
            return fix if xf else None
        dim = lambda b: f"{b[2] - b[0]:.2f}×{b[3] - b[1]:.2f} mm" if b else "yok"   # noqa: E731
        if r["model_note"]:
            self.log_write(f"3D model: {r['model_note']}", "warn")
        if r["status"] == "ok" and not r["attr_new"]:
            report.append(f"Courtyard: uygun ({dim(r['old'])})")
            return fix if xf else None
        ch = self.courtyard_dialog(fp_name, r)
        k = ch["density"]
        if k:
            report.append(f"Courtyard: {r['props'][k]['label']} önerisi yazıldı "
                          f"({dim(r['old'])} → {dim(r['props'][k]['bbox'])})")
        elif r["status"] != "ok":
            report.append(f"Courtyard: gelen hâliyle bırakıldı ({dim(r['old'])})")
        if r["attr_new"]:
            report.append(f"Montaj türü (attr): {r['attr_old'] or 'yok'} → {r['attr_new']}" if ch["attr"]
                          else f"Montaj türü (attr): değiştirilmedi ({r['attr_old'] or 'yok'})")
        fix.update(density=k, attr=ch["attr"])
        return fix

    def _fp_match(self, fp_src, fp_name, pdir, report, model_src=""):
        """İndirilen footprint'in pad düzeni kütüphanedeki footprint'lerle karşılaştırılır (V7.9). Eşleşme varsa yan yana
        gösterilir; kullanıcı seçer. Dönüş: kullanılacak kütüphane footprint adı ya da None (indirileni kullan)."""
        try:
            with open(fp_src, encoding="utf-8") as f:
                new_text = f.read()
            sig = pad_signature(new_text)
        except Exception as e:  # noqa
            report.append(f"Footprint karşılaştırılamadı: {e}")
            return None
        cache = self.__dict__.setdefault("_sig_cache", {})
        cands = []
        for nm in list_footprints(pdir):
            path = os.path.join(pdir, nm + ".kicad_mod")
            try:
                mt = os.path.getmtime(path)
                if cache.get(path, (None,))[0] != mt:
                    with open(path, encoding="utf-8") as f:
                        t = f.read()
                    cache[path] = (mt, pad_signature(t), t)
                _, s2, t = cache[path]
                res = compare_signatures(sig, s2)
                if res:
                    cands.append((nm, t, res))
            except Exception:  # noqa
                continue
        if not cands:
            return None
        # V7.10: gövde (3D) ölçüsü — indirilen: yerleşim düzeltmesinden sonra; kütüphanedeki: kendi 3D modelinden
        dl_dims, dl_xf = None, None
        try:
            g0 = fp_geometry(new_text)
            pts0 = model_points(model_src) if (model_src and g0["models"]) else []
            if pts0:
                wrl = os.path.splitext(model_src)[0] + ".wrl"
                if os.path.exists(wrl):
                    pr = propose_placement(wrl_shapes(wrl), g0, g0["models"][0])
                    dl_xf = (pr["rot"], pr["off"], pr["scale"])
                else:
                    sc, ro, of = _model_xf(g0["models"][0])
                    dl_xf = (ro, of, sc)
                dl_dims = body_dims(pts0, *dl_xf)
        except Exception:  # noqa
            log_error(traceback.format_exc())
        # Referans gövde: Digi-Key (Size / Dimension, Height - Seated (Max)); yoksa EasyEDA modeli
        dk = (getattr(self, "_last_res", None) or {}).get("dk")
        ref = part_body_ref(dk_params(dk)) if dk else None
        ref_is_max = bool(ref and ref[2])
        if ref and dl_dims:
            ref = (ref[0] or dl_dims[0], ref[1] or dl_dims[1], ref[2] or dl_dims[2])
            if ref_is_max and dl_dims[2] > ref[2] + 1.0:
                self.log_write(f"EasyEDA 3D modeli Digi-Key yüksekliğinden uzun ({dl_dims[2]:.1f} / en çok "
                               f"{ref[2]:.1f} mm).", "warn")
                report.append(f"Uyarı: EasyEDA 3D modeli {dl_dims[2]:.1f} mm, Digi-Key en çok {ref[2]:.1f} mm")
        elif not ref:
            ref = dl_dims
        self._body_ref = (ref, ref_is_max)
        paths = self._fp_paths()
        out = []
        for nm, t, res in cands:
            dims = None
            try:
                g2 = fp_geometry(t)
                if g2["models"]:
                    mf = self._resolve_model(g2["models"][0][1], pdir, paths)
                    pts2 = model_points(mf) if mf else []
                    if pts2:
                        sc, ro, of = _model_xf(g2["models"][0])
                        dims = body_dims(pts2, ro, of, sc)
            except Exception:  # noqa
                pass
            res = dict(res, dims=dims, body=body_fits(dims, ref, ref_is_max, res["rot"]))
            if res["kind"] != "numara farklı" and res["body"] is not False:      # uymayanlar gösterilmez
                out.append((nm, t, res))
        hidden = len(cands) - len(out)
        if hidden:
            self.log_write(f"Pad düzeni aynı ama gövdesi uymayan {hidden} footprint gösterilmedi.", "step")
        cands = out
        self._dl_body = (dl_dims, dl_xf)
        if not cands:
            return None
        order = {"aynı": 0, "benzer": 1, "numara farklı": 2}
        cands.sort(key=lambda c: (order[c[2]["kind"]], c[2]["body"] is not True, c[2]["rot"] != 0, c[0] != fp_name,
                                  c[0]))
        self.log_write(f"Kütüphanede aynı pad düzeninde {len(cands)} footprint bulundu.", "step")
        return self.fp_match_dialog(fp_name, new_text, cands, dl_dims)

    def _make_variant_file(self, fp_src, lib_name, pdir, model_src):
        """Kütüphanedeki footprint'in kopyasını (indirilen 3D modelle) geçici klasöre yazar. Dönüş: (dosya, yeni ad)."""
        with open(fp_src, encoding="utf-8") as f:
            dl_text = f.read()
        with open(os.path.join(pdir, lib_name + ".kicad_mod"), encoding="utf-8") as f:
            lib_text = f.read()
        dl_dims, dl_xf = getattr(self, "_dl_body", (None, None))
        h = dl_dims[2] if dl_dims else 0
        base = re.sub(r"_H\d+(\.\d+)?$", "", lib_name) + (f"_H{h:.1f}".replace(".0", "") if h else "_3D")
        vname = free_name(pdir, base, ".kicad_mod", "") if os.path.exists(os.path.join(pdir, base + ".kicad_mod")) \
            else base
        rot, off = (dl_xf[0], dl_xf[1]) if dl_xf else ((0, 0, 0), (0, 0, 0))
        text = make_variant(lib_text, vname, dl_text, os.path.basename(model_src) if model_src else "", rot, off)
        folder = os.path.join(os.path.dirname(fp_src), "fpvar")      # EasyEDA geçici klasörünün içinde
        os.makedirs(folder, exist_ok=True)
        path = os.path.join(folder, vname + ".kicad_mod")
        with open(path, "w", encoding="utf-8", newline="\n") as f:
            f.write(text)
        return path, vname

    def fp_match_dialog(self, new_name, new_text, cands, dl_dims=None):
        """İndirilen footprint ile kütüphanede pad düzeni ve gövdesi uyanları yan yana gösterir.
        Dönüş: ("lib", ad), ("copy", ad) ya da None (indirileni kullan)."""
        d = tk.Toplevel(self.root)
        d.withdraw()
        d.title(tr("Kütüphanede uygun footprint var"))
        d.transient(self.root)
        frm = ttk.Frame(d, padding=10)
        frm.pack(fill="both", expand=True)
        row = ttk.Frame(frm)
        row.pack()
        W, H = 300, 270
        left, right, lst_f = ttk.Frame(row), ttk.Frame(row), ttk.Frame(row)
        left.grid(row=0, column=0, padx=(0, 8), sticky="n")
        right.grid(row=0, column=1, sticky="n")
        lst_f.grid(row=0, column=2, padx=(8, 0), sticky="ns")
        ttk.Label(left, text=tr("İndirilen") + f": {new_name}", font=("TkDefaultFont", 9, "bold")).pack(anchor="w")
        cv1 = tk.Canvas(left, width=W, height=H, background="white", highlightthickness=1,
                        highlightbackground="#bbbbbb")
        cv1.pack()
        i1 = ttk.Label(left, justify="left")
        i1.pack(anchor="w")
        t2 = ttk.Label(right, font=("TkDefaultFont", 9, "bold"))
        t2.pack(anchor="w")
        cv2 = tk.Canvas(right, width=W, height=H, background="white", highlightthickness=1,
                        highlightbackground="#bbbbbb")
        cv2.pack()
        i2 = ttk.Label(right, justify="left")
        i2.pack(anchor="w")
        lb = tk.Listbox(lst_f, width=34, height=14, exportselection=False)
        lb.pack(fill="y", expand=True)
        for nm, _, res in cands:
            lb.insert("end", nm + ("" if res["body"] else "  (3D ?)"))
        ref, ref_is_max = getattr(self, "_body_ref", (None, False))

        def extent(g):
            pb = _bbox([q for p in g["pads"] for q in p]) or (0, 0, 0, 0)
            cx, cy = (pb[0] + pb[2]) / 2, (pb[1] + pb[3]) / 2
            b = _bunion(pb, _bbox(g["crt"]), _bbox(g["body"]), _bbox(g["silk"])) or pb
            return cx, cy, max(abs(b[0] - cx), abs(b[2] - cx), abs(b[1] - cy), abs(b[3] - cy), 0.5)

        def draw(cv, g, E):
            cv.delete("all")
            r = {"geo": g, "props": {}, "old": _bbox(g["crt"]), "pads_bb": _bbox([q for p in g["pads"] for q in p]),
                 "body_bb": _bbox(g["body"]), "model_bb": None, "model_ok": False}
            cx, cy, _ = extent(g)
            P = draw_courtyard(cv, r, W, H, fit=(cx - E, cy - E, cx + E, cy + E))
            if P:
                for pn in g["pad_nodes"]:
                    at = next((x for x in pn if is_node(x, "at") and len(x) > 2), None)
                    if at and str(pn[1]):
                        cv.create_text(*P((float(at[1]), float(at[2]))), text=str(pn[1]), fill="#1a3d8f",
                                       font=("TkDefaultFont", 8, "bold"))
        g1 = fp_geometry(new_text)
        line1 = f"3D: {dims_text(dl_dims)}"
        if ref and ref_is_max:
            size = (f"Ø{ref[0]:.1f}" if ref[0] == ref[1] else f"{ref[0]:.1f} × {ref[1]:.1f}") if ref[0] else "?"
            line1 += "\n" + tr("Digi-Key: {}, en çok {} mm").format(size, f"{ref[2]:.1f}")
        i1.configure(text=line1)
        warn = ttk.Label(frm, foreground="#b00020", justify="left")
        warn.pack(anchor="w", pady=(6, 0))
        res_v = {"v": None}

        def show(*_):
            sel = lb.curselection()
            if not sel:
                return
            nm, text, res = cands[sel[0]]
            g2 = fp_geometry(text)
            E = max(extent(g1)[2], extent(g2)[2])
            draw(cv1, g1, E)
            draw(cv2, g2, E)
            t2.configure(text=tr("Kütüphanende") + f": {nm}")
            i2.configure(text=f"3D: {dims_text(res.get('dims'))}")
            w = []
            if res["kind"] == "benzer":
                w.append(tr("Pad ölçüsü %{} farklı.").format(res["size"]))
            if res["rot"]:
                w.append(tr("{}° dönük (dizgi açısı farkı).").format(res["rot"]))
            if res["drill"]:
                w.append(tr("Delik çapı {} mm farklı.").format(res["drill"]))
            if res["body"] is None:
                w.append(tr("3D ölçüsü karşılaştırılamadı."))
            warn.configure(text="  ".join(w))
            if res["body"] is None and dl_dims:
                b_copy.pack(side="right", padx=4)
            else:
                b_copy.pack_forget()

        def pick(mode):
            sel = lb.curselection()
            if sel:
                res_v["v"] = (mode, cands[sel[0]][0])
            d.destroy()
        bf = ttk.Frame(frm)
        bf.pack(fill="x", pady=(10, 0))
        ttk.Button(bf, text=tr("İndirileni kullan"), command=d.destroy).pack(side="right")
        b_copy = ttk.Button(bf, text=tr("Kopyala, bu parçanın 3D'siyle"), command=lambda: pick("copy"))
        ttk.Button(bf, text=tr("Bunu kullan"), command=lambda: pick("lib")).pack(side="right", padx=4)
        lb.bind("<<ListboxSelect>>", show)
        lb.selection_set(0)
        show()
        d.bind("<Escape>", lambda e: d.destroy())
        center_on(d, self.root)
        d.deiconify()
        d.grab_set()
        self.root.wait_window(d)
        return res_v["v"]

    def _need_shapely(self):
        """Konturlu öneri için shapely; yoksa bir kez kurmayı sorar (oturum başına). Dönüş: var mı."""
        if _shapely():
            return True
        if getattr(self, "_shapely_asked", False):
            return False
        self._shapely_asked = True
        ensure_package("shapely", "shapely", "\n(Konturlu courtyard önerileri için. Kurulmazsa öneriler "
                                             "dikdörtgen olur.)")
        if PKG_DIR not in sys.path and os.path.isdir(PKG_DIR):
            sys.path.insert(0, PKG_DIR)
        return bool(_shapely())

    def _density_default(self):
        d = self.cfg.get("crt_density", "orta")
        return d if d in DENSITY_KEYS else "orta"

    def courtyard_dialog(self, fp_name, r):
        """Gelen courtyard'ı ve üç kart yoğunluğu önerisini çizerek gösterir (V7.8).
        Dönüş: {"density": 'seyrek' | 'orta' | 'siki' | None (mevcut kalır), "attr": bool}."""
        d = tk.Toplevel(self.root)
        d.withdraw()
        d.title(tr("Footprint courtyard kontrolü"))
        d.transient(self.root)
        frm = ttk.Frame(d, padding=12)
        frm.pack(fill="both", expand=True)
        why = {"yok": "Footprint'te courtyard yok.",
               "açık": "Gelen courtyard kapalı bir şekil değil (çizgi uçları birleşmiyor).",
               "küçük": "Gelen courtyard pad'leri / gövdeyi en sıkı yoğunluğun payıyla bile içine almıyor.",
               "büyük": "Gelen courtyard seyrek (el dizgisi) önerisinden de büyük."}.get(r["status"], "")
        ttk.Label(frm, text=fp_name, font=("TkDefaultFont", 10, "bold")).pack(anchor="w")
        if why:
            ttk.Label(frm, text=tr(why), foreground="#8a4b00").pack(anchor="w", pady=(2, 0))
        body = ttk.Frame(frm)
        body.pack(fill="both", expand=True, pady=(6, 0))
        cv = tk.Canvas(body, width=460, height=340, background="white", highlightthickness=1,
                       highlightbackground="#bbbbbb")
        cv.pack(side="left")
        side = ttk.Frame(body, padding=(12, 0, 0, 0))
        side.pack(side="left", fill="y")
        dim = lambda b: f"{b[2] - b[0]:.2f} × {b[3] - b[1]:.2f} mm" if b else tr("yok")   # noqa: E731
        sel = tk.StringVar(value="" if r["status"] == "ok" else self._density_default())
        ttk.Label(side, text=tr("Kart yoğunluğu"), font=("TkDefaultFont", 9, "bold")).pack(anchor="w")
        old_txt = tr("Mevcut courtyard'ı koru") + f"  ({dim(r['old'])}"
        if r.get("min_pay") is not None and r["min_pay"] >= 0:
            old_txt += ", " + tr("en dar pay {} mm").format(f"{r['min_pay']:.2f}")
        old_txt += ")"
        ttk.Radiobutton(side, text=old_txt, value="", variable=sel,
                        state="normal" if r["old"] else "disabled").pack(anchor="w", pady=(4, 0))
        for key, label, kind, _ in DENSITIES:
            pr = r["props"].get(key)
            if not pr:
                continue
            shape = tr("dikdörtgen") if pr["kind"] == "rect" else tr("kontur")
            ttk.Radiobutton(side, text=f"{tr(label)}: {shape}, " + tr("pay {} mm").format(f"{pr['cl']:.2f}"),
                            value=key, variable=sel).pack(anchor="w", pady=(6, 0))
            ttk.Label(side, text=f"     {dim(pr['bbox'])}, {pr['area']:.1f} mm²", foreground="#555555"
                      ).pack(anchor="w")
        if not r.get("contour"):
            ttk.Label(side, text=tr("Kontur için shapely paketi gerekli; öneriler dikdörtgen."),
                      foreground="#8a4b00", wraplength=300, justify="left").pack(anchor="w", pady=(8, 0))
        info = []
        if r["model_bb"] and r["model_ok"]:
            info.append((tr("3D model (turuncu kesik): hizalı"), "#b06000"))
        elif r["model_bb"]:
            info.append((tr("3D model (gri kesik): kullanılmadı – {}").format(tr(r["model_note"])), "#666666"))
            info.append((tr("Model KiCad'in 3D görünümünde de kayık duracak; gerekirse footprint "
                            "düzenleyicide 3D model ofsetini düzelt."), "#8a4b00"))
        elif r["model_note"]:
            info.append((tr(r["model_note"]), "#666666"))
        if r.get("gap", 0) > 0.001:
            info.append((tr("Gelen courtyard çizgilerinde {} mm uç boşluğu var; KiCad DRC 'malformed courtyard' "
                            "verebilir.").format(f"{r['gap']:.3f}"), "#8a4b00"))
        for t, c in info:
            ttk.Label(side, text=t, foreground=c, wraplength=300, justify="left").pack(anchor="w", pady=(6, 0))
        ttk.Label(frm, foreground="#555555", justify="left", wraplength=780, text=tr(
            "Gri: pad, mavi: gövde (F.Fab / Cmts.User), sarı: silkscreen, kırmızı: gelen courtyard, yeşil: seçilen "
            "öneri. Öneri yüzeye değen yapıdan (pad + gövde tabanı ve bacaklar) hesaplanır; silkscreen hesaba "
            "girmez. Seyrek ≈ IPC-7351 A, orta ≈ B, sıkı ≈ C seviyesi.")).pack(anchor="w", pady=(6, 4))
        v_attr = tk.BooleanVar(value=bool(r["attr_new"]))
        if r["attr_new"]:
            ttk.Checkbutton(frm, text=tr("Montaj türünü düzelt (attr): {} → {}").format(
                r["attr_old"] or tr("yok"), r["attr_new"]), variable=v_attr).pack(anchor="w")

        def redraw(*_):
            cv.delete("all")
            draw_courtyard(cv, r, 460, 340, sel.get() or None)
        sel.trace_add("write", redraw)
        redraw()
        res = {"v": {"density": None, "attr": False}}

        def ok():
            k = sel.get() or None
            res["v"] = {"density": k, "attr": v_attr.get() and bool(r["attr_new"])}
            if k and k != self.cfg.get("crt_density"):
                self.cfg["crt_density"] = k
                try:
                    save_config(self.cfg)
                except OSError:
                    pass
            d.destroy()
        bf = ttk.Frame(frm)
        bf.pack(anchor="e", pady=(10, 0))
        ttk.Button(bf, text=tr("Hiçbir şeyi değiştirme"), command=d.destroy).pack(side="right")
        ttk.Button(bf, text=tr("Uygula"), command=ok).pack(side="right", padx=4)
        d.bind("<Escape>", lambda e: d.destroy())
        center_on(d, self.root)
        d.deiconify()
        d.grab_set()
        self.root.wait_window(d)
        return res["v"]

    def save(self):
        name = sanitize_name(self.name_var.get())
        if not name:
            messagebox.showwarning("Eksik", "Sembol adı boş olamaz.")
            return
        path = (self.cfg.get("library") or "").strip()
        if not path:
            messagebox.showwarning("Kütüphane seçilmemiş",
                                   "Sembol kütüphanesi seçilmemiş. Ayarlar'dan seç; boşken kayıt yapılmaz.")
            return
        values = {f: self.vars[f].get().strip() for f in FIELD_NAMES}
        pdir = (self.cfg.get("pretty_dir") or "").strip()
        mdir = (self.cfg.get("model_dir") or "").strip()
        report = _LogList(self.log_write)
        if getattr(self, "_saving", False):
            return              # indirme sürerken ikinci kez basıldı

        # 1) EasyEDA (LCSC numarası hangi distribütör yuvasında olursa olsun)
        lcsc, lcsc_slot = find_lcsc(values)
        if not self._confirm_mpns(name, values, lcsc):
            self.set_status("Kaydetme iptal edildi.")
            return
        ee, tmp = None, None
        self._saving = True
        self.save_btn.state(["disabled"])
        try:
            if self.cfg.get("easyeda_enabled", True):
                if lcsc:
                    self.log_open("EasyEDA indirme ve kayıt")
                    self.log_write(f"LCSC numarası: {lcsc}  (alan: Distributor Number"
                                   f"{'' if lcsc_slot == 1 else ' ' + str(lcsc_slot)})", "step")
                    ee, tmp = self._easyeda(lcsc)
                else:
                    report.append("EasyEDA: LCSC numarası bulunamadı; sembol/footprint/3D indirilmedi.")
            self._save_inner(name, path, values, pdir, mdir, lcsc, ee, report)
        finally:
            self._saving = False
            self._update_lib_info()
            if tmp:
                shutil.rmtree(tmp, ignore_errors=True)
            if not self._log_has_err:       # hata varsa panel okunsun diye açık kalır (✕ ile kapanır)
                self.log_close()

    def _confirm_mpns(self, name, values, lcsc):
        """Yuvalardaki üretici numaraları farklıysa hatırlatır (V7.7). Dönüş: True = devam."""
        ref, src = name_mpn(values)
        diff = mpn_mismatches(values, ref)
        if not diff:
            return True
        lines = ["Distribütörlerdeki üretici numaraları farklı:",
                 f"  {DIST_LABEL.get(src, src)}: {ref}  (sembol adında kullanılan)"]
        lines += [f"  {DIST_LABEL.get(d, d)}: {n}" for d, n in diff]
        lines += ["", f"Sembol yine de {DIST_LABEL.get(src, src)} numarasıyla kaydedilecek:", f"  {name}"]
        if not name_has_mpn(name, ref):
            lines += ["(Sembol adında bu numara yok; ad elle değiştirilmiş.)"]
        if lcsc and self.cfg.get("easyeda_enabled", True) and any(d == "LCSC" for d, _ in diff):
            lines += ["", f"DİKKAT: Sembol çizimi, footprint ve 3D model LCSC parçasından ({lcsc}) indirilecek.",
                      "Bu farklı bir parça olabilir; kılıf ve pin düzenini kontrol et."]
        lines += ["", "Kaydedilsin mi?"]
        return messagebox.askyesno("Üretici numaraları farklı", "\n".join(lines))

    def _save_inner(self, name, path, values, pdir, mdir, lcsc, ee, report):
        # 2) Çizim: EasyEDA > yedek şablon > çizimsiz
        gfx = ee.get("gfx") if ee else None
        if gfx:
            report.append(f"Sembol çizimi: EasyEDA ({lcsc})")
        else:
            try:
                gfx = self.current_gfx()
                report.append(f"Sembol çizimi: yedek şablon ({gfx.get('label', '')})")
            except Exception:  # noqa
                gfx = {"pin_numbers": None, "pin_names": None, "subs": [], "label": ""}
                report.append("Sembol çizimi: yok (çizimsiz kaydedildi)")
        fp_src = ee.get("fp") if ee else ""
        model_src = ee.get("model") if ee else ""
        if fp_src and not pdir:
            report.append("Footprint indirildi ama footprint kütüphanesi seçilmemiş; atlandı.")
            fp_src = model_src = ""
        if model_src and not mdir:
            report.append("3D model indirildi ama 3D model klasörü seçilmemiş; atlandı.")
            model_src = ""

        # 2b) Kütüphanede aynı pad düzeninde footprint var mı (V7.9): varsa yan yana gösterilir, kullanıcı seçer
        if fp_src and pdir:
            chosen = self._fp_match(fp_src, ee.get("fp_name"), pdir, report, model_src if mdir else "")
            if chosen and chosen[0] == "lib":
                values["Footprint"] = f"{pretty_nickname(pdir)}:{chosen[1]}"
                self.vars["Footprint"].set(values["Footprint"])
                report.append(f"Footprint: kütüphanedeki kullanıldı ({chosen[1]}); indirilen footprint ve 3D model yazılmadı")
                fp_src = model_src = ""
            elif chosen and chosen[0] == "copy":
                try:
                    fp_src, vname = self._make_variant_file(fp_src, chosen[1], pdir, model_src)
                    ee = dict(ee, fp=fp_src, fp_name=vname)
                    report.append(f"Footprint: {chosen[1]} kopyalandı ({vname}), bu parçanın 3D modeli bağlandı")
                except Exception as e:  # noqa
                    log_error(traceback.format_exc())
                    report.append(f"Footprint kopyası oluşturulamadı ({e}); indirilen kullanıldı")

        # 3) Çakışma kontrolü: sembol, footprint, 3D model
        rows = []
        try:
            existing = library_symbol_names(path)
        except Exception as e:
            self.log_write(f"HATA: kütüphane okunamadı: {e}", "err")
            messagebox.showerror("Kütüphane okunamadı", str(e))
            return
        alt = ""
        if name in existing:
            mpn = name_mpn(values)[0]
            alt = name_with_mpn(name, mpn) if mpn and not name_has_mpn(name, mpn) else ""
            if alt and alt not in existing:
                rows.append({"key": "sym", "label": "Sembol", "new": name,
                             "old": "Aynı adla bir sembol var.",
                             "options": ["Yeni adla ekle", "Üzerine yaz", "Atla (kaydetme)"],
                             "default": "Yeni adla ekle", "alt": alt})
            else:
                rows.append({"key": "sym", "label": "Sembol", "new": alt or name,
                             "old": ("Üretici numarası eklenmiş adı da var; büyük ihtimalle aynı parça."
                                     if alt else "Aynı adla bir sembol var."),
                             "options": ["Atla (kaydetme)", "Üzerine yaz"],
                             "default": "Atla (kaydetme)", "alt": alt})
        fp_name = ee.get("fp_name") if fp_src else ""
        fp_dst = os.path.join(pdir, fp_name + ".kicad_mod") if fp_src else ""
        if fp_src and os.path.exists(fp_dst):
            try:
                same_pads = footprint_pads(pdir, fp_name) == footprint_pads(os.path.dirname(fp_src), fp_name)
            except Exception:  # noqa
                same_pads = False
            rows.append({"key": "fp", "label": "Footprint", "new": f"{fp_name}.kicad_mod (EasyEDA)",
                         "old": f"{fp_name}.kicad_mod var; " + ("pad numaraları aynı." if same_pads
                                                                 else "PAD NUMARALARI FARKLI!"),
                         "options": ["Mevcut olanı kullan", "Üzerine yaz", "Yeni adla ekle", "Atla"],
                         "default": "Mevcut olanı kullan" if same_pads else "Yeni adla ekle"})
        m_name = os.path.basename(model_src) if model_src else ""
        m_dst = os.path.join(mdir, m_name) if model_src else ""
        if model_src and os.path.exists(m_dst):
            with open(m_dst, "rb") as fa, open(model_src, "rb") as fb:
                same = fa.read() == fb.read()
            if not same:
                rows.append({"key": "3d", "label": "3D model", "new": m_name,
                             "old": f"{m_name} var (içerik farklı).",
                             "options": ["Yeni adla ekle", "Mevcut olanı kullan", "Üzerine yaz", "Atla"],
                             "default": "Yeni adla ekle"})     # V7.10: aynı ad, farklı gövde (yükseklik) olabilir
        choice = {}
        if rows:
            choice = self.conflict_dialog(rows)
            if choice is None:
                self.set_status("Kaydetme iptal edildi.")
                return
        sc = choice.get("sym")
        if sc and sc.startswith("Atla"):
            self.set_status("Kaydetme iptal edildi (parça zaten var).")
            return
        if sc == "Yeni adla ekle" or (sc == "Üzerine yaz" and alt and alt in existing):
            name = alt
        self.name_var.set(name)

        # 4) 3D model: hedef ad
        m_ref, m_write = None, None
        if model_src:
            c3 = choice.get("3d")
            if c3 == "Atla":
                report.append("3D model: atlandı")
            elif c3 == "Yeni adla ekle":
                stem = free_name(mdir, m_name[:-5], ".step", lcsc)
                m_write, m_name = (model_src, os.path.join(mdir, stem + ".step")), stem + ".step"
                report.append(f"3D model: yeni adla eklendi ({m_name})")
            elif c3 == "Mevcut olanı kullan" or os.path.exists(m_dst):
                report.append(f"3D model: mevcut kullanıldı ({m_name})")
            else:
                m_write = (model_src, m_dst)
                report.append(f"3D model: {'üzerine yazıldı' if c3 else 'eklendi'} ({m_name})")
            if c3 != "Atla":
                m_ref = model_ref(mdir, self.cfg.get("model_var"), m_name)

        # 5) Footprint: hedef ad ve alan değeri
        fp_write = None
        if fp_src:
            cf = choice.get("fp")
            nick = pretty_nickname(pdir)
            if cf == "Atla":
                report.append("Footprint: atlandı (alan otomatik eşleşmeyle kaldı)")
            elif cf == "Mevcut olanı kullan":
                values["Footprint"] = f"{nick}:{fp_name}"
                report.append(f"Footprint: mevcut kullanıldı ({fp_name})")
            else:
                if cf == "Yeni adla ekle":
                    fp_name = free_name(pdir, fp_name, ".kicad_mod", lcsc)
                fp_write = (fp_src, os.path.join(pdir, fp_name + ".kicad_mod"), fp_name,
                            self._courtyard_fix(fp_src, fp_name, model_src if m_ref else "", values, name, report))
                values["Footprint"] = f"{nick}:{fp_name}"
                report.append(f"Footprint: {'üzerine yazıldı' if cf == 'Üzerine yaz' else 'eklendi'} ({fp_name})")
            self.vars["Footprint"].set(values["Footprint"])
        elif ee and not ee.get("fp"):
            report.append("Footprint: EasyEDA'da yok")
        else:
            warn = self.check_pins(values.get("Footprint", ""), gfx)
            if warn and not messagebox.askyesno("Pin / pad uyuşmazlığı", warn + "\n\nYine de kaydedilsin mi?"):
                return

        # 6) Yaz: sembol, sonra footprint ve 3D model
        try:
            self.log_write(f"Sembol kütüphanesine yazılıyor: {name}", "step")
            result = save_to_library(path, name, values, gfx, lambda: True)
            if fp_write:
                src, dst, nm, fix = fp_write
                self.log_write(f"Footprint yazılıyor: {dst}", "step")
                if os.path.exists(dst):
                    shutil.copy2(dst, dst + ".bak")
                write_footprint(src, dst, nm, m_ref, fix)
            if m_write:
                self.log_write(f"3D model kopyalanıyor: {m_write[1]}", "step")
                if os.path.exists(m_write[1]):
                    shutil.copy2(m_write[1], m_write[1] + ".bak")
                os.makedirs(mdir, exist_ok=True)
                shutil.copy2(*m_write)
                w_src, w_dst = os.path.splitext(m_write[0])[0] + ".wrl", os.path.splitext(m_write[1])[0] + ".wrl"
                if os.path.exists(w_src):                    # V7.10: WRL de (ölçü/yerleşim denetimi için)
                    shutil.copy2(w_src, w_dst)
        except Exception as e:
            log_error(traceback.format_exc())
            self.log_write(f"HATA: {e}", "err")
            messagebox.showerror("Kaydedilemedi", str(e))
            return
        if result is None:
            self.set_status("Kaydetme iptal edildi.")
            return
        text = {"yeni": "Yeni kütüphane oluşturuldu ve parça eklendi",
                "eklendi": "Parça kütüphaneye eklendi",
                "güncellendi": "Parça güncellendi"}[result]
        self.set_status(f"{text}: {name}  →  {path}")
        if self._log_on:
            self.log_write("Tamamlandı.", "ok")
            t_end = time.time() + 0.8              # kullanıcı son satırı görsün, sonra panel kaybolsun
            wait_responsive(lambda: time.time() > t_end)
            self.log_close()
        messagebox.showinfo("Kaydedildi",
                            tr(f"{text}.") + "\n\n" + "\n".join(tr(x) for x in report) + "\n\n"
                            + tr("KiCad açıksa kütüphaneyi yeniden yükle "
                                 "(Sembol Düzenleyici'yi kapatıp aç)."))

    def check_pins(self, footprint, gfx):
        """Footprint senin .pretty klasöründeyse sembol pinleri ile pad'leri karşılaştırır."""
        pdir = self.cfg.get("pretty_dir", "")
        if not footprint or not pdir or ":" not in footprint:
            return ""
        nick, name = footprint.split(":", 1)
        if nick != pretty_nickname(pdir):
            return ""   # başka kütüphane (ör. KiCad standart), kontrol edilemiyor
        try:
            pads = footprint_pads(pdir, name)
        except OSError:
            return f"Footprint dosyası bulunamadı: {name}.kicad_mod"
        pins = symbol_pins(gfx)
        if pins == pads:
            return ""
        only_s, only_p = sorted(pins - pads), sorted(pads - pins)
        txt = f"Sembol pinleri ile '{name}' pad'leri aynı değil."
        if only_s:
            txt += f"\nSadece sembolde: {', '.join(only_s)}"
        if only_p:
            txt += f"\nSadece footprint'te: {', '.join(only_p)}"
        return txt

    def import_templates(self):
        lib = self._lib_path()
        if not lib:
            return
        try:
            props = propose_templates_from_library(lib)
        except Exception as e:
            messagebox.showerror("Okunamadı", str(e))
            return
        if not props:
            messagebox.showinfo("Şablon", "Kütüphanede şablona uygun çizim bulunamadı.")
            return
        lines = [f"{BUILTIN_TEMPLATES[k][0]}  ←  {n}  ({c} sembol bu çizimi kullanıyor)"
                 for k, (n, c) in sorted(props.items(), key=lambda x: list(BUILTIN_TEMPLATES).index(x[0]))]
        missing = [BUILTIN_TEMPLATES[k][0] for k in BUILTIN_TEMPLATES if k not in props and k != "genel"]
        msg = ("Şu şablonlar senin kütüphanendeki çizimlerle değiştirilecek:\n\n" + "\n".join(lines)
               + "\n\nDeğişmeyecekler (uygun çizim yok): " + ", ".join(missing)
               + "\n\nEski dosyalar .bak olarak saklanır. Devam edilsin mi?")
        if not messagebox.askyesno("Şablonları kütüphaneden al", msg):
            return
        for k, (n, _) in props.items():
            apply_template_from_library(lib, n, k)
        self.refresh_templates()
        self.set_status(f"{len(props)} şablon kütüphanenden güncellendi.")

    def open_settings(self):
        d = tk.Toplevel(self.root)
        d.withdraw()
        d.title("Ayarlar")
        d.transient(self.root)
        d.resizable(False, False)
        nb = ttk.Notebook(d)
        nb.pack(fill="both", expand=True, padx=10, pady=(10, 0))
        vs = {}

        def tab(title):
            f = ttk.Frame(nb, padding=10)
            nb.add(f, text=tr(title))
            return f

        def group(parent, title):
            g = ttk.LabelFrame(parent, text=title, padding=(10, 6))
            g.pack(fill="x", pady=(0, 10))
            g.columnconfigure(1, weight=1)
            return g

        def row(g, r, label, key, kind="entry", values=None, width=46, show="", browse=None):
            ttk.Label(g, text=label).grid(row=r, column=0, sticky="w", pady=3, padx=(0, 10))
            if kind == "check":
                vs[key] = tk.BooleanVar(value=bool(self.cfg.get(key, True)))
                ttk.Checkbutton(g, variable=vs[key]).grid(row=r, column=1, sticky="w")
                return
            vs[key] = tk.StringVar(value=self.cfg.get(key) or (values[0] if values else ""))
            if kind == "combo":
                ttk.Combobox(g, textvariable=vs[key], values=values, width=width,
                             state="readonly" if kind == "combo" and browse != "free" else "normal"
                             ).grid(row=r, column=1, sticky="w", pady=3)
                return
            cell = ttk.Frame(g)
            cell.grid(row=r, column=1, sticky="ew", pady=3)
            ttk.Entry(cell, textvariable=vs[key], width=width, show=show).pack(side="left", fill="x", expand=True)
            if browse:
                ttk.Button(cell, text="Seç...", command=lambda: browse(vs[key])).pack(side="left", padx=(4, 0))

        def note(g, r, text):
            ttk.Label(g, text=text, foreground="gray", wraplength=520, justify="left"
                      ).grid(row=r, column=0, columnspan=2, sticky="w", pady=(0, 3))

        def pick_dir(title):
            def f(v):
                p = filedialog.askdirectory(title=title)
                if p:
                    v.set(p)
            return f

        def pick_lib(v):
            p = filedialog.asksaveasfilename(
                title="Kütüphane seç veya yeni oluştur", confirmoverwrite=False,
                defaultextension=".kicad_sym",
                filetypes=[("KiCad sembol kütüphanesi", "*.kicad_sym"), ("Tümü", "*.*")])
            if p:
                v.set(p)

        # --- Sekme 1: Distribütörler
        t1 = tab("Distribütörler")
        g = group(t1, "Mouser")
        row(g, 0, "Search API anahtarı", "mouser_key")
        row(g, 1, "Mouser sitesi", "mouser_site", "combo", width=20, browse="free",
            values=["www.mouser.de", "www.mouser.at", "www.mouser.ch", "www.mouser.co.uk",
                    "www.mouser.fr", "www.mouser.com.tr", "www.mouser.com"])
        note(g, 2, "Site yalnızca tarayıcıda açma bağlantısı içindir.")
        g = group(t1, "Digi-Key")
        row(g, 0, "Client ID", "dk_id")
        row(g, 1, "Client Secret", "dk_secret", show="*")
        row(g, 2, "Site", "dk_site", "combo", width=6,
            values=["DE", "AT", "CH", "NL", "FR", "IT", "ES", "PL", "UK", "US"])
        row(g, 3, "Para birimi", "currency", "combo", width=6, values=["EUR", "USD", "GBP", "CHF", "PLN"])
        note(g, 4, "Stok, fiyat ve ürün sayfası bu siteye göre gelir; site para birimini desteklemiyorsa "
                   "Digi-Key hata verir.")
        g = group(t1, "Farnell (element14)")
        row(g, 0, "API anahtarı", "farnell_key")
        row(g, 1, "Mağaza", "farnell_store", "combo", width=20, browse="free",
            values=["de.farnell.com", "uk.farnell.com", "at.farnell.com", "ch.farnell.com",
                    "nl.farnell.com", "fr.farnell.com"])
        g = group(t1, "LCSC")
        row(g, 0, "LCSC'yi de sorgula", "lcsc_enabled", "check")
        note(g, 1, "Anahtar gerekmez; resmî olmayan uç noktalar kullanılır.")

        # --- Sekme 2: Kütüphaneler
        t2 = tab("Kütüphaneler")
        g = group(t2, "Kayıt yerleri")
        row(g, 0, "Sembol kütüphanesi (.kicad_sym)", "library", width=40, browse=pick_lib)
        row(g, 1, "Footprint kütüphanesi (.pretty)", "pretty_dir", width=40,
            browse=pick_dir("Footprint kütüphanesi (.pretty klasörü)"))
        row(g, 2, "3D model klasörü", "model_dir", width=40, browse=pick_dir("3D model klasörü"))
        note(g, 3, "Sembol kütüphanesi boşsa kayıt yapılmaz. Footprint takma adı klasör adından alınır "
                   "(udmu.pretty → udmu:).")
        row(g, 4, "3D yol değişkeni (isteğe bağlı)", "model_var", width=20)
        note(g, 5, "Boşsa footprint'e tam yol yazılır. Örn. UDMU_3D → ${UDMU_3D}/R0603.step "
                   "(KiCad'de aynı değişken tanımlı olmalı).")
        g = group(t2, "EasyEDA (JLC2KiCadLib)")
        row(g, 0, "Kaydederken sembol, footprint ve 3D modeli indir", "easyeda_enabled", "check")
        note(g, 1, "LCSC numarası olan parçalarda çalışır. Kaynak resmî değildir; indirilen çizimleri "
                   "KiCad'de kontrol et.")
        g = group(t2, "Distribütör önceliği (sembol alanlarının sırası)")
        cur = dist_order(self.cfg)
        ord_vars = []
        for i in range(4):
            ttk.Label(g, text=tr(f"{i + 1}. distribütör")).grid(row=i, column=0, sticky="w", pady=2, padx=(0, 10))
            v = tk.StringVar(value=cur[i])
            ttk.Combobox(g, textvariable=v, values=list(DIST_NAMES), state="readonly", width=12
                         ).grid(row=i, column=1, sticky="w", pady=2)
            ord_vars.append(v)
        note(g, 4, "Yeni kaydedilen parçalar bu sırayla yazılır. Kütüphanedeki mevcut semboller için: "
                   "Araçlar → Kütüphane bakımı → Distribütör sırasını düzenle.")

        # --- Sekme 3: Genel
        t3 = tab("Genel")
        g = group(t3, "Dil / Language / Sprache")
        ttk.Label(g, text="Dil").grid(row=0, column=0, sticky="w", padx=(0, 10))
        lang_var = tk.StringVar(value=LANGS.get(self.cfg.get("lang") or "tr", "Türkçe"))
        ttk.Combobox(g, textvariable=lang_var, values=list(LANGS.values()), state="readonly",
                     width=12).grid(row=0, column=1, sticky="w", pady=3)
        note(g, 1, "Program yeniden başlatılınca geçerli olur.")
        g = group(t3, "Dosyalar")
        note(g, 0, f"Ayarlar (API anahtarları düz metin): {CONFIG_PATH}")
        note(g, 1, f"Ek Python paketleri: {PKG_DIR}")
        note(g, 2, f"Hata kaydı: {LOG_PATH}")
        ttk.Button(g, text="Program klasörünü aç", command=lambda: open_folder(APP_DIR)
                   ).grid(row=3, column=0, sticky="w", pady=(4, 0))

        # --- Sekme 4: Araçlar
        t4 = tab("Araçlar")
        # Bakım düğmeleri Ayarlar'daki (henüz kaydedilmemiş olsa da) kütüphane yolunu kullanır
        self._settings_lib = lambda: vs["library"].get().strip()
        self._settings_paths = lambda: {k: vs[k].get().strip() for k in ("pretty_dir", "model_dir", "model_var")
                                        if k in vs}

        def tool(g, r, text, cmd, desc):
            ttk.Button(g, text=tr(text), command=cmd, width=40).grid(
                row=r, column=0, sticky="w", pady=4, padx=(0, 12))
            ttk.Label(g, text=tr(desc), foreground="#555555", wraplength=330, justify="left"
                      ).grid(row=r, column=1, sticky="w")

        g = group(t4, "Çizim şablonları (LCSC'den çizim gelmezse yedek)")
        tool(g, 0, "Şablonları kütüphanemden al...", self.import_templates,
             "Her parça türü için kütüphanendeki en sık kullanılan çizimi şablon yapar.")
        tool(g, 1, "Şablon klasörünü aç", self.open_template_dir, "Şablon dosyalarını KiCad'de düzenlemek için.")
        g = group(t4, "Kütüphane bakımı")
        ttk.Label(g, text=tr("Kütüphane: ") + (self.cfg.get("library") or "-"), foreground="#555555",
                  font=("Consolas", 8)).grid(row=0, column=0, columnspan=2, sticky="w", pady=(0, 4))
        tool(g, 1, f"Tüm sembolleri {len(FIELD_NAMES)} alana tamamla...", self.complete_fields,
             "Eksik alanları boş ve gizli ekler; mevcut değerlere dokunmaz.")
        ttk.Separator(g).grid(row=2, column=0, columnspan=2, sticky="ew", pady=2)
        tool(g, 3, "Distribütör sırasını düzenle...",
             lambda: self.maint_dist_order([v.get() for v in ord_vars]),
             "Dört yuvayı Kütüphaneler sekmesindeki önceliğe göre dizer; yazımları birleştirir.")
        ttk.Separator(g).grid(row=4, column=0, columnspan=2, sticky="ew", pady=2)
        tool(g, 5, "Boş distribütör kayıtlarını doldur...",
             lambda: (d.grab_release(), self.maint_fill_dists()),
             "Boş yuvaları üretici numarasıyla diğer distribütörlerde arar; Datasheet ve Description'ı "
             "Digi-Key'den günceller (internet, birkaç dakika).")
        ttk.Separator(g).grid(row=6, column=0, columnspan=2, sticky="ew", pady=2)
        tool(g, 7, "Simülasyon bilgilerini tamamla (R, C, L)...", self.maint_sim,
             "Boş Sim alanlarını Value'dan doldurur; önceki hatalı değerleri onarır.")
        ttk.Separator(g).grid(row=8, column=0, columnspan=2, sticky="ew", pady=2)
        tool(g, 9, "Sembol adlarına üretici no ekle...", self.maint_rename_mpn,
             "Adında üretici numarası olmayan sembollerin sonuna ekler (Digi-Key numarası, yoksa "
             "LCSC, Mouser, Farnell). İstersen şemalardaki bağlantıları da yeni ada çevirir.")
        tool(g, 10, "Footprint courtyard ve montaj türünü denetle...", self.maint_courtyard,
             "Footprint kütüphanesindeki eksik, açık ya da yetersiz courtyard'lar için kart yoğunluğuna göre "
             "(seyrek / orta / sıkı) öneri getirir; eksik/yanlış montaj türünü (attr smd / through_hole) düzeltir.")
        note(g, 11, "Her işlem önce önizleme gösterir; onaylarsan .bak yedeği alınıp yazılır. "
                   "KiCad'de kütüphane açıksa önce kapat.")
        d.bind("<Destroy>", lambda ev: (setattr(self, "_settings_lib", None),
                                        setattr(self, "_settings_paths", None)) if ev.widget is d else None,
               add="+")

        def ok():
            order = [v.get() for v in ord_vars]
            if sorted(order) != sorted(DIST_NAMES):
                nb.select(1)
                messagebox.showwarning("Distribütör önceliği",
                                       "Her distribütör bir kez seçilmeli (Mouser, Digikey, LCSC, Farnell).",
                                       parent=d)
                return
            self.cfg["dist_order"] = order
            self.cfg.pop("dist_first", None)
            for k, v in vs.items():
                val = v.get()
                self.cfg[k] = val.strip() if isinstance(val, str) else bool(val)
            new_lang = {v: k for k, v in LANGS.items()}.get(lang_var.get(), "tr")
            changed = new_lang != (self.cfg.get("lang") or "tr")
            self.cfg["lang"] = new_lang
            save_config(self.cfg)
            self.api.reset()
            d.destroy()
            self.combos["Footprint"]["values"] = self.fp_values(self.fp_list())
            self._update_lib_info()
            self.set_status("Ayarlar kaydedildi.")
            if changed and _tk_messagebox.askyesno(
                    tr_to("Dil", new_lang),
                    tr_to("Dil değişikliği program yeniden başlatılınca geçerli olur. "
                          "Şimdi yeniden başlatılsın mı?", new_lang)):
                self.restart()
        bf = ttk.Frame(d, padding=10)
        bf.pack(fill="x")
        ttk.Button(bf, text="Vazgeç", command=d.destroy).pack(side="right")
        ttk.Button(bf, text="Kaydet", command=ok).pack(side="right", padx=4)
        tr_widgets(d)
        center_on(d, self.root)
        d.deiconify()
        d.grab_set()

    def restart(self):
        """Programı yeniden başlatır (dil değişikliği için)."""
        import subprocess
        try:
            subprocess.Popen([sys.executable, os.path.abspath(__file__)], cwd=APP_DIR)
        except Exception as e:  # noqa
            messagebox.showerror("Beklenmeyen hata", str(e))
            return
        self.root.destroy()


    def _lib_path(self):
        """Sembol kütüphanesi: Ayarlar penceresindeki yol > kayıtlı ayar > ana ekran. Bulunamazsa uyarır."""
        f = getattr(self, "_settings_lib", None)
        cands = [f() if f else "", self.cfg.get("library") or "", self.lib_var.get()]
        cands = [c.strip() for c in cands if c and c.strip()]
        for c in cands:
            if os.path.isfile(c):
                return c
        messagebox.showwarning("Kütüphane bakımı",
                               ("Sembol kütüphanesi dosyası bulunamadı:\n" + cands[0]) if cands else
                               "Önce Ayarlar → Kütüphaneler'den sembol kütüphanesini seç.")
        return None

    def _maint_lib(self):
        lib = self._lib_path()
        if not lib:
            return None, None
        with open(lib, encoding="utf-8") as f:
            return lib, f.read()

    def _maint_preview(self, title, summary, sections, apply_label, can_apply, check=None):
        """Önizleme penceresi. Dönüş: True = uygula."""
        d = tk.Toplevel(self.root)
        d.withdraw()
        d.title(tr(title))
        d.transient(self.root)
        d.geometry("820x560")
        ttk.Label(d, text=tr(summary), padding=(10, 10, 10, 4), justify="left").pack(anchor="w")
        tf = ttk.Frame(d, padding=(10, 0))
        tf.pack(fill="both", expand=True)
        tx = tk.Text(tf, wrap="none", font=("Consolas", 9))
        sb = ttk.Scrollbar(tf, command=tx.yview)
        tx.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        tx.pack(side="left", fill="both", expand=True)
        for head, items in sections:
            if items:
                tx.insert("end", f"{tr(head)} ({len(items)})\n" + "-" * 60 + "\n")
                tx.insert("end", "\n".join("  " + x for x in items) + "\n\n")
        tx.configure(state="disabled")
        res = {"ok": False}
        bf = ttk.Frame(d, padding=10)
        bf.pack(fill="x")
        if check:
            ttk.Checkbutton(bf, text=tr(check[0]), variable=check[1]).pack(side="left")

        def ok():
            res["ok"] = True
            d.destroy()
        ttk.Button(bf, text=tr("Kapat" if not can_apply else "Vazgeç"), command=d.destroy).pack(side="right")
        if can_apply:
            ttk.Button(bf, text=tr(apply_label), command=ok).pack(side="right", padx=4)
        center_on(d, self.root)
        d.deiconify()
        d.grab_set()
        self.root.wait_window(d)
        return res["ok"]

    def _maint_write(self, lib, new_text, msg):
        try:
            parse_sexpr(new_text)
            shutil.copy2(lib, lib + ".bak")
            with open(lib, "w", encoding="utf-8", newline="\n") as f:
                f.write(new_text)
        except Exception as e:  # noqa
            log_error(traceback.format_exc())
            messagebox.showerror("Yazılamadı", str(e))
            return False
        self.set_status(msg)
        messagebox.showinfo("Tamamlandı", tr(msg) + "\n" + tr(f"Yedek: {lib}.bak") + "\n\n"
                            + tr("KiCad açıksa kütüphaneyi yeniden yükle "
                                 "(Sembol Düzenleyici'yi kapatıp aç)."))
        return True

    def maint_dist_order(self, order):
        if sorted(order) != sorted(DIST_NAMES):
            messagebox.showwarning("Distribütör önceliği",
                                   "Her distribütör bir kez seçilmeli (Mouser, Digikey, LCSC, Farnell).")
            return
        lib, text = self._maint_lib()
        if not lib:
            return
        try:
            new, r = plan_dist_order(text, order)
        except Exception as e:  # noqa
            messagebox.showerror("Okunamadı", str(e))
            return
        summary = (f"Sıra: {' → '.join(order)}\n"
                   f"Değişecek: {len(r['changed'])}   Zaten doğru: {len(r['ok'])}   "
                   f"Atlanan: {len(r['dup']) + len(r['unknown']) + len(r['missing'])}   "
                   f"Dikkat (ad/numara uyuşmazlığı): {len(r['mismatch'])}\n"
                   "Üçlüler (ad, numara, üretici no) birlikte taşınır; ad yazımları tek biçime çevrilir.")
        secs = [("ATLANDI – aynı distribütör iki yuvada (elle düzelt)", r["dup"]),
                ("ATLANDI – bilinmeyen veya boş distribütör adı (elle düzelt)", r["unknown"]),
                ("ATLANDI – distribütör alanları eksik (önce 22 alana tamamla)", r["missing"]),
                ("DİKKAT – ad ile numara uyuşmuyor (düzeltilmedi, kontrol et)", r["mismatch"]),
                ("Değişecek", r["changed"])]
        if self._maint_preview("Distribütör sırasını düzenle", summary, secs, "Uygula", bool(r["changed"])):
            self.cfg["dist_order"] = list(order)
            save_config(self.cfg)
            self._maint_write(lib, new, f"{len(r['changed'])} sembolün distribütör sırası düzenlendi.")

    def maint_sim(self):
        lib, text = self._maint_lib()
        if not lib:
            return
        try:
            new, r = plan_sim_fill(text)
        except Exception as e:  # noqa
            messagebox.showerror("Okunamadı", str(e))
            return
        summary = (f"R, C, L sembolleri: doldurulacak {len(r['filled'])}, onarılacak {len(r['fixed'])}, "
                   f"zaten dolu {len(r['has'])}, "
                   f"atlanan {len(r['missing']) + len(r['novalue']) + len(r['pins'])}\n"
                   "Sim.Device = R/C/L, Sim.Params = Value'dan (0.1UF → 0.1u, dirençte 1M → 1000k), Sim.Pins = 1=+ 2=-. "
                   "Dolu alanlara dokunulmaz.")
        secs = [("ATLANDI – Value okunamadı (elle gir)", r["novalue"]),
                ("ATLANDI – pinler 1 ve 2 değil (ör. direnç dizisi)", r["pins"]),
                ("ATLANDI – Sim alanları eksik (önce 22 alana tamamla)", r["missing"]),
                ("ONARILACAK – önceki sürüm birim önekini yazmamış (c=0.1 = 0,1 F)", r["fixed"]),
                ("Doldurulacak", r["filled"])]
        if self._maint_preview("Simülasyon bilgilerini tamamla", summary, secs, "Uygula",
                               bool(r["filled"] or r["fixed"])):
            self._maint_write(lib, new, f"{len(r['filled'])} sembol tamamlandı, "
                                        f"{len(r['fixed'])} sembol onarıldı.")

    def _fp_paths(self):
        """Footprint klasörü, 3D klasörü, 3D değişkeni: Ayarlar penceresindeki değer > kayıtlı ayar."""
        f = getattr(self, "_settings_paths", None)
        cur = f() if f else {}
        return {k: (cur.get(k) or self.cfg.get(k) or "").strip() for k in ("pretty_dir", "model_dir", "model_var")}

    def _resolve_model(self, ref, pdir, paths):
        """Footprint'teki model yolunu dosyaya çevirir: ${DEĞİŞKEN} (ayardaki değişken = 3D klasörü,
        yoksa ortam değişkeni), tam yol veya .pretty'ye göreli yol. Bulunamazsa ''."""
        ref = str(ref or "")
        var = re.sub(r"^\$\{?|\}$", "", paths.get("model_var") or "")

        def sub(m):
            name = m.group(1) or m.group(2)
            if var and name == var and paths.get("model_dir"):
                return paths["model_dir"]
            return os.environ.get(name, m.group(0))
        p = re.sub(r"\$\{(\w+)\}|\$\((\w+)\)", sub, ref).replace("\\", "/")
        for c in (p, os.path.join(pdir, p), os.path.join(os.path.dirname(pdir), p)):
            if c and os.path.isfile(c):
                return c
        stem = os.path.splitext(p)[0]
        for c in (stem + ".wrl", os.path.join(pdir, stem + ".wrl")):
            if os.path.isfile(c):
                return c
        return ""

    def maint_courtyard(self):
        paths = self._fp_paths()
        pdir = paths["pretty_dir"]
        if not pdir or not os.path.isdir(pdir):
            messagebox.showwarning("Kütüphane bakımı", "Önce Ayarlar → Kütüphaneler'den footprint kütüphanesini seç.")
            return
        self._need_shapely()
        names = list_footprints(pdir)
        found, errs, info = [], [], []
        for i, nm in enumerate(names):
            self.set_status(f"Footprint denetleniyor: {i + 1}/{len(names)} {nm}")
            self.root.update_idletasks()
            fp = os.path.join(pdir, nm + ".kicad_mod")
            try:
                with open(fp, encoding="utf-8") as f:
                    text = f.read()
                g = fp_geometry(text)
                mfile = self._resolve_model(g["models"][0][1], pdir, paths) if g["models"] else ""
                bb3 = model_bbox3(mfile) if mfile else None
                r = analyze_courtyard(text, bb3, "", nm)
                if g["models"] and not mfile:
                    r["model_note"] = "3D model dosyası bulunamadı"
                elif g["models"] and bb3 is None:
                    r["model_note"] = "3D model ölçüsü okunamadı (WRL yok; STEP için OpenCascade kurulu değil)"
                if r["status"] != "ok" or r["attr_new"]:
                    found.append((nm, fp, text, r))
                if r["model_note"]:
                    info.append(f"{nm}: {r['model_note']}")
                if r["status"] == "ok" and r["gap"] > 0.001:
                    info.append(f"{nm}: courtyard çizgilerinde {r['gap']:.3f} mm uç boşluğu")
            except Exception as e:  # noqa
                errs.append(f"{nm}: {e}")
        self.set_status("")
        dk = self._density_default()
        lab = next(x[1] for x in DENSITIES if x[0] == dk)
        dim = lambda b: f"{b[2] - b[0]:.2f}×{b[3] - b[1]:.2f}" if b else "yok"   # noqa: E731
        sec = {"yok": [], "açık": [], "küçük": [], "büyük": [], "attr": []}
        for nm, _, _, r in found:
            if r["status"] != "ok":
                pr = r["props"].get(dk)
                pay = f"{r['min_pay']:.2f}" if r.get("min_pay") is not None and r["min_pay"] >= 0 else "-"
                sec[r["status"]].append(f"{nm}: {dim(r['old'])} (en dar pay {pay}) → {dim(pr['bbox'])} mm "
                                        f"({'dikdörtgen' if pr['kind'] == 'rect' else 'kontur'}, pay {pr['cl']:.2f})"
                                        if pr else nm)
            if r["attr_new"]:
                sec["attr"].append(f"{nm}: {r['attr_old'] or 'yok'} → {r['attr_new']}")
        summary = (f"Klasör: {pdir}\nFootprint: {len(names)}   Düzeltilecek: {len(found)}   "
                   f"Okunamadı: {len(errs)}\n"
                   f"Toplu uygulamada kart yoğunluğu: {lab} (son seçimin; tek tek gösterimde her biri için seçilir).\n"
                   "Mevcut courtyard, pad + gövdeyi en sıkı yoğunluğun payıyla içine alıyorsa (konturlu olsa da) "
                   "dokunulmaz.\n"
                   "Montaj türü (attr): delikli pad varsa through_hole, yalnız SMD pad varsa smd.")
        secs = [("OKUNAMADI", errs),
                ("Courtyard yok", sec["yok"]),
                ("Courtyard kapalı değil (çizgi uçları birleşmiyor)", sec["açık"]),
                ("Courtyard yetersiz (pad / gövde en sıkı payla bile içinde değil)", sec["küçük"]),
                ("Courtyard gereğinden büyük (seyrek öneriden de büyük)", sec["büyük"]),
                ("Montaj türü (attr) eksik / yanlış", sec["attr"]),
                ("Bilgi (değiştirilmez)", info)]
        one = tk.BooleanVar(value=True)
        if not self._maint_preview("Footprint courtyard ve montaj türü", summary, secs, "Uygula", bool(found),
                                   check=("Her footprint'i çizimle tek tek göster ve sor", one)):
            return
        done, fail = 0, []
        for nm, fp, text, r in found:
            ch = self.courtyard_dialog(nm, r) if one.get() else {
                "density": dk if r["status"] != "ok" else None, "attr": bool(r["attr_new"])}
            if not (ch["density"] or ch["attr"]):
                continue
            try:
                new = apply_courtyard(text, r, ch["density"], ch["attr"])
                shutil.copy2(fp, fp + ".bak")
                with open(fp, "w", encoding="utf-8", newline="\n") as f:
                    f.write(new)
                done += 1
            except Exception as e:  # noqa
                log_error(traceback.format_exc())
                fail.append(f"{nm}: {e}")
        msg = f"{done} footprint güncellendi (yedekler: .bak)."
        self.set_status(msg)
        if fail:
            messagebox.showwarning("Footprint courtyard ve montaj türü", msg + "\n\n" + "\n".join(fail))
        else:
            messagebox.showinfo("Tamamlandı", tr(msg) + "\n\n" + tr("KiCad açıksa footprint kütüphanesini yeniden yükle."))

    def maint_rename_mpn(self):
        lib, text = self._maint_lib()
        if not lib:
            return
        try:
            new, r, plan = plan_rename_mpn(text)
        except Exception as e:  # noqa
            messagebox.showerror("Okunamadı", str(e))
            return
        summary = (f"Yeniden adlandırılacak: {len(r['renamed'])}   Adında zaten var: {len(r['has'])}   "
                   f"Atlanan: {len(r['nompn']) + len(r['clash'])}   "
                   f"Dikkat (numaralar farklı): {len(r['mismatch'])}\n"
                   "Numara: Digi-Key yuvası, yoksa LCSC, Mouser, Farnell. Alanlar ve çizim değişmez.\n"
                   "DİKKAT: Bu sembolleri kullanan şemalar eski adı arar. Uygulamadan sonra şema klasörünü "
                   "seçersen bağlantılar da çevrilir.")
        secs = [("ATLANDI – üretici numarası yok", r["nompn"]),
                ("ATLANDI – yeni ad kütüphanede zaten var (elle düzelt)", r["clash"]),
                ("DİKKAT – yuvalardaki üretici numaraları farklı (adda ilk numara kullanıldı)", r["mismatch"]),
                ("Yeniden adlandırılacak", r["renamed"])]
        if not self._maint_preview("Sembol adlarına üretici no ekle", summary, secs, "Uygula", bool(plan)):
            return
        stamp = time.strftime("%Y%m%d-%H%M")
        csv_path = os.path.splitext(lib)[0] + f"_ad_degisiklikleri_{stamp}.csv"
        try:
            with open(csv_path, "w", encoding="utf-8-sig", newline="") as f:
                w = csv.writer(f, delimiter=";")
                w.writerow(["Eski ad", "Yeni ad"])
                w.writerows(sorted(plan.items()))
        except OSError as e:
            log_error(f"Ad listesi yazılamadı: {e}")
            csv_path = ""
        if not self._maint_write(lib, new, f"{len(plan)} sembol yeniden adlandırıldı."):
            return
        nick = os.path.splitext(os.path.basename(lib))[0]
        q_text = (f"Şemalardaki '{nick}:...' bağlantıları da yeni adlara çevrilsin mi?\n"
                  "Proje klasörünü seç; alt klasörlerdeki tüm .kicad_sch dosyaları taranır.\n"
                  "KiCad'de proje açıksa önce kapat.")
        if csv_path:
            q_text += f"\nAd listesi: {csv_path}"
        while messagebox.askyesno("Şemaları güncelle", q_text):
            folder = filedialog.askdirectory(title="Proje klasörünü seç")
            if not folder:
                break
            self._maint_sch(folder, nick, plan)
            q_text = "Başka bir proje klasörü de güncellensin mi?"

    def _maint_sch(self, folder, nick, plan):
        files = [os.path.join(dp, f) for dp, _, fs in os.walk(folder) for f in fs if f.endswith(".kicad_sch")]
        out, other, errs = {}, set(), []
        for fp in files:
            try:
                with open(fp, encoding="utf-8") as f:
                    t = f.read()
                nt, n, ot = plan_sch_rename(t, nick, plan)
                other.update(ot)
                if nt != t:
                    out[fp] = (nt, n)
            except Exception as e:  # noqa
                errs.append(f"{os.path.relpath(fp, folder)}: {e}")
        rel = lambda fp: os.path.relpath(fp, folder)   # noqa: E731
        summary = (f"Klasör: {folder}\nŞema dosyası: {len(files)}   Değişecek: {len(out)}   "
                   f"Yerleşik sembol: {sum(n for _, n in out.values())}\n"
                   f"Takma ad: {nick} (kütüphane dosyasının adı)")
        secs = [("OKUNAMADI", errs),
                ("DEĞİŞTİRİLMEDİ – başka takma adla bağlı (sym-lib-table'daki adı kontrol et)", sorted(other)),
                ("Değişecek", [f"{rel(fp)}: {n} sembol" for fp, (_, n) in sorted(out.items())])]
        if not self._maint_preview("Şemaları güncelle", summary, secs, "Uygula", bool(out)):
            return
        done, fail = 0, []
        for fp, (nt, _) in out.items():
            try:
                parse_sexpr(nt)
                shutil.copy2(fp, fp + ".bak")
                with open(fp, "w", encoding="utf-8", newline="\n") as f:
                    f.write(nt)
                done += 1
            except Exception as e:  # noqa
                log_error(traceback.format_exc())
                fail.append(f"{rel(fp)}: {e}")
        msg = f"{done} şema dosyası güncellendi (yedekler: .bak)."
        self.set_status(msg)
        if fail:
            messagebox.showwarning("Şemaları güncelle", msg + "\n\n" + "\n".join(fail))
        else:
            messagebox.showinfo("Tamamlandı", msg)

    def maint_fill_dists(self):
        if self.busy:
            return
        lib, text = self._maint_lib()
        if not lib:
            return
        if not (self.api.mouser_ok() or self.api.dk_ok() or self.api.farnell_ok() or self.api.lcsc_ok()):
            messagebox.showwarning("Ayar eksik", "Önce Ayarlar'dan API bilgilerini gir.")
            return
        if not messagebox.askyesno(
                "Boş distribütör kayıtlarını doldur",
                "Kütüphanedeki her sembolde boş distribütör yuvaları, dolu kayıttaki üretici numarasıyla "
                "diğer distribütörlerde aranacak.\n\n"
                "• Dolu alanlara dokunulmaz.\n"
                "• Birden fazla aday varsa en yüksek stoklu alınır.\n"
                "• Bulunamayan yuva boş kalır.\n"
                "• Önce taranır; yazmadan önce sonuçları gösterip onay istenir.\n\n"
                "Mouser'da iki sorgu arası 2 sn; günlük sınır Mouser ve Digi-Key için ~1000 sorgu.\n"
                "Başlatılsın mı?"):
            return
        order = dist_order(self.cfg)
        stop = threading.Event()
        box = {}
        # İlerleme penceresi (program donmaz; Durdur = o ana kadar bulunanlar gösterilir)
        pw = tk.Toplevel(self.root)
        pw.withdraw()
        pw.title(tr("Boş distribütör kayıtları taranıyor"))
        pw.transient(self.root)
        pv = tk.StringVar(value=tr("Başlıyor..."))
        ttk.Label(pw, textvariable=pv, padding=(14, 12), width=70).pack(anchor="w")
        bar = ttk.Progressbar(pw, length=480, mode="determinate")
        bar.pack(padx=14)
        ttk.Button(pw, text=tr("Durdur"), command=stop.set).pack(pady=10)
        pw.protocol("WM_DELETE_WINDOW", stop.set)
        center_on(pw, self.root)
        pw.deiconify()
        t0 = time.time()

        def progress(i, n, name):
            def ui():
                left = (time.time() - t0) / max(i - 1, 1) * (n - i) / 60 if i > 1 else 0
                bar.configure(maximum=n, value=i)
                pv.set(tr(f"{i}/{n}: {name}") + (f"   (~{left:.0f} dk)" if i > 1 else ""))
            self.root.after(0, ui)

        def work():
            try:
                box["r"] = plan_fill_dists(self.api, text, order, progress, stop)
            except Exception as e:  # noqa
                log_error(traceback.format_exc())
                box["e"] = e
        self.busy = True
        th = threading.Thread(target=work, daemon=True)
        th.start()
        wait_responsive(lambda: not th.is_alive())
        self.busy = False
        try:
            pw.destroy()
        except tk.TclError:
            pass
        if "e" in box:
            messagebox.showerror("Kütüphane bakımı", str(box["e"]))
            return
        edits, desc_edits, r = box["r"]
        mins = (time.time() - t0) / 60
        summary = (("YARIDA KESİLDİ – yalnızca taranan semboller gösteriliyor.\n" if r["stopped"] else "")
                   + f"Eklenecek kayıt: {r['n_add']} ({len(r['add'])} sembolde)   "
                   f"Zaten tam: {r['full']}   Datasheet: {len(r['ds'])}   "
                   f"Description: {len(r['desc_auto'])} genel → yazılacak, {len(r['desc'])} farklı → onayına   "
                   f"Süre: {mins:.1f} dk\n"
                   "Aşağıdakileri inceleyip 'Ekle' dersen önce .bak yedeği alınır, sonra yazılır. "
                   "Dolu alanlara dokunulmaz.")
        secs = [("EKLENECEK", r["add"]),
                ("DATASHEET – Digi-Key bağlantısı yazılacak", r["ds"]),
                ("DESCRIPTION – boş veya genel metin, Digi-Key açıklamasıyla değiştirilecek", r["desc_auto"]),
                ("DESCRIPTION – Digi-Key detaylı açıklaması farklı (alttaki kutu işaretliyse yazılır)",
                 r["desc"]),
                ("BULUNAMADI – bu distribütörlerde yok, yuva boş kalır", r["notfound"]),
                ("ÜRETİCİ NUMARASI YOK – aranamadı", r["nompn"]),
                ("ATLANDI", r["skip"]),
                ("HATA", r["err"])]
        desc_ok = tk.BooleanVar(value=False)
        if not self._maint_preview("Boş distribütör kayıtlarını doldur", summary, secs, "Ekle",
                                   bool(edits or desc_edits),
                                   check=(f"Description değişikliklerini de uygula ({len(desc_edits)})",
                                          desc_ok) if desc_edits else None):
            return
        new = _set_prop_values(text, edits + (desc_edits if desc_ok.get() else []))
        try:
            with open(lib, encoding="utf-8") as f:
                if f.read() != text:
                    messagebox.showwarning("Kütüphane bakımı", "Kütüphane tarama sırasında değişmiş; "
                                           "yazılmadı. Taramayı yeniden başlat.")
                    return
        except OSError as e:
            messagebox.showerror("Kütüphane bakımı", str(e))
            return
        self._maint_write(lib, new, f"{r['n_add']} distribütör kaydı eklendi, {len(r['ds'])} Datasheet, "
                                    f"{len(r['desc_auto']) + (len(desc_edits) if desc_ok.get() else 0)} Description güncellendi.")

    def complete_fields(self):
        """Kütüphanedeki tüm sembollere eksik alanları (boş, gizli, şablon sırasıyla) ekler."""
        lib = self._lib_path()
        if not lib:
            return
        try:
            with open(lib, encoding="utf-8") as f:
                text = f.read()
            _, report = fill_missing_fields(text)
            total = len(top_symbols(parse_sexpr(text)))
        except Exception as e:
            messagebox.showerror("Okunamadı", str(e))
            return
        if not report:
            messagebox.showinfo("Kütüphane alanları",
                                f"{total} sembolün hepsinde {len(FIELD_NAMES)} alan zaten var.")
            return
        counts = {}
        for fields in report.values():
            for f in fields:
                counts[f] = counts.get(f, 0) + 1
        lines = [f"  {f}: {n} sembol" for f, n in sorted(counts.items(),
                                                       key=lambda x: FIELD_NAMES.index(x[0]))]
        msg = (f"{total} sembolden {len(report)} tanesine eksik alan eklenecek:\n\n"
               + "\n".join(lines)
               + "\n\nAlanlar boş ve gizli eklenir (Distributor 3 = LCSC, Distributor 4 = Farnell). "
                 "Mevcut değerlere ve çizimlere dokunulmaz.\n"
                 f"Önce yedek alınır: {os.path.basename(lib)}.bak\n"
                 "KiCad'de bu kütüphane açıksa önce kapat.\n\nDevam edilsin mi?")
        if not messagebox.askyesno("Kütüphane alanlarını tamamla", msg):
            return
        try:
            report = complete_library(lib)
        except Exception as e:
            messagebox.showerror("Yazılamadı", str(e))
            return
        self.set_status(f"{len(report)} sembol {len(FIELD_NAMES)} alana tamamlandı: {lib}")
        messagebox.showinfo("Tamamlandı", f"{len(report)} sembol güncellendi.\nYedek: {lib}.bak")


# ---------------------------------------------------------------------------
# Başlatma
# ---------------------------------------------------------------------------
def log_error(text):
    try:
        with open(LOG_PATH, "a", encoding="utf-8") as f:
            f.write(time.strftime("%Y-%m-%d %H:%M:%S ") + text + "\n")
    except OSError:
        pass


def open_folder(path):
    try:
        if sys.platform.startswith("win"):
            os.startfile(path)
        else:
            import subprocess
            subprocess.Popen(["open" if sys.platform == "darwin" else "xdg-open", path])
    except Exception as e:  # noqa
        messagebox.showinfo("Klasör", f"Klasör: {path}\n({e})")


def wait_responsive(is_done, timeout=None, step=0.05):
    """Bir işin bitmesini beklerken pencereyi canlı tutar (donma / 'yanıt vermiyor' olmaz).
    Süre dolarsa False döner."""
    root = tk._default_root
    t0 = time.time()
    while not is_done():
        if timeout and time.time() - t0 > timeout:
            return False
        try:
            if root is not None:
                root.update()
        except tk.TclError:
            pass
        time.sleep(step)
    return True


def ensure_package(name, pip_name=None, why=""):
    """Paketi içe aktarır; yoksa program klasöründeki python_paketleri/ içine kurmayı önerir.
    Kurulum ayrı bir konsol penceresinde görünür; program bu sırada donmaz. Modül veya None döner."""
    import importlib
    try:
        return importlib.import_module(name)
    except ImportError:
        pass
    pip_name = pip_name or name
    if not messagebox.askyesno(
            "Eksik paket",
            f"'{pip_name}' paketi yüklü değil.{why}\n\nŞimdi kurulsun mu?\n"
            f"Kurulum yeri: {PKG_DIR}\n"
            "İlerlemeyi açılan siyah pencerede görebilirsin; bitince kendiliğinden kapanır."):
        return None
    import subprocess
    exe = sys.executable
    if exe.lower().endswith("pythonw.exe"):
        exe = exe[:-len("pythonw.exe")] + "python.exe"
    os.makedirs(PKG_DIR, exist_ok=True)
    cmd = [exe, "-m", "pip", "install", "--upgrade", "--target", PKG_DIR, pip_name]
    log_path = os.path.join(PKG_DIR, "kurulum.log")
    try:
        if sys.platform.startswith("win"):
            proc = subprocess.Popen(cmd, creationflags=getattr(subprocess, "CREATE_NEW_CONSOLE", 0))
        else:
            proc = subprocess.Popen(cmd, stdout=open(log_path, "w"), stderr=subprocess.STDOUT)
        root = tk._default_root
        old = None
        try:
            if root is not None and root.winfo_viewable():
                old = root.title()
                root.title(tr("Paket kuruluyor: {}...").replace("{}", pip_name))
        except tk.TclError:
            pass
        wait_responsive(lambda: proc.poll() is not None)
        if old is not None:
            try:
                root.title(old)
            except tk.TclError:
                pass
        if proc.returncode != 0:
            raise RuntimeError(f"pip çıkış kodu {proc.returncode}")
        if PKG_DIR not in sys.path:
            sys.path.append(PKG_DIR)
        importlib.invalidate_caches()
        mod = importlib.import_module(name)
        messagebox.showinfo("Kuruldu", f"{pip_name} kuruldu.\nYer: {PKG_DIR}")
        return mod
    except Exception as e:
        log_error(f"Paket kurulamadı ({pip_name}):\n" + traceback.format_exc())
        messagebox.showerror("Yüklenemedi",
                             f"{pip_name} yüklenemedi:\n{e}\n\nTerminalde şunu çalıştır:\n"
                             f'"{exe}" -m pip install --target "{PKG_DIR}" {pip_name}')
        return None


def force_ipv4():
    """Bağlantıları yalnızca IPv4 ile kur. Ağda IPv6 çalışmıyorsa Windows her
    IPv6 denemesinde ~21 sn bekleyip sonra IPv4'e geçer; bu gecikmeyi önler."""
    import socket
    try:
        import urllib3.util.connection as uc
        uc.allowed_gai_family = lambda: socket.AF_INET
    except Exception:
        log_error("IPv4 zorlaması uygulanamadı:\n" + traceback.format_exc())


def ensure_requests(root):
    global requests
    requests = ensure_package("requests")
    if requests is not None:
        force_ipv4()
    return requests is not None


def main():
    global LANG
    LANG = load_config().get("lang") or "tr"
    if LANG not in LANGS:
        LANG = "tr"
    root = tk.Tk()
    root.withdraw()

    def report(exc, val, tb):
        text = "".join(traceback.format_exception(exc, val, tb))
        log_error(text)
        messagebox.showerror("Beklenmeyen hata", f"{val}\n\nAyrıntı: {LOG_PATH}")
    root.report_callback_exception = report

    if not ensure_requests(root):
        root.destroy()
        return
    try:
        ttk.Style().theme_use("clam" if sys.platform.startswith("linux") else ttk.Style().theme_use())
    except tk.TclError:
        pass
    App(root)
    root.deiconify()
    root.mainloop()


if __name__ == "__main__":
    try:
        main()
    except Exception:
        log_error(traceback.format_exc())
        raise
