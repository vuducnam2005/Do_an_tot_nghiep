# Hợp Đồng Chỉ Số, Hạn Dùng, Quyết Định & Quyền — BUSINESS-ADVISOR

- **Run ID:** `20261214_1550`
- **Phiên bản quy tắc cố vấn:** `advisor-rules-v1.0`
- **Alembic mục tiêu:** `20261216_0048` (nối tiếp trực tiếp từ head thực tế `20261216_0047`)

---

## 1. Quy Ước Mốc Thời Gian (As-Of & Period Semantics)

1. **Kỳ bán hàng (`effective_period`):**
   - Mặc định lấy **30 ngày dữ liệu gần nhất có giao dịch** trong phạm vi người dùng được phép (`max_sales_date - 29 days` → `max_sales_date`).
   - Luôn trả cờ `period_label_mode`:
     - `LATEST_AVAILABLE_DATA`: khi khoảng mặc định kết thúc trước ngày hiện tại (`max_sales_date < business_today`). UI hiển thị rõ **"30 ngày dữ liệu gần nhất (DD/MM/YYYY – DD/MM/YYYY)"**, tuyệt đối không gọi là *"30 ngày tính đến hôm nay"*.
     - `CUSTOM_RANGE`: khi người dùng tự chọn ngày bắt đầu/kết thúc.
   - Cho phép preset: `7` ngày dữ liệu gần nhất, `30` ngày dữ liệu gần nhất, `90` ngày dữ liệu gần nhất, hoặc tùy chọn ngày.
2. **So kỳ (`compare_mode`):**
   - `previous_period`: cửa sổ liền trước có **cùng số ngày lịch** (`prev_end = start_date - 1d`, `prev_start = prev_end - (days - 1)`).
   - `same_period_last_year`: cùng khung ngày năm trước (`start_date - 1 year` → `end_date - 1 year`, xử lý an toàn 29/02 → 28/02).
   - `none`: không so kỳ.
   - **Kỳ chưa hoàn tất (`partial_period`):** đánh dấu `comparison_status = "PARTIAL_PERIOD"` nếu số ngày lịch quan sát được ở kỳ hiện tại hoặc kỳ so sánh ít hơn số ngày lịch kỳ vọng hoặc cửa sổ cắt cụt ở biên dữ liệu; không ẩn cảnh báo khi so nửa tháng với cả tháng.
3. **Mốc tồn kho & hạn dùng (`inventory_as_of_date`, `expiry_evaluation_date`):**
   - Tồn kho phản ánh **tồn hiện tại thực tế** (`StockBalance` / `InventoryLocationStock` / `InventoryItem`), KHÔNG giả làm tồn cuối kỳ lịch sử.
   - Đánh giá hạn dùng sử dụng **ngày nghiệp vụ hiện tại** theo múi giờ cửa hàng (`Asia/Ho_Chi_Minh`, `UTC+7`), tách biệt rõ với `effective_period` bán hàng trên UI và API payload.
4. **Dự báo (Forecast):**
   - Chỉ hiển thị đường dự báo khi artifact cùng phạm vi còn hợp lệ; gắn đúng ngày mục tiêu thực tế trên trục thời gian, tuyệt đối không gọi các ngày quá khứ là *"7 ngày tới"*. Không tự chia tỷ trọng forecast tổng doanh thu xuống từng sản phẩm rồi gọi là dự báo ML từng mặt hàng.

---

## 2. Công Thức & Mẫu Số Sức Bán (Sales & Trend Contract)

