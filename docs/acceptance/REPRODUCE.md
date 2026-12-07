# Hướng Dẫn Tái Lập Hệ Thống, Khởi Chạy Bảo Vệ & Khôi Phục — Bán Lẻ Thông Minh

> Hướng dẫn cài đặt từ mã nguồn sạch, thiết lập PostgreSQL/Admin, tái lập bộ dữ liệu tổng hợp `student_retail_v2_1`, khởi chạy đường chạy **Production Local ổn định cho buổi bảo vệ**, sao lưu/khôi phục và kiểm chứng. **Tuyệt đối không đưa mật khẩu, API key hoặc DSN chứa thông tin đăng nhập vào Git hay tài liệu chia sẻ.**

---

## 1. Yêu Cầu Môi Trường Đã Kiểm Chứng (Windows Cục Bộ)

- **Hệ điều hành:** Windows 11 / PowerShell 5.1+
- **Python:** `3.12+` *(đã kiểm chứng `3.12.6`)*
- **Node.js & npm:** Node `24+` *(đã kiểm chứng `v24.15.0`, npm `12.2.0`)*
- **PostgreSQL:** PostgreSQL 18 native (ví dụ cổng `5433`), tách riêng 2 database `retail_decision_ai` (ứng dụng) và `retail_decision_ai_test` (kiểm thử).
- **Trợ lý AI (tùy chọn):** Local OpenAI-compatible gateway loopback (`http://127.0.0.1:20128/v1`, **tuyệt đối không dừng tiến trình `9router` trên cổng `20128`**) hoặc `GEMINI_API_KEY` lưu riêng trong tệp ignored `.env.auth.local` (`GEMINI_GENERATION_ENABLED=false` nếu tắt AI).

---

## 2. Cài Đặt Dependencies Từ Mã Nguồn Sạch

Chạy từ thư mục gốc repository (`D:\luufilecode\DoAnTotNghiep`):

```powershell
# 1. Backend Python (.venv)
python -m venv services/api/.venv
.\services\api\.venv\Scripts\python.exe -m pip install -r services/api/requirements.txt -r services/api/requirements-ai.txt

# 2. Frontend Next.js (khuyên dùng npm ci theo package-lock.json)
Push-Location apps/web
npm.cmd ci
Pop-Location
```

---

## 3. Thiết Lập Cơ Sở Dữ Liệu, Migration & Tài Khoản Admin

1. Tạo tệp `.env.auth.local` an toàn (nhập mật khẩu PostgreSQL tương tác qua `getpass`, không lưu vào lịch sử lệnh):

```powershell
.\services\api\.venv\Scripts\python.exe scripts\configure-auth-db.py --host 127.0.0.1 --port 5433 --user postgres --create-dbs
```

2. Chạy toàn bộ Alembic migrations tới bản mới nhất (`20261128_0044`):

```powershell
.\services\api\.venv\Scripts\python.exe scripts\run-with-env.py --env-file .env.auth.local --cwd services\api -- -m alembic upgrade head
```

3. Khởi tạo tài khoản quản trị `admin` đầu tiên (**idempotent** — nếu `admin` đã tồn tại sẽ giữ nguyên mật khẩu và quyền hiện có):

```powershell
.\services\api\.venv\Scripts\python.exe scripts\run-with-env.py --env-file .env.auth.local --cwd services\api -- -m app.modules.auth.cli create-admin --username admin
```

---

## 4. Tái Tạo Bộ Dữ Liệu `student_retail_v2_1`, Nhập Dữ Liệu & Huấn Luyện Dự Báo

1. Tái tạo tất định bộ dữ liệu tổng hợp `v2.1` (`730` ngày liên tục `2024-11-24..2026-11-23`, `27` phần Sales + `products_master.csv` + `inventory_snapshot.csv`):

```powershell
.\services\api\.venv\Scripts\python.exe scripts\datasets\generate_student_retail.py --output data\sources\retail_student_pack_v2_1 --seed 42
```

2. Nhập tuần tự `29` tệp chuẩn (`products_master.csv` → `inventory_snapshot.csv` → `27` tệp `sales/sales_part_*.csv`) vào namespace `student_retail_v2_1` và tự động publish Gold:

```powershell
.\services\api\.venv\Scripts\python.exe scripts\datasets\import_pack_to_namespace.py --pack-dir data\sources\retail_student_pack_v2_1 --namespace student_retail_v2_1 --env-file .env.auth.local
```

3. Bổ sung vào `.env.auth.local` các biến chỉ định namespace & thư mục phân tích:

```ini
SALES_DEFAULT_NAMESPACE=student_retail_v2_1
SALES_DEFAULT_CLASSIFICATION=DEMO_SYNTHETIC_DATA
LAKEHOUSE_DIR=data/lake/student_retail_v2_1
METADATA_DIR=data/metadata/student_retail_v2_1
QUALITY_DIR=data/quality/student_retail_v2_1
FORECAST_MODELS_DIR=data/models/student_retail_v2_1
ANALYTICS_SOURCE_MODE=gold
```

4. Huấn luyện mô hình dự báo từ snapshot Gold đang kích hoạt (`missing_day_policy=reject`):

```powershell
# Bộ tổng toàn hệ thống (v1, tương thích báo cáo revenue_forecast_7d)
.\services\api\.venv\Scripts\python.exe scripts\run-with-env.py --env-file .env.auth.local --cwd services\api -- -m app.ml.cli train --active-snapshot --models-dir data/models/student_retail_v2_1 --seed 42
```

