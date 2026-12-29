# Hỗ Trợ Quyết Định Có Căn Cứ (`DS-06` & `DECISIONS-18`)

> Tài liệu mô tả thiết kế, phạm vi, công thức cảnh báo doanh thu–tồn kho–dự báo, API contract, RBAC và giới hạn dữ liệu của module **Hỗ trợ quyết định** (`/decisions` + `/api/v1/recommendations/*`).

---

## 1. Mục Đích & Phân Định Bản Chất

- **Mục tiêu:** Giúp người quản lý bán lẻ nhận biết kịp thời:
  - Sản phẩm nào bán tốt trong kỳ quan sát nhưng tồn kho hiện tại đang thấp hoặc hết hàng;
  - Mức tồn kho hiện tại so với ngưỡng tối thiểu đã cấu hình (`reorder_point`);
  - Xu hướng bán gần đây và bức tranh dự báo doanh thu ngắn hạn (khi nguồn dữ liệu khớp);
  - Các cảnh báo cần người quản lý xem xét kèm căn cứ số liệu, giới hạn dữ liệu và trạng thái đã xem nội bộ.
- **Tách biệt 3 tầng kỹ thuật:**
  1. **Thống kê mô tả tất định (`RULE_BASED`, `rule_set_version: "decisions-18-v2"`):** Tính trực tiếp từ Sales (Gold/CSV) + Products & Inventory (PostgreSQL). Không gọi đây là AI.
  2. **Dự báo Machine Learning (`ForecastRepository`):** Chỉ đọc kết quả dự báo hiện có khi `status == "READY"` và khớp phân loại dữ liệu, tiền tệ và dấu vân tay/checksum nguồn dữ liệu; tự động chặn bằng guard `SOURCE_MISMATCH` nếu không khớp.
  3. **Diễn giải ngôn ngữ tự nhiên (Google Gemini qua `POST /api/v1/ai/insights`):** Chỉ nhận `AiContextSummary` tổng hợp đã giới hạn kích thước (KPI, tối đa 5 sản phẩm/danh mục, tối đa 5 cảnh báo tồn kho tóm tắt và tóm tắt dự báo nếu hợp lệ) — **không nhận** giao dịch chi tiết (`order_id`), **không** tự ra quyết định.
- **Không tự ra quyết định thay người dùng:** Không tự đặt hàng, không tự thay đổi tồn kho, không tự gửi thông báo, không tự ghi nhận quyết định khi chỉ đọc dữ liệu. Thao tác đánh dấu đã xem / ghi chú nội bộ là tùy chọn thủ công của `manager`/`admin` qua endpoint riêng có RBAC.

---

## 2. Nguồn Dữ Liệu & Kiểm Soát Nhất Quán

1. **Dữ liệu bán hàng (Sales):** Đọc qua `resolve_analytics_repository(settings)` (`GoldDuckDbAnalyticsRepository` hoặc `CsvDemoAnalyticsRepository`).
2. **Danh mục sản phẩm & tồn kho (Products & Inventory):** Đọc từ PostgreSQL (`products`, `product_categories`, `inventory_items`, `inventory_snapshot_records`) theo `source_namespace` bằng truy vấn SQL tham số hóa (read-only).
   - **Tuyệt đối không suy tồn kho từ doanh thu:** Nếu chưa có snapshot tồn kho hoặc chưa kết nối DB vận hành, trạng thái tồn kho trả `NO_INVENTORY_SNAPSHOT` / `NO_PRODUCTS` / `UNAVAILABLE` và không tự suy diễn số tồn.
   - **Kiểm tra khớp nguồn (`SOURCE_MISMATCH`):** Kiểm tra đồng bộ giữa nguồn Sales và Products/Inventory về `data_classification`, `currency` (mặc định `VND`, không tự quy đổi ngoại tệ) và `source_namespace`. Nếu lệch, gắn cờ `provenance_status = "SOURCE_MISMATCH"` và chặn các kết luận suy rộng xuyên nguồn.
