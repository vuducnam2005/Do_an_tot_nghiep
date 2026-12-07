# Bàn giao `ANOMALY-49` — Phát hiện bất thường có đánh giá

- **Bước kế hoạch v4:** `18/45` (`Đợt D — Predictive AI & MLOps`)
- **Trạng thái:** `READY_FOR_REVIEW` *(chưa `USER_APPROVED`, chưa `git commit` / `git push`)*
- **Ngày hoàn tất:** `2026-11-25`
- **Phụ thuộc đã kiểm chứng:** `11 QUALITY-42`, `12 ANALYTICS-32`, `17 MODEL-48`
- **Danh mục tính năng đáp ứng (`PROMPT_BACKLOG_V4.json`):** `F4-08`, `F5-10`, `F18-01`, `F18-02`, `F18-03`, `F18-04`, `F18-05` + tích hợp khối `D13` và đánh dấu cảnh báo trên biểu đồ xu hướng `D06` tại `/dashboard`

---

## 1. Tóm tắt kiến trúc & kết quả thực tế

1. **Bộ máy phát hiện bất thường nhân quả đa tầng & Giao thức đánh giá tái lập (`causal-anomaly-eval-v1`):**
   - Triển khai module `services/api/app/modules/anomalies/` phục vụ phát hiện bất thường trên **4 phạm vi (`overall | category | product | location`) × 3 chỉ số (`revenue | order_count | quantity`)**.
   - **Không rò rỉ tương lai (`Zero Future Leakage`):** Mọi kỳ vọng mùa vụ cùng thứ $\hat{y}_t$, trung vị trượt 28 ngày mở cửa và độ lệch bền vững $\hat{\sigma}_{\text{rob}}(t) = 1,4826 \times \text{MAD}$ tại ngày $t$ chỉ đọc các ngày mở cửa trước ngày $t$ (`< t`), tuyệt đối không dùng cửa sổ trượt hai phía.
   - **Đối sánh phương pháp cơ sở, Điểm gãy xu hướng & Học máy đa biến (`F18-01..03`):**
     - `seasonal_mad_baseline` (mốc đối chứng mùa vụ trung vị + MAD nhân quả)
     - `cusum_regime_shift` (bộ tích lũy điểm gãy hai phía Tabular CUSUM bắt trượt nền nhiều ngày)
     - `iforest_multivariate_ml` (học máy đa biến Scikit-learn `IsolationForest` + hồi quy `Ridge` nhân quả chỉ `fit` trên tập `Train`, phát hiện lệch pha chéo doanh thu – đơn hàng – sản lượng / đơn giá)
     - `hybrid_calibrated_champion` (tổ hợp đa tầng hiệu chuẩn ngưỡng tự động).
   - **Chọn ngưỡng chỉ trên tập hiệu chuẩn (`Validation-only Threshold Selection`):** Chia chuỗi ngày mở cửa nghiêm ngặt theo thời gian `Warmup` $\to$ `Train` $\to$ `Validation` (chọn ngưỡng $\tau^*$ tối ưu $F_1$ dưới trần tỷ lệ báo nhầm mục tiêu) $\to$ `Holdout Test` (đóng băng $\tau^*$, đo độc lập `precision`, `recall`, `f1`, `false_alert_rate`, `detection_delay_days`, `outage_false_drop_rate`), ghi tệp tham chiếu `detector_reference.json` kèm SHA-256 tại `<models_dir>[/<namespace>]/anomalies/runs/<detector_run_id>/`, giữ nguyên 100% `active_model.json` và `active_scoped_suite.json`.
2. **Cổng cách ly sự cố đường ống dữ liệu, thiếu ngày quan sát & lịch nghỉ (`Acceptance Gate`):**
   - Trích xuất trực tiếp trục ngày quan sát gốc từ Parquet trước khi điền `0`:
     - Ngày thiếu bản ghi quan sát gốc không thuộc lịch nghỉ (`MISSING_OBSERVATION_DAY`) và ngày đóng cửa/nghỉ lễ trong `OrgBusinessCalendarDay` (`CLOSED`/`HOLIDAY`) được tách riêng (`suppressed_missing_days_count`, `suppressed_calendar_closed_days_count`), **tuyệt đối không điền `0` để báo nhầm là sụt giảm doanh thu thực tế** (`outage_false_drop_rate = 0,0%`).
     - Liên thông trực tiếp `QUALITY-42` (`get_quality_overview`: `quality_gate_passed`, `halted_batch_alert`, `contract_evaluations`) và `SourceSyncRun`: khi phát hiện lô nạp dừng giữa chừng, lệch hợp đồng hoặc lượt đồng bộ gần nhất thất bại (`OUTAGE_OR_HALTED`), hệ thống tự động kích hoạt khóa chặn cảnh báo sụt giảm ở đuôi kỳ (`suppressed_pipeline_drop_count`).
