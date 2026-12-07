# Handover — QUALITY-42 (Chất lượng, profiling, freshness và hợp đồng dữ liệu)

> **Task:** `QUALITY-42` (Prompt 11/45, Đợt B — v4) | **Ngày:** `2026-11-25` (Asia/Saigon) | **Trạng thái:** **`READY_FOR_REVIEW`**
> **Website bàn giao:** `http://127.0.0.1:3000` (API nội bộ `http://127.0.0.1:8000`) | **Git:** `main` (`HEAD UNBORN`), chưa commit/push/deploy.

---

## 1. Tóm Tắt Những Gì Đã Thực Hiện

### 1.1. Profiling Cột, Hợp Đồng Dữ Liệu Có Duyệt, Ngưỡng Độ Mới SLA, Điểm Chất Lượng Cùng Phiên & Gợi Ý Nháp (`/api/v1/quality/*`)
- **Migration PostgreSQL `20261125_0013` (`services/api/migrations/versions/20261125_0013_create_quality_contracts_sla_and_suggestions.py`):**
  - Tạo 3 bảng quản trị chất lượng dữ liệu theo `source_namespace`:
    1. `data_contract_versions` (`dcon_...`, lưu lịch sử phiên bản hợp đồng cấu trúc trường bắt buộc/tùy chọn, quy tắc nghiệp vụ, ngưỡng `max_rejection_rate` & `max_null_rate`, trạng thái `ACTIVE | PROPOSED | SUPERSEDED | REJECTED` kèm partial unique index `uq_data_contract_single_active` bảo đảm tối đa 1 hợp đồng `ACTIVE` trên mỗi `(source_namespace, dataset_id)`).
    2. `quality_freshness_policies` (`qfsl_...`, ngưỡng nhắc nhở `freshness_warn_hours` và quá hạn `freshness_critical_hours` có CHECK `critical >= warn`).
    3. `quality_suggestion_drafts` (`qsug_...`, bản nháp gợi ý cải thiện chất lượng `DETERMINISTIC_DIAGNOSTIC | AI_GROUNDED_DRAFT` với ràng buộc CHECK cứng `requires_human_approval IS TRUE`).
  - Bổ sung quyền `data_quality:manage` cho `admin` và `manager` (`analyst` giữ quyền chỉ đọc `data_quality:view`, `viewer` không truy cập chất lượng dữ liệu) và thực thi phạm vi `ORG-45` (`ALL_LOCATIONS`) cho mọi thao tác quản trị hợp đồng/SLA/gợi ý.
- **Công thức điểm chất lượng cùng phiên & Tách bạch đợt bị chặn (`service.py`):**
  - `GET /api/v1/quality/overview` hoàn toàn chỉ đọc (không tự ghi dòng mặc định vào CSDL trên `GET`), đối chiếu chính xác báo cáo chất lượng `{active_manifest.bronze_batch_id}_quality_report.json` của **đúng phiên chụp đang hoạt động** để tính điểm 4 chiều (`0,35 × Hợp lệ dòng + 0,25 × Đầy đủ trường bắt buộc + 0,20 × Không trùng khóa nghiệp vụ + 0,20 × Tuân thủ hợp đồng`), tuyệt đối không trộn mẫu số giữa các đợt xử lý khác nhau và không bịa điểm `99,6%`.
  - Khi có đợt nhập mới hơn bị chặn tại cổng kiểm định hoặc hợp đồng (`latest_quality_report.json` khác `bronze_batch_id` đang hoạt động và `quality_gate_passed = False`), hệ thống trả `halted_batch_alert` riêng biệt để người vận hành thấy rõ đợt bị chặn trong khi số liệu và phiên chụp đang hoạt động được bảo toàn nguyên vẹn.
