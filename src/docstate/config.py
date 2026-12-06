from __future__ import annotations

import re
import tomllib
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

from .errors import DocstateError, fail

ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{0,63}$")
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
class Config:
    path: Path
    base: Path
    dialect: str
    facts: dict[str, Fact]
    blocks: list[Block]
    check_files: list[Path]
    exclude: list[str]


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
    if not facts_raw:
        fail("CFG_SCHEMA", "at least one [[facts]] entry is required", path=str(config_path))
    if not blocks_raw:
        fail("CFG_SCHEMA", "at least one [[blocks]] entry is required", path=str(config_path))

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
    _reject_unknown(check_raw, {"files", "exclude"}, "check")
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

    return Config(
        path=config_path,
        base=base,
        dialect=dialect,
        facts=facts,
        blocks=blocks,
        check_files=check_files,
        exclude=exclude,
    )

