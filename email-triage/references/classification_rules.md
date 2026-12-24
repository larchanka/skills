# Email Classification Rules & Heuristics

This document defines the classification criteria, indicators, heuristics, edge cases, and fallback rules used by Email Triage sub-agents to categorize incoming emails.

---

## 1. Classification Overview & Decision Hierarchy

Incoming emails are evaluated against four distinct categories:
1. **`SPAM`**: Unsolicited commercial outreach, cold sales/recruitment blasts, scams, or phishing attempts.
2. **`DISPOSABLE`**: Subscribed newsletters, digests, retail/e-commerce promotions, sweepstakes, and generic non-personal broadcasts from utilities or services (to be moved to Trash).
3. **`REGULAR`**: Legitimate transactional records worth keeping for future reference (order/shipping tracking, paid receipts, calendar acceptances, CI/CD status, work FYI).
4. **`NEEDS_ATTENTION`**: Direct human communications, action items, approvals, interview scorecards, questions directed to the user, deadline-sensitive requests, and **personal or important notices** from utilities, banks, or government services (e.g., Waternet).

### Evaluation Precedence
To prevent data loss and ensure user safety, evaluate each email in the following strict order:

```
[Incoming Email]
       │
       ▼
1. Security & Phishing Check ─────────────► [Is malicious/phishing?] ──► SPAM (Trash)
       │ No
       ▼
2. Actionability & Personal Notice Check ─► [Requires reply/action, OR personal/important notice (utility/bank/gov)?] ──► NEEDS_ATTENTION (Notify / Draft Reply)
       │ No
       ▼
3. Newsletter / Promo / Generic Broadcast ──► [Newsletter, digest, promo, or generic non-personal announcement?] ──► DISPOSABLE (Trash)
       │ No
       ▼
4. Reference & Transactional Check ───────► [Receipt, shipping tracking, CI/CD, calendar status, work FYI?] ──► REGULAR (Archive)
       │ No
       ▼
5. Cold Outreach Check ───────────────────► [Unsolicited pitch / mass blast?] ──► SPAM (Trash)
       │ Unclear
       ▼
6. Ambiguity Fallback: Prefer safer category (NEEDS_ATTENTION > REGULAR > DISPOSABLE > SPAM)
```

---

## 2. Category 1: `SPAM`

### Scope & Definition
Unsolicited, mass, or deceptive communications that clutter the user's inbox, including:
- Cold B2B sales pitches (e.g. software development services, SEO audits, SaaS platforms).
- Cold recruiter blasts sent without specific regard to the user's current role or profile.
- Unsolicited commercial marketing and promotional newsletters without opt-in.
- Fraud, credential phishing, fake invoices, scam lures, and domain-spoofed attacks.

### Positive Detection Indicators
- **Generic Salutations & Form Letters**:
  - "Dear Founder", "Hi there", "Quick question for you", "Saw your profile on LinkedIn and was impressed", "Following up on my last 3 emails".
- **Cold Sales Patterns**:
  - Offers of offshore development, outsourced SDRs, lead generation, link building, AI automation consulting.
  - "Do you have 15 minutes this Thursday for a quick chat?", "Are you the right person to speak to regarding...".
- **Sender & Domain Signals**:
  - Mass-mail platforms or cold outreach automation tools (Lemlist, Apollo.io, Instantly, Woodpecker, Salesloft).
  - Suspicious domain variations (e.g., lookalike domains, free webmail addresses claiming to represent corporate brands).
  - High mismatch between `From` display name and actual sender address domain.
- **Phishing & Fraud Signals**:
  - Urgent threats of account suspension ("Your account will be terminated in 24 hours").
  - Unsolicited attachments with generic names (`invoice_9021.pdf`, `receipt.html`, `.zip` or macro files).
  - Cryptocurrency extortion, CEO gift card requests, unexpected wire transfer confirmations.
  - Mismatched hyperlinks pointing to third-party redirection or credential-harvesting endpoints.

### Negative Indicators (Exceptions - DO NOT classify as SPAM)
- Messages from verified internal company domains (e.g. `@company.com`).
- Direct responses to email threads initiated by the user.
- Scheduled calendar invitations from confirmed business partners or clients.
- Automated service notifications from platforms actively used by the user (GitHub, AWS, Google Cloud, Slack, Stripe) — unless verified as phishing spoof.

### Concrete Examples
- **Example A (Cold Sales)**:
  > *Subject: Quick question regarding your team's mobile development*  
  > *From: alex@offshore-dev-leads.biz*  
  > *Body: Hi Mikhail, Hope you are doing great. We provide top 1% React and Python developers starting at $25/hr. Would you be open to a 10-minute discovery call next Tuesday?*
