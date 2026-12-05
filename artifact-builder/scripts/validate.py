#!/usr/bin/env python3
"""Perform dependency-free structural checks on a generated HTML artifact."""

from __future__ import annotations

import argparse
import re
import sys
from collections import Counter
from html.parser import HTMLParser
from pathlib import Path


class ArtifactParser(HTMLParser):
    VOID_TAGS = {
        "area", "base", "br", "col", "embed", "hr", "img", "input",
        "link", "meta", "param", "source", "track", "wbr",
    }

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.stack: list[str] = []
        self.errors: list[str] = []
        self.ids: list[str] = []
        self.external_assets: list[str] = []
        self.inline_scripts = 0
        self.script_sources: list[str] = []
        self.stylesheet_links: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attrs_dict = dict(attrs)
        if tag not in self.VOID_TAGS:
            self.stack.append(tag)

        element_id = attrs_dict.get("id")
        if element_id:
            self.ids.append(element_id)

        if tag == "script":
            src = attrs_dict.get("src")
            if src:
                self.script_sources.append(src)
                self._check_external(src)
            else:
                self.inline_scripts += 1

        if tag == "link" and attrs_dict.get("rel", "").lower() == "stylesheet":
            href = attrs_dict.get("href")
            if href:
                self.stylesheet_links.append(href)
                self._check_external(href)

        for attr in ("src", "poster"):
            value = attrs_dict.get(attr)
            if value and tag not in ("script",) and not value.startswith("data:"):
                self._check_external(value)

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        pass

    def handle_endtag(self, tag: str) -> None:
        if tag in self.VOID_TAGS:
            return
        if not self.stack:
            self.errors.append(f"Unexpected closing tag </{tag}>")
            return
        if self.stack[-1] == tag:
            self.stack.pop()
            return
        if tag in self.stack:
            self.errors.append(
                f"Misnested closing tag </{tag}>; expected </{self.stack[-1]}> first"
            )
            # Recover enough to report additional issues.
            while self.stack and self.stack[-1] != tag:
                self.stack.pop()
            if self.stack:
                self.stack.pop()
        else:
            self.errors.append(f"Unexpected closing tag </{tag}>")

    def _check_external(self, value: str) -> None:
        if re.match(r"^(https?:)?//", value, re.I):
            self.external_assets.append(value)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("html", type=Path,
                        help="HTML file to validate.")
    parser.add_argument("--allow-external", action="store_true",
                        help="Do not fail for remote scripts, stylesheets, or media.")
    args = parser.parse_args()

    if not args.html.exists():
        print(f"Validation failed: file not found: {args.html}", file=sys.stderr)
        return 1

    source = args.html.read_text(encoding="utf-8")
    checker = ArtifactParser()
    checker.feed(source)
    checker.close()

    errors = list(checker.errors)
    if checker.stack:
        errors.append("Unclosed tags: " + ", ".join(f"<{tag}>" for tag in checker.stack))

    duplicate_ids = [value for value, count in Counter(checker.ids).items() if count > 1]
    if duplicate_ids:
        errors.append("Duplicate IDs: " + ", ".join(duplicate_ids))

    if re.search(r"\{\{[A-Z_]+\}\}", source):
        errors.append("Unresolved template placeholders remain in the document.")

    if not re.search(r"<!doctype\s+html", source, re.I):
        errors.append("Missing <!DOCTYPE html> declaration.")
    if not re.search(r"<html\b", source, re.I) or not re.search(r"</html\s*>", source, re.I):
        errors.append("Missing complete <html> document element.")
    if not re.search(r"<meta\b[^>]*charset\s*=", source, re.I):
        errors.append("Missing character encoding declaration.")
    if not re.search(r"<meta\b[^>]*name=[\"']viewport[\"']", source, re.I):
        errors.append("Missing viewport meta tag.")

    if checker.external_assets and not args.allow_external:
        errors.append(
            "Remote assets found (standalone artifacts should be self-contained): "
            + ", ".join(sorted(set(checker.external_assets)))
        )

    if errors:
        print("Validation failed:")
        for error in errors:
            print(f"  - {error}")
        return 1

    print(f"Validation passed: {args.html}")
    print(f"  IDs: {len(checker.ids)}")
    print(f"  Inline scripts: {checker.inline_scripts}")
    print("  External assets: none" if not checker.external_assets else
          f"  External assets: {len(checker.external_assets)} (allowed)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
