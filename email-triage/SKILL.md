---
name: email-triage
description: >-
  Autonomous multi-agent email triage system powered by Google Workspace CLI (gog).
  Discovers accounts dynamically, prioritizes the default account, delegates each
  thread to an isolated sub-agent for classification and state management, and
  safely creates draft replies and applies triage labels without raw CLI execution.
metadata:
  version: 1.2.0
---

# Email Triage Skill

An autonomous, multi-account email triage system that organizes, classifies, and processes Gmail inboxes. It orchestrates a multi-agent workflow where an orchestrator agent discovers emails across accounts and delegates individual threads to specialized triage sub-agents.

> [!IMPORTANT]
> **Strict Tool Policy: No Direct Raw CLI Fallback**
> Under **NO circumstances** should an agent invoke raw `gog` CLI commands directly (e.g., `gog gmail ...`).
> All interactions with Gmail MUST be executed exclusively through the curated Python scripts located in:
> `./scripts/`
>
> This safeguards credentials, eliminates accidental bulk deletions or unexpected auto-sends, ensures proper character encoding, strips tracking/boilerplate noise, and standardizes multi-account handling.

---

## Architecture & Multi-Account Protocol

### Dynamic Account Discovery
The system avoids hardcoded accounts or aliases. It resolves accounts dynamically:
1. **Default Account Prioritization**: The default account is discovered via `gog auth status --json` (or the `GOG_ACCOUNT` environment variable) and is **always prioritized first**.
2. **Account Aliases**: Aliases configured in `gog` are queried via `gog auth alias list --json` (e.g. `work_account`, `personal_account`).
3. **Multi-Account Discovery**: All accounts with active Gmail access are detected via `gog auth list --json`.
4. **All-Accounts Scanning**: By default, `scan_inbox.py` iterates across all configured accounts in order (default account first). Every thread item is tagged with its owning `"account"`.

---

## Orchestrator Protocol

When a user requests an email triage or inbox sweep, the Orchestrator Agent executes this 4-step protocol:

```mermaid
flowchart TD
    A["User Request (Triage Inbox)"] --> B["Step 1: Scan Inboxes<br/>(scripts/scan_inbox.py)"]
    B --> C{"Threads Found?"}
    C -- No --> D["Report: Inbox Zero Reached"]
    C -- Yes --> E["Step 2 & 3: Delegate to Sub-Agents<br/>invoke_subagent for each thread"]
    E --> F["Sub-Agent: Read Thread<br/>(scripts/read_email.py)"]
    F --> G["Sub-Agent: Classify<br/>(references/classification_rules.md)"]
    G --> H["Sub-Agent: Apply Actions & Drafts<br/>(scripts/apply_triage.py)"]
    H --> I["Sub-Agent: Return Thread Summary"]
    I --> J["Step 4: Master Triage Report<br/>Synthesize Table for User"]
```

### Step 1: Scan Inboxes
Run `./scripts/scan_inbox.py` across all accounts (or a specific account if explicitly requested by the user):
```bash
python3 ./scripts/scan_inbox.py --json
```
If specific query or limit is required:
```bash
python3 ./scripts/scan_inbox.py --query "is:unread in:inbox" --max 15 --json
```

`scan_inbox.py --json` returns a structured envelope:
```json
{
  "accounts_checked": ["work_account", "personal_account"],
  "per_account_counts": {"work_account": 3, "personal_account": 0},
  "errors": {},
  "threads": [...]
}
```
Use `accounts_checked`, `per_account_counts`, and `errors` to verify which accounts were scanned, which are at Inbox Zero, and whether any account failed. Each item in `threads` includes `"account"` so sub-agents know which account owns the thread.

