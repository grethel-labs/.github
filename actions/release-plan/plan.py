"""Decide whether the commits since the last release make a new one, and which.

Usage: plan.py [--repo-dir DIR] [--tag-prefix v] [--first-version 0.1.0]
               [--labels JSON] [--out-dir DIR]

Prints JSON {release, version, tag, previous_tag, major_tag, prerelease, notes_file,
reason}; with GITHUB_OUTPUT set it also writes the same values as step outputs
(with dashes in the names), plus `notes` as text for jobs that run elsewhere.

Rules (Conventional Commits, only the subject line's type counts):
- `feat` raises the minor version; `fix`, `perf`, `security`, `refactor` the patch
  version; `!` after the type or a `BREAKING CHANGE:` footer the major version
  (before 1.0: the minor one). Other types do not release.
- Labels of the merged pull request (--labels): `release:none` holds the release (the
  changes go out with the next one); `release:patch|minor|major` asks for at least
  that bump; `release:major` also takes 0.x to 1.0.0.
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


def commits(repo: Path, since: str | None) -> list[tuple[str, str, str]]:
    log = git(repo, "log", "--format=%H%x1f%s%x1f%b%x1e", f"{since}..HEAD" if since else "HEAD")
    out = []
    for record in log.split("\x1e"):
        if record.strip():
            sha, subject, body = (record.strip("\n").split("\x1f") + ["", ""])[:3]
            out.append((sha, subject, body))
    return out


def bumped(base: Version, bump: int, label_major: bool) -> Version:
    major, minor, patch = base
    if bump == MAJOR and (major >= 1 or label_major):
        return (major + 1, 0, 0)
    if bump >= MINOR:
        return (major, minor + 1, 0)
    return (major, minor, patch + 1)


def plan(repo: Path, prefix: str, first: Version, labels: list[str] | None) -> dict:
    previous = last_release(repo, prefix)
    base = previous[1] if previous else None
    sections: dict[str, list[str]] = {}
    commit_bump = NONE
    named: Version | None = None
    ignored: list[str] = []
    for sha, subject, body in commits(repo, previous[0] if previous else None):
        for asked in RELEASE_AS.finditer(body):
            version = (int(asked[1]), int(asked[2]), int(asked[3]))
            if base is not None and version <= base:
                ignored.append(fmt(version))
            elif named is None or version > named:
                named = version
        m = SUBJECT.match(subject)
        if not m:
            continue
        kind = m["type"]
        breaking = bool(m["bang"]) or bool(BREAKING.search(body))
        if breaking:
            commit_bump = MAJOR
        elif kind == "feat":
            commit_bump = max(commit_bump, MINOR)
        elif kind in TYPES:
            commit_bump = max(commit_bump, PATCH)
        if breaking or kind in TYPES:
            scope = f"**{m['scope']}**: " if m["scope"] else ""
            sections.setdefault("Breaking changes" if breaking else TYPES[kind], []).append(
                f"- {scope}{m['text']} ({sha[:7]})")

    labels = labels or []
    label_bump = max((LABELS[name] for name in labels if name in LABELS), default=NONE)
    label_name = next((name for name, value in LABELS.items()
                       if value == label_bump and name in labels), "")
    current = fmt(base) if base else ""
    reasons = []
    if ignored:
        reasons.append("Release-As " + ", ".join(ignored)
                       + " ignored: not higher than " + (current or "nothing"))

    version: Version | None = None
    head_released = previous is not None and (
        git(repo, "rev-parse", f"{previous[0]}^{{commit}}") == git(repo, "rev-parse", "HEAD"))
    if "release:none" in labels:
        reasons.insert(0, "the merged pull request has the label release:none; "
                       "pending changes go out with the next release")
    elif head_released:
        # A re-run: publishing is idempotent, so the same release is completed again.
        version = base
        reasons.insert(0, f"this commit is already released as {previous[0]}; "  # type: ignore[index]
                       "publishing again adds what is missing")
    elif named is not None:
        version = named
        reasons.insert(0, f"Release-As {fmt(named)}")
    elif base is None:
        if commit_bump or label_bump:
            version = first
            if label_bump == MAJOR and first[0] == 0:
                version = (1, 0, 0)
            reasons.insert(0, f"first release ({fmt(version)})")
        else:
            reasons.insert(0, "no release tag yet and no release-worthy commit")
    else:
        bump = max(commit_bump, label_bump)
        if bump:
            version = bumped(base, bump, label_bump == MAJOR)
            why = f"label {label_name}" if label_bump > commit_bump else "commit types"
            reasons.insert(0, f"{why}: {current} -> {fmt(version)}")
        else:
            reasons.insert(0, f"no release-worthy commit since {previous[0]}")  # type: ignore[index]

    release = version is not None
    final = version if version is not None else base
    tag = f"{prefix}{fmt(final)}" if final else ""
    notes = ""
    if release:
        assert version is not None
        notes = "\n\n".join(f"### {name}\n" + "\n".join(sections[name])
                            for name in ORDER if name in sections)
        if label_bump > commit_bump and label_name:
            line = f"Released because the merged pull request has the label {label_name}."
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


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--repo-dir", type=Path, default=Path.cwd())
    parser.add_argument("--tag-prefix", default="v")
    parser.add_argument("--first-version", type=parse_version, default=(0, 1, 0))
    parser.add_argument("--labels", type=parse_labels, default=None)
    parser.add_argument("--out-dir", type=Path, default=None)
    args = parser.parse_args(argv)

    result = plan(args.repo_dir.resolve(), args.tag_prefix, args.first_version, args.labels)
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
