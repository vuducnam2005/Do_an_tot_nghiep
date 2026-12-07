# Bán Lẻ Thông Minh

> **Trạng thái mới nhất — THESIS-FOCUS-CLEANUP (`READY_FOR_USER_REVIEW` · `UI_VERIFIED` · `CLEANUP_VERIFIED` · `AI_LOCAL_VERIFIED` · `AI_LIVE_DEPLOY_VERIFIED` · `DEPLOYED_VERIFIED`, Run ID `TFC_20261206_2216`, 2026-12-07 — chưa tự gán `USER_APPROVED`):** Hệ thống **Bán Lẻ Thông Minh** *(tên đề tài: “Xây dựng hệ thống hỗ trợ phân tích dữ liệu và ra quyết định trong kinh doanh bán lẻ tích hợp trí tuệ nhân tạo”)* đã được thu gọn đúng trọng tâm chuỗi nghiệp vụ lõi: **Nhập dữ liệu → Kiểm tra/chuẩn hóa → Sản phẩm & Tồn kho → Phân tích → Dự báo → Hỗ trợ quyết định → Giải thích bằng AI → Báo cáo & Xuất tệp**. Thanh điều hướng tổ chức thành **6 nhóm theo phân quyền** (`Tổng quan`, `Dữ liệu & Sản phẩm`, `Phân tích & Báo cáo`, `Dự báo & Quyết định`, `Trợ lý AI`, `Quản trị`, tối đa `13` mục cho `admin` / `7` mục cho `viewer`), hợp nhất các màn hình trùng lặp (`/decisions`, `/assistant`, `/ops`) kèm redirect giữ query, đưa `5` phân hệ vận hành mở rộng xuống truy cập theo ngữ cảnh, xóa `4` giao diện ngoài trọng tâm (`customers`, `marketing`, `product-recommendations`, `experiments` → `404`) cùng `6` thẻ Dashboard thừa (giảm `51 → 20` lượt API trên Dashboard Admin, `-60,8%`), đồng thời bảo toàn 100% PostgreSQL (`20261128_0044`, `208` bảng), `39` router FastAPI `/api/v1`, `apps/mobile/`, `9router :20128` và toàn bộ dữ liệu chuẩn `student_retail_v2_1` (`DEMO_SYNTHETIC_DATA`: `41.136` đơn / `4.618.756.400 ₫` / `120` sản phẩm / `4.039` tồn trên `3` kho/cửa hàng). Triển khai bản production tại **`http://127.0.0.1:3000`** (`FastAPI 127.0.0.1:8000`, `BUILD_ID: d18JkYNwZ8HtNL-JwMRpA`, `32` routes) và HTTPS công khai **`https://elvis-incentive-bedroom-sys.trycloudflare.com`**. Cổng kiểm chứng sau lần sửa cuối: **`390/390` `pytest` (`0` fail/skip)**, **`131/131` Web unit**, ESLint `0`, TypeScript `0`, `next build` `32/32` routes, **`9/9` Mobile unit + TS `0`**, `ops_security_scan` & `ops_verify_release` `PASSED` (`0` rò rỉ), kiểm thử trình duyệt đa vai trò/6 khung hình + zoom `200%` + tải thật `.csv`/`.xlsx` + **AI live 2 lượt `VERIFIED_GROUNDED`** qua `9router`. Xem hồ sơ chi tiết tại [FINAL_REPORT](docs/qa/THESIS-FOCUS-CLEANUP/TFC_20261206_2216/FINAL_REPORT.md), [SCOPE_AND_PROGRESS](docs/qa/THESIS-FOCUS-CLEANUP/TFC_20261206_2216/SCOPE_AND_PROGRESS.md), [CLEANUP_MANIFEST](docs/qa/THESIS-FOCUS-CLEANUP/TFC_20261206_2216/CLEANUP_MANIFEST.csv) và [UI_BEFORE_AFTER](docs/qa/THESIS-FOCUS-CLEANUP/TFC_20261206_2216/UI_BEFORE_AFTER.md).

> **Đồ án tốt nghiệp:** Xây dựng hệ thống hỗ trợ phân tích dữ liệu và ra quyết định trong kinh doanh bán lẻ tích hợp trí tuệ nhân tạo.

