from __future__ import annotations

from docstate.cli import main


def test_version(capsys):
    assert main(["--version"]) == 0
    assert capsys.readouterr().out.strip()


def test_render_command(copy_fixture):
    root = copy_fixture("basic")
    assert main(["render", "--config", str(root / "docstate.toml")]) == 0
    assert "- 真实 run：28" in (root / "docs" / "status.md").read_text(encoding="utf-8")

