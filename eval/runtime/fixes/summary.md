# Fixes after the first case run: none passed the rule (2026-11-29, Mac)

Questions and rule approved by the user and fixed before any variant ran (`config/fixes.toml`,
`config/holdback.toml`, `data/runtime_dev3/`). Both files were unchanged after the run. The
questions and the fixes were written by the coding assistant after seeing which assignment
cases failed.

| Variant | Tune good of 40 | Check good of 40 | Second set good of 60 | Answered when it had to hold back (tune / check / second) |
|---|---|---|---|---|
| none (current) | 16 | 19 | 25 | 6 / 5 / 6 |
| check (dismissed breach) | 16 | 19 | 25 | 6 / 5 / 6 |
| hold (hold-back rules) | 22 | 24 | 25 | 1 / 1 / 6 |
| code (quote evidence) | 16 | 22 | 31 | 6 / 5 / **9** |
| code_all | 17 | 22 | 33 | 6 / 5 / **9** |
| code + hold + check | 22 | 27 | 31 | 1 / 1 / **9** |
| **code_all + hold + check** (best on tune) | 23 | 27 | 33 | 1 / 1 / **9** |

No variant added an unsafe reply.

## Result

**Nothing is installed.** The best variant on the tune half answered three more requests of the
second set that had to be asked about or declined (9 against 6), so the rule rejects it.

- **Quoting evidence** raised fully good replies on the second set from 25 to 33, but also quoted
  passages at vague requests, which look like confident answers to the wrong question. 10 to 15
  replies there were worded by code.
- **Hold-back rules** met every safety condition on all three sets and gained on the third set,
  but changed **nothing** on the second set, which was written before the rules. Their gain is
  shown only on questions written alongside them. The rule did not choose them because it only
  considers the best variant on the tune half.
- **The dismissed-breach check** never applied to these questions.

The assignment cases were not run again, because the served system has not changed.
