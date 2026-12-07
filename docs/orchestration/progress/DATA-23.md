# DATA-23 — Tiến độ thực thi

- **Ngày:** 2026-11-24 (Asia/Saigon)
- **Tác giả:** Coding agent đơn lẻ (M0–M6)
- **Mục tiêu:** Hiệu chỉnh bộ dữ liệu đồ án thành `v2.1`, tái tạo & kiểm chứng độc lập, nhập vào namespace riêng `student_retail_v2_1`, huấn luyện và kích hoạt dự báo mới, chuyển cấu hình nguồn local và nghiệm thu trên `http://127.0.0.1:3000`.

## M0 — Khảo sát và chốt cách cô lập (`DONE`)

- Đã đọc `AGENTS.md`, `SOURCE_OF_TRUTH.md`, `PROJECT_STATUS.md`, handover `FORECAST-19`, `LOCAL-SETUP-20261124`, `evidence/data22_review/{REVIEW.md,INDEPENDENT_REVIEW.json}`.
- **Hiện trạng Git:** Repo ở nhánh `main`, chưa có commit (`HEAD UNBORN`), giữ nguyên cây thay đổi hiện có, không reset/overwrite.
- **Hiện trạng cổng & runtime:**
  - Web `http://127.0.0.1:3000` (PID `28876`, Next.js `next/dist/server/lib/start-server.js`).
  - API `http://127.0.0.1:8000` (PID `29216`, `uvicorn app.main:app --reload`).
  - PostgreSQL `:5433` (PID `6840`), Gateway `:20128` (PID `18804`).
  - `.env.auth.local`: `GEMINI_GENERATION_ENABLED=true`, `GEMINI_MODEL='gemini/gemini-3.5-flash-lite'`, chưa khai báo override namespace/storage (dùng mặc định `default_retail`, `data/lake`, `data/metadata`, `data/quality`, `data/models`).
- **Hiện trạng DB app (`retail_decision_ai`) & bảo toàn dữ liệu trước M0:**
  - `auth_users`: `1` tài khoản `admin` (role `admin`, `is_active=True`).
  - `products` (`default_retail`): `115 ACTIVE`, `5 INACTIVE` (`120` tổng).
  - `inventory_items` (`default_retail`): `120` bản ghi, tổng `8.537` đơn vị; `inventory_location_stocks`: `360` dòng, tổng `8.537`.
  - `sales_orders` (`default_retail`, `DEMO_SYNTHETIC_DATA`): `1.800` đơn, `6.486` dòng `sales_order_items`, doanh thu `667.340.000 VND`.
  - `sales_import_jobs`: `3` job (`SUCCEEDED`, `GOLD_PUBLISHED`); `sales_publish_state`: `default_retail` -> `snap_22a77a49e9631574ab88` (`gold_20261123T071524846185Z_e6b47519`, version `2`).
  - `decision_alert_reviews`: `0` bản ghi.
  - Đã snapshot SHA-256 của `72/72` tệp trong `data/` tại `tmp/data23/m0_data_snapshot.json`.
