from __future__ import annotations

import hashlib

import pytest

from docstate.config import load_config
from docstate.errors import DocstateError
from docstate.render import render_project


def _hash(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def test_render_is_idempotent(copy_fixture):
    root = copy_fixture("basic")
    config = load_config(root / "docstate.toml")
    first, blocks = render_project(config)
    assert blocks == 1
    assert [path.name for path in first] == ["status.md"]
    text = (root / "docs" / "status.md").read_text(encoding="utf-8")
    assert "- 真实 run：28" in text
    assert "- 介入率：0.1071" in text
    before = _hash(root / "docs" / "status.md")
    second, _ = render_project(config)
    assert second == []
    assert _hash(root / "docs" / "status.md") == before


def test_render_table_rows(copy_fixture):
    root = copy_fixture("table")
    config = load_config(root / "docstate.toml")
    changed, blocks = render_project(config)
    assert blocks == 1
    assert [path.name for path in changed] == ["status.md"]
    text = (root / "docs" / "status.md").read_text(encoding="utf-8")
    assert "| 美国紧缩预期见顶 | 未转向 |" in text
    assert "| TOPIX 结构 | 信息项 |" in text
    assert text.count("| 信息项 |") == 4
    second, _ = render_project(config)
    assert second == []


def test_bad_markers_do_not_write_any_file(copy_fixture):
    root = copy_fixture("bad-markers")
    config = load_config(root / "docstate.toml")
    status_before = _hash(root / "docs" / "status.md")
    other_before = _hash(root / "docs" / "other.md")
    with pytest.raises(DocstateError) as error:
        render_project(config)
    assert error.value.code == "MARKER_UNPAIRED"
    assert _hash(root / "docs" / "status.md") == status_before
    assert _hash(root / "docs" / "other.md") == other_before


def test_bad_json_does_not_write(copy_fixture):
    root = copy_fixture("bad-json")
    config = load_config(root / "docstate.toml")
    before = _hash(root / "docs" / "status.md")
    with pytest.raises(DocstateError) as error:
        render_project(config)
    assert error.value.code == "VALUE_MISSING"
    assert _hash(root / "docs" / "status.md") == before


def test_bom_and_crlf_are_preserved(copy_fixture):
    root = copy_fixture("basic")
    status = root / "docs" / "status.md"
    body = status.read_text(encoding="utf-8").replace("\n", "\r\n")
    status.write_bytes(b"\xef\xbb\xbf" + body.encode("utf-8"))
    config = load_config(root / "docstate.toml")
    render_project(config)
    raw = status.read_bytes()
    assert raw.startswith(b"\xef\xbb\xbf")
    assert b"\r\n" in raw
    assert b"\n" not in raw.replace(b"\r\n", b"")

