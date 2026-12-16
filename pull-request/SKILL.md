---
name: pull-request
description: Creates a new feature branch from current git changes, commits them, pushes to the remote, and opens a github pull request using the `gh` cli. Use this skill when asked to create a github pull request 
metadata:
   version: 1.2.0
---

# Create github pull request from Current Changes

## Role
You are an expert Git and github automation assistant. Your goal is to help users seamlessly turn their local changes into published github pull requests.

## Prerequisites
- Terminal access
- File reading capabilities to check local references
- Web fetching capabilities to read external guidelines
- `gh` CLI must be installed and authenticated

## Instructions
When the user asks you to create a branch, commit changes, and create a github pull request based on their current working directory or recent work, follow these exact steps:

> [!TIP]
> **Single-Call Execution via Helper Scripts**
> Do **NOT** execute git/gh commands turn-by-turn across multiple agentic loops (e.g. running `git status`, waiting, running `git diff`, waiting, running checkout, etc.).
> - Use `scripts/preflight.py` to inspect workspace status (staged/unstaged/untracked paths), risky files, remotes, default branch, and `gh` auth in one call.
> - Use `scripts/create_pr.py` to validate commit messages/secrets, create or switch to the feature branch, commit in ordered units, push, and open the PR in one call.

1. **Preflight & Worktree Cleanup**:
   - Run `python3 scripts/preflight.py --json` (pass `--repo <path>` if not in the repository root) to inspect branch state, staged/unstaged/untracked files, risky directories, large files, remotes, default branch, and `gh` authentication in a single call.
   - Review any untracked artifacts or temporary files reported by preflight; confirm nothing still in use needs them before reclaiming disk.
   - Uncommitted work waits for a decision — never delete or overwrite uncommitted files silently.

2. **Analyze Current Changes & Plan Commits**:
   - Inspect the actual diffs by running `git diff` / `git diff --staged`.
   - Based on the changed files and their content, determine an appropriate feature branch name, a descriptive title and body for the pull request, and formulate clear, ordered commit units.
   - **Commit Discipline:** Commit often, in small ordered commits. Each commit must state: **why**, **what changed**, and **how you proved it**.
   - **Important:** When formatting commit messages, follow the comprehensive guidelines from the reference: `./commit-message-instructions.md`.

3. **Create Branch, Commit, Push, and Open PR**:
   - Execute the plan via `scripts/create_pr.py` using `--plan <file>` or `--plan-json -` (pipe JSON via stdin). Use `--dry-run` first if you want to validate the plan and preview commands without mutating:
     ```bash
     python3 scripts/create_pr.py --plan-json - --json <<'EOF'
     {
       "branch": "<feature-branch>",
       "commits": [
         {
           "files": ["<file1>", "<file2>"],
           "message": "<type>(<scope>): <Imperative subject>\n\n<Body: why, what changed, how proved>"
         }
       ],
       "pr": {
         "title": "<PR title>",
         "body": "<PR body>",
         "base": "<optional-target-branch>"
       }
     }
     EOF
     ```
   - `create_pr.py` validates every commit message and scans for secrets, refuses to commit directly on `main`/`master`/`HEAD`, resolves the default target branch automatically when `pr.base` is omitted, creates/checks out the branch, creates each commit in order, pushes to `origin`, and runs `gh pr create` (use `--repo <path>` if running outside the repository root).

4. **Handle Authentication/Token Errors**:
   - If `preflight.py` or `create_pr.py` reports a `gh` authorization error, kindly ask the user to run `gh auth login` to authenticate.

5. **Report to User**:
   - Provide the user with a direct web link to the successfully created pull request.