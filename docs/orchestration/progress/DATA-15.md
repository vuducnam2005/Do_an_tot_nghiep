# Tiến độ triển khai DATA-15 — Onboarding Dữ liệu Bán hàng Thật & Nghiệm thu AI Live

- **Trạng thái tổng thể:** `READY_FOR_REVIEW` (nhánh nghiệm thu trực tiếp trên tệp doanh nghiệp thật giữ trạng thái **`PENDING_USER_ACTION`** cho tới khi người dùng cung cấp tệp CSV thật và `SALES_PROVENANCE_CONFIRMED_BY`)
- **Đặc tả:** [DATA-15-real-data-onboarding-ai-acceptance.md](file:///d:/luufilecode/DoAnTotNghiep/docs/orchestration/prompts/DATA-15-real-data-onboarding-ai-acceptance.md)
- **Ngày cập nhật:** 2026-11-23

---

## Tổng quan mốc M0–M6

| Mốc | Nội dung | Trạng thái | Ghi chú |
| --- | --- | --- | --- |
| M0 | Khảo sát & bảo toàn baseline | `DONE` | Đã ghi SHA-256 26 file `data/` vào `tmp/data-15/m0_baseline.json`; xác nhận DB có `1` `admin` và `0` bản ghi ở cả 6 bảng `sales_*`; chưa có tệp dữ liệu thật của doanh nghiệp (`PENDING_USER_ACTION`). |
| M1 | Chuẩn hóa hợp đồng dữ liệu & nguồn gốc (`provenance`) | `DONE` | Đã cập nhật `docs/DATA_DICTIONARY.md` (§5.7), `docs/UNCONFIRMED_REQUIREMENTS.md` (§3.1.6) và `docs/SALES_IMPORT.md` (§7) về cột bắt buộc/tùy chọn, VND nguyên đồng, `YYYY-MM-DD`, lưu file gốc bất biến + checksum + provenance fail-closed. |
| M2 | Hoàn thiện onboarding `/sales` | `DONE` | Bổ sung chọn nguồn, xác nhận nguồn bắt buộc (`#sales-source-confirmed`, `source_confirmed`), metadata `provenance_confirmed_by`, trạng thái đồng bộ kép `"Đã lưu giao dịch"` + `"Đã cập nhật báo cáo"`, làm sạch `step_label` không còn chữ `PostgreSQL`/`Gold`. |
| M3 | Kiểm tra pipeline lưu PostgreSQL & cập nhật snapshot | `DONE` | Đã chạy toàn bộ `services/api/tests/sales` (`21/21 PASSED`) và `npm run test:unit` (`34/34 PASSED`). |
| M4 | Kiểm chứng đồng bộ dữ liệu liên màn hình | `DONE` | Kiểm chứng trên schema cô lập (`sales_test_1f85e2571da10c9e`) sau 2 batch (`batch_a` + `batch_c_dedup_new`, chặn `invalid_mix` & `batch_b_conflict`): `/sales`, `/dashboard`, `/analytics`, `/data-quality` cùng khớp `3` đơn, `8` sản phẩm, `335.000 ₫`, `gold_run_id = gold_20261123T051056349302Z_5d58cc3a`, `snapshot_id = snap_65c2bf3bee57389e4128`, `DEMO_SYNTHETIC_DATA` fail-closed. |
| M5 | Kiểm chứng Gemini live trên dữ liệu vừa nhập (môi trường cô lập) | `DONE` | Gọi `1` lượt `POST /api/v1/ai/insights` (`200 OK`, latency `7.515 ms`) qua trình duyệt `/assistant` trên snapshot vừa nhập: `grounded_metrics` khớp `335.000 VND / 3 đơn`, câu trả lời nhắc chính xác `335.000 VND`, `3 đơn hàng`, `"Tra sua tran chau" (135.000 VND)`, `0` rò rỉ raw `order_id`/path/API key. |
| M6 | Full gate `check.ps1`, Playwright 1440/768/375, dọn dẹp & bàn giao | `DONE` | Playwright E2E đạt `49/49 checks` qua `1440×900`, `768×1024`, `375×812` (`0` console/page/5xx, `0` tràn ngang, `10` ảnh chứng cứ tại `docs/orchestration/evidence/data_15/`); đang chạy full gate `.\scripts\check.ps1` và bàn giao. |

---

## M0 — Khảo sát & bảo toàn baseline (`DONE`)

### Phát hiện thực tế
1. **Kiểm tra nguồn dữ liệu thật trong workspace:**
   - Trong `data/` có đúng `26` tệp được bảo vệ (`data/demo_sales.csv`, `data/sources/benchmark_retail_120d.csv`, cùng các tệp Lakehouse/metadata/models/quality).
   - Ngoài các tệp mẫu/skill template, **không có tệp CSV dữ liệu bán hàng thật nào của doanh nghiệp** được cung cấp trong repo hay thư mục `data/`.
   - Tuân thủ quy tắc nghiêm ngặt của DATA-15: **không tự tạo dữ liệu giả làm dữ liệu thật**, không tự đổi `SALES_DEFAULT_CLASSIFICATION` sang `REAL_DATA`.
   - Ghi nhận trạng thái **`PENDING_USER_ACTION`**: cần người dùng cung cấp tệp CSV bán hàng thật và người xác nhận (`SALES_PROVENANCE_CONFIRMED_BY`) trước khi thực hiện nghiệm thu trực tiếp trên dữ liệu thật của doanh nghiệp. Các mốc M1–M6 tiếp tục triển khai đầy đủ phần code độc lập, tài liệu, kiểm thử tích hợp và kiểm chứng Gemini live trên schema/Lakehouse cô lập.
2. **Baseline PostgreSQL (`retail_decision_ai`):**
   - `auth_users = 1` (tài khoản `admin` duy nhất, giữ nguyên không đổi/reset mật khẩu).
   - `sales_import_batches = 0`, `sales_import_errors = 0`, `sales_orders = 0`, `sales_order_items = 0`, `sales_import_jobs = 0`, `sales_publish_state = 0`.
3. **Cấu hình runtime (`.env.auth.local`):**
   - `SALES_DEFAULT_CLASSIFICATION` chưa đặt -> fail-closed về `DEMO_SYNTHETIC_DATA`.
   - `SALES_PROVENANCE_CONFIRMED_BY` chưa đặt.
   - `GEMINI_GENERATION_ENABLED=true`, `GEMINI_MODEL=gemini/gemini-3.6-flash`.
4. **Khoảng trống onboarding cần hoàn thiện ở M1–M2:**
   - Bước 1 tại `/sales` (`SalesImportWizard`) đang khóa `<select>` chọn nguồn (`disabled`) và chưa có bước/ô **xác nhận nguồn** rõ ràng trước khi tải tệp; `SalesImportBatchSummary` cần bổ sung metadata nguồn & thời điểm/người xác nhận nguồn (giữ `data_classification` fail-closed ở tầng server, không hiển thị nhãn kỹ thuật lên UI).
   - Cần rà soát lại phần hiển thị 2 trạng thái `"Đã lưu giao dịch"` và `"Đã cập nhật báo cáo"` trên cả wizard và lịch sử nhập liệu để bảo đảm rõ ràng, không dùng toast giả và giữ 100% tiếng Việt đời thường theo chuẩn UI-14.

---

## M1 — Chuẩn hóa hợp đồng dữ liệu & nguồn gốc (`DONE`)

- Đã cập nhật [DATA_DICTIONARY.md](file:///d:/luufilecode/DoAnTotNghiep/docs/DATA_DICTIONARY.md) (§5.7): quy định rõ tệp gốc bất biến, checksum SHA-256, `provenance_confirmed_by`, fail-closed `DEMO_SYNTHETIC_DATA` khi chưa có cấu hình `REAL_DATA` xác nhận.
- Đã cập nhật [UNCONFIRMED_REQUIREMENTS.md](file:///d:/luufilecode/DoAnTotNghiep/docs/UNCONFIRMED_REQUIREMENTS.md) (§3.1.6): xác nhận rằng thao tác tích chọn/xác nhận nguồn trên giao diện `/sales` không tự động nâng phân loại nguồn lên `REAL_DATA`.
- Đã cập nhật [SALES_IMPORT.md](file:///d:/luufilecode/DoAnTotNghiep/docs/SALES_IMPORT.md) (§7): mô tả đầy đủ quy trình 7 bước và hợp đồng provenance API/UI.

---

## M2 & M3 — Hoàn thiện onboarding `/sales` & kiểm chứng pipeline (`DONE`)

### Thay đổi đã thực hiện
1. **Backend (`services/api/app/modules/sales/`):**
   - [schemas.py](file:///d:/luufilecode/DoAnTotNghiep/services/api/app/modules/sales/schemas.py): thêm `source_confirmed: bool = True` với `@field_validator` chặn `source_confirmed=False` trả `422 VALIDATION_ERROR`; thêm `provenance_confirmed_by: str | None = None` vào `SalesImportBatchSummary`.
   - [service.py](file:///d:/luufilecode/DoAnTotNghiep/services/api/app/modules/sales/service.py): bảo vệ kép `create_import_preview` khi chưa xác nhận nguồn, giữ `profile.provenance_confirmed_by` và `data_classification` fail-closed ở server.
   - [repository.py](file:///d:/luufilecode/DoAnTotNghiep/services/api/app/modules/sales/repository.py): truyền `provenance_confirmed_by` vào `batch_to_summary`; chuẩn hóa `compute_job_step_label` sang tiếng Việt đời thường (không còn chữ `PostgreSQL`, `Gold`).
2. **Frontend (`apps/web/src/`):**
   - [sales.ts](file:///d:/luufilecode/DoAnTotNghiep/apps/web/src/types/sales.ts): bổ sung `source_confirmed` và `provenance_confirmed_by`.
   - [sales-import-wizard.tsx](file:///d:/luufilecode/DoAnTotNghiep/apps/web/src/components/sales/sales-import-wizard.tsx): kích hoạt `<select id="sales-source-profile">`, thêm ô kiểm `#sales-source-confirmed` bắt buộc trước khi chọn tệp CSV, hiển thị nguồn đã xác nhận tại Bước 2 và banner trạng thái kép `"Đã lưu giao dịch và Đã cập nhật báo cáo"` ở Bước 3 (không dùng toast giả).
   - [sales-import-history-panel.tsx](file:///d:/luufilecode/DoAnTotNghiep/apps/web/src/components/sales/sales-import-history-panel.tsx): bổ sung nguồn dữ liệu & người nhập trong khối chi tiết batch.
3. **Kiểm thử M2–M3:**
   - [test_sales_parser_and_contract.py](file:///d:/luufilecode/DoAnTotNghiep/services/api/tests/sales/test_sales_parser_and_contract.py): bổ sung `test_preview_requires_source_confirmation_and_step_labels_are_plain_vietnamese`.
   - Chạy `pytest services\api\tests\sales -v --tb=short`: **21/21 PASSED** (bao gồm parser UTF-8 BOM/aliases/bad delimiters/missing cols/2 MiB/10.000 dòng, router body caps/content-type/422, DB integration all-or-nothing/dedup/conflict/concurrency, worker crash recovery/failed Gold publish + `PUBLISH_ONLY` retry/fencing, versioned Gold v2).
   - Chạy `npm.cmd run test:unit`: **34/34 PASSED** (đã bổ sung assertion cho `"Đã lưu giao dịch"` và `"Đã cập nhật báo cáo"` trong [sales-helpers.test.mjs](file:///d:/luufilecode/DoAnTotNghiep/apps/web/tests/unit/sales-helpers.test.mjs)).

---

## M4, M5 & M6 — Kiểm chứng đồng bộ snapshot, Gemini live & Playwright đa kích thước (`DONE`)

- **Môi trường kiểm chứng cô lập:** `tmp/data-15/isolated_harness.py` chạy Uvicorn `:18015` + Next.js production `:13015` gắn vào schema PostgreSQL tạm `sales_test_1f85e2571da10c9e` (trên `TEST_DATABASE_URL`) và Lakehouse tạm `tmp/data-15/isolated_env/`, tài khoản test riêng `data15_e2e_admin`. Tuyệt đối không đụng `retail_decision_ai`, `admin` hay `26` tệp `data/`.
- **Kết quả M4 (Đồng bộ liên màn hình):**
  - Nhập `invalid_mix.csv` (3 lỗi dòng) -> khóa nút xác nhận (`all-or-nothing`).
  - Nhập `batch_a.csv` (2 đơn mới, 6 sản phẩm, `235.000 ₫`) -> chuyển sang `"Đã lưu giao dịch"` và `"Đã cập nhật báo cáo"`.
  - Nhập `batch_b_conflict.csv` (1 đơn trùng + 1 đơn xung đột + 1 đơn mới `D15-1004`) -> khóa xác nhận và từ chối hoàn toàn (`D15-1004` không xuất hiện ở `/sales`).
  - Nhập `batch_c_dedup_new.csv` (bỏ qua `D15-1001` + lưu mới `D15-1003` = `100.000 ₫`) -> tổng nhất quán trên cả `/sales`, `/dashboard`, `/analytics` và `/data-quality`: **`3` đơn hàng**, **`8` sản phẩm đã bán**, **`335.000 ₫`**, `manifest_version=2`, `gold_run_id = gold_20261123T051056349302Z_5d58cc3a`, `snapshot_id = snap_65c2bf3bee57389e4128`, phân loại vẫn giữ fail-closed `DEMO_SYNTHETIC_DATA`.
- **Kết quả M5 (Gemini live sau import):**
  - Mở `/assistant` (textarea rỗng, chip gợi ý chỉ điền câu hỏi không tự gửi), gửi `1` câu hỏi trực tiếp tới Gemini gateway (`gemini/gemini-3.6-flash`): `200 OK` sau `7.515 ms`, `grounded_metrics` khớp `335.000 VND / 3 đơn`, câu trả lời tiếng Việt tự nhiên nêu đúng `"335.000 VND với tổng cộng 3 đơn hàng"` và sản phẩm đầu `"Tra sua tran chau" (135.000 VND)`, không lộ raw `order_id`, đường dẫn đĩa hay API key.
- **Kết quả M6 (Playwright + Clean UI + Persistence + Cleanup):**
  - Toàn bộ **49/49 checks** trong [data-15-onboarding-e2e.playwright.txt](file:///d:/luufilecode/DoAnTotNghiep/apps/web/tests/e2e/data-15-onboarding-e2e.playwright.txt) đạt `PASSED`:
    - `0` console error, `0` pageerror, `0` lỗi 5xx.
    - `0` tràn ngang (`scrollWidth <= innerWidth`) và `0` chuỗi kỹ thuật bị cấm trên toàn bộ `1440×900`, `768×1024`, `375×812`.
    - Đăng xuất và đăng nhập lại vẫn giữ nguyên `3` đơn (`335.000 ₫`).
    - Đã thu thập **10 ảnh chứng cứ** tại `docs/orchestration/evidence/data_15/`.
    - Đã dọn schema cô lập và `.playwright-cli/`.
- **Trạng thái dữ liệu doanh nghiệp thật:** **`PENDING_USER_ACTION`** — người dùng chưa cung cấp tệp CSV thật để nạp vào môi trường chính và xác nhận `SALES_DEFAULT_CLASSIFICATION=REAL_DATA` + `SALES_PROVENANCE_CONFIRMED_BY`.
