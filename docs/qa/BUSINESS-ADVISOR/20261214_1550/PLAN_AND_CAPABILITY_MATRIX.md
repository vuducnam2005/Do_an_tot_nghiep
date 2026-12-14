# Kế Hoạch Triển Khai & Ma Trận Năng Lực — BUSINESS-ADVISOR

- **Run ID:** `20261214_1550`
- **Ngày lập:** `2026-12-14`
- **Workspace:** `D:\luufilecode\DoAnTotNghiep`
- **Hiện trạng DB chuẩn (`retail_decision_ai`):**
  - Alembic head thực tế: `20261216_0047` (đã hoàn tất V5-P0..V5-P5).
  - Tập sản phẩm: `240` sản phẩm (trong namespace hiện hành `student_retail_v2_1`: `120` sản phẩm, `8` đơn vị tính khác nhau: `chiếc`, `chai`, `lon`, `túi`, `lốc`, `hộp`, `gói`, `kg`).
  - Lịch sử bán hàng (`sales_orders`): `2024-11-24` đến `2026-11-23` (`42.936` đơn). Lưu ý ngày hệ thống hiện tại là `2026-12-14` → **kỳ 30 ngày dữ liệu gần nhất (`2026-10-25` – `2026-11-23`) khác với 30 ngày tính đến hôm nay**.
  - Sổ kho (`stock_balances`): `720` dòng, `stock_cutover_runs = 2`, `operational_sale_orders = 1`, `sales_customer_returns = 0`, `supplier_product_terms = 0`.
  - **Khoảng thiếu thực sự xác minh trong source:** Hoàn toàn chưa có bảng, mô hình, parser hay UI cho **lô hàng & hạn sử dụng** (`inventory_lots`, `inventory_lot_movements`).

---

## 1. Ma Trận Tái Sử Dụng & Khoảng Thiếu (Capability Matrix)