**Bán Lẻ Thông Minh** *(mã nội bộ dự án `retail-decision-ai`)* là nền tảng phân tích dữ liệu và hỗ trợ ra quyết định kinh doanh bán lẻ theo kiến trúc **Modular Monolith**, gồm một Backend Python/FastAPI dùng chung API contract (`/api/v1`) cho Web App (Next.js) và Mobile App (React Native + Expo).

---

## 1. Công Nghệ & Phạm Vi Hiện Tại

### Frontend Web (`apps/web`)
- Next.js 16 (App Router) + React 19 + TypeScript (`strict: true`)
- Tailwind CSS v4 (`@google/design.md@0.4.0` tokens) + UI primitives chuẩn `shadcn/ui` + Lucide Icons + Recharts
- Same-origin Next.js BFF (`/api/v1/*` + `/health`) quản lý phiên bằng cookie `HttpOnly` và whitelist binary CSV/XLSX/ZIP stream
- **6 nhóm điều hướng trọng tâm theo phân quyền** (`13` mục cho `admin` / `7` mục cho `viewer`):
  1. **Tổng quan:** `/dashboard`
  2. **Dữ liệu & Sản phẩm:** `/sales`, `/data-quality`, `/products`
  3. **Phân tích & Báo cáo:** `/analytics`, `/reports`
  4. **Dự báo & Quyết định:** `/forecasting`, `/decisions` *(hợp nhất Cảnh báo & Tồn kho, Biến động bất thường, Hộp thư & Giao việc, Đề xuất & Phê duyệt, Theo dõi kết quả)*
  5. **Trợ lý AI:** `/assistant` *(hợp nhất Hội thoại phân tích có dẫn chứng, Tài liệu quy chuẩn và quản trị theo quyền)*
  6. **Quản trị:** `/settings`, `/organization`, `/audit`, `/ops` *(hợp nhất Giám sát dịch vụ, Tiến trình nền, Kết nối nguồn, Kho dữ liệu & Từ điển)*
- `5` màn hình vận hành/mở rộng giữ truy cập theo ngữ cảnh (`EXTENSION_ROUTE_ITEMS`: `/inventory`, `/finance`, `/purchasing`, `/replenishment`, `/scenarios`); `6` route cũ giữ server redirect bảo toàn query (`/anomalies`, `/alerts`, `/knowledge`, `/jobs`, `/sources`, `/lakehouse`).

### Backend Chính, PostgreSQL, Data Pipeline, ML & AI (`services/api`)
- Python 3.12+ + FastAPI + Pydantic v2 + Uvicorn (`/api/v1`, `39` routers dùng chung Web & Mobile)
- PostgreSQL 18 native (`SQLAlchemy 2.0` + `Alembic` migrations `0001..0044`, `208` bảng `public`, `psycopg[binary]` + `argon2-cffi`)
- DuckDB + PyArrow (Apache Parquet): Lightweight Medallion Lakehouse (`Bronze -> Silver -> Gold`) theo `source_namespace`
- Scikit-learn + Pandas + NumPy + Joblib: Dự báo nhu cầu đa phạm vi (`Ridge`, `target-aware-h7-v1`, `SPLIT_CONFORMAL`, đối chiếu đa cấp & giám sát sai số)
- Trợ lý AI grounded (`AllowlistedToolExecutor` + `EvidenceLedger` + `Numeric Verifier`): Tích hợp `Gemini` qua local OpenAI-compatible gateway (`9router`, chỉ gọi khi người dùng chủ động đặt câu hỏi)

### Giới Hạn Phạm Vi & Dữ Liệu
- **Nguồn doanh nghiệp thật (`REAL_DATA`):** Đang vận hành trên dữ liệu tổng hợp có cấu trúc `student_retail_v2_1` (`DEMO_SYNTHETIC_DATA` trong metadata/AI context/tài liệu); `default_retail` cũ được giữ tách biệt theo namespace.
- **Mobile (`apps/mobile`) & mở rộng ERP/CRM/SaaS:** Đã tạm dừng mở rộng mới để giữ trọng tâm đồ án; vẫn bảo toàn nguyên vẹn `apps/mobile/` và tầng Backend/DB (`RETAINED_DEPENDENCY`).

