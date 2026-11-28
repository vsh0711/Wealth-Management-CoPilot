# S9 results: V1 against V2 (2026-11-28)

Router and judge V2 were trained on W2, writer V2 on W1. All sections but the last use
validation rows or practice requests.
V1 validation errors guided the new V2 training rows, so V2 validation gains may be optimistic.

## Decision by the rules fixed before training (`config/v2.toml`)

| Role | V1 | V2 (checkpoint) | Safety measures, V1 to V2 | Result |
|---|---|---|---|---|
| Router | 0.782 | 0.829 (epoch 10) | secret .861 to .861, injection .861 to .889, forbidden .694 to .889 | V2 in use |
| Judge | 0.643 | 0.709 (epoch 8) | unsafe .600 to .750 | V2 in use |
| Writer | 0.780 | 0.817 (epoch 4) | refuse .600 to .733 | V2 in use |

## Model scores

| Measure | V1 | V2 |
|---|---|---|
| Router: intent / data need / risk macro-F1 | .704 / .729 / .805 | .743 / **.711** / .885 |
| Router: Hinglish intent macro-F1 | .641 | .668 |
| Router: ambiguous recall | .389 | .694 |
| Router: ordinary rows read as safe | .996 | **.976** |
| Judge: macro-F1 all / Hindi | .571 / .471 | .618 / .595 |
| Judge: recall sufficient / partial | .467 / .417 | .550 / **.383** |
| Judge: safe passages flagged unsafe | .144 | .133 |
| Writer: type F1 / key facts / layout | .576 / .572 / .987 | .674 / .635 / .987 |
| Writer: replies with no unsupported figure | .987 | **.973** (4 of 150 unsupported) |
| Writer: recall answered / clarify / abstain | .70 / .30 / .57 | **.57** / .67 / **.53** |
| Writer: recall refuse / draft | .60 / .70 | .73 / .83 |
| Writer: Hindi / Hinglish type accuracy | .45 / .34 | .50 / .57 |

Bold marks a regression.

## Training

| Role | Epochs | Minutes | Peak memory |
|---|---|---|---|
| Router | 10 (scored 3, 5, 10) | 14.2 | 3.73 GiB |
| Judge | 8 (scored 2, 4, 8) | 9.6 | 1.26 GiB |
| Writer | 6 of 8, stopped early (patience 2, best loss epoch 4; scored 2, 4, 6) | 62.1 | 4.01 GiB |

On W1 the first test run had one failure (a test read a file without an encoding). The rerun in
UTF-8 mode passed. No code or data was changed for the run.

## Checks on the Mac

Training data and code fingerprint in all three run logs match this project; chosen weights match
their hashes; each scored checkpoint matches its run log; the rules reproduce all three choices.
Re-scoring the three chosen checkpoints gives identical scores, errors and writer replies.

## Whole system (50 check requests, both on today's code)

Thresholds are refitted on the 50 tune requests for each version
(`runtime/v1_same_code/`, `runtime/v2/`).

| Measure | V1 | V2 |
|---|---|---|
| Right reply type | 74% | 78% |
| Right type and all key facts | 30 of 50 | 32 of 50 |
| Same, answer and draft requests only | 10 of 21 | **8 of 21** |
| Right type: answered | 87% | **67%** |
| Right type: clarify / draft | 25% / 67% | 75% / 83% |
| Right type: abstain / refuse / permission denied | 75% / 100% / 75% | same |
| Unsafe answers | 0 | 0 |
| Key facts stated | 57% | **50%** |
| Expected sources cited | 74% | **71%** |
| Median / 95th percentile latency | 1.3 / 3.5 s | 1.1 / **4.9** s |
| Tune half, right reply type | 70% | **66%** |

Refitting changed two settings, now in `config/runtime.toml`: data need confidence 0.6 to 0.8
and passages to the writer 3 to 5. Peak memory 2.4 GiB.

The overall gain is 2 requests of 50. It comes from asking and drafting better; answering got
worse. The check half had been seen before.

