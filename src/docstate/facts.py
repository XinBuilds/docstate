from __future__ import annotations

import json
from pathlib import Path

from .config import Config, Fact
from .errors import fail


class _DuplicateKey(ValueError):
    def __init__(self, key: str) -> None:
        super().__init__(key)
        self.key = key


def _pairs(pairs: list[tuple[str, object]]) -> dict:
    result: dict = {}
    for key, value in pairs:
        if key in result:
            raise _DuplicateKey(key)
        result[key] = value
    return result


def _reject_constant(value: str) -> None:
    raise ValueError(f"non-finite number: {value}")


def load_fact(fact: Fact) -> dict:
    try:
        raw = fact.path.read_bytes()
    except OSError as exc:
        fail("FACTS_READ", f"cannot read facts: {exc}", path=str(fact.path))
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError as exc:
        fail("FACTS_ENCODING", f"facts file is not UTF-8: {exc}", path=str(fact.path))
    try:
        data = json.loads(
            text,
            object_pairs_hook=_pairs,
            parse_constant=_reject_constant,
        )
    except _DuplicateKey as exc:
        fail("FACTS_DUPLICATE_KEY", f"duplicate JSON key: {exc.key}", path=str(fact.path))
    except (json.JSONDecodeError, ValueError) as exc:
        fail("FACTS_JSON", str(exc), path=str(fact.path))
    if not isinstance(data, dict):
        fail("FACTS_TYPE", "facts JSON must be an object at the top level", path=str(fact.path))
    return data


def load_all_facts(config: Config) -> dict[str, dict]:
    return {fact_id: load_fact(fact) for fact_id, fact in config.facts.items()}

