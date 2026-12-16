#!/usr/bin/env python3
"""Preflight inspection for a git repository before creating a pull request."""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path
from typing import Any, Callable

PROTECTED_BRANCHES = frozenset({"main", "master"})
RISKY_DIRS = frozenset({"node_modules", "__pycache__", ".venv"})
LARGE_FILE_BYTES = 5 * 1024 * 1024

RunCmd = Callable[[list[str], Path], subprocess.CompletedProcess[str]]


def _default_run_cmd(cmd: list[str], cwd: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(cmd, cwd=cwd, text=True, capture_output=True, check=False)


def _extract_porcelain_path(x: str, y: str, raw_path: str) -> str:
    """Extract destination path from a porcelain status line, unquoting if needed."""
    is_rename_or_copy = x in ("R", "C") or y in ("R", "C")
    path = raw_path.split(" -> ", 1)[1] if is_rename_or_copy and " -> " in raw_path else raw_path
    if len(path) >= 2 and path[0] == '"' and path[-1] == '"':
        return path[1:-1]
    return path


def _parse_porcelain_status(output: str) -> dict[str, list[str]]:
    """Categorize `git status --porcelain` lines into staged, unstaged, and untracked."""
    staged: list[str] = []
    unstaged: list[str] = []
    untracked: list[str] = []

    for line in output.splitlines():
        if len(line) < 4:
            continue
        x, y = line[0], line[1]
        path = _extract_porcelain_path(x, y, line[3:])

        if x == "?" and y == "?":
            untracked.append(path)
            continue
        if x not in (" ", "?", "!"):
            staged.append(path)
        if y not in (" ", "?", "!"):
            unstaged.append(path)

    return {"staged": staged, "unstaged": unstaged, "untracked": untracked}


def _parse_remotes(output: str) -> dict[str, dict[str, str]]:
    """Parse `git remote -v` output into {name: {fetch: url, push: url}}."""
    remotes: dict[str, dict[str, str]] = {}
    for line in output.splitlines():
        parts = line.split()
        if len(parts) < 3:
            continue
        name, url, kind = parts[0], parts[1], parts[2].strip("()")
        remotes.setdefault(name, {})[kind] = url
    return remotes


def _safe_run(runner: RunCmd, cmd: list[str], cwd: Path) -> subprocess.CompletedProcess[str] | None:
    """Run a command, returning None if the executable is not installed."""
    try:
        return runner(cmd, cwd)
    except FileNotFoundError:
        return None


def _detect_base_branch(runner: RunCmd, repo: Path) -> str | None:
    """Resolve default base branch via origin/HEAD, gh repo view, or main/master refs."""
    sym = runner(["git", "symbolic-ref", "refs/remotes/origin/HEAD"], repo)
    if sym.returncode == 0:
        ref = sym.stdout.strip()
        prefix = "refs/remotes/origin/"
        return ref[len(prefix):] if ref.startswith(prefix) else ref

    gh_res = _safe_run(
        runner,
        ["gh", "repo", "view", "--json", "defaultBranchRef", "--jq", ".defaultBranchRef.name"],
        repo,
    )
    if gh_res is not None and gh_res.returncode == 0 and gh_res.stdout.strip():
        return gh_res.stdout.strip()

    for candidate in ("main", "master"):
        for ref in (f"refs/remotes/origin/{candidate}", f"refs/heads/{candidate}"):
            check = runner(["git", "show-ref", "--verify", "--quiet", ref], repo)
            if check.returncode == 0:
                return candidate

    return None


def _check_gh_auth(runner: RunCmd, repo: Path) -> dict[str, Any]:
    """Check `gh auth status` without crashing if `gh` is missing or unauthenticated."""
    res = _safe_run(runner, ["gh", "auth", "status"], repo)
    if res is None:
        return {
            "installed": False,
            "authenticated": False,
            "details": "gh CLI not found",
        }
    details = (res.stdout or res.stderr or "").strip()
    return {
        "installed": True,
        "authenticated": res.returncode == 0,
        "details": details,
    }


def _classify_risky_path(repo: Path, rel_path: str) -> list[str]:
    """Return risk reasons for a single repository-relative path."""
    reasons: list[str] = []
    p = Path(rel_path.rstrip("/"))
    name = p.name

    if name.startswith(".env"):
        reasons.append("sensitive (.env*)")
    if name == ".DS_Store":
        reasons.append("os metadata (.DS_Store)")
    if name.endswith((".log", ".tmp")):
        reasons.append("temp/log file")
    if any(part in RISKY_DIRS for part in p.parts):
        reasons.append("ignored/vendor directory")

    full_path = repo / rel_path
    if full_path.is_file() and full_path.stat().st_size > LARGE_FILE_BYTES:
        reasons.append("large file (> 5MB)")

    return reasons


def _find_risky_files(repo: Path, status: dict[str, list[str]]) -> list[dict[str, Any]]:
    """Flag risky staged, unstaged, or untracked paths."""
    seen: set[str] = set()
    risky: list[dict[str, Any]] = []
    for bucket in ("staged", "unstaged", "untracked"):
        for path in status[bucket]:
            if path in seen:
                continue
            seen.add(path)
            reasons = _classify_risky_path(repo, path)
            if reasons:
                risky.append({"path": path, "reasons": reasons})
    return risky


def run_preflight(repo_path: Path | str, run_cmd: RunCmd | None = None) -> dict[str, Any]:
    """Inspect git status, branch, remotes, gh auth, and risky files in one run."""
    runner = run_cmd or _default_run_cmd
    repo = Path(repo_path).resolve()
    if not repo.is_dir():
        raise ValueError(f"Repository path does not exist or is not a directory: {repo}")

    check_res = runner(["git", "rev-parse", "--is-inside-work-tree"], repo)
    if check_res.returncode != 0 or check_res.stdout.strip() != "true":
        raise ValueError(f"Not a git repository: {repo}")

    branch_res = runner(["git", "branch", "--show-current"], repo)
    branch_name = branch_res.stdout.strip()

    status_res = runner(["git", "status", "--porcelain"], repo)
    status = _parse_porcelain_status(status_res.stdout)

    remotes_res = runner(["git", "remote", "-v"], repo)
    remotes = _parse_remotes(remotes_res.stdout)

    default_base_branch = _detect_base_branch(runner, repo)
    gh_auth = _check_gh_auth(runner, repo)
    risky_files = _find_risky_files(repo, status)

    return {
        "repo": str(repo),
        "branch": {
            "name": branch_name,
            "is_protected": branch_name in PROTECTED_BRANCHES,
        },
        "default_base_branch": default_base_branch,
        "remotes": remotes,
        "gh_auth": gh_auth,
        "status": status,
        "risky_files": risky_files,
    }


def _format_branch_label(branch: dict[str, Any]) -> str:
    """Format branch name with detached-HEAD and protected-branch indicators."""
    label = branch["name"] or "(detached HEAD)"
    return f"{label} [WARNING: protected/default branch]" if branch["is_protected"] else label


def _format_gh_label(gh: dict[str, Any]) -> str:
    """Format GitHub CLI authentication status as a short label."""
    if not gh["installed"]:
        return "not installed"
    return "authenticated" if gh["authenticated"] else "not authenticated"


def _format_section(title: str, items: list[str]) -> list[str]:
    """Format a labeled list section with a 'none' fallback."""
    return [f"{title}:", *items] if items else [f"{title}: none"]


def _format_human_report(data: dict[str, Any]) -> str:
    """Format preflight inspection results as human-readable text."""
    status = data["status"]
    remote_items = [
        f"  - {name}: {urls.get('fetch') or urls.get('push') or ''}"
        for name, urls in data["remotes"].items()
    ]
    status_items = [
        f"  [{bucket}] {path}"
        for bucket in ("staged", "unstaged", "untracked")
        for path in status[bucket]
    ]
    risky_items = [
        f"  ! {item['path']} ({', '.join(item['reasons'])})"
        for item in data["risky_files"]
    ]

    lines = [
        f"Repository: {data['repo']}",
        f"Branch: {_format_branch_label(data['branch'])}",
        f"Base branch: {data['default_base_branch'] or 'unknown'}",
        f"gh auth: {_format_gh_label(data['gh_auth'])}",
        *_format_section("Remotes", remote_items),
        (
            f"Status: {len(status['staged'])} staged, "
            f"{len(status['unstaged'])} unstaged, "
            f"{len(status['untracked'])} untracked"
        ),
        *status_items,
        *_format_section("Risky files", risky_items),
    ]
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint for preflight inspection."""
    parser = argparse.ArgumentParser(description="Inspect git repository before creating a PR.")
    parser.add_argument("--repo", default=".", help="Path to git repository (default: cwd)")
    parser.add_argument("--json", action="store_true", dest="as_json", help="Emit JSON output")
    args = parser.parse_args(argv)

    try:
        result = run_preflight(args.repo)
    except ValueError as exc:
        if args.as_json:
            print(json.dumps({"error": str(exc)}, indent=2))
        else:
            print(f"Error: {exc}", file=sys.stderr)
        return 1

    if args.as_json:
        print(json.dumps(result, indent=2))
    else:
        print(_format_human_report(result))
    return 0


if __name__ == "__main__":
    sys.exit(main())
