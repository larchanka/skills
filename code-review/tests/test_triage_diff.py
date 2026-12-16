#!/usr/bin/env python3
"""Unit tests for code-review/scripts/triage_diff.py."""

from __future__ import annotations

import io
import json
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

SCRIPTS_DIR = Path(__file__).resolve().parent.parent / "scripts"
sys.path.insert(0, str(SCRIPTS_DIR))

import triage_diff  # noqa: E402


def _make_diff(path: str, added: int = 0, deleted: int = 0) -> str:
    """Build a minimal valid unified diff for a single file."""
    old_count = deleted if deleted > 0 else 1
    new_count = added if added > 0 else 1
    lines = [
        f"diff --git a/{path} b/{path}",
        "index 1111111..2222222 100644",
        f"--- a/{path}",
        f"+++ b/{path}",
        f"@@ -1,{old_count} +1,{new_count} @@",
    ]
    for i in range(deleted):
        lines.append(f"-old line {i + 1}")
    for i in range(added):
        lines.append(f"+new line {i + 1}")
    return "\n".join(lines) + "\n"


class TestChangeSizing(unittest.TestCase):
    """Tests for change sizing calculation and classification thresholds."""

    def test_classifies_sizing_thresholds(self) -> None:
        cases = [
            (50, 50, "good"),        # 100 total -> good
            (60, 41, "acceptable"),  # 101 total -> acceptable
            (200, 100, "acceptable"),  # 300 total -> acceptable
            (200, 101, "large"),     # 301 total -> large
            (500, 499, "large"),     # 999 total -> large
            (600, 400, "too_large"),  # 1000 total -> too_large
        ]
        for added, deleted, expected_class in cases:
            with self.subTest(added=added, deleted=deleted):
                diff = _make_diff("src/app.py", added=added, deleted=deleted)
                report = triage_diff.analyze_diff(diff)
                sizing = report["sizing"]
                self.assertEqual(sizing["files_changed"], 1)
                self.assertEqual(sizing["lines_added"], added)
                self.assertEqual(sizing["lines_deleted"], deleted)
                self.assertEqual(sizing["total_lines"], added + deleted)
                self.assertEqual(sizing["classification"], expected_class)

    def test_counts_added_and_deleted_lines_starting_with_double_plus_or_minus_inside_hunk(self) -> None:
        diff = "\n".join([
            "diff --git a/docs/notes.md b/docs/notes.md",
            "index 1111111..2222222 100644",
            "--- a/docs/notes.md",
            "+++ b/docs/notes.md",
            "@@ -1,2 +1,2 @@",
            "--- old section",
            "+++ TODO: new section",
            " context line",
        ]) + "\n"

        report = triage_diff.analyze_diff(diff)
        sizing = report["sizing"]
        self.assertEqual(sizing["lines_added"], 1)
        self.assertEqual(sizing["lines_deleted"], 1)
        self.assertEqual(sizing["total_lines"], 2)
        self.assertEqual(len(report["smells"]), 1)
        self.assertEqual(report["smells"][0]["line"], 1)
        self.assertEqual(report["smells"][0]["category"], "marker")


class TestFileGrowthBoundary(unittest.TestCase):
    """Tests for the 1,000-line file-growth boundary check."""

    def test_flags_crossed_1000_and_grew_over_1000(self) -> None:
        diff = (
            _make_diff("src/crossed.py", added=10)
            + _make_diff("src/already_big.py", added=5)
            + _make_diff("src/normal.py", added=10)
            + _make_diff("src/shrank.py", deleted=20)
        )
        line_counts = {
            "src/crossed.py": (995, 1005),
            "src/already_big.py": (1050, 1055),
            "src/normal.py": (100, 110),
            "src/shrank.py": (1020, 1000),
        }
        report = triage_diff.analyze_diff(diff, line_counts=line_counts)
        by_file = {entry["file"]: entry for entry in report["file_growth"]}

        self.assertTrue(by_file["src/crossed.py"]["crossed_1000"])
        self.assertFalse(by_file["src/crossed.py"]["grew_over_1000"])

        self.assertFalse(by_file["src/already_big.py"]["crossed_1000"])
        self.assertTrue(by_file["src/already_big.py"]["grew_over_1000"])

        self.assertFalse(by_file["src/normal.py"]["crossed_1000"])
        self.assertFalse(by_file["src/normal.py"]["grew_over_1000"])

        self.assertFalse(by_file["src/shrank.py"]["crossed_1000"])
        self.assertFalse(by_file["src/shrank.py"]["grew_over_1000"])


