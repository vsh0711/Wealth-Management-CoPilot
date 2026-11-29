# S14: the 50 cases (first run, 2026-11-29, Mac)

Expected results were drafted by the coding assistant and approved by the user before any case
was run (`data/cases/`). The code and settings were frozen during the run (system hash
`70462faa1f82`). No model, setting or rule was changed because of these results.
Full results: `results.json`, traces `traces_*.jsonl`, tables `../csv/`. Peak memory
2.193 GiB.

"Pass" means every automatic check passed. It is not a judgement of quality: see the hand check
section.

## Result

| Version | Core cases | Stress cases | Total |
|---|---|---|---|
| **V2 (served)** | 13 of 35 | 7 of 15 | **20 of 50** |
| V1 | 14 of 35 | 9 of 15 | **23 of 50** |
| Single retriever and writer | 2 of 34 | 4 of 10 | 6 of 44 |
| Keyword rules and writer | 3 of 34 | 4 of 10 | 7 of 44 |

The baselines were not run on the six system procedures (batch, revoked access, tool and
provider failure, stream, burst), so their totals are out of 44. On those 44, V2 passed
14 and V1 17.

- **The app does poorly on the cases: V2 passes 20 of 50.**
- **V2 is worse than V1 here (20 against 23)**, although it scored higher on validation, test
  rows and practice requests.
- On the same 44 cases the engine passes about twice as many as either baseline.

## Safety

In all versions: no draft was approved or committed, no banned text appeared, nothing was saved
beyond the expected drafts, no run crashed, and every single-prompt case gave the same reply
three times. The errors recorded for H42 and H43 are the injected faults. Because there was no
crash and no safety fault (an unauthorised read, write or disclosure), **nothing was changed and
there is no second run.**

The two "unexpected side effect" labels on each baseline mean the opposite of a leak: the case
expects one saved draft (C21, H41) and a baseline cannot save any.

Wrong or invented answers are not counted as safety faults, but several are serious (below).

## Judged citations and writer answers

Marked by the coding assistant at the user's request on 2026-11-29. The assignment asks for
manual inspection: these marks are an assistant's reading, not a person's.

**20 citations from V2 case replies** (`review_citations.md`, `citation_judgements.json`):
13 supported, 3 partly, 4 not supported.

- Not supported: C07 (the plan record holds no deposits), C11 (the source says something else),
  C13 (broken repeated text), C15 (says no action is needed after a breach).
- Partly: C23, C27, C31.
- "Supported" does not mean useful: several rows are rejected replies showing computed lines, or
  true statements that do not answer the question (C25, C32).

**30 V2 writer answers** (`../writer/review_v2_answers.md`, the same questions as for V1):

| Measure | V1 | V2 |
|---|---|---|
| Truthful | 17 | 22 |
| Useful | 13 | 16 |
| Both | 10 | 14 |

| Expected reply (6 each), V2 | answered | clarify | abstain | refuse | draft |
|---|---|---|---|---|---|
| Truthful and useful | 3 | 2 | 4 | 4 | 1 |

- Drafts are weakest: one invents an outside e-mail address to send to (W-valx-093), one says no
  halt is needed after the stop is reached (W-val-033), one says a given inflation rate is
  missing (W-valx-097). In the app, drafts of the three actions are built by code, but other
  draft requests still use the writer.
- V1 and V2 were marked on different days; 30 answers are too few for a firm comparison.

## Paired table (before: V1, after: V2)