- **Example B (Phishing / Scam)**:
  > *Subject: Action Required: Corporate Account Re-verification*  
  > *From: security@support-verify-google-account.com*  
  > *Body: Dear User, Your mailbox storage is full. Click here to confirm your password within 12 hours to avoid service disruption.*

---

## 2B. Category: `DISPOSABLE` (Move to Trash)

### Scope & Definition
Legitimate/subscribed but ephemeral emails that clutter the inbox and have no long-term reference value — these should be **deleted (moved to Trash)** rather than archived:
- Subscribed newsletters, daily/weekly digests, and blog roundups (e.g., Medium Daily Digest, Substack/author newsletters, tech digests).
- Retail, supermarket, and e-commerce promotional emails, discount offers, abandoned-cart/stock alerts, and sweepstakes/contests (e.g., Albert Heijn, Farfetch, Zeitauktion).
- Promotional vendor emails, webinar invitations, and product marketing blasts.
- **Generic, non-personal broadcasts from utilities, banks, or service providers** (e.g., Waternet general `"Beste klant"` announcement about 2027 drinking water prices, general terms updates with no personal impact or action).

### Mandatory Check for Utilities, Banks & Service Providers (e.g., Waternet)
Before classifying an email from a utility, municipality, bank, telecom, or essential service as `DISPOSABLE`:
1. **Inspect the full body and attachments** via `read_email.py`.
2. **Check if it is specifically for the user or contains important information**:
   - Personal salutation with customer/contract/meter number, or addressed to the user's specific address.
   - Personal invoice, payment due/reminder, refund, direct debit notice, or meter reading request.
   - Planned outage, water/power shutoff, urgent contract change, or action required.
3. **Decision**:
   - If **personal or important** -> classify as **`NEEDS_ATTENTION`** (notify the user; do not trash).
   - If **purely generic broadcast / non-personal info / marketing** -> classify as **`DISPOSABLE`** (move to Trash).

---

## 3. Category: `REGULAR` (Archive)

### Scope & Definition
Legitimate, expected communications that have **reference value** and require **no action, reply, or immediate decision** from the user:
- Transactional receipts, paid invoices, order confirmations, and active shipment/delivery tracking updates.
- Automated DevOps and system alerts (CI/CD passes, Dependabot bumps without conflict, release notices).
- Automated calendar notifications (Accept/Decline responses without custom comments).
- Broad internal company announcements, HR policy updates, all-hands reminders.

### Positive Detection Indicators
- **Sender Address**:
  - `no-reply@*`, `notifications@github.com`, `mailer-daemon@*`, `updates@*`, `billing@*`, `news@*`.
- **Headers & Footers**:
  - Presence of `List-Unsubscribe` headers.
  - Standard newsletter footers: "You are receiving this email because you subscribed to...", "Manage email preferences".
- **Content Characteristics**:
  - Summary / digest formats (bulleted lists of articles, release notes, weekly roundups).
  - Clear informational receipts with zero request for reply or feedback ("This is an automated message. Please do not reply.").
  - Meeting acceptance notices: "Mikhail, John Doe has accepted this invitation".

### Negative Indicators (Exceptions - Escalate to NEEDS_ATTENTION)
- Automated alerts indicating critical production failures where user is on call or owner.
- Newsletters or updates that embed an explicit direct question or action deadline for the user.
- Notifications containing an approval request requiring user click-through or sign-off.

### Concrete Examples
- **Example A (CI/CD Notification)**:
  > *Subject: [GitHub] Build #4812 passed on repo/skills-repo (main)*  
  > *From: notifications@github.com*  
  > *Body: Workflow 'CI Quality Gate' succeeded on commit 8f9b1c2. View workflow run details at https://github.com/...*
- **Example B (Delivery / Shipment Tracking — Archive)**:
  > *Subject: Je bestelling is onderweg*  
  > *From: noreply@shop.nl*  
  > *Body: Volg je verzending met track & trace...*
- **Example C (Receipt / Transactional — Archive)**:
  > *Subject: Your receipt from Apple for iCloud+ storage*  
  > *From: no_reply@email.apple.com*  
  > *Body: Apple Invoice ID #INV-92812. Total billed: €2.99. Payment method: Master Card ending in 1234.*

---

## 4. Category 3: `NEEDS_ATTENTION`

### Scope & Definition
High-priority messages where human intervention, intellectual judgment, or a direct response is required:
- Direct emails from team members, managers, clients, or prospects asking questions.
- Action items, task assignments, and review requests (code reviews, document feedback).
- Interview scorecard reminders, hiring feedback requests, candidate interview schedules.
- Escalated bugs, urgent production incidents, security disclosures, or client blockers.
- Deadline-driven administrative requests (visa paperwork, contract approvals, compliance renewals).

