from __future__ import annotations

import re
import tomllib
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

from .errors import DocstateError, fail

ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{0,63}$")
FIELD_RE = re.compile(r"^[A-Za-z0-9_-]+$")
DIALECTS = {"scalar-v1", "scalar-v2"}
BUILTIN_EXCLUDES = {".git", "node_modules", ".venv", "dist", "build"}


@dataclass(frozen=True)
class Fact:
    id: str
    path: Path


@dataclass(frozen=True)
class Block:
    id: str
    file: Path
    file_rel: str
    fact_id: str
    template: Path
    template_rel: str


@dataclass(frozen=True)
class OwnerRule:
    owner: Path
    owner_rel: str
    field: str
    applies_to: list[Path]


@dataclass(frozen=True)
class FrontmatterRule:
    files: list[Path]
    status_field: str
    status_values: list[str]
    require: list[str]
    bom: str
    status_review: str
    updated_field: str
    owners: list[OwnerRule]


@dataclass(frozen=True)
class FreshnessRule:
    doc: Path | None
    doc_rel: str
    field: str
    changelog: Path | None
    changelog_rel: str
    docs: tuple[Path, ...] = ()
    changelog_template: str = ""
    missing_changelog: str = "warn"


@dataclass(frozen=True)
class AnchorRule:
    files: list[Path]
    repo: Path
    repo_rel: str
    paths: list[str]
    pattern: re.Pattern[str]
    require: bool
    severity: str


@dataclass(frozen=True)
class ForbiddenRule:
    files: list[Path]
    patterns: list[re.Pattern[str]]
    allow: list[Path]
    allow_rel: list[str]
    severity: str


@dataclass(frozen=True)
class RequiredItem:
    name: str
    any: tuple[re.Pattern[str], ...]
    all: tuple[re.Pattern[str], ...]


@dataclass(frozen=True)
class RequiredRule:
    files: list[Path]
    items: list[RequiredItem]
    severity: str


@dataclass(frozen=True)
class KeyScopeRule:
    files: list[Path]
    allow: list[Path]
    key: str
    severity: str


@dataclass(frozen=True)
class ReferenceRule:
    registry: Path
    registry_rel: str
    roots: dict[str, Path]
    severity: str


@dataclass(frozen=True)
class FrontmatterTypesRule:
    registry: Path
    registry_rel: str
    schema_dir: Path
    root: Path
    root_rel: str
    types: tuple[str, ...]
    exclude: tuple[str, ...]
    severity: str


@dataclass(frozen=True)
class CatalogRule:
    index: Path
    index_rel: str
    directory: Path
    directory_rel: str
    todo_heading: str
    forbid_row_keys: tuple[str, ...]
    severity: str


@dataclass(frozen=True)
class Config:
    path: Path
    base: Path
    dialect: str
    facts: dict[str, Fact]
    blocks: list[Block]
    check_files: list[Path]
    exclude: list[str]
    frontmatter: FrontmatterRule | None
    freshness: list[FreshnessRule]
    anchors: list[AnchorRule]
    forbidden: list[ForbiddenRule]
    required: list[RequiredRule]
    key_scope: list[KeyScopeRule]
    references: list[ReferenceRule]
    frontmatter_types: list[FrontmatterTypesRule]
    catalog: list[CatalogRule]


def _read_toml(path: Path) -> dict:
    try:
        raw = path.read_bytes()
    except OSError as exc:
        fail("CFG_READ", f"cannot read config: {exc}", path=str(path))
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError as exc:
        fail("CFG_READ", f"config is not UTF-8: {exc}", path=str(path))
    try:
        return tomllib.loads(text)
    except tomllib.TOMLDecodeError as exc:
        fail("CFG_PARSE", str(exc), path=str(path))


def _reject_unknown(mapping: dict, allowed: set[str], where: str) -> None:
    unknown = set(mapping) - allowed
    if unknown:
        names = ", ".join(sorted(unknown))
        fail("CFG_SCHEMA", f"unknown key(s) in {where}: {names}")


