$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
$python = Join-Path $root ".venv\Scripts\python.exe"
Set-Location $root

$steps = @(
    @("ruff", "check", "."),
    @("ruff", "format", "--check", "."),
    @("mypy", "src"),
    @("pytest")
)

foreach ($step in $steps) {
    Write-Host "==> $($step -join ' ')"
    & $python -m @step
    if ($LASTEXITCODE -ne 0) {
        Write-Host "FAILED: $($step -join ' ')" -ForegroundColor Red
        exit $LASTEXITCODE
    }
}
Write-Host "All checks passed." -ForegroundColor Green
