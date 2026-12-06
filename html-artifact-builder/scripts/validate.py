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
        self._inspect_tag(tag, attrs, push_stack=True)

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self._inspect_tag(tag, attrs, push_stack=False)

    def _inspect_tag(
        self, tag: str, attrs: list[tuple[str, str | None]], *, push_stack: bool
    ) -> None:
        attrs_dict = dict(attrs)
        if push_stack and tag not in self.VOID_TAGS:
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

        if tag == "link":
            rel = (attrs_dict.get("rel") or "").lower()
            href = attrs_dict.get("href")
            if href:
                if "stylesheet" in rel.split():
                    self.stylesheet_links.append(href)
                if rel in ("stylesheet", "preload", "modulepreload", "prefetch", "icon", "shortcut icon", "apple-touch-icon", "manifest") or "stylesheet" in rel.split():
                    self._check_external(href)

        for attr in ("src", "poster"):
            value = attrs_dict.get(attr)
            if value and tag not in ("script",) and not value.startswith("data:"):
                self._check_external(value)

        srcset = attrs_dict.get("srcset")
        if srcset:
            for candidate in srcset.split(","):
                url = candidate.strip().split()[0] if candidate.strip() else ""
                if url and not url.startswith("data:"):
                    self._check_external(url)

        style = attrs_dict.get("style")
        if style:
            self._check_css_external(style)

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

    def handle_data(self, data: str) -> None:
        if self.stack and self.stack[-1] == "style":
            self._check_css_external(data)

    def _check_external(self, value: str) -> None:
        if re.match(r"^(https?:)?//", value, re.I):
            self.external_assets.append(value)

    def _check_css_external(self, css_text: str) -> None:
        for match in re.finditer(r"url\(\s*['\"]?([^)'\"\s]+)['\"]?\s*\)", css_text, re.I):
            self._check_external(match.group(1))
        for match in re.finditer(r"@import\s+['\"]([^'\"]+)['\"]", css_text, re.I):
            self._check_external(match.group(1))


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

    if re.search(
        r"\{\{(?:TITLE|CSS|BODY|JS|DATA|EYEBROW|PAGE_TITLE|PAGE_DESCRIPTION|FOOTER_TEXT)\}\}",
        source,
    ):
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