- **Profiling phân phối cột & Bảo toàn điểm ngoại lai (`GET /api/v1/quality/profiling`):**
  - Sử dụng DuckDB `read_parquet(..., hive_partitioning=false)` đo số lượng/tỷ lệ rỗng, số giá trị riêng biệt/lặp lại, trùng khóa nghiệp vụ, khoảng cực trị (`min`, `max`), phân vị (`median`, `P95`), phân phối tần suất theo dải và đếm điểm ngoại lai vượt hàng rào `IQR` / phân vị **nhưng tuyệt đối giữ nguyên toàn bộ bản ghi hợp lệ (`outliers_preserved = True`)**, không tự động xóa hay cắt xén dòng.
- **Cổng kiểm tra hợp đồng dữ liệu trước xuất bản Gold (`pipeline.py`, `sales/worker.py`):**
  - Luồng đề xuất (`POST /api/v1/quality/contracts/proposals`) và phê duyệt/từ chối của con người (`POST /api/v1/quality/contracts/proposals/{contract_id}/review`) có khóa `pg_advisory_xact_lock` + `SELECT ... FOR UPDATE`.
  - Cả `run_medallion_pipeline` và `SalesImportWorker._run_checkpoint_publish` đều chạy `enforce_active_contract_on_silver`: nếu thiếu cột bắt buộc, phát sinh cột lạ chưa được duyệt hoặc vượt ngưỡng tỷ lệ lỗi/rỗng của hợp đồng `ACTIVE`, pipeline dừng an toàn trước bước xuất bản Gold, giữ nguyên `published_gold_manifest.json` đang hoạt động và bảo toàn đầy đủ gói gốc Bronze + vùng cách ly Silver.
- **Giám sát độ mới SLA, Tác động phụ thuộc & Bản nháp gợi ý có duyệt:**
  - `PUT /api/v1/quality/freshness-policy` cấu hình ngưỡng cảnh báo/quá hạn (giờ) và tách rạch ròi 4 mốc thời gian: `snapshot_published_at` (xuất bản phiên chụp), `quality_checked_at` (kiểm định chất lượng), `latest_business_date` (ngày hóa đơn mới nhất trong kỳ) và `last_source_sync_at` (lượt đồng bộ kết nối ngoài thành công gần nhất), đồng thời đánh giá tức thời tác động phụ thuộc tới 4 nhóm phân hệ khai thác (`Tổng quan kinh doanh`, `Bộ chỉ số dùng chung & Báo cáo`, `Dự báo doanh thu 7 ngày` kèm phát hiện lệch dự báo, `Hỗ trợ quyết định & Trợ lý phân tích`).
  - `POST /api/v1/quality/suggestions/generate` & `POST /api/v1/quality/suggestions/{suggestion_id}/review`: sinh bản nháp gợi ý từ chẩn đoán số học tất định (và tùy chọn diễn giải tham khảo Gemini gắn `UNVERIFIED_LLM_OUTPUT` khi bật, tự động fallback an toàn khi tắt), trích dẫn số liệu thực tế, bắt buộc con người phê duyệt/bỏ qua và không bao giờ tự sửa dữ liệu gốc (công cụ thực thi tự động có kiểm soát được ghi chú trung thực cho chặng `20 ASSISTANT-35` / `23 AGENT-61`).

### 1.2. Giao Diện `/data-quality` 5 Tab Tiếng Việt Đời Thường & Tích Hợp `/dashboard` (`D03`, `D11`, `D17`)
- **Same-Origin BFF & Màn hình `/data-quality` (`bff.ts`, `types/quality.ts`, `data-quality-view.tsx`):**
  - Mở allowlist 7 route `/api/v1/quality/*` (chặn chặt `contract_id`/`suggestion_id` sai định dạng hoặc chứa `..`), thêm kiểm thử tự động trong `auth-bff.test.mjs` và `plain-language.test.mjs`.
  - Nâng cấp `/data-quality` thành trung tâm quản trị 5 tab tiếng Việt đời thường (`Tổng quan & công thức điểm`, `Phân phối cột & ngoại lai`, `Hợp đồng & duyệt cấu trúc`, `Độ mới & tác động phụ thuộc`, `Gợi ý nháp có duyệt`), có đầy đủ trạng thái Loading/Empty/Error, phân quyền đọc/ghi rõ ràng và `0` thuật ngữ kỹ thuật cấm.
