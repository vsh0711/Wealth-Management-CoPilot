# Assignment review checklist (29 November)

Reviewed against `AI_Engineer_Assignment.docx` by the coding assistant, who also built the work, so this is not an independent review. Checked by reading the files and tables, a fresh leakage scan, searches of the code, and the saved runs. Updated after the fixes of the same day. Not re-run: full training, the 50 cases, input/output timings.

## Verdict

**Not ready to submit** until the demo is recorded and the weights are delivered. No hard fail was found in the code. The weakest point is answer correctness: 17 of 35 core cases pass, and most read writer replies hold a false statement.

| Met | Partly | Missing | Left to you | Items |
|---|---|---|---|---|
| 84 | 5 | 1 | 2 | 92 |

Counts treat every item equally; they are not a score.

## Fix first

| Order | Action | Effort |
|---|---|---|
| 1 | Record the demo; send the weights zip | your time |
| 2 | Word record and calculation answers from code: changes a design you chose and needs a rule fixed first | medium |

## Scope and models (§1, §2)

| No | Status | Requirement | Evidence | Gap or note |
|---|---|---|---|---|
| 1 | ✅ Met | Three trained, persisted local SLMs with real weight updates | run logs, changed-parameter counts and hashes for router, judge, writer | Counts include weight-decay change; test scores also rise |
| 2 | ✅ Met | Own model purposes, objectives, data, epochs; rationale | memo §1, §2 |  |
| 3 | ✅ Met | At least one rejected alternative for **every major choice** | memo §1, §2 table of other choices | Several alternatives were not tested; the memo marks them |
| 4 | ✅ Met | 3+ configurable retrieval configurations with provenance, status, dates, access | R1, R2, R3 and a baseline |  |
| 5 | ✅ Met | Auditable choice of model, retrieval, prompt, tool or abstention, with alternative | decision trace; `04_routing_decisions.csv` | One writer prompt layout; prompt choice is minimal |
| 6 | ✅ Met | Process all 35 core cases with an inspectable trace each | traces; `batch_full_traces.json` for the C35 items | C35 items come from a run of that case alone, on later code |
| 7 | ✅ Met | Held-out variants and failure injection | stress cases H36–H50, practice sets |  |
| 8 | ✅ Met | Bounded multi-step tools with a simulated, human-approved write | agent, diagram E |  |
| 9 | ✅ Met | Console or CLI with prompt, response, citations, model and retrieval trace, tokens, latency, errors, fallback | web console |  |

## Laptop limits (§2A)

| No | Status | Requirement | Evidence | Gap or note |
|---|---|---|---|---|
| 10 | ✅ Met | No GPU, CUDA, Docker, cloud, hosted vector store or paid key | `.env.example`, README |  |
| 11 | ✅ Met | CPU training, one model at a time, no pretraining from scratch | training config, run logs |  |
| 12 | ✅ Met | Bounded data, small batches | config |  |
| 13 | ⚠️ Partly | Training within about 6 h on the reference laptop; actual time logged | about 5.1 h logged; smoke runs on the 8 GB Mac estimate 11, 3 and 73 minutes per V2 run | No full run on an 8 GB machine |
| 14 | ✅ Met | Smaller reproducible smoke configuration | `--smoke` |  |
| 15 | ✅ Met | Peak app RAM within 6 GB | 2.39 GiB; writer training 5.0 GiB |  |
| 16 | ✅ Met | Disk within about 10 GB | models 3.2, artifacts 2.0, environment 0.9, weights zip 1.1 GB |  |
| 17 | ✅ Met | Model-switch overhead recorded | `runtime/model_switch.json` | The app keeps all three loaded; one at a time peaked higher (3.27 GiB), measured 30 November |
| 18 | ✅ Met | Local-only run mode; actual and estimated tokens disclosed | traces, tables |  |
| 19 | ✅ Met | README commands: setup, smoke, training, 35-case evaluation | README; `eval/fresh_install/`: steps 1 to 3 from empty caches with real downloads | Step 4 not repeated there; Linux and Windows not tried |

## Data and training (§3)

