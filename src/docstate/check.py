from __future__ import annotations

import re
import subprocess
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import unquote

from .config import AnchorRule, Config, ForbiddenRule, FreshnessRule, FrontmatterRule
from .errors import fail
from .frontmatter import parse_frontmatter
from .render import BlockRender, PreparedFile, prepare
from . import rules as extra_rules
from .scan import iter_scan_lines

LINK_RE = re.compile(r"!?\[[^\]]*\]\(([^)]*)\)")
INLINE_CODE_RE = re.compile(r"`[^`]*`")
SCHEME_RE = re.compile(r"^[A-Za-z][A-Za-z0-9+.-]*:")
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
CHANGELOG_DATE_RE = re.compile(r"^#{1,6}\s.*?(\d{4}-\d{2}-\d{2})", re.MULTILINE)


@dataclass(frozen=True)
class Finding:
    kind: str
    path: str
    line: int
    block_id: str = ""
    expected: str = ""
    actual: str = ""
    target: str = ""
    severity: str = "error"
    field: str = ""
    message: str = ""

    def format(self) -> str:
        if self.kind == "drift":
            return (
                f'{self.path}:{self.line}: drift[{self.block_id}]: '
                f'expected={self.expected!r}; actual={self.actual!r}'
            )
        if self.kind == "link":
            return f"{self.path}:{self.line}: link: broken target {self.target}"
        return f"{self.path}:{self.line}: {self.severity}[{self.kind}:{self.field}]: {self.message}"

    def as_dict(self) -> dict:
        return {
            "severity": self.severity,
            "kind": self.kind,
            "path": self.path,
            "line": self.line,
            "field": self.field,
            "message": self.message,
            "block_id": self.block_id,
            "expected": self.expected,
            "actual": self.actual,
            "target": self.target,
        }


@dataclass(frozen=True)
class CheckResult:
    findings: list[Finding]
    files: int
    blocks: int
    coverage: dict[str, int]
    details: list[dict]


def _from_rule_issues(issues: list[dict]) -> list[Finding]:
    return [
        Finding(
            kind=item["kind"],
            path=item["path"],
            line=item["line"],
            field=item["field"],
            message=item["message"],
            severity="warning" if item["severity"] == "warn" else item["severity"],
        )
        for item in issues
    ]


def _compare_block(item: BlockRender, display: str) -> Finding | None:
    expected = item.expected.lines
    actual = item.span.content_lines
    if expected == actual:
        return None
    limit = min(len(expected), len(actual))
    for index in range(limit):
        if expected[index] != actual[index]:
            return Finding(
                kind="drift",
                path=display,
                line=item.span.content_start_line + index,
                block_id=item.block.id,
                expected=expected[index],
                actual=actual[index],
            )
    if len(expected) > len(actual):
        return Finding(
            kind="drift",
            path=display,
            line=item.span.end_line,
            block_id=item.block.id,
            expected=expected[limit],
            actual="",
        )
    return Finding(
        kind="drift",
        path=display,
        line=item.span.content_start_line + limit,
        block_id=item.block.id,
        expected="",
        actual=actual[limit],
    )


def _link_target(raw: str) -> str:
    value = raw.strip()
    if not value:
        return ""
    if value.startswith("<"):
        end = value.find(">")
        if end == -1:
            return ""
        value = value[1:end]
    else:
        value = value.split()[0]
    value = value.split("#", 1)[0].split("?", 1)[0]
    return unquote(value)


def _scan_links(path: Path, display: str) -> list[Finding]:
    try:
        text = path.read_text(encoding="utf-8-sig")
    except OSError as exc:
        fail("FILE_READ", f"cannot read link file: {exc}", path=display)
    except UnicodeDecodeError as exc:
        fail("FILE_ENCODING", f"link file is not UTF-8: {exc}", path=display)

    findings: list[Finding] = []
    for line_number, line in iter_scan_lines(text.splitlines()):
        cleaned = INLINE_CODE_RE.sub("", line)
        for match in LINK_RE.finditer(cleaned):
            target = _link_target(match.group(1))
            if not target or target.startswith(("#", "/", "//")) or SCHEME_RE.match(target):
                continue
            if not (path.parent / target).exists():
                findings.append(
                    Finding(kind="link", path=display, line=line_number, target=target)
                )
    return findings


