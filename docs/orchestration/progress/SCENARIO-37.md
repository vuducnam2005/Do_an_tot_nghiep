# Tiến độ thực thi — `SCENARIO-37`: Mô phỏng giá, lượng bán và phương án

- **Thứ tự v4:** `24 / 45` (`Đợt F — Phương án và quyết định`)
- **Phụ thuộc đã kiểm chứng bằng code & DB:**
  - `03 METRIC-41`: `services/api/app/modules/metrics/{registry,schemas,service,router}.py` (`METRIC_REGISTRY_VERSION = "1.0.0"`).
  - `12 ANALYTICS-32`: `services/api/app/modules/analytics/{deep_schemas,deep_service,models,router}.py` (`_load_slice_lines`, `BusinessTarget`, `AnalyticsSavedView`, `ORG-45` `UserLocationScope`).
  - `20 ASSISTANT-35` & `21 LLMOPS-60`: `services/api/app/ai/{providers/gemini,verifier,llmops_service,llmops_models}.py` (`GeminiProvider`, `verify_grounded_assistant_output`, trace scrubbing & usage ledger).

## Nhật ký M0 — Khảo sát & Xác minh Ràng buộc Bảo vệ (`DONE`)
- Đọc đầy đủ `AGENTS.md`, `24-SCENARIO-37-what-if-scenarios.md`, `PROMPT_RULES.md`, `DASHBOARD_OVERVIEW_SPEC_V4.md`, `PRODUCT_PLAN_V4.md`, `FEATURE_BACKLOG_V3.md` (§19, §20), `DESIGN.md`, `docs/DESIGN_SYSTEM.md`, `docs/BRAND_GUIDELINES.md` và các skill (`retail-domain-analysis`, `retail-api-development`, `retail-frontend-design`).
- Xác nhận ranh giới bảo vệ:
  - Không động tới tiến trình `9router` tại `http://localhost:20128/`.
  - Giữ nguyên `VALID_DASHBOARD_WIDGET_IDS` (`13` widget trong `DASH-47`) và `7` công cụ trong `AllowlistedToolExecutor` (`AGENT-61`), không làm gãy contract test hiện hữu.
  - Khối `SavedScenarioOverviewCard` trên `/dashboard` được nối độc lập từ `/api/v1/scenarios/overview-selection` & `/api/v1/scenarios/{id}`, `0` lượt gọi LLM trả phí khi tải/làm mới `/dashboard`.
  - Mọi mô phỏng tuyệt đối chỉ đọc phiên chụp phân tích, không ghi vào `sales_orders`, `inventory_items`, `active_model.json` hoặc `active_scoped_suite.json`.

## Nhật ký M1 — Thiết kế Kiến trúc & Hợp đồng Dữ liệu (`DONE`)
1. **Phân quyền & Tách biệt Bề mặt API (`/api/v1/scenarios/*`, 8 paths / 11 operations):**
   - `scenarios:view` (`admin`, `manager`, `analyst`, `viewer`), `scenarios:simulate` (`admin`, `manager`, `analyst`), `scenarios:share` (`admin`, `manager`).
   - Hỗ trợ `GET /workspace`, `POST /preview`, `POST ""`, `GET /{scenario_id}`, `PUT /{scenario_id}`, `DELETE /{scenario_id}`, `PUT /{scenario_id}/share`, `POST /compare`, `POST /explain`, `GET /overview-selection`, `PUT /overview-selection`.
2. **Lược đồ PostgreSQL (`20261126_0024_create_what_if_scenario_tables.py`):**
   - `what_if_scenarios`, `what_if_scenario_versions`, `user_scenario_preferences`, đồng thời bảo vệ `pinned_snapshot_id` trong `_collect_db_references` (`lakehouse/service.py`).
3. **Động cơ Tính toán Tất định (`Decimal`, `ROUND_HALF_UP`) & Tái lập Theo Phiên chụp:**
   - Ràng buộc biên tham số chặt (`price_change_pct` `[-50, +100]`, `volume_change_pct` `[-80, +200]`, chế độ `INDEPENDENT_ASSUMPTION` và `USER_DECLARED_RATIO`, `is_learned_elasticity = False`), đối chiếu khớp chính xác tới `1 VND`, bảo đảm `worst <= base <= best`, công thức hòa vốn doanh thu gộp và ma trận độ nhạy `1D/2D`.
   - Khi mở phương án đã lưu, trả đúng số liệu đã đóng băng theo `pinned_snapshot_id` + cờ `is_snapshot_stale` mà không tự sửa số cũ khi hệ thống xuất bản phiên chụp mới; gắn `pinned_snapshot_id` cũng cho phép tái lập đúng từ `silver_valid_parquet` của phiên chụp lịch sử tương ứng.
   - Đánh dấu rõ `PROMOTION_CAMPAIGN` & `INVENTORY_REPLENISHMENT` là `DISABLED_MISSING_CONTRACT` (`409 SCENARIO_CAPABILITY_NOT_READY`) cho tới Đợt G (`STOCK-28..FINANCE-31`, `MARKETING-62`).
4. **Giao diện `/scenarios`, Đóng băng `D19`/Nút `"Thử phương án"` & Tổng quan:**
   - 3 phân mục tiếng Việt đời thường, thanh trượt + ô nhập số đồng bộ `tabular-nums`, biểu đồ Recharts hiệu ứng Giá–Sản lượng–Tương tác & Thấp/Cơ sở/Cao + độ nhạy, nút giải thích AI có kiểm chứng `EvidenceLedger` (chỉ chạy khi bấm), nút `"Thử phương án"` trên `/decisions` và các khối `/dashboard`, cùng khối `SavedScenarioOverviewCard` trên `/dashboard`.

## Nhật ký M2–M6
- `M2` (Migration `0024`, Engine `Decimal`, Service, AI Grounded Explain & Pytest): `DONE` (`test_scenario_37_what_if.py` `4/4 passed`, `test_auth_contract_and_guards.py` `9/9 passed`)
- `M3–M4` (UI `/scenarios`, `"Thử phương án"`, Tổng quan & Web unit tests): `DONE` (`86/86` Web unit tests, `tsc --noEmit`, `eslint` 0 errors)
- `M5` (`.\scripts\check.ps1` + Chrome Playwright + Live Gemini E2E): `DONE` (`306/306` pytest, `86/86` Web unit, `eslint`/`tsc` 0 lỗi, `next build` `26` routes; Playwright + Live Gemini `21/21` checks PASS, `VERIFIED_GROUNDED`, `0px` overflow, `6` ảnh rà soát trực quan)
- `M6` (Nâng cấp DB chuẩn `0024`, kiểm runtime `:8000/:3000` & bàn giao): `DONE` (`retail_decision_ai` tại `20261126_0024`, `41.136` đơn `student_retail_v2_1`, `0` schema tạm, `4/4` SHA-256 bảo toàn, `:8000` `204` paths / `230` ops & `:3000` `200 OK`)
