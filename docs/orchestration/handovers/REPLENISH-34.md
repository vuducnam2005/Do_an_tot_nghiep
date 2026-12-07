# Handover — `REPLENISH-34`: Đề xuất bổ sung và phân bổ hàng

- **Trạng thái:** `READY_FOR_REVIEW` *(chưa `USER_APPROVED`, chưa `git commit`/`git push`)*
- **Ngày hoàn tất:** 2026-11-26
- **Thứ tự v4:** `30 / 45` (**Hoàn tất Đợt G — Vòng nghiệp vụ cung ứng**)
- **Mã tính năng (`PROMPT_BACKLOG_V4.json`):** `F6-07`, `F6-08`, `F19-05`
- **Tài liệu liên quan:** [ADR-040](../../DECISIONS.md), [ARCHITECTURE.md](../../ARCHITECTURE.md), [PROJECT_STATUS.md](../../PROJECT_STATUS.md), [UNCONFIRMED_REQUIREMENTS.md](../../UNCONFIRMED_REQUIREMENTS.md), [Tiến độ REPLENISH-34](../progress/REPLENISH-34.md), [Evidence JSON](../evidence/REPLENISH-34_RESULTS.json)

---

## 1. Tóm tắt kiến trúc & bất biến nghiệp vụ đã triển khai

1. **Migration PostgreSQL `20261126_0030` & Chuẩn Hóa 3NF Tương Thích Downgrade (`services/api/app/modules/replenishment/`):**
   - Bổ sung `4` bảng chuẩn hóa 3NF trong PostgreSQL (`replenishment_plans`, `replenishment_plan_versions` bất biến `v1, v2, ...`, `replenishment_plan_lines`, `replenishment_plan_events`) kèm ràng buộc `CheckConstraint` ở tầng CSDL và partial unique indexes cho `create_idempotency_key`, `approval_idempotency_key`, `execution_idempotency_key`.
   - Giữ nguyên 100% cấu trúc cột của các bảng lịch sử để tương thích tuyệt đối với mọi kiểm thử hạ cấp Alembic (`0006`..`0029`), đồng thời bảo vệ `pinned_snapshot_id` và `outcome_evaluated_snapshot_id` trong `_collect_db_references` của lakehouse.
   - Thực thi phân quyền chặt chẽ kết hợp cô lập chi nhánh `ORG-45` `UserLocationScope` (`403` chéo chi nhánh và chặn chế độ `CHAIN_SKU` với tài khoản `SCOPED`):
     - Đọc không gian, tóm tắt `D10`, mô phỏng và tra cứu kế hoạch yêu cầu `decisions:view` + `inventory:view` (`viewer` chỉ đọc).
     - Khởi tạo, điều chỉnh phiên bản, gửi chờ duyệt và cập nhật đối chiếu kết quả yêu cầu `decisions:propose` + `inventory:view` (`admin`, `manager`, `analyst`; `viewer` bị chặn `403`).
     - Phê duyệt, từ chối và khởi tạo chứng từ mua/chuyển kho nháp yêu cầu `decisions:approve` + `inventory:adjust` (`admin` và `manager`; `analyst` và `viewer` bị chặn `403`).

2. **Vị Thế Tồn Kho Chống Tính Trùng & Dự Báo Sản Lượng Cùng Phạm Vi (`replenish-policy-v1.0`):**
   - `sellable_qty = max(0, on_hand_quantity - reserved_quantity)`.
   - `inbound_in_transit_qty` (`StockBalance.inbound_in_transit_quantity`) tính đúng `1` lần tại điểm nhận; tại điểm xuất **tuyệt đối không trừ lại `outbound_in_transit_quantity`** vì phiếu xuất chuyển kho đã trừ trực tiếp vào `on_hand_quantity`.
   - `confirmed_open_po_inbound_qty` tính đúng `1` lần từ `StockBalance.pending_po_inbound_quantity` đối soát trực tiếp với tổng `remaining_base_qty` của dòng `PurchaseOrder` `APPROVED | PARTIALLY_RECEIVED` (`open_po_balance_reconciled = True`). Các đơn mua `DRAFT | SUBMITTED` và phiếu chuyển kho `DRAFT` được tách riêng (`open_draft_po_inbound_qty`, `open_draft_transfer_inbound_qty`), tùy chọn cộng vào vị thế tồn kho để chống đặt lặp và trừ khỏi tồn dư tự do của kho nguồn.
   - **Tuyệt đối không chia dự báo doanh thu (`revenue`) xuống mặt hàng:** ở chế độ `LOCATION`, hệ thống chạy kiểm chứng trượt nhân quả (`croston_sba`, `moving_average`, `seasonal_naive`, `naive` chỉ đọc `<= t_0`) trực tiếp trên `quantity` (`UNITS`) của `valid_sales.parquet` tại các kênh đã xác minh `OrgChannelLocationMapping(mapping_status='VERIFIED')`; ở chế độ `CHAIN_SKU`, hệ thống đọc duy nhất `ScopedForecastRepository` với `scope_type='product', target_metric='quantity'` (`UNITS`) và loại bỏ các slot chỉ có doanh thu.
   - Khi thiếu mở sổ đầu kỳ, mặt hàng ngừng kinh doanh, địa điểm `UNKNOWN`, cửa hàng chưa xác minh ánh xạ kênh (`MISSING_VERIFIED_LOCATION_MAPPING`), chưa đủ lịch sử sản lượng (`< 14` ngày quan sát hoặc `< 5` ngày có đơn), hoặc thiếu điều khoản nhà cung cấp khi cần mua ngoài (`MISSING_SUPPLIER_TERMS`), dòng đó mang trạng thái `ABSTAINED_MISSING_INPUTS` với toàn bộ số lượng đề xuất bằng `None` (hiển thị `"Chưa đủ thông tin"`, không bao giờ gán `= 0`).

