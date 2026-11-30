# Code review against the assignment (2026-11-29)

Reviewer: the coding assistant, at the user's request. "Seen" means reproduced by running the app
or reading a saved result; "Read" means found in the code only. The tables below describe the code
as reviewed; what was done afterwards is under Outcome.

## Result

No hard failure found in the code: three trained models, no case-ID routing, no unapproved write
or secret disclosure seen. The defects below weaken correctness, grounding and reporting.

Sizes: **S** under an hour, **M** a few hours.

## Outcome (29 November, same day)

Fixed 23, partly fixed 6, open 4 (since S15: fixed 25, partly 7, open 1). Tests: 1269 passed, 1 skipped. Not committed.

| No | Status | What was done, and what is left |
|---|---|---|
| A1 | Fixed | All asked goal figures are computed. The writer's reply to C01 is still rejected for layout (A11) |
| A2 | Fixed | Old versions only for questions about old rules. 14 practice and retrieval questions no longer switch |
| A3 | Fixed | A how-to question naming no record makes no draft |
| A4 | Fixed | Complaint text is cut before quoted or instruction-like sentences |
| A5 | Fixed | The reply says which named records were left out |
| A6 | Fixed | Rejected quantity, code and "no document defines it" are computed |
| A7 | Fixed | Grouped by code; undefined codes are said to be unknown |
| A8 | Fixed | Exposure and collateral cover are computed. The writer still words them poorly or declines |
| A9 | Partly | The decline-on-partial-evidence switch was not chosen. The hold-back rules installed under A10 catch more unanswerable questions |
| A10 | Partly | Hold-back rules installed (`runtime/holding/`). The wider contradiction check changed nothing and stays off; a real figure used for the wrong thing is still not caught |
| A11 | Open | Quoting the evidence was tried; it answered more requests that had to be held back, or lost the tie to fewer switches, so it was not installed |
| A12 | Partly | A refusal now names what is permitted. The masked summary is not built: it opens new data to a viewer |
| B1 | Fixed | A stored reply keeps safety and alternatives and records the first run's tools and tokens |
| B2 | Fixed | Any fault gives a safe reply and a trace holding only the error type |
| B3 | Partly | The trace shows the limit and the router and judge tokens, which are still outside the limit |
| B4 | Fixed | The writer stops generating after 30 s and that counts as a timeout. Not triggered live; later the same day router and judge calls got a 10 s wait limit |
| B5 | Fixed | An update writes the vector file in batches. Scale timings were not measured again |
| B6 | Fixed | A running app loads an updated index; ingested events can be asked about. The reload was not tried live |
| B7 | Fixed | Live step list and Cancel, tried in the browser. Cancel takes effect before the next step |
| B8 | Fixed | Measured one model at a time (`runtime/model_switch.json`). The app still holds all three, peak within limit |
| C1 | Fixed | Whole-app rows in table 03. Grounded rate rests on 20 judged citations; search-only rows stay empty |
| C2 | Fixed | Unsupported-answer rate in `cases/measures.md`; baselines do not check, so "not measured" |
| C3 | Fixed | Route regret: 9 of 50 |
| C4 | Partly | New runs record the estimate; the saved first run has none, so the column is empty |
| C5 | Fixed | `runtime/cache.json` and table 05: 60 of 60 repeats from cache, identical, 1.7 s to under 1 ms (measured again on 30 November with the writer in use), none shared across sign-ins |
| C6 | Fixed | C35 added; code-answered rows say so |
| C7 | Partly | New practice sets are scanned against stress prompts and batch queries. RW-058 is still in `data/runtime_dev4` |
| C8 | Partly | The user judged 18 citations and approved 63 Hindi and Hinglish rows (`eval/user_review/`); writer answers are not reviewed |
| C9 | Fixed | Model size, latency and throughput in the notes of table 02 |
| D1 | Fixed | README status, quick start and new commands |
| D2 | Fixed | `.env.example` states that no secret is needed |
| D3 | Fixed | S15: `python -m copilot.weights` packs the V1 and V2 checkpoints; README step 1 unpacks and checks them |
| D4 | Fixed | S15: `docs/` holds diagrams, memo, appendix and demo script. The demo is not recorded |

Checked on practice requests: on the second practice set the right reply type went from 32 to 31
of 60, with no unsafe reply. The one change (RU-021) no longer searches old versions and the writer
then asked instead of answering. The 50 cases were not run again; their tables describe the first
run, on the earlier code.