def _severity(level: str) -> str:
    return "warning" if level == "warn" else "error"


def _read_frontmatter(path: Path, display: str):
    try:
        text = path.read_text(encoding="utf-8")
    except OSError as exc:
        fail("FILE_READ", f"cannot read frontmatter file: {exc}", path=display)
    except UnicodeDecodeError as exc:
        fail("FILE_ENCODING", f"frontmatter file is not UTF-8: {exc}", path=display)
    return parse_frontmatter(text)


def _frontmatter_findings(rule: FrontmatterRule, base: Path) -> list[Finding]:
    findings: list[Finding] = []
    cache: dict[Path, tuple[object, str]] = {}

    def load(path: Path):
        if path not in cache:
            display = path.relative_to(base).as_posix()
            cache[path] = (_read_frontmatter(path, display), display)
        return cache[path]

    for path in rule.files:
        frontmatter, display = load(path)
        if frontmatter.bom and rule.bom != "ignore":
            findings.append(
                Finding(
                    kind="frontmatter",
                    path=display,
                    line=1,
                    field="bom",
                    severity=_severity(rule.bom),
                    message="file starts with a UTF-8 BOM",
                )
            )
        if not frontmatter.has_frontmatter:
            if rule.require:
                findings.append(
                    Finding(
                        kind="frontmatter",
                        path=display,
                        line=1,
                        field="frontmatter",
                        message="no YAML frontmatter",
                    )
                )
            continue
        for name in rule.require:
            if not frontmatter.value(name):
                findings.append(
                    Finding(
                        kind="frontmatter",
                        path=display,
                        line=frontmatter.line(name),
                        field=name,
                        message=f"missing required field: {name}",
                    )
                )
        status = frontmatter.value(rule.status_field)
        if rule.status_values and status is not None and status not in rule.status_values:
            findings.append(
                Finding(
                    kind="frontmatter",
                    path=display,
                    line=frontmatter.line(rule.status_field),
                    field=rule.status_field,
                    message=f"invalid value {status!r}; allowed: {', '.join(rule.status_values)}",
                )
            )

    for owner in rule.owners:
        owner_fm, owner_display = load(owner.owner)
        owner_value = owner_fm.value(owner.field)
        if owner_value is None:
            findings.append(
                Finding(
                    kind="frontmatter",
                    path=owner_display,
                    line=owner_fm.line(owner.field),
                    field=owner.field,
                    message=f"owner is missing field: {owner.field}",
                )
            )
            continue
        for path in owner.applies_to:
            if path == owner.owner:
                continue
            frontmatter, display = load(path)
            value = frontmatter.value(owner.field)
            if value is not None and value != owner_value:
                findings.append(
                    Finding(
                        kind="frontmatter",
                        path=display,
                        line=frontmatter.line(owner.field),
                        field=owner.field,
                        message=f"{value!r} does not match owner {owner_display} ({owner_value!r})",
                    )
                )
    return findings


def _git(root: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["git", "-C", str(root), *args],
        capture_output=True,
        text=True,
        check=False,
    )


def _repo_root(base: Path) -> Path | None:
    result = _git(base, "rev-parse", "--show-toplevel")
    if result.returncode != 0:
        return None
    return Path(result.stdout.strip())


def _git_show(root: Path, revision: str, relative: str) -> str | None:
    result = _git(root, "show", f"{revision}:{relative}")
    return result.stdout if result.returncode == 0 else None


