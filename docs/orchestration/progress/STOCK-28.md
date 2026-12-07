# Tiến độ thực thi — `STOCK-28`: Sổ kho, kiểm kê và chuyển kho

- **Thứ tự v4:** `26 / 45` (**mở đầu Đợt G — Vòng nghiệp vụ cung ứng**)
- **Phụ thuộc đã kiểm chứng bằng code & DB:**
  - `05 ORG-45` (`READY_FOR_REVIEW`, `20261124_0007`): `OrgLocation`, bucket `UNKNOWN`, `UserLocationScope` (`403 LOCATION_ACCESS_DENIED`).
  - `06 PRODUCT-57` (`READY_FOR_REVIEW`, `20261124_0008`): `Product`, `InventoryItem`, `InventoryAdjustment`, `InventoryLocationStock`, `InventorySnapshotRecord`.
  - `09 JOBS-58` (`READY_FOR_REVIEW`, `20261124_0011`): sửa khóa dòng `.execution_options(populate_existing=True)` trong `adjust_inventory`.
  - `25 DECISION-50` (`READY_FOR_REVIEW`, `20261126_0025`): tích hợp đề xuất quyết định có duyệt & `D10`/`D20`.

## Nhật ký M0 — Khảo sát & Xác minh Ràng buộc Bảo vệ (`DONE`)
- Đã kiểm chứng CSDL chuẩn `retail_decision_ai` (migration hiện tại `20261126_0025`):
  - `student_retail_v2_1`: `120` sản phẩm (`inventory_items` tổng `4.039`), `360` dòng `inventory_location_stocks` tại mốc `2026-11-23` (`Cửa hàng An Bình` `873`, `Cửa hàng Bình Minh` `855`, `Kho trung tâm` `2.311` -> khớp chính xác `4.039`), `41.136` đơn `sales_orders`, `1` `admin` hoạt động.
  - `default_retail`: `120` sản phẩm (`inventory_items` tổng `8.537`), `360` dòng `inventory_location_stocks` tại mốc `2026-11-22` (`Cửa hàng khu dân cư` `2.993`, `Cửa hàng trung tâm` `3.183`, `Kho trung tâm` `2.361` -> khớp chính xác `8.537`).
- Xác nhận giữ nguyên tiến trình `9router` tại `http://localhost:20128/`, giữ nguyên `ALLOWLISTED_TOOL_SPECS = 7` công cụ AI và 4/4 mã băm SHA-256 Gold/model.
- Xác nhận kế hoạch nâng `VALID_DASHBOARD_WIDGET_IDS` từ `13 -> 14` (bổ sung `"inventory_operations"` — `D18`) kèm đồng bộ các bài kiểm thử `DASH-47`.

## Nhật ký M1 — Thiết kế Sổ kho & Giả định Nghiệp vụ (`DONE`)
1. **Migration `20261126_0026`:** `stock_cutover_runs`, `stock_cutover_lines`, `stock_balances` (`on_hand_quantity = opening_quantity + posted_movements_net`, tách biệt `inbound_in_transit_quantity` & `outbound_in_transit_quantity`), `stock_ledger_entries` (chỉ thêm mới), `stocktake_sessions` & `stocktake_lines`, `stock_transfers`, `stock_transfer_lines`, `stock_transfer_receipts` & `stock_transfer_receipt_lines`, `stock_adjustment_docs` & `stock_adjustment_doc_lines`.
2. **Staging/Reconcile Cutover & Bất biến Tài chính/Tồn kho:**
   - Mở sổ từ snapshot đã xác minh, không trừ lùi `730` ngày `sales_orders` lịch sử, không bịa địa điểm (`UNKNOWN` cho bản ghi chưa ánh xạ) và không bịa giá vốn mở sổ (`unit_cost = NULL`, `opening_cost_status = 'UNVERIFIED_OPENING_COST'`).
   - Hàng đang chuyển kho (`in_transit`) không cộng vào tồn khả dụng/tồn bán (`sellable_quantity`) và không làm tăng tổng hàng sở hữu.
   - Đọc/ghi đồng thời có khóa dòng tăng dần `FOR UPDATE` + `populate_existing=True`, `idempotency_key`, chống âm kho `409 INSUFFICIENT_STOCK` và đồng bộ một nguồn sang `Products`, `Reports`, `Recommendations/Decisions` và `/dashboard` (`D18`).

## Nhật ký M2–M6
- `M2` (`DONE` — Module `app/modules/inventory/` 12 bảng + migration `20261126_0026`, đồng bộ 1 nguồn sang `Products`, `Reports`, `Recommendations/Decisions`, mở rộng Dashboard `VALID_DASHBOARD_WIDGET_IDS = 14` với `"inventory_operations"` (`D18`), và `43/43` bài kiểm thử Postgres/Unit đạt `100%` pass sau sửa fixture test)
- `M3–M4` (`DONE` — BFF allowlist `/api/v1/inventory/*`, `NAV_ITEMS` `/inventory`, trang 4 tab `/inventory` + balance drawer, Dashboard `D18` `"inventory_operations"`, `D10` & `/decisions` badge `"Đang chuyển đến"`, liên kết từ `/products`, `90/90` Web unit tests + `lint` + `typecheck` + `next build` đạt `0` lỗi)
- `M5` (`DONE` — Chrome Playwright E2E QA cô lập `18/18` checks PASS, `0` console/page/5xx, `0` LLM call thụ động, `0px` tràn ngang qua `1920/1440/1280/768/720/375`, `6` ảnh tại `docs/orchestration/evidence/stock_28/`; cổng `.\scripts\check.ps1 -EnvFile .env.auth.local` đạt exit `0`)
- `M6` (`DONE` — Nâng cấp CSDL chuẩn `retail_decision_ai` lên `20261126_0026`, kiểm chứng `student_retail_v2_1` `360` balances = `4.039` == `inventory_items`, `41.136` đơn, `default_retail` `360` = `8.537`, `0` test leak, `:8000/:3000/:20128` HTTP `200`, `4/4` baseline SHA-256 & `suite_20261125_015345_081834_325dda` nguyên vẹn, cập nhật `ADR-036` & bàn giao `READY_FOR_REVIEW`)
