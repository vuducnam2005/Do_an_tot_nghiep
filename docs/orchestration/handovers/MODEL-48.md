# Bàn giao `MODEL-48` — Quản lý mô hình, promote/rollback và theo dõi sai số

- **Bước kế hoạch v4:** `17/45` (`Đợt D — Predictive AI & MLOps`)
- **Trạng thái:** `READY_FOR_REVIEW` *(chưa `USER_APPROVED`, chưa `git commit` / `git push`)*
- **Ngày hoàn tất:** `2026-11-25`
- **Phụ thuộc đã kiểm chứng:** `09 JOBS-58`, `15 FORECAST-33A`, `16 FORECAST-33B`
- **Danh mục tính năng đáp ứng (`PROMPT_BACKLOG_V4.json`):** `F10-09`, `F17-06`, `F17-09`, `F17-13`, `F27-01`, `F27-02`, `F27-03`, `F27-04` + tích hợp `D05`, `D12`, `D17` trên `/dashboard`

---

## 1. Tóm tắt kiến trúc & kết quả thực tế

1. **PostgreSQL Model Registry, Sổ dự báo theo thời điểm phát hành & Nhật ký kiểm toán (`20261125_0017`):**
   - Bổ sung 4 bảng PostgreSQL (`services/api/app/ml/registry_models.py`, migration `20261125_0017_create_ml_registry_and_monitoring.py`):
     - `ml_suite_runs` (`mrun_...`): quản lý vòng đời phiên dự báo (`CANDIDATE | ACTIVE_CHAMPION | SUPERSEDED | ROLLED_BACK | REJECTED` với partial unique index `uq_ml_suite_runs_single_active_champion`), trạng thái xét duyệt (`PENDING_REVIEW | APPROVED | REJECTED | AUTO_INITIAL`), thông tin nguồn gốc (`snapshot_id`, `gold_run_id`, `data_fingerprint`, `manifest_sha256`), thống kê sai số tóm tắt và người tạo/người duyệt.
     - `ml_historical_forecasts` (`fiss_...`): lưu trữ các kỳ dự báo đã phát hành neo cứng theo `cutoff_date` và `issued_at` cho từng `(suite_run_id, slot_key)` (trên nguồn chuẩn `student_retail_v2_1` đã đồng bộ `1.102` bản ghi lịch sử từ `suite_20261125_015345_081834_325dda` và `suite_20261124_233409_938036_e35a21`).
     - `ml_registry_events` (`mevt_...`): nhật ký kiểm toán bất biến cho mọi thao tác tạo ứng viên, phê duyệt kích hoạt, từ chối, khôi phục phiên trước và cập nhật ngưỡng/lịch huấn luyện.
     - `ml_monitoring_policies` (`mpol_...`): cấu hình ngưỡng suy giảm sai số, độ chệch hệ thống, số ngày mẫu thực tế tối thiểu (`min_live_sample_days = 7`, ràng buộc `>= 5`) và khóa bắt buộc xét duyệt thủ công đối với lịch huấn luyện tự động.
2. **Cổng chống tự động kích hoạt ứng viên & chống chọn mô hình sau khi nhìn tập kiểm tra (`Fair Protocol & Human Approval Gate`):**
   - Mở rộng `run_scoped_forecast_suite(..., activate_immediately: bool = True)` và `PlatformJobWorker` (`ML_FORECAST_RETRAIN`) để mọi lượt chạy theo lịch (`SCHEDULED`) hoặc có `stage_as_candidate=True` chỉ tạo phiên bất biến `CANDIDATE` (`PENDING_REVIEW`) mà **tuyệt đối không tự động ghi đè `active_scoped_suite.json`**.
   - `GET /api/v1/forecast/registry/compare` và `POST /api/v1/forecast/registry/runs/{suite_run_id}/promote` xét duyệt công bằng trên sai số kiểm chứng lùi đa cửa sổ (`Validation CV`) cùng đơn vị/kỳ hạn/phiên chụp; trả `409 FAIR_PROTOCOL_CV_REGRESSION` khi ứng viên suy giảm trên CV (kể cả khi `holdout_wape` ngẫu nhiên thấp hơn) trừ khi quản trị viên xác nhận ghi đè có lý do lưu kiểm toán.