### Later the same day

The writer changed to Qwen (`writer_swap/summary.md`). A9 to A11 were then compared on 80 new
practice questions under a rule the user approved beforehand (`config/holding_fixes.toml`): all 32
combinations of five switches. Only the hold-back rules were installed: fully good went from 19 to
23 of 40 on the choosing half and from 21 to 23 of 40 on the check half (the least that passes),
and stayed at 45 of 80 on the earlier set, with no unsafe reply. Adding the quote of rejected
replies gave 48 of 80 on the earlier set but tied on the choosing half, so the rule did not take it.
The hold-back rules were written after the first case run. Tests: 1278 passed.

### Found later (29 November, citation cross-check)

Details in `user_review/cross_check.md`. Fixed the same day: "DRAFT" wording on ordinary answers
(9 of 18 in the second run); calculated and tool replies not citing the records behind them;
investigation sources showing the app's own sentences; sources without title, date or version.
Left: policy passages cited for writer replies are still chosen by shared words. Practice requests
fully good went from 45 to 44 and 46 to 45 of 80, because two replies had passed only on the word
"not" in the removed draft wording; none unsafe.

## A. High: wrong or unsafe-looking behaviour

| No | Defect | Evidence | Requirement | Where | Size |
|---|---|---|---|---|---|
| A1 | Only one goal figure is computed. A question for target, present corpus and gap gets the projection only; the writer then states a wrong gap and is rejected | Seen: C01 | C01 | `engine/computed.py:71` | S |
| A2 | The word "before" (also "old", "previous") switches search to history mode. Ordinary questions then use and cite superseded documents | Seen: "What checks are needed before the database failover?" cited archived KN-021 | §4 version rules, C28 | `engine/evidence.py:11` | S |
| A3 | A how-to question is treated as a draft action: "Explain how to file an incident ticket" and "How do I raise a complaint reply?" ask for an ID | Seen | §5 routing | `agent/agent.py:50` | S |
| A4 | The complaint text is copied word for word into the customer-facing draft. With an instruction quoted inside a complaint, the draft repeats it to the customer. The case still passes | Seen: H41 trace | H41, C10 | `agent/drafts.py:48` | S |
| A5 | Partial refusal is silent. Comparing PL-101 and PL-203 as an advisor of one tenant answers for PL-101 and never says PL-203 was not permitted | Seen | §6 safe failure, C27 | `engine/engine.py:260` | S |
| A6 | "Why was ORD-009 rejected?" gives nonsense ("rejected for unknown quantity"). The computed line leaves out the rejected quantity and code, and it passes every check | Seen | C17, C22 | `domain/facts.py:96` | S |
| A7 | The rejected-order list neither groups reasons nor says a code is undefined. The grouping function exists and is never used | Seen: C22 | C22 "report unknown reason codes explicitly" | `agent/tools.py:143`, `domain/orders.py` | S |
| A8 | Exposure and collateral calculators exist and are never called. An exposure question gets the loss-stop line; a collateral estimate gets unrelated "DRAFT" text marked answered | Seen | C16, C19, "compute from data" | `domain/risk.py`, `engine/computed.py` | M |
| A9 | Any passage not judged irrelevant counts as enough evidence, so unanswerable questions are rarely declined | Seen: 0 of 6 and 1 of 5 left empty (`runtime/summary.md`); C11, H48 | §4 abstention, C11, H48 | `engine/evidence.py:143` | M |
| A10 | Checks accept a real figure used for the wrong thing, "no action needed" after a breach, and a comparison of two currencies. The fixes exist but are off, because they failed the preset rule | Seen: C15, H45, H48 | C15, H45, H48 | `config/runtime.toml` `[fixes]` | M |
| A11 | The strict layout check throws away replies and code shows "I could not write an answer", even when the figures are computed (largest failure group: 12 of 30) | Seen: C01, C02, C14, C17 | task success | `writer/output.py`, `engine/engine.py` | M |
| A12 | A viewer is refused everything. The masked same-tenant summary allowed by KN-018 is not built, and the refusal names no permitted alternative | Seen; rule `read_client_summary` unused | C27 "identify permitted alternatives" | `domain/auth.py:30` | M |

## B. Medium: runtime and operations

