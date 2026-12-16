#!/usr/bin/env python3
"""Read-only diff triage tool for code review sizing, growth, smells, tests, and dependencies."""

from __future__ import annotations

import argparse
import fnmatch
import json
import re
import subprocess
import sys
from pathlib import Path, PurePosixPath
from typing import Any

_DIFF_HEADER_RE = re.compile(r"^diff --git a/(.*?) b/(.*?)$")
_HUNK_HEADER_RE = re.compile(r"^@@ -\d+(?:,\d+)? \+(\d+)(?:,\d+)? @@")

_SECRET_PATTERN = re.compile(
    r"AKIA[0-9A-Z]{16}"
    r"|gh[pousr]_[A-Za-z0-9]{20,}"
    r"|sk-[A-Za-z0-9_-]{20,}"
    r"|-----BEGIN (?:[A-Z0-9 ]+ )?PRIVATE KEY-----"
)

_SMELL_RULES: tuple[tuple[str, str, re.Pattern[str]], ...] = (
    (
        "suppression",
        "ts_or_eslint_suppression",
        re.compile(r"@ts-ignore|@ts-expect-error|#\s*noqa\b|#\s*type:\s*ignore\b|eslint-disable"),
    ),
    (
        "debug",
        "debug_statement",
        re.compile(r"console\.log\(|debugger;"),
    ),
    (
        "marker",
        "todo_marker",
        re.compile(r"\b(?:TODO|FIXME|XXX)\b"),
    ),
    (
        "secret",
        "secret_pattern",
        _SECRET_PATTERN,
    ),
)


def _scan_added_line(file_path: str, line_no: int, content: str) -> list[dict[str, Any]]:
    """Scan a single added line for suppressions, debug prints, markers, and secrets."""
    snippet = _SECRET_PATTERN.sub("[REDACTED]", content.strip())
    findings: list[dict[str, Any]] = []
    for category, rule, pattern in _SMELL_RULES:
        if not pattern.search(content):
            continue
        findings.append({
            "file": file_path,
            "line": line_no,
            "category": category,
            "rule": rule,
            "snippet": snippet,
        })
    return findings


_DEPENDENCY_PATTERNS: tuple[str, ...] = (
    "package.json",
    "package-lock.json",
    "pnpm-lock.yaml",
    "yarn.lock",
    "requirements*.txt",
    "pyproject.toml",
    "poetry.lock",
    "go.mod",
    "go.sum",
    "Cargo.toml",
    "Cargo.lock",
)

_DOCS_CONFIG_EXTENSIONS: frozenset[str] = frozenset({
    ".md", ".rst", ".txt", ".json", ".yaml", ".yml", ".toml", ".ini", ".cfg", ".conf", ".lock",
})
_DOCS_CONFIG_NAMES: frozenset[str] = frozenset({
    "Makefile", "Dockerfile", ".gitignore", ".gitattributes", ".editorconfig",
})
_TEST_DIR_NAMES: frozenset[str] = frozenset({"tests", "test", "__tests__", "spec"})


_TEST_NAME_MARKERS: tuple[str, ...] = (".test.", ".spec.")
_DOCS_CONFIG_PREFIXES: tuple[str, ...] = (".env", "LICENSE", "Dockerfile")


def _is_dependency_file(file_path: str) -> bool:
    name = PurePosixPath(file_path).name
    return any(fnmatch.fnmatch(name, pat) for pat in _DEPENDENCY_PATTERNS)


def _is_test_file(pure: PurePosixPath) -> bool:
    name = pure.name
    parts_lower = {part.lower() for part in pure.parts[:-1]}
    return bool(
        parts_lower & _TEST_DIR_NAMES
        or any(marker in name for marker in _TEST_NAME_MARKERS)
        or name.startswith("test_")
        or name.endswith(("_test.py", "_test.go"))
    )


