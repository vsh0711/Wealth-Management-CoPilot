# Writer trial on W1.   Run from the project folder:
#   .\windows\qwen_w1.ps1 trial     download the model, short memory and speed trial
#   .\windows\qwen_w1.ps1 full      train V1 and V2, score them, bundle the results
# Safe to run again after a stop: finished steps are skipped and training resumes.
param([Parameter(Mandatory = $true)][ValidateSet('trial', 'full')][string]$Stage)
$ErrorActionPreference = 'Stop'
Set-Location (Split-Path -Parent $PSScriptRoot)

if (-not (Get-Command uv -ErrorAction SilentlyContinue)) {
    Write-Host 'uv is not installed or not on PATH.'
    exit 1
}
if ((Get-Location).Path -match 'OneDrive') {
    Write-Host 'This folder is inside OneDrive. Move the project to a short path such as C:\work\qwen.'
    exit 1
}
if (-not (Test-Path 'models\*\manifest.json')) {
    Write-Host 'The models folder is missing. See windows/CONTEXT.md.'
    exit 1
}

New-Item -ItemType Directory -Force 'reports' | Out-Null
Start-Transcript -Path 'reports\qwen_W1.log' -Append | Out-Null
function Invoke-Step([string]$Name, [string[]]$Arguments) {
    Write-Host "== $Name =="
    & uv @Arguments 2>&1 | Out-Host
    if ($LASTEXITCODE -ne 0) {
        Write-Host "$Name failed. Do not fix it; send the message above."
        Stop-Transcript | Out-Null
        exit $LASTEXITCODE
    }
}

Write-Host "== $(Get-Date -Format 'yyyy-MM-dd HH:mm') stage $Stage =="
$drive = Get-PSDrive -Name (Get-Location).Drive.Name
Write-Host ("Free disk: {0:N1} GB" -f ($drive.Free / 1GB))
$memory = Get-CimInstance Win32_OperatingSystem
Write-Host ("Free memory: {0:N1} GB" -f ($memory.FreePhysicalMemory / 1MB))

# uv prints progress on the error stream; that alone is not a failure.
$ErrorActionPreference = 'Continue'
Invoke-Step 'Environment' @('sync', '--locked')
if ($Stage -eq 'trial') {
    Invoke-Step 'Tests' @('run', '--locked', 'pytest', '-q')
}
Invoke-Step "Candidate writer: $Stage" @('run', '--locked', 'python', '-u', '-m',
    'copilot.writer_candidate', '--stage', $Stage)

if ($Stage -eq 'full') {
    Copy-Item 'artifacts\writer_candidate_*.zip' 'reports\' -Force
}
Stop-Transcript | Out-Null
Write-Host ''
if ($Stage -eq 'full') {
    Write-Host 'Send back from reports\: writer_candidate_results.zip,'
    Write-Host 'writer_candidate_checkpoints.zip, writer_candidate_base.zip, qwen_W1.log'
} else {
    Write-Host 'Send back reports\qwen_W1.log (peak memory and time estimate) before the full run.'
}
