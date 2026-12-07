# Lộ Trình Phát Triển Data Lakehouse (Lakehouse Roadmap)

> Tài liệu đánh giá trung thực ranh giới giữa kiến trúc **Lightweight Medallion Lakehouse có quản trị vòng đời** đang chạy thực tế (`Phase 02` -> `LAKE-59` -> `LAKE-72`, 2026-11-28) và hạ tầng **Distributed Production Data Lakehouse** (Apache Iceberg REST + MinIO S3 / Spark / Streaming) chỉ được kích hoạt trên môi trường tách biệt đã cấp phát.

---

## 1. Trạng Thái Thực Tế Đang Hoạt Động (Sau `LAKE-59` & `LAKE-72`, 2026-11-28)

### Những thành phần đã vận hành và kiểm chứng thực tế trên chế độ cục bộ
- **Lưu trữ phân tầng vật lý Bronze → Silver → Gold** trên định dạng **Apache Parquet** kết hợp công cụ phân tích **DuckDB `1.1.3`** và **PyArrow `18.1.0`** có kiểm tra ghim phiên bản runtime tự động.
- **Catalog, Lineage, Versioned Snapshots & Time-Travel (`LAKE-59`):** Từ điển dữ liệu, truy vết nguồn gốc nhiều bước, phiên chụp bất biến theo `source_namespace`, truy vấn đối chiếu thời điểm (`as-of`) và chính sách bảo lưu kiểm tra tham chiếu chéo.
- **Quản trị vòng đời nâng cao (`LAKE-72`, PostgreSQL `20261128_0043`):**
  - Đo phân vùng tháng/tệp nhỏ thực tế và chạy **nén gộp phân vùng không phá hủy** (`YEAR_MONTH`/`DATE`, `ZSTD`/`SNAPPY`) ghi ra nhánh cô lập `silver/compacted/<id>/...` kèm kiểm chứng SHA-256 và đối chiếu khớp doanh thu/số dòng qua DuckDB — giữ nguyên 100% Bronze lịch sử và Gold đang hoạt động.
  - **Tiến hóa lược đồ có kiểm soát** (`ADDITIVE_BACKWARD_COMPATIBLE`, `WIDENING_COMPATIBLE`, `BREAKING_CHANGE` có cổng chặn phê duyệt khi thiếu kế hoạch chuyển đổi).
  - **Hợp đồng ngữ nghĩa đa nguồn có phiên bản (`v1, v2, ...`)** dùng chung giữa Tổng quan (`/dashboard`), Chất lượng dữ liệu (`/data-quality`) và Kho dữ liệu (`/lakehouse`).
  - **Bảo vệ tham chiếu lưu giữ nâng cao** cho phiên chụp đang gắn với sao lưu (`AUDIT-67`), nén gộp hoặc kiểm chứng chuyển đổi; kết nối trực tiếp bằng chứng kiểm thử khôi phục cô lập (`BackupRecoveryManifest.restore_verification_status`).
  - **Chiến lược đối chiếu song song, tái dựng thử nghiệm và hoàn nguyên an toàn về chế độ DuckDB cục bộ** (`DUAL_WRITE_SHADOW_VERIFY`, `BACKFILL_REBUILD_STAGING`, `ICEBERG_TARGET_PREFLIGHT`, `ROLLBACK_TO_LOCAL`).
  - **Bản thiết kế hạ tầng nâng cấp tách biệt có pin phiên bản** tại [infra/compose.lakehouse-iceberg.yml](file:///d:/luufilecode/DoAnTotNghiep/infra/compose.lakehouse-iceberg.yml) (`postgres:17.2-alpine`, `minio/minio:RELEASE.2025-02-28T09-55-16Z`, `tabulario/iceberg-rest:1.6.0` trên cổng cô lập `5441/19000/19001/18181`) và quy trình [LAKEHOUSE_UPGRADE_MIGRATION_RUNBOOK.md](file:///d:/luufilecode/DoAnTotNghiep/docs/LAKEHOUSE_UPGRADE_MIGRATION_RUNBOOK.md).

### Những giới hạn trung thực hiện tại (KHÔNG khai báo đã triển khai)
1. **Apache Iceberg & Object Storage S3/MinIO CHƯA được cấp phát chạy live ở môi trường cục bộ:** Các gói Python tùy chọn (`pyiceberg`, `s3fs`, `boto3`) và tiện ích mở rộng DuckDB (`iceberg`, `httpfs`) chưa cài trong `.venv`; Docker stack `infra/compose.lakehouse-iceberg.yml` chưa bật tại máy chạy cục bộ. Mọi yêu cầu kích hoạt đích phân tán đều bị chặn `fail-closed` (`503 LAKEHOUSE_UPGRADE_INFRA_NOT_PROVISIONED`).
2. **Apache Spark / Kafka Streaming CHƯA được triển khai:** Hệ thống giữ nguyên cờ `spark_streaming_deployed = False`; dữ liệu thu thập hiện vận hành qua nhập bảng tính, đồng bộ tăng dần theo lô và cổng tiếp nhận sự kiện CDC ký số (`CONNECT-71`).
3. **Lưu trữ cục bộ (Local Filesystem) vẫn là chế độ vận hành chính thức:** Mọi phân tích, dự báo và đối chiếu lịch sử tiếp tục chạy tương thích 100% trên DuckDB + Parquet cục bộ mà không bị phụ thuộc hạ tầng ngoài.

---

## 2. Điều Kiện Kỹ Thuật Để Chuyển Sang Môi Trường Nâng Cấp Tách Biệt

| Thành phần nâng cấp | Trạng thái hiện tại | Điều kiện kích hoạt thực tế | Giải pháp mục tiêu |
|---|---|---|---|
| **PostgreSQL Operational Sync & CDC** | Đã có (`SOURCE-44`, `CONNECT-71`) | Mở rộng kết nối nguồn thực tế có cấp quyền | Đồng bộ tăng dần chỉ đọc (`psycopg`) & cổng sự kiện CDC ký số `HMAC-SHA256` |
| **Partition Compaction, Schema Evolution & Multi-Source Semantics** | Đã có (`LAKE-72`) | Chạy trực tiếp trên chế độ cục bộ không phá hủy | Nén gộp nhánh độc lập `ZSTD`/`SNAPPY`, kiểm duyệt tiến hóa lược đồ và ngữ nghĩa có phiên bản |
| **Object Storage (MinIO / S3) + Iceberg REST Catalog** | **Bản thiết kế tách biệt sẵn sàng — chưa cấp phát** | Khi tách rời nhiều nút API/worker hoặc cần ACID multi-writer trên dữ liệu lớn | Khởi chạy `infra/compose.lakehouse-iceberg.yml`, cài bản ghim `pyiceberg`/`s3fs`/`boto3` + tiện ích DuckDB `iceberg`/`httpfs`, vượt qua `ICEBERG_TARGET_PREFLIGHT` theo Runbook |
| **Apache Spark / Kafka Streaming** | **Chưa triển khai (`NOT_IMPLEMENTED`)** | Chỉ khi lưu lượng đạt hàng trăm GB–TB hoặc cần xử lý luồng thời gian thực dưới vài giây | Ngoài phạm vi đồ án quy mô vừa/nhỏ hiện tại |
