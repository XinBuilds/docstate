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
    doc: Path
    doc_rel: str
    field: str
    changelog: Path
    changelog_rel: str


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
        {"files", "require", "status_field", "status_values", "bom", "status_review", "updated_field", "owners"},
        "check.frontmatter",
    )
    files_raw = raw.get("files")
    if files_raw is None:
        fail("CFG_SCHEMA", "check.frontmatter.files is required")
    patterns = _list_of_strings(files_raw, "check.frontmatter.files")
    if not patterns:
        fail("CFG_SCHEMA", "check.frontmatter.files must not be empty")
    files = _expand_check_files(base, patterns, [], [])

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
        _reject_unknown(item, {"doc", "field", "changelog"}, f"check.freshness[{index}]")
        doc = _resolve_file(base, item.get("doc"), suffix=".md", where=f"check.freshness[{index}].doc")
        changelog = _resolve_file(
            base, item.get("changelog"), suffix=".md", where=f"check.freshness[{index}].changelog"
        )
        field_name = _validate_field(item.get("field"), f"check.freshness[{index}].field")
        rules.append(
            FreshnessRule(
                doc=doc,
                doc_rel=_relative(base, doc),
                field=field_name,
                changelog=changelog,
                changelog_rel=_relative(base, changelog),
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
    _reject_unknown(check_raw, {"files", "exclude", "frontmatter", "freshness"}, "check")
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
    if not facts and not blocks and frontmatter is None and not freshness:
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
    )