3. **Dự báo doanh thu (Forecast):** Đọc từ `ForecastRepository(settings=settings)`. Chỉ hiển thị khoảng dự báo khi `status == "READY"` và không phát hiện sai khác `data_classification`, `currency`, `source_checksum_sha256` / `data_fingerprint`. Ngược lại, trả `forecast_context.status = "SOURCE_MISMATCH"` (hoặc `"NOT_TRAINED"` / `"UNAVAILABLE"`).

---

## 3. Công Thức Tính & Quy Tắc Cảnh Báo (`decisions-18-v2`)

### 3.1. Cửa sổ quan sát, ngày thiếu & số lượng 0

- **Tham số lọc:**
  - `window_days`: `7` (mặc định), `14`, hoặc `30` ngày.
  - `as_of_date`: `YYYY-MM-DD`, mặc định là `available_date_range.end_date` của dữ liệu Sales.
  - `category`: tên danh mục tùy chọn (trim, tối đa `120` ký tự).
  - `q`: từ khóa tìm kiếm sản phẩm theo mã hoặc tên (tùy chọn, tối đa `120` ký tự, xử lý tìm kiếm an toàn không phân biệt hoa thường).
  - `alert_filter`: tùy chọn lọc nhóm cảnh báo (`ALL | ATTENTION | OUT_OF_STOCK | LOW_STOCK | MISSING_DATA | HIGH_STOCK`).
- **Hai kỳ liền kề:**
  - Kỳ hiện tại: `[as_of_date - (W - 1) .. as_of_date]` (`W` ngày lịch).
  - Kỳ liền trước: `[current_start - W .. current_start - 1]` (`W` ngày lịch, không chồng lấn).
- **Xử lý ngày thiếu (Date Gaps):**
  - `observed_days` đếm số ngày thực tế có giao dịch trong cửa sổ `W` ngày. Không tự điền `0` vào ngày thiếu để đánh giá biến động doanh thu kỳ (`R1` yêu cầu `observed_days == W` ở cả hai kỳ; nếu thiếu trả `INSUFFICIENT_DATA`).
  - Với sản phẩm trong kỳ quan sát `W` ngày:
    - `units_sold_in_window`: tổng số lượng bán thực tế trong `[current_start .. current_end]`.
    - `avg_daily_units_sold`: `Decimal(units_sold_in_window) / Decimal(W)` làm tròn 2 chữ số thập phân (`ROUND_HALF_UP`). Hệ thống công khai đồng thời `observed_days / expected_days` của kỳ và ghi rõ giới hạn nếu `observed_days < W`.
- **Xử lý sản phẩm có số lượng bán = 0 (`units_sold_in_window == 0`):**
  - `avg_daily_units_sold = 0.0`, `estimated_days_of_cover = null` (tránh chia cho 0, hiển thị `"Chưa phát sinh bán trong kỳ"`).
- **Số ngày đủ bán ước tính (`estimated_days_of_cover`, tham khảo):**
  - Chỉ tính khi `has_inventory_snapshot == True`, `on_hand_quantity is not None`, và `units_sold_in_window > 0`:
    - Nếu `on_hand_quantity == 0` -> `0.0` ngày.
    - Nếu `on_hand_quantity > 0` -> `round(on_hand_quantity / (units_sold_in_window / W), 1)`.
  - Đây là **chỉ số tham khảo tuyến tính** theo nhịp bán trung bình của cửa sổ `W` ngày, không phải dự báo ML và không tính mùa vụ.

### 3.2. Phân loại cảnh báo sản phẩm – tồn kho (Chỉ xét sản phẩm `ACTIVE` hoặc sản phẩm có phát sinh bán)

