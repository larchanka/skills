#!/usr/bin/env python3
"""Unit tests for pull-request/scripts/preflight.py."""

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

import preflight  # noqa: E402


def _init_git_repo(root: Path, branch: str = "main") -> None:
    """Create a minimal git repository with an initial commit."""
    root.mkdir(parents=True, exist_ok=True)
    subprocess.run(["git", "init", "-b", branch], cwd=root, check=True, capture_output=True)
    subprocess.run(["git", "config", "user.name", "Test User"], cwd=root, check=True, capture_output=True)
    subprocess.run(["git", "config", "user.email", "test@example.com"], cwd=root, check=True, capture_output=True)
    (root / "README.md").write_text("# Test\n", encoding="utf-8")
    subprocess.run(["git", "add", "README.md"], cwd=root, check=True, capture_output=True)
    subprocess.run(["git", "commit", "-m", "init"], cwd=root, check=True, capture_output=True)


class PreflightTestCase(unittest.TestCase):
    """Tests for preflight.py public CLI and run_preflight API."""

    def test_clean_repo_on_protected_branch_json_output(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            _init_git_repo(repo, branch="main")

            buf = io.StringIO()
            with redirect_stdout(buf):
                exit_code = preflight.main(["--repo", str(repo), "--json"])

            self.assertEqual(exit_code, 0)
            data = json.loads(buf.getvalue())
            self.assertEqual(data["branch"]["name"], "main")
            self.assertTrue(data["branch"]["is_protected"])
            self.assertEqual(data["status"], {"staged": [], "unstaged": [], "untracked": []})

    def test_status_categorizes_staged_unstaged_untracked_and_feature_branch(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            _init_git_repo(repo, branch="main")
            (repo / "both.txt").write_text("v1\n", encoding="utf-8")
            (repo / "old.txt").write_text("old\n", encoding="utf-8")
            subprocess.run(["git", "add", "both.txt", "old.txt"], cwd=repo, check=True, capture_output=True)
            subprocess.run(["git", "commit", "-m", "add files"], cwd=repo, check=True, capture_output=True)

            subprocess.run(["git", "checkout", "-b", "feat/demo"], cwd=repo, check=True, capture_output=True)

            # Staged only
            (repo / "staged.txt").write_text("staged\n", encoding="utf-8")
            subprocess.run(["git", "add", "staged.txt"], cwd=repo, check=True, capture_output=True)

            # Renamed (staged)
            subprocess.run(["git", "mv", "old.txt", "new.txt"], cwd=repo, check=True, capture_output=True)

            # Staged + unstaged
            (repo / "both.txt").write_text("v2\n", encoding="utf-8")
            subprocess.run(["git", "add", "both.txt"], cwd=repo, check=True, capture_output=True)
            (repo / "both.txt").write_text("v3\n", encoding="utf-8")

            # Unstaged only
            (repo / "README.md").write_text("# Updated\n", encoding="utf-8")

            # Untracked
            (repo / "untracked.txt").write_text("new\n", encoding="utf-8")

            data = preflight.run_preflight(repo)
            self.assertEqual(data["branch"], {"name": "feat/demo", "is_protected": False})
            self.assertEqual(sorted(data["status"]["staged"]), ["both.txt", "new.txt", "staged.txt"])
            self.assertEqual(sorted(data["status"]["unstaged"]), ["README.md", "both.txt"])
            self.assertEqual(data["status"]["untracked"], ["untracked.txt"])

    def test_remotes_and_base_branch_from_origin_head(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            bare = base / "remote.git"
            subprocess.run(["git", "init", "--bare", "-b", "develop", str(bare)], check=True, capture_output=True)

            repo = base / "local"
            _init_git_repo(repo, branch="develop")
            subprocess.run(["git", "remote", "add", "origin", str(bare)], cwd=repo, check=True, capture_output=True)
            subprocess.run(["git", "push", "-u", "origin", "develop"], cwd=repo, check=True, capture_output=True)
            subprocess.run(
                ["git", "symbolic-ref", "refs/remotes/origin/HEAD", "refs/remotes/origin/develop"],
                cwd=repo,
                check=True,
                capture_output=True,
            )

            data = preflight.run_preflight(repo)
            self.assertEqual(
                data["remotes"],
                {"origin": {"fetch": str(bare), "push": str(bare)}},
            )
            self.assertEqual(data["default_base_branch"], "develop")

    def test_base_branch_fallback_to_gh_repo_view_and_main_master(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            _init_git_repo(repo, branch="feature/x")
            # No origin/HEAD; gh repo view returns 'trunk'
            def fake_runner_gh(cmd, cwd):
                if cmd[:2] == ["gh", "repo"]:
                    return subprocess.CompletedProcess(cmd, 0, stdout="trunk\n", stderr="")
                if cmd[:2] == ["gh", "auth"]:
                    return subprocess.CompletedProcess(cmd, 0, stdout="Logged in\n", stderr="")
                return subprocess.run(cmd, cwd=cwd, text=True, capture_output=True, check=False)

            data = preflight.run_preflight(repo, run_cmd=fake_runner_gh)
            self.assertEqual(data["default_base_branch"], "trunk")

            # Now simulate gh missing, with 'master' branch present
            subprocess.run(["git", "branch", "master"], cwd=repo, check=True, capture_output=True)

            def fake_runner_no_gh(cmd, cwd):
                if cmd[0] == "gh":
                    raise FileNotFoundError("gh not found")
                return subprocess.run(cmd, cwd=cwd, text=True, capture_output=True, check=False)

            data2 = preflight.run_preflight(repo, run_cmd=fake_runner_no_gh)
            self.assertEqual(data2["default_base_branch"], "master")

    def test_gh_auth_status_states(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            _init_git_repo(repo, branch="feat/auth")

            def run_with_gh(returncode: int, stdout: str = "", stderr: str = "", missing: bool = False):
                def _runner(cmd, cwd):
                    if cmd[:2] == ["gh", "auth"]:
                        if missing:
                            raise FileNotFoundError("gh")
                        return subprocess.CompletedProcess(cmd, returncode, stdout=stdout, stderr=stderr)
                    if cmd[:2] == ["gh", "repo"]:
                        return subprocess.CompletedProcess(cmd, 1, stdout="", stderr="")
                    return subprocess.run(cmd, cwd=cwd, text=True, capture_output=True, check=False)
                return preflight.run_preflight(repo, run_cmd=_runner)["gh_auth"]

            missing_auth = run_with_gh(1, missing=True)
            self.assertFalse(missing_auth["installed"])
            self.assertFalse(missing_auth["authenticated"])

            unauth = run_with_gh(1, stderr="You are not logged into any GitHub hosts.")
            self.assertTrue(unauth["installed"])
            self.assertFalse(unauth["authenticated"])
            self.assertIn("not logged into", unauth["details"])

            authed = run_with_gh(0, stdout="Logged in to github.com as alice")
            self.assertTrue(authed["installed"])
            self.assertTrue(authed["authenticated"])
            self.assertIn("alice", authed["details"])

    def test_flags_risky_and_large_files_without_false_positives(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            _init_git_repo(repo, branch="feat/risky")

            (repo / ".env").write_text("SECRET=1\n", encoding="utf-8")
            (repo / ".env.local").write_text("SECRET=2\n", encoding="utf-8")
            (repo / ".DS_Store").write_bytes(b"\x00\x01")
            (repo / "debug.log").write_text("log\n", encoding="utf-8")
            (repo / "scratch.tmp").write_text("tmp\n", encoding="utf-8")
            (repo / "node_modules").mkdir()
            (repo / "node_modules" / "pkg.js").write_text("x", encoding="utf-8")
            (repo / "__pycache__").mkdir()
            (repo / "__pycache__" / "a.pyc").write_bytes(b"pyc")
            (repo / ".venv").mkdir()
            (repo / ".venv" / "pyvenv.cfg").write_text("x", encoding="utf-8")
            (repo / "big.bin").write_bytes(b"\x00" * (5 * 1024 * 1024 + 1))
            (repo / "exact.bin").write_bytes(b"\x00" * (5 * 1024 * 1024))
            (repo / "safe.py").write_text("print('ok')\n", encoding="utf-8")

            data = preflight.run_preflight(repo)
            flagged = {item["path"]: item["reasons"] for item in data["risky_files"]}

            self.assertIn(".env", flagged)
            self.assertIn(".env.local", flagged)
            self.assertIn(".DS_Store", flagged)
            self.assertIn("debug.log", flagged)
            self.assertIn("scratch.tmp", flagged)
            self.assertIn("node_modules/", flagged)
            self.assertIn("__pycache__/", flagged)
            self.assertIn(".venv/", flagged)
            self.assertIn("big.bin", flagged)
            self.assertNotIn("exact.bin", flagged)
            self.assertNotIn("safe.py", flagged)

    def test_human_readable_output_includes_all_sections(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            _init_git_repo(repo, branch="main")
            (repo / ".env").write_text("SECRET=1\n", encoding="utf-8")

            buf = io.StringIO()
            with redirect_stdout(buf):
                code = preflight.main(["--repo", str(repo)])

            self.assertEqual(code, 0)
            out = buf.getvalue()
            self.assertIn("Branch: main", out)
            self.assertIn("protected", out.lower())
            self.assertIn("Base branch:", out)
            self.assertIn("gh auth:", out)
            self.assertIn("Risky files:", out)
            self.assertIn(".env", out)

    def test_non_git_directory_returns_error(self):
        with tempfile.TemporaryDirectory() as tmp:
            buf = io.StringIO()
            with redirect_stdout(buf):
                code = preflight.main(["--repo", tmp, "--json"])

            self.assertNotEqual(code, 0)
            data = json.loads(buf.getvalue())
            self.assertIn("error", data)


if __name__ == "__main__":
    unittest.main()
