#!/usr/bin/env python3
"""Serve a generated artifact locally for browser preview."""
from __future__ import annotations

import argparse
import http.server
import socketserver
import webbrowser
from pathlib import Path


class QuietHandler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, format: str, *args: object) -> None:
        print("%s - %s" % (self.address_string(), format % args))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--file", type=Path, required=True, help="HTML file to preview.")
    parser.add_argument("--host", default="127.0.0.1", help="Bind address.")
    parser.add_argument("--port", type=int, default=8000, help="HTTP port.")
    parser.add_argument("--no-browser", action="store_true", help="Do not open a browser.")
    args = parser.parse_args()

    target = args.file.resolve()
    if not target.is_file():
        parser.error(f"HTML file does not exist: {target}")

    # Serve the directory containing the requested file, preserving relative assets.
    directory = target.parent
    handler = lambda *a, **kw: QuietHandler(*a, directory=str(directory), **kw)

    try:
        with socketserver.TCPServer((args.host, args.port), handler) as server:
            url = f"http://{args.host}:{args.port}/{target.name}"
            print(f"Preview: {url}")
            print("Press Ctrl+C to stop.")
            if not args.no_browser:
                webbrowser.open(url)
            try:
                server.serve_forever()
            except KeyboardInterrupt:
                print("\nPreview server stopped.")
    except OSError as exc:
        print(f"Could not start preview server: {exc}")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
