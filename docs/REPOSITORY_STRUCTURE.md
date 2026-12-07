# Cấu Trúc Thư Mục Dự Án — Retail Decision AI

> Tài liệu chuẩn hóa bố cục repository **Retail Decision AI** (cập nhật 2026-11-22, `DS-06` & `BRAND-UI-07`). Chỉ có **một source of truth** cho Frontend (`apps/web/`) và **một source of truth** cho Backend (`services/api/`); không tạo thêm bản sao `frontend/` hay `backend/` ở thư mục gốc.

---

## 1. Cây Thư Mục Thực Tế

```text
DoAnTotNghiep/
├── apps/
│   └── web/                          # Frontend Next.js 16 (App Router, TypeScript strict)
│       ├── public/                   # Tài nguyên tĩnh (brand/ SVG/PNG logo & lockup)
│       ├── src/
│       │   ├── app/                  # Routes, layouts, BFF API proxy (/api/v1/[...path], /health), /login, /change-password và 8 phân hệ được bảo vệ
│       │   ├── components/           # UI primitives (ui/), BrandLogo (brand/), Auth UI (auth/), App Shell + AppSectionLayout (layout/) và từng màn hình nghiệp vụ (dashboard/, analytics/, quality/, forecasting/, assistant/, decisions/)
│       │   └── styles/               # Design tokens sinh tự động từ root DESIGN.md (design-tokens.generated.css)
│       │   ├── lib/                  # API client same-origin (lib/api/client.ts), Auth BFF & SSR helpers (lib/auth/{bff,redirect,server}.ts), formatters (lib/formatters/), utils
│       │   └── types/                # Hợp đồng TypeScript phía Web (auth.ts, dashboard.ts, forecasting.ts, ai.ts, recommendations.ts)
│       ├── tests/
│       │   ├── unit/                 # Node unit tests (retail-formatters, forecast-helpers, assistant-helpers, decision-helpers, auth-bff)
│       │   └── e2e/                  # Kịch bản Playwright CLI (*.playwright.txt)
│       └── package.json, AGENTS.md, next.config.ts, tsconfig.json
│
├── infra/                            # Hạ tầng PostgreSQL tùy chọn cho dev/test (compose.postgres.yml)
├── services/
│   └── api/                          # Backend Python/FastAPI duy nhất (Modular Monolith)
│       ├── alembic.ini               # Cấu hình Alembic migrations cho PostgreSQL
│       ├── migrations/               # Phiên bản migrations (env.py, versions/20261122_0001_create_auth_users_and_sessions.py)
│       ├── app/
│       │   ├── main.py               # FastAPI app factory, CORS, /health và đăng ký router
│       │   ├── core/                 # Settings từ env, error envelope chuẩn hóa (cross-cutting)
│       │   ├── db/                   # Tầng Operational PostgreSQL (SQLAlchemy 2.0 Base, engine/session_scope fail-closed)
│       │   ├── modules/              # Domain modules HTTP (auth/, analytics/, recommendations/)
│       │   ├── data_pipeline/        # Batch Lakehouse Medallion offline (Bronze → Silver → Gold + CLI)
│       │   ├── ml/                   # Predictive ML offline (dataset/features/split/calibration/training) & router read-only
│       │   └── ai/                   # Trợ lý Generative AI / Gemini (status, POST insights, rate_limiter, guardrails)
│       ├── tests/
│       │   ├── conftest.py           # Fixture, model-dir isolation, scoped auth helper & reset rate limiter
│       │   ├── auth/                 # Tests hợp đồng auth, 503/401/403 guards, rate limiter & PG integration (TEST_DATABASE_URL)
│       │   ├── ai/                   # Tests AI readiness, POST /insights, fake SDK, prompt bounds & rate limiter
│       │   ├── ml/                   # Tests chuyên biệt ML (dataset, methodology, repository, API forecast)
│       │   ├── recommendations/      # Tests hỗ trợ quyết định quy tắc thống kê (R1-R3, boundaries, consistency)
│       │   └── test_*.py             # Tests API tổng hợp (dashboard, data_pipeline, phase03_mvp)
│       ├── pytest.ini
│       ├── requirements.txt
│       └── requirements-ai.txt       # Optional Google Gen AI SDK (google-genai==2.8.0)
│
├── data/                             # Dữ liệu mẫu và artifacts runtime (tách khỏi mã nguồn)
│   ├── demo_sales.csv                # Dữ liệu bán hàng mẫu 14 ngày (DEMO_SYNTHETIC_DATA)
│   ├── sources/                      # Nguồn benchmark (benchmark_retail_120d.csv, DEMO_SYNTHETIC_DATA)
│   ├── lake/                         # Lightweight Medallion Lakehouse (bronze/, silver/, gold/)
│   ├── metadata/                     # Chỉ mục Bronze, lineage và published_gold_manifest.json
│   ├── quality/                      # Báo cáo chất lượng dữ liệu Silver (JSON)
│   └── models/                       # Model artifacts (.joblib), metadata và cache đọc bởi API (ignored)
│
├── DESIGN.md                         # Nguồn chân lý design tokens & hướng dẫn UI ("Retail Signal", @google/design.md@0.4.0)
├── docs/                             # Kiến trúc, brand guidelines + brand/brand-sheet.html, thiết kế UI, nghiệp vụ, phương pháp ML & hướng dẫn
│   ├── orchestration/                # Tài liệu điều phối: prompts/, progress/, handovers/, evidence/
│   └── tools/                        # Tài liệu công cụ bổ trợ (omniroute.md)
│
├── scripts/                          # Script chạy dev & kiểm tra trên Windows PowerShell / offline
│   ├── dev.ps1                       # Khởi chạy FastAPI (:8000, tự nạp <repo>/.env hoặc -ApiEnvFile) & Next.js (:3000)
│   ├── check.ps1                     # Chạy pytest + test:unit + lint + typecheck + build
│   └── verify-gemini-sdk-offline.py  # Kiểm chứng google-genai==2.8.0 thật qua httpx.MockTransport (không gọi mạng)
│
├── .github/workflows/ci.yml          # GitHub Actions CI (cấu hình unit/lint/typecheck/build; chưa có browser job và chưa xác minh remote CI live)
├── .agents/skills/                   # Agent skills phạm vi dự án (chuẩn agentskills.io)
├── .ai/workflows/                    # Quy trình phát triển Markdown (không phải runtime code)
├── tmp/                              # Output thử nghiệm & backup tạm (được .gitignore)
├── AGENTS.md, README.md, .env.example, .gitignore
```

