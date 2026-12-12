# Release actions

Every grethel-labs repository releases the same way: each push to `main` runs the
repository's checks, then decides from the commits whether there is a release, then
publishes it signed. Nobody tags, signs or uploads by hand.

Design: [`docs/superpowers/specs/2026-12-12-unified-release-design.md`](../docs/superpowers/specs/2026-12-12-unified-release-design.md).

## The rules

| Since the last release tag | Release |
|---|---|
| `feat:` | minor (1.2.3 → 1.3.0) |
| `fix:`, `perf:`, `security:`, `refactor:` | patch (1.2.3 → 1.2.4) |
| `feat!:` or a `BREAKING CHANGE:` footer | major (1.2.3 → 2.0.0); before 1.0 minor (0.4.2 → 0.5.0) |
| `docs:`, `chore:`, `ci:`, `test:`, `build:`, `style:`, anything else | none |

Only the subject line's type counts; with squash merges that is the pull request title.

Each merged pull request can steer it with a label, for its own changes:

- `release:none` merges without a release; its changes go out with the next release
  another merge makes (and count for that version).
- `release:patch`, `release:minor`, `release:major` ask for at least that bump.
  **`release:major` is the deliberate major release**: it also takes 0.x to 1.0.0.

A commit footer `Release-As: 2.0.0` names the version outright (it must be higher than
the last). Without any release tag yet, the first release is the `first-version` input
(default 0.1.0). Versions before 1.0.0 are published as pre-releases.

Release notes list the commits by kind; a hand-written `docs/releases/<version>.md`
comes first when it exists.

## Major tags

Each release also creates or moves a floating Git tag for its major version: `v1`
points to the newest 1.x.y release, `v0` to the newest 0.x.y. Release tags
(`v1.2.3`) never move. Container images get no moving tags.

## Use in a repository

The repository's check workflow gets a `workflow_call:` trigger, then `release.yml`:

```yaml
name: Release

on:
  push:
    branches: [main]
  workflow_dispatch:        # a dry run: plans, builds, publishes nothing

permissions:
  contents: read

concurrency:
  group: release
  cancel-in-progress: false

jobs:
  checks:
    uses: ./.github/workflows/check.yml

  plan:
    needs: checks
    runs-on: ubuntu-24.04
    outputs:
      release: ${{ steps.plan.outputs.release }}
      version: ${{ steps.plan.outputs.version }}
      tag: ${{ steps.plan.outputs.tag }}
      major-tag: ${{ steps.plan.outputs.major-tag }}
      prerelease: ${{ steps.plan.outputs.prerelease }}
      notes: ${{ steps.plan.outputs.notes }}
    steps:
      - uses: actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1 # v7.0.1
        with:
          fetch-depth: 0
          persist-credentials: false
      - id: plan
        uses: grethel-labs/.github/actions/release-plan@<commit> # v1

  # A build job goes here when the repository builds something; publish then
  # downloads its files and passes them as `files`.

  publish:
    needs: plan
    if: needs.plan.outputs.release == 'true' && github.event_name == 'push'
    runs-on: ubuntu-24.04
    permissions:
      contents: write
      id-token: write
      attestations: write
    steps:
      - uses: actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1 # v7.0.1
        with:
          persist-credentials: false
      - uses: grethel-labs/.github/actions/release-publish@<commit> # v1
        with:
          version: ${{ needs.plan.outputs.version }}
          tag: ${{ needs.plan.outputs.tag }}
          major-tag: ${{ needs.plan.outputs.major-tag }}
          prerelease: ${{ needs.plan.outputs.prerelease }}
          notes: ${{ needs.plan.outputs.notes }}
```

Pin the actions by commit, with the version as a comment, like every other action.

### release-plan

| Input | Default | |
|---|---|---|
| `tag-prefix` | `v` | `''` gives tags `1.2.3` and no major tag |
| `first-version` | `0.1.0` | version of the first release |
| `labels` | | JSON list instead of the labels of this commit's pull request (manual runs) |

Outputs: `release`, `version`, `tag`, `previous-tag`, `major-tag`, `prerelease`,
`notes`, `notes-file`, `reason`. Needs a checkout with `fetch-depth: 0`.

### release-publish

| Input | Default | |
|---|---|---|
| `version`, `tag` | required | from release-plan |
| `notes` or `notes-file` | | from release-plan |
| `major-tag` | | create or move this tag; empty for none |
| `prerelease` | `false` | otherwise the release becomes latest |
| `files` | | globs, one per line; empty: a source archive of the commit |
| `title` | `<repository> <version>` | |
| `checksums` | `true` | write `SHA256SUMS` |
| `sign` | `true` | Sigstore bundle (`.sigstore.json`) for every file |
| `attest` | `true` | build provenance for every file |

A re-run adds only missing files to an existing release and moves the major tag again.

## Verify a release

```sh
gh release download v1.2.3 --repo grethel-labs/<repository>
sha256sum -c SHA256SUMS
gh attestation verify <file> --repo grethel-labs/<repository>
python -m sigstore verify github <file> --bundle <file>.sigstore.json \
  --repository grethel-labs/<repository> --ref refs/heads/main
```

The signing identity is the repository's own
`.github/workflows/release.yml@refs/heads/main`.