- Để tạo hoặc cập nhật **bộ dự báo đa phạm vi 4-fold CV (v2, dùng trên `/dashboard` và `/forecasting`)**, đăng nhập quyền Quản trị viên và bấm nút **Cập nhật dự báo nền** trên màn hình `/forecasting` (hoặc gọi `POST /api/v1/forecasting/scoped/train` với phiên đăng nhập hợp lệ).

---

## 5. Đường Chạy Ổn Định Cho Buổi Bảo Vệ (Khuyên Dùng)

URL Cloudflare Quick Tunnel (`trycloudflare.com`) chỉ mang tính tạm thời theo phiên và có thể đổi sau khi khởi động lại. Cho buổi bảo vệ đồ án, **chạy bản Production Local ổn định** bằng cờ `-LocalOnly`:

```powershell
# Biên dịch lại Next.js production và khởi chạy cục bộ ổn định trên :8000 & :3000 (không mở tunnel)
.\scripts\deploy-public.ps1 -ApiEnvFile .env.auth.local -ReplaceExisting -RebuildWeb -LocalOnly

# Khởi chạy nhanh khi bản .next đã biên dịch sẵn:
.\scripts\deploy-public.ps1 -ApiEnvFile .env.auth.local -ReplaceExisting -LocalOnly
```

- **Web App (giao diện duy nhất):** `http://127.0.0.1:3000` (`/login`)
- **Backend FastAPI nội bộ:** `http://127.0.0.1:8000` (`/health/ready`, `/docs`)
- Script tự xác minh PID/đường dẫn dự án trước khi dừng tiến trình cũ trên `:3000`/`:8000` và **bảo vệ tuyệt đối cổng `20128` (`9router`)** cùng mọi ứng dụng ngoài dự án.
- Khi cần phát triển nóng (`next dev` + `uvicorn --reload`), dùng `.\scripts\dev.ps1 -ApiEnvFile .env.auth.local`.
- Khi cần mở liên kết HTTPS tạm thời để chia sẻ từ xa, bỏ cờ `-LocalOnly`: `.\scripts\deploy-public.ps1 -ApiEnvFile .env.auth.local -ReplaceExisting`.

---

## 6. Sao Lưu, Khôi Phục & Xác Minh Chất Lượng

### 6.1. Sao lưu và khôi phục PostgreSQL 18 (lưu ngoài thư mục Git, không ghi mật khẩu vào lệnh/log)

```powershell
# Tạo thư mục sao lưu cục bộ bên ngoài Git
$BackupDir = Join-Path $env:TEMP "retail-decision-ai-backups"
New-Item -ItemType Directory -Path $BackupDir -Force | Out-Null
$DumpFile = Join-Path $BackupDir ("retail_decision_ai_" + (Get-Date -Format "yyyyMMdd_HHmmss") + ".dump")

# Sao lưu định dạng custom (-Fc); nhập mật khẩu tương tác khi pg_dump hỏi (hoặc dùng PGPASSFILE)
& "C:\Program Files\PostgreSQL\18\bin\pg_dump.exe" -h 127.0.0.1 -p 5433 -U postgres -d retail_decision_ai -Fc -f $DumpFile

# Kiểm tra danh mục đối tượng trong tệp sao lưu (chỉ đọc, không ghi đè DB hiện hành)
& "C:\Program Files\PostgreSQL\18\bin\pg_restore.exe" -l $DumpFile | Select-Object -First 20

# Khôi phục sang một database đích sạch khi cần diễn tập/phục hồi:
# & "C:\Program Files\PostgreSQL\18\bin\pg_restore.exe" -h 127.0.0.1 -p 5433 -U postgres -d <target_db> --clean --if-exists $DumpFile
```

> Ngoài bản sao lưu PostgreSQL, khi chuyển máy có thể đóng gói kèm `data\lake\student_retail_v2_1`, `data\metadata\student_retail_v2_1`, `data\quality\student_retail_v2_1` và `data\models\student_retail_v2_1` (hoặc tái sinh lại từ mục 4). Lịch sử diễn tập khôi phục cũng được theo dõi trong màn hình **Vận hành** (`/ops`).

### 6.2. Quét bảo mật secret & cổng kiểm thử toàn hệ thống

```powershell
# 1. Quét rò rỉ secret / mật khẩu / key trước khi lưu mốc Git
.\services\api\.venv\Scripts\python.exe scripts\ops_security_scan.py

# 2. Xác minh sẵn sàng phát hành
.\services\api\.venv\Scripts\python.exe scripts\ops_verify_release.py

# 3. Kiểm thử Web (unit + lint + typecheck)
Push-Location apps\web
npm.cmd run test:unit
npm.cmd run lint
npm.cmd run typecheck
Pop-Location

# 4. Kiểm thử Backend toàn bộ (dùng TEST_DATABASE_URL trong .env.auth.local)
.\services\api\.venv\Scripts\python.exe scripts\run-with-env.py --env-file .env.auth.local --cwd services\api -- -m pytest -q
```

> Lưu ý: Để cập nhật bản đồ phụ thuộc mã nguồn nội bộ (`graphify-out/`, bị ignore khỏi Git) sau các đợt sửa lớn, chạy `graphify` ở chế độ cục bộ `--code-only` (xem `.agents/skills/graphify/SKILL.md`). Sơ đồ kiến trúc, luồng dữ liệu và bảng cốt lõi phục vụ báo cáo đồ án được lưu phiên bản ổn định tại [THESIS_SYSTEM_DIAGRAMS.md](../THESIS_SYSTEM_DIAGRAMS.md).
