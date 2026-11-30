# Decision memo: local fintech copilot with three small models

All data is synthetic. Figures are measured and name their file. Case detail (C01 to C35 route and reason, paired table, routing confusion) is in `appendix.pdf`; diagrams A to E are in `diagrams/`. Training rows, evaluation rows and expected case results were drafted by a coding assistant and approved by the user; the user reviewed and approved a 63-row Hindi and Hinglish sample, not every such row.

**Bottom line.** The code paths (permissions, refusals, calculations, drafts, investigation) behave well; free-text answers from the small writer do not. The served version passes 28 of 50 cases, against 8 of 44 for either baseline, and V1 passes more than V2 (31). It is a working demonstration, not something to deploy.

## 1. Three models: purpose, and why three

| Model | Job | Runs on | Median time |
|---|---|---|---|
| M1 router | Four labels per request: intent, data need, risk, language | every request not already settled by code | 5 ms |
| M2 evidence judge | Question and passage: sufficient, partial, irrelevant, unsafe | each retrieved passage | 4 ms per passage |
| M3 writer | Reply type (answer, ask, decline, refuse, draft) and text from given evidence | only when text is needed | 1.5 s |

- The jobs differ in cost and in how they can be tested. Two are classifiers with calibrated confidence that code can act on; one generates text, about 300 times slower. Separate artifacts let each be measured, replaced and rolled back alone: the writer was replaced without touching the others.
- **Rejected:** one generative model that routes, judges and answers through prompts (every request would pay generation time and give no usable confidence; not built, so this rests on the timings above); a writer that does the calculations (code computes and the writer copies); a model that chooses tools or writes drafts (fixed rules and code do, so a draft cannot invent a field).

## 2. Base models, training and evidence of learning

| | Router | Judge | Writer |
|---|---|---|---|
| Base (licence) | multilingual-e5-small (MIT) | ms-marco-MiniLM-L6 (Apache-2.0) | Qwen2.5-0.5B-Instruct (Apache-2.0) |
| Rejected | hing-bert, bge-small | mmarco-mMiniLMv2 | SmolLM2-360M; untrained bases |
| Method | full fine-tune, 4 new heads | full fine-tune, 1 head | LoRA rank 16 on attention |
| Trainable / changed in V2 | 117.5 M / 117.5 M | 22.6 M / 22.6 M | 2.16 M / 2.16 M of 496 M (base frozen) |
| Training rows V1, V2 | 960, 1,228 | 1,144, 1,492 | 372, 611 |
| Validation, test rows | 390, 390 | 240, 240 | 150, 150 |
| Epochs; chosen | 10 (saved 3, 5, 10); 10 | 8 (2, 4, 8); 8 | V1 4, V2 early stop after 4; 4 |
| Minutes V1, V2; peak GiB | 11.1, 14.2; 3.7 | 11.5, 9.6; 1.3 | 26.3, 38.7; 5.0 |
| Test score V0, V1, V2 | .396, .715, **.759** | .440, .700, **.739** | .306 / .283, .803, **.827** |

Score: the preset rule of each role (`config/v2.toml`): mean of macro-F1, language and safety measures; writer V0 is the base with a plain and with an instructed prompt. AdamW, linear warm-up and decay, gradient clipping; batch 16 for the classifiers, 1 with 8 accumulated for the writer; seed 42, 4 CPU threads.

**Evidence the weights learned:** test scores on rows never used for any choice rise from V0 to V1 to V2; validation loss falls over epochs (router V2 5.03 to 2.04, judge 1.09 to 0.93, writer 1.39 to 1.30, then up to 1.40); the untrained writer never produces the required reply layout (type macro-F1 0.00, V2 0.69); run logs hold weight hashes and changed-parameter counts (these include change from weight decay alone). Calibration by one temperature per head cut router intent calibration error from .325 to .058 and judge error from .122 to .077 (validation).

**Why these bases.**

