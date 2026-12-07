# Kỳ Vọng Số Học Độc Lập (Golden Expectations & Oracles) — `QA-46A` (`QA46_20261128_1548`)

> Mọi con số dưới đây được tính toán độc lập bằng truy vấn DuckDB trực tiếp trên tệp Parquet tầng Gold, truy vấn SQL chỉ đọc trên PostgreSQL và công thức `Decimal` (`ROUND_HALF_UP` cho VND), làm chuẩn đối chiếu khách quan cho các màn hình, biểu đồ, tooltip và tệp xuất trên trình duyệt.

## 1. Chuẩn Số Liệu Toàn Kỳ Trên Nguồn Chuẩn `student_retail_v2_1` (`2024-11-24` .. `2026-11-23`)

| Chỉ số / Thực thể | Giá trị chuẩn độc lập | Định dạng hiển thị kỳ vọng trên UI tiếng Việt | Nguồn tính độc lập |
|---|---:|---|---|
| Tổng doanh thu gộp (`gross_revenue`) | `4618756400` VND | `4.618.756.400 ₫` (rút gọn: `4,6 tỷ`) | `SUM(daily_revenue.revenue)` == `sales_summary.total_revenue` (`ORA-GOLD-001`) |
| Số đơn hàng duy nhất (`distinct_orders`) | `41136` đơn | `41.136` | `sales_summary.total_orders` == `COUNT(*)` trên `sales_orders` |
| Tổng sản lượng bán (`units_sold`) | `181756` đơn vị | `181.756` | `SUM(daily_revenue.quantity_sold)` |
| Giá trị đơn hàng trung bình (`AOV`) | `112280` VND (`4618756400 / 41136 = 112280.15...`) | `112.280 ₫` | Làm tròn nguyên `ROUND_HALF_UP` VND |
| Tổng dòng giao dịch hợp lệ (`valid_sales`) | `126465` dòng | `126.465 dòng giao dịch` (phải tách bạch với `41.136` đơn) | `sales_summary.total_valid_records` |
| Số ngày chuỗi thời gian liên tục | `730` ngày | `24/11/2024 – 23/11/2026` (`730` ngày, `0` ngày trống) | `COUNT(*)` trên `daily_revenue.parquet` |
| Top 1 sản phẩm theo doanh thu | `DA22-P-0052` (`Gạo thơm túi 5kg`) | SL `1.976` · Doanh thu `285.627.400 ₫` | `product_performance.parquet` |
| Top 2 sản phẩm theo doanh thu | `DA22-P-0025` (`Bánh quy bơ 120g`) | SL `8.625` · Doanh thu `223.141.400 ₫` | `product_performance.parquet` |
| Top 3 sản phẩm theo doanh thu | `DA22-P-0087` (`Sữa tắm chai 250ml`) | SL `2.550` · Doanh thu `199.465.000 ₫` | `product_performance.parquet` |
| Top 4 sản phẩm theo doanh thu | `DA22-P-0050` (`Gạo trắng túi 5kg`) | SL `2.399` · Doanh thu `195.039.300 ₫` | `product_performance.parquet` |
| Top 5 sản phẩm theo doanh thu | `DA22-P-0085` (`Dầu gội chai 180ml`) | SL `3.391` · Doanh thu `193.562.400 ₫` | `product_performance.parquet` |
| Top 1 danh mục theo tỷ trọng | `Gạo và ngũ cốc đóng gói` | `18,9%` tổng doanh thu | `category_performance.parquet` |
| Ánh xạ doanh thu chi nhánh vật lý (`D09`) | `0` VND đã gán / `4.618.756.400` VND chưa gán | `Chưa áp dụng (0,0%)` (không lấy tồn kho làm doanh thu) | `org_channel_location_mappings` trống trên dữ liệu lịch sử |
| Tổng tồn kho khả dụng (`student_retail_v2_1`) | `4039` đơn vị (`360` dòng) | `4.039` (`Độ phủ giá vốn: 0,0%`, lợi nhuận gộp `Chưa đủ giá vốn` / `null`) | `SUM(stock_balances.on_hand_quantity)` |
| Sai số dự báo Holdout WAPE (`H=7`) | `~12,04%` – `14,31%` tùy phạm vi | Hiển thị đúng `WAPE` / sai số kỳ kiểm định, tuyệt đối không đổi thành `97,4%` hay `100% - WAPE` | `suite_20261125_015345_081834_325dda` |

## 2. Chuẩn Toán Học Kế Toán Kho – Mua – Bán – Trả – Điều Chuyển (Fixture Chuẩn)

- **Bình quân gia quyền liên hoàn (`WAVG`):** Tồn đầu kỳ `10` đơn vị @ `60.000 ₫` + Nhập kho `10` đơn vị @ `80.000 ₫` => Tồn `20` đơn vị, giá vốn bình quân = `(600.000 + 800.000) / 20 = 70.000 ₫/đơn vị`.
- **Xuất bán POS (`3` sp A @ `100.000 ₫` + `2` sp B @ `50.000 ₫`, giá vốn B = `20.000 ₫`):**
  - `1` đơn hàng duy nhất, sản lượng `5`, doanh thu gộp = `400.000 ₫`, giá vốn (`COGS`) = `3*70.000 + 2*20.000 = 250.000 ₫`, lợi nhuận gộp = `150.000 ₫`; tồn còn `A=17`, `B=18`.
- **Khách trả hàng bán lại được (`1` sp A):**
  - Hoàn `100.000 ₫`, đảo giá vốn lịch sử `70.000 ₫` -> doanh thu thuần sau trả = `300.000 ₫`, giá vốn thuần = `180.000 ₫`, lợi nhuận gộp thuần = `120.000 ₫`, tồn `A=18` (doanh thu gộp gốc của hóa đơn vẫn là `400.000 ₫`).
- **Điều chuyển kho (`2` sp A từ Kho 1 sang Kho 2):**
  - Lúc xuất (`DISPATCHED`): Kho 1 tồn tại quầy `16`, hàng đang đi đường `2`, Kho 2 tồn `5` -> tổng hàng sở hữu không đổi (`23`), và bể giá vốn `2 * 70.000 = 140.000 ₫` phải đi theo hàng (đối chiếu trực tiếp với lỗi `V45-0001`).
