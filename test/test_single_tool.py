import asyncio

import pytest

from ki_supply import server
from ki_supply.service import ServiceError


def test_only_one_tool_is_offered():
    tools = asyncio.run(server.build_single_server().list_tools())
    assert [t.name for t in tools] == ["ki-supply-mcp"] and len(tools[0].description) < 420


def test_command_text_keeps_windows_paths_and_quotes():
    assert server.split_command('ki-supply-cli scan-bom "D:\\My Drive\\b.xlsx"') == ["scan-bom", "D:\\My Drive\\b.xlsx"]
    assert server.split_command("") == ["help"]


@pytest.mark.parametrize("command,read_only", [("configure", False), ("config set a b", False), ("status --config-dir x", False),
                                               ("remove 1 --yes", True)])
def test_refused_commands(command, read_only):
    with pytest.raises(ServiceError):
        server.run_cli(command, read_only=read_only)


def test_help_runs_through_the_terminal_program(env):
    assert "search" in server.run_cli("help")


def test_stale_selection_from_another_library_is_not_used(env, monkeypatch):
    from ki_supply import ops
    monkeypatch.setattr(ops, "_memory_part", lambda part: "X1")
    monkeypatch.setattr(ops, "_selected", lambda st=None: {"symbol": "old", "library": "Z:/yok/b.kicad_sym"})
    monkeypatch.setattr(ops, "add_parts", lambda *a, **k: {"notes": []})
    o = ops.add_from_memory(env, dry_run=True)
    assert o["mode"] == "yeni bileşen" and "old" in o["notes"][0]


def test_hints_name_terminal_commands_not_mcp_tools():
    text = "İndirmek için: add_model ID (MCP: fetch_files). list_libraries ile bak; birini lcsc=KOD ile belirt"
    assert server.for_single_tool(text) == "İndirmek için: add_model ID. lib-names ile bak; birini --lcsc KOD ile belirt"
    assert "--yes" in server.for_single_tool("-> Yazmak için aynı komutu dry-run olmadan tekrarla.", "add-from-memory")


def test_shortcut_is_not_available_through_the_single_tool():
    with pytest.raises(ServiceError):
        server.run_cli("shortcut --cli --shortcut-args \"& calc\"")


def test_core_instructions_exist_in_english():
    mcp = server.build_server(core_only=True, lang="en")
    assert "search_part" in mcp.instructions and "target" in mcp.instructions
