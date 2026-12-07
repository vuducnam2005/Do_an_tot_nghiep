# Dữ Liệu Mẫu (`data/demo_sales.csv`)

> **Phân loại dữ liệu:** `DEMO_SYNTHETIC_DATA` (Dữ liệu giả lập phục vụ phát triển và kiểm thử Phase 01).
> **Cảnh báo:** Đây **không phải** số liệu kinh doanh thực tế của doanh nghiệp và **không dùng** để huấn luyện mô hình dự báo AI chính thức.

---

## 1. Cấu Trúc File `demo_sales.csv`

| Tên cột | Kiểu dữ liệu | Mô tả | Ví dụ |
|---|---|---|---|
| `order_id` | `string` | Mã đơn hàng (một đơn hàng có thể gồm nhiều dòng sản phẩm) | `ORD-1001` |
| `order_date` | `YYYY-MM-DD` | Ngày phát sinh giao dịch mẫu | `2026-11-01` |
| `product_id` | `string` | Mã SKU sản phẩm | `SKU-001` |
| `product_name` | `string` | Tên sản phẩm bán lẻ | `Cà phê rang xay Phin Truyền Thống 500g` |
| `category` | `string` | Nhóm ngành hàng | `Đồ uống` |
| `quantity` | `integer (> 0)` | Số lượng bán trong dòng đơn hàng | `4` |
| `unit_price` | `number (>= 0)` | Đơn giá tính theo VND | `135000` |
| `channel` | `string` | Kênh/cửa hàng phát sinh mẫu | `Cửa hàng Q1` |

## 2. Quy Ước Tính Toán Demo Phase 01

Quy ước tạm thời áp dụng trong `services/api`:
- **Doanh thu dòng:** `quantity × unit_price` (đơn vị: VND)
- **Tổng doanh thu mẫu:** Tổng doanh thu dòng trên toàn bộ bản ghi hợp lệ
- **Số đơn hàng mẫu:** Số lượng `order_id` duy nhất
- **Số lượng sản phẩm đã bán:** Tổng `quantity`
- **Top sản phẩm bán chạy:** Tổng hợp theo `product_id`, sắp xếp giảm dần theo tổng doanh thu (nếu bằng nhau, ưu tiên số lượng bán lớn hơn)

Các định nghĩa KPI chính thức cho doanh nghiệp thật (ví dụ doanh thu thuần sau chiết khấu/hoàn hủy/VAT) được ghi nhận là giả định cần xác nhận trong [docs/UNCONFIRMED_REQUIREMENTS.md](file:///d:/luufilecode/DoAnTotNghiep/docs/UNCONFIRMED_REQUIREMENTS.md).

## 3. Cấu Trúc Medallion Lakehouse (Phase 02)

Từ Phase 02, khi chạy CLI `python -m app.data_pipeline.cli run --source data/demo_sales.csv`:
- `data/lake/bronze/`: Lưu bản sao nguyên trạng + metadata batch.
- `data/lake/silver/`: Lưu `valid_sales.parquet` và `rejected_records.parquet`.
- `data/lake/gold/`: Lưu `daily_revenue.parquet`, `product_performance.parquet`, `sales_summary.parquet` (và `forecasting_dataset.parquet` khi đạt `>= 30` ngày).
- `data/metadata/` & `data/quality/`: Lưu manifest publish, lineage và báo cáo chất lượng.

> Các thư mục `data/lake/`, `data/metadata/` và `data/quality/` là dữ liệu sinh ra khi chạy pipeline nên được bỏ qua khỏi Git trong `.gitignore`. Chi tiết xem tại [docs/DATA_ARCHITECTURE.md](file:///d:/luufilecode/DoAnTotNghiep/docs/DATA_ARCHITECTURE.md) và [docs/DATA_DICTIONARY.md](file:///d:/luufilecode/DoAnTotNghiep/docs/DATA_DICTIONARY.md).
