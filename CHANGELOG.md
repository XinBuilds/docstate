# Changelog

## Unreleased

- Add a language table to the top of `README.md` and the four translated READMEs, so GitHub shows the available languages immediately. This change is not in the 0.3.1 PyPI metadata.

## 0.3.1 - 2026-12-07

- Rewrite the PyPI long description around the problem, a 60-second example, and the checks added in 0.3.0. Install and pre-commit examples now use the current release.
- Add translated READMEs for Simplified Chinese, Traditional Chinese, Japanese, and Korean. `README.md` stays the PyPI description and links to the other versions.
- Use absolute GitHub links in the long description so links work on PyPI.
- No runtime or behavior changes.

## 0.3.0 - 2026-12-07

- Add `docstate doctor`: per-check coverage, distinct file count, finding counts, and a warning for rules that match zero files. `--json` returns `coverage`, `checks`, and `zero_coverage`.
- Add `[[check.required]]`: required text patterns per file set. An item passes when any `any` pattern matches or every `all` pattern matches.
- Add `[[check.key_scope]]`: a frontmatter key is only allowed in files matching `allow`.
- Add `[[check.references]]`: resolve every path pointer in a guardrails `registry.json` (`facts[].paths`, `facts[].truth`, `facts[].copies`, `contracts[].schema`) against `repo` / `external` / `vault` roots.
- Add `[[check.frontmatter_types]]`: classify documents with a `doc-types.json` glob registry and validate each type against `<type>.json` (required, requireOneOf, deprecated, unknown keys, enums with aliases, date fields).
- Add `[[check.catalog]]`: compare an index page with a directory tree — registered rows, stale rows, duplicate slugs, missing entries, todo entries, and README title drift.
- Add `.pre-commit-hooks.yaml` so `pre-commit` can run `docstate check --strict` with one `repo:` entry.
- `--json` `coverage` now includes the new checks (`required`, `key_scope`, `references`, `frontmatter_types`, `catalog_rows`).

## 0.2.7 - 2026-12-06

- `check --json`: `files` now counts distinct documents examined across all configured checks, not only files containing generated blocks. Add `coverage` with per-check counts (`blocks`, `frontmatter`, `freshness`, `anchors`, `forbidden`) so frontmatter-only configs no longer report `files: 0`.
- Add a `Roadmap` section to the README: conditional blocks, Windows support, changed-files scope, and other candidates with their activation triggers.
- Run the test suite on `windows-latest`; all three Python versions pass, so Windows is now part of the supported matrix and a red run blocks the release.

## 0.2.6 - 2026-12-06

- Add `missing_changelog = "warn" | "error" | "ignore"` to `[[check.freshness]]` (default `warn`). It applies when the changelog file is missing or has no dated heading.
- Stale dates, missing date fields, and invalid date formats stay errors. "Cannot compare" is visible without failing `--strict`; "document is behind" still fails.

## 0.2.5 - 2026-12-06

- Add `docs` to `[[check.freshness]]`: one rule can cover many documents. The `changelog` path is resolved relative to each document's directory, and a missing changelog is a finding.
- `doc` and `docs` are mutually exclusive; `exclude` is allowed with `docs`.
- Used by the vault's third parallel cell: `check-status-lag.mjs` and the docstate freshness rule must report the same stale / missing-changelog document sets.

## 0.2.4 - 2026-12-06

- Add `exclude` to `[check.frontmatter]`. Matched files are removed before any frontmatter check, the same way `[[check.forbidden]].exclude` works.
- The vault uses it for the second parallel cell: `check-doc-status.mjs` and the docstate frontmatter rule must report the same missing-status, illegal-status, and BOM document sets.

## 0.2.3 - 2026-12-06

- Add `docstate check --json`: files, blocks, error/warning counts, and every finding with severity/kind/path/line/field/message.
- `--strict` still exits 1 only when an error-severity finding exists; warnings remain report-only.
- Published 0.2.3 to PyPI; `pipx install docstate` now works.

## 0.2.2 - 2026-12-06

- Add `[[check.anchors]]`: document commit anchors must match a configured external repository and path set, with a behind count on mismatch.
- Add `[[check.forbidden]]`: forbidden status phrases are reported outside an allow list.
- Both rules support `severity = "warn" | "error"` for staged migration.

## 0.2.1 - 2026-12-06

- Add `[check.frontmatter]`: status vocabulary, required fields, BOM reporting, owner `project_stage` consistency, and a git-based status-review check.
- Add `[[check.freshness]]`: a date field must not be older than the newest dated heading in a configured changelog.
- `--strict` now fails only on error-severity findings; warnings print but exit 0.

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
