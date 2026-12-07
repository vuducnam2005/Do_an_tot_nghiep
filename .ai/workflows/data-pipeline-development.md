# Workflow: Data Pipeline Development (Phát Triển Pipeline Bronze → Silver → Gold)

> Tài liệu quy trình thiết kế, sửa đổi hoặc mở rộng toàn bộ pipeline xử lý dữ liệu bán lẻ theo kiến trúc Medallion trên nền Python + DuckDB + Parquet.

## Trigger
Khi cần xây dựng mới, thay đổi logic biến đổi dữ liệu, bổ sung bước kiểm tra hoặc tối ưu pipeline `services/api/app/data_pipeline/`.

## Preconditions
- Đọc [AGENTS.md](file:///d:/luufilecode/DoAnTotNghiep/AGENTS.md), [docs/DATA_ARCHITECTURE.md](file:///d:/luufilecode/DoAnTotNghiep/docs/DATA_ARCHITECTURE.md) và [docs/DATA_PIPELINE.md](file:///d:/luufilecode/DoAnTotNghiep/docs/DATA_PIPELINE.md).
- Hiểu rõ schema đầu vào/đầu ra và ảnh hưởng tới tầng truy cập dữ liệu của FastAPI (`AnalyticsDataRepository`).

## Steps
1. **Xác định Data Contract:** Cập nhật Pydantic schemas (`services/api/app/data_pipeline/schemas.py`) và Arrow/Parquet schemas trước khi sửa logic biến đổi.
2. **Thiết kế thay đổi theo từng tầng:**
   - **Bronze (`ingestion/`):** Bảo toàn dữ liệu gốc, checksum, `batch_id`.
   - **Silver (`validation/`, `transformation/`):** Làm sạch, chuẩn hóa kiểu, phân loại `valid` / `rejected`, lập báo cáo chất lượng.
   - **Gold (`aggregation/`):** Dùng DuckDB tổng hợp sang vùng `_staging/`, kiểm tra đối chiếu chéo trước khi promote sang `gold/`.
3. **Đảm bảo tính an toàn & khả năng chạy lại (Idempotency):**
   - Dùng đường dẫn tương đối thông qua `PipelinePaths`, tương thích Windows/PowerShell.
   - Không nhân đôi dữ liệu khi chạy lại; không ghi đè Gold đang hoạt động nếu bước giữa bị lỗi.
4. **Ghi nhận Lineage & Logging:** Ghi `lineage/<gold_run_id>.json`, `published_gold_manifest.json` và log rõ ràng ở mức `INFO`/`WARNING`.
5. **Kiểm tra tích hợp Backend:** Xác minh FastAPI đọc Gold Parquet hoạt động đúng và không phá vỡ endpoint Phase 01.
6. **Cập nhật tài liệu:** Đồng bộ `docs/DATA_PIPELINE.md`, `docs/DATA_DICTIONARY.md` và `docs/DATA_QUALITY.md`.

## Testing
- Chạy toàn bộ bộ kiểm thử pipeline trong `services/api/tests/test_data_pipeline.py` và `test_dashboard_api.py`.
- Chạy CLI `python -m app.data_pipeline.cli run` và `status` trên PowerShell.

## Deliverables
- Mã nguồn pipeline modular tại `services/api/app/data_pipeline/`.
- Bộ test tự động `pytest` đầy đủ cho 3 tầng và các kịch bản lỗi.
- Tài liệu kỹ thuật được cập nhật đồng bộ.

## Completion Criteria
- [ ] Pipeline chạy thành công từ CLI trên Windows và tạo đủ artifact Bronze/Silver/Gold + metadata.
- [ ] Toàn bộ test `pytest` và `scripts/check.ps1` PASS sau chỉnh sửa cuối cùng.
- [ ] Không phát sinh lỗi hoặc thay đổi phá vỡ contract với Web App.
