param(
    [int]$BackendPort = 8000,
    [int]$FrontendPort = 5173
)

$ErrorActionPreference = "Stop"

function Write-Step {
    param([string]$Message)
    Write-Host "[mcm] $Message"
}

function Get-ListeningProcessesForPort {
    param([int]$Port)

    $connections = Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction SilentlyContinue
    if ($null -eq $connections) {
        return @()
    }

    $processIds = @(
        $connections |
            Select-Object -ExpandProperty OwningProcess -Unique |
            Where-Object { $_ }
    )

    $processes = @()
    foreach ($processId in $processIds) {
        $processInfo = Get-CimInstance Win32_Process -Filter "ProcessId = $processId" -ErrorAction SilentlyContinue
        if ($null -eq $processInfo) {
            $processes += [pscustomobject]@{
                Port = $Port
                ProcessId = $processId
                Name = "<unknown>"
                CommandLine = ""
            }
            continue
        }

        $processes += [pscustomobject]@{
            Port = $Port
            ProcessId = $processId
            Name = $processInfo.Name
            CommandLine = [string]$processInfo.CommandLine
        }
    }

    return $processes
}

function Stop-ListeningProcessesForPort {
    param([int]$Port)

    $processes = @(Get-ListeningProcessesForPort -Port $Port)
    if ($processes.Count -eq 0) {
        Write-Step "No listening process found on port $Port."
        return 0
    }

    $stoppedCount = 0
    foreach ($processInfo in $processes) {
        Write-Step "Stopping PID=$($processInfo.ProcessId) [$($processInfo.Name)] on port $Port"
        if ($processInfo.CommandLine) {
            Write-Host "      $($processInfo.CommandLine)"
        }

        try {
            Stop-Process -Id $processInfo.ProcessId -Force -ErrorAction Stop
            Write-Step "Stopped PID=$($processInfo.ProcessId)"
            $stoppedCount += 1
        } catch {
            Write-Step "Failed to stop PID=$($processInfo.ProcessId): $($_.Exception.Message)"
        }
    }

    return $stoppedCount
}

$totalStopped = 0
$totalStopped += Stop-ListeningProcessesForPort -Port $BackendPort
$totalStopped += Stop-ListeningProcessesForPort -Port $FrontendPort

Write-Host ""
if ($totalStopped -gt 0) {
    Write-Step "Stopped $totalStopped listening process(es)."
} else {
    Write-Step "No local backend/frontend process needed to be stopped."
}
