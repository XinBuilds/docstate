from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import unquote

from .config import Config
from .errors import fail
from .render import BlockRender, PreparedFile, prepare
from .scan import iter_scan_lines

LINK_RE = re.compile(r"!?\[[^\]]*\]\(([^)]*)\)")
INLINE_CODE_RE = re.compile(r"`[^`]*`")
SCHEME_RE = re.compile(r"^[A-Za-z][A-Za-z0-9+.-]*:")


@dataclass(frozen=True)
class Finding:
    kind: str
    path: str
    line: int
    block_id: str = ""
    expected: str = ""
    actual: str = ""
    target: str = ""

    def format(self) -> str:
        if self.kind == "drift":
            return (
                f'{self.path}:{self.line}: drift[{self.block_id}]: '
                f'expected={self.expected!r}; actual={self.actual!r}'
            )
        return f"{self.path}:{self.line}: link: broken target {self.target}"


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


def check_project(config: Config) -> tuple[list[Finding], int, int]:
    prepared: list[PreparedFile] = prepare(config)
    findings: list[Finding] = []
    block_count = 0
    for item in prepared:
        for block_render in item.block_renders:
            block_count += 1
            finding = _compare_block(block_render, item.display)
            if finding:
                findings.append(finding)

    for path in config.check_files:
        display = path.relative_to(config.base).as_posix()
        findings.extend(_scan_links(path, display))

    findings.sort(key=lambda item: (item.path, item.line, item.block_id))
    return findings, len(prepared), block_count

