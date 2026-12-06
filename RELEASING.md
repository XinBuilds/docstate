# Releasing and keeping local and GitHub in sync

The local checkout is the only place you edit. GitHub is the published copy.

- Source, tests, and docs travel through commits and pushes.
- Wheels and sdists never enter git. They are built locally and attached to a GitHub Release.
- A release is a commit on `main`, an annotated tag `vX.Y.Z`, and a Release that carries the built artifacts.

## What lives where

| Content | Location | How it syncs |
| --- | --- | --- |
| Source, tests, README | local `main` → GitHub `main` | `git commit` + `git push` |
| Version | `src/docstate/__init__.py` (`__version__`) | committed with source; `pyproject.toml` reads it dynamically |
| Changelog | `CHANGELOG.md` | committed with source |
| wheel / sdist | local `dist/`, gitignored | uploaded as Release assets |
| Release tag | git tag `vX.Y.Z` | `git push origin vX.Y.Z` |

Do not edit files through the GitHub web UI. That is the most common way to make the two copies diverge.

## Daily sync

```sh
cd ~/Projects/docstate
git pull --ff-only        # stop if this fails; it means the branches diverged
git fetch --tags          # tags are not fetched by a plain pull

# work, then:
uv run --with pytest pytest -q
git add -A
git commit -m "fix: ..."
git push
git status -sb            # expect "## main...origin/main" with no ahead/behind
```

If `git pull --ff-only` fails, inspect before doing anything else:

```sh
git log --oneline --graph --all -10
```

Do not merge, rebase, or force-push just to make the error disappear.

## Release checklist

Use `X.Y.Z` below; the current release is `0.2.7`.

1. Sync: `git pull --ff-only && git fetch --tags`.
2. Bump `__version__ = "X.Y.Z"` in `src/docstate/__init__.py`. This is the only version literal; `pyproject.toml` reads it.
3. Add a `## X.Y.Z - YYYY-MM-DD` section at the top of `CHANGELOG.md`.
4. Run the tests and build:

   ```sh
   uv run --with pytest pytest -q
   uv build
   ```

5. Smoke-test the wheel in a clean environment:

   ```sh
   tmp=$(mktemp -d)
   python3 -m venv "$tmp/venv"
   "$tmp/venv/bin/pip" install --no-index dist/docstate-X.Y.Z-py3-none-any.whl
   "$tmp/venv/bin/docstate" --version
   cp -R examples/basic "$tmp/proj"
   "$tmp/venv/bin/docstate" check --config "$tmp/proj/docstate.toml" --strict
   ```

6. Commit and push the release commit:

   ```sh
   git add -A
   git commit -m "chore: release X.Y.Z"
   git push
   ```

7. Create and push an annotated tag:

   ```sh
   git tag -a vX.Y.Z -m "vX.Y.Z"
   git push origin vX.Y.Z
   ```

8. Create the Release with both artifacts and notes from the changelog:

   ```sh
   sed -n '/^## X.Y.Z/,$p' CHANGELOG.md | sed '1d' > /tmp/docstate-release-notes.md
   gh release create vX.Y.Z \
     dist/docstate-X.Y.Z-py3-none-any.whl \
     dist/docstate-X.Y.Z.tar.gz \
     --title vX.Y.Z --notes-file /tmp/docstate-release-notes.md
   ```

9. Confirm CI on the pushed commit and the Release page:

   ```sh
   gh run list --limit 3
   gh release view vX.Y.Z
   ```

10. Publish to PyPI (first release: 0.2.3):

   ```sh
   UV_PUBLISH_TOKEN="$(awk -F' *= *' '/^password/ {print $2; exit}' ~/.pypirc)" uv publish dist/docstate-X.Y.Z-py3-none-any.whl dist/docstate-X.Y.Z.tar.gz
   ```

   The token lives in `~/.pypirc` with mode 600 and username `__token__`. Never echo it. Verify with a clean install:

   ```sh
   python3 -m venv /tmp/docstate-pypi-check
   /tmp/docstate-pypi-check/bin/pip install docstate==X.Y.Z
   /tmp/docstate-pypi-check/bin/docstate --version
   ```

## Sync gotchas

- **Tags do not follow `git pull`.** GitHub-created tags stay remote until you run `git fetch --tags`. The `v0.1.0` tag was created by `gh release create` and had to be fetched locally afterwards.
- **Build output is not source.** `dist/` is gitignored on purpose; a fresh clone rebuilds it. Publishing means uploading it to a Release.
- **`gh` auth is separate from git auth.** `git push` uses the system credential helper. `gh release` and `gh run` need `gh auth login -h github.com` once, or a temporary `GH_TOKEN`.
- **One version literal.** If you bump `pyproject.toml` by hand you will create a second source of truth. Bump `src/docstate/__init__.py` only.

## If a release is wrong

Do not move or delete a published tag; consumers may already use it. Fix the problem, bump the patch version, and publish a new release. Note the bad release in `CHANGELOG.md`.

## What CI checks

`.github/workflows/test.yml` runs tests on Python 3.11, 3.12, and 3.13 (Ubuntu), builds the wheel and sdist, installs the wheel, runs `docstate --version`, and runs `check --strict` against `examples/basic`. A red run on the release commit blocks the release. The `windows-latest` jobs are a probe: they report results but do not block, and Windows is not claimed as supported until they pass.