def _categorize_file(file_path: str) -> str:
    pure = PurePosixPath(file_path)
    if _is_test_file(pure):
        return "test"
    name = pure.name
    if (
        pure.suffix.lower() in _DOCS_CONFIG_EXTENSIONS
        or name in _DOCS_CONFIG_NAMES
        or name.startswith(_DOCS_CONFIG_PREFIXES)
    ):
        return "docs_config"
    return "source"


def _build_test_signal(files: list[str]) -> dict[str, Any]:
    buckets: dict[str, list[str]] = {"source": [], "test": [], "docs_config": []}
    for path in files:
        buckets[_categorize_file(path)].append(path)
    return {
        "source_files": buckets["source"],
        "test_files": buckets["test"],
        "docs_config_files": buckets["docs_config"],
        "missing_tests": len(buckets["source"]) > 0 and len(buckets["test"]) == 0,
    }


def _build_dependency_signal(files: list[str]) -> dict[str, Any]:
    dep_files = [path for path in files if _is_dependency_file(path)]
    return {
        "has_dependency_changes": len(dep_files) > 0,
        "files": dep_files,
    }


def classify_sizing(total_lines: int) -> str:
    """Classify total changed lines per code-review/SKILL.md thresholds."""
    if total_lines <= 100:
        return "good"
    if total_lines <= 300:
        return "acceptable"
    if total_lines <= 999:
        return "large"
    return "too_large"


def _build_file_growth(
    files: list[str],
    line_counts: dict[str, tuple[int, int]] | None,
) -> list[dict[str, Any]]:
    counts = line_counts or {}
    growth: list[dict[str, Any]] = []
    for path in files:
        if path not in counts:
            continue
        pre_lines, post_lines = counts[path]
        crossed_1000 = pre_lines < 1000 and post_lines >= 1000
        grew_over_1000 = pre_lines >= 1000 and post_lines > pre_lines
        growth.append({
            "file": path,
            "pre_lines": pre_lines,
            "post_lines": post_lines,
            "crossed_1000": crossed_1000,
            "grew_over_1000": grew_over_1000,
        })
    return growth


def _parse_diff(diff_text: str) -> tuple[list[str], int, int, list[dict[str, Any]]]:
    files: list[str] = []
    smells: list[dict[str, Any]] = []
    counts = [0, 0]  # [added, deleted]
    current_file: str | None = None
    new_line_no = 0
    in_hunk = False

    for line in diff_text.splitlines():
        if header_match := _DIFF_HEADER_RE.match(line):
            current_file = header_match.group(2)
            files.append(current_file)
            in_hunk = False
        elif hunk_match := _HUNK_HEADER_RE.match(line):
            new_line_no = int(hunk_match.group(1))
            in_hunk = True
        elif in_hunk and current_file is not None:
            new_line_no = _handle_hunk_line(line, current_file, new_line_no, counts, smells)

    return files, counts[0], counts[1], smells


def _handle_hunk_line(
    line: str,
    current_file: str,
    new_line_no: int,
    counts: list[int],
    smells: list[dict[str, Any]],
) -> int:
    if line.startswith("+"):
        counts[0] += 1
        smells.extend(_scan_added_line(current_file, new_line_no, line[1:]))
        return new_line_no + 1
    if line.startswith("-"):
        counts[1] += 1
    elif line.startswith(" "):
        return new_line_no + 1
    return new_line_no


def analyze_diff(
    diff_text: str,
    line_counts: dict[str, tuple[int, int]] | None = None,
) -> dict[str, Any]:
    """Analyze a unified diff string and return structured triage findings."""
    files, lines_added, lines_deleted, smells = _parse_diff(diff_text)
    total_lines = lines_added + lines_deleted
    return {
        "sizing": {
            "files_changed": len(files),
            "lines_added": lines_added,
            "lines_deleted": lines_deleted,
            "total_lines": total_lines,
            "classification": classify_sizing(total_lines),
        },
        "file_growth": _build_file_growth(files, line_counts),
        "smells": smells,
        "test_signal": _build_test_signal(files),
        "dependency_signal": _build_dependency_signal(files),
    }


