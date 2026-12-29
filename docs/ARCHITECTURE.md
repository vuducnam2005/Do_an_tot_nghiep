# Kiến Trúc Hệ Thống — Bán Lẻ Thông Minh (`retail-decision-ai`)

> **Sơ đồ cập nhật sau thu gọn (`2026-12-07`):** Xem bộ sơ đồ Mermaid chuẩn báo cáo đồ án (kiến trúc Modular Monolith, luồng 7 chặng dữ liệu → quyết định → AI, trình tự hậu kiểm số học AI và lược đồ các bảng cốt lõi PostgreSQL 18 tách rõ nhóm `RETAINED_DEPENDENCY`) tại [THESIS_SYSTEM_DIAGRAMS.md](THESIS_SYSTEM_DIAGRAMS.md).

> Kiến trúc chính thức của dự án là **Modular Monolith** với một Backend **Python / FastAPI** duy nhất phục vụ **Web App (Next.js)** ở hiện tại và **Mobile App (React Native + Expo)** trong tương lai, kết hợp kiến trúc **Hybrid AI** và phân tách rõ ràng giữa dữ liệu vận hành (PostgreSQL) và dữ liệu phân tích (Lakehouse Medallion).

---

**Điểm truy cập local cố định:** người dùng mở `http://127.0.0.1:3000` (/login); Next.js chỉ dùng cổng3000, FastAPI nội bộ dùng8000. Hai tiến trình vẫn thuộc kiến trúc hiện hành; không có bản giao diện song song3001/3002. Lệnh dev/start chỉ định cổng tường minh, launcher từ chối cổng đang bận thay vì tự nhảy.

## 1. Sơ Đồ Kiến Trúc Nghiệp Vụ Chuẩn (Target Architecture)

```
                    ┌─────────────────────────┐
                    │         WEB APP         │
                    │         Next.js         │
                    └────────────┬────────────┘
                                 │ HTTP JSON (/api/v1/*)
                    ┌────────────▼────────────┐
                    │         FASTAPI         │
                    │      Backend chính      │
                    └────────────┬────────────┘
         ┌───────────────────────┼───────────────────────┐
         │                       │                       │
┌────────▼────────┐     ┌────────▼────────┐     ┌────────▼────────┐
│    LAKEHOUSE    │     │    PYTHON ML    │     │   GEMINI API    │
│ Bronze / Silver │     │     Dự báo      │     │   Giải thích    │
│      Gold       │     │    Đánh giá     │     │      Gợi ý      │
│(DuckDB + Parquet)│    │(Scikit-learn+PD)│     │ (Google Gen AI) │
└─────────────────┘     └─────────────────┘     └─────────────────┘

      ═════════════════════════════════════════════════════════
             PostgreSQL tiếp tục lưu dữ liệu nghiệp vụ (OLTP)
```

### Chi tiết các khối nghiệp vụ trong sơ đồ:

1. **WEB APP (Next.js):**
   - Frontend web client xây dựng bằng Next.js (App Router, TypeScript strict, Tailwind CSS, Recharts).
   - Đóng vai trò giao diện hiển thị cho người dùng cuối (Dashboard tổng quan, Phân tích kinh doanh, Chất lượng dữ liệu, và màn hình Dự báo / Quyết định trong các phase tiếp theo).
   - Mọi giao tiếp với hệ thống đều đi qua Backend FastAPI bằng REST API (`/api/v1/...`). Không truy cập trực tiếp database hay tệp Parquet từ trình duyệt.

2. **FASTAPI (Backend chính):**
   - Lõi dịch vụ trung tâm theo kiến trúc **Modular Monolith**, viết bằng Python 3.11+.
   - Cung cấp toàn bộ API có gắn version (`/api/v1/...`), bảo đảm khả năng mở rộng dùng chung cho cả Web App hiện tại và Mobile App (React Native + Expo) tương lai.
   - Điều phối luồng dữ liệu, xác thực, nghiệp vụ phân tích và làm trung gian giữa Web App với 3 khối xử lý: Lakehouse, Python ML và Gemini API.

3. **LAKEHOUSE (Bronze / Silver / Gold):**
   - Tầng lưu trữ và xử lý dữ liệu phân tích (**Analytical Data Layer**) theo kiến trúc Medallion sử dụng **Python + DuckDB + Apache Parquet**.
   - **Bronze:** Tiếp nhận dữ liệu nguồn bất biến (CSV, stream, export từ PostgreSQL) kèm SHA-256 checksum và batch metadata.
   - **Silver:** Xác thực schema, chuẩn hóa kiểu dữ liệu, làm sạch, cách ly bản ghi lỗi/đơn hủy vào `rejected_records.parquet` kèm báo cáo chất lượng (`DataQualityReport`).
   - **Gold:** Tổng hợp số liệu KPI bán lẻ (`daily_revenue`, `product_performance`, `category_performance`, `sales_summary`, và `forecasting_dataset` khi đủ `>= 30` ngày) để phục vụ Dashboard và làm đầu vào huấn luyện cho tầng ML.

4. **PYTHON ML (Dự báo / Đánh giá):**
   - Khối **Predictive AI** xây dựng bằng **Python + Pandas + Scikit-learn** nằm trực tiếp trong Backend FastAPI (`services/api/app/ml/`).
   - Đảm nhiệm bài toán dự báo định lượng (doanh thu theo ngày, nhu cầu sản phẩm theo thời gian) từ tập dữ liệu sạch của Gold Layer.
   - Bắt buộc kiểm soát sai số bằng chỉ số chuẩn (`MAE`, `RMSE`, `MAPE`), áp dụng chia tập theo mốc thời gian (`TimeSeriesSplit`) chống data leakage, và luôn đối chứng với các baseline (`Naive`, `Seasonal Naive`, `Moving Average`).

5. **GEMINI API (Giải thích / Gợi ý):**
   - Khối **Generative AI** tích hợp Google Gemini API qua gói SDK chính thức `google-genai` trong `services/api/app/ai/`.
   - Đảm nhiệm vai trò **trợ lý diễn giải ngôn ngữ tự nhiên**: giải thích biến động KPI, tóm tắt xu hướng kinh doanh, lý giải nguyên nhân sai số dự báo của mô hình ML, và đề xuất gợi ý quyết định (tồn kho, nhập hàng) dựa trên câu hỏi của người dùng.
   - Hoạt động theo nguyên tắc **Grounded AI**: chỉ tiếp nhận số liệu đã kiểm chứng phi định danh từ `AiContextBuilder`, đi qua guardrails, không tự bịa số liệu tài chính và luôn gắn kèm cờ `is_ai_generated` cùng tuyên bố trách nhiệm (`disclaimer`).

6. **PostgreSQL tiếp tục lưu dữ liệu nghiệp vụ (Operational Data Layer):**
   - Cơ sở dữ liệu quan hệ lưu trữ dữ liệu vận hành giao dịch (OLTP): sản phẩm (`products`), đơn hàng (`orders`), chi tiết đơn hàng (`order_items`), tồn kho (`inventory_snapshots`), người dùng và phân quyền (`users`).
   - Tách biệt rạch ròi với Lakehouse: PostgreSQL chuyên trách xử lý ghi nhận giao dịch hằng ngày của cửa hàng, sau đó dữ liệu được đồng bộ sang Bronze của Lakehouse để phục vụ phân tích chuyên sâu mà không gây nghẽn database vận hành.

---

## 2. Luồng Dữ Liệu Phase 01 (`Web → Backend → Data`)

1. Người dùng mở trình duyệt tại `http://localhost:3000` (tự chuyển hướng về `/dashboard`).
2. App Shell của Next.js hiển thị khung Sidebar + Header và gọi `GET /health` để cập nhật trạng thái kết nối API thực tế (`API trực tuyến` hoặc `Mất kết nối API`).
3. Component `DashboardView` gọi song song qua `apps/web/src/lib/api/client.ts`:
   - `GET /api/v1/dashboard/summary?top_limit=5`
   - `GET /api/v1/dashboard/revenue-trend` (hoặc `?days=7` khi người dùng chọn xem 7 ngày gần nhất)
4. Backend FastAPI (`services/api/app/modules/analytics/service.py`) đọc và xác thực tệp `data/demo_sales.csv`, tính toán:
   - `line_revenue = quantity × unit_price` (làm tròn nguyên VND bằng `Decimal`).
   - `total_revenue`, `total_orders` (số `order_id` duy nhất), `total_units_sold`, `top_products`, và `points` theo ngày.
5. Backend trả JSON theo schema Pydantic kèm cờ nguồn dữ liệu `data_mode: "DEMO_SYNTHETIC_DATA"`, `is_demo: true`, `source_label: "Dữ liệu giả lập"`.
6. Nếu Backend không phản hồi hoặc dữ liệu lỗi, Frontend không dùng số giả thay thế mà hiển thị trạng thái lỗi rõ ràng kèm nút **Thử kết nối lại**.

---

## 3. Kế Hoạch Dùng Chung API Cho Mobile App (Phase Sau)

- Toàn bộ endpoint nghiệp vụ đặt dưới tiền tố `/api/v1/...`, trả JSON độc lập với HTML hay cookie trình duyệt của Next.js.
- Mọi request/response đều được định nghĩa bằng Pydantic và xuất OpenAPI tại `/openapi.json` (và Swagger UI tại `/docs`), giúp sinh client hoặc chia sẻ contract cho React Native + Expo về sau mà không phải viết lại Backend.
- `apps/mobile` **chưa được khởi tạo** trong Phase 01 theo đúng phạm vi đã khóa.

---

## 4. Khả Năng Tích Hợp PostgreSQL (Operational Data Layer)

- **Đã triển khai cho Auth, Sales, Products/Inventory & Decision Reviews (`AUTH-09` .. `DECISIONS-18`, migrations `20261122_0001` .. `20261123_0006`):**
  - Tầng `services/api/app/db/` (`SQLAlchemy 2.0 sync` + `psycopg[binary]`) và `services/api/migrations/` (`Alembic`) quản lý các bảng nghiệp vụ: `auth_users`, `auth_sessions`, `sales_import_batches`, `sales_import_errors`, `sales_orders`, `sales_order_items`, `sales_import_jobs`, `sales_publish_state`, `product_categories`, `products`, `inventory_items`, `inventory_adjustments`, `product_import_batches`, `product_import_errors`, `inventory_import_batches`, `inventory_import_errors`, `inventory_location_stocks`, `inventory_snapshot_records`, `decision_alert_reviews`.
  - Áp dụng cơ chế **fail-closed**: thiếu `DATABASE_URL` hoặc PostgreSQL không khả dụng trả `503 AUTH_NOT_CONFIGURED` / `503 DATABASE_UNAVAILABLE`, không tự động `create_all`/migrate trong HTTP request và không fallback sang SQLite.
  - Endpoint `GET /api/v1/lakehouse/status` thực hiện probe chỉ đọc PostgreSQL qua `probe_operational_db_status` để trả trạng thái thực (`READY` / `NOT_CONFIGURED` / `SCHEMA_NOT_READY` / `UNAVAILABLE`) thay cho nhãn tĩnh cũ.
- **Phân tách với Analytical Data Layer:**
  - Lớp đọc dữ liệu phân tích (`/api/v1/dashboard/*`, `/api/v1/analytics/*`) tiếp tục đọc Gold/Silver Parquet qua `AnalyticsDataRepository` (DuckDB) được publish từ `SalesImportWorker`, tách biệt với truy vấn OLTP để không gây nghẽn bảng giao dịch.
  - Các bảng vận hành mở rộng cho đơn vị/chi nhánh chuẩn hóa (`store_id`), sổ kho giao dịch (`stock_movements`), nhà cung cấp/đơn mua hàng (`suppliers`, `purchase_orders`) và khách hàng (`customers`) vẫn ở trạng thái chưa triển khai (`NOT_IMPLEMENTED`, thuộc lộ trình v4).

---

## 5. Khả Năng Bổ Sung AI/ML (Phase Sau)

- Thư mục `services/api/app/modules/` sẵn sàng mở rộng thêm module `forecasting` và `recommendations` trực tiếp trong tiến trình Python (Pandas + Scikit-learn), tránh tách microservice sớm gây phức tạp vận hành.
- Bắt buộc phân tách rõ kết quả dự báo AI với dữ liệu lịch sử thực tế và dữ liệu giả lập; thiết lập baseline đối chứng, kiểm soát data leakage theo thời gian và đánh giá bằng `MAE`, `RMSE`, `MAPE` trước khi công bố trên UI.

---

## 6. Bổ Sung Phase 02 — Analytical Data Layer (Lightweight Medallion Lakehouse)

Từ Phase 02, tầng dữ liệu phân tích được tách biệt khỏi Operational Database (PostgreSQL) theo mô hình **Bronze → Silver → Gold** sử dụng **DuckDB + Apache Parquet**:
- **Pipeline CLI (`services/api/app/data_pipeline/`):** Xử lý batch bất biến Bronze → Silver (`valid_sales.parquet` + `rejected_records.parquet` + JSON quality report) → Gold (`daily_revenue.parquet`, `product_performance.parquet`, `sales_summary.parquet` và `forecasting_dataset.parquet` khi đủ `>= 30` ngày).
- **Analytics Data Access (`services/api/app/modules/analytics/repository.py`):** Giao diện `AnalyticsDataRepository` cho phép `/api/v1/dashboard/summary` và `/api/v1/dashboard/revenue-trend` đọc Gold Parquet qua DuckDB khi đã publish (với fallback sang CSV mẫu nếu Gold chưa sẵn sàng ở chế độ `auto`).
- **Lakehouse Read-Only Endpoints:**
  - `GET /api/v1/lakehouse/status` — Kiểm tra trạng thái manifest Gold đã publish, số batch Bronze, preview `rejected_records` và báo cáo chất lượng Silver gần nhất.
  - `GET /api/v1/lakehouse/gold/daily-revenue` — Truy vấn trực tiếp `daily_revenue.parquet` qua DuckDB.
  - `GET /api/v1/lakehouse/gold/products` — Truy vấn trực tiếp `product_performance.parquet` qua DuckDB.
  - `GET /api/v1/lakehouse/quality/latest` — Đọc báo cáo chất lượng dữ liệu Silver gần nhất.

---

## 7. Bổ Sung Phase 03 — Business Analytics MVP & Gemini AI Preparation

- **Business Analytics MVP:**
  - Endpoint `GET /api/v1/analytics/overview` hỗ trợ lọc theo `start_date`, `end_date`, `category` từ Gold/Silver Parquet qua DuckDB, trả KPI tổng hợp (`average_order_value`), chuỗi ngày, cơ cấu danh mục (`category_performance.parquet`) và bảng sản phẩm.
  - Giao diện Next.js hoạt động đầy đủ cho `/dashboard` (Tổng quan), `/analytics` (Phân tích kinh doanh) và `/data-quality` (Chất lượng dữ liệu & Lakehouse).
- **Gemini AI Preparation (`services/api/app/ai/`):**
  - Thiết lập kiến trúc Hybrid AI (`Predictive ML` + `Google Gemini API` qua SDK `google-genai`), `AiProvider` interface, `AiContextBuilder` phi định danh, prompt template và guardrails.
  - Endpoint `GET /api/v1/ai/status` báo cáo trạng thái cấu hình `GEMINI_API_KEY` / `GEMINI_MODEL` (không lộ secret, giữ `NOT_CONFIGURED` an toàn khi chưa có khóa). Chi tiết xem tại [GEMINI_AI_ARCHITECTURE.md](GEMINI_AI_ARCHITECTURE.md) và [AI_ROADMAP.md](AI_ROADMAP.md).
- **Chi tiết thiết kế dữ liệu:** Xem [DATA_ARCHITECTURE.md](DATA_ARCHITECTURE.md), [DATA_PIPELINE.md](DATA_PIPELINE.md), [DATA_QUALITY.md](DATA_QUALITY.md), [DATA_DICTIONARY.md](DATA_DICTIONARY.md) và [LAKEHOUSE_ROADMAP.md](LAKEHOUSE_ROADMAP.md).

---

## 8. Tổ Chức Repository & Phân Định Ranh Giới (`ML-QA-03`, 2026-11-22)

Để người đọc nhận diện tức thì Frontend (`apps/web/`), Backend (`services/api/`), dữ liệu (`data/`), tài liệu (`docs/`) và scripts kiểm thử mà vẫn giữ nguyên Modular Monolith một tiến trình Python:
- **Sơ đồ đầy đủ & quy tắc vị trí:** Xem [REPOSITORY_STRUCTURE.md](REPOSITORY_STRUCTURE.md).
- **Ranh giới bên trong `services/api/app/`:** `core/` (cấu hình, chuẩn hóa lỗi, đọc CSV nền), `modules/analytics/` (API phân tích/dashboard), `data_pipeline/` (batch Bronze → Silver → Gold), `ml/` (dự báo & đánh giá 7 ngày + API `/api/v1/forecast/*`), `ai/` (chuẩn bị Gemini provider).
- **Phân loại tests:** Backend pytest chia tách `services/api/tests/ml/` (chuyên cho ML & forecast repository), `services/api/tests/ai/` (AI readiness, POST insights, fake SDK, rate limiter) và tests chung/API tại `services/api/tests/` (giữ chung `conftest.py`); Web tests tách rõ `apps/web/tests/unit/` (Node unit tests chạy trong `check.ps1` và CI) và `apps/web/tests/e2e/` (kịch bản Playwright CLI chạy thủ công khi bật server local).

---

## 9. Bổ Sung `AI-04` — Trợ Lý Phân Tích Bán Lẻ Với Gemini (Offline Tested)