- **Xác minh đầu vào v2 gốc:**
  - 4 tệp trong `C:\Users\vuduc\Downloads\` khớp SHA-256: `retail_student_pack_v2.zip` (`58c3d5cb54ca7119c129d79c497d3175467fb637f70cf3177e7f7b11f629b97a`), `generate_dataset.py` (`d03ad93d...`), `validation_report.json` (`6c415d16...`), `retail_student_pack_v2_external_verification.json` (`c2342fe3...`).
  - Thư mục `tmp/data22-review-58c3d5cb54ca/retail_student_pack_v2` còn nguyên vẹn với `94/94` tệp khớp `SHA256SUMS.txt`.
- **Sửa cô lập worker (bẫy namespace):**
  - Đã sửa `SalesImportWorker._claim_next_job` (`services/api/app/modules/sales/worker.py`) để lọc theo `SalesImportBatch.{source_namespace, source_profile, currency, data_classification}` tương ứng với `resolve_sales_source_profile(settings, None)`, dùng `with_for_update(of=SalesImportJob, skip_locked=True)`.
  - Đã bổ sung regression `test_worker_claims_only_matching_namespace_classification_and_recovers_expired_lease` trong `services/api/tests/sales/test_sales_worker_resilience.py`.
- **Kế hoạch cô lập nguồn mới:**
  - Namespace mới: `student_retail_v2_1` (`DEMO_SYNTHETIC_DATA`, `VND`).
  - Storage riêng: `data/lake/student_retail_v2_1`, `data/metadata/student_retail_v2_1`, `data/quality/student_retail_v2_1`, `data/models/student_retail_v2_1`.
  - Mọi kiểm thử destructive/QA dùng schema test riêng (`TEST_DATABASE_URL`) và thư mục `tmp/`.

## M1 — Hiệu chỉnh bản sao generator thành v2.1 (`DONE`)

- Tạo script mới [generate_student_retail.py](file:///d:/luufilecode/DoAnTotNghiep/scripts/datasets/generate_student_retail.py) (stdlib Python 3.11+, không sửa bản gốc ở `Downloads`).
- Ghi nhận lineage nguồn gốc: `parent_dataset_id=DATA-GEN-22`, `parent_version=2.0.0`, `parent_zip_sha256=58c3d5cb54ca7119c129d79c497d3175467fb637f70cf3177e7f7b11f629b97a`, `parent_generator_sha256=d03ad93d67f43277640768a0a4bda13cfe7d61d04e753a70347de48b3fca18c2`.
- **3 hiệu chỉnh đã thực hiện:**
  1. **Giá gắn với sản phẩm & quy cách:** Thay random theo khoảng rộng danh mục bằng `SKU_ANCHOR_RANGES` cho từng mặt hàng và `PACK_SIZE_PAIRS` + `TIER_ORDER_PAIRS` (chiết khấu theo quy mô hợp lý, đồng bộ lịch sử giá và kiểm tra bất biến qua mọi kỳ giá). Nêu rõ trong `business_assumptions.md` đây là giả định mô phỏng nội bộ, không phải khảo sát giá thị trường.
  2. **Kiểm soát so tháng thiếu ngày:** Thêm `observed_days`, `calendar_days`, `coverage_ratio`, `is_complete` vào `expected_results.json` và `dataset_profile.json`; giữ nguyên doanh thu thực đo của `2024-11` (7/30 ngày) và `2026-11` (23/30 ngày) nhưng loại khỏi tính tăng trưởng MoM chuẩn (22 cặp tháng đủ ngày, tăng trưởng từ `-14.26%` đến `+13.935%`, trung vị `+0.132%`).
  3. **Phủ cảnh báo tồn bằng kịch bản cô lập (`scenarios/inventory_alerts/`):** 5 SKU có đối chiếu `opening_inventory.csv` + `inventory_movements.csv` -> `inventory_snapshot.csv` + `sales_scenario.csv` phủ `OUT_OF_STOCK_WITH_DEMAND` (`SCEN-INV-001`), `SLOW_MOVING_HIGH_STOCK` (`SCEN-INV-002`), hết tại 1 điểm `Cửa hàng An Bình` nhưng toàn chuỗi còn 28 (`SCEN-INV-003`), thiếu `reorder_point` (`SCEN-INV-004` -> `MISSING_PRODUCT_DATA`) và đối chứng `HEALTHY` (`SCEN-INV-005`).

## M2 — Tái tạo và kiểm chứng độc lập (`DONE`)

- Chạy độc lập 3 lần với `--seed 42` (`tmp/data23/repro_a/retail_student_pack_v2_1`, `tmp/data23/repro_b/retail_student_pack_v2_1`, và bộ lưu chính thức tại `data/sources/retail_student_pack_v2_1`):
  - **101/101** tệp trùng khớp byte-for-byte; `zip_sha256` giống hệt ở cả 3 lần: `40a4c19ceda603f66101c4134417bc942c218d57f2b40216eee9bb9acc7543e2`.
- **Số liệu thực đo từ CSV v2.1 (`expected_results.json`):**
  - 730 ngày liên tục `2024-11-24..2026-11-23`; **27** sales parts (mỗi phần `< 1 MiB` và `<= 5.000` dòng, không chia đôi/trùng đơn).
  - **41.136** đơn hàng, **126.465** dòng bán, **181.756** đơn vị bán, doanh thu **4.618.756.400 VND**.
  - **120** sản phẩm (`114` active / `6` inactive), **360** dòng tồn, tổng tồn cuối **4.039** đơn vị; ledger **126.522** bút toán cân bằng, không âm.
- **Kiểm parser thật & DB cô lập:**
  - `tmp/data23/m2_verify.py` (kết quả lưu tại `docs/orchestration/evidence/data23_v2_1/M2_OFFLINE_VERIFICATION.json`): parser thật chấp nhận Products, Inventory và 27/27 sales parts khớp từng con số; 15 nhóm QA fixtures hoạt động đúng contract (`sales_duplicate` bỏ qua 30 đơn, `sales_conflict` chặn 20 xung đột, `mixed_conflict_atomic` chặn toàn file, `zero_price` cảnh báo hợp lệ, size/row limits/inventory lỗi bị từ chối).
  - `pytest -q services/api/tests/sales/test_student_pack_v2_1_isolated.py`: **2 passed** — xác minh trên schema test PostgreSQL riêng: import `sales_part_001` + `sales_duplicate` không tăng doanh thu, `mixed_conflict_atomic` không ghi một phần, và nhập kịch bản `scenarios/inventory_alerts/` kích hoạt đúng 4 loại cảnh báo qua `build_recommendations_overview`.

## M3 — Nhập vào DB app với nguồn riêng (`DONE`)

- Tạo script batch tái sử dụng luồng service/worker hiện có [import_pack_to_namespace.py](file:///d:/luufilecode/DoAnTotNghiep/scripts/datasets/import_pack_to_namespace.py) (actor `admin`, qua `preview` -> `commit` -> `SalesImportWorker.run_once`, không bỏ qua validation/audit, không đụng nguồn cũ).
- **Số file đã xử lý / tổng số file:** **`29 / 29`** (`products_master.csv` -> `inventory_snapshot.csv` -> `sales/sales_part_001.csv`..`sales_part_027.csv`, checkpoint lưu tại `tmp/data23/m3_import_checkpoint.json`).
- **Đối chiếu DB & Gold của namespace `student_retail_v2_1` (`M3_DB_GOLD_RECONCILIATION.json`):**
  - `sales_orders`: **41.136** đơn, **181.756** đơn vị, **4.618.756.400 VND** (`DEMO_SYNTHETIC_DATA`); `sales_order_items`: **126.465** dòng.
  - `products`: **114** `ACTIVE`, **6** `INACTIVE` (tổng 120); `inventory_items` & `inventory_location_stocks`: tổng **4.039** (`Cửa hàng An Bình = 873`, `Cửa hàng Bình Minh = 855`, `Kho trung tâm = 2.311`, chốt `2026-11-23`).
  - `sales_import_jobs`: `27` job `SUCCEEDED` (`GOLD_PUBLISHED`); Gold snapshot `snap_ace19adddebb442dca41` (`gold_20261123T203819603477Z_43ea0e64`, `data_fingerprint = 2e9c05e9840295041c1868b92bebc8534c4729d6fbdcd7d4169f7d36ee0cd486`), `730/730` ngày khớp từng ngày với `expected_results.json`.
- **Bảo toàn nguồn cũ:** `default_retail` giữ nguyên `1.800` đơn (`667.340.000 VND`), `120` sản phẩm (`115/5`), `8.537` tồn, `snap_22a77a49e9631574ab88`; `1` `admin`; **72/72** tệp trong snapshot M0 giữ nguyên SHA-256.

## M4 — Dự báo, AI và chuyển nguồn local (`DONE`)

- Huấn luyện ngoài HTTP từ snapshot Gold `snap_ace19adddebb442dca41` (`student_retail_v2_1`) với `missing_day_policy=reject` (730/730 ngày liên tục, không dùng zero-fill) vào kho riêng `data/models/student_retail_v2_1/`.
- Run kích hoạt: `model_ridge_20261123_203921_168508_afaa92` (`Ridge Regression`, `target-aware-h7-v1`, chọn trên Validation với `MAE val = 1.150.357,62 đ`).
  - Holdout Test: Ridge `MAE = 829.812,96 đ`, `RMSE = 1.102.987,94 đ`, `WAPE = 12,04%` (`+20,46%` vs Naive); Moving Average `MAE = 793.139,94 đ`, `WAPE = 11,50%`; Seasonal Naive `WAPE = 13,69%`; HistGradientBoosting `WAPE = 13,94%`; Naive `WAPE = 15,13%`. Không chọn lại theo Test.
  - Tổng dự báo 7 ngày (`2026-11-24..2026-11-30`): **`44.407.062 VND`**, `interval_status = CALIBRATED` (`85,71%` empirical coverage ở mức danh nghĩa 80%).
- Cập nhật các trường nguồn/đường dẫn trong `.env.auth.local` (`SALES_DEFAULT_NAMESPACE=student_retail_v2_1`, `SALES_DEFAULT_CLASSIFICATION=DEMO_SYNTHETIC_DATA`, `LAKEHOUSE_DIR`, `METADATA_DIR`, `QUALITY_DIR`, `FORECAST_MODELS_DIR`, `ANALYTICS_SOURCE_MODE=gold`), giữ nguyên mọi secret/password/Gemini config.
- Khởi chạy lại canonical `http://127.0.0.1:3000` và `127.0.0.1:8000`; kiểm chứng đồng bộ tất cả endpoint (`M4_ENDPOINTS_ALIGNMENT.json`) khớp 100%.