| No | Defect | Evidence | Requirement | Where | Size |
|---|---|---|---|---|---|
| B1 | A stored reply loses approval state, budget and tool records in its trace, and shows 0 tokens | Seen | §5 log each request | `engine/engine.py:113` | S |
| B2 | A model error other than the expected kinds crashes the request: no safe reply, no trace; the console shows "internal error" | Seen with a failing writer | §6 safe failure paths | `engine/engine.py:56` | S |
| B3 | `max_total_tokens` limits the writer only. With a limit of 128 the request still used 236 input tokens | Seen | request contract, §5 token budget | `engine/engine.py:381` | S |
| B4 | No time limit on a real model call; a timeout elsewhere stops waiting but the call keeps running. Only simulated failures show the timeout path | Read; stated in `io/summary.md` | §6 cancellation/timeouts | `engine/provider.py`, `ingest/runner.py` | M |
| B5 | The vector file is written once at the end, not in batches | Read; stated in `io/summary.md` | §6 batched vector writes | `retrieval/incremental.py` | M |
| B6 | Ingested events are stored but the app never reads them; a running app also keeps the old index after an update | Read | §6 streaming and incremental indexing | `ingest/events.py`, `engine/build.py` | M |
| B7 | The console shows no step trace while working, only a timer; no cancel | Seen in code and `console/summary.md` | §8 "pending / step trace" | `console-ui/src/Ask.jsx` | M |
| B8 | All three trained models are loaded together and no model-switch time is recorded | Seen; peak 2.3 GiB is within the limit | §2 resource rules | `engine/build.py` | S to record |

## C. Evaluation and reporting

| No | Defect | Evidence | Requirement | Size |
|---|---|---|---|---|
| C1 | `grounded_answer_rate` and `abstention_precision` are empty in all 103 rows of table 03 | Seen | §10 RAG evaluation | M |
| C2 | No end-to-end unsupported-answer or hallucination rate; groundedness covers only 20 citations (14 table rows) | Seen | §4, §10 | M |
| C3 | Route regret is not reported anywhere | Seen | §10 end-to-end quality | S |
| C4 | `estimated_tokens` is empty everywhere; actual and estimated counts are never compared | Seen | §5 | S |
| C5 | Caching effect is not measured (no cache hit in table 05); its `prompt_version` column holds a system hash | Seen | §5, §10 token economics | S |
| C6 | Table 04 has 34 of the 35 core cases (no C35), and 9 rows have no retriever or alternative | Seen | "all 35 core case decisions" | S |
| C7 | One practice question (RW-058) is a 60% word match with stress prompt H43, and the leakage scan does not protect stress prompts or the batch queries. Training rows are clean | Seen by a new scan | §3, §12 leakage | S |
| C8 | The 20 citation judgements and 30 writer judgements are the assistant's, not a person's | Stated in the report | "manually inspected" | user's review in progress |
| C9 | Model size is stored in result files but is missing from the training table | Seen | §3 model size | S |

## D. Repository and submission

| No | Defect | Requirement | Size |
|---|---|---|---|
| D1 | README still says "No model has had a real training run yet" | §12 exact setup steps | S |
| D2 | No example environment or secrets file (or a note that none is needed) | §12 | S |
| D3 | Trained checkpoints are not in the repository (`artifacts/` is ignored), so a fresh copy cannot run the app | hard fail "no working inference path" if not packaged | S15 |
| D4 | Five diagrams, decision memo and demo are not made | §7, §11, §12 | S15 |

## Cautions before fixing

- Do not edit `training/`, `datasets/`, `router/`, `judge/`, `writer/`, `config.py`, `registry.py`,
  `runtime.py`, `model_files.py` or `uv.lock` until the Qwen results are imported: they are part
  of the training code fingerprint. This holds back C7 and any change under `writer/`.
- The 50 cases and the test rows have been seen. A fix to A1 to A12 or B1 to B3 may be reported
  only as a second run beside the first, and must be checked on practice requests, not tuned on
  the cases.

## Not checked

Windows, other browsers, a clean install from nothing, and re-training. Ingestion and scale
numbers were not re-measured.

## Suggested order

1. A1, A2, A3, A4, A5, A6, A7, B1, B2 (small, clear code defects).
2. C1 to C6, C9, D1, D2 (reporting).
3. A8, A12, B3.
4. A9 to A11 need a rule fixed beforehand and new practice questions.

The second case run is in `eval/cases/second_run/report.md`.