---

## 2. Trách Nhiệm Từng Lớp & Quy Tắc Đặt File Mới

| Thư mục | Vai trò chính | Đặt file mới ở đâu |
|---|---|---|
| `apps/web/src/` | Giao diện Web Next.js, Same-Origin BFF (`/api/v1/[...path]`, `/health`) | Route mới → `src/app/<route>/page.tsx`; BFF & session helpers → `src/lib/auth/`; component màn hình → `src/components/<domain>/` (`sales/`, `dashboard/`, ...); types → `src/types/`; asset tĩnh → `public/templates/` |
| `apps/web/tests/` | Kiểm thử phía Web | Unit test Node thuần (`.test.mjs`) → `tests/unit/`; kịch bản Playwright CLI (`.playwright.txt`) → `tests/e2e/` |
| `services/api/app/core/` | Cấu hình `Settings`, `REPO_ROOT`, chuẩn lỗi HTTP | Cross-cutting utilities dùng chung cho nhiều module Backend |
| `services/api/app/db/` | Engine/session PostgreSQL fail-closed, `Base` ORM | Chỉ dùng cho Operational DB (PostgreSQL); tách hoàn toàn khỏi DuckDB |
| `services/api/migrations/` | Phiên bản Alembic migrations PostgreSQL | Migration mới tạo bằng `alembic revision` cho Operational DB |
| `services/api/app/modules/` | Domain modules phục vụ HTTP (`auth/`, `analytics/`, `recommendations/`, `sales/`) | Domain mới khi triển khai thật (`products`...) — **không tạo thư mục rỗng trước** |
| `services/api/app/data_pipeline/` | Xử lý batch Medallion (`Bronze -> Silver -> Gold`) | Luật kiểm tra Silver → `validation/rules.py`; versioned Gold snapshot & atomic manifest → `aggregation/gold.py`, `gold_manifest.py` |
| `services/api/app/ml/` | Pipeline ML dự báo 7 ngày và router `/api/v1/forecast/*` | Thành phần ML thuần + `repository.py` kiểm soát mismatch & đọc cache đã kiểm định |
| `services/api/app/ai/` | Trợ lý AI diễn giải analytics (`/api/v1/ai/status`, `POST /api/v1/ai/insights`) | Provider/guardrails/rate_limiter/prompt; tách biệt khỏi tính toán định lượng ML |
| `services/api/tests/` | Kiểm thử `pytest` Backend | Fixture → `tests/conftest.py`; Auth → `tests/auth/`; Sales → `tests/sales/`; AI → `tests/ai/`; ML → `tests/ml/`; Quyết định → `tests/recommendations/` |
| `data/` | Dữ liệu đầu vào & artifacts sinh ra | Không nhúng dữ liệu vào `apps/web/` hoặc `services/api/app/` |
| `tmp/` | Kết quả thực nghiệm thử (`tmp/ml-qa-03/`, backup) | Mọi thí nghiệm offline phải ghi vào `tmp/` hoặc temp dir, không ghi đè `data/models/` |

---

## 3. Ranh Giới Phụ Thuộc (Dependency Direction)

1. **Frontend → Backend qua HTTP JSON (`/api/v1/*`):** `apps/web` **không bao giờ** đọc trực tiếp PostgreSQL, CSV trong `data/`, hoặc Apache Parquet/DuckDB; không import code Python.
2. **Backend không phụ thuộc Frontend:** `services/api` **không** phụ thuộc cookie/HTML/session của Next.js, dùng chung cho Web hiện tại và Mobile tương lai.
3. **Tách Offline vs Online HTTP:**
   - Batch ETL (`data_pipeline`) và ML training/evaluation (`app.ml.cli` / `training.py`) chỉ chạy **offline**.
   - Các HTTP endpoint `/api/v1/forecast/*` và `/api/v1/lakehouse/*` hoàn toàn **read-only**, chỉ đọc artifact/Parquet đã kiểm định.