| Mã cảnh báo (`alert_type`) | Mức độ (`severity`) | Điều kiện kích hoạt | Nhãn hiển thị tiếng Việt |
|---|---|---|---|
| `OUT_OF_STOCK_WITH_DEMAND` | `CRITICAL` | Snapshot hợp lệ, `status == 'ACTIVE'`, `on_hand_quantity == 0`, và `units_sold_in_window > 0` | Hết hàng nhưng đang có sức mua |
| `OUT_OF_STOCK` | `WARNING` | Snapshot hợp lệ, `status == 'ACTIVE'`, `on_hand_quantity == 0`, và `units_sold_in_window == 0` | Đã hết tồn kho |
| `HIGH_DEMAND_LOW_STOCK` | `CRITICAL` | Snapshot hợp lệ, `status == 'ACTIVE'`, `0 < on_hand_quantity <= reorder_point`, `units_sold_in_window > 0`, và (`estimated_days_of_cover <= 7` hoặc `units_sold_in_window >= on_hand_quantity` hoặc thuộc nhóm đóng góp doanh thu cao) | Bán tốt nhưng tồn kho thấp |
| `BELOW_REORDER_POINT` | `WARNING` | Snapshot hợp lệ, `status == 'ACTIVE'`, `reorder_point is not None`, `0 < on_hand_quantity <= reorder_point` (chưa chạm ngưỡng `HIGH_DEMAND_LOW_STOCK`) | Tồn kho dưới ngưỡng tối thiểu |
| `MISSING_PRODUCT_DATA` | `INSUFFICIENT_DATA` | Sản phẩm phát sinh bán trong kỳ nhưng thiếu trong danh mục `products`, hoặc thiếu snapshot tồn kho, hoặc thiếu `reorder_point` khi còn tồn (`on_hand_quantity > 0`) | Chưa đủ dữ liệu để đối chiếu ngưỡng |
| `SLOW_MOVING_HIGH_STOCK` | `INFO` | Snapshot hợp lệ, `status == 'ACTIVE'`, `on_hand_quantity > 0`, (`reorder_point is None` hoặc `on_hand_quantity > reorder_point * 3`), và (`units_sold_in_window == 0` hoặc `estimated_days_of_cover >= 60`) | Tồn kho cao so với sức bán gần đây |
| `HEALTHY` | `INFO` | Snapshot hợp lệ, `status == 'ACTIVE'`, `reorder_point is not None`, `on_hand_quantity > reorder_point`, không rơi vào `SLOW_MOVING_HIGH_STOCK` | Tồn kho ổn định |

- **Số lượng đề xuất nhập hàng (`suggested_order_quantity`):**
  - Theo quy tắc nghiệp vụ, `cost_price`, `reorder_point`, `safety_stock`, `lead_time` là các **giả định chưa xác nhận**; hiện chưa có cấu hình `safety_stock` và `lead_time` nhà cung cấp được phê duyệt.
  - Vì vậy `suggested_order_quantity` luôn trả `null` và `suggested_order_note` trả **`"Chưa đủ thông tin để đề xuất"`** (hệ thống không tự bịa số lượng đặt hàng). Khi có `reorder_point`, hệ thống chỉ hiển thị `threshold_gap = max(0, reorder_point - on_hand_quantity)` là *mức chênh lệch so với ngưỡng tối thiểu tham khảo*.

### 3.3. Ba quy tắc tổng hợp theo kỳ (`R1`, `R2`, `R3` — kế thừa tương thích `DS-06`)

| Mã | Tên quy tắc | Ngưỡng kích hoạt | Điều kiện đánh giá |
|---|---|---|---|
| `R1` | `REVENUE_DECLINE` | `<= -10%` | Cả 2 kỳ có `observed_days == window_days`, cùng `currency`/provenance và `previous_revenue > 0` |
| `R2` | `PRODUCT_REVENUE_CONCENTRATION` | `>= 40%` | `current_period.total_revenue > 0`; tie-break tất định `(-revenue, product_id, product_name, category)` |
| `R3` | `CATEGORY_REVENUE_CONCENTRATION` | `>= 60%` | `current_period.total_revenue > 0` và không bật lọc `category`; tie-break `(-revenue, category)` |

---

