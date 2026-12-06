from __future__ import annotations

import shutil
from pathlib import Path

import pytest

from docstate.config import load_config
from docstate.errors import DocstateError

from conftest import FIXTURES


def test_loads_basic_config(copy_fixture):
    root = copy_fixture("basic")
    config = load_config(root / "docstate.toml")
    assert config.dialect == "scalar-v1"
    assert config.blocks[0].id == "status-summary"
    assert config.blocks[0].file_rel == "docs/status.md"
    assert [p.relative_to(root).as_posix() for p in config.check_files] == [
        "README.md",
        "docs/guide.md",
        "docs/status.md",
    ]


def test_rejects_unknown_dialect(copy_fixture):
    root = copy_fixture("basic")
    config_path = root / "docstate.toml"
    config_path.write_text(
        config_path.read_text(encoding="utf-8").replace("scalar-v1", "scalar-v9"),
        encoding="utf-8",
    )
    with pytest.raises(DocstateError) as error:
        load_config(config_path)
    assert error.value.code == "CFG_DIALECT"


def test_allows_fact_outside_base(copy_fixture, tmp_path):
    root = copy_fixture("basic")
    outside = tmp_path / "outside.json"
    shutil.copyfile(root / "facts" / "status.json", outside)
    config_path = root / "docstate.toml"
    config_path.write_text(
        config_path.read_text(encoding="utf-8").replace("facts/status.json", "../outside.json"),
        encoding="utf-8",
    )
    config = load_config(config_path)
    assert config.facts["status"].path == outside.resolve()


def test_rejects_block_outside_base(copy_fixture, tmp_path):
    root = copy_fixture("basic")
    outside = tmp_path / "outside.md"
    outside.write_text("# outside\n", encoding="utf-8")
    config_path = root / "docstate.toml"
    config_path.write_text(
        config_path.read_text(encoding="utf-8").replace('file = "docs/status.md"', 'file = "../outside.md"'),
        encoding="utf-8",
    )
    with pytest.raises(DocstateError) as error:
        load_config(config_path)
    assert error.value.code == "CFG_PATH"


def test_rejects_unknown_key(copy_fixture):
    root = copy_fixture("basic")
    config_path = root / "docstate.toml"
    config_path.write_text(
        config_path.read_text(encoding="utf-8") + "\nunknown = true\n",
        encoding="utf-8",
    )
    with pytest.raises(DocstateError) as error:
        load_config(config_path)
    assert error.value.code == "CFG_SCHEMA"


def test_rejects_symlinked_fact(copy_fixture, tmp_path):
    root = copy_fixture("basic")
    outside = tmp_path / "outside.json"
    shutil.copyfile(root / "facts" / "status.json", outside)
    fact = root / "facts" / "status.json"
    fact.unlink()
    fact.symlink_to(outside)
    with pytest.raises(DocstateError) as error:
        load_config(root / "docstate.toml")
    assert error.value.code == "CFG_PATH"



def test_frontmatter_exclude_filters_matched_files(tmp_path):
    (tmp_path / "docs").mkdir()
    (tmp_path / "docs" / "keep.md").write_text("---\nstatus: draft\n---\n", encoding="utf-8")
    (tmp_path / "docs" / "skip.md").write_text("# no status\n", encoding="utf-8")
    (tmp_path / "README.md").write_text("# readme\n", encoding="utf-8")
    config_path = tmp_path / "docstate.toml"
    config_path.write_text(
        'version = 1\ndialect = "scalar-v1"\n\n[check.frontmatter]\n'
        'files = ["**/*.md"]\nexclude = ["docs/skip.md", "README.md"]\nrequire = ["status"]\n',
        encoding="utf-8",
    )
    config = load_config(config_path)
    assert config.frontmatter is not None
    assert [p.relative_to(tmp_path).as_posix() for p in config.frontmatter.files] == ["docs/keep.md"]


def test_frontmatter_exclude_rejects_parent_paths(tmp_path):
    (tmp_path / "doc.md").write_text("---\nstatus: draft\n---\n", encoding="utf-8")
    config_path = tmp_path / "docstate.toml"
    config_path.write_text(
        'version = 1\ndialect = "scalar-v1"\n\n[check.frontmatter]\n'
        'files = ["*.md"]\nexclude = ["../outside.md"]\nrequire = ["status"]\n',
        encoding="utf-8",
    )
    with pytest.raises(DocstateError) as error:
        load_config(config_path)
    assert error.value.code == "CFG_PATH"


def test_freshness_requires_exactly_one_of_doc_or_docs(tmp_path):
    (tmp_path / "README.md").write_text("---\nlast_reviewed: 2026-12-06\n---\n", encoding="utf-8")
    config_path = tmp_path / "docstate.toml"
    config_path.write_text(
        'version = 1\ndialect = "scalar-v1"\n\n[[check.freshness]]\n'
        'doc = "README.md"\ndocs = ["README.md"]\nfield = "last_reviewed"\nchangelog = "README.md"\n',
        encoding="utf-8",
    )
    with pytest.raises(DocstateError) as error:
        load_config(config_path)
    assert error.value.code == "CFG_SCHEMA"
