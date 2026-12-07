# Progress — IMPORT-43 (Nhập Excel/CSV và mapping cột)

> **Task:** `IMPORT-43` (Prompt 07/45, Đợt B — v4) | **Trạng thái:** **`READY_FOR_REVIEW`** | **Ngày:** `2026-11-24`

## Nhật ký M0–M6

- **M0 — Khảo sát & Xác minh điều kiện tiên quyết:** Đã xác nhận `03 METRIC-41` ở trạng thái `READY_FOR_REVIEW`, đối chiếu `.venv` (`openpyxl`/`xlsxwriter` không cài đặt; dùng stdlib `zipfile` + `xml.etree.ElementTree` không tăng dependencies), `CANONICAL_FIELD_ALIASES`, luồng CSV 2 bước (`sales/{parser,schemas,service,worker,router}.py`) và `SalesImportWizard`.
- **M1 — Thiết kế & Migration `20261124_0009`:** Bổ sung bảng `sales_import_mapping_profiles` (`smp_...`) và 6 cột truy vết nguồn/tệp (`file_format`, `selected_sheet_name`, `formula_policy`, `mapping_profile_id`, `applied_mapping_json`, `batch_group_id`) trên `sales_import_batches`.
- **M2 — Triển khai Backend (`xlsx_parser.py`, `parser.py`, `ai_mapping.py`, `service.py`, `repository.py`, `worker.py`, `router.py`):**
  - Parser OpenXML `.xlsx` giới hạn an toàn `1,5 MiB` file nén, `10 MiB` giải nén chống zip-bomb, `<= 20` sheets, `<= 50` cột, `<= 10.000` dòng; chặn `.xlsm`/macro/externalLinks/`EncryptedPackage`/`<!DOCTYPE`/`<!ENTITY`; giữ chính xác ngày Excel serial và đơn giá `Decimal`; chính sách công thức `REJECT` (mặc định) và `CACHED_VALUE_ONLY` (chỉ đọc `<v>`, không thực thi công thức).
  - Thêm 6 endpoint `/api/v1/sales/imports/{inspect,mapping-profiles,mapping-profiles/{id},suggest-mapping,batch-commit,{id}/errors.csv}` với RBAC, UTF-8 BOM + chống CSV formula injection (`sanitize_csv_cell`), bảo toàn bản gốc `raw.xlsx`/`raw.csv` + kiểm tra SHA-256 trước worker commit và `SalesImportWorker` xuất Gold bất biến.
  - Tính năng gợi ý ghép cột có kiểm soát (`ai_mapping.py`) chỉ nhận danh sách tên cột tiêu đề (không gửi dòng dữ liệu/PII/secret), kiểm tra đầu ra theo whitelist trường chuẩn, và luôn yêu cầu người dùng xác nhận (`requires_confirmation = true`).
- **M3 — Triển khai Frontend (`/sales`, Same-Origin BFF):**
  - Mở allowlist BFF & binary download `errors.csv` (`MAX_SALES_PREVIEW_BODY_BYTES = 3_000_000`), xây dựng `SalesMappingEditor` (`sales-mapping-editor.tsx`) và nâng cấp `SalesImportWizard` (`sales-import-wizard.tsx`) hỗ trợ chọn nhiều tệp `.csv`/`.xlsx`, chọn trang tính Excel, chính sách công thức, áp dụng/lưu mẫu ghép cột, nút `Gợi ý ghép cột` kèm checkbox xác nhận, tải `errors.csv`, xác nhận hàng loạt `batch-commit`, theo dõi trạng thái nền kép và nối mượt về `/dashboard`.
- **M4 — Kiểm thử tự động:** `.\scripts\check.ps1 -EnvFile .env.auth.local` đạt **237 pytest (0 fail/skip)**, **54 Web unit tests**, **ESLint 0**, **TypeScript 0**, **`next build` 19 routes**. Áp dụng `alembic upgrade head` (`20261124_0009`) sạch lên `retail_decision_ai`.
- **M5 — Kiểm thử trình duyệt thật Playwright cô lập:** `run_import_43_qa.py` + `run_import_43_browser.mjs` đạt **19/19 checks** trên Chromium thật qua 5 viewport (`1920`, `1440`, `1280`, `768`, `375`), `0` tràn ngang, `0` từ cấm, `0` lỗi JS/HTTP 5xx, `5` ảnh chụp tại `docs/orchestration/evidence/import_43/`.
- **M6 — Đồng bộ Canonical & Bàn giao:** Khởi chạy lại canonical `:8000` & `:3000` (`HTTP 200`), xác minh bảo toàn `1` `admin`, `42.936` đơn, `240` sản phẩm và toàn bộ SHA-256 manifest/model.
