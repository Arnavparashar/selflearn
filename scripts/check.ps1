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
# The web app is checked too when its dependencies are installed (cd web; npm ci).
$web = Join-Path $root "web"
if (Test-Path (Join-Path $web "node_modules")) {
    Write-Host "==> npm run check (web)"
    Push-Location $web
    try {
        npm run check
        $webExit = $LASTEXITCODE
    }
    finally {
        Pop-Location
    }
    if ($webExit -ne 0) {
        Write-Host "FAILED: npm run check (web)" -ForegroundColor Red
        exit $webExit
    }
}
else {
    Write-Host "==> skipping the web app (run 'npm ci' in web/ to include it)"
}
Write-Host "All checks passed." -ForegroundColor Green