4. **Phân định trạng thái triển khai (cập nhật theo baseline `BASE-40`):**
   - **Đã triển khai local (`READY_FOR_REVIEW`):** Web (`/login`, `/change-password`, `/dashboard`, `/analytics`, `/reports`, `/data-quality`, `/sales`, `/products`, `/forecasting`, `/assistant`, `/decisions`, `/settings`, BFF `/api/v1/*`, CSV mẫu `public/templates/sales-import-template.csv`), Backend (`auth` + RBAC 4 vai trò trên PostgreSQL + Argon2id, `sales` trên PostgreSQL + worker bền `SalesImportWorker`, `products` + `inventory` đa địa điểm, `analytics` + `reports` CSV/PDF, `recommendations` + `decision_alert_reviews`, `lakehouse` kèm `probe_operational_db_status`, `ml` H=7, `ai` qua local OpenAI-compatible gateway loopback với `GEMINI_GENERATION_ENABLED`), batch `data_pipeline` (Gold versioned snapshot + manifest `v2`).
   - **Chưa triển khai (`NOT_IMPLEMENTED` / `PENDING_USER_ACTION`):** `apps/mobile/` (React Native + Expo), nguồn dữ liệu doanh nghiệp thật (`REAL_DATA`), Direct `google-genai` SDK qua mạng ngoài (mới offline `MockTransport`), và các module mở rộng trong kế hoạch v4 (`ORG-45` chuẩn hóa chi nhánh, `METRIC-41` semantic registry, `STOCK-28`..`FINANCE-31`, `CUSTOMER-38`, `ASSISTANT-35` numeric verifier/tools, `OPS-39` remote CI live). Không tạo thư mục rỗng cho các phần này.

---

## 4. Nơi Chạy Lệnh Chuẩn Xác

- **Toàn repository (từ root `DoAnTotNghiep/`):**
  - Chạy kiểm tra tổng hợp: `.\scripts\check.ps1`
  - Chạy dev servers: `.\scripts\dev.ps1`
- **Backend (`cwd = services/api/`):**
  - Chạy toàn bộ `pytest`: `.\.venv\Scripts\python.exe -m pytest -v`
  - Chạy riêng test ML: `.\.venv\Scripts\python.exe -m pytest -v tests/ml`
  - Chạy thử nghiệm ML vào thư mục riêng: `.\.venv\Scripts\python.exe -m app.ml.cli train --source data/sources/benchmark_retail_120d.csv --models-dir tmp/ml-qa-03/models --model auto --seed 42`
- **Frontend (`cwd = apps/web/`):**
  - Unit tests: `npm.cmd run test:unit` (hoặc `node --test tests/unit/retail-formatters.test.mjs tests/unit/forecast-helpers.test.mjs`)
  - Lint / Typecheck / Build: `npm.cmd run lint`, `npm.cmd run typecheck`, `npm.cmd run build`
- **Browser E2E (`cwd = DoAnTotNghiep/` khi hai server local đang chạy):**
  - `playwright-cli -s=ui07 run-code --filename=apps/web/tests/e2e/brand-ui-07.playwright.txt`
  - `playwright-cli -s=ui07 run-code --filename=apps/web/tests/e2e/decision-support.playwright.txt`
  - `playwright-cli -s=ui07 run-code --filename=apps/web/tests/e2e/ai-assistant.playwright.txt`
  - `playwright-cli -s=ml-qa-03 run-code --filename=apps/web/tests/e2e/forecasting-ui.playwright.txt`
  - `playwright-cli -s=ml-qa-03 run-code --filename=apps/web/tests/e2e/dashboard-currency.playwright.txt`

---

## 5. Bảng Ánh Xạ Di Chuyển Đường Dẫn (`ML-QA-03`, 2026-11-22)

| Đường dẫn cũ | Đường dẫn mới |
|---|---|
| `apps/web/tests/retail-formatters.test.mjs` | `apps/web/tests/unit/retail-formatters.test.mjs` |
| `apps/web/tests/forecast-helpers.test.mjs` | `apps/web/tests/unit/forecast-helpers.test.mjs` |
| `apps/web/tests/dashboard-currency.playwright.txt` | `apps/web/tests/e2e/dashboard-currency.playwright.txt` |
| `apps/web/tests/forecasting-ui.playwright.txt` | `apps/web/tests/e2e/forecasting-ui.playwright.txt` |
| `services/api/tests/test_phase04_forecasting.py` | `services/api/tests/ml/test_phase04_forecasting.py` |
| `services/api/tests/test_forecast_repository.py` | `services/api/tests/ml/test_forecast_repository.py` |
| `services/api/tests/test_ml_methodology.py` | `services/api/tests/ml/test_ml_methodology.py` |
