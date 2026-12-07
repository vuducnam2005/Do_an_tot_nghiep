# Kiến Trúc Dữ Liệu — Operational & Analytical Medallion Lakehouse

> Tài liệu mô tả kiến trúc dữ liệu hai lớp của **Retail Decision AI** được thiết lập ở Phase 02. Đây là mô hình **Lightweight Lakehouse** (DuckDB + Apache Parquet) chạy song song với định hướng Operational Database (PostgreSQL), **chưa phải** Full Production Data Lakehouse phân tán.

---

## 1. Phân Tách Operational Data Layer vs Analytical Data Layer

| Tiêu chí | Operational Data Layer | Analytical Data Layer (Phase 02) |
|---|---|---|
| **Công nghệ** | **PostgreSQL** (`READY` cho Auth/RBAC, Sales, Products, Inventory, Decisions từ `AUTH-09`..`DECISIONS-18`; trước đó `NOT_IMPLEMENTED` trong Phase 01–02) | **Python + DuckDB + Apache Parquet** |
| **Vai trò chính** | Lưu trữ dữ liệu nghiệp vụ giao dịch (sản phẩm, danh mục, đơn hàng, chi tiết đơn, tồn kho, tài khoản/RBAC) | Lưu trữ lịch sử thô, làm sạch, kiểm tra chất lượng, tổng hợp KPI và chuẩn bị dataset phân tích / AI |
| **Đặc điểm truy cập** | OLTP (ghi/cập nhật từng giao dịch nhất quán) | Batch OLAP (đọc cột hàng loạt trên Parquet bằng DuckDB) |
| **Nguyên tắc ranh giới** | DuckDB/Parquet **không thay thế** PostgreSQL cho tác vụ nghiệp vụ | Toàn bộ xử lý phân tích thực hiện theo batch; không chạy pipeline nặng trong request HTTP |

---

## 2. Luồng Dữ Liệu Tổng Thể (Batch Medallion Flow)

```text
DATA SOURCES
  ├─ CSV / Excel (data/demo_sales.csv, data/sources/*)
  ├─ PostgreSQL (kế hoạch phase sau)
  └─ External API (tương lai)
        │
        ▼
[1] DATA INGESTION (services/api/app/data_pipeline/ingestion/bronze.py)
        │  - Tính checksum SHA-256, đếm dòng, cấp batch_id
        │  - Kiểm tra trùng checksum để chạy lại an toàn
        ▼
BRONZE LAYER (data/lake/bronze/sales/batch=<batch_id>/)
  ├─ raw.csv (bản sao nguyên trạng, bất biến)
  └─ bronze_metadata.json + data/metadata/bronze_index.json
        │
        ▼
[2] DATA VALIDATION & CLEANING (validation/rules.py -> transformation/silver.py)
        │  - Chuẩn hóa kiểu dữ liệu, kiểm tra thiếu trường, trùng dòng
        │  - Cách ly bản ghi lỗi vào rejected_records.parquet
        │  - Sinh báo cáo chất lượng & kiểm tra quality gate
        ▼
SILVER LAYER (data/lake/silver/sales/batch=<batch_id>/)
  ├─ valid_sales.parquet
  ├─ rejected_records.parquet
  └─ data/quality/<batch_id>_quality_report.json
        │
        ▼
[3] DATA TRANSFORMATION & AGGREGATION (aggregation/gold.py via DuckDB)
        │  - Tổng hợp sang vùng _staging/<gold_run_id>/
        │  - Đối chiếu chéo bất biến tổng doanh thu / đơn hàng / sản lượng
        │  - Promote atomic sang thư mục Gold hoạt động
        ▼
GOLD LAYER (data/lake/gold/*.parquet + data/metadata/published_gold_manifest.json)
  ├─ daily_revenue.parquet
  ├─ product_performance.parquet
  ├─ category_performance.parquet
  ├─ sales_summary.parquet
  └─ forecasting_dataset.parquet (chỉ tạo khi >= 30 ngày lịch sử)
        │
        ▼
CONSUMERS
  ├─ FastAPI Modular Monolith (/api/v1/dashboard/*, /api/v1/analytics/*, /api/v1/lakehouse/* via DuckDB)
  ├─ Business Analytics & Data Quality Web App (Next.js)
  ├─ AI Context Builder -> Google Gemini API (chuẩn bị Phase 03, bật khi có API key ở phase sau)
  └─ AI Training Datasets (Phase 04 khi dữ liệu đạt ngưỡng READY)
```

---

## 3. Phân Loại Nguồn Dữ Liệu Bắt Buộc

Mọi batch và dataset trong cả 3 tầng đều gắn cờ `data_classification` để không bao giờ trộn lẫn dữ liệu giả lập với dữ liệu thật:

1. `DEMO_SYNTHETIC_DATA`: Dữ liệu giả lập kiểm thử (`data/demo_sales.csv`).
2. `REAL_DATA`: Dữ liệu giao dịch thực tế đã xác nhận nguồn gốc.
3. `EXTERNAL_RESEARCH_DATA`: Tập dữ liệu bán lẻ công khai phục vụ nghiên cứu/đối chứng.

---

## 4. Lưu Trữ Vật Lý & Chính Sách Git

