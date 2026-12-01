#!/usr/bin/env bash
# S9 on W2 (inside WSL): train and score V2 of the router and the judge.
# Run from the project folder:   bash windows/s9_w2.sh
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
log="reports/s9_W2.log"
{
    echo "== Environment =="
    uv sync --locked
    echo "== Tests =="
    uv run --locked pytest -q
    echo "== Router and judge V2 =="
    uv run --locked python -u -m copilot.v2_run --role router judge
} 2>&1 | tee -a "$log"

cp artifacts/v2_results/s9_*.zip reports/
echo
echo "Send back from reports/: s9_router_results.zip, s9_router_checkpoint.zip,"
echo "s9_judge_results.zip, s9_judge_checkpoint.zip, s9_W2.log"
