---
name: code-review
description: Conducts multi-axis code review. Use before merging any change. Use when reviewing code written by yourself, another agent, or a human. Use when you need to assess code quality across multiple dimensions before it enters the main branch.
metadata:
   version: 1.2.0
---

# Code Review and Quality

## Overview

Multi-dimensional code review with quality gates. Every change gets reviewed before merge — no exceptions. Review covers five axes: correctness, readability, architecture, security, and performance.

### Review Modes & Approval Standards

- **Standard Review:** Approve a change when it definitely improves overall code health, even if it isn't perfect. Perfect code doesn't exist — the goal is continuous improvement. Don't block a change because it isn't exactly how you would have written it. If it improves the codebase and follows the project's conventions, approve it.
- **Thermo-Nuclear / Deep Quality Audit:** For critical systems, architectural pivots, core libraries, or when explicitly requested. Uncompromising and strict on structural simplification. Look actively for "code judo" moves: restructurings that preserve behavior while making the implementation dramatically simpler, smaller, and more direct. Do not rubber-stamp "it works" code that leaves the codebase more complex or spaghetti-tangled.

## When to Use

- Before merging any PR or change
- After completing a feature implementation
- When another agent or model produced code you need to evaluate
- When refactoring existing code
- After any bug fix (review both the fix and the regression test)

## The Five-Axis Review

Every review evaluates code across these dimensions:

### 1. Correctness

Does the code do what it claims to do?

- Does it match the spec or task requirements?
- Are edge cases handled (null, empty, boundary values)?
- Are error paths handled (not just the happy path)?
- Does it pass all tests? Are the tests actually testing the right things?
- Are there off-by-one errors, race conditions, or state inconsistencies?

### 2. Readability & Simplicity

Can another engineer (or agent) understand this code without the author explaining it?

