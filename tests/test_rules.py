from __future__ import annotations

import json

from docstate.check import check_project
from docstate.cli import main
from docstate.config import load_config


def _result(copy_fixture):
    root = copy_fixture("rules")
    config = load_config(root / "docstate.toml")
    return root, check_project(config)


def test_required_reports_missing_text(copy_fixture):
    _, result = _result(copy_fixture)
    missing = {
        finding.field
        for finding in result.findings
        if finding.kind == "required" and finding.path == "docs/README.md"
    }
    assert missing == {"未决事项"}
    assert all(
        finding.severity == "warning" for finding in result.findings if finding.kind == "required"
    )


def test_key_scope_flags_key_outside_allow_list(copy_fixture):
    _, result = _result(copy_fixture)
    hits = [finding for finding in result.findings if finding.kind == "key-scope"]
    assert [(finding.path, finding.field, finding.line) for finding in hits] == [
        ("docs/other.md", "project_stage", 2)
    ]


def test_references_report_dangling_pointers(copy_fixture):
    _, result = _result(copy_fixture)
    hits = [finding for finding in result.findings if finding.kind == "reference"]
    assert len(hits) == 1
    assert hits[0].field == "f1"
    assert "missing.md" in hits[0].message
    assert result.coverage["references"] == 2


def test_frontmatter_types_validate_each_document_type(copy_fixture):
    _, result = _result(copy_fixture)
    codes = {
        finding.message.split(" ", 1)[0]
        for finding in result.findings
        if finding.kind == "frontmatter-type"
    }
    assert codes == {"MISSING_KEY", "ALIAS_VALUE", "UNKNOWN_KEY", "BAD_DATE"}
    assert result.coverage["frontmatter_types"] == 3


def test_catalog_compares_rows_todo_and_titles(copy_fixture):
    _, result = _result(copy_fixture)
    codes = {finding.field for finding in result.findings if finding.kind == "catalog"}
    assert codes == {"TITLE_DRIFT", "STALE_ROW"}
    assert result.coverage["catalog_rows"] == 3


def test_doctor_reports_zero_coverage(copy_fixture, capsys):
    root = copy_fixture("rules")
    assert main(["doctor", "--config", str(root / "docstate.toml")]) == 0
    output = capsys.readouterr().out
    assert "matched 0 files" in output
    assert "required" in output

    assert main(["doctor", "--config", str(root / "docstate.toml"), "--json"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["coverage"]["references"] == 2
    assert payload["coverage"]["catalog_rows"] == 3
    assert any(entry["rule"] == "required" and entry.get("files") == 0 for entry in payload["zero_coverage"])
    assert payload["counts"]["error"] == 0
    assert payload["counts"]["warning"] > 0