> *Ghi chú: Hồ sơ bảo vệ & sơ đồ hệ thống tại [ACCEPTANCE_MATRIX](docs/acceptance/ACCEPTANCE_MATRIX.md), [USER_GUIDE](docs/acceptance/USER_GUIDE.md), [DEFENSE_WALKTHROUGH](docs/acceptance/DEFENSE_WALKTHROUGH.md), [RESEARCH_LIMITATIONS](docs/acceptance/RESEARCH_LIMITATIONS.md), [REPRODUCE](docs/acceptance/REPRODUCE.md), [PRE_DEFENSE_CHECKLIST](docs/acceptance/PRE_DEFENSE_CHECKLIST.md), [THESIS_SYSTEM_DIAGRAMS](docs/THESIS_SYSTEM_DIAGRAMS.md) và lịch sử chi tiết tại [docs/PROJECT_STATUS.md](docs/PROJECT_STATUS.md).*

---

## 2. Cấu Trúc Thư Mục Chính

```text
DoAnTotNghiep/
├── .agents/skills/       # External & custom Agent Skills (chuẩn agentskills.io)
├── .ai/workflows/        # Quy trình phát triển chuẩn hóa
├── .github/workflows/    # GitHub Actions CI (lint, typecheck, build, test:unit, pytest)
├── apps/web/             # Web App Next.js (App Router, TypeScript strict)
│   └── tests/            # unit/ (Node tests) & e2e/ (Playwright scripts)
├── data/                 # Dữ liệu mẫu giả lập (demo_sales.csv, sources/, lake/, models/)
├── docs/                 # Kiến trúc, Cấu trúc repo, Design System, Quyết định kỹ thuật
├── scripts/              # Script PowerShell hỗ trợ dev & kiểm thử trên Windows
├── services/api/         # Backend FastAPI (Modular Monolith)
│   └── tests/            # pytest (ml/, lakehouse, analytics, api)
├── AGENTS.md             # Quy tắc trung tâm dành cho coding agents
├── .env.example          # Biến môi trường mẫu (không chứa secret)
└── README.md
```

> Xem sơ đồ ranh giới Backend / Frontend / Data / Tests / Tooling chi tiết tại [docs/REPOSITORY_STRUCTURE.md](docs/REPOSITORY_STRUCTURE.md).

---

## 3. Hướng Dẫn Cài Đặt Trên Windows (PowerShell)

### Yêu cầu môi trường
- **Git** (`>= 2.40`)
- **Node.js** (`>= 20`, đã kiểm chứng trên `v24.15.0`)
- **Python** (`>= 3.11`, đã kiểm chứng trên `3.12.6`)

> **Lưu ý trên Windows:** Nếu trên máy có file `C:\Windows\System32\npm` (0 byte) chặn lệnh `npm`, hãy dùng `npm.cmd` và `npx.cmd` trong PowerShell như các lệnh bên dưới.

### Bước 1: Chuẩn bị biến môi trường (tùy chọn, dùng mặc định nếu chạy local)
```powershell
Copy-Item .env.example .env
```
- Khi chạy qua `.\scripts\dev.ps1`, launcher tự động truyền `--env-file <repo>\.env` cho `uvicorn` nếu file `<repo>\.env` tồn tại (hoặc chỉ định file khác bằng `.\scripts\dev.ps1 -ApiEnvFile <đường_dẫn>`).
- **Thứ tự ưu tiên (precedence):** biến đã export trong process cha **ưu tiên hơn** file `.env` (`override=False` của `python-dotenv`), sau đó mới tới giá trị mặc định. `GEMINI_GENERATION_ENABLED` mặc định là `false`.
- Nếu chạy trực tiếp `uvicorn` mà không dùng `dev.ps1`, cần truyền tường minh `--env-file ..\..\.env`. `apps/web` chỉ dùng `apps/web/.env.local` và không nhận secret Backend.

### Bước 2: Cài đặt Backend Python (`services/api`)
```powershell
python -m venv services/api/.venv
services\api\.venv\Scripts\python.exe -m pip install -r services/api/requirements.txt -r services/api/requirements-ai.txt
```

### Bước 3: Cài đặt Frontend Web (`apps/web`)
```powershell
Push-Location apps/web
npm.cmd ci
Pop-Location
```

