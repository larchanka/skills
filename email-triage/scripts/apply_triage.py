#!/usr/bin/env python3
"""Modifies Gmail thread labels and status (mark-read, archive, trash, delete, custom labels)."""

import argparse
import json
import sys
from pathlib import Path
from typing import Any, Optional

# Allow relative imports when run as a standalone script
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from scripts.common import (
    DEFAULT_TRIAGE_LABELS,
    create_draft_reply,
    ensure_labels_for_account,
    format_readable_draft_result,
    list_labels,
    resolve_draft_body,
    resolve_target_accounts,
    run_gog,
)


def list_labels_all(account: Optional[str] = None) -> dict[str, Any]:
    """Lists Gmail labels for the specified account or all configured accounts."""
    accounts_data: dict[str, list[dict[str, Any]]] = {}
    errors: dict[str, str] = {}
    for acc in resolve_target_accounts(account):
        try:
            accounts_data[acc] = list_labels(account=acc)
        except Exception as exc:
            errors[acc] = str(exc)
    return {"accounts": accounts_data, "errors": errors}


def setup_triage_labels(
    account: Optional[str] = None,
    dry_run: bool = False,
) -> dict[str, Any]:
    """Idempotently creates standard triage labels across target account(s)."""
    accounts_res: dict[str, dict[str, list[str]]] = {}
    errors: dict[str, str] = {}
    for acc in resolve_target_accounts(account):
        try:
            accounts_res[acc] = ensure_labels_for_account(
                DEFAULT_TRIAGE_LABELS, account=acc, dry_run=dry_run
            )
        except Exception as exc:
            errors[acc] = str(exc)

    return {
        "status": "ok" if not errors else ("partial" if accounts_res else "error"),
        "dry_run": dry_run,
        "accounts": accounts_res,
        "errors": errors,
    }


def format_readable_setup(result: dict[str, Any]) -> str:
    """Formats multi-account label setup results into readable text."""
    prefix = "[SIMULATED] " if result.get("dry_run", False) else ""
    lines = [f"{prefix}Triage Label Setup Completed", "=" * 60]
    for acc, res in result.get("accounts", {}).items():
        created = res.get("created") or []
        existing = res.get("existing") or []
        lines.append(f"Account: {acc}")
        lines.append(f"  Created:  {', '.join(created) if created else 'None (all exist)'}")
        if existing:
            lines.append(f"  Existing: {', '.join(existing)}")
        lines.append("-" * 60)
    for acc, err in result.get("errors", {}).items():
        lines.append(f"Error setting up labels for {acc}: {err}")
    return "\n".join(lines)


def format_readable_labels(result: dict[str, Any]) -> str:
    """Formats multi-account label listing results into readable tables."""
    lines: list[str] = []
    for acc, labels in result.get("accounts", {}).items():
        lines.extend([
            f"Gmail Labels for {acc} ({len(labels)} total):",
            "-" * 60,
            f"{'ID':<25} {'TYPE':<10} {'NAME'}",
            "-" * 60,
        ])
        for lbl in sorted(labels, key=lambda x: (x.get("type", ""), x.get("name", ""))):
            lines.append(f"{lbl.get('id', ''):<25} {lbl.get('type', ''):<10} {lbl.get('name', '')}")
        lines.append("-" * 60)
    for acc, err in result.get("errors", {}).items():
        lines.append(f"Error listing labels for {acc}: {err}")
    return "\n".join(lines)


def _split_label_args(label_args: Optional[list[str]]) -> set[str]:
    """Flattens a list of comma-separated or repeated label strings into a set."""
    labels: set[str] = set()
    if not label_args:
        return labels
    for item in label_args:
        for part in item.split(","):
            cleaned = part.strip()
            if cleaned:
                labels.add(cleaned)
    return labels


def _build_modify_args(thread_id: str, add_set: set[str], remove_set: set[str]) -> list[str]:
    """Builds gog CLI arguments for thread modify command."""
    args = ["gmail", "thread", "modify", thread_id]
    if add_set:
        args.append(f"--add={','.join(sorted(add_set))}")
    if remove_set:
        args.append(f"--remove={','.join(sorted(remove_set))}")
    return args


