# Data balance, drift and label review

Written by `python -m copilot.data_quality`. Counts per value: `balance.csv`.

## Balance and drift

Largest to smallest: rows of the most frequent value over the least frequent, in V2 training. Distances run from 0 (same mix) to 1 (no overlap). For 100 older writer rows the language is read from the question.

| Model | Field | Values | Largest to smallest | Train to validation | Train to test | V1 to V2 training |
|---|---|---|---|---|---|---|
| router | intent | 13 | 1.63 | 0.0568 | 0.0568 | 0.0314 |
| router | data_need | 4 | 12.18 | 0.0662 | 0.0918 | 0.0696 |
| router | risk | 5 | 6.12 | 0.0855 | 0.0855 | 0.1082 |
| router | language | 3 | 2.87 | 0.065 | 0.0573 | 0.0535 |
| judge | label | 4 | 1.0 | 0.0 | 0.0 | 0.0 |
| judge | language | 3 | 2.33 | 0.1879 | 0.1879 | 0.0753 |
| writer | status | 5 | 1.49 | 0.0579 | 0.0579 | 0.0827 |
| writer | language | 3 | 3.54 | 0.0451 | 0.0451 | 0.2285 |

The widest gap between training and test is judge language (0.1879).

## Label review

| Check | By | Rows | Result |
|---|---|---|---|
| Approval of drafted sets before use | the user | each set, see the `review.toml` files | approved |
| Hindi and Hinglish sample, language and label | the user, 2026-11-29 | 63 | 63 approved |

These are approvals of drafted labels with the label shown, by one person. No second person labelled rows blind, so agreement between labellers is not measured.
