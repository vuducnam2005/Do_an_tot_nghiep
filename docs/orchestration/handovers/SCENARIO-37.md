# Bàn Giao Kỹ Thuật — SCENARIO-37: Mô Phỏng Giá, Lượng Bán Và Phương Án

- **Mã tác vụ:** `SCENARIO-37` (Thứ tự `24/45` — mở đầu Đợt F: Phương án & Quyết định)
- **Ngày hoàn tất:** `2026-11-26`
- **Trạng thái:** **`READY_FOR_REVIEW`** *(chưa tự gán `USER_APPROVED`, chưa `git commit` / `git push`)*
- **Phụ thuộc đã kiểm chứng:** `03 METRIC-41` (`METRIC_REGISTRY_VERSION = "1.0.0"`), `12 ANALYTICS-32` (`_load_slice_lines`, `BusinessTarget`, `ORG-45` `UserLocationScope`), `20 ASSISTANT-35` (`GeminiProvider`, `EvidenceLedger`, `verify_grounded_assistant_output`, `LocalAiRateLimiter`)
- **Mục tính năng đáp ứng:** `F20-01`, `F20-02`, `F20-05`
- **Kết nối Tổng quan & Màn hình khác:**
  - Nối nút **"Thử phương án"** kèm ngữ cảnh bộ lọc từ `/decisions` (đầu trang, từng dòng desktop và thẻ mobile) và từ `/dashboard` (tiêu đề, `TopProductsTable`, `PriorityRecommendationsCard`, `TargetProgressCard`, `VarianceDriversCard`).
  - Nối thẻ **`SavedScenarioOverviewCard`** lên `/dashboard` qua `/api/v1/scenarios/overview-selection` & `/dashboard?scenario_id=...` (`0` lượt gọi LLM trả phí khi tải/làm mới `/dashboard`, giữ nguyên `VALID_DASHBOARD_WIDGET_IDS = 13` và `AllowlistedToolExecutor = 7` công cụ).

---

## 1. Tóm Tắt Những Gì Đã Triển Khai

1. **Phân quyền & Hợp đồng REST (`/api/v1/scenarios/*` — 8 paths / 11 operations):**
   - Bổ sung 3 quyền vào `ROLE_PERMISSIONS`: `scenarios:view` (`admin`, `manager`, `analyst`, `viewer`), `scenarios:simulate` (`admin`, `manager`, `analyst`), `scenarios:share` (`admin`, `manager`).
   - Mở 8 paths / 11 operations dưới `/api/v1/scenarios`: `GET /workspace`, `POST /preview`, `POST ""`, `GET /{scenario_id}`, `PUT /{scenario_id}`, `DELETE /{scenario_id}`, `PUT /{scenario_id}/share`, `POST /compare`, `POST /explain`, `GET /overview-selection`, `PUT /overview-selection`.
2. **Động cơ Tính toán Tất định (`Decimal`, `ROUND_HALF_UP`) & Tái Lập Theo Phiên Chụp:**
   - Hỗ trợ 2 chế độ giả định tường minh: `INDEPENDENT_ASSUMPTION` (người dùng tự nhập `%` đơn giá `[-50, +100]` và `%` sản lượng `[-80, +200]`) và `USER_DECLARED_RATIO` (`declared_price_to_volume_ratio` `[-5, 0]` + `exogenous_volume_shift_pct` `[-50, +50]`), luôn công khai `is_learned_elasticity = False` (`INDEPENDENT_USER_PARAMETERS` / `USER_DECLARED_SENSITIVITY_RATIO`) — tuyệt đối không gọi là độ co giãn cầu học từ dữ liệu.
   - Bảo đảm tính chất số học chính xác từng đồng: `baseline_revenue + pure_price_effect + pure_volume_effect + interaction_and_rounding == projected_revenue`, `worst_case <= base_case <= best_case`, điểm hòa vốn doanh thu gộp (`break_even_volume_change_pct = -p / (1 + p)`), dải độ nhạy `1D` và ma trận độ nhạy `2D` (`5x5`), xử lý an toàn trường hợp `zero_baseline = True`.
   - Khóa cứng hai mô hình tương lai chưa đủ hợp đồng nguồn là `PROMOTION_CAMPAIGN` (chờ `MARKETING-62`/`FINANCE-31`) và `INVENTORY_REPLENISHMENT` (chờ `STOCK-28..FINANCE-31`): hiển thị trạng thái `DISABLED_MISSING_CONTRACT` và trả `409 SCENARIO_CAPABILITY_NOT_READY` khi gọi mô phỏng trực tiếp.
   - **Tái lập & Đóng băng phiên chụp:** Phương án đã lưu đóng băng hoàn toàn `baseline_metrics_json`, `computed_results_json`, `pinned_snapshot_id` và `pinned_source_fingerprint`; giữ nguyên số liệu cũ kèm cảnh báo `is_snapshot_stale` khi hệ thống công bố snapshot mới (trừ khi chủ sở hữu chủ động bật `rebind_to_active_snapshot`), bảo vệ `pinned_snapshot_id` trong `_collect_db_references` (`lakehouse/service.py`), và **tuyệt đối không ghi** vào `sales_orders`, `inventory_items`, `active_model.json` hoặc `active_scoped_suite.json`.
