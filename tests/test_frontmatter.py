from __future__ import annotations

import subprocess
from pathlib import Path

from docstate.check import _freshness_findings, _frontmatter_findings, _status_findings, check_project
from docstate.cli import main
from docstate.config import load_config
from docstate.config import FreshnessRule, FrontmatterRule, OwnerRule
from docstate.frontmatter import parse_frontmatter


def write(path: Path, text: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def rule(files: list[Path], **overrides) -> FrontmatterRule:
    values = {
        "files": files,
        "status_field": "status",
        "status_values": ["draft", "review", "decided"],
        "require": ["status"],
        "bom": "ignore",
        "status_review": "off",
        "updated_field": "updated",
        "owners": [],
    }
    values.update(overrides)
    return FrontmatterRule(**values)


def git(repo: Path, *args: str) -> None:
    subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True)


def init_repo(repo: Path) -> None:
    git(repo, "init", "-q")
    git(repo, "config", "user.email", "test@example.com")
    git(repo, "config", "user.name", "test")


def commit(repo: Path, message: str = "change") -> None:
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", message)


def test_parse_frontmatter_bom_quotes_and_body():
    frontmatter = parse_frontmatter('\ufeff---\nstatus: "draft"\nupdated: 2026-12-06\n---\n\nbody\n')
    assert frontmatter.bom is True
    assert frontmatter.has_frontmatter is True
    assert frontmatter.value("status") == "draft"
    assert frontmatter.line("status") == 2
    assert frontmatter.body.strip() == "body"


def test_parse_without_closing_marker_is_not_frontmatter():
    frontmatter = parse_frontmatter("---\nstatus: draft\nbody\n")
    assert frontmatter.has_frontmatter is False


def test_frontmatter_reports_missing_invalid_and_owner_mismatch(tmp_path):
    owner = write(tmp_path / "README.md", "---\nproject_stage: build\n---\n# owner\n")
    invalid = write(tmp_path / "design.md", "---\nstatus: shipped\nproject_stage: idea\n---\n# design\n")
    missing = write(tmp_path / "notes.md", "# no frontmatter\n")
    owners = [OwnerRule(owner=owner, owner_rel="README.md", field="project_stage", applies_to=[invalid])]

    findings = _frontmatter_findings(rule([invalid, missing], owners=owners), tmp_path)
    fields = {(finding.path, finding.field) for finding in findings}

    assert ("design.md", "status") in fields
    assert ("design.md", "project_stage") in fields
    assert ("notes.md", "frontmatter") in fields
    assert any("invalid value 'shipped'" in finding.message for finding in findings)
    assert any("does not match owner" in finding.message for finding in findings)


def test_status_review_flags_committed_body_change_without_status(tmp_path):
    init_repo(tmp_path)
    doc = write(tmp_path / "doc.md", "---\nstatus: draft\nupdated: 2026-12-01\n---\n\none\n")
    commit(tmp_path, "initial")
    write(doc, "---\nstatus: draft\nupdated: 2026-12-01\n---\n\ntwo\n")
    commit(tmp_path, "body only")

    findings = _status_findings(rule([doc], status_review="warn"), tmp_path)
    assert len(findings) == 1
    assert findings[0].severity == "warning"
    assert "last commit" in findings[0].message


def test_status_review_accepts_status_and_updated_change(tmp_path):
    init_repo(tmp_path)
    doc = write(tmp_path / "doc.md", "---\nstatus: draft\nupdated: 2026-12-01\n---\n\none\n")
    commit(tmp_path, "initial")
    write(doc, "---\nstatus: review\nupdated: 2026-12-02\n---\n\ntwo\n")
    commit(tmp_path, "reviewed")

    assert _status_findings(rule([doc], status_review="warn"), tmp_path) == []