def _resolve_file(base: Path, raw: object, *, suffix: str, where: str) -> Path:
    if not isinstance(raw, str) or not raw:
        fail("CFG_SCHEMA", f"{where} must be a non-empty string")
    candidate = Path(raw)
    if candidate.is_absolute():
        fail("CFG_PATH", f"{where} must be relative: {raw}")
    unresolved = base / candidate
    if unresolved.is_symlink():
        fail("CFG_PATH", f"{where} must not be a symlink: {raw}")
    resolved = unresolved.resolve()
    if resolved != base and base not in resolved.parents:
        fail("CFG_PATH", f"{where} escapes the config directory: {raw}")
    if resolved.suffix != suffix:
        fail("CFG_SCHEMA", f"{where} must end with {suffix}: {raw}")
    if not resolved.is_file():
        fail("CFG_PATH", f"{where} does not exist or is not a file: {raw}")
    return resolved


def _resolve_fact(base: Path, raw: object, *, where: str) -> Path:
    """Facts are read-only and may live outside the config directory."""

    if not isinstance(raw, str) or not raw:
        fail("CFG_SCHEMA", f"{where} must be a non-empty string")
    candidate = Path(raw)
    if candidate.is_absolute():
        fail("CFG_PATH", f"{where} must be relative: {raw}")
    unresolved = base / candidate
    if unresolved.is_symlink():
        fail("CFG_PATH", f"{where} must not be a symlink: {raw}")
    resolved = unresolved.resolve()
    if resolved.suffix != ".json":
        fail("CFG_SCHEMA", f"{where} must end with .json: {raw}")
    if not resolved.is_file():
        fail("CFG_PATH", f"{where} does not exist or is not a file: {raw}")
    return resolved


def _relative(base: Path, path: Path) -> str:
    return path.relative_to(base).as_posix()


def _validate_id(raw: object, where: str) -> str:
    if not isinstance(raw, str) or not ID_RE.fullmatch(raw):
        fail("CFG_SCHEMA", f"{where} must match {ID_RE.pattern}")
    return raw


def _list_of_strings(raw: object, where: str) -> list[str]:
    if raw is None:
        return []
    if not isinstance(raw, list) or any(not isinstance(item, str) for item in raw):
        fail("CFG_SCHEMA", f"{where} must be an array of strings")
    return list(raw)


def _check_pattern(pattern: str, where: str) -> None:
    if not pattern:
        fail("CFG_SCHEMA", f"{where} contains an empty pattern")
    pure = PurePosixPath(pattern)
    if pure.is_absolute() or ".." in pure.parts:
        fail("CFG_PATH", f"{where} must be relative and must not contain '..': {pattern}")


def _expand_check_files(
    base: Path,
    patterns: list[str] | None,
    default_files: list[Path],
    exclude: list[str],
) -> list[Path]:
    if patterns is None:
        candidates = list(default_files)
    elif not patterns:
        candidates = []
    else:
        candidates = []
        for pattern in patterns:
            _check_pattern(pattern, "check.files")
            candidates.extend(sorted(base.glob(pattern)))

    result: list[Path] = []
    seen: set[Path] = set()
    for path in candidates:
        if path.is_symlink() or not path.is_file():
            continue
        resolved = path.resolve()
        if resolved in seen:
            continue
        rel = _relative(base, resolved)
        parts = PurePosixPath(rel).parts
        if any(part in BUILTIN_EXCLUDES for part in parts):
            continue
        if any(PurePosixPath(rel).match(pattern) for pattern in exclude):
            continue
        seen.add(resolved)
        result.append(resolved)
    return sorted(result, key=lambda item: _relative(base, item))


def _validate_field(raw: object, where: str) -> str:
    if not isinstance(raw, str) or not FIELD_RE.fullmatch(raw):
        fail("CFG_SCHEMA", f"{where} must match {FIELD_RE.pattern}")
    return raw


def _enum(raw: object, allowed: set[str], where: str, default: str) -> str:
    if raw is None:
        return default
    if not isinstance(raw, str) or raw not in allowed:
        fail("CFG_SCHEMA", f"{where} must be one of: {', '.join(sorted(allowed))}")
    return raw


