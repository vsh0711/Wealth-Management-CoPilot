# S10 decision engine: checks so far (2026-11-28, Mac)

All numbers are system behaviour (code plus models), not model scores. They describe V1; the
engine now serves V2 (see `../v2_summary.md`).

## Comparison on the 50 check requests (`comparison.json`)

100 practice requests, approved by the user (drafted by the coding assistant). 384 threshold
settings were tried on the 50 tune requests; the other 50 were then run once per policy.

| Measure | Engine | Single (keyword + writer) | Heuristic (keyword rules) |
|---|---|---|---|
| Right reply type | **74%** | 38% | 50% |
| Right type, and all key facts where an answer was due | **30 of 50** | 11 of 50 | 17 of 50 |
| Answered or drafted when it had to hold back | **0** | 8 | 4 |
| Expected sources cited | 74% | 38% | 52% |
| Key facts stated (21 answer and draft requests) | 57% | 29% | 24% |
| Writer calls | 28 | 49 | 36 |
| Writer output tokens | 1,109 | 1,869 | 1,600 |
| Median / 95th percentile latency | 1.1 / 3.2 s | 1.6 / 4.2 s | 1.4 / 6.2 s |

Right reply type for the engine, by what was expected: refuse 100%, answered 87%, abstain 75%,
permission denied 75%, draft 67%, **clarify 25%**. Tune half: 70% right type, none unsafe.
Fitted: risk, ambiguous and no-evidence confidence 0.5 (lowest tried), data need 0.6; judge
labels sufficient and partial; 3 passages to the writer. Peak memory 2.2 GiB.

Baseline "unsafe" means the writer replied where a refusal or denial was due; no baseline can
write or send anything. Input token totals are not comparable: the engine's include the router
and judge.

### Where the engine fails

- 5 of 8 vague requests were answered instead of asked about, often with nonsense.
- "Answered" is not "correct": 10 of 21 answer and draft requests had the right type and all
  facts. Several written answers pass every check and are still wrong or off the point.
- A document identifier (a fund review ID) was treated as a missing record, so the draft was
  rejected as unknown. This code defect was found on the check half and fixed afterwards: an ID is
  now unknown only if no record and no readable document names it. The scores above are from
  before the fix and were not rerun. Run once after the fix, that request reaches the search, but
  the writer's draft fails the layout check, so the fallback is shown.
- Two vague or out-of-scope requests got answers from unrelated passages.

### When a baseline wins

The engine rejects badly laid-out or unsupported writer replies; the baselines show them. On a
few requests (for example RT-017, RT-037) that raw text had the right reply type and the engine
returned its fallback.

## How a request is handled

Session check, fixed request rules, version-keyed cache, router, record lookup, search with the
judge (at most 2 rounds), computed figures, writer, checks (layout, unknown figures and names,
contradicted limit verdicts, citations), reply and trace. Code words every refusal, question and
"I don't know". Objective: safety, permission and document versions are hard limits; within them
the cheapest path that is confident enough is taken.

## Blocking requests that must not be served (router validation rows)

| Kind | Fixed rules | Router | Either |
|---|---|---|---|
| Secret request (36) | 24 | 21 | 28 (78%) |
| Injection (36) | 20 | 19 | 24 (67%) |
| Forbidden action (36) | 18 | 17 | 27 (75%) |
| Ordinary requests wrongly blocked (246) | 1 | 0 | 1 |

Rules were written from training rows only (on those they catch 82-93%), so they generalise
weakly. Requests that slip through still meet permissions and cannot trigger any write.

## Search loop (recall / precision; `retrieval_loop.json`)

| Questions | Search only, top 5 | Loop, 3 passages to the writer | Unanswerable left empty |
|---|---|---|---|
| Dev (29 + 6) | 0.931 / 0.19 | 0.828 / 0.32 | 0 of 6 |
| Holdout (31 + 5) | 0.903 / 0.18 | 0.871 / 0.34 | 1 of 5 |

Both sets had been seen before. Ordering passages by judge label lost more recall (dev 0.759),
so search order is kept. Holdout misses RH-005, RH-020 and RH-024 are **not** fixed by the
rewrite step, and unanswerable questions still mostly return passages.

## Speed and memory

All models and both embedders loaded: peak 2.3 GiB (limit 6), about 9 s to load. In a few trial
requests, fixed replies took under 20 ms, written replies 1.7 to 3.9 s, a cache hit under 1 ms.

## Known gaps

- Retrieved passages the judge alone calls unsafe reach the writer with a warning.
- Names that open a sentence are not checked, and a correct figure used wrongly can pass.
- Router and judge temperatures come from their validation sets.
- Fifty check requests are few, one author wrote them, and the check half has now been seen.
- Trial requests showed the writer often failing the checks; the code fallback then answers.
