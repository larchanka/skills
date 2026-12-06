#!/usr/bin/env python3
"""Unit tests for html-artifact-builder scripts (build, validate, preview)."""

import io
import json
import subprocess
import sys
import tempfile
import threading
import unittest
import urllib.request
from socketserver import ThreadingTCPServer
from pathlib import Path
from unittest.mock import patch

SKILL_ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(SKILL_ROOT / "scripts"))

import build
import preview
import validate

SHELL = """<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>{{TITLE}}</title>
  <style>
{{CSS}}
  </style>
</head>
<body>
  <main>
{{BODY}}
  </main>
  <script>
{{JS}}
  </script>
</body>
</html>
"""

BODY = "<h1>Report</h1>\n<p>Body content with an id: <span id=\"label\">42</span></p>"


class BuildHelperTestCase(unittest.TestCase):
    """Tests for build.py helper functions."""

    def test_read_text_missing_required_raises(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(FileNotFoundError):
                build.read_text(Path(tmp) / "missing.html")

    def test_read_text_missing_optional_returns_empty(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(build.read_text(Path(tmp) / "missing.html", required=False), "")

    @patch.object(build, "PROJECT_ROOT", Path(tempfile.gettempdir()))
    def test_concatenate_files_orders_assets(self):
        with tempfile.TemporaryDirectory() as tmp:
            css_dir = Path(tmp) / "css"
            css_dir.mkdir()
            # Written out of dependency order on purpose.
            (css_dir / "components.css").write_text(".c{}")
            (css_dir / "tokens.css").write_text(".t{}")
            (css_dir / "layout.css").write_text(".l{}")
            (css_dir / "zzz-extra.css").write_text(".z{}")

            result = build.concatenate_files(css_dir, ".css")

        self.assertLess(result.index(".t{}"), result.index(".l{}"))
        self.assertLess(result.index(".l{}"), result.index(".c{}"))
        # Files outside the preferred order go last, sorted by path.
        self.assertLess(result.index(".c{}"), result.index(".z{}"))

    def test_concatenate_files_missing_directory_returns_empty(self):
        self.assertEqual(build.concatenate_files(Path("/nonexistent-dir"), ".css"), "")

    def test_load_data_escapes_inline_script_breakers(self):
        payload = {"html": "<script>alert(1)</script>", "amp": "a & b"}
        with tempfile.TemporaryDirectory() as tmp:
            data_file = Path(tmp) / "data.json"
            data_file.write_text(json.dumps(payload), encoding="utf-8")

            raw, safe = build.load_data(data_file)

        self.assertEqual(json.loads(raw), payload)
        self.assertNotIn("<", safe)
        self.assertNotIn(">", safe)
        self.assertNotIn("&", safe)
        self.assertIn(r"\u003cscript\u003e", safe)

    def test_load_data_rejects_invalid_json(self):
        with tempfile.TemporaryDirectory() as tmp:
            data_file = Path(tmp) / "data.json"
            data_file.write_text("{not json", encoding="utf-8")

            with self.assertRaises(json.JSONDecodeError):
                build.load_data(data_file)

    def test_load_data_none_path_returns_empty_pair(self):
        self.assertEqual(build.load_data(None), ("", ""))

    def test_replace_once_requires_exactly_one_token(self):
        with self.assertRaises(ValueError):
            build.replace_once("no token here", "{{BODY}}", "value")
        with self.assertRaises(ValueError):
            build.replace_once("{{BODY}} and {{BODY}}", "{{BODY}}", "value")

    def test_replace_once_substitutes_single_token(self):
        self.assertEqual(build.replace_once("a {{BODY}} b", "{{BODY}}", "X"), "a X b")

    def test_replace_once_optional_token_absent_is_noop(self):
        self.assertEqual(
            build.replace_once("shell", "{{DATA}}", "X", required=False), "shell"
        )

class BuildCliTestCase(unittest.TestCase):
    """End-to-end CLI tests for build.py."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.tmp_path = Path(self.tmp.name)
        self.shell = self.tmp_path / "shell.html"
        self.shell.write_text(SHELL, encoding="utf-8")
        self.body = self.tmp_path / "body.html"
        self.body.write_text(BODY, encoding="utf-8")
        self.output = self.tmp_path / "out" / "report.html"
        self.data = self.tmp_path / "data.json"
        self.data.write_text(json.dumps({"value": 42}), encoding="utf-8")

    def tearDown(self):
        self.tmp.cleanup()

    def run_build(self, *extra_args, expect_failure=False):
        argv = [
            "build.py",
            "--body", str(self.body),
            "--output", str(self.output),
            "--shell", str(self.shell),
            *extra_args,
        ]
        with patch.object(sys, "argv", argv):
            with patch("sys.stdout", new_callable=io.StringIO):
                code = build.main()
        if not expect_failure:
            self.assertEqual(code, 0, "build.py should exit 0 on success")
        return code

    def test_build_produces_standalone_document(self):
        self.run_build("--title", "Quarterly Report")
        html = self.output.read_text(encoding="utf-8")

        self.assertTrue(self.output.exists())
        self.assertIn("<!doctype html>", html)
        self.assertIn("<title>Quarterly Report</title>", html)
        self.assertIn("Body content", html)
        # Framework CSS/JS from templates/ are inlined.
        self.assertIn("templates/css/tokens.css", html)
        self.assertIn("templates/js/core.js", html)
        # No placeholders remain.
        for token in ("{{TITLE}}", "{{CSS}}", "{{BODY}}", "{{JS}}"):
            self.assertNotIn(token, html)

    def test_build_title_is_html_escaped(self):
        self.run_build("--title", 'A <b>bold</b> "title" & more')
        html = self.output.read_text(encoding="utf-8")
        self.assertIn("&lt;b&gt;", html)
        self.assertNotIn("<b>bold</b>", html)

    def test_build_with_data_and_shell_data_token(self):
        shell = SHELL.replace("<script>\n{{JS}}", "<script>\nwindow.ARTIFACT_DATA = {{DATA}};\n{{JS}}")
        self.shell.write_text(shell, encoding="utf-8")
        self.run_build("--data", str(self.data))
        html = self.output.read_text(encoding="utf-8")

        self.assertIn("window.ARTIFACT_DATA = {", html)
        self.assertNotIn("{{DATA}}", html)

    def test_build_with_data_injects_global_when_shell_lacks_token(self):
        self.run_build("--data", str(self.data))
        html = self.output.read_text(encoding="utf-8")

        self.assertIn("window.ARTIFACT_DATA = {", html)
        # Injected immediately before the framework <script> element.
        marker = "window.ARTIFACT_DATA = {"
        script = html.index("<script>\n", html.index(marker))
        self.assertLess(html.index(marker), script)
        self.assertNotIn("{{DATA}}", html)

    def test_build_uses_real_framework_templates(self):
        self.run_build()
        html = self.output.read_text(encoding="utf-8")
        tokens_css = (SKILL_ROOT / "templates" / "css" / "tokens.css").read_text(encoding="utf-8")
        core_js = (SKILL_ROOT / "templates" / "js" / "core.js").read_text(encoding="utf-8")
        self.assertIn(tokens_css, html)
        self.assertIn(core_js, html)

    def test_build_fails_on_missing_body(self):
        self.body.unlink()
        code = self.run_build(expect_failure=True)
        self.assertEqual(code, 1)

    def test_build_fails_on_duplicate_placeholder(self):
        self.shell.write_text(SHELL.replace("{{CSS}}", "{{CSS}}\n{{CSS}}"), encoding="utf-8")
        code = self.run_build(expect_failure=True)
        self.assertEqual(code, 1)

    def test_build_fails_on_unresolved_token_left_in_document(self):
        # {{DATA}} is optional, but an unknown token like {{EXTRA}} must fail the build.
        self.shell.write_text(SHELL + "<p>{{EXTRA}}</p>", encoding="utf-8")
        code = self.run_build(expect_failure=True)
        self.assertEqual(code, 1)

    def test_build_fails_on_invalid_json_data(self):
        self.data.write_text("{invalid", encoding="utf-8")
        code = self.run_build("--data", str(self.data), expect_failure=True)
        self.assertEqual(code, 1)

    def test_build_fails_on_missing_data_file(self):
        missing = self.tmp_path / "missing.json"
        code = self.run_build("--data", str(missing), expect_failure=True)
        self.assertEqual(code, 1)

    def test_build_preserves_mustache_syntax_in_body(self):
        self.body.write_text("<p>Use {{API_KEY}} in headers.</p>", encoding="utf-8")
        self.run_build()
        html = self.output.read_text(encoding="utf-8")
        self.assertIn("{{API_KEY}}", html)

class ValidateParserTestCase(unittest.TestCase):
    """Tests for validate.py HTML parser internals."""

    def feed(self, html):
        parser = validate.ArtifactParser()
        parser.feed(html)
        parser.close()
        return parser

    def test_well_formed_document_reports_no_errors(self):
        parser = self.feed("<html><body><p>hi</p></body></html>")
        self.assertEqual(parser.errors, [])
        self.assertEqual(parser.stack, [])

    def test_unclosed_tags_are_reported(self):
        # Elements never closed at end of input stay on the stack.
        parser = self.feed("<div><p>hi")
        self.assertEqual(parser.stack, ["div", "p"])

    def test_misnested_tags_are_reported(self):
        parser = self.feed("<p><b>hi</p></b>")
        self.assertTrue(any("Misnested" in e for e in parser.errors))

    def test_unexpected_closing_tag_is_reported(self):
        parser = self.feed("<p>hi</p></span>")
        self.assertTrue(any("Unexpected closing tag" in e for e in parser.errors))

    def test_void_tags_do_not_require_closing(self):
        parser = self.feed('<p><img src="x.png"><br></p>')
        self.assertEqual(parser.errors, [])

    def test_self_closing_tags_are_inspected(self):
        parser = self.feed(
            '<div id="dup" /><img src="https://cdn.example.com/a.png" />'
            '<link rel="stylesheet" href="https://cdn.example.com/a.css" />'
            '<div id="dup"></div>'
        )
        self.assertEqual(parser.ids, ["dup", "dup"])
        self.assertIn("https://cdn.example.com/a.png", parser.external_assets)
        self.assertIn("https://cdn.example.com/a.css", parser.external_assets)

    def test_valueless_link_rel_does_not_crash(self):
        parser = self.feed('<link rel href="local.css">')
        self.assertEqual(parser.errors, [])

    def test_external_css_and_srcset_are_flagged(self):
        parser = self.feed(
            '<style>@import "https://cdn.example.com/a.css"; '
            'body { background: url(https://cdn.example.com/bg.png); }</style>'
            '<img srcset="https://cdn.example.com/1x.png 1x, local.png 2x">'
        )
        self.assertIn("https://cdn.example.com/a.css", parser.external_assets)
        self.assertIn("https://cdn.example.com/bg.png", parser.external_assets)
        self.assertIn("https://cdn.example.com/1x.png", parser.external_assets)
        self.assertEqual(parser.stack, [])

    def test_duplicate_ids_are_collected(self):
        parser = self.feed('<p id="a">1</p><p id="a">2</p><p id="b">3</p>')
        self.assertEqual(parser.ids, ["a", "a", "b"])

    def test_external_script_and_stylesheet_assets_are_flagged(self):
        parser = self.feed(
            '<script src="https://cdn.example.com/lib.js"></script>'
            '<link rel="stylesheet" href="http://example.com/style.css">'
        )
        self.assertIn("https://cdn.example.com/lib.js", parser.external_assets)
        self.assertIn("http://example.com/style.css", parser.external_assets)
        self.assertEqual(parser.script_sources, ["https://cdn.example.com/lib.js"])
        self.assertEqual(parser.stylesheet_links, ["http://example.com/style.css"])

    def test_local_assets_and_data_uris_are_not_external(self):
        parser = self.feed(
            '<img src="assets/logo.png">'
            '<img src="data:image/png;base64,AAAA">'
            '<video poster="cover.jpg"></video>'
        )
        self.assertEqual(parser.external_assets, [])

    def test_inline_scripts_are_counted(self):
        parser = self.feed("<script>var a = 1;</script><script>var b = 2;</script>")
        self.assertEqual(parser.inline_scripts, 2)
        self.assertEqual(parser.script_sources, [])

class ValidateCliTestCase(unittest.TestCase):
    """End-to-end CLI tests for validate.py."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.tmp_path = Path(self.tmp.name)
        # Minimal valid standalone document.
        self.valid_doc = (
            "<!doctype html>\n<html>\n<head>\n"
            '<meta charset="utf-8">\n'
            '<meta name="viewport" content="width=device-width, initial-scale=1">\n'
            "<title>t</title>\n</head>\n<body><p id=\"x\">hi</p></body>\n</html>\n"
        )

    def tearDown(self):
        self.tmp.cleanup()

    def write_doc(self, content):
        path = self.tmp_path / "doc.html"
        path.write_text(content, encoding="utf-8")
        return path

    def run_validate(self, path, *extra_args):
        argv = ["validate.py", str(path), *extra_args]
        stdout, stderr = io.StringIO(), io.StringIO()
        with patch.object(sys, "argv", argv):
            with patch("sys.stdout", stdout), patch("sys.stderr", stderr):
                code = validate.main()
        return code, stdout.getvalue(), stderr.getvalue()

    def test_valid_document_passes(self):
        path = self.write_doc(self.valid_doc)
        code, out, _ = self.run_validate(path)
        self.assertEqual(code, 0)
        self.assertIn("Validation passed", out)

    def test_missing_file_fails(self):
        code, _, _ = self.run_validate(self.tmp_path / "nope.html")
        self.assertEqual(code, 1)

    def test_missing_doctype_fails(self):
        doc = self.valid_doc.replace("<!doctype html>\n", "")
        code, _, _ = self.run_validate(self.write_doc(doc))
        self.assertEqual(code, 1)

    def test_missing_charset_fails(self):
        doc = self.valid_doc.replace('<meta charset="utf-8">\n', "")
        code, _, _ = self.run_validate(self.write_doc(doc))
        self.assertEqual(code, 1)

    def test_missing_viewport_fails(self):
        doc = self.valid_doc.replace(
            '<meta name="viewport" content="width=device-width, initial-scale=1">\n', ""
        )
        code, _, _ = self.run_validate(self.write_doc(doc))
        self.assertEqual(code, 1)

    def test_duplicate_ids_fail(self):
        doc = self.valid_doc.replace(
            '<p id="x">hi</p>', '<p id="x">hi</p><p id="x">again</p>'
        )
        code, _, _ = self.run_validate(self.write_doc(doc))
        self.assertEqual(code, 1)

    def test_unresolved_placeholders_fail(self):
        doc = self.valid_doc.replace("<p id=\"x\">hi</p>", "<p>{{BODY}}</p>")
        code, _, _ = self.run_validate(self.write_doc(doc))
        self.assertEqual(code, 1)

    def test_remote_assets_fail_by_default(self):
        doc = self.valid_doc.replace(
            "<p id=\"x\">hi</p>",
            '<p><img src="https://cdn.example.com/logo.png"></p>',
        )
        code, _, _ = self.run_validate(self.write_doc(doc))
        self.assertEqual(code, 1)

    def test_remote_assets_pass_with_allow_external_flag(self):
        doc = self.valid_doc.replace(
            "<p id=\"x\">hi</p>",
            '<p><img src="https://cdn.example.com/logo.png"></p>',
        )
        code, out, _ = self.run_validate(self.write_doc(doc), "--allow-external")
        self.assertEqual(code, 0)
        self.assertIn("(allowed)", out)

    def test_misnested_markup_fails(self):
        doc = self.valid_doc.replace('<p id="x">hi</p>', "<p><b>hi</p></b>")
        code, _, _ = self.run_validate(self.write_doc(doc))
        self.assertEqual(code, 1)

class PreviewTestCase(unittest.TestCase):
    """Tests for preview.py argument handling and serving."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.tmp_path = Path(self.tmp.name)
        self.page = self.tmp_path / "report.html"
        self.page.write_text("<!doctype html><html><body>hi</body></html>", encoding="utf-8")

    def tearDown(self):
        self.tmp.cleanup()

    def test_missing_file_exits_via_parser_error(self):
        argv = ["preview.py", "--file", str(self.tmp_path / "nope.html")]
        with patch.object(sys, "argv", argv):
            with self.assertRaises(SystemExit) as ctx:
                preview.main()
        # argparse parser.error exits with status 2.
        self.assertEqual(ctx.exception.code, 2)

    def test_serves_file_over_http(self):
        # Mirror preview.main: serve the file's parent directory.
        handler = lambda *a, **kw: preview.QuietHandler(*a, directory=str(self.page.parent), **kw)
        server = ThreadingTCPServer(("127.0.0.1", 0), handler)
        port = server.server_address[1]
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            url = f"http://127.0.0.1:{port}/{self.page.name}"
            with urllib.request.urlopen(url, timeout=5) as response:
                body = response.read().decode("utf-8")
            self.assertEqual(response.status, 200)
            self.assertIn("<!doctype html>", body)
        finally:
            server.shutdown()
            server.server_close()


class IntegrationTestCase(unittest.TestCase):
    """Full pipeline: real templates + build + validate (mirrors SKILL.md workflow)."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.tmp_path = Path(cls.tmp.name)
        body = SKILL_ROOT / "examples" / "dashboard.html"
        cls.output = cls.tmp_path / "report.html"
        data_file = cls.tmp_path / "data.json"
        data_file.write_text(json.dumps({"series": [1, 2, 3]}), encoding="utf-8")

        proc = subprocess.run(
            [
                sys.executable, str(SKILL_ROOT / "scripts" / "build.py"),
                "--body", str(body),
                "--output", str(cls.output),
                "--title", "Integration Report",
                "--data", str(data_file),
            ],
            capture_output=True, text=True,
        )
        if proc.returncode != 0:
            raise AssertionError(f"build.py failed:\n{proc.stderr}")

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_build_output_passes_validation(self):
        proc = subprocess.run(
            [sys.executable, str(SKILL_ROOT / "scripts" / "validate.py"), str(self.output)],
            capture_output=True, text=True,
        )
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIn("Validation passed", proc.stdout)

    def test_built_document_contains_framework_and_data(self):
        html = self.output.read_text(encoding="utf-8")
        self.assertIn("window.ARTIFACT_DATA", html)
        self.assertIn("templates/css/tokens.css", html)
        self.assertIn("templates/js/core.js", html)

if __name__ == "__main__":
    unittest.main()
