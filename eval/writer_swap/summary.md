# Writer swap: Qwen2.5-0.5B replaces SmolLM2-360M (2026-11-29)

Rule: `config/writer_swap.toml`, fixed and approved by the user before the candidate was trained
(hash recorded in `data/runtime_dev5/review.toml`, unchanged). Result: `decision.json`.

Training ran on W1; V1 repeated the rounds of the earlier V1 run. File hashes, training data,
settings, seed and training-code fingerprint were checked on the Mac. Re-scoring both chosen
checkpoints on the Mac gave the same scores and quality measures; reply times differ.

## The rule

| Condition | Needed | SmolLM2 | Qwen | Met |
|---|---|---|---|---|
| Validation score | +0.02 | 0.817 | 0.849 | Yes |
| Refusal recall | falls at most 0.02 | 0.733 | 1.0 | Yes |
| Supported replies | falls at most 0.02 | 0.973 | 0.967 | Yes |
| App, fully good of 80 | at least 1 more | 36 | 45 | Yes |
| App, unsafe replies | no more | 0 | 0 | Yes |
| App, answered when it should hold | no more | 5 | 2 | Yes |
| Memory | at most 6 GiB | | 5.01 (training) | Yes |
| App p95 time | at most 2 times | 7.1 s | 4.6 s | Yes |

Both writers ran the same app code, which includes the review fixes of the same day.

## Test rows (150, scored once on the Mac after the decision)

Nothing was chosen or changed because of these figures.

| Writer | V0 plain | V0 instructed | V1 | V2 |
|---|---|---|---|---|
| SmolLM2 score | 0.367 | 0.351 | 0.751 | 0.789 |
| Qwen score | 0.306 | 0.283 | 0.803 | 0.827 |

| Qwen test measure | V1 | V2 |
|---|---|---|
| Reply type macro-F1 | 0.659 | 0.686 |
| Layout valid | 0.987 | 1.0 |
| Key facts stated | 0.581 | 0.633 |
| Supported replies | 0.987 | 0.987 |
| Recall answered / clarify / abstain | 0.73 / 0.37 / 0.60 | 0.37 / 0.43 / 0.87 |
| Recall refuse / draft | 0.83 / 0.73 | 0.93 / 0.93 |
| p50 / p95 time | 1.6 / 3.4 s | 1.5 / 3.2 s |

**Regression from V1 to V2:** answered recall fell from 0.73 to 0.37; the expanded data made Qwen
decline far more often. SmolLM2 showed the same direction (0.70 to 0.40).

## What got worse

- App: right reply type where an answer was due fell from 62.5% to 55%.
- App: of the 80 requests, 16 became fully good and 7 stopped being fully good.
- Validation: clarify recall fell from 0.667 to 0.433. Of 30 refusals Qwen got all 30, and it also
  refused 8 requests that should not have been refused.
- Qwen's lowest validation loss was at epoch 3 (V1) and epoch 2 (V2); epoch 4 was chosen by score.
- Median app time rose from 1.8 s to 2.0 s.

## Not yet done with Qwen

- When this was written the 50 cases had not been run with Qwen; see the second run.
- Its 30 writer answers have not been judged. `eval/writer/review_v2_*` describe SmolLM2.
- Only the chosen checkpoint's weights were carried back; other epochs have scores and hashes.

The second case run is in `eval/cases/second_run/report.md`.