3. **Gom nhóm sự kiện, Ngữ cảnh tác động, Rào chắn chống quy kết & Vòng phản hồi bền vững (`F5-10`, `F18-04`, `F18-05`):**
   - Gom nhóm các ngày biến động liên tiếp cùng chiều thành sự kiện (`anomaly_events` `aevt_...`) kèm mức ưu tiên (`HIGH | MEDIUM | LOW`), chênh lệch ước tính tại ngày cao điểm và lũy kế cả đợt, chuỗi đối chiếu vùng kỳ vọng bình thường, bằng chứng đa biến và gợi ý kiểm tra vận hành.
   - Áp dụng rào chắn ngôn ngữ nghiêm ngặt: trình bày bất thường là độ lệch thống kê hỗ trợ ưu tiên rà soát vận hành, **tuyệt đối không quy kết gian lận (`fraud`) hay kết luận nguyên nhân nhân quả tuyệt đối**.
   - Lưu nhãn phản hồi người dùng (`anomaly_feedback_labels` `afbk_...`: `CONFIRMED_ANOMALY | KNOWN_BUSINESS_EVENT | FALSE_ALARM | DATA_QUALITY_ISSUE`) neo theo khóa bền vững `episode_fingerprint` để phản hồi không bị mất khi quét hoặc hiệu chuẩn lại chính sách, cập nhật tức thì thống kê tỷ lệ báo nhầm thực tế và tự động ẩn điểm `FALSE_ALARM` khỏi đánh dấu trên biểu đồ xu hướng.
4. **PostgreSQL `20261125_0018`, Phân quyền RBAC, Cô lập `ORG-45` & Giao diện `/anomalies` + `/dashboard` (`D13`, `D06`):**
   - Migration `20261125_0018` tạo 4 bảng (`anomaly_calibration_policies`, `anomaly_detector_runs` đồng bộ bằng `pg_advisory_xact_lock`, `anomaly_events`, `anomaly_feedback_labels`); mở 6 endpoint `/api/v1/anomalies/{overview,events/{id},events/{id}/feedback,evaluation,runs/scan,policy}` với quyền `anomalies:view`, `anomalies:feedback`, `anomalies:manage` và cô lập chi nhánh `ORG-45` (`403 LOCATION_ACCESS_DENIED` khi tài khoản `SCOPED` truy cập ngoài chi nhánh được gán).
   - Bổ sung mục **Phát hiện bất thường** (`/anomalies`) trên thanh điều hướng bên với 2 phân mục tiếng Việt đời thường (`Sự kiện & Gợi ý kiểm tra`, `Đánh giá độ tin cậy & Phiên bản`), mở khối tùy biến **`D13` (`anomaly_summary` — "Bất thường & sự kiện nổi bật")** trên `/dashboard` (danh mục tăng từ `11` lên `12` khối thật, hỗ trợ chụp bản chia sẻ có phân quyền) và gắn điểm đánh dấu + cảnh báo trực tiếp trên **`RevenueTrendChart` (`D06`)**.

---

## 2. Danh sách tệp đã tạo mới / chỉnh sửa

- **Backend & Database:**
  - `services/api/migrations/versions/20261125_0018_create_anomaly_detection_tables.py` *(mới)*
  - `services/api/migrations/env.py`
  - `services/api/app/modules/anomalies/__init__.py` *(mới)*
  - `services/api/app/modules/anomalies/models.py` *(mới)*
  - `services/api/app/modules/anomalies/schemas.py` *(mới)*
  - `services/api/app/modules/anomalies/engine.py` *(mới)*
  - `services/api/app/modules/anomalies/service.py` *(mới)*
  - `services/api/app/modules/anomalies/router.py` *(mới)*
  - `services/api/app/main.py`
  - `services/api/app/modules/auth/schemas.py`
  - `services/api/app/core/errors.py`
  - `services/api/app/modules/analytics/dashboard_schemas.py`
  - `services/api/app/modules/analytics/dashboard_service.py`
  - `services/api/tests/anomalies/__init__.py` *(mới)*
  - `services/api/tests/anomalies/test_anomaly_49_engine_and_postgres.py` *(mới)*
  - `services/api/tests/analytics/test_dash_47_unit.py`
  - `services/api/tests/analytics/test_dash_47_postgres.py`
  - `services/api/tests/ml/test_model_48_registry_monitoring.py`
  - `services/api/tests/auth/test_auth_contract_and_guards.py`
