#!/usr/bin/env python3
"""List accessible channels, DMs, or unread conversations in a Slack workspace."""

import argparse
import json
import sys
from pathlib import Path
from typing import Any

# Add script directory to sys.path
sys.path.insert(0, str(Path(__file__).parent))
from common import run_slackcli


def _conversation_type(conv: dict[str, Any]) -> str:
    """Returns a human-readable conversation type label."""
    if conv.get("is_im"):
        return "DM"
    if conv.get("is_mpim"):
        return "Group DM"
    if conv.get("is_private"):
        return "Private"
    return "Public"


def _handle_unread(workspace: str | None, json_output: bool, filter_text: str, limit: int) -> None:
    """Fetches and prints unread channels, DMs, and thread status."""
    code, data, stdout, stderr = run_slackcli(
        ["conversations", "unread"],
        workspace=workspace,
        json_mode=True,
    )
    if code != 0:
        sys.stderr.write(f"Error ({code}): {stderr or stdout}\n")
        sys.exit(code)

    payload = dict(data or {})
    channels = payload.get("unread_channels", [])
    threads = payload.get("threads", {})

    if filter_text:
        pattern = filter_text.lower()
        channels = [c for c in channels if pattern in c.get("name", "").lower()]
    if limit > 0:
        channels = channels[:limit]

    if json_output:
        payload["unread_channels"] = channels
        print(json.dumps(payload, indent=2))
        return

    if not channels and not threads.get("has_unreads"):
        print("No unread messages or conversations found.")
        return

    print(f"Unread Conversations ({len(channels)}):\n")
    header = f"{'ID':<14} {'NAME':<32} {'TYPE':<10} {'MENTIONS'}"
    print(header)
    print("-" * len(header))

    for c in channels:
        cid = c.get("id", "")
        name = c.get("name", "<unnamed>")
        ctype = _conversation_type(c)
        mentions = c.get("mention_count", 0)
        mention_str = f"{mentions} mention(s)" if mentions > 0 else "-"
        print(f"{cid:<14} #{name:<31} {ctype:<10} {mention_str}")

    if threads.get("has_unreads"):
        print(f"\nThreads: Has unreads (mentions: {threads.get('mention_count', 0)})")


def _handle_all_channels(
    workspace: str | None,
    json_output: bool,
    types: str,
    filter_text: str,
    limit: int,
) -> None:
    """Fetches and prints all accessible workspace conversations."""
    cmd = ["conversations", "list"]
    if types:
        cmd.extend(["--types", types])

    code, data, stdout, stderr = run_slackcli(cmd, workspace=workspace, json_mode=True)
    if code != 0:
        sys.stderr.write(f"Error ({code}): {stderr or stdout}\n")
        sys.exit(code)

    if not data or "conversations" not in data:
        if json_output:
            print(json.dumps(data or {}))
        else:
            print("No conversations found.")
        return

    conversations = data.get("conversations", [])
    if filter_text:
        pattern = filter_text.lower()
        conversations = [c for c in conversations if pattern in c.get("name", "").lower()]
    if limit > 0:
        conversations = conversations[:limit]

    if json_output:
        print(json.dumps({"conversations": conversations, "count": len(conversations)}, indent=2))
        return

    print(f"Found {len(conversations)} conversation(s):\n")
    header = f"{'ID':<14} {'NAME':<32} {'TYPE':<10} {'MEMBERS':<8} {'TOPIC'}"
    print(header)
    print("-" * len(header))

    for c in conversations:
        cid = c.get("id", "")
        name = c.get("name", "<unnamed>")
        ctype = _conversation_type(c)
        members = str(c.get("num_members", "-"))
        topic = (c.get("topic") or c.get("purpose") or "").replace("\n", " ")
        if len(topic) > 40:
            topic = topic[:37] + "..."
        print(f"{cid:<14} #{name:<31} {ctype:<10} {members:<8} {topic}")


def main() -> None:
    parser = argparse.ArgumentParser(
        description="List Slack channels, private groups, DMs, or unread conversations."
    )
    parser.add_argument(
        "--unread",
        "-u",
        action="store_true",
        help="Show only unread channels, DMs, and threads",
    )
    parser.add_argument(
        "--filter",
        "-f",
        type=str,
        default="",
        help="Filter channels by name substring",
    )
    parser.add_argument(
        "--types",
        "-t",
        type=str,
        default="",
        help="Comma-separated channel types to include (e.g. public,private,im,mpim)",
    )
    parser.add_argument(
        "--limit",
        "-l",
        type=int,
        default=0,
        help="Limit the number of results shown (0 for all)",
    )
    parser.add_argument(
        "--workspace",
        "-w",
        type=str,
        default=None,
        help="Specific Slack workspace name or ID",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="Output raw JSON data",
    )

    args = parser.parse_args()
    if args.unread:
        _handle_unread(args.workspace, args.json, args.filter, args.limit)
    else:
        _handle_all_channels(args.workspace, args.json, args.types, args.filter, args.limit)


if __name__ == "__main__":
    main()
