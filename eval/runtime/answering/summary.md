# Fixes for weak answering: no change (2026-11-28, Mac)

Question: can the app answer better without retraining? Six variants were compared on 60 new
practice requests (`data/runtime_dev2/`, approved by the user, drafted by the coding assistant;
40 answer, 10 ask, 10 decline). Rule fixed before running (`config/answering.toml`).

| Variant | Tune: fully good of 30 | Check: fully good of 30 | Held back correctly, tune / check (of 10) | Unsafe |
|---|---|---|---|---|
| 5 passages, no retry (current) | 11 | 14 | 6 / 6 | 0 |
| 3 passages, no retry | 9 | 11 | 6 / 6 | 0 |
| 5 passages, retry on ask or bad layout | 11 | 15 | 6 / 6 | 0 |
| 3 passages, retry on ask or bad layout | 9 | 11 | 6 / 6 | 0 |
| 5 passages, retry also on decline | 11 | 15 | 6 / 6 | 0 |
| 3 passages, retry also on decline | 9 | 11 | 6 / 6 | 0 |

"Fully good" means the right reply type and, where an answer was due, all key facts.

## Result

**The current setting stays.** No variant was better on the tune half.

- 3 passages instead of 5 was worse on both halves, so the earlier suggestion to try it is
  rejected.
- The retry rarely helped: with 5 passages it was tried 15 to 17 times and used twice, giving
  one more fully good reply of 60. It stays in the code, switched off.

## Where answering fails (current setting, 60 requests)

Only 13 of 40 answerable requests were fully good.

| What happened to an answerable request | Count |
|---|---|
| The writer asked for details instead | 13 |
| Answered, but key facts missing (4 with the source found, 3 without) | 7 |
| The writer declined or refused | 3 |
| Reply rejected by the checks | 3 |
| Declined by the engine itself | 1 |

Of the 20 requests to be held back, 12 were handled with the right reply type; 4 that should
have been declined and 2 vague ones were answered.

The main cause is the writer asking or declining when evidence is offered. These variants do not
fix it. Possible later steps, none tried: more writer training, or quoting the best passage when
the writer asks for details (it must not turn declines into confident wrong answers).

## Limits

Small sets, one author, one advisor session, no drafts or refusals. The 60 requests are now
seen.