class TestSmellScan(unittest.TestCase):
    """Tests for added-line suppression, debug, marker, and secret scanning."""

    def test_detects_smells_with_line_numbers_and_redacts_secrets(self) -> None:
        raw_aws = "AKIA" + "IOSFODNN7EXAMPLE"
        raw_ghp = "ghp_" + "1234567890abcdef1234567890abcdef1234"
        raw_sk = "sk-" + "proj1234567890abcdef1234567890"
        diff = "\n".join([
            "diff --git a/src/ui.ts b/src/ui.ts",
            "index 1111111..2222222 100644",
            "--- a/src/ui.ts",
            "+++ b/src/ui.ts",
            "@@ -10,4 +10,9 @@",
            " const keep = 1;",
            "-// TODO: old deleted todo should be ignored",
            "+// @ts-ignore next line",
            "+// @ts-expect-error intentional",
            "+// eslint-disable-next-line no-console",
            "+console.log('debug');",
            "+debugger;",
            "+// FIXME: clean this up",
            f"+const awsKey = '{raw_aws}';",
            f"+const ghToken = '{raw_ghp}';",
            f"+const apiKey = '{raw_sk}';",
            "diff --git a/src/py_mod.py b/src/py_mod.py",
            "index 1111111..2222222 100644",
            "--- a/src/py_mod.py",
            "+++ b/src/py_mod.py",
            "@@ -1,1 +1,4 @@",
            "+x = 1  # noqa: E501",
            "+y = 2  # type: ignore[assignment]",
            "+# XXX: temporary hack",
            "+PEM = '-----BEGIN RSA PRIVATE KEY-----'",
        ]) + "\n"

        report = triage_diff.analyze_diff(diff)
        smells = report["smells"]

        # Deleted line TODO must not be reported
        self.assertFalse(any("old deleted todo" in s["snippet"] for s in smells))

        # Check line numbers in src/ui.ts (hunk starts at +10, line 10 is context 'const keep = 1;')
        ui_smells = [s for s in smells if s["file"] == "src/ui.ts"]
        self.assertEqual([s["line"] for s in ui_smells], [11, 12, 13, 14, 15, 16, 17, 18, 19])
        self.assertEqual(
            [s["category"] for s in ui_smells],
            [
                "suppression",
                "suppression",
                "suppression",
                "debug",
                "debug",
                "marker",
                "secret",
                "secret",
                "secret",
            ],
        )

        # Ensure raw secrets are redacted in snippets
        secret_snippets = [s["snippet"] for s in ui_smells if s["category"] == "secret"]
        for raw in (raw_aws, raw_ghp, raw_sk):
            self.assertFalse(any(raw in snip for snip in secret_snippets))
        self.assertTrue(all("[REDACTED]" in snip for snip in secret_snippets))

        # Check src/py_mod.py
        py_smells = [s for s in smells if s["file"] == "src/py_mod.py"]
        self.assertEqual([s["line"] for s in py_smells], [1, 2, 3, 4])
        self.assertEqual(
            [s["category"] for s in py_smells],
            ["suppression", "suppression", "marker", "secret"],
        )
        self.assertIn("[REDACTED]", py_smells[3]["snippet"])
        self.assertNotIn("-----BEGIN RSA PRIVATE KEY-----", py_smells[3]["snippet"])

    def test_redacts_secrets_in_non_secret_smell_snippets(self) -> None:
        raw_aws = "AKIA" + "IOSFODNN7EXAMPLE"
        raw_ghp = "ghp_" + "1234567890abcdef1234567890abcdef1234"
        diff = "\n".join([
            "diff --git a/src/mixed.py b/src/mixed.py",
            "index 1111111..2222222 100644",
            "--- a/src/mixed.py",
            "+++ b/src/mixed.py",
            "@@ -1,1 +1,2 @@",
            f"+# TODO: remove {raw_aws}",
            f"+console.log('{raw_ghp}');  // @ts-ignore",
        ]) + "\n"

        report = triage_diff.analyze_diff(diff)
        smells = report["smells"]
        categories = [s["category"] for s in smells]
        self.assertEqual(categories, ["marker", "secret", "suppression", "debug", "secret"])
        for s in smells:
            self.assertNotIn(raw_aws, s["snippet"])
            self.assertNotIn(raw_ghp, s["snippet"])
            self.assertIn("[REDACTED]", s["snippet"])


