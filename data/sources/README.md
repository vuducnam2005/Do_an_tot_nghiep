# Thư Mục Nguồn Dữ Liệu Đầu Vào (`data/sources/`)

Thư mục này dùng để đặt các tệp dữ liệu nguồn bổ sung (CSV/Excel) khi chạy pipeline nhập liệu vào tầng **Bronze** (`python -m app.data_pipeline.cli run --source ...`).

- Tệp dữ liệu mẫu mặc định của Phase 01–02 được giữ nguyên tại `data/demo_sales.csv` (`DEMO_SYNTHETIC_DATA`) để đảm bảo tương thích ngược.
- Các tệp dữ liệu thô lớn hoặc tệp phát sinh cục bộ đặt trong `data/sources/` được bỏ qua khỏi Git theo `.gitignore`.
- Tuyệt đối không chỉnh sửa dữ liệu đã nhập trong `data/lake/bronze/`; mọi thay đổi từ nguồn phải được nhập lại dưới dạng batch mới có checksum và `batch_id` riêng.
