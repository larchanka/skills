#!/usr/bin/env python3
"""Unified Slack write-action script: send, edit, react/unreact, and mark read."""

import argparse
import json
import sys
from pathlib import Path
from typing import Any, Optional

sys.path.insert(0, str(Path(__file__).parent))
from common import run_slackcli


def _fail(msg: str, code: int = 1) -> None:
    sys.stderr.write(f"Error: {msg}\n")
    sys.exit(code)


def _get_latest_ts(channel_id: str, workspace: Optional[str]) -> Optional[str]:
    """Fetches the latest message timestamp for a channel."""
    rc, data, _, _ = run_slackcli(
        ["conversations", "read", channel_id, "--limit", "1"],
        workspace=workspace,
        json_mode=True,
    )
    if rc != 0 or not data or not data.get("messages"):
        return None
    return data["messages"][0].get("ts")


def _mark_channel_read(
    channel: str,
    ts: Optional[str],
    workspace: Optional[str],
    dry_run: bool,
) -> tuple[bool, str, dict[str, Any]]:
    """Marks a single channel as read up to ts or latest message."""
    target_ts = ts or _get_latest_ts(channel, workspace)
    if not target_ts:
        return False, f"Could not find any messages in channel {channel}", {}

    cmd = ["conversations", "mark-read", channel, "--ts", target_ts]
    cmd.append("--dry-run" if dry_run else "--yes")

    rc, data, stdout, stderr = run_slackcli(cmd, workspace=workspace, json_mode=True)
    if rc != 0:
        return False, stderr or stdout, {}
    return True, f"Marked as read up to {target_ts}", data or {}


def _run_send(args: argparse.Namespace) -> dict[str, Any]:
    """Sends a new message or thread reply."""
    target = args.recipient or args.channel
    if not args.permalink and not target:
        _fail("Must provide --recipient/--channel or --permalink to send a message.")

    cmd = ["messages", "send"]
    if args.permalink:
        cmd.extend(["--permalink", args.permalink])
    else:
        cmd.extend(["--recipient-id", target])
    if args.thread_ts:
        cmd.extend(["--thread-ts", args.thread_ts])
    if args.message:
        cmd.extend(["--message", args.message])
    elif args.message_file:
        cmd.extend(["--message-file", args.message_file])
    for file_path in args.file:
        cmd.extend(["--file", file_path])
    if args.dry_run:
        cmd.append("--dry-run")

    code, data, stdout, stderr = run_slackcli(cmd, workspace=args.workspace, json_mode=True)
    if code != 0:
        _fail(f"({code}): {stderr or stdout}", code)

    return {
        "action": "send",
        "dry_run": args.dry_run,
        "output": stdout or stderr,
        "data": data or {},
    }


def _run_edit(args: argparse.Namespace) -> dict[str, Any]:
    """Edits an existing message."""
    target = args.channel or args.recipient
    ts = args.timestamp or args.ts
    if not args.permalink and not (target and ts):
        _fail("Must provide --permalink, or both --channel/--recipient and --timestamp to edit.")
    if not args.message:
        _fail("Must provide --message with the new text content when using --edit.")

    cmd = ["messages", "edit", "--message", args.message]
    if args.permalink:
        cmd.extend(["--permalink", args.permalink])
    else:
        cmd.extend(["--channel-id", target, "--timestamp", ts])
    if args.dry_run:
        cmd.append("--dry-run")

    code, data, stdout, stderr = run_slackcli(cmd, workspace=args.workspace, json_mode=True)
    if code != 0:
        _fail(f"({code}): {stderr or stdout}", code)

    return {
        "action": "edit",
        "dry_run": args.dry_run,
        "output": stdout or stderr,
        "data": data or {},
    }


def _run_reaction(args: argparse.Namespace, emoji: str, remove: bool) -> dict[str, Any]:
    """Adds or removes an emoji reaction."""
    target = args.channel or args.recipient
    ts = args.timestamp or args.ts
    if not args.permalink and not (target and ts):
        _fail("Must provide --permalink, or both --channel/--recipient and --timestamp for reactions.")

    emoji_clean = emoji.strip(":")
    verb = "unreact" if remove else "react"
    cmd = ["messages", verb, "--emoji", emoji_clean]
    if args.permalink:
        cmd.extend(["--permalink", args.permalink])
    else:
        cmd.extend(["--channel-id", target, "--timestamp", ts])
    if args.dry_run:
        cmd.append("--dry-run")

    code, data, stdout, stderr = run_slackcli(cmd, workspace=args.workspace, json_mode=True)
    if code != 0:
        _fail(f"({code}): {stderr or stdout}", code)

    return {
        "action": verb,
        "emoji": emoji_clean,
        "dry_run": args.dry_run,
        "output": stdout or stderr,
        "data": data or {},
    }


