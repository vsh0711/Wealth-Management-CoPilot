#!/usr/bin/env bash
# Writer trial on W2 (inside WSL): try the candidate writer base.
#   bash windows/qwen_w2.sh trial    # download the model, short memory and speed trial
#   bash windows/qwen_w2.sh full     # train V1 and V2, score them, bundle the results
# Safe to run again after a stop: finished steps are skipped and training resumes.
set -euo pipefail
cd "$(dirname "$0")/.."

stage="${1:-}"
if [[ "$stage" != "trial" && "$stage" != "full" ]]; then
    echo "Say which stage: bash windows/qwen_w2.sh trial   or   full"
    exit 1
fi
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
log="reports/qwen_W2.log"
{
    echo "== $(date '+%F %T') stage $stage =="
    echo "== Environment =="
    uv sync --locked
    free -h
    df -h .
    if [[ "$stage" == "trial" ]]; then
        echo "== Tests =="
        uv run --locked pytest -q
    fi
    echo "== Candidate writer: $stage =="
    uv run --locked python -u -m copilot.writer_candidate --stage "$stage"
} 2>&1 | tee -a "$log"

echo
if [[ "$stage" == "full" ]]; then
    cp artifacts/writer_candidate_*.zip reports/
    echo "Send back from reports/: writer_candidate_results.zip,"
    echo "writer_candidate_checkpoints.zip, writer_candidate_base.zip, qwen_W2.log"
else
    echo "Send back reports/qwen_W2.log (peak memory and time estimate) before the full run."
fi