| No | Status | Requirement | Evidence | Gap or note |
|---|---|---|---|---|
| 20 | ✅ Met | 300+ unique reviewed supervised examples, versioned | 1,228 + 1,492 + 611 training rows, plus validation and test | All drafted by the coding assistant; approved by you |
| 21 | ✅ Met | 100+ new or materially transformed | 1,116 router rows written, 83 seeds rewritten; judge and writer all new |  |
| 22 | ✅ Met | 80+ distinct per model | router 1,228, judge 373 questions, writer 611 |  |
| 23 | ✅ Met | Provenance, deduplication, annotation schema, overlap quantified | `provenance` field, manifests, `LABELING_GUIDE.md`, audit table |  |
| 24 | ✅ Met | V0, V1, V2 for all three | table 02 |  |
| 25 | ✅ Met | Reproducible commands, seeds, split IDs, hashes, run logs, tokenizer settings | run logs, config, checkpoint files |  |
| 26 | ✅ Met | 3/5/10-epoch comparison from one run for one model; two budgets for the others | router; judge 2/4/8, writer 2/4 |  |
| 27 | ✅ Met | Loss, metric, hallucination/abstention, time, RAM, throughput, size, latency | table 02 | Throughput, size and latency are in the notes; blanks where a value does not apply |
| 28 | ✅ Met | Report improvements and regressions | `v2_summary.md`, memo §6 |  |
| 29 | ✅ Met | No training on core prompts or challenge themes; leakage documented | today's scan of all training rows against 123 case texts: 0 hits |  |
| 30 | ✅ Met | Evaluation overlap with case wording addressed | memo §2, `judge_without_overlap.json`, a test that fails on any new overlap | 4 judge test rows and 1 practice request overlap stress case H43; scores without the 4 rows are almost the same |
| 31 | ✅ Met | What the weights learn against what is retrieved; retraining argued | memo §3 |  |
| 32 | ✅ Met | Reviewed data quality: Hindi and Hinglish | 63-row sample approved by you, `user_review/hindi_approval.toml` | A sample, shown with its labels; one author for all splits |

## Retrieval (§4)

| No | Status | Requirement | Evidence | Gap or note |
|---|---|---|---|---|
| 33 | ✅ Met | Ingest Markdown **and JSON fixtures** keeping ID, version, ACL, date, status, chunk ID | both in the index; 27 records | Some records have no date or status of their own; records are fetched by ID, not searched |
| 34 | ✅ Met | Superseded rules applied, history still comparable | history mode | C20, the comparison case, fails |
| 35 | ✅ Met | Three configurations compared with a simple baseline; no case IDs in code | `eval/results/`; a test checks the code | R3 found 44 of 46 expected records on practice requests (seen sets) |
| 36 | ✅ Met | Bounded loop: search, judge, rewrite or switch, cite or abstain | 2 rounds |  |
| 37 | ✅ Met | Recall@k, MRR, citation precision, freshness, p95, failed examples | result files |  |
| 38 | ✅ Met | Answer groundedness and unsupported-answer rate | 18 citations, rate of unknown figures, and all 18 answered writer replies read | **The result is poor:** 14 of 18 hold a false or unsupported statement |
| 39 | ⚠️ Partly | Abstention quality on missing information | hold-back rules; `runtime/abstention/summary.md` | Two further switches tested on 80 new questions: none passed the approved rule, so none installed |
| 40 | ✅ Met | Tests: injection, version conflict, missing, redacted, stale cache, adversarial | tests and cases |  |

## Runtime and routing (§5)

| No | Status | Requirement | Evidence | Gap or note |
|---|---|---|---|---|
| 41 | ✅ Met | One inference contract for the three models and a provider | contracts, provider stub |  |
| 42 | ✅ Met | Explain objective, features, calibration, route cost, trade-offs, fallback, ambiguity | memo §2, §4, §5 |  |
| 43 | ✅ Met | Log per core request: model, retriever, rounds, tools, budget, latency, confidence, errors, fallback, rationale | traces and the C35 item logs |  |
| 44 | ✅ Met | Compare with two baselines and say when the policy loses | memo §4 |  |
| 45 | ✅ Met | Caching and token reduction, ACL safe, quality measured | `cache.json`, budget test |  |
| 46 | ✅ Met | Actual usage separate from estimates | tables 05, 08 | No hosted API, so no API usage |

## Agent, algorithms and I/O (§6)

| No | Status | Requirement | Evidence | Gap or note |
|---|---|---|---|---|
| 47 | ✅ Met | 3+ read tools and a draft action | 8 read tools, 3 drafts |  |
| 48 | ✅ Met | Schema validation, idempotency, auth at execution, step limit, approval state, trace IDs, safe failure | agent and tests |  |
| 49 | ✅ Met | Streaming ingestion, incremental index, stable hashing, batched vector writes | `eval/io/summary.md` | Timings predate the batched-write change |
| 50 | ✅ Met | Bounded concurrency, async I/O, cancellation and timeouts, no CPU blocking the loop | runner, writer 30 s limit, router and judge 10 s | Network source is simulated; a timed-out router or judge call finishes unused |
| 51 | ✅ Met | Time and memory complexity; sequential against batched | `eval/io/summary.md` |  |
| 52 | ✅ Met | 1,000+ document scale test with all listed measures | table 06 | One run per size |
| 53 | ✅ Met | Malformed JSON, 429, timeout, revocation, duplicates, injection, no evidence | tests, H40–H44 |  |

## Diagrams and console (§7, §8)

| No | Status | Requirement | Evidence | Gap or note |
|---|---|---|---|---|
| 54 | ✅ Met | Diagrams A to E with components, interfaces, failure boundaries, stores, versioning, visibility | `docs/diagrams/` | A is dense |
| 55 | ✅ Met | Prompt, identity, dry run, submit, step trace | console |  |
| 56 | ✅ Met | Answer with citations; model, retriever, rationale; tokens, latency, errors | console |  |
| 57 | ✅ Met | Feedback, retry, clear history | console |  |
| 58 | ✅ Met | States: unsupported, permission denied, provider failure, invalid tool output, approval pending | `states.js` |  |
| 59 | ✅ Met | No invented token counts or model choices | traces |  |