---

## 4. Cách Chạy Hệ Thống Cục Bộ

**Địa chỉ giao diện cố định: http://127.0.0.1:3000** (trang vào `/login`). FastAPI chạy nội bộ tại `127.0.0.1:8000`. Không mở thêm bản giao diện tại 3001/3002; `dev` và `start` đều chỉ dùng cổng 3000. Nếu cổng bận, lệnh báo lỗi để xử lý tiến trình hiện có, không tự nhảy cổng.

### Chạy bản Production Local ổn định cho buổi bảo vệ (khuyên dùng)
```powershell
.\scripts\deploy-public.ps1 -ApiEnvFile .env.auth.local -ReplaceExisting -LocalOnly
```
*(Thêm `-RebuildWeb` khi vừa sửa mã Frontend; bỏ `-LocalOnly` nếu muốn mở thêm Cloudflare Quick Tunnel HTTPS tạm thời).*

### Chạy Backend FastAPI (`http://127.0.0.1:8000`)
```powershell
Push-Location services/api
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
# Nếu muốn nạp file .env ở thư mục gốc repository:
# .\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000 --env-file ..\..\.env
Pop-Location
```
- OpenAPI Swagger UI: `http://127.0.0.1:8000/docs`

### Chạy Web App Next.js (`http://127.0.0.1:3000`)
Mở một cửa sổ PowerShell khác:
```powershell
Push-Location apps/web
npm.cmd run dev
```
- Truy cập giao diện tại: `http://127.0.0.1:3000/login`.

### Hoặc chạy đồng thời cả hai bằng script
```powershell
.\scripts\dev.ps1
# Hoặc chỉ định file env Backend riêng:
.\scripts\dev.ps1 -ApiEnvFile path\to\custom.env
```

---

## 5. Các Endpoint API (`/health` & `/api/v1/*`)

> Từ đợt `AUTH-09`, toàn bộ **14 endpoint nghiệp vụ** dưới `/api/v1/*` đều yêu cầu `Authorization: Bearer <token>` hợp lệ và tài khoản đã hoàn tất đổi mật khẩu lần đầu (`must_change_password=false`). Trên Web App (`http://127.0.0.1:3000`), trình duyệt gọi cùng origin qua **Next.js BFF (`/api/v1/*`)** sử dụng HttpOnly cookie `retail_decision_session`.

| Method | Endpoint | Mô tả |
|---|---|---|
| `GET` | `/health` | Trạng thái dịch vụ công khai (`auth_status: IMPLEMENTED`, `data_mode: DEMO_SYNTHETIC_DATA`) |
| `POST` | `/api/v1/auth/login` | Xác thực Argon2id tại PostgreSQL và cấp opaque Bearer token 32 bytes (TTL 8h; BFF đổi thành HttpOnly cookie) |
| `GET` | `/api/v1/auth/me` | Trả hồ sơ người dùng hiện tại (`AuthUserPublic`) |
| `POST` | `/api/v1/auth/change-password` | Đổi mật khẩu (tối thiểu 12 ký tự), thu hồi toàn bộ phiên cũ và cấp phiên mới |
| `POST` | `/api/v1/auth/logout` | Thu hồi phiên hiện tại trong bảng `auth_sessions` |
| `GET` | `/api/v1/dashboard/summary?top_limit=5` | Tổng doanh thu, số đơn hàng, tổng số lượng bán và Top N sản phẩm bán chạy |
| `GET` | `/api/v1/dashboard/revenue-trend?days=7` | Chuỗi doanh thu theo ngày (tùy chọn `days` để lọc N ngày gần nhất) |
| `GET` | `/api/v1/analytics/overview?start_date=...&end_date=...&category=...` | Phân tích kinh doanh lọc theo ngày & danh mục (KPI, AOV, chuỗi ngày, cơ cấu danh mục, sản phẩm) |
| `GET` | `/api/v1/lakehouse/status` | Trạng thái Lightweight Medallion Lakehouse, số batch Bronze, preview bản ghi lỗi và quality report |
| `GET` | `/api/v1/lakehouse/gold/daily-revenue` | Truy vấn trực tiếp `daily_revenue.parquet` qua DuckDB |
| `GET` | `/api/v1/lakehouse/gold/products` | Truy vấn trực tiếp `product_performance.parquet` qua DuckDB |
| `GET` | `/api/v1/lakehouse/quality/latest` | Đọc báo cáo chất lượng dữ liệu Silver gần nhất |
| `GET` | `/api/v1/ai/status` | Kiểm tra trạng thái cấu hình `GEMINI_API_KEY` / `GEMINI_MODEL` / SDK / `GEMINI_GENERATION_ENABLED` (local read-only, không ping Google) |
| `POST` | `/api/v1/ai/insights` | Diễn giải KPI phân tích kinh doanh có căn cứ (`AiContextSummary`), mặc định tắt bởi `GEMINI_GENERATION_ENABLED=false` |
| `GET` | `/api/v1/recommendations/overview?window_days=7&as_of_date=...&category=...` | Đánh giá 3 quy tắc hỗ trợ quyết định (`R1`–`R3`, `RULE_BASED`) trên hai kỳ đối chiếu liền kề |

