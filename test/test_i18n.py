"""Çeviri denetimi: yeni bir Türkçe arayüz metni eklenip English/Deutsch çevirisi unutulursa bu testler başarısız olur."""
import pytest

from ki_supply import i18n_check as C
from ki_supply import translate as T


def test_no_untranslated_ui_strings():
    gaps = C.find_gaps()
    assert not gaps, "Çevirisi eksik metin(ler) — ki_supply/messages_ui.py içine (tr, en, de) satırı ekleyin:\n" + "\n".join(
        f"  {g['file']}:{g['line']}  {g['text']!r}  {g['missing']}" for g in gaps)


def test_translation_table_is_healthy():
    p = C.table_problems()
    assert not p["conflicts"], f"Aynı Türkçe metin farklı çevrilmiş: {p['conflicts'][:5]}"
    assert not p["empty"], f"Boş çeviri: {p['empty'][:5]}"
    assert not p["placeholders"], f"{{}} sayısı uyuşmuyor: {p['placeholders'][:5]}"
    assert p["rows"] > 800


@pytest.mark.parametrize("lang", ["en", "de"])
def test_formatted_messages_follow_the_language(lang):
    # gerçek ileti örnekleri (kayıt raporu, bakım önizlemesi, ayar notu)
    for tr_text in ("3D model: üzerine yazıldı (x.step)", "Sembol çizimi: EasyEDA (C25804)",
                    "Sıra: Mouser → Digikey", "Kütüphane tarama sırasında değişmiş; yazılmadı. Taramayı yeniden başlat.",
                    "'pillow' paketi yüklü değil."):
        assert T.tr_to(tr_text, lang) != tr_text, tr_text


def test_i18n_check_detects_a_missing_translation(tmp_path):
    f = tmp_path / "ornek.py"
    f.write_text('print("Bu cümlenin çevirisi hiçbir tabloda yoktur: şüphesiz!")\n', encoding="utf-8")
    gaps = C.find_gaps([f])
    assert len(gaps) == 1 and gaps[0]["missing"] == ["en", "de"]
