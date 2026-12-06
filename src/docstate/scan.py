from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Iterator

from .errors import fail

ID_PATTERN = r"[A-Za-z0-9][A-Za-z0-9_-]{0,63}"
BEGIN_RE = re.compile(rf"^<!-- BEGIN GENERATED: ({ID_PATTERN}) -->$")
END_RE = re.compile(rf"^<!-- END GENERATED: ({ID_PATTERN}) -->$")
FENCE_RE = re.compile(r"^ {0,3}(`{3,}|~{3,})(.*)$")


@dataclass(frozen=True)
class BlockSpan:
    id: str
    begin_index: int
    end_index: int
    begin_line: int
    end_line: int
    content_start_line: int
    content_lines: list[str]


def _fence_close_re(char: str, length: int) -> re.Pattern[str]:
    return re.compile(rf"^ {{0,3}}{re.escape(char)}{{{length},}}\s*$")


def iter_scan_lines(lines: list[str]) -> Iterator[tuple[int, str]]:
    """Yield 1-based line numbers outside YAML frontmatter and fenced code."""

    in_frontmatter = bool(lines) and lines[0] == "---"
    fence_char: str | None = None
    fence_length = 0

    for index, line in enumerate(lines, 1):
        if index == 1 and in_frontmatter:
            continue
        if in_frontmatter:
            if line in {"---", "..."}:
                in_frontmatter = False
            continue
        if fence_char is not None:
            if _fence_close_re(fence_char, fence_length).match(line):
                fence_char = None
            continue
        fence = FENCE_RE.match(line)
        if fence:
            fence_char = fence.group(1)[0]
            fence_length = len(fence.group(1))
            continue
        yield index, line


def parse_markers(text: str, path: str) -> list[BlockSpan]:
    lines = text.splitlines()
    spans: list[BlockSpan] = []
    open_id: str | None = None
    open_index = 0
    open_line = 0
    seen: set[str] = set()

    for index, line in iter_scan_lines(lines):
        begin = BEGIN_RE.match(line)
        if begin:
            if open_id is not None:
                fail("MARKER_NESTED", f"nested block: {begin.group(1)}", path=path, line=index)
            marker_id = begin.group(1)
            if marker_id in seen:
                fail("MARKER_DUPLICATE", f"duplicate block id: {marker_id}", path=path, line=index)
            open_id = marker_id
            open_index = index - 1
            open_line = index
            continue

        end = END_RE.match(line)
        if end:
            if open_id is None:
                fail("MARKER_UNPAIRED", f"end without begin: {end.group(1)}", path=path, line=index)
            if end.group(1) != open_id:
                fail(
                    "MARKER_UNPAIRED",
                    f"end id {end.group(1)} does not match begin id {open_id}",
                    path=path,
                    line=index,
                )
            seen.add(open_id)
            spans.append(
                BlockSpan(
                    id=open_id,
                    begin_index=open_index,
                    end_index=index - 1,
                    begin_line=open_line,
                    end_line=index,
                    content_start_line=open_line + 1,
                    content_lines=lines[open_index + 1 : index - 1],
                )
            )
            open_id = None

    if open_id is not None:
        fail("MARKER_UNPAIRED", f"missing end marker for {open_id}", path=path, line=open_line)
    return spans