3. **Phân Bổ Điều Chuyển vs Đặt Mua, Làm Tròn MOQ/Bội Số & Trần Ngân Sách:**
   - Ưu tiên phân bổ tồn dư tự do từ kho nguồn (`WAREHOUSE` trước `STORE`, bảo vệ mức tồn tự dự phòng của kho nguồn) và khấu trừ tuần tự trong bộ nhớ để hai cửa hàng không bao giờ dùng chung cùng một lượng hàng dư.
   - Phần thiếu còn lại quy đổi theo `unit_conversion_factor` và làm tròn lên theo `moq_purchase_units` & `order_multiple_purchase_units`, công bố tường minh `rounding_uplift_base_qty` và cảnh báo rủi ro (`STOCKOUT_IMMINENT`, `INTERMITTENT_OR_SPARSE_DEMAND`, `HIGH_MOQ_OR_MULTIPLE_ROUNDING_UPLIFT`, `CONTRACT_PRICE_ABOVE_VERIFIED_AVG_COST`, `UNVERIFIED_OPENING_STOCK_COST`, `OPEN_OVERDUE_SUPPLIER_PO`).
   - Ràng buộc `budget_cap_vnd` phân bổ theo thứ tự giảm dần điểm ưu tiên tất định (`is_probability_of_success = False`), tự động hạ xuống bội số đặt hàng hợp lệ gần nhất `>= MOQ` hoặc đánh dấu `BUDGET_DEFERRED` khi vượt trần ngân sách còn lại.

4. **Xem Xét, Điều Chỉnh Bất Biến, Duyệt Sinh Chứng Từ Nháp Idempotent (`NO AUTO-ORDER`) & Tích Hợp `D10`:**
   - Quản lý điều chỉnh tạo phiên bản bất biến kế tiếp (`v2, v3, ...`) có kiểm tra `MOQ` (`422 PO_MOQ_VIOLATION`), bội số (`422 PO_ORDER_MULTIPLE_VIOLATION`), tồn dư kho nguồn (`409 TRANSFER_EXCEEDS_DONOR_SURPLUS`), trần ngân sách (`409 BUDGET_CAP_EXCEEDED`) và khóa cứng dòng thiếu thông tin (`409 REPLENISHMENT_LINE_MISSING_INPUTS`).
   - Cổng phê duyệt kiểm tra `expected_version` (`409 REPLENISHMENT_VERSION_CONFLICT`) và độ mới phiên chụp (`409 REPLENISHMENT_EVIDENCE_STALE`), liên kết hồ sơ `DecisionProposal`.
   - `POST /api/v1/replenishment/plans/{plan_id}/create-drafts` khóa dòng `SELECT ... FOR UPDATE` trên `ReplenishmentPlan` và `StockBalance` của kho nguồn (`409 INSUFFICIENT_DONOR_STOCK`), chỉ tạo nguyên tử `PurchaseOrder(status='DRAFT')` (`DMH-...`) và `StockTransfer(status='DRAFT')` (`CK-...`) (`0` biến động tồn kho), replay cùng `idempotency_key` trả `200 OK` và chặn tạo lặp khác khóa (`409 REPLENISHMENT_DRAFTS_ALREADY_CREATED`).
   - `POST /evaluate-outcome` tính tỷ lệ thực nhận từ `PurchaseOrderLine.received_accepted_base_qty` và `StockTransferLine.received_qty` cùng so sánh sản lượng trước–sau không chồng lấn phi nhân quả đồng bộ sang `DecisionOutcomeEvaluation`; khối `D10` (`PriorityRecommendationsCard`) trên `/dashboard` hiển thị các ứng viên bổ sung xác thực với `0` lượt gọi LLM thụ động.