| # | Yêu cầu nghiệp vụ (Mục 1) | Phân loại | Nguồn dữ liệu / Công thức hiện có | UI hiện có | Khoảng thiếu cần xử lý | Ca kiểm oracle |
|---|---|---|---|---|---|---|
| 1 | Mặt hàng/danh mục bán chạy, bán chậm, đang tăng/giảm, đóng góp bao nhiêu | `EXTEND_EXISTING` | `sales_orders` / `sales_order_items` / Silver-Gold DuckDB + `products` (`LEFT JOIN` để không mất hàng 0 đơn) + `deep_service.py` ABC/XYZ | `/analytics?tab=overview` & `abc_xyz` thiên về kỹ thuật; thiếu bộ lọc chế độ `Bán tốt / Bán chậm / Đang tăng / Đang giảm` phân trang toàn phạm vi | Thiếu endpoint full-scope ranking trước phân trang có tách biệt `Không phát sinh bán`, `Hết hàng nên không bán`, `Hàng mới`, `Ngừng bán`; thiếu tỷ trọng TopN+Khác đối soát và xử lý đơn vị không tương thích (`kg`/`chai`/`hộp`) | Test ranking toàn tập, 0-sales catalog items, stockout vs slow mover, TopN+Khác = 100%, đơn vị hỗn hợp |
| 2 | Người mua chọn nhóm hàng nào, giai đoạn nào; ý nghĩa các tỷ lệ | `EXTEND_EXISTING` | `sales_orders` (theo ngày/tuần/tháng/kênh/chi nhánh), `org_channel_location_mappings`, `ForecastRepository` | Biểu đồ doanh thu ở `/dashboard` và `/analytics?tab=overview` | Thiếu tỷ lệ đơn có sản phẩm (`distinct_orders_with_item / total_scope_orders`) với giải thích tổng có thể > 100%; thiếu phân biệt rõ ngày thiếu dữ liệu vs ngày bán 0; không suy tỷ lệ mua lại/chân dung khách từ đơn ẩn danh | Test order penetration > 100%, so kỳ `0`/null/âm/`điểm %`, partial period, thiếu ngày lịch, forecast không gọi ngày quá khứ là "7 ngày tới" |
| 3 | Hàng sắp thiếu, tồn nhiều, ngày đủ bán, gợi ý bổ sung | `REUSE_AND_POLISH` | `StockBalance` (`on_hand`, `reserved`, `inbound_in_transit`, `pending_po_inbound`, `reorder_level`), `InventoryItem`, `SupplierProductTerm`, `replenishment/service.py` | `/inventory` và `/replenishment` tách rời, nhiều bảng kỹ thuật | Gom vào 1 tab dễ đọc, ghi rõ mốc `Tồn hiện tại` khác kỳ bán hàng, không chia cho nhịp bán 0, không bịa số lượng đặt khi `supplier_product_terms` trống, không gọi nhịp lịch sử là dự báo ML | Test rhythm = 0 -> `days_of_cover = null`, thiếu `SupplierProductTerm` -> `suggested_order_qty = null`, không tính trùng tồn |
| 4 | Hàng sắp hết hạn / đã hết hạn / theo lô | `ADD_MISSING_DATA_FLOW` | **Chưa tồn tại** trong `inventory`, `purchasing`, `products` | Chưa có UI hay luồng nhập lô/hạn dùng | Thêm migration additive `20261216_0048_inventory_lots_and_expiry.py` (`inventory_lots`, `inventory_lot_movements`), API CRUD + CSV preview/commit + kiểm tra/cách ly lô + FEFO hook an toàn không trừ tồn/giá vốn 2 lần; giữ phần chưa gắn lô là `Chưa có hạn dùng` | Test `upgrade -> downgrade -> upgrade`, bucket loại trừ nhau (`Quá hạn`, `Hôm nay`, `<=7 ngày`, `<=30 ngày`, `Chưa có hạn dùng`), đa lô cùng SKU, đối soát `SUM(lot) <= on_hand`, FEFO, idempotency, RBAC cross-branch 403 |
| 5 | Mặt hàng/danh mục lãi gộp, biên mỏng, lỗ gộp | `REUSE_AND_POLISH` | `products/profitability.py` (`compute_product_profitability`, `user_can_view_cost`), `finance/service.py`, `branch_reports_builder.py`, `products.cost_price` | `/products` (giá/biên đơn vị), `/finance` (tổng hợp), `/reports` | Tách rạch ròi **Biên tham chiếu danh mục** vs **Lãi gộp trong kỳ** vs **Lợi nhuận ròng (chưa đủ chi phí vận hành)**; biên nhóm = `SUM(GP) / SUM(cost_covered_revenue)`; tách rõ `Chưa đủ giá vốn` (không ép NULL -> 0); biểu đồ thanh có dấu thay vì donut khi GP âm/0; chặn tuyệt đối rò rỉ khi thiếu `finance:view_cost` | Test ratio of sums (không trung bình biên SKU), NULL/partial cost, doanh thu âm/0, `Decimal` rounding, restricted user 0-leak qua payload/filter/sort/chart/export/AI/cache |
| 6 | Nên tiếp tục bán / bổ sung / chỉnh cách bán / tạm dừng nhập / xem xét ngừng bán / kiểm tra lô — vì sao & thực hiện tiếp | `EXTEND_EXISTING` | `recommendations/decision_service.py` (`DecisionProposal`), `organization/branch_ops_service.py` (`BranchOperationalRequest`), `alerts/service.py` | `/decisions` và `/branch-ops` tách biệt, chưa hợp nhất tín hiệu bán + tồn + hạn dùng + biên lãi | Thêm bộ quy tắc xác định `advisor-rules-v1.0` có giải xung đột rõ (bán chạy nhưng còn nhiều lô cận hạn → không khuyên nhập thêm; 0 bán do hết hàng → không gán bán chậm; quá hạn → cách ly, cấm gợi ý bán) + handoff idempotent sang `DecisionProposal` có xác nhận người dùng | Test toàn bộ conflict matrix, `is_probability_of_success = false`, idempotent handoff không tạo trùng, không tự mutating giá/đặt mua/ngừng bán |
| 7 | Tóm tắt kỳ & so kỳ + AI giải thích chủ động theo ngữ cảnh | `REUSE_AND_POLISH` | `health/service.py` (6 trụ cột tóm tắt), `ai/verifier.py` (`EvidenceLedger`, numeric verifier), `ai/llmops_service.py` (cache/quota/trace), `9router :20128` | `BusinessHealthSummaryCard`, `/analytics?tab=health`, `/assistant` | Thêm panel AI chủ động trong Cố vấn (6 câu hỏi ngữ cảnh + hỏi nối tiếp), cache key cô lập theo quyền/chi nhánh/kỳ/snapshot/lot-version/cost_visibility, **0 lượt LLM thụ động** khi mở trang/đổi tab/lọc/hover | Test 0 passive LLM calls, numeric verification & abstain, prompt injection defense, cache invalidation sau thay đổi lô/tồn/quyền/filter, live test qua 9router |
| 8 | Phân tích hành vi khách hàng cá nhân / tỷ lệ quay lại từ đơn ẩn danh & Lợi nhuận ròng sau thuế | `UNAVAILABLE_FROM_CURRENT_DATA` | Đơn bán lịch sử không có định danh khách/lượt truy cập; chưa có sổ chi phí mặt bằng/nhân sự/thuế | Không có | Hiển thị trung thực giới hạn dữ liệu; dùng thuật ngữ "xu hướng giao dịch/mua mặt hàng" và "Lãi gộp trong kỳ"; ghi rõ trong `UNCONFIRMED_REQUIREMENTS.md` | Kiểm UI & AI không bịa tỷ lệ mua lại, không đặt nhãn "lãi ròng" |

