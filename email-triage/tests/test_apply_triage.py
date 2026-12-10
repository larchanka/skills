#!/usr/bin/env python3
"""Unit tests for apply_triage.py and shared label helpers."""

import io
import json
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

# Add project root to sys.path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from scripts.apply_triage import (
    apply_triage,
    format_readable_labels,
    format_readable_setup,
    list_labels,
    main as triage_main,
    setup_triage_labels,
)
from scripts.common import create_label


class TestApplyTriage(unittest.TestCase):
    """Unit tests for apply_triage.py triage state modification and label management."""

    def test_dry_run_preview(self):
        with patch("scripts.apply_triage.run_gog") as mock_run_gog:
            res = apply_triage(
                ["th1", "th2"],
                mark_read=True,
                archive=True,
                trash=False,
                dry_run=True,
            )
            mock_run_gog.assert_not_called()
            self.assertTrue(res["dry_run"])
            self.assertEqual(res["thread_ids"], ["th1", "th2"])
            self.assertIn("UNREAD", res["remove_labels"])
            self.assertIn("INBOX", res["remove_labels"])
            self.assertEqual(len(res["details"]), 2)

    @patch("scripts.apply_triage.run_gog")
    def test_apply_triage_mark_read_and_archive(self, mock_run_gog):
        mock_run_gog.return_value = (0, {"status": "ok"}, "{}", "")
        res = apply_triage(
            ["th1"],
            mark_read=True,
            archive=True,
            account="work_account",
        )
        self.assertFalse(res["dry_run"])
        self.assertTrue(res["success"])
        mock_run_gog.assert_called_once_with(
            ["gmail", "thread", "modify", "th1", "--remove=INBOX,UNREAD"],
            account="work_account",
            json_mode=True,
        )

    @patch("scripts.apply_triage.run_gog")
    def test_apply_triage_trash(self, mock_run_gog):
        mock_run_gog.return_value = (0, {"status": "ok"}, "{}", "")
        res = apply_triage(
            ["th1"],
            mark_read=True,
            trash=True,
            account="personal",
        )
        self.assertTrue(res["success"])
        mock_run_gog.assert_called_once_with(
            ["gmail", "thread", "modify", "th1", "--add=TRASH", "--remove=UNREAD"],
            account="personal",
            json_mode=True,
        )

    @patch("scripts.apply_triage.run_gog")
    @patch("scripts.common.run_gog")
    def test_apply_triage_custom_labels(self, mock_common_gog, mock_apply_gog):
        mock_common_gog.return_value = (
            0,
            {"labels": [{"id": "L1", "name": "Triage/Needs-Reply", "type": "user"}]},
            "{}",
            "",
        )
        mock_apply_gog.return_value = (0, {"status": "ok"}, "{}", "")
        res = apply_triage(
            ["th1"],
            add_labels=["Triage/Needs-Reply", "Important"],
            remove_labels=["Spam"],
        )
        self.assertTrue(res["success"])
        mock_apply_gog.assert_called_once_with(
            [
                "gmail",
                "thread",
                "modify",
                "th1",
                "--add=Important,Triage/Needs-Reply",
                "--remove=Spam",
            ],
            account=None,
            json_mode=True,
        )

    def test_permanent_delete_safety_check(self):
        with self.assertRaises(RuntimeError) as ctx:
            apply_triage(["th1"], delete=True, force=False)
        self.assertIn("--force", str(ctx.exception))

    @patch("scripts.apply_triage.run_gog")
    def test_permanent_delete_with_force(self, mock_run_gog):
        mock_run_gog.return_value = (0, {"status": "deleted"}, "{}", "")
        res = apply_triage(["th1", "th2"], delete=True, force=True)
        self.assertTrue(res["success"])
        self.assertEqual(mock_run_gog.call_count, 2)
        mock_run_gog.assert_any_call(
            ["gmail", "batch", "delete", "th1", "--force"],
            account=None,
            json_mode=True,
        )
        mock_run_gog.assert_any_call(
            ["gmail", "batch", "delete", "th2", "--force"],
            account=None,
            json_mode=True,
        )

    @patch("scripts.apply_triage.apply_triage")
    def test_cli_main_dry_run_json(self, mock_apply):
        mock_apply.return_value = {
            "dry_run": True,
            "thread_ids": ["th1"],
            "add_labels": ["TRASH"],
            "remove_labels": ["UNREAD"],
            "success": True,
            "details": [{"thread_id": "th1", "actions": ["trash", "mark_read"]}],
        }

        with patch("sys.stdout", new=io.StringIO()) as fake_out:
            code = triage_main(["th1", "--mark-read", "--trash", "--dry-run", "--json"])
            self.assertEqual(code, 0)
            parsed = json.loads(fake_out.getvalue())
            self.assertTrue(parsed["dry_run"])
            self.assertEqual(parsed["thread_ids"], ["th1"])

    @patch("scripts.apply_triage.apply_triage")
    def test_cli_main_readable(self, mock_apply):
        mock_apply.return_value = {
            "dry_run": False,
            "thread_ids": ["th1"],
            "add_labels": [],
            "remove_labels": ["INBOX", "UNREAD"],
            "delete": False,
            "success": True,
            "details": [{"thread_id": "th1", "actions": ["mark_read", "archive"]}],
        }

        with patch("sys.stdout", new=io.StringIO()) as fake_out:
            code = triage_main(["th1", "--mark-read", "--archive"])
            self.assertEqual(code, 0)
            out = fake_out.getvalue()
            self.assertIn("Triage Actions Applied", out)
            self.assertIn("th1", out)

    def test_cli_main_delete_without_force_fails(self):
        with patch("sys.stderr", new=io.StringIO()) as fake_err:
            code = triage_main(["th1", "--delete"])
            self.assertEqual(code, 1)
            self.assertIn("Permanent deletion requires --force", fake_err.getvalue())

    @patch("scripts.common.run_gog")
    def test_list_labels_single_account(self, mock_run_gog):
        mock_run_gog.return_value = (
            0,
            {
                "labels": [
                    {"id": "INBOX", "name": "INBOX", "type": "system"},
                    {"id": "L1", "name": "Triage/FYI", "type": "user"},
                ]
            },
            "{}",
            "",
        )
        labels = list_labels(account="work_account")
        self.assertEqual(len(labels), 2)
        self.assertEqual(labels[0]["name"], "INBOX")
        self.assertEqual(labels[1]["name"], "Triage/FYI")
        mock_run_gog.assert_called_once_with(
            ["gmail", "labels", "list"],
            account="work_account",
            json_mode=True,
        )

    @patch("scripts.common.run_gog", return_value=(1, None, "", "API Forbidden"))
    def test_list_labels_error_raises(self, mock_run_gog):
        with self.assertRaises(RuntimeError) as ctx:
            list_labels(account="work_account")
        self.assertIn("API Forbidden", str(ctx.exception))

    @patch("scripts.common.run_gog", return_value=(1, None, "", "Label create failed"))
    def test_create_label_error_raises(self, mock_run_gog):
        with self.assertRaises(RuntimeError) as ctx:
            create_label("Triage/Bad", account="work_account")
        self.assertIn("Label create failed", str(ctx.exception))

    @patch("scripts.common.resolve_account", return_value="work@company.com")
    @patch("scripts.common.run_gog")
    def test_cli_list_labels_single_account_json(self, mock_run_gog, mock_resolve):
        mock_run_gog.return_value = (
            0,
            {"labels": [{"id": "INBOX", "name": "INBOX", "type": "system"}]},
            "{}",
            "",
        )
        with patch("sys.stdout", new=io.StringIO()) as fake_out:
            code = triage_main(["--list-labels", "--account", "work_account", "--json"])
            self.assertEqual(code, 0)
            parsed = json.loads(fake_out.getvalue())
            self.assertEqual(parsed["accounts"]["work@company.com"][0]["name"], "INBOX")
            self.assertEqual(parsed["errors"], {})

    @patch(
        "scripts.common.get_configured_accounts",
        return_value=["acc1@test.com", "acc2@test.com"],
    )
    @patch("scripts.common.run_gog")
    def test_cli_list_labels_multi_account_json(self, mock_run_gog, mock_configured):
        mock_run_gog.side_effect = [
            (0, {"labels": [{"id": "INBOX", "name": "INBOX", "type": "system"}]}, "{}", ""),
            (0, {"labels": [{"id": "L1", "name": "Work", "type": "user"}]}, "{}", ""),
        ]
        with patch("sys.stdout", new=io.StringIO()) as fake_out:
            code = triage_main(["--list-labels", "--json"])
            self.assertEqual(code, 0)
            parsed = json.loads(fake_out.getvalue())
            self.assertEqual(parsed["accounts"]["acc1@test.com"][0]["name"], "INBOX")
            self.assertEqual(parsed["accounts"]["acc2@test.com"][0]["name"], "Work")
            self.assertEqual(parsed["errors"], {})

    @patch("scripts.common.resolve_account", return_value="work@company.com")
    @patch("scripts.common.run_gog", return_value=(1, None, "", "Token expired"))
    def test_cli_list_labels_all_fail_returns_exit_1(self, mock_run_gog, mock_resolve):
        with patch("sys.stdout", new=io.StringIO()) as fake_out:
            code = triage_main(["--list-labels", "--account", "work_account", "--json"])
            self.assertEqual(code, 1)
            parsed = json.loads(fake_out.getvalue())
            self.assertEqual(parsed["accounts"], {})
            self.assertIn("Token expired", parsed["errors"]["work@company.com"])

    @patch("scripts.common.resolve_account", return_value="work@company.com")
    @patch("scripts.common.run_gog")
    def test_setup_triage_labels_single_account_idempotent(self, mock_run_gog, mock_resolve):
        mock_run_gog.side_effect = [
            (
                0,
                {
                    "labels": [
                        {"id": "INBOX", "name": "INBOX", "type": "system"},
                        {"id": "L1", "name": "Triage/FYI", "type": "user"},
                    ]
                },
                "{}",
                "",
            ),
            (0, {"id": "L2", "name": "Triage/Action-Needed"}, "{}", ""),
            (0, {"id": "L3", "name": "Triage/Waiting"}, "{}", ""),
        ]
        res = setup_triage_labels(account="work_account", dry_run=False)
        self.assertFalse(res["dry_run"])
        self.assertEqual(res["status"], "ok")
        self.assertEqual(res["errors"], {})
        acc_res = res["accounts"]["work@company.com"]
        self.assertEqual(acc_res["existing"], ["Triage/FYI"])
        self.assertEqual(acc_res["created"], ["Triage/Action-Needed", "Triage/Waiting"])

    @patch(
        "scripts.common.get_configured_accounts",
        return_value=["acc1@test.com", "acc2@test.com"],
    )
    @patch("scripts.common.run_gog")
    def test_setup_triage_labels_multi_account_and_partial_error(self, mock_run_gog, mock_configured):
        mock_run_gog.side_effect = [
            (
                0,
                {
                    "labels": [
                        {"id": "L1", "name": "Triage/Action-Needed", "type": "user"},
                        {"id": "L2", "name": "Triage/Waiting", "type": "user"},
                        {"id": "L3", "name": "Triage/FYI", "type": "user"},
                    ]
                },
                "{}",
                "",
            ),
            (1, None, "", "Auth failed"),
        ]
        res = setup_triage_labels(account=None, dry_run=False)
        self.assertEqual(res["status"], "partial")
        self.assertEqual(res["accounts"]["acc1@test.com"]["created"], [])
        self.assertEqual(len(res["accounts"]["acc1@test.com"]["existing"]), 3)
        self.assertIn("Auth failed", res["errors"]["acc2@test.com"])

    @patch("scripts.common.resolve_account", return_value="work@company.com")
    @patch("scripts.common.run_gog", return_value=(1, None, "", "Auth failed"))
    def test_setup_triage_labels_all_fail_status_error_and_exit_1(self, mock_run_gog, mock_resolve):
        with patch("sys.stdout", new=io.StringIO()) as fake_out:
            code = triage_main(["--setup-labels", "--account", "work_account", "--json"])
            self.assertEqual(code, 1)
            parsed = json.loads(fake_out.getvalue())
            self.assertEqual(parsed["status"], "error")
            self.assertEqual(parsed["accounts"], {})
            self.assertIn("Auth failed", parsed["errors"]["work@company.com"])

    @patch("scripts.common.resolve_account", return_value="work@company.com")
    @patch("scripts.common.run_gog")
    def test_cli_setup_labels_dry_run_json(self, mock_run_gog, mock_resolve):
        mock_run_gog.return_value = (0, {"labels": []}, "{}", "")
        with patch("sys.stdout", new=io.StringIO()) as fake_out:
            code = triage_main(["--setup-labels", "--account", "work_account", "--dry-run", "--json"])
            self.assertEqual(code, 0)
            parsed = json.loads(fake_out.getvalue())
            self.assertTrue(parsed["dry_run"])
            self.assertEqual(len(parsed["accounts"]["work@company.com"]["created"]), 3)
            mock_run_gog.assert_called_once()

    def test_format_readable_labels_with_errors(self):
        text = format_readable_labels({
            "accounts": {
                "acc1@test.com": [
                    {"id": "INBOX", "name": "INBOX", "type": "system"},
                    {"id": "L1", "name": "Work", "type": "user"},
                ]
            },
            "errors": {"acc2@test.com": "Auth expired"},
        })
        self.assertIn("Gmail Labels for acc1@test.com (2 total):", text)
        self.assertIn("INBOX", text)
        self.assertIn("Work", text)
        self.assertIn("Error listing labels for acc2@test.com: Auth expired", text)

    def test_format_readable_setup_with_errors(self):
        text = format_readable_setup({
            "dry_run": True,
            "accounts": {
                "acc1@test.com": {
                    "created": ["Triage/Action-Needed"],
                    "existing": ["Triage/FYI"],
                }
            },
            "errors": {"acc2@test.com": "Permission denied"},
        })
        self.assertIn("[SIMULATED] Triage Label Setup Completed", text)
        self.assertIn("Account: acc1@test.com", text)
        self.assertIn("Created:  Triage/Action-Needed", text)
        self.assertIn("Existing: Triage/FYI", text)
        self.assertIn("Error setting up labels for acc2@test.com: Permission denied", text)

    @patch("scripts.apply_triage.run_gog")
    @patch("scripts.common.run_gog")
    def test_apply_triage_auto_ensures_missing_labels(self, mock_common_gog, mock_apply_gog):
        mock_common_gog.side_effect = [
            (0, {"labels": [{"id": "L1", "name": "Work", "type": "user"}]}, "{}", ""),
            (0, {"id": "L2", "name": "Triage/Action-Needed"}, "{}", ""),
        ]
        mock_apply_gog.return_value = (0, {"status": "ok"}, "{}", "")
        res = apply_triage(
            ["th1"],
            add_labels=["Work", "Triage/Action-Needed"],
            account="work_account",
        )
        self.assertTrue(res["success"])
        self.assertEqual(mock_common_gog.call_count, 2)
        self.assertEqual(
            mock_common_gog.call_args_list[0][0][0],
            ["gmail", "labels", "list"],
        )
        self.assertEqual(
            mock_common_gog.call_args_list[1][0][0],
            ["gmail", "labels", "create", "Triage/Action-Needed"],
        )
        mock_apply_gog.assert_called_once_with(
            ["gmail", "thread", "modify", "th1", "--add=Triage/Action-Needed,Work"],
            account="work_account",
            json_mode=True,
        )

    @patch("scripts.apply_triage.run_gog")
    @patch("scripts.common.run_gog")
    def test_apply_triage_skips_system_labels_when_ensuring(self, mock_common_gog, mock_apply_gog):
        mock_apply_gog.return_value = (0, {"status": "ok"}, "{}", "")
        res = apply_triage(
            ["th1"],
            trash=True,
            add_labels=["INBOX", "STARRED", "IMPORTANT"],
            account="personal",
        )
        self.assertTrue(res["success"])
        mock_common_gog.assert_not_called()
        mock_apply_gog.assert_called_once_with(
            ["gmail", "thread", "modify", "th1", "--add=IMPORTANT,INBOX,STARRED,TRASH"],
            account="personal",
            json_mode=True,
        )

    @patch("scripts.apply_triage.run_gog")
    @patch("scripts.common.run_gog")
    def test_apply_triage_dry_run_skips_auto_ensure(self, mock_common_gog, mock_apply_gog):
        res = apply_triage(
            ["th1"],
            add_labels=["Triage/BrandNew"],
            dry_run=True,
        )
        self.assertTrue(res["dry_run"])
        mock_common_gog.assert_not_called()
        mock_apply_gog.assert_not_called()

    @patch("scripts.apply_triage.run_gog")
    @patch("scripts.common.run_gog")
    def test_apply_triage_combined_triage_and_draft(self, mock_common_gog, mock_apply_gog):
        mock_common_gog.return_value = (
            0,
            {"labels": [{"id": "L1", "name": "Triage/Action-Needed", "type": "user"}]},
            "{}",
            "",
        )
        mock_apply_gog.side_effect = [
            (0, {"status": "ok"}, "{}", ""),
            (0, {"id": "draft_123"}, "{}", ""),
        ]
        res = apply_triage(
            ["th1"],
            add_labels=["Triage/Action-Needed"],
            draft_body="I will review this.",
            reply_message_id="msg10",
            to="alice@test.com",
            subject="Re: Sync",
            account="work_account",
        )
        self.assertTrue(res["success"])
        self.assertEqual(res["thread_ids"], ["th1"])
        self.assertEqual(res["draft"]["status"], "created")
        self.assertEqual(res["draft"]["draft_id"], "draft_123")
        self.assertEqual(res["draft"]["message_id"], "msg10")
        self.assertEqual(mock_apply_gog.call_count, 2)
        self.assertEqual(
            mock_apply_gog.call_args_list[0][0][0],
            ["gmail", "thread", "modify", "th1", "--add=Triage/Action-Needed"],
        )
        draft_cmd = mock_apply_gog.call_args_list[1][0][0]
        self.assertEqual(draft_cmd[:3], ["gmail", "drafts", "create"])
        self.assertIn("--reply-to-message-id=msg10", draft_cmd)
        self.assertIn("--to=alice@test.com", draft_cmd)
        self.assertIn("--subject=Re: Sync", draft_cmd)

    @patch("scripts.apply_triage.run_gog")
    @patch("scripts.common.run_gog")
    def test_apply_triage_standalone_draft(self, mock_common_gog, mock_apply_gog):
        mock_apply_gog.return_value = (0, {"id": "draft_standalone"}, "{}", "")
        res = apply_triage(
            [],
            draft_body="Thanks!",
            reply_message_id="msg20",
            to="bob@test.com",
            cc="team@test.com",
            subject="Re: Hello",
            reply_all=True,
            account="personal",
        )
        self.assertTrue(res["success"])
        self.assertEqual(res["thread_ids"], [])
        self.assertEqual(res["draft"]["draft_id"], "draft_standalone")
        self.assertTrue(res["draft"]["reply_all"])
        mock_common_gog.assert_not_called()
        mock_apply_gog.assert_called_once()
        cmd = mock_apply_gog.call_args[0][0]
        self.assertEqual(cmd[:3], ["gmail", "drafts", "create"])
        self.assertIn("--cc=team@test.com", cmd)

    @patch("scripts.apply_triage.run_gog")
    @patch("scripts.common.run_gog")
    def test_apply_triage_dry_run_triage_and_draft(self, mock_common_gog, mock_apply_gog):
        res = apply_triage(
            ["th1"],
            add_labels=["Triage/Action-Needed"],
            mark_read=True,
            draft_body="Will follow up tomorrow.",
            reply_message_id="msg10",
            to="alice@test.com",
            subject="Re: Sync",
            dry_run=True,
        )
        mock_common_gog.assert_not_called()
        mock_apply_gog.assert_not_called()
        self.assertTrue(res["dry_run"])
        self.assertEqual(res["status"], "simulated")
        self.assertEqual(res["add_labels"], ["Triage/Action-Needed"])
        self.assertEqual(res["remove_labels"], ["UNREAD"])
        self.assertTrue(res["draft"]["dry_run"])
        self.assertEqual(res["draft"]["status"], "simulated")
        self.assertEqual(res["draft"]["body"], "Will follow up tomorrow.")

    def test_apply_triage_draft_empty_body_raises(self):
        with patch("scripts.apply_triage.run_gog") as mock_run_gog:
            with self.assertRaises(ValueError) as ctx:
                apply_triage(["th1"], add_labels=["Triage/FYI"], draft_body="   ", reply_message_id="msg10")
            self.assertIn("cannot be empty", str(ctx.exception))
            mock_run_gog.assert_not_called()

    def test_apply_triage_draft_missing_reply_message_id_raises(self):
        with self.assertRaises(ValueError) as ctx:
            apply_triage(["th1"], draft_body="Hello")
        self.assertIn("--reply-message-id", str(ctx.exception))

    @patch("scripts.apply_triage.run_gog")
    def test_cli_main_standalone_draft_json_and_readable(self, mock_run_gog):
        mock_run_gog.return_value = (0, {"id": "draft_cli_1"}, "{}", "")
        with patch("sys.stdout", new=io.StringIO()) as fake_out:
            code = triage_main([
                "--reply-message-id", "msg55",
                "--draft-body", "Sounds good.",
                "--to", "alice@test.com",
                "--subject", "Re: Plan",
                "--json",
            ])
            self.assertEqual(code, 0)
            parsed = json.loads(fake_out.getvalue())
            self.assertEqual(parsed["draft"]["draft_id"], "draft_cli_1")

        mock_run_gog.return_value = (0, {"id": "draft_cli_2"}, "{}", "")
        with patch("sys.stdout", new=io.StringIO()) as fake_out:
            code = triage_main([
                "--reply-message-id", "msg55",
                "--draft-body", "Sounds good.",
                "--to", "alice@test.com",
                "--subject", "Re: Plan",
            ])
            self.assertEqual(code, 0)
            self.assertIn("Draft Reply Created", fake_out.getvalue())

    @patch("scripts.apply_triage.run_gog")
    @patch("scripts.common.run_gog")
    def test_cli_main_combined_triage_and_draft_file(self, mock_common_gog, mock_apply_gog):
        import tempfile
        mock_common_gog.return_value = (
            0,
            {"labels": [{"id": "L1", "name": "Triage/Action-Needed", "type": "user"}]},
            "{}",
            "",
        )
        mock_apply_gog.side_effect = [
            (0, {"status": "ok"}, "{}", ""),
            (0, {"id": "draft_file_1"}, "{}", ""),
        ]
        with tempfile.NamedTemporaryFile("w", encoding="utf-8", suffix=".txt") as tf:
            tf.write("Draft from file.")
            tf.flush()
            with patch("sys.stdout", new=io.StringIO()) as fake_out:
                code = triage_main([
                    "th1",
                    "--add-label", "Triage/Action-Needed",
                    "--reply-message-id", "msg77",
                    "--draft-file", tf.name,
                    "--to", "bob@test.com",
                    "--subject", "Re: File",
                    "--reply-all",
                    "--cc", "cc@test.com",
                ])
                self.assertEqual(code, 0)
                out = fake_out.getvalue()
                self.assertIn("Triage Actions Applied", out)
                self.assertIn("Draft Reply Created", out)

    def test_cli_main_missing_threads_and_draft_fails(self):
        with patch("sys.stderr", new=io.StringIO()) as fake_err:
            code = triage_main([])
            self.assertEqual(code, 1)
            self.assertIn("At least one thread_id or draft option", fake_err.getvalue())

    def test_cli_main_draft_body_without_reply_message_id_fails(self):
        with patch("sys.stderr", new=io.StringIO()) as fake_err:
            code = triage_main(["--draft-body", "Hello"])
            self.assertEqual(code, 1)
            self.assertIn("--reply-message-id", fake_err.getvalue())

    @patch("scripts.apply_triage.run_gog", return_value=(1, None, "", "Modify failed"))
    def test_apply_triage_modify_error_raises(self, mock_run_gog):
        with self.assertRaises(RuntimeError) as ctx:
            apply_triage(["th1"], mark_read=True)
        self.assertIn("Modify failed", str(ctx.exception))

    @patch("scripts.apply_triage.run_gog", return_value=(1, None, "", "Delete failed"))
    def test_apply_triage_delete_error_raises(self, mock_run_gog):
        with self.assertRaises(RuntimeError) as ctx:
            apply_triage(["th1"], delete=True, force=True)
        self.assertIn("Delete failed", str(ctx.exception))


if __name__ == "__main__":
    unittest.main()
