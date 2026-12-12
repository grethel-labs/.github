"""Tests for actions/release-plan/plan.py against real temporary git repositories."""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

PLAN = Path(__file__).resolve().parent.parent / "actions" / "release-plan" / "plan.py"


class Repo:
    def __init__(self, path: Path) -> None:
        self.path = path
        path.mkdir(parents=True)
        self.git("init", "-q", "-b", "main")
        self.git("config", "user.email", "test@example.invalid")
        self.git("config", "user.name", "Test")
        self.git("config", "commit.gpgsign", "false")
        self.git("config", "tag.gpgsign", "false")
        self.count = 0

    def git(self, *args: str) -> str:
        return subprocess.run(["git", *args], cwd=self.path, check=True,
                              capture_output=True, text=True).stdout.strip()

    def commit(self, message: str) -> str:
        self.count += 1
        (self.path / f"file{self.count}.txt").write_text(str(self.count))
        self.git("add", "-A")
        self.git("commit", "-q", "-m", message)
        return self.git("rev-parse", "HEAD")

    def tag(self, name: str) -> None:
        self.git("tag", "-a", name, "-m", name)


class PlanTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.repo = Repo(Path(self.tmp.name) / "repo")  # type: ignore[arg-type]
        self.out = Path(self.tmp.name) / "out"

    def plan(self, labels: list[str] | None = None, prefix: str = "v",
             first: str = "0.1.0", commit_labels: dict[str, list[str]] | None = None) -> dict:
        args = [sys.executable, str(PLAN), "--repo-dir", str(self.repo.path),
                "--tag-prefix", prefix, "--first-version", first,
                "--out-dir", str(self.out)]
        if labels is not None:
            args += ["--labels", json.dumps(labels)]
        if commit_labels is not None:
            args += ["--commit-labels", json.dumps(commit_labels)]
        result = subprocess.run(args, check=True, capture_output=True, text=True,
                                env={**os.environ, "GITHUB_OUTPUT": ""})
        return json.loads(result.stdout)

    def notes(self, result: dict) -> str:
        return Path(result["notes_file"]).read_text()

    def released(self, version: str = "1.2.3", prefix: str = "v") -> None:
        self.repo.commit("feat: start")
        self.repo.tag(f"{prefix}{version}")


class Bumps(PlanTest):
    def test_feat_bumps_minor(self) -> None:
        self.released()
        self.repo.commit("feat: add a thing")
        result = self.plan()
        self.assertTrue(result["release"])
        self.assertEqual(result["version"], "1.3.0")
        self.assertEqual(result["tag"], "v1.3.0")
        self.assertEqual(result["previous_tag"], "v1.2.3")

    def test_fix_bumps_patch(self) -> None:
        self.released()
        self.repo.commit("fix: repair a thing")
        self.assertEqual(self.plan()["version"], "1.2.4")

    def test_perf_security_refactor_bump_patch(self) -> None:
        for kind in ("perf", "security", "refactor"):
            with self.subTest(kind=kind):
                self.setUp()
                self.released()
                self.repo.commit(f"{kind}: something")
                self.assertEqual(self.plan()["version"], "1.2.4")

    def test_docs_chore_ci_do_not_release(self) -> None:
        self.released()
        self.repo.commit("docs: explain")
        self.repo.commit("chore: tidy")
        self.repo.commit("ci: adjust")
        self.repo.commit("not conventional at all")
        result = self.plan()
        self.assertFalse(result["release"])
        self.assertEqual(result["version"], "1.2.3")
        self.assertIn("no release-worthy commit", result["reason"])

    def test_bang_bumps_major(self) -> None:
        self.released()
        self.repo.commit("feat(api)!: drop the old call")
        self.assertEqual(self.plan()["version"], "2.0.0")

    def test_breaking_footer_bumps_major(self) -> None:
        self.released()
        self.repo.commit("fix: change\n\nBREAKING CHANGE: the flag is gone")
        self.assertEqual(self.plan()["version"], "2.0.0")

    def test_breaking_before_1_0_bumps_minor(self) -> None:
        self.released("0.4.2")
        self.repo.commit("feat!: drop the old call")
        self.assertEqual(self.plan()["version"], "0.5.0")

    def test_highest_bump_wins(self) -> None:
        self.released()
        self.repo.commit("fix: one")
        self.repo.commit("feat: two")
        self.repo.commit("docs: three")
        self.assertEqual(self.plan()["version"], "1.3.0")

    def test_only_commits_since_the_last_tag_count(self) -> None:
        self.released()
        self.repo.commit("feat: old")
        self.repo.tag("v1.3.0")
        self.repo.commit("fix: new")
        self.assertEqual(self.plan()["version"], "1.3.1")

    def test_highest_tag_is_the_base_and_major_tags_are_ignored(self) -> None:
        self.released("1.2.3")
        self.repo.commit("fix: x")
        self.repo.tag("v1.10.0")
        self.repo.git("tag", "v1")
        self.repo.git("tag", "v9-rc")
        self.repo.commit("fix: y")
        result = self.plan()
        self.assertEqual(result["previous_tag"], "v1.10.0")
        self.assertEqual(result["version"], "1.10.1")

    def test_tags_not_on_this_branch_are_ignored(self) -> None:
        self.released()
        self.repo.git("checkout", "-q", "-b", "other")
        self.repo.commit("feat: elsewhere")
        self.repo.tag("v5.0.0")
        self.repo.git("checkout", "-q", "main")
        self.repo.commit("fix: here")
        self.assertEqual(self.plan()["version"], "1.2.4")