| Chỉ số | Công thức chính xác | Quy tắc biên / Ngoại lệ |
|---|---|---|
| **Tỷ trọng doanh thu mặt hàng (`revenue_share_pct`)** | `item_revenue / total_scope_revenue * 100` (`Decimal`, 2 chữ số thập phân) | Nếu `total_scope_revenue <= 0` → `null` (không vẽ donut 100%). TopN + `Khác` cộng đúng bằng `total_scope_revenue` (sai số làm tròn ≤ 0.01%). |
| **Tỷ lệ đơn có mặt hàng (`order_penetration_pct`)** | `distinct_orders_containing_item / total_distinct_scope_orders * 100` | Nếu `total_distinct_scope_orders == 0` → `null`. Một đơn nhiều dòng có thể chứa nhiều mặt hàng nên tổng tỷ lệ các mặt hàng **được phép > 100%**; UI giải thích rõ, không ép thành cơ cấu 100%. |
| **Sản lượng & tính tương thích đơn vị** | Giữ nguyên đơn vị bán của từng sản phẩm (`chai`, `kg`, `hộp`, ...) | Backend kiểm tra tập đơn vị trong scope: nếu `> 1` đơn vị khác nhau → `unit_compatibility = "MIXED_UNITS"`, **không tính** tỷ trọng số lượng gộp giữa các nhóm; chỉ cộng/so trực tiếp khi cùng đơn vị (`SINGLE_UNIT`). |
| **Tăng/giảm doanh thu (`revenue_growth_pct`)** | `(cur_rev - prev_rev) / prev_rev * 100` | Nếu `prev_rev == 0` → `null` + `growth_status = "ZERO_PREVIOUS_PERIOD"` (nếu `cur_rev > 0`, nhãn `"Phát sinh mới"`). Nếu `prev_rev < 0` → `null` + `growth_status = "NEGATIVE_BASE"`. Không bao giờ trả `Infinity`, `NaN` hay `+100%` tự chế. |
| **Biến động tỷ lệ (`margin_delta_pp`, `share_delta_pp`)** | `cur_pct - prev_pct` | Đơn vị luôn là **điểm phần trăm (`điểm %`)**, không ghi `%` dễ nhầm với tăng trưởng tương đối. |
| **Chuỗi thời gian xu hướng** | Tổng hợp theo `day / week / month` | Phân biệt `observed_day = true` (có ghi nhận dữ liệu) với `observed_day = false` (ngày thiếu dữ liệu → giá trị `null`, không nội suy làm mượt giả). |
| **Phân loại sức bán toàn tập (`sales_tier`)** | Tính trên **toàn bộ catalog + tồn kho thuộc quyền** (`LEFT JOIN` sales) trước khi phân trang | Tách rõ: `OUT_OF_STOCK_NO_SALES` (0 bán & tồn = 0 — **không gán là bán chậm/ế**), `DISCONTINUED` (`status = INACTIVE`), `NEW_PRODUCT_OBSERVING` (tạo < 14 ngày so với mốc cuối kỳ), `NO_SALES_IN_PERIOD` (còn hàng hiện tại, 0 đơn trong kỳ — kèm lưu ý chỉ biết tồn hiện tại, không khẳng định cả kỳ luôn có hàng), `BEST_SELLER` (nhóm doanh thu/đơn dẫn đầu — top 20% tích lũy hoặc doanh thu thuộc phân vị >= 80% và có >= 3 đơn), `SLOW_MOVING` (có bán hoặc 0 bán nhưng còn tồn hiện tại, số ngày bán < 20% ngày quan sát và dưới phân vị 25% trong danh mục khi đủ mẫu), `STEADY`. |

---

## 3. Hợp Đồng Tồn Kho & Lô Hạn Dùng (`20261216_0048`)

### 3.1 Lược đồ dữ liệu tối thiểu (`services/api/app/modules/inventory/lot_models.py`)
- **`inventory_lots`:**
  - Định danh duy nhất: `UNIQUE (source_namespace, location_id, product_id, lot_code)`.
  - Trường chính: `public_id` (`lot_...`), `source_namespace`, `location_id` (FK `org_locations.id`), `product_id` (FK `products.id`), `lot_code`, `manufactured_date` (nullable), `expiry_date` (nullable), `expiry_date_type` (`EXPIRY` | `BEST_BEFORE` | `NONE`), `received_date`, `initial_quantity >= 0`, `remaining_quantity >= 0`, `quarantined_quantity >= 0` (`<= remaining_quantity`), `status` (`ACTIVE` | `QUARANTINED` | `DEPLETED` | `EXPIRED_BLOCKED`), `source_type` (`MANUAL_ENTRY` | `CSV_IMPORT` | `PURCHASE_RECEIPT` | `OPENING_ASSIGNMENT`), `source_ref_id`, `idempotency_key` (unique partial theo namespace), `note`, `created_by_user_id`, `updated_by_user_id`, `created_at`, `updated_at`.
  - Ràng buộc `CHECK`: `manufactured_date IS NULL OR expiry_date IS NULL OR manufactured_date <= expiry_date`.