- **Frontend Web App (`apps/web`):**
  - `apps/web/src/types/anomalies.ts` *(mới)*
  - `apps/web/src/components/anomalies/anomaly-helpers.ts` *(mới)*
  - `apps/web/src/components/anomalies/anomalies-view.tsx` *(mới)*
  - `apps/web/src/app/anomalies/layout.tsx` *(mới)*
  - `apps/web/src/app/anomalies/page.tsx` *(mới)*
  - `apps/web/src/lib/auth/bff.ts`
  - `apps/web/src/lib/auth/redirect.ts`
  - `apps/web/src/lib/api/client.ts`
  - `apps/web/src/components/layout/nav-items.ts`
  - `apps/web/src/types/dashboard-builder.ts`
  - `apps/web/src/components/dashboard/dashboard-helpers.ts`
  - `apps/web/src/components/dashboard/dashboard-side-widgets.tsx`
  - `apps/web/src/components/dashboard/dashboard-snapshot-modal.tsx`
  - `apps/web/src/components/dashboard/revenue-trend-chart.tsx`
  - `apps/web/src/components/dashboard/dashboard-view.tsx`
  - `apps/web/src/app/dashboard/page.tsx`
  - `apps/web/package.json`
  - `apps/web/tests/unit/anomaly-helpers.test.mjs` *(mới)*
  - `apps/web/tests/unit/auth-bff.test.mjs`
  - `apps/web/tests/unit/dashboard-helpers.test.mjs`
  - `apps/web/tests/unit/plain-language.test.mjs`
- **Hồ sơ kiến trúc, tiến độ & bằng chứng:**
  - `docs/DECISIONS.md` (`ADR-028`)
  - `docs/orchestration/progress/ANOMALY-49.md`
  - `docs/orchestration/handovers/ANOMALY-49.md`
  - `docs/orchestration/evidence/ANOMALY-49_RESULTS.json`
  - `docs/orchestration/evidence/anomaly_49/` (`11` ảnh chụp màn hình + `browser_qa_report.json`)
  - `docs/PROJECT_STATUS.md`, `docs/orchestration/TASK_BOARD.md`, `docs/orchestration/PROGRESS_SUMMARY.md`, `docs/orchestration/PROMPT_CATALOG_V4.md`, `docs/orchestration/PROMPT_BACKLOG_V4.json`

---

## 3. Kết quả kiểm chứng sau lần sửa cuối cùng

- **Full Gate (`.\scripts\check.ps1 -EnvFile .env.auth.local`):** **PASS (`exit 0`)**
  - Backend `pytest`: **`285/285` PASSED** (`0` failed, `0` skipped)
  - Web unit (`node --test`): **`71/71` PASSED** (`0` failed, `0` skipped)
  - ESLint: **`0` errors, `0` warnings**
  - TypeScript (`tsc --noEmit`): **`0` errors**
  - Next.js 16.4.6 production build: **`23/23` routes** (bổ sung `/anomalies`)
- **Real-Browser Playwright E2E QA (`docs/orchestration/evidence/anomaly_49/browser_qa_report.json`):** **`14/14` checks PASSED**
  - Xác minh điều hướng thanh bên tới `/anomalies`, cách ly ngày thiếu dữ liệu & ngày nghỉ lễ, biểu đồ vùng kỳ vọng, gửi nhãn phản hồi `Đúng bất thường vận hành` & `Báo động nhầm`, bảng đối sánh 4 phương pháp & hiệu chuẩn lại chính sách độ nhạy, kích hoạt khóa chặn cảnh báo sụt giảm khi mô phỏng lỗi đồng bộ nguồn, kết nối khối `D13` & đánh dấu xu hướng `D06` trên `/dashboard`, RBAC `viewer` (`403`) và cô lập chi nhánh `SCOPED` (`403` ngoài phạm vi).
  - Đạt `0px` tràn ngang qua toàn bộ khung hình `1920×1080`, `1440×900`, `1280×800`, `768×1024`, `375×812`, `720×450` (zoom 200%), `0` từ cấm / quy kết gian lận / nhân quả và `0` lỗi console/page/HTTP 5xx.
- **Bảo toàn Runtime & Dữ liệu chuẩn:**
  - Canonical FastAPI `http://127.0.0.1:8000` (`/health`, `/openapi.json`: `149` paths / `166` operations) và Next.js `http://127.0.0.1:3000` (`/login`) trả `200 OK`.
  - PostgreSQL `retail_decision_ai` ở revision `20261125_0018`, nguyên vẹn `41.136` đơn `student_retail_v2_1`, `1` `admin` hoạt động, đồng bộ phiên bộ dò `arun_20261125_055436_920040_6914b1` (`49` sự kiện, `outage_false_drop_rate = 0,0%`), `0` schema tạm còn sót trên `retail_decision_ai_test`.
  - Nguyên vẹn 100% con trỏ `suite_20261125_015345_081834_325dda` và `4/4` mã băm SHA-256 baseline.

---

## 4. Giới hạn hiện tại & Bước tiếp theo đề xuất

- **Giới hạn hiện tại:** Biểu tượng chuông thông báo trên thanh tiêu đề (`D01`), hộp thư cảnh báo tập trung, tạm ẩn theo thời hạn (`snooze`) và giao việc có người phụ trách chưa thuộc phạm vi `ANOMALY-49` và sẽ được triển khai ở bước kế tiếp.
- **Bước tiếp theo đề xuất trong lộ trình v4:** **Prompt 19 — `ALERTS-36`: Cảnh báo, thông báo và giao việc** (`docs/orchestration/prompts/v4/19-ALERTS-36-inbox-and-tasks.md`).