- **Kết nối vào `/dashboard` (`dashboard-view.tsx`, `dashboard-side-widgets.tsx`, `source-sync-card.tsx`):**
  - **`D03` (Dải ngữ cảnh):** hiển thị huy hiệu `Độ mới: Đạt ngưỡng / Sắp trễ hạn / Quá hạn cập nhật` từ SLA thực tế, nhấn để mở `/data-quality?tab=freshness`.
  - **`D11` (`DataQualitySummaryCard`):** hiển thị điểm chất lượng tổng hợp 4 tiêu chí cùng phiên chụp (tính thật từ API, không chép `99,6%`), huy hiệu độ mới & tuân thủ hợp đồng, số dòng hợp lệ/loại bỏ trên cùng đợt xử lý và ghi chú cảnh báo khi có đợt nhập bị chặn.
  - **`D17` (`SourceSyncCard`):** bổ sung dải `Kiểm định xuất bản` thể hiện trạng thái `Sẵn sàng khai thác / Cảnh báo độ mới / Chặn do lệch hợp đồng` và tỷ lệ hợp đồng đạt chuẩn kèm liên kết `/data-quality?tab=contracts`.

---

## 2. Những File Đã Tạo / Sửa

- **Tạo mới:**
  - `services/api/app/modules/quality/{__init__,models,schemas,service,router}.py`
  - `services/api/migrations/versions/20261125_0013_create_quality_contracts_sla_and_suggestions.py`
  - `services/api/tests/quality/{test_quality_unit_and_profiling,test_quality_postgres_integration}.py`
  - `apps/web/src/types/quality.ts`
  - `docs/orchestration/progress/QUALITY-42.md`, `handovers/QUALITY-42.md`, `evidence/QUALITY-42_RESULTS.json`
  - `docs/orchestration/evidence/quality_42/` (`7` ảnh PNG + `browser_qa_report.json`)
- **Chỉnh sửa:**
  - `services/api/app/core/errors.py`, `services/api/app/main.py`, `services/api/migrations/env.py`, `services/api/app/modules/auth/schemas.py`
  - `services/api/app/modules/lakehouse/dictionary.py`, `services/api/app/data_pipeline/pipeline.py`, `services/api/app/modules/sales/worker.py`
  - `apps/web/src/lib/auth/bff.ts`, `apps/web/src/lib/api/client.ts`
  - `apps/web/src/app/data-quality/page.tsx`, `apps/web/src/components/quality/data-quality-view.tsx`
  - `apps/web/src/components/dashboard/{dashboard-view,dashboard-side-widgets,source-sync-card}.tsx`
  - `apps/web/tests/unit/{auth-bff,plain-language}.test.mjs`
  - `docs/DATA_ARCHITECTURE.md`, `docs/PROJECT_STATUS.md`, `docs/orchestration/{TASK_BOARD,PROGRESS_SUMMARY,PROMPT_CATALOG_V4}.md`, `docs/orchestration/PROMPT_BACKLOG_V4.json`

---

## 3. Kiểm Thử Đã Chạy (Sau Lần Sửa Code Cuối)

1. **`.\scripts\check.ps1 -EnvFile .env.auth.local` (`exit_code = 0`):**
   - Backend `pytest`: **`255 passed`** (`0` failed, `0` skipped — gồm bộ test đơn vị & PostgreSQL integration mới trong `tests/quality/`).
   - Frontend `test:unit`: **`57 passed`** (`0` failed, `0` skipped).
   - Frontend `lint`: **`0` lỗi, `0` cảnh báo**; `typecheck`: **`0` lỗi**; `next build`: **`22/22` routes**.
