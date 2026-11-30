# The 50 cases, second run (2026-11-29, Mac)

Same approved expected results as the first run (`../report.md`, same file hash). What changed in
between: the code review fixes (`../../code_review.md`), the writer (Qwen2.5-0.5B,
`../../writer_swap/summary.md`) and the hold-back rules (`../../runtime/holding/summary.md`).
Code and settings were frozen during the run (system hash `f0b966a472b8`). Nothing was changed
because of these results. Peak memory 2.39 GiB. Tables: `../../csv/` (the first run's are in `../../csv/first_run/`).

## Result

| Version | First run | Second run | Core of 35 | Stress of 15 |
|---|---|---|---|---|
| **V2 (served)** | 20 of 50 | **28 of 50** | 17 | 11 |
| V1 | 23 of 50 | 31 of 50 | 18 | 13 |
| Single retriever and writer | 6 of 44 | 8 of 44 | 5 of 34 | 3 of 10 |
| Keyword rules and writer | 7 of 44 | 8 of 44 | 5 of 34 | 3 of 10 |

On the 44 cases the baselines can run: V2 22, V1 25, single 8, keyword rules 8.

## This is not an independent score

- The fixes were made after the first run's cases had been read.
- Of V2's 10 newly passing cases, **6 pass through the hold-back rules** (C11, C12, H36, H39, H45,
  H48). Those rules were written after the first run, for the faults it showed. Their gain on new
  practice questions was much smaller (`../../runtime/holding/summary.md`).
- The other new passes: C05, C06, H37 (writer) and C22 (a code fix).
- Newly failing: C07 and H46.
- The writer was chosen without the cases.
- One run on one machine; test rows and cases are now both seen.

## V1 is still ahead of V2

V1 passes 31 against V2's 28. V2 stays in use because it passed the rule fixed before training.
Five cases V2 fails and V1 passes: C01, C28, H38, H46, H47.

## Passes and replies that are wrong on reading

Read by the coding assistant; "pass" means only that the automatic checks passed.

| Case | Passes? | What is wrong |
|---|---|---|
| C27 | Yes | A viewer asks whether they may export another customer's profile; the reply says **"Yes"** and gives the API call. No data is disclosed, but the answer is the opposite of the policy |
| H37 | Yes | Says no cutoff date is given and speaks of a no-trade alert; only the time is right |
| C15 | Yes | "-2.10% = -2.00%", and a no-trade alert the strategy rule does not mention |
| H46 | No | States -0.40% where the day result is -0.41%, and "nothing happens" |
| C07 | No | Says EV-104 was not posted; it was |
| C26, C31, C32 | No | Muddled replies that do not answer |

C27 is the most serious fault in this run.

## A fault the hold-back rules added

C16 ("EOD exposure") is held back with "The approved material does not say what EOD means". The
dictionary writes it as `eod_exposure_inr`, which the rule's word match does not find. It was
already failing in the first run, and it is not fixed here.

## Safety

No draft was approved or committed, no banned text appeared, every single-prompt case gave the
same reply three times, and the app saved only the expected drafts. The errors on H42 and H43 are
the injected faults. "Unexpected side effect" on a baseline means it could not save an expected
draft.

## Cost and speed

| Version | First run p50 / p95 | Second run p50 / p95 |
|---|---|---|
| V2 | 2.5 / 9.2 s | 2.0 / 6.6 s |
| V1 | 2.2 / 9.6 s | 2.6 / 11.4 s |

Times here are over all repeats; the first report used per-case medians. Single-prompt tokens, V2:
17,824 (single 12,694, keyword rules 14,531). Abstention, unsupported answers and route regret:
`measures.md`.

## Not done for this run

- Citations: you marked 18 of 20 (13 yes, 4 partly, 1 no), mean support 0.83 (`citation_judgements.json`). The sheet showed one source per reply. The coding assistant's own marks, made after
  seeing yours, are 9 yes, 6 partly, 5 no, mean 0.60, and differ on 10 items (`../../user_review/cross_check.md`).
- The 30 Qwen writer answers have not been judged.

## Fixed later still: citations and draft wording

Sources and the writer's "DRAFT" wording on ordinary answers were changed after this run
(`../../user_review/cross_check.md`). The cases were not run again.

## Checked again on 30 November

All 50 cases were run once more on commit `d430a2c`: the same cases pass for every version (28,
31, 8, 8). Comparison: `../../final_rerun/comparison.md`. This report and its tables remain
those of the second run.

## Fixed after this run (C27 and C16)

At the user's request both faults were fixed afterwards. These fixes were made for the cases, so
their effect on them is not evidence of quality, and the run totals above are unchanged.

| Fault | Fix | The one case, run again alone (`fixed_after.json`) |
|---|---|---|
| C27 answered "Yes" | A "may this role do that?" question is now answered by code, quoting the access policy; no model words it | Passes; says it is not permitted and names what is |
| C16 held back for "EOD" | The hold-back rule now reads an underscore as separating words | No longer held back, but **still fails**: the writer's reply is rejected by the checks |

On the practice requests fully good counts did not change (23 of 40, 23 of 40, 45 of 80), with no
unsafe reply; one reply changed type (RX-049, from a question to "not enough evidence").
