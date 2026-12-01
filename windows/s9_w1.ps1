# S9 on W1: train and score writer V2.   Run from the project folder:   .\windows\s9_w1.ps1
# Safe to run again after a stop: it resumes from the last finished epoch.
$ErrorActionPreference = 'Stop'
Set-Location (Split-Path -Parent $PSScriptRoot)

if (-not (Get-Command uv -ErrorAction SilentlyContinue)) {
    Write-Host 'uv is not installed or not on PATH.'
    exit 1
}
if ((Get-Location).Path -match 'OneDrive') {
    Write-Host 'This folder is inside OneDrive. Move the project to a short path such as C:\work\s9.'
    exit 1
}
if (-not (Test-Path 'models\*\manifest.json')) {
    Write-Host 'The models folder is missing. See windows/CONTEXT.md.'
    exit 1
}

New-Item -ItemType Directory -Force 'reports' | Out-Null
Start-Transcript -Path 'reports\s9_W1.log' -Append | Out-Null
function Invoke-Step([string]$Name, [string[]]$Arguments) {
    Write-Host "== $Name =="
    & uv @Arguments 2>&1 | Out-Host
    if ($LASTEXITCODE -ne 0) {
        Write-Host "$Name failed. Do not fix it; send the message above."
        Stop-Transcript | Out-Null
        exit $LASTEXITCODE
    }
}

# uv prints progress on the error stream; that alone is not a failure.
$ErrorActionPreference = 'Continue'
Invoke-Step 'Environment' @('sync', '--locked')
Invoke-Step 'Tests' @('run', '--locked', 'pytest', '-q')
Invoke-Step 'Writer V2' @('run', '--locked', 'python', '-u', '-m', 'copilot.v2_run', '--role', 'writer')

Copy-Item 'artifacts\v2_results\s9_writer_*.zip' 'reports\' -Force
Stop-Transcript | Out-Null
Write-Host ''
Write-Host 'Send back from reports\: s9_writer_results.zip, s9_writer_checkpoint.zip, s9_W1.log'