def _git_dirty(root: Path, relative: str) -> bool | None:
    result = _git(root, "diff", "--quiet", "HEAD", "--", relative)
    if result.returncode not in (0, 1):
        return None
    return result.returncode == 1


def _status_findings(rule: FrontmatterRule, base: Path) -> list[Finding]:
    if rule.status_review == "off":
        return []
    severity = _severity(rule.status_review)
    root = _repo_root(base)
    if root is None:
        return [
            Finding(
                kind="status",
                path=".",
                line=1,
                field=rule.status_field,
                severity=severity,
                message="status_review is enabled but this directory is not a git repository",
            )
        ]

    findings: list[Finding] = []
    for path in rule.files:
        display = path.relative_to(base).as_posix()
        current = _read_frontmatter(path, display)
        if not current.has_frontmatter:
            continue
        try:
            relative = path.relative_to(root).as_posix()
        except ValueError:
            continue
        head_text = _git_show(root, "HEAD", relative)
        if head_text is None:
            continue
        dirty = _git_dirty(root, relative)
        if dirty is None:
            continue
        if dirty:
            previous = parse_frontmatter(head_text)
            where = "working tree"
        else:
            previous_text = _git_show(root, "HEAD~1", relative)
            if previous_text is None:
                continue
            previous = parse_frontmatter(previous_text)
            where = "last commit"
        if not previous.has_frontmatter:
            continue
        body_changed = current.body != previous.body
        status_changed = current.value(rule.status_field) != previous.value(rule.status_field)
        updated_changed = current.value(rule.updated_field) != previous.value(rule.updated_field)
        line = current.line(rule.status_field)
        if body_changed and not status_changed and not updated_changed:
            findings.append(
                Finding(
                    kind="status",
                    path=display,
                    line=line,
                    field=rule.status_field,
                    severity=severity,
                    message=f"body changed in {where} but {rule.status_field} and {rule.updated_field} did not change",
                )
            )
        if status_changed and not updated_changed:
            findings.append(
                Finding(
                    kind="status",
                    path=display,
                    line=line,
                    field=rule.updated_field,
                    message=f"{rule.status_field} changed but {rule.updated_field} did not",
                )
            )
    return findings


def _freshness_findings(rule: FreshnessRule, base: Path) -> list[Finding]:
    findings: list[Finding] = []
    targets = [rule.doc] if rule.doc is not None else list(rule.docs)
    for doc in targets:
        doc_rel = doc.relative_to(base).as_posix()
        if rule.doc is not None:
            changelog = rule.changelog
            changelog_rel = rule.changelog_rel
        else:
            changelog = doc.parent / rule.changelog_template
            changelog_rel = changelog.relative_to(base).as_posix()
        frontmatter = _read_frontmatter(doc, doc_rel)
        value = frontmatter.value(rule.field)
        if value is None:
            findings.append(
                Finding(
                    kind="freshness",
                    path=doc_rel,
                    line=1,
                    field=rule.field,
                    message=f"missing field: {rule.field}",
                )
            )
            continue
        if not DATE_RE.match(value):
            findings.append(
                Finding(
                    kind="freshness",
                    path=doc_rel,
                    line=frontmatter.line(rule.field),
                    field=rule.field,
                    message=f"date must be YYYY-MM-DD: {value!r}",
                )
            )
            continue
        try:
            text = changelog.read_text(encoding="utf-8-sig")
        except FileNotFoundError:
            if rule.missing_changelog != "ignore":
                findings.append(
                    Finding(
                        kind="freshness",
                        path=doc_rel,
                        line=frontmatter.line(rule.field),
                        field=rule.field,
                        severity=_severity(rule.missing_changelog),
                        message=f"changelog not found: {changelog_rel}",
                    )
                )
            continue
        except OSError as exc:
            fail("FILE_READ", f"cannot read changelog: {exc}", path=changelog_rel)
        except UnicodeDecodeError as exc:
            fail("FILE_ENCODING", f"changelog is not UTF-8: {exc}", path=changelog_rel)
        dates = CHANGELOG_DATE_RE.findall(text)
        if not dates:
            if rule.missing_changelog != "ignore":
                findings.append(
                    Finding(
                        kind="freshness",
                        path=changelog_rel,
                        line=1,
                        field=rule.field,
                        severity=_severity(rule.missing_changelog),
                        message="no dated heading found in changelog",
                    )
                )
            continue
        newest = max(dates)
        if value < newest:
            findings.append(
                Finding(
                    kind="freshness",
                    path=doc_rel,
                    line=frontmatter.line(rule.field),
                    field=rule.field,
                    message=f"{value} is older than changelog {newest}",
                )
            )
    return findings


