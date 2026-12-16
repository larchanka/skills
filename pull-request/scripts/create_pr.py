#!/usr/bin/env python3
"""Create feature branch commits, push, and open a GitHub pull request."""

from __future__ import annotations

import argparse
import json
import re
import shlex
import subprocess
import sys
from pathlib import Path
from typing import Any, Callable, TextIO

PROTECTED_BRANCHES = frozenset({"main", "master"})
RunCmd = Callable[[list[str], Path], subprocess.CompletedProcess[str]]

AUTH_ERROR_MARKERS = (
    "auth login",
    "not logged into",
    "gh_token",
    "github_token",
    "authentication",
    "unauthorized",
    "401",
    "bad credentials",
)

VALID_TYPES = frozenset(
    {"feat", "fix", "docs", "style", "refactor", "perf", "test", "chore", "ci", "sec", "revert"}
)
BODY_REQUIRED_TYPES = frozenset({"feat", "fix", "refactor"})
MAX_HEADER_LENGTH = 72

HEADER_RE = re.compile(
    r"^(?P<type>[a-z]+)(?:\((?P<scope>[a-z0-9-]+)\))?(?P<breaking>!)?:\s(?P<subject>.+)$"
)

IMPERATIVE_EXCEPTIONS = frozenset(
    {"embed", "feed", "need", "seed", "speed", "succeed", "proceed", "bring", "ring", "ping", "string", "swing", "sing"}
)

SECRET_PATTERNS = (
    re.compile(r"\bAKIA[0-9A-Z]{16}\b"),
    re.compile(r"\b(?:ghp|gho|ghu|ghs|ghr)_[A-Za-z0-9]{20,}\b"),
    re.compile(r"\bgithub_pat_[A-Za-z0-9_]{20,}\b"),
    re.compile(r"\bxox[baprs]-[A-Za-z0-9-]{10,}\b"),
    re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"),
    re.compile(r"(?i)\b(?:api_key|secret|password|token)\s*[:=]\s*['\"]?[A-Za-z0-9/+=_-]{8,}"),
)


def _check_subject(subject: str) -> list[str]:
    """Validate commit subject capitalization, punctuation, and imperative mood."""
    if not subject.strip():
        return ["Subject must not be empty."]

    errors: list[str] = []
    if not subject[0].isupper():
        errors.append("Subject must start with an uppercase letter.")
    if subject.endswith("."):
        errors.append("Subject must not end with a period.")

    first_word = subject.split()[0].lower()
    if first_word not in IMPERATIVE_EXCEPTIONS and (first_word.endswith("ed") or first_word.endswith("ing")):
        errors.append(f"Subject should use imperative mood, not '{subject.split()[0]}'.")
    return errors


def _check_body(lines: list[str], commit_type: str) -> list[str]:
    """Validate commit body separation and mandatory presence for feat/fix/refactor."""
    body_lines = lines[2:] if len(lines) > 1 and lines[1] == "" else []
    has_body = any(line.strip() for line in body_lines)

    if len(lines) > 1 and lines[1] != "":
        return ["Commit header and body must be separated by a blank line."]
    if commit_type in BODY_REQUIRED_TYPES and not has_body:
        return [f"Commit body is mandatory for '{commit_type}' commits."]
    return []


def validate_commit_message(message: str) -> list[str]:
    """Return a list of validation errors for a commit message (empty if valid)."""
    if not isinstance(message, str) or not message.strip():
        return ["Commit message must be a non-empty string."]

    lines = message.splitlines()
    header = lines[0]
    errors: list[str] = []

    if len(header) > MAX_HEADER_LENGTH:
        errors.append(f"Header exceeds {MAX_HEADER_LENGTH} characters ({len(header)}).")

    match = HEADER_RE.match(header)
    if not match:
        errors.append("Header must match '<type>(<scope>)[!]: <subject>' with lowercase kebab-case scope.")
        return errors

    commit_type = match.group("type")
    if commit_type not in VALID_TYPES:
        errors.append(f"Invalid commit type '{commit_type}'.")

    errors.extend(_check_subject(match.group("subject")))
    errors.extend(_check_body(lines, commit_type))

    for pattern in SECRET_PATTERNS:
        if pattern.search(message):
            errors.append("Commit message appears to contain a secret or credential.")
            break

    return errors


def _validate_commit_entry(idx: int, commit: Any) -> list[str]:
    """Validate a single commit unit in the plan."""
    if not isinstance(commit, dict):
        return [f"Commit #{idx} must be an object."]

    errors: list[str] = []
    files = commit.get("files")
    valid_files = isinstance(files, list) and bool(files) and all(isinstance(f, str) and f.strip() for f in files)
    if not valid_files:
        errors.append(f"Commit #{idx} must have a non-empty 'files' list.")

    for msg_err in validate_commit_message(commit.get("message", "")):
        errors.append(f"Commit #{idx}: {msg_err}")
    return errors


def _is_non_empty_str(value: Any) -> bool:
    """Return True if value is a string containing non-whitespace characters."""
    return isinstance(value, str) and bool(value.strip())


