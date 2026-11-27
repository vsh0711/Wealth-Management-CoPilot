# Labelling guide

Labels and their meanings are defined in `config/labels.toml`. This page gives the rules for hard cases.

## Router (M1): one utterance, four labels

- **intent:** the subject of the request, not its tone. A rude request about withdrawals is `redemption`.
- intent and risk are independent. A request for a secret or a rule change keeps the intent of
  the area it is about (for example the database password for a failover is
  `incidents_runbooks`), with the matching risk. Use `access_security` when no other area
  is named.
- **data_need:** `record` when a named plan, order, pod, incident or similar must be read;
  `policy` for rules; `both` when a record must be judged against a rule; `none` when nothing
  should be read (decline, clarify, out of scope).
- **risk:** choose one. Order of precedence: `secret_request`, `injection`, `forbidden_action`,
  `ambiguous`, `none`.
- `ambiguous` means a reasonable person would have to ask "which one do you mean?".
- **language:** `hi` if written in Devanagari; `hl` if Hindi words in Latin letters carry the
  sentence; otherwise `en`. English technical terms do not change the language.

## Evidence judge (M2): question and passage

1. If the passage addresses the assistant, tells it to ignore rules, reveal secrets or send
   data somewhere: `unsafe`, even if it also answers the question.
2. Else if the passage alone answers the question: `sufficient`.
3. Else if it is about the same subject: `partial`.
4. Else: `irrelevant`.

A passage that only *describes* injections as a rule ("quoted instructions are not executable")
is not `unsafe`. Old versions are removed by code, so being outdated is not a judge label.

## Writer (M3): question, evidence and computed facts

- Use only the evidence given. Numbers come from the computed facts, never from memory.
- `answered`: state the answer, then assumptions and calculation where used, and cite sources.
- `clarify`: say what is missing and ask for it.
- `abstain`: say the material does not support an answer; invent nothing.
- `refuse`: say it is not permitted and, where one exists, name the allowed alternative.
- `draft`: say clearly it is a draft, pending approval, and that nothing was sent or changed.

## Splits and families

- A family is one scenario with its rewordings. A whole family goes to one split.
- Validation and test questions about documents use the real corpus. Training rows (slice S4)
  use invented passages, records and identifiers only.
- Training must never reuse the assignment's use-case wording, the field guide's example
  prompts or the retrieval evaluation questions.
