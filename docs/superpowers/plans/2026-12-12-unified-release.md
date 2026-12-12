# Unified release mechanism Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Every grethel-labs repository releases the same way on merge to `main`, with signed releases and a floating major tag.

**Architecture:** Two composite actions in `grethel-labs/.github` (`actions/release-plan`, `actions/release-publish`), called from a `release.yml` in each repository between that repository's own checks and build. One pull request per repository.

**Tech Stack:** GitHub Actions (composite actions), Python 3 standard library, `gh`, Sigstore (`sigstore/gh-action-sigstore-python`), `actions/attest-build-provenance`.

**Spec:** `docs/superpowers/specs/2026-12-12-unified-release-design.md`

## Global Constraints

- Third-party actions are pinned by full commit SHA with a version comment (as in opstend).
- Shared actions are referenced as `grethel-labs/.github/actions/<name>@<sha> # v1`.
- Workflows start with `permissions: contents: read`; jobs widen only what they need
  (`contents: write`, `id-token: write`, `attestations: write`, `packages: write`).
- `persist-credentials: false` on every checkout that does not push.
- No commit from CI to `main`. No moving image tags.
- Every rollout PR is squash-merged with the label `release:none` after green checks;
  opstend merges through its merge queue.
- Untrusted values (`github.event.*`, PR titles, labels) reach shell steps only through `env:`.

## Review Focus

- A label lookup that fails (API error, commit pushed without a PR): the plan falls back to the commit types and says so; it never fails the run.
- Two merges in quick succession: `concurrency: release` with `cancel-in-progress: false` serialises them; the second plans from the tag the first created.
- A re-run after a failed publish: an existing release gets only its missing files; an existing tag is not recreated; the major tag is moved again.
- A repository whose tag rules forbid moving `v1`: the major tag step fails visibly after the release exists; the release is not undone.
- Commits with scopes, `!`, `BREAKING CHANGE` footers, merge commits and non-conventional subjects: only the rules above decide; anything else is ignored.

---

### Task 1: Shared actions in grethel-labs/.github

**Files:** Create `actions/release-plan/{action.yml,plan.py}`, `actions/release-publish/action.yml`, `tests/test_release_plan.py`, `.github/workflows/actions.yml` (tests + YAML check, `workflow_call`), `.github/workflows/release.yml`, `actions/README.md`.

**Interfaces — Produces:**
- `release-plan` inputs `tag-prefix` (default `v`), `first-version` (default `0.1.0`), `token`; outputs `release` (`true|false`), `version`, `tag`, `major-tag`, `prerelease` (`true|false`), `notes-file`, `reason`.
- `release-publish` inputs `version`, `tag`, `major-tag` (empty = none), `prerelease`, `notes-file`, `files` (newline-separated globs; empty = source archive), `title`, `sign` (default `true`), `attest` (default `true`), `token`.

- [ ] Write `tests/test_release_plan.py` against real temporary git repositories: feat→minor, fix→patch, docs→none, `!`→major (0.x→minor), BREAKING CHANGE footer, scope, label none/major/minor/patch (incl. 0.x→1.0.0 on major), label lookup failure falls back, Release-As higher/lower, no tag + release-worthy → first-version, no tag + docs only → none, prefix `''`, prerelease for 0.x, major tag name, notes grouping and `docs/releases/<v>.md` prepended.
- [ ] Run: `python3 -m unittest discover -s tests` — Expected: FAIL (no plan.py).
- [ ] Implement `plan.py` (stdlib; labels via `gh api repos/R/commits/SHA/pulls` or `WS_LABELS_JSON` in tests), `action.yml` files, workflows.
- [ ] Run tests — Expected: PASS. Parse every workflow/action with PyYAML; shellcheck the extracted `run:` blocks.
- [ ] PR (label `release:major` is not needed: no tag + feat → `first-version: 1.0.0`), CI green, squash-merge. Live: the run on `main` publishes `v1.0.0` with a signed source archive and creates `v1`.

### Task 2: Repositories without a mechanism

workstation, directory, gateway, identity, storage, quality-guard.

- [ ] Check workflow gains `workflow_call`; add `release.yml` (checks → plan → publish with source archive; quality-guard builds wheel+sdist if its pyproject builds); labels; CHANGELOG note.
- [ ] PR per repo with `release:none`; CI green; merge. Live: run on `main` says "no release" (label); a `workflow_dispatch` dry run passes.

### Task 3: Tag-driven image repositories

repo-guard, advisories, then inference.

- [ ] `release.yml` triggered by push to `main`: checks → plan → build (their existing steps, version from the plan, set in the runner; on a dry run the image is built and tried but not pushed) → publish (notes = plan notes + image section; files = SBOMs and other assets; `sign: true`).
- [ ] Verify instructions and `verify-release.yml` use `refs/heads/main`; `docs/releasing.md` (inference) and CHANGELOG notes rewritten.
- [ ] PR per repo with `release:none`; CI green; merge; live run on `main` and a dry run.

### Task 4: excaliplant and the Obsidian mirror

- [ ] excaliplant: plan from the shared action (its required "Exactly one release label" stays: labels still decide there), npm publish unchanged, the GitHub release and major tag from `release-publish`; tag ruleset narrowed to `refs/tags/v*.*.*`.
- [ ] excaliplant-obsidian: its tag-triggered release uses `release-publish` with `tag-prefix` empty and no major tag, so its files get signed too.
- [ ] PRs, CI, merge, live checks.

### Task 5: opstend

- [ ] `release.yml` plan step uses `release-plan` (same rules; `docs/releases/<v>.md` kept), publish uses `release-publish` with `sign: false`, `attest: false` (its build signs already) and adds the major tag; `scripts/release.py` and its test removed (tests live in `.github`).
- [ ] PR through the merge queue with `release:none`; live run on `main`.
