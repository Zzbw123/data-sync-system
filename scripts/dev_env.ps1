$projectRoot = Split-Path -Parent $PSScriptRoot
$venvPath = Join-Path $projectRoot ".venv"
$venvScripts = Join-Path $venvPath "Scripts"
$localTemp = Join-Path $projectRoot ".tmp"
$pytestTemp = Join-Path $projectRoot ".pytest_tmp"
$pytestCache = Join-Path $projectRoot ".pytest_cache_local"
$pythonSrc = Join-Path $projectRoot "src"

foreach ($path in @($localTemp, $pytestTemp, $pytestCache)) {
    if (-not (Test-Path $path)) {
        New-Item -ItemType Directory -Path $path | Out-Null
    }
}

$env:VIRTUAL_ENV = $venvPath
$env:Path = "$venvScripts;$env:Path"
$env:PYTHONPATH = $pythonSrc
$env:TMP = $localTemp
$env:TEMP = $localTemp
$env:TMPDIR = $localTemp
$env:PYTEST_ADDOPTS = "--basetemp=$pytestTemp -o cache_dir=$pytestCache"

Write-Host "MCM-DataOps development environment is ready."
Write-Host "VIRTUAL_ENV: $env:VIRTUAL_ENV"
Write-Host "TMP/TEMP:    $env:TEMP"
Write-Host "PYTHONPATH:  $env:PYTHONPATH"
Write-Host ""
Write-Host "Suggested commands:"
Write-Host "  python -m pytest"
Write-Host "  mcmops --help"
Write-Host "  .\start_app.bat"
Write-Host "  cd backend; uvicorn app.main:app --reload --host 0.0.0.0 --port 8000"
Write-Host "  cd frontend; npm run dev"