3. **Phê duyệt & Khôi phục nguyên tử (`Atomic Promote & Rollback`):**
   - Cả `promote` và `POST /api/v1/forecast/registry/rollback` đều kiểm tra khớp nguồn dữ liệu hiện hành (`409 SOURCE_MISMATCH` nếu khác `data_fingerprint`), xác minh sâu mã băm SHA-256 của `suite_manifest.json` và toàn bộ tệp thành phần (`409 ARTIFACT_CHECKSUM_MISMATCH` ngay cả khi sửa 1 byte), hoán đổi con trỏ nguyên tử có khôi phục ngược nếu lỗi DB, bảo toàn nguyên vẹn toàn bộ thư mục phiên lịch sử và ghi nhận `ml_registry_events`.
4. **Giám sát sai số thực tế sau ngày chốt, Phân tách 4 trạng thái & Độ nhạy chất lượng dữ liệu (`F10-09`):**
   - `GET /api/v1/forecast/monitoring` và `GET /api/v1/forecast/historical` chỉ đối chiếu số thực tế với bản dự báo phát hành trước ngày mục tiêu (`cutoff_date < target_date <= snapshot_max_date`).
   - Tách rạch ròi 4 trạng thái nguyên nhân: `DATA_FRESHNESS_STALE` (độ mới nguồn vi phạm SLA hoặc đợt nhập bị cổng `QUALITY-42` chặn), `SOURCE_CHANGED` (nguồn/ánh xạ đổi khi chưa đủ ngày mẫu), `AWAITING_ACTUALS` (`< min_live_sample_days = 7` ngày sau ngày chốt), và `MODEL_DEGRADATION` / `BIAS_DRIFT` vs `HEALTHY` (`>= 7` ngày thực tế).
   - Báo cáo `dq_sensitivity` (`F10-09`) cung cấp phân tầng sai số thực nghiệm theo mật độ chuỗi (trên `student_retail_v2_1`: `dense_clean` `396` chuỗi có trung vị CV WAPE `48,07%`, `intermittent_gaps` `585` chuỗi `98,22%`, `sparse_low_density` `81` chuỗi `146,75%`) cùng 4 kịch bản nhiễu ngoài mẫu có kiểm soát chỉ đọc (thiếu ngày chốt không gắn lịch nghỉ làm WAPE tổng doanh thu `H=7` tăng từ `11,83%` lên `19,43%`, tương đương `+7,60` điểm %).
5. **Phân quyền RBAC, Cô lập `ORG-45` & Giao diện tiếng Việt đời thường (`/forecasting` & `/dashboard`):**
   - Bổ sung `forecasting:manage` (`admin|manager`); các thao tác quản trị toàn chuỗi yêu cầu đồng thời `forecasting:manage` + `ALL_LOCATIONS` (`403 LOCATION_ACCESS_DENIED` với `SCOPED`), trong khi tài khoản `SCOPED` xem được giám sát sai số đúng chi nhánh được cấp.
   - Nâng cấp `/forecasting` thành 4 phân mục đồng bộ URL (`?view=forecast | registry | monitoring | schedules`) không chứa từ cấm kỹ thuật/demo và không bao giờ tính `100 - WAPE` làm độ chính xác; nối trực tiếp trạng thái giám sát, độ mới ngày chốt, số ứng viên chờ duyệt và lịch huấn luyện dự báo vào `D05`, `D12`, `D17` trên `/dashboard`.

---

## 2. Danh sách tệp đã tạo mới / chỉnh sửa

- **Backend & Database:**
  - `services/api/migrations/versions/20261125_0017_create_ml_registry_and_monitoring.py` *(mới)*
  - `services/api/migrations/env.py`
  - `services/api/app/ml/registry_models.py` *(mới)*
  - `services/api/app/ml/registry_schemas.py` *(mới)*
  - `services/api/app/ml/registry_service.py` *(mới)*
  - `services/api/app/ml/scoped.py`
  - `services/api/app/ml/scoped_schemas.py`
  - `services/api/app/ml/router.py`
  - `services/api/app/modules/jobs/worker.py`
  - `services/api/app/modules/auth/schemas.py`
  - `services/api/app/core/errors.py`
  - `services/api/tests/ml/test_model_48_registry_monitoring.py` *(mới)*
  - `services/api/tests/auth/test_auth_contract_and_guards.py`
