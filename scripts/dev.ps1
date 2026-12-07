#Requires -Version 5.1
<#
.SYNOPSIS
    Khởi chạy đồng thời Backend FastAPI và Web App Next.js cho Retail Decision AI trên Windows.
.PARAMETER ApiEnvFile
    Đường dẫn tới file env dùng cho Backend (tương đối theo thư mục gốc repository hoặc tuyệt đối).
    Mặc định: nạp <repo>/.env nếu tồn tại; nếu không tồn tại thì chạy với biến môi trường process/defaults.
.PARAMETER ApiPort
    Cổng lắng nghe của Backend FastAPI (mặc định: 8000, tuyệt đối cấm dùng cổng 20128 của 9router).
.PARAMETER SkipWeb
    Chỉ khởi chạy Backend FastAPI (hữu ích khi kiểm thử launcher cô lập).
.PARAMETER IncludeDotEnvBase
    Khi truyền kèm -ApiEnvFile (ví dụ .env.auth.local), nạp thêm <repo>/.env làm nền trước khi ghi đè bằng -ApiEnvFile.
.PARAMETER OverrideParentEnv
    Cho phép tệp env ghi đè các biến GEMINI_*, SALES_*, ANALYTICS_* cũ còn tồn đọng trong PowerShell cha.
.PARAMETER ReplaceExisting
    Dừng an toàn đúng tiến trình thuộc dự án đang lắng nghe trên cổng 3000/$ApiPort trước khi chạy lại
    (tuyệt đối không chạm cổng 20128 của 9router).
#>
[CmdletBinding()]
param(
    [string]$ApiEnvFile = "",
    [int]$ApiPort = 8000,
    [switch]$SkipWeb,
    [switch]$IncludeDotEnvBase,
    [switch]$OverrideParentEnv,
    [switch]$ReplaceExisting
)

$ErrorActionPreference = "Stop"

if ($ApiPort -eq 20128) {
    throw "FORBIDDEN_PORT: Cổng 20128 dành riêng cho 9router, tuyệt đối không dùng cho FastAPI."
}

