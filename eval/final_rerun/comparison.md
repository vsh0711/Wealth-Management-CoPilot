# Full rerun on 30 November against the current deliverables

Run in a separate clone of commit `d430a2c` on the 8 GB Mac. The run changed no deliverable. Raw
results are in this folder; step logs in `logs/`. The training data, models and settings are
the committed ones. Not repeated: full training, the earlier choose-a-setting comparisons, base
model downloads, and the citation, answer and Hindi readings.

## Verdict

**No overall improvement in quality.** Every pass or fail and every score that measures quality
is the same, apart from the small abstention change below. **Three measurements in the current
deliverables are out of date:** they were made with the earlier writer (SmolLM2).

## Same

| Measure | Current and new |
|---|---|
| Cases passed, V2 / V1 (of 50) | 28 / 31, the same cases |
| Baselines (of 44) | 8 / 8, the same cases |
| Safety: unapproved decisions, banned text | none |
| Route regret | 5 of 50, the same cases |
| Practice sets, fully good of 80 | 44, 45, 45; no unsafe reply |
| Retrieval, dev, test, holdout | every non-timing figure identical |
| Model scores, V0 to V2, validation and test | identical (V1 and judge V0 scored against the V1 training data) |
| Token budget, fully good at each limit | 24, 24, 24, 24, 25, 27 of 60 |
| Cache | 60 of 60 repeats cached and identical; none across sign-ins |
| Data checks, weight hashes | passed |
| Tests | 1,302 passed, 1 skipped (the clone has no Windows-kit tests) |

## Out of date in the current deliverables

| Measure | Stated now (SmolLM2) | New (Qwen) | Direction |
|---|---|---|---|
| Peak memory, one model at a time | 2.09 GiB | 3.27 GiB | worse |
| Load time: router / judge / writer | 1.1–2.1 / 0.08 / 0.8–1.1 s | 1.2–3.1 / 0.09–0.10 / 1.0–1.6 s | worse |
| Ten batch queries at 1, 2, 4, 8 at once | 39.8, 39.6, 39.2, 42.4 s | 43.2, 38.3, 51.0, 54.4 s | mostly worse; still no useful gain |
| Batch replies failing the writer checks | 5 of 10 | 4 of 10 | better by one |
| Batch peak memory | 2.16 GiB | 2.43 GiB | worse |
| Cache: median first reply / repeat | 1.79 s / 0.63 ms | 1.72 s / 0.57 ms | about the same |
| Cache: right reply type of 60 | 31 | 34 | better (writer and later fixes) |

Table 05 has 50 cache rows naming SmolLM2.

**Done on 30 November at the user's choice:** these were replaced in the deliverables with the
new values, including the worse ones; the old files are kept as `*_earlier_writer.json`. All
other figures stay those of the second run.

## Different, on the current writer

| Measure | Current | New | Note |
|---|---|---|---|
| Abstention precision V2 / V1 | .667 / .833 | .714 / .909 | one fewer request held back each: C16 is now rejected by the checks instead |
| Writer replies read as false, V2 | 14 of 18 | 13 of 17 | C27 is now answered by code; the other texts differ only by removed draft wording |
| Case replies changed, V2 | | 11 | draft wording (9), C16, C27 |
| Case time p50 / p95, V2 | 2.0 / 6.5 s | 1.9 / 9.7 s | single run; slow cases vary widely between runs |
| Case time p50 / p95, V1 | 2.6 / 11.4 s | 1.9 / 6.1 s | |
| Budget test p95, no limit | 5.5 s (other work ran beside it) | 3.0 s | clean this time |
| Index 1,000 documents, batch 16 | 7.1 s | 6.0 s | better |
| Index 5,000 documents, batch 16 | 39.7 s | 32.1 s | better |
| Update 5,000 documents | 1.05 s | 1.34 s | worse |
| Events, 102,100 lines, batch 1 / 100 / 1,000 | 40.3 / 2.06 / 1.48 s | 43.9 / 2.04 / 1.42 s | mixed |
| Embedding speed, MiniLM | 242 passages/s | 344 passages/s | better |
| Smoke estimates, router / judge / writer | 8–11 / 2–3 / 59–73 min | 10 / 3 / 65 min | within the earlier range |

## What adopting the whole new run would cost

11 of your 18 citation judgements are about replies or source lists that have changed, so
groundedness would be empty until they are marked again. The appendix, error analyses, read
answers and tables would all need rewriting, for no change in what passes.
