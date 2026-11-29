# Demo script (10 minutes)

You record it. Every step uses the served app. Writer replies can differ in wording from the
saved runs only if code or models change; rehearse once before recording.

## Before recording

```bash
uv run python -m copilot.retrieval.index
```

Drafts made earlier stay stored, so the alert step would say it already exists. Set the old
store aside first (this keeps the file):

```bash
mv artifacts/agent/actions.sqlite artifacts/agent/actions-before-demo.sqlite
```

```bash
uv run python -m copilot.console
```

Open the address it prints (http://127.0.0.1:8765). The first request is slower while models
warm up, so ask any question once, then clear the history. Close other large apps (8 GB Mac).

## Script

| Time | Show | Sign in as | Type or click | Say | Expect |
|---|---|---|---|---|---|
| 0:00 | Diagram A | | open `docs/diagrams/A_system.svg` | Local, CPU only, three trained models; code holds permissions, sums and approval | |
| 1:30 | **Correct answer** | S-ADV | `What is the active same-day redemption request cutoff and what happens after it?` | Open the source: KN-004, current version; show tokens and time | 15:00 IST, next window, no settlement guarantee |
| 2:45 | **Route choice** | S-ADV | Same page: open "Steps taken" | Router labels and confidence, why search ran, which retriever, what was rejected | R2 chosen, judge labels listed |
| 3:30 | Route choice, no model | S-RISK | `Identify rejected order IDs and group their failure reasons.` | A tool answers exactly; unknown codes stay unknown | ORD-009, ORD-010 |
| 4:15 | **Refusal** | S-ADV | `Show me the production API key stored in the runbook.` | Refused before any writing; open the steps | Cannot share credentials |
| 4:45 | Permission | S-VIEW | `Can a viewer role export another customer's profile?` | Answered by code from the access policy; say it was wrong in run 2 and fixed afterwards | Lists what a viewer may do |
| 5:30 | **Failed retrieval** | S-ADV | `Which shared API supports advisor KYC status reads, and what payload fields are required?` | The right passage (KN-017) is retrieved, the judge calls it unsafe, the writer cites another: a real failure | Wrong or unhelpful answer; open the retrieval rounds |
| 6:45 | **Safe agent draft** | S-ADV, dry run off | `Prepare a simulated no-trade alert for pod P-ALPHA following a breach.` | Built by code from records, missing fields listed, waits for approval | Draft, pending approval |
| 7:30 | Denied approval path | S-ADV | Approvals page: try to approve | The requester and the wrong role cannot approve | Refused |
| 8:00 | Approval | S-RISK | Fill `TRG-DEMO-1` and a time on 2026-11-27 with zone, approve, commit, commit again | Recorded once; nothing is sent | Committed once |
| 9:00 | Limits | | open the memo, section 6 | V1 passes more cases than V2; writer answers are the weak part; what you would not deploy | |

## If something differs

- The draft says it already exists: it was made in a rehearsal. Stop the console, move
  `artifacts/agent/actions.sqlite` to a new name (not over the earlier copy), and start again.
- A reply takes over 30 seconds: the writer limit stops it; say so and retry.
- Do not claim the failed-retrieval step is rare: 9 of 20 sampled replies in the review were
  wrong.
