from __future__ import annotations

import os
import stat
import tempfile
from dataclasses import dataclass
from pathlib import Path

from .config import Block, Config
from .errors import fail
from .facts import load_all_facts
from .scan import BlockSpan, parse_markers
from .template import RenderedTemplate, render_template


@dataclass
class BlockRender:
    block: Block
    span: BlockSpan
    expected: RenderedTemplate


@dataclass
class PreparedFile:
    path: Path
    display: str
    original_bytes: bytes
    had_bom: bool
    mode: int
    old_text: str
    new_text: str
    block_renders: list[BlockRender]

    @property
    def changed(self) -> bool:
        return self.new_text != self.old_text

    @property
    def new_bytes(self) -> bytes:
        body = self.new_text.encode("utf-8")
        return (b"\xef\xbb\xbf" + body) if self.had_bom else body


def _read_text(path: Path, display: str) -> tuple[bytes, bool, str, int]:
    if path.is_symlink():
        fail("FILE_SYMLINK", "refusing to read or write a symlink", path=display)
    try:
        raw = path.read_bytes()
        mode = stat.S_IMODE(path.stat().st_mode)
    except OSError as exc:
        fail("FILE_READ", f"cannot read file: {exc}", path=display)
    had_bom = raw.startswith(b"\xef\xbb\xbf")
    body = raw[3:] if had_bom else raw
    try:
        text = body.decode("utf-8")
    except UnicodeDecodeError as exc:
        fail("FILE_ENCODING", f"file is not UTF-8: {exc}", path=display)
    return raw, had_bom, text, mode


def _newline_for(text: str) -> str:
    return "\r\n" if "\r\n" in text else "\n"


def _render_block(
    block: Block,
    span: BlockSpan,
    facts: dict[str, dict],
    cache: dict[Path, str],
    dialect: str,
) -> RenderedTemplate:
    if block.template not in cache:
        try:
            cache[block.template] = block.template.read_text(encoding="utf-8-sig")
        except OSError as exc:
            fail("TPL_READ", f"cannot read template: {exc}", path=block.template_rel)
        except UnicodeDecodeError as exc:
            fail("TPL_READ", f"template is not UTF-8: {exc}", path=block.template_rel)
    return render_template(cache[block.template], facts[block.fact_id], block.template_rel, dialect)


def prepare(config: Config) -> list[PreparedFile]:
    facts = load_all_facts(config)
    template_cache: dict[Path, str] = {}
    blocks_by_file: dict[Path, list[Block]] = {}
    for block in config.blocks:
        blocks_by_file.setdefault(block.file, []).append(block)

    prepared: list[PreparedFile] = []
    for file_path, blocks in blocks_by_file.items():
        display = file_path.relative_to(config.base).as_posix()
        raw, had_bom, old_text, mode = _read_text(file_path, display)
        spans = parse_markers(old_text, display)
        by_id = {span.id: span for span in spans}
        configured = {block.id for block in blocks}
        unknown = set(by_id) - configured
        if unknown:
            fail("MARKER_UNKNOWN", f"unconfigured block id(s): {', '.join(sorted(unknown))}", path=display)

        block_renders: list[BlockRender] = []
        for block in blocks:
            span = by_id.get(block.id)
            if span is None:
                fail("MARKER_MISSING", f"missing block: {block.id}", path=display)
            expected = _render_block(block, span, facts, template_cache, config.dialect)
            block_renders.append(BlockRender(block=block, span=span, expected=expected))

        newline = _newline_for(old_text)
        lines = old_text.splitlines(keepends=True)
        for item in sorted(block_renders, key=lambda entry: entry.span.begin_index, reverse=True):
            content = item.expected.text
            if content:
                generated = [line.replace("\n", newline) for line in content.splitlines(keepends=True)]
            else:
                generated = []
            lines[item.span.begin_index + 1 : item.span.end_index] = generated
        new_text = "".join(lines)
        prepared.append(
            PreparedFile(
                path=file_path,
                display=display,
                original_bytes=raw,
                had_bom=had_bom,
                mode=mode,
                old_text=old_text,
                new_text=new_text,
                block_renders=block_renders,
            )
        )
    return prepared


def _write_temp(path: Path, data: bytes, mode: int) -> Path:
    fd, temp_name = tempfile.mkstemp(prefix=f".{path.name}.docstate-", dir=str(path.parent))
    temp_path = Path(temp_name)
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        os.chmod(temp_path, mode)
        return temp_path
    except OSError:
        temp_path.unlink(missing_ok=True)
        raise


def _replace_bytes(path: Path, data: bytes, mode: int) -> None:
    temp_path = _write_temp(path, data, mode)
    os.replace(temp_path, path)


def write_prepared(prepared: list[PreparedFile]) -> list[Path]:
    changes = [item for item in prepared if item.changed]
    if not changes:
        return []

    temps: list[tuple[PreparedFile, Path]] = []
    try:
        for item in changes:
            temp_path = _write_temp(item.path, item.new_bytes, item.mode)
            temps.append((item, temp_path))
    except OSError as exc:
        for _, temp_path in temps:
            temp_path.unlink(missing_ok=True)
        fail("FILE_WRITE", f"cannot write temporary file: {exc}")

    replaced: list[PreparedFile] = []
    try:
        while temps:
            item, temp_path = temps[0]
            os.replace(temp_path, item.path)
            replaced.append(item)
            temps.pop(0)
    except OSError as exc:
        for _, temp_path in temps:
            temp_path.unlink(missing_ok=True)
        failed_restores: list[str] = []
        for item in replaced:
            try:
                _replace_bytes(item.path, item.original_bytes, item.mode)
            except OSError:
                failed_restores.append(item.display)
        if failed_restores:
            fail(
                "PARTIAL_WRITE",
                f"replace failed: {exc}; rollback failed for: {', '.join(failed_restores)}",
            )
        fail("FILE_WRITE", f"replace failed and was rolled back: {exc}")
    return [item.path for item in changes]


def render_project(config: Config) -> tuple[list[Path], int]:
    prepared = prepare(config)
    changed = write_prepared(prepared)
    block_count = sum(len(item.block_renders) for item in prepared)
    return changed, block_count

