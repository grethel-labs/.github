"""Decide whether the commits since the last release make a new one, and which.

Usage: plan.py [--repo-dir DIR] [--tag-prefix v] [--first-version 0.1.0]
               [--labels JSON] [--commit-labels JSON] [--out-dir DIR]
       plan.py [--repo-dir DIR] [--tag-prefix v] --list-merges

Prints JSON {release, version, tag, previous_tag, major_tag, prerelease, notes_file,
reason}; with GITHUB_OUTPUT set it also writes the same values as step outputs
(with dashes in the names), plus `notes` as text for jobs that run elsewhere.

Rules (Conventional Commits, only the subject line's type counts):
- `feat` raises the minor version; `fix`, `perf`, `security`, `refactor` the patch
  version; `!` after the type or a `BREAKING CHANGE:` footer the major version
  (before 1.0: the minor one). Other types do not release.
- Labels count per merged pull request (--commit-labels: each first-parent commit since
  the last release with its pull request's labels; --labels overrides those of HEAD).
  `release:none` holds that pull request back: it releases nothing by itself, and its
  changes go out (and count for the version) with the next release another merge
  makes. `release:patch|minor|major` asks for at least that bump; `release:major` also
  takes 0.x to 1.0.0. A release run that GitHub cancelled loses nothing: the next run
  sees every merge since the last release.
- A `Release-As: X.Y.Z` footer names the version; it must be higher than the last.
- Without a release tag yet, the first release is --first-version.
- Hand-written notes in docs/releases/<version>.md come before the list of commits.
- When HEAD already carries the last release tag (a re-run), the same release is
  planned again; publishing only adds what is missing.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import secrets
import subprocess
import sys
import tempfile
from pathlib import Path

Version = tuple[int, int, int]

TYPES = {"feat": "Features", "fix": "Fixes", "perf": "Performance",
         "security": "Security", "refactor": "Changes"}
ORDER = ["Breaking changes", "Features", "Security", "Fixes", "Performance", "Changes"]
SUBJECT = re.compile(r"^(?P<type>[a-z]+)(?:\((?P<scope>[^)]+)\))?(?P<bang>!)?: (?P<text>.+)$")
BREAKING = re.compile(r"^BREAKING[ -]CHANGE: ", re.M)
RELEASE_AS = re.compile(r"^Release-As: v?(\d+)\.(\d+)\.(\d+)\s*$", re.M)
SEMVER = re.compile(r"^(\d+)\.(\d+)\.(\d+)$")
NONE, PATCH, MINOR, MAJOR = 0, 1, 2, 3
LABELS = {"release:patch": PATCH, "release:minor": MINOR, "release:major": MAJOR}


def git(repo: Path, *args: str) -> str:
    return subprocess.run(["git", *args], cwd=repo, check=True, capture_output=True,
                          text=True).stdout.strip()


def fmt(version: Version) -> str:
    return "{}.{}.{}".format(*version)


def last_release(repo: Path, prefix: str) -> tuple[str, Version] | None:
    """The highest `<prefix>X.Y.Z` tag reachable from HEAD."""
    pattern = re.compile("^" + re.escape(prefix) + r"(\d+)\.(\d+)\.(\d+)$")
    found: list[tuple[Version, str]] = []
    for tag in git(repo, "tag", "--merged", "HEAD", "--list").splitlines():
        m = pattern.match(tag.strip())
        if m:
            found.append(((int(m[1]), int(m[2]), int(m[3])), tag.strip()))
    if not found:
        return None
    version, tag = max(found)
    return tag, version


Commit = tuple[str, str, str]  # sha, subject, body


def log(repo: Path, *args: str) -> list[Commit]:
    text = git(repo, "log", "--format=%H%x1f%s%x1f%b%x1e", *args)
    out = []
    for record in text.split("\x1e"):
        if record.strip():
            sha, subject, body = (record.strip("\n").split("\x1f") + ["", ""])[:3]
            out.append((sha, subject, body))
    return out


def merges(repo: Path, since: str | None) -> list[tuple[str, list[Commit]]]:
    """The commits on the first-parent line since `since` (one per merged pull request,
    newest first), each with the commits it brought: itself, and for a merge commit
    the commits of its branch."""
    line = git(repo, "log", "--first-parent", "--format=%H %P", f"{since}..HEAD" if since else "HEAD")
    out = []
    for row in line.splitlines():
        sha, *parents = row.split()
        brought = log(repo, "-1", sha)
        if len(parents) > 1:
            brought += log(repo, f"{parents[0]}..{parents[1]}")
        out.append((sha, brought))
    return out


def bumped(base: Version, bump: int, label_major: bool) -> Version:
    major, minor, patch = base
    if bump == MAJOR and (major >= 1 or label_major):
        return (major + 1, 0, 0)
    if bump >= MINOR:
        return (major, minor + 1, 0)
    return (major, minor, patch + 1)


def plan(repo: Path, prefix: str, first: Version, labels: list[str] | None,
         commit_labels: dict[str, list[str]] | None = None) -> dict:
    """`labels` are those of the pull request that brought HEAD; `commit_labels` maps
    each first-parent commit since the last release to its pull request's labels."""
    previous = last_release(repo, prefix)
    base = previous[1] if previous else None
    head = git(repo, "rev-parse", "HEAD")
    sections: dict[str, list[str]] = {}
    total = NONE            # highest bump of everything that ships
    trigger = False         # a pull request that is not held asks for a release
    held: list[str] = []    # merges held back with release:none
    label_decided = NONE    # highest bump that came from a label, not from the types
    label_name = ""
    label_major = False
    type_max = NONE
    named: Version | None = None
    ignored: list[str] = []
    for sha, brought in merges(repo, previous[0] if previous else None):
        own = labels if (labels is not None and sha == head) else (commit_labels or {}).get(sha, [])
        is_held = "release:none" in own
        label_bump = max((LABELS[n] for n in own if n in LABELS), default=NONE)
        type_bump = NONE
        asked_here = False
        for csha, subject, body in brought:
            for asked in RELEASE_AS.finditer(body):
                version = (int(asked[1]), int(asked[2]), int(asked[3]))
                if base is not None and version <= base:
                    ignored.append(fmt(version))
                else:
                    asked_here = True
                    if named is None or version > named:
                        named = version
            m = SUBJECT.match(subject)
            if not m:
                continue
            kind = m["type"]
            breaking = bool(m["bang"]) or bool(BREAKING.search(body))
            if breaking:
                type_bump = MAJOR
            elif kind == "feat":
                type_bump = max(type_bump, MINOR)
            elif kind in TYPES:
                type_bump = max(type_bump, PATCH)
            if breaking or kind in TYPES:
                scope = f"**{m['scope']}**: " if m["scope"] else ""
                sections.setdefault("Breaking changes" if breaking else TYPES[kind], []).append(
                    f"- {scope}{m['text']} ({csha[:7]})")
        total = max(total, type_bump, label_bump)
        type_max = max(type_max, type_bump)
        if is_held:
            held.append(sha[:7])
            continue
        if label_bump == MAJOR:
            label_major = True
        if label_bump > type_bump and label_bump > label_decided:
            label_decided = label_bump
            label_name = next(n for n, v in LABELS.items() if v == label_bump)
        if label_bump or type_bump or asked_here:
            trigger = True

    current = fmt(base) if base else ""
    reasons = []
    if ignored:
        reasons.append("Release-As " + ", ".join(ignored)
                       + " ignored: not higher than " + (current or "nothing"))

    version: Version | None = None
    head_released = previous is not None and (
        git(repo, "rev-parse", f"{previous[0]}^{{commit}}") == head)
    if head_released:
        if "release:none" in (labels or []):
            reasons.insert(0, "the merged pull request has the label release:none")
        else:
            # A re-run: publishing is idempotent, so the same release is completed again.
            version = base
            reasons.insert(0, f"this commit is already released as {previous[0]}; "  # type: ignore[index]
                           "publishing again adds what is missing")
    elif not trigger:
        if held:
            reasons.insert(0, "every merge since the last release has the label release:none ("
                           + ", ".join(held) + "); its changes go out with the next release")
        elif base is None:
            reasons.insert(0, "no release tag yet and no release-worthy commit")
        else:
            reasons.insert(0, f"no release-worthy commit since {previous[0]}")  # type: ignore[index]
    elif named is not None:
        version = named
        reasons.insert(0, f"Release-As {fmt(named)}")
    elif base is None:
        version = first
        if label_major and first[0] == 0:
            version = (1, 0, 0)
        reasons.insert(0, f"first release ({fmt(version)})")
    else:
        version = bumped(base, total, label_major)
        why = f"label {label_name}" if label_decided > type_max else "commit types"
        reasons.insert(0, f"{why}: {current} -> {fmt(version)}")
    if held and version is not None and not head_released:
        reasons.append("also ships merges held with release:none (" + ", ".join(held) + ")")

    release = version is not None
    final = version if version is not None else base
    tag = f"{prefix}{fmt(final)}" if final else ""
    notes = ""
    if release:
        assert version is not None
        notes = "\n\n".join(f"### {name}\n" + "\n".join(sections[name])
                            for name in ORDER if name in sections)
        if label_decided > type_max and label_name:
            line = f"Released because a merged pull request has the label {label_name}."
            notes = f"{notes}\n\n{line}" if notes else line
        if not notes:
            notes = "No release-worthy commits are listed for this version."
        written = repo / "docs" / "releases" / f"{fmt(version)}.md"
        if written.is_file():
            notes = written.read_text().strip() + "\n\n## All changes\n\n" + notes
        server = os.environ.get("GITHUB_SERVER_URL", "https://github.com")
        repository = os.environ.get("GITHUB_REPOSITORY")
        if repository and previous:
            notes += f"\n\n**Full changes**: {server}/{repository}/compare/{previous[0]}...{tag}"
        notes += "\n"
    return {
        "release": release,
        "version": fmt(final) if final else "",
        "tag": tag,
        "previous_tag": previous[0] if previous else "",
        "major_tag": f"{prefix}{final[0]}" if (final and prefix) else "",
        "prerelease": bool(final) and final[0] == 0,
        "reason": "; ".join(reasons).replace("\n", " "),
        "notes": notes,
    }


