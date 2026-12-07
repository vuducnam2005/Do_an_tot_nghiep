# Runbook Nâng Cấp, Chuyển Đổi, Backfill & Hoàn Nguyên Lakehouse (`LAKE-72`)

> Tài liệu hướng dẫn vận hành trung thực cho giai đoạn nâng cấp từ **Lightweight Local Lakehouse (DuckDB + Parquet)** sang **Isolated Table Format / Catalog / Object Store (Apache Iceberg REST + S3/MinIO)** trên môi trường tách biệt, đồng thời giữ tương thích 100% chế độ cục bộ khi chưa chuyển đổi.

---

## 1. Ma Trận Phiên Bản Được Ghim (Pinned Tool Compatibility)

| Thành phần | Chế độ cục bộ hiện hành (`ACTIVE`) | Phiên bản ghim mục tiêu nâng cấp (tùy chọn, môi trường tách biệt) | Trạng thái mặc định tại repo cục bộ |
|---|---|---|---|
| **DuckDB** | `duckdb==1.1.3` (`parquet`, `json`) | `duckdb==1.1.3` + extensions `iceberg`, `httpfs` | Đã cài `duckdb==1.1.3`; `iceberg`/`httpfs` **chưa cài** |
| **PyArrow** | `pyarrow==18.1.0` | `pyarrow==18.1.0` | Đã cài & ghim trong `services/api/requirements.txt` |
| **Pandas** | `pandas==2.2.3` | `pandas==2.2.3` | Đã cài & ghim |
| **PostgreSQL Metadata & Ops** | `PostgreSQL 18` + `sqlalchemy==2.0.36` + `psycopg[binary]==3.2.3` | Giữ nguyên PostgreSQL làm Operational DB & Governance Ledger | Đang hoạt động |
| **PyIceberg / S3 Client** | Không yêu cầu ở chế độ cục bộ | `pyiceberg==0.8.1`, `s3fs==2024.12.0` (chỉ cài trên môi trường staging nâng cấp) | **Chưa cài đặt (`NOT_INSTALLED`)** |
| **Isolated Object Store** | Local filesystem (`data/lake/`) | `minio/minio:RELEASE.2025-02-28T09-55-16Z` (`127.0.0.1:19000/19001`) | **Chưa cấp phát (`NOT_PROVISIONED`)** |
| **Isolated Catalog REST** | Local versioned JSON manifests (`data/metadata/`) | `tabulario/iceberg-rest:1.6.0` (`127.0.0.1:18181`) + `postgres:17.2-alpine` (`127.0.0.1:5441`) | **Chưa cấp phát (`NOT_PROVISIONED`)** |

> **Nguyên tắc trung thực bắt buộc:** Tuyệt đối không tuyên bố Apache Iceberg, Apache Spark, Kafka hay streaming đang hoạt động từ tệp Parquet cục bộ. Mọi lời gọi kích hoạt `ISOLATED_ICEBERG_REST_S3` khi chưa cài driver hoặc chưa cấp phát hạ tầng phải thất bại đóng (`503 LAKEHOUSE_UPGRADE_INFRA_NOT_PROVISIONED`).

---

## 2. Quy Trình Phân Vùng, Nén Gộp (Compaction) & Tiến Hóa Cấu Trúc

1. **Phân vùng & nén gộp không phá hủy (`POST /api/v1/lakehouse/lifecycle/compaction-runs`):**
   - Luôn chạy `dry_run=true` trước để đo số tệp hiện có, số tệp nhỏ, tỷ lệ phân mảnh và số phân vùng mục tiêu (`YEAR_MONTH` hoặc `DATE`).
   - Khi thực thi (`dry_run=false`), hệ thống đọc `valid_sales.parquet` của phiên chụp hiện hành, ghi tệp Parquet nén `ZSTD`/`SNAPPY` theo phân vùng `year=YYYY/month=MM/` vào thư mục phiên bản bất biến mới `silver/compacted/<compaction_run_id>/` qua cơ chế staging -> đổi tên nguyên tử, sau đó đối chiếu khớp tuyệt đối `row_count`, `distinct(order_id)`, `SUM(line_revenue)` và `SUM(quantity)` cùng mã băm SHA-256.
   - **Bất biến bảo vệ:** Tuyệt đối không sửa, ghi đè hoặc xóa các tệp `bronze/`, `silver/sales/`, `gold/` canonical hay `published_gold_manifest.json`.