def _parse_frontmatter_rule(base: Path, raw: object) -> FrontmatterRule:
    if not isinstance(raw, dict):
        fail("CFG_SCHEMA", "check.frontmatter must be a table")
    _reject_unknown(
        raw,
        {
            "files",
            "exclude",
            "require",
            "status_field",
            "status_values",
            "bom",
            "status_review",
            "updated_field",
            "owners",
        },
        "check.frontmatter",
    )
    files_raw = raw.get("files")
    if files_raw is None:
        fail("CFG_SCHEMA", "check.frontmatter.files is required")
    patterns = _list_of_strings(files_raw, "check.frontmatter.files")
    if not patterns:
        fail("CFG_SCHEMA", "check.frontmatter.files must not be empty")
    exclude = _list_of_strings(raw.get("exclude"), "check.frontmatter.exclude")
    for value in exclude:
        _check_pattern(value, "check.frontmatter.exclude")
    files = _expand_check_files(base, patterns, [], exclude)

    status_field = _validate_field(raw.get("status_field", "status"), "check.frontmatter.status_field")
    updated_field = _validate_field(raw.get("updated_field", "updated"), "check.frontmatter.updated_field")
    status_values = _list_of_strings(raw.get("status_values"), "check.frontmatter.status_values")
    require = _list_of_strings(raw.get("require"), "check.frontmatter.require")
    for field_name in require:
        _validate_field(field_name, "check.frontmatter.require")
    bom = _enum(raw.get("bom"), {"ignore", "warn", "error"}, "check.frontmatter.bom", "warn")
    status_review = _enum(
        raw.get("status_review"), {"off", "warn", "error"}, "check.frontmatter.status_review", "off"
    )

    owners_raw = raw.get("owners", [])
    if not isinstance(owners_raw, list):
        fail("CFG_SCHEMA", "check.frontmatter.owners must be an array of tables")
    owners: list[OwnerRule] = []
    for index, item in enumerate(owners_raw):
        if not isinstance(item, dict):
            fail("CFG_SCHEMA", f"check.frontmatter.owners[{index}] must be a table")
        _reject_unknown(item, {"owner", "field", "applies_to"}, f"check.frontmatter.owners[{index}]")
        owner = _resolve_file(
            base, item.get("owner"), suffix=".md", where=f"check.frontmatter.owners[{index}].owner"
        )
        field_name = _validate_field(item.get("field"), f"check.frontmatter.owners[{index}].field")
        applies = _list_of_strings(item.get("applies_to"), f"check.frontmatter.owners[{index}].applies_to")
        if not applies:
            fail("CFG_SCHEMA", f"check.frontmatter.owners[{index}].applies_to must not be empty")
        owners.append(
            OwnerRule(
                owner=owner,
                owner_rel=_relative(base, owner),
                field=field_name,
                applies_to=_expand_check_files(base, applies, [], []),
            )
        )

    return FrontmatterRule(
        files=files,
        status_field=status_field,
        status_values=status_values,
        require=require,
        bom=bom,
        status_review=status_review,
        updated_field=updated_field,
        owners=owners,
    )


