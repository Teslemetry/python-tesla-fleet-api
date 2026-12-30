---
name: release
description: Use when cutting a tesla-fleet-api release to PyPI - version bump, uv lock, merging the PR and watching release.yml.
---

# Release tesla-fleet-api

Merging a version-bump PR publishes it. On every push to `main`,
`.github/workflows/release.yml` checks whether the version in `pyproject.toml`
has a `vX.Y.Z` tag. If it has, the run stops there. If not, the run does the full
gate, publishes to PyPI by OIDC trusted publishing in the `pypi` environment,
then creates the tag and the GitHub Release.

The `pypi` environment has **no required reviewers**. Merging the version-bump
PR is the publish approval, and nothing can hold the upload back after it.

## Steps

1. Pick the new `X.Y.Z` (semver against the commits since the last `v*` tag).
2. Set the same version in both places:
   - `version` in `pyproject.toml`
   - `__version__` in `tesla_fleet_api/__init__.py`
3. Run `uv lock`. CI and the release gate run `uv sync --locked`, so a bump
   without the `uv.lock` change fails before merge.
4. Run the gate locally (the same steps as `release.yml`):
   ```bash
   uv sync --locked
   uv run ruff check tesla_fleet_api tests
   uv run pyright tesla_fleet_api
   uv run pytest tests -q
   uv build && uvx twine@7.0.0 check dist/*
   ```
5. Commit only those three files as `Bump version to X.Y.Z`, open the PR and
   get it merged to `main`.
6. Watch the `Release gate & publish` run on the merge commit until the `plan`,
   `gate`, `publish-to-pypi` and `github-release` jobs all pass. Then confirm the
   new version on https://pypi.org/p/tesla_fleet_api and the `vX.Y.Z` tag.

## If the run from main fails

- For a passing fault, re-run the failed jobs.
- If the gate failed on the code, fix it on `main`. The next push to `main`
  releases the version, because it still has no tag.
- If PyPI refused the run, or the version is on PyPI with no tag, push the tag by
  hand on the commit that run used:
  ```bash
  git tag vX.Y.Z <commit>
  git push origin vX.Y.Z
  ```
  The tag must match the version in `pyproject.toml` exactly. The run it starts
  skips files PyPI already has and creates the GitHub Release if it is missing.

## Do not

- Do not convert `release.yml` to a reusable `workflow_call` workflow or rename
  it or the `pypi` environment. The PyPI trusted publisher is bound to workflow
  `release.yml` + environment `pypi`; a caller's signing identity would not
  match.
- Do not re-push a moved tag for a version PyPI already has. The run
  skips the files PyPI has, so the new commit is never published; bump to a new
  patch version instead.