---

## 2. Kiến Trúc Giao Diện & Lối Vào (Entry Point & Navigation)

1. **Giữ nguyên 6 nhóm sidebar** trong `nav-items.ts` (không tạo nhóm thứ 7 hay app song song).
2. **Entry point chính:** `/analytics?tab=advisor` (**Cố vấn kinh doanh**), là tab nổi bật hàng đầu trong khu vực Phân tích.
3. **Sắp gọn thanh tab của `/analytics`:**
   - 3 mục chính ngắn gọn: **Cố vấn kinh doanh** (`advisor`), **Sức khỏe doanh nghiệp** (`health`), **Đa chiều & kỳ** (`overview`) + 1 menu gom **Chuyên sâu ▾** chứa 4 công cụ kỹ thuật (`abc_xyz`, `decomposition`, `seasonality`, `targets`).
   - Toàn bộ deep links cũ (`?tab=overview|health|abc_xyz|decomposition|seasonality|targets`) vẫn hoạt động 100% không gãy.
4. **5 tab nội dung của Cố vấn kinh doanh** (đồng bộ URL `?tab=advisor&advisor_tab=overview|sales|inventory|profit|actions`, không có tầng tab thứ 3):
   - **Tổng quan** (`overview`)
   - **Sức bán & xu hướng** (`sales`)
   - **Tồn kho & hạn dùng** (`inventory`)
   - **Lãi gộp** (`profit`)
   - **Việc nên làm** (`actions`)
5. **Tích hợp nhẹ các trang liên quan:**
   - `/dashboard`: Thêm khối tóm tắt nhỏ + nút **Xem Cố vấn kinh doanh** giữ nguyên bộ lọc chi nhánh/kỳ/danh mục.
   - `/inventory`: Nút mở nhanh luồng theo dõi lô & hạn dùng (`/analytics?tab=advisor&advisor_tab=inventory`).
   - `/products`, `/decisions`, `/reports`, `/assistant`: Liên kết chéo mở cùng mặt hàng/chi nhánh/kỳ từ ngăn chi tiết mặt hàng và đề xuất.

---

## 3. Lộ Trình Thực Thi M0 → M5

- **M0:** Khảo sát hiện trạng, chốt ma trận năng lực & hợp đồng chỉ số/quyết định, chụp ảnh baseline trước khi sửa.
- **M1:** Module Backend `app/modules/advisor/` (Overview + Full-Scope Sales & Trend + Item Drawer + CSV Export) + Workspace 5 tab tại `/analytics?tab=advisor` + liên kết từ `/dashboard`.
- **M2:** Backup DB chuẩn + Migration `20261216_0048_inventory_lots_and_expiry.py` + Inventory Lots CRUD/CSV/Quarantine/FEFO + Tab `Tồn kho & hạn dùng` + Tab `Lãi gộp` có bảo vệ `finance:view_cost`.
- **M3:** Rule engine `advisor-rules-v1.0` có giải xung đột + Handoff idempotent sang `DecisionProposal` + Panel AI chủ động có `EvidenceLedger`, verifier và cache cô lập quyền/lô/lọc.
- **M4:** Kiểm thử oracle pytest (7 nhóm đầy đủ), Web gate (`test:unit`, `lint`, `typecheck`, `build` cô lập qua `NEXT_DIST_DIR`), chạy trình duyệt thực tế chụp trước–sau trên desktop/tablet/mobile/zoom 200%, kiểm AI live qua `9router :20128`.
- **M5:** Dọn tài khoản/dữ liệu QA tạm, hoàn tất toàn bộ hồ sơ QA + cập nhật tài liệu dự án và bàn giao runtime trên `http://127.0.0.1:3000`.
