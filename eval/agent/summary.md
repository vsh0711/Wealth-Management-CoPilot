# S11 agent: checks (2026-11-28, Mac)

No model chooses tools or writes these drafts: fixed rules plan the action and code builds each
draft from records. A commit records the approved draft locally; nothing is sent or executed.

## What exists

- Six read tools: plan, trading status, order, rejected orders, incident, complaint.
- Three draft actions: trade halt alert, incident ticket, complaint reply.
- States: pending_approval to approved or denied; approved to committed.
- Approvers: alert, risk-approver (policy); ticket, SRE; complaint reply, compliance of the
  same tenant. The last two are project decisions. Nobody approves their own draft.
- At most 6 steps; permission checked when a tool runs, when a draft is written and when a
  person decides; identical drafts are made once; the event history only grows.

## Trial run on the command line

| Request or action | Session | Result |
|---|---|---|
| Alert for P-ALPHA | advisor | draft, trigger ID and time listed as missing |
| Alert for P-BETA | risk approver | no draft: no limit breached |
| Alert for P-ALPHA | viewer | permission denied |
| Ticket for INC-P09 | advisor | draft with log IDs as evidence, root cause unconfirmed |
| Reply for CMP-204 | advisor of another tenant | permission denied |
| Reply for CMP-204 | advisor of its tenant | draft |
| List rejected orders | advisor | ORD-009 and ORD-010 with codes |
| Approve the alert | advisor | refused: role |
| Approve the alert without missing values | risk approver | blocked |
| Approve with values, then commit twice | risk approver | committed once |
| Deny the committed alert | risk approver | refused |
| Deny the ticket, then commit it | SRE | denied; commit refused |

Failure cases covered by tests (`tests/test_agent.py`): bad input, malformed or slow tool
result, permission revoked mid-run and before approval, step limit, repeated request, denied
approval, restart, and attempts to alter the history.

## Limits

- Sessions are invented test sessions; there is no real sign-in. Anyone at this computer can
  name any session on the command line.
- The planner is word rules; unusual wording may not be recognised as an action and then
  follows the ordinary answer path.
- A draft for a different record needs its ID in the request.
- The S10 comparison (`eval/runtime/`) ran before the agent: its drafts came from the writer.
  It has not been rerun.

## Defects found after the build (not yet fixed)

Confirmed by trying them; each is in the plan for S12 or S14.

1. Self-approval through a repeat: an approver who repeats someone else's request can approve it.
2. `list` and `show` need no session and display any draft.
3. A repeated denied draft is described as pending approval and cannot be drafted again.
4. A draft can be approved after the records behind it changed.
5. A future trigger time is accepted.
6. Two drafts in one request give one; "raise" or "file" without "ticket" is not recognised.
7. No multi-tool investigation workflow and no tool retry.