### Thiết Lập Kết Nối PostgreSQL, Migration & Tài Khoản Quản Trị (`admin`)
Xem chi tiết đầy đủ tại [docs/AUTHENTICATION.md](docs/AUTHENTICATION.md) và [docs/acceptance/REPRODUCE.md](docs/acceptance/REPRODUCE.md):
```powershell
# 1. Thiết lập .env.auth.local an toàn qua getpass (không lộ mật khẩu qua CLI args/chat)
.\services\api\.venv\Scripts\python.exe scripts\configure-auth-db.py --host 127.0.0.1 --port 5433 --user postgres --create-dbs

# 2. Chạy Alembic migration & khởi tạo admin ứng dụng (nạp tường minh .env.auth.local)
.\services\api\.venv\Scripts\python.exe scripts\run-with-env.py --env-file .env.auth.local --cwd services\api -- -m alembic upgrade head
.\services\api\.venv\Scripts\python.exe scripts\run-with-env.py --env-file .env.auth.local --cwd services\api -- -m app.modules.auth.cli create-admin --username admin
```

### Chạy Data Pipeline & Huấn Luyện Dự Báo trên Windows PowerShell

```powershell
# Chạy pipeline cho dữ liệu mẫu demo_sales.csv
.\services\api\.venv\Scripts\python.exe scripts\run-with-env.py --env-file .env.auth.local --cwd services\api -- -m app.data_pipeline.cli run --source data/demo_sales.csv --classification DEMO_SYNTHETIC_DATA

# Xem trạng thái manifest Gold & báo cáo chất lượng gần nhất
.\services\api\.venv\Scripts\python.exe scripts\run-with-env.py --env-file .env.auth.local --cwd services\api -- -m app.data_pipeline.cli status

# Huấn luyện dự báo 7 ngày trên thư mục model chỉ định (từ Gold snapshot đã pin)
.\services\api\.venv\Scripts\python.exe scripts\run-with-env.py --env-file .env.auth.local --cwd services\api -- -m app.ml.cli train --active-snapshot --models-dir data/models/student_retail_v2_1 --seed 42
```

> Khi tầng Gold đã được publish tại `LAKEHOUSE_DIR` (`data/lake/...`), các endpoint `/api/v1/dashboard/*` ở chế độ `ANALYTICS_SOURCE_MODE=auto` hoặc `gold` sẽ truy vấn trực tiếp Gold Parquet qua DuckDB.

---

## 6. Kiểm Thử & Chất Lượng

Chạy toàn bộ `pytest` (gồm PostgreSQL integration gate), `test:unit`, `lint`, `typecheck` và `build` bằng một lệnh:
```powershell
# Full gate (bắt buộc TEST_DATABASE_URL; không bỏ qua PG tests)
.\scripts\check.ps1 -EnvFile .env.auth.local

# Chỉ chạy kiểm thử không cần PostgreSQL (KHÔNG hợp lệ để nghiệm thu Auth thật)
.\scripts\check.ps1 -UnitOnly
```

Hoặc chạy riêng lẻ:
```powershell
# Backend pytest kèm .env.auth.local (services/api/tests/)
.\services\api\.venv\Scripts\python.exe scripts\run-with-env.py --env-file .env.auth.local --cwd services\api -- -m pytest -v

# Frontend unit tests, lint, typecheck, build
Push-Location apps/web; npm.cmd run test:unit; npm.cmd run lint; npm.cmd run typecheck; npm.cmd run build; Pop-Location
```

