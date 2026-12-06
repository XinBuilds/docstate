from __future__ import annotations

import re
from dataclasses import dataclass, field

KEY_RE = re.compile(r"^([A-Za-z0-9_-]+):\s*(.*)$")


@dataclass(frozen=True)
class Frontmatter:
    fields: dict[str, str] = field(default_factory=dict)
    lines: dict[str, int] = field(default_factory=dict)
    body: str = ""
    has_frontmatter: bool = False
    bom: bool = False

    def value(self, key: str) -> str | None:
        return self.fields.get(key)

    def line(self, key: str) -> int:
        return self.lines.get(key, 1)


def parse_frontmatter(text: str) -> Frontmatter:
    """Parse a flat YAML frontmatter block without a YAML dependency.

    Only scalar `key: value` lines are read. Lists, nested mappings, and
    multi-line values are ignored; status, stage, and date fields are scalars.
    """

    bom = text.startswith("\ufeff")
    if bom:
        text = text[1:]
    lines = text.splitlines(keepends=True)
    if not lines or lines[0].strip() != "---":
        return Frontmatter(body=text, bom=bom)
    end = None
    for index in range(1, len(lines)):
        if lines[index].strip() in {"---", "..."}:
            end = index
            break
    if end is None:
        return Frontmatter(body=text, bom=bom)

    fields: dict[str, str] = {}
    numbers: dict[str, int] = {}
    for index in range(1, end):
        raw = lines[index].rstrip("\r\n")
        match = KEY_RE.match(raw)
        if not match:
            continue
        key, value = match.groups()
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
            value = value[1:-1]
        fields[key] = value
        numbers[key] = index + 1
    return Frontmatter(
        fields=fields,
        lines=numbers,
        body="".join(lines[end + 1 :]),
        has_frontmatter=True,
        bom=bom,
    )
