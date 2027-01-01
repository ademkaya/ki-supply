"""Terminal ve MCP aynı kütüphane biçimini yazar: dosya listesi ve içerik karşılaştırılır."""
import asyncio
import os

from conftest import fake_lcsc_result
from PIL import Image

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


def test_terminal_and_mcp_write_the_same_library(env, tmp_path, monkeypatch):
    monkeypatch.setattr(service, "_part_image", lambda res, order: Image.new("RGB", (4, 4), "red"))
    made = {}
    for way in ("cli", "mcp"):
        folder = tmp_path / way / "P"
        ops.set_local_library_path(None, str(folder), "P", trusted=True)
        cfg = ops.effective_cfg(True)
        res = fake_lcsc_result()
        if way == "cli":
            service.add_part(cfg, res["mpn"], confirm=True, res=res)
        else:
            state.save_part(res["mpn"], res)
            st = state.load()
            st["last_part"] = {"mpn": res["mpn"], "distributor": ""}
            state.save(st)
            asyncio.run(server.build_server().call_tool("add_parts", {}))
        made[way] = _files(folder)
    assert {".kicad_sym", ".txt", ".jpg"} <= {os.path.splitext(r)[1] for r in made["cli"]}, sorted(made["cli"])
    for way in ("cli", "mcp"):                          # hangi yolla oluşturulduysa oluşturulsun, diğerleri açar ve okur
        ops.set_local_library_path(None, str(tmp_path / way / "P"), "P", trusted=True)
        cfg = ops.effective_cfg(True)
        parts = ops.list_parts(cfg)
        assert "0603WAF1002T5E" in str(parts) and "image_file" in ops.get_field(cfg, "0603WAF1002T5E", info=True), way
    assert sorted(made["cli"]) == sorted(made["mcp"])
    for rel in made["cli"]:
        assert made["cli"][rel] == made["mcp"][rel], rel
    assert core