def _build_triage_plan(
    mark_read: bool,
    archive: bool,
    trash: bool,
    delete: bool,
    add_labels: Optional[list[str]],
    remove_labels: Optional[list[str]],
) -> tuple[set[str], set[str], list[str]]:
    """Calculates label additions, removals, and named actions for triage."""
    add_set = _split_label_args(add_labels)
    remove_set = _split_label_args(remove_labels)

    if mark_read:
        remove_set.add("UNREAD")
    if archive:
        remove_set.add("INBOX")
    if trash:
        add_set.add("TRASH")

    action_list = []
    if mark_read:
        action_list.append("mark_read")
    if archive:
        action_list.append("archive")
    if trash:
        action_list.append("trash")
    if delete:
        action_list.append("delete")

    return add_set, remove_set, action_list


def _execute_thread_mutation(
    thread_id: str,
    delete: bool,
    add_set: set[str],
    remove_set: set[str],
    account: Optional[str],
) -> None:
    """Executes state mutation for a single thread via gog CLI."""
    if delete:
        args = ["gmail", "batch", "delete", thread_id, "--force"]
        code, _, _, stderr = run_gog(args, account=account, json_mode=True)
        if code != 0:
            raise RuntimeError(stderr or f"Failed to permanently delete {thread_id}")
    elif add_set or remove_set:
        args = _build_modify_args(thread_id, add_set, remove_set)
        code, _, _, stderr = run_gog(args, account=account, json_mode=True)
        if code != 0:
            raise RuntimeError(stderr or f"Failed to modify labels on {thread_id}")


def _wants_draft(
    draft_body: Optional[str],
    draft_file: Optional[str],
    reply_message_id: Optional[str],
) -> bool:
    """Returns True if any draft-related argument was supplied."""
    return any(val is not None for val in (draft_body, draft_file, reply_message_id))


def _validate_draft_args(
    draft_body: Optional[str],
    draft_file: Optional[str],
    reply_message_id: Optional[str],
) -> Optional[str]:
    """Validates draft arguments and returns reply_message_id if a draft was requested."""
    if not _wants_draft(draft_body, draft_file, reply_message_id):
        return None
    if not reply_message_id:
        raise ValueError("--reply-message-id is required when creating a draft reply.")
    resolve_draft_body(body=draft_body, body_file=draft_file)
    return reply_message_id


def _apply_thread_mutations(
    thread_ids: list[str],
    delete: bool,
    add_set: set[str],
    remove_set: set[str],
    account: Optional[str],
    dry_run: bool,
) -> None:
    """Ensures labels and executes thread mutations when not in dry-run mode."""
    if dry_run or not thread_ids:
        return
    if not delete and add_set:
        ensure_labels_for_account(sorted(add_set), account=account, dry_run=False)
    for tid in thread_ids:
        _execute_thread_mutation(tid, delete, add_set, remove_set, account)


