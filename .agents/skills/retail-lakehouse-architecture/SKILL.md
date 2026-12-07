---
name: retail-lakehouse-architecture
description: >
  Thiết kế kiến trúc Medallion Data Lakehouse (Bronze -> Silver -> Gold),
  tách biệt Operational Data Layer (PostgreSQL) với Analytical Data Layer
  (DuckDB + Apache Parquet), quản trị metadata, data lineage và lộ trình nâng cấp.
---

# Retail Lakehouse Architecture

## 1. Trigger Conditions (Khi nào được kích hoạt)

Kích hoạt skill này khi:
- Thiết kế hoặc điều chỉnh cấu trúc tầng lưu trữ `Bronze / Silver / Gold`.
- Phân định ranh giới dữ liệu giữa PostgreSQL (Operational) và DuckDB/Parquet (Analytical).
- Thiết kế metadata manifest, `data_classification`, `lineage` truy vết từ Gold → Silver → Bronze → Source.
- Đánh giá ngưỡng cần thiết để nâng cấp từ Lightweight Lakehouse lên table format (Apache Iceberg) hoặc object storage.

### Ví dụ kích hoạt
- *"Thiết kế cấu trúc metadata và data lineage nối Gold datasets về Bronze batch."*
- *"Cập nhật kiến trúc tách biệt lớp Operational (PostgreSQL) và Analytical (DuckDB + Parquet)."*
- *"Xác định giới hạn của Lightweight Lakehouse hiện tại và điều kiện nâng cấp lên Iceberg."*

## 2. Required Inputs

- Kiến trúc hệ thống hiện tại trong `docs/ARCHITECTURE.md` và `docs/DATA_ARCHITECTURE.md`.
- Cấu trúc mã nguồn thực tế trong `services/api/app/`.
- Tài liệu lộ trình và ràng buộc Phase trong `AGENTS.md`.

## 3. Workflow (Các bước xử lý)

1. **Phân định Operational vs Analytical:**
   - Giữ PostgreSQL làm nguồn dữ liệu giao dịch/nghiệp vụ chính (Operational Data Layer); không thay thế PostgreSQL bằng DuckDB hay Parquet.
   - Dùng DuckDB + Parquet cho phân tích lịch sử, kiểm tra chất lượng và chuẩn bị dữ liệu AI (Analytical Data Layer).
2. **Thiết kế 3 tầng Medallion:**
   - **Bronze:** Lưu bản sao nguyên trạng + checksum + phân loại dữ liệu (`REAL_DATA`, `DEMO_SYNTHETIC_DATA`, `EXTERNAL_RESEARCH_DATA`).
   - **Silver:** Lưu dữ liệu chuẩn hóa + bản ghi từ chối (`rejected_records`) + báo cáo chất lượng.
   - **Gold:** Lưu bảng tổng hợp phục vụ Dashboard, Business Analytics và AI training dataset (khi đủ điều kiện).
3. **Thiết kế Lineage & Metadata:**
   - Mỗi lần publish Gold tạo `gold_run_id` lưu vết rõ `silver_run_id`, `bronze_batch_id`, `source_name`, `source_checksum_sha256` và danh sách dataset/columns/row_count.
4. **Đánh giá trung thực giới hạn (Anti-Overengineering):**
   - Ghi rõ trạng thái hiện tại là **Lightweight Lakehouse**, chưa có ACID multi-writer catalog, time-travel chuẩn Iceberg hay object storage phân tán.
   - Lập tiêu chí kỹ thuật cụ thể cho từng bước nâng cấp trong `docs/LAKEHOUSE_ROADMAP.md`.

## 4. Expected Output

- Kiến trúc lưu trữ và hợp đồng metadata nhất quán giữa code và tài liệu.
- Các tài liệu `docs/DATA_ARCHITECTURE.md`, `docs/LAKEHOUSE_ROADMAP.md`, `docs/ARCHITECTURE.md` đồng bộ với codebase thực tế.

## 5. Validation Checklist

- [ ] PostgreSQL vẫn được giữ là Operational Database mục tiêu, không bị DuckDB thay thế.
- [ ] Có truy vết hai chiều từ Gold dataset về Silver run và Bronze batch nguồn.
- [ ] Phân biệt rạch ròi `REAL_DATA`, `DEMO_SYNTHETIC_DATA` và `EXTERNAL_RESEARCH_DATA`.
- [ ] Không tuyên bố hệ thống là Full Production Lakehouse khi chưa có catalog/table format/object storage.

## 6. Safety Rules (Không được thực hiện)

- Không tự dựng Kubernetes, Spark, Kafka, Airflow, MinIO hoặc Iceberg catalog khi chưa có yêu cầu và điều kiện phù hợp.
- Không tạo Backend ngoài Python/FastAPI.
- Không lưu dữ liệu sinh cục bộ khổng lồ vào Git repository.
