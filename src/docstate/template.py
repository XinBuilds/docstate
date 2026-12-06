from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

from .errors import fail

PLACEHOLDER_RE = re.compile(
    r"\{\{\s*([A-Za-z0-9_-]+(?:\.[A-Za-z0-9_-]+)*)\s*(?::\s*([^{}]+?))?\s*\}\}"
)


@dataclass(frozen=True)
class RenderedTemplate:
    text: str
    lines: list[str]


def _lookup(data: dict[str, Any], path: str, template_path: str, line: int) -> Any:
    current: Any = data
    for part in path.split("."):
        if not isinstance(current, dict) or part not in current:
            fail("VALUE_MISSING", f"missing value: {path}", path=template_path, line=line)
        current = current[part]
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


def render_template(text: str, data: dict[str, Any], template_path: str) -> RenderedTemplate:
    normalized = text.replace("\r\n", "\n").replace("\r", "\n")
    matches = list(PLACEHOLDER_RE.finditer(normalized))
    if normalized.count("{{") != len(matches):
        for match in re.finditer(r"\{\{", normalized):
            line = normalized.count("\n", 0, match.start()) + 1
            fail("TPL_PLACEHOLDER", "unmatched '{{' in template", path=template_path, line=line)
        fail("TPL_PLACEHOLDER", "unmatched '{{' in template", path=template_path)

    parts: list[str] = []
    cursor = 0
    for match in matches:
        parts.append(normalized[cursor : match.start()])
        line = normalized.count("\n", 0, match.start()) + 1
        value = _lookup(data, match.group(1), template_path, line)
        parts.append(_format_value(value, match.group(2), match.group(1), template_path, line))
        cursor = match.end()
    parts.append(normalized[cursor:])

    output = "".join(parts).rstrip("\n")
    if output:
        output += "\n"
    return RenderedTemplate(text=output, lines=output.splitlines())
