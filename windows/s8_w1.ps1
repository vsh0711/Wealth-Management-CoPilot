# Writer (M3) fine-tune on W1, with code-computed figures in the evidence.   Run from the project folder:   .\windows\s8_w1.ps1
# Safe to run again after a stop: it resumes from the last finished epoch.
$ErrorActionPreference = 'Stop'
Set-Location (Split-Path -Parent $PSScriptRoot)

if (-not (Get-Command uv -ErrorAction SilentlyContinue)) {
    Write-Host 'uv is not installed or not on PATH.'
    exit 1
}
if ((Get-Location).Path -match 'OneDrive') {
    Write-Host 'This folder is inside OneDrive. Move the project to a short path such as C:\work\s8.'
    exit 1
}
if (-not (Test-Path 'models\*\manifest.json')) {
    Write-Host 'The models folder is missing. See windows/CONTEXT.md.'
    exit 1
}

function Invoke-Step([string]$Name, [string[]]$Arguments) {
    Write-Host "== $Name =="
    & uv @Arguments
    if ($LASTEXITCODE -ne 0) {
        Write-Host "$Name failed. Do not fix it; send the message above."
        exit $LASTEXITCODE
    }
}

Invoke-Step 'Environment' @('sync', '--locked')
Invoke-Step 'Tests' @('run', '--locked', 'pytest', '-q')

$run = 'artifacts\runs\smollm2-360m\v1-facts'
$record = Join-Path $run 'run.json'
$complete = (Test-Path $record) -and
    ((Get-Content $record -Raw -Encoding UTF8 | ConvertFrom-Json).status -eq 'complete')
if ($complete) {
    Write-Host 'The writer is already trained.'
} else {
    $train = @('run', '--locked', 'python', '-u', '-m', 'copilot.training.run',
               '--role', 'writer', '--run-id', 'v1-facts')
    if (Test-Path (Join-Path $run 'resume_state.pt')) {
        $train += '--resume'
    } elseif (Test-Path $run) {
        # Stopped before the first epoch finished: keep the log and start afresh.
        Rename-Item $run ('v1-facts.failed-' + (Get-Date -Format 'yyyyMMddHHmmss'))
    }
    Invoke-Step 'Writer training' $train
}

New-Item -ItemType Directory -Force 'reports' | Out-Null
Compress-Archive -Path $run -DestinationPath 'reports\s8_W1_facts_results.zip' -Force
Write-Host ''
Write-Host 'Send back: reports\s8_W1_facts_results.zip'