- Mã nguồn pipeline nằm tại `services/api/app/data_pipeline/`.
- Dữ liệu sinh ra (`data/lake/`, `data/metadata/`, `data/quality/`) dùng đường dẫn tương đối thông qua `Settings` / `PipelinePaths` và được loại trừ khỏi Git trong `.gitignore` để tránh đưa file nhị phân phát sinh lên repository.
- Chỉ tệp mẫu nhỏ `data/demo_sales.csv` được theo dõi trong Git phục vụ kiểm thử và tái lập nhanh.

---

## 5. Quản Trị Phiên Chụp, Từ Điển Dữ Liệu & Hướng Tiến Hóa Lakehouse (`LAKE-59` → `LAKE-72`)

- **Kiến trúc hiện hành (`LIGHTWEIGHT_LOCAL_LAKEHOUSE`, `LAKE-59`):**
  - Hệ thống giữ kiến trúc Lightweight Local Lakehouse trên tệp cục bộ + DuckDB + Parquet theo từng `source_namespace` (`iceberg_enabled = False`, `distributed_catalog_enabled = False`).
  - Mỗi đợt xuất bản Gold tạo thư mục phiên bản bất biến `data/lake/gold/versions/<gold_run_id>/` kèm bản ghi dòng chảy `data/metadata/<namespace>/lineage/<gold_run_id>.json` và kiểm chứng SHA-256 + đối chiếu chéo doanh thu/đơn hàng/sản lượng trước khi hoán đổi nguyên tử `published_gold_manifest.json`.
  - Module `services/api/app/modules/lakehouse/` cung cấp danh mục & từ điển trường tiếng Việt gắn với `METRIC-41` (`v1.0.0`), truy vết dòng chảy hai chiều, đọc nhất quán tại thời điểm cũ (`as-of` + đối chiếu chênh lệch), kích hoạt/khôi phục nguyên tử có khóa tư vấn PostgreSQL + kiểm tra lệch dự báo (`SOURCE_MISMATCH`), và kế hoạch bảo lưu (`lakehouse_retention_policies`, `lakehouse_governance_events`) tuyệt đối không sửa các đợt Bronze lịch sử hoặc xóa phiên chụp đang hoạt động / đang được `active_model.json` tham chiếu.
- **Lộ trình nâng cấp phân tán (`LAKE-72`):**
  - Lớp truy cập dữ liệu trong FastAPI được tách qua `AnalyticsDataRepository` và các trình phân giải phiên chụp có kiểm soát đường dẫn để về sau mở rộng sang object storage (S3/MinIO) hoặc định dạng bảng Apache Iceberg trong `LAKE-72` mà không phá vỡ hợp đồng API `/api/v1` dùng chung cho Web App và Mobile App.

---

## 6. Profiling Cột, Hợp Đồng Cấu Trúc Dữ Liệu & Ngưỡng Độ Mới (`QUALITY-42`)

- **Tính điểm chất lượng cùng phiên chụp (`same-batch / same-snapshot`):**
  - Module `services/api/app/modules/quality/` đối chiếu báo cáo kiểm định `{bronze_batch_id}_quality_report.json` của đúng phiên chụp đang hoạt động để tính điểm chất lượng tổng hợp 4 chiều (`0,35 × Hợp lệ dòng + 0,25 × Đầy đủ trường bắt buộc + 0,20 × Không trùng khóa + 0,20 × Tuân thủ hợp đồng`), không trộn mẫu số với các đợt nhập sau đó bị chặn (`halted_batch_alert`).
- **Profiling & bảo toàn điểm ngoại lai:**
  - Đo tỷ lệ rỗng, giá trị riêng biệt/trùng, cực trị, phân vị (`median`, `P95`) và phân phối tần suất bằng DuckDB `read_parquet(..., hive_partitioning=false)`. Mọi điểm ngoại lai thống kê chỉ được gắn cờ quan sát (`outliers_preserved = True`), tuyệt đối không tự động xóa dòng hợp lệ.
- **Hợp đồng cấu trúc có phê duyệt & cổng chặn trước Gold:**
  - Bảng PostgreSQL `data_contract_versions` quản lý phiên bản hợp đồng theo `(source_namespace, dataset_id)` qua luồng đề xuất (`PROPOSED`) và phê duyệt của con người (`ACTIVE` / `SUPERSEDED` / `REJECTED`). Cả `run_medallion_pipeline` và `SalesImportWorker` đều kiểm tra hợp đồng trước khi xuất bản Gold, giữ nguyên phiên Gold đang hoạt động nếu phát hiện thiếu cột bắt buộc, cột lạ chưa duyệt hoặc vượt ngưỡng lỗi/rỗng.
- **Ngưỡng độ mới SLA & Bản nháp gợi ý có duyệt:**
  - `quality_freshness_policies` tách rõ thời điểm xuất bản phiên chụp, thời điểm kiểm định chất lượng, ngày hóa đơn kinh doanh mới nhất và thời điểm đồng bộ nguồn ngoài; `quality_suggestion_drafts` lưu các bản nháp cải thiện chất lượng có dẫn chứng số liệu với ràng buộc `requires_human_approval = True` (không tự động sửa dữ liệu Bronze gốc).