- **Frontend Web App (`apps/web`):**
  - `apps/web/src/lib/auth/bff.ts`
  - `apps/web/src/types/forecasting.ts`
  - `apps/web/src/lib/api/client.ts`
  - `apps/web/src/components/forecasting/forecast-helpers.ts`
  - `apps/web/src/components/forecasting/forecast-governance-panels.tsx` *(mới)*
  - `apps/web/src/components/forecasting/forecasting-view.tsx`
  - `apps/web/src/app/forecasting/page.tsx`
  - `apps/web/src/components/dashboard/dashboard-helpers.ts`
  - `apps/web/src/components/dashboard/dashboard-side-widgets.tsx`
  - `apps/web/src/components/dashboard/source-sync-card.tsx`
  - `apps/web/src/components/dashboard/dashboard-view.tsx`
  - `apps/web/tests/unit/auth-bff.test.mjs`
  - `apps/web/tests/unit/forecast-helpers.test.mjs`
  - `apps/web/tests/unit/dashboard-helpers.test.mjs`
  - `apps/web/tests/unit/plain-language.test.mjs`
- **Hồ sơ kiến trúc, tiến độ & bằng chứng:**
  - `docs/DECISIONS.md` (`ADR-027`)
  - `docs/orchestration/progress/MODEL-48.md`
  - `docs/orchestration/handovers/MODEL-48.md`
  - `docs/orchestration/evidence/MODEL-48_RESULTS.json`
  - `docs/orchestration/evidence/model_48/` (`11` ảnh chụp màn hình + `browser_qa_report.json`)
  - `docs/PROJECT_STATUS.md`, `docs/orchestration/TASK_BOARD.md`, `docs/orchestration/PROGRESS_SUMMARY.md`, `docs/orchestration/PROMPT_CATALOG_V4.md`, `docs/orchestration/PROMPT_BACKLOG_V4.json`

---

## 3. Kết quả kiểm chứng sau lần sửa cuối cùng

- **Full Gate (`.\scripts\check.ps1 -EnvFile .env.auth.local`):** **PASS (`exit 0`)**
  - Backend `pytest`: **`282/282` PASSED** (`0` failed, `0` skipped)
  - Web unit (`node --test`): **`67/67` PASSED** (`0` failed, `0` skipped)
  - ESLint: **`0` errors, `0` warnings**
  - TypeScript (`tsc --noEmit`): **`0` errors**
  - Next.js 16.4.6 production build: **`22/22` routes**
- **Real-Browser Playwright E2E QA (`docs/orchestration/evidence/model_48/browser_qa_report.json`):** **`15/15` checks PASSED**
  - Đã kiểm chứng luồng xem sổ đăng ký, đối chiếu công bằng, phê duyệt kích hoạt thủ công, khôi phục nguyên tử về phiên trước kèm nhật ký kiểm toán, đối chiếu `7/7` ngày thực tế phát sinh sau ngày chốt + biểu đồ + 4 kịch bản độ nhạy chất lượng dữ liệu `F10-09` + sổ phát hành lịch sử, lưu lịch huấn luyện có duyệt & ngưỡng giám sát, liên thông `D05`/`D12`/`D17` trên `/dashboard`, RBAC `viewer` (`403`) và cô lập chi nhánh `SCOPED` (`403` ngoài phạm vi).
  - Đạt `0px` tràn ngang qua toàn bộ khung hình `1920×1080`, `1440×900`, `1280×800`, `768×1024`, `375×812`, `720×450` (zoom 200%), `0` từ cấm và `0` lỗi console/page/HTTP 5xx.
- **Bảo toàn Runtime & Dữ liệu chuẩn:**
  - Canonical FastAPI `http://127.0.0.1:8000` (`/health`, `/openapi.json`: `143` paths / `160` operations) và Next.js `http://127.0.0.1:3000` (`/login`) trả `200 OK`.
  - PostgreSQL `retail_decision_ai` ở revision `20261125_0017`, nguyên vẹn `41.136` đơn `student_retail_v2_1`, `1` `admin` hoạt động, `0` schema tạm còn sót trên `retail_decision_ai_test`.
  - Nguyên vẹn 100% con trỏ `suite_20261125_015345_081834_325dda` và `4/4` mã băm SHA-256 baseline.

---

## 4. Giới hạn hiện tại & Bước tiếp theo đề xuất

- **Giới hạn hiện tại:** Nguồn chuẩn `student_retail_v2_1` hiện chốt ở ngày `2026-11-23` trùng với mốc huấn luyện của `suite_20261125_015345_081834_325dda`, do đó trạng thái giám sát trên nguồn chuẩn được phân loại trung thực là `AWAITING_ACTUALS` (`0/7` ngày sau ngày chốt) cho tới khi có đợt nhập bán hàng của các ngày tiếp theo.
- **Bước tiếp theo đề xuất trong lộ trình v4:** **Prompt 18 — `ANOMALY-49`: Phát hiện bất thường có đánh giá** (`docs/orchestration/prompts/v4/18-ANOMALY-49-anomaly-detection.md`).