def _run_cmd(cmd: list[str], cwd: Path | None = None, check: bool = True) -> subprocess.CompletedProcess[str]:
    result = subprocess.run(
        cmd,
        cwd=str(cwd) if cwd else None,
        capture_output=True,
        text=True,
        errors="replace",
    )
    if check and result.returncode != 0:
        raise RuntimeError(f"Command failed ({' '.join(cmd)}): {result.stderr.strip()}")
    return result


def _count_lines_text(text: str) -> int:
    return len(text.splitlines()) if text else 0


def _git_blob_line_count(repo: Path, rev: str, file_path: str) -> int:
    spec = f"{rev}:{file_path}" if rev else f":{file_path}"
    res = _run_cmd(["git", "-C", str(repo), "show", spec], check=False)
    if res.returncode != 0:
        return 0
    return _count_lines_text(res.stdout)


def _disk_line_count(repo: Path, file_path: str) -> int:
    target = repo / file_path
    if not target.is_file():
        return 0
    try:
        return _count_lines_text(target.read_text(encoding="utf-8", errors="replace"))
    except OSError:
        return 0


def _extract_file_pairs(diff_text: str) -> list[tuple[str, str]]:
    return [
        (m.group(1), m.group(2))
        for line in diff_text.splitlines()
        if (m := _DIFF_HEADER_RE.match(line))
    ]


def _build_untracked_diff(repo: Path) -> str:
    res = _run_cmd(["git", "-C", str(repo), "ls-files", "--others", "--exclude-standard"])
    chunks: list[str] = []
    for rel in res.stdout.splitlines():
        if not rel:
            continue
        target = repo / rel
        if not target.is_file():
            continue
        content = target.read_text(encoding="utf-8", errors="replace")
        lines = content.splitlines()
        chunks.append(
            f"diff --git a/{rel} b/{rel}\n"
            f"new file mode 100644\n"
            f"--- /dev/null\n"
            f"+++ b/{rel}\n"
            f"@@ -0,0 +1,{len(lines)} @@\n"
            + "".join(f"+{ln}\n" for ln in lines)
        )
    return "".join(chunks)


def _head_ref_or_empty_tree(repo: Path) -> str:
    res = _run_cmd(["git", "-C", str(repo), "rev-parse", "--verify", "HEAD"], check=False)
    if res.returncode == 0:
        return "HEAD"
    return "4b825dc642cb6eb9a060e54bf8d69288fbee4904"


def _resolve_diff_and_counts(
    repo: Path,
    mode: str,
    base: str | None,
    pr: int | None,
    include_untracked: bool,
) -> tuple[str, dict[str, tuple[int, int]]]:
    if pr is not None:
        diff_text = _run_cmd(["gh", "pr", "diff", str(pr)], cwd=repo).stdout
        return diff_text, {}

    if base is not None:
        diff_text = _run_cmd(["git", "-C", str(repo), "diff", f"{base}...HEAD"]).stdout
        mb_res = _run_cmd(["git", "-C", str(repo), "merge-base", base, "HEAD"], check=False)
        pre_rev = mb_res.stdout.strip() if mb_res.returncode == 0 else base
        counts = {
            new_p: (_git_blob_line_count(repo, pre_rev, old_p), _git_blob_line_count(repo, "HEAD", new_p))
            for old_p, new_p in _extract_file_pairs(diff_text)
        }
        return diff_text, counts

    head_ref = _head_ref_or_empty_tree(repo)
    if mode == "staged":
        diff_text = _run_cmd(["git", "-C", str(repo), "diff", "--cached", head_ref]).stdout
        counts = {
            new_p: (_git_blob_line_count(repo, head_ref, old_p), _git_blob_line_count(repo, "", new_p))
            for old_p, new_p in _extract_file_pairs(diff_text)
        }
        return diff_text, counts

    diff_text = _run_cmd(["git", "-C", str(repo), "diff", head_ref]).stdout
    if include_untracked:
        diff_text += _build_untracked_diff(repo)
    counts = {
        new_p: (_git_blob_line_count(repo, head_ref, old_p), _disk_line_count(repo, new_p))
        for old_p, new_p in _extract_file_pairs(diff_text)
    }
    return diff_text, counts


