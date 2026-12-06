from __future__ import annotations

import pytest

from docstate.errors import DocstateError
from docstate.template import render_template


def test_renders_scalars_and_format():
    rendered = render_template(
        "run={{ status.runs }}\nrate={{ status.rate : .4f }}\nok={{ status.ok }}\n",
        {"status": {"runs": 28, "rate": 0.1071, "ok": True}},
        "templates/status.md",
    )
    assert rendered.lines == ["run=28", "rate=0.1071", "ok=true"]
    assert rendered.text.endswith("\n")


def test_missing_value_is_error():
    with pytest.raises(DocstateError) as error:
        render_template("{{ status.nope }}", {"status": {}}, "templates/status.md")
    assert error.value.code == "VALUE_MISSING"


def test_null_and_container_are_errors():
    with pytest.raises(DocstateError) as error:
        render_template("{{ status.none }}", {"status": {"none": None}}, "templates/status.md")
    assert error.value.code == "VALUE_NULL"
    with pytest.raises(DocstateError) as error:
        render_template("{{ status.rows }}", {"status": {"rows": [1]}}, "templates/status.md")
    assert error.value.code == "VALUE_NOT_SCALAR"


def test_unmatched_braces_are_error():
    with pytest.raises(DocstateError) as error:
        render_template("{{ status.runs", {"status": {"runs": 1}}, "templates/status.md")
    assert error.value.code == "TPL_PLACEHOLDER"

