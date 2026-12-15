# Quy hoạch Dashboard Tổng quan, Bộ lọc và Báo cáo Excel Quản trị (2026-12-15)

## 1. Sơ đồ bố cục mặc định của Dashboard (`/dashboard`)

```text
+---------------------------------------------------------------------------------------------------+
| A. ĐẦU TRANG: "Tổng quan kinh doanh" | Phạm vi (Chi nhánh · Kỳ dữ liệu · Mốc cập nhật)            |
|    Hành động chính: [Làm mới] [Xuất báo cáo v] [Cố vấn kinh doanh ->] [Tùy chỉnh v]               |
+---------------------------------------------------------------------------------------------------+
| B. BỘ LỌC (nháp tách biệt đã áp dụng):                                                            |
|    Hàng chính: [Kỳ dữ liệu v] [Chi nhánh v] [Đối chiếu v] [Bộ lọc khác (N) v] [Áp dụng] [Đặt lại] |
|    Cảnh báo nháp (chỉ hiện khi form != đã áp dụng) + Dải chip bộ lọc đã áp dụng (bấm X để gỡ)     |
+---------------------------------------------------------------------------------------------------+
| C. DẢI CHỈ SỐ CHÍNH (4–6 KPI theo quyền & dữ liệu, 1 hàng desktop):                               |
|    [Doanh thu thuần (Hero)] [Số đơn hàng] [Số lượng bán] [Giá trị đơn TB]                         |
|    [Lãi gộp*]               [Biên lãi gộp*]          (* chỉ hiện khi có finance:view_cost)        |
+---------------------------------------------------------------------------------------------------+
| D. XU HƯỚNG & CƠ CẤU (8 + 4 cột desktop):                                                         |
|    [Biểu đồ xu hướng: Doanh thu / Đơn hàng / Số lượng]  | [Cơ cấu: Nhóm hàng / Kênh bán]          |
|    (Thực tế · Đối chiếu · Dự báo hợp lệ)                | (Thanh ngang ưu tiên khi >5 nhóm + Bảng)|
+---------------------------------------------------------------------------------------------------+
| E. ĐỘNG LỰC KINH DOANH (7 + 5 cột desktop):                                                       |
|    [Mặt hàng: Đóng góp cao | Giảm mạnh / Bán chậm]      | [Chi nhánh nổi bật / cần chú ý]         |
|    (5–10 dòng, tỷ trọng trên toàn phạm vi lọc, Xem all) | (khi có org:view & dữ liệu, Xem tất cả) |
+---------------------------------------------------------------------------------------------------+
| F. RỦI RO & VIỆC ƯU TIÊN + G. TRỢ LÝ AI:                                                          |
|    [Tóm tắt rủi ro (Thiếu hàng · Dư tồn · Cận/Quá hạn · Biên thấp/âm*) + Việc ưu tiên]            |
|    Ghi tách rõ ngày mốc tồn kho/hạn dùng với kỳ doanh thu · Không lặp cảnh báo                    |
|    [Khối gọn G. "Giải thích tình hình kinh doanh" -> mở panel AI gắn cạnh, 0 gọi tự động]         |
+---------------------------------------------------------------------------------------------------+
| KHU CHUYÊN SÂU THEO NHU CẦU (thu gọn mặc định, tải lười khi bấm): Mục tiêu/Biến động · Chất lượng |
+---------------------------------------------------------------------------------------------------+
```

## 2. Ma trận Widget — Nguồn dữ liệu — Bộ lọc — Phân quyền

