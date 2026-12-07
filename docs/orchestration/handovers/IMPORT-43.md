# Handover — IMPORT-43 (Nhập Excel/CSV và mapping cột)

> **Task:** `IMPORT-43` (Prompt 07/45, Đợt B — v4) | **Ngày:** `2026-11-24` (Asia/Saigon) | **Trạng thái:** **`READY_FOR_REVIEW`**
> **Website bàn giao:** `http://127.0.0.1:3000` (API nội bộ `http://127.0.0.1:8000`) | **Git:** `main` (`HEAD UNBORN`), chưa commit/push/deploy.

---

## 1. Tóm Tắt Những Gì Đã Thực Hiện

### 1.1. Parser `.xlsx` An Toàn, Migration `20261124_0009` & Backend API `/api/v1/sales/imports/*`
- **Migration PostgreSQL `20261124_0009` (`services/api/migrations/versions/20261124_0009_add_sales_import_xlsx_and_mapping_profiles.py`):**
  - Tạo bảng `sales_import_mapping_profiles` (`public_id` dạng `smp_...`, ràng buộc duy nhất `source_namespace + profile_name`, check `file_format IN ('CSV', 'XLSX')` và `formula_policy IN ('REJECT', 'CACHED_VALUE_ONLY')`).
  - Mở rộng `sales_import_batches` thêm `file_format`, `selected_sheet_name`, `formula_policy`, `mapping_profile_id` (FK -> `sales_import_mapping_profiles.id`), `applied_mapping_json`, `batch_group_id`.
- **Parser OpenXML `.xlsx` thuần stdlib (`services/api/app/modules/sales/xlsx_parser.py`):**
  - Đọc `.xlsx` bằng `zipfile` + `xml.etree.ElementTree` (không cài thêm thư viện ngoài); áp dụng giới hạn `1,5 MiB` nén / `10 MiB` giải nén (chống zip-bomb), `<= 20` sheets, `<= 50` cột, `<= 10.000` dòng dữ liệu; từ chối `.xlsm`/`.xls`/macro (`vbaProject`), `externalLinks`, `EncryptedPackage` và `<!DOCTYPE`/`<!ENTITY`.
  - Hỗ trợ `sharedStrings`, `inlineStr`, ngày serial Excel và đơn giá `Decimal` chính xác; thực thi chính sách công thức `REJECT` (mặc định, trả `422`) hoặc `CACHED_VALUE_ONLY` (chỉ đọc `<v>`, chặn mã lỗi `#DIV/0!`/`#REF!` và gắn cảnh báo `FORMULA_CACHED_VALUE_USED`, tuyệt đối không thực thi công thức).
- **Ghép cột, Gợi ý AI có kiểm soát & Xuất lỗi CSV (`parser.py`, `ai_mapping.py`, `service.py`, `repository.py`, `worker.py`, `router.py`):**
  - Bổ sung 6 endpoint: `POST /api/v1/sales/imports/inspect`, `GET/POST /api/v1/sales/imports/mapping-profiles`, `PUT /api/v1/sales/imports/mapping-profiles/{profile_id}`, `POST /api/v1/sales/imports/suggest-mapping`, `POST /api/v1/sales/imports/batch-commit`, và `GET /api/v1/sales/imports/{import_id}/errors.csv` (UTF-8 BOM, chống CSV Formula Injection bằng `sanitize_csv_cell`, header `X-Content-Type-Options: nosniff`).
  - Tính năng gợi ý AI (`suggest_sales_column_mapping`) chỉ gửi tên cột tiêu đề (tối đa 50 cột, không chứa dòng giao dịch/PII/secret), đối chiếu whitelist `ALLOWED_CANONICAL_FIELDS`, fallback mượt về từ điển alias tiếng Việt khi AI tắt, và luôn trả `requires_confirmation = True`.
  - Bảo toàn nguyên bản `raw.xlsx`/`raw.csv` kèm kiểm tra SHA-256 tại preview, commit (`FOR UPDATE` + idempotency), hàng đợi `batch-commit` tuần tự (`SalesImportWorker`) và xuất Gold snapshot bất biến không chèn trùng.

### 1.2. Frontend `/sales`, Same-Origin BFF & Liên Kết `/dashboard`
- **BFF & Typed Client (`apps/web/src/lib/auth/bff.ts`, `lib/api/client.ts`, `types/sales.ts`, `sales-helpers.ts`):**
  - Nâng `MAX_SALES_PREVIEW_BODY_BYTES = 3_000_000`, bổ sung allowlist cho `inspect`, `mapping-profiles*`, `suggest-mapping`, `batch-commit`, và stream binary `errors.csv` trong `isBinaryCsvDownloadRoute`.
- **Trình nhập CSV / Excel (`sales-mapping-editor.tsx`, `sales-import-wizard.tsx`, `sales-view.tsx`):**
  - Cho phép tải lên 1 hoặc nhiều tệp `.csv`/`.xlsx`, đổi trang tính Excel, chọn chính sách công thức, ánh xạ cột kèm dòng mẫu đầu tiên, áp dụng/lưu mẫu ghép cột tái sử dụng, bấm **Gợi ý ghép cột** kèm checkbox xác nhận bắt buộc trước khi xem trước, tải **Danh sách lỗi (CSV)** khi có dòng lỗi, xác nhận hàng loạt nhiều tệp hợp lệ, theo dõi trạng thái kép thời gian thực và điều hướng trực tiếp về `/dashboard`.