def parse_version(text: str) -> Version:
    m = SEMVER.match(text.strip().lstrip("v"))
    if not m:
        raise argparse.ArgumentTypeError(f"not a version X.Y.Z: {text!r}")
    return (int(m[1]), int(m[2]), int(m[3]))


def parse_labels(text: str) -> list[str]:
    value = json.loads(text) if text.strip() else []
    if not isinstance(value, list) or not all(isinstance(x, str) for x in value):
        raise argparse.ArgumentTypeError("labels must be a JSON list of strings")
    return value


def parse_commit_labels(text: str) -> dict[str, list[str]]:
    value = json.loads(text) if text.strip() else {}
    if not isinstance(value, dict) or not all(
            isinstance(k, str) and isinstance(v, list) and all(isinstance(x, str) for x in v)
            for k, v in value.items()):
        raise argparse.ArgumentTypeError("commit labels must be a JSON object of string lists")
    return value


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--repo-dir", type=Path, default=Path.cwd())
    parser.add_argument("--tag-prefix", default="v")
    parser.add_argument("--first-version", type=parse_version, default=(0, 1, 0))
    parser.add_argument("--labels", type=parse_labels, default=None)
    parser.add_argument("--commit-labels", type=parse_commit_labels, default=None)
    parser.add_argument("--list-merges", action="store_true",
                        help="print the first-parent commits since the last release and stop")
    parser.add_argument("--out-dir", type=Path, default=None)
    args = parser.parse_args(argv)

    repo = args.repo_dir.resolve()
    if args.list_merges:
        previous = last_release(repo, args.tag_prefix)
        for sha, _ in merges(repo, previous[0] if previous else None):
            print(sha)
        return 0
    result = plan(repo, args.tag_prefix, args.first_version, args.labels, args.commit_labels)
    out_dir = args.out_dir or Path(os.environ.get("RUNNER_TEMP") or tempfile.mkdtemp())
    out_dir.mkdir(parents=True, exist_ok=True)
    notes_file = out_dir / "release-notes.md"
    notes = result.pop("notes")
    notes_file.write_text(notes)
    result["notes_file"] = str(notes_file)
    print(json.dumps(result))

    output = os.environ.get("GITHUB_OUTPUT")
    if output:
        with open(output, "a", encoding="utf-8") as fh:
            for key, value in result.items():
                text = str(value).lower() if isinstance(value, bool) else str(value)
                fh.write(f"{key.replace('_', '-')}={text}\n")
            delimiter = f"NOTES_{secrets.token_hex(16)}"
            fh.write(f"notes<<{delimiter}\n{notes.rstrip(chr(10))}\n{delimiter}\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