3. **Lưu Trữ Phiên Bản, Chia Sẻ ACL + `ORG-45` & Giải Thích AI Theo Yêu Cầu (`20261126_0024`):**
   - Migration `20261126_0024_create_what_if_scenario_tables.py` tạo 3 bảng PostgreSQL (`what_if_scenarios`, `what_if_scenario_versions`, `user_scenario_preferences`) có ràng buộc khóa ngoại và hoàn tác sạch qua `downgrade`.
   - Cập nhật phương án tăng phiên bản `v1 -> v2`, giữ lịch sử phiên bản bất biến; chia sẻ theo `PRIVATE | ROLES | USERS` kiểm tra đồng thời ACL người dùng/vai trò và phạm vi chi nhánh `ORG-45` (`UserLocationScope`, trả `403` chéo chi nhánh ngay cả khi chia sẻ cùng vai trò).
   - So sánh song song `2..4` phương án (`POST /compare`) kèm cảnh báo lệch snapshot hoặc lệch phạm vi lọc.
   - Nút **"Giải thích giả định bằng AI"** (`POST /api/v1/scenarios/explain`) chỉ chạy khi người dùng chủ động bấm, qua `LocalAiRateLimiter`, kiểm tra hạn mức LLMOps, đăng ký đầy đủ 32 fact tất định (`C1..C32`) vào `EvidenceLedger`, kiểm định chống bịa số `verify_grounded_assistant_output`, ghi trace đã che dữ liệu nhạy cảm và lưu `ai_explanation_json` vào phiên bản đang mở.
4. **Giao Diện `/scenarios`, Liên Kết Ngữ Cảnh & Tổng Quan:**
   - Trang `/scenarios` gồm 3 phân mục tiếng Việt đời thường (`Thiết lập & Độ nhạy`, `Phương án đã lưu`, `So sánh phương án`), thanh trượt + ô số đồng bộ `tabular-nums`, biểu đồ Recharts, bảng độ nhạy 2 chiều, hộp thoại chia sẻ ACL và bảng dẫn chứng AI.
   - Tích hợp BFF `apps/web/src/lib/auth/bff.ts` (đầy đủ 11 operations + chặn đường dẫn sai/traversal), đường dẫn nội bộ `/scenarios`, mục sidebar `Mô phỏng phương án`, nút `"Thử phương án"` trên `/decisions` & `/dashboard`, và khối `SavedScenarioOverviewCard` trên `/dashboard`.

---

## 2. Danh Sách Tệp Đã Tạo / Sửa

### Backend (`services/api`)
- Tạo mới: `services/api/app/modules/scenarios/{__init__.py,models.py,schemas.py,engine.py,service.py,router.py}`, `services/api/migrations/versions/20261126_0024_create_what_if_scenario_tables.py`, `services/api/tests/scenarios/test_scenario_37_what_if.py`
- Cập nhật: `services/api/app/modules/auth/schemas.py`, `services/api/app/core/errors.py`, `services/api/app/modules/lakehouse/service.py`, `services/api/migrations/env.py`, `services/api/app/main.py`, `services/api/tests/auth/test_auth_contract_and_guards.py`

### Frontend (`apps/web`)
- Tạo mới: `apps/web/src/types/scenarios.ts`, `apps/web/src/components/scenarios/{scenario-helpers.ts,scenarios-view.tsx}`, `apps/web/src/app/scenarios/{layout.tsx,page.tsx}`, `apps/web/src/components/dashboard/saved-scenario-overview-card.tsx`, `apps/web/tests/unit/scenario-helpers.test.mjs`
- Cập nhật: `apps/web/src/lib/auth/bff.ts`, `apps/web/src/lib/auth/redirect.ts`, `apps/web/src/components/layout/nav-items.ts`, `apps/web/src/lib/api/client.ts`, `apps/web/src/app/decisions/page.tsx`, `apps/web/src/components/decisions/decisions-view.tsx`, `apps/web/src/app/dashboard/page.tsx`, `apps/web/src/components/dashboard/{dashboard-view.tsx,top-products-table.tsx,dashboard-side-widgets.tsx,dashboard-target-variance-cards.tsx}`, `apps/web/package.json`, `apps/web/tests/unit/{auth-bff.test.mjs,plain-language.test.mjs}`

### Tài liệu & Hồ sơ Điều phối (`docs/`)
- Tạo mới: `docs/orchestration/progress/SCENARIO-37.md`, `docs/orchestration/handovers/SCENARIO-37.md`, `docs/orchestration/evidence/SCENARIO-37_RESULTS.json`, `docs/orchestration/evidence/scenario_37/qa_summary.json` và `6` ảnh chụp tại `docs/orchestration/evidence/scenario_37/`
- Cập nhật: `docs/UNCONFIRMED_REQUIREMENTS.md` (`### 3.6`), `docs/DECISIONS.md` (`ADR-034`), `docs/PROJECT_STATUS.md`, `docs/orchestration/PROGRESS_SUMMARY.md`, `docs/orchestration/TASK_BOARD.md`, `docs/orchestration/PROMPT_CATALOG_V4.md`, `docs/orchestration/PROMPT_BACKLOG_V4.json`

