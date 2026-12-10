#!/usr/bin/env python3
"""Scans Gmail inbox for unread threads using the gog CLI across one or all configured accounts."""

import argparse
import json
import sys
from pathlib import Path
from typing import Any, Optional

# Allow relative imports when run as a standalone script
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from scripts.common import get_configured_accounts, resolve_account, run_gog


def _scan_single_account(
    account: str,
    query: str,
    max_results: int,
) -> list[dict[str, Any]]:
    """Scans unread threads for a single Google account."""
    args = ["gmail", "search", query, f"--max={max_results}"]
    code, data, _, stderr = run_gog(args, account=account, json_mode=True)

    if code != 0:
        error_msg = stderr or f"gog gmail search failed for {account} with code {code}"
        raise RuntimeError(error_msg)

    if not isinstance(data, dict) or "threads" not in data:
        return []

    raw_threads = data.get("threads") or []
    normalized: list[dict[str, Any]] = []

    for t in raw_threads:
        raw_count = t.get("messageCount") or t.get("message_count") or 1
        normalized.append({
            "id": str(t.get("id", "")),
            "account": account,
            "date": str(t.get("date", "")),
            "from": str(t.get("from", "")),
            "subject": str(t.get("subject", "")),
            "snippet": str(t.get("snippet", "")),
            "labels": list(t.get("labels", [])),
            "message_count": int(raw_count),
        })

    return normalized


def scan_inbox(
    query: str = "is:unread in:inbox",
    max_results: int = 10,
    account: Optional[str] = None,
    all_accounts: bool = False,
) -> dict[str, Any]:
    """
    Queries Gmail threads matching `query` across one or all configured accounts.
    Default account is always queried first.
    """
    if account:
        target_accounts = [resolve_account(account)]
    else:
        # When account is None or all_accounts is set, query all configured accounts
        configured = get_configured_accounts()
        target_accounts = configured if configured else [resolve_account(None)]

    accounts_checked: list[str] = []
    per_account_counts: dict[str, int] = {}
    errors: dict[str, str] = {}
    all_threads: list[dict[str, Any]] = []
    for acc in target_accounts:
        accounts_checked.append(acc)
        try:
            threads = _scan_single_account(acc, query, max_results)
            per_account_counts[acc] = len(threads)
            all_threads.extend(threads)
        except Exception as exc:
            errors[acc] = str(exc)

    return {
        "accounts_checked": accounts_checked,
        "per_account_counts": per_account_counts,
        "errors": errors,
        "threads": all_threads,
    }


def _format_thread_entry(th: dict[str, Any]) -> list[str]:
    """Formats a single thread dictionary into readable summary lines."""
    th_id = th.get("id", "")
    account = th.get("account", "")
    date = th.get("date", "")
    count = th.get("message_count", 1)
    sender = th.get("from", "Unknown")
    subject = th.get("subject", "(No subject)")
    labels = ", ".join(th.get("labels", []))
    snippet = th.get("snippet", "")

    header = f"[{th_id}] {date} | {count} msg(s)"
    if account:
        header += f" | {account}"

    entry = [header, f"  From:    {sender}", f"  Subject: {subject}"]
    if labels:
        entry.append(f"  Labels:  {labels}")
    if snippet:
        entry.append(f"  Snippet: {snippet}")
    entry.append("-" * 80)
    return entry


def format_readable_summary(result: dict[str, Any], query: str) -> str:
    """Formats scan results (accounts, errors, threads) into a human-readable summary."""
    accounts_checked = result.get("accounts_checked", [])
    per_account_counts = result.get("per_account_counts", {})
    errors = result.get("errors", {})
    threads = result.get("threads", [])

    lines: list[str] = []
    if accounts_checked:
        account_parts = [
            f"{acc} (error)" if acc in errors else f"{acc} ({per_account_counts.get(acc, 0)})"
            for acc in accounts_checked
        ]
        lines.append(f"Accounts checked: {', '.join(account_parts)}")

    if errors:
        lines.append("Account errors:")
        for acc, err in errors.items():
            lines.append(f"  {acc}: {err}")

    if not threads:
        lines.append(f"No threads found matching query: '{query}'")
        return "\n".join(lines)

    lines.extend([
        f"Found {len(threads)} unread thread(s) matching '{query}':",
        "-" * 80,
    ])
    for th in threads:
        lines.extend(_format_thread_entry(th))

    return "\n".join(lines)


def parse_args(argv: Optional[list[str]] = None) -> argparse.Namespace:
    """Parses command-line arguments for scan_inbox."""
    parser = argparse.ArgumentParser(
        description="Scan Gmail inbox for unread threads using gog CLI."
    )
    parser.add_argument(
        "--query",
        "-q",
        default="is:unread in:inbox",
        help="Gmail search query syntax (default: 'is:unread in:inbox')",
    )
    parser.add_argument(
        "--max",
        "-m",
        type=int,
        default=10,
        help="Maximum number of threads to return per account (default: 10)",
    )
    parser.add_argument(
        "--account",
        "-a",
        default=None,
        help="Specific Google account alias or email (scans all if omitted)",
    )
    parser.add_argument(
        "--all-accounts",
        action="store_true",
        help="Scan through all configured accounts (default behavior when --account is omitted)",
    )
    parser.add_argument(
        "--json",
        "-j",
        action="store_true",
        help="Output structured JSON instead of human-readable text",
    )
    return parser.parse_args(argv)


def main(argv: Optional[list[str]] = None) -> int:
    """Entry point for the scan_inbox CLI command."""
    args = parse_args(argv)
    try:
        result = scan_inbox(
            query=args.query,
            max_results=args.max,
            account=args.account,
            all_accounts=args.all_accounts,
        )
    except Exception as exc:
        print(f"Error scanning inbox: {exc}", file=sys.stderr)
        return 1

    if args.json:
        print(json.dumps(result, indent=2))
    else:
        print(format_readable_summary(result, args.query))

    return 0


if __name__ == "__main__":
    sys.exit(main())
