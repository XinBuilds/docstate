# docstate

Generate Markdown blocks from JSON facts, and fail when the document drifts from them.

[![test](https://github.com/XinBuilds/docstate/actions/workflows/test.yml/badge.svg)](https://github.com/XinBuilds/docstate/actions/workflows/test.yml)

`docstate` rewrites the content between two HTML comment markers in your Markdown with values rendered from a JSON file. A second command compares the two and exits non-zero on drift, so stale facts fail CI instead of quietly misleading readers.

- No runtime dependencies: Python 3.11+ standard library only.
- Declarative: templates are plain Markdown files and configuration is TOML. No code lives inside documents.
- Atomic: `render` validates every target file first and writes nothing if a marker is missing, duplicated, unpaired, or a JSON/template error is found.
- Table rows: `scalar-v2` repeats a template body for each item in a JSON array.
- Markdown-aware: markers inside fenced code blocks and YAML frontmatter are ignored.
- Focused: it checks generated-block equality and inline relative file links. It is not a link checker, a prose linter, or a JSON validator.

## Install

Not on PyPI yet. Install the v0.1.0 tag:

```sh
pipx install "git+https://github.com/XinBuilds/docstate.git@v0.1.0"
```

The v0.1.0 Release contains `scalar-v1` only. To use the `scalar-v2` loop, install from `main`:

```sh
pipx install "git+https://github.com/XinBuilds/docstate.git@main"
```

Or install a wheel from the v0.1.0 release:

```sh
pip install https://github.com/XinBuilds/docstate/releases/download/v0.1.0/docstate-0.1.0-py3-none-any.whl
```

Or install from a checkout:

```sh
git clone https://github.com/XinBuilds/docstate.git
pipx install ./docstate
```

Requires Python 3.11 or newer.

## Quickstart

```sh
cp -r examples/basic my-docs
cd my-docs

docstate check --config docstate.toml --strict   # exits 0: the block matches the JSON
```

Change a number in `facts/status.json` (for example `runs` from `28` to `31`) and run:

```sh
docstate check --config docstate.toml --strict   # exits 1 and prints file:line with expected/actual
docstate render --config docstate.toml           # rewrites only the marked block
docstate check --config docstate.toml --strict   # exits 0 again
```

The example project is:

```
examples/basic/
  docstate.toml              # facts, blocks, link-check globs
  facts/status.json          # values produced by your own script
  templates/status.md        # template for the generated block
  docs/status.md             # Markdown that contains the block
  docs/guide.md              # relative-link target
```

For array-driven tables, see `examples/table/`. It uses `dialect = "scalar-v2"` and a `{% for %}` loop.

## How it works

1. A JSON file holds the facts. Your own script produces it; `docstate` does not validate its calculations.
2. A Markdown template turns facts into block content with placeholders such as `{{ status.runs }}` or `{{ status.rate : .4f }}`.
3. `docstate.toml` maps each block to a document, a fact source, and a template.
4. The document contains the block markers:

```markdown
<!-- BEGIN GENERATED: status-summary -->
content here is replaced by render
<!-- END GENERATED: status-summary -->
```

`render` replaces only the lines between the markers and keeps everything else byte-for-byte. The markers are HTML comments, so they are invisible in rendered Markdown.

To make drift fail in CI, add two steps:

```yaml
- run: pipx install "git+https://github.com/XinBuilds/docstate.git@v0.1.0"
- run: docstate check --config docstate.toml --strict
```

## Configuration

`docstate.toml`:

| Key | Meaning |
| --- | --- |
| `version` | Config format version. Must be `1`. |
| `dialect` | Template dialect. The only supported value in v0.1 is `scalar-v1`. |
| `[[facts]]` | `id` (identifier) and `path` (JSON file). Paths are relative to the config file; fact files may live outside the config directory and are read-only. |
| `[[blocks]]` | `id`, `file` (Markdown document), `facts` (facts id), `template` (Markdown template). |
| `[check]` | `files`: glob patterns for relative-link checking. `exclude`: glob patterns to skip. Defaults to the block documents when `files` is omitted. |

Identifiers match `[A-Za-z0-9][A-Za-z0-9_-]{0,63}`. Paths must be relative and must not escape the config directory, except fact paths, which may point to a read-only JSON file elsewhere. `facts` must end in `.json`; `file` and `template` must end in `.md`. Symlinks are rejected.

## Templates

A template is a Markdown file with placeholders:

```markdown
- Runs: {{ status.runs }}
- Rate: {{ status.rate : .4f }}
```

- `{{ a.b.c }}` looks up nested keys in the facts object. Missing keys and null values are errors.
- `{{ key : spec }}` applies Python's format specification, so `{{ status.rate : .4f }}` renders `0.1071`.
- Booleans render as `true`/`false`. A scalar placeholder rejects lists and objects.
- Values are inserted verbatim. Escape HTML yourself when generating HTML documents.

`scalar-v2` adds a line-oriented loop:

```markdown
| 判断 | 状态 |
|---|---|
{% for j in judgments %}
| {{ j.name }} | {{ j.state }} |
{% endfor %}
```

- `{% for %}` and `{% endfor %}` must occupy whole lines. The tag lines are not emitted; the lines between them repeat once per array item.
- The loop source must be a JSON array. The loop variable joins the lookup scope, so `{{ j }}` reads the item itself and `{{ j.name }}` reads a field.
- Empty arrays emit no rows. Nested loops are rejected in v0.2; `endfor` without `for` is an error.
- `scalar-v1` rejects loop tags with `LOOP_UNSUPPORTED`. `if`, indexing, expressions, and function calls are not implemented.

## Exit codes

| Code | Meaning |
| --- | --- |
| `0` | No findings. A non-strict `check` also exits `0` when it reports findings. |
| `1` | `check --strict` found drift or a broken relative link. |
| `2` | Bad config, unreadable or invalid JSON, unpaired/duplicate/nested markers, template or write error. No files are written. |

## Error codes

Errors are printed as `path:line: error[CODE]: message` to stderr.

| Group | Codes |
| --- | --- |
| Config | `CFG_READ`, `CFG_PARSE`, `CFG_SCHEMA`, `CFG_VERSION`, `CFG_DIALECT`, `CFG_PATH` |
| Facts | `FACTS_READ`, `FACTS_ENCODING`, `FACTS_JSON`, `FACTS_DUPLICATE_KEY`, `FACTS_TYPE` |
| Markers | `MARKER_MISSING`, `MARKER_UNKNOWN`, `MARKER_DUPLICATE`, `MARKER_NESTED`, `MARKER_UNPAIRED` |
| Templates and values | `TPL_READ`, `TPL_PLACEHOLDER`, `VALUE_MISSING`, `VALUE_NULL`, `VALUE_NOT_SCALAR`, `FORMAT_INVALID` |
| Loops (`scalar-v2`) | `LOOP_UNSUPPORTED`, `LOOP_SYNTAX`, `LOOP_NOT_LIST`, `LOOP_UNPAIRED`, `LOOP_NESTED` |
| Files | `FILE_READ`, `FILE_ENCODING`, `FILE_SYMLINK`, `FILE_WRITE` |

## Limits in v0.1

- Link checking covers inline relative file links (`[text](path)`, `![alt](path)`) only. Reference-style links, HTML links, wikilinks, anchors, absolute paths, and external URLs are not checked. Run a separate [`lychee`](https://lychee.cli.rs/) pass for those.
- `check` never touches the network.
- Prose rules are out of scope. Run [`Vale`](https://vale.sh/) separately. `templates/vale.ini` and `templates/pre-commit.yaml` are starting points; copy them into your repository and install Vale or pre-commit yourself.
- `scalar-v2` supports `for` only. `if`, indexing, expressions, and function calls are not implemented; templates never execute code.
- Generated blocks contain no timestamps. Use your VCS commit time when you need one.
- There is no lock file or concurrent-render protection. Do not run `render` against the same tree in parallel.
- `docstate` guarantees that Markdown equals JSON. It does not check that JSON equals reality.
- Windows is untested; macOS and Linux are the supported v0.1 targets.

## Development

```sh
python -m venv .venv
. .venv/bin/activate
pip install -e ".[dev]"
pytest
```

Layout:

```
src/docstate/      cli.py, config.py, render.py, check.py, ...
tests/             unit and contract tests plus fixtures
examples/basic/    runnable example used by the test suite
examples/table/    scalar-v2 table-row example
templates/         config schema and optional linter samples
```

Releases: bump `__version__` in `src/docstate/__init__.py`, update `CHANGELOG.md`, then tag `vX.Y.Z`. See [RELEASING.md](RELEASING.md) for the full sync and release routine, and [CHANGELOG.md](CHANGELOG.md) for the history.

## License

MIT. See [LICENSE](LICENSE).