| Khối / Widget | Nguồn API (tái sử dụng) | Bộ lọc tác động | Phân quyền bắt buộc | Chính sách tải & cô lập |
| --- | --- | --- | --- | --- |
| A. Đầu trang & phạm vi | `analytics/overview`, `org/locations`, `quality/overview` (nhẹ) | Tất cả bộ lọc đã áp dụng | `dashboard:view` | Hiện ngay sau Tier 1; công cụ ít dùng nằm trong menu `Tùy chỉnh` |
| B. Bộ lọc chuẩn hóa | `analytics/overview` (options), `org/locations` | `start_date`, `end_date`, `location_id`, `compare_mode`, `category`, `product_id`, `channel`, `grain` | `analytics:view`, `org:view` (chi nhánh) | Chỉ áp dụng khi bấm `Áp dụng`/Enter/gỡ chip; URL History API (0 `_rsc`) |
| C. 4 KPI doanh số (`Doanh thu`, `Đơn`, `SL`, `AOV`) | `POST /api/v1/metrics/query` | Tất cả 8 bộ lọc | `analytics:view` | Tier 1 (ưu tiên cao nhất), hủy request cũ bằng `AbortController` |
| C. 2 KPI lợi nhuận (`Lãi gộp`, `Biên lãi gộp`) | `GET /api/v1/advisor/overview` (tái sử dụng cache watermark Backend) | `start_date`, `end_date`, `compare_mode`, `location_id`, `category`, `q` | `analytics:view` + `finance:view_cost` | Ẩn hoàn toàn nếu thiếu `finance:view_cost`; thiếu giá vốn hiển thị `Chưa đủ giá vốn`, không ép `0` |
| D1. Biểu đồ Xu hướng | `POST /api/v1/metrics/query` + `forecast/scoped/latest` (nếu phạm vi hợp lệ) | Tất cả bộ lọc + chuyển chỉ số `Doanh thu/Đơn/SL` tại client | `analytics:view`, `forecasting:view` (nhánh dự báo) | Đổi chỉ số 0 request mạng; dự báo chỉ hiện khi phạm vi hợp lệ & mô hình `READY` |
| D2. Biểu đồ Cơ cấu (Nhóm hàng / Kênh bán) | `analytics/overview` (`category_breakdown` + `channel_breakdown`) | Tất cả bộ lọc | `analytics:view` | Đổi góc nhìn tại client; thanh ngang mặc định khi `>5` nhóm; nhóm `Khác` đối soát 100% |
| E1. Động lực sản phẩm (Đóng góp cao / Giảm mạnh & bán chậm) | `analytics/overview` (`product_breakdown`) + `advisor/overview` (`slow_or_declining_items` / `top_products`) | Tất cả bộ lọc đã áp dụng | `analytics:view` | Hiển thị 5–10 dòng; tỷ trọng chia cho tổng doanh thu toàn phạm vi lọc |
| E2. Chi nhánh nổi bật / cần chú ý | `GET /api/v1/analytics/branch-overview` | `start_date`, `end_date`, `compare_mode`, `category`, `channel`, `location_id` | `analytics:view` + `org:view` | Tải bất đồng bộ không chặn KPI; tách phần chưa gán chi nhánh nếu có |
| F. Rủi ro & Việc ưu tiên hợp nhất | `GET /api/v1/advisor/overview` + `decisions/overview` (gộp khử trùng) | `start_date`, `end_date`, `location_id`, `category` | `analytics:view` + `inventory:view` (tồn/hạn) + `finance:view_cost` (biên) | Ghi tách ngày mốc tồn/hạn; 1 cảnh báo chỉ hiện 1 lần; mỗi mục có link đích thật |
| G. Giải thích tình hình kinh doanh (AI) | `POST /api/v1/advisor/ai-explain` qua `AdvisorAiPanel` | Giữ đúng kỳ, chi nhánh, nhóm hàng, quyền xem giá vốn đã áp dụng | `assistant:use` + `analytics:view` | 0 lệnh gọi LLM thụ động; mở panel bên cạnh; lỗi/chậm không chặn Dashboard |
| Khu chuyên sâu (thu gọn) | `analytics/deep-dive`, `targets`, `quality/overview` | Bộ lọc đã áp dụng | Tương ứng từng phân hệ | Chỉ tải khi người dùng chủ động mở tab |

## 3. Thiết kế Báo cáo Excel Quản trị (`report_type = "executive_overview"`)

