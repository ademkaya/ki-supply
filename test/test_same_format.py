"""GUI, terminal ve MCP aynı kütüphane biçimini yazar: dosya listesi ve içerik karşılaştırılır."""
import asyncio
import os

import pytest
from conftest import fake_lcsc_result

from ki_supply import core, ops, server, service, state


def _files(root):
    out = {}
    for p in sorted(root.rglob("*")):
        if p.is_file() and p.suffix != ".bak" and ".bak" not in p.name:
            text = p.read_bytes()
            if p.suffix == ".txt":
                text = text.split(b"\n", 1)[1]                  # ilk satır tarih damgası
            out[p.relative_to(root).as_posix()] = text
    return out


def test_gui_terminal_and_mcp_write_the_same_library(env, tmp_path, monkeypatch):
    tk = pytest.importorskip("tkinter")
    from PIL import Image

    from ki_supply import gui
    try:
        root = tk.Tk()
    except tk.TclError:
        pytest.skip("ekran yok")
    root.withdraw()
    monkeypatch.setattr(service, "_part_image", lambda res, order: Image.new("RGB", (4, 4), "red"))
    for name in ("showinfo", "showwarning", "showerror"):
        monkeypatch.setattr(gui.messagebox, name, lambda *a, **k: None)
    for name in ("askyesno", "askyesnocancel"):
        monkeypatch.setattr(gui.messagebox, name, lambda *a, **k: True)
    made = {}
    for way in ("gui", "cli", "mcp"):
        folder = tmp_path / way / "P"
        ops.set_local_library_path(None, str(folder), "P", trusted=True)
        cfg = ops.effective_cfg(True)
        res = fake_lcsc_result()
        if way == "gui":
            app = gui.App(root)
            app._show_result(res)
            app._img_urls = ("", "x", "LCSC")
            monkeypatch.setattr(app, "_read_image", lambda url: Image.new("RGB", (4, 4), "red"))
            app.save()
        elif way == "cli":
            service.add_part(cfg, res["mpn"], confirm=True, res=res)
        else:
            state.save_part(res["mpn"], res)
            st = state.load()
            st["last_part"] = {"mpn": res["mpn"], "distributor": ""}
            state.save(st)
            asyncio.run(server.build_server().call_tool("add_parts", {}))
        made[way] = _files(folder)
    root.destroy()
    assert {".kicad_sym", ".txt", ".jpg"} <= {os.path.splitext(r)[1] for r in made["gui"]}, sorted(made["gui"])
    for way in ("gui", "cli", "mcp"):                          # hangi yolla oluşturulduysa oluşturulsun, diğerleri açar ve okur
        ops.set_local_library_path(None, str(tmp_path / way / "P"), "P", trusted=True)
        cfg = ops.effective_cfg(True)
        parts = ops.list_parts(cfg)
        assert "0603WAF1002T5E" in str(parts) and "image_file" in ops.get_field(cfg, "0603WAF1002T5E", info=True), way
    assert sorted(made["gui"]) == sorted(made["cli"]) == sorted(made["mcp"])
    for rel in made["gui"]:
        assert made["gui"][rel] == made["cli"][rel] == made["mcp"][rel], rel
    assert core
