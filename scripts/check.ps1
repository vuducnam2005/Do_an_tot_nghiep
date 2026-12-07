#Requires -Version 5.1
<#
.SYNOPSIS
    Chạy kiểm tra toàn bộ dự án: Backend pytest (bao gồm PostgreSQL integration gate), Frontend unit, lint, typecheck và production build.
.PARAMETER EnvFile
    Đường dẫn tới file env dùng riêng cho kiểm thử Backend (ví dụ `.env.auth.local`), nạp an toàn bằng Python dotenv (không parse/eval trong PowerShell).
.PARAMETER UnitOnly
    Chỉ chạy unit/contract tests không cần PostgreSQL (`-m "not postgres_integration"`). Không dùng kết quả `-UnitOnly` để nghiệm thu Auth/PG thật.
#>
[CmdletBinding()]
param(
    [string]$EnvFile = "",
    [switch]$UnitOnly
)

$ErrorActionPreference = "Stop"

$RepoRoot = Split-Path -Parent $PSScriptRoot
$ApiDir = Join-Path $RepoRoot "services\api"
$WebDir = Join-Path $RepoRoot "apps\web"
$MobileDir = Join-Path $RepoRoot "apps\mobile"
$VenvPython = Join-Path $ApiDir ".venv\Scripts\python.exe"

if (-not (Test-Path $VenvPython)) {
    Write-Error "Thiếu môi trường ảo Python tại '$VenvPython'. Vui lòng cài đặt dependencies trước."
}

if (-not (Test-Path (Join-Path $WebDir "node_modules"))) {
    Write-Error "Thiếu thư mục 'apps/web/node_modules'. Vui lòng chạy 'npm.cmd install' trong apps/web."
}

if (-not (Test-Path (Join-Path $MobileDir "node_modules"))) {
    Write-Error "Thiếu thư mục 'apps/mobile/node_modules'. Vui lòng chạy 'npm.cmd install' trong apps/mobile."
}

$ResolvedEnvFile = ""
if (-not [string]::IsNullOrWhiteSpace($EnvFile)) {
    $TrimmedEnv = $EnvFile.Trim()
    $Candidate = if ([System.IO.Path]::IsPathRooted($TrimmedEnv)) {
        $TrimmedEnv
    }
    else {
        Join-Path $RepoRoot $TrimmedEnv
    }
    if (-not (Test-Path -LiteralPath $Candidate -PathType Leaf)) {
        Write-Error "ENV_FILE_NOT_FOUND: Không tìm thấy file env theo tham số -EnvFile tại '$Candidate'."
    }
    $ResolvedEnvFile = (Resolve-Path -LiteralPath $Candidate).Path
}

Write-Host "`n[1/7] Chạy Backend pytest..." -ForegroundColor Cyan
if ($UnitOnly) {
    Write-Warning "UNIT-ONLY MODE: Bỏ qua marker 'postgres_integration'. Kết quả này KHÔNG hợp lệ để nghiệm thu Auth/PostgreSQL thật."
}

$PyRunner = @'
import os, subprocess, sys
from pathlib import Path
from dotenv import dotenv_values

unit_only = sys.argv[1] == "1"
env_file = sys.argv[2] if len(sys.argv) > 2 else ""
env = os.environ.copy()

if env_file:
    loaded = dotenv_values(Path(env_file))
    for k, v in loaded.items():
        if v is not None and not env.get(k):
            env[k] = v

if not unit_only and not env.get("TEST_DATABASE_URL", "").strip():
    print(
        "PENDING_USER_ACTION: Full check yêu cầu TEST_DATABASE_URL (database PostgreSQL kiểm thử tách biệt).\n"
        "Hãy cấu hình tại terminal cục bộ bằng:\n"
        "  .\\services\\api\\.venv\\Scripts\\python.exe scripts\\configure-auth-db.py --create-dbs\n"
        "Rồi chạy lại: .\\scripts\\check.ps1 -EnvFile .env.auth.local\n"
        "(Hoặc chạy riêng kiểm thử không cần DB bằng: .\\scripts\\check.ps1 -UnitOnly)",
        file=sys.stderr,
    )
    raise SystemExit(1)

cmd = [sys.executable, "-m", "pytest", "-v", "--strict-markers"]
if unit_only:
    cmd.extend(["-m", "not postgres_integration"])

proc = subprocess.run(cmd, env=env)
raise SystemExit(proc.returncode)
'@

Push-Location $ApiDir
try {
    $UnitFlag = if ($UnitOnly) { "1" } else { "0" }
    $PyRunner | & $VenvPython - $UnitFlag $ResolvedEnvFile
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
}
finally {
    Pop-Location
}

Write-Host "`n[2/7] Chạy Frontend unit tests..." -ForegroundColor Cyan
Push-Location $WebDir
try {
    & npm.cmd run test:unit
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

    Write-Host "`n[3/7] Chạy Frontend lint..." -ForegroundColor Cyan
    & npm.cmd run lint
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

    Write-Host "`n[4/7] Chạy Frontend typecheck..." -ForegroundColor Cyan
    & npm.cmd run typecheck
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

    Write-Host "`n[5/7] Chạy Frontend build..." -ForegroundColor Cyan
    & npm.cmd run build
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
}
finally {
    Pop-Location
}

Write-Host "`n[6/7] Chạy Mobile unit tests & typecheck..." -ForegroundColor Cyan
Push-Location $MobileDir
try {
    & npm.cmd run test:unit
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

    & npm.cmd run typecheck
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
}
finally {
    Pop-Location
}

Write-Host "`n[7/7] Kiểm tra cấu hình Docker Compose cô lập..." -ForegroundColor Cyan
if (Get-Command docker -ErrorAction SilentlyContinue) {
    Push-Location $RepoRoot
    try {
        $env:STAGING_PG_PASSWORD = "retail_ci_password"
        $env:STAGING_DATABASE_URL = "postgresql+psycopg://retail_ci:retail_ci_password@postgres-staging:5432/retail_decision_ai_staging"
        $env:STAGING_SOURCE_SECRET_KEY = "retail_ci_password"
        & docker compose -f infra/compose.staging.yml config | Out-Null
        if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

        $env:LAKEHOUSE_CATALOG_PG_PASSWORD = "retail_ci_password"
        $env:LAKEHOUSE_S3_ACCESS_KEY = "retail_ci_access"
        $env:LAKEHOUSE_S3_SECRET_KEY = "retail_ci_secret_password"
        & docker compose -f infra/compose.lakehouse-iceberg.yml config | Out-Null
        if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
    }
    finally {
        Pop-Location
    }
}
else {
    Write-Warning "Không tìm thấy Docker CLI trên máy cục bộ; bỏ qua kiểm tra cú pháp compose."
}

if ($UnitOnly) {
    Write-Host "`nKiểm tra UNIT-ONLY ĐẠT (lưu ý: PostgreSQL integration gate chưa chạy)." -ForegroundColor Yellow
}
else {
    Write-Host "`nTất cả kiểm tra (bao gồm PostgreSQL Auth integration gate) đều ĐẠT." -ForegroundColor Green
}