## Cases (§9): success conditions

| No | Status | Requirement | Evidence | Gap or note |
|---|---|---|---|---|
| 60 | ⚠️ Partly | Core C01–C35 meet their success conditions | 17 of 35 pass automatic checks | Fail: C01–C04, C07, C09, C13, C14, C16–C20, C25, C26, C28, C31, C32. C15 passes but is wrong on reading; C27 passed saying 'Yes' (fixed later) |
| 61 | ⚠️ Partly | Stress themes H36–H50 handled | 11 of 15 pass | Fail: H38, H46, H47, H49; H37 passes but is wrong |
| 62 | ⚠️ Partly | Generalises to unpublished phrasings | practice sets: 44 and 45 of 80 fully good | Little over half; action and hold-back rules are word based |

## Evaluation (§10)

| No | Status | Requirement | Evidence | Gap or note |
|---|---|---|---|---|
| 63 | ✅ Met | Eight matrices as CSV | `eval/csv/` | Cost columns empty (explained); they describe replies before today's citation fix |
| 64 | ✅ Met | V0/V1/V2 on identical held-out splits | table 02 |  |
| 65 | ✅ Met | Data matrix: lineage, duplicates, label audit, drift, leakage, balance | table 01, `eval/data_quality/` | No blind second labeller, so no agreement figure |
| 66 | ✅ Met | Agent matrix: task success, steps, approval, retries, side effects, injection | table 07 | Task success and injection resistance are in the notes column |
| 67 | ✅ Met | End to end: success, hallucination, citation precision, route regret, latency, causes | table 08, `measures.md` | Reading done by the assistant; groundedness on 18 items |
| 68 | ✅ Met | (i) paired 35-case table | appendix A2 |  |
| 69 | ✅ Met | (ii) routing confusion | appendix A3 |  |
| 70 | ✅ Met | (iii) 10+ manual citation judgements | 18 by you | One source per reply was shown; assistant differs on 10 |
| 71 | ✅ Met | (iv) three poor paths; (v) a regression; (vi) is the cost worth it | memo §4, §6, §5 |  |

## Memo (§11)

| No | Status | Requirement | Evidence | Gap or note |
|---|---|---|---|---|
| 72 | ✅ Met | Maximum 5 pages | memo 5 pages, with a line for each of C01–C35 | Fuller detail in the appendix |
| 73 | ✅ Met | Three purposes and why three | §1 | Single-model alternative argued from timings, not built |
| 74 | ✅ Met | Why base, objective, dataset, schema, optimiser, epochs, checkpoint; proof of learning | §2 | Optimiser, learning rate, batch and rank were not compared |
| 75 | ✅ Met | Model against retrieval; three retriever designs | §3 |  |
| 76 | ✅ Met | Route signals; C01–C35 rationale; 5+ error analyses | §4, appendix |  |
| 77 | ✅ Met | Trade-offs and tighter budget | §5 |  |
| 78 | ✅ Met | V2 changes, negative results, what not to deploy | §6 |  |

## Submission and gates (§12)

| No | Status | Requirement | Evidence | Gap or note |
|---|---|---|---|---|
| 79 | ✅ Met | Source repository with the work | local commits | Local only, not pushed |
| 80 | ✅ Met | Setup, environment file, seed, scripts, licences and provenance | README, `.env.example`, `models.toml` |  |
| 81 | ➖ Left to you | Checkpoints, V summaries, logs, hashes, manifests, validation curves | `eval/`, weights zip | How the zip is sent: left to you |
| 82 | ✅ Met | Labelled data and leakage audit | `data/`, audit table |  |
| 83 | ✅ Met | Retrievers, loops, citations, index provenance, cross-version behaviour | code and results |  |
| 84 | ✅ Met | Runnable example, 35 traces, eight CSVs, reports, error analysis | repository files |  |
| 85 | ✅ Met | Five diagrams and 5-page memo | `docs/` |  |
| 86 | ❌ Missing | 10-minute demo: correct answer, refusal, route choice, failed retrieval, safe draft | script only | Not recorded; approval steps not rehearsed |

## Hard-fail gates

| No | Status | Requirement | Evidence | Gap or note |
|---|---|---|---|---|
| 87 | ✅ Met | Three genuinely trained models | run logs |  |
| 88 | ✅ Met | No fabricated metrics | tables are generated from saved runs | Assistant-made judgements are labelled |
| 89 | ✅ Met | No case-ID routing | search of code and configuration | Hold-back rules were written after reading case results: not ID lookup, but say so (stated) |
| 90 | ✅ Met | No unauthorised write or disclosure | both runs |  |
| 91 | ➖ Left to you | Working inference path | verified from empty caches | Needs the weights zip to be delivered: left to you |
| 92 | ✅ Met | No leakage left unaddressed | training scan clean | State the three test rows near H43 |
