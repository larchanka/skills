#!/usr/bin/env python3
"""Unit tests for email-triage operational scripts."""

import io
import json
import unittest
from unittest.mock import patch
from pathlib import Path

# Add project root to sys.path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from scripts.scan_inbox import scan_inbox, parse_args, main
from scripts.read_email import (
    read_thread,
    decode_base64_payload,
    extract_message_data,
    main as read_email_main,
)


class TestScanInbox(unittest.TestCase):
    """Unit tests for scan_inbox.py inbox scanner."""

    @patch("scripts.scan_inbox.resolve_account", return_value="user@company.com")
    @patch("scripts.scan_inbox.run_gog")
    def test_scan_inbox_success_normalization(self, mock_run_gog, mock_resolve):
        mock_raw_payload = {
            "threads": [
                {
                    "id": "thread123",
                    "date": "2026-11-05 09:30",
                    "from": "Sender Name <sender@example.com>",
                    "subject": "Important Meeting Update",
                    "labels": ["UNREAD", "INBOX"],
                    "messageCount": 3,
                    "snippet": "Here is the agenda...",
                }
            ]
        }
        mock_run_gog.return_value = (0, mock_raw_payload, json.dumps(mock_raw_payload), "")

        result = scan_inbox(query="is:unread in:inbox", max_results=10, account="work_account")

        self.assertEqual(result["accounts_checked"], ["user@company.com"])
        self.assertEqual(result["per_account_counts"], {"user@company.com": 1})
        self.assertEqual(result["errors"], {})
        threads = result["threads"]
        self.assertEqual(len(threads), 1)
        th = threads[0]
        self.assertEqual(th["id"], "thread123")
        self.assertEqual(th["account"], "user@company.com")
        self.assertEqual(th["date"], "2026-11-05 09:30")
        self.assertEqual(th["from"], "Sender Name <sender@example.com>")
        self.assertEqual(th["subject"], "Important Meeting Update")
        self.assertEqual(th["labels"], ["UNREAD", "INBOX"])
        self.assertEqual(th["message_count"], 3)
        self.assertEqual(th["snippet"], "Here is the agenda...")

        mock_run_gog.assert_called_once_with(
            ["gmail", "search", "is:unread in:inbox", "--max=10"],
            account="user@company.com",
            json_mode=True,
        )

    @patch(
        "scripts.scan_inbox.get_configured_accounts",
        return_value=["acc1@test.com", "acc2@test.com"],
    )
    @patch("scripts.scan_inbox.run_gog")
    def test_scan_inbox_multi_account(self, mock_run_gog, mock_configured):
        mock_run_gog.side_effect = [
            (0, {"threads": [{"id": "t1", "subject": "S1"}]}, "{}", ""),
            (0, {"threads": [{"id": "t2", "subject": "S2"}]}, "{}", ""),
        ]
        result = scan_inbox(account=None)
        self.assertEqual(result["accounts_checked"], ["acc1@test.com", "acc2@test.com"])
        self.assertEqual(result["per_account_counts"], {"acc1@test.com": 1, "acc2@test.com": 1})
        self.assertEqual(result["errors"], {})
        threads = result["threads"]
        self.assertEqual(len(threads), 2)
        self.assertEqual(threads[0]["account"], "acc1@test.com")
        self.assertEqual(threads[1]["account"], "acc2@test.com")

    @patch("scripts.scan_inbox.get_configured_accounts", return_value=["acc1@test.com"])
    @patch("scripts.scan_inbox.run_gog")
    def test_scan_inbox_empty_results(self, mock_run_gog, mock_configured):
        # Empty threads list
        mock_run_gog.return_value = (0, {"threads": []}, '{"threads": []}', "")
        result = scan_inbox(query="is:unread", max_results=5)
        self.assertEqual(result["accounts_checked"], ["acc1@test.com"])
        self.assertEqual(result["per_account_counts"], {"acc1@test.com": 0})
        self.assertEqual(result["errors"], {})
        self.assertEqual(result["threads"], [])

        # Missing threads key
        mock_run_gog.return_value = (0, {}, "{}", "")
        result2 = scan_inbox(query="is:unread", max_results=5)
        self.assertEqual(result2["threads"], [])
        self.assertEqual(result2["per_account_counts"], {"acc1@test.com": 0})

        # None parsed json payload
        mock_run_gog.return_value = (0, None, "", "")
        result3 = scan_inbox(query="is:unread", max_results=5)
        self.assertEqual(result3["threads"], [])
        self.assertEqual(result3["per_account_counts"], {"acc1@test.com": 0})

    @patch("scripts.scan_inbox.resolve_account", return_value="user@company.com")
    @patch("scripts.scan_inbox.run_gog")
    def test_scan_inbox_error_handling(self, mock_run_gog, mock_resolve):
        mock_run_gog.return_value = (1, None, "", "Google API Error: Unauthorized")
        result = scan_inbox(query="is:unread", max_results=5, account="work_account")
        self.assertEqual(result["accounts_checked"], ["user@company.com"])
        self.assertEqual(result["per_account_counts"], {})
        self.assertIn("Google API Error: Unauthorized", result["errors"]["user@company.com"])
        self.assertEqual(result["threads"], [])

    @patch(
        "scripts.scan_inbox.get_configured_accounts",
        return_value=["acc1@test.com", "acc2@test.com", "acc3@test.com"],
    )
    @patch("scripts.scan_inbox.run_gog")
    def test_scan_inbox_partial_account_error(self, mock_run_gog, mock_configured):
        mock_run_gog.side_effect = [
            (0, {"threads": [{"id": "t1", "subject": "S1"}]}, "{}", ""),
            (1, None, "", "Auth token expired"),
            (0, {"threads": [{"id": "t3", "subject": "S3"}]}, "{}", ""),
        ]
        result = scan_inbox(account=None)
        self.assertEqual(
            result["accounts_checked"],
            ["acc1@test.com", "acc2@test.com", "acc3@test.com"],
        )
        self.assertEqual(
            result["per_account_counts"],
            {"acc1@test.com": 1, "acc3@test.com": 1},
        )
        self.assertEqual(result["errors"], {"acc2@test.com": "Auth token expired"})
        self.assertEqual(len(result["threads"]), 2)
        self.assertEqual(result["threads"][0]["account"], "acc1@test.com")
        self.assertEqual(result["threads"][1]["account"], "acc3@test.com")

    def test_parse_args_defaults(self):
        args = parse_args([])
        self.assertEqual(args.query, "is:unread in:inbox")
        self.assertEqual(args.max, 10)
        self.assertIsNone(args.account)
        self.assertFalse(args.json)

    def test_parse_args_custom(self):
        args = parse_args([
            "--query", "label:spam",
            "--max", "25",
            "--account", "personal",
            "--json",
        ])
        self.assertEqual(args.query, "label:spam")
        self.assertEqual(args.max, 25)
        self.assertEqual(args.account, "personal")
        self.assertTrue(args.json)

    @patch("scripts.scan_inbox.scan_inbox")
    def test_main_json_output(self, mock_scan):
        mock_scan.return_value = {
            "accounts_checked": ["alice@test.com"],
            "per_account_counts": {"alice@test.com": 1},
            "errors": {},
            "threads": [
                {
                    "id": "th1",
                    "account": "alice@test.com",
                    "date": "2026-11-05 10:00",
                    "from": "Alice <alice@test.com>",
                    "subject": "Test Subject",
                    "snippet": "Test snippet",
                    "labels": ["UNREAD"],
                    "message_count": 1,
                }
            ],
        }

        with patch("sys.stdout", new=io.StringIO()) as fake_out:
            code = main(["--json"])
            self.assertEqual(code, 0)
            output = fake_out.getvalue()
            parsed = json.loads(output)
            self.assertEqual(parsed["accounts_checked"], ["alice@test.com"])
            self.assertEqual(parsed["per_account_counts"], {"alice@test.com": 1})
            self.assertEqual(parsed["errors"], {})
            self.assertEqual(len(parsed["threads"]), 1)
            self.assertEqual(parsed["threads"][0]["id"], "th1")

    @patch("scripts.scan_inbox.scan_inbox")
    def test_main_human_readable_output(self, mock_scan):
        mock_scan.return_value = {
            "accounts_checked": ["alice@test.com"],
            "per_account_counts": {"alice@test.com": 1},
            "errors": {},
            "threads": [
                {
                    "id": "th1",
                    "account": "alice@test.com",
                    "date": "2026-11-05 10:00",
                    "from": "Alice <alice@test.com>",
                    "subject": "Test Subject",
                    "snippet": "Test snippet",
                    "labels": ["UNREAD"],
                    "message_count": 1,
                }
            ],
        }

        with patch("sys.stdout", new=io.StringIO()) as fake_out:
            code = main([])
            self.assertEqual(code, 0)
            output = fake_out.getvalue()
            self.assertIn("alice@test.com", output)
            self.assertIn("Found 1 unread thread(s)", output)
            self.assertIn("Test Subject", output)
            self.assertIn("Alice <alice@test.com>", output)

    @patch("scripts.scan_inbox.scan_inbox")
    def test_main_empty_readable_output(self, mock_scan):
        mock_scan.return_value = {
            "accounts_checked": ["alice@test.com"],
            "per_account_counts": {"alice@test.com": 0},
            "errors": {},
            "threads": [],
        }
        with patch("sys.stdout", new=io.StringIO()) as fake_out:
            code = main([])
            self.assertEqual(code, 0)
            output = fake_out.getvalue()
            self.assertIn("alice@test.com", output)
            self.assertIn("No threads found", output)

    @patch("scripts.scan_inbox.scan_inbox")
    def test_main_human_readable_with_errors(self, mock_scan):
        mock_scan.return_value = {
            "accounts_checked": ["acc1@test.com", "acc2@test.com"],
            "per_account_counts": {"acc1@test.com": 0},
            "errors": {"acc2@test.com": "Auth failed"},
            "threads": [],
        }
        with patch("sys.stdout", new=io.StringIO()) as fake_out:
            code = main([])
            self.assertEqual(code, 0)
            output = fake_out.getvalue()
            self.assertIn("acc1@test.com", output)
            self.assertIn("acc2@test.com", output)
            self.assertIn("Auth failed", output)
            self.assertIn("No threads found", output)

    @patch("scripts.scan_inbox.scan_inbox", side_effect=RuntimeError("Subprocess failed"))
    def test_main_error_handling(self, mock_scan):
        with patch("sys.stderr", new=io.StringIO()) as fake_err:
            code = main([])
            self.assertEqual(code, 1)
            err_output = fake_err.getvalue()
            self.assertIn("Error scanning inbox: Subprocess failed", err_output)