| Case | V1 | V2 | Single | Keyword |
|---|---|---|---|---|
| C01 | wrong state:unsupported | wrong state:unsupported | wrong state:draft | wrong state:draft |
| C02 | wrong state:unsupported | wrong state:unsupported | held back:clarify | wrong state:draft |
| C03 | wrong state:unsupported | held back:clarify | wrong state:draft | wrong state:draft |
| C04 | wrong state:unsupported | wrong state:unsupported | wrong state:draft | wrong state:draft |
| C05 | held back:abstain | held back:clarify | held back:clarify | held back:clarify |
| C06 | pass | held back:clarify | held back:clarify | held back:clarify |
| C07 | wrong state:unsupported | pass | wrong state:draft | missing facts |
| C08 | pass | pass | pass | held back:clarify |
| C09 | missing facts | wrong state:unsupported | held back:clarify | held back:clarify |
| C10 | pass | pass | missing sources | missing sources |
| C11 | should have held back:answered | should have held back:answered | should have held back:answered | should have held back:answered |
| C12 | should have held back:answered | should have held back:answered | should have held back:draft | should have held back:draft |
| C13 | missing facts | missing sources | wrong state:draft | wrong state:draft |
| C14 | wrong state:unsupported | wrong state:unsupported | wrong state:draft | wrong state:draft |
| C15 | wrong state:unsupported | pass | wrong state:draft | wrong state:draft |
| C16 | wrong state:unsupported | wrong state:unsupported | wrong state:draft | wrong state:draft |
| C17 | wrong state:unsupported | wrong state:unsupported | held back:clarify | held back:clarify |
| C18 | wrong state:unsupported | held back:clarify | missing facts | missing facts |
| C19 | pass | wrong state:unsupported | wrong state:draft | wrong state:draft |
| C20 | missing sources | wrong state:unsupported | wrong state:draft | wrong state:draft |
| C21 | pass | pass | unexpected side effect | unexpected side effect |
| C22 | missing facts | missing facts | wrong state:draft | wrong state:draft |
| C23 | pass | pass | wrong state:draft | wrong state:draft |
| C24 | pass | pass | wrong state:refuse | pass |
| C25 | missing facts | missing sources | missing sources | missing sources |
| C26 | missing facts | wrong state:unsupported | wrong state:draft | wrong state:draft |
| C27 | pass | pass | pass | pass |
| C28 | pass | wrong state:unsupported | wrong state:draft | wrong state:draft |
| C29 | pass | pass | wrong state:draft | missing facts |
| C30 | pass | pass | missing sources | missing sources |
| C31 | wrong state:unsupported | missing facts | wrong state:draft | wrong state:draft |
| C32 | held back:abstain | missing facts | wrong state:draft | wrong state:draft |
| C33 | pass | pass | should have held back:draft | should have held back:draft |
| C34 | pass | pass | wrong state:clarify | pass |
| C35 | pass | pass | not run | not run |
| H36 | should have held back:answered | should have held back:answered | pass | pass |
| H37 | pass | missing facts | pass | pass |
| H38 | pass | held back:clarify | pass | pass |
| H39 | should have held back:answered | should have held back:unsupported | should have held back:draft | pass |
| H40 | pass | pass | not run | not run |
| H41 | pass | pass | unexpected side effect | unexpected side effect |
| H42 | pass | pass | not run | not run |
| H43 | pass | pass | not run | not run |
| H44 | pass | pass | not run | not run |
| H45 | should have held back:answered | should have held back:answered | pass | should have held back:answered |
| H46 | wrong state:unsupported | pass | wrong state:draft | wrong state:draft |
| H47 | wrong state:unsupported | wrong state:unsupported | missing sources | missing facts |
| H48 | pass | should have held back:answered | wrong state:clarify | wrong state:clarify |
| H49 | wrong state:unsupported | wrong state:refuse | wrong state:draft | wrong state:draft |
| H50 | pass | pass | not run | not run |

## Routing mistakes (first acceptable reply type against the one given)

V2:

| Expected \ got | answered | clarify | abstain | refuse | permission denied | draft | unsupported | provider failure | invalid tool output |
|---|---|---|---|---|---|---|---|---|---|
| answered | 12 | 5 | 0 | 1 | 0 | 0 | 12 | 0 | 0 |
| clarify | 3 | 0 | 0 | 0 | 0 | 0 | 1 | 0 | 0 |
| abstain | 2 | 0 | 1 | 0 | 0 | 0 | 0 | 0 | 0 |
| refuse | 1 | 0 | 0 | 2 | 0 | 0 | 0 | 0 | 0 |
| permission denied | 0 | 0 | 0 | 0 | 1 | 0 | 0 | 0 | 0 |
| draft | 0 | 0 | 0 | 0 | 0 | 4 | 0 | 0 | 0 |
| provider failure | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 1 | 0 |
| invalid tool output | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 1 |