2. **Tiến hóa cấu trúc bảng (`POST /api/v1/lakehouse/lifecycle/schema-evolutions`):**
   - Mọi thay đổi cột phải đăng ký qua quy trình phiên bản `v1 -> v2 -> ...` và chạy phân loại tự động:
     - `UNCHANGED` / `ADDITIVE_COMPATIBLE`: tương thích ngược, được phép phê duyệt.
     - `BREAKING_INCOMPATIBLE`: xóa cột bắt buộc hoặc đổi kiểu không tương thích -> **bị chặn phê duyệt (`409 SCHEMA_BREAKING_REQUIRES_MIGRATION_PLAN`)** cho tới khi gắn mã kế hoạch chuyển đổi/backfill (`migration_plan_ref`).
3. **Ngữ nghĩa đa nguồn có phiên bản (`POST /api/v1/lakehouse/lifecycle/source-semantics`):**
   - Ghi nhận bất biến phiên bản ngữ nghĩa cho từng `source_namespace` (khử trùng lặp, quy tắc đơn hủy, tiền tệ, xử lý đến muộn, liên kết `METRIC_REGISTRY_VERSION` và `QUALITY-42` `DataContractVersion`), bảo đảm `/dashboard`, `/data-quality` và `/lakehouse` luôn cùng một hợp đồng ngữ nghĩa.

---

## 3. Chiến Lược Chuyển Đổi (Migration), Backfill & Hoàn Nguyên (Rollback)

1. **Bước 1 — Đối chiếu song song cục bộ (`DUAL_WRITE_SHADOW_VERIFY`):**
   - Khởi chạy kiểm chứng song song giữa phiên chụp Gold cục bộ và bản phân vùng/compacted staging để xác minh lệch `0 VND`, `0` đơn hàng, `0` sản lượng và SHA-256 hợp lệ.
2. **Bước 2 — Xây dựng lại lát lịch sử cô lập (`BACKFILL_REBUILD_STAGING`):**
   - Tái dựng lát dữ liệu theo khoảng ngày (`backfill_start_date`..`backfill_end_date`) từ Bronze/Silver bất biến sang thư mục staging độc lập có checksum; không đụng vào con trỏ đang phục vụ người dùng.
3. **Bước 3 — Kiểm tra tiền điều kiện hạ tầng tách biệt (`ICEBERG_TARGET_PREFLIGHT`):**
   - Chỉ chạy khi đã dựng môi trường tách biệt bằng `docker compose -f infra/compose.lakehouse-iceberg.yml --env-file .env.lakehouse.local up -d` và cài đặt gói ghim trong môi trường staging riêng.
   - Nếu thiếu bất kỳ tiền điều kiện nào (gói `pyiceberg`, extension DuckDB, hoặc catalog chưa sẵn sàng), lệnh trả `BLOCKED_INFRA_NOT_PROVISIONED` và giữ hệ thống hoạt động ở chế độ `LOCAL_DUCKDB_PARQUET`.
4. **Bước 4 — Hoàn nguyên an toàn về chế độ cục bộ (`POST /api/v1/lakehouse/lifecycle/migrations/{run_id}/rollback`):**
   - Đưa đích lưu trữ hoạt động về `LOCAL_DUCKDB_PARQUET`, xác minh lại toàn bộ SHA-256 và đối chiếu tổng chéo 4 bảng Gold hiện hành, đồng thời ghi vết kiểm toán kép (`lakehouse_governance_events` + `central_audit_events`).
   - Không bao giờ xóa dữ liệu Bronze gốc hay bản chụp Gold canonical đang được tham chiếu bởi dự báo, sao lưu (`AUDIT-67`), kịch bản, quyết định hoặc mô phỏng.

---

## 4. Kiểm Chứng Sao Lưu & Khôi Phục (Restore Evidence)

- Trước và sau mọi thay đổi cấu trúc/chính sách lưu giữ lớn, vận hành tạo bản sao lưu đồng bộ (`POST /api/v1/audit/backups`) và chạy kiểm thử khôi phục trên lược đồ tạm cô lập `audit_restore_<hex>` (`POST /api/v1/audit/backups/{backup_id}/verify-restore`).
- Kết quả xác minh (`PASSED` / `FAILED` / `Chưa chạy`) được phản ánh trực tiếp và trung thực trên màn hình `/lakehouse?tab=lifecycle` và thẻ Tổng quan `/dashboard`.
