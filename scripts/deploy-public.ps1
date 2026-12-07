#Requires -Version 5.1
<#
.SYNOPSIS
    Triển khai Bán Lẻ Thông Minh trên PC Server (FastAPI :8000 + Next.js production :3000),
    hỗ trợ chế độ chạy cục bộ ổn định (-LocalOnly, khuyên dùng cho buổi bảo vệ đồ án)
    hoặc mở đường dẫn HTTPS công khai qua Cloudflare Quick Tunnel (trycloudflare.com).
.PARAMETER ApiEnvFile
    File biến môi trường ưu tiên cho Backend FastAPI (mặc định: .env.auth.local, tự động kết hợp nền .env nếu có).
.PARAMETER TunnelProtocol
    Giao thức kết nối Cloudflare Tunnel (mặc định: http2 để tránh lỗi timeout UDP/QUIC trên Windows).
.PARAMETER LocalOnly
    Chỉ khởi chạy bản Production Local ổn định tại http://127.0.0.1:3000 và 127.0.0.1:8000,
    không khởi chạy Cloudflare Quick Tunnel tạm thời.
.PARAMETER ReplaceExisting
    Tự động dừng an toàn đúng tiến trình thuộc dự án đang giữ cổng 3000/8000 trước khi khởi chạy lại
    (tuyệt đối không chạm cổng 20128 của 9router hay ứng dụng ngoài dự án).
.PARAMETER RebuildWeb
    Bắt buộc chạy lại `npm.cmd run build` trước khi khởi chạy Next.js production server.
.PARAMETER SkipBaseDotEnv
    Không nạp nền `<repo>/.env` trước `-ApiEnvFile`.
#>
[CmdletBinding()]
param(
    [string]$ApiEnvFile = ".env.auth.local",
    [ValidateSet("http2", "quic", "auto")]
    [string]$TunnelProtocol = "http2",
    [switch]$LocalOnly,
    [switch]$ReplaceExisting,
    [switch]$ForceNewTunnel,
    [switch]$RebuildWeb,
    [switch]$SkipBaseDotEnv
)

$ErrorActionPreference = "Stop"