---

## 3. Bằng Chứng Kiểm Thử & Trạng Thái Hạ Tầng Chuẩn

- **Full Gate sau lần sửa cuối (`.\scripts\check.ps1 -EnvFile .env.auth.local`):** **Exit code `0`** — `306/306` Backend `pytest` (`0` failed, `0` skipped, `3` warnings trong `379,22s`), `86/86` Web unit tests (`0` fail), ESLint `0`, TypeScript `0`, `next build` `26/26` routes gồm `/scenarios`.
- **Chrome Playwright E2E + Live Gemini QA (`docs/orchestration/evidence/scenario_37/`):** **`21/21` kiểm tra PASS** (`exit code 0`):
  - Deep-link từ `/decisions` và `/dashboard` sang `/scenarios`, hiển thị trung thực 2 khả năng chưa đủ dữ liệu (`PROMOTION_CAMPAIGN` & `INVENTORY_REPLENISHMENT`) + `409 SCENARIO_CAPABILITY_NOT_READY`.
  - Mô phỏng `INDEPENDENT_ASSUMPTION` và `USER_DECLARED_RATIO`, lưu Phương án A (`v1`), cập nhật Phương án A (`v2`), lưu Phương án B (`v1`), chia sẻ ACL `ROLES=["viewer"]`, ghim & bỏ ghim Tổng quan, đối chiếu `A` vs `B`.
  - Live Gemini (`gemini/gemini-3.5-flash-lite` qua `:20128`) giải thích Phương án A: `200 OK`, `persisted_to_version = true`, **`VERIFIED_GROUNDED`**, `unmatched_claims = []`, `32` citations.
  - Trên `/dashboard`: `SavedScenarioOverviewCard` hiển thị đúng Phương án A (`v2`) với **`0` lượt gọi AI thụ động**; `viewer` xem được phương án chia sẻ nhưng bị khóa chỉnh sửa và `POST /api/v1/scenarios -> 403`; tài khoản `SCOPED` chi nhánh Quận 7 bị chặn `403` với phương án Quận 1 (`ORG-45`); `sales_orders` và `inventory_items` giữ nguyên `0` thay đổi; `0px` tràn ngang qua `1920x1080`, `1440x900`, `1280x800`, `768x1024`, `375x812`, `720x900`; `0` console/page/HTTP 5xx errors; `6` ảnh chụp đã kiểm tra trực quan.
- **CSDL & Dịch vụ chuẩn:** DB `retail_decision_ai` ở `20261126_0024` (`41.136` đơn `student_retail_v2_1`, `1` `admin` hoạt động, `3` bảng mới `what_if_*`/`user_scenario_preferences` `0` dòng thử nghiệm, `0` schema tạm còn sót, nguyên vẹn `suite_20261125_015345_081834_325dda` và `4/4` SHA-256 Gold/model); `:8000` (`/health` `200`, `/openapi.json` `200` với `204` paths / `230` operations) và `:3000` (`/login` `200`, `/scenarios` `200`) hoạt động bình thường; `9router` tại `http://localhost:20128/` (PID `28392`) nguyên vẹn.

---

## 4. Giới Hạn Hiện Hữu & Bước Tiếp Theo

- **Giới hạn hiện hữu (`UNCONFIRMED_REQUIREMENTS.md` §3.6):**
  - Chưa kích hoạt mô phỏng chiến dịch khuyến mãi (`PROMOTION_CAMPAIGN`) và nhập hàng/vòng quay tồn kho (`INVENTORY_REPLENISHMENT`) do chưa có dữ liệu giá vốn, hoàn trả và sổ kho giao dịch (thuộc Đợt G–H).
  - Giá bán & sản lượng là giả định do người dùng tự khai báo (`is_learned_elasticity = False`), ngưỡng hòa vốn là hòa vốn doanh thu gộp (chưa tính biên lợi nhuận).
  - Nguồn dữ liệu phân tích hiện hành là `DEMO_SYNTHETIC_DATA` (`student_retail_v2_1`); Direct `google-genai` SDK và GitHub Actions remote CI chưa chạy live (`NOT_RUN`).
- **Bước tiếp theo đủ điều kiện trong Đợt F:** **Prompt 25 — `DECISION-50`: Quyết định có duyệt và theo dõi kết quả** (`docs/orchestration/prompts/v4/25-DECISION-50-approval-and-outcomes.md`, đã hội đủ toàn bộ phụ thuộc `17 MODEL-48`, `19 ALERTS-36`, `20 ASSISTANT-35`, `24 SCENARIO-37`).