def apply_triage(
    thread_ids: list[str],
    mark_read: bool = False,
    archive: bool = False,
    trash: bool = False,
    delete: bool = False,
    force: bool = False,
    add_labels: Optional[list[str]] = None,
    remove_labels: Optional[list[str]] = None,
    dry_run: bool = False,
    account: Optional[str] = None,
    draft_body: Optional[str] = None,
    draft_file: Optional[str] = None,
    reply_message_id: Optional[str] = None,
    reply_all: bool = False,
    to: Optional[str] = None,
    cc: Optional[str] = None,
    subject: Optional[str] = None,
) -> dict[str, Any]:
    """
    Applies triage actions to one or more Gmail thread IDs and/or creates a draft reply.

    Args:
        thread_ids: List of Gmail thread IDs to modify (may be empty for standalone draft).
        mark_read: Removes UNREAD label.
        archive: Removes INBOX label.
        trash: Adds TRASH label (moves to Gmail Trash).
        delete: Permanently deletes thread(s) (requires force=True).
        force: Required to authorize permanent delete.
        add_labels: Additional labels to add.
        remove_labels: Additional labels to remove.
        dry_run: If True, simulates changes without executing them.
        account: Account alias or email address.
        draft_body: Optional draft reply body string.
        draft_file: Optional path to file containing draft reply body.
        reply_message_id: Message ID to reply to (required when creating a draft).
        reply_all: When True, includes original CC recipients in draft reply.
        to: Optional override recipient email address for draft reply.
        cc: Optional override CC email address for draft reply.
        subject: Optional override subject line for draft reply.

    Returns:
        Structured result dictionary.
    """
    if delete and not force:
        raise RuntimeError("Permanent deletion requires --force for safety.")

    validated_reply_id = _validate_draft_args(draft_body, draft_file, reply_message_id)
    add_set, remove_set, action_list = _build_triage_plan(
        mark_read=mark_read,
        archive=archive,
        trash=trash,
        delete=delete,
        add_labels=add_labels,
        remove_labels=remove_labels,
    )
    details = [
        {
            "thread_id": tid,
            "actions": action_list,
            "add_labels": sorted(add_set),
            "remove_labels": sorted(remove_set),
        }
        for tid in thread_ids
    ]

    _apply_thread_mutations(thread_ids, delete, add_set, remove_set, account, dry_run)

    result: dict[str, Any] = {
        "dry_run": dry_run,
        "thread_ids": thread_ids,
        "add_labels": sorted(add_set),
        "remove_labels": sorted(remove_set),
        "delete": delete,
        "success": True,
        "details": details,
    }
    if dry_run:
        result["status"] = "simulated"
    if validated_reply_id is not None:
        result["draft"] = create_draft_reply(
            message_id=validated_reply_id,
            body=draft_body,
            body_file=draft_file,
            to=to,
            cc=cc,
            subject=subject,
            reply_all=reply_all,
            dry_run=dry_run,
            account=account,
            gog_runner=run_gog,
        )
    return result


def _format_thread_item(item: dict[str, Any]) -> list[str]:
    """Formats a single thread triage detail entry into output lines."""
    lines = [
        f"Thread: {item.get('thread_id', '')}",
        f"  Actions: {', '.join(item.get('actions') or ['no-op'])}",
    ]
    adds = ", ".join(item.get("add_labels") or [])
    removes = ", ".join(item.get("remove_labels") or [])
    if adds:
        lines.append(f"  Added:   {adds}")
    if removes:
        lines.append(f"  Removed: {removes}")
    lines.append("-" * 60)
    return lines


def format_readable_triage_result(result: dict[str, Any]) -> str:
    """Formats triage execution results into a human-readable confirmation message."""
    draft_res = result.get("draft")
    thread_ids = result.get("thread_ids", [])
    if draft_res and not thread_ids:
        return format_readable_draft_result(draft_res)

    prefix = "[SIMULATED] " if result.get("dry_run", False) else ""
    lines = [f"{prefix}Triage Actions Applied ({len(thread_ids)} threads)", "=" * 60]
    for item in result.get("details", []):
        lines.extend(_format_thread_item(item))
    if draft_res:
        lines.append(format_readable_draft_result(draft_res))
    return "\n".join(lines)