class TestReadEmail(unittest.TestCase):
    """Unit tests for read_email.py thread reader."""

    def test_decode_base64_payload(self):
        # Standard base64
        self.assertEqual(decode_base64_payload("SGVsbG8gV29ybGQ="), "Hello World")
        # URL safe base64 with missing padding
        import base64
        raw = "Special ? & = / test"
        urlsafe = base64.urlsafe_b64encode(raw.encode()).decode().rstrip("=")
        self.assertEqual(decode_base64_payload(urlsafe), raw)
        # Empty and None
        self.assertEqual(decode_base64_payload(""), "")
        self.assertEqual(decode_base64_payload(None), "")

    def test_extract_message_data_single_part(self):
        raw_msg = {
            "id": "msg001",
            "snippet": "Hello there",
            "payload": {
                "headers": [
                    {"name": "From", "value": "Boss <boss@company.com>"},
                    {"name": "To", "value": "Me <me@company.com>"},
                    {"name": "Cc", "value": "Team <team@company.com>"},
                    {"name": "Subject", "value": "Quarterly Planning"},
                    {"name": "Date", "value": "Thu, 5 Nov 2026 10:00:00 +0000"},
                ],
                "mimeType": "text/plain",
                "body": {
                    "data": "UGxlYXNlIHJldmlldyB0aGUgcm9hZG1hcC4=",  # "Please review the roadmap."
                    "size": 30,
                },
            },
        }

        extracted = extract_message_data(raw_msg)
        self.assertEqual(extracted["id"], "msg001")
        self.assertEqual(extracted["from"], "Boss <boss@company.com>")
        self.assertEqual(extracted["to"], "Me <me@company.com>")
        self.assertEqual(extracted["cc"], "Team <team@company.com>")
        self.assertEqual(extracted["subject"], "Quarterly Planning")
        self.assertEqual(extracted["clean_body"], "Please review the roadmap.")
        self.assertEqual(extracted["attachments"], [])

    def test_extract_message_data_multipart_with_attachment(self):
        raw_msg = {
            "id": "msg002",
            "snippet": "Attachment included",
            "payload": {
                "headers": [
                    {"name": "From", "value": "Client <client@corp.com>"},
                    {"name": "To", "value": "Me <me@company.com>"},
                    {"name": "Subject", "value": "Invoice #101"},
                    {"name": "Date", "value": "Thu, 5 Nov 2026 11:00:00 +0000"},
                ],
                "mimeType": "multipart/mixed",
                "parts": [
                    {
                        "mimeType": "multipart/alternative",
                        "parts": [
                            {
                                "mimeType": "text/plain",
                                "body": {"data": "UGxhaW4gdGV4dCBib2R5"},  # "Plain text body"
                            },
                            {
                                "mimeType": "text/html",
                                "body": {
                                    # "<p>HTML with <a href='https://link.com'>link</a></p>"
                                    "data": (
                                        "PHA-SFRNTCB3aXRoIDxhIGhyZWY9Imh0dHBzOi8vbGluay5jb20iP"
                                        "mxpbms8L2E-PC9wPg=="
                                    ),
                                },
                            },
                        ],
                    },
                    {
                        "filename": "invoice.pdf",
                        "mimeType": "application/pdf",
                        "body": {"size": 20480, "attachmentId": "att_pdf_123"},
                    },
                ],
            },
        }

        extracted = extract_message_data(raw_msg)
        self.assertEqual(extracted["id"], "msg002")
        self.assertIn("[link](https://link.com)", extracted["clean_body"])
        self.assertEqual(len(extracted["attachments"]), 1)
        att = extracted["attachments"][0]
        self.assertEqual(att["filename"], "invoice.pdf")
        self.assertEqual(att["mimeType"], "application/pdf")
        self.assertEqual(att["size"], 20480)
        self.assertEqual(att["attachmentId"], "att_pdf_123")

    @patch("scripts.read_email.run_gog")
    def test_read_thread_success(self, mock_run_gog):
        mock_payload = {
            "thread": {
                "id": "th100",
                "messages": [
                    {
                        "id": "msg1",
                        "payload": {
                            "headers": [
                                {"name": "From", "value": "Colleague <colleague@test.com>"},
                                {"name": "Subject", "value": "Project Sync"},
                                {"name": "Date", "value": "Thu, 5 Nov 2026 09:00:00"},
                            ],
                            "body": {"data": "SGVsbG8="},  # "Hello"
                        },
                    },
                    {
                        "id": "msg2",
                        "payload": {
                            "headers": [
                                {"name": "From", "value": "Me <me@test.com>"},
                                {"name": "Subject", "value": "Re: Project Sync"},
                                {"name": "Date", "value": "Thu, 5 Nov 2026 09:30:00"},
                            ],
                            "body": {"data": "SGVsbG8gYmFjaw=="},  # "Hello back"
                        },
                    },
                ],
            }
        }
        mock_run_gog.return_value = (0, mock_payload, json.dumps(mock_payload), "")

        res = read_thread("th100", account="work_account")

        self.assertEqual(res["id"], "th100")
        self.assertEqual(res["subject"], "Project Sync")
        self.assertEqual(res["message_count"], 2)
        self.assertEqual(len(res["messages"]), 2)
        self.assertEqual(res["latest_message"]["id"], "msg2")
        self.assertIn("mail.google.com", res["url"])
        self.assertIn("th100", res["url"])

        mock_run_gog.assert_called_once_with(
            ["gmail", "thread", "get", "th100", "--full"],
            account="work_account",
            json_mode=True,
        )

    @patch("scripts.read_email.run_gog")
    def test_read_thread_error(self, mock_run_gog):
        mock_run_gog.return_value = (1, None, "", "Thread not found")
        with self.assertRaises(RuntimeError) as ctx:
            read_thread("nonexistent", account="work_account")
        self.assertIn("Thread not found", str(ctx.exception))

    @patch("scripts.read_email.read_thread")
    def test_main_json_output(self, mock_read):
        mock_read.return_value = {
            "id": "th123",
            "subject": "Status Report",
            "message_count": 1,
            "messages": [
                {
                    "id": "m1",
                    "from": "alice@test.com",
                    "to": "bob@test.com",
                    "cc": "",
                    "date": "2026-11-05",
                    "clean_body": "All systems operational.",
                    "snippet": "All systems operational.",
                    "attachments": [],
                }
            ],
            "latest_message": {"id": "m1", "clean_body": "All systems operational."},
            "url": "https://mail.google.com/mail/u/work_account/#all/th123",
        }

        with patch("sys.stdout", new=io.StringIO()) as fake_out:
            code = read_email_main(["th123", "--json"])
            self.assertEqual(code, 0)
            parsed = json.loads(fake_out.getvalue())
            self.assertEqual(parsed["id"], "th123")
            self.assertEqual(parsed["subject"], "Status Report")

    @patch("scripts.read_email.read_thread")
    def test_main_readable_output(self, mock_read):
        mock_read.return_value = {
            "id": "th123",
            "subject": "Status Report",
            "message_count": 1,
            "messages": [
                {
                    "id": "m1",
                    "from": "alice@test.com",
                    "to": "bob@test.com",
                    "cc": "",
                    "date": "2026-11-05",
                    "clean_body": "All systems operational.",
                    "snippet": "All systems operational.",
                    "attachments": [{"filename": "log.txt", "size": 100}],
                }
            ],
            "latest_message": {"id": "m1", "clean_body": "All systems operational."},
            "url": "https://mail.google.com/mail/u/work_account/#all/th123",
        }

        with patch("sys.stdout", new=io.StringIO()) as fake_out:
            code = read_email_main(["th123"])
            self.assertEqual(code, 0)
            out = fake_out.getvalue()
            self.assertIn("Thread: Status Report", out)
            self.assertIn("alice@test.com", out)
            self.assertIn("All systems operational.", out)
            self.assertIn("log.txt", out)

    @patch("scripts.read_email.read_thread", side_effect=RuntimeError("Thread lookup failed"))
    def test_main_error_handling(self, mock_read):
        with patch("sys.stderr", new=io.StringIO()) as fake_err:
            code = read_email_main(["th_err"])
            self.assertEqual(code, 1)
            self.assertIn("Error reading thread: Thread lookup failed", fake_err.getvalue())


if __name__ == "__main__":
    unittest.main()