def _validate_pr_section(pr: Any) -> list[str]:
    """Validate the 'pr' metadata block of the plan."""
    if not isinstance(pr, dict):
        return ["Plan 'pr' must be an object."]

    errors: list[str] = []
    if not _is_non_empty_str(pr.get("title")):
        errors.append("Plan 'pr.title' must be a non-empty string.")
    if "body" in pr and not isinstance(pr["body"], str):
        errors.append("Plan 'pr.body' must be a string.")
    if pr.get("base") is not None and not _is_non_empty_str(pr["base"]):
        errors.append("Plan 'pr.base' must be a non-empty string.")
    if "draft" in pr and not isinstance(pr["draft"], bool):
        errors.append("Plan 'pr.draft' must be a boolean.")
    return errors


def validate_plan(plan: dict[str, Any]) -> None:
    """Validate the structured PR plan before performing any git mutations."""
    if not isinstance(plan, dict):
        raise ValueError("Plan must be a JSON object.")

    commits = plan.get("commits")
    if not isinstance(commits, list) or not commits:
        raise ValueError("Plan 'commits' must be a non-empty list.")

    errors: list[str] = []
    for idx, commit in enumerate(commits, start=1):
        errors.extend(_validate_commit_entry(idx, commit))
    errors.extend(_validate_pr_section(plan.get("pr")))

    if errors:
        raise ValueError("\n".join(errors))


