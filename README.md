# Copilot

Local, CPU-only fintech operations copilot. All data is synthetic.

Status: environment (S0) and domain core (S1). Training and evaluation commands arrive with later slices.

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

Copy this folder to the other machine, into a short path outside OneDrive.

- Leave out `.venv`, which only works on the machine that made it.
- Also leave out `.pytest_cache`, `__pycache__` and `reports`.
- Then follow the setup steps above on that machine.

Model files are never committed; copy them separately.

## Configuration

- `config/settings.toml`: reference date, thread and memory limits, seed.
- `config/models.toml`: which model fills each role. Change `[active]` to swap one.
