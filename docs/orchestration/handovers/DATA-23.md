# Handover DATA-23 — Hiệu chỉnh bộ dữ liệu đồ án, nhập nguồn riêng và cập nhật dự báo

- **Trạng thái:** `READY_FOR_REVIEW`
- **Hoàn thành:** 2026-11-24 (Asia/Saigon)
- **Website trực tiếp:** `http://127.0.0.1:3000` (API nội bộ `http://127.0.0.1:8000`, tài khoản `admin` hiện hành không bị reset)
- **Phân loại nguồn:** `DEMO_SYNTHETIC_DATA` (dữ liệu tổng hợp có cấu trúc phục vụ đồ án sinh viên; không phải dữ liệu doanh nghiệp thật)

## 1. Đã làm gì và tại sao

1. **Cô lập worker trước khi nạp nguồn song song (`SalesImportWorker._claim_next_job`):** Lọc job theo `SalesImportBatch.{source_namespace, source_profile, currency, data_classification}` khớp `Settings` của worker để canonical worker (`default_retail`) và staging worker (`student_retail_v2_1`) không bao giờ nhận nhầm job hoặc đường dẫn lưu trữ.
2. **Hiệu chỉnh bản sao generator thành v2.1 (`scripts/datasets/generate_student_retail.py`):**
   - Gắn giá theo từng sản phẩm và quy cách (`SKU_ANCHOR_RANGES`, `PACK_SIZE_PAIRS`, `TIER_ORDER_PAIRS`), sửa các cặp bất hợp lý như nước 500ml (`5.200 đ`) < 1.5l (`11.300 đ`), sữa 180ml (`8.000 đ`) < 1l (`37.800 đ`), gạo thơm 1kg (`33.200 đ`) < 5kg (`147.400 đ`), đồng bộ toàn bộ lịch sử giá (ghi rõ là giả định mô phỏng nội bộ).
   - Bổ sung độ phủ tháng (`is_complete`, `observed_days/calendar_days`) và loại hai tháng thiếu ngày (`2024-11` 7/30, `2026-11` 23/30) khỏi thống kê tăng trưởng MoM chuẩn (`-14,26%` đến `+13,935%`), giữ nguyên doanh thu quan sát thực.
   - Bổ sung kịch bản tồn kho cô lập (`scenarios/inventory_alerts/`) có đối chiếu ledger phủ active hết hàng có bán gần đây, bán chậm tồn cao, một điểm hết nhưng toàn chuỗi còn, và thiếu ngưỡng tối thiểu.
3. **Tái tạo và kiểm chứng độc lập v2.1 (`data/sources/retail_student_pack_v2_1`):** Chạy 3 lần độc lập cho `101/101` tệp trùng khớp từng byte (`zip_sha256 = 40a4c19ceda603f66101c4134417bc942c218d57f2b40216eee9bb9acc7543e2`), parser thật và schema test PostgreSQL riêng đạt.
4. **Nhập tuần tự `29/29` tệp vào namespace riêng `student_retail_v2_1`:** Qua luồng preview/commit/worker thật (`products_master.csv` → `inventory_snapshot.csv` → `27` `sales_part_*.csv`), đối chiếu DB & Gold khớp 100% (`41.136` đơn, `126.465` dòng, `181.756` đơn vị, `4.618.756.400 VND`, `120` sản phẩm `114/6`, `4.039` tồn kho, `730` ngày liên tục).
5. **Huấn luyện dự báo và chuyển cấu hình local:** Train ngoài HTTP từ snapshot `snap_ace19adddebb442dca41` (`missing_day_policy=reject`) vào `data/models/student_retail_v2_1/`. Run `model_ridge_20261123_203921_168508_afaa92` thắng Validation, tổng dự báo 7 ngày `2026-11-24..2026-11-30` đạt **`44.407.062 VND`** (`CALIBRATED`), MAE Test `829.812,96 VND`, WAPE `12,04%`. Cập nhật `.env.auth.local` sang `student_retail_v2_1` và khởi chạy lại `3000/8000`.

## 2. File tạo / sửa