2. **Playwright Real-Browser QA cô lập (`run_quality_42_qa.py` + `run_quality_42_browser.mjs`):**
   - Đạt **`16/16` checks PASS** trên Chromium thật với PostgreSQL schema riêng và thư mục kho dữ liệu/mô hình tạm (tập 96 ngày có 1 điểm ngoại lai `quantity = 400` đã huấn luyện dự báo + đợt nhập thứ hai `9/10` dòng âm bị chặn):
     - Kiểm tra `/dashboard` (`D03` `Độ mới: Đạt ngưỡng`, `D11` điểm thật `100,00%` không chép `99,6%` + mẫu số cùng phiên `96` hợp lệ / `0` loại bỏ kèm cảnh báo đợt chặn `9/10`, `D17` `Sẵn sàng khai thác · 5/5 hợp đồng đạt chuẩn`) và điều hướng sang `/data-quality`.
     - Kiểm tra đầy đủ 5 tab trên `/data-quality`: bảng công thức 4 chiều & cảnh báo giữ nguyên phiên hoạt động; phân phối cột `D0` phát hiện `1 điểm (đã giữ nguyên)` với đủ `Tổng 96 dòng` không bị xóa; đề xuất & phê duyệt hợp đồng `v2` (`ma_chien_dich`, loại `<= 10%`, rỗng `<= 2%`); lưu ngưỡng SLA `12h / 24h` & 4 thẻ tác động phụ thuộc; tạo và phê duyệt bản nháp gợi ý chất lượng có dẫn chứng.
     - Kiểm tra 6 kích thước (`1920`, `1440`, `1280`, `768`, `375`, `720`) trên `/data-quality` + mobile `375px` trên `/dashboard` đạt **`0px` tràn ngang**, **`0` thuật ngữ cấm**, RBAC `analyst` (chỉ xem) & `viewer` (ẩn sidebar + chặn truy cập trực tiếp), **`0` console/page/HTTP 5xx errors**.
3. **Canonical DB & Runtime:**
   - `retail_decision_ai` ở `20261125_0013`, `0` schema tạm còn sót ở cả app DB và test DB, `0` dòng thử nghiệm trong `data_contract_versions` / `quality_freshness_policies` / `quality_suggestion_drafts`; nguyên vẹn `4/4` SHA-256 manifest/model (`671f2687...`, `5065d5d6...`, `bc315e74...`, `6ccea152...`); `:8000/health`, `:8000/openapi.json` (`108` paths / `120` operations), `:3000/login` và `:3000/data-quality` đều trả `HTTP 200`.

---

## 4. Giới Hạn Hiện Hành & Bước Tiếp Theo Đề Xuất

- **Giới hạn trung thực:** Các gợi ý cải thiện chất lượng hiện dừng ở mức bản nháp có dẫn chứng số liệu và yêu cầu con người phê duyệt (`requires_human_approval = True`), tuyệt đối không tự động sửa tệp gốc; cơ chế AI Agent thực thi công cụ có kiểm soát/hủy tác vụ thuộc lộ trình `20 ASSISTANT-35` và `23 AGENT-61`, còn dữ liệu hiện hành giữ phân loại `DEMO_SYNTHETIC_DATA`.
- **Bước tiếp theo đề xuất:** Đợt B (Prompts 05–11) đã hoàn tất trạng thái `READY_FOR_REVIEW`; khi người dùng phê duyệt `QUALITY-42`, có thể chuyển sang Đợt C với **Prompt 12 — `ANALYTICS-32`: Phân tích chuyên sâu và drill-down** (`docs/orchestration/prompts/v4/12-ANALYTICS-32-advanced-bi.md`, đã hội đủ phụ thuộc `04 OVERVIEW-56`, `05 ORG-45`, `06 PRODUCT-57`, `11 QUALITY-42`).
