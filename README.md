# Copilot

Local, CPU-only fintech operations copilot. All data is synthetic.

Status: complete (S0 to S15). Three small models (router, evidence judge, writer) were trained
as V1 and V2 and V2 is served. The writer is Qwen2.5-0.5B since 29 November, when it met a rule
fixed beforehand against SmolLM2-360M (`eval/writer_swap/summary.md`). The first run of the 50
cases used SmolLM2: V2 passed 20 and V1 23 (`eval/cases/report.md`); a second run with Qwen and
the later fixes passed 28 (V2) and 31 (V1); see `eval/cases/second_run/report.md` for why that is
not an independent score. Known defects: `eval/code_review.md` and
`eval/user_review/cross_check.md`.

## Deliverables

| Item | Where |
|---|---|
| Decision memo (5 pages) and case appendix | `docs/memo.pdf`, `docs/appendix.pdf` |
| Diagrams A to E | `docs/diagrams/` |
| Demo script (10 minutes) | `docs/demo_script.md` |
| Eight result tables | `eval/csv/` (second run), `eval/csv/first_run/` |
| 35 core and 15 stress traces | `eval/cases/second_run/traces_*.jsonl` |
| Trained weights | separate zip, see below |

Rebuild the documents (needs an installed Chrome for the PDF):

```bash
uv run python docs/build/diagrams.py
```

```bash
uv run python docs/build/appendix.py
```

```bash
uv run python docs/build/pdf.py
```

No account, API key or secret is needed: everything runs on this computer. `.env.example` records
this; the application reads no environment variables.

## Reproduce in four steps

