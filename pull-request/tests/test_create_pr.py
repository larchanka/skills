#!/usr/bin/env python3
"""Unit tests for pull-request/scripts/create_pr.py."""

import io
import json
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

SKILL_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(SKILL_ROOT / "scripts"))

import create_pr  # noqa: E402


class CommitValidationTestCase(unittest.TestCase):
    """Tests for commit message and plan validation."""

    def test_valid_commit_messages_pass(self):
        valid_feat = (
            "feat(auth): Add login rate limiting\n\n"
            "This change adds rate limiting to prevent brute force attacks."
        )
        valid_docs = "docs(readme): Update installation instructions"
        self.assertEqual(create_pr.validate_commit_message(valid_feat), [])
        self.assertEqual(create_pr.validate_commit_message(valid_docs), [])

    def test_rejects_invalid_type_and_long_header(self):
        bad_type = "feature(api): Add endpoint\n\nBody text."
        long_header = "docs: " + ("A" * 70)
        self.assertTrue(create_pr.validate_commit_message(bad_type))
        self.assertTrue(create_pr.validate_commit_message(long_header))

    def test_rejects_subject_lowercase_trailing_period_and_past_tense_or_gerund(self):
        lowercase = "docs: update readme"
        trailing_dot = "docs: Update readme."
        past_tense = "docs: Updated readme"
        gerund = "docs: Adding readme"
        self.assertTrue(create_pr.validate_commit_message(lowercase))
        self.assertTrue(create_pr.validate_commit_message(trailing_dot))
        self.assertTrue(create_pr.validate_commit_message(past_tense))
        self.assertTrue(create_pr.validate_commit_message(gerund))

    def test_rejects_whitespace_only_subject_without_crashing(self):
        errors = create_pr.validate_commit_message("docs:  ")
        self.assertTrue(errors)

    def test_requires_body_for_feat_fix_and_refactor(self):
        for commit_type in ("feat", "fix", "refactor"):
            msg = f"{commit_type}(core): Handle edge case"
            errors = create_pr.validate_commit_message(msg)
            self.assertTrue(errors, f"Expected body error for {commit_type}")

    def test_rejects_secrets_in_commit_message(self):
        secret_msg = "docs: Add config\n\nAKIAIOSFODNN7EXAMPLE"
        token_msg = "docs: Add config\n\nghp_1234567890abcdef1234567890abcdef1234"
        self.assertTrue(create_pr.validate_commit_message(secret_msg))
        self.assertTrue(create_pr.validate_commit_message(token_msg))

    def test_validate_plan_rejects_empty_commits_or_empty_files(self):
        with self.assertRaises(ValueError):
            create_pr.validate_plan({"commits": [], "pr": {"title": "T", "body": "B"}})
        with self.assertRaises(ValueError):
            create_pr.validate_plan(
                {
                    "commits": [{"files": [], "message": "docs: Update readme"}],
                    "pr": {"title": "T", "body": "B"},
                }
            )

    def test_validate_plan_rejects_invalid_pr_base_or_draft_types(self):
        base_commit = [{"files": ["README.md"], "message": "docs: Update readme"}]
        for bad_pr in (
            {"title": "T", "base": ""},
            {"title": "T", "base": "   "},
            {"title": "T", "base": 123},
            {"title": "T", "draft": "true"},
            {"title": "T", "draft": 1},
        ):
            with self.assertRaises(ValueError, msg=f"Expected ValueError for {bad_pr}"):
                create_pr.validate_plan({"commits": base_commit, "pr": bad_pr})

        # None for pr.base and bool for pr.draft should be accepted
        create_pr.validate_plan({"commits": base_commit, "pr": {"title": "T", "base": None, "draft": False}})


def _init_git_repo(root: Path, branch: str = "main") -> None:
    """Create a minimal git repository with an initial commit."""
    root.mkdir(parents=True, exist_ok=True)
    subprocess.run(["git", "init", "-b", branch], cwd=root, check=True, capture_output=True)
    subprocess.run(["git", "config", "user.name", "Test User"], cwd=root, check=True, capture_output=True)
    subprocess.run(["git", "config", "user.email", "test@example.com"], cwd=root, check=True, capture_output=True)
    (root / "README.md").write_text("# Test\n", encoding="utf-8")
    subprocess.run(["git", "add", "README.md"], cwd=root, check=True, capture_output=True)
    subprocess.run(["git", "commit", "-m", "init"], cwd=root, check=True, capture_output=True)