## 4. API Contract & RBAC

| Endpoint | Phương thức | Quyền RBAC | Mô tả |
|---|---|---|---|
| `/api/v1/recommendations/overview` | `GET` | `decisions:view` (`admin`, `manager`, `analyst`, `viewer`) | Trả tổng hợp 2 kỳ, `R1–R3`, tóm tắt tồn kho, danh sách cảnh báo sản phẩm có căn cứ & giới hạn, tóm tắt dự báo (nếu khớp dấu vân tay), và trạng thái đã xem mới nhất (read-only, không ghi DB) |
| `/api/v1/recommendations/reviews` | `POST` | `decisions:acknowledge` (`admin`, `manager`) | Lưu thủ công trạng thái đã xem (`ACKNOWLEDGED`) và ghi chú rà soát nội bộ cho một mã cảnh báo sản phẩm hoặc tổng quan kỳ vào PostgreSQL (`decision_alert_reviews`). Không thay đổi tồn kho/đơn hàng |
| `/api/v1/ai/insights` | `POST` | `assistant:use` (`admin`, `manager`, `analyst`) | Hỗ trợ `context_scope: "analytics" \| "decisions"` (mặc định `"analytics"`). Khi `"decisions"`, đính kèm ngữ cảnh tổng hợp tồn kho & cảnh báo giới hạn tối đa 5 mục + tóm tắt dự báo (chỉ khi khớp nguồn); không gửi raw transactions |

- **Lỗi chuẩn hóa:** `401 AUTHENTICATION_REQUIRED`, `403 PASSWORD_CHANGE_REQUIRED`, `403 ROLE_PERMISSION_DENIED`, `422 VALIDATION_ERROR`, `503 LAKEHOUSE_NOT_READY`, `503 DATA_SOURCE_UNAVAILABLE`, `503 DECISION_CONTEXT_INVALID`, `503 DATABASE_UNAVAILABLE`, và các mã lỗi fail-closed của AI (`503/504/429/502`).

---

## 5. Giới Hạn Dữ Liệu Hiện Tại

- `cost_price`, `reorder_point`, `safety_stock`, `lead_time` là **giả định kỹ thuật chưa được doanh nghiệp phê duyệt**; chưa có `safety_stock` và `lead_time` nên chưa tính số lượng nhập hàng đề xuất.
- Không có dữ liệu hoàn/hủy, chiết khấu, VAT và không có đơn vị đặt hàng tối thiểu (MOQ) từ nhà cung cấp.
- Dự báo ML ở mức tổng doanh thu toàn cửa hàng (chưa dự báo theo từng SKU); khi dữ liệu nguồn thay đổi so với mô hình đã huấn luyện, hệ thống khóa dự báo với guard `SOURCE_MISMATCH`.
- Trên DB hiện hành (`retail_decision_ai`), toàn bộ `120` sản phẩm, `8.537` đơn vị tồn kho và `1.800` đơn hàng vẫn giữ phân loại `DEMO_SYNTHETIC_DATA`.


## 6. FORECAST-19 — Đồng bộ source và scope

ForecastRepository kiểm source identity riêng khỏi checksum binary/Parquet. Gold analytics trả `source_fingerprint` từ snapshot đã pin; decisions so fingerprint đó với forecast để không trộn hai snapshot nếu nguồn đổi trong một request. Guard `SOURCE_MISMATCH` giữ nguyên; khi thiếu forecast, cảnh báo doanh thu/tồn kho vẫn được tính độc lập.

Forecast chỉ là tổng doanh thu snapshot mới nhất. Bộ lọc `category`, `q` hoặc `as_of_date` khác ngày cuối dữ liệu làm `forecast_context=UNAVAILABLE` với số dự báo null, thay vì trình bày như dự báo của subset. Assistant analytics toàn kỳ không filter được đính kèm forecast_summary có `scope=overall_revenue`; scope có ngày/danh mục lọc không được nhận con số tổng thể. Gemini chỉ diễn giải số đã được Backend kiểm tra, không tạo forecast hoặc số lượng nhập.

