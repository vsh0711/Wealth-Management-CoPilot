# Sets up the project on a Windows laptop and writes a machine report.
# Run from the project folder:   .\windows\setup.ps1 -Label W1
# Installs nothing system-wide. It needs uv to be installed already.
param(
    [Parameter(Mandatory = $true)][ValidatePattern('^[A-Za-z0-9_-]{1,20}$')][string]$Label,
    [switch]$SkipTests
)

$ErrorActionPreference = 'Stop'
Set-Location (Split-Path -Parent $PSScriptRoot)

if (-not (Test-Path 'pyproject.toml')) {
    Write-Host 'pyproject.toml not found. Keep this script inside the project windows folder.'
    exit 1
}
if (-not (Get-Command uv -ErrorAction SilentlyContinue)) {
    Write-Host 'uv is not installed. Install it, open a new PowerShell window, and run this again:'
    Write-Host '  https://docs.astral.sh/uv/getting-started/installation/'
    exit 1
}
if ((Get-Location).Path -match 'OneDrive') {
    Write-Host 'This folder is inside OneDrive. Move the project to a short path such as C:\work\copilot.'
    exit 1
}

Write-Host '== Installing the locked environment (needs internet the first time) =='
uv sync --locked
if ($LASTEXITCODE -ne 0) { Write-Host 'uv sync failed.'; exit $LASTEXITCODE }

Write-Host '== Checking the machine =='
$arguments = @('run', '--locked', 'python', '-m', 'copilot.machine_report', '--label', $Label)
if (-not $SkipTests) { $arguments += '--tests' }
& uv @arguments
$result = $LASTEXITCODE

Write-Host ''
Write-Host "Send back: reports\machine_$Label.json"
exit $result