def _parse_freshness_rules(base: Path, raw: object) -> list[FreshnessRule]:
    if raw is None:
        return []
    if not isinstance(raw, list):
        fail("CFG_SCHEMA", "check.freshness must be an array of tables")
    rules: list[FreshnessRule] = []
    for index, item in enumerate(raw):
        if not isinstance(item, dict):
            fail("CFG_SCHEMA", f"check.freshness[{index}] must be a table")
        _reject_unknown(
            item,
            {"doc", "docs", "exclude", "field", "changelog", "missing_changelog"},
            f"check.freshness[{index}]",
        )
        field_name = _validate_field(item.get("field"), f"check.freshness[{index}].field")
        missing_changelog = _enum(
            item.get("missing_changelog"),
            {"ignore", "warn", "error"},
            f"check.freshness[{index}].missing_changelog",
            "warn",
        )
        has_doc = item.get("doc") is not None
        has_docs = item.get("docs") is not None
        if has_doc == has_docs:
            fail("CFG_SCHEMA", f"check.freshness[{index}] needs exactly one of doc or docs")
        if has_doc:
            if item.get("exclude") is not None:
                fail("CFG_SCHEMA", f"check.freshness[{index}].exclude requires docs")
            doc = _resolve_file(base, item.get("doc"), suffix=".md", where=f"check.freshness[{index}].doc")
            changelog = _resolve_file(
                base, item.get("changelog"), suffix=".md", where=f"check.freshness[{index}].changelog"
            )
            rules.append(
                FreshnessRule(
                    doc=doc,
                    doc_rel=_relative(base, doc),
                    field=field_name,
                    changelog=changelog,
                    changelog_rel=_relative(base, changelog),
                    missing_changelog=missing_changelog,
                )
            )
            continue
        patterns = _list_of_strings(item.get("docs"), f"check.freshness[{index}].docs")
        if not patterns:
            fail("CFG_SCHEMA", f"check.freshness[{index}].docs must not be empty")
        exclude = _list_of_strings(item.get("exclude"), f"check.freshness[{index}].exclude")
        for value in exclude:
            _check_pattern(value, f"check.freshness[{index}].exclude")
        template = item.get("changelog")
        if not isinstance(template, str) or not template:
            fail("CFG_SCHEMA", f"check.freshness[{index}].changelog must be a non-empty string")
        pure = PurePosixPath(template)
        if pure.is_absolute() or ".." in pure.parts:
            fail(
                "CFG_PATH",
                f"check.freshness[{index}].changelog must be relative and must not contain '..': {template}",
            )
        if pure.suffix != ".md":
            fail("CFG_SCHEMA", f"check.freshness[{index}].changelog must end with .md: {template}")
        rules.append(
            FreshnessRule(
                doc=None,
                doc_rel="",
                field=field_name,
                changelog=None,
                changelog_rel="",
                docs=tuple(_expand_check_files(base, patterns, [], exclude)),
                changelog_template=template,
                missing_changelog=missing_changelog,
            )
        )
    return rules


def _resolve_dir(base: Path, raw: object, where: str) -> Path:
    if not isinstance(raw, str) or not raw:
        fail("CFG_SCHEMA", f"{where} must be a non-empty string")
    candidate = Path(raw)
    if candidate.is_absolute():
        fail("CFG_PATH", f"{where} must be relative: {raw}")
    resolved = (base / candidate).resolve()
    if not resolved.is_dir():
        fail("CFG_PATH", f"{where} does not exist or is not a directory: {raw}")
    return resolved


def _compile_pattern(raw: object, where: str) -> re.Pattern[str]:
    if not isinstance(raw, str) or not raw:
        fail("CFG_SCHEMA", f"{where} must be a non-empty string")
    try:
        return re.compile(raw)
    except re.error as exc:
        fail("CFG_SCHEMA", f"{where} is not a valid regular expression: {exc}")


def _parse_anchor_rules(base: Path, raw: object) -> list[AnchorRule]:
    if raw is None:
        return []
    if not isinstance(raw, list):
        fail("CFG_SCHEMA", "check.anchors must be an array of tables")
    rules: list[AnchorRule] = []
    for index, item in enumerate(raw):
        if not isinstance(item, dict):
            fail("CFG_SCHEMA", f"check.anchors[{index}] must be a table")
        _reject_unknown(
            item,
            {"files", "repo", "paths", "pattern", "require", "severity"},
            f"check.anchors[{index}]",
        )
        files_raw = item.get("files")
        if files_raw is None:
            fail("CFG_SCHEMA", f"check.anchors[{index}].files is required")
        patterns = _list_of_strings(files_raw, f"check.anchors[{index}].files")
        if not patterns:
            fail("CFG_SCHEMA", f"check.anchors[{index}].files must not be empty")
        repo = _resolve_dir(base, item.get("repo"), f"check.anchors[{index}].repo")
        paths = _list_of_strings(item.get("paths"), f"check.anchors[{index}].paths")
        pattern = _compile_pattern(
            item.get("pattern", r"external HEAD[＝=]\s*`?([0-9a-f]{7,40})`?"),
            f"check.anchors[{index}].pattern",
        )
        if pattern.groups != 1:
            fail("CFG_SCHEMA", f"check.anchors[{index}].pattern must contain exactly one capture group")
        require = item.get("require", True)
        if not isinstance(require, bool):
            fail("CFG_SCHEMA", f"check.anchors[{index}].require must be a boolean")
        severity = _enum(
            item.get("severity"), {"warn", "error"}, f"check.anchors[{index}].severity", "error"
        )
        rules.append(
            AnchorRule(
                files=_expand_check_files(base, patterns, [], []),
                repo=repo,
                repo_rel=(
                    repo.relative_to(base).as_posix()
                    if repo == base or base in repo.parents
                    else str(repo)
                ),
                paths=paths,
                pattern=pattern,
                require=require,
                severity=severity,
            )
        )
    return rules


