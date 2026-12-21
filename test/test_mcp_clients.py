"""ki-supply-mcp --install <istemci>. Geçici klasörler; gerçek istemci ayarlarına dokunulmaz."""
import json

import pytest

from ki_supply import server


def test_claude_desktop_entry_is_added_next_to_the_others(tmp_path):
    p = tmp_path / "Claude" / "claude_desktop_config.json"
    p.parent.mkdir()
    p.write_text(json.dumps({"mcpServers": {"other": {"command": "x"}}, "theme": 1}), encoding="utf-8")
    code, msg = server.install_client("claude-desktop", path=p)
    data = json.loads(p.read_text(encoding="utf-8"))
    assert code == 0 and set(data["mcpServers"]) == {"other", "ki-supply"} and data["theme"] == 1 and "Claude Desktop" in msg


def test_claude_desktop_without_a_config_file_yet_gets_one(tmp_path):
    p = tmp_path / "claude_desktop_config.json"
    assert server.install_client("claude-desktop", path=p)[0] == 0
    assert "ki-supply" in json.loads(p.read_text(encoding="utf-8"))["mcpServers"]


def test_claude_desktop_that_is_not_installed_changes_nothing(tmp_path):
    p = tmp_path / "no-such-folder" / "claude_desktop_config.json"
    code, msg = server.install_client("claude-desktop", path=p)
    assert code == 1 and "mcpServers" in msg and not p.parent.exists()


@pytest.mark.parametrize("client, exe, middle", [("claude-code", "claude", ["mcp", "add", "--scope", "user", "ki-supply", "--"]),
                                                 ("codex", "codex", ["mcp", "add", "ki-supply", "--"])])
def test_command_line_clients_are_registered_with_their_own_command(monkeypatch, client, exe, middle):
    ran = []
    monkeypatch.setattr(server.shutil, "which", lambda name: f"/bin/{name}")
    monkeypatch.setattr(server.subprocess, "run", lambda cmd, **k: ran.append(cmd) or type("R", (), {"returncode": 0, "stdout": "", "stderr": ""})())
    assert server.install_client(client, extra_args=["--read-only"])[0] == 0
    entry = server.server_entry(["--read-only"])
    assert ran == [[f"/bin/{exe}", *middle, entry["command"], *entry["args"]]]


def test_a_missing_command_line_client_prints_the_command_to_run(monkeypatch):
    monkeypatch.setattr(server.shutil, "which", lambda name: None)
    code, msg = server.install_client("codex")
    assert code == 1 and "codex mcp add ki-supply -- " in msg


def test_install_accepts_the_client_name_and_defaults_to_lm_studio():
    assert server.build_parser().parse_args(["--install"]).install == "lmstudio"
    assert server.build_parser().parse_args(["--install", "codex"]).install == "codex"
    assert server.build_parser().parse_args([]).install is None


@pytest.mark.parametrize("client", ["codex", "claude-desktop", "lmstudio"])
def test_the_install_messages_follow_the_language(tmp_path, monkeypatch, capsys, client):
    monkeypatch.setattr(server.shutil, "which", lambda name: None)
    monkeypatch.setattr(server, "claude_desktop_path", lambda: tmp_path / "none" / "c.json")
    monkeypatch.setattr(server, "lmstudio_path", lambda: tmp_path / "mcp.json")
    server.main(["--install", client, "--lang", "en"])
    out = capsys.readouterr().out
    assert not any(c in out.replace(str(tmp_path), "") for c in "çğışÇĞİŞ"), out