- **Endpoint & Luồng Backend:** Bổ sung `POST /api/v1/ai/insights` (sync handler chạy trong threadpool của FastAPI) và hoàn thiện `GET /api/v1/ai/status` với 4 trạng thái local (`NOT_CONFIGURED`, `SDK_MISSING`, `DISABLED`, `READY_WITH_API_KEY`). Router gọi `resolve_analytics_repository(settings).get_business_analytics(...)` một lần duy nhất cho cả prompt và `grounded_metrics`.
- **Kiểm soát an toàn & giới hạn cục bộ:** Công tắc fail-closed `GEMINI_GENERATION_ENABLED=false` (`.env.example`), optional SDK `google-genai==2.8.0` (`services/api/requirements-ai.txt`), timeout `15s`, `max_output_tokens=600`, tắt SDK retry (`HttpRetryOptions(attempts=1)`), guard `LocalAiRateLimiter` (1 concurrent / 5 attempts mỗi 60 giây), tách `system_instruction` khỏi JSON/question, gắn `answer_verification_status="UNVERIFIED_LLM_OUTPUT"`.
- **Web App `/assistant`:** Giao diện `apps/web/src/app/assistant/page.tsx` hiển thị trạng thái Gemini, bộ lọc ngày/danh mục từ `/api/v1/analytics/overview`, render câu trả lời text thuần và tách biệt căn cứ số liệu Backend. Chi tiết tại [docs/AI_ASSISTANT.md](file:///d:/luufilecode/DoAnTotNghiep/docs/AI_ASSISTANT.md).
- **Trạng thái kiểm chứng:** **Offline tested** (mock provider, fake SDK, Playwright `MOCK_FOR_TEST_ONLY`). Gọi mạng Google Gemini thật giữ trạng thái **`NOT_VERIFIED / PENDING_USER_ACTION`**.

---

## 10. Bổ Sung `DS-06` — Hỗ Trợ Quyết Định Quy Tắc Thống Kê Có Căn Cứ

- **Module Backend (`services/api/app/modules/recommendations/`):** Cung cấp `GET /api/v1/recommendations/overview` đọc dữ liệu kỳ hiện tại và kỳ liền trước qua `resolve_analytics_repository(settings)`. Đánh giá 3 quy tắc tất định (`R1 — REVENUE_DECLINE <= -10%`, `R2 — PRODUCT_REVENUE_CONCENTRATION >= 40%`, `R3 — CATEGORY_REVENUE_CONCENTRATION >= 60%`) với `rule_set_version="ds-06-v1"` và `method="RULE_BASED"` (không phải AI).
- **Kiểm soát nhất quán & giới hạn:** Trả `503 DECISION_CONTEXT_INVALID` nếu phát hiện lệch tổng doanh thu/sản lượng hoặc lệch tiền tệ/provenance giữa các bảng tổng hợp, trả `422 VALIDATION_ERROR` cho tham số hoặc khoảng ngày không hợp lệ. Tách trạng thái `EMPTY`, `PARTIAL`, `READY` và `NOT_APPLICABLE` (`CATEGORY_FILTER_ACTIVE`).
- **Web App `/decisions`:** Hiển thị bộ lọc (`window_days`, `as_of_date`, `category`), so sánh hai kỳ, thẻ dấu hiệu kèm căn cứ và bảng đối chiếu cả 3 quy tắc; không có hành động phê duyệt/nhập hàng giả. Chi tiết tại [docs/DECISION_SUPPORT.md](file:///d:/luufilecode/DoAnTotNghiep/docs/DECISION_SUPPORT.md).

---

## 11. Bổ Sung `AUTH-09` — Xác Thực PostgreSQL, Phiên Bearer Độc Lập & Next.js Thin BFF

- **Backend FastAPI (`services/api/app/modules/auth/`):**
  - Tách biệt **Mobile/API contract** (`/api/v1/auth/login`, `/me`, `/logout`, `/change-password`) dùng opaque Bearer token `32` bytes (`secrets.token_urlsafe(32)`, lưu SHA-256 trong `auth_sessions`, TTL `8` giờ), hoàn toàn không phụ thuộc cookie/HTML Next.js.
  - Mật khẩu băm bằng **Argon2id**; CLI bootstrap idempotent (`python -m app.modules.auth.cli create-admin --username admin`) tạo tài khoản khởi tạo với `must_change_password=true`, không nhận mật khẩu trên dòng lệnh và không tự tạo user lúc startup.
  - Bảo vệ **14/14 endpoint nghiệp vụ** qua `require_business_user` (`401 AUTHENTICATION_REQUIRED`, `403 PASSWORD_CHANGE_REQUIRED` khi chưa đổi mật khẩu lần đầu, `503` fail-closed khi DB lỗi) kèm `LocalLoginRateLimiter` (`5` thất bại/`15` phút theo `(username, client_ip)`).
- **Web App Same-Origin BFF (`apps/web/src/app/api/v1/[...path]/route.ts`, `/health/route.ts`):**
  - Trình duyệt chỉ giao tiếp cùng origin `http://127.0.0.1:3000`; Next.js BFF giữ cookie `HttpOnly` host-only `retail_decision_session`, loại `access_token` khỏi JSON trả về browser, tước `Authorization`/`Cookie` gửi từ client, kiểm tra `Origin` + `Content-Type: application/json` trên mutation (`403 REQUEST_ORIGIN_REJECTED`) và gắn `Authorization: Bearer` sang `API_INTERNAL_BASE_URL` (`http://127.0.0.1:8000`).
  - Bảo vệ SSR tại `AppSectionLayout` và `/change-password` qua `getServerAuthState()` trong ranh giới `<Suspense>` tương thích Next.js 16 `cacheComponents: true`. Chi tiết tại [docs/AUTHENTICATION.md](file:///d:/luufilecode/DoAnTotNghiep/docs/AUTHENTICATION.md).

---

## 12. Bổ Sung `SALES-11` — Sổ Đơn Hàng PostgreSQL, Worker Bền Vững & Gold Version Bất Biến

- **Module Backend `services/api/app/modules/sales/`:**
  - Cung cấp 8 REST endpoint `/api/v1/sales/*` phục vụ xem đơn hàng phân trang/tìm kiếm/lọc từ PostgreSQL, xem chi tiết dòng SKU, tải/xem trước CSV 2 bước (`POST /imports/preview`), xác nhận nhập bất đồng bộ (`POST /imports/{id}/commit` → `202`) và thử lại publish (`POST /imports/{id}/retry` → `202`), chia quyền `require_business_user` (GET) và `require_admin_business_user` (POST).
  - Parser dùng chung (`parser.py`) áp dụng chuẩn CSV V1 (`2 MiB` UTF-8, `10.000` dòng, `Decimal` nguyên đồng VND, kiểm tra metadata đồng nhất theo đơn, **All-or-Nothing**), phân loại `NEW` / `DUPLICATE_SKIP` / `ORDER_CONFLICT` dựa trên `content_hash_sha256` và khóa nghiệp vụ `(source_namespace, external_order_id)`. Chi tiết tại [docs/SALES_IMPORT.md](file:///d:/luufilecode/DoAnTotNghiep/docs/SALES_IMPORT.md).
- **Worker nhẹ trong vòng đời FastAPI (`SalesImportWorker`):**
  - Chạy trong `lifespan` của FastAPI (không dựng Celery/Redis/port phụ), điều phối qua bảng `sales_import_jobs` (`SELECT ... FOR UPDATE SKIP LOCKED`, partial unique index, phục hồi lease hết hạn khi restart).
  - Chia hai checkpoint độc lập: Checkpoint 1 ghi all-or-nothing đơn mới vào PostgreSQL (`pg_advisory_xact_lock`, tăng `data_version`); Checkpoint 2 đọc snapshot `REPEATABLE READ` **toàn bộ đơn hàng thuộc phạm vi nguồn**, đóng DB rồi chạy `Bronze -> Silver -> Gold` vào thư mục phiên bất biến `data/lake/gold/versions/<gold_run_id>/`, kiểm tra chéo tổng số liệu & SHA-256 và đổi nguyên tử một pointer `published_gold_manifest.json` duy nhất dưới lease/watermark fencing trên `sales_publish_state`.
- **Đồng bộ consumer & bảo vệ dự báo (`ml/`):**
  - Tất cả consumer (`GoldDuckDbAnalyticsRepository`, `ForecastingDatasetBuilder`, `ForecastRepository`, `/lakehouse/*`, `/recommendations/*`, `/ai/*`) đọc thống nhất một snapshot từ `load_active_gold_snapshot`, hỗ trợ manifest `v1` cũ và chặn path traversal.
  - Khi active Gold chuyển sang dữ liệu vận hành mới hoặc lệch nguồn/tiền tệ so với model đang lưu, `ForecastRepository` trả `SOURCE_MISMATCH` / `503 FORECAST_SOURCE_MISMATCH` thay vì phục vụ dự báo cũ.
- **Web App `/sales` (`apps/web/src/components/sales/`):**
  - Giao diện tiếng Việt chuẩn Retail Signal gồm bộ lọc server-side, KPI tổng từ Backend, drawer chi tiết đơn hàng, wizard 3 bước chọn tệp → xem trước/lỗi từng dòng → theo dõi worker & mở Dashboard sau `PUBLISHED`, và tab lịch sử kèm nút `Retry`. Same-Origin BFF (`bff.ts`, `route.ts`) áp dụng stream size limit trước khi buffer body.


---

## 13. Bổ Sung `AI-12` — Kích Hoạt Gemini Live Có Kiểm Chứng Qua Local Gateway (`2026-11-23`)

- **Hai chế độ `GeminiProvider` (`services/api/app/ai/providers/gemini.py`):** Hỗ trợ song song **Direct SDK (`google-genai`)** (`15s` timeout, `600` output tokens, `1` attempt) và **OpenAI-compatible Gateway (`GEMINI_BASE_URL`)** dùng `httpx` lõi (`25s` timeout < trần `30s` của Next.js BFF, `follow_redirects=False`). Từ LOCAL-SETUP ngày 2026-11-24, ngân sách output mặc định của gateway là `600` tokens cho diễn giải ngắn; cấu hình local chọn `gemini/gemini-3.5-flash-lite` sau khi thử tuyến cũ timeout. Không thay đổi timeout, retry, URL guard hoặc API contract; xem ADR-019.
- **Kiểm soát URL & bảo mật:** `_normalize_gateway_base_url` chỉ cho phép `https://` bên ngoài hoặc `http://` **duy nhất trên loopback** (`127.0.0.1`, `localhost`, `::1`, tự đặt `trust_env=False`), từ chối userinfo/query/fragment/ký tự điều khiển (`NOT_CONFIGURED`). Toàn bộ khóa API giữ ở `.env.auth.local` Backend; `apps/web` không nhận secret và `/assistant` khóa nút gửi ngay khi AI chưa sẵn sàng, đang tải/lỗi dữ liệu hoặc `total_records == 0`.
- **Liên kết với Sales-11 / Gold Snapshot:** `POST /api/v1/ai/insights` đọc thống nhất một snapshot từ `load_active_gold_snapshot` (`manifest_version=2` / `v1`), trả `503 LAKEHOUSE_NOT_READY` khi manifest lỗi thay vì fallback CSV thô, chỉ gửi `AiContextSummary` tổng hợp và gắn `UNVERIFIED_LLM_OUTPUT` (`LIVE_GEMINI_VERIFIED` cục bộ qua `9router` trên `127.0.0.1:20128/v1`). Chi tiết tại [docs/AI_ASSISTANT.md](file:///d:/luufilecode/DoAnTotNghiep/docs/AI_ASSISTANT.md).

---

## 14. Bổ Sung `AUTH-16` — Phân Quyền Theo Vai Trò (RBAC), Quản Trị Thành Viên & Phiên Đăng Nhập

- **Schema Migration `20261123_0003`:** Mở rộng `auth_users.role` (`admin | manager | analyst | viewer`, giữ `is_admin` đồng bộ bằng ràng buộc DB `(role = 'admin') = is_admin`) và `auth_sessions.public_id` (`ses_<hex>`) + `client_ip` (đã sanitize) không làm gián đoạn tài khoản `admin` hiện hữu.
- **Tầng kiểm soát quyền Backend (`services/api/app/modules/auth/dependencies.py`):**
  - Mở rộng `AuthUserPublic` thêm `role`, `is_active`, `permissions`.
  - Áp dụng `require_permissions(...)` / `require_admin_business_user` tại FastAPI cho từng phân hệ (`dashboard`, `analytics`, `forecasting`, `decisions`, `data_quality`, `assistant`, `sales:view`, `sales:import`, `users:manage`).
  - Bảo vệ nguyên tắc **không khóa/hạ quyền admin hoạt động cuối cùng** (`409 LAST_ADMIN_PROTECTED` dùng khóa hàng PostgreSQL `FOR UPDATE` chống race condition), khóa tài khoản tự động thu hồi toàn bộ phiên active trong cùng transaction.
- **Web App `/settings` & BFF (`apps/web/`):**
  - Mở allowlist BFF cho `GET/POST /api/v1/auth/users`, `PATCH/DELETE /api/v1/auth/users/{id}`, `POST /api/v1/auth/users/{id}/revoke-sessions`, `GET /api/v1/auth/sessions`, `POST /api/v1/auth/sessions/{id}/revoke` (thêm method `PATCH` có kiểm tra `Origin` + `Content-Type`).
  - Thay placeholder `/settings` bằng giao diện thật tiếng Việt đời thường: thông tin tài khoản & đổi mật khẩu, quản lý phiên đăng nhập cá nhân & thu hồi phiên, và tab Quản trị thành viên (chỉ hiển thị cho `admin`). Sidebar ẩn/hiện route theo quyền thực tế từ Backend.

---

## 15. Bổ Sung `PRODUCTS-17` — Danh Mục Sản Phẩm, Tồn Kho & Liên Kết Bán Hàng

- **Schema Migration `20261123_0004`:** Bổ sung 6 bảng PostgreSQL (`product_categories`, `products`, `inventory_items`, `inventory_adjustments`, `product_import_batches`, `product_import_errors`) dùng `NUMERIC(18, 2)` cho giá bán/giá vốn `VND`, ràng buộc tồn kho `>= 0` và nhật ký điều chỉnh bất biến.
- **Module Backend `services/api/app/modules/products/`:**
  - Cung cấp các endpoint REST `/api/v1/products/*` và `/api/v1/inventory/*` với Pydantic strict schema, lọc/tìm kiếm/phân trang, tạo/sửa sản phẩm (ngừng bán thay vì xóa), import CSV hai bước preview/confirm chống trùng & kiểm tra `provenance` server-owned, và điều chỉnh tồn kho an toàn đồng thời (`FOR UPDATE` + `idempotency_key` tùy chọn).
  - Liên kết chỉ đọc sang `sales_orders`/`sales_order_items` theo `(source_namespace, external_product_id)` để hiển thị số đơn, sản lượng bán, doanh thu lịch sử và phát hiện mã sản phẩm trong đơn bán chưa có trong danh mục mà không bao giờ sửa dữ liệu giao dịch cũ.
  - Phân quyền RBAC tại FastAPI: `admin` và `manager` có quyền thêm/sửa/import/điều chỉnh; `analyst` và `viewer` chỉ xem (`403 ROLE_PERMISSION_DENIED` khi ghi).
- **Web App `/products` (`apps/web/src/components/products/`):** Trang `Sản phẩm & tồn kho` đi qua Same-Origin Next.js BFF với ngôn ngữ tiếng Việt đời thường chuẩn UI-14, bảng desktop/thẻ mobile, drawer chi tiết & lịch sử điều chỉnh, wizard import CSV, form thêm/sửa & điều chỉnh tồn kho có validation và đầy đủ trạng thái Loading/Empty/Error/Retry.


## FORECAST-19 — Source-aligned forecast release (2026-11-23)

Giữ Python/FastAPI Modular Monolith và Next.js BFF. Offline CLI pin immutable Gold snapshot -> kiểm chứng lịch -> feature/split/train/evaluate -> staging -> atomic active pointer. Các HTTP `/api/v1/forecast/*` chỉ đọc verified run. Cùng source identity được kiểm ở forecast, recommendations và AI context; filtered scope không dùng forecast tổng thể. Không thêm queue/service/dependency hay thay dữ liệu PostgreSQL/Bronze/Silver/Gold. Xem [ML_ARCHITECTURE](ML_ARCHITECTURE.md) và [ADR-018](DECISIONS.md).


---

## 16. Bổ Sung `REPORTS-24` — Báo Cáo Kinh Doanh, Xuất CSV & In/Lưu PDF (`/reports`, 2026-11-24)

- **Backend Modular Monolith (`services/api/app/modules/analytics/reports_*.py`):**
  - Mở `GET /api/v1/reports/preview` và `GET /api/v1/reports/export.csv` phục vụ đọc/tải xuống 4 báo cáo (`daily_revenue`, `product_performance`, `current_inventory`, `revenue_forecast_7d`) dưới RBAC tương ứng từng miền dữ liệu (`analytics:view`, `products:view` + `inventory:view`, `forecasting:view`).
  - Dùng DuckDB đọc Gold/Silver Parquet (hoặc CSV fallback) cho báo cáo doanh thu/sản phẩm, PostgreSQL scoped theo `source_namespace` cho tồn kho hiện tại theo địa điểm không trùng lặp tổng chuỗi, và `ForecastRepository` cho dự báo tổng doanh thu 7 ngày.
  - Xuất CSV dùng stdlib `csv` (UTF-8 BOM `\ufeff`, VND số nguyên, ngày ISO, chống CSV Formula Injection, `Cache-Control: no-store`) kèm snapshot pinning (`expected_snapshot_token` -> `409 REPORT_SNAPSHOT_CHANGED`).
  - Mở rộng `POST /api/v1/ai/insights` với `context_scope="reports"` chỉ truyền tối đa 7 dòng tóm tắt sau lọc, chỉ kích hoạt khi người dùng bấm nút. Xem chi tiết tại [REPORTING.md](file:///d:/luufilecode/DoAnTotNghiep/docs/REPORTING.md).
- **Next.js BFF & Web `/reports` (`apps/web/`):**
  - BFF mở allowlist stream binary có kiểm soát duy nhất cho `GET /api/v1/reports/export.csv` (`Content-Type: text/csv`, làm sạch `Content-Disposition`, giữ JSON error envelope & bảo vệ cookie session).
  - Giao diện `/reports` bằng tiếng Việt đời thường, guard dirty-filter, tải CSV đủ toàn bộ dòng sau lọc, in / lưu PDF qua `window.print()` và `@media print` A4 landscape (lặp `<thead>` qua nhiều trang, ẩn sidebar/điều khiển), và nút **Xem tóm tắt** AI theo yêu cầu (`assistant:use`).

---

## 17. Bổ Sung `STOCK-28` — Sổ Kho Theo Địa Điểm, Kiểm Kê, Điều Chuyển Hai Bước & Khối `D18` (`/inventory`, 2026-11-26)

- **Backend Modular Monolith (`services/api/app/modules/inventory/` + migration `20261126_0026`):**
  - Lưu trữ 12 bảng sổ kho vận hành trong PostgreSQL (không lưu trong DuckDB/Parquet): `stock_cutover_runs`/`lines`, `stock_balances` (`opening_quantity + posted_movements_net == on_hand_quantity`, tách `inbound_in_transit_quantity`/`outbound_in_transit_quantity`), `stock_ledger_entries` (chỉ thêm mới), `stocktake_sessions`/`lines`, `stock_transfers`/`lines`/`receipts`/`receipt_lines`, `stock_adjustment_docs`/`lines`.
  - Mở `21` operations mới dưới `/api/v1/inventory/*` (`workspace`, `overview-summary`, `balances*`, `movements`, `cutover*`, `reconcile`, `stocktakes*`, `transfers*`, `documents*`) thực thi quyền `inventory:view`/`inventory:adjust` + phạm vi chi nhánh `ORG-45` `UserLocationScope` (`403`) + khóa dòng tăng dần `FOR UPDATE` + `idempotency_key` + cấm âm kho (`409 INSUFFICIENT_STOCK`).
  - Đồng bộ một nguồn sang `products` (`InventoryItem` & `InventoryLocationStock`), `reports` (`current_inventory`), `recommendations`/`decisions` (`sellable_quantity`, `in_transit_inbound_quantity`) và khối `D18` (`inventory_operations` — mở rộng `VALID_DASHBOARD_WIDGET_IDS = 14`, `0` LLM call). Giữ trung thực giá vốn mở sổ trống (`UNVERIFIED_OPENING_COST`) và vòng quay/nhập từ NCC chờ `PURCHASE-29` / `FINANCE-31`.
- **Next.js BFF & Web `/inventory` (`apps/web/`):**
  - Mở allowlist BFF cùng origin cho toàn bộ endpoint sổ kho, bổ sung mục điều hướng `Sổ kho & điều chuyển` (`/inventory`), màn hình 4 tab tiếng Việt đời thường kèm drawer đối soát phương trình/lịch sử/phiếu nhận hàng, khối `D18` trên `/dashboard` và badge `Đang chuyển đến` trên `D10` & `/decisions`.

---

## 18. Bổ Sung `PURCHASE-29` — Nhà Cung Cấp, Đơn Mua Hàng, Nhận Hàng Có Giá Vốn Thực & Trả Nhà Cung Cấp (`/purchasing`, 2026-11-26)

- **Backend Modular Monolith (`services/api/app/modules/purchasing/` + migration `20261126_0027`):**
  - Lưu trữ `10` bảng vận hành mua hàng trong PostgreSQL (`suppliers`, `supplier_product_terms`, `purchase_orders`, `purchase_order_lines`, `purchase_order_events`, `goods_receipts`, `goods_receipt_lines`, `purchase_vendor_returns`, `purchase_vendor_return_lines`, `purchase_cost_snapshots`) và mở rộng `stock_balances` / `stock_ledger_entries` (`PURCHASE_RECEIPT`, `VENDOR_RETURN_OUT`, `VERIFIED_RECEIPT_COST`).
  - Mở `14` paths / `21` operations dưới `/api/v1/purchasing/*` thực thi RBAC (`inventory:view`, `inventory:adjust`) và `ORG-45` `UserLocationScope` (`403` chéo chi nhánh).
  - Bảo đảm bất biến cung ứng: duyệt PO (`APPROVED`) chỉ tăng `pending_po_inbound_quantity` và không tăng tồn kho; chỉ phiếu nhận `POSTED` (`PNM-...`) mới ghi nguyên tử `StockLedgerEntry` + `StockBalance` + `PurchaseCostSnapshot` + đồng bộ `InventoryLocationStock`/`InventoryItem`; chặn nhận vượt (`409 PO_OVER_RECEIPT_BLOCKED`), đóng phần còn lại (`CLOSED`) giữ nguyên lịch sử chứng từ, hỗ trợ trả hàng NCC (`THN-...`), và giữ trung thực `payment_settlement_status = 'UNTRACKED_NO_AP_SCOPE'`.
  - Đồng bộ liên phân hệ sang `/inventory`, khối `D18` & `D10` trên `/dashboard` (`0` lượt LLM thụ động), `/decisions` (`pending_po_inbound_quantity` + điều khoản NCC ưu tiên, giữ `suggested_order_quantity = None`) và tự động mở khóa quy tắc `PURCHASE_ORDER_OVERDUE` trên `/alerts`.
- **Next.js BFF & Web `/purchasing` (`apps/web/`):**
  - Mở allowlist BFF cùng origin cho toàn bộ endpoint `/api/v1/purchasing/*`, bổ sung mục điều hướng `Nhà cung cấp & mua hàng` (`/purchasing`), không gian 4 tab tiếng Việt đời thường kèm ngăn kéo chi tiết PO/nhận hàng từng phần/trả hàng NCC và đồng bộ sang `/inventory`, `/dashboard`, `/decisions`.

---

## 19. Bổ Sung `SALES-30` — Đơn Bán Vận Hành Mới, Xuất Kho Nguyên Tử `SALE_ISSUE` & Hóa Đơn Bán Lẻ (`/sales?tab=operational`, 2026-11-26)

- **Backend Modular Monolith (`services/api/app/modules/sales/operational_*.py` + migration `20261126_0028`):**
  - Lưu trữ `3` bảng đơn bán vận hành trong PostgreSQL (`operational_sale_orders`, `operational_sale_lines`, `operational_sale_events`) liên kết 1:1 qua `linked_sales_order_id` & `linked_import_batch_id` và mở rộng `stock_ledger_entries` (`SALE_ISSUE`, `OPERATIONAL_SALE`).
  - Mở `8` paths / `10` operations mới dưới `/api/v1/sales/{operational-workspace,operational-orders*}` thực thi RBAC (`sales:view` cho đọc, `sales:operate` cho tạo/sửa nháp/xác nhận xuất kho/hủy/xuất bản lại) và `ORG-45` `UserLocationScope` (`403` chéo chi nhánh).
  - Bảo đảm bất biến bán hàng – xuất kho: lưu `DRAFT` chưa trừ tồn kho; xác nhận `CONFIRMED` khóa dòng tăng dần `(location_id, product_id)`, chặn thiếu tồn (`409 INSUFFICIENT_STOCK`), ghi nguyên tử `StockLedgerEntry(SALE_ISSUE)` + `StockBalance` + đồng bộ `InventoryLocationStock`/`InventoryItem` + `SalesOrder` + `SalesImportJob(PUBLISH_ONLY)` (đánh thức `SalesImportWorker`), khóa bất biến `409 OPERATIONAL_SALE_IMMUTABLE`, giữ `MANUAL_RECORD_ONLY_NO_LIVE_BANK`, làm tròn `VND_INTEGER_HALF_UP` khớp `1 VND`, tách biệt hoàn toàn với nhập CSV/Excel lịch sử (không trừ kho), và tự động bảo đảm ánh xạ kênh–cửa hàng `VERIFIED` để `/dashboard` & `METRIC-41` không lệch phạm vi (`0` lượt LLM thụ động).
- **Next.js BFF & Web `/sales` (`apps/web/`):**
  - Mở allowlist BFF cùng origin cho toàn bộ endpoint `/api/v1/sales/operational-*`, nâng cấp `/sales` thành 3 phân mục tiếng Việt đời thường (`Danh sách đơn hàng` có bộ lọc nguồn đơn `Đơn bán mới tại quầy` / `Tệp nhập lịch sử`, `Đơn bán mới & xuất kho` kèm tạm tính hệ thống/ngăn kéo chốt đơn/biểu mẫu in hóa đơn bán lẻ `window.print()`, `Lịch sử nhập dữ liệu`), và bổ sung bộ lọc + liên kết `Xem hóa đơn` từ sổ cái `SALE_ISSUE` trên `/inventory`.

---

## 20. Bổ Sung `FINANCE-31` — Trả Hàng Khách, Đảo Giá Vốn Xuất Bán Lịch Sử & Báo Cáo Lợi Nhuận Gộp Vận Hành (`/finance` & Khối `D18`, 2026-11-26)

- **Backend Modular Monolith (`services/api/app/modules/finance/` + migration `20261126_0029`):**
  - Lưu trữ `3` bảng chuẩn hóa 3NF trong PostgreSQL (`sale_line_cost_snapshots`, `sales_customer_returns`, `sales_customer_return_lines`) và mở rộng `stock_ledger_entries` (`CUSTOMER_RETURN_RESTOCK`, `CUSTOMER_RETURN_DAMAGED_IN`, `CUSTOMER_RETURN_DAMAGE_WRITEOFF`, `CUSTOMER_RETURN`) cùng `operational_sale_events` (`CUSTOMER_RETURN_POSTED`).
  - Mở `7` paths / `8` operations dưới `/api/v1/finance/{profitability,cost-coverage,returnable-sales,returns/quote,returns,returns/{return_id},returns/{return_id}/refund}` thực thi RBAC phân tầng (`analytics:view` + `inventory:view` cho báo cáo tổng hợp; `sales:view` cho danh sách/chi tiết phiếu trả; `sales:operate` cho ghi sổ trả hàng và cập nhật hoàn tiền) kết hợp phạm vi chi nhánh `ORG-45` `UserLocationScope` (`403` chéo chi nhánh).
  - Bảo đảm bất biến giá vốn & hoàn trả: khóa chụp giá vốn bình quân gia quyền tại thời điểm xuất bán (`WEIGHTED_AVERAGE_AT_ISSUE`) không để giá nhập mua mới sửa ngược lợi nhuận quá khứ; làm tròn lũy kế `VND_INTEGER_HALF_UP` chống trả vượt số lượng (`409 RETURN_EXCEEDS_SOLD_QUANTITY`) và hoàn vượt trần (`409 OVER_REFUND_BLOCKED`, `409 REFUND_ALREADY_SETTLED`, `MANUAL_RECORD_ONLY_NO_LIVE_BANK`, replay cùng `idempotency_key` không nhập kho/hoàn tiền hai lần); hàng `RESTOCKABLE` nhập lại kho theo đúng đơn giá vốn gốc lúc xuất bán, hàng `DAMAGED` ghi cặp bút toán nhận–hủy giữ nguyên trong giá vốn ròng; dòng thiếu giá vốn giữ `NULL` (không gán `= 0`), định giá tồn mở sổ gắn `UNVERIFIED_OPENING_COST_UNKNOWN`, và công bố rõ `GROSS_PROFIT_PRE_OPERATING_EXPENSE_UNAPPROVED` (không gọi là lợi nhuận ròng).
  - **Từ ODOO-W1-03 (`20261231_0064`):** quầy, online, khách trả, trả nhà cung cấp, chuyển kho và kiểm kê dùng chung phép tính trong `inventory/valuation.py`. Mỗi dòng sổ kho ghi giá trị trước, thay đổi, sau và chênh lệch. `sale_line_cost_snapshots` giữ giá vốn cho cả dòng đơn quầy lẫn dòng đơn online (`commerce_order_item_id`, duy nhất). Giá vốn chỉ có trong phản hồi API khi tài khoản có `finance:view_cost` (`hide_cost_without_permission`).
  - Cấp `profit_overview` trực tiếp trên `GET /api/v1/inventory/overview-summary` (hỗ trợ lọc `start_date`/`end_date`, `0` lượt LLM thụ động, giữ `VALID_DASHBOARD_WIDGET_IDS = 14` & `7` công cụ AI) và tự động mở khóa + quét quy tắc `RETURN_SPIKE_ALERT` sang `AVAILABLE` trên `/alerts` khi phát sinh phiếu trả hàng.
- **Next.js BFF & Web `/finance` (`apps/web/`):**
  - Mở allowlist BFF cùng origin cho toàn bộ endpoint `/api/v1/finance/*` và route bảo vệ `/finance`, bổ sung mục điều hướng `Trả hàng & lợi nhuận` (`/finance`), không gian 3 phân mục tiếng Việt đời thường (`Lợi nhuận gộp & độ phủ giá vốn`, `Khách trả hàng & hoàn tiền` kèm trình lập phiếu trả hỗn hợp và ngăn kéo xác nhận hoàn tiền thủ công, `Định giá tồn kho & mở sổ`), liên kết `Lập phiếu trả hàng` từ ngăn kéo đơn bán trên `/sales`, liên kết `Xem phiếu trả hàng` từ sổ cái kho trên `/inventory`, và tích hợp dải thẻ lợi nhuận gộp + độ phủ giá vốn + khoan sâu thật vào khối `D18` (`InventoryOperationsCard`) trên `/dashboard`.

---

## 21. Bổ Sung `REPLENISH-34` — Đề Xuất Bổ Sung & Phân Bổ Hàng Tồn Kho, Duyệt Bất Biến & Sinh Chứng Từ Nháp Idempotent (`/replenishment` & Khối `D10`, 2026-11-26)

- **Backend Modular Monolith (`services/api/app/modules/replenishment/` + migration `20261126_0030`):**
  - Lưu trữ `4` bảng chuẩn hóa 3NF trong PostgreSQL (`replenishment_plans`, `replenishment_plan_versions`, `replenishment_plan_lines`, `replenishment_plan_events`) và bảo vệ phiên chụp dữ liệu (`pinned_snapshot_id`, `outcome_evaluated_snapshot_id`) trong `lakehouse/service.py`.
  - Mở `11` paths / `12` operations dưới `/api/v1/replenishment/{workspace,overview-summary,preview,plans,plans/{plan_id},plans/{plan_id}/{adjust,submit,approve,reject,create-drafts,evaluate-outcome}}` thực thi RBAC phân tầng (`decisions:view` + `inventory:view` cho đọc/mô phỏng; `decisions:propose` + `inventory:view` cho tạo/điều chỉnh/trình duyệt/đối chiếu kết quả; `decisions:approve` + `inventory:adjust` cho phê duyệt và sinh chứng từ nháp) kết hợp cô lập chi nhánh `ORG-45` `UserLocationScope` (`403` chéo chi nhánh và chặn `CHAIN_SKU` với tài khoản `SCOPED`).
  - Bảo đảm bất biến vị thế tồn kho, dự báo sản lượng cùng phạm vi và không tự động đặt hàng (`replenish-policy-v1.0`): không tính trùng `pending_po_inbound_quantity` hoặc `inbound_in_transit_quantity` (và không trừ hai lần `outbound_in_transit_quantity` tại kho xuất); tuyệt đối không chia dự báo doanh thu xuống mặt hàng; tự động từ chối sinh số lượng (`ABSTAINED_MISSING_INPUTS`, `suggested_qty = None`) khi thiếu ánh xạ kênh, lịch sử sản lượng hoặc điều khoản cung ứng; phân bổ tồn dư kho nguồn không cấp trùng giữa nhiều cửa hàng, làm tròn `MOQ`/bội số đặt hàng, áp trần ngân sách theo điểm ưu tiên tất định (`is_probability_of_success = False`), lưu phiên bản bất biến `v1 -> v2`, khóa `409 REPLENISHMENT_EVIDENCE_STALE`, chỉ sinh `PurchaseOrder(DRAFT)` & `StockTransfer(DRAFT)` idempotent (`409 REPLENISHMENT_DRAFTS_ALREADY_CREATED`), và đồng bộ hậu kiểm quan sát trước–sau phi nhân quả sang `DecisionOutcomeEvaluation`.
- **Next.js BFF & Web `/replenishment` (`apps/web/`):**
  - Mở allowlist BFF cùng origin cho toàn bộ endpoint `/api/v1/replenishment/*` và route bảo vệ `/replenishment`, bổ sung mục điều hướng `Đề xuất bổ sung hàng` (`/replenishment`), màn hình 2 phân mục tiếng Việt đời thường (`Tính toán & Lập kế hoạch bổ sung`, `Danh sách kế hoạch & Phê duyệt`) kèm ngăn kéo chi tiết điều chỉnh số lượng/ngân sách từng dòng, phê duyệt, khởi tạo đơn mua/phiếu chuyển kho nháp và đối chiếu thực nhận, liên kết hai chiều với `/decisions`, `/purchasing`, `/inventory`, và tích hợp tóm tắt bổ sung xác thực vào khối `D10` (`PriorityRecommendationsCard`) trên `/dashboard` (`0` lượt LLM thụ động, giữ `VALID_DASHBOARD_WIDGET_IDS = 14` & `7` công cụ AI).

---

## 22. Bổ Sung `CUSTOMER-38` — Hồ Sơ Khách Hàng Tùy Chọn, Kho PII 3NF Tách Biệt, Phân Nhóm Sức Mua, Ma Trận Quay Lại & Quyền Riêng Tư (`/customers` & Khối `customer_analytics`, 2026-11-26)

- **Backend Modular Monolith (`services/api/app/modules/customers/` + migration `20261126_0031`):**
  - Lưu trữ `5` bảng chuẩn hóa 3NF trong PostgreSQL (`customer_privacy_policies`, `customer_profiles`, `customer_pii_identities`, `customer_order_links`, `customer_privacy_events`) không sửa đổi bất kỳ cột nào của các bảng giao dịch lịch sử (`sales_orders`, `operational_sale_orders`, `sales_customer_returns`).
  - Mở `8` paths / `10` operations dưới `/api/v1/customers/{workspace,overview-summary,"",/{customer_id},/{customer_id}/privacy-actions,privacy-policy,privacy-policy/run-retention,imports/links}` kèm `Cache-Control: private, no-store`, thực thi RBAC phân tầng (`customers:view`, `customers:manage`, `customers:view_pii`, `customers:privacy_admin`) kết hợp phạm vi chi nhánh `ORG-45` `UserLocationScope` (`403` chéo chi nhánh).
  - Bảo đảm bất biến khách hàng & quyền riêng tư: không bao giờ suy diễn danh tính từ `customer_display_label`; chặn gán lùi liên kết giả vào không gian chuẩn gốc (`student_retail_v2_1`, `default_retail` -> `409 LEGACY_NAMESPACE_BACKFILL_FORBIDDEN`); bảo toàn 100% đơn khách lẻ ẩn danh tách riêng mẫu số; khấu trừ chính xác doanh thu hoàn trả `FINANCE-31` không đếm trùng đơn POS đã xuất bản sang `SalesOrder`; tính RFM trung điểm đồng hạng (`rfm-midpoint-quintile-v1.0`), phân cụm hành vi `StandardScaler + KMeans(random_state=42)`, ma trận kỳ mua đầu (`is_observed = False` cho tháng tương lai) và kiểm định tách mốc thời gian 30 ngày mua lặp lại (`is_predictive_clv = False`); hỗ trợ `OPT_OUT_ANALYTICS`, xóa ẩn danh vĩnh viễn `ANONYMIZE_PII` và rà soát quá hạn bảo lưu (`dry_run` / thực thi); mở công cụ đọc thứ `8` không chứa PII `query_customer_segments_overview` + tường lửa chặn trích xuất PII trong `app/ai/`, và nâng `VALID_DASHBOARD_WIDGET_IDS = 15` (`customer_analytics`).
  - Bổ sung bộ sinh gói nghiên cứu khách hàng tái lập `scripts/datasets/generate_customer_research_pack.py` (`--seed 42`, `DEMO_SYNTHETIC_DATA`).
- **Next.js BFF & Web `/customers` (`apps/web/`):**
  - Mở allowlist BFF cùng origin cho toàn bộ endpoint `/api/v1/customers/*` và route bảo vệ `/customers`, bổ sung mục điều hướng `Khách hàng & phân nhóm` (`/customers`), không gian 4 phân mục tiếng Việt đời thường (`Phân nhóm sức mua & hành trình`, `Tỷ lệ quay lại theo kỳ mua đầu`, `Danh bạ & lịch sử mua`, `Quyền riêng tư & thời hạn lưu trữ`) kèm ngăn kéo chi tiết hồ sơ/mở xem liên hệ có kiểm toán/lịch sử mua & trả hàng/từ chối & xóa ẩn danh, liên kết `Tra cứu hồ sơ khách hàng` từ ngăn kéo đơn bán trên `/sales`, và tích hợp thẻ `CustomerOverviewCard` (`customer_analytics`, `0` lượt LLM thụ động) trên `/dashboard`.

---

## 23. Bổ Sung `MARKETING-62` — Chiến Dịch Khuyến Mãi, Mô Phỏng Xung Đột Không Âm, Đối Chiếu Trước–Trong–Sau & Lịch Sử Giá–Phân Bổ (`/marketing` & Khối `marketing_campaigns`, 2026-11-26)

- **Backend Modular Monolith (`services/api/app/modules/marketing/` + migration `20261126_0032`):**
  - Lưu trữ `6` bảng chuẩn hóa 3NF trong PostgreSQL (`marketing_campaigns`, `marketing_campaign_locations`, `marketing_campaign_targets`, `marketing_coupons`, `marketing_order_attributions`, `marketing_campaign_events`) không thay đổi cấu trúc cột của bất kỳ bảng giao dịch hay danh mục lịch sử nào.
  - Mở `10` paths / `11` operations dưới `/api/v1/marketing/{workspace,overview-summary,campaigns,campaigns/{campaign_id},campaigns/{campaign_id}/status,campaigns/{campaign_id}/coupons,coupons/{coupon_id},preview-discount,research-facts,imports/attributions}` kèm `Cache-Control: private, no-store`, thực thi RBAC (`marketing:view` cho `admin|manager|analyst`; `marketing:manage` cho `admin|manager`; `viewer` bị chặn `403`) và cô lập chi nhánh `ORG-45` `UserLocationScope` (`403` chéo chi nhánh).
  - Bảo đảm bất biến chiết khấu, đơn bán & phương pháp luận: tính chiết khấu đồng nguyên `Decimal` (`VND_INTEGER_HALF_UP`) với 3 chính sách xung đột (`EXCLUSIVE_NO_STACK`, `BEST_DISCOUNT_WINS`, `STACKABLE_CAPPED`) khóa sàn không âm (`net >= 0 VND`); nối nguyên tử dưới khóa dòng `SELECT ... FOR UPDATE` vào `confirm_operational_sale` (`SALES-30`) và giữ bất biến 100% ảnh chụp đơn bán đã chốt khi sửa/tạm dừng/kết thúc chiến dịch; đối chiếu quan sát trước–trong–sau cùng độ dài ngày (`OBSERVATIONAL_BEFORE_DURING_AFTER_ONLY`, `is_causal_uplift = False`) có khấu trừ hoàn trả `FINANCE-31`, công khai mẫu số tiếp cận, giữ `NULL` khi thiếu giá vốn xác thực, nối nhóm khách mua lại 30 ngày (`CUSTOMER-38`) và kiểm tra sẵn sàng dự báo phạm vi (`FORECAST-33B`); cung cấp bảng sự kiện lịch sử giá – độ sâu giảm giá không rò rỉ tương lai (`GET /research-facts`), bộ sinh gói nghiên cứu tái lập `scripts/datasets/generate_marketing_research_pack.py` (`--seed 42`, chặn `student_retail_v2_1`/`default_retail` với `409 LEGACY_NAMESPACE_BACKFILL_FORBIDDEN`), khóa cứng không tự gửi tin nhắn/email ra ngoài (`NO_AUTO_CUSTOMER_DELIVERY`, `409 OUTBOUND_CUSTOMER_MESSAGING_DISABLED`), mở công cụ đọc thứ `9` không chứa PII `query_marketing_campaigns_overview` trong `app/ai/`, và nâng `VALID_DASHBOARD_WIDGET_IDS = 16` (`marketing_campaigns`).
- **Next.js BFF & Web `/marketing` (`apps/web/`):**
  - Mở allowlist BFF cùng origin cho toàn bộ endpoint `/api/v1/marketing/*` và route bảo vệ `/marketing`, bổ sung mục điều hướng `Khuyến mãi & chiến dịch` (`/marketing`), không gian 4 phân mục tiếng Việt đời thường (`Chiến dịch & mã ưu đãi`, `Mô phỏng chiết khấu & xung đột`, `Hiệu quả trước – trong – sau & biên gộp` với biểu đồ Recharts, `Lịch sử giá & dữ liệu phân bổ`) kèm ngăn kéo quản trị chiến dịch/phát hành mã phiếu/nhật ký kiểm toán, tự điền `?campaign_code=...` và liên kết mô phỏng trên `/sales?tab=operational`, và tích hợp thẻ `MarketingOverviewCard` (`marketing_campaigns`, `0` lượt LLM thụ động) trên `/dashboard`.

---

## 24. Bổ Sung `RECOMMEND-63` — Luật Mua Kèm Giỏ Hàng Ẩn Danh, Cá Nhân Hóa Có Đồng Thuận & Kiểm Định Tách Mốc Thời Gian (`/product-recommendations` & Khối `product_recommendations`, 2026-11-26)

- **Backend Modular Monolith (`services/api/app/modules/product_recommender/` + migration `20261126_0033`):**
  - Tách biệt hoàn toàn khỏi module cảnh báo quy tắc `app/modules/recommendations/` (`DS-06`); lưu trữ `4` bảng chuẩn hóa 3NF trong PostgreSQL (`recommender_policies`, `recommender_merchandising_rules`, `recommender_feedback_events`, `recommender_eval_runs`) không thay đổi cấu trúc cột của bất kỳ bảng giao dịch hay danh mục lịch sử nào.
  - Mở `10` paths / `10` operations dưới `/api/v1/product-recommender/{workspace,overview-summary,basket-suggestions,personalized-suggestions,evaluation,evaluation/run,policy,merchandising-rules,merchandising-rules/{rule_id},feedback}` kèm `Cache-Control: private, no-store`, thực thi RBAC (`recommender:view` cho `admin|manager|analyst`; `recommender:manage` cho `admin|manager`; `viewer` bị chặn `403`) và cô lập chi nhánh `ORG-45` `UserLocationScope` (`403` chéo chi nhánh/hồ sơ khách).
  - Bảo đảm bất biến dữ liệu, quyền riêng tư & kiểm định: khai phá luật kết hợp (`support`, `confidence`, `lift`), mua kèm đa dạng hóa `MMR`, nâng cấp cùng danh mục theo tỷ lệ giá và bổ sung khởi đầu lạnh (`COLD_START_FALLBACK`) trên 100% đơn ẩn danh (`customer_id_required = False`, đã khử trùng lặp đơn POS và trừ dòng hoàn trả `FINANCE-31`, kiểm tra tồn khả dụng `StockBalance` và huy hiệu ưu đãi `MARKETING-62`); khóa cứng `422 PERSONALIZED_REQUIRES_CUSTOMER_ID` & `409 PERSONALIZATION_CONSENT_BLOCKED` trên gợi ý cá nhân hóa (`pii_exposed_to_ranker = False`); kiểm định tách mốc thời gian nghiêm ngặt `train_end_date <= cutoff_date < test_start_date` (`TEMPORAL_CHRONOLOGICAL_SPLIT_V1`, `is_causal_lift = False`, `SUGGESTION_ONLY_NO_AUTO_TRANSACTION`); bổ sung bộ sinh gói nghiên cứu `scripts/datasets/generate_recommender_research_pack.py` (`--seed 42`, chặn `student_retail_v2_1`/`default_retail`), mở công cụ đọc thứ `10` không chứa PII `query_product_recommendations_overview` trong `app/ai/`, và nâng `VALID_DASHBOARD_WIDGET_IDS = 17` (`product_recommendations`).
- **Next.js BFF & Web `/product-recommendations` (`apps/web/`):**
  - Mở allowlist BFF cùng origin cho toàn bộ endpoint `/api/v1/product-recommender/*` và route bảo vệ `/product-recommendations`, bổ sung mục điều hướng `Gợi ý sản phẩm` (`/product-recommendations`), không gian 4 phân mục tiếng Việt đời thường (`Cặp sản phẩm thường mua chung` kèm quy tắc trưng bày & phản hồi nhân sự, `Gợi ý theo giỏ hàng (Mua kèm & Nâng cấp)` kèm thử mặt hàng mới chưa có lịch sử, `Gợi ý theo mã khách hàng` có kiểm tra đồng thuận, `Kiểm định thời gian & Cấu hình ngưỡng` kèm biểu đồ Recharts), liên kết `Gợi ý mua kèm cho giỏ này` từ trình lập đơn bán tại quầy trên `/sales?tab=operational` (chưa tự động thêm món), và tích hợp thẻ `ProductRecommendationOverviewCard` (`product_recommendations`, `0` lượt LLM thụ động) trên `/dashboard`.


---

## 25. Bổ Sung `CAUSAL-64` — Thử Nghiệm Đối Chứng, Kiểm Định Giả Định Phương Pháp & Đánh Giá Chính Sách Quyết Định (`/experiments` & Khối `D20`, 2026-11-26)

- **Backend Modular Monolith (`services/api/app/modules/experiments/` + migration `20261126_0034`):**
  - Lưu trữ `5` bảng chuẩn hóa 3NF trong PostgreSQL (`causal_experiments`, `causal_analysis_protocols`, `causal_experiment_units`, `causal_analysis_runs` có `ck_causal_runs_never_forecast_band`, `causal_experiment_events`), không thay đổi bất kỳ cột nào của các bảng lịch sử và bảo vệ `pinned_snapshot_id` / `evaluated_snapshot_id` trong `lakehouse/service.py`.
  - Mở `10` paths / `10` operations dưới `/api/v1/experiments/{workspace,overview-summary,power-check,"",/{experiment_id},/{experiment_id}/{protocols,status,assign-customers,units/import,analyze}}` kèm `Cache-Control: private, no-store`, thực thi RBAC (`experiments:view` cho `admin|manager|analyst`; `experiments:manage` cho `admin|manager`; `viewer` bị chặn `403`) kết hợp cô lập chi nhánh `ORG-45` `UserLocationScope` (`403` chéo chi nhánh).
  - Bảo đảm bất biến khoa học & trung thực dữ liệu: tính cỡ mẫu & lực thống kê có hiệu chỉnh đa giả thuyết; giao thức tiền kiểm bất biến `v1 -> v2` (`409 PROTOCOL_LOCKED` khi đã chốt `COMPLETED`) kiểm tra không chồng lấn thời gian `pre_period_end < post_period_start`; chặn giả mạo ngẫu nhiên (`409 RANDOMIZATION_EVIDENCE_MISSING`) và chặn nạp giả lập vào nguồn chuẩn (`409 LEGACY_NAMESPACE_BACKFILL_FORBIDDEN` trên `student_retail_v2_1` & `default_retail`); tách riêng 4 bộ ước lượng (`AB_WELCH_CUPED`, `DID_PANEL_CLUSTER`, `AIPW_DOUBLY_ROBUST`, `LOG_LOG_FE_ELASTICITY`) kèm kiểm định `SRM`, `SMD`, `CUPED`, vùng giao thoa `[5%..95%]` & `ESS`, xu hướng song song kỳ nền, hiệu chỉnh đa kiểm định `Holm-Bonferroni`, phân rã theo phân nhóm (`CATE`), độ nhạy nhiễu ẩn `E-value` và so sánh chính sách (`CONTROL_NONE | BLANKET_ALL | TARGETED_POSITIVE_SEGMENTS`) khấu trừ chi phí chiến dịch & hàng trả lại (`auto_execution_enabled = False`); bổ sung bộ sinh gói nghiên cứu `scripts/datasets/generate_causal_research_pack.py` (`--seed 42`) và công cụ đọc thứ `11` không chứa PII `query_causal_impact_overview` trong `app/ai/`.
- **Next.js BFF & Web `/experiments` (`apps/web/`):**
  - Mở allowlist BFF cùng origin cho toàn bộ endpoint `/api/v1/experiments/*` và route bảo vệ `/experiments`, bổ sung mục điều hướng `Thử nghiệm & tác động` (`/experiments`), không gian 4 phân mục tiếng Việt đời thường (`Sổ đăng ký & Kết quả đo lường`, `Thiết kế giao thức & Tính cỡ mẫu`, `Đối chiếu nhóm & Chính sách quyết định`, `Nguyên tắc kiểm định & Giới hạn`) kèm ngăn kéo chi tiết giao thức/kiểm định giả định/biểu đồ Recharts phân nhóm/so sánh chính sách/lịch sử kiểm toán, liên kết hai chiều từ `/decisions?tab=outcomes` & `/marketing`, và tích hợp kết quả đo lường + khoảng ước lượng đúng phương pháp vào khối **`D20` (`TargetProgressCard`)** trên `/dashboard` (`0` lượt LLM thụ động, giữ `VALID_DASHBOARD_WIDGET_IDS = 17`).


---

## 26. Bổ Sung `FORECAST-65` — Đối Chiếu Dự Báo Đa Cấp Khớp Tổng, Thực Nghiệm Phân Vị/Cầu Thưa/Tổ Hợp & Giải Thích Phi Nhân Quả (`/forecasting?view=research` & Khối `D05`/`D06`/`D12`, 2026-11-26)

- **Backend Modular Monolith (`services/api/app/ml/research_*.py` + migration `20261126_0035`):**
  - Lưu trữ `8` bảng chuẩn hóa 3NF trong PostgreSQL (`ml_hierarchy_reconciliation_runs` có `ck_ml_hrec_coherent_gap`, `ml_hierarchy_reconciliation_nodes`, `ml_advanced_experiment_runs`, `ml_advanced_experiment_candidates` có `ck_ml_adv_cand_no_crossing`, `ml_feature_attribution_runs` có `ck_ml_fattr_non_causal`, `ml_feature_attribution_items`, `ml_segment_bias_runs`, `ml_segment_bias_rows`; `148 -> 156` bảng `public`), giữ bất biến 100% `active_model.json` và `active_scoped_suite.json` đang phục vụ vận hành.
  - Mở `3` paths / `3` operations dưới `/api/v1/forecast/research/{overview-summary,workspace,run}` (nạp lười dịch vụ nghiên cứu để giữ thời gian khởi động nhanh cho `app.main`), thực thi RBAC (`forecasting:view` cho đọc tổng hợp/không gian làm việc; `forecasting:manage` cho lưu hồ sơ kiểm chứng `201 CREATED`) kết hợp cô lập chi nhánh `ORG-45` `UserLocationScope` (`403` chéo chi nhánh).
  - Bảo đảm bất biến khoa học & trung thực dữ liệu: đối chiếu khớp tổng 4 cấp `TOTAL -> CATEGORY -> STORE (+ UNMAPPED_CHANNELS) -> PRODUCT / STORE_PRODUCT` bằng `MINT_WLS_VARIANCE` + làm tròn nguyên phần dư lớn nhất Hamilton (`post_reconciliation_max_gap == 0.0`, `non_negative_verified == True`, từ chối cộng gộp giả số đơn duy nhất `NON_ADDITIVE_DISTINCT_ORDERS`); tách riêng 4 thực nghiệm (`QUANTILE_PROBABILISTIC` $q_{10}/q_{50}/q_{90}$ không cắt chéo theo `Pinball Loss`, `INTERMITTENT_SPARSE` `Croston/Croston-SBA/TSB`, `COLD_START_SHORT_HISTORY` gắn `NOT_VALIDATED` trung thực cho chuỗi ngắn ngày, `VALIDATION_WEIGHTED_ENSEMBLE` tối ưu đơn hình trên `Validation`); tính đóng góp yếu tố lịch sử ngoài mẫu phi nhân quả (`is_causal_claim = False`) và giám sát độ lệch có dấu 5 chiều (`category`, `location`, `demand_regime`, `day_type`, `horizon_step`).
- **Next.js BFF, Web `/forecasting?view=research` & Dashboard `D05`/`D06`/`D12` (`apps/web/`):**
  - Mở allowlist BFF cùng origin cho `/api/v1/forecast/research/{overview-summary,workspace,run}`, nâng cấp `/forecasting` lên 5 phân mục tiếng Việt đời thường với bảng `ForecastResearchPanel` (biểu đồ Recharts đối chiếu từng ngày cộng gộp thô vs đã hiệu chỉnh khớp tổng, biểu đồ dải phân vị `10%–50%–90%` không cắt chéo, biểu đồ đóng góp yếu tố phi nhân quả kèm liên kết sang `/experiments`, bảng độ lệch 5 chiều phân khúc và nút `Lưu hồ sơ kiểm chứng`), đồng thời làm giàu năng lực dự báo thật theo phân khúc/kỳ hạn vào `D05` (`Sai số dự báo`), `D06` (`RevenueTrendChart`) và `D12` (`ForecastSummaryCard`) trên `/dashboard` (`0` lượt gọi AI trả phí thụ động, giữ `VALID_DASHBOARD_WIDGET_IDS = 17` & `11` công cụ AI).

---

## 27. Bổ Sung `SIMULATION-66` — Mô Phỏng Rủi Ro Monte Carlo, Tối Ưu Hóa Ngân Sách – Tồn Kho MILP & Chuỗi Đề Xuất Khép Kín (`/scenarios` & `/dashboard`, 2026-11-27)

- **Backend Modular Monolith (`services/api/app/modules/simulation/` + migration `20261126_0036`):**
  - Lưu trữ `5` bảng chuẩn hóa 3NF trong PostgreSQL (`simulation_studies`, `simulation_study_versions`, `simulation_allocation_lines`, `simulation_comparison_sets`, `simulation_audit_events`; `156 -> 161` bảng `public`) tương thích 100% kiểm thử hạ cấp Alembic (`0006`..`0035`) và bảo vệ `pinned_snapshot_id` trong `_collect_db_references` của `lakehouse/service.py`.
  - Mở `10` đường dẫn / `13` thao tác mới dưới `/api/v1/simulation/{overview-summary,workspace,monte-carlo/preview,optimization/preview,studies,studies/{study_id},studies/{study_id}/share,studies/{study_id}/propose-decision,comparisons/risk-adjusted,explain}` (`Cache-Control: private, no-store`), thực thi RBAC phân tầng (`scenarios:view`, `scenarios:simulate`, `scenarios:share`, `decisions:propose`) kết hợp cô lập chi nhánh `ORG-45` `UserLocationScope` (`403` chéo chi nhánh).
  - Bảo đảm bất biến khoa học & vận hành: Monte Carlo hạt giống tất định (`PCG64`, Gaussian Copula kiểm xác định dương bán phần, `NORMAL_TRUNCATED | LOGNORMAL | TRIANGULAR | EMPIRICAL_BOOTSTRAP`, `VaR 95%`, `CVaR 95%`, Tornado P15–P85); quy hoạch nguyên hỗn hợp `scipy.optimize.milp` (HiGHS) kiểm định trước/sau ràng buộc (không âm, trần ngân sách, sức chứa, `MOQ`, bội số, tồn dư điều chuyển nội bộ), loại trừ công khai dòng thiếu giá vốn/điều khoản (`EXCLUDED_MISSING_INPUTS`, chỉ dùng giá vốn giả định khi có `USER_DECLARED_ASSUMPTION`), trả `INFEASIBLE_EMPTY_SET` kèm ngân sách/sức chứa tối thiểu khi rỗng, đối chứng bắt buộc với `DO_NOTHING_BASELINE` và `SIMPLE_SHORTAGE_PRIORITY_POLICY` theo hữu ích Mean–CVaR ($\lambda \in \{0.0, 0.5, 1.0\}$), khóa `auto_execution_enabled = False` và chuyển thành `DecisionProposal` `PENDING_APPROVAL` (`DECISION-50`), kèm giải thích AI có kiểm chứng `EvidenceLedger`.
- **Next.js BFF, Web `/scenarios` & `/dashboard` (`apps/web/`):**
  - Mở allowlist BFF cùng origin cho toàn bộ endpoint `/api/v1/simulation/*`, nâng cấp `/scenarios` lên `6` phân mục tiếng Việt đời thường với bảng `SimulationOptimizationPanels` (cột `Thực tế kỳ nền` giữ cố định tách biệt với `Kết quả mô phỏng`, biểu đồ phân phối kèm đuôi rủi ro, Tornado, thẻ kiểm định ràng buộc/tập khả thi rỗng, bảng đối chứng 3 chính sách, bảng phân bổ đa nguồn kèm mặt hàng bị loại, bảng xếp hạng Mean–CVaR, nút trình duyệt `DecisionProposal` và hộp diễn giải AI có kiểm chứng), đồng thời nâng cấp `SavedScenarioOverviewCard` & `TargetProgressCard` (`D20`) trên `/dashboard` thành chuỗi liên kết `1. Tổng quan (Thực tế) -> 2. Phương án & Tối ưu -> 3. Đề xuất -> 4. Kết quả sau thực thi` tách bạch tuyệt đối số thực tế và mô phỏng (`0` lượt gọi AI trả phí thụ động, giữ nguyên `VALID_DASHBOARD_WIDGET_IDS = 17` & `11` công cụ AI).

## 28. Bổ Sung `AUDIT-67` — Nhật Ký Kiểm Toán Tập Trung Bất Biến, Chính Sách Riêng Tư, Rà Soát Quyền & Khôi Phục Đồng Bộ Cô Lập (`/audit` & `/dashboard`, 2026-11-27)

- **Backend Modular Monolith (`services/api/app/modules/audit/` + migration `20261127_0037`):**
  - Lưu trữ `5` bảng chuẩn hóa 3NF trong PostgreSQL (`central_audit_events`, `privacy_access_review_policies`, `access_review_attestations`, `security_threat_reviews`, `backup_recovery_manifests`; `161 -> 166` bảng `public`) cùng trigger PostgreSQL `prevent_central_audit_mutation()` (`BEFORE UPDATE OR DELETE` trên `central_audit_events`), tương thích 100% kiểm thử hạ cấp Alembic (`0006`..`0036`).
  - Mở `11` đường dẫn / `11` thao tác mới dưới `/api/v1/audit/{overview-summary,workspace,events,events/export,verify-chain,privacy-policy,access-reviews/run,access-reviews/{id}/decide,threat-reviews/{id}/verify,backups,backups/{id}/verify-restore}` (`Cache-Control: private, no-store`), cấp quyền RBAC `audit:view` (`admin`, `manager` lọc theo `ORG-45` `UserLocationScope`), `audit:manage` & `backup:manage` (`admin` `ALL_LOCATIONS`).
  - Nối ghi nhận kiểm toán chuỗi băm SHA-256 (`previous_event_hash -> event_hash`, khóa `pg_advisory_xact_lock`, che tự động mật khẩu/DSN/token/API key/PII/IP trong `redaction.py`) vào `auth/router.py`, `organization/service.py`, `recommendations/decision_service.py` (`_record_decision_central_audit`) và `customers/service.py`.
  - Đóng gói sao lưu `REPEATABLE READ READ ONLY` gồm DB nghiệp vụ, bản tổng hợp Gold (SHA-256), hồ sơ bộ dự báo hoạt động và phân vùng xác thực tách riêng mã hóa CTR-HMAC-SHA256 (`auth_partition.enc`, thu hồi token phiên và quét chặn secret/dotenv); thực hiện kiểm thử khôi phục thật trên lược đồ PostgreSQL tạm cô lập `audit_restore_<hex>` kèm đối soát đếm dòng từng bảng + DuckDB Gold + SHA-256 theo `docs/RESTORE_RUNBOOK.md`.
- **Next.js BFF, Web `/audit` & `/dashboard` (`apps/web/`):**
  - Mở allowlist BFF `/api/v1/audit/*` (kèm luồng tải CSV có `UTF-8 BOM`), bổ sung điều hướng `/audit` theo quyền `audit:view`, xây dựng giao diện `AuditSecurityView` (`4` phân mục tiếng Việt đời thường sạch thuật ngữ kỹ thuật bị cấm), và gắn thẻ `Nhật ký kiểm toán & An toàn dữ liệu` trên `/dashboard` có phân quyền (ẩn hoàn toàn với `viewer`/`analyst`, không gọi AI thụ động).

## 29. Bổ Sung `OPS-39` — Sẵn Sàng Phụ Thuộc Thật, Quan Sát Hiệu Năng – Tài Nguyên – Hàng Đợi, Hạ Tầng Staging Tách Cổng & Kiểm Định Phát Hành Sạch (`/ops` & `/dashboard`, 2026-11-27)

- **Backend Modular Monolith (`services/api/app/modules/ops/` + migration `20261127_0038`):**
  - Lưu trữ `3` bảng chuẩn hóa 3NF trong PostgreSQL (`ops_telemetry_rollups`, `ops_deployment_events`, `ops_verification_runs`; `166 -> 169` bảng `public`), tương thích 100% kiểm thử hạ cấp Alembic (`0006`..`0037`).
  - Nâng cấp `/health` và bổ sung cổng fail-closed `/health/ready` kiểm tra `4` thành phần (`operational_db`, `schema_alignment`, `analytics_store`, `background_workers`), gắn middleware `ops_observability_middleware` (`X-Request-ID`, `X-Response-Time-Ms`, `X-Contract-Version`, structured JSON logging che bí mật qua `sanitize_audit_text`, rolling latency `P50`/`P95`/`P99`, `4xx`/`5xx`, Win32/POSIX process RSS/CPU/threads/disk, `PlatformJob` + `SalesImportBatch` queues).
  - Mở `9` đường dẫn / `9` thao tác mới dưới `/api/v1/ops/{overview,overview-summary,readiness,compat,telemetry/flush,verify/security-scan,verify/load-baseline,verify/release-repro,deployments}` (`Cache-Control: private, no-store`), phân quyền RBAC `ops:view` (`admin`, `manager` chỉ đọc) và `ops:manage` (`admin` `ALL_LOCATIONS`).
- **Đóng gói, CI/CD Config, Staging Tách Cổng & Kiểm Định (`scripts/`, `infra/`, `.github/workflows/`):**
  - Bổ sung `scripts/ops_security_scan.py`, `scripts/ops_load_baseline.py`, `scripts/ops_verify_release.py`, `services/api/Dockerfile`, `apps/web/Dockerfile`, `infra/compose.staging.yml` (`127.0.0.1:5440`, `127.0.0.1:18100`, `127.0.0.1:13100`), `infra/.env.staging.example`, `docs/DEPLOY_ROLLBACK_RUNBOOK.md` và `.github/workflows/ci.yml` (`workflow_dispatch`, chưa có bằng chứng chạy live trên runner từ xa).
- **Next.js BFF, Web `/ops` & Dashboard `D03`/`D16`/`D17` (`apps/web/`):**
  - Mở allowlist BFF `/api/v1/ops/*`, xây dựng `/ops` (`4` phân mục tiếng Việt đời thường sạch từ cấm), nâng cấp `ApiStatusBadge` trên Header theo readiness thật, nối đo thời gian làm mới thực tế (`ms`) & đếm hủy request lỗi thời cho `D16`, và bổ sung thẻ `Sức khỏe dịch vụ & Phát hành` theo quyền `ops:view` trong `SourceSyncCard` trên `/dashboard` (`0` rò rỉ sang `viewer`/`analyst`, `0` lượt LLM thụ động).

---

## 30. Bổ Sung `IDENTITY-68` — Hồ Sơ Tự Chỉnh, Khôi Phục Tài Khoản, MFA TOTP, OIDC PKCE & Kiểm Soát Thuộc Tính ABAC (`/login` & `/settings`, 2026-11-27)

- **Backend Modular Monolith (`services/api/app/modules/identity/` + `auth/` + migration `20261127_0039`):**
  - Lưu trữ `11` bảng chuẩn hóa 3NF trong PostgreSQL (`identity_user_profiles`, `identity_security_policies`, `identity_registration_requests`, `identity_recovery_tokens`, `identity_mfa_credentials`, `identity_auth_challenges`, `identity_session_metadata`, `identity_oidc_providers`, `identity_sso_links`, `identity_access_requests`, `identity_abac_policies`; `169 -> 180` bảng `public`) tương thích 100% kiểm thử hạ cấp Alembic (`0006`..`0038`), giữ nguyên cấu trúc bảng `auth_users` và `auth_sessions`.
  - Mở `17` đường dẫn / `17` thao tác mới dưới `/api/v1/identity/*` và `8` đường dẫn / `8` thao tác dưới `/api/v1/auth/*` (`+25` paths / `+25` operations kèm `Cache-Control: private, no-store`), giữ nguyên 100% hợp đồng `POST /api/v1/auth/login` cho tài khoản chưa bật MFA và trả `MfaLoginChallengeResponse` khi tài khoản hoặc vai trò bắt buộc MFA.
  - Thực thi MFA TOTP (`RFC 6238` 6 chữ số, `last_verified_step` chống phát lại mã, `8` mã dự phòng một lần SHA-256), mã hóa `CTR-HMAC-SHA256` khóa TOTP & OIDC client secret, chống dò tên trên khôi phục mật khẩu (`202` đồng nhất thời gian) + khóa dòng `SELECT ... FOR UPDATE` chặn dùng lại mã, OIDC `PKCE S256` + `state`/`nonce` + kiểm chứng chữ ký `RS256` JWKS (fail-closed `503` khi chưa cấu hình ngoài), chính sách giới hạn phiên đồng thời/đổi IP, quy trình yêu cầu cấp & thu hồi quyền (`403 SELF_APPROVAL_FORBIDDEN`, `409 LAST_ADMIN_MFA_LOCKOUT_GUARD`), ABAC (`enforce_abac_access` nối tại `/api/v1/audit/events/export` và `/api/v1/customers/{customer_id}?reveal_pii=true`), và loại trừ 7 bảng bí mật/token/challenge `identity_*` khỏi bản sao lưu JSON văn bản thường trong `audit/backup.py`.
- **Next.js BFF, `/login` & `/settings` (`apps/web/`):**
  - Mở allowlist BFF cùng origin cho toàn bộ endpoint `/api/v1/auth/{public-options,register,recovery/*,oidc/*}` và `/api/v1/identity/*` (kể cả phương thức `DELETE` & phản hồi `204`), thêm cookie `HttpOnly` `retail_decision_mfa_challenge` không rò token về JS.
  - Nâng cấp `/login` (bước nhập mã 2 lớp, quên mật khẩu / nhập mã khôi phục, tự đăng ký theo chính sách tổ chức, nút Google/Microsoft hiển thị trung thực `Chưa cấu hình` khi chưa cấp secret ngoài) và `/settings` (`5` phân mục tiếng Việt đời thường cho hồ sơ cá nhân đồng bộ Header qua `router.refresh()`, MFA TOTP + mã dự phòng một lần, phiên thiết bị, yêu cầu quyền, cấp mã khôi phục quản trị, chính sách tổ chức, OIDC và ABAC).


## 31. Bổ Sung `TENANT-69` (Tổ Chức, Không Gian Làm Việc & Cô Lập Đa Lớp, `2026-11-27`)

- **Lược đồ dữ liệu (`services/api/app/modules/tenant/models.py`, Alembic `20261127_0040`):**
  - 8 bảng chuẩn 3NF: `tenants` (`ten_*`, gói dịch vụ, trạng thái `ACTIVE`/`SUSPENDED`/`ARCHIVED`), `tenant_workspaces` (`wsp_*`), `tenant_memberships` (khóa duy nhất cặp `(tenant_id, user_id)`, chặn thu hồi `OWNER` cuối cùng bằng `409 LAST_TENANT_OWNER_PROTECTED`), `tenant_user_active_contexts`, `tenant_quotas` (`max_workspaces`, `max_users`, `max_sources`, `max_jobs_per_day`, `max_ai_requests_per_day`, `max_knowledge_docs`), `tenant_resource_bindings` (`UNIQUE(resource_type, resource_key)` ràng buộc sở hữu 1-1 với tổ chức), `tenant_portability_bundles` (xuất gói JSON+ZIP kèm `bundle_sha256` & `content_sha256` không bí mật) và `tenant_lifecycle_events`.
  - Mở rộng kiểm soát đồng thời `source_namespace`: giữ nguyên vai trò truy vết nguồn phân tích cho Lakehouse & ML, tách biệt hoàn toàn với `tenant_id`/`workspace_id`.
- **Thực thi ngữ cảnh & cô lập liên phân hệ (`services/api/app/modules/tenant/`):**
  - `enforce_request_tenant_headers` gắn toàn cục trên `app` FastAPI: khởi tạo lười `ten_default_retail` / `wsp_default_main` dưới `pg_advisory_xact_lock`, chặn giả mạo header/query tổ chức (`403` + ghi nhận sự kiện `CROSS_TENANT_SPOOF_BLOCKED` trong `tenant_lifecycle_events` và `central_audit_events`).
  - Ràng buộc `assert_resource_accessible_in_tenant` & `filter_accessible_resource_ids` tại `sources` (danh sách, sync, API key, webhook), `jobs` (enqueue, `idempotency_key`, schedule, retry/cancel, artifact), `ai/knowledge_service.py` (ACL tìm kiếm, chữ ký corpus, quản trị tài liệu), và `ai/llmops_service.py` + `conversational_service.py` (`tenant_context_key` trong SHA-256 cache key + kiểm hạn mức AI theo ngày).
  - Cung cấp 12 endpoint `/api/v1/tenant/*` (`context`, `context/switch`, `admin/tenants`, `admin/workspace`, `admin/workspaces`, `admin/memberships`, `admin/quotas`, `admin/retention`, `admin/export-portability`, `admin/portability-bundles/{id}/download`, `admin/events`, `cross-org/summary`), nâng OpenAPI lên `385` paths / `427` operations.
- **Tầng BFF & Giao diện Web (`apps/web/src/`):**
  - Allowlist BFF `/api/v1/tenant/*`, forward an toàn `X-Tenant-ID`/`X-Workspace-ID` khớp regex `/^[a-z0-9_-]{4,36}$/i`, hỗ trợ streaming binary `.zip` kèm `X-Content-SHA256`.
  - Bộ chuyển tổ chức nhanh `header-tenant-switcher` trên [app-shell.tsx](file:///d:/luufilecode/DoAnTotNghiep/apps/web/src/components/layout/app-shell.tsx), phát sự kiện `TENANT_CONTEXT_CHANGED_EVENT` để [dashboard-view.tsx](file:///d:/luufilecode/DoAnTotNghiep/apps/web/src/components/dashboard/dashboard-view.tsx) xóa sạch state tổ chức cũ trước khi nạp lại, và phân hệ `Quản trị tổ chức & Cô lập` trong [organization-view.tsx](file:///d:/luufilecode/DoAnTotNghiep/apps/web/src/components/organization/organization-view.tsx) + [tenant-governance-panel.tsx](file:///d:/luufilecode/DoAnTotNghiep/apps/web/src/components/organization/tenant-governance-panel.tsx) (ẩn với `viewer`).
  - Đồng thời xử lý dứt điểm lỗi serialization `ScenarioFilterOptions` (`available_snapshots` fallback `gold_run_id`) trong [engine.py](file:///d:/luufilecode/DoAnTotNghiep/services/api/app/modules/scenarios/engine.py) và lỗi tràn ngang responsive ở [badge.tsx](file:///d:/luufilecode/DoAnTotNghiep/apps/web/src/components/ui/badge.tsx), [assistant-overview-card.tsx](file:///d:/luufilecode/DoAnTotNghiep/apps/web/src/components/dashboard/assistant-overview-card.tsx), [dashboard-target-variance-cards.tsx](file:///d:/luufilecode/DoAnTotNghiep/apps/web/src/components/dashboard/dashboard-target-variance-cards.tsx), [top-products-table.tsx](file:///d:/luufilecode/DoAnTotNghiep/apps/web/src/components/dashboard/top-products-table.tsx).

## 32. Bổ Sung `SAAS-70` (Thuê Bao, Định Mức, Thanh Toán Ký Số & Thương Hiệu Tổ Chức, `2026-11-27`)

- **Lược đồ dữ liệu (`services/api/app/modules/tenant/saas_models.py`, Alembic `20261127_0041`):**
  - 7 bảng chuẩn hóa 3NF (`188 -> 195` bảng `public`): `saas_plans` (`STANDARD_LOCAL`, `FREE`, `PRO`, `ENTERPRISE`, bảng giá VND, định mức, mục tiêu sẵn sàng & `entitlements_json`), `tenant_subscriptions` (`live_billing_verified`), `saas_billing_provider_configs` (chế độ `UNCONFIGURED` mặc định, khóa ký `webhook_secret_ciphertext` mã hóa `CTR-HMAC-SHA256`), `saas_usage_records` (định lượng 7 chỉ số sử dụng thật theo kỳ), `saas_invoices` (ràng buộc `CheckConstraint` chống tự đánh dấu đã thanh toán), `saas_billing_webhook_events` (`UNIQUE(provider_code, provider_event_id)` chống phát lại) và `tenant_brand_domains` (thương hiệu riêng, URL logo an toàn, tên miền công cộng kèm bản ghi TXT & trạng thái chứng chỉ trung thực `tls_verified = False` cục bộ).
- **Dịch vụ & Hợp đồng API (`services/api/app/modules/tenant/saas_service.py`, `saas_router.py`):**
  - Mở `10` endpoint mới (`/api/v1/saas/{plans,capabilities,workspace,subscription,usage/meter-invoice,billing-provider,branding,branding/verify-domain-policy,invoices/{invoice_id}/export}` và `/api/v1/billing/webhooks/{tenant_id}/{provider_code}`), nâng OpenAPI lên `395` paths / `437` operations.
  - Bảo vệ chéo phân hệ: cấp quyền `saas:view` (`admin`, `manager`) và `saas:manage` (`admin`); `assert_tenant_entitlement` khóa `403 TENANT_ENTITLEMENT_REQUIRED` trên `custom_branding`, `custom_domain`, và `scheduled_reports` trong [reports_governance.py](file:///d:/luufilecode\DoAnTotNghiep/services/api/app/modules/analytics/reports_governance.py); `ensure_tenant_saas_bootstrap_in_tx` đồng bộ khi tạo/đổi gói trong [tenant/service.py](file:///d:/luufilecode/DoAnTotNghiep/services/api/app/modules/tenant/service.py); `saas_billing_provider_configs` bị loại khỏi sao lưu văn bản rõ [audit/backup.py](file:///d:/luufilecode/DoAnTotNghiep/services/api/app/modules/audit/backup.py) và gói chuyển đổi portability.
- **Tầng BFF & Giao diện Web (`apps/web/src/`):**
  - Allowlist BFF `/api/v1/saas/*` kèm tải tệp bảng kê `.json` an toàn qua `isBinaryDownloadRoute` ([bff.ts](file:///d:/luufilecode/DoAnTotNghiep/apps/web/src/lib/auth/bff.ts), [route.ts](file:///d:/luufilecode/DoAnTotNghiep/apps/web/src/app/api/v1/[...path]/route.ts)), đồng thời **chặn 404** đường dẫn `billing/webhooks/*` từ trình duyệt.
  - Phân mục thứ 5 `Gói thuê bao & Thương hiệu` trong [organization-view.tsx](file:///d:/luufilecode/DoAnTotNghiep/apps/web/src/components/organization/organization-view.tsx) & [saas-governance-panel.tsx](file:///d:/luufilecode/DoAnTotNghiep/apps/web/src/components/organization/saas-governance-panel.tsx) (ẩn với `viewer`), đồng bộ `SAAS_CAPABILITIES_CHANGED_EVENT` qua `GET /api/v1/saas/capabilities` (0 bí mật thanh toán) tới Header [app-shell.tsx](file:///d:/luufilecode/DoAnTotNghiep/apps/web/src/components/layout/app-shell.tsx), Tổng quan [dashboard-view.tsx](file:///d:/luufilecode/DoAnTotNghiep/apps/web/src/components/dashboard/dashboard-view.tsx), tài khoản [settings-view.tsx](file:///d:/luufilecode/DoAnTotNghiep/apps/web/src/components/settings/settings-view.tsx) và bản in [report-preview-panels.tsx](file:///d:/luufilecode/DoAnTotNghiep/apps/web/src/components/reports/report-preview-panels.tsx) với 100% tiếng Việt nghiệp vụ thuần.

## 33. Bổ Sung `CONNECT-71` (Connector CSDL, POS/ERP, CDC & Đối Soát Độ Trễ Thực Đo, `2026-11-27`)

- **Lược đồ dữ liệu (`services/api/app/modules/sources/models.py`, Alembic `20261127_0042`):**
  - Mở rộng `data_sources` (9 loại nguồn, `provider_profile`, `sync_mode`, `schema_drift_policy`, `sla_target_seconds`, `observed_latency_ms`, `observed_lag_seconds`, `last_schema_fingerprint`, `schema_drift_blocked`) và `source_sync_runs` (`duration_ms`, `source_lag_seconds`, `late_events_count`, `schema_drift_detected`, `is_backfill`, kích hoạt `BACKFILL` / `CDC` / `REPLAY` / `DISCOVERY`).
  - Tạo mới `5` bảng chuẩn hóa 3NF (`195 -> 200` bảng `public`, bảo toàn 100% kiểm thử hạ cấp lịch sử `0006`..`0041`): `source_watermarks` (mốc con trỏ đơn điệu + lưu vết đến muộn), `source_schema_snapshots` (dấu vân tay lược đồ & phân loại `INITIAL`/`UNCHANGED`/`ADDITIVE`/`BREAKING` + xác nhận quản trị), `source_cdc_events` (lưu trữ sự kiện biến động duy nhất theo `(source_id, event_id)`), `source_dead_letter_events` (hàng đợi bản ghi lỗi/tombstone bền vững đã làm sạch bí mật, hỗ trợ `REPLAY`/`DISMISS`) và `source_reconciliation_runs` (đối soát chéo số đơn/doanh thu nguồn–đích).
- **Connector SDK, Bảo mật & Quản trị CDC (`services/api/app/modules/sources/`):**
  - [sdk.py](file:///d:/luufilecode/DoAnTotNghiep/services/api/app/modules/sources/sdk.py): `BaseIncrementalConnector` & `ConnectorRegistry` cho `REST_API_READ`, `POSTGRES_READ` (thực thi `psycopg` chỉ đọc `SET TRANSACTION READ ONLY` + `statement_timeout` + `psycopg.sql.Identifier`), `MYSQL_READ` / `SQLSERVER_READ` (SQL chỉ đọc chuẩn + báo trung thực `503 CONNECTOR_DRIVER_NOT_INSTALLED` khi chưa cài `pymysql`/`pyodbc`/`pytds`), `POS_HTTP_READ` (`KIOTVIET_V1`/`SAPO_POS_V1`/`HARAVAN_POS_V1`/`GENERIC_POS_V1`, trải phẳng dòng hóa đơn & bỏ đơn hủy) và `ERP_HTTP_READ` (`MISA_AMIS_V1`/`ODOO_REST_V1`/`SAP_ODATA_READ_V1`/`GENERIC_ERP_V1`).
  - [security.py](file:///d:/luufilecode/DoAnTotNghiep/services/api/app/modules/sources/security.py): kiểm định định danh SQL nghiêm ngặt (`validate_sql_identifier`), chính sách máy chủ/TLS an toàn (`validate_connector_host_policy`), chặn proxy nội bộ nguy hiểm (`validate_safe_proxy_url`) và khử bí mật khi lưu DLQ (`sanitize_dlq_payload`).
  - [governance_service.py](file:///d:/luufilecode/DoAnTotNghiep/services/api/app/modules/sources/governance_service.py), [service.py](file:///d:/luufilecode/DoAnTotNghiep/services/api/app/modules/sources/service.py) & [router.py](file:///d:/luufilecode/DoAnTotNghiep/services/api/app/modules/sources/router.py): mở `8` endpoint mới dưới `/api/v1/sources/*` (`overview-summary`, `{source_id}/discover`, `{source_id}/governance`, `{source_id}/backfill`, `{source_id}/cdc-events`, `{source_id}/schema-snapshots/{snapshot_id}/acknowledge`, `{source_id}/dead-letters/{dlq_id}/replay`, `{source_id}/reconcile`), nâng OpenAPI lên `403` paths / `445` operations (`17` paths `/api/v1/sources/*`), tích hợp `central_audit_events` (`event_domain="DATA_PIPELINE"`, `outcome="SUCCEEDED"`), cô lập tenant & hạn mức (`TENANT-69`), và mở rộng `PlatformJobWorker` ([jobs/service.py](file:///d:/luufilecode/DoAnTotNghiep/services/api/app/modules/jobs/service.py)) cho toàn bộ đầu nối kéo dữ liệu (`PULL_CONNECTOR_TYPES`).
  - [audit/backup.py](file:///d:/luufilecode/DoAnTotNghiep/services/api/app/modules/audit/backup.py): loại trừ `integration_api_keys` khỏi sao lưu văn bản thường, tẩy sạch `data_sources.secret_ciphertext` khi sao lưu (giữ nguyên toàn vẹn khóa ngoại cho bảng con `source_*`), và chỉ truy vấn cột tồn tại trong `insp.get_columns` để bảo đảm sao lưu tương thích ngược trên mọi bản lược đồ lịch sử.
- **Tầng BFF & Giao diện Web (`apps/web/src/`):**
  - Allowlist BFF `/api/v1/sources/overview-summary` và các nhánh quản trị nguồn trong [bff.ts](file:///d:/luufilecode/DoAnTotNghiep/apps/web/src/lib/auth/bff.ts), đồng thời **giữ nguyên chặn `404` trên trình duyệt đối với `webhook` và `cdc-events`**.
  - Mở rộng `/sources` lên `4` phân mục tiếng Việt nghiệp vụ thuần ([sources-view.tsx](file:///d:/luufilecode/DoAnTotNghiep/apps/web/src/components/sources/sources-view.tsx), [source-governance-panel.tsx](file:///d:/luufilecode/DoAnTotNghiep/apps/web/src/components/sources/source-governance-panel.tsx), [connect-helpers.ts](file:///d:/luufilecode/DoAnTotNghiep/apps/web/src/components/sources/connect-helpers.ts)): cấu hình toàn bộ 9 loại đầu nối, rà soát lược đồ có phạm vi, xác nhận biến động cấu trúc, đồng bộ bổ sung lịch sử, đối soát nguồn–đích và khôi phục/bỏ qua hàng đợi bản ghi lỗi.
  - Tích hợp `GET /api/v1/sources/overview-summary` vào thẻ [source-sync-card.tsx](file:///d:/luufilecode/DoAnTotNghiep/apps/web/src/components/dashboard/source-sync-card.tsx) trên `/dashboard` (`data-testid="dashboard-connect71-latency"`): báo trung thực phương thức cập nhật, độ trễ thực đo (`ms`), độ trễ nguồn (`giây`), số sự kiện biến động, bản ghi lỗi chờ xử lý và trạng thái đối soát gần nhất (không giả thời gian thực khi chỉ có tệp hoặc lô định kỳ).

## 34. Bổ Sung `LAKE-72` (Lakehouse Nâng Cao, Quản Trị Vòng Đời & Lộ Trình Nâng Cấp Tách Biệt, `2026-11-28`)

- **Lược đồ dữ liệu (`services/api/app/modules/lakehouse/models.py`, Alembic `20261128_0043`):**
  - Mở rộng kiểm tra loại sự kiện `ck_lakehouse_gov_events_type` trên `lakehouse_governance_events` (hỗ trợ hạ cấp sạch) và bổ sung `5` bảng chuẩn hóa 3NF (`200 -> 205` bảng `public`, tương thích 100% kiểm thử hạ cấp lịch sử `0006`..`0042`, `EXPECTED_ALEMBIC_HEAD = "20261128_0043"`):
    - `lakehouse_storage_targets`: cấu hình đích lưu trữ (`LOCAL_DUCKDB_PARQUET` mặc định đang hoạt động vs `ISOLATED_ICEBERG_REST_S3` tách biệt) kèm `CheckConstraint` ở tầng CSDL cấm đích phân tán chưa cấp phát trở thành `ACTIVE`.
    - `lakehouse_source_semantics`: hợp đồng ngữ nghĩa đa nguồn có phiên bản (`v1, v2, ...`) đồng bộ chính sách khử trùng lặp, đơn hủy, tiền tệ VND, dữ liệu đến muộn và phiên bản `METRIC-41`.
    - `lakehouse_schema_evolutions`: quản trị tiến hóa lược đồ theo bảng phân tích, tự động phân loại tương thích ngược/phá vỡ và chặn phê duyệt thay đổi phá vỡ thiếu kế hoạch chuyển đổi.
    - `lakehouse_compaction_runs`: nhật ký nén gộp phân vùng không phá hủy (`YEAR_MONTH`/`DATE`, `ZSTD`/`SNAPPY`), lưu đường dẫn nhánh độc lập `silver/compacted/<id>/...`, SHA-256 và đối chiếu doanh thu/số dòng DuckDB.
    - `lakehouse_migration_runs`: nhật ký đối chiếu song song (`DUAL_WRITE_SHADOW_VERIFY`), tái dựng thử nghiệm (`BACKFILL_REBUILD_STAGING`), kiểm tra đích phân tán (`ICEBERG_TARGET_PREFLIGHT`) và hoàn nguyên cục bộ (`ROLLBACK_TO_LOCAL`).
- **Dịch vụ Backend, Bảo vệ Tham chiếu & Hạ tầng Tách biệt (`services/api/app/modules/lakehouse/`, `infra/`):**
  - [lifecycle_service.py](file:///d:/luufilecode/DoAnTotNghiep/services/api/app/modules/lakehouse/lifecycle_service.py) & [router.py](file:///d:/luufilecode/DoAnTotNghiep/services/api/app/modules/lakehouse/router.py): mở `9` endpoint mới dưới `/api/v1/lakehouse/*` (`overview-summary`, `lifecycle/workspace`, `lifecycle/storage-targets`, `lifecycle/source-semantics`, `lifecycle/schema-evolutions`, `lifecycle/schema-evolutions/{evolution_id}/decide`, `lifecycle/compaction-runs`, `lifecycle/migrations`, `lifecycle/migrations/{migration_id}/rollback`), nâng OpenAPI lên `412` paths / `454` operations (`22` paths `/api/v1/lakehouse/*`).
  - [errors.py](file:///d:/luufilecode/DoAnTotNghiep/services/api/app/core/errors.py): bổ sung `LakehouseUpgradeNotProvisionedError` (`503 LAKEHOUSE_UPGRADE_INFRA_NOT_PROVISIONED`) fail-closed khi cố kích hoạt Iceberg/S3 mà thiếu gói tùy chọn hoặc hạ tầng tách biệt.
  - [lakehouse/service.py](file:///d:/luufilecode/DoAnTotNghiep/services/api/app/modules/lakehouse/service.py): mở rộng `_collect_db_references` bảo vệ bổ sung các phiên chụp được tham chiếu bởi `BackupRecoveryManifest`, `LakehouseCompactionRun` và `LakehouseMigrationRun`; đọc trực tiếp bằng chứng kiểm thử khôi phục mới nhất từ `AUDIT-67` (`BackupRecoveryManifest.restore_verification_status`).
  - [infra/compose.lakehouse-iceberg.yml](file:///d:/luufilecode/DoAnTotNghiep/infra/compose.lakehouse-iceberg.yml) & [docs/LAKEHOUSE_UPGRADE_MIGRATION_RUNBOOK.md](file:///d:/luufilecode/DoAnTotNghiep/docs/LAKEHOUSE_UPGRADE_MIGRATION_RUNBOOK.md): bản thiết kế môi trường nâng cấp tách biệt có pin phiên bản (`postgres:17.2-alpine :5441`, `minio/minio:RELEASE.2025-02-28T09-55-16Z :19000/:19001`, `tabulario/iceberg-rest:1.6.0 :18181`) được giám sát tách cổng tự động trong [scripts/ops_security_scan.py](file:///d:/luufilecode/DoAnTotNghiep/scripts/ops_security_scan.py).
- **Tầng BFF & Giao diện Web (`apps/web/src/`):**
  - Allowlist BFF toàn bộ 7 đường dẫn tĩnh + 2 đường dẫn động `/api/v1/lakehouse/lifecycle/*` và `/api/v1/lakehouse/overview-summary` trong [bff.ts](file:///d:/luufilecode/DoAnTotNghiep/apps/web/src/lib/auth/bff.ts).
  - Nâng cấp `/lakehouse` thêm phân mục thứ 5 `Vòng đời & nâng cấp` ([lakehouse-view.tsx](file:///d:/luufilecode/DoAnTotNghiep/apps/web/src/components/lakehouse/lakehouse-view.tsx), [lakehouse-lifecycle-panel.tsx](file:///d:/luufilecode/DoAnTotNghiep/apps/web/src/components/lakehouse/lakehouse-lifecycle-panel.tsx), [lakehouse-lifecycle-helpers.ts](file:///d:/luufilecode/DoAnTotNghiep/apps/web/src/components/lakehouse/lakehouse-lifecycle-helpers.ts)) và tích hợp dải tóm tắt vòng đời kho dữ liệu (`data-testid="dashboard-lake72-lifecycle"`) vào `DataQualitySummaryCard` trên `/dashboard` ([dashboard-side-widgets.tsx](file:///d:/luufilecode/DoAnTotNghiep/apps/web/src/components/dashboard/dashboard-side-widgets.tsx), [dashboard-view.tsx](file:///d:/luufilecode/DoAnTotNghiep/apps/web/src/components/dashboard/dashboard-view.tsx)), dùng 100% tiếng Việt nghiệp vụ thuần và tuân thủ đầy đủ RBAC (`viewer` bị chặn `403`).

## 35. Bổ Sung `MOBILE-54` (Ứng Dụng Mobile React Native / Expo Dùng Chung FastAPI `/api/v1`, `2026-11-28`)

- **Lược đồ dữ liệu (`services/api/app/modules/mobile/models.py`, Alembic `20261128_0044`):**
  - Bổ sung `3` bảng chuẩn hóa 3NF (`205 -> 208` bảng `public`, tương thích 100% kiểm thử hạ cấp lịch sử `0006`..`0043`, `EXPECTED_ALEMBIC_HEAD = "20261128_0044"`):
    - `mobile_devices`: đăng ký thiết bị di động (`IOS | ANDROID | WEB_PREVIEW`) gắn `user_id`, `session_id`, phiên bản ứng dụng, cờ hỗ trợ sinh trắc học cục bộ và vòng đời thu hồi (`ACTIVE | REVOKED`).
    - `mobile_push_subscriptions`: lưu đăng ký kênh đẩy (`UNCONFIGURED | FCM | APNS | EXPO_PUSH`) với token thiết bị mã hóa `CTR-HMAC-SHA256` (`token_ciphertext`, `token_fingerprint`), được loại trừ hoàn toàn khỏi sao lưu văn bản thường trong [audit/backup.py](file:///d:/luufilecode/DoAnTotNghiep/services/api/app/modules/audit/backup.py).
    - `mobile_push_dispatch_logs`: nhật ký kiểm tra/phát thông báo đẩy kèm ràng buộc `CheckConstraint` (`ck_mobile_push_log_no_fake_sent`) cấm tuyệt đối trạng thái `SENT_LIVE` khi nhà cung cấp chưa cấu hình hoặc thiếu biên nhận thật.
- **Dịch vụ Backend dùng chung (`services/api/app/modules/mobile/`):**
  - [models.py](file:///d:/luufilecode/DoAnTotNghiep/services/api/app/modules/mobile/models.py), [schemas.py](file:///d:/luufilecode/DoAnTotNghiep/services/api/app/modules/mobile/schemas.py), [service.py](file:///d:/luufilecode/DoAnTotNghiep/services/api/app/modules/mobile/service.py), [router.py](file:///d:/luufilecode/DoAnTotNghiep/services/api/app/modules/mobile/router.py): mở `8` endpoint dưới `/api/v1/mobile/*` (`compatibility`, `bootstrap`, `devices`, `devices/register`, `devices/{device_id}/revoke`, `devices/{device_id}/push-subscription`, `push/test-dispatch`, `sync/read-bundle`), nâng OpenAPI lên `420` paths / `462` operations; gắn `MobileDeviceNotFoundError` (`404`), `MobileDeviceConflictError` (`409`), `MobileValidationError` (`422`), `MobilePushProviderNotConfiguredError` (`503`) trong [errors.py](file:///d:/luufilecode/DoAnTotNghiep/services/api/app/core/errors.py) và `expose_headers` trong [main.py](file:///d:/luufilecode/DoAnTotNghiep/services/api/app/main.py).
  - Bảo toàn kiến trúc **một Backend Python FastAPI duy nhất** phục vụ đồng thời Web App (`http://127.0.0.1:3000`) và Mobile App (`apps/mobile`) qua `Authorization: Bearer` mà không phụ thuộc cookie trình duyệt hay tạo Backend thứ hai.
- **Ứng dụng React Native / Expo (`apps/mobile/`):**
  - Khởi tạo ứng dụng TypeScript strict dùng Expo SDK `54.0.38` ([package.json](file:///d:/luufilecode/DoAnTotNghiep/apps/mobile/package.json), [app.json](file:///d:/luufilecode/DoAnTotNghiep/apps/mobile/app.json), [App.tsx](file:///d:/luufilecode/DoAnTotNghiep/apps/mobile/App.tsx)) đồng bộ bộ nhận diện Retail Signal ([tokens.ts](file:///d:/luufilecode/DoAnTotNghiep/apps/mobile/src/theme/tokens.ts), [SignalRLogo.tsx](file:///d:/luufilecode/DoAnTotNghiep/apps/mobile/src/components/SignalRLogo.tsx)) và `100%` tiếng Việt nghiệp vụ thuần.
  - Lớp bảo mật & ngoại tuyến: [secureStorage.ts](file:///d:/luufilecode/DoAnTotNghiep/apps/mobile/src/auth/secureStorage.ts) (`expo-secure-store` `AFTER_FIRST_UNLOCK_THIS_DEVICE_ONLY` trên native, RAM bay hơi trên web preview — `0` bản ghi `localStorage`/`sessionStorage`/`AsyncStorage`), [biometrics.ts](file:///d:/luufilecode/DoAnTotNghiep/apps/mobile/src/auth/biometrics.ts) (luôn xác thực lại phiên máy chủ `/api/v1/mobile/bootstrap`, không bao giờ vượt qua thu hồi phiên), [deepLinks.ts](file:///d:/luufilecode/DoAnTotNghiep/apps/mobile/src/navigation/deepLinks.ts) (`retaildecision://` có danh sách trắng), [cacheStore.ts](file:///d:/luufilecode/DoAnTotNghiep/apps/mobile/src/offline/cacheStore.ts) (cache đọc trước cô lập theo `userId + tenantScopeKey`, chặn bí mật, chặn ghi ngoại tuyến, xóa sạch khi đăng xuất/`401`/đổi tổ chức).
  - `7` màn hình nghiệp vụ đầy đủ ([LoginScreen.tsx](file:///d:/luufilecode/DoAnTotNghiep/apps/mobile/src/screens/LoginScreen.tsx), [DashboardScreen.tsx](file:///d:/luufilecode/DoAnTotNghiep/apps/mobile/src/screens/DashboardScreen.tsx), [ReportsScreen.tsx](file:///d:/luufilecode/DoAnTotNghiep/apps/mobile/src/screens/ReportsScreen.tsx), [ForecastScreen.tsx](file:///d:/luufilecode/DoAnTotNghiep/apps/mobile/src/screens/ForecastScreen.tsx), [AlertsScreen.tsx](file:///d:/luufilecode/DoAnTotNghiep/apps/mobile/src/screens/AlertsScreen.tsx), [DecisionsScreen.tsx](file:///d:/luufilecode/DoAnTotNghiep/apps/mobile/src/screens/DecisionsScreen.tsx), [AssistantScreen.tsx](file:///d:/luufilecode/DoAnTotNghiep/apps/mobile/src/screens/AssistantScreen.tsx), [DeviceSecurityScreen.tsx](file:///d:/luufilecode/DoAnTotNghiep/apps/mobile/src/screens/DeviceSecurityScreen.tsx)) cùng biểu đồ tương thích di động [NativeCharts.tsx](file:///d:/luufilecode/DoAnTotNghiep/apps/mobile/src/components/charts/NativeCharts.tsx) (`react-native-svg`) nối trực tiếp các endpoint `/api/v1` hiện hành và `0` lượt LLM thụ động.

## 36. Bổ Sung `OVERVIEW-73` (Dashboard Điều Hành Đầy Đủ `D01`–`D20` & Nghiệm Thu Tích Hợp Toàn Hệ Thống, `2026-11-28`)

- **Kiến trúc tích hợp tổng thể (không đổi schema DB `20261128_0044`, `208` bảng `public`, `420` paths / `462` operations):**
  - Toàn bộ `20` khối điều hành (`D01`–`D20`) và `17` widget tùy biến trên `/dashboard` kết nối trực tiếp các phân hệ đã hoàn tất trên một Backend Python FastAPI duy nhất (`http://127.0.0.1:8000`) phục vụ đồng nhất cho Web App (`http://127.0.0.1:3000`) và Mobile App (`apps/mobile/`).
- **Hoàn thiện AppShell, BFF & Giao diện `/dashboard` (`apps/web/src/`):**
  - [nav-items.ts](file:///d:/luufilecode/DoAnTotNghiep/apps/web/src/components/layout/nav-items.ts): phân đúng `4` nhóm điều hướng chuẩn (`Phân tích & Vận hành`, `AI & Quyết định`, `Dữ liệu & Nền tảng`, `Hệ thống`), `28` tuyến duy nhất khớp 1-1 với `ALLOWED_INTERNAL_PATHS`, loại bỏ trùng lặp `/knowledge` và xóa bỏ mã chết `placeholder-module.tsx`.
  - [kpi-card.tsx](file:///d:/luufilecode/DoAnTotNghiep/apps/web/src/components/dashboard/kpi-card.tsx) & [dashboard-view.tsx](file:///d:/luufilecode/DoAnTotNghiep/apps/web/src/components/dashboard/dashboard-view.tsx): bổ sung lối tắt drill-down giữ nguyên bộ lọc trên cả `6` thẻ KPI (`D04`) tuân thủ quyền từng vai trò.
  - [branch-performance-card.tsx](file:///d:/luufilecode/DoAnTotNghiep/apps/web/src/components/dashboard/branch-performance-card.tsx): bổ sung chip lọc nhanh theo kênh bán hàng (`D09`) tách bạch rõ ràng với tỷ lệ ánh xạ chi nhánh vật lý (`0,0%` trung thực).
  - [bff.ts](file:///d:/luufilecode/DoAnTotNghiep/apps/web/src/lib/auth/bff.ts), [route.ts](file:///d:/luufilecode/DoAnTotNghiep/apps/web/src/app/api/v1/%5B...path%5D/route.ts), [mobile.ts](file:///d:/luufilecode/DoAnTotNghiep/apps/web/src/types/mobile.ts), [client.ts](file:///d:/luufilecode/DoAnTotNghiep/apps/web/src/lib/api/client.ts), [source-sync-card.tsx](file:///d:/luufilecode/DoAnTotNghiep/apps/web/src/components/dashboard/source-sync-card.tsx): allowlist đọc `GET /api/v1/mobile/compatibility` & `GET /api/v1/mobile/devices` (chặn ghi từ trình duyệt `404`), hiển thị trạng thái đồng nhất ứng dụng di động trên `D17` (`0` lượt AI thụ động, ẩn với `viewer`), nâng timeout BFF lên `60s` tránh `504` khi quét lạnh lần đầu, và sửa tràn ngang `23px` tại [saved-scenario-overview-card.tsx](file:///d:/luufilecode/DoAnTotNghiep/apps/web/src/components/dashboard/saved-scenario-overview-card.tsx).
- **Nghiệm thu chuỗi hệ thống & Ma trận 206 mục:**
  - [test_overview_73_system_workflows.py](file:///d:/luufilecode/DoAnTotNghiep/services/api/tests/analytics/test_overview_73_system_workflows.py) kiểm định chuỗi `ingest -> Gold -> METRIC-41 -> Web/Mobile parity -> Forecast/AI -> Scenario -> Decision Proposal -> Approval -> D20 -> 4-role RBAC & Cross-Tenant Isolation`.
  - [ACCEPTANCE_MATRIX_V4.md](file:///d:/luufilecode/DoAnTotNghiep/docs/orchestration/ACCEPTANCE_MATRIX_V4.md) đối chiếu minh bạch `D01`–`D20` và toàn bộ `30` nhóm / `206` mục tính năng kèm phân loại trung thực cho phần cần `REAL_DATA`, nhà cung cấp ngoài hoặc phần cứng di động vật lý.

## 37. Thu Gọn Đúng Trọng Tâm Đề Tài (`THESIS-FOCUS-CLEANUP`, `2026-12-06/07`)

- **Phạm vi & Tên hiển thị:** Giữ nguyên kiến trúc **Modular Monolith** (`Next.js App Router` tại `http://127.0.0.1:3000` + một Backend `FastAPI /api/v1` tại `127.0.0.1:8000` + PostgreSQL 18 `alembic 20261128_0044` / `208` bảng + Lightweight Medallion Lakehouse DuckDB/Parquet + Scikit-learn ML + Gemini qua `9router`), đổi tên sản phẩm hiển thị hướng người dùng cuối sang **Bán Lẻ Thông Minh** (giữ nguyên tên đề tài, tên DB, `source_namespace`, đường dẫn API, cookie và package IDs).
- **Quy hoạch điều hướng 6 nhóm & Hợp nhất luồng trùng (`apps/web/src/`):**
  - [nav-items.ts](file:///d:/luufilecode/DoAnTotNghiep/apps/web/src/components/layout/nav-items.ts) rút gọn thanh điều hướng chính từ `28` tuyến ngang hàng thành **6 nhóm theo phân quyền** (`Tổng quan`, `Dữ liệu & Sản phẩm`, `Phân tích & Báo cáo`, `Dự báo & Quyết định`, `Trợ lý AI`, `Quản trị`, tối đa `13` mục cho `admin` và `7` mục cho `viewer`).
  - Hợp nhất màn hình trùng lặp bằng tab theo quyền và giữ server redirect bảo toàn query/deep link: `/anomalies` & `/alerts` → `/decisions?tab=anomalies|inbox`, `/knowledge` → `/assistant?view=knowledge`, `/jobs` & `/sources` & `/lakehouse` → `/ops?section=jobs|sources|lakehouse`.
  - Đưa `5` phân hệ vận hành/phân tích mở rộng (`/inventory`, `/finance`, `/purchasing`, `/replenishment`, `/scenarios`) khỏi menu chính sang truy cập theo ngữ cảnh (`EXTENSION_ROUTE_ITEMS`) để giữ nguyên toàn vẹn số liệu tồn kho/giá vốn/lợi nhuận và phương án so sánh.
  - Gỡ bỏ khỏi giao diện Web và Dashboard mặc định `4` nhóm UI ngoài trọng tâm đề tài chưa có dữ liệu nghiệp vụ (`customers`, `marketing`, `product-recommendations`, `experiments`) cùng `6` thẻ Dashboard mở rộng và các wrapper API Web thừa (`client.ts`, `types/mobile.ts`), đồng thời lọc sạch danh sách widget hiển thị mà không ghi đè bố cục đã lưu của người dùng khi tải trang.
- **Bảo toàn tầng Backend, Mobile & Dữ liệu (`RETAINED_DEPENDENCY`):**
  - Toàn bộ `39` router Backend FastAPI `/api/v1/*`, lược đồ PostgreSQL `208` bảng, migration lịch sử `0001..0044`, tầng Bronze/Silver/Gold/ML artifacts, `apps/mobile/`, `9router` và hồ sơ kiểm chứng cũ được giữ nguyên để bảo toàn toàn vẹn dữ liệu, hợp đồng API dùng chung và bộ kiểm thử tự động. Chi tiết mapping và danh mục dọn dẹp xem tại [SCOPE_AND_PROGRESS.md](file:///d:/luufilecode/DoAnTotNghiep/docs/qa/THESIS-FOCUS-CLEANUP/TFC_20261206_2216/SCOPE_AND_PROGRESS.md) và [CLEANUP_MANIFEST.csv](file:///d:/luufilecode/DoAnTotNghiep/docs/qa/THESIS-FOCUS-CLEANUP/TFC_20261206_2216/CLEANUP_MANIFEST.csv).

## 38. Bổ Sung `BUSINESS-ADVISOR` — Cố Vấn Kinh Doanh Trực Quan & Quản Lý Lô / Hạn Dùng (`2026-12-14`)

- **Theo dõi Lô hàng & Hạn sử dụng (`services/api/app/modules/inventory/lot_*.py`, Alembic `20261216_0048`):**
  - Bổ sung 2 bảng chuẩn hóa 3NF `inventory_lots` (`ilot_...`) và `inventory_lot_movements` (`lmv_...`) nối trực tiếp `org_locations`, `products` và `stock_ledger_entries` (nâng `EXPECTED_ALEMBIC_HEAD = "20261216_0048"`).
  - Mở `5` thao tác dưới `/api/v1/inventory/lots*` (`GET /lots`, `POST /lots`, `POST /lots/import/preview`, `POST /lots/import/commit`, `PATCH /lots/{lot_id}/status`) thực thi RBAC (`inventory:view`/`inventory:adjust`), cô lập chi nhánh `ORG-45`, chống gửi trùng `idempotency_key`, chặn vượt trần tồn kho hiện có (`SUM(lot) <= on_hand`) và chặn mở bán lại lô đã quá hạn.
  - Gắn đối soát FEFO nguyên tử (`reconcile_lots_on_outbound_in_tx`) vào `_append_ledger_and_apply_balance` trong [inventory/service.py](file:///d:/luufilecode/DoAnTotNghiep/services/api/app/modules/inventory/service.py) — không trừ kép `StockBalance` hay giá vốn.
- **Module Cố vấn kinh doanh (`services/api/app/modules/advisor/`):**
  - Mở `9` endpoints `/api/v1/advisor/{overview,sales-trend,inventory-expiry,profitability,actions,items/{product_id},actions/handoff,ai-explain,export.csv}` tái sử dụng dữ liệu bán hàng đa chi nhánh, sổ tồn kho `STOCK-28`, giá vốn/hoàn trả `FINANCE-31`, điểm sức khỏe 6 trụ cột (`modules/health`), luồng đề xuất nháp `DECISION-50`, và tầng kiểm chứng AI `EvidenceLedger` + `verify_grounded_assistant_output` + cache gắn `(tenant, user, role/cost_visibility, location_scope, snapshot, lot/stock_fingerprint)`.
- **Next.js BFF & Giao diện 5 Tab (`/analytics?tab=advisor`):**
  - Mở allowlist BFF cùng origin cho toàn bộ routes `/api/v1/advisor/*` (gồm binary CSV `export.csv` và AI timeout `90s`) và `/api/v1/inventory/lots*` (`3 MiB` cho CSV lô).
  - Tái cấu trúc thanh tab `/analytics` thành `3` tab chính bọc dòng (`Cố vấn kinh doanh`, `Sức khỏe doanh nghiệp`, `Đa chiều & kỳ`) + menu `Công cụ chuyên sâu…` (giữ nguyên 6 nhóm sidebar và mọi deep link cũ); triển khai `BusinessAdvisorWorkspace` gồm 5 tab nội dung (`Tổng quan`, `Sức bán & xu hướng`, `Tồn kho & hạn dùng`, `Lãi gộp`, `Việc nên làm`), ngăn kéo chi tiết mặt hàng, modal nhập lô/CSV 2 bước, bảng Trợ lý AI chủ động (`0` lượt LLM thụ động), cùng lối vào giữ scope trên `/dashboard` và lối tắt trên `/inventory`. Xem hồ sơ run tại [FINAL_REPORT.md](file:///d:/luufilecode/DoAnTotNghiep/docs/qa/BUSINESS-ADVISOR/20261214_1550/FINAL_REPORT.md).

## 39. Bổ Sung Không Gian Quản Lý Cửa Hàng, Chuẩn Hóa Chốt Sổ / Đề Xuất & Kênh Trao Đổi Nội Bộ (`BRANCH-WORKSPACE & INTERNAL-MESSAGING`, `2026-12-15`)

- **Lược đồ PostgreSQL & Chuẩn hóa Vận hành Chi nhánh (Alembic `20261217_0049`):**
  - Nâng `EXPECTED_ALEMBIC_HEAD = "20261217_0049"` (hỗ trợ `upgrade` & `downgrade` sạch về `20261216_0048`), bổ sung bảng nhật ký đối soát chốt sổ bất biến `branch_daily_closing_events` cùng các trường phạm vi đối chiếu (`reconciliation_scope = REVENUE_DECLARATION_ONLY | POS_PAYMENT_BREAKDOWN_REFERENCE`, tách tham chiếu thanh toán POS `pos_cash_revenue_vnd` / `pos_non_cash_revenue_vnd`, `revision_count`) trên `branch_daily_closings`.
  - Mở rộng `branch_operational_requests` hỗ trợ thêm loại `EXPIRY_DAMAGE_HANDLING` (xử lý hàng cận hạn/hư hỏng), mức ưu tiên (`priority_level`), liên kết sản phẩm/lô/căn cứ/tệp đính kèm/tin nhắn gốc và vòng đời tách biệt giữa phê duyệt (`APPROVED`) với thực hiện nghiệp vụ (`execution_status`: `NOT_APPLICABLE | PENDING_EXECUTION | IN_PROGRESS | COMPLETED | VERIFIED_OUTCOME`, `execution_doc_ref`, `executed_by_user_id`, `executed_at`) — phê duyệt tuyệt đối không tự cộng/trừ `stock_balances`.
  - Khóa cứng kiểm soát tách nhiệm ở Backend: chặn tự đối soát chốt sổ do chính mình gửi (`403`), chặn sửa ngầm phiếu chốt sổ đã xác nhận (`VERIFIED`), chặn tự phê duyệt đề xuất của chính mình (`403`).
- **Module Trao đổi Nội bộ trong FastAPI Modular Monolith (`services/api/app/modules/messaging/`):**
  - Bổ sung `9` bảng chuẩn hóa PostgreSQL: `msg_conversations` (`DIRECT`, `STORE_GROUP`, `EXEC_GROUP`, `WORK_THREAD`, `ANNOUNCEMENT`), `msg_participants` (kèm `visible_from_seq` bảo vệ lịch sử cũ khi thêm thành viên mới, `last_read_seq`, `last_delivered_seq`, `announcement_ack_seq`, `is_pinned`, `is_muted`), `msg_messages` (chống trùng theo `client_message_id`, hỗ trợ reply/forward/edit/recall/business_card/system_event), `msg_message_hidden_users`, `msg_attachments`, `msg_reactions`, `msg_pins`, `msg_realtime_events` (con trỏ đơn điệu phục vụ SSE catch-up), `msg_user_presence` (heartbeat 60s / typing 8s).
  - Bổ sung 3 quyền RBAC trong [auth/schemas.py](file:///d:/luufilecode/DoAnTotNghiep/services/api/app/modules/auth/schemas.py): `messages:use` (tất cả vai trò), `messages:manage_groups` (`admin`, `manager`, `branch_manager`), `messages:broadcast` (`admin`, `manager` phạm vi `ALL_LOCATIONS`).
  - Bảo vệ tệp đính kèm (`attachments.py`, lưu trên volume bền vững `settings.messaging_storage_dir` -> `/app/data/messaging`, nằm ngoài thư mục public web và được sao lưu cùng `audit/backup.py`): kiểm magic bytes + giải mã Pillow giới hạn `25.000.000` điểm ảnh, xóa EXIF, sinh thumbnail `480px`, chặn `415` cho HTML/SVG/thực thi, tải tệp/thumbnail qua đường dẫn xác thực có kiểm tra lại quyền thành viên hiện tại (`403` tức thì khi bị gỡ khỏi nhóm) và dọn tệp mồ côi an toàn (`cleanup_orphaned_attachments`).
  - Thẻ nghiệp vụ kiểm quyền trực tiếp (`business_cards.py`): hỗ trợ `PRODUCT`, `INVENTORY_LOT`, `BRANCH_REQUEST`, `DAILY_CLOSING`, `REPORT_EXPORT`, `ALERT_TASK`; kiểm lại quyền chi nhánh & quyền xem giá vốn (`finance:view_cost`) của từng người đọc khi hiển thị hoặc chuyển tiếp (trả `RESTRICTED` / `PERMISSION_DENIED` khi vượt quyền, không rò dữ liệu gốc). Thông báo nghiệp vụ (`SYSTEM_EVENT`) chỉ phát đúng 1 lần sau khi transaction DB commit thành công.
  - Luồng thời gian thực SSE (`GET /api/v1/messages/stream`, `realtime.py`) kết hợp DB cursor + bộ đánh thức trong tiến trình, kiểm chứng lại phiên đăng nhập và quyền thành viên định kỳ ngay trên kết nối đang mở.
  - Trợ lý AI tùy chọn theo yêu cầu (`ai_helper.py`, `POST /api/v1/messages/conversations/{id}/ai-assist`): chỉ chạy khi người dùng bấm nút (`SUMMARIZE`, `EXTRACT_TASKS`, `DRAFT_REPLY`, `EXPLAIN_CARD`), chỉ đọc phạm vi hội thoại được phép, bọc chống prompt injection và gắn nhãn rõ nội dung do AI gợi ý, không tự gửi tin hay phê duyệt.
- **Tầng Next.js BFF chuyên biệt & Giao diện Web (`apps/web/src/`):**
  - Giữ catch-all `/api/v1/[...path]` thuần JSON và bổ sung 3 route handler chuyên biệt: [stream/route.ts](file:///d:/luufilecode/DoAnTotNghiep/apps/web/src/app/api/v1/messages/stream/route.ts) (SSE proxy qua cookie `HttpOnly`, không đặt token trong URL), [attachments/route.ts](file:///d:/luufilecode/DoAnTotNghiep/apps/web/src/app/api/v1/messages/attachments/route.ts) (multipart upload kiểm CSRF Origin & giới hạn `11 MB`) và [attachments/[attachmentId]/[action]/route.ts](file:///d:/luufilecode/DoAnTotNghiep/apps/web/src/app/api/v1/messages/attachments/%5BattachmentId%5D/%5Baction%5D/route.ts) (binary download/thumbnail với MIME allowlist & `X-Content-Type-Options: nosniff`).
  - Tích hợp một kết nối SSE dùng chung toàn phiên (`MessagingRealtimeProvider`) trong [app-shell.tsx](file:///d:/luufilecode/DoAnTotNghiep/apps/web/src/components/layout/app-shell.tsx), gắn mục **Trao đổi nội bộ (`/messages`)** lên sidebar + nút nhanh `Trao đổi` trên Header (tách biệt rõ ràng với `Trợ lý AI`).
  - Quy hoạch `/dashboard` thích ứng 3 vai trò ([store-manager-ops-section.tsx](file:///d:/luufilecode/DoAnTotNghiep/apps/web/src/components/dashboard/store-manager-ops-section.tsx)): Chủ doanh nghiệp thấy bảng **Tình hình vận hành từng cửa hàng hôm nay** kèm nút `Nhắn quản lý`; Quản lý cửa hàng thấy ngay không gian cửa hàng phụ trách (4 nút `Chốt sổ`, `Tạo đề xuất`, `Nhắn chủ doanh nghiệp`, `Xuất báo cáo`, hàng đợi `Việc cần làm hôm nay`, thẻ `Tồn kho & Hạn dùng` tách rõ ngày mốc, khối `Đề xuất & Trao đổi gần đây`); Nhân viên cửa hàng thấy màn hình tác vụ gọn không rò giá vốn/lãi gộp và `0` lỗi `403`. Xem thiết kế chi tiết tại [BRANCH_MANAGER_AND_MESSAGING_ARCHITECTURE_2026-12-15.md](file:///d:/luufilecode/DoAnTotNghiep/docs/BRANCH_MANAGER_AND_MESSAGING_ARCHITECTURE_2026-12-15.md).

## VNPAY sandbox adapter (phạm vi chuẩn bị)

Bổ sung module payments trong cùng FastAPI, giữ bảng attempt sandbox riêng với đơn POS manual. Operator API lấy tiền từ đơn đã lưu, kiểm quyền nguồn/tenant/chi nhánh; IPN là endpoint public có xác thực giao thức độc lập, Return là endpoint chỉ đọc và không xác nhận thu tiền. Next.js dùng hai callback route cố định để không chuyển phiên Browser hoặc làm mở BFF chung. Không chuyển kết quả sandbox sang doanh thu, sổ kho hoặc luồng publish phân tích. Xem [VNPAY_SANDBOX_INTEGRATION.md](VNPAY_SANDBOX_INTEGRATION.md); storefront checkout/live/QueryDr/Refund chưa thuộc bản chuẩn bị này.


## Nền Tảng Thương Mại Điện Tử 3 Ứng Dụng, CSKH & Chuyển Khoản QR MB (`2026-12-15`)

- **3 ứng dụng tách biệt dùng chung FastAPI `/api/v1` & PostgreSQL:**
  - `apps/web` (`127.0.0.1:3000`, public `https://retail.ducnamdev.site`): Retail Ops/Analytics + `/website-admin` (mở ở tab mới `target="_blank" rel="noopener noreferrer"`).
  - `apps/storefront` (`127.0.0.1:3100`, nội bộ `server-pc` `127.0.0.1:13200`): Storefront công khai cho khách hàng, cô lập cookie `storefront_customer_session` / `__Host-` và origin `STOREFRONT_APP_ORIGIN`.
  - `apps/mobile`: Expo/React Native nhân viên, phân vùng offline cache theo `branchScopeKey`.
- **Migration mới:** `20261219_0051` (30 bảng thương mại điện tử & CSKH) và `20261219_0052` (`commerce_bank_transfer_requests` + `uq_com_btr_ns_bank_tx_ref`, `commerce_orders.selected_payment_method`, `commerce_refunds.refund_channel`/`payout_reference`/`payout_confirmed_by_user_id` + `APPROVED_PENDING_MANUAL_PAYOUT`).
- **Thanh toán kép theo cấu hình (`COMMERCE_PAYMENT_METHODS`):** Mặc định bật `BANK_TRANSFER_MANUAL` với ảnh QR tĩnh VietQR MB Bank đã cắt không nén (`services/api/app/modules/commerce/assets/mb-bank-transfer-qr.png`, SHA-256 `aff33a7ef76de1ee88b910b482bda65b514eeaa44bbbd9387ed6cdcaeb0c26cd`, BIN `970422`, STK `023620059999`, `VU DUC NAM`), đồng thời bảo toàn toàn bộ `VNPAY` v2.1.0 và ranh giới `SEPAY_ENABLED=false` để bật lại bằng cấu hình.
- **Ranh giới giao dịch khi hoàn tiền (`ODOO-W1-06`):** `commerce/refund_service.py` commit lệnh hoàn và dấu "đã gửi" trước khi gọi VNPAY, không giữ giao dịch cơ sở dữ liệu trong lúc chờ mạng. Xem ADR-V5-08.
- **Lô hàng (`ODOO-W1-05`):** `stock_transfer_line_lots` nối dòng phiếu chuyển với lô nguồn; `inventory/lot_flow.py` xử lý lô khi chuyển kho, nhập và trả hàng.
- **Đơn nhận sau (`ODOO-W2-01`):** `commerce/scheduled_pickup.py` nối lịch hẹn, phần giữ hàng và phiếu chuyển của đơn điều chuyển, đặt trước. Module kho và mua hàng gọi vào đó khi xuất, nhận phiếu hoặc nhập hàng, trong cùng giao dịch.
- **Tài liệu chi tiết:** [commerce/ARCHITECTURE.md](commerce/ARCHITECTURE.md), [commerce/STATE_MACHINES.md](commerce/STATE_MACHINES.md), [commerce/PERMISSION_MATRIX.md](commerce/PERMISSION_MATRIX.md), [commerce/VNPAY_INTEGRATION.md](commerce/VNPAY_INTEGRATION.md), [commerce/TEST_MATRIX.md](commerce/TEST_MATRIX.md), [commerce/OPERATIONS_AND_RECOVERY.md](commerce/OPERATIONS_AND_RECOVERY.md), [DEPLOYMENT_COMMERCE_2026-12-15.md](DEPLOYMENT_COMMERCE_2026-12-15.md).

## 40. Quy Hoạch 5 Cơ Sở Hà Nội, Tích Hợp VietMap v4, Phí Giao Hàng & Đồng Nhất Danh Mục 300 SKU (`2026-12-16`)

- **Lược đồ & Migration (`20261222_0055`, `EXPECTED_ALEMBIC_HEAD = "20261222_0055"`):**
  - Mở rộng `org_locations` với trường địa lý/xác minh VietMap (`normalized_address`, `latitude`, `longitude`, `vietmap_ref_id`, `geo_verification_status`, `geo_verification_source`, `geo_verified_at`, `geo_verified_by_user_id`, `is_project_configured_proposal`), mở rộng `commerce_store_configs.service_radius_km`, bổ sung `commerce_shipping_policies` (phiên bản hóa chính sách) và `commerce_shipping_quotes` (báo giá giao hàng có thời hạn gắn với `commerce_orders.shipping_quote_id`).
- **Dịch vụ VietMap v4 & Định giá giao hàng phía Backend (`services/api/app/modules/commerce/vietmap_service.py`, `shipping_service.py`):**
  - Tách biệt `VIETMAP_SERVICES_API_KEY` (chỉ gọi từ Backend: `autocomplete/v4`, `place/v4`, `reverse/v4`, `route`) và `VIETMAP_TILEMAP_API_KEY` (khóa trình duyệt cho `MapLibre GL` vector tiles); fail-closed khi thiếu khóa/lỗi provider (không tạo tọa độ hoặc phí `0 ₫` giả).
  - Chính sách mặc định `v1`: miễn phí trong bán kính địa lý `5.000 m`, vượt `5.000 m` tính `ceil((distance_m - 5000)/1000) * 5.000 ₫`, nhận tại cửa hàng `0 ₫`. Báo giá và tổng thanh toán được khóa nguyên tử ở Backend (`PlaceOrderRequest` chặn tham số phí/khoảng cách từ client) và đồng bộ trực tiếp vào số tiền chuyển khoản QR MB / VNPAY.
- **Một danh mục gốc & một nguồn tồn kho chuẩn (`StockBalance` / `StockLedgerEntry`):**
  - Chặn nhập tồn trực tiếp trên `create_product` sau cutover (`422 USE_STOCK_DOCUMENT_FOR_INITIAL_STOCK`), xóa cache catalog tức thì khi phát sinh biến động tồn kho, hỗ trợ lưu trữ an toàn chi nhánh cũ (`ARCHIVED`) + điều chuyển bảo toàn tổng sở hữu (`scripts/setup_hanoi_stores.py`), mở rộng danh mục lên `300` SKU hoạt động (`280` xuất bản online / `12` danh mục / `300` ảnh WebP xác minh qua `scripts/expand_catalog_300.py`) và đối soát 7 bất biến chỉ đọc (`scripts/reconcile_inventory.py`).
- **Tài liệu chi tiết:** [HANOI_STORES_VIETMAP_AND_INVENTORY_2026-12-16.md](HANOI_STORES_VIETMAP_AND_INVENTORY_2026-12-16.md).

## 41. Bảng Quyết Định Nhập – Xuất – Điều Phối (`UI-DECISION-CORE`, `2026-12-25`)

- **Backend (`app/modules/recommendations/`):** `policy_rows.py` tính dòng (chỉ đọc), `policy_cards.py` viết câu chữ và thẻ, `policy_board.py` lọc và phân trang, `policy_actions.py` duyệt hoặc gửi duyệt, `policy_router.py` mở `/api/v1/decisions/policy-board`. `app/modules/alerts/policy_signals.py` tạo cảnh báo từ cùng các dòng đó. Không có migration.
- **Worker:** `PlatformJobWorker.enqueue_alert_scan` xếp một lượt quét cho mỗi khung ba giờ, trừ khi quản trị đã đặt lịch riêng.
- **Web:** khung dùng chung ở `src/components/ui/` (`side-drawer`, `popover`, `kpi-tile`, `segmented`, `page-tabs`, `pager`, `filter-bar`); màn quyết định ở `src/components/decisions/policy-*.tsx`.
- **Che giá vốn:** `hide_cost` trong `products/profitability.py` là chỗ duy nhất giữ danh sách trường. Nay phủ cả `/replenishment/preview` và `/org/branch-performance`.
- Công thức và quyền: [DECISION_SUPPORT.md](DECISION_SUPPORT.md) mục 7.

## 42. Vòng Lặp Khép Kín Storefront ↔ Retail Decision AI (`STOREFRONT-PHASE3-DECISION-AI-CLOSED-LOOP`, `2026-12-26`)

- **Lược đồ PostgreSQL bổ sung (Alembic `20270110_0074`, `EXPECTED_ALEMBIC_HEAD = "20270110_0074"`):**
  - `commerce_back_in_stock_alerts`: lưu đăng ký nhận thông báo khi hàng về theo `(source_namespace, product_id, location_id)` cho khách đã đăng nhập (`customer_account_id`) hoặc khách vãng lai (`session_hash` SHA-256, không lưu IP thô), có unique index cục bộ chống đăng ký trùng ở trạng thái `WAITING`.
  - `commerce_search_miss_daily`: bảng đếm ẩn danh hằng ngày các truy vấn tìm kiếm trả về `0` sản phẩm (`COALESCE(location_id, 0)`), lọc bot UA và xóa email/chuỗi số ≥ 7 chữ số trước khi ghi nguyên tử bằng `INSERT ... ON CONFLICT DO UPDATE`.
  - `commerce_expiry_markdown_offers`: liên kết trực tiếp `inventory_lots` ↔ `marketing_campaigns` theo từng chi nhánh, lưu ảnh chụp hạn dùng, mức giảm đề xuất/duyệt, giá xả lô, giá trị thu hồi ước tính và người đề xuất/phê duyệt.
- **Luồng 2 chiều Backend (`services/api/app/modules/commerce/closed_loop_service.py`, `concierge_service.py`):**
  - **Chiều Quyết định → Storefront (Xả lô cận hạn FEFO):** Quét lô còn hạn `1..30` ngày từ `inventory_lots` (`POST /api/v1/commerce/admin/expiry-markdowns/propose`) → Chủ doanh nghiệp/Quản lý duyệt 1 chạm (`POST .../{offer_id}/approve`, kiểm RBAC `website_admin:manage_chain`/`decisions:approve` + phạm vi chi nhánh + ghi `central_audit_events` domain `APPROVAL`) → tự phát hành `MarketingCampaign` theo chi nhánh & sản phẩm qua `PricingEngine` → hiển thị minh bạch ngày hết hạn trên `GET /api/v1/storefront/expiry-deals` (Trang chủ & `/sale`) và xuất kho theo thứ tự FEFO sẵn có ở `lot_flow.py`.
  - **Chiều Storefront → Quyết định (Nhu cầu bị bỏ lỡ):** Tín hiệu `POST /api/v1/storefront/alerts/back-in-stock` (rate-limited) và `commerce_search_miss_daily` chảy trực tiếp về `GET /api/v1/commerce/admin/demand-signals` (đối chiếu tồn nguồn kho trung tâm/chi nhánh khác để gợi ý điều chuyển hoặc nhập hàng), hiển thị tập trung trên `/decisions` (`StorefrontSignalsStrip`) và tab `Nhu cầu & Xả lô FEFO` có biểu đồ phễu Recharts tại `/website-admin` (`ClosedLoopPanel`).
  - **Trợ lý AI Đi Chợ Streaming (`POST /api/v1/storefront/concierge/chat/stream`):** Đi qua route proxy streaming riêng của Storefront (`apps/storefront/src/app/api/storefront/concierge/chat/stream/route.ts`, kiểm CSRF Origin + giới hạn payload), giới hạn tốc độ ở Backend (`429`), chỉ truy xuất sản phẩm đang mở bán & còn tồn thật tại chi nhánh khách chọn, chặn 18+ cồn với câu hỏi liên quan trẻ em/học sinh/bà bầu, xác thực tuyệt đối danh sách thẻ sản phẩm đính kèm theo tập ứng viên DB chống LLM bịa mã/giá, không đưa `cost_price`/biên/NCC/PII vào prompt hay SSE, fallback mượt sang bộ gợi ý xác định nếu cổng LLM bận và giữ nhãn nội bộ `UNVERIFIED_LLM_OUTPUT` / `DETERMINISTIC_FALLBACK` ở tầng metadata.

## 43. Giao Diện Ưu Tiên Quyết Định & Kênh Chính Sách Nội Bộ (`DECISION-FIRST`, `2026-12-26`)

Đặc tả: `docs/orchestration/prompts/DECISION-FIRST-TOTAL-PURGE-MASTER.md`.

- **Điều hướng (`apps/web/src/components/layout/nav-items.ts`):** năm nhóm `Điều hành`, `Kinh doanh & Hàng hóa`, `Phân tích & Dự báo`, `Trợ lý thông minh`, `Quản trị`. Mọi màn sau đăng nhập nằm trong nhóm route `src/app/(protected)`, dùng chung một khung và một lần kiểm tra phiên.
- **Địa chỉ cũ:** `/data-quality` về `/dashboard`; `/branch-ops`, `/audit`, `/jobs`, `/sources`, `/lakehouse` về `/ops` hoặc `/settings`; `/alerts` và `/anomalies` về `/decisions`.
- **Số liệu cho Tổng quan (`analytics/profit_overview.py`):** `GET /api/v1/dashboard/profit-overview` trả doanh thu, giá vốn, lãi gộp từng cơ sở và mức so với kỳ trước. Tài khoản không có `finance:view_cost` không nhận giá vốn và lãi.
- **Chính sách nội bộ (`messaging/directives.py`, migration `20270108_0072`):** hai bảng `msg_policy_directives` và `msg_policy_directive_targets`. Duyệt một thẻ ở Hỗ trợ quyết định thì tạo phiếu nháp hoặc giao việc, đồng thời gửi chính sách cho đúng quản lý cơ sở đó. Quản lý thấy ngay qua luồng sự kiện đang có của Trao đổi nội bộ và bấm xác nhận; chủ doanh nghiệp thấy tên cơ sở và giờ xác nhận.
- **Hai tệp Excel điều hành (`analytics/key_report.py`, `key_report_xlsx.py`):** một tệp toàn chuỗi (7 trang tính) và một tệp cho từng cơ sở (6 trang tính), dựng trên máy chủ, theo quyền và phạm vi cơ sở của người tải.
- **Dự báo theo cơ sở (`app/ml/`):** `GET /api/v1/forecast/scoped/choices` cho biết cơ sở nào đủ dữ liệu để dự báo.
- **Chi nhánh và Vận hành:** `GET /api/v1/org/network` (`organization/network.py`) và `GET /api/v1/ops/key-data` (`ops/key_data.py`) gom số liệu mà trước đây màn hình phải gọi nhiều nơi.
- **Trợ lý AI:** câu trả lời đến theo từng đoạn; số trong câu trả lời đi kèm bảng số đã đối chiếu từ Backend.
- **Năm tài khoản quản lý cơ sở:** `scripts/provision_branch_managers.py` tạo mỗi cơ sở một tài khoản `branch_manager` ở chế độ `SCOPED`, đúng một cơ sở. Mật khẩu chỉ ghi ở tệp cục bộ ngoài Git.
- Bản đang chạy, kiểm thử và cách quay lại: [DECISION-FIRST-DEPLOY.md](orchestration/progress/DECISION-FIRST-DEPLOY.md).