def _parse_forbidden_rules(base: Path, raw: object) -> list[ForbiddenRule]:
    if raw is None:
        return []
    if not isinstance(raw, list):
        fail("CFG_SCHEMA", "check.forbidden must be an array of tables")
    rules: list[ForbiddenRule] = []
    for index, item in enumerate(raw):
        if not isinstance(item, dict):
            fail("CFG_SCHEMA", f"check.forbidden[{index}] must be a table")
        _reject_unknown(
            item, {"files", "patterns", "allow", "exclude", "severity"}, f"check.forbidden[{index}]"
        )
        files_raw = item.get("files")
        if files_raw is None:
            fail("CFG_SCHEMA", f"check.forbidden[{index}].files is required")
        file_patterns = _list_of_strings(files_raw, f"check.forbidden[{index}].files")
        if not file_patterns:
            fail("CFG_SCHEMA", f"check.forbidden[{index}].files must not be empty")
        patterns_raw = _list_of_strings(item.get("patterns"), f"check.forbidden[{index}].patterns")
        if not patterns_raw:
            fail("CFG_SCHEMA", f"check.forbidden[{index}].patterns must not be empty")
        patterns = [
            _compile_pattern(value, f"check.forbidden[{index}].patterns")
            for value in patterns_raw
        ]
        allow_raw = _list_of_strings(item.get("allow"), f"check.forbidden[{index}].allow")
        exclude = _list_of_strings(item.get("exclude"), f"check.forbidden[{index}].exclude")
        for value in exclude:
            _check_pattern(value, f"check.forbidden[{index}].exclude")
        allow: list[Path] = []
        for value in allow_raw:
            allow.append(_resolve_file(base, value, suffix=".md", where=f"check.forbidden[{index}].allow"))
        severity = _enum(
            item.get("severity"), {"warn", "error"}, f"check.forbidden[{index}].severity", "error"
        )
        rules.append(
            ForbiddenRule(
                files=_expand_check_files(base, file_patterns, [], exclude),
                patterns=patterns,
                allow=allow,
                allow_rel=[_relative(base, path) for path in allow],
                severity=severity,
            )
        )
    return rules


def _compile_multiline(raw: object, where: str) -> re.Pattern[str]:
    if not isinstance(raw, str) or not raw:
        fail("CFG_SCHEMA", f"{where} must be a non-empty string")
    try:
        return re.compile(raw, re.MULTILINE)
    except re.error as exc:
        fail("CFG_SCHEMA", f"{where} is not a valid regular expression: {exc}")


