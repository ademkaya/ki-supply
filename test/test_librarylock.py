"""Kütüphane dosyasına birden çok program (ya da kişi) aynı anda yazmasın: programlar arası dosya kilidi."""
import os
import subprocess
import sys
import textwrap
import threading
import time

import pytest

from ki_supply import core, service


def test_lock_file_sits_next_to_the_library_and_is_reentrant(tmp_path):
    lib = tmp_path / "k.kicad_sym"
    with core.library_lock(lib):
        with core.library_lock(lib):                      # aynı iş parçacığı içinde tekrar alınabilir
            assert (tmp_path / "k.kicad_sym.lock").exists()


def test_a_second_process_waits_until_the_first_one_is_done(tmp_path):
    lib = tmp_path / "k.kicad_sym"
    ready, out = tmp_path / "ready", tmp_path / "out.txt"
    code = textwrap.dedent(f"""
        import sys, time
        sys.path.insert(0, {os.path.dirname(os.path.dirname(core.__file__))!r})
        from ki_supply import core
        with core.library_lock({str(lib)!r}):
            open({str(ready)!r}, "w").close()
            time.sleep(1.5)
            open({str(out)!r}, "a").write("birinci ")
    """)
    p = subprocess.Popen([sys.executable, "-I", "-c", code])
    deadline = time.time() + 20
    while not ready.exists() and time.time() < deadline:
        time.sleep(0.05)
    started = time.time()
    with core.library_lock(lib):                          # birinci program bırakana kadar bekler
        open(out, "a").write("ikinci")
    assert time.time() - started >= 1.0
    p.wait(timeout=20)
    assert out.read_text() == "birinci ikinci"


def test_waiting_too_long_gives_a_clear_error(tmp_path):
    lib = tmp_path / "k.kicad_sym"
    holder_ready, release = threading.Event(), threading.Event()

    def hold():                                            # başka bir "program": ayrı iş parçacığında, aynı dosya kilidi
        with core.library_lock(lib):
            holder_ready.set()
            release.wait(10)
    t = threading.Thread(target=hold)
    t.start()
    holder_ready.wait(5)
    try:
        with pytest.raises(core.LibraryBusy) as e:
            with core.library_lock(lib, timeout=0.3):
                pass
        assert "başka" in str(e.value)
    finally:
        release.set()
        t.join()


def spy_on_lock(monkeypatch):
    seen = []
    real = core.library_lock

    def spy(path, timeout=None):
        seen.append(str(path))
        return real(path) if timeout is None else real(path, timeout)
    monkeypatch.setattr(core, "library_lock", spy)
    return seen


def one_part():
    from conftest import fake_lcsc_result
    name, values, tkey = core.build_values(fake_lcsc_result(), core.DIST_NAMES)
    return name, values, core.load_template_gfx(tkey)


def test_saving_a_part_takes_the_library_lock(env, monkeypatch):
    seen = spy_on_lock(monkeypatch)
    lib = core.load_config()["library"]
    name, values, gfx = one_part()
    core.save_to_library(lib, name, values, gfx, lambda: True)
    assert seen and seen[0] == lib


def test_service_edits_take_the_library_lock(env, monkeypatch):
    lib = core.load_config()["library"]
    name, values, gfx = one_part()
    core.save_to_library(lib, name, values, gfx, lambda: True)
    seen = spy_on_lock(monkeypatch)
    cfg = core.load_config()
    assert service.remove_symbol(cfg, name, confirm=True)["removed"] is True
    assert lib in seen


def test_complete_library_and_restore_take_the_library_lock(env, monkeypatch):
    from ki_supply import ops
    lib = core.load_config()["library"]
    name, values, gfx = one_part()
    core.save_to_library(lib, name, values, gfx, lambda: True)
    core.save_to_library(lib, name, values, gfx, lambda: True)       # ikinci kayıt .bak yedeği üretir
    seen = spy_on_lock(monkeypatch)
    core.complete_library(lib)
    ops.restore_library(core.load_config(), None, None, False, False)
    assert seen.count(lib) >= 1 and any(x == lib for x in seen)


def test_two_programs_adding_parts_at_the_same_time_lose_nothing(env, tmp_path):
    lib = str(tmp_path / "ortak.kicad_sym")
    root = os.path.dirname(os.path.dirname(core.__file__))
    tests_dir = os.path.dirname(__file__)
    cfg_prefix = str(tmp_path / "cfg_")
    code = textwrap.dedent(f"""
        import os, sys
        sys.path.insert(0, {root!r}); sys.path.insert(0, {tests_dir!r})
        os.environ["KI_SUPPLY_CONFIG_DIR"] = {cfg_prefix!r} + sys.argv[1]
        os.makedirs(os.environ["KI_SUPPLY_CONFIG_DIR"], exist_ok=True)
        from ki_supply import core
        from conftest import fake_lcsc_result
        core.ensure_templates()
        name, values, tkey = core.build_values(fake_lcsc_result(), core.DIST_NAMES)
        gfx = core.load_template_gfx(tkey)
        for i in range(15):
            core.save_to_library({lib!r}, f"{{sys.argv[1]}}_{{i}}", values, gfx, lambda: True)
    """)
    procs = [subprocess.Popen([sys.executable, "-I", "-c", code, tag]) for tag in ("A", "B")]
    for p in procs:
        assert p.wait(timeout=120) == 0
    names = set(core.library_symbol_names(lib))
    assert {f"{tag}_{i}" for tag in ("A", "B") for i in range(15)} <= names
