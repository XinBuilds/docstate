from __future__ import annotations

import json
import os
import re
from pathlib import Path

from .config import (
    CatalogRule,
    FrontmatterTypesRule,
    KeyScopeRule,
    ReferenceRule,
    RequiredRule,
)
from .errors import fail
from .frontmatter import parse_frontmatter

DATE_RE = re.compile(
    r"^\d{4}-\d{2}-\d{2}(?:[T ]\d{2}:\d{2}(?::\d{2})?(?:\.\d+)?(?:Z|[+-]\d{2}:?\d{2})?)?$"
)
SOFT_CODES = {"UNKNOWN_KEY", "DEPRECATED_KEY", "ALIAS_VALUE"}
WIKILINK_RE = re.compile(r"\[\[([^\]|\\]+)(?:\\?\|([^\]]+))?\]\]")
MDLINK_RE = re.compile(r"\[([^\]]*)\]\(([^)]+)\)")
BACKTICK_RE = re.compile(r"`([^`]+)`")
TODO_RE = re.compile(r"^\s*[-*]\s+`([^`]+)`")
HEADING_RE = re.compile(r"^(#{1,6})\s+(.+?)\s*$")


def _issue(kind: str, path: str, line: int, field: str, message: str, severity: str) -> dict:
    return {
        "kind": kind,
        "path": path,
        "line": line,
        "field": field,
        "message": message,
        "severity": severity,
    }


def _display(base: Path, path: Path) -> str:
    try:
        return path.relative_to(base).as_posix()
    except ValueError:
        return str(path)


def _read_text(path: Path, display: str) -> str:
    try:
        return path.read_text(encoding="utf-8-sig")
    except OSError as exc:
        fail("FILE_READ", f"cannot read file: {exc}", path=display)
    except UnicodeDecodeError as exc:
        fail("FILE_ENCODING", f"file is not UTF-8: {exc}", path=display)


def required_issues(rule: RequiredRule, base: Path) -> list[dict]:
    issues: list[dict] = []
    for path in rule.files:
        display = _display(base, path)
        text = _read_text(path, display)
        for item in rule.items:
            hit_any = any(pattern.search(text) for pattern in item.any)
            hit_all = bool(item.all) and all(pattern.search(text) for pattern in item.all)
            if not hit_any and not hit_all:
                issues.append(
                    _issue(
                        "required",
                        display,
                        1,
                        item.name,
                        f"missing required text: {item.name}",
                        rule.severity,
                    )
                )
    return issues


def key_scope_issues(rule: KeyScopeRule, base: Path) -> list[dict]:
    issues: list[dict] = []
    allow = set(rule.allow)
    pattern = re.compile(r"^\s*" + re.escape(rule.key) + r"\s*:", re.MULTILINE)
    for path in rule.files:
        if path in allow:
            continue
        display = _display(base, path)
        text = _read_text(path, display)
        match = pattern.search(text)
        if match is None:
            continue
        line = text.count("\n", 0, match.start()) + 1
        issues.append(
            _issue(
                "key-scope",
                display,
                line,
                rule.key,
                f"{rule.key} is only allowed in the configured files",
                rule.severity,
            )
        )
    return issues


def _iter_registry_refs(data: object):
    if not isinstance(data, dict):
        return
    for fact in data.get("facts") or []:
        if not isinstance(fact, dict):
            continue
        fact_id = str(fact.get("id") or "")
        for entry in fact.get("paths") or []:
            if isinstance(entry, dict) and entry.get("ref"):
                yield fact_id, str(entry.get("root") or "repo"), str(entry["ref"])
        truth = fact.get("truth")
        if isinstance(truth, dict) and truth.get("ref"):
            yield fact_id, str(truth.get("root") or "repo"), str(truth["ref"])
        for entry in fact.get("copies") or []:
            if isinstance(entry, dict) and entry.get("ref"):
                yield fact_id, str(entry.get("root") or "repo"), str(entry["ref"])
    for contract in data.get("contracts") or []:
        schema = contract.get("schema") if isinstance(contract, dict) else None
        if isinstance(schema, dict) and schema.get("ref"):
            yield (
                str(contract.get("id") or ""),
                str(schema.get("root") or "repo"),
                str(schema["ref"]),
            )


def reference_issues(rule: ReferenceRule, base: Path) -> tuple[list[dict], int]:
    display = rule.registry_rel
    try:
        data = json.loads(_read_text(rule.registry, display))
    except json.JSONDecodeError as exc:
        fail("CHECK_JSON", f"invalid registry JSON: {exc}", path=display)
    issues: list[dict] = []
    checked = 0
    for fact_id, root_name, ref in _iter_registry_refs(data):
        checked += 1
        root = rule.roots.get(root_name) or rule.roots["repo"]
        target = (root / ref).resolve()
        if target.exists():
            continue
        issues.append(
            _issue(
                "reference",
                display,
                1,
                fact_id,
                f"dangling reference: root={root_name} ref={ref}",
                rule.severity,
            )
        )
    return issues, checked


