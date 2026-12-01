#!/usr/bin/env bash
# S6 on W2 (inside WSL): compare the router candidates, train the winner, choose V1.
# Run from the project folder:   bash windows/s6_w2.sh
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
log="reports/s6_W2.log"
{
    echo "== Environment =="
    uv sync --locked
    echo "== Tests =="
    uv run --locked pytest -q
    echo "== Router comparison and training =="
    uv run --locked python -u -m copilot.router.pipeline
} 2>&1 | tee -a "$log"

cp artifacts/router_results/s6_results.zip artifacts/router_results/s6_v1_checkpoint.zip reports/
echo
echo "Send back from reports/: s6_results.zip, s6_v1_checkpoint.zip, s6_W2.log"