def _run_mark_read(args: argparse.Namespace) -> dict[str, Any]:
    """Marks one channel or all unread channels as read."""
    results: list[dict[str, Any]] = []
    if args.mark_all_read:
        rc, unread_data, _, stderr = run_slackcli(
            ["conversations", "unread"],
            workspace=args.workspace,
            json_mode=True,
        )
        if rc != 0:
            _fail(f"fetching unread channels: {stderr}", rc)

        unread_channels = (unread_data or {}).get("unread_channels", [])
        for ch in unread_channels:
            ch_id = ch.get("id")
            ch_name = ch.get("name", ch_id)
            success, msg, details = _mark_channel_read(ch_id, None, args.workspace, args.dry_run)
            results.append({
                "id": ch_id,
                "name": ch_name,
                "success": success,
                "message": msg,
                "details": details,
            })
    else:
        target = args.channel or args.recipient
        if not target:
            _fail("Must provide --channel/--recipient with --mark-read (or use --mark-all-read).")
        ts = args.ts or args.timestamp
        success, msg, details = _mark_channel_read(target, ts, args.workspace, args.dry_run)
        results.append({
            "id": target,
            "name": target,
            "success": success,
            "message": msg,
            "details": details,
        })

    return {"action": "mark_read", "dry_run": args.dry_run, "results": results}


def _print_readable(actions: list[dict[str, Any]], dry_run: bool) -> None:
    """Formats executed actions into human-readable output."""
    for item in actions:
        kind = item["action"]
        if kind == "send":
            if dry_run:
                print("Dry run successful (no message posted):")
                print(item["output"])
            else:
                data = item["data"]
                print("✔ Message sent successfully!")
                if data.get("channel_id"):
                    print(f"  Channel:   {data['channel_id']}")
                if data.get("ts"):
                    print(f"  Timestamp: {data['ts']}")
                if data.get("permalink"):
                    print(f"  Permalink: {data['permalink']}")
        elif kind == "edit":
            if dry_run:
                print("Dry run: message would be updated.")
                print(item["output"])
            else:
                print("✔ Message edited successfully.")
        elif kind in {"react", "unreact"}:
            emoji = item["emoji"]
            if dry_run:
                verb = "removed from" if kind == "unreact" else "added to"
                print(f"Dry run: reaction :{emoji}: would be {verb} message.")
                print(item["output"])
            else:
                verb = "Removed" if kind == "unreact" else "Added"
                print(f"✔ {verb} reaction :{emoji}: successfully.")
        elif kind == "mark_read":
            results = item["results"]
            if not results:
                print("No unread channels found.")
                continue
            prefix = "Dry run: " if dry_run else "✔ "
            for r in results:
                icon = prefix if r["success"] else "✖ "
                label = r["name"] if str(r["name"]).startswith("#") else f"#{r['name']}"
                print(f"{icon}{label}: {r['message']}")


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Perform Slack actions: send, edit, react/unreact, and mark read."
    )
    parser.add_argument("--recipient", "-r", type=str, default=None, help="Recipient channel ID, #name, @user, or email")
    parser.add_argument("--channel", "-c", type=str, default=None, help="Channel ID, name, or URL")
    parser.add_argument("--message", "-m", type=str, default=None, help="Message text (for send or --edit)")
    parser.add_argument("--message-file", type=str, default=None, help="File containing message body")
    parser.add_argument("--thread-ts", type=str, default=None, help="Parent timestamp for a thread reply")
    parser.add_argument("--timestamp", "-t", type=str, default=None, help="Target message timestamp (for edit/react/mark-read)")
    parser.add_argument("--ts", type=str, default=None, help="Alias for --timestamp")
    parser.add_argument("--permalink", "-p", type=str, default=None, help="Slack permalink URL")
    parser.add_argument("--file", "-f", type=str, action="append", default=[], help="File path to attach")
    parser.add_argument("--edit", action="store_true", help="Edit an existing message instead of sending")
    parser.add_argument("--react", action="append", default=[], help="Emoji reaction to add (without colons)")
    parser.add_argument("--unreact", action="append", default=[], help="Emoji reaction to remove (without colons)")
    parser.add_argument("--mark-read", action="store_true", help="Mark target channel as read")
    parser.add_argument("--mark-all-read", action="store_true", help="Mark all unread channels as read")
    parser.add_argument("--dry-run", action="store_true", help="Simulate actions without modifying Slack")
    parser.add_argument("--workspace", "-w", type=str, default=None, help="Specific Slack workspace name or ID")
    parser.add_argument("--json", action="store_true", help="Output structured JSON")

    args = parser.parse_args()
    has_send = bool((args.message or args.message_file) and not args.edit)
    has_any = any([has_send, args.edit, args.react, args.unreact, args.mark_read, args.mark_all_read])
    if not has_any:
        _fail("Specify at least one action: --message/--message-file, --edit, --react, --unreact, --mark-read, or --mark-all-read.")

    actions: list[dict[str, Any]] = []
    if args.edit:
        actions.append(_run_edit(args))
    elif args.message or args.message_file:
        actions.append(_run_send(args))

    for emoji in args.react:
        actions.append(_run_reaction(args, emoji, remove=False))
    for emoji in args.unreact:
        actions.append(_run_reaction(args, emoji, remove=True))

    if args.mark_read or args.mark_all_read:
        actions.append(_run_mark_read(args))

    if args.json:
        print(json.dumps({"actions": actions}, indent=2))
        return
    _print_readable(actions, args.dry_run)


if __name__ == "__main__":
    main()
