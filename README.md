# docstate

Generate Markdown blocks from JSON facts, and fail when the document drifts from them.

[![test](https://github.com/XinBuilds/docstate/actions/workflows/test.yml/badge.svg)](https://github.com/XinBuilds/docstate/actions/workflows/test.yml)
[![PyPI](https://img.shields.io/pypi/v/docstate.svg)](https://pypi.org/project/docstate/)

`docstate` rewrites the content between two HTML comment markers in your Markdown with values rendered from a JSON file. A second command compares the two and exits non-zero on drift, so stale facts fail CI instead of quietly misleading readers.

- No runtime dependencies: Python 3.11+ standard library only.
- Declarative: templates are plain Markdown files and configuration is TOML. No code lives inside documents.
- Config-scoped: every check runs only on the paths matched by `docstate.toml`. One config can cover a tree of projects; files outside those globs are not checked.
- Atomic: `render` validates every target file first and writes nothing if a marker is missing, duplicated, unpaired, or a JSON/template error is found.
- Table rows: `scalar-v2` repeats a template body for each item in a JSON array.
- Frontmatter: validate `status` values, owner `project_stage`, and content changes that skipped a status review.
- Anchors: commit SHAs written in documents must match a configured external repository; live status phrases stay in owner documents.
- Markdown-aware: markers inside fenced code blocks and YAML frontmatter are ignored.
- Focused: it checks generated-block equality and inline relative file links. It is not a link checker, a prose linter, or a JSON validator.

## Install

Install from PyPI:

```sh
pipx install docstate
```

Pin a version:

```sh
pipx install docstate==0.2.6
```

Or install from the GitHub tag / release:

```sh
pipx install "git+https://github.com/XinBuilds/docstate.git@v0.2.6"
pip install https://github.com/XinBuilds/docstate/releases/download/v0.2.6/docstate-0.2.6-py3-none-any.whl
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
- run: pipx install docstate==0.2.6
- run: docstate check --config docstate.toml --strict
```

## Configuration

`docstate.toml`:

| Key | Meaning |
| --- | --- |
| `version` | Config format version. Must be `1`. |
| `dialect` | Template dialect: `scalar-v1` or `scalar-v2`. |
| `[[facts]]` | `id` (identifier) and `path` (JSON file). Paths are relative to the config file; fact files may live outside the config directory and are read-only. |
| `[[blocks]]` | `id`, `file` (Markdown document), `facts` (facts id), `template` (Markdown template). |
| `[check]` | `files`: glob patterns for relative-link checking. `exclude`: glob patterns to skip. Defaults to the block documents when `files` is omitted. |
| `[check.frontmatter]` | Status vocabulary, required fields, BOM, and status-review rules for one file set. |
| `[[check.freshness]]` | A date field must not be older than the newest dated heading in a changelog. |
| `[[check.anchors]]` | A commit anchor in the document must match an external repository. |
| `[[check.forbidden]]` | Status phrases are reported outside an allow list. |
| `[[check.required]]` | Required text patterns per document. Each item passes when any `any` pattern matches, or when every `all` pattern matches. |
| `[[check.key_scope]]` | A frontmatter key is only allowed in files matching `allow`. |
| `[[check.references]]` | Every path pointer in a guardrails `registry.json` must resolve, using `repo` / `external` / `vault` roots. |
| `[[check.frontmatter_types]]` | Classify documents by a `doc-types.json` glob registry and validate each type with `<type>.json` (required, optional, deprecated, enums, date fields). |
| `[[check.catalog]]` | An index page and its directory tree must agree: rows, todo entries, duplicate slugs, and README titles. |

Identifiers match `[A-Za-z0-9][A-Za-z0-9_-]{0,63}`. Paths must be relative and must not escape the config directory, except fact paths, which may point to a read-only JSON file elsewhere. `facts` must end in `.json`; `file` and `template` must end in `.md`. Symlinks are rejected.

### Coverage report

`docstate doctor --config docstate.toml` prints how many files each configured check covers and warns when a rule matches zero files, which usually means a broken glob. `--json` returns the same report with `coverage`, per-rule `checks`, and `zero_coverage`.

### pre-commit

```yaml
repos:
  - repo: https://github.com/XinBuilds/docstate
    rev: v0.3.0
    hooks:
      - id: docstate
```

The hook runs `docstate check --strict` from the repository root and ignores the file list, because docstate reads its own config.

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
| `1` | `check --strict` found an error-severity finding: drift, a broken relative link, an invalid status, a stage mismatch, or a stale date. Warnings do not fail strict mode. |
| `2` | Bad config, unreadable or invalid JSON, unpaired/duplicate/nested markers, template or write error. No files are written. |

For automation, `docstate check --json` prints one JSON object instead of text:

```json
{
  "files": 340,
  "blocks": 2,
  "coverage": {"blocks": 2, "frontmatter": 336, "freshness": 58},
  "counts": {"error": 0, "warning": 2},
  "findings": [
    {
      "severity": "warning",
      "kind": "anchor",
      "path": "README.md",
      "line": 12,
      "field": "external HEAD",
      "message": "anchor abc1234 does not match HEAD def5678 (behind 1)",
      "block_id": "",
      "expected": "",
      "actual": "",
      "target": ""
    }
  ]
}
```

`files` counts distinct documents examined across every configured check. `blocks` counts generated blocks compared. `coverage` breaks the same work down per check; only checks present in the config appear. A config that uses only `frontmatter` or `freshness` reports `"blocks": 0` but a non-zero `files` and `frontmatter` / `freshness` count.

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

Findings are printed as `path:line: error[kind:field]: message` or `warning[...]`. Fatal project errors (exit 2) keep the error-code table above.

## Frontmatter and freshness checks

`check` can also read flat YAML frontmatter. The parser reads scalar `key: value` lines; lists and nested mappings are ignored, and no YAML package is required.

```toml
[check.frontmatter]
files = ["docs/**/*.md"]
exclude = ["docs/research/**", "docs/README.md"]
require = ["status", "last_reviewed"]
status_field = "status"
status_values = ["draft", "review", "decided", "implemented", "superseded", "archived"]
updated_field = "updated"
bom = "warn"              # ignore | warn | error
status_review = "warn"    # off | warn | error

[[check.frontmatter.owners]]
owner = "docs/README.md"
field = "project_stage"
applies_to = ["docs/**/*.md"]

[[check.freshness]]
doc = "docs/README.md"
field = "last_reviewed"
changelog = "docs/CHANGELOG.md"

[[check.freshness]]
docs = ["projects/*/README.md"]
exclude = ["projects/legacy/**"]
field = "last_reviewed"
changelog = "development/CHANGELOG.md"
missing_changelog = "warn"   # ignore | warn | error
```

Rules:

- `exclude` removes matched files before any frontmatter check runs. Use it for directories or files that are not required to carry the metadata.
- `require` fields must exist and be non-empty. `status_values`, when set, rejects other values.
- `bom` reports a UTF-8 BOM; `warn` is the default, `ignore` disables it.
- An owner declares the authoritative value of a field (for example `project_stage`). Other matched documents may omit the field, but if they set it, the value must match the owner.
- `status_review` uses git. If the working tree changed a file, it compares the file with `HEAD`; otherwise it compares `HEAD` with `HEAD~1`. If the body changed but both the status field and `updated` stayed the same, it reports `status` (warning by default). If the status changed but `updated` did not, it reports an error.
- `[[check.freshness]]` reports when a date field is older than the newest dated heading in a changelog, or when the field is missing, malformed, or has no changelog. With `docs`, `changelog` is resolved relative to each document's directory and `exclude` filters the matched documents.
- `missing_changelog` sets the severity for a missing file or a changelog with no dated heading (default `warn`; `ignore` drops it). Stale dates and missing or invalid date fields always stay errors.
- `status_review = "off"` avoids git entirely. When enabled, the directory must be a git repository; untracked files are skipped.

This is a discipline check, not a semantic verdict. It cannot decide that `status: draft` should have become `decided`; it can only prove the field was not reviewed, is outside the vocabulary, or disagrees with its owner. The status check looks at the working tree or the latest commit, not the whole history.

## Commit anchors and forbidden phrases

```toml
[[check.anchors]]
files = ["README.md", "docs/status.md"]
repo = "../external-repo"
paths = ["projects/example"]
pattern = 'external HEAD[＝=]\s*`?([0-9a-f]{7,40})`?'
require = true
severity = "error"      # warn | error

[[check.forbidden]]
files = ["docs/**/*.md"]
patterns = ["下一步[＝:：]", "待拍板", "当前状态[＝:：]"]
allow = ["docs/STATUS.md"]
severity = "warn"
```

- `[check.anchors]` reads the configured regular expression from each file. The default pattern captures the SHA in `external HEAD=<sha>`. The last anchor must match the latest commit of `repo` limited to `paths`; short and full SHAs both work. A mismatch reports how many commits behind the anchor is. `require = false` allows files without an anchor.
- `[check.forbidden]` reports the first matching phrase on each line outside the `allow` files. Patterns are regular expressions.
- Both rules accept `severity = "warn" | "error"`. Use `warn` while migrating a project, then switch to `error` when the baseline is clean.
- `[check.anchors]` needs the `git` binary and a readable repository. `repo` and `paths` are resolved like fact paths; `repo` may live outside the config directory.

## Limits

- Link checking covers inline relative file links (`[text](path)`, `![alt](path)`) only. Reference-style links, HTML links, wikilinks, anchors, absolute paths, and external URLs are not checked. Run a separate [`lychee`](https://lychee.cli.rs/) pass for those.
- `check` never touches the network.
- Prose rules are out of scope. Run [`Vale`](https://vale.sh/) separately. `templates/vale.ini` and `templates/pre-commit.yaml` are starting points; copy them into your repository and install Vale or pre-commit yourself.
- `scalar-v2` supports `for` only. `if`, indexing, expressions, and function calls are not implemented; templates never execute code.
- Generated blocks contain no timestamps. Use your VCS commit time when you need one.
- There is no lock file or concurrent-render protection. Do not run `render` against the same tree in parallel.
- `docstate` guarantees that Markdown equals JSON. It does not check that JSON equals reality.
- Windows is covered by the CI matrix (`windows-latest`, Python 3.11–3.13); macOS and Linux run on `ubuntu-latest`. Paths and line endings on real Windows repositories are still the most likely place for a portability bug, so reports are welcome.

## Roadmap

Work is gated on real use rather than a release calendar. A capability moves into implementation when a concrete template or CI setup needs it; see [Limits](#limits) for what is deliberately out of scope.

| Area | Status | Trigger to start |
| --- | --- | --- |
| Windows support | Done | CI passes on `windows-latest` for Python 3.11–3.13 (2026-12-06) |
| Config doctor (`docstate doctor`) | Done (0.3.0) | Reports per-check coverage and zero-match rules |
| pre-commit hook definition | Done (0.3.0) | `.pre-commit-hooks.yaml` ships with the package |
| `status_review --since <ref>` | Waiting | A PR flow needs a base ref other than `HEAD~1` |
| Reference and catalog rules | Done (0.3.0) | `[[check.references]]`, `[[check.catalog]]`, `[[check.required]]`, `[[check.key_scope]]`, `[[check.frontmatter_types]]` |
| Conditional blocks (`if`) | Waiting | A real template must show a section only when a value exists |
| More template syntax (nested loops, filters, indexing) | Not planned | Repeated hand-written Markdown that `for` cannot express |
| Changed-files scope (`check --changed`) | Not planned | A full check becomes slow enough to hurt pre-commit |
| Concurrent-render protection (lock file) | Not planned | Two writers run against the same tree |
| External-link, anchor, and wikilink checks | Out of scope | Use lychee or your wiki's own linter |
| GitHub Action / SARIF annotations | Waiting | An external CI user needs inline annotations |
| Block discovery (`scan`) / adoption helper (`init`) | Not planned | A second project needs generated blocks and finding repeated facts by hand is the cost |
| Validating the JSON producer | Out of scope | Test the script that produces the JSON |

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