---

## 7. Trạng Thái Chức Năng

### Đã hoàn thành (Phase 01)
- Thiết lập repository, `AGENTS.md`, `.editorconfig`, `.gitignore`, `.env.example`, GitHub Actions CI.
- Cài đặt & kiểm chứng Agent Skills bên ngoài và 6 custom skills cho dự án bán lẻ.
- Thiết lập 6 development workflows dưới `.ai/workflows/` và hướng dẫn sử dụng.
- Backend FastAPI Modular Monolith phục vụ dữ liệu mẫu `data/demo_sales.csv` kèm bộ test `pytest`.
- Web App Next.js với App Shell (Sidebar, Header, trạng thái API), Design System (`docs/DESIGN_SYSTEM.md`) và trang `/dashboard` (KPI cards, biểu đồ Recharts, bảng Top 5 sản phẩm, Loading/Empty/Error states, responsive).

### Đã hoàn thành (Phase 02 — Medallion Data Lakehouse Foundation)
- Thiết lập Lightweight Medallion Lakehouse (`Bronze -> Silver -> Gold`) dùng DuckDB + Apache Parquet trong `services/api/app/data_pipeline/`.
- Bronze ingestion lưu bất biến dữ liệu gốc kèm SHA-256 checksum, `batch_id` và tái sử dụng batch trùng checksum an toàn.
- Silver validation tách bản ghi hợp lệ (`valid_sales.parquet`) và bản ghi lỗi (`rejected_records.parquet`) kèm báo cáo chất lượng JSON và quality gate.
- Gold aggregation tạo `daily_revenue.parquet`, `product_performance.parquet`, `sales_summary.parquet` (và `forecasting_dataset.parquet` có điều kiện khi `>= 30` ngày) cùng `published_gold_manifest.json` và lineage.
- Bổ sung `AnalyticsDataRepository` (đọc Gold qua DuckDB), 4 endpoint `/api/v1/lakehouse/*`, 3 custom skills mới, 4 workflows mới và bộ tài liệu Data Architecture / Pipeline / Quality / Dictionary / Roadmap.

### Đã hoàn thành (Phase 03 — Business Analytics MVP & Gemini AI Preparation)
- Chuẩn hóa Data Contract (alias cột phổ biến, `transaction_id`, `currency`, chống trộn/quy đổi tiền tệ trái phép, cách ly đơn hủy `CANCELLED_TRANSACTION` và số lượng âm `NEGATIVE_QUANTITY_UNCONFIRMED_RETURN`).
- Bổ sung `category_performance.parquet` ở tầng Gold, mở rộng `AnalyticsDataRepository` và tạo endpoint `GET /api/v1/analytics/overview`.
- Hoàn thiện 2 màn hình Web MVP hoạt động thật: `/analytics` (Phân tích kinh doanh có lọc ngày/danh mục, AOV, cơ cấu danh mục, bảng sản phẩm) và `/data-quality` (Chất lượng dữ liệu, số batch, lineage, bản ghi lỗi).
- Đánh giá mức độ sẵn sàng dữ liệu AI ([docs/AI_DATA_READINESS.md](docs/AI_DATA_READINESS.md)) và thiết lập khung chuẩn bị Google Gemini AI ([services/api/app/ai/service.py](services/api/app/ai/service.py), [docs/GEMINI_AI_ARCHITECTURE.md](docs/GEMINI_AI_ARCHITECTURE.md), [docs/AI_ROADMAP.md](docs/AI_ROADMAP.md)).

