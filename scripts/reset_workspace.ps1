param(
    [string[]]$Scopes
)

$ErrorActionPreference = "Stop"

$projectRoot = Split-Path -Parent $PSScriptRoot
$venvPython = Join-Path $projectRoot ".venv\Scripts\python.exe"
$pythonExe = if (Test-Path $venvPython) { $venvPython } else { "python" }
$env:PYTHONPATH = "$projectRoot\src;$env:PYTHONPATH"

function Write-Step {
    param([string]$Message)
    Write-Host "[mcm] $Message"
}

function Stop-ProcessesListeningOnPort {
    param([int]$Port)

    $connections = Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction SilentlyContinue
    if ($null -eq $connections) {
        return
    }

    $owningProcessIds = $connections | Select-Object -ExpandProperty OwningProcess -Unique
    foreach ($processId in $owningProcessIds) {
        if (-not $processId) {
            continue
        }

        try {
            Stop-Process -Id $processId -Force -ErrorAction Stop
            Write-Step "已停止占用端口 $Port 的进程 PID=$processId。"
        } catch {
            Write-Step "无法停止端口 ${Port} 的 PID=$processId：$($_.Exception.Message)"
        }
    }
}

function Get-ManagedRuns {
    $json = & $pythonExe -m mcm_dataops.cli managed-runs --json
    if ($LASTEXITCODE -ne 0) {
        throw "无法读取可清理实验列表。"
    }
    if ([string]::IsNullOrWhiteSpace($json)) {
        return @()
    }
    return $json | ConvertFrom-Json
}

function Get-ManagedDatasets {
    $json = & $pythonExe -m mcm_dataops.cli managed-datasets --json
    if ($LASTEXITCODE -ne 0) {
        throw "无法读取可清理数据集列表。"
    }
    if ([string]::IsNullOrWhiteSpace($json)) {
        return @()
    }
    return $json | ConvertFrom-Json
}

function Format-SourceLabels {
    param([object[]]$Sources)

    $labels = @()
    foreach ($source in $Sources) {
        switch ([string]$source) {
            "cli_db" { $labels += "CLI 数据库" }
            "backend_db" { $labels += "后端数据库" }
            "filesystem" { $labels += "导入目录" }
            default { $labels += [string]$source }
        }
    }
    return ($labels -join " + ")
}

