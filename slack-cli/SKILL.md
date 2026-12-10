---
name: slack-cli
description: >-
  Interact with Slack workspaces safely via dedicated Python helper scripts.
  Allows reading unread messages, channels, threads, searching messages, sending
  messages, and reacting with emojis without direct CLI execution.
metadata:
   version: 2.0.0
---

# Slack CLI Helper Skill

This skill enables the agent to safely interact with Slack workspaces using a consolidated suite of Python scripts.

> [!IMPORTANT]
> **Strict Tool Policy: No Direct Raw CLI Fallback**
> Do **NOT** invoke the raw `slackcli` executable directly.
> You must **ONLY** use the approved Python scripts located in:
> `./scripts/`
>
> This ensures safe operations, eliminates accidental destructive actions (e.g. channel deletion or token exposure), and provides normalized output.

---

## Script Suite & Usage Reference

All scripts reside in `./scripts/`. Run them using `python3 <script-path> [options]`.

### 1. `list_channels.py` - Discover Channels, DMs, and Unreads
List public/private channels and DMs, or scan for unread conversations and mentions (`--unread`).

```bash
# Check unread channels, DMs, and threads
python3 ./scripts/list_channels.py --unread
python3 ./scripts/list_channels.py --unread --json

# List all channels, filter by name, or filter by type
python3 ./scripts/list_channels.py
python3 ./scripts/list_channels.py --filter "general"
python3 ./scripts/list_channels.py --types public,private --limit 20
```

---

### 2. `read_messages.py` - Read Channel/DM Messages or Threads
Fetch recent messages from any channel, private group, or DM, or inspect an entire thread with `--thread-ts` or `--permalink`. Automatically formats timestamps and resolves user IDs.

```bash
# Read recent messages from a channel by name or ID
python3 ./scripts/read_messages.py questions --limit 10
python3 ./scripts/read_messages.py "#questions" --exclude-replies --json

# Read an entire thread by channel + timestamp or permalink
python3 ./scripts/read_messages.py questions --thread-ts 1791446699.326619
python3 ./scripts/read_messages.py --permalink "https://workspace.slack.com/archives/C0123/p1791446699326619"
```

---

### 3. `slack_action.py` - Send, Edit, React, and Mark Read
Unified write-action script. Supports sending messages/thread replies, editing messages (`--edit`), adding/removing emoji reactions (`--react` / `--unreact`), and marking channels read (`--mark-read` / `--mark-all-read`) — individually or combined in a single command.

> [!TIP]
> Always use `--dry-run` to preview and validate the message target before posting to a shared or public channel.

```bash
# Preview / Dry run before posting
python3 ./scripts/slack_action.py \
  --recipient "#questions" \
  --message "Hello team" \
  --dry-run

# Reply in a thread, add a reaction, and mark the channel read in one call
python3 ./scripts/slack_action.py \
  --channel "#questions" \
  --timestamp 1791446699.326619 \
  --thread-ts 1791446699.326619 \
  --message "I found the charger!" \
  --react white_check_mark \
  --mark-read

# Edit an existing message
python3 ./scripts/slack_action.py \
  --edit \
  --channel questions \
  --timestamp 1791446699.326619 \
  --message "Updated message text"

# Remove a reaction or mark all unread channels read
python3 ./scripts/slack_action.py --channel questions --timestamp 1791446699.326619 --unreact thumbsup
python3 ./scripts/slack_action.py --mark-all-read
```

---

### 4. `search_messages.py` - Search Workspace History
Search across messages you have access to using keywords or Slack query operators (`after:YYYY-MM-DD`, `has:link`, etc.).

```bash
python3 ./scripts/search_messages.py "Thinkpad"
python3 ./scripts/search_messages.py "deploy" --in general
python3 ./scripts/search_messages.py --from alice --limit 10
```

---

### 5. `get_user_info.py` - Look Up User Profiles
Retrieve user profile details, email, timezone, and account status.

```bash
python3 ./scripts/get_user_info.py @username
python3 ./scripts/get_user_info.py user@example.com
```

---

## Agent Operational Guidelines

1. **Verify Before Sending**: If instructed to post a message or announcement, run `--dry-run` first or ask the user to confirm the text and target channel.
2. **Name Resolution**: The scripts automatically accept human-friendly names (e.g. `questions`, `#questions`, `@username`, or email addresses) as well as Slack IDs (`C049...`, `U09A...`).
3. **Structured Data**: When you need to parse results to make follow-up decisions, append `--json` to any script.
4. **Combine Write Actions**: Use `slack_action.py` to combine reply + reaction + mark-read in a single tool call instead of running multiple sequential commands.
