from __future__ import annotations

import json

import pytest

from docstate.check import check_project
from docstate.cli import main
from docstate.config import load_config
from docstate.errors import DocstateError
from docstate.render import render_project


def test_clean_after_render(copy_fixture):
    root = copy_fixture("basic")
    config = load_config(root / "docstate.toml")
    render_project(config)
    result = check_project(config)
    assert result.findings == []
    assert result.files == 3
    assert result.blocks == 1
    assert result.coverage == {"blocks": 1}


def test_drift_and_strict_exit(copy_fixture, capsys):
    root = copy_fixture("basic")
    config = load_config(root / "docstate.toml")
    render_project(config)
    status = root / "docs" / "status.md"
    status.write_text(
        status.read_text(encoding="utf-8").replace("真实 run：28", "真实 run：27"),
        encoding="utf-8",
    )
    findings = check_project(config).findings
    assert len(findings) == 1
    assert findings[0].kind == "drift"
    assert findings[0].line == 4
    assert "27" in findings[0].actual
    assert "28" in findings[0].expected

    assert main(["check", "--config", str(root / "docstate.toml")]) == 0
    assert main(["check", "--config", str(root / "docstate.toml"), "--strict"]) == 1
    out = capsys.readouterr().out
    assert "drift[status-summary]" in out


def test_broken_relative_link(copy_fixture):
    root = copy_fixture("basic")
    config = load_config(root / "docstate.toml")
    render_project(config)
    (root / "docs" / "guide.md").write_text(
        "# Guide\n\n[missing](missing.md)\n", encoding="utf-8"
    )
    findings = check_project(config).findings
    assert [finding.kind for finding in findings] == ["link"]
    assert findings[0].target == "missing.md"


def test_check_json_output(copy_fixture, capsys):
    root = copy_fixture("basic")
    config = load_config(root / "docstate.toml")
    render_project(config)
    status = root / "docs" / "status.md"
    status.write_text(
        status.read_text(encoding="utf-8").replace("真实 run：28", "真实 run：27"),
        encoding="utf-8",
    )

    assert main(["check", "--config", str(root / "docstate.toml"), "--json"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["counts"] == {"error": 1, "warning": 0}
    assert payload["findings"][0]["kind"] == "drift"
    assert payload["findings"][0]["severity"] == "error"
    assert payload["files"] == 3
    assert payload["blocks"] == 1
    assert payload["coverage"] == {"blocks": 1}

    assert main(["check", "--config", str(root / "docstate.toml"), "--strict", "--json"]) == 1


def test_markers_in_fences_do_not_create_drift(copy_fixture):
    root = copy_fixture("basic")
    config = load_config(root / "docstate.toml")
    render_project(config)
    status = root / "docs" / "status.md"
    status.write_text(
        status.read_text(encoding="utf-8")
        + "\n```markdown\n<!-- BEGIN GENERATED: status-summary -->\nSHOULD_NOT_RUN\n<!-- END GENERATED: status-summary -->\n```\n",
        encoding="utf-8",
    )
    findings = check_project(config).findings
    assert findings == []


def test_bad_json_is_structural_error(copy_fixture):
    root = copy_fixture("bad-json")
    config = load_config(root / "docstate.toml")
    with pytest.raises(DocstateError) as error:
        check_project(config)
    assert error.value.code == "VALUE_MISSING"