class Rerun(PlanTest):
    def test_head_already_released_plans_the_same_release_again(self) -> None:
        self.released()
        self.repo.commit("feat: x")
        self.repo.tag("v1.3.0")
        result = self.plan([])
        self.assertTrue(result["release"])
        self.assertEqual(result["tag"], "v1.3.0")
        self.assertIn("already released", result["reason"])

    def test_head_already_released_but_label_none_stays_none(self) -> None:
        self.released()
        self.assertFalse(self.plan(["release:none"])["release"])


class Labels(PlanTest):
    def test_label_none_holds_the_release(self) -> None:
        self.released()
        self.repo.commit("feat: wait for it")
        result = self.plan(["release:none"])
        self.assertFalse(result["release"])
        self.assertIn("release:none", result["reason"])

    def test_pending_changes_are_released_by_the_next_merge(self) -> None:
        self.released()
        self.repo.commit("feat: held back")
        self.repo.commit("fix: later")
        self.assertEqual(self.plan([])["version"], "1.3.0")

    def test_label_raises_the_bump(self) -> None:
        self.released()
        self.repo.commit("docs: only words")
        self.assertEqual(self.plan(["release:patch"])["version"], "1.2.4")
        self.assertEqual(self.plan(["release:minor"])["version"], "1.3.0")
        self.assertEqual(self.plan(["release:major"])["version"], "2.0.0")

    def test_label_never_lowers_the_bump(self) -> None:
        self.released()
        self.repo.commit("feat: new")
        self.assertEqual(self.plan(["release:patch"])["version"], "1.3.0")

    def test_label_major_takes_0x_to_1_0_0(self) -> None:
        self.released("0.9.4")
        self.repo.commit("fix: last one")
        self.assertEqual(self.plan(["release:major"])["version"], "1.0.0")

    def test_unrelated_labels_are_ignored(self) -> None:
        self.released()
        self.repo.commit("fix: x")
        self.assertEqual(self.plan(["bug", "dependencies"])["version"], "1.2.4")

    def test_label_none_beats_release_as(self) -> None:
        self.released()
        self.repo.commit("feat: x\n\nRelease-As: 3.0.0")
        self.assertFalse(self.plan(["release:none"])["release"])

    def test_missing_labels_fall_back_to_commits(self) -> None:
        self.released()
        self.repo.commit("fix: x")
        result = self.plan(None)
        self.assertEqual(result["version"], "1.2.4")