def _parse_required_rules(base: Path, raw: object) -> list[RequiredRule]:
    if raw is None:
        return []
    if not isinstance(raw, list):
        fail("CFG_SCHEMA", "check.required must be an array of tables")
    rules: list[RequiredRule] = []
    for index, item in enumerate(raw):
        where = f"check.required[{index}]"
        if not isinstance(item, dict):
            fail("CFG_SCHEMA", f"{where} must be a table")
        _reject_unknown(item, {"files", "exclude", "severity", "items"}, where)
        patterns = _list_of_strings(item.get("files"), f"{where}.files")
        if not patterns:
            fail("CFG_SCHEMA", f"{where}.files must not be empty")
        exclude = _list_of_strings(item.get("exclude"), f"{where}.exclude")
        for value in exclude:
            _check_pattern(value, f"{where}.exclude")
        items_raw = item.get("items")
        if not isinstance(items_raw, list) or not items_raw:
            fail("CFG_SCHEMA", f"{where}.items must be a non-empty array of tables")
        items: list[RequiredItem] = []
        for item_index, entry in enumerate(items_raw):
            item_where = f"{where}.items[{item_index}]"
            if not isinstance(entry, dict):
                fail("CFG_SCHEMA", f"{item_where} must be a table")
            _reject_unknown(entry, {"name", "any", "all"}, item_where)
            name = entry.get("name")
            if not isinstance(name, str) or not name.strip():
                fail("CFG_SCHEMA", f"{item_where}.name must be a non-empty string")
            any_raw = _list_of_strings(entry.get("any"), f"{item_where}.any")
            all_raw = _list_of_strings(entry.get("all"), f"{item_where}.all")
            if not any_raw and not all_raw:
                fail("CFG_SCHEMA", f"{item_where} needs any or all patterns")
            items.append(
                RequiredItem(
                    name=name,
                    any=tuple(_compile_multiline(value, f"{item_where}.any") for value in any_raw),
                    all=tuple(_compile_multiline(value, f"{item_where}.all") for value in all_raw),
                )
            )
        severity = _enum(item.get("severity"), {"warn", "error"}, f"{where}.severity", "error")
        rules.append(
            RequiredRule(
                files=_expand_check_files(base, patterns, [], exclude),
                items=items,
                severity=severity,
            )
        )
    return rules


def _parse_key_scope_rules(base: Path, raw: object) -> list[KeyScopeRule]:
    if raw is None:
        return []
    if not isinstance(raw, list):
        fail("CFG_SCHEMA", "check.key_scope must be an array of tables")
    rules: list[KeyScopeRule] = []
    for index, item in enumerate(raw):
        where = f"check.key_scope[{index}]"
        if not isinstance(item, dict):
            fail("CFG_SCHEMA", f"{where} must be a table")
        _reject_unknown(item, {"files", "allow", "exclude", "key", "severity"}, where)
        patterns = _list_of_strings(item.get("files"), f"{where}.files")
        if not patterns:
            fail("CFG_SCHEMA", f"{where}.files must not be empty")
        allow_patterns = _list_of_strings(item.get("allow"), f"{where}.allow")
        if not allow_patterns:
            fail("CFG_SCHEMA", f"{where}.allow must not be empty")
        exclude = _list_of_strings(item.get("exclude"), f"{where}.exclude")
        for value in exclude:
            _check_pattern(value, f"{where}.exclude")
        severity = _enum(item.get("severity"), {"warn", "error"}, f"{where}.severity", "error")
        rules.append(
            KeyScopeRule(
                files=_expand_check_files(base, patterns, [], exclude),
                allow=_expand_check_files(base, allow_patterns, [], []),
                key=_validate_field(item.get("key"), f"{where}.key"),
                severity=severity,
            )
        )
    return rules


def _parse_reference_rules(base: Path, raw: object) -> list[ReferenceRule]:
    if raw is None:
        return []
    if not isinstance(raw, list):
        fail("CFG_SCHEMA", "check.references must be an array of tables")
    rules: list[ReferenceRule] = []
    for index, item in enumerate(raw):
        where = f"check.references[{index}]"
        if not isinstance(item, dict):
            fail("CFG_SCHEMA", f"{where} must be a table")
        _reject_unknown(item, {"registry", "repo_root", "external_root", "vault_root", "severity"}, where)
        registry = _resolve_fact(base, item.get("registry"), where=f"{where}.registry")
        repo_raw = item.get("repo_root")
        if repo_raw is None:
            repo = registry.parent.parent
        else:
            repo = _resolve_dir(base, repo_raw, f"{where}.repo_root")
        roots = {"repo": repo}
        external_raw = item.get("external_root")
        if external_raw is not None:
            roots["external"] = _resolve_dir(base, external_raw, f"{where}.external_root")
        vault_raw = item.get("vault_root")
        if vault_raw is not None:
            roots["vault"] = _resolve_dir(base, vault_raw, f"{where}.vault_root")
        severity = _enum(item.get("severity"), {"warn", "error"}, f"{where}.severity", "error")
        rules.append(
            ReferenceRule(
                registry=registry,
                registry_rel=(
                    registry.relative_to(base).as_posix()
                    if registry == base or base in registry.parents
                    else str(registry)
                ),
                roots=roots,
                severity=severity,
            )
        )
    return rules