- **`inventory_lot_movements`:**
  - Nhật ký nối tiếp (append-only): `lot_id` (FK `inventory_lots.id`), `stock_ledger_entry_id` (nullable FK `stock_ledger_entries.id`), `movement_type` (`LOT_RECEIPT` | `LOT_ASSIGN_EXISTING` | `FEFO_SALE_ALLOCATION` | `LOT_ADJUSTMENT` | `LOT_TRANSFER_OUT` | `LOT_TRANSFER_IN` | `LOT_RETURN_RESTOCK` | `LOT_QUARANTINE` | `LOT_UNQUARANTINE` | `LOT_INSPECTION`), `quantity_delta`, `remaining_after >= 0`, `actor_user_id`, `note`, `created_at`.

### 3.2 Bất biến đối soát & Không đếm trùng
1. Với mọi `(source_namespace, location_id, product_id)`:
   `SUM(inventory_lots.remaining_quantity) <= authoritive_on_hand_quantity`.
2. Phần tồn kho chưa gắn lô/hạn dùng:
   `untracked_quantity = max(0, authoritative_on_hand_quantity - SUM(inventory_lots.remaining_quantity))`.
   Phần này luôn hiển thị là **"Chưa có hạn dùng / Chưa gắn lô"**; **không tự bịa hạn dùng** từ tên hàng hay ngày nhập.
3. Gắn lô cho tồn sẵn có (`source_type = OPENING_ASSIGNMENT` / `LOT_ASSIGN_EXISTING`) **KHÔNG tăng** `StockBalance.on_hand_quantity`.
4. Xuất bán/điều chuyển/điều chỉnh giảm trong cùng giao dịch sổ kho chỉ phân bổ `inventory_lots.remaining_quantity` theo **FEFO** (`expiry_date ASC NULLS LAST, received_date ASC, id ASC`, bỏ qua lô đã cách ly/quá hạn khi xuất bán thường), **KHÔNG trừ tồn hoặc hạch toán giá vốn lần thứ hai**.
5. **Phân nhóm hạn dùng loại trừ nhau hoàn toàn** (tính tại `expiry_evaluation_date` theo múi giờ `Asia/Ho_Chi_Minh`):
   - `EXPIRED`: `expiry_date < eval_date` (đã quá hạn)
   - `EXPIRING_TODAY`: `expiry_date == eval_date` (hết hạn hôm nay)
   - `EXPIRING_7D`: `eval_date < expiry_date <= eval_date + 7d` (cận hạn 1–7 ngày)
   - `EXPIRING_30D`: `eval_date + 7d < expiry_date <= eval_date + 30d` (cận hạn 8–30 ngày)
   - `HEALTHY`: `expiry_date > eval_date + 30d` (còn hạn trên 30 ngày)
   - `NO_EXPIRY`: `expiry_date IS NULL` hoặc tồn chưa gắn lô (`untracked_quantity`).
   - Đếm tách biệt: **số lô**, **số mặt hàng khác nhau** (1 SKU có thể nằm ở nhiều nhóm nếu có nhiều lô) và **số lượng đơn vị**.
6. **Chính sách an toàn hàng quá hạn:** Tuyệt đối không đề xuất bán hoặc đổi hạn dùng cho lô `EXPIRED`. Hành động duy nhất gợi ý là **kiểm tra / cách ly / xử lý theo quy trình kho**.