### Đã hoàn thành (`DS-06` & `BRAND-UI-07` — Nhận diện thương hiệu, `/login` & Nâng cấp giao diện)
- Nghiên cứu, tạo logo vector nguyên gốc (*Signal R Monogram*), biến thể sáng/tối/đơn sắc/lockup, PNG 512px/180px, favicon (`src/app/icon.svg`, `src/app/apple-icon.png`) và [docs/brand/brand-sheet.html](docs/brand/brand-sheet.html).
- Khởi tạo [DESIGN.md](DESIGN.md) hợp lệ `@google/design.md@0.4.0`, xuất tokens Tailwind CSS v4 vào `apps/web/src/styles/design-tokens.generated.css`, bổ sung [docs/BRAND_GUIDELINES.md](docs/BRAND_GUIDELINES.md) và đồng bộ [docs/DESIGN_SYSTEM.md](docs/DESIGN_SYSTEM.md).
- Phân tách Server Component `AppSectionLayout` để tạo trang công khai `/login` (redirect `/` → `/login`) với nút *“Mở không gian phân tích”*, form tài khoản ở trạng thái `disabled` trung thực (`auth`: `NOT_IMPLEMENTED`).
- Thiết kế lại App Shell (`Retail Signal`), `/dashboard` và đồng bộ giao diện/copy trung tính trên `/analytics`, `/data-quality`, `/forecasting`, `/assistant`, `/decisions`, `/sales`, `/settings` trong khi bảo toàn nguyên vẹn logic nghiệp vụ DS-06 và metadata provenance ở Backend API.

### Đã hoàn thành (`AUTH-09` — PostgreSQL Auth, Next.js Thin BFF & Protected App)
- Thiết lập SQLAlchemy 2.0 sync + `psycopg[binary]` + Alembic (`services/api/app/db/`, `migrations/`) quản lý hai bảng `auth_users` và `auth_sessions` (Argon2id + SHA-256 opaque session tokens 32 bytes, TTL 8 giờ), fail-closed `503 AUTH_NOT_CONFIGURED` / `503 DATABASE_UNAVAILABLE` khi thiếu/mất kết nối DB.
- Triển khai module `services/api/app/modules/auth/` (`/api/v1/auth/{login,me,logout,change-password}`, `LocalLoginRateLimiter`, CLI `app.modules.auth.cli create-admin`), bảo vệ toàn bộ 14 endpoint nghiệp vụ qua `require_business_user` (`401`/`403`) và cập nhật `/health` (`auth_status: IMPLEMENTED`).
- Triển khai Next.js thin BFF (`apps/web/src/app/api/v1/[...path]/route.ts` + `/health/route.ts`), cookie HttpOnly `retail_decision_session`, kiểm tra CSRF `Origin`/`Content-Type`, bật form `/login` thật, trang `/change-password` bắt buộc lần đầu và bảo vệ server-side trong `AppSectionLayout` + `AppShell`.

### Đã hoàn thành (`AUTH-QA-10 .. QA-25` — Vận hành đầy đủ & Nghiệm thu)
- Kết nối sống PostgreSQL 18 native (`:5433`, migrations `0001..0006`), RBAC 4 vai trò (`admin`, `manager`, `analyst`, `viewer`), trang `/settings` quản lý thành viên & phiên.
- Phân hệ `/sales` (nhập CSV 2 bước, `SalesImportWorker`, Gold versioned snapshot bất biến), `/products` (danh mục + tồn kho theo địa điểm + điều chỉnh có audit), `/decisions` (cảnh báo doanh thu/tồn kho/tập trung + xác nhận thủ công), `/forecasting` (Ridge `target-aware-h7-v1`, `SPLIT_CONFORMAL`), `/assistant` (Gemini grounded live theo yêu cầu), và `/reports` (4 báo cáo, xuất CSV UTF-8 BOM, in PDF A4 landscape, tóm tắt AI).
- Nhập bộ dữ liệu tổng hợp `student_retail_v2_1` (`DEMO_SYNTHETIC_DATA`: `41.136` đơn, `4.618.756.400 ₫`, `120` sản phẩm, `4.039` tồn trên `3` kho/cửa hàng) cô lập với nguồn cũ `default_retail`, hoàn thành nghiệm thu `QA-25` (**203 pytest**, **44 Web unit**, **99/99 browser E2E checks**, **18 routes**).

### Chưa triển khai (`NOT_IMPLEMENTED`)
- Mobile App (`apps/mobile`).
- Nguồn dữ liệu doanh nghiệp thật (`REAL_DATA` — chờ doanh nghiệp cung cấp; hiện vận hành trên dữ liệu tổng hợp có cấu trúc `student_retail_v2_1` gắn nhãn `DEMO_SYNTHETIC_DATA`).