def parse_args(argv: Optional[list[str]] = None) -> argparse.Namespace:
    """Parses command-line arguments for apply_triage."""
    parser = argparse.ArgumentParser(
        description="Apply triage label and status modifications to Gmail threads."
    )
    parser.add_argument(
        "thread_ids",
        nargs="*",
        help="One or more Gmail thread IDs to modify",
    )
    parser.add_argument(
        "--list-labels",
        action="store_true",
        help="List Gmail labels for the target account (or all configured accounts)",
    )
    parser.add_argument(
        "--setup-labels",
        action="store_true",
        help="Ensure standard triage labels exist for the target account (or all configured accounts)",
    )
    parser.add_argument(
        "--mark-read",
        action="store_true",
        help="Remove UNREAD label",
    )
    parser.add_argument(
        "--archive",
        action="store_true",
        help="Remove INBOX label",
    )
    parser.add_argument(
        "--trash",
        action="store_true",
        help="Add TRASH label (moves thread to Gmail Trash)",
    )
    parser.add_argument(
        "--delete",
        action="store_true",
        help="Permanently delete thread (requires --force)",
    )
    parser.add_argument(
        "--force",
        "-y",
        action="store_true",
        help="Confirm destructive operations (required for --delete)",
    )
    parser.add_argument(
        "--add-label",
        action="append",
        dest="add_labels",
        help="Label to add (can be repeated or comma-separated)",
    )
    parser.add_argument(
        "--remove-label",
        action="append",
        dest="remove_labels",
        help="Label to remove (can be repeated or comma-separated)",
    )
    parser.add_argument(
        "--dry-run",
        "-n",
        action="store_true",
        help="Simulate actions without modifying Gmail state",
    )
    parser.add_argument(
        "--json",
        "-j",
        action="store_true",
        help="Output structured JSON summary",
    )
    parser.add_argument(
        "--account",
        "-a",
        default=None,
        help="Google account alias or email (e.g. 'work_account', 'personal_account')",
    )
    parser.add_argument(
        "--draft-body",
        default=None,
        help="Draft reply body content string (requires --reply-message-id)",
    )
    parser.add_argument(
        "--draft-file",
        default=None,
        help="Path to file containing draft reply body (requires --reply-message-id)",
    )
    parser.add_argument(
        "--reply-message-id",
        default=None,
        help="Gmail message ID to reply to when creating a draft",
    )
    parser.add_argument(
        "--reply-all",
        action="store_true",
        help="Reply to all original recipients in the draft",
    )
    parser.add_argument(
        "--to",
        default=None,
        help="Optional override recipient email address for the draft",
    )
    parser.add_argument(
        "--cc",
        default=None,
        help="Optional override CC email address for the draft",
    )
    parser.add_argument(
        "--subject",
        default=None,
        help="Optional override subject line for the draft",
    )
    return parser.parse_args(argv)


def _emit_label_result(res: dict[str, Any], as_json: bool, formatter: Any) -> int:
    """Prints label command output and returns 1 if all accounts failed."""
    print(json.dumps(res, indent=2) if as_json else formatter(res))
    return 1 if res.get("errors") and not res.get("accounts") else 0


def main(argv: Optional[list[str]] = None) -> int:
    """Entry point for the apply_triage CLI command."""
    args = parse_args(argv)
    try:
        if args.list_labels:
            return _emit_label_result(
                list_labels_all(account=args.account), args.json, format_readable_labels
            )
        if args.setup_labels:
            return _emit_label_result(
                setup_triage_labels(account=args.account, dry_run=args.dry_run),
                args.json,
                format_readable_setup,
            )
        if not args.thread_ids and not _wants_draft(
            args.draft_body, args.draft_file, args.reply_message_id
        ):
            raise RuntimeError(
                "At least one thread_id or draft option (--reply-message-id with --draft-body/--draft-file) "
                "is required unless --list-labels or --setup-labels is used."
            )

        result = apply_triage(
            thread_ids=args.thread_ids,
            mark_read=args.mark_read,
            archive=args.archive,
            trash=args.trash,
            delete=args.delete,
            force=args.force,
            add_labels=args.add_labels,
            remove_labels=args.remove_labels,
            dry_run=args.dry_run,
            account=args.account,
            draft_body=args.draft_body,
            draft_file=args.draft_file,
            reply_message_id=args.reply_message_id,
            reply_all=args.reply_all,
            to=args.to,
            cc=args.cc,
            subject=args.subject,
        )
    except Exception as exc:
        print(f"Error applying triage: {exc}", file=sys.stderr)
        return 1

    print(json.dumps(result, indent=2) if args.json else format_readable_triage_result(result))
    return 0


if __name__ == "__main__":
    sys.exit(main())