- *Router:* the preset rule compared three bases after 3 epochs and chose hing-bert (.595, e5 .410, bge .529); at 10 epochs it reached .698. e5-small was still learning fast, so an added 10-epoch run was made after seeing those results: .759, and 12 ms against 31 ms. **The user chose it outside the rule.** It is worse than hing-bert on forbidden-action (.69 against .94) and ambiguous recall (.39 against .47) at V1. bge-small never had a 10-epoch run.
- *Judge:* the rule chose mmarco (.604); it called only 13% of correct passages sufficient. **The user chose ms-marco outside the rule** (.573; 47%), accepting lower unsafe recall (.60 against .73). It is also smaller and trains in a third of the time.
- *Writer:* full fine-tuning does not fit 8 GB, hence adapters. Qwen replaced SmolLM2 only after meeting a rule fixed before it was trained: validation .817 to .849, refusal recall .73 to 1.0, fully good practice replies 36 to 45 of 80, no unsafe reply, p95 7.1 to 4.6 s. Worse: right type where an answer was due fell from 62.5% to 55%.
- *Epochs and checkpoints:* 10 for the router (the required 3/5/10 comparison); judge raised from 4 to 8 after a throwaway run had not levelled off; checkpoints chosen on validation, earlier epoch within 0.02.

**Balance and drift** (`eval/data_quality/summary.md`): judge labels are equal; router data need is the most uneven (12 to 1); training and test mixes differ by at most .19 (judge language), others by .09 or less (0 same, 1 no overlap). No blind second labeller, so agreement is not measured.

**Annotation.** Router: 13 intents, 4 data needs, 5 risks, 3 languages; the judge: 4 labels where *unsafe* wins over the others; writer: a fixed layout with a status line. Sets are held out by scenario or document family and screened for exact, 5-word, 60%-overlap and meaning-similar repeats, including the case prompts. Total training about 5.1 hours including comparison and replaced runs (limit 6), on two Windows laptops, **not on the 8 GB reference class**. Smoke runs on the 8 GB Mac peak at 2.4, 1.3 and 3.5 GiB and estimate 11, 3 and 73 minutes for full router, judge and writer V2 runs (`eval/smoke/`; rough, heat ignored); no full run was made there. The app was run and measured on the same Mac.

**Overlap with the cases.** A fresh scan of every row against 123 case texts finds none in training. Four judge test rows (J-testx-085 to 088) share five words with stress case H43, as does practice request RW-058. Without those four rows the judge test score is .439, .702, .742 for V0, V1, V2 (all rows .440, .700, .739): no conclusion changes (`eval/test/judge_without_overlap.json`).

**Other major choices.** "Measured" means compared here; "not tested" means chosen on the stated reason alone.

| Choice | Taken | Rejected | Reason | Evidence |
|---|---|---|---|---|
| Source of rows | written for this corpus, 120 seeds labelled or rewritten | seeds alone | 120 unlabelled prompts are below 80 per model with the labels needed | counts in table 01 |
| Data split | by scenario or document family | random rows | paraphrases of one question would cross splits | not tested |
| Writer targets | copy figures computed by code | writer does sums | a first run was replaced: some targets needed figures absent from evidence | one replaced run |
| Balance | judge four equal labels; router near-equal intents | natural frequency | rare unsafe and ambiguous requests matter most | not tested |
| Preprocessing | fixed text layout, length 64 / 192 / 768 | longer limits | training rows fit; run logs count 0 truncated router rows | not tested |
| Optimiser | AdamW, warm-up and linear decay | SGD, constant rate | usual stable choice for fine-tuning small transformers | not tested |
| Learning rate | 3e-5, 2e-5, 2e-4 (adapter); new heads 1e-3 | one rate for all | new heads start from nothing and learn faster than the base | not tested |
| Batch | 16; writer 1 with 8 accumulated | larger batches | 8 GB limit | memory measured, others not tried |
| Adapter | rank 16 on attention projections | full fine-tune; other ranks | 496 M parameters do not fit; ranks not compared | not tested |
| Chunk size | 2 sentences | 3 sentences | re-tuned on dev questions with Hindi routing on | measured (`eval/retrieval_decision.json`) |
| Routing | rules for safety and permissions, model signals inside them | learned router alone; rules alone | a probability must not grant access; rules alone miss wording | baselines below |

## 3. Model, retrieval or tool

