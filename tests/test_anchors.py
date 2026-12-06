from __future__ import annotations

import re
import subprocess
from pathlib import Path

from docstate.check import _anchor_findings, _forbidden_findings
from docstate.config import AnchorRule, ForbiddenRule, load_config

PATTERN = re.compile(r"external HEAD[＝=]\s*`?([0-9a-f]{7,40})`?")


def write(path: Path, text: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def git(repo: Path, *args: str) -> str:
    result = subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True, text=True)
    return result.stdout.strip()


def init_repo(repo: Path) -> None:
    repo.mkdir(parents=True, exist_ok=True)
    git(repo, "init", "-q")
    git(repo, "config", "user.email", "test@example.com")
    git(repo, "config", "user.name", "test")


def commit(repo: Path, message: str) -> str:
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", message)
    return git(repo, "rev-parse", "HEAD")


def anchor_rule(files, repo, require=True) -> AnchorRule:
    return AnchorRule(
        files=files,
        repo=repo,
        repo_rel="ext",
        paths=[],
        pattern=PATTERN,
        require=require,
        severity="error",
    )


def test_anchor_matches_and_reports_behind(tmp_path):
    ext = tmp_path / "ext"
    init_repo(ext)
    write(ext / "f.txt", "one\n")
    first = commit(ext, "one")
    doc = write(tmp_path / "doc.md", f"external HEAD={first[:7]}\n")
    rule = anchor_rule([doc], ext)
    assert _anchor_findings(rule, tmp_path) == []

    write(ext / "f.txt", "two\n")
    commit(ext, "two")
    findings = _anchor_findings(rule, tmp_path)
    assert len(findings) == 1
    assert findings[0].kind == "anchor"
    assert "behind 1" in findings[0].message

    second = git(ext, "rev-parse", "HEAD")
    write(doc, f"external HEAD={second[:7]}\n")
    assert _anchor_findings(rule, tmp_path) == []


def test_anchor_missing_is_reported_only_when_required(tmp_path):
    ext = tmp_path / "ext"
    init_repo(ext)
    write(ext / "f.txt", "one\n")
    commit(ext, "one")
    doc = write(tmp_path / "doc.md", "no anchor here\n")
    assert len(_anchor_findings(anchor_rule([doc], ext), tmp_path)) == 1
    assert _anchor_findings(anchor_rule([doc], ext, require=False), tmp_path) == []


def test_forbidden_phrases_skip_allow_list(tmp_path):
    allowed = write(tmp_path / "current-focus.md", "下一步＝继续\n")
    other = write(tmp_path / "doc.md", "普通行\n当前状态：进行中\n")
    patterns = [re.compile("下一步[＝:：]"), re.compile("当前状态[＝:：]")]
    rule = ForbiddenRule(
        files=[allowed, other],
        patterns=patterns,
        allow=[allowed],
        allow_rel=["current-focus.md"],
        severity="error",
    )
    findings = _forbidden_findings(rule, tmp_path)
    assert len(findings) == 1
    assert findings[0].path == "doc.md"
    assert findings[0].line == 2


def test_config_parses_anchor_and_forbidden(tmp_path):
    ext = tmp_path / "ext"
    init_repo(ext)
    write(ext / "f.txt", "one\n")
    commit(ext, "one")
    write(tmp_path / "doc.md", "external HEAD=abcdef1\n")
    write(tmp_path / "current-focus.md", "下一步＝继续\n")
    write(tmp_path / "skip" / "doc.md", "当前状态：跳过\n")
    write(
        tmp_path / "docstate.toml",
        'version = 1\ndialect = "scalar-v1"\n\n[check]\nfiles = []\n\n'
        '[[check.anchors]]\nfiles = ["doc.md"]\nrepo = "ext"\npaths = []\n\n'
        '[[check.forbidden]]\nfiles = ["*.md"]\npatterns = ["下一步[＝:：]"]\n'
        'allow = ["current-focus.md"]\nexclude = ["skip/**"]\nseverity = "warn"\n',
    )
    config = load_config(tmp_path / "docstate.toml")
    assert len(config.anchors) == 1
    assert config.anchors[0].pattern.groups == 1
    assert len(config.forbidden) == 1
    assert config.forbidden[0].severity == "warn"
    assert all("skip" not in path.parts for path in config.forbidden[0].files)
