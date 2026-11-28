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

## Defects found after the build

Found by trying them; 1 to 6 were fixed on 28 November, with tests.

| Defect | Now |
|---|---|
| 1. An approver who repeated someone else's request could approve it | Any session that asked for a draft, even as a repeat, cannot decide on it |
| 2. `list` and `show` needed no session | Both need one and show only drafts it may read or decide; a hidden draft looks absent |
| 3. A repeated denied draft was called pending and could not be redone | A new draft is made; repeats of approved or committed drafts state that |
| 4. A draft could be approved after its records changed | Records are read again at approval and commit; a difference blocks it |
| 5. A future trigger time was accepted | Rejected if after the reference date or before the policy took effect; trigger ID must look like `TRG-…` |
| 6. Two drafts in one request gave one; "raise" and "file" were missed | The app asks which draft first; "raise" and "file" work for incidents |
| 7. No multi-tool investigation workflow and no tool retry | Added in S14: a read-only investigation of one named incident within 6 steps, and one retry for a read that times out |

The trial run above was made before these fixes.