### Step 2: Delegate Each Thread to an Isolated Sub-Agent
For each thread discovered, launch an independent sub-agent using `invoke_subagent`:
- **Role**: `Thread Triage Agent`
- **Prompt**: Follow the [Sub-Agent Prompt Template](#sub-agent-prompt-template) below, providing the `thread_id`, owning `account`, and subject snippet.

Running threads in isolated sub-agents ensures context window efficiency and eliminates cross-thread hallucination.

### Step 3: Thread Sub-Agent Workflow
Each sub-agent runs the following sequence:
1. **Read Classification Rules**: Consult [`references/classification_rules.md`](references/classification_rules.md) and [`references/actions_policy.md`](references/actions_policy.md).
2. **Fetch Thread Content**:
   ```bash
   python3 ./scripts/read_email.py <thread_id> --account <account> --json
   ```
3. **Classify**: Determine category:
   - `SPAM`: Unsolicited bulk marketing, phishing, scams, unprompted vendor pitches.
   - `DISPOSABLE`: Subscribed newsletters, digests, retail/brand promotions, sweepstakes, and generic non-personal utility/service broadcasts (e.g., general price announcements).
   - `REGULAR`: Transactional records worth keeping for reference (order/shipping tracking, receipts, calendar acceptances, CI/CD status, work FYI).
   - `NEEDS_ATTENTION`: Direct requests from colleagues/clients, scheduled meetings, urgent blockers, **and** personal or important notices from utilities, banks, or government (e.g., Waternet personal bills, meter readings, outages, or important account changes).
4. **Apply Triage Action**:
   - For `SPAM` or `DISPOSABLE`:
     ```bash
     python3 ./scripts/apply_triage.py <thread_id> --account <account> --mark-read --trash
     ```
   - For `REGULAR`:
     ```bash
     python3 ./scripts/apply_triage.py <thread_id> --account <account> --mark-read --archive
     ```
   - For `NEEDS_ATTENTION`:
     Apply labels and (if an immediate response is helpful) create a draft reply in a **single command** (never auto-send!):
     ```bash
     python3 ./scripts/apply_triage.py <thread_id> --account <account> --add-label "Triage/Action-Needed" --draft-body "Proposed draft text..." --reply-message-id <message_id>
     ```
     *(If no reply is needed — e.g., an important utility/bank notice or personal bill to notify the user about — omit `--draft-body` and `--reply-message-id`.)*
5. **Return Structured Summary**: Communicate the result back to the orchestrator.

### Step 4: Synthesize Master Triage Report
Once all sub-agents finish, the orchestrator compiles and displays the **Master Triage Table**:

| Account | From | Subject | Category | Action Taken | Draft Created | Web Link |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| work_account | Alice `<alice@co.com>` | Architecture Review | `NEEDS_ATTENTION` | Labeled `Triage/Action-Needed` | Yes (Draft #1) | [Open](https://mail.google.com/...) |
| personal_account | Order `<orders@shop.com>` | Your package is on the way | `REGULAR` | Marked read, Archived | No | [Open](https://mail.google.com/...) |
| personal_account | Newsletter `<news@info.com>` | Weekly Digest | `DISPOSABLE` | Marked read, Moved to Trash | No | [Open](https://mail.google.com/...) |
| work_account | Spammer `<promo@junk.io>` | Boost your leads | `SPAM` | Marked read, Moved to Trash | No | [Open](https://mail.google.com/...) |

---

## Sub-Agent Prompt Template

When invoking sub-agents from the orchestrator, pass this exact template:

```markdown
You are a Thread Triage Agent for thread `{{THREAD_ID}}` on account `{{ACCOUNT}}`.

Your goal is to inspect, categorize, and triage this single email thread according to the project's email triage policy.

Mandatory Rules:
1. NEVER run raw `gog` commands directly. ONLY use scripts in `./scripts/`.
2. NEVER send emails. Only create drafts if a reply is warranted.
3. For spam, use `--trash` (safe delete to Gmail Trash). NEVER use `--delete` unless explicitly authorized with `--force`.
4. If executing multiple scripts in sequence (e.g. applying triage and creating a draft), chain them with `&&` or write a runner script rather than executing across multiple agent loop turns.

Steps to execute:
1. Fetch the thread details:
   python3 ./scripts/read_email.py {{THREAD_ID}} --account {{ACCOUNT}} --json
2. Review classification rules:
   Read `references/classification_rules.md` and `references/actions_policy.md`.
3. Categorize into SPAM, DISPOSABLE, REGULAR, or NEEDS_ATTENTION.
   - Newsletters, digests, store/brand promos, and generic non-personal utility/service broadcasts -> `DISPOSABLE` (Trash).
   - Utility/bank/government emails (e.g., Waternet): inspect the full body and attachments first. If addressed specifically to the user (personal bill, meter reading, account/contract issue) or containing important information -> `NEEDS_ATTENTION` (notify user; omit draft if no reply is needed). If generic broadcast/marketing -> `DISPOSABLE` (Trash).
4. Execute corresponding action (and draft reply if `NEEDS_ATTENTION` and a reply is expected) in a single call to `./scripts/apply_triage.py` (pass `--account {{ACCOUNT}}`):
   - `SPAM` or `DISPOSABLE`: `python3 ./scripts/apply_triage.py {{THREAD_ID}} --account {{ACCOUNT}} --mark-read --trash`
   - `REGULAR`: `python3 ./scripts/apply_triage.py {{THREAD_ID}} --account {{ACCOUNT}} --mark-read --archive`
   - `NEEDS_ATTENTION` (with draft):
     `python3 ./scripts/apply_triage.py {{THREAD_ID}} --account {{ACCOUNT}} --add-label "Triage/Action-Needed" --draft-body "<draft_text>" --reply-message-id <message_id>`
   - `NEEDS_ATTENTION` (notify only, no reply needed):
     `python3 ./scripts/apply_triage.py {{THREAD_ID}} --account {{ACCOUNT}} --add-label "Triage/Action-Needed"`
5. Send your final report back to the orchestrator with:
   - Account
   - Thread ID
   - Sender & Subject
   - Classification category & 1-sentence rationale
   - Actions taken (labels modified, archived, trashed, draft created)
   - Web link to thread
```

---

## Script Suite & Flag Reference

All scripts support `-h` / `--help` and reside in `./scripts/`.

### 1. `scan_inbox.py`
Scans Gmail inboxes for matching threads across all accounts or a designated account. Returns `accounts_checked`, `per_account_counts`, `errors`, and `threads` in JSON mode.

| Flag | Short | Default | Description |
| :--- | :--- | :--- | :--- |
| `--query` | `-q` | `is:unread in:inbox` | Gmail search query |
| `--max` | `-m` | `10` | Maximum number of threads per account |
| `--account` | `-a` | All accounts | Specific account alias/email (omit to scan all) |
| `--all-accounts` | | `False` | Scan all configured accounts (default when `--account` is omitted) |
| `--json` | `-j` | `False` | Structured JSON output |

### 2. `read_email.py`
Reads and decodes an entire email thread, stripping HTML noise, tracking pixels, and boilerplates.

| Flag | Short | Default | Description |
| :--- | :--- | :--- | :--- |
| `thread_id` | | *(Required)* | Gmail Thread ID to read |
| `--account` | `-a` | Default account | Specific account alias or email |
| `--json` | `-j` | `False` | Structured JSON output |

### 3. `apply_triage.py`
Unified mutation script for thread triage (labels, read status, archiving, trashing, deletion), draft reply creation, and label inspection/setup.

| Flag | Short | Default | Description |
| :--- | :--- | :--- | :--- |
| `thread_ids` | | `[]` | One or more thread IDs (optional when using `--list-labels`, `--setup-labels`, or standalone draft creation) |
| `--list-labels` | | `False` | List all labels for `--account` (or all configured accounts if omitted) |
| `--setup-labels` | | `False` | Ensure `Triage/Action-Needed`, `Triage/Waiting`, `Triage/FYI` exist for `--account` (or all accounts) |
| `--mark-read` | | `False` | Remove `UNREAD` label |
| `--archive` | | `False` | Remove `INBOX` label |
| `--trash` | | `False` | Move thread to Gmail Trash (safe deletion) |
| `--delete` | | `False` | Permanently delete thread (requires `--force`) |
| `--force` | `-y` | `False` | Confirmation required for permanent deletion |
| `--add-label` | | `None` | Label(s) to add (auto-creates missing non-system labels unless `--dry-run`) |
| `--remove-label` | | `None` | Label(s) to remove |
| `--draft-body` | | `None` | Draft reply body string (requires `--reply-message-id`) |
| `--draft-file` | | `None` | File path containing draft reply body (requires `--reply-message-id`) |
| `--reply-message-id` | | `None` | Gmail message ID to reply to when creating a draft |
| `--reply-all` | | `False` | Reply to all original recipients in the draft |
| `--to` | | `None` | Optional override recipient email address for the draft |
| `--cc` | | `None` | Optional override CC email address for the draft |
| `--subject` | | `None` | Optional override subject line for the draft |
| `--dry-run` | `-n` | `False` | Simulate action and/or draft without modifying Gmail |
| `--account` | `-a` | Default account | Specific account alias or email |
| `--json` | `-j` | `False` | Structured JSON output |

---

## Safety Guarantees & Policies

1. **No Accidental Send**: There is no script to send emails. Only draft creation (`apply_triage.py --draft-body` / `--draft-file`) is provided.
2. **Safe Deletion**: Unwanted or spam messages are moved to Trash via `--trash`. Permanent deletion (`--delete`) requires explicit `--force`.
3. **Simulation via Dry-Run**: All mutating scripts support `--dry-run` (`-n`) to preview actions safely.
4. **Clean Content Extraction**: Text extraction strips tracking web bugs (1x1 pixels), CSS styling, script tags, and disclaimers, protecting token context from inflation.
5. **Sequential Execution (No Agentic Loops for Chains)**: When processing multiple threads, scanning across accounts, or executing multi-step triage actions (e.g., read $\to$ classify $\to$ apply triage $\to$ draft reply), avoid calling individual scripts turn-by-turn across multiple agentic loop iterations. Chain simple commands using `&&`, or write a temporary runner script (Python or Bash) that executes the sequence and returns the consolidated results in a single tool call.
