# One release mechanism for every grethel-labs repository

Date: 2026-12-12. Owner's request: every repository releases the same way when a change is
merged to `main`; each project gets a pull request with the change; there should also be a
major tag.

## Why

Before this, repositories released in three different ways: automatically on every merge
(opstend from Conventional Commits, excaliplant from a `release:*` label), by a hand-made tag
`vX.Y.Z` that must equal the version in the code (advisories, inference, repo-guard), or not
at all (directory, gateway, identity, quality-guard, storage, workstation). Whether a merge
was released, signed and given notes depended on the repository and on someone remembering.

## Goals

- A merge to `main` is the release decision. Nobody tags, signs or uploads by hand.
- The same rules everywhere for whether a merge releases and which version it gets.
- Every release is signed (Sigstore) and has build provenance; release notes are written
  from the merged commits.
- A floating major tag (`v1`, `v0`) points at the newest release of that major version.
- A deliberate major release is possible without editing the code (label or footer).

## Non-goals

- No change to what each repository builds (images, npm package, wheels) beyond running it
  from the shared plan instead of from a tag.
- No moving image tags: inference deliberately has none; image tags stay exact versions.
- No commits from CI back to `main`.

## Approaches considered

1. **Reusable workflows** in `grethel-labs/.github` (`workflow_call`). Rejected: a called
   workflow cannot easily check out its own files at its own ref, and signatures made inside
   it carry the shared workflow's identity instead of the repository's own `release.yml`,
   which would change every `cosign verify` instruction to name another repository.
2. **Composite actions** in `grethel-labs/.github/actions/` (chosen). They run inside the
   caller's job with the caller's permissions, ship their own script, and signatures keep the
   identity `https://github.com/grethel-labs/<repo>/.github/workflows/release.yml@refs/heads/main`.
3. A third-party tool (release-please, semantic-release). Rejected: release-please works
   through release pull requests and commits back; semantic-release needs Node in every
   repository. OpsTend's rules already work and are tested.

## The rules (shared action `release-plan`)

- The last release is the highest tag `<prefix>X.Y.Z` (prefix `v`, empty for the Obsidian
  mirror).
- Commits since that tag decide the bump, by Conventional Commit type:
  `feat` minor; `fix`, `perf`, `security`, `refactor` patch; `!` after the type or a
  `BREAKING CHANGE` footer major, which before 1.0 is a minor bump. Other types (`docs`,
  `chore`, `ci`, `test`, `build`, `style`) release nothing.
- The pull request merged by the pushed commit may carry one label:
  `release:none` merges without publishing (pending changes wait for the next merge);
  `release:major`, `release:minor`, `release:patch` ask for at least that bump. A
  `release:major` label is the deliberate major release, also before 1.0 (0.x to 1.0.0).
- A commit footer `Release-As: X.Y.Z` names the next version; it must be higher.
- Without any tag, the first release-worthy merge is released as the repository's
  `first-version` (default `0.1.0`).
- Versions below 1.0.0 are published as pre-releases; from 1.0.0 the release is marked latest.
- Notes: the commits grouped as Breaking changes, Features, Security, Fixes, Performance,
  Changes, each with its short hash; a hand-written `docs/releases/<version>.md` comes first
  when it exists.

## Publishing (shared action `release-publish`)

- Files given by the repository, or a source archive `<repo>-<version>.tar.gz` made with
  `git archive` when it builds nothing else; a `SHA256SUMS` over all of them.
- Sigstore signatures for every file (three attempts, as opstend does today), GitHub build
  provenance attestations, then the GitHub release on the pushed commit with the notes.
  Repositories that already sign in their build (opstend) can turn signing off here.
- Then the major tag `<prefix><major>` is created or moved to the release commit.
- Re-running a failed run creates only what is missing.

## In each repository

- `.github/workflows/release.yml`: on push to `main` (and `workflow_dispatch` as a dry run
  that plans and builds but publishes nothing). Jobs: the repository's own checks (its check
  workflow gains `workflow_call`), `plan`, the repository's own `build` where it has one,
  `publish`. The shared actions are pinned by commit SHA with a `# v1` comment, like every
  other action in the organization.
- Labels `release:major|minor|patch|none` exist in every repository.
- `CHANGELOG.md`, where present, says that the release notes on GitHub are the changelog
  from now on; its earlier entries stay as history.
- Repositories that verified a signature against `refs/tags/vX.Y.Z` now name
  `refs/heads/main`.
- Tag rules: excaliplant's "version tags: immutable" covers `v*.*.*` only, so the major tag
  can move; exact version tags stay immutable.

## Rollout

`.github` first (it releases itself as 1.0.0 and gets `v1`), then the repositories without a
mechanism, then the tag-driven ones, then excaliplant and its Obsidian mirror, opstend last.
Every rollout pull request carries `release:none`, so merging it publishes nothing; the next
regular merge releases whatever is pending. After each merge the run on `main` is checked
(plan says "no release"), and a dry run checks the build where there is one.

## Left to the builder

Exact input names, the layout of the notes, how each image pipeline is split into
`build` and `publish`.