def _anchor_findings(rule: AnchorRule, base: Path) -> list[Finding]:
    findings: list[Finding] = []
    severity = _severity(rule.severity)
    for path in rule.files:
        display = path.relative_to(base).as_posix()
        try:
            text = path.read_text(encoding="utf-8-sig")
        except OSError as exc:
            fail("FILE_READ", f"cannot read anchor file: {exc}", path=display)
        except UnicodeDecodeError as exc:
            fail("FILE_ENCODING", f"anchor file is not UTF-8: {exc}", path=display)
        matches = list(rule.pattern.finditer(text))
        if not matches:
            if rule.require:
                findings.append(
                    Finding(
                        kind="anchor",
                        path=display,
                        line=1,
                        field="external HEAD",
                        severity=severity,
                        message="no anchor found",
                    )
                )
            continue
        anchors = [match.group(1) for match in matches]
        target_result = _git(rule.repo, "log", "-1", "--format=%H", "--", *rule.paths)
        target = target_result.stdout.strip()
        if target_result.returncode != 0 or not target:
            findings.append(
                Finding(
                    kind="anchor",
                    path=display,
                    line=1,
                    field="external HEAD",
                    severity=severity,
                    message="cannot resolve the repository HEAD",
                )
            )
            continue
        if any(target.startswith(anchor) or anchor.startswith(target) for anchor in anchors):
            continue
        last = anchors[-1]
        behind_result = _git(rule.repo, "rev-list", "--count", f"{last}..HEAD", "--", *rule.paths)
        behind = behind_result.stdout.strip() if behind_result.returncode == 0 else ""
        line = text.count("\n", 0, matches[-1].start()) + 1
        message = f"anchor {last} does not match HEAD {target[:12]}"
        if behind:
            message += f" (behind {behind})"
        findings.append(
            Finding(
                kind="anchor",
                path=display,
                line=line,
                field="external HEAD",
                severity=severity,
                message=message,
            )
        )
    return findings


def _forbidden_findings(rule: ForbiddenRule, base: Path) -> list[Finding]:
    findings: list[Finding] = []
    severity = _severity(rule.severity)
    allow = set(rule.allow)
    for path in rule.files:
        if path in allow:
            continue
        display = path.relative_to(base).as_posix()
        try:
            text = path.read_text(encoding="utf-8-sig")
        except OSError as exc:
            fail("FILE_READ", f"cannot read forbidden-scan file: {exc}", path=display)
        except UnicodeDecodeError as exc:
            fail("FILE_ENCODING", f"forbidden-scan file is not UTF-8: {exc}", path=display)
        for line_number, line in enumerate(text.splitlines(), 1):
            for pattern in rule.patterns:
                if pattern.search(line):
                    findings.append(
                        Finding(
                            kind="forbidden",
                            path=display,
                            line=line_number,
                            field=pattern.pattern,
                            severity=severity,
                            message=f"forbidden phrase {pattern.pattern!r}",
                        )
                    )
                    break
    return findings


