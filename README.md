# docstate

Keep the facts in your Markdown generated from JSON, and fail the build when a copy drifts.

[![test](https://github.com/XinBuilds/docstate/actions/workflows/test.yml/badge.svg)](https://github.com/XinBuilds/docstate/actions/workflows/test.yml)
[![PyPI](https://img.shields.io/pypi/v/docstate.svg)](https://pypi.org/project/docstate/)

| Language | README |
|---|---|
| English | This page |
| 简体中文 | [README.zh-CN.md](https://github.com/XinBuilds/docstate/blob/main/README.zh-CN.md) |
| 繁體中文 | [README.zh-TW.md](https://github.com/XinBuilds/docstate/blob/main/README.zh-TW.md) |
| 日本語 | [README.ja.md](https://github.com/XinBuilds/docstate/blob/main/README.ja.md) |
| 한국어 | [README.ko.md](https://github.com/XinBuilds/docstate/blob/main/README.ko.md) |

A status page says 28 runs. The JSON file says 31. The page still looks current, so nobody notices. `docstate` renders the marked block from JSON and checks it in CI. When the two disagree, `check --strict` exits 1 and prints the file, line, expected value, and actual value.

- `render` rewrites only the content between `BEGIN GENERATED` and `END GENERATED`; every other byte stays the same.
- `check` compares generated blocks with JSON and runs the rules enabled in `docstate.toml`.
- `doctor` shows how many files each rule covers and warns when a rule matches zero files.
- Python 3.11+ and the standard library. No runtime dependencies.

## When to use it

Use `docstate` when a script already produces the JSON and people still edit the Markdown around it. Typical cases are a project README, a status page, and a design note that repeat the same numbers.

Skip it when the whole page is generated end to end, or when you only need link checking or prose linting.

## Install

```sh
pipx install docstate
```

Use `pip install docstate` inside an existing environment.

## 60-second example

```sh
git clone https://github.com/XinBuilds/docstate.git
cd docstate
cp -r examples/basic /tmp/docstate-demo
cd /tmp/docstate-demo

docstate check --config docstate.toml --strict
# exit 0: the block matches facts/status.json

# change "runs" in facts/status.json from 28 to 31
docstate check --config docstate.toml --strict
# exit 1: prints docs/status.md with expected 31 and actual 28

docstate render --config docstate.toml
docstate check --config docstate.toml --strict
# exit 0
```

The example has four moving parts:

```
facts/status.json       values from your own script
templates/status.md     Markdown with {{ status.runs }} placeholders
docs/status.md          the document with a marked block
docstate.toml           maps block -> fact file + template
```

The document keeps a pair of comments around the generated region:

```markdown
<!-- BEGIN GENERATED: status-summary -->
- Runs: 28
- Intervened: 3
<!-- END GENERATED: status-summary -->
```

`render` replaces only those lines. The comments do not show up in rendered Markdown.

## Configuration

A minimal `docstate.toml`:

```toml
version = 1
dialect = "scalar-v1"

[[facts]]
id = "status"
path = "facts/status.json"

[[blocks]]
id = "status-summary"
file = "docs/status.md"
facts = "status"
template = "templates/status.md"
```

Paths are relative to the config file. Fact files may live outside the config directory and are read-only. `file` and `template` must be `.md`; `facts` must be `.json`. Symlinks are rejected.

`scalar-v2` adds a line-oriented loop for table rows:

```markdown
| Check | Status |
|---|---|
{% for item in checks %}
| {{ item.name }} | {{ item.status }} |
{% endfor %}
```

Loop tags must occupy whole lines. The loop source must be a JSON array. `if`, nested loops, indexing, expressions, and function calls are not implemented. Templates never execute code.

## What `check` can verify

All rules are scoped by the paths in `docstate.toml`. A rule that matches no files is a configuration bug; `doctor` reports it.

| Rule | What it catches |
|---|---|
| Generated blocks | Block content differs from the rendered template and JSON |
| Relative links | An inline link or image points to a missing file |
| Frontmatter | Missing fields, invalid `status`, owner `project_stage` mismatch, BOM, body changed without a status review |
| Freshness | A date field is older than the newest dated heading in a changelog |
| Commit anchors | `external HEAD=<sha>` does not match the configured repository and path |
| Forbidden phrases | A status phrase appears outside its allowlist |
| Required text | A document is missing one of the required patterns |
| Key scope | A frontmatter key appears in a file that is not allowed to use it |
| References | A path in a registry file does not resolve against `repo`, `external`, or `vault` roots |
| Frontmatter types | A document does not match the schema for its type |
| Catalog | An index page and its directory tree disagree |

`check --json` returns counts and every finding with severity, kind, path, line, field, and message. `doctor --json` returns per-rule coverage.

## Use in CI

```yaml
- run: pipx install docstate
- run: docstate check --config docstate.toml --strict
```

`--strict` exits 1 on error-severity findings. Warnings print but do not fail the build, which lets you migrate a rule in two steps: run as `warn`, clean the baseline, switch to `error`.

With pre-commit:

```yaml
repos:
  - repo: https://github.com/XinBuilds/docstate
    rev: v0.3.1
    hooks:
      - id: docstate
```

The hook runs `docstate check --strict` from the repository root. It ignores the file list because docstate reads its own config.

## Limits

- `check` never touches the network.
- Link checking covers inline relative file links only. Use [lychee](https://lychee.cli.rs/) for external links and anchors.
- Prose rules are out of scope. Use [Vale](https://vale.sh/) for wording and style.
- `docstate` proves that the document matches the JSON. It does not prove that the JSON matches reality. Test the script that produces the JSON.
- Generated blocks contain no timestamps. Use the commit time when you need one.
- `render` validates every target before writing, then replaces files atomically. There is no lock file; do not render the same tree in parallel.
- CI covers Ubuntu and Windows with Python 3.11–3.13. macOS is supported by the code but is not in the CI matrix. Path and line-ending bugs are still possible on real Windows repositories; reports are welcome.

## Documentation

- [Examples](https://github.com/XinBuilds/docstate/tree/main/examples)
- [Changelog](https://github.com/XinBuilds/docstate/blob/main/CHANGELOG.md)
- [Release process](https://github.com/XinBuilds/docstate/blob/main/RELEASING.md)
- [Issues](https://github.com/XinBuilds/docstate/issues)

## License

MIT. See [LICENSE](https://github.com/XinBuilds/docstate/blob/main/LICENSE).
