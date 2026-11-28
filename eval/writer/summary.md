# M3 writer training runs

| Run | Data | Epochs | Final validation loss | Status |
|---|---|---|---|---|
| v1 | without code-computed figures | 4 | 1.729 | replaced: some targets needed numbers the evidence did not contain, and the model made them up |
| v1-facts | with code-computed figures, limit 768 | 4 | 1.512 | current V1 |

The two validation losses use different evidence text, so they are not directly comparable.
Scoring against the untrained base (V0) is still to be done.
