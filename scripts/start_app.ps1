param(
    [switch]$SkipInstall,
    [switch]$NoOpen,
    [int]$BackendPort = 8000,
    [int]$FrontendPort = 5173
)

$ErrorActionPreference = "Stop"

$projectRoot = Split-Path -Parent $PSScriptRoot
$backendDir = Join-Path $projectRoot "backend"
$frontendDir = Join-Path $projectRoot "frontend"
$venvDir = Join-Path $projectRoot ".venv"
$pythonExe = Join-Path $venvDir "Scripts\python.exe"
$logDir = Join-Path $projectRoot ".tmp\app_logs"
$runStamp = Get-Date -Format "yyyyMMdd_HHmmss"
$backendOut = Join-Path $logDir "backend.$runStamp.out.log"
$backendErr = Join-Path $logDir "backend.$runStamp.err.log"
$frontendOut = Join-Path $logDir "frontend.$runStamp.out.log"
$frontendErr = Join-Path $logDir "frontend.$runStamp.err.log"

function Write-Step {
    param([string]$Message)
    Write-Host "[mcm] $Message"
}

function Test-CommandExists {
    param([string]$CommandName)
    return $null -ne (Get-Command $CommandName -ErrorAction SilentlyContinue)
}

function Wait-HttpReady {
    param(
        [string]$Url,
        [int]$TimeoutSeconds = 45
    )

    $deadline = (Get-Date).AddSeconds($TimeoutSeconds)
    while ((Get-Date) -lt $deadline) {
        try {
            Invoke-WebRequest -Uri $Url -UseBasicParsing -TimeoutSec 3 | Out-Null
            return $true
        } catch {
            Start-Sleep -Seconds 1
        }
    }
    return $false
}

function Stop-ChildProcess {
    param($Process, [string]$Name)

    if ($null -eq $Process -or $Process.HasExited) {
        return
    }

    Write-Step "Stopping $Name..."
    try {
        Stop-Process -Id $Process.Id -Force -ErrorAction SilentlyContinue
    } catch {
        Write-Warning "Could not stop $Name cleanly: $($_.Exception.Message)"
    }
}

New-Item -ItemType Directory -Force -Path $logDir | Out-Null

if (-not (Test-Path $pythonExe)) {
    Write-Step "Creating Python virtual environment..."
    python -m venv $venvDir
}

if (-not $SkipInstall) {
    Write-Step "Installing backend dependencies..."
    & $pythonExe -m pip install -r (Join-Path $backendDir "requirements.txt")
}

if (-not (Test-CommandExists "npm")) {
    throw "npm was not found. Please install Node.js first."
}

if (-not $SkipInstall -and -not (Test-Path (Join-Path $frontendDir "node_modules"))) {
    Write-Step "Installing frontend dependencies..."
    Push-Location $frontendDir
    try {
        npm install
    } finally {
        Pop-Location
    }
}

$backendUrl = "http://127.0.0.1:$BackendPort"
$frontendUrl = "http://127.0.0.1:$FrontendPort"
$tailscaleBackendUrl = "http://100.121.5.9:$BackendPort"
$tailscaleFrontendUrl = "http://100.121.5.9:$FrontendPort"

$backendProcess = $null
$frontendProcess = $null
$startedBackend = $false
$startedFrontend = $false

if (Wait-HttpReady -Url "$backendUrl/health" -TimeoutSeconds 2) {
    Write-Step "FastAPI backend is already running on $backendUrl."
} else {
    Write-Step "Starting FastAPI backend on 0.0.0.0:$BackendPort ..."
    $backendProcess = Start-Process `
        -FilePath $pythonExe `
        -ArgumentList @("-m", "uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "$BackendPort") `
        -WorkingDirectory $backendDir `
        -RedirectStandardOutput $backendOut `
        -RedirectStandardError $backendErr `
        -WindowStyle Hidden `
        -PassThru
    $startedBackend = $true
}

if (Wait-HttpReady -Url $frontendUrl -TimeoutSeconds 2) {
    Write-Step "Vue frontend is already running on $frontendUrl."
} else {
    Write-Step "Starting Vue frontend on 0.0.0.0:$FrontendPort ..."
    $frontendProcess = Start-Process `
        -FilePath "npm.cmd" `
        -ArgumentList @("run", "dev", "--", "--port", "$FrontendPort") `
        -WorkingDirectory $frontendDir `
        -RedirectStandardOutput $frontendOut `
        -RedirectStandardError $frontendErr `
        -WindowStyle Hidden `
        -PassThru
    $startedFrontend = $true
}

try {
    $backendReady = Wait-HttpReady -Url "$backendUrl/health"
    $frontendReady = Wait-HttpReady -Url $frontendUrl

    Write-Host ""
    if ($backendReady) {
        Write-Host "Backend:  $backendUrl"
        Write-Host "Backend via Tailscale:  $tailscaleBackendUrl"
    } else {
        Write-Warning "Backend did not answer within the startup timeout. Check $backendErr"
    }

    if ($frontendReady) {
        Write-Host "Frontend: $frontendUrl"
        Write-Host "Frontend via Tailscale: $tailscaleFrontendUrl"
        if (-not $NoOpen) {
            Start-Process $frontendUrl | Out-Null
        }
    } else {
        Write-Warning "Frontend did not answer within the startup timeout. Check $frontendErr"
    }

    Write-Host ""
    Write-Host "Logs:"
    Write-Host "  $backendOut"
    Write-Host "  $backendErr"
    Write-Host "  $frontendOut"
    Write-Host "  $frontendErr"
    Write-Host ""
    Write-Host "Press Ctrl+C to stop both services."

    while ($true) {
        if ($startedBackend -and $backendProcess.HasExited) {
            throw "Backend process exited. Check $backendErr"
        }
        if ($startedFrontend -and $frontendProcess.HasExited) {
            throw "Frontend process exited. Check $frontendErr"
        }
        Start-Sleep -Seconds 2
    }
} finally {
    if ($startedFrontend) {
        Stop-ChildProcess -Process $frontendProcess -Name "frontend"
    }
    if ($startedBackend) {
        Stop-ChildProcess -Process $backendProcess -Name "backend"
    }
}