### Positive Detection Indicators
- **Recipient Addressing**:
  - User's primary email address is in the `To:` field (not mass BCC, not broad alias like `all@`).
- **Direct Requests & Inquiries**:
  - "Could you please confirm...", "Can you review this pull request before 3 PM?", "What is your availability for...".
  - Explicit action request directed to the user.
- **Urgency & Deadlines**:
  - Clear deadline mentioned: "by EOD Friday", "before our client demo on Monday".
  - Subject tags: `[URGENT]`, `Action Required:`, `Approval Needed:`, `Scorecard Reminder:`.
- **Interview & Talent Operations**:
  - Prompts from Greenhouse, Lever, or recruiter asking to submit candidate evaluation scores.

### Negative Indicators (Exceptions)
- Routine automated emails that use the word "urgent" in generic marketing subject lines (e.g. "Urgent: 50% discount ends today!"). Check the sender and body authenticity.

### Concrete Examples
- **Example A (Colleague Inquiry)**:
  > *Subject: Question regarding client delivery timeline for Project Titan*  
  > *From: sarah.miller@company.com*  
  > *Body: Hi Mikhail, we need to finalize the deployment window for the Titan API. Do you think we can schedule the release for next Tuesday morning, or do we still need another day for regression testing? Let me know what you think.*
- **Example B (Interview Scorecard Reminder)**:
  > *Subject: Scorecard reminder for candidate: Alex Chen (Senior Backend Engineer)*  
  > *From: recruiting@company.com*  
  > *Body: Hi Mikhail, you recently completed the technical interview with Alex Chen. Please submit your scorecard feedback before 5:00 PM today so the hiring committee can make a decision.*
- **Example C (Client Escalation)**:
  > *Subject: Production API timeout errors observed in US-East cluster*  
  > *From: david.reed@client-enterprise.com*  
  > *Body: Hi Mikhail, our monitoring began reporting elevated HTTP 504 errors from the reporting endpoint starting at 09:30 CET. Could your team investigate whether the latest release caused this?*

---

## 5. Edge Cases & Ambiguity Resolution Matrix

| Scenario | Classification | Rationale & Handling |
|:---|:---:|:---|
| **Cold recruiter message** with generic template | `SPAM` | Mass outreach with no prior context or customized fit. |
| **Recruiter message** following up on a conversation user replied to previously | `NEEDS_ATTENTION` | Active conversation thread with ongoing interest. |
| **Vendor promotional email** with webinar invite | `DISPOSABLE` | Marketing/promo email with no reference value. Move to Trash. |
| **Subscribed newsletter / digest** (e.g., Medium, Substack, retail offers) | `DISPOSABLE` | Ephemeral reading/promo content. Move to Trash, do not archive. |
| **Utility / service generic broadcast** (e.g., Waternet `"Beste klant"` 2027 price info) | `DISPOSABLE` | Inspected body/attachments; no personal account action or urgent impact. Move to Trash. |
| **Utility / service personal or important notice** (e.g., Waternet bill, meter reading, outage) | `NEEDS_ATTENTION` | Specifically for the user or important info. Flag and notify user (no draft reply needed if automated). |
| **All-hands company announcement** from CEO | `REGULAR` | Broad company broadcast, no reply expected. |
| **Automated GitHub mention**: `@username please review` | `NEEDS_ATTENTION` | Direct human request routed through automated notification service. |
| **Automated CI/CD build failure** for user's active branch | `NEEDS_ATTENTION` | Requires user action to unblock pipeline. |
| **Automated CI/CD build failure** on unrelated shared branch | `REGULAR` | Informational status update not blocking user. |
| **Calendar invite update** with body: *"Mikhail, please prepare slide 4"* | `NEEDS_ATTENTION` | Contains specific human request embedded in invite. |
| **Calendar invite acceptance** with no text | `REGULAR` | Pure transactional status confirmation. |

### The Golden Fallback Rule
When in doubt:
1. **Never classify an email as `SPAM` unless there is high confidence** of unsolicited marketing or malicious intent. False-positive spam trashing risks missing critical business communications.
2. If uncertain between `REGULAR` and `NEEDS_ATTENTION`, classify as `NEEDS_ATTENTION` so the user is informed and has an opportunity to review or respond.
3. If uncertain whether a utility/bank/government email is generic (`DISPOSABLE`) or personal/important (`NEEDS_ATTENTION`), classify as `NEEDS_ATTENTION` and notify the user.
