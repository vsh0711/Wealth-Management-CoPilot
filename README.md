# Copilot

Local, CPU-only fintech operations copilot. All data is synthetic.

Status: environment (S0), domain core (S1), retrieval (S2), data (S3, S4) and the training harness
(S5). No model has had a real training run yet.

## Retrieval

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

Download the base models once (about 1.9 GB with the embedders; or copy `models/` by USB):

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
limit. "Changed weights" includes changes made by weight decay. Smoke time estimates are rough:
they come from a few rows and ignore slowdown from heat. A full router checkpoint is about
0.5 GB, so watch the 10 GB disk budget.

## Configuration

- `config/settings.toml`: reference date, thread and memory limits, seed.
- `config/models.toml`: which model fills each role. Change `[active]` to swap one.
- `config/training.toml`: epochs, checkpoints, learning rates, length limits and smoke sizes.
