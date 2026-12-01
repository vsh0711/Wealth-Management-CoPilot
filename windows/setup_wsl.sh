#!/usr/bin/env bash
# Setup check and training smoke runs inside Linux on Windows (WSL).
# Run from the project folder:   bash windows/setup_wsl.sh W2
# Installs nothing system-wide. It needs uv and the models folder to be there already.
set -euo pipefail

label="${1:-}"
if [[ ! "$label" =~ ^[A-Za-z0-9_-]{1,20}$ ]]; then
    echo "usage: bash windows/setup_wsl.sh W2"
    exit 1
fi
cd "$(dirname "$0")/.."

if [[ "$PWD" == /mnt/* ]]; then
    echo "This folder is on the Windows drive. Move it into the Linux home folder, for example ~/copilot."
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

echo "== Installing the locked environment (needs internet the first time) =="
uv sync --locked

echo "== Checking the machine =="
failed=0
uv run --locked python -m copilot.machine_report --label "$label" --tests || failed=1

run_id="smoke-$label-$(date +%H%M%S)"
results=("reports/machine_$label.json")
smoke() {  # role, model ("" for the active one)
    echo "== Smoke run: $1 ${2:-active model} =="
    local arguments=(--role "$1" --smoke --run-id "$run_id")
    [[ -n "$2" ]] && arguments+=(--model "$2")
    uv run --locked python -m copilot.training.run "${arguments[@]}" || failed=1
}
smoke router ""
smoke router hing-bert
smoke router bge-small
smoke judge ""
smoke judge msmarco-minilm
smoke writer ""

mkdir -p reports
for file in artifacts/runs/*/"$run_id"/run.json; do
    [[ -f "$file" ]] || continue
    model="$(basename "$(dirname "$(dirname "$file")")")"
    cp "$file" "reports/smoke_${label}_$model.json"
    results+=("reports/smoke_${label}_$model.json")
done
uv run --locked python - "reports/results_$label.zip" "${results[@]}" <<'EOF'
import sys, zipfile
from pathlib import Path

with zipfile.ZipFile(sys.argv[1], "w", zipfile.ZIP_DEFLATED) as archive:
    for name in sys.argv[2:]:
        if Path(name).is_file():
            archive.write(name, Path(name).name)
EOF

echo
[[ $failed -eq 0 ]] && echo "All steps passed." || echo "Something failed. Do not fix it; send the output."
echo "Send back: reports/results_$label.zip"
exit $failed
