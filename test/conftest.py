import os
import tempfile

# Gerçek kullanıcı ayarına dokunulmasın: ki_supply içe aktarılmadan önce ayar klasörü geçici yapılır
os.environ.setdefault("KI_SUPPLY_CONFIG_DIR", tempfile.mkdtemp(prefix="kisupply_test_"))

import pytest  # noqa: E402

from ki_supply import core  # noqa: E402


@pytest.fixture(autouse=True)
def no_real_keyboard(monkeypatch):
    """Sahte klavye: hiçbir test gerçek klavyeyi beklemez (beklerse test sonsuza kadar asılı kalır). input() boş satır alır (Enter),
    ok tuşlu menünün gerçek tuş okuyucusu Esc döner (menünün kendisi çalışır). Klavye yanıtı gereken testler bunları kendi değerleriyle ezer."""
    import io
    from ki_supply import menu
    monkeypatch.setattr("sys.stdin", io.StringIO(""))
    monkeypatch.setattr("builtins.input", lambda prompt="": "")
    monkeypatch.setattr(menu, "_read_key_windows", lambda: menu.ESC)
    monkeypatch.setattr(menu, "_read_key_posix", lambda: menu.ESC)


@pytest.fixture(autouse=True)
def cli_json_by_default(monkeypatch):
    """Mevcut CLI testleri çıktıyı JSON olarak ayrıştırır; terminalin okunur varsayılan çıktısı ayrı testlerde (KI_SUPPLY_JSON kaldırılarak) denenir."""
    monkeypatch.setenv("KI_SUPPLY_JSON", "1")


@pytest.fixture(autouse=True)
def turkish_by_default(monkeypatch):
    """Varsayılan dil İngilizce; mevcut testler Türkçe metinleri denetler, o yüzden Türkçe istenir. Varsayılan dil testleri bunu kaldırır."""
    monkeypatch.setenv("KI_SUPPLY_LANG", "tr")


@pytest.fixture
def env(tmp_path, monkeypatch):
    """Her test için ayrı ayar klasörü, kütüphane, footprint ve 3D klasörü."""
    cfgdir = tmp_path / "cfg"
    cfgdir.mkdir()
    monkeypatch.setattr(core, "APP_DIR", str(cfgdir))
    monkeypatch.setattr(core, "CONFIG_PATH", str(cfgdir / "settings.json"))
    monkeypatch.setattr(core, "TEMPLATE_DIR", str(cfgdir / "sembol_sablonlari"))
    monkeypatch.setattr(core, "LOG_PATH", str(cfgdir / "hata.log"))
    (tmp_path / "udmu.pretty").mkdir()
    (tmp_path / "3d").mkdir()
    cfg = core.load_config()
    cfg.update(library=str(tmp_path / "udmu.kicad_sym"), pretty_dir=str(tmp_path / "udmu.pretty"),
               model_dir=str(tmp_path / "3d"), easyeda_enabled=False)
    core.save_config(cfg)
    core.ensure_templates()
    return cfg


def fake_lcsc_result():
    """Ağ olmadan LCSC arama sonucu (gerçek biçimde)."""
    lcsc = {"productCode": "C25804", "productModel": "0603WAF1002T5E",
            "productNameEn": "10kΩ ±1% 100mW 0603 Chip Resistor - Surface Mount",
            "productDescEn": "100mW Thick Film Resistors 75V ±100ppm/℃ ±1% 10kΩ 0603",
            "brandNameEn": "UNI-ROYAL(Uniroyal Elec)", "parentCatalogName": "Resistors",
            "catalogName": "Chip Resistor - Surface Mount", "pdfUrl": "//datasheet.lcsc.com/x.pdf",
            "paramVOList": [{"paramNameEn": "Resistance", "paramValueEn": "10kΩ"}]}
    return {"query": "C25804", "mouser": None, "dk": None, "farnell": None, "lcsc": lcsc,
            "mpn": "0603WAF1002T5E", "mpn_source": "LCSC", "notes": []}