class TestSignals(unittest.TestCase):
    """Tests for test-to-code and dependency discipline signals."""

    def test_flags_source_without_tests(self) -> None:
        diff = _make_diff("src/service.py", added=5) + _make_diff("README.md", added=2)
        report = triage_diff.analyze_diff(diff)
        sig = report["test_signal"]
        self.assertEqual(sig["source_files"], ["src/service.py"])
        self.assertEqual(sig["test_files"], [])
        self.assertEqual(sig["docs_config_files"], ["README.md"])
        self.assertTrue(sig["missing_tests"])

    def test_does_not_flag_when_tests_or_only_docs_changed(self) -> None:
        with_tests = _make_diff("src/service.ts", added=5) + _make_diff("src/service.test.ts", added=5)
        self.assertFalse(triage_diff.analyze_diff(with_tests)["test_signal"]["missing_tests"])

        docs_only = _make_diff("docs/guide.md", added=10) + _make_diff("config.yaml", added=1)
        self.assertFalse(triage_diff.analyze_diff(docs_only)["test_signal"]["missing_tests"])

    def test_flags_dependency_manifests_and_lockfiles(self) -> None:
        manifests = [
            "package.json",
            "frontend/package-lock.json",
            "pnpm-lock.yaml",
            "yarn.lock",
            "requirements.txt",
            "requirements-dev.txt",
            "pyproject.toml",
            "poetry.lock",
            "go.mod",
            "go.sum",
            "Cargo.toml",
            "Cargo.lock",
        ]
        diff = "".join(_make_diff(p, added=1) for p in manifests) + _make_diff("src/app.py", added=1)
        report = triage_diff.analyze_diff(diff)
        dep_sig = report["dependency_signal"]
        self.assertTrue(dep_sig["has_dependency_changes"])
        self.assertEqual(dep_sig["files"], manifests)

        clean_report = triage_diff.analyze_diff(_make_diff("src/app.py", added=1))
        self.assertFalse(clean_report["dependency_signal"]["has_dependency_changes"])
        self.assertEqual(clean_report["dependency_signal"]["files"], [])


def _git(repo: Path, *args: str) -> str:
    result = subprocess.run(
        ["git", "-C", str(repo), *args],
        check=True,
        capture_output=True,
        text=True,
    )
    return result.stdout


def _init_repo(repo: Path) -> None:
    _git(repo, "init", "-b", "main")
    _git(repo, "config", "user.email", "test@example.com")
    _git(repo, "config", "user.name", "Test User")
    (repo / "app.py").write_text("".join(f"line_{i} = {i}\n" for i in range(995)), encoding="utf-8")
    _git(repo, "add", "app.py")
    _git(repo, "commit", "-m", "initial")


