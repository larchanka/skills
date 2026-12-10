#!/usr/bin/env python3
"""Unit tests for consolidated slack-cli automation scripts."""

import io
import json
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

scripts_dir = Path(__file__).parent.parent / "scripts"
sys.path.insert(0, str(scripts_dir))

import get_user_info
import list_channels
import read_messages
import slack_action


class TestSlackScripts(unittest.TestCase):
    @patch("list_channels.run_slackcli")
    def test_list_channels_filter(self, mock_run):
        fake_channels = [
            {"id": "C1", "name": "general", "is_channel": True, "num_members": 20, "topic": "All"},
            {"id": "C2", "name": "random", "is_channel": True, "num_members": 15, "topic": "Fun"},
            {"id": "C3", "name": "dev-general", "is_channel": True, "num_members": 5, "topic": "Dev"},
        ]
        mock_run.return_value = (0, {"conversations": fake_channels}, "", "")

        with patch.object(sys, "argv", ["list_channels.py", "--filter", "general"]):
            with patch("sys.stdout", new_callable=io.StringIO) as mock_stdout:
                list_channels.main()
                output = mock_stdout.getvalue()

        self.assertIn("Found 2 conversation(s)", output)
        self.assertIn("general", output)
        self.assertIn("dev-general", output)
        self.assertNotIn("random", output)

    @patch("list_channels.run_slackcli")
    def test_list_channels_unread(self, mock_run):
        mock_run.return_value = (
            0,
            {
                "unread_channels": [
                    {"id": "C1", "name": "general", "mention_count": 2},
                    {"id": "D1", "name": "alice", "is_im": True, "mention_count": 0},
                ],
                "threads": {"has_unreads": True, "mention_count": 1},
            },
            "",
            "",
        )

        with patch.object(sys, "argv", ["list_channels.py", "--unread"]):
            with patch("sys.stdout", new_callable=io.StringIO) as mock_stdout:
                list_channels.main()
                output = mock_stdout.getvalue()

        self.assertIn("Unread Conversations (2):", output)
        self.assertIn("#general", output)
        self.assertIn("2 mention(s)", output)
        self.assertIn("Threads: Has unreads (mentions: 1)", output)

    @patch("read_messages.run_slackcli")
    def test_read_messages_channel(self, mock_run):
        mock_run.return_value = (
            0,
            {
                "users": [{"id": "U1", "name": "alice", "real_name": "Alice Smith"}],
                "messages": [{"ts": "1712345678.000100", "user": "U1", "text": "Hello channel"}],
            },
            "",
            "",
        )

        with patch.object(sys, "argv", ["read_messages.py", "general", "--limit", "5"]):
            with patch("sys.stdout", new_callable=io.StringIO) as mock_stdout:
                read_messages.main()
                output = mock_stdout.getvalue()

        self.assertIn("Messages in general (1):", output)
        self.assertIn("Alice Smith (@alice)", output)
        self.assertIn("Hello channel", output)

    @patch("read_messages.run_slackcli")
    def test_read_messages_thread(self, mock_run):
        mock_run.return_value = (
            0,
            {
                "users": [{"id": "U1", "name": "alice", "real_name": "Alice Smith"}],
                "messages": [
                    {"ts": "1712345678.000100", "user": "U1", "text": "Parent msg"},
                    {"ts": "1712345680.000200", "user": "U1", "text": "Reply msg"},
                ],
            },
            "",
            "",
        )

        with patch.object(sys, "argv", ["read_messages.py", "general", "--thread-ts", "1712345678.000100"]):
            with patch("sys.stdout", new_callable=io.StringIO) as mock_stdout:
                read_messages.main()
                output = mock_stdout.getvalue()

        self.assertIn("=== Thread Parent:", output)
        self.assertIn("Parent msg", output)
        self.assertIn("Replies (1)", output)
        self.assertIn("Reply msg", output)

    @patch("slack_action.run_slackcli")
    def test_slack_action_send_dry_run(self, mock_run):
        mock_run.return_value = (0, None, "Dry run payload simulated", "")

        test_args = [
            "slack_action.py",
            "--recipient", "C0AJTS0J648",
            "--message", "Test message",
            "--dry-run",
        ]
        with patch.object(sys, "argv", test_args):
            with patch("sys.stdout", new_callable=io.StringIO) as mock_stdout:
                slack_action.main()
                output = mock_stdout.getvalue()

        self.assertIn("Dry run successful (no message posted):", output)
        cmd = mock_run.call_args[0][0]
        self.assertIn("--dry-run", cmd)
        self.assertIn("--recipient-id", cmd)

    @patch("slack_action.run_slackcli")
    def test_slack_action_combined_send_react_mark_read(self, mock_run):
        mock_run.side_effect = [
            (0, {"channel_id": "C123", "ts": "1712345678.999999"}, "", ""),
            (0, {"ok": True}, "", ""),
            (0, {"ok": True}, "", ""),
        ]

        test_args = [
            "slack_action.py",
            "--channel", "C123",
            "--timestamp", "1712345678.000100",
            "--thread-ts", "1712345678.000100",
            "--message", "Handled!",
            "--react", "white_check_mark",
            "--mark-read",
            "--json",
        ]
        with patch.object(sys, "argv", test_args):
            with patch("sys.stdout", new_callable=io.StringIO) as mock_stdout:
                slack_action.main()
                payload = json.loads(mock_stdout.getvalue())

        self.assertEqual([a["action"] for a in payload["actions"]], ["send", "react", "mark_read"])
        self.assertEqual(mock_run.call_count, 3)

    @patch("slack_action.run_slackcli")
    def test_slack_action_edit(self, mock_run):
        mock_run.return_value = (0, {"ok": True}, "", "")

        test_args = [
            "slack_action.py",
            "--edit",
            "--channel", "C123",
            "--timestamp", "1712345678.000100",
            "--message", "Updated",
        ]
        with patch.object(sys, "argv", test_args):
            with patch("sys.stdout", new_callable=io.StringIO) as mock_stdout:
                slack_action.main()
                output = mock_stdout.getvalue()

        self.assertIn("✔ Message edited successfully.", output)
        cmd = mock_run.call_args[0][0]
        self.assertEqual(cmd[:2], ["messages", "edit"])

    @patch("get_user_info.run_slackcli")
    def test_get_user_info(self, mock_run):
        fake_user = {
            "id": "U12345",
            "name": "john.doe",
            "real_name": "John Doe",
            "profile": {
                "display_name": "jdoe",
                "email": "jdoe@example.com",
                "title": "Staff Engineer",
                "status_text": "Working",
                "status_emoji": ":laptop:",
            },
            "is_admin": False,
            "is_bot": False,
            "deleted": False,
            "tz": "Europe/Amsterdam",
        }
        mock_run.return_value = (0, fake_user, "", "")

        with patch.object(sys, "argv", ["get_user_info.py", "U12345"]):
            with patch("sys.stdout", new_callable=io.StringIO) as mock_stdout:
                get_user_info.main()
                output = mock_stdout.getvalue()

        self.assertIn("User: John Doe", output)
        self.assertIn("@john.doe", output)
        self.assertIn("Staff Engineer", output)


if __name__ == "__main__":
    unittest.main()