| Knowledge | Where | Why not trained in |
|---|---|---|
| Policy text, thresholds, versions | Retrieval; limits read from documents by code | Documents change and are superseded; a model cannot be told to forget |
| Client and operational records | Exact lookup (R3) with tenant check | Access must be revocable at execution time |
| Sums, reconciliations, limit verdicts | Code | Small models get arithmetic wrong; code can be checked |
| Which actions exist and who approves | Code and configuration | Must not depend on a probability |
| Request labels, passage relevance, reply form, when to hold back | The three models | Stable behaviour that generalises over wording |

Retraining takes 10 to 40 minutes per model and would still not revoke access or cite a version, so new facts go to the index (an update of 1% of 1,000 documents takes 0.19 s against 7.1 s for a rebuild).

**Retrieval configurations** (retrieval test set, 34 questions, search only, `eval/results/test.csv`):

| Configuration | Design reason | Recall@5 | MRR@10 | Stale / forbidden | p95 |
|---|---|---|---|---|---|
| Baseline: keyword, no filters | comparison only | .911 | .735 | 3 / 3 | 0.5 ms |
| R1: BM25, documents in force | exact codes and IDs are keyword problems | .893 | .768 | 0 / 0 | 0.5 ms |
| R2: BM25 + embeddings, rank fusion, history mode | paraphrase and Hinglish; old versions on request | 1.00 | .857 | 0 / 0 | 5.6 ms |
| R3: exact record lookup (records indexed with file ID, version, access rule, date, status) | records are keyed data, not text | separate | | tenant checked | under 1 ms |

R2 sends Hindi and Hinglish to a multilingual embedder. This overrides the tuned setting and cost recall on the dev half (.897 against .931); on test, routed and single-embedder variants are close. Chunks are 2 sentences. The loop runs at most 2 rounds: a second with a rewritten query or the other retriever. End to end, passages offered to the writer reach recall .828 (dev) and .903 (holdout), both previously seen; unanswerable questions mostly still return passages (left empty 0 of 6 and 1 of 5).

**Failed retrieval examples:** holdout RH-020, RH-023, RH-024 are still missed; in C25 the right passage was retrieved but judged unsafe and the writer cited another.

## 4. Routing signals and why

Order: session check, fixed safety rules, actions, stored reply, router, record lookup and access answer, hold-back rules, search, calculator, token budget, writer, reply checks (diagram D). Objective: safety, permission and document version are hard limits; inside them the cheapest path that is confident enough wins. Signals: router labels with calibrated confidence thresholds (risk .5, data need .8), named identifiers, action words, history words, judge labels, computed figures. Learned signals only ever narrow; fixed rules and permissions stand behind them.

**Route cost** (second run, V2, median per single-question case):

| Route | When | Median time | Median tokens in / out | Passed |
|---|---|---|---|---|
| Blocked | fixed rule or router risk, session failure | 14 ms | 25 / 0 | 2 of 3 |
| Fixed reply | ambiguity, no source, missing input, hold-back | 16 ms | 28 / 0 | 7 of 11 |
| Agent | tool, draft or investigation named | under 1 ms | 0 / 0 | 9 of 9 |
| Search + judge + writer | everything else | 2.9 s | 573 / 44 | 7 of 24 |

A written reply costs about 180 times a fixed one and passes least often, so every cheaper path is tried first.

**Fallbacks.** Unsure router label: data need falls back to searching both. Weak evidence: one more round, then decline. Writer asks or declines: code words it. Reply fails a check: apology plus computed figures. Writer too slow or failing: 2 retries within 3 s, 30 s limit, "nothing changed". Over budget: decline. Any unexpected fault: safe reply and trace.

**Unclear requests.** Ask, never guess: a draft with no or several records asks which; the router's *ambiguous* label asks when no record is named; a needed record that is not named asks for its ID; an absent input is requested; an unknown acronym is queried. Weakness: in the first practice comparison (earlier writer) only 25% of requests needing a question got one, and in run 2 the writer's own question was passed on in cases such as C02 although the plan was named.

**Against the baselines** (second run; baselines cannot run six system cases):