class TestGitAndCliIntegration(unittest.TestCase):
    """Integration tests against real temporary git repos and CLI flags."""

    def test_working_mode_with_untracked_and_1000_line_crossing(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            _init_repo(repo)

            # Modify app.py from 995 lines -> 1005 lines
            with (repo / "app.py").open("a", encoding="utf-8") as fh:
                for i in range(10):
                    fh.write(f"extra_{i} = {i}  # TODO: review\n")

            # Add untracked file
            (repo / "new_helper.py").write_text("def f():\n    return 1\n", encoding="utf-8")

            # Without --include-untracked
            buf = io.StringIO()
            with redirect_stdout(buf):
                rc = triage_diff.main(["--repo", str(repo), "--mode", "working", "--json"])
            self.assertEqual(rc, 0)
            data = json.loads(buf.getvalue())
            self.assertEqual(data["sizing"]["files_changed"], 1)
            self.assertEqual(data["sizing"]["lines_added"], 10)
            self.assertTrue(data["file_growth"][0]["crossed_1000"])
            self.assertEqual(data["file_growth"][0]["pre_lines"], 995)
            self.assertEqual(data["file_growth"][0]["post_lines"], 1005)
            self.assertEqual(len(data["smells"]), 10)
            self.assertTrue(data["test_signal"]["missing_tests"])

            # With --include-untracked
            buf2 = io.StringIO()
            with redirect_stdout(buf2):
                rc2 = triage_diff.main([
                    "--repo", str(repo), "--mode", "working", "--include-untracked", "--json",
                ])
            self.assertEqual(rc2, 0)
            data2 = json.loads(buf2.getvalue())
            self.assertEqual(data2["sizing"]["files_changed"], 2)
            self.assertEqual(data2["sizing"]["lines_added"], 12)

    def test_staged_mode_ignores_unstaged_changes(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            _init_repo(repo)

            (repo / "staged.py").write_text("x = 1\n", encoding="utf-8")
            _git(repo, "add", "staged.py")
            with (repo / "app.py").open("a", encoding="utf-8") as fh:
                fh.write("unstaged = True\n")

            buf = io.StringIO()
            with redirect_stdout(buf):
                rc = triage_diff.main(["--repo", str(repo), "--mode", "staged", "--json"])
            self.assertEqual(rc, 0)
            data = json.loads(buf.getvalue())
            self.assertEqual(data["sizing"]["files_changed"], 1)
            self.assertEqual(data["sizing"]["lines_added"], 1)
            self.assertEqual(data["test_signal"]["source_files"], ["staged.py"])

    def test_base_branch_diff_and_markdown_output(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            _init_repo(repo)
            _git(repo, "checkout", "-b", "feature/test")
            (repo / "package.json").write_text('{"name": "x"}\n', encoding="utf-8")
            (repo / "feature.py").write_text("x = 1  # noqa\n", encoding="utf-8")
            _git(repo, "add", "package.json", "feature.py")
            _git(repo, "commit", "-m", "add feature")

            buf = io.StringIO()
            with redirect_stdout(buf):
                rc = triage_diff.main(["--repo", str(repo), "--base", "main"])
            self.assertEqual(rc, 0)
            out = buf.getvalue()
            self.assertIn("Change Sizing", out)
            self.assertIn("package.json", out)
            self.assertIn("feature.py", out)
            self.assertIn("suppression", out)

    def test_pr_mode_invokes_gh_pr_diff(self) -> None:
        sample_diff = _make_diff("src/pr_file.py", added=3)
        fake_proc = subprocess.CompletedProcess(
            args=["gh", "pr", "diff", "42"],
            returncode=0,
            stdout=sample_diff,
            stderr="",
        )
        with patch("triage_diff.subprocess.run", return_value=fake_proc) as mock_run:
            buf = io.StringIO()
            with redirect_stdout(buf):
                rc = triage_diff.main(["--pr", "42", "--json"])
        self.assertEqual(rc, 0)
        mock_run.assert_called_once()
        cmd = mock_run.call_args[0][0]
        self.assertEqual(cmd, ["gh", "pr", "diff", "42"])
        data = json.loads(buf.getvalue())
        self.assertEqual(data["sizing"]["lines_added"], 3)


if __name__ == "__main__":
    unittest.main()
