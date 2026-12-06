from __future__ import annotations

import pytest

from docstate.errors import DocstateError
from docstate.scan import parse_markers


def test_fenced_and_frontmatter_markers_are_ignored():
    text = """---
example: <!-- BEGIN GENERATED: frontmatter -->
---
# Status

```markdown
<!-- BEGIN GENERATED: fenced -->
SHOULD_NOT_RUN
<!-- END GENERATED: fenced -->
```

<!-- BEGIN GENERATED: real -->
old
<!-- END GENERATED: real -->
"""
    spans = parse_markers(text, "docs/status.md")
    assert [span.id for span in spans] == ["real"]
    assert spans[0].content_lines == ["old"]


def test_unpaired_marker_is_error():
    with pytest.raises(DocstateError) as error:
        parse_markers("<!-- BEGIN GENERATED: x -->\nold\n", "docs/status.md")
    assert error.value.code == "MARKER_UNPAIRED"


def test_nested_and_duplicate_markers_are_errors():
    with pytest.raises(DocstateError) as error:
        parse_markers(
            "<!-- BEGIN GENERATED: x -->\n<!-- BEGIN GENERATED: y -->\n<!-- END GENERATED: y -->\n<!-- END GENERATED: x -->\n",
            "docs/status.md",
        )
    assert error.value.code == "MARKER_NESTED"

    with pytest.raises(DocstateError) as error:
        parse_markers(
            "<!-- BEGIN GENERATED: x -->\n<!-- END GENERATED: x -->\n<!-- BEGIN GENERATED: x -->\n<!-- END GENERATED: x -->\n",
            "docs/status.md",
        )
    assert error.value.code == "MARKER_DUPLICATE"