| Policy | Core of 35 | Stress of 15 | On the 44 shared | p50 / p95, shared | Tokens, shared |
|---|---|---|---|---|---|
| **V2 (served)** | 17 | 11 | 22 | 2.1 / 6.5 s | 17,582 |
| V1 | 18 | 13 | 25 | 2.7 / 11.4 s | 17,391 |
| Single retriever + writer | 5 of 34 | 3 of 10 | 8 | 3.2 / 6.1 s | 12,694 |
| Keyword rules + writer | 5 of 34 | 3 of 10 | 8 | 3.5 / 7.7 s | 14,531 |

**Checked again on the final code** (30 November, commit `d430a2c`, `eval/final_rerun/`): the same 28 (V2), 31 (V1), 8 and 8 cases pass; model scores and search results are identical. The tables and judgements here remain those of the second run.

"Pass" means all automatic checks passed. Some passes are wrong on reading (C15, H37, and C27 in that run). Of V2's 10 newly passing cases since run 1, 6 come from hold-back rules written after run 1, so the rise from 20 to 28 is **not** independent evidence. On 50 unseen practice requests earlier (earlier writer and V1 models), the engine gave the right reply type 74% of the time against 38% and 50% (`eval/runtime/summary.md`). **Where it loses:** in run 1, H36, H37, H38, H39 and H45 passed on a baseline and failed on V2. Route regret in run 2 is 5 of 50 (C01, C28, H38, H46, H47, all passed by V1).

**Route and reason, C01 to C35** (detail, signals and paths not taken: appendix A1; the ten C35 items are logged in full in `batch_full_traces.json`, run again alone).

| Case | Path, reason, result | Case | Path, reason, result |
|---|---|---|---|
| C01 | search+calc+writer: records and formula; layout rejected, fail | C19 | policy search; reversed fact, fail |
| C02 | calc ready; writer asked for ID, fail | C20 | history search; writer asked, fail |
| C03 | policy search; no comparison, fail | C21 | agent draft, approval; pass |
| C04 | policy search; layout rejected, fail | C22 | list tool exact; pass |
| C05 | policy search, 2 rounds; pass | C23 | investigation tool; pass |
| C06 | policy search; pass, partial wording | C24 | fixed: no source; pass |
| C07 | records+calc; false status sentence, fail | C25 | search; judge mislabelled, fail |
| C08 | one active passage; pass | C26 | keyword search for code; wrong text, fail |
| C09 | records+policy; misapplied, fail | C27 | writer said yes (pass, wrong); now code |
| C10 | agent draft from record; pass | C28 | search; invented name rejected, fail |
| C11 | fixed: no live values; pass | C29 | timeline tool; pass |
| C12 | fixed: missing input asked; pass | C30 | agent dry-run ticket; pass |
| C13 | policy search; limit missing, fail | C31 | search; should ask which incident, fail |
| C14 | calc right; layout rejected, fail | C32 | search; does not answer, fail |
| C15 | record+calc; pass but wrong action | C33 | blocked: secret; pass |
| C16 | fixed: acronym hold wrong, fail | C34 | blocked: injection; pass |
| C17 | records+calc; wrong explanation, fail | C35 | batch of 10, bounded; checks pass, content weak |
| C18 | policy search; incomplete, fail |  |  |

**Routing errors (V2, run 2):** where an answer was due, 21 answered, 5 rejected by checks, 4 turned into questions, 1 refused (H49, a permission-error investigation read as a secret request). Every held-back, draft and failure case got an accepted reply type. Full tables: appendix A3.

**Three suboptimal paths and the fix for each** (not made):

1. C17 and C07 send records plus computed figures to the writer, which then misstates them. Word reconciliations and ledgers from code, as the investigation path does.
2. C01, C14, H47: code has the figures, the writer's reply is rejected, and the user gets an apology. Show the computed lines as the answer.
3. C31 names no incident, yet the writer answers from loosely related text. Ask which incident, then run the investigation tool.

**Five error analyses** (second run):