def check_project(config: Config) -> CheckResult:
    prepared: list[PreparedFile] = prepare(config)
    findings: list[Finding] = []
    block_count = 0
    examined: set[Path] = {item.path for item in prepared}
    coverage: dict[str, int] = {}
    details: list[dict] = []
    if config.blocks:
        coverage["blocks"] = len(prepared)
    for item in prepared:
        for block_render in item.block_renders:
            block_count += 1
            finding = _compare_block(block_render, item.display)
            if finding:
                findings.append(finding)

    examined.update(config.check_files)
    for path in config.check_files:
        display = path.relative_to(config.base).as_posix()
        findings.extend(_scan_links(path, display))

    if config.frontmatter:
        examined.update(config.frontmatter.files)
        coverage["frontmatter"] = len(config.frontmatter.files)
        findings.extend(_frontmatter_findings(config.frontmatter, config.base))
        findings.extend(_status_findings(config.frontmatter, config.base))
    freshness_docs = 0
    for rule in config.freshness:
        docs = [rule.doc] if rule.doc is not None else list(rule.docs)
        examined.update(docs)
        freshness_docs += len(docs)
        findings.extend(_freshness_findings(rule, config.base))
    if freshness_docs:
        coverage["freshness"] = freshness_docs
    anchor_files = 0
    for rule in config.anchors:
        examined.update(rule.files)
        anchor_files += len(rule.files)
        findings.extend(_anchor_findings(rule, config.base))
    if anchor_files:
        coverage["anchors"] = anchor_files
    forbidden_files = 0
    for rule in config.forbidden:
        examined.update(rule.files)
        forbidden_files += len(rule.files)
        findings.extend(_forbidden_findings(rule, config.base))
    if forbidden_files:
        coverage["forbidden"] = forbidden_files
    for rule in config.required:
        examined.update(rule.files)
        found = extra_rules.required_issues(rule, config.base)
        findings.extend(_from_rule_issues(found))
        details.append({"rule": "required", "files": len(rule.files), "findings": len(found)})
    if config.required:
        coverage["required"] = sum(len(rule.files) for rule in config.required)
    for rule in config.key_scope:
        examined.update(rule.files)
        found = extra_rules.key_scope_issues(rule, config.base)
        findings.extend(_from_rule_issues(found))
        details.append(
            {
                "rule": "key_scope",
                "key": rule.key,
                "files": len(rule.files),
                "findings": len(found),
            }
        )
    if config.key_scope:
        coverage["key_scope"] = sum(len(rule.files) for rule in config.key_scope)
    pointer_total = 0
    for rule in config.references:
        examined.add(rule.registry)
        found, pointers = extra_rules.reference_issues(rule, config.base)
        pointer_total += pointers
        findings.extend(_from_rule_issues(found))
        details.append(
            {
                "rule": "references",
                "registry": rule.registry_rel,
                "pointers": pointers,
                "findings": len(found),
            }
        )
    if config.references:
        coverage["references"] = pointer_total
    type_files = 0
    for rule in config.frontmatter_types:
        found, scanned, type_counts = extra_rules.frontmatter_types_issues(rule, config.base)
        examined.update(scanned)
        type_files += len(scanned)
        findings.extend(_from_rule_issues(found))
        details.append(
            {
                "rule": "frontmatter_types",
                "files": len(scanned),
                "types": type_counts,
                "findings": len(found),
            }
        )
    if config.frontmatter_types:
        coverage["frontmatter_types"] = type_files
    for rule in config.catalog:
        examined.add(rule.index)
        found, rows, dirs = extra_rules.catalog_issues(rule, config.base)
        findings.extend(_from_rule_issues(found))
        details.append(
            {
                "rule": "catalog",
                "index": rule.index_rel,
                "rows": rows,
                "dirs": dirs,
                "findings": len(found),
            }
        )
        coverage["catalog_rows"] = coverage.get("catalog_rows", 0) + rows

    findings.sort(key=lambda item: (item.path, item.line, item.block_id))
    return CheckResult(findings, len(examined), block_count, coverage, details)