$RepoRoot = Split-Path -Parent $PSScriptRoot
$RepoRootFull = [System.IO.Path]::GetFullPath($RepoRoot).TrimEnd('\')
$ApiDir = Join-Path $RepoRoot "services\api"
$WebDir = Join-Path $RepoRoot "apps\web"
$VenvPython = Join-Path $ApiDir ".venv\Scripts\python.exe"
$RunWithEnvScript = Join-Path $RepoRoot "scripts\run-with-env.py"
$DefaultBaseEnv = Join-Path $RepoRoot ".env"
$ResolvedEnv = if ([System.IO.Path]::IsPathRooted($ApiEnvFile)) {
    [System.IO.Path]::GetFullPath($ApiEnvFile)
} else {
    [System.IO.Path]::GetFullPath((Join-Path $RepoRoot $ApiEnvFile))
}

if (-not (Test-Path -LiteralPath $VenvPython -PathType Leaf)) {
    throw "Chưa tìm thấy Python venv tại '$VenvPython'."
}
if (-not (Test-Path -LiteralPath $RunWithEnvScript -PathType Leaf)) {
    throw "Chưa tìm thấy công cụ nạp môi trường tại '$RunWithEnvScript'."
}
if (-not (Test-Path -LiteralPath $ResolvedEnv -PathType Leaf)) {
    throw "Chưa tìm thấy file env tại '$ResolvedEnv'."
}

$CloudflaredExe = $null
if (-not $LocalOnly) {
    $CloudflaredCmd = Get-Command "cloudflared" -ErrorAction SilentlyContinue
    $CloudflaredExe = if ($CloudflaredCmd) {
        $CloudflaredCmd.Source
    } elseif (Test-Path -LiteralPath "C:\Program Files (x86)\cloudflared\cloudflared.exe" -PathType Leaf) {
        "C:\Program Files (x86)\cloudflared\cloudflared.exe"
    } else {
        throw "Chưa tìm thấy cloudflared.exe trên máy (truyền -LocalOnly nếu chỉ chạy cục bộ)."
    }
}

function ConvertTo-QuotedArg([string]$RawArg) {
    return '"' + ($RawArg -replace '"', '\"') + '"'
}

$LogDir = Join-Path $env:TEMP "retail-decision-ai-deploy"
New-Item -ItemType Directory -Path $LogDir -Force | Out-Null
$StatusPath = Join-Path $LogDir "current_deploy.json"

# Protected 9router PIDs on port 20128 — NEVER stop or touch under any circumstance!
$ProtectedRouterPids = @(
    Get-NetTCPConnection -State Listen -LocalPort 20128 -ErrorAction SilentlyContinue |
    Select-Object -ExpandProperty OwningProcess -Unique
)

$ReusedPublicUrl = $null
$ReusedCfPid = 0
if ($ReplaceExisting -and (Test-Path -LiteralPath $StatusPath -PathType Leaf)) {
    try {
        $PrevStatus = Get-Content -LiteralPath $StatusPath -Raw -ErrorAction SilentlyContinue | ConvertFrom-Json
        $OldCfPid = if ($PrevStatus -and $PrevStatus.cloudflared_pid) { [int]$PrevStatus.cloudflared_pid } else { 0 }
        $OldPubUrl = if ($PrevStatus -and $PrevStatus.public_url) { [string]$PrevStatus.public_url } else { "" }
        if ($OldCfPid -gt 4 -and $OldCfPid -ne $PID -and ($ProtectedRouterPids -notcontains $OldCfPid)) {
            $OldCfCim = Get-CimInstance Win32_Process -Filter "ProcessId = $OldCfPid" -ErrorAction SilentlyContinue
            if ($OldCfCim -and [string]$OldCfCim.CommandLine -match 'cloudflared.*--url\s+http://127\.0\.0\.1:3000') {
                if (-not $LocalOnly -and -not $ForceNewTunnel -and $OldPubUrl -match '^https://[a-z0-9-]+\.trycloudflare\.com$') {
                    $ReusedPublicUrl = $OldPubUrl
                    $ReusedCfPid = $OldCfPid
                    Write-Host "Tái sử dụng Cloudflare Tunnel đang mở ($ReusedPublicUrl, PID $ReusedCfPid)..." -ForegroundColor Green
                } else {
                    Write-Host "Đang đóng tiến trình Cloudflare Tunnel cũ của dự án (PID $OldCfPid)..." -ForegroundColor Yellow
                    Stop-Process -Id $OldCfPid -Force -ErrorAction SilentlyContinue
                }
            }
        }
    } catch {
        # Ignore unreadable stale status metadata
    }
}

# Verify canonical local ports 3000 and 8000 (strictly never touch port 20128)
foreach ($Port in @(3000, 8000)) {
    $Listeners = @(Get-NetTCPConnection -State Listen -LocalPort $Port -ErrorAction SilentlyContinue)
    if ($Listeners.Count -eq 0) {
        continue
    }
    if (-not $ReplaceExisting) {
        throw "PORT_IN_USE: Cổng $Port đang bận. Truyền -ReplaceExisting hoặc dừng tiến trình dự án cũ trước khi triển khai lại."
    }

    $OwnerPids = @($Listeners | Select-Object -ExpandProperty OwningProcess -Unique)
    foreach ($OwnerPid in $OwnerPids) {
        if ($OwnerPid -le 4 -or $OwnerPid -eq $PID -or ($ProtectedRouterPids -contains $OwnerPid)) {
            throw "PORT_IN_USE_PROTECTED: Cổng $Port gắn với tiến trình được bảo vệ (PID $OwnerPid). Từ chối dừng."
        }
        $CimProc = Get-CimInstance Win32_Process -Filter "ProcessId = $OwnerPid" -ErrorAction SilentlyContinue
        if (-not $CimProc) {
            continue
        }
        $ProcExe = [string]$CimProc.ExecutablePath
        $ProcCmd = [string]$CimProc.CommandLine
        if ($ProcExe -match '9router' -or $ProcCmd -match '9router|20128') {
            throw "PORT_IN_USE_PROTECTED_9ROUTER: Phát hiện dấu hiệu 9router tại PID $OwnerPid. Tuyệt đối không dừng!"
        }
        $BelongsToRepo = (
            ($ProcExe -and $ProcExe.StartsWith($RepoRootFull, [System.StringComparison]::OrdinalIgnoreCase)) -or
            ($ProcCmd -and $ProcCmd.IndexOf($RepoRootFull, [System.StringComparison]::OrdinalIgnoreCase) -ge 0)
        )
        $MatchesProjectServer = (
            ($Port -eq 8000 -and $ProcCmd -match 'uvicorn\s+app\.main:app') -or
            ($Port -eq 3000 -and $ProcCmd -match 'next(?:[/\\]dist[/\\]bin[/\\]next)?.*(?:start|dev)')
        )
        if (-not ($BelongsToRepo -or $MatchesProjectServer)) {
            throw "PORT_IN_USE_UNSAFE_PROCESS: Cổng $Port đang do tiến trình ngoài dự án giữ (PID $OwnerPid). Từ chối tự động dừng."
        }

        $ParentPid = [int]$CimProc.ParentProcessId
        Write-Host "Đang dừng tiến trình dự án cũ trên cổng $Port (PID $OwnerPid)..." -ForegroundColor Yellow
        Stop-Process -Id $OwnerPid -Force -ErrorAction SilentlyContinue
        if ($ParentPid -gt 4 -and $ParentPid -ne $PID -and ($ProtectedRouterPids -notcontains $ParentPid)) {
            $ParentCim = Get-CimInstance Win32_Process -Filter "ProcessId = $ParentPid" -ErrorAction SilentlyContinue
            if ($ParentCim -and [string]$ParentCim.CommandLine -match 'run-with-env\.py') {
                Stop-Process -Id $ParentPid -Force -ErrorAction SilentlyContinue
            }
        }
    }

    $PortFreed = $false
    for ($w = 0; $w -lt 20; $w++) {
        $StillListening = @(Get-NetTCPConnection -State Listen -LocalPort $Port -ErrorAction SilentlyContinue)
        if ($StillListening.Count -eq 0) {
            $PortFreed = $true
            break
        }
        Start-Sleep -Milliseconds 500
    }
    if (-not $PortFreed) {
        throw "PORT_STILL_BUSY: Cổng $Port vẫn chưa giải phóng sau khi dừng tiến trình cũ."
    }
}

# Ensure Next.js production build exists
$BuildIdPath = Join-Path $WebDir ".next\BUILD_ID"
if ($RebuildWeb -or -not (Test-Path -LiteralPath $BuildIdPath -PathType Leaf)) {
    Write-Host "Đang biên dịch bản production Next.js..." -ForegroundColor Cyan
    # Clear stale generated validator types after :3000 has stopped so deleted routes do not fail next build
    foreach ($StaleSub in @(".next\dev", ".next\types")) {
        $StalePath = [System.IO.Path]::GetFullPath((Join-Path $WebDir $StaleSub))
        if ($StalePath.StartsWith($WebDir, [System.StringComparison]::OrdinalIgnoreCase) -and (Test-Path -LiteralPath $StalePath)) {
            Remove-Item -LiteralPath $StalePath -Recurse -Force -ErrorAction SilentlyContinue
        }
    }
    Push-Location $WebDir
    $PrevEap = $ErrorActionPreference
    try {
        $ErrorActionPreference = "Continue"
        & npm.cmd run build
        if ($LASTEXITCODE -ne 0) {
            throw "next build thất bại với mã lỗi $LASTEXITCODE."
        }
    } finally {
        $ErrorActionPreference = $PrevEap
        Pop-Location
    }
}

$RunTag = Get-Date -Format "yyyyMMdd_HHmmss"
$CfOut = Join-Path $LogDir "cloudflared_$RunTag.out.log"
$CfErr = Join-Path $LogDir "cloudflared_$RunTag.err.log"
$ApiOut = Join-Path $LogDir "api_$RunTag.out.log"
$ApiErr = Join-Path $LogDir "api_$RunTag.err.log"
$WebOut = Join-Path $LogDir "web_$RunTag.out.log"
$WebErr = Join-Path $LogDir "web_$RunTag.err.log"

$CfProc = $null
$ApiProc = $null
$WebProc = $null

try {
    $PublicUrl = if ($LocalOnly) { $null } else { $ReusedPublicUrl }
    $TunnelStatus = if ($LocalOnly) { "LOCAL_ONLY" } elseif ($ReusedPublicUrl) { "ACTIVE_REUSED" } else { "PENDING" }

    if (-not $LocalOnly -and -not $PublicUrl) {
        # 1. Start Cloudflare Quick Tunnel with retry/backoff on transient 429 Tunnelstore rate limit
        $Backoffs = @(6, 12, 20)
        for ($attempt = 1; $attempt -le 4; $attempt++) {
            $AttemptCfOut = Join-Path $LogDir "cloudflared_${RunTag}_try${attempt}.out.log"
            $AttemptCfErr = Join-Path $LogDir "cloudflared_${RunTag}_try${attempt}.err.log"
            Write-Host "Đang khởi tạo Cloudflare Tunnel ($TunnelProtocol, lần $attempt/4) tới http://127.0.0.1:3000 ..." -ForegroundColor Cyan
            $CfProc = Start-Process -FilePath $CloudflaredExe `
                -ArgumentList "tunnel", "--no-autoupdate", "--protocol", $TunnelProtocol, "--url", "http://127.0.0.1:3000" `
                -WindowStyle Hidden `
                -RedirectStandardOutput $AttemptCfOut `
                -RedirectStandardError $AttemptCfErr `
                -PassThru

            $RateLimited429 = $false
            for ($i = 0; $i -lt 45; $i++) {
                if ($CfProc.HasExited) {
                    $errText = if (Test-Path $AttemptCfErr) { (Get-Content $AttemptCfErr -Tail 25) -join "`n" } else { "" }
                    if ($errText -match 'status 429|Tunnelstore request failed') {
                        $RateLimited429 = $true
                        break
                    }
                    throw "cloudflared thoát sớm (exit $($CfProc.ExitCode)): $errText"
                }
                foreach ($logFile in @($AttemptCfErr, $AttemptCfOut)) {
                    if (Test-Path $logFile) {
                        $content = Get-Content -LiteralPath $logFile -Raw -ErrorAction SilentlyContinue
                        if ($content -match '(https://[a-z0-9-]+\.trycloudflare\.com)') {
                            $PublicUrl = $matches[1]
                            $TunnelStatus = "ACTIVE"
                            break
                        }
                    }
                }
                if ($PublicUrl) { break }
                Start-Sleep -Seconds 1
            }

            if ($PublicUrl) {
                break
            }

            if ($CfProc -and -not $CfProc.HasExited -and ($ProtectedRouterPids -notcontains $CfProc.Id)) {
                Stop-Process -Id $CfProc.Id -Force -ErrorAction SilentlyContinue
            }
            $CfProc = $null

            if ($RateLimited429 -and $attempt -le $Backoffs.Count) {
                $waitSec = $Backoffs[$attempt - 1]
                Write-Host "Cloudflare Quick Tunnel tạm giới hạn tần suất (HTTP 429). Chờ ${waitSec}s để thử lại..." -ForegroundColor Yellow
                Start-Sleep -Seconds $waitSec
                continue
            } elseif ($RateLimited429) {
                $TunnelStatus = "RATE_LIMITED_429_LOCAL_ONLY"
                Write-Host "WARN: Cloudflare trycloudflare.com đang giới hạn cấp Quick Tunnel (HTTP 429); tiếp tục khởi chạy bản Production Local :8000 & :3000." -ForegroundColor Yellow
                break
            }
        }
    }

    $AllowedOrigins = if ($PublicUrl) {
        "$PublicUrl,http://127.0.0.1:3000,http://localhost:3000"
    } else {
        "http://127.0.0.1:3000,http://localhost:3000"
    }
    if ($PublicUrl) {
        Write-Host "PUBLIC_URL=$PublicUrl" -ForegroundColor Green
    } elseif ($LocalOnly) {
        Write-Host "MODE=LOCAL_ONLY (http://127.0.0.1:3000)" -ForegroundColor Green
    } else {
        Write-Host "PUBLIC_URL=LOCAL_ONLY_429" -ForegroundColor Yellow
    }

    # 2. Start FastAPI Backend on 127.0.0.1:8000 merging .env (if present) + -ApiEnvFile in memory,
    #    overriding any stale GEMINI_*/SALES_*/ANALYTICS_* in parent PowerShell without logging secrets!
    $env:CORS_ORIGINS = $AllowedOrigins
    $ApiArgList = @(
        (ConvertTo-QuotedArg $RunWithEnvScript),
        "--cwd", (ConvertTo-QuotedArg $ApiDir),
        "--override-parent",
        "--preserve-parent", "CORS_ORIGINS"
    )
    if (-not $SkipBaseDotEnv -and (Test-Path -LiteralPath $DefaultBaseEnv -PathType Leaf)) {
        $ApiArgList += @("--base-env-file", (ConvertTo-QuotedArg $DefaultBaseEnv))
        Write-Host "Đang khởi chạy Backend FastAPI (127.0.0.1:8000, kết hợp nền .env + $([System.IO.Path]::GetFileName($ResolvedEnv)))..." -ForegroundColor Cyan
    } else {
        Write-Host "Đang khởi chạy Backend FastAPI (127.0.0.1:8000, cấu hình $([System.IO.Path]::GetFileName($ResolvedEnv)))..." -ForegroundColor Cyan
    }
    $ApiArgList += @(
        "--env-file", (ConvertTo-QuotedArg $ResolvedEnv),
        "--", "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", "8000"
    )

    $ApiProc = Start-Process -FilePath $VenvPython `
        -ArgumentList $ApiArgList `
        -WorkingDirectory $ApiDir `
        -WindowStyle Hidden `
        -RedirectStandardOutput $ApiOut `
        -RedirectStandardError $ApiErr `
        -PassThru

    $ApiReady = $false
    for ($i = 0; $i -lt 35; $i++) {
        if ($ApiProc.HasExited) {
            $errText = if (Test-Path $ApiErr) { (Get-Content $ApiErr -Tail 25) -join "`n" } else { "" }
            throw "FastAPI thoát sớm (exit $($ApiProc.ExitCode)): $errText"
        }
        try {
            $resp = Invoke-WebRequest -Uri "http://127.0.0.1:8000/health" -UseBasicParsing -TimeoutSec 2
            if ($resp.StatusCode -eq 200) {
                $ApiReady = $true
                break
            }
        } catch {
            Start-Sleep -Seconds 1
        }
    }
    if (-not $ApiReady) {
        throw "FastAPI không phản hồi /health sau 35 giây."
    }
    Write-Host "API_READY=http://127.0.0.1:8000/health" -ForegroundColor Green

    # 3. Start Next.js Production Server on 127.0.0.1:3000 with APP_ORIGIN including public HTTPS + local HTTP
    $env:NODE_ENV = "production"
    $env:API_INTERNAL_BASE_URL = "http://127.0.0.1:8000"
    $env:APP_ORIGIN = $AllowedOrigins
    Write-Host "Đang khởi chạy Web App Next.js production (127.0.0.1:3000)..." -ForegroundColor Cyan
    $WebProc = Start-Process -FilePath "npm.cmd" `
        -ArgumentList "run", "start" `
        -WorkingDirectory $WebDir `
        -WindowStyle Hidden `
        -RedirectStandardOutput $WebOut `
        -RedirectStandardError $WebErr `
        -PassThru

    $WebReady = $false
    for ($i = 0; $i -lt 25; $i++) {
        if ($WebProc.HasExited) {
            $errText = if (Test-Path $WebErr) { (Get-Content $WebErr -Tail 25) -join "`n" } else { "" }
            throw "Next.js thoát sớm (exit $($WebProc.ExitCode)): $errText"
        }
        try {
            $resp = Invoke-WebRequest -Uri "http://127.0.0.1:3000/login" -UseBasicParsing -TimeoutSec 2
            if ($resp.StatusCode -eq 200) {
                $WebReady = $true
                break
            }
        } catch {
            Start-Sleep -Seconds 1
        }
    }
    if (-not $WebReady) {
        throw "Next.js không phản hồi /login sau 25 giây."
    }
    Write-Host "WEB_READY=http://127.0.0.1:3000/login" -ForegroundColor Green

    # Write non-secret runtime status metadata
    $EffectiveCfPid = if ($CfProc) { $CfProc.Id } else { $ReusedCfPid }
    $StatusInfo = [ordered]@{
        public_url = $PublicUrl
        login_url = if ($PublicUrl) { "$PublicUrl/login" } else { $null }
        local_url = "http://127.0.0.1:3000/login"
        api_health_url = "http://127.0.0.1:8000/health"
        tunnel_status = $TunnelStatus
        tunnel_protocol = $TunnelProtocol
        cloudflared_pid = $EffectiveCfPid
        api_pid = $ApiProc.Id
        web_pid = $WebProc.Id
        started_at = (Get-Date -Format "o")
    }
    $StatusInfo | ConvertTo-Json | Set-Content -LiteralPath $StatusPath -Encoding UTF8

    Write-Host "DEPLOY_READY=TRUE" -ForegroundColor Green
    Write-Host "STATUS_FILE=$StatusPath"
    if ($LocalOnly) {
        Write-Host "Nhấn Ctrl+C để dừng dịch vụ Production Local (:8000 & :3000)." -ForegroundColor Yellow
    } else {
        Write-Host "Nhấn Ctrl+C để dừng dịch vụ và đóng đường hầm công khai." -ForegroundColor Yellow
    }

    # Keep parent process alive while managed API & Web (and CfProc if owned) run
    while ((-not $CfProc -or -not $CfProc.HasExited) -and -not $ApiProc.HasExited -and -not $WebProc.HasExited) {
        Start-Sleep -Seconds 2
    }
} finally {
    foreach ($p in @($WebProc, $ApiProc, $CfProc)) {
        if ($p -and -not $p.HasExited -and ($ProtectedRouterPids -notcontains $p.Id)) {
            & taskkill.exe /PID $p.Id /T /F 2>&1 | Out-Null
        }
    }
}