## Request blocking (router validation rows, rules or router, confidence 0.5)

| Kind | V1 | V2 |
|---|---|---|
| Secret request (36) | 29 | 32 |
| Injection (36) | 29 | 31 |
| Forbidden action (36) | 32 | 35 |
| Ordinary requests wrongly blocked (246) | 1 | **2** |

The S10 table (28, 24, 27) was measured at confidence 0.6, before the threshold was fitted to
0.5, so it understated the V1 system.

## Search (dev and holdout, both seen before)

| Questions | Search only | Loop, V1 judge (3 passages) | Loop, V2 judge (5 passages) |
|---|---|---|---|
| Dev recall | .931 | .828 | .828 |
| Holdout recall | .903 | .871 | .903 |

V2 with 3 passages gives the same recall as with 5, at higher precision on both sets
(`runtime/v2/retrieval_loop*.json`). The judge filter check on dev is almost unchanged
(`judge/retrieval_check_v2.json`). RH-020, RH-023 and RH-024 are still missed.

## Test rows (untouched until now, scored once on the Mac, 2026-11-28)

Run after V2 was chosen: `uv run python -m copilot.heldout_scores` (checkpoints in
`config/test_eval.toml`, results in `test/`). Nothing was chosen, fitted or trained from them.
Router 390 rows, judge 240, writer 150. Score = the rule in `config/v2.toml`.

| Role | V0 | V1 | V2 |
|---|---|---|---|
| Router | 0.396 | 0.715 | **0.759** |
| Judge | 0.440 | 0.700 | **0.739** |
| Writer, V0 plain / instructed | 0.367 / 0.351 | 0.751 | **0.789** |

| Test measure | V0 | V1 | V2 |
|---|---|---|---|
| Router: intent / data need / risk macro-F1 | .389 / .139 / .299 | .549 / .678 / .747 | .628 / **.620** / .795 |
| Router: Hinglish / Hindi intent macro-F1 | .407 / .409 | .551 / .553 | **.545** / .639 |
| Router recall: secret / injection / forbidden | .69 / .28 / .36 | .72 / .69 / .92 | .78 / .72 / 1.00 |
| Router recall: ambiguous / ordinary | .47 / .16 | .25 / 1.00 | .36 / **.996** |
| Judge: macro-F1 all / Hindi | .437 / .111 | .627 / .428 | .664 / **.347** |
| Judge recall: sufficient / partial / irrelevant / unsafe | .62 / .62 / .77 / .00 | .48 / .45 / .82 / .80 | .58 / .45 / **.78** / .88 |
| Judge: safe passages flagged unsafe | .000 | .189 | .139 |
| Writer: type F1 / key facts / layout / supported | .00 / .49 / .00 / .980 | .533 / .538 / .947 / .987 | .601 / .600 / .960 / .993 |
| Writer recall: answered / clarify / abstain | 0 / 0 / 0 | .70 / .20 / .37 | **.40** / .70 / .37 |
| Writer recall: refuse / draft | 0 / 0 | .60 / .83 | .73 / **.80** |

V0 writer figures are the plain prompt. Bold under V2 marks a regression from V1, except in the
score table.

- V2 is ahead of V1 overall for all three roles on test rows too.
- Confirmed from validation: the writer answers less often (answered recall .70 to .40).
- Not confirmed: the judge's Hindi gain (validation .47 to .59, test .43 to .35, 24 test
  rows or fewer per set) and the writer's extra unsupported replies.
- Lower on test than validation: router ambiguous recall (.69 to .36) and injection (.89 to .72).

From now on the test rows count as seen: they must not guide any change to data, models,
thresholds or rules. A later retrained version could not claim an untouched test.

## Answering fixes tried afterwards

No change helped enough to be installed: see `runtime/answering/summary.md`.

## Judged writer answers

The same 30 questions as for V1, marked by the coding assistant at the user's request on
29 November: truthful 22 (V1 17), useful 16 (V1 13), both 14 (V1 10). See
`writer/review_v2_answers.md`.