def _parse_frontmatter_types_rules(base: Path, raw: object) -> list[FrontmatterTypesRule]:
    if raw is None:
        return []
    if not isinstance(raw, list):
        fail("CFG_SCHEMA", "check.frontmatter_types must be an array of tables")
    rules: list[FrontmatterTypesRule] = []
    for index, item in enumerate(raw):
        where = f"check.frontmatter_types[{index}]"
        if not isinstance(item, dict):
            fail("CFG_SCHEMA", f"{where} must be a table")
        _reject_unknown(item, {"registry", "schema_dir", "root", "exclude", "types", "severity"}, where)
        registry = _resolve_file(base, item.get("registry"), suffix=".json", where=f"{where}.registry")
        schema_dir = _resolve_dir(base, item.get("schema_dir"), f"{where}.schema_dir")
        root_raw = item.get("root", ".")
        root = _resolve_dir(base, root_raw, f"{where}.root")
        exclude = _list_of_strings(item.get("exclude"), f"{where}.exclude")
        types = tuple(_list_of_strings(item.get("types"), f"{where}.types"))
        severity = _enum(item.get("severity"), {"warn", "error"}, f"{where}.severity", "error")
        rules.append(
            FrontmatterTypesRule(
                registry=registry,
                registry_rel=_relative(base, registry),
                schema_dir=schema_dir,
                root=root,
                root_rel=(_relative(base, root) if root == base or base in root.parents else str(root)),
                types=types,
                exclude=tuple(exclude),
                severity=severity,
            )
        )
    return rules


def _parse_catalog_rules(base: Path, raw: object) -> list[CatalogRule]:
    if raw is None:
        return []
    if not isinstance(raw, list):
        fail("CFG_SCHEMA", "check.catalog must be an array of tables")
    rules: list[CatalogRule] = []
    for index, item in enumerate(raw):
        where = f"check.catalog[{index}]"
        if not isinstance(item, dict):
            fail("CFG_SCHEMA", f"{where} must be a table")
        _reject_unknown(item, {"index", "dir", "todo_heading", "forbid_row_keys", "severity"}, where)
        index_file = _resolve_file(base, item.get("index"), suffix=".md", where=f"{where}.index")
        directory = _resolve_dir(base, item.get("dir"), f"{where}.dir")
        todo_heading = item.get("todo_heading", "待补 README")
        if not isinstance(todo_heading, str) or not todo_heading:
            fail("CFG_SCHEMA", f"{where}.todo_heading must be a non-empty string")
        forbid = tuple(_list_of_strings(item.get("forbid_row_keys"), f"{where}.forbid_row_keys"))
        severity = _enum(item.get("severity"), {"warn", "error"}, f"{where}.severity", "error")
        rules.append(
            CatalogRule(
                index=index_file,
                index_rel=_relative(base, index_file),
                directory=directory,
                directory_rel=_relative(base, directory),
                todo_heading=todo_heading,
                forbid_row_keys=forbid,
                severity=severity,
            )
        )
    return rules