$RepoRoot = Split-Path -Parent $PSScriptRoot
$RepoRootFull = [System.IO.Path]::GetFullPath($RepoRoot).TrimEnd('\')
$ApiDir = Join-Path $RepoRoot "services\api"
$WebDir = Join-Path $RepoRoot "apps\web"
$VenvPython = Join-Path $ApiDir ".venv\Scripts\python.exe"
$RunWithEnvScript = Join-Path $RepoRoot "scripts\run-with-env.py"

if (-not (Test-Path -LiteralPath $VenvPython -PathType Leaf)) {
    Write-Error "Chưa tìm thấy môi trường Python tại '$VenvPython'. Hãy chạy: python -m venv services/api/.venv && services\api\.venv\Scripts\python.exe -m pip install -r services/api/requirements.txt"
}

if (-not $SkipWeb -and -not (Test-Path -LiteralPath (Join-Path $WebDir "node_modules"))) {
    Write-Error "Chưa tìm thấy 'apps/web/node_modules'. Hãy chạy: Push-Location apps/web; npm.cmd install; Pop-Location"
}

$ResolvedApiEnvFile = $null
if (-not [string]::IsNullOrWhiteSpace($ApiEnvFile)) {
    $TrimmedEnv = $ApiEnvFile.Trim()
    $Candidate = if ([System.IO.Path]::IsPathRooted($TrimmedEnv)) {
        $TrimmedEnv
    }
    else {
        Join-Path $RepoRoot $TrimmedEnv
    }
    if (-not (Test-Path -LiteralPath $Candidate -PathType Leaf)) {
        Write-Error "Không tìm thấy file env theo tham số -ApiEnvFile: '$Candidate'."
    }
    $ResolvedApiEnvFile = (Resolve-Path -LiteralPath $Candidate).Path
}
else {
    $DefaultEnv = Join-Path $RepoRoot ".env"
    if (Test-Path -LiteralPath $DefaultEnv -PathType Leaf) {
        $ResolvedApiEnvFile = (Resolve-Path -LiteralPath $DefaultEnv).Path
    }
}

$ProtectedRouterPids = @(
    Get-NetTCPConnection -State Listen -LocalPort 20128 -ErrorAction SilentlyContinue |
    Select-Object -ExpandProperty OwningProcess -Unique
)

$PortsToCheck = @()
if (-not $SkipWeb) {
    $PortsToCheck += 3000
}
$PortsToCheck += $ApiPort
foreach ($LaunchPort in $PortsToCheck) {
    $Listeners = @(Get-NetTCPConnection -State Listen -LocalPort $LaunchPort -ErrorAction SilentlyContinue)
    if ($Listeners.Count -eq 0) {
        continue
    }
    if (-not $ReplaceExisting) {
        throw "PORT_IN_USE: Cong $LaunchPort dang duoc su dung. Khong tu doi cong. Giao dien co dinh: http://127.0.0.1:3000. Dung dung tien trinh cua du an truoc khi khoi chay lai."
    }
    foreach ($OwnerPid in @($Listeners | Select-Object -ExpandProperty OwningProcess -Unique)) {
        if ($OwnerPid -le 4 -or $OwnerPid -eq $PID -or ($ProtectedRouterPids -contains $OwnerPid)) {
            throw "PORT_IN_USE_PROTECTED: Cổng $LaunchPort gắn với tiến trình được bảo vệ (PID $OwnerPid)."
        }
        $CimProc = Get-CimInstance Win32_Process -Filter "ProcessId = $OwnerPid" -ErrorAction SilentlyContinue
        if (-not $CimProc) { continue }
        $ProcExe = [string]$CimProc.ExecutablePath
        $ProcCmd = [string]$CimProc.CommandLine
        if ($ProcExe -match '9router' -or $ProcCmd -match '9router|20128') {
            throw "PORT_IN_USE_PROTECTED_9ROUTER: Phát hiện 9router (PID $OwnerPid), tuyệt đối không dừng!"
        }
        $BelongsToRepo = (
            ($ProcExe -and $ProcExe.StartsWith($RepoRootFull, [System.StringComparison]::OrdinalIgnoreCase)) -or
            ($ProcCmd -and $ProcCmd.IndexOf($RepoRootFull, [System.StringComparison]::OrdinalIgnoreCase) -ge 0)
        )
        $MatchesServer = (
            ($LaunchPort -eq $ApiPort -and $ProcCmd -match 'uvicorn\s+app\.main:app') -or
            ($LaunchPort -eq 3000 -and $ProcCmd -match 'next(?:[/\\]dist[/\\]bin[/\\]next)?.*(?:start|dev)')
        )
        if (-not ($BelongsToRepo -or $MatchesServer)) {
            throw "PORT_IN_USE_UNSAFE_PROCESS: Cổng $LaunchPort đang thuộc ứng dụng ngoài dự án (PID $OwnerPid)."
        }
        Stop-Process -Id $OwnerPid -Force -ErrorAction SilentlyContinue
    }
    for ($w = 0; $w -lt 16; $w++) {
        if (@(Get-NetTCPConnection -State Listen -LocalPort $LaunchPort -ErrorAction SilentlyContinue).Count -eq 0) {
            break
        }
        Start-Sleep -Milliseconds 500
    }
}

$UvicornArgs = @(
    "-m", "uvicorn", "app.main:app",
    "--reload",
    "--host", "127.0.0.1",
    "--port", "$ApiPort"
)

if ($ResolvedApiEnvFile -and ($IncludeDotEnvBase -or $OverrideParentEnv)) {
    $QuotedRunner = '"' + ($RunWithEnvScript -replace '"', '\"') + '"'
    $QuotedApiDir = '"' + ($ApiDir -replace '"', '\"') + '"'
    $QuotedEnvFile = '"' + ($ResolvedApiEnvFile -replace '"', '\"') + '"'
    $ApiArgs = @($QuotedRunner, "--cwd", $QuotedApiDir)
    if ($OverrideParentEnv) {
        $ApiArgs += "--override-parent"
    }
    $DefaultBaseDotEnv = Join-Path $RepoRoot ".env"
    if ($IncludeDotEnvBase -and (Test-Path -LiteralPath $DefaultBaseDotEnv -PathType Leaf)) {
        $QuotedBase = '"' + ($DefaultBaseDotEnv -replace '"', '\"') + '"'
        $ApiArgs += @("--base-env-file", $QuotedBase)
    }
    $ApiArgs += @("--env-file", $QuotedEnvFile, "--") + $UvicornArgs
    Write-Host "Nạp cấu hình Backend qua run-with-env.py từ: $([System.IO.Path]::GetFileName($ResolvedApiEnvFile))" -ForegroundColor DarkGray
}
elseif ($ResolvedApiEnvFile) {
    Write-Host "Nạp cấu hình Backend từ: $ResolvedApiEnvFile (biến môi trường process cha được ưu tiên hơn)" -ForegroundColor DarkGray
    $QuotedEnvFile = '"' + ($ResolvedApiEnvFile -replace '"', '\"') + '"'
    $ApiArgs = $UvicornArgs + @("--env-file", $QuotedEnvFile)
}
else {
    $ApiArgs = $UvicornArgs
    Write-Host "Không có file .env mặc định; Backend sử dụng biến môi trường process và giá trị mặc định." -ForegroundColor DarkGray
}

Write-Host "Đang khởi chạy Backend FastAPI tại http://127.0.0.1:$ApiPort ..." -ForegroundColor Cyan
$ApiProcess = Start-Process -FilePath $VenvPython `
    -ArgumentList $ApiArgs `
    -WorkingDirectory $ApiDir `
    -WindowStyle Hidden `
    -PassThru

$WebProcess = $null
if (-not $SkipWeb) {
    Write-Host "Đang khởi chạy Web App Next.js tại http://127.0.0.1:3000 ..." -ForegroundColor Cyan
    $WebProcess = Start-Process -FilePath "npm.cmd" `
        -ArgumentList "run", "dev" `
        -WorkingDirectory $WebDir `
        -WindowStyle Hidden `
        -PassThru
}

Write-Host "Nhấn Ctrl+C để dừng dịch vụ." -ForegroundColor Yellow

try {
    if ($WebProcess) {
        Wait-Process -Id $WebProcess.Id
    }
    else {
        Wait-Process -Id $ApiProcess.Id
    }
}
finally {
    if ($ApiProcess -and -not $ApiProcess.HasExited -and ($ProtectedRouterPids -notcontains $ApiProcess.Id)) {
        & taskkill.exe /PID $ApiProcess.Id /T /F 2>&1 | Out-Null
    }
    if ($WebProcess -and -not $WebProcess.HasExited -and ($ProtectedRouterPids -notcontains $WebProcess.Id)) {
        & taskkill.exe /PID $WebProcess.Id /T /F 2>&1 | Out-Null
    }
}
