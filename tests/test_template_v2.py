from __future__ import annotations

import pytest

from docstate.errors import DocstateError
from docstate.template import render_template

PATH = "templates/table.md"


def render(text: str, data: dict, dialect: str = "scalar-v2"):
    return render_template(text, data, PATH, dialect=dialect)


def code_for(text: str, data: dict, dialect: str = "scalar-v2") -> str:
    with pytest.raises(DocstateError) as error:
        render(text, data, dialect)
    return error.value.code


def test_renders_one_row_per_item():
    data = {
        "judgments": [
            {"name": "美国紧缩预期见顶", "state": "未转向"},
            {"name": "S&P 500 集中度风险", "state": "稳定"},
        ]
    }
    text = (
        "| 判断 | 状态 |\n"
        "|---|---|\n"
        "{% for j in judgments %}\n"
        "| {{ j.name }} | {{ j.state }} |\n"
        "{% endfor %}\n"
    )
    rendered = render(text, data)
    assert rendered.lines == [
        "| 判断 | 状态 |",
        "|---|---|",
        "| 美国紧缩预期见顶 | 未转向 |",
        "| S&P 500 集中度风险 | 稳定 |",
    ]


def test_renders_scalar_items():
    rendered = render("{% for n in names %}\n- {{ n }}\n{% endfor %}", {"names": ["a", "b"]})
    assert rendered.lines == ["- a", "- b"]


def test_empty_list_outputs_no_rows():
    text = "head\n{% for n in names %}\n- {{ n }}\n{% endfor %}\ntail"
    assert render(text, {"names": []}).lines == ["head", "tail"]


def test_scalar_v1_rejects_loop_tags():
    text = "{% for n in names %}\n- {{ n }}\n{% endfor %}"
    assert code_for(text, {"names": ["a"]}, "scalar-v1") == "LOOP_UNSUPPORTED"


def test_loop_source_must_be_list():
    text = "{% for n in status.runs %}\n- {{ n }}\n{% endfor %}"
    assert code_for(text, {"status": {"runs": 3}}) == "LOOP_NOT_LIST"


def test_missing_endfor_is_unpaired():
    assert code_for("{% for n in names %}\n- {{ n }}", {"names": ["a"]}) == "LOOP_UNPAIRED"


def test_endfor_without_for_is_unpaired():
    assert code_for("- value\n{% endfor %}", {"names": ["a"]}) == "LOOP_UNPAIRED"


def test_nested_loop_is_rejected():
    text = (
        "{% for g in groups %}\n"
        "{% for n in g.names %}\n"
        "- {{ n }}\n"
        "{% endfor %}\n"
        "{% endfor %}"
    )
    data = {"groups": [{"names": ["a"]}]}
    assert code_for(text, data) == "LOOP_NESTED"


def test_inline_tag_is_syntax_error():
    text = "{% for n in names %}x{% endfor %}"
    assert code_for(text, {"names": ["a"]}) == "LOOP_SYNTAX"


def test_unknown_tag_is_syntax_error():
    assert code_for("{% if status.ok %}\nx\n{% endif %}", {"status": {"ok": True}}) == "LOOP_SYNTAX"
