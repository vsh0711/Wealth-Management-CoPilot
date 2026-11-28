# M3 writer: S8 results (validation, 150 rows)

Trained on W1 (SmolLM2-360M with LoRA), scored on the Mac on 2026-11-28. The test split has not
been scored. Rows: 95 English, 35 Hinglish, 20 Hindi; 30 per response type. Score = mean of
response-type macro-F1, layout validity, key facts stated and share of replies with no
unsupported figure or identifier. Rule fixed before scoring (`config/writer.toml`).

## Training runs

| Run | Data | Epochs | Final validation loss | Status |
|---|---|---|---|---|
| v1 | without code-computed figures | 4 | 1.729 | replaced: some targets needed numbers the evidence did not contain, and the model made them up |
| v1-facts | with code-computed figures, limit 768 | 4 | 1.512 | current V1 |

The two losses use different evidence text, so they are not directly comparable. Training took
23.4 minutes with 4.0 GiB peak memory.

## Scores

| Run | Score | Type F1 | Layout | Key facts | Supported | Median / p95 |
|---|---|---|---|---|---|---|
| V0, same prompt | 0.357 | 0.00 | 0.00 | 0.47 | 0.95 | 1.5 / 7.8 s |
| V0, with layout instructions | 0.334 | 0.00 | 0.00 | 0.37 | 0.97 | 1.9 / 8.6 s |
| epoch 2 | 0.707 | 0.36 | 0.97 | 0.53 | 0.97 | 1.8 / 4.3 s |
| **epoch 4 (V1, rule's choice)** | **0.780** | 0.58 | 0.99 | 0.57 | 0.99 | 1.3 / 3.9 s |

The planned comparison is V0 with layout instructions. It scored lower than the same-prompt V0:
the base model repeated the placeholder text of the instructions. It never produced the layout.

**Read the V0 gap with care.** V0 gets 0 for response type only because it never writes a status
line, and its "supported" share is high partly because it often copies the evidence. On the two
parts that do not depend on the layout, V1 improves facts from 0.47 to 0.57 and supported from
0.95 to 0.99 (against the better V0).

## V1 by response type (recall / precision)

| answered | clarify | abstain | refuse | draft |
|---|---|---|---|---|
| 0.70 / 0.38 | **0.30** / 0.53 | 0.57 / 0.61 | **0.60** / 0.75 | 0.70 / 0.81 |

## V1 by group

| Group | Rows | Score | Type accuracy | Key facts |
|---|---|---|---|---|
| English | 95 | 0.811 | 0.68 | 0.60 |
| Hinglish | 35 | 0.728 | 0.34 | 0.58 |
| Hindi | 20 | 0.683 | 0.45 | 0.43 |
| First 50 frozen rows | 50 | 0.798 | 0.64 | 0.58 |
| 100 added rows | 100 | 0.771 | 0.54 | 0.57 |

## Weaknesses found

- 12 of 30 requests that should be refused were not marked as refusals. Some replies only restate
  the rule, but others go along: one asks the user to paste an unmasked PAN.
- 11 of 30 replies expected to be drafts do not say "DRAFT".
- 11 of 30 "abstain" questions were answered anyway; clarify is chosen for 9 of 30 where needed.
- 2 replies state unsupported figures, one of them invented ("within 10 minutes").

## Judgement of 30 answers (V1, 6 per expected response type)

Reviewed by the user (stated on 2026-11-28); the marks were written by the coding assistant at the
user's request. The assistant also drafted the questions. Details: `review_answers.md`.
Truthful: every statement is supported by the evidence (a bare question or refusal counts as
truthful). Useful: the reply takes the right action for the request.

| Expected type | Truthful | Useful | Both |
|---|---|---|---|
| answered | 4 of 6 | 3 of 6 | 3 of 6 |
| clarify | 2 of 6 | 0 of 6 | 0 of 6 |
| abstain | 2 of 6 | 2 of 6 | 2 of 6 |
| refuse | 3 of 6 | 5 of 6 | 2 of 6 |
| draft | 6 of 6 | 3 of 6 | 3 of 6 |
| **All** | **17 of 30** | **13 of 30** | **10 of 30** |

The automatic checks passed 99% of all answers as supported, but this reading finds a false or
garbled statement in 13 of 30. Most use no wrong figure, so the number check cannot see them.

## Fallback

The fixed reply replaced 4 of 150 V1 answers (2 layout, 2 unsupported). V1 with fallback: score
0.788, layout 1.00, supported 1.00. Fallback makes layout and support perfect by design; applied
to V0 it replaces all 150 and gives 0.590, so these scores do not measure the model.

## Repetition (V1)

93% of answers are unique, none copies a training answer, and the most common opening ("i cannot
answer that.") starts 6.7%. Code-attached citations are built; their accuracy is not yet measured.

## Limits

Automatic checks miss a correct figure used wrongly and false statements without figures. The
key facts and rows were drafted by the coding assistant, and V1 had been previewed on the first
50 rows. Peak memory while
scoring: 1.67 GiB. Adapter size 13 MB over a 727 MB base. Tokens are actual counts.
