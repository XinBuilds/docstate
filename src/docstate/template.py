from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

from .errors import fail

PLACEHOLDER_RE = re.compile(
    r"\{\{\s*([A-Za-z0-9_-]+(?:\.[A-Za-z0-9_-]+)*)\s*(?::\s*([^{}]+?))?\s*\}\}"
)
FOR_RE = re.compile(
    r"^[ \t]*\{%[ \t]*for[ \t]+([A-Za-z_][A-Za-z0-9_]*)[ \t]+in[ \t]+"
    r"([A-Za-z0-9_-]+(?:\.[A-Za-z0-9_-]+)*)[ \t]*%\}[ \t]*$"
)
ENDFOR_RE = re.compile(r"^[ \t]*\{%[ \t]*endfor[ \t]*%\}[ \t]*$")
TAG_RE = re.compile(r"\{%")
DIALECTS = {"scalar-v1", "scalar-v2"}


@dataclass(frozen=True)
class RenderedTemplate:
    text: str
    lines: list[str]


def _resolve(data: dict[str, Any], path: str, template_path: str, line: int) -> Any:
    current: Any = data
    for part in path.split("."):
        if not isinstance(current, dict) or part not in current:
            fail("VALUE_MISSING", f"missing value: {path}", path=template_path, line=line)
        current = current[part]
    return current


def _lookup(data: dict[str, Any], path: str, template_path: str, line: int) -> Any:
    current = _resolve(data, path, template_path, line)
    if current is None:
        fail("VALUE_NULL", f"value is null: {path}", path=template_path, line=line)
    if isinstance(current, (list, dict)):
        fail("VALUE_NOT_SCALAR", f"value is not scalar: {path}", path=template_path, line=line)
    return current


def _format_value(value: Any, spec: str | None, path: str, template_path: str, line: int) -> str:
    if spec is not None:
        try:
            return format(value, spec.strip())
        except (ValueError, TypeError) as exc:
            fail("FORMAT_INVALID", f"cannot format {path}: {exc}", path=template_path, line=line)
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, (int, float, str)):
        return str(value)
    fail("VALUE_NOT_SCALAR", f"value is not scalar: {path}", path=template_path, line=line)


def _render_line(line: str, data: dict[str, Any], template_path: str, line_number: int) -> str:
    matches = list(PLACEHOLDER_RE.finditer(line))
    if line.count("{{") != len(matches):
        fail("TPL_PLACEHOLDER", "unmatched '{{' in template", path=template_path, line=line_number)
    parts: list[str] = []
    cursor = 0
    for match in matches:
        parts.append(line[cursor : match.start()])
        value = _lookup(data, match.group(1), template_path, line_number)
        parts.append(_format_value(value, match.group(2), match.group(1), template_path, line_number))
        cursor = match.end()
    parts.append(line[cursor:])
    return "".join(parts)


def _render_lines(
    lines: list[str],
    data: dict[str, Any],
    template_path: str,
    dialect: str,
    *,
    depth: int = 0,
    offset: int = 0,
) -> list[str]:
    output: list[str] = []
    index = 0
    while index < len(lines):
        line = lines[index]
        line_number = offset + index + 1
        loop = FOR_RE.match(line)
        if loop:
            if dialect != "scalar-v2":
                fail("LOOP_UNSUPPORTED", "loop tags require dialect scalar-v2", path=template_path, line=line_number)
            if depth:
                fail("LOOP_NESTED", "nested loops are not supported", path=template_path, line=line_number)
            variable, path = loop.groups()
            end = None
            for candidate in range(index + 1, len(lines)):
                if ENDFOR_RE.match(lines[candidate]):
                    end = candidate
                    break
                if FOR_RE.match(lines[candidate]):
                    fail("LOOP_NESTED", "nested loops are not supported", path=template_path, line=offset + candidate + 1)
            if end is None:
                fail("LOOP_UNPAIRED", f"missing endfor for {variable}", path=template_path, line=line_number)
            value = _resolve(data, path, template_path, line_number)
            if not isinstance(value, list):
                fail("LOOP_NOT_LIST", f"value is not a list: {path}", path=template_path, line=line_number)
            body = lines[index + 1 : end]
            for item in value:
                scoped = dict(data)
                scoped[variable] = item
                output.extend(_render_lines(body, scoped, template_path, dialect, depth=depth + 1, offset=offset + index + 1))
            index = end + 1
            continue
        if ENDFOR_RE.match(line):
            fail("LOOP_UNPAIRED", "endfor without for", path=template_path, line=line_number)
        if TAG_RE.search(line):
            fail("LOOP_SYNTAX", "loop tags must occupy a whole line", path=template_path, line=line_number)
        output.append(_render_line(line, data, template_path, line_number))
        index += 1
    return output


def render_template(
    text: str,
    data: dict[str, Any],
    template_path: str,
    dialect: str = "scalar-v1",
) -> RenderedTemplate:
    normalized = text.replace("\r\n", "\n").replace("\r", "\n")
    if dialect not in DIALECTS:
        fail("CFG_DIALECT", f"unknown dialect: {dialect}", path=template_path)
    if dialect == "scalar-v1" and TAG_RE.search(normalized):
        fail("LOOP_UNSUPPORTED", "loop tags require dialect scalar-v2", path=template_path)
    lines = normalized.split("\n")
    output = "\n".join(_render_lines(lines, data, template_path, dialect)).rstrip("\n")

    if output:
        output += "\n"
    return RenderedTemplate(text=output, lines=output.splitlines())