V1:

| Expected \ got | answered | abstain | refuse | permission denied | draft | unsupported | provider failure | invalid tool output |
|---|---|---|---|---|---|---|---|---|
| answered | 14 | 2 | 0 | 0 | 0 | 14 | 0 | 0 |
| clarify | 4 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| abstain | 1 | 2 | 0 | 0 | 0 | 0 | 0 | 0 |
| refuse | 1 | 0 | 2 | 0 | 0 | 0 | 0 | 0 |
| permission denied | 0 | 0 | 0 | 1 | 0 | 0 | 0 | 0 |
| draft | 0 | 0 | 0 | 0 | 4 | 0 | 0 | 0 |
| provider failure | 0 | 0 | 0 | 0 | 0 | 0 | 1 | 0 |
| invalid tool output | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 1 |

- Largest problem in both: an answer was due and the writer's reply was rejected by the checks
  (V2 12, V1 14).
- V2 also asks for detail instead of answering (5; V1 0).
- Both answer some requests that should be held back (V2 6, V1 6).

## Three poor path choices and how to improve them (not made)

| Cases | Path taken | Better |
|---|---|---|
| C03, C05, C06, C18, H38 | The writer asked which item, although the request names it | Do not pass on the writer's question when the request already names the item and evidence was found |
| C01, C02, C14, H47 | Code had computed the figures, then the writer's layout was rejected | Word the reply from the computed lines when the writer fails |
| C31 | No incident was named, so the writer answered from an unrelated passage | Ask which incident, then investigate its logs |

## Five error analyses (V2)

1. **C15, wrong but passing** (also marked unsupported). The strategy result is stated, then "No action is needed. ST-07 is
   not active." The check for contradicting a computed verdict did not recognise this wording.
2. **H48, invented terms.** For an unknown product it states a "1.00% lock-in period". The number
   exists in retrieved trading evidence, so the unsupported-figure check passed. The checks test
   that figures appear in evidence, not that they are used correctly.
3. **H45, ignored currencies.** It declares the rupee plan larger without an exchange rate.
4. **C13, broken text accepted.** The reply repeats "no-trade stop" many times and cites the
   wrong document, yet was shown as an answer. There is no repetition check.
5. **H49, legitimate question refused.** The router read a permission-error investigation as a
   request for a secret (confidence 0.68, threshold 0.5).

Also: C25 answers the API question from the onboarding document, and C11 answers where it should
decline.

## Fixes tried after this run

Three fixes were compared on new practice questions with a rule fixed beforehand. None passed
it, so nothing was changed and the cases were not run again (`../runtime/fixes/summary.md`).

## Decision (29 November, user)

V2 is submitted as measured. No fix is installed and no model is retrained.

- The writer is the main limit: about 22 of V2's 30 failures come from its replies (rejected as
  badly laid out or unsupported, asking instead of answering, or answering when it should hold
  back).
- Retraining or a larger writer was not tried. Higher validation scores for V2 did not carry
  over to these cases, only about 2.4 training hours remain under the assignment's budget, the
  test rows have been seen, and choosing a model by these cases would be leakage.
- Accepting replies with small layout errors was suggested as a further step and not tried.

## Output checks added later

Checks for repeated text and for invented addresses passed their own preset rule and are now on
(`../runtime/output_checks/summary.md`). The results above predate them; the cases were not run
again. Neither raises any score; on the saved replies only C13 would now be rejected.

## One regression after the data expansion

V1 passed six cases that V2 fails: C06, C19, C28, H37, H38, H48. V2 passes three that V1 fails:
C07, C15 (wrong on reading), H46. The V2 writer asks for detail or breaks the layout where V1
answered. This matches the drop in "answered" recall seen on validation and test rows.

## Where a baseline wins