def _glob_to_regex(pattern: str) -> re.Pattern[str]:
    out: list[str] = []
    index = 0
    while index < len(pattern):
        char = pattern[index]
        if char == "*":
            if pattern.startswith("**/", index):
                out.append("(?:.*/)?")
                index += 3
                continue
            if pattern.startswith("**", index):
                out.append(".*")
                index += 2
                continue
            out.append("[^/]*")
            index += 1
            continue
        if char == "?":
            out.append("[^/]")
            index += 1
            continue
        out.append(re.escape(char))
        index += 1
    return re.compile("^" + "".join(out) + "$")


def _walk_markdown(root: Path, exclude_dirs: tuple[str, ...]):
    excluded = set(exclude_dirs)
    for dirpath, dirnames, filenames in os.walk(root, followlinks=False):
        dirnames[:] = sorted(name for name in dirnames if name not in excluded)
        for name in sorted(filenames):
            if name.endswith(".md"):
                yield Path(dirpath) / name


def _validate_schema(frontmatter, schema: dict) -> list[tuple[str, str]]:
    """Return (code, detail) pairs; codes map to the old checker's vocabulary."""

    if not frontmatter.has_frontmatter:
        return [("NO_FRONTMATTER", "")] if schema.get("requireFrontmatter") else []
    fields = frontmatter.fields
    issues: list[tuple[str, str]] = []
    for key in schema.get("required") or []:
        if key not in fields:
            issues.append(("MISSING_KEY", key))
    for group in schema.get("requireOneOf") or []:
        if not any(key in fields for key in group):
            issues.append(("MISSING_ONE_OF", "|".join(group)))
    known = set(schema.get("required") or []) | set(schema.get("optional") or [])
    known.update((schema.get("deprecated") or {}).keys())
    for group in schema.get("requireOneOf") or []:
        known.update(group)
    for key in fields:
        if key in (schema.get("deprecated") or {}):
            issues.append(("DEPRECATED_KEY", f"{key}->{schema['deprecated'][key]}"))
        elif key not in known and not schema.get("allowUnknownKeys"):
            issues.append(("UNKNOWN_KEY", key))
    for key, allowed in (schema.get("enums") or {}).items():
        if key not in fields:
            continue
        value = fields[key]
        if value in allowed:
            continue
        alias = ((schema.get("valueAliases") or {}).get(key) or {}).get(value)
        if alias:
            issues.append(("ALIAS_VALUE", f"{key}={value}->{alias}"))
        else:
            issues.append(("BAD_ENUM", f"{key}={value[:40]}"))
    for key in schema.get("dateFields") or []:
        value = fields.get(key)
        if value not in (None, "") and not DATE_RE.match(value):
            issues.append(("BAD_DATE", f"{key}={value[:40]}"))
    return issues


def frontmatter_types_issues(
    rule: FrontmatterTypesRule, base: Path
) -> tuple[list[dict], list[Path], dict[str, int]]:
    try:
        registry = json.loads(_read_text(rule.registry, rule.registry_rel))
    except json.JSONDecodeError as exc:
        fail("CHECK_JSON", f"invalid doc-types JSON: {exc}", path=rule.registry_rel)
    compiled: list[tuple[str, list[re.Pattern[str]], list[re.Pattern[str]]]] = []
    for entry in registry.get("rules") or []:
        if not isinstance(entry, dict) or not entry.get("type"):
            continue
        compiled.append(
            (
                str(entry["type"]),
                [_glob_to_regex(str(item)) for item in entry.get("include") or []],
                [_glob_to_regex(str(item)) for item in entry.get("exclude") or []],
            )
        )
    schemas: dict[str, dict] = {}
    issues: list[dict] = []
    type_counts: dict[str, int] = {}
    scanned: list[Path] = []
    for path in _walk_markdown(rule.root, rule.exclude):
        rel = _display(base, path)
        doc_type = None
        for name, include, exclude in compiled:
            if any(pattern.match(rel) for pattern in exclude):
                continue
            if any(pattern.match(rel) for pattern in include):
                doc_type = name
                break
        if doc_type is None:
            continue
        if rule.types and doc_type not in rule.types:
            continue
        scanned.append(path)
        type_counts[doc_type] = type_counts.get(doc_type, 0) + 1
        if doc_type not in schemas:
            schema_path = rule.schema_dir / f"{doc_type}.json"
            if not schema_path.is_file():
                issues.append(
                    _issue(
                        "frontmatter-type",
                        rel,
                        1,
                        doc_type,
                        f"NO_SCHEMA {doc_type}",
                        rule.severity,
                    )
                )
                schemas[doc_type] = {}
                continue
            try:
                schemas[doc_type] = json.loads(schema_path.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError) as exc:
                fail("CHECK_JSON", f"invalid schema {doc_type}: {exc}", path=str(schema_path))
        for code, detail in _validate_schema(parse_frontmatter(_read_text(path, rel)), schemas[doc_type]):
            severity = "warning" if code in SOFT_CODES else rule.severity
            issues.append(
                _issue(
                    "frontmatter-type",
                    rel,
                    1,
                    detail,
                    f"{code} {detail}".strip(),
                    severity,
                )
            )
    return issues, scanned, type_counts