- Are names descriptive and consistent with project conventions? (No `temp`, `data`, `result` without context)
- Is the control flow straightforward (avoid nested ternaries, deep callbacks)?
- Is the code organized logically (related code grouped, clear module boundaries)?
- Are there any "clever" tricks that should be simplified?
- **Could this be done in fewer lines?** (1000 lines where 100 suffice is a failure)
- **Are abstractions earning their complexity?** (Don't generalize until the third use case)
- **Delete complexity instead of rearranging it ("Code Judo"):** Look for opportunities to reframe the design so that whole branches, helpers, modes, or layers disappear entirely. Prefer solutions that make the code feel inevitable in hindsight.
- **Direct, boring code over magic & thin indirection:** Flag thin wrappers, pass-through helpers, or identity abstractions that add indirection without buying clarity. Be skeptical of generic mechanisms that obscure simple data shapes.
- Would comments help clarify non-obvious intent? (But don't comment obvious code.)
- Are there dead code artifacts: no-op variables (`_unused`), backwards-compat shims, or `// removed` comments?

### 3. Architecture

Does the change fit the system's design?

- Does it follow existing patterns or introduce a new one? If new, is it justified?
- **Anti-spaghetti & ad-hoc branching gate:** Be highly suspicious of new ad-hoc conditionals, scattered special cases, or one-off boolean flags inserted into unrelated flows ("weird if statements in random places"). Treat these as design problems requiring a dedicated abstraction, state machine, or policy object rather than a stylistic nit.
- **Model the domain:** Does the domain structure make illegal states impossible to represent? Is there a clear glossary of domain terms? If existing code is already clear and local, leave it.
- **Boundary discipline:** Is outside data checked/parsed where it enters? Inside boundaries, is it trusted? Is core business logic isolated in pure functions?
- **Type system discipline:** Are illegal values impossible to write? Is external data parsed once at ingestion? Are compiler or linter errors/warnings silenced (never allow `@ts-ignore`, `# noqa`, or compiler suppression without explicit justification)? Question unnecessary optionality, `unknown`, `any`, or cast-heavy code when a clearer type boundary should exist.
- **Canonical reuse & layer discipline:** Keep logic in the canonical layer. Feature logic must not leak into shared paths or APIs. Always reuse existing canonical utilities/helpers rather than introducing bespoke near-duplicates.
- **Idempotency & state atomicity:** Are state-mutating operations idempotent? If related updates occur, are they structured atomically rather than leaving state half-applied?
- **Shared state & concurrency:** If components do not need the same mutable state, does each have its own? If they do share state, is there only a single writer enforced by structure? Flag unnecessary sequential async operations when independent tasks can execute cleanly in parallel.
- Are dependencies flowing in the right direction (no circular dependencies)?
- Is the abstraction level appropriate (not over-engineered, not too coupled)?

### 4. Security

For detailed security guidance, see `security-and-hardening`. Does the change introduce vulnerabilities?

- Is user input validated and sanitized?
- Are secrets kept out of code, logs, and version control?
- Is authentication/authorization checked where needed?
- Are SQL queries parameterized (no string concatenation)?
- Are outputs encoded to prevent XSS?
- Are dependencies from trusted sources with no known vulnerabilities?
- Is data from external sources (APIs, logs, user content, config files) treated as untrusted?
- Are external data flows validated at system boundaries before use in logic or rendering?

### 5. Performance

For detailed profiling and optimization, see `performance-optimization`. Does the change introduce performance problems?

- Any N+1 query patterns?
- Any unbounded loops or unconstrained data fetching?
- Any synchronous operations that should be async?
- Any unnecessary re-renders in UI components?
- Any missing pagination on list endpoints?
- Any large objects created in hot paths?

## Change Sizing

Small, focused changes are easier to review, faster to merge, and safer to deploy. Target these sizes:

```
~100 lines changed   → Good. Reviewable in one sitting.
~300 lines changed   → Acceptable if it's a single logical change.
~1000 lines changed  → Too large. Split it.
```

### File-Growth Boundary Rule (The 1,000-Line Threshold)

In addition to PR diff size, monitor target file size:

- **Do not let a PR push a file from under 1k lines to over 1k lines without a very strong reason.**
- Treat this as an immediate code-quality smell. Prefer extracting helpers, subcomponents, modules, or local abstractions instead of letting a file sprawl past 1,000 lines.
- If the diff crosses that threshold, explicitly request that the file be decomposed before or alongside the change.

**What counts as "one change":** A single self-contained modification that addresses one thing, includes related tests, and keeps the system functional after submission. One part of a feature — not the whole feature.

**Splitting strategies when a change is too large:**

| Strategy | How | When |
|----------|-----|------|
| **Stack** | Submit a small change, start the next one based on it | Sequential dependencies |
| **By file group** | Separate changes for groups needing different reviewers | Cross-cutting concerns |
| **Horizontal** | Create shared code/stubs first, then consumers | Layered architecture |
| **Vertical** | Break into smaller full-stack slices of the feature | Feature work |

**When large changes are acceptable:** Complete file deletions and automated refactoring where the reviewer only needs to verify intent, not every line.

**Separate refactoring from feature work.** A change that refactors existing code and adds new behavior is two changes — submit them separately. Small cleanups (variable renaming) can be included at reviewer discretion.

## Change Descriptions

Every change needs a description that stands alone in version control history.

**First line:** Short, imperative, standalone. "Delete the FizzBuzz RPC" not "Deleting the FizzBuzz RPC." Must be informative enough that someone searching history can understand the change without reading the diff.

**Body:** What is changing and why. Include context, decisions, and reasoning not visible in the code itself. Link to bug numbers, benchmark results, or design docs where relevant. Acknowledge approach shortcomings when they exist.

**Anti-patterns:** "Fix bug," "Fix build," "Add patch," "Moving code from A to B," "Phase 1," "Add convenience functions."

## Review Process

### Pre-Review Triage Script

Before reading individual files, run `scripts/triage_diff.py` to gather objective diff metrics in a single call:

```bash
python3 scripts/triage_diff.py --mode working --include-untracked --json
```

Supported modes and flags:
- `--mode working|staged` — inspect working tree or staged changes (with optional `--include-untracked` in `working` mode)
- `--base <ref>` — inspect branch diff against `<ref>...HEAD`
- `--pr <number>` — inspect a GitHub PR via `gh pr diff`
- `--repo <path>` — target repository path (defaults to `.`)
- `--json` — emit machine-readable JSON

The triage report surfaces change sizing (`~100` / `~300` / `~1000` line thresholds), 1,000-line file-growth boundary alerts, suppression/smell pattern hits (`@ts-ignore`, `# noqa`, `console.log(`, `TODO`, secret patterns, etc.), test-to-code ratio, and dependency manifest changes.

### Step 1: Understand the Context

Before looking at code, understand the intent:

```
- What is this change trying to accomplish?
- What spec or task does it implement?
- What is the expected behavior change?
```

### Step 2: Review the Tests First

Tests reveal intent and coverage:

```
- Do tests exist for the change?
- Do they test behavior (not implementation details)?
- Are edge cases covered?
- Do tests have descriptive names?
- Would the tests catch a regression if the code changed?
```

### Step 3: Review the Implementation

Walk through the code with the five axes in mind:

```
For each file changed:
1. Correctness: Does this code do what the test says it should?
2. Readability: Can I understand this without help?
3. Architecture: Does this fit the system?
4. Security: Any vulnerabilities?
5. Performance: Any bottlenecks?
```

### Step 4: Categorize Findings

Label every comment with its severity so the author knows what's required vs optional:

| Prefix | Meaning | Author Action |
|--------|---------|---------------|
| *(no prefix)* | Required change | Must address before merge |
| **Critical:** | Blocks merge | Security vulnerability, data loss, broken functionality |
| **Nit:** | Minor, optional | Author may ignore — formatting, style preferences |
| **Optional:** / **Consider:** | Suggestion | Worth considering but not required |
| **FYI** | Informational only | No action needed — context for future reference |

This prevents authors from treating all feedback as mandatory and wasting time on optional suggestions.

#### Presumptive Blockers

Do not approve merely because behavior seems correct. Treat these conditions as presumptive blockers (requiring changes or explicit senior justification):

1. **Missed Structural Simplification ("Code Judo"):** The PR preserves large amounts of incidental complexity when a visible re-framing would delete whole branches, helpers, or states.
2. **File Size Explosion:** The PR pushes a file from under 1,000 lines to over 1,000 lines without decomposing it first.
3. **Ad-Hoc Spaghetti Branching:** The PR introduces one-off conditionals, boolean flags, or scattered special cases bolted onto unrelated flows instead of dedicated abstractions.
4. **Boundary & Layer Leaks:** Feature-specific logic leaks into shared modules, or implementation details leak through public APIs.
5. **Canonical Helper Duplication:** Bespoke logic is introduced where a canonical codebase utility or standard library function already exists.
6. **Thin Wrappers & Generic Magic:** New identity wrappers, pass-through layers, or cast-heavy contracts (`any`, unnecessary `unknown`, loose shapes) that add indirection without buying clarity.
7. **Unnecessary Sequential Orchestration & Non-Atomic State:** Independent async operations serialized without reason, or partial-update logic that leaves state half-applied on failure.

### Step 5: Verify the Verification

Check the author's verification story:

```
- What tests were run?
- Did the build pass?
- Was the change tested manually?
- Are there screenshots for UI changes?
- Is there a before/after comparison?
```

## Multi-Model Review Pattern

Use different models for different review perspectives:

```
Model A writes the code
    │
    ▼
Model B reviews for correctness and architecture
    │
    ▼
Model A addresses the feedback
    │
    ▼
Human makes the final call
```

This catches issues that a single model might miss — different models have different blind spots.

**Example prompt for a review agent:**
```
Review this code change for correctness, security, and adherence to
our project conventions. The spec says [X]. The change should [Y].
Flag any issues as Critical, Important, or Suggestion.
```

## Dead Code Hygiene

After any refactoring or implementation change, check for orphaned code:

1. Identify code that is now unreachable or unused
2. List it explicitly
3. **Ask before deleting:** "Should I remove these now-unused elements: [list]?"

Don't leave dead code lying around — it confuses future readers and agents. But don't silently delete things you're not sure about. When in doubt, ask.

```
DEAD CODE IDENTIFIED:
- formatLegacyDate() in src/utils/date.ts — replaced by formatDate()
- OldTaskCard component in src/components/ — replaced by TaskCard
- LEGACY_API_URL constant in src/config.ts — no remaining references
→ Safe to remove these?
```

## Review Speed

Slow reviews block entire teams. The cost of context-switching to review is less than the waiting cost imposed on others.

- **Respond within one business day** — this is the maximum, not the target
- **Ideal cadence:** Respond shortly after a review request arrives, unless deep in focused coding. A typical change should complete multiple review rounds in a single day
- **Prioritize fast individual responses** over quick final approval. Quick feedback reduces frustration even if multiple rounds are needed
- **Large changes:** Ask the author to split them rather than reviewing one massive changeset

## Handling Disagreements

When resolving review disputes, apply this hierarchy:

1. **Technical facts and data** override opinions and preferences
2. **Style guides** are the absolute authority on style matters
3. **Software design** must be evaluated on engineering principles, not personal preference
4. **Codebase consistency** is acceptable if it doesn't degrade overall health

**Don't accept "I'll clean it up later."** Experience shows deferred cleanup rarely happens. Require cleanup before submission unless it's a genuine emergency. If surrounding issues can't be addressed in this change, require filing a bug with self-assignment.

## Honesty in Review

When reviewing code — whether written by you, another agent, or a human:

- **Don't rubber-stamp.** "LGTM" without evidence of review helps no one.
- **Don't soften real issues.** "This might be a minor concern" when it's a bug that will hit production is dishonest.
- **Quantify problems when possible.** "This N+1 query will add ~50ms per item in the list" is better than "this could be slow."
- **Push back on approaches with clear problems.** Sycophancy is a failure mode in reviews. If the implementation has issues, say so directly and propose alternatives.
- **Accept override gracefully.** If the author has full context and disagrees, defer to their judgment. Comment on code, not people — reframe personal critiques to focus on the code itself.

## Dependency Discipline

Part of code review is dependency review:

**Before adding any dependency:**
1. Does the existing stack solve this? (Often it does.)
2. How large is the dependency? (Check bundle impact.)
3. Is it actively maintained? (Check last commit, open issues.)
4. Does it have known vulnerabilities? (`npm audit`)
5. What's the license? (Must be compatible with the project.)

**Rule:** Prefer standard library and existing utilities over new dependencies. Every dependency is a liability.

## The Review Checklist

```markdown
## Review: [PR/Change title]

### Context
- [ ] I understand what this change does and why

### Correctness
- [ ] Change matches spec/task requirements
- [ ] Edge cases handled
- [ ] Error paths handled
- [ ] Tests cover the change adequately

### Readability
- [ ] Names are clear and consistent
- [ ] Logic is straightforward
- [ ] No unnecessary complexity

### Architecture
- [ ] Follows existing patterns
- [ ] No unnecessary coupling or dependencies
- [ ] Appropriate abstraction level

### Security
- [ ] No secrets in code
- [ ] Input validated at boundaries
- [ ] No injection vulnerabilities
- [ ] Auth checks in place
- [ ] External data sources treated as untrusted

### Performance
- [ ] No N+1 patterns
- [ ] No unbounded operations
- [ ] Pagination on list endpoints

### Quality Gates & Structural Invariants
- [ ] `risk-gate`: All functions evaluated have CRAP < 10 (split or tested appropriately)
- [ ] `clone-check`: Zero duplicate code blocks with structural similarity >= 0.8
- [ ] `mutant-gate`: Zero surviving mutants on changed units (mutation testing passes)
- [ ] `file-size`: No modified file crosses the 1,000-line mark without decomposition
- [ ] `spaghetti-check`: No ad-hoc special-case conditionals bolted onto existing shared paths
- [ ] `simplicity`: Complexity deleted rather than rearranged (no thin pass-through wrappers)

### Verification
- [ ] Tests pass
- [ ] Build succeeds
- [ ] Manual verification done (if applicable)

### Verdict
- [ ] **Approve** — Ready to merge
- [ ] **Request changes** — Issues must be addressed
```
## See Also

- For refactoring rules, CRAP formulas, duplication, and mutation gates, see the `refactoring` skill
- For detailed security review guidance, see `references/security-checklist.md`
- For performance review checks, see `references/performance-checklist.md`

## Common Rationalizations

| Rationalization | Reality |
|---|---|
| "It works, that's good enough" | Working code that's unreadable, insecure, or architecturally wrong creates debt that compounds. |
| "I wrote it, so I know it's correct" | Authors are blind to their own assumptions. Every change benefits from another set of eyes. |
| "We'll clean it up later" | Later never comes. The review is the quality gate — use it. Require cleanup before merge, not after. |
| "AI-generated code is probably fine" | AI code needs more scrutiny, not less. It's confident and plausible, even when wrong. |
| "The tests pass, so it's good" | Tests are necessary but not sufficient. They don't catch architecture problems, security issues, or readability concerns. |

## Red Flags

- PRs merged without any review
- Review that only checks if tests pass (ignoring architecture, spaghetti growth, and maintainability)
- "LGTM" without evidence of actual review
- Pushing a file over 1,000 lines without decomposing it first
- Bolting "weird if statements in random places" to solve a local edge case
- Refactoring that moves lines around or adds thin wrappers without reducing cognitive complexity
- Security-sensitive changes without security-focused review
- Large PRs that are "too big to review properly" (split them)
- No regression tests with bug fix PRs
- Review comments without severity labels — makes it unclear what's required vs optional
- Accepting "I'll fix it later" — it never happens

## Verification

After review is complete:

- [ ] All Critical issues are resolved
- [ ] All Important issues are resolved or explicitly deferred with justification
- [ ] Tests pass
- [ ] Build succeeds
- [ ] The verification story is documented (what changed, how it was verified)