### 3.3 Ngày đủ bán & Đề xuất lượng nhập
- `daily_velocity = units_sold_in_window / window_calendar_days` (ghi rõ là **ước lượng theo nhịp bán lịch sử**, không gọi là dự báo ML).
- Nếu `daily_velocity <= 0` → `days_of_cover = null` (không chia 0, không hiển thị "vô hạn").
- `suggested_order_qty`: **CHỈ tính** khi sản phẩm có `SupplierProductTerm` hợp lệ (`lead_time_days`, `min_order_qty`) và `daily_velocity > 0` và không bị chặn bởi lô cận hạn; nếu thiếu điều khoản cung ứng → `suggested_order_qty = null` và liệt kê rõ dữ liệu còn thiếu.

---

## 4. Hợp Đồng Lãi Gộp & Biên Lợi Nhuận (Profitability Contract)

1. **Ba khái niệm tách biệt tuyệt đối:**
   - **Biên tham chiếu danh mục:** `(selling_price - cost_price) / selling_price * 100` theo bảng giá hiện hành (`products/profitability.py`). Không gọi là lợi nhuận đã thực hiện.
   - **Lãi gộp trong kỳ:** `cost_covered_net_revenue - realized_or_reference_cogs` trong kỳ đang lọc (khấu trừ phiếu trả hàng hoàn tất nếu có).
   - **Lợi nhuận ròng:** **CHƯA TRIỂN KHAI** (thiếu chi phí vận hành, lương, mặt bằng, thuế). Tuyệt đối không đặt tên thẻ/biểu đồ là *"Lãi ròng"*.
2. **Biên lãi gộp nhóm/danh mục/toàn phạm vi:**
   `group_gross_margin_pct = SUM(gross_profit trên tập có giá vốn) / SUM(net_revenue trên tập có giá vốn) * 100`.
   Tuyệt đối không lấy trung bình cộng biên của từng mặt hàng, không chia lợi nhuận tập con cho doanh thu toàn phần khi độ phủ < 100%.
3. **Giá vốn NULL:** Giữ nguyên `NULL`, tách riêng vào `uncovered_revenue_vnd` và `missing_cost_items_count`; không ép về `0`.
4. **Minh bạch nguồn giá vốn (`cost_basis_source`):**
   - `VERIFIED_LEDGER_WAC`: nhãn người dùng `"Theo giá vốn ghi nhận"`.
   - `CATALOG_REFERENCE_COST`: nhãn người dùng `"Theo giá gốc tham chiếu"`.
   - `MIXED`: `"Kết hợp giá vốn ghi nhận & tham chiếu"`.
   - `MISSING`: `"Chưa đủ giá vốn"`.
5. **Quyền `finance:view_cost`:**
   - Thiếu quyền → `GET /api/v1/advisor/profitability` trả `403 FORBIDDEN`; mọi endpoint khác (`overview`, `sales-trend`, `inventory-expiry`, `actions`, `items/{id}`, `export.csv`, `ai-explain`) loại bỏ hoàn toàn `cost_price`, `cogs`, `gross_profit`, `gross_margin_pct`, `margin_band`, nhãn suy ra như *"bán lỗ"*, lọc/sắp xếp theo lãi/biên và từ chối dùng cache của người có quyền xem giá vốn.

---

## 5. Hợp Đồng Đề Xuất Quyết Định (`advisor-rules-v1.0`) & Giải Xung Đột