def load_config(path: str | Path) -> Config:
    config_path = Path(path).resolve()
    data = _read_toml(config_path)
    base = config_path.parent

    _reject_unknown(data, {"version", "dialect", "facts", "blocks", "check"}, "config")

    version = data.get("version")
    if type(version) is not int or version != 1:
        fail("CFG_VERSION", "version must be 1", path=str(config_path))

    dialect = data.get("dialect")
    if not isinstance(dialect, str) or dialect not in DIALECTS:
        fail(
            "CFG_DIALECT",
            f"dialect must be one of: {', '.join(sorted(DIALECTS))}",
            path=str(config_path),
        )

    facts_raw = data.get("facts", [])
    blocks_raw = data.get("blocks", [])
    if not isinstance(facts_raw, list) or not isinstance(blocks_raw, list):
        fail("CFG_SCHEMA", "facts and blocks must be arrays of tables", path=str(config_path))
    facts: dict[str, Fact] = {}
    for index, item in enumerate(facts_raw):
        if not isinstance(item, dict):
            fail("CFG_SCHEMA", f"facts[{index}] must be a table")
        _reject_unknown(item, {"id", "path"}, f"facts[{index}]")
        fact_id = _validate_id(item.get("id"), f"facts[{index}].id")
        if fact_id in facts:
            fail("CFG_SCHEMA", f"duplicate facts id: {fact_id}")
        fact_path = _resolve_fact(base, item.get("path"), where=f"facts[{index}].path")
        facts[fact_id] = Fact(id=fact_id, path=fact_path)

    blocks: list[Block] = []
    block_ids: set[str] = set()
    for index, item in enumerate(blocks_raw):
        if not isinstance(item, dict):
            fail("CFG_SCHEMA", f"blocks[{index}] must be a table")
        _reject_unknown(item, {"id", "file", "facts", "template"}, f"blocks[{index}]")
        block_id = _validate_id(item.get("id"), f"blocks[{index}].id")
        if block_id in block_ids:
            fail("CFG_SCHEMA", f"duplicate blocks id: {block_id}")
        block_ids.add(block_id)
        file_path = _resolve_file(base, item.get("file"), suffix=".md", where=f"blocks[{index}].file")
        fact_id = item.get("facts")
        if not isinstance(fact_id, str) or fact_id not in facts:
            fail("CFG_SCHEMA", f"blocks[{index}].facts must reference a facts id")
        template_path = _resolve_file(
            base, item.get("template"), suffix=".md", where=f"blocks[{index}].template"
        )
        blocks.append(
            Block(
                id=block_id,
                file=file_path,
                file_rel=_relative(base, file_path),
                fact_id=fact_id,
                template=template_path,
                template_rel=_relative(base, template_path),
            )
        )

    check_raw = data.get("check", {})
    if check_raw is None:
        check_raw = {}
    if not isinstance(check_raw, dict):
        fail("CFG_SCHEMA", "check must be a table", path=str(config_path))
    _reject_unknown(
        check_raw,
        {
            "files",
            "exclude",
            "frontmatter",
            "freshness",
            "anchors",
            "forbidden",
            "required",
            "key_scope",
            "references",
            "frontmatter_types",
            "catalog",
        },
        "check",
    )
    files_raw = check_raw.get("files")
    patterns = None if files_raw is None else _list_of_strings(files_raw, "check.files")
    exclude = _list_of_strings(check_raw.get("exclude"), "check.exclude")
    for pattern in exclude:
        _check_pattern(pattern, "check.exclude")

    default_files: list[Path] = []
    for block in blocks:
        if block.file not in default_files:
            default_files.append(block.file)
    check_files = _expand_check_files(base, patterns, default_files, exclude)
    frontmatter = (
        _parse_frontmatter_rule(base, check_raw.get("frontmatter"))
        if check_raw.get("frontmatter") is not None
        else None
    )
    freshness = _parse_freshness_rules(base, check_raw.get("freshness"))
    anchors = _parse_anchor_rules(base, check_raw.get("anchors"))
    forbidden = _parse_forbidden_rules(base, check_raw.get("forbidden"))
    required = _parse_required_rules(base, check_raw.get("required"))
    key_scope = _parse_key_scope_rules(base, check_raw.get("key_scope"))
    references = _parse_reference_rules(base, check_raw.get("references"))
    frontmatter_types = _parse_frontmatter_types_rules(base, check_raw.get("frontmatter_types"))
    catalog = _parse_catalog_rules(base, check_raw.get("catalog"))
    if not any(
        [
            facts,
            blocks,
            frontmatter,
            freshness,
            anchors,
            forbidden,
            required,
            key_scope,
            references,
            frontmatter_types,
            catalog,
        ]
    ):
        fail(
            "CFG_SCHEMA",
            "config needs at least one facts/block pair or a check rule",
            path=str(config_path),
        )

    return Config(
        path=config_path,
        base=base,
        dialect=dialect,
        facts=facts,
        blocks=blocks,
        check_files=check_files,
        exclude=exclude,
        frontmatter=frontmatter,
        freshness=freshness,
        anchors=anchors,
        forbidden=forbidden,
        required=required,
        key_scope=key_scope,
        references=references,
        frontmatter_types=frontmatter_types,
        catalog=catalog,
    )