def test_status_review_flags_uncommitted_body_change(tmp_path):
    init_repo(tmp_path)
    doc = write(tmp_path / "doc.md", "---\nstatus: draft\nupdated: 2026-12-01\n---\n\none\n")
    commit(tmp_path, "initial")
    write(doc, "---\nstatus: draft\nupdated: 2026-12-01\n---\n\ntwo\n")

    findings = _status_findings(rule([doc], status_review="warn"), tmp_path)
    assert len(findings) == 1
    assert "working tree" in findings[0].message


def test_status_change_without_updated_is_error(tmp_path):
    init_repo(tmp_path)
    doc = write(tmp_path / "doc.md", "---\nstatus: draft\nupdated: 2026-12-01\n---\n\none\n")
    commit(tmp_path, "initial")
    write(doc, "---\nstatus: review\nupdated: 2026-12-01\n---\n\none\n")

    findings = _status_findings(rule([doc], status_review="warn"), tmp_path)
    assert len(findings) == 1
    assert findings[0].severity == "error"
    assert "updated" in findings[0].message


def test_freshness_stale_and_current(tmp_path):
    doc = write(tmp_path / "README.md", "---\nlast_reviewed: 2026-11-01\n---\n# doc\n")
    changelog = write(tmp_path / "CHANGELOG.md", "# Log\n\n## 2026-12-06 shipped\n\n## 2026-11-01 started\n")
    stale = FreshnessRule(doc=doc, doc_rel="README.md", field="last_reviewed", changelog=changelog, changelog_rel="CHANGELOG.md")
    findings = _freshness_findings(stale, tmp_path)
    assert len(findings) == 1
    assert "older than changelog 2026-12-06" in findings[0].message

    write(doc, "---\nlast_reviewed: 2026-12-06\n---\n# doc\n")
    assert _freshness_findings(stale, tmp_path) == []


def test_freshness_missing_and_invalid(tmp_path):
    changelog = write(tmp_path / "CHANGELOG.md", "## 2026-12-06 shipped\n")
    doc = write(tmp_path / "README.md", "# no frontmatter\n")
    missing = FreshnessRule(doc=doc, doc_rel="README.md", field="last_reviewed", changelog=changelog, changelog_rel="CHANGELOG.md")
    assert "missing field" in _freshness_findings(missing, tmp_path)[0].message

    write(doc, "---\nlast_reviewed: yesterday\n---\n# doc\n")
    invalid = _freshness_findings(missing, tmp_path)[0]
    assert "YYYY-MM-DD" in invalid.message


def test_freshness_globs_use_sibling_changelog(tmp_path):
    write(tmp_path / "a" / "README.md", "---\nlast_reviewed: 2026-11-01\n---\n")
    write(tmp_path / "a" / "development" / "CHANGELOG.md", "## 2026-12-06 shipped\n")
    write(tmp_path / "b" / "README.md", "---\nlast_reviewed: 2026-12-06\n---\n")
    write(tmp_path / "b" / "development" / "CHANGELOG.md", "## 2026-12-01 shipped\n")
    write(tmp_path / "c" / "README.md", "---\nlast_reviewed: 2026-12-06\n---\n")
    config_path = write(
        tmp_path / "docstate.toml",
        'version = 1\ndialect = "scalar-v1"\n\n[[check.freshness]]\n'
        'docs = ["*/README.md"]\nfield = "last_reviewed"\nchangelog = "development/CHANGELOG.md"\n',
    )
    config = load_config(config_path)
    findings = _freshness_findings(config.freshness[0], tmp_path)
    assert {(finding.path, finding.message.split(":")[0]) for finding in findings} == {
        ("a/README.md", "2026-11-01 is older than changelog 2026-12-06"),
        ("c/README.md", "changelog not found"),
    }