| Mã hành động | Nhãn hiển thị | Quy tắc kích hoạt & Giải xung đột |
|---|---|---|
| `CHECK_EXPIRY_OR_DATA` | **Kiểm tra lô quá hạn / Bổ sung dữ liệu** | Ưu tiên cao nhất khi có lô `EXPIRED` hoặc `EXPIRING_TODAY` (yêu cầu cách ly/kiểm tra — cấm bán). Cũng áp dụng khi thiếu giá vốn/định mức cần thiết để ra quyết định. |
| `CONSIDER_RESTOCK` | **Cân nhắc bổ sung hàng** | Bán tốt/đều VÀ (hết hàng hoặc `sellable + inbound <= reorder_level` hoặc `days_of_cover < 7`) **VÀ KHÔNG có xung đột lô cận hạn nhiều** (`near_expiry_30d_qty < max(reorder_level, 0.5 * on_hand)`). Nếu bán chạy nhưng còn nhiều lô cận hạn → chuyển thành khuyến nghị giải phóng lô cận hạn trước, nêu rõ xung đột `CONFLICT_NEAR_EXPIRY_VS_RESTOCK`. |
| `ADJUST_SELLING_OR_PRICE` | **Điều chỉnh cách bán / Kiểm tra giá** | Bán chậm (còn hàng hiện tại, đủ thời gian quan sát >= 14 ngày, không phải `OUT_OF_STOCK`) HOẶC biên lỗ/mỏng (chỉ áp dụng khi người xem có `finance:view_cost` và có giá vốn hợp lệ). Nguyên nhân chỉ nêu dạng giả thuyết cần kiểm tra. |
| `PAUSE_RESTOCK` | **Tạm dừng nhập / Giảm ưu tiên nhập** | Tồn khả dụng cao (`days_of_cover >= 60` hoặc tồn > 3× `reorder_level` khi nhịp bán yếu) hoặc có lượng lớn hàng cận hạn `<= 30` ngày nhưng bán chậm. Không khuyên ngừng bán hàng còn hạn hợp lệ. |
| `REVIEW_DISCONTINUE` | **Xem xét ngừng kinh doanh** | Chỉ phát sinh khi thỏa đồng thời nhiều tín hiệu: 0 bán hoặc bán rất chậm kéo dài **cả kỳ hiện tại lẫn kỳ liền trước** (tổng >= 60 ngày quan sát), sản phẩm còn tồn > 0 (không phải do hết hàng), không phải hàng mới tạo < 30 ngày, và (nếu có quyền/giá vốn) biên lỗ hoặc đóng góp < 0.2%. Không bao giờ là nút tự xóa/ngừng bán. |
| `CONTINUE_SELL` | **Tiếp tục bán / Theo dõi** | Sức bán ổn định hoặc tăng trưởng tốt, tồn kho an toàn, không có lô quá hạn/cận hạn nghiêm trọng, biên lành mạnh (nếu có quyền & đủ giá vốn). |
| `INSUFFICIENT_EVIDENCE` | **Chưa đủ căn cứ** | Hàng mới (< 14 ngày quan sát), thiếu dữ liệu tồn kho hoặc không đủ mẫu để đưa ra hành động mạnh. |

- **Mức ưu tiên (`priority_level`: `HIGH` | `MEDIUM` | `LOW` + `priority_score` 0–100):** luôn gắn cờ `is_probability_of_success = false`, tuyệt đối không bịa *"độ tin cậy 97%"*.
- **Handoff hành động:** `POST /api/v1/advisor/actions/handoff` gọi trực tiếp `create_decision_proposal` (reusing `recommendations/decision_service.py`) với `idempotency_key` + `pinned_snapshot_id`, yêu cầu quyền `decisions:propose`, luôn tạo ở trạng thái `DRAFT` để người quản lý rà soát/phê duyệt.

---

## 6. Hợp Đồng AI Ngữ Cảnh & Cô Lập Cache

- **0 lượt gọi LLM thụ động** khi mở `/analytics?tab=advisor`, chuyển 5 tab, lọc, phân trang, hover biểu đồ, mở drawer hay resize.
- **Kích hoạt chủ động** qua 6 nút ngữ cảnh chuẩn + câu hỏi nối tiếp qua `POST /api/v1/advisor/ai-explain`.
- **Khóa cache cô lập (`build_scoped_cache_key`):** bắt buộc kết hợp đầy đủ:
  `tenant_id` + `owner_user_id` + `permissions_hash` + `location_scope_hash` + `cost_visibility` + `snapshot_id` + `lot_inventory_fingerprint` (hash của tổng tồn, số lô, `max(updated_at)` của `inventory_lots` & `stock_balances`) + `rule_version` + `advisor_tab` + `filters` + `selected_product_id` + `question_hash`.
- **Hậu kiểm:** Mọi phản hồi đi qua `EvidenceLedger` + `verify_grounded_assistant_output`; không tự gán `VERIFIED_GROUNDED` cho lập luận nhân quả; nếu bị lệch số sẽ bị chặn/hạ trạng thái đúng contract `verifier.py`.