function Resolve-ResetRequest {
    param([string[]]$RequestedScopes)

    if ($RequestedScopes -and $RequestedScopes.Count -gt 0) {
        return @{
            Mode = "Scopes"
            Scopes = $RequestedScopes
            Summary = "自定义清理范围: $($RequestedScopes -join ', ')"
        }
    }

    Write-Host "[mcm] 请选择清理方式："
    Write-Host "[mcm]   1. 全部清理（数据库 + 上传文件 + 导入实验目录）"
    Write-Host "[mcm]   2. 仅清理数据库"
    Write-Host "[mcm]   3. 仅清理上传文件"
    Write-Host "[mcm]   4. 仅清理导入实验目录"
    Write-Host "[mcm]   5. 清理数据库 + 上传文件"
    Write-Host "[mcm]   6. 清理数据库 + 导入实验目录"
    Write-Host "[mcm]   7. 清理上传文件 + 导入实验目录"
    Write-Host "[mcm]   8. 清理指定实验（按编号选择）"
    Write-Host "[mcm]   9. 清理指定数据集（按编号选择）"
    $choice = (Read-Host "[mcm] 请输入选项编号").Trim()

    switch ($choice) {
        "1" {
            return @{
                Mode = "Scopes"
                Scopes = @("databases", "uploads", "runs")
                Summary = "全部清理"
            }
        }
        "2" {
            return @{
                Mode = "Scopes"
                Scopes = @("databases")
                Summary = "仅清理数据库"
            }
        }
        "3" {
            return @{
                Mode = "Scopes"
                Scopes = @("uploads")
                Summary = "仅清理上传文件"
            }
        }
        "4" {
            return @{
                Mode = "Scopes"
                Scopes = @("runs")
                Summary = "仅清理导入实验目录"
            }
        }
        "5" {
            return @{
                Mode = "Scopes"
                Scopes = @("databases", "uploads")
                Summary = "清理数据库 + 上传文件"
            }
        }
        "6" {
            return @{
                Mode = "Scopes"
                Scopes = @("databases", "runs")
                Summary = "清理数据库 + 导入实验目录"
            }
        }
        "7" {
            return @{
                Mode = "Scopes"
                Scopes = @("uploads", "runs")
                Summary = "清理上传文件 + 导入实验目录"
            }
        }
        "8" {
            $runs = @(Get-ManagedRuns)
            if ($runs.Count -eq 0) {
                throw "当前没有可供选择的导入实验。"
            }

            Write-Host "[mcm] 可清理的导入实验："
            for ($index = 0; $index -lt $runs.Count; $index++) {
                $item = $runs[$index]
                $sourceLabels = Format-SourceLabels -Sources @($item.sources)
                Write-Host ("[mcm]   {0}. {1} | {2} | 数据版本: {3} | 来源: {4}" -f `
                    ($index + 1), $item.run_id, $item.experiment_name, $item.dataset_id, $sourceLabels)
            }

            $rawSelection = (Read-Host "[mcm] 请输入要清理的实验编号，可用逗号分隔多个编号").Trim()
            if (-not $rawSelection) {
                throw "未输入任何实验编号。"
            }

            $selectedRunIds = @()
            foreach ($token in ($rawSelection -split "[,，\s]+")) {
                if (-not $token) {
                    continue
                }
                $parsedIndex = 0
                if (-not [int]::TryParse($token, [ref]$parsedIndex)) {
                    throw "实验编号不是有效整数：$token"
                }
                if ($parsedIndex -lt 1 -or $parsedIndex -gt $runs.Count) {
                    throw "实验编号超出范围：$parsedIndex"
                }
                $runId = [string]$runs[$parsedIndex - 1].run_id
                if ($runId -notin $selectedRunIds) {
                    $selectedRunIds += $runId
                }
            }

            if ($selectedRunIds.Count -eq 0) {
                throw "没有解析出有效的实验编号。"
            }

            return @{
                Mode = "RunIds"
                RunIds = $selectedRunIds
                Summary = "清理指定实验: $($selectedRunIds -join ', ')"
            }
        }
        "9" {
            $datasets = @(Get-ManagedDatasets)
            if ($datasets.Count -eq 0) {
                throw "当前没有可供选择的数据集。"
            }

            Write-Host "[mcm] 可清理的数据集："
            for ($index = 0; $index -lt $datasets.Count; $index++) {
                $item = $datasets[$index]
                $sourceLabels = Format-SourceLabels -Sources @($item.sources)
                $fileScope = if ($item.managed_file) { "托管上传文件" } else { "外部文件仅删登记记录" }
                $filePathText = if ($null -ne $item.file_path -and -not [string]::IsNullOrWhiteSpace([string]$item.file_path)) {
                    [string]$item.file_path
                } else {
                    "-"
                }
                Write-Host ("[mcm]   {0}. {1} | {2} | 文件: {3} | 类型: {4} | 来源: {5}" -f `
                    ($index + 1), $item.data_id, $item.dataset_name, $filePathText, $fileScope, $sourceLabels)
            }

            $rawSelection = (Read-Host "[mcm] 请输入要清理的数据集编号，可用逗号分隔多个编号").Trim()
            if (-not $rawSelection) {
                throw "未输入任何数据集编号。"
            }

            $selectedDataIds = @()
            foreach ($token in ($rawSelection -split "[,，\s]+")) {
                if (-not $token) {
                    continue
                }
                $parsedIndex = 0
                if (-not [int]::TryParse($token, [ref]$parsedIndex)) {
                    throw "数据集编号不是有效整数：$token"
                }
                if ($parsedIndex -lt 1 -or $parsedIndex -gt $datasets.Count) {
                    throw "数据集编号超出范围：$parsedIndex"
                }
                $dataId = [string]$datasets[$parsedIndex - 1].data_id
                if ($dataId -notin $selectedDataIds) {
                    $selectedDataIds += $dataId
                }
            }

            if ($selectedDataIds.Count -eq 0) {
                throw "没有解析出有效的数据集编号。"
            }

            return @{
                Mode = "DataIds"
                DataIds = $selectedDataIds
                Summary = "清理指定数据集: $($selectedDataIds -join ', ')"
            }
        }
        default {
            throw "不支持的选项编号：$choice"
        }
    }
}

$request = Resolve-ResetRequest -RequestedScopes $Scopes
Write-Host "[mcm] 已选择：$($request.Summary)"
$confirmation = (Read-Host "[mcm] 确认继续吗？输入 Y 继续").Trim().ToUpperInvariant()
if ($confirmation -ne "Y") {
    Write-Step "已取消清理。"
    exit 1
}

Write-Step "正在尝试停止本地 8000 和 5173 端口上的项目进程..."
Stop-ProcessesListeningOnPort -Port 8000
Stop-ProcessesListeningOnPort -Port 5173

$arguments = @("-m", "mcm_dataops.cli", "reset", "--yes")
if ($request.Mode -eq "RunIds") {
    foreach ($runId in $request.RunIds) {
        $arguments += @("--run-id", $runId)
    }
} elseif ($request.Mode -eq "DataIds") {
    foreach ($dataId in $request.DataIds) {
        $arguments += @("--data-id", $dataId)
    }
} else {
    foreach ($scope in $request.Scopes) {
        $arguments += @("--scope", $scope)
    }
}

& $pythonExe @arguments
exit $LASTEXITCODE