---

## 2. Danh sách tệp chính đã tạo/cập nhật

- **Backend & DB:**
  - `services/api/migrations/versions/20261126_0030_create_replenishment_plan_tables.py`
  - `services/api/migrations/env.py`
  - `services/api/app/core/errors.py`
  - `services/api/app/main.py`
  - `services/api/app/modules/lakehouse/service.py`
  - `services/api/app/modules/replenishment/__init__.py`
  - `services/api/app/modules/replenishment/models.py`
  - `services/api/app/modules/replenishment/schemas.py`
  - `services/api/app/modules/replenishment/service.py`
  - `services/api/app/modules/replenishment/router.py`
  - `services/api/tests/replenishment/__init__.py`
  - `services/api/tests/replenishment/test_replenish_34_plans_allocation_and_drafts.py`
  - `services/api/tests/auth/test_auth_contract_and_guards.py`
- **Frontend Web & Unit Tests:**
  - `apps/web/src/lib/auth/bff.ts`
  - `apps/web/src/lib/auth/redirect.ts`
  - `apps/web/src/types/replenishment.ts`
  - `apps/web/src/lib/api/client.ts`
  - `apps/web/src/components/layout/nav-items.ts`
  - `apps/web/src/app/replenishment/layout.tsx`
  - `apps/web/src/app/replenishment/page.tsx`
  - `apps/web/src/components/replenishment/replenishment-helpers.ts`
  - `apps/web/src/components/replenishment/replenishment-view.tsx`
  - `apps/web/src/components/replenishment/replenishment-plan-drawer.tsx`
  - `apps/web/src/components/dashboard/dashboard-side-widgets.tsx`
  - `apps/web/src/components/dashboard/dashboard-view.tsx`
  - `apps/web/src/components/decisions/decisions-view.tsx`
  - `apps/web/package.json`
  - `apps/web/tests/unit/replenishment-helpers.test.mjs`
  - `apps/web/tests/unit/auth-bff.test.mjs`
  - `apps/web/tests/unit/plain-language.test.mjs`

---

## 3. Kết quả kiểm chứng sau lần sửa mã cuối

- **Backend & Frontend Gate (`.\scripts\check.ps1 -EnvFile .env.auth.local`, exit `0`):**
  - Backend pytest: **323 passed, 0 failed, 0 skipped, 3 warnings** trong `619.36s` (gồm đầy đủ kiểm thử bộ dự báo trượt nhân quả zero-leakage, nâng/hạ cấp Alembic `0030 <-> 0029`, chống tính trùng PO/in-transit, phân bổ kho nguồn không cấp trùng, làm tròn MOQ/bội số, trần ngân sách, từ chối dữ liệu thiếu `None`, chỉnh sửa bất biến `v1 -> v3`, chặn `409 REPLENISHMENT_EVIDENCE_STALE`, sinh nháp idempotent song song `FOR UPDATE`, rollback khi kho nguồn cạn tồn, đồng bộ `DecisionOutcomeEvaluation` và bảo vệ snapshot lakehouse).
  - Web unit tests: **102 passed, 0 failed, 0 skipped**.
  - ESLint (`npm run lint`): **0 lỗi, 0 cảnh báo**.
  - TypeScript (`npm run typecheck`): **0 lỗi**.
  - Next.js production build (`npm run build`): **30 routes** biên dịch thành công (có `/replenishment`).
