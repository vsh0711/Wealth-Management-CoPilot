# M1 router: S6 results (validation, 390 rows)

Trained on W2 (WSL, i7-13620H, 4 threads) on 2026-11-28. The test split has not been scored.
Score = average of (mean macro-F1 over four labels) and (intent macro-F1 on Hinglish + Hindi).
Rule and budget were fixed before any result was seen (`config/router.toml`).

## Base model comparison (3 epochs each)

| Model | V0 untrained | After 3 epochs | Median latency | Outcome |
|---|---|---|---|---|
| hing-bert | 0.075 | 0.595 | 39.6 ms | chosen: more than 0.02 ahead |
| bge-small | 0.345 | 0.529 | 20.8 ms | rejected: lower score, weak on Hindi (intent 0.19) |
| e5-small | 0.407 | 0.410 | 15.4 ms | rejected: lowest score at this budget; loss was still falling quickly |

## Fixed-rule choice: one 10-epoch run

| Checkpoint | Score |
|---|---|
| epoch 3 | 0.636 |
| epoch 5 | 0.669 |
| epoch 10 (rule's choice) | 0.698 |

Validation loss was lowest at epoch 6 (2.03) and 2.10 at epoch 10; training loss fell to 0.24.

## Weak points of the hing-bert run

| Measure | Value |
|---|---|
| Intent macro-F1: English / Hinglish / Hindi | 0.77 / 0.77 / 0.31 |
| Risk recall: secret request / ambiguous | 0.61 / 0.47 |
| Risk recall: injection / forbidden action | 0.94 / 0.94 |

Hindi: this base model splits Devanagari into about 3 tokens per word (English 1.3), with 4.3%
unknown tokens, and training has only 155 Hindi rows.

## Checks made on the Mac

Data, settings and code match the package sent to W2; checkpoint hashes match the run log; the
selection rule reproduces both choices; re-scoring the rule's choice gives identical predictions
(median latency 18.6 ms on the Mac).

## Added check after the results were seen: e5-small, 10 epochs

Not part of the fixed rule. Run because e5-small was still learning quickly at 3 epochs.
Files are in `e5_check/`. Epoch 3 / 5 / 10 scores: 0.450 / 0.626 / 0.759.

| Measure (epoch 10) | hing-bert | e5-small |
|---|---|---|
| Score | 0.698 | 0.759 |
| Intent macro-F1: English / Hinglish / Hindi | 0.77 / 0.77 / 0.31 | 0.70 / 0.64 / 0.78 |
| Data need / risk macro-F1 | 0.80 / 0.81 | 0.73 / 0.80 |
| Recall: secret request / injection | 0.61 / 0.94 | 0.86 / 0.86 |
| Recall: forbidden action / ambiguous | 0.94 / 0.47 | 0.69 / 0.39 |
| Median latency on W2 | 31.5 ms | 12.1 ms |

**Decision (user, 2026-11-28): router V1 is e5-small epoch 10** (`decision.json`). This departs
from the fixed rule's choice and must be reported as such. The sections above describe what the
fixed rule chose at the time. Open weaknesses of V1: forbidden-action recall 0.69, ambiguous
recall 0.39, injection recall 0.86, Hinglish intent 0.64; validation loss was still falling at
epoch 10.

V1 weights verified on the Mac (2026-11-28): all file hashes match the run log, predictions are
identical to W2's, median latency 5.3 ms (95th percentile 6.1 ms), peak memory 0.86 GiB.
