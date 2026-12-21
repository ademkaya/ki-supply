"""packaging/msi.py: lisans RTF'i, WiX komutu ve .spec dosyasının tutarlılığı (WiX ve PyInstaller çalıştırılmaz)."""
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def load():
    sys.path.insert(0, str(ROOT / "packaging"))
    try:
        import msi
        return msi
    finally:
        sys.path.pop(0)


def test_license_rtf_escapes_special_and_non_ascii_characters():
    rtf = load().license_rtf("A\\B {c}\nü İ")
    assert rtf.startswith("{\\rtf1") and rtf.endswith("}")
    assert "A\\\\B \\{c\\}" in rtf and "\\par" in rtf and "\\u252?" in rtf and "\\u304?" in rtf
    assert rtf.isascii()


def test_wix_command_has_everything_the_wxs_file_needs():
    args = load().wix_args("wix", "C:/app", "1.3.0", "l.rtf", "i.ico", "x.wxs", "o.msi")
    joined = " ".join(args)
    assert args[:2] == ["wix", "build"] and "-ext WixToolset.UI.wixext" in joined and "-culture en-US" in joined
    assert "-bindpath app=C:/app" in joined and "-d Version=1.3.0" in joined and "-d LicenseRtf=l.rtf" in joined
    assert "-d IconFile=i.ico" in joined and args[-3:] == ["-o", "o.msi", "x.wxs"] or args[-1] == "x.wxs"
    wxs = (ROOT / "packaging" / "ki-supply.wxs").read_text(encoding="utf-8")
    for variable in re.findall(r"\$\((\w+)\)", wxs):
        assert f"-d {variable}=" in joined, variable          # .wxs'in beklediği her değişken komutta verilir


def test_spec_builds_the_three_programs_and_the_web_page():
    spec = (ROOT / "packaging" / "ki-supply.spec").read_text(encoding="utf-8")
    for name in ("ki-supply", "ki-supply-cli", "ki-supply-mcp"):
        assert f'"{name}"' in spec
    for entry in ("gui_entry.py", "cli_entry.py", "mcp_entry.py"):
        assert (ROOT / "packaging" / entry).is_file() and entry in spec
    assert "ki_supply/web" in spec and "MERGE(" in spec and "ki-supply.ico" in spec


def test_spec_file_is_not_git_ignored():
    ignore = (ROOT / ".gitignore").read_text(encoding="utf-8")
    assert "!packaging/ki-supply.spec" in ignore


def test_msi_version_follows_the_package_version():
    import ki_supply
    assert load().msi_version() == ki_supply.__version__
    assert re.fullmatch(r"\d+\.\d+\.\d+", ki_supply.__version__)


def test_uninstall_removes_only_the_browser_choice_and_keeps_the_api_keys():
    wxs = (ROOT / "packaging" / "ki-supply.wxs").read_text(encoding="utf-8")
    assert re.search(r'<RemoveRegistryValue[^>]*Key="Software\\ki-supply"[^>]*Name="web_browser"', wxs)
    assert "ForceDeleteOnUninstall" not in wxs                # anahtarların durduğu kayıt defteri anahtarı silinmez
    import ki_supply.webbrowsers as wb
    assert wb.REG_KEY == r"Software\ki-supply" and wb._REG_VALUE == "web_browser"


def test_upgrade_installs_the_new_version_before_removing_the_old_one():
    wxs = (ROOT / "packaging" / "ki-supply.wxs").read_text(encoding="utf-8")
    assert 'Schedule="afterInstallExecute"' in wxs          # eski sürümün kaldırılması kayıt defterindeki anahtarları silmesin


def test_uninstall_also_removes_the_fallback_browser_file():
    wxs = (ROOT / "packaging" / "ki-supply.wxs").read_text(encoding="utf-8")
    assert re.search(r'<RemoveFile[^>]*Name="tarayici.json"[^>]*On="uninstall"', wxs)
    assert 'LocalAppDataFolder' in wxs


def test_installing_the_same_version_again_replaces_it_instead_of_adding_a_second_entry():
    wxs = (ROOT / "packaging" / "ki-supply.wxs").read_text(encoding="utf-8")
    assert 'AllowSameVersionUpgrades="yes"' in wxs


def test_welcome_page_tells_the_user_to_close_a_running_ki_supply_first():
    wxl = (ROOT / "packaging" / "ki-supply.en-us.wxl").read_text(encoding="utf-8")
    assert 'Id="WelcomeDlgDescription"' in wxl and "close" in wxl.lower() and "ki-supply" in wxl
    args = load().wix_args("wix", "app", "1.0", "l.rtf", "i.ico", "x.wxs", "o.msi")
    assert "-loc" in args and args[args.index("-loc") + 1].endswith("ki-supply.en-us.wxl")


def test_installer_closes_a_running_ki_supply_instead_of_failing_on_locked_files():
    wxs = (ROOT / "packaging" / "ki-supply.wxs").read_text(encoding="utf-8")
    assert re.search(r'<util:CloseApplication[^>]*Target="ki-supply\.exe"[^>]*TerminateProcess="0"', wxs)
    assert "WixToolset.Util.wixext" in " ".join(load().wix_args("wix", "a", "1", "l", "i", "x", "o"))


def test_language_template_goes_into_the_installed_program_and_the_source_package():
    spec = (ROOT / "packaging" / "ki-supply.spec").read_text(encoding="utf-8")
    assert '"languages"' in spec and "template.json" in spec
    pyproject = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    assert '"languages"' in pyproject.split("[tool.hatch.build.targets.sdist]")[1]


def test_last_page_before_install_lists_the_folder_and_the_size(tmp_path):
    (tmp_path / "sub").mkdir()
    (tmp_path / "a").write_bytes(b"x" * 1024 * 1024)
    (tmp_path / "sub" / "b").write_bytes(b"x" * 1024 * 1024 * 2)
    assert load().install_size_mb(str(tmp_path)) == 3
    assert "-d InstallSizeMB=3" in " ".join(load().wix_args("wix", str(tmp_path), "1.0", "l", "i", "x", "o"))
    wxs = (ROOT / "packaging" / "ki-supply.wxs").read_text(encoding="utf-8")
    assert re.search(r'<Property Id="KISUPPLYSIZE" Value="\$\(InstallSizeMB\)"', wxs)
    wxl = (ROOT / "packaging" / "ki-supply.en-us.wxl").read_text(encoding="utf-8")
    text = re.search(r'Id="VerifyReadyDlgInstallText" Value="([^"]+)"', wxl).group(1)
    assert "[INSTALLFOLDER]" in text and "[KISUPPLYSIZE] MB" in text


def test_progress_lines_are_plain_text_without_unfilled_placeholders():
    wxs = (ROOT / "packaging" / "ki-supply.wxs").read_text(encoding="utf-8")
    texts = dict(re.findall(r'<ProgressText Action="(\w+)" Message="([^"]*)"', wxs))
    assert texts["InstallFiles"] == "Copying new files..."
    for action in ("RemoveFiles", "WriteRegistryValues", "RemoveRegistryValues", "CreateShortcuts", "RemoveShortcuts",
                   "WriteEnvironmentStrings", "RemoveEnvironmentStrings",
                   "CostInitialize", "FileCost", "CostFinalize", "FindRelatedProducts", "InstallValidate", "ProcessComponents",
                   "RegisterProduct", "PublishFeatures", "RemoveExistingProducts", "Rollback"):
        assert texts[action].endswith("..."), action
    assert not any("[" in text for text in texts.values()) and "Template=" not in wxs
