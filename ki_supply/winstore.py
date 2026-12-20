# -*- coding: utf-8 -*-
"""Windows kayıt defterinde (HKCU, yönetici hakkı gerekmez) küçük metin değerleri: API anahtarları ve tarayıcı seçimi.
MSI kaldırılırken yalnız tarayıcı seçimi silinir; API anahtarları kalır (yeniden kurulunca bulunur). Yazılamazsa çağıran ayar dosyasına düşer."""
import os

REG_KEY = r"Software\ki-supply"


def enabled():
    """Yalnız Windows'ta ve varsayılan ayar klasöründe kullanılır; --config-dir / profil kendi dosyasında tutar."""
    return os.name == "nt" and not os.environ.get("KI_SUPPLY_CONFIG_DIR")


def get(name):
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, REG_KEY) as key:
            return str(winreg.QueryValueEx(key, name)[0] or "")
    except (OSError, ImportError):
        return ""


def put(name, value):
    """Değeri yazar; boş değer değeri siler. Başarılıysa True, yazılamadıysa False."""
    try:
        import winreg
        if value:
            with winreg.CreateKey(winreg.HKEY_CURRENT_USER, REG_KEY) as key:
                winreg.SetValueEx(key, name, 0, winreg.REG_SZ, value)
        else:
            try:
                with winreg.OpenKey(winreg.HKEY_CURRENT_USER, REG_KEY, 0, winreg.KEY_SET_VALUE) as key:
                    winreg.DeleteValue(key, name)
            except FileNotFoundError:
                pass
        return True
    except (OSError, ImportError):
        return False
