#!/usr/bin/env python3
"""Assemble a standalone HTML artifact from the framework templates and a body fragment."""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from html import escape

PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_SHELL = PROJECT_ROOT / "templates" / "shell.html"


def read_text(path: Path, *, required: bool = True) -> str:
    if not path.exists():
        if required:
            raise FileNotFoundError(f"Required file not found: {path}")
        return ""
    return path.read_text(encoding="utf-8")


def concatenate_files(directory: Path, suffix: str) -> str:
    """Concatenate framework assets in dependency order, then remaining files."""
    if not directory.exists():
        return ""
    paths = [p for p in directory.rglob(f"*{suffix}") if p.is_file()]
    css_order = ["tokens.css", "layout.css", "components.css", "charts.css", "interactive.css", "responsive.css"]
    js_order = ["core.js", "charts.js", "interactions.js"]
    preferred = css_order if suffix == ".css" else js_order if suffix == ".js" else []
    rank = {name: index for index, name in enumerate(preferred)}
    paths.sort(key=lambda p: (rank.get(p.name, len(rank)), p.as_posix()))
    chunks = []
    for path in paths:
        relative = path.relative_to(PROJECT_ROOT)
        chunks.append(f"\n/* --- {relative.as_posix()} --- */\n")
        chunks.append(path.read_text(encoding="utf-8"))
    return "\n".join(chunks).strip()


def load_data(path: Path | None) -> tuple[str, str]:
    if path is None:
        return "", ""
    if not path.exists():
        raise FileNotFoundError(f"Required data file not found: {path}")
    raw = path.read_text(encoding="utf-8")
    parsed = json.loads(raw)  # Fail early on invalid JSON.
    compact = json.dumps(parsed, ensure_ascii=False, separators=(",", ":"))
    # Escape characters that could terminate an inline script element.
    safe = compact.replace("<", r"\u003c").replace(">", r"\u003e").replace("&", r"\u0026")
    return raw, safe


def replace_once(document: str, token: str, value: str, *, required: bool = True) -> str:
    count = document.count(token)
    if required and count != 1:
        raise ValueError(f"Shell must contain exactly one {token!r} placeholder; found {count}.")
    if count:
        document = document.replace(token, value)
    return document


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--title", default="HTML Artifact", help="Document title.")
    parser.add_argument("--body", type=Path, required=True, help="HTML body fragment.")
    parser.add_argument("--data", type=Path, default=None,
                        help="Optional JSON file. Exposed as window.ARTIFACT_DATA.")
    parser.add_argument("--shell", type=Path, default=DEFAULT_SHELL, help="HTML shell template.")
    parser.add_argument("--output", type=Path, required=True, help="Output HTML file.")
    args = parser.parse_args()

    try:
        shell = read_text(args.shell)
        body = read_text(args.body)
        css = concatenate_files(PROJECT_ROOT / "templates" / "css", ".css")
        js = concatenate_files(PROJECT_ROOT / "templates" / "js", ".js")
        _, data_json = load_data(args.data)

        # Check for unknown placeholders in the shell before substituting body/data,
        # so literal {{...}} text inside user content or JSON does not fail the build.
        known_tokens = {"{{TITLE}}", "{{CSS}}", "{{BODY}}", "{{JS}}", "{{DATA}}"}
        shell_tokens = set(re.findall(r"\{\{[A-Z_]+\}\}", shell)) - known_tokens
        if shell_tokens:
            raise ValueError("Unresolved template placeholders: " + ", ".join(sorted(shell_tokens)))

        # The shell uses {{TITLE}}, {{CSS}}, {{BODY}}, and {{JS}}.
        # {{DATA}} is optional and can be placed inside a script element.
        document = shell
        document = replace_once(document, "{{TITLE}}", escape(args.title))
        document = replace_once(document, "{{CSS}}", css)
        document = replace_once(document, "{{BODY}}", body)
        document = replace_once(document, "{{JS}}", js)
        document = replace_once(document, "{{DATA}}", data_json, required=False)

        # If a data file was supplied but the shell has no {{DATA}} token,
        # inject a safe global before the framework JavaScript.
        if args.data and "{{DATA}}" not in shell:
            marker = "<script>"
            data_script = f"<script>window.ARTIFACT_DATA = {data_json};</script>\n"
            if marker in document:
                document = document.replace(marker, data_script + marker, 1)
            else:
                document = document.replace("</body>", data_script + "\n</body>", 1)

        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(document, encoding="utf-8")
        print(f"Built: {args.output}")
        print(f"Size: {args.output.stat().st_size:,} bytes")
        return 0

    except (OSError, ValueError, json.JSONDecodeError) as exc:
        print(f"Build failed: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