class LabelsPerPullRequest(PlanTest):
    """Each merged pull request's label applies to its own commits only: a release run
    that GitHub cancelled (a newer one was waiting) must not lose its release."""

    def test_none_on_the_last_merge_does_not_hold_an_earlier_feature(self) -> None:
        self.released()
        feat = self.repo.commit("feat: earlier merge (#1)")
        last = self.repo.commit("ci: later merge (#2)")
        result = self.plan(commit_labels={feat: [], last: ["release:none"]})
        self.assertTrue(result["release"])
        self.assertEqual(result["version"], "1.3.0")

    def test_a_held_feature_counts_when_another_merge_releases(self) -> None:
        self.released()
        held = self.repo.commit("feat: held back (#1)")
        fix = self.repo.commit("fix: later (#2)")
        result = self.plan(commit_labels={held: ["release:none"], fix: []})
        self.assertEqual(result["version"], "1.3.0")
        self.assertIn("held back", self.notes(result))

    def test_only_held_merges_release_nothing(self) -> None:
        self.released()
        a = self.repo.commit("feat: one (#1)")
        b = self.repo.commit("fix: two (#2)")
        result = self.plan(commit_labels={a: ["release:none"], b: ["release:none"]})
        self.assertFalse(result["release"])
        self.assertIn("release:none", result["reason"])

    def test_label_of_an_earlier_merge_counts(self) -> None:
        self.released()
        a = self.repo.commit("docs: words (#1)")
        b = self.repo.commit("docs: more words (#2)")
        result = self.plan(commit_labels={a: ["release:minor"], b: []})
        self.assertEqual(result["version"], "1.3.0")

    def test_head_labels_override_the_looked_up_ones(self) -> None:
        self.released()
        a = self.repo.commit("feat: x (#1)")
        self.assertFalse(self.plan(["release:none"], commit_labels={a: []})["release"])

    def test_head_labels_apply_to_the_head_merge_only(self) -> None:
        self.released()
        self.repo.commit("feat: earlier merge, its run was cancelled (#1)")
        self.repo.commit("ci: this merge (#2)")
        result = self.plan(["release:none"])
        self.assertTrue(result["release"])
        self.assertEqual(result["version"], "1.3.0")

    def test_merge_commit_carries_its_branch_commits(self) -> None:
        self.released()
        self.repo.git("checkout", "-q", "-b", "topic")
        self.repo.commit("feat: on the branch")
        self.repo.git("checkout", "-q", "main")
        self.repo.git("merge", "-q", "--no-ff", "topic", "-m", "Merge pull request #3")
        merge = self.repo.git("rev-parse", "HEAD")
        self.assertFalse(self.plan(commit_labels={merge: ["release:none"]})["release"])
        self.assertEqual(self.plan(commit_labels={merge: []})["version"], "1.3.0")
        self.assertEqual(self.plan(commit_labels={merge: ["release:major"]})["version"], "2.0.0")

    def test_lists_the_merges_since_the_last_release(self) -> None:
        self.released()
        self.repo.git("checkout", "-q", "-b", "topic")
        branch = self.repo.commit("feat: on the branch")
        self.repo.git("checkout", "-q", "main")
        fix = self.repo.commit("fix: direct")
        self.repo.git("merge", "-q", "--no-ff", "topic", "-m", "Merge pull request #3")
        merge = self.repo.git("rev-parse", "HEAD")
        listed = subprocess.run(
            [sys.executable, str(PLAN), "--repo-dir", str(self.repo.path), "--list-merges"],
            check=True, capture_output=True, text=True).stdout.split()
        self.assertEqual(listed, [merge, fix])
        self.assertNotIn(branch, listed)


class ReleaseAs(PlanTest):
    def test_release_as_names_the_version(self) -> None:
        self.released("0.9.0")
        self.repo.commit("feat: ready\n\nRelease-As: 1.0.0")
        self.assertEqual(self.plan()["version"], "1.0.0")

    def test_release_as_releases_even_docs(self) -> None:
        self.released()
        self.repo.commit("docs: words\n\nRelease-As: v1.5.0")
        result = self.plan()
        self.assertTrue(result["release"])
        self.assertEqual(result["version"], "1.5.0")

    def test_release_as_lower_than_current_is_ignored(self) -> None:
        self.released()
        self.repo.commit("fix: x\n\nRelease-As: 1.0.0")
        result = self.plan()
        self.assertEqual(result["version"], "1.2.4")
        self.assertIn("ignored", result["reason"])

    def test_release_as_without_a_tag(self) -> None:
        self.repo.commit("docs: start\n\nRelease-As: 2.0.0")
        self.assertEqual(self.plan()["version"], "2.0.0")


class FirstRelease(PlanTest):
    def test_no_tag_and_a_feature_gives_the_first_version(self) -> None:
        self.repo.commit("feat: everything")
        result = self.plan(first="1.0.0")
        self.assertTrue(result["release"])
        self.assertEqual(result["version"], "1.0.0")
        self.assertEqual(result["previous_tag"], "")

    def test_default_first_version(self) -> None:
        self.repo.commit("fix: everything")
        self.assertEqual(self.plan()["version"], "0.1.0")

    def test_no_tag_and_only_docs_gives_nothing(self) -> None:
        self.repo.commit("docs: words")
        self.repo.commit("ci: robot")
        self.assertFalse(self.plan()["release"])

    def test_no_tag_and_label_none_gives_nothing(self) -> None:
        self.repo.commit("feat: everything")
        self.assertFalse(self.plan(["release:none"])["release"])

    def test_no_tag_and_label_major_from_0x_gives_1_0_0(self) -> None:
        self.repo.commit("docs: words")
        self.assertEqual(self.plan(["release:major"])["version"], "1.0.0")

    def test_bad_first_version_fails(self) -> None:
        self.repo.commit("feat: x")
        with self.assertRaises(subprocess.CalledProcessError):
            self.plan(first="one")