- **Generator & Importer:** [generate_student_retail.py](file:///d:/luufilecode/DoAnTotNghiep/scripts/datasets/generate_student_retail.py), [import_pack_to_namespace.py](file:///d:/luufilecode/DoAnTotNghiep/scripts/datasets/import_pack_to_namespace.py)
- **Backend & Tests:** [worker.py](file:///d:/luufilecode/DoAnTotNghiep/services/api/app/modules/sales/worker.py), [test_sales_worker_resilience.py](file:///d:/luufilecode/DoAnTotNghiep/services/api/tests/sales/test_sales_worker_resilience.py), [test_student_pack_v2_1_isolated.py](file:///d:/luufilecode/DoAnTotNghiep/services/api/tests/sales/test_student_pack_v2_1_isolated.py), [conftest.py](file:///d:/luufilecode/DoAnTotNghiep/services/api/tests/conftest.py)
- **Cấu hình:** `.gitignore` (ignore bộ sinh tại `data/sources/retail_student_pack_v2_1*`), `.env.auth.local` (chỉ thêm trường nguồn/thư mục `student_retail_v2_1`, giữ nguyên secret/Gemini)
- **Bộ dữ liệu & Kho lưu mới:** `data/sources/retail_student_pack_v2_1`, `data/lake/student_retail_v2_1`, `data/metadata/student_retail_v2_1`, `data/quality/student_retail_v2_1`, `data/models/student_retail_v2_1`
- **Tài liệu & Bằng chứng:** [DATA-23 progress](../progress/DATA-23.md), [DATA_23_RESULTS.json](../evidence/DATA_23_RESULTS.json), [V2_1_DATA_VALIDATION_REPORT.md](../evidence/data23_v2_1/V2_1_DATA_VALIDATION_REPORT.md), [ML_EVALUATION_REPORT.md](../evidence/data23_v2_1/ML_EVALUATION_REPORT.md), [M2_OFFLINE_VERIFICATION.json](../evidence/data23_v2_1/M2_OFFLINE_VERIFICATION.json), [M3_DB_GOLD_RECONCILIATION.json](../evidence/data23_v2_1/M3_DB_GOLD_RECONCILIATION.json), [M4_ENDPOINTS_ALIGNMENT.json](../evidence/data23_v2_1/M4_ENDPOINTS_ALIGNMENT.json), [browser_results.json](../evidence/data23_v2_1/browser/browser_results.json) + ảnh chụp, `docs/DECISIONS.md`, `docs/PROJECT_STATUS.md`, `docs/orchestration/{CURRENT_STATE,TASK_BOARD,PROGRESS_SUMMARY}.md`.

## 3. Kiểm thử sau sửa cuối & bảo toàn

- `.\scripts\check.ps1 -EnvFile .env.auth.local`: exit **`0`** — **199 pytest (0 failed, 0 skipped), 43 Web unit (0 failed), ESLint, TypeScript, `next build` 17/17 routes**.
- Playwright browser thật (`m5_isolated_harness.py` + `m5_isolated_browser.mjs`): **101/101 checks PASS** qua 9 route + `/login`, 4 roles, 3 viewport (`1440×900`, `768×1024`, `375×812`), preview/commit/duplicate/conflict, `SOURCE_MISMATCH`, outage/retry, smoke `http://127.0.0.1:3000/login`.
- Gemini live: **`2/2` lượt `200 OK`** sau lần sửa code cuối (trong hạn mức `<= 2`), không rò rỉ raw orders/path/secret.
- Bảo toàn: nguồn cũ `default_retail` (`1.800` đơn / `667.340.000 đ` / `120` sản phẩm `115/5` / `8.537` tồn / `snap_22a77a49e9631574ab88`), `admin`, 4 tệp gốc ở `Downloads` và `72/72` tệp snapshot M0 giữ nguyên SHA-256; không còn schema test tồn đọng.

## 4. Giới hạn

- Nguồn vẫn là `DEMO_SYNTHETIC_DATA` (giả định mô phỏng đồ án sinh viên, không đại diện thị trường thực tế).
- Dự báo `44.407.062 VND` chỉ là tổng doanh thu 7 ngày toàn chuỗi; `Moving Average` có MAE Test thấp hơn nhẹ (`793.140 đ` vs Ridge `829.813 đ`) nhưng giữ `Ridge` theo kết quả chọn trên Validation.
- Không tự gán `USER_APPROVED`, chưa commit/push/deploy; người dùng đăng nhập `http://127.0.0.1:3000/login` bằng tài khoản `admin` đang dùng để xem trực tiếp.