def _default_run_cmd(cmd: list[str], cwd: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(cmd, cwd=cwd, text=True, capture_output=True, check=False)


def _safe_run(runner: RunCmd, cmd: list[str], cwd: Path) -> subprocess.CompletedProcess[str] | None:
    try:
        return runner(cmd, cwd)
    except FileNotFoundError:
        return None


def _find_candidate_base(runner: RunCmd, repo: Path) -> str | None:
    """Check remote and local refs for main or master."""
    for candidate in ("main", "master"):
        refs = (f"refs/remotes/origin/{candidate}", f"refs/heads/{candidate}")
        if any(runner(["git", "show-ref", "--verify", "--quiet", ref], repo).returncode == 0 for ref in refs):
            return candidate
    return None


def _resolve_base_branch(runner: RunCmd, repo: Path, explicit_base: str | None) -> str:
    """Resolve PR base branch from explicit value, origin/HEAD, gh, or main/master."""
    if isinstance(explicit_base, str) and explicit_base.strip():
        return explicit_base.strip()

    sym = runner(["git", "symbolic-ref", "refs/remotes/origin/HEAD"], repo)
    if sym.returncode == 0 and sym.stdout.strip():
        ref = sym.stdout.strip()
        return ref.removeprefix("refs/remotes/origin/")

    gh_res = _safe_run(
        runner,
        ["gh", "repo", "view", "--json", "defaultBranchRef", "--jq", ".defaultBranchRef.name"],
        repo,
    )
    if gh_res is not None and gh_res.returncode == 0 and gh_res.stdout.strip():
        return gh_res.stdout.strip()

    candidate = _find_candidate_base(runner, repo)
    if candidate:
        return candidate

    raise ValueError("Could not resolve base branch; specify 'pr.base' explicitly.")


def _resolve_branch_step(
    runner: RunCmd, repo: Path, target_branch: str | None
) -> tuple[str, list[str] | None]:
    """Determine target branch name and optional checkout command."""
    head_res = runner(["git", "rev-parse", "--abbrev-ref", "HEAD"], repo)
    if head_res.returncode != 0:
        raise ValueError(f"Not a valid git repository at {repo}: {head_res.stderr.strip()}")
    current = head_res.stdout.strip()

    explicit = target_branch.strip() if isinstance(target_branch, str) and target_branch.strip() else None
    branch = explicit or current

    if branch in PROTECTED_BRANCHES or branch == "HEAD":
        raise ValueError(f"Cannot commit directly on '{branch}'; specify a feature 'branch' in the plan.")
    if current == branch:
        return branch, None

    exists = runner(["git", "show-ref", "--verify", "--quiet", f"refs/heads/{branch}"], repo)
    cmd = ["git", "checkout", branch] if exists.returncode == 0 else ["git", "checkout", "-b", branch]
    return branch, cmd


def _build_commands(
    plan: dict[str, Any], branch: str, base: str, checkout_cmd: list[str] | None
) -> list[list[str]]:
    """Build the ordered list of git and gh commands for the plan."""
    commands: list[list[str]] = []
    if checkout_cmd is not None:
        commands.append(checkout_cmd)

    for commit in plan["commits"]:
        files = commit["files"]
        add_cmd = ["git", "add", "-A"] if files == ["-A"] else ["git", "add", "--", *files]
        commands.append(add_cmd)
        commands.append(["git", "commit", "-m", commit["message"]])

    commands.append(["git", "push", "-u", "origin", branch])

    pr = plan["pr"]
    gh_cmd = [
        "gh",
        "pr",
        "create",
        "--title",
        pr["title"],
        "--body",
        pr.get("body", ""),
        "--base",
        base,
    ]
    if pr.get("draft"):
        gh_cmd.append("--draft")
    commands.append(gh_cmd)
    return commands


def _format_command_error(cmd: list[str], detail: str) -> str:
    """Format a command failure, surfacing actionable gh auth guidance when relevant."""
    if cmd[:3] == ["gh", "pr", "create"] and any(marker in detail.lower() for marker in AUTH_ERROR_MARKERS):
        return (
            f"GitHub CLI authentication failed: {detail}\n"
            "Run `gh auth login` (or set GH_TOKEN) and retry."
        )
    return f"Command failed ({' '.join(cmd[:3])}): {detail}"


def _execute_commands(runner: RunCmd, repo: Path, commands: list[list[str]]) -> str:
    """Execute planned commands and return the created PR URL."""
    pr_url = ""
    for cmd in commands:
        res = _safe_run(runner, cmd, repo)
        if res is None:
            raise RuntimeError(f"Required executable '{cmd[0]}' not found in PATH.")
        if res.returncode != 0:
            detail = (res.stderr or res.stdout or "").strip()
            raise RuntimeError(_format_command_error(cmd, detail))
        if cmd[:3] == ["gh", "pr", "create"] and res.stdout.strip():
            pr_url = res.stdout.strip().splitlines()[-1].strip()
    return pr_url


def run_create_pr(
    plan: dict[str, Any],
    repo: str | Path = ".",
    *,
    dry_run: bool = False,
    runner: RunCmd = _default_run_cmd,
) -> dict[str, Any]:
    """Validate a PR plan and execute (or dry-run) commits, push, and PR creation."""
    validate_plan(plan)
    repo_path = Path(repo).resolve()
    branch, checkout_cmd = _resolve_branch_step(runner, repo_path, plan.get("branch"))
    base = _resolve_base_branch(runner, repo_path, plan["pr"].get("base"))
    commands = _build_commands(plan, branch, base, checkout_cmd)

    if dry_run:
        return {
            "dry_run": True,
            "branch": branch,
            "base": base,
            "commands": commands,
            "pr_url": None,
        }

    pr_url = _execute_commands(runner, repo_path, commands)
    return {
        "dry_run": False,
        "branch": branch,
        "base": base,
        "commands": commands,
        "pr_url": pr_url,
    }


def _load_plan(plan_path: str | None, plan_json: str | None, stdin: TextIO) -> dict[str, Any]:
    """Load and parse JSON plan from --plan, --plan-json, or stdin."""
    if plan_path:
        raw = stdin.read() if plan_path == "-" else Path(plan_path).read_text(encoding="utf-8")
    elif plan_json is not None:
        raw = stdin.read() if plan_json == "-" else plan_json
    elif not stdin.isatty():
        raw = stdin.read()
    else:
        raise ValueError("Provide --plan <path>, --plan-json <json|->, or pipe JSON on stdin.")

    try:
        parsed = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise ValueError(f"Invalid JSON plan: {exc}") from exc

    if not isinstance(parsed, dict):
        raise ValueError("Plan must be a JSON object.")
    return parsed


def _format_human_output(result: dict[str, Any]) -> str:
    """Format dry-run or execution result for human-readable output."""
    if result["dry_run"]:
        lines = [f"Dry run (branch: {result['branch']}, base: {result['base']}):"]
        lines.extend(f"  $ {shlex.join(cmd)}" for cmd in result["commands"])
        return "\n".join(lines)
    return result["pr_url"] or f"Created PR from {result['branch']} into {result['base']}."


def main(
    argv: list[str] | None = None,
    *,
    stdin: TextIO | None = None,
    runner: RunCmd = _default_run_cmd,
) -> int:
    """CLI entrypoint for creating commits, pushing, and opening a PR."""
    parser = argparse.ArgumentParser(description="Validate plan, commit, push, and create a GitHub PR.")
    parser.add_argument("--plan", help="Path to JSON plan file (or '-' for stdin)")
    parser.add_argument("--plan-json", help="Inline JSON plan string (or '-' for stdin)")
    parser.add_argument("--repo", default=".", help="Path to git repository (default: cwd)")
    parser.add_argument("--dry-run", action="store_true", help="Validate and print plan without mutating")
    parser.add_argument("--json", action="store_true", dest="as_json", help="Emit JSON output")
    args = parser.parse_args(argv)

    in_stream = stdin if stdin is not None else sys.stdin
    try:
        plan = _load_plan(args.plan, args.plan_json, in_stream)
        result = run_create_pr(plan, repo=args.repo, dry_run=args.dry_run, runner=runner)
    except (ValueError, RuntimeError, OSError) as exc:
        if args.as_json:
            print(json.dumps({"error": str(exc)}, indent=2))
        else:
            print(f"Error: {exc}", file=sys.stderr)
        return 1

    if args.as_json:
        print(json.dumps(result, indent=2))
    else:
        print(_format_human_output(result))
    return 0


if __name__ == "__main__":
    sys.exit(main())
