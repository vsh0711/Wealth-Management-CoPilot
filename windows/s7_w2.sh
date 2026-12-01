#!/usr/bin/env bash
# S7 on W2 (inside WSL): train both judge candidates and choose V1.
# Run from the project folder:   bash windows/s7_w2.sh
# Safe to run again after a stop: finished steps are skipped.
set -euo pipefail
cd "$(dirname "$0")/.."

if [[ "$PWD" == /mnt/* ]]; then
    echo "This folder is on the Windows drive. Move it into the Linux home folder."
    exit 1
fi
if ! command -v uv >/dev/null; then
    echo "uv is not installed in Linux. See windows/CONTEXT.md."
    exit 1
fi
if ! ls models/*/manifest.json >/dev/null 2>&1; then
    echo "The models folder is missing. See windows/CONTEXT.md."
    exit 1
fi

mkdir -p reports
log="reports/s7_W2.log"
{
    echo "== Environment =="
    uv sync --locked
    echo "== Tests =="
    uv run --locked pytest -q
    echo "== Judge training and choice =="
    uv run --locked python -u -m copilot.judge.pipeline
} 2>&1 | tee -a "$log"

cp artifacts/judge_results/s7_results.zip artifacts/judge_results/s7_v1_checkpoint.zip reports/
echo
echo "Send back from reports/: s7_results.zip, s7_v1_checkpoint.zip, s7_W2.log"
