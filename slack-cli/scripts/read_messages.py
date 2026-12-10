#!/usr/bin/env python3
"""Read recent messages from a Slack channel, DM, or specific thread."""

import argparse
import json
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).parent))
from common import format_ts, run_slackcli


def _build_users_map(data: dict[str, Any]) -> dict[str, str]:
    """Maps Slack user IDs to human-readable display names and handles."""
    users_map: dict[str, str] = {}
    for u in data.get("users", []):
        uid = u.get("id")
        if uid:
            display = u.get("real_name") or u.get("name") or uid
            username = u.get("name")
            users_map[uid] = f"{display} (@{username})" if username else display
    return users_map


def _print_channel_messages(channel: str, messages: list[dict[str, Any]], users_map: dict[str, str]) -> None:
    """Formats and prints channel or DM messages."""
    print(f"Messages in {channel} ({len(messages)}):\n")
    for msg in messages:
        ts = msg.get("ts", "")
        readable_time = format_ts(ts)
        uid = msg.get("user") or msg.get("bot_id") or "Unknown"
        author = users_map.get(uid, uid)
        text = msg.get("text", "")

        header = f"[{readable_time}] {author} (ts: {ts})"
        print(header)
        print("-" * min(len(header), 80))
        print(text)

        reactions = msg.get("reactions", [])
        if reactions:
            reaction_strs = [f":{r.get('name')}: ({r.get('count')})" for r in reactions]
            print(f"Reactions: {' '.join(reaction_strs)}")

        reply_count = msg.get("reply_count", 0)
        thread_ts = msg.get("thread_ts")
        if reply_count > 0 and thread_ts:
            print(f"Thread: {reply_count} replies (thread_ts: {thread_ts})")

        files = msg.get("files", [])
        if files:
            file_names = [f.get("name") or f.get("title") or f.get("id") for f in files]
            print(f"Attachments: {', '.join(file_names)}")

        print()


def _print_thread_messages(messages: list[dict[str, Any]], users_map: dict[str, str]) -> None:
    """Formats and prints a thread parent message and its replies."""
    parent = messages[0]
    replies = messages[1:]

    p_time = format_ts(parent.get("ts", ""))
    p_uid = parent.get("user") or parent.get("bot_id") or "Unknown"
    p_author = users_map.get(p_uid, p_uid)
    print(f"=== Thread Parent: [{p_time}] {p_author} ===")
    print(parent.get("text", ""))
    print(f"Parent ts: {parent.get('ts')}\n")

    if replies:
        print(f"--- Replies ({len(replies)}) ---")
        for idx, r in enumerate(replies, start=1):
            r_time = format_ts(r.get("ts", ""))
            r_uid = r.get("user") or r.get("bot_id") or "Unknown"
            r_author = users_map.get(r_uid, r_uid)
            print(f"[{idx}] [{r_time}] {r_author} (ts: {r.get('ts')}):")
            print(f"    {r.get('text', '')}")
            reactions = r.get("reactions", [])
            if reactions:
                reaction_strs = [f":{rx.get('name')}: ({rx.get('count')})" for rx in reactions]
                print(f"    Reactions: {' '.join(reaction_strs)}")
            print()
    else:
        print("No replies in this thread yet.")


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Read recent messages from a Slack channel/DM or inspect a specific thread."
    )
    parser.add_argument(
        "channel",
        nargs="?",
        default=None,
        help="Channel ID, Slack URL, or channel name (omit if using --permalink)",
    )
    parser.add_argument(
        "positional_thread_ts",
        nargs="?",
        default=None,
        help="Optional thread parent timestamp (or use --thread-ts)",
    )
    parser.add_argument(
        "--thread-ts",
        "-t",
        type=str,
        default=None,
        help="Thread parent timestamp (e.g. 1712345678.123456)",
    )
    parser.add_argument(
        "--permalink",
        "-p",
        type=str,
        default=None,
        help="Slack permalink URL to a thread message",
    )
    parser.add_argument(
        "--limit",
        "-l",
        type=int,
        default=None,
        help="Maximum messages to return (default: 20 for channels, 50 for threads)",
    )
    parser.add_argument(
        "--exclude-replies",
        action="store_true",
        help="Exclude threaded replies when reading a channel",
    )
    parser.add_argument(
        "--oldest",
        type=str,
        default=None,
        help="Start of time range (timestamp or epoch seconds)",
    )
    parser.add_argument(
        "--latest",
        type=str,
        default=None,
        help="End of time range (timestamp or epoch seconds)",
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
    thread_ts = args.thread_ts or args.positional_thread_ts
    is_thread = bool(args.permalink or thread_ts)

    if not args.permalink and not args.channel:
        sys.stderr.write("Error: Provide either <channel> or --permalink <url>\n")
        sys.exit(1)

    limit = args.limit if args.limit is not None else (50 if is_thread else 20)
    cmd = ["conversations", "read"]

    if args.permalink:
        cmd.extend(["--permalink", args.permalink])
    elif thread_ts:
        cmd.extend([args.channel, "--thread-ts", thread_ts])
    else:
        cmd.append(args.channel)
        if args.exclude_replies:
            cmd.append("--exclude-replies")
        if args.oldest:
            cmd.extend(["--oldest", args.oldest])
        if args.latest:
            cmd.extend(["--latest", args.latest])

    cmd.extend(["--limit", str(limit)])

    code, data, stdout, stderr = run_slackcli(cmd, workspace=args.workspace, json_mode=True)
    if code != 0:
        sys.stderr.write(f"Error ({code}): {stderr or stdout}\n")
        sys.exit(code)

    if args.json:
        print(json.dumps(data or {}, indent=2))
        return

    payload = data or {}
    messages = payload.get("messages", [])
    if not messages:
        print("No thread messages found." if is_thread else f"No messages found for channel {args.channel}.")
        return

    users_map = _build_users_map(payload)
    if is_thread:
        _print_thread_messages(messages, users_map)
    else:
        _print_channel_messages(args.channel, messages, users_map)


if __name__ == "__main__":
    main()
