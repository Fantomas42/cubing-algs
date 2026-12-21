# Releasing cubing-algs

A version is published to PyPI by pushing a tag `vX.Y.Z`: the workflow
`.github/workflows/release.yml` builds, checks and uploads it. The
branches follow git-flow: work lands on `develop`, a release is merged
into `master` and tagged there.

## Platforms

Wheels are built for **Linux only** (manylinux and musllinux, by
cibuildwheel), for each CPython the package supports. Windows and macOS
install from the source distribution and compile the C extensions
(`partial.c`, `rotate.c` and `twophase.c`, in `cubing_algs/extensions/`)
with the local C compiler; the CI tests them, the release builds no
wheel for them. This is a decision, not an oversight.

## Before

1. `develop` is green: the Kwalitee workflow passes, and locally
   `pytest cubing_algs`, `mypy --strict cubing_algs`, `ruff check`.
2. Pick the number. Every change since the last tag needs a new one:
   `develop` must never ship code under a number already on PyPI
   (OPS-003). A renamed or removed public name means a minor version at
   least; see the "Changed (may break callers)" part of the changelog.
   Between two releases `develop` carries a development number,
   `X.Y.Z.dev0`: the job **Version** of the Kwalitee workflow fails
   when `v` + `__version__` is a tag whose tree differs from the
   commit's, so a number cannot stay behind on other code.

## Release

1. `git flow release start X.Y.Z` (or a branch `release/vX.Y.Z` from
   `develop`).
2. Set `__version__ = 'X.Y.Z'` in `cubing_algs/__init__.py`, the only
   place the version is written (`pyproject.toml` reads it).
3. In `CHANGELOG.md`, rename `## Unreleased` to `## X.Y.Z - YYYY-MM-DD`
   and open a new empty `## Unreleased` above it.
4. Commit `Bumping to version X.Y.Z`, then finish the release: merge
   into `master` and back into `develop`, tag the merge commit of
   `master` with `git tag -a vX.Y.Z -m 'cubing-algs vX.Y.Z'`.
5. Push `master`, `develop`, then the tag: `git push origin vX.Y.Z`.
   The tag starts the release; the tag must be exactly `v` followed by
   `__version__`.

## What the workflow checks

- **Checks**: mypy `--strict` and ruff, as in the CI.
- **Build**, first step: the tag equals `v` + `__version__`, or the run
  stops before building anything.
- The test suite, then the source distribution (`build`, pinned) and
  the wheels (`pypa/cibuildwheel`, pinned). Each wheel is installed in
  a clean environment and tried by `CIBW_TEST_COMMAND`, which calls the
  three C extensions: a `VCube` is turned and turned back (`rotate`),
  the shortest way to a cross is found in two moves, without falling
  back on the two phases (`partial`), and the cube is solved in three
  (`twophase`). The suite itself runs on the code of the checkout, for
  one CPython: that trial is all a wheel goes through.
- The packages are kept as the artifact `dist` of the run.
- **Publish** only downloads that artifact and uploads it to PyPI with
  `skip-existing: true`. It alone holds the `id-token: write`
  permission (trusted publishing) and the `pypi` environment; it runs
  no code of the project nor of its dependencies.

## When it fails

- **Checks or Build failed**: nothing reached PyPI. Fix on `develop`
  and `master`, delete the tag (`git tag -d vX.Y.Z`,
  `git push origin :refs/tags/vX.Y.Z`) and tag the fixed commit again.
- **Publish cut in the middle** (some files on PyPI, not all): on the
  run's page, *Re-run failed jobs*. The same artifact is uploaded
  again; `skip-existing` skips the files already there and sends the
  rest. Do not tag again and do not rebuild: the number is not burnt.

## After

1. Check <https://pypi.org/project/cubing-algs/>: the version, the
   source archive and one wheel per supported CPython and Linux libc.
2. In a fresh virtualenv: `pip install cubing-algs==X.Y.Z`, then
   `python -m cubing_algs apply "R U R' U'" --state`.
3. Consumers, only now that the version is on PyPI: **term-timer**
   sets a floor, `cubing_algs>=`, in its `pyproject.toml` (see below);
   raise it to `X.Y.Z` when term-timer uses what the version brings,
   run its tests, and release it in turn. **term-timer-clients** also
   sets a floor, `cubing_algs[opengl]>=`: a fresh install takes the
   new version by itself, so run its tests against it, and raise the
   floor when the clients need what the version brings.
4. Move `develop` past the version: set `__version__` to
   `X.Y.(Z+1).dev0` (after `1.0.21`, `1.0.22.dev0`), commit
   `Start the development of X.Y.(Z+1)` and push. Until then the
   Kwalitee workflow fails on any commit that changes the code. The
   number of the next release is still picked at its start (Before,
   2): a minor version replaces this guess when the changes call for
   it.

A consumer developed together with `develop` (term-timer, whose
workstation and CI install `cubing-algs` from `develop`) pins a floor,
`cubing_algs>=X.Y.Z`, never `==`: `X.Y.(Z+1).dev0` does not satisfy
`==X.Y.Z`, and pip silently replaces the `develop` it was given by the
version of PyPI when it installs the consumer.

## Withdrawing a version

A broken version is **yanked**, never deleted: on PyPI,
*Manage → Releases → X.Y.Z → Options → Yank*, with the reason.
`pip install cubing-algs` no longer picks it, but an exact pin
`==X.Y.Z` still installs it: release a fixed `X.Y.Z+1` and raise the
floors of the consumers above the yanked version. A number, yanked or
deleted, can never be uploaded again.
