"""Static checks for the shared actions and this repository's workflows.

Needs PyYAML and shellcheck; with CHECK_TOOLS_REQUIRED=1 (as in CI) a missing tool
fails instead of skipping.
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

try:
    import yaml
except ImportError:  # pragma: no cover - depends on the machine
    yaml = None  # type: ignore[assignment]

ROOT = Path(__file__).resolve().parent.parent
FILES = sorted([*ROOT.glob("actions/*/action.yml"), *ROOT.glob(".github/workflows/*.yml")])
PINNED = re.compile(r"^[\w.-]+/[\w.-]+(/[\w./-]+)?@[0-9a-f]{40}$")
REQUIRED = os.environ.get("CHECK_TOOLS_REQUIRED") == "1"


def need(ok: bool, what: str) -> None:
    if not ok:
        if REQUIRED:
            raise AssertionError(f"{what} is required")
        raise unittest.SkipTest(f"{what} is not installed")


def steps(doc: dict) -> list[dict]:
    if "runs" in doc:
        return doc["runs"].get("steps", [])
    out: list[dict] = []
    for job in doc.get("jobs", {}).values():
        out.extend(job.get("steps", []))
    return out


def jobs_uses(doc: dict) -> list[str]:
    return [job["uses"] for job in doc.get("jobs", {}).values() if "uses" in job]


class Workflows(unittest.TestCase):
    def setUp(self) -> None:
        need(yaml is not None, "PyYAML")
        self.docs = {path: yaml.safe_load(path.read_text()) for path in FILES}

    def test_there_is_something_to_check(self) -> None:
        names = {p.relative_to(ROOT).as_posix() for p in FILES}
        self.assertIn("actions/release-plan/action.yml", names)
        self.assertIn("actions/release-publish/action.yml", names)

    def test_actions_are_pinned_by_commit(self) -> None:
        for path, doc in self.docs.items():
            for uses in [s["uses"] for s in steps(doc) if "uses" in s] + jobs_uses(doc):
                if uses.startswith("./"):
                    continue
                with self.subTest(file=path.name, uses=uses):
                    self.assertRegex(uses, PINNED)

    def test_no_expressions_inside_run(self) -> None:
        # Values reach shell only through env:, so nothing is pasted into a script.
        for path, doc in self.docs.items():
            for step in steps(doc):
                if "run" in step:
                    with self.subTest(file=path.name, step=step.get("name", step.get("id"))):
                        self.assertNotIn("${{", step["run"])

    def test_composite_run_steps_name_a_shell(self) -> None:
        for path, doc in self.docs.items():
            if "runs" in doc:
                for step in steps(doc):
                    if "run" in step:
                        self.assertEqual(step.get("shell"), "bash", path)

    def test_workflows_start_read_only(self) -> None:
        for path, doc in self.docs.items():
            if "jobs" in doc:
                self.assertEqual(doc.get("permissions"), {"contents": "read"}, path)

    def test_checkouts_do_not_keep_credentials(self) -> None:
        for path, doc in self.docs.items():
            for step in steps(doc):
                if str(step.get("uses", "")).startswith("actions/checkout@"):
                    with self.subTest(file=path.name):
                        self.assertIs((step.get("with") or {}).get("persist-credentials"), False)

    def test_run_blocks_pass_shellcheck(self) -> None:
        need(shutil.which("shellcheck") is not None, "shellcheck")
        for path, doc in self.docs.items():
            for index, step in enumerate(steps(doc)):
                if "run" not in step:
                    continue
                with self.subTest(file=path.name, step=step.get("name", index)):
                    with tempfile.NamedTemporaryFile("w", suffix=".sh") as script:
                        script.write("#!/usr/bin/env bash\n" + step["run"])
                        script.flush()
                        result = subprocess.run(["shellcheck", "-s", "bash", script.name],
                                                capture_output=True, text=True)
                    self.assertEqual(result.returncode, 0, result.stdout)


if __name__ == "__main__":
    unittest.main()