- **Thư viện:** `XlsxWriter==3.2.2` (pure Python, 0 transitive dependency, hỗ trợ biểu đồ Excel chỉnh sửa được, `write_formula` kèm cached value, date serial thật, AutoFilter, conditional formatting, freeze panes, print setup/footer, tách biệt hoàn toàn với writer phẳng cũ cho CSV/báo cáo đơn giản).
- **Quyền & phạm vi:** Yêu cầu `analytics:view`; các sheet/cột giá vốn-lãi gộp chỉ tạo khi có `finance:view_cost`; sheet `Chi nhánh` chỉ tạo khi có `org:view` và phù hợp phạm vi; sheet `Tồn kho & hạn dùng` chỉ tạo khi có `inventory:view`. Mọi truy vấn tôn trọng `UserLocationScope` (`SCOPED` không bao giờ rò rỉ chi nhánh ngoài quyền).
- **Đối chiếu phiên bản:** Dùng chung `GET /api/v1/reports/preview?report_type=executive_overview` lấy `snapshot_token` rồi truyền `expected_snapshot_token` vào `GET /api/v1/reports/export.xlsx` (trả `409 REPORT_SNAPSHOT_CHANGED` nếu dữ liệu thay đổi giữa lúc xem và xuất), hỗ trợ `record_history=true` và job nền `POST /api/v1/reports/exports`.
- **Cấu trúc tối đa 8 sheet** (tên sheet chuẩn tiếng Việt hợp lệ <= 31 ký tự, không tạo sheet rỗng giả):
  1. `Tổng quan` (tắt gridlines, banner thương hiệu `#102A43`/`#2457D6`/`#0F766E`, phạm vi lọc, thời điểm tạo `Asia/Ho_Chi_Minh`, thẻ KPI, biểu đồ đường Xu hướng + biểu đồ thanh Cơ cấu nhóm hàng, điểm chú ý có căn cứ, link nội bộ đến từng sheet).
  2. `Xu hướng` (ngày Excel thực hoặc kỳ tuần/tháng, Doanh thu, Đơn hàng, Số lượng, AOV bằng công thức có cached value, đối chiếu kỳ trước + biến động, conditional formatting, biểu đồ đường gắn trực tiếp với dữ liệu sheet).
  3. `Sản phẩm` (đủ toàn bộ SP sau lọc <= 5.000 dòng, mã SP dạng text bảo toàn số 0 đầu, Doanh thu, Số lượng, Số đơn, Tỷ trọng trên tổng phạm vi, So kỳ, Phân nhóm sức bán, cột Giá vốn/Lãi gộp/Biên lãi theo quyền; dòng Tổng cuối bảng tính lại biên = tổng lãi gộp / doanh thu có giá vốn, không cộng số đơn SP thành tổng đơn).
  4. `Nhóm hàng` (đóng góp nhóm hàng đối soát 100%, Doanh thu, Số lượng, Tỷ trọng, Lãi gộp/Biên theo quyền, biểu đồ thanh ngang xếp hạng).
  5. `Chi nhánh` (khi có `org:view`, kèm dòng `Chưa gán chi nhánh` nếu có để tổng khớp 100%, Doanh thu, Đơn, Số lượng, Tăng trưởng, Lãi gộp theo quyền).
  6. `Tồn kho & hạn dùng` (khi có `inventory:view`, ghi rõ ngày mốc tồn/hạn tách khỏi kỳ bán hàng; chi tiết tồn/độ phủ/lô nếu có dữ liệu, hoặc thông báo trạng thái trung thực khi `stock_balances=0` / `inventory_lots=0`).
  7. `Việc ưu tiên` (mức ưu tiên, đối tượng, chi nhánh, lý do & số liệu căn cứ, hành động đề xuất, giới hạn cần kiểm tra).
  8. `Thông tin báo cáo` (toàn bộ bộ lọc đã áp dụng, định nghĩa ngắn chỉ số, quy tắc làm tròn/đơn vị, giới hạn dữ liệu, thời điểm/phiên bản từng nguồn và `snapshot_token` đối chiếu).