class Names(PlanTest):
    def test_prerelease_before_1_0(self) -> None:
        self.released("0.3.0")
        self.repo.commit("fix: x")
        result = self.plan()
        self.assertTrue(result["prerelease"])
        self.assertEqual(result["major_tag"], "v0")

    def test_not_prerelease_from_1_0(self) -> None:
        self.released()
        self.repo.commit("feat: x")
        result = self.plan()
        self.assertFalse(result["prerelease"])
        self.assertEqual(result["major_tag"], "v1")

    def test_major_tag_follows_the_new_major(self) -> None:
        self.released()
        self.repo.commit("feat!: x")
        self.assertEqual(self.plan()["major_tag"], "v2")

    def test_empty_prefix(self) -> None:
        self.released("1.2.3", prefix="")
        self.repo.git("tag", "v9.9.9")  # another scheme, not ours
        self.repo.commit("fix: x")
        result = self.plan(prefix="")
        self.assertEqual(result["tag"], "1.2.4")
        self.assertEqual(result["previous_tag"], "1.2.3")
        self.assertEqual(result["major_tag"], "")

    def test_other_prefix(self) -> None:
        self.released("2.0.0", prefix="plugin-v")
        self.repo.commit("feat: x")
        result = self.plan(prefix="plugin-v")
        self.assertEqual(result["tag"], "plugin-v2.1.0")
        self.assertEqual(result["major_tag"], "plugin-v2")

    def test_no_release_still_names_the_current_version(self) -> None:
        self.released()
        self.repo.commit("docs: x")
        result = self.plan()
        self.assertEqual((result["version"], result["tag"]), ("1.2.3", "v1.2.3"))


class Notes(PlanTest):
    def test_sections_in_order_with_scope_and_short_sha(self) -> None:
        self.released()
        fix = self.repo.commit("fix(api): repair (#12)")
        self.repo.commit("feat: shiny")
        self.repo.commit("docs: hidden")
        self.repo.commit("feat!: drop old")
        notes = self.notes(self.plan())
        self.assertLess(notes.index("### Breaking changes"), notes.index("### Features"))
        self.assertLess(notes.index("### Features"), notes.index("### Fixes"))
        self.assertIn(f"- **api**: repair (#12) ({fix[:7]})", notes)
        self.assertNotIn("hidden", notes)

    def test_written_notes_come_first(self) -> None:
        self.released()
        docs = self.repo.path / "docs" / "releases"
        docs.mkdir(parents=True)
        (docs / "1.3.0.md").write_text("Big news.\n")
        self.repo.commit("feat: shiny")
        notes = self.notes(self.plan())
        self.assertTrue(notes.startswith("Big news."))
        self.assertIn("## All changes", notes)
        self.assertIn("shiny", notes)

    def test_label_only_release_explains_itself(self) -> None:
        self.released()
        self.repo.commit("docs: words")
        notes = self.notes(self.plan(["release:patch"]))
        self.assertIn("release:patch", notes)

    def test_comparison_link(self) -> None:
        self.released()
        self.repo.commit("fix: x")
        env_result = subprocess.run(
            [sys.executable, str(PLAN), "--repo-dir", str(self.repo.path),
             "--out-dir", str(self.out)],
            check=True, capture_output=True, text=True,
            env={**os.environ, "GITHUB_OUTPUT": "", "GITHUB_REPOSITORY": "acme/thing",
                 "GITHUB_SERVER_URL": "https://github.com"})
        notes = Path(json.loads(env_result.stdout)["notes_file"]).read_text()
        self.assertIn("https://github.com/acme/thing/compare/v1.2.3...v1.2.4", notes)


class Outputs(PlanTest):
    def test_writes_github_output(self) -> None:
        self.released()
        self.repo.commit("feat: x")
        output = Path(self.tmp.name) / "gh_output"
        subprocess.run(
            [sys.executable, str(PLAN), "--repo-dir", str(self.repo.path),
             "--out-dir", str(self.out)],
            check=True, capture_output=True, text=True,
            env={**os.environ, "GITHUB_OUTPUT": str(output)})
        text = output.read_text()
        match = re.search(r"^notes<<(\S+)\n(.*?)\n\1$", text, re.M | re.S)
        self.assertIsNotNone(match)
        assert match is not None
        self.assertIn("### Features", match.group(2))
        self.assertNotIn(match.group(1), match.group(2))
        lines = dict(line.split("=", 1) for line in text[:match.start()].splitlines())
        self.assertEqual(lines["release"], "true")
        self.assertEqual(lines["version"], "1.3.0")
        self.assertEqual(lines["tag"], "v1.3.0")
        self.assertEqual(lines["major-tag"], "v1")
        self.assertEqual(lines["prerelease"], "false")
        self.assertEqual(lines["previous-tag"], "v1.2.3")
        self.assertTrue(Path(lines["notes-file"]).is_file())
        self.assertNotIn("\n", lines["reason"])


if __name__ == "__main__":
    unittest.main()