---

## 2. Những File Đã Tạo / Sửa

- **Tạo mới:**
  - `services/api/migrations/versions/20261124_0009_add_sales_import_xlsx_and_mapping_profiles.py`
  - `services/api/app/modules/sales/xlsx_parser.py`
  - `services/api/app/modules/sales/ai_mapping.py`
  - `services/api/tests/sales/test_xlsx_parser_unit.py`
  - `services/api/tests/sales/test_xlsx_and_mapping_postgres.py`
  - `apps/web/src/components/sales/sales-mapping-editor.tsx`
  - `docs/orchestration/progress/IMPORT-43.md`, `handovers/IMPORT-43.md`, `evidence/IMPORT-43_RESULTS.json`
  - `docs/orchestration/evidence/import_43/` (`5` ảnh PNG + `browser_qa_report.json`)
- **Chỉnh sửa:**
  - `services/api/app/modules/sales/{models,schemas,parser,repository,service,worker,router}.py`
  - `services/api/tests/organization/test_org_locations_and_access.py` (dùng SQL `INSERT` tại fixture revision `0006` trước khi upgrade lên `0007..head`)
  - `apps/web/src/types/sales.ts`, `lib/auth/bff.ts`, `lib/api/client.ts`
  - `apps/web/src/components/sales/{sales-helpers,sales-import-wizard,sales-view}.{ts,tsx}`
  - `apps/web/tests/unit/{sales-helpers,auth-bff}.test.mjs`
  - `docs/PROJECT_STATUS.md`, `docs/orchestration/{TASK_BOARD,PROGRESS_SUMMARY,PROMPT_CATALOG_V4}.md`, `docs/orchestration/PROMPT_BACKLOG_V4.json`

---

## 3. Kiểm Thử Đã Chạy (Sau Lần Sửa Code Cuối)

1. **`.\scripts\check.ps1 -EnvFile .env.auth.local` (`exit_code = 0`):**
   - Backend `pytest`: **`237 passed`** (`0` failed, `0` skipped — gồm `31` test trong `tests/sales/` phủ parser `.xlsx`, bảo mật zip-bomb/macro/DOCTYPE/externalLinks, formula `REJECT` vs `CACHED_VALUE_ONLY`, migration `0009` downgrade/upgrade, mapping profiles CRUD, `errors.csv` UTF-8 BOM chống formula injection, multi-file `batch-commit` chống trùng và kiểm soát AI mapping).
   - Frontend `test:unit`: **`54 passed`** (`0` failed, `0` skipped).
   - Frontend `lint`: **`0` lỗi**; `typecheck`: **`0` lỗi**; `next build`: **`19/19` routes**.
2. **Playwright Real-Browser QA cô lập (`run_import_43_qa.py` + `run_import_43_browser.mjs`):**
   - Đạt **19/19 checks PASS** trên Chromium thật: chặn file `.xlsx` chứa công thức mặc định (`422`), inspect workbook nhiều sheet -> đổi `PosData` -> bấm **Gợi ý ghép cột** + checkbox xác nhận -> lưu mẫu `Mẫu POS Tầng 1` -> xem trước & lưu `.xlsx` qua worker tới `PUBLISHED` -> đối chiếu `/dashboard` đồng bộ `500.000 ₫`, tải `errors.csv` đã thoát `'=HYPERLINK`, batch commit 2 tệp CSV tới `850.000 ₫`, và kiểm tra 5 viewport `1920/1440/1280/768/375` đạt **`0` tràn ngang**, **`0` từ cấm**, **`0` lỗi ngoài ý muốn** (`console_errors`, `page_errors`, `5xx`).
3. **Canonical DB & Baseline Preservation:**
   - Đã nâng cấp `retail_decision_ai` lên `20261124_0009`, bảo toàn `1` tài khoản `admin`, `42.936` đơn `sales_orders`, `240` `products`, `0` `mapping_profiles`, và nguyên vẹn SHA-256 của `published_gold_manifest.json` (`student_retail_v2_1`: `5065d5d68732695ff38ae885aeed8d42853247598413bb2367bd26a2a59b632e`, `default_retail`: `671f2687d8f0df2937aba413c609af96d673132cff598913a05050a78a8a49e0`) cùng `active_model.json` (`bc315e740ecf3594d8a8eb4f630b084f11820c979d41f3111fe8782bcf68b0af`); `:8000/health` & `:3000/login` đều trả `HTTP 200`.

---

## 4. Giới Hạn & Ghi Nhận Thực Tế

- Gọi Gemini AI live từ nút `Gợi ý ghép cột` chưa được kiểm chứng trực tiếp với khóa thật trong lần QA cô lập (QA chạy với `GEMINI_GENERATION_ENABLED=false` để kiểm fallback `rule_based_alias`, còn guardrail prompt/whitelist AI đã được kiểm chứng bằng `_MockAiProvider` trong `test_xlsx_parser_unit.py`).

---

## 5. Bước Tiếp Theo Được Đề Xuất

- Chuẩn bị thực hiện **Prompt 08 — `SOURCE-44`: Quản lý nguồn và connector đầu tiên** (phụ thuộc `05 ORG-45` và `07 IMPORT-43` đều đã đạt `READY_FOR_REVIEW`).