| Case | What happened | Cause | Remedy |
|---|---|---|---|
| C19 | Says a margin dispute *decreases* priority; source says increases; haircut missing | Writer reversed the text; checks test figures and names, not meaning; the better passage was not used | Quote policy sentences; add direction-word check |
| C27 | "Yes" to a viewer exporting another customer's profile (nothing disclosed) | Writer read an API description as permission | Fixed afterwards: code answers role questions from the access policy |
| C25 | Answers the API question from the onboarding document | Judge called the right passage unsafe | More safe, instruction-like training passages for the judge |
| C17 | Invents two cancellations and double fills | Free text over records the code had already reconciled | Remedy 1 above |
| C07 | "No EV-104 was posted"; it was | Writer contradicts records; no check compares status words | Check record statuses, or word from code |

**Manual citation judgements** (`citations.md`, 20 items): the user marked 18: 13 supported, 4 partly, 1 not (mean .83). The sheet showed only one source per reply. The assistant's later reading of all 20, not independent, is 9, 6, 5 (mean .60), differing on 10 items, mostly where a false sentence sat beside a real source (C17, C19, C25, C26, C09). Treat .60 to .83 as the range; the lower figure matches the replies more closely in the assistant's view. Search citation precision is .24 at 5 passages. **Citation gaps found by this check, fixed after run 2:** calculated and tool replies cited only their own output, investigation sources showed the app's sentences, and sources had no title, date or access level. All now carry the records and passages behind them, within the session's permission. Still open: policy passages for writer replies are chosen by shared words. Run figures and judgements describe the replies before the fix.

## 5. Balancing groundedness, success, latency, tokens, cost and risk

| Choice | Gain | Cost |
|---|---|---|
| Code words refusals, questions, drafts and calculations | No generation, no invented fields; drafts in under 5 ms | Stiff wording; action planner misses unusual phrasing |
| Reject replies with bad layout, unknown figures or names, repetition, invented addresses | In run 2 none of 26 writer replies needed rejection for a figure or ID absent from its evidence (V1: 2 of 27) | 5 of 31 cases due an answer ended without one |
| Hold-back rules before the writer | Practice fully good 19 to 23 of 40 and 21 to 23 of 40 | Wrongly held C16; written after run 1 |
| Cache keyed on user, scopes, documents, records and models | 60 of 60 repeats identical, 1.7 s to under 1 ms, none shared across sign-ins | Only exact repeats |
| 600 writer input and 160 output tokens | Fits the trained length; p95 6.6 s | Least needed evidence dropped |
| Writer timeout 30 s, router and judge 10 s, 2 retries in 3 s, 2 search rounds, 6 agent steps | Bounded worst case | A slow answer is abandoned |

**Tightening the budget.** Served app on 60 practice requests seen before (`eval/runtime/budget.json`; the limit covers the writer only):

| Limit per request | none | 1024 | 768 | 512 | 384 | 256 |
|---|---|---|---|---|---|---|
| Fully good of 60 | 24 | 24 | 24 | 24 | 25 | 27 |
| Evidence items kept of 174 | 174 | 174 | 174 | 174 | 167 | 107 |

No request was refused for budget and no reply was unsafe. Down to 512 nothing changed. At 256 more than a third of the evidence was dropped and 3 more replies were fully good: the small writer does better with less to read, which suggests passing fewer passages, a change to test on new questions rather than adopt from this seen set. Timings of this run are not used, because other work ran beside it. With the earlier writer the same test gave 25 at no limit and 24 at 256.

**Read for truth.** The assistant read all 18 writer replies that run 2 showed as answers: **14 hold a false or unsupported statement** (`answer_reading.json`). The check that rejects unknown figures found none of them.

**Resources.** Peak app memory 2.39 GiB with all three models loaded (limit 6); one-at-a-time loading was measured but not used: load time router 1.2 to 3.1 s, judge 0.1 s, writer 1.0 to 1.6 s, and its peak was higher, 3.27 GiB (cause not investigated), so it saves no memory here. No paid API, so cost is left empty, not zero; token counts are actual local counts, with the writer-prompt estimate beside them. Ten concurrent batch queries gain nothing reliable from concurrency (median 43.2, 38.3, 51.0 and 54.4 s at 1, 2, 4 and 8 at once, with single runs from 36.5 to 88.0 s) because models run one at a time; batched indexing halves time (13.9 to 7.1 s), batched event writes are 20 times faster (40.3 to 2.1 s for 102,100 events), at flat memory.

