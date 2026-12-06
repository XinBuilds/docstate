from __future__ import annotations

import json

from docstate.cli import main


def _write_runs(root, runs: int) -> None:
    path = root / "facts" / "status.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    data["status"]["runs"] = runs
    path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")


def test_basic_example_is_in_sync(copy_example, capsys):
    root = copy_example("basic")
    assert main(["check", "--config", str(root / "docstate.toml"), "--strict"]) == 0
    out = capsys.readouterr().out
    assert "0 findings" in out


def test_table_example_is_in_sync(copy_example, capsys):
    root = copy_example("table")
    assert main(["check", "--config", str(root / "docstate.toml"), "--strict"]) == 0
    assert "0 findings" in capsys.readouterr().out


def test_basic_example_detects_and_fixes_drift(copy_example, capsys):
    root = copy_example("basic")
    _write_runs(root, 31)

    assert main(["check", "--config", str(root / "docstate.toml"), "--strict"]) == 1
    drift = capsys.readouterr().out
    assert "drift[status-summary]" in drift
    assert "expected='- Runs: 31'" in drift

    assert main(["render", "--config", str(root / "docstate.toml")]) == 0
    assert main(["check", "--config", str(root / "docstate.toml"), "--strict"]) == 0

    assert main(["render", "--config", str(root / "docstate.toml")]) == 0
    assert "0 files changed" in capsys.readouterr().out