def _read_title(path: Path) -> str | None:
    text = _read_text(path, str(path))
    frontmatter = parse_frontmatter(text)
    title = frontmatter.value("title")
    if title:
        return title.strip()
    head = text[:1500]
    match = re.search(r"^#\s+(.+)$", head, re.MULTILINE)
    return match.group(1).strip() if match else None


def catalog_issues(rule: CatalogRule, base: Path) -> tuple[list[dict], int, int]:
    text = _read_text(rule.index, rule.index_rel)
    lines = text.splitlines()
    entries: list[dict] = []
    todo: set[str] = set()
    issues: list[dict] = []
    prefix = rule.directory_rel + "/"

    def add(code: str, line: int, detail: str) -> None:
        issues.append(_issue("catalog", rule.index_rel, line, code, detail, rule.severity))

    todo_start = None
    todo_level = 0
    for number, line in enumerate(lines, 1):
        heading = HEADING_RE.match(line)
        if heading:
            if todo_start is not None and len(heading.group(1)) <= todo_level:
                todo_start = None
            if rule.todo_heading in heading.group(2):
                todo_start = number
                todo_level = len(heading.group(1))
            continue
        if todo_start is not None:
            match = TODO_RE.match(line)
            if match:
                todo.add(match.group(1).strip())
        if not line.lstrip().startswith("|"):
            continue
        for match in WIKILINK_RE.finditer(line):
            target, alias = match.group(1).strip(), (match.group(2) or "").strip()
            _catalog_entry(rule, prefix, target, alias, number, line, entries, add)
        for match in MDLINK_RE.finditer(line):
            target, alias = match.group(2).strip(), match.group(1).strip()
            _catalog_entry(rule, prefix, target, alias, number, line, entries, add)
        for key in rule.forbid_row_keys:
            if re.search(r"\b" + re.escape(key) + r"\b", line):
                add("FORBIDDEN_FIELD", number, f"table row contains {key}")

    directories = sorted(
        entry.name
        for entry in rule.directory.iterdir()
        if entry.is_dir() and not entry.name.startswith(".")
    )
    dir_set = set(directories)
    with_readme = {name for name in directories if (rule.directory / name / "README.md").is_file()}
    counts: dict[str, int] = {}
    for entry in entries:
        counts[entry["slug"]] = counts.get(entry["slug"], 0) + 1
    for slug, count in counts.items():
        if count > 1:
            add("DUP_ROW", 0, f"{slug}: appears {count} times")
    for entry in entries:
        slug = entry["slug"]
        if entry.get("cell") and entry["cell"] != slug:
            add("SLUG_MISMATCH", entry["line"], f"{slug}: link path says {entry['cell']}")
        if slug not in dir_set:
            add("STALE_ROW", entry["line"], f"{slug}: directory is gone")
            continue
        readme = rule.directory / slug / "README.md"
        if not readme.is_file():
            add("BAD_LINK", entry["line"], f"{slug}: README.md does not exist")
            continue
        title = _read_title(readme)
        if title and entry["alias"] and title != entry["alias"]:
            add(
                "TITLE_DRIFT",
                entry["line"],
                f"{slug}: index says {entry['alias']!r}, README says {title!r}",
            )
    registered = {entry["slug"] for entry in entries}
    for name in sorted(with_readme):
        if name not in registered:
            add("MISSING_ROW", 0, f"{name}: has README but is not in the index")
    for name in directories:
        if name not in with_readme and name not in todo:
            add("UNLISTED_NO_README", 0, f"{name}: no README and not listed as todo")
    for name in sorted(todo):
        if name in with_readme:
            add("FIXED_STILL_TODO", 0, f"{name}: README exists, remove it from todo")
        elif name not in dir_set:
            add("TODO_STALE", 0, f"{name}: todo entry has no directory")
    return issues, len(entries), len(directories)


def _catalog_entry(
    rule: CatalogRule,
    prefix: str,
    target: str,
    alias: str,
    line: int,
    raw: str,
    entries: list[dict],
    add,
) -> None:
    normalized = target.replace("\\|", "|").strip()
    if normalized.startswith("./"):
        normalized = normalized[2:]
    if normalized.endswith("/README.md"):
        normalized = normalized[: -len(".md")]
    if not normalized.endswith("/README") or not normalized.startswith(prefix):
        return
    rest = normalized[len(prefix) : -len("/README")]
    if not rest or "/" in rest:
        return
    cells = [item.strip() for item in BACKTICK_RE.findall(raw)]
    entries.append(
        {
            "slug": rest,
            "alias": alias,
            "line": line,
            "cell": cells[0] if cells else "",
        }
    )