class CreatePrExecutionTestCase(unittest.TestCase):
    """Tests for run_create_pr dry-run and execution."""

    def test_dry_run_plans_commands_without_mutating_repo(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            _init_git_repo(repo, branch="main")
            (repo / "README.md").write_text("# Updated\n", encoding="utf-8")

            plan = {
                "branch": "docs/update-readme",
                "commits": [
                    {"files": ["README.md"], "message": "docs(readme): Update header"}
                ],
                "pr": {"title": "Update README", "body": "Updates the header.", "draft": True},
            }

            result = create_pr.run_create_pr(plan, repo=repo, dry_run=True)

            self.assertTrue(result["dry_run"])
            self.assertEqual(result["branch"], "docs/update-readme")
            self.assertEqual(result["base"], "main")
            self.assertIsNone(result["pr_url"])
            self.assertEqual(
                result["commands"],
                [
                    ["git", "checkout", "-b", "docs/update-readme"],
                    ["git", "add", "--", "README.md"],
                    ["git", "commit", "-m", "docs(readme): Update header"],
                    ["git", "push", "-u", "origin", "docs/update-readme"],
                    [
                        "gh",
                        "pr",
                        "create",
                        "--title",
                        "Update README",
                        "--body",
                        "Updates the header.",
                        "--base",
                        "main",
                        "--draft",
                    ],
                ],
            )
            # Verify repo was not mutated
            current_branch = subprocess.run(
                ["git", "rev-parse", "--abbrev-ref", "HEAD"],
                cwd=repo,
                text=True,
                capture_output=True,
                check=True,
            ).stdout.strip()
            self.assertEqual(current_branch, "main")

    def test_executes_commits_push_and_pr_create_on_bare_remote(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            bare = base / "remote.git"
            subprocess.run(["git", "init", "--bare", "-b", "main", str(bare)], check=True, capture_output=True)

            repo = base / "local"
            _init_git_repo(repo, branch="main")
            subprocess.run(["git", "remote", "add", "origin", str(bare)], cwd=repo, check=True, capture_output=True)
            subprocess.run(["git", "push", "-u", "origin", "main"], cwd=repo, check=True, capture_output=True)
            subprocess.run(
                ["git", "symbolic-ref", "refs/remotes/origin/HEAD", "refs/remotes/origin/main"],
                cwd=repo,
                check=True,
                capture_output=True,
            )

            (repo / "feature.py").write_text("print('hi')\n", encoding="utf-8")
            (repo / "README.md").write_text("# Updated\n", encoding="utf-8")

            gh_calls: list[list[str]] = []

            def fake_runner(cmd: list[str], cwd: Path) -> subprocess.CompletedProcess[str]:
                if cmd[0] == "gh":
                    gh_calls.append(cmd)
                    return subprocess.CompletedProcess(
                        cmd, 0, stdout="https://github.com/org/repo/pull/42\n", stderr=""
                    )
                return subprocess.run(cmd, cwd=cwd, text=True, capture_output=True, check=False)

            plan = {
                "branch": "feat/hello",
                "commits": [
                    {
                        "files": ["feature.py"],
                        "message": "feat(cli): Add hello script\n\nThis change adds a greeting script.",
                    },
                    {
                        "files": ["-A"],
                        "message": "docs(readme): Update project title",
                    },
                ],
                "pr": {"title": "Add hello script", "body": "Adds greeting script and updates README."},
            }

            result = create_pr.run_create_pr(plan, repo=repo, runner=fake_runner)

            self.assertFalse(result["dry_run"])
            self.assertEqual(result["branch"], "feat/hello")
            self.assertEqual(result["base"], "main")
            self.assertEqual(result["pr_url"], "https://github.com/org/repo/pull/42")
            self.assertEqual(len(gh_calls), 1)
            self.assertIn("--base", gh_calls[0])

            log = subprocess.run(
                ["git", "log", "--oneline", "-n", "2"],
                cwd=repo,
                text=True,
                capture_output=True,
                check=True,
            ).stdout
            self.assertIn("docs(readme): Update project title", log)
            self.assertIn("feat(cli): Add hello script", log)

            remote_refs = subprocess.run(
                ["git", "ls-remote", "--heads", str(bare), "feat/hello"],
                text=True,
                capture_output=True,
                check=True,
            ).stdout
            self.assertIn("refs/heads/feat/hello", remote_refs)

    def test_gh_auth_failure_returns_actionable_error(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            bare = base / "remote.git"
            subprocess.run(["git", "init", "--bare", "-b", "main", str(bare)], check=True, capture_output=True)
            repo = base / "local"
            _init_git_repo(repo, branch="main")
            subprocess.run(["git", "remote", "add", "origin", str(bare)], cwd=repo, check=True, capture_output=True)
            subprocess.run(["git", "push", "-u", "origin", "main"], cwd=repo, check=True, capture_output=True)

            subprocess.run(["git", "checkout", "-b", "docs/fix"], cwd=repo, check=True, capture_output=True)
            (repo / "README.md").write_text("# Fix\n", encoding="utf-8")

            def auth_fail_runner(cmd: list[str], cwd: Path) -> subprocess.CompletedProcess[str]:
                if cmd[:3] == ["gh", "pr", "create"]:
                    return subprocess.CompletedProcess(
                        cmd, 1, stdout="", stderr="To get started with GitHub CLI, please run:  gh auth login"
                    )
                if cmd[0] == "gh":
                    return subprocess.CompletedProcess(cmd, 1, stdout="", stderr="not logged in")
                return subprocess.run(cmd, cwd=cwd, text=True, capture_output=True, check=False)

            plan = {
                "commits": [{"files": ["README.md"], "message": "docs: Fix header"}],
                "pr": {"title": "Fix header", "body": "Fixes header."},
            }

            with self.assertRaises(RuntimeError) as ctx:
                create_pr.run_create_pr(plan, repo=repo, runner=auth_fail_runner)
            self.assertIn("gh auth login", str(ctx.exception))

    def test_omitted_branch_on_protected_branch_fails_without_mutation(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            _init_git_repo(repo, branch="main")
            (repo / "README.md").write_text("# Changed\n", encoding="utf-8")

            plan = {
                "commits": [{"files": ["README.md"], "message": "docs: Update header"}],
                "pr": {"title": "Update", "body": "Body"},
            }
            with self.assertRaises(ValueError):
                create_pr.run_create_pr(plan, repo=repo, dry_run=True)

    def test_explicit_protected_branch_fails_without_mutation(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            _init_git_repo(repo, branch="main")
            (repo / "README.md").write_text("# Changed\n", encoding="utf-8")

            for protected in ("main", "master", "HEAD"):
                plan = {
                    "branch": protected,
                    "commits": [{"files": ["README.md"], "message": "docs: Update header"}],
                    "pr": {"title": "Update", "body": "Body"},
                }
                with self.assertRaises(ValueError):
                    create_pr.run_create_pr(plan, repo=repo, dry_run=True)


class CreatePrCliTestCase(unittest.TestCase):
    """Tests for create_pr.py CLI entrypoint."""

    def test_cli_plan_file_dry_run_json_output(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            repo = root / "repo"
            _init_git_repo(repo, branch="main")
            (repo / "README.md").write_text("# Updated\n", encoding="utf-8")

            plan_path = root / "plan.json"
            plan_path.write_text(
                json.dumps(
                    {
                        "branch": "docs/cli-test",
                        "commits": [{"files": ["README.md"], "message": "docs: Update readme"}],
                        "pr": {"title": "Update readme", "body": "Updates readme."},
                    }
                ),
                encoding="utf-8",
            )

            buf = io.StringIO()
            with redirect_stdout(buf):
                exit_code = create_pr.main(
                    ["--plan", str(plan_path), "--repo", str(repo), "--dry-run", "--json"]
                )

            self.assertEqual(exit_code, 0)
            payload = json.loads(buf.getvalue())
            self.assertTrue(payload["dry_run"])
            self.assertEqual(payload["branch"], "docs/cli-test")

    def test_cli_plan_json_stdin_and_validation_error_exit_code(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            _init_git_repo(repo, branch="main")

            bad_plan = json.dumps(
                {
                    "branch": "feat/bad",
                    "commits": [{"files": ["README.md"], "message": "feat: missing body"}],
                    "pr": {"title": "Bad", "body": "Body"},
                }
            )
            buf = io.StringIO()
            with redirect_stdout(buf):
                exit_code = create_pr.main(
                    ["--plan-json", "-", "--repo", str(repo), "--dry-run", "--json"],
                    stdin=io.StringIO(bad_plan),
                )
            self.assertEqual(exit_code, 1)
            err_payload = json.loads(buf.getvalue())
            self.assertIn("error", err_payload)


if __name__ == "__main__":
    unittest.main()
