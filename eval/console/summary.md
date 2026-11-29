# S12 console: checks (2026-11-28, Mac)

A local web page (React, built into `src/copilot/console/static/`) served by a small server that
uses only Python's standard library. Style chosen by the user: serif type, with warm yellow as the primary colour and dark grey for
text and the active tab (it replaced two earlier versions).

## What it shows

- Request box, test sign-in picker, dry-run switch, failure simulation, submit.
- Waiting indicator with elapsed seconds; the steps appear when the request finishes.
- Answer, state, sources; why, models, search, tokens and time, errors and fallback; steps and
  full trace on click.
- Feedback (saved in `artifacts/console/feedback.jsonl`), retry without the stored reply, clear
  history.
- Approval desk: list, show, fill missing values, approve, deny, commit, history.

## Required states

| State | How it was checked |
|---|---|
| Unsupported answer | Engine tests; shown by the same result panel (not triggered in the browser) |
| Permission denied | Browser: viewer asking for a ticket; tests |
| Provider failure | Browser, simulated and labelled; tests |
| Invalid tool output | Browser, simulated and labelled; tests |
| Approval pending | Browser: draft saved with dry run off, then approved and committed |

## Browser check (built-in browser, real models)

| Done | Result |
|---|---|
| "How soon must an S2 incident be acknowledged?" | Answered, 30 minutes, source KN-022, 1.7 to 1.8 s |
| Ticket for INC-T09 with dry run off, approve and commit as SRE | Pending, approved, committed |
| Simulated provider and tool failures | Labelled states; normal again afterwards |
| Feedback and clear history | Saved; list cleared |
| Phone width (375 px) | No sideways scrolling |
| Request from another origin | Refused (403) |

Screenshots: `ask_answered.jpg`, `ask_tool_failure.jpg`, `approvals.jpg`. They were taken during
the check; small wording changes may differ. The local drafts and traces were restored
afterwards and the test feedback removed.

Two ordinary questions tried in the browser came back as "needs more detail" (same-day
redemption hour; conservative portfolio split). This is the writer weakness already reported.

## Safety

Listens on 127.0.0.1 only; refuses other hosts and origins; changes need JSON; size limits;
only the built files can be served; a content security policy blocks outside resources; errors
show no internal detail. The server takes role and tenant from the chosen session, never from
the request.

## Limits

- No real sign-in: anyone using this computer can pick any test session.
- One request is answered at a time. Since 29 November the steps of a running request are shown
  as they start, and Cancel stops it before the next step; a model call already running finishes.
- The history list is lost when the page is reloaded.
- Not checked in other browsers or on Windows. No automated tests of the page itself.

On 29 November the colours were changed at the user's request to yellow, ivory and black only
(`console-ui/src/styles.css`). The screenshots in this folder show the earlier colours.