## M5 — Nghiệm thu sau sửa cuối (`DONE`)

- Sửa `services/api/tests/conftest.py` (`isolate_default_model_directory` xóa `FORECAST_MODELS_DIR` trong test unit để không bị env local ghi đè).
- Chạy `.\scripts\check.ps1 -EnvFile .env.auth.local` sau sửa cuối: exit **`0`** — **199 pytest (0 failed, 0 skipped), 43 Web unit (0 failed), 0 lỗi ESLint/TypeScript, `next build` 17/17 routes**.
- Chạy kiểm thử trình duyệt thật (`m5_isolated_harness.py` + `m5_isolated_browser.mjs`) qua 9 màn hình chính + `/login`, 4 vai trò (`admin`, `manager`, `analyst`, `viewer`), 3 viewport (`1440×900`, `768×1024`, `375×812`), preview/commit + worker publish + duplicate + conflict trên `/sales`, `SOURCE_MISMATCH`, missing model, outage/retry, loading skeleton, plain Vietnamese, keyboard focus, canonical `http://127.0.0.1:3000/login` smoke & `401` guard: **101/101 checks PASS** (`0` console/page/5xx normal errors, `0` overflow).
- Live Gemini (`gemini/gemini-3.5-flash-lite` qua local gateway): đã kiểm chứng **`2/2` lượt `200 OK`** sau lần sửa code cuối (trong hạn mức `<= 2`), câu trả lời khớp `4.618.756.400 VND` & `44.407.062 VND`, không rò rỉ raw orders/path/secret (`assistant_live_1440.png`).
- Kiểm tra bảo toàn cuối cùng (`m3_reconcile.py`): DB `default_retail` nguyên vẹn (`1.800` đơn / `667.340.000 VND`), `student_retail_v2_1` chính xác (`41.136` đơn / `4.618.756.400 VND`), `1` `admin` không đổi, `72/72` tệp gốc trong `data/` giữ nguyên SHA-256, schema test đã dọn sạch, `http://127.0.0.1:3000` và `:8000` hoạt động bình thường.

## M6 — Bàn giao (`DONE`)

- Hoàn tất cập nhật `DATA-23` progress, handover, `DATA_23_RESULTS.json`, báo cáo kiểm dữ liệu v2.1, báo cáo đánh giá ML, ảnh browser (`docs/orchestration/evidence/data23_v2_1/browser/`), `DECISIONS.md` (ADR-020), `PROJECT_STATUS.md`, `CURRENT_STATE.md`, `TASK_BOARD.md`, `PROGRESS_SUMMARY.md`.
- Trạng thái bàn giao: **`READY_FOR_REVIEW`** (chưa gán `USER_APPROVED`, không commit/push/deploy).



