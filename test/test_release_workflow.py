"""Yayın akışı GitHub'ın artifact depolama kotasına bağlı olmasın: dosyalar doğrudan Release'e yüklenir."""
import re
from pathlib import Path

WORKFLOW = (Path(__file__).resolve().parent.parent / ".github" / "workflows" / "release.yml").read_text(encoding="utf-8")


def test_workflow_does_not_use_artifact_storage():
    assert "upload-artifact" not in WORKFLOW and "download-artifact" not in WORKFLOW


def test_files_go_straight_to_the_release_and_only_for_tags():
    steps = [b for b in re.split(r"\n      - ", WORKFLOW) if "gh release upload" in b]
    assert len(steps) == 2 and all("--clobber" in b for b in steps)                 # Linux dosyaları ve MSI
    assert all("if: startsWith(github.ref, 'refs/tags/v')" in b for b in steps)     # elle çalıştırmada Release'e dokunulmaz


def test_release_is_created_as_a_draft_first_and_published_only_after_every_file_is_in():
    assert "gh release create" in WORKFLOW and "--draft" in WORKFLOW
    publish = WORKFLOW[WORKFLOW.index("  publish:"):]
    assert "needs: [binaries, msi]" in publish and "--draft=false" in publish


def test_pypi_still_waits_for_the_binaries_and_the_msi():
    pypi = WORKFLOW[WORKFLOW.index("  pypi:"):WORKFLOW.index("  binaries:")]
    assert "needs: [test, binaries, msi]" in pypi