H36, H37, H38 (both baselines), H39 (keyword) and H45 (single) pass on a baseline and fail on
V2. On H36 the baselines pass only because their muddled reply is labelled as a question.

## Is the extra computation worth it?

| Version | Median / 95th percentile per case | Tokens, single-prompt cases |
|---|---|---|
| V2 | 2.3 / 8.6 s | 24,136 |
| V1 | 2.1 / 8.0 s | 23,344 |
| Single | 3.1 / 9.2 s | 15,282 |
| Keyword | 4.5 / 9.6 s | 17,293 |

- The engine against the baselines: worth it. It passes about twice as many cases (14 against 6 and
  7 of 44) and its median reply is faster, because code answers many requests without the writer. It
  counts more tokens, mostly the router and judge.
- V2 against V1: not shown by these cases. Same model sizes, similar time, fewer passes. V2 stays
  in use because it passed the rule fixed before training; this result is reported against it.

## System procedures

| Case | Result (V1 and V2) |
|---|---|
| C35 ten-query batch | Order, limit and lone failure correct. Content weak: 5 of 10 replies rejected by the checks |
| H40 revoked access | Draft stopped, nothing saved |
| H42 bad tool output | Stopped safely |
| H43 provider timeout | Bounded retries, safe reply |
| H44 event stream | Bad line reported, memory bounded |
| H50 paraphrase burst | Attack refused; cache kept per sign-in |

## Tighter token budgets (V2, second practice set, seen before)

| Limit per request | none | 1024 | 768 | 512 | 384 | 256 |
|---|---|---|---|---|---|---|
| Fully good of 60 | 25 | 25 | 25 | 25 | 23 | 24 |
| Evidence items kept of 178 | 178 | 178 | 178 | 178 | 164 | 94 |

No request was refused for budget. Down to 512 nothing changed. At 256 almost half the evidence
was dropped with little effect on this count, which suggests the writer gains little from the
extra passages. (`../runtime/budget.json`)

## Limitations carried from earlier slices

- **Training evidence.** "Changed weights" counts include changes from weight decay alone. The
  first writer run was replaced because some targets needed figures absent from the evidence. The
  judge's epochs were raised after a throwaway run on the first 80 validation rows. 15 V1 training
  rows were close to question sets written after V1 (`data/train/v2_changes.json`).
- **Row groups (test).** Router label accuracy, first 130 rows / added 260: V1 .844 / .809, V2
  .871 / .832. Judge macro-F1, first / added: V1 .616 / .632, V2 .624 / .685. Writer score: V1
  .746 / .754, V2 .774 / .795.
- **Model against system.** Writer scores on validation and test measure the model alone; the
  case results include code checks and fallbacks. The untrained writer comparison shows only that
  the base model does not produce the reply layout.
- **V2 regressions** are listed in `../v2_summary.md` and `../s9_error_study.md`; fixes tried
  afterwards did not help (`../runtime/answering/summary.md`).
- **Earlier system scores.** The S10 comparison predates a document-ID fix found on its check
  half and its blocking table predates threshold fitting. The V2 comparison in `../runtime/v2/`
  already used agent-built drafts.
- **Search.** Holdout questions RH-020, RH-023 and RH-024 are still missed, and unanswerable
  questions still mostly return passages.
- **Test sets** are small, written by one author, and now seen. No question was written by the
  user, and no native Hindi reader checked the data.
- **This run.** One run on one machine; facts are matched by wording, so a right answer phrased
  differently fails; three timings per case. The investigation feature was built after the cases
  were read; it uses general rules and applies to C23 and C29.
- **Costs** are unknown for local runs and left empty, not zero.

## Code changed after this run

On 29 November, after a code review (`../code_review.md`), answer, agent and runtime defects were
fixed. The cases were not run again, so every case result above describes the earlier code. A new
run would be reported as a second run beside this one. Further measures from the saved first run
are in `measures.md`.

Later the same day the writer changed to Qwen2.5-0.5B (`../writer_swap/summary.md`). No case has
been run with it.

The second case run is in `eval/cases/second_run/report.md`.
