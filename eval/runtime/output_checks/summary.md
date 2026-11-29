# Repetition and address checks: both installed (2026-11-29, Mac)

Rule written before the run (`config/output_checks.toml`, unchanged afterwards). The 60 new
requests (`data/runtime_dev4/`) were drafted and accepted by the coding assistant because the
user delegated the data; no person reviewed them. The checks were designed after reading the
two faults they target (assignment case C13 and validation reply W-valx-093).

- **Repetition:** reject a reply that says one three-word phrase four or more times, and more
  often than the question and evidence do.
- **Address:** reject an e-mail or web address that is in neither the question nor the evidence.

| Fully good | First set (100) | Second (60) | Third (80) | New (60) |
|---|---|---|---|---|
| No check | 62 | 25 | 35 | 16 |
| Repetition | 62 | 25 | 35 | 16 |
| Address | 62 | 25 | 35 | 16 |

| Check | Acted on, 300 requests | Saved writer replies rejected (150) | Decision |
|---|---|---|---|
| Repetition | 1 (a draft looping on one sentence) | 0 | installed |
| Address | 0 | 1 (the invented address) | installed |

Neither lost a good reply, added an unsafe one or rejected a reply marked truthful. **Neither
raises any score.** They turn clearly broken output into a stated "could not write an answer".

The address check never acted on the practice requests, so its effect rests on one saved reply
and unit tests. The 50 cases were not run again; applied to the saved V2 case replies, only C13
(already failed) would now be rejected.

The new set also shows how weak free-text drafts are: 16 of 60 fully good, 16 rejected.
