# Changelog

## 0.2.0 - 2026-12-06

- Reword the tagline: generated blocks from JSON facts, not "status numbers".
- Add `templates/vale.ini` and `templates/pre-commit.yaml` samples.
- Add `dialect = "scalar-v2"` with line-oriented `{% for item in array %}` / `{% endfor %}` loops. Loop tags must occupy whole lines; nesting, `if`, indexing, expressions, and function calls are rejected.
- Add `examples/table/` and a 10-row table fixture; `scalar-v1` rejects loop tags with `LOOP_UNSUPPORTED`.

## 0.1.0 - 2026-12-06

Initial public release.

- `docstate render` rewrites `BEGIN/END GENERATED` blocks from JSON facts, validates every target file first, and writes atomically.
- `docstate check` reports generated-block drift with `file:line` and checks inline relative file links. `--strict` exits 1 on findings.
- Stable error codes for config, facts, markers, templates, values, and file errors; exit 2 for any project error.
- `scalar-v1` template dialect with dotted lookups and Python format specifications.
- Markers inside fenced code blocks and YAML frontmatter are ignored.
- Runnable `examples/basic` project, used by the test suite.
- CI on Python 3.11, 3.12, and 3.13, plus a wheel/sdist build and install check.