Run from the project folder. Everything is CPU only. Install `uv` first
(https://docs.astral.sh/uv/getting-started/installation/).

### 1. Set up

```bash
uv sync --locked
```

Download the two embedders and the three base models the app uses, at the pinned revisions
(about 1.6 GB, from Hugging Face; licences are in `config/models.toml`: MIT, Apache-2.0):

```bash
uv run python -m copilot.model_files --role embedder
```

```bash
uv run python -m copilot.model_files --model e5-small
```

```bash
uv run python -m copilot.model_files --model msmarco-minilm
```

```bash
uv run python -m copilot.model_files --model qwen2.5-0.5b
```

Only to repeat the base-model comparisons, `--role router`, `--role judge` and `--role writer`
also fetch the rejected candidates (about 1.7 GB more).

Trained checkpoints are not in the repository. Put `copilot_weights.zip` (about 1.2 GB, the V1
and V2 checkpoints of the three served models with their run logs) in the project folder, unpack
it there and check it against the run logs:

```bash
unzip copilot_weights.zip
```

```bash
uv run python -m copilot.weights --check
```

### 2. Smoke test

```bash
uv run python -m copilot.smoke
```

```bash
uv run python -m copilot.retrieval.index
```

```bash
uv run python -m copilot.engine.build --session S-ADV "What is the redemption cutoff?"
```

Then the console:

```bash
uv run python -m copilot.console
```

### 3. Train or retrain the three models

A smoke run of each proves the pipeline and estimates the time:

```bash
uv run python -m copilot.training.run --role router --smoke
```

```bash
uv run python -m copilot.training.run --role judge --smoke
```

```bash
uv run python -m copilot.training.run --role writer --smoke
```

A full run of each role uses a new run ID (about 15, 10 and 40 minutes on the training laptops;
smoke runs on an 8 GB Mac estimate 11, 3 and 73 minutes, `eval/smoke/`). Details are under Training and V2 expansion below.

```bash
uv run python -m copilot.training.run --role router --run-id mine
```

```bash
uv run python -m copilot.training.run --role judge --run-id mine
```

```bash
uv run python -m copilot.training.run --role writer --run-id mine
```

### 4. Full 35-case evaluation (and 15 stress cases)

About 40 minutes or less; give a new folder, since a finished run is never overwritten:

```bash
uv run python -m copilot.cases.run --out eval/cases/rerun
```

```bash
uv run python -m copilot.cases.tables --cases eval/cases/rerun/results.json --out reports/csv
```

## Retrieval

The index also holds the JSON fixtures as records, each with its file ID and version, access rule,
date, status and chunk ID. Policy search does not read them; records are fetched by exact ID.

Download the two frozen embedding models once (about 585 MB, from Hugging Face), then build the index:

```bash
uv run python -m copilot.model_files --role embedder
```

```bash
uv run python -m copilot.retrieval.index
```

Measure speed and memory:

```bash
uv run python -m copilot.retrieval.benchmark
```

Choose settings on the dev half. The selection rule is written in `tune.py`; the command reports its choice and you put it in `config/retrieval.toml`:

```bash
uv run python -m copilot.retrieval.tune
```

Score a question set (`dev`, `test` or `holdout`). A set runs only when its file is marked approved:

```bash
uv run python -m copilot.retrieval.evaluate --split test
```

Results and lists of failed retrievals are written to `eval/results/`.

To move the models to another machine, copy the `models/` folder; their hashes are checked on load.

## Set up (macOS and Windows)

1. Install `uv`: https://docs.astral.sh/uv/getting-started/installation/
2. From this folder, run:

```bash
uv sync --locked
```

3. Check the machine:

```bash
uv run python -m copilot.smoke --out reports/env.json
```

4. Run the tests:

```bash
uv run pytest
```

Step 2 needs internet the first time. It downloads Python 3.12 (if absent) and the packages.

## Copying to another machine by USB

Copy this folder into a short path outside OneDrive on the other machine.

- Leave out `.venv`, which only works on the machine that made it.
- Also leave out `.pytest_cache`, `__pycache__` and `reports`.
- Then follow the setup steps above on that machine.

Model files are never committed; copy the `models/` folder separately.

## Validation and test sets

Source rows are in `data/heldout/source/`, labels in `config/labels.toml`, rules in
`data/LABELING_GUIDE.md`. Build and check them (needs the embedding models):

```bash
uv run python -m copilot.datasets.build
```

After a person has approved the rows, add `--freeze`. To confirm nothing changed:

```bash
uv run python -m copilot.datasets.build --verify
```

Extra router rows (260 validation and 260 test, twice the frozen set in every label combination)
are kept apart in `data/heldout/extra/`, so the frozen files never change. Training adds the
extra validation rows only once they are frozen, which needs
`data/heldout/extra/review.toml`, and never reads test rows:

```bash
uv run python -m copilot.datasets.extra
```

Writer evidence includes figures worked out by code (`copilot/domain/facts.py`); the model copies
them and does not calculate. The build fails if a target uses a number it is not shown.

## Training sets

Source rows are in `data/train/source/`. Build and check the router or judge set:

```bash
uv run python -m copilot.datasets.train --model router
```

```bash
uv run python -m copilot.datasets.train --model judge
```

```bash
uv run python -m copilot.datasets.train --model writer
```

Removed rows and the reasons are listed in `data/train/<model>_dropped.json`. The data audit is
`data/train/01_data_audit.csv`. A set is marked approved only when `<model>_review.toml` exists.

## Training

The base models the app uses are downloaded in step 1 above. Each command below instead
fetches every candidate compared for a role (about 3.3 GB in all with the embedders; or copy
`models/` by USB):

```bash
uv run python -m copilot.model_files --role router
```

```bash
uv run python -m copilot.model_files --role judge
```

```bash
uv run python -m copilot.model_files --role writer
```

A smoke run trains one epoch on a few rows. It proves the pipeline and estimates the full time:

```bash
uv run python -m copilot.training.run --role router --smoke
```

A real run, and how to continue one that stopped:

```bash
uv run python -m copilot.training.run --role router --run-id v1
```

```bash
uv run python -m copilot.training.run --role router --run-id v1 --resume
```

Use `--role judge` or `--role writer` for the others, and `--model <name>` for another registered
candidate. Output goes to `artifacts/runs/<model>/<run id>/`: `run.json` (data and file hashes,
settings, seed, time, peak RAM, changed weights), `history.csv`, `loss.png` and the checkpoints.
Training refuses unapproved or altered data, never reads the test split, and stops above the RAM
limit. `run.json` also holds a code fingerprint, so a run can be traced on a copy without Git.
"Changed weights" includes changes made by weight decay. Smoke time estimates are rough:
they come from a few rows and ignore slowdown from heat. A full router checkpoint is about
0.5 GB, so watch the 10 GB disk budget.

## Router (M1)

Compare the three candidate base models, train the winner and choose V1. One command; it can be
run again after a stop and skips finished steps:

```bash
uv run python -m copilot.router.pipeline
```

It writes `artifacts/router_results/`: the scores, `s6_results.zip` and the chosen checkpoint.
The rule is fixed in `config/router.toml`; the comparison budget is `[compare]` in
`config/training.toml`. Only validation rows are scored. Losing candidates keep their logs and
file hashes but not their weights.

## Evidence judge (M2)

Extra judge validation and test rows (80 questions, twice the frozen sets, documents kept on
their side) are in `data/heldout/extra_judge/`; freeze them after review:

```bash
uv run python -m copilot.datasets.judge_extra
```

Train both candidates for the full budget, score the untrained bases (V0) and choose V1:

```bash
uv run python -m copilot.judge.pipeline
```

It writes `artifacts/judge_results/`. The rule is in `config/judge.toml`. Results are in
`eval/judge/`; V1 was chosen by hand, outside the rule (`eval/judge/decision.json`). Fixed rules for
hostile passages are in `config/safety.toml`; they are a weak second layer beside the judge.

## Writer (M3)

Extra validation and test rows (100 each, with Hinglish and Hindi), key facts for the earlier
rows and a draft of 100 Hindi and Hinglish training rows are checked and frozen after review:

```bash
uv run python -m copilot.datasets.writer_extra
```

Score the untrained base (V0) and every saved checkpoint, then choose V1. Nothing is trained:

```bash
uv run python -m copilot.writer.pipeline --run-id v1-facts
```

It writes `eval/writer/`, including 30 answers for a person to judge. Code attaches citations
and replaces badly formed or unsupported answers with a fixed reply; scores are reported with
and without that fallback. The rule is in `config/writer.toml`.

## Decision engine

Build the search index once, then ask one question (local only; models must be present):

```bash
uv run python -m copilot.retrieval.index
```

```bash
uv run python -m copilot.engine.build --session S-ADV "What is the redemption cutoff?"
```

Practice requests in `data/runtime_dev/` fit the thresholds and compare the engine with two
baselines, after review:

```bash
uv run python -m copilot.engine.devset
```

```bash
uv run python -m copilot.engine.evaluate
```

Every request is traced to `artifacts/traces/`. Results are in `eval/runtime/`.

Fixes for weak answering (`config/answering.toml`) are compared on a second practice set,
after review:

```bash
uv run python -m copilot.engine.devset --folder data/runtime_dev2
```

```bash
uv run python -m copilot.engine.answering
```

## V2 expansion

Drafted rows are in `data/train/v2_draft/`. Check them in a scratch copy (nothing changes):

```bash
uv run python -m copilot.datasets.v2 --check
```

After approval (`data/train/v2_draft/approval.toml`), `--apply` keeps the V1 training files in
`data/train/v1/` and rebuilds the training sets (changes: `data/train/v2_changes.json`).

Train V2, score each saved epoch and apply the rules in `config/v2.toml`:

```bash
uv run python -m copilot.v2_run --role router judge writer
```

V2 replaced V1 for all three roles; results and regressions are in `eval/v2_summary.md`, and the
error study behind V2 in `eval/s9_error_study.md`.

Class balance, drift and the label review (`eval/data_quality/`):

```bash
uv run python -m copilot.data_quality
```

The data audit table (`data/train/01_data_audit.csv`) is rewritten and checked with:

```bash
uv run python -m copilot.data_audit
```

Test rows are scored once, for V0, V1 and V2 (saved results are never replaced):

```bash
uv run python -m copilot.heldout_scores
```

## Agent and approvals

A draft request for a halt alert, incident ticket or complaint reply is built by code from
records and waits for approval. Nothing is sent or executed.

```bash
uv run python -m copilot.engine.build --session S-ADV --save "Create a ticket draft for INC-P09"
```

```bash
uv run python -m copilot.agent list --session S-SRE
```

Then `show`, `approve`, `deny` or `commit` with a trace ID and `--session` (S-RISK, S-SRE or
S-COMP-T02). Every command needs a session and shows only what it may read. A session that
asked for a draft cannot decide on it, and a draft is blocked if its records changed. An alert
needs `--set trigger_id=TRG-1` and `--set triggered_at_utc=2026-11-27T09:30:00Z`. The store is
`artifacts/agent/actions.sqlite`.

## Console

A local web page for asking questions, reading how each was decided, and handling drafts. It
needs the models and the search index, and listens on this computer only:

```bash
uv run python -m copilot.console
```

Open the address it prints (default http://127.0.0.1:8765). Sign-ins are invented test sessions.
Dry run is on by default and shows drafts without saving them; turn it off to send a draft to the
approval desk. From the command line, `copilot.engine.build --save` does the same.

The built page is included, so Node is not needed to run it. After changing `console-ui/`, rebuild
it (Node 24 was used):

```bash
npm --prefix console-ui ci
```

```bash
npm --prefix console-ui run build
```

To work on the page with live reload, start the console in one terminal and the development
server in another, then open http://localhost:5173 (it forwards `/api` to the console):

```bash
uv run python -m copilot.console
```

```bash
npm --prefix console-ui run dev
```

Checks and screenshots: `eval/console/summary.md`.

## Ingestion, concurrency and scale

Update the search index after documents change (only changes are embedded):

```bash
uv run python -m copilot.retrieval.index --update
```

Read an event stream (the supplied sample by default); bad lines are set aside and repeated IDs
reported:

```bash
uv run python -m copilot.ingest.events
```

Run the ten batch queries at several concurrency levels (needs the models):

```bash
uv run python -m copilot.ingest.batch
```

The scale test on generated documents and events takes several minutes:

```bash
uv run python -m copilot.ingest.scale
```

The app reads the stored events when asked about a stream entity ("latest events for
ENTITY-00"), and a running app loads an updated index before its next request.

Results and complexity notes: `eval/io/summary.md`.

## Evaluation on the 50 cases

Expected results are in `data/cases/cases.toml` and must be approved (`approval.toml`) before
the cases run; any later change blocks the run.

```bash
uv run python -m copilot.cases.definitions
```

Run all cases on V2, V1 and both baselines (about 40 minutes; a finished run is never
overwritten, so give a new `--out` to repeat it):

```bash
uv run python -m copilot.cases.run --out eval/cases/rerun
```

Fill the eight result tables and measure tighter token limits. `eval/csv/` holds the second
run and `eval/csv/first_run/` the first:

```bash
uv run python -m copilot.cases.tables --cases eval/cases/second_run/results.json --out eval/csv
```

```bash
uv run python -m copilot.cases.tables --out eval/csv/first_run
```

```bash
uv run python -m copilot.cases.budget
```

The report is `eval/cases/report.md`. End-to-end measures (abstention, unsupported answers,
groundedness, route regret) come from a saved run, as does what the cache saves:

```bash
uv run python -m copilot.cases.measures
```

```bash
uv run python -m copilot.engine.caching_effect
```

The cost of holding one trained model at a time and switching between them:

```bash
uv run python -m copilot.engine.switching
```

Fixes tried after the first run (`config/fixes.toml`, off until chosen) are compared on a third
practice set, after review:

```bash
uv run python -m copilot.engine.fixes
```

Two switches that decline more often (`config/abstain_fix.toml`, 80 questions) did not pass their
rule and stay off (`eval/runtime/abstention/`):

```bash
uv run python -m copilot.engine.abstaining --out reports/abstention
```

The repetition and address checks, now on, were judged separately (`config/output_checks.toml`):

```bash
uv run python -m copilot.engine.output_checks
```

## Configuration

- `config/settings.toml`: reference date, thread and memory limits, seed.
- `config/models.toml`: which model fills each role. Change `[active]` to swap one.
- `config/training.toml`: epochs, checkpoints, learning rates, length limits and smoke sizes.
- `config/router.toml`: how the router's base model and checkpoint are chosen.
- `config/judge.toml`: the same for the evidence judge.
- `config/safety.toml`: fixed rules for hostile passages.
- `config/writer.toml`: writer scoring, fallback and checkpoint rule.
- `config/evaluation.toml`: how cases are run and graded, and which results fill the tables.
- `config/io.toml`: batch sizes, limits, retries and the scale test.
- `config/console.toml`: console port, size limits and notice.
- `config/runtime.toml`: served checkpoints, thresholds, budgets, retries and fixed replies.
- `config/agent.toml`: draft actions, approvers and the step limit.