def test_freshness_missing_changelog_severity(tmp_path):
    doc = write(tmp_path / "README.md", "---\nlast_reviewed: 2026-12-06\n---\n")
    missing = tmp_path / "CHANGELOG.md"
    base = {"doc": doc, "doc_rel": "README.md", "field": "last_reviewed", "changelog": missing, "changelog_rel": "CHANGELOG.md"}
    warn = _freshness_findings(FreshnessRule(**base), tmp_path)
    assert [finding.severity for finding in warn] == ["warning"]
    error = _freshness_findings(FreshnessRule(**base, missing_changelog="error"), tmp_path)
    assert [finding.severity for finding in error] == ["error"]
    ignore = _freshness_findings(FreshnessRule(**base, missing_changelog="ignore"), tmp_path)
    assert ignore == []


def test_config_runs_frontmatter_and_freshness(copy_fixture):
    root = copy_fixture("frontmatter")
    config = load_config(root / "docstate.toml")
    assert config.frontmatter is not None
    assert len(config.freshness) == 1

    result = check_project(config)
    findings = result.findings
    assert result.files == 3
    assert result.blocks == 0
    assert result.coverage == {"frontmatter": 3, "freshness": 1}
    fields = {(finding.path, finding.field) for finding in findings}
    assert ("docs/bad.md", "status") in fields
    assert ("docs/bad.md", "project_stage") in fields
    assert ("docs/README.md", "last_reviewed") in fields
    assert all(finding.severity == "error" for finding in findings)


def test_strict_fails_on_error_but_not_warning(tmp_path, capsys):
    init_repo(tmp_path)
    write(
        tmp_path / "docstate.toml",
        'version = 1\ndialect = "scalar-v1"\n\n[[facts]]\nid = "status"\npath = "facts/status.json"\n\n'
        '[[blocks]]\nid = "summary"\nfile = "doc.md"\nfacts = "status"\ntemplate = "template.md"\n\n'
        '[check]\nfiles = []\n[check.frontmatter]\nfiles = ["doc.md"]\nrequire = ["status"]\n'
        'status_values = ["draft", "review"]\nstatus_review = "warn"\n',
    )
    write(tmp_path / "facts" / "status.json", '{"ok": true}\n')
    write(tmp_path / "template.md", "ok\n")
    doc = write(
        tmp_path / "doc.md",
        "---\nstatus: draft\nupdated: 2026-12-01\n---\n\n<!-- BEGIN GENERATED: summary -->\nok\n<!-- END GENERATED: summary -->\n\none\n",
    )
    commit(tmp_path, "initial")
    write(doc, "---\nstatus: draft\nupdated: 2026-12-01\n---\n\n<!-- BEGIN GENERATED: summary -->\nok\n<!-- END GENERATED: summary -->\n\ntwo\n")

    assert main(["check", "--config", str(tmp_path / "docstate.toml"), "--strict"]) == 0
    assert "warning[status:status]" in capsys.readouterr().out

    write(doc, "---\nstatus: review\nupdated: 2026-12-01\n---\n\n<!-- BEGIN GENERATED: summary -->\nok\n<!-- END GENERATED: summary -->\n\ntwo\n")
    assert main(["check", "--config", str(tmp_path / "docstate.toml"), "--strict"]) == 1
    assert "error[status:updated]" in capsys.readouterr().out


def test_excluded_file_produces_no_findings(tmp_path):
    (tmp_path / "docs").mkdir()
    write(tmp_path / "docs" / "keep.md", "---\nstatus: draft\n---\n# keep\n")
    write(tmp_path / "docs" / "skip.md", "# no frontmatter\n")
    config_path = tmp_path / "docstate.toml"
    config_path.write_text(
        'version = 1\ndialect = "scalar-v1"\n\n[check.frontmatter]\n'
        'files = ["docs/**/*.md"]\nexclude = ["docs/skip.md"]\nrequire = ["status"]\n'
        'status_values = ["draft", "review"]\n',
        encoding="utf-8",
    )
    config = load_config(config_path)
    assert _frontmatter_findings(config.frontmatter, tmp_path) == []
