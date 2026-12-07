# Handover DATA-15 — Onboarding Dữ liệu Bán hàng & Nghiệm thu AI Live

- **Trạng thái:** `READY_FOR_REVIEW` (nhánh nạp dữ liệu doanh nghiệp thật: **`PENDING_USER_ACTION`**)
- **Ngày hoàn thành:** 2026-11-23
- **Đặc tả nguồn:** [DATA-15-real-data-onboarding-ai-acceptance.md](file:///d:/luufilecode/DoAnTotNghiep/docs/orchestration/prompts/DATA-15-real-data-onboarding-ai-acceptance.md)
- **Tiến độ chi tiết:** [DATA-15.md](file:///d:/luufilecode/DoAnTotNghiep/docs/orchestration/progress/DATA-15.md)

---

## 1. Tóm tắt triển khai (M0–M6)

1. **Chuẩn hóa hợp đồng dữ liệu & provenance (M0–M1):**
   - Ghi nhận baseline: `26/26` tệp bảo vệ trong `data/`, DB app `retail_decision_ai` có `1` tài khoản `admin` và `0` bản ghi ở 6 bảng `sales_*`.
   - Xác minh không có tệp dữ liệu bán hàng thật của doanh nghiệp trong workspace (`PENDING_USER_ACTION`); tuân thủ tuyệt đối quy tắc **không tự tạo dữ liệu giả làm `REAL_DATA`**.
   - Bổ sung quy tắc provenance fail-closed và quy trình 7 bước tại [DATA_DICTIONARY.md](file:///d:/luufilecode/DoAnTotNghiep/docs/DATA_DICTIONARY.md), [UNCONFIRMED_REQUIREMENTS.md](file:///d:/luufilecode/DoAnTotNghiep/docs/UNCONFIRMED_REQUIREMENTS.md), và [SALES_IMPORT.md](file:///d:/luufilecode/DoAnTotNghiep/docs/SALES_IMPORT.md).
2. **Hoàn thiện luồng onboarding tại `/sales` (M2–M3):**
   - [schemas.py](file:///d:/luufilecode/DoAnTotNghiep/services/api/app/modules/sales/schemas.py) & [service.py](file:///d:/luufilecode/DoAnTotNghiep/services/api/app/modules/sales/service.py): bổ sung trường `source_confirmed` (chặn `422 VALIDATION_ERROR` khi chưa xác nhận nguồn) và xuất metadata `provenance_confirmed_by` trong `SalesImportBatchSummary`.
   - [repository.py](file:///d:/luufilecode/DoAnTotNghiep/services/api/app/modules/sales/repository.py): chuẩn hóa `compute_job_step_label` sang tiếng Việt đời thường, loại bỏ `PostgreSQL` / `Gold` khỏi label trả về UI.
   - [sales-import-wizard.tsx](file:///d:/luufilecode/DoAnTotNghiep/apps/web/src/components/sales/sales-import-wizard.tsx), [sales-import-history-panel.tsx](file:///d:/luufilecode/DoAnTotNghiep/apps/web/src/components/sales/sales-import-history-panel.tsx), [sales.ts](file:///d:/luufilecode/DoAnTotNghiep/apps/web/src/types/sales.ts):
     - Mở khóa lựa chọn nguồn `<select id="sales-source-profile">` và bổ sung hộp kiểm bắt buộc `#sales-source-confirmed` (khóa chọn tệp CSV trước khi xác nhận nguồn).
     - Hiển thị nguồn đã xác nhận ở Bước 2, hai thẻ trạng thái rõ ràng `"Đã lưu giao dịch"` và `"Đã cập nhật báo cáo"`, và banner đồng bộ hoàn tất (không dùng toast giả).
     - Giữ toàn bộ copy tiếng Việt đời thường theo chuẩn UI-14 (`0` chuỗi kỹ thuật bị cấm).
3. **Kiểm chứng đồng bộ liên màn hình & Gemini live trên môi trường cô lập (M4–M6):**
   - Dùng schema PostgreSQL cô lập (`sales_test_1f85e2571da10c9e`), thư mục Lakehouse tạm và tài khoản test `data15_e2e_admin` trên FastAPI `:18015` + Next.js `:13015`.
   - Kịch bản Playwright [data-15-onboarding-e2e.playwright.txt](file:///d:/luufilecode/DoAnTotNghiep/apps/web/tests/e2e/data-15-onboarding-e2e.playwright.txt) đạt **49/49 checks**:
     - Khóa input CSV khi chưa xác nhận nguồn; từ chối `invalid_mix.csv` (3 lỗi dòng, khóa nút xác nhận).
     - Nhập `batch_a.csv` (2 đơn) -> `"Đã lưu giao dịch"` + `"Đã cập nhật báo cáo"`.
     - Chặn `batch_b_conflict.csv` (`Xung đột dữ liệu`, đơn `D15-1004` không bị chèn một phần).
     - Nhập `batch_c_dedup_new.csv` (bỏ qua 1 đơn trùng + thêm 1 đơn mới `D15-1003`) -> tổng **3 đơn, 8 sản phẩm, 335.000 ₫**.
     - `/sales`, `/dashboard`, `/analytics`, `/data-quality` cùng trỏ về `gold_run_id = gold_20261123T051056349302Z_5d58cc3a`, `snapshot_id = snap_65c2bf3bee57389e4128` (`manifest_version=2`, `DEMO_SYNTHETIC_DATA` fail-closed).
     - Live Gemini tại `/assistant`: `POST /api/v1/ai/insights` (`200 OK`, `7.515 ms`), `grounded_metrics` khớp `335.000 VND / 3 đơn`, câu trả lời trích đúng số liệu vừa nhập và không rò rỉ raw `order_id`, path hay API key.
     - Kiểm tra responsive tại `1440×900`, `768×1024`, `375×812` + đăng xuất/đăng nhập lại: `0` tràn ngang, `0` lỗi console/page/5xx, `10` ảnh chứng cứ tại `docs/orchestration/evidence/data_15/`.

---

## 2. File đã tạo hoặc cập nhật

- Backend:
  - `services/api/app/modules/sales/schemas.py`
  - `services/api/app/modules/sales/service.py`
  - `services/api/app/modules/sales/repository.py`
  - `services/api/tests/sales/test_sales_parser_and_contract.py`
- Frontend:
  - `apps/web/src/types/sales.ts`
  - `apps/web/src/components/sales/sales-import-wizard.tsx`
  - `apps/web/src/components/sales/sales-import-history-panel.tsx`
  - `apps/web/tests/unit/sales-helpers.test.mjs`
  - `apps/web/tests/e2e/data-15-onboarding-e2e.playwright.txt`
- Tài liệu & Chứng cứ:
  - `docs/DATA_DICTIONARY.md`
  - `docs/UNCONFIRMED_REQUIREMENTS.md`
  - `docs/SALES_IMPORT.md`
  - `docs/orchestration/progress/DATA-15.md`
  - `docs/orchestration/handovers/DATA-15.md`
  - `docs/orchestration/evidence/DATA_15_RESULTS.json`
  - `docs/orchestration/evidence/data_15/*.png` (10 ảnh)
  - `docs/PROJECT_STATUS.md`, `docs/orchestration/CURRENT_STATE.md`, `docs/orchestration/TASK_BOARD.md`, `docs/orchestration/PROGRESS_SUMMARY.md`

---

## 3. Blocker / Pending User Action

- **Chưa có tệp CSV dữ liệu bán hàng thật của doanh nghiệp:** Hệ thống chưa được người dùng cung cấp tệp CSV thật để nạp vào `retail_decision_ai` và xác nhận `SALES_DEFAULT_CLASSIFICATION=REAL_DATA` + `SALES_PROVENANCE_CONFIRMED_BY`. Hiện tại `SALES_DEFAULT_CLASSIFICATION` giữ fail-closed là `DEMO_SYNTHETIC_DATA`.
- **Bước tiếp theo khi người dùng sẵn sàng với dữ liệu thật:**
  1. Đặt `SALES_DEFAULT_CLASSIFICATION=REAL_DATA` và `SALES_PROVENANCE_CONFIRMED_BY=<tên người xác nhận>` vào `.env.auth.local`, khởi động lại Backend `:8000`.
  2. Đăng nhập `http://127.0.0.1:3000/sales`, chọn nguồn & đánh dấu xác nhận nguồn, tải tệp CSV thật, kiểm tra bản xem trước và bấm **Xác nhận nhập dữ liệu**.
  3. Mở `/dashboard`, `/analytics` và `/assistant` để đối chiếu số liệu và hỏi Trợ lý phân tích trên dữ liệu thật vừa nhập.