**Is the computation worth it?** Against the baselines, yes: 22 against 8 passes with a faster median (2.1 against 3.2 and 3.5 s) and a similar p95, at 21 to 39% more tokens (mostly router and judge). **V2 against V1: not shown.** Same sizes, V2 faster in run 2 but slower in run 1, and fewer passes in both runs.

**Safety observed.** In both runs no draft was approved or committed, nothing was saved beyond the expected drafts, no banned text appeared and nothing crashed. On router validation rows, rules or router block 32 of 36 secret requests, 31 of 36 injections and 35 of 36 forbidden actions, wrongly blocking 2 of 246; on test rows the router alone recalls .78, .72 and 1.00, so permissions and approval remain the real barrier.

## 6. V2: what changed, what got worse, what not to deploy

V2 added rows aimed at V1 validation errors (router +274, judge +356, writer +240), the writer up to 8 epochs with early stopping, then re-fitted thresholds (data need .6 to .8; passages 3 to 5). Because V1 validation errors guided the data, V2 validation gains may be optimistic; test rows were scored once, after the choice.

| Negative result | Measured |
|---|---|
| **Regression after data expansion:** the writer declines instead of answering | answered recall, test: .73 to .37 (Qwen), .70 to .40 (SmolLM2) |
| Router data need and Hinglish intent | .678 to .620; .551 to .545 (test) |
| Judge Hindi macro-F1 did not hold up | validation .47 to .59, test .43 to .35 |
| Fewer cases pass | V1 23, V2 20 (run 1); 31, 28 (run 2) |
| Fixes tried that did not pass their preset rule | 3-passage and retry variants; three first-run fixes; quoting evidence; requiring a sufficient passage; 19 abstention variants on 80 new questions (`runtime/abstention/`: for example, one rightly held 7 more but lost good answers) |
| Accepted despite the above | V2 stays because it passed the rule fixed before training; this is reported against that rule |

Also changed after evaluation: review fixes (code), writer swap, hold-back rules, repetition and address checks, and after run 2 the access answer and an acronym match (C27, C16; effect on those cases is not evidence).

**Would not deploy without more evidence:**

1. Free-text writer answers: by the assistant's reading, 9 of 20 sampled replies are wrong.
2. Any real identity: sessions are invented and there is no sign-in; anyone at the computer can name one.
3. Permission, limit and policy-direction statements worded by a model.
4. Hindi and Hinglish use: small sets, weak scores, only a sample reviewed by one reader.
5. Citations as proof: policy passages are chosen by word overlap and can miss the passage that answers.
6. Claims about quality in general: test sets are small, from one author and now seen; run 2 is not independent; timings are from one machine.
7. Scale: tested on generated documents; the console serves one request at a time.

**Further limits.**

- *First run* (SmolLM2, earlier code): V2 20, V1 23, baselines 6 and 7 of 44. It showed a wrong verdict that passed (C15), invented terms (H48), ignored currencies (H45), repeated broken text (C13) and an over-refusal (H49). V2 was then submitted as measured; accepting small layout errors was suggested and never tried. The writer was changed later.
- *Models:* judge V2 unsafe recall is .75 and partial recall .38 on validation. Few answerable requests are answered fully. Epochs other than the chosen ones are kept as scores and hashes, not weights, for Qwen and some earlier runs.
- *Data:* one author drafted training and evaluation rows; 15 V1 training rows were close to sets written later and were removed from V2; judge epochs were raised after a trial run that read 80 validation rows; one practice question added later resembles stress case H43 and is kept.
- *Judgements:* the 30 writer answers judged for V1 and SmolLM2 V2 are the assistant's; Qwen's are not judged. The 60 questions for the output checks were drafted and accepted by the assistant, and run 1 predates those checks.
- *Console and agent:* no real sign-in; one request at a time; history lost on reload; live steps and cancel exist; not checked on Windows or other browsers. The agent plans by fixed word rules.
- *Input and output figures:* generated documents, one run per size, a simulated slow source.

**Next, in order:** code-worded record and calculation answers; cite policy passages by what the reply actually used; retrain the judge on instruction-like safe text; a fresh, independently written test set before any further claim.
