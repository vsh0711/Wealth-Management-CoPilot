# Holding and quoting fixes with the Qwen writer (A9 to A11, 2026-11-29)

Rule: `config/holding_fixes.toml`, approved by the user with the 80 questions of
`data/runtime_dev6` before any variant was run. All 32 combinations of five switches.
Result: `comparison.json`. Peak memory 2.34 GiB.

| Variant | Tune: fully good of 40 | Check: of 40 | Earlier set: of 80 | Eligible on all three |
|---|---|---|---|---|
| All off | 19 | 21 | 45 | |
| **hold_back (installed)** | **23** | **23** | **45** | Yes |
| hold_back + quote_rejected | 23 | 23 | 48 | Yes, but loses the tie (more switches) |
| need_sufficient | 16 | 20 | 43 | Yes, but fewer good |
| contradiction | 19 | 21 | 45 | No effect |
| quote_rejected | 19 | 21 | 48 | No: more answered that had to be held back |
| quote_declined | 21 | 22 | 49 | No: fewer held back rightly, more answered |

No variant had an unsafe reply. The chosen variant quotes nothing, so no reply needed the user's
confirmation. With hold_back, requests held back rightly rose from 10 to 14 (tune) and 11 to 13
(check); 6 requests of the new set became fully good and none stopped being so.

## Read with care

- The check half gained exactly 2, the least the rule accepts.
- The hold-back rules were written after the first case run, so they are not independent of the
  cases. The questions are new, but were written by the coding assistant, who knows the rules.

The second case run is in `eval/cases/second_run/report.md`.
