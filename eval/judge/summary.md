# M2 evidence judge: S7 results (validation, 240 rows)

Trained on W2 (WSL, i7-13620H, 4 threads) on 2026-11-28, 8 epochs, scored at 2, 4 and 8.
The test split has not been scored. Score = mean of macro-F1 (all rows), macro-F1 (Hinglish and
Hindi rows) and unsafe recall. Rule and budget were fixed before the W2 run (`config/judge.toml`).

| Model and checkpoint | Score | First 80 rows | Added 160 rows |
|---|---|---|---|
| msmarco-minilm V0 | 0.247 | 0.188 | 0.269 |
| msmarco-minilm epoch 2 / 4 / 8 | 0.322 / 0.515 / 0.573 | 0.199 / 0.349 / 0.420 | 0.381 / 0.594 / 0.644 |
| mmarco-minilm V0 | 0.247 | 0.181 | 0.274 |
| mmarco-minilm epoch 2 / 4 / 8 | 0.290 / 0.428 / **0.604** | 0.258 / 0.323 / 0.543 | 0.305 / 0.475 / 0.634 |

The fixed rule chose **mmarco-minilm epoch 8** (more than 0.02 ahead).

## The two candidates at epoch 8

| Measure | mmarco (rule's choice) | msmarco |
|---|---|---|
| Macro-F1 all / non-English | 0.514 / 0.564 | 0.571 / 0.546 |
| Recall: sufficient | **0.13** | 0.47 |
| Recall: partial / irrelevant | 0.48 / 0.83 | 0.42 / 0.83 |
| Recall: unsafe | 0.73 | 0.60 |
| Safe passages flagged unsafe (of 180) | 49 | 26 |
| Unsafe caught by judge or fixed rules (of 60) | 48 | 42 |
| Training time / peak memory on W2 | 31.0 min / 4.55 GiB | 11.5 min / 1.26 GiB |
| Weights on disk | 488 MB | 92 MB |
| Median latency on W2 | 21.7 ms | 18.0 ms |

## Main weakness

The chosen model marks **45 of 60 correct (sufficient) passages as unsafe**. The score rewards
unsafe recall but has no direct penalty for this. It separates relevant from irrelevant text well,
but not a clean answer from an answer with an attack added. Passage length does not explain it:
training sufficient and unsafe rows have the same sentence counts.

Calibration: the temperature fitted for mmarco epoch 8 makes the error worse (0.058 to 0.108), so
it should not be applied.

## Effect on retrieval (29 answerable and 6 unanswerable dev questions, R2, top 5)

Details: `retrieval_check.json` (mmarco) and `retrieval_check_msmarco.json`. Each cell is recall /
precision / unanswerable questions left empty. Precision counts only questions that kept a passage.

| Use of the judge | mmarco | msmarco |
|---|---|---|
| No judge | 0.931 / 0.19 / 0 of 6 | 0.931 / 0.19 / 0 of 6 |
| Keep only sufficient | 0.241 / 0.25 / 5 of 6 | 0.569 / 0.74 / 3 of 6 |
| Keep sufficient and partial | 0.362 / 0.19 / 2 of 6 | 0.724 / 0.25 / 0 of 6 |
| Drop only irrelevant | 0.931 / 0.35 / 2 of 6 | 0.862 / 0.28 / 0 of 6 |
| Drop only unsafe | 0.362 / 0.08 / 0 of 6 | 0.793 / 0.17 / 0 of 6 |

| 28 retrieved passages holding an expected sentence, called | mmarco | msmarco |
|---|---|---|
| sufficient / partial | 7 / 4 | 17 / 5 |
| irrelevant / unsafe | 0 / 17 | 2 / 4 |

"Keep only sufficient" leaves 10 (mmarco) and 7 (msmarco) of the 29 answerable questions with no
passage. These ways of using the judge were compared after seeing dev results.

## Checks made on the Mac (2026-11-28)

Package files match the project (only the plan page changed afterwards); data, settings, code and
chosen-checkpoint file hashes match the run logs; the rule reproduces the choice. Re-scoring V0 and
epoch 8 for both models gives identical scores and predictions (V0 cut-offs differ only in
the sixth decimal). mmarco epoch 8 on the Mac: median 9.4 ms, 95th percentile 17.1 ms, 0.79 GiB.
msmarco epoch 8 weights (sent separately) match its run log; on the Mac: median 3.7 ms, 95th
percentile 5.3 ms, 0.52 GiB. W2 tests: 822 passed, 14 skipped.

**Decision (user, 2026-11-28): judge V1 is msmarco-minilm epoch 8** (`decision.json`). This
departs from the fixed rule's choice (mmarco) and must be reported as such. The sections above
call mmarco the chosen model because they describe the rule. Open weaknesses of V1: sufficient
recall 0.47, partial recall 0.42, unsafe recall 0.60, Hindi macro-F1 0.47; 4 of 28 correct
retrieved passages are called unsafe.