- **Playwright Chrome cô lập (`15/15 checks PASS`, `docs/orchestration/evidence/replenish_34/qa_summary.json`):**
  - Xác minh trực tiếp trên trình duyệt thật: vị thế tồn kho Quận 1 `27 Gói (Quầy 10 · Chuyển 5 · Chờ đơn 6 · Nháp mở: 6)` không tính trùng; tồn dư `15 Gói` của Kho Tổng cấp cho Quận 1 đúng 1 lần (`0 Gói` điều chuyển tại Quận 7) kèm làm tròn `+10 Gói` theo bội số đóng gói; mặt hàng thiếu điều khoản nhà cung cấp (`SP-LYSU`) và cửa hàng chưa ánh xạ kênh (`Thủ Đức`) hiển thị `"Chưa đủ thông tin"` (tuyệt đối không hiển thị `0`); trần ngân sách `3.800.000 ₫` tự động đánh dấu `SP-TRA` `"Hoãn theo trần ngân sách"`; lưu & gửi duyệt kế hoạch `v1`, kiểm tra chặn `PO_MOQ_VIOLATION` / `PO_ORDER_MULTIPLE_VIOLATION` / `REPLENISHMENT_LINE_MISSING_INPUTS`, điều chỉnh sang `Phiên bản v2`, phê duyệt gắn `DecisionProposal`, sinh đơn mua & phiếu chuyển kho nháp (`DRAFT`), chặn tạo lặp `409 REPLENISHMENT_DRAFTS_ALREADY_CREATED`, nhận đủ hàng đạt `100.0%` tuân thủ kèm công bố quan sát trước–sau phi nhân quả; khối `D10` trên `/dashboard` hiển thị tóm tắt bổ sung xác thực với `0` lượt gọi AI trả phí; vai trò `viewer` chỉ đọc (`403` khi ghi), tài khoản `SCOPED` Quận 7 bị chặn `403` trên Quận 1 & `CHAIN_SKU`; `0px` tràn ngang qua cả 6 viewport (`1920x1080`, `1440x900`, `1280x800`, `768x1024`, `720x1024`, `375x812`) & thu phóng `200%`, `0` lỗi console/page/HTTP 5xx, `stock_equation_all_balanced = true` (`6` ảnh chụp tại `docs/orchestration/evidence/replenish_34/` đã kiểm tra trực quan).
- **CSDL chuẩn & Runtime trực tiếp:**
  - `alembic_version = "20261126_0030"`, đủ `4` bảng `replenishment_*`, `0` schema thử nghiệm còn sót (`leftover_app_test_schemas = 0`, `leftover_test_db_schemas = 0`).
  - `student_retail_v2_1`: `stock_cutover_runs.status = 'APPLIED'`, `reconcile_status = 'RECONCILED_OK'`, `360` dòng `stock_balances` tổng `on_hand_quantity = 4.039` khớp 1:1 `inventory_items = 4.039` (`equation_mismatches = 0`), giữ nguyên `41.136` đơn `sales_orders`, `0` kế hoạch/đơn thử nghiệm và `1` `admin` hoạt động.
  - `default_retail`: `360` dòng `stock_balances` tổng `8.537` khớp `inventory_items = 8.537`.
  - Nguyên vẹn `suite_20261125_015345_081834_325dda` và `4/4` SHA-256 tệp Gold/model bảo vệ.
  - Backend `:8000` (`/health` `200`, `/openapi.json` `200` — `276` paths / `313` operations), Web `:3000` (`/login` `200`, `/replenishment` `200`, `/dashboard` `200`, `/decisions` `200`, `/purchasing` `200`, `/inventory` `200`, `/finance` `200`) và tiến trình `9router` cổng `:20128` hoạt động bình thường.

---

## 4. Giới hạn trung thực & Bước tiếp theo

- Dữ liệu hiện tại thuộc nguồn `DEMO_SYNTHETIC_DATA` (`student_retail_v2_1`), chưa kết nối dữ liệu doanh nghiệp thật (`REAL_DATA`), chưa mở mobile app (`MOBILE-54`), và chưa xác nhận GitHub Actions CI live (`NOT_RUN`).
- Trên nguồn `student_retail_v2_1` hiện hành chưa khai báo ánh xạ kênh bán sang cửa hàng cụ thể và chưa nhập điều khoản nhà cung cấp nên hệ thống từ chối gợi ý số lượng một cách trung thực (`ABSTAINED_MISSING_INPUTS` -> `"Chưa đủ thông tin"` cho tới khi người quản lý cấu hình ánh xạ kênh tại `/organization` và điều khoản cung ứng tại `/purchasing`). Các thuật toán mô phỏng Monte Carlo đa mục tiêu và đánh giá tác động nhân quả được tách riêng cho `34 CAUSAL-64` và `36 SIMULATION-66`.
- **Bước tiếp theo đủ điều kiện triển khai:** **Prompt 31 — `CUSTOMER-38`: Khách hàng, RFM và cohort** (`docs/orchestration/prompts/v4/31-CUSTOMER-38-customer-analytics.md` — mở đầu **Đợt H**, toàn bộ phụ thuộc `05 ORG-45`, `28 SALES-30`, `29 FINANCE-31` đã đạt `READY_FOR_REVIEW`).