---

## 7. Bảng quyết định Nhập – Xuất – Điều phối (`UI-DECISION-CORE`, 2026-12-25)

Màn **Hỗ trợ quyết định** (`/decisions`) mở ra danh sách việc cần làm, mỗi thẻ là một mặt hàng ở một chi nhánh. Cùng một bảng này cấp số liệu cho chuông thông báo, Tổng quan và Dự báo, nên các màn không lệch nhau.

| Loại thẻ | Khi nào hiện | Duyệt thì tạo ra |
|---|---|---|
| Sắp hết hàng | Phần Đề xuất nhập hàng tính ra cần chuyển hoặc mua, hoặc tồn không đủ bán hết kỳ đang xem. Gấp khi đã hết hàng hoặc đủ bán không quá 3 ngày | Phiếu chuyển kho nháp `CK-…` và/hoặc đơn mua nháp `DMH-…` |
| Nhu cầu tăng vọt | Bán tăng từ 50% so với kỳ trước, có ít nhất 5 đơn vị trong 3 đơn. Bỏ qua khi tồn vẫn đủ trên 60 ngày ở nhịp bán mới | Phiếu nháp nếu cần bù hàng; nếu không, việc nâng mức tồn tối thiểu |
| Tồn cao hoặc cận hạn | Cửa hàng còn đủ bán từ 60 ngày, hoặc không bán được mà tồn gấp ba mức tối thiểu, hoặc có lô hết hạn trong 30 ngày | Việc xả hàng cho người phụ trách |
| Biên lãi mỏng | Biên gộp 30 ngày dưới 15% hoặc âm | Việc rà soát giá |

- Hai ngưỡng 3 ngày và 50% lấy từ quy tắc `STOCKOUT_IMMINENT` và `HIGH_DEMAND_SURGE` ở màn Cảnh báo. Quản trị đổi ở đó thì bảng đổi theo.
- Mọi con số do Backend tính. Số lượng cần bù dùng lại phép tính của phần Đề xuất nhập hàng, có trừ hàng đang về và phiếu nháp đang mở. Không chia doanh thu cho giá bán để đoán số lượng.
- Duyệt chỉ tạo phiếu nháp hoặc việc cần làm, và gửi một chính sách cho quản lý của đúng cơ sở đó (từ 2026-12-26). Chính sách và phiếu nằm trong cùng một giao dịch: một bên lỗi thì cả hai không được ghi. Kho chỉ thay đổi khi phiếu được xử lý ở màn kho và mua hàng.
- Mỗi lần duyệt có khóa chống lặp và nhật ký. Hai người cùng bấm thì người sau nhận lại phiếu của người trước.
- Quản lý chi nhánh chỉ thấy chi nhánh mình và chỉ gửi duyệt. Tài khoản không có `finance:view_cost` không nhận giá vốn, tiền mua và biên lãi từ API.
- Mở hoặc tải lại màn không gọi AI trả phí.

| Endpoint | Phương thức | Quyền |
|---|---|---|
| `/api/v1/decisions/policy-board` | `GET` | `decisions:view` và `inventory:view` |
| `/api/v1/decisions/policy-board/evidence` | `GET` | như trên |
| `/api/v1/decisions/policy-board/pipeline` | `GET` | như trên |
| `/api/v1/decisions/policy-board/approve` | `POST` | `decisions:approve` và `inventory:adjust` (`admin`, `manager`) |
| `/api/v1/decisions/policy-board/submit` | `POST` | `decisions:propose` |

**Quét cảnh báo tự động:** cứ ba giờ một lần, chỉ quét hai loại sắp hết hàng và nhu cầu tăng vọt. Quét đầy đủ vẫn do quản lý bấm hoặc đặt lịch, vì phần dò bất thường còn gắn mức nghiêm trọng cho mặt hàng bán chậm bỗng bán được 3–4 đơn vị.