def run_triage(
    repo: Path,
    mode: str = "working",
    base: str | None = None,
    pr: int | None = None,
    include_untracked: bool = False,
) -> dict[str, Any]:
    """Run read-only diff triage against a git repo or GitHub PR."""
    diff_text, line_counts = _resolve_diff_and_counts(repo, mode, base, pr, include_untracked)
    return analyze_diff(diff_text, line_counts=line_counts)


def _format_growth_lines(file_growth: list[dict[str, Any]]) -> list[str]:
    flagged = [g for g in file_growth if g["crossed_1000"] or g["grew_over_1000"]]
    if not flagged:
        return ["- No files crossed or grew past 1,000 lines."]
    return [
        f"- `{g['file']}`: {g['pre_lines']} -> {g['post_lines']} lines "
        f"(**{'CROSSED 1,000' if g['crossed_1000'] else 'GREW >= 1,000'}**)"
        for g in flagged
    ]


def _format_smell_lines(smells: list[dict[str, Any]]) -> list[str]:
    if not smells:
        return ["- No suppressions, debug statements, markers, or secret patterns detected."]
    return [
        f"- `{item['file']}:{item['line']}` [{item['category']}] `{item['snippet']}`"
        for item in smells
    ]


def format_markdown(report: dict[str, Any]) -> str:
    """Format a triage report as human-readable Markdown."""
    s = report["sizing"]
    ts = report["test_signal"]
    ds = report["dependency_signal"]
    src_cnt = len(ts.get("source_files", []))
    tst_cnt = len(ts.get("test_files", []))
    doc_cnt = len(ts.get("docs_config_files", []))
    dep_line = (
        "- Modified dependency files: " + ", ".join(f"`{f}`" for f in ds["files"])
        if ds.get("has_dependency_changes")
        else "- No dependency manifests or lockfiles modified."
    )
    lines = [
        "# Diff Triage Report",
        "",
        "## Change Sizing",
        f"- Files changed: {s['files_changed']}",
        f"- Lines added: +{s['lines_added']} / deleted: -{s['lines_deleted']} (total: {s['total_lines']})",
        f"- Classification: **{s['classification']}**",
        "",
        "## 1,000-Line File-Growth Boundary",
        *_format_growth_lines(report["file_growth"]),
        "",
        "## Suppression & Smell Scan",
        *_format_smell_lines(report["smells"]),
        "",
        "## Test-to-Code Signal",
        f"- Source files: {src_cnt}, Test files: {tst_cnt}, Docs/Config: {doc_cnt}",
        f"- Missing tests flag: **{ts.get('missing_tests', False)}**",
        "",
        "## Dependency Discipline",
        dep_line,
    ]
    return "\n".join(lines) + "\n"


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Read-only diff triage for code review.")
    parser.add_argument("--mode", choices=("working", "staged"), default="working")
    parser.add_argument("--include-untracked", action="store_true", help="Include untracked files in working mode.")
    parser.add_argument("--base", default=None, help="Base git ref for branch diff (<base>...HEAD).")
    parser.add_argument("--pr", type=int, default=None, help="GitHub PR number (uses `gh pr diff`).")
    parser.add_argument("--repo", default=".", help="Path to git repository (default: .).")
    parser.add_argument("--json", action="store_true", dest="as_json", help="Output machine-readable JSON.")
    return parser


def main(argv: list[str] | None = None) -> int:
    """CLI entry point."""
    args = _build_parser().parse_args(argv)
    try:
        report = run_triage(
            repo=Path(args.repo),
            mode=args.mode,
            base=args.base,
            pr=args.pr,
            include_untracked=args.include_untracked,
        )
    except RuntimeError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    if args.as_json:
        print(json.dumps(report, indent=2))
    else:
        print(format_markdown(report), end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
