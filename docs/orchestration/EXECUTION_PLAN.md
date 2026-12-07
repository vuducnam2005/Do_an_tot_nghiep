# Kế hoạch thực thi đợt đầu

Ngày 2026-11-22 (Asia/Saigon). Người dùng đã yêu cầu bắt tay code sau audit. Codex thực thi local; không giả danh Claude Code/Antigravity. Subagent nội bộ không khởi chạy được do lỗi model tool.

## Mục tiêu đợt này

1. **BE-01:** sửa ForecastRepository, kiểm tra artifact/cache và test độc lập filesystem cá nhân; giữ success API schema.
2. **FE-01:** tiền tệ Dashboard đúng payload xuyên KPI/chart/table, không FX; giữ layout và API.
3. Chạy pytest cả với thư mục model mặc định trống, lint/typecheck/build, browser VND/GBP/loading/empty/error/viewport.
4. Review diff so với bản sao trước sửa; cập nhật handover, task board và status. Không tự commit/push/merge/deploy.

Repository chưa có commit. Không cần tạo commit để sửa local; baseline cho đợt này là snapshot audit được đối chiếu lại và bản sao7 file trước sửa ở `tmp/be-fe-01-before/` (đã ignore). Hash dữ liệu/model được ghi trước sửa để đối chiếu cuối. Khi phát hiện drift ngoài phạm vi phải đọc và bảo toàn, không reset/clean.

## Ownership thực tế

Codex giữ đúng file allowlist BE-01 và FE-01 trong hai brief; thêm regression Backend riêng khi cần. Tài liệu điều phối do Codex cập nhật. Chưa có agent ngoài nhận việc, không ghi ASSIGNED cho sản phẩm bên ngoài.

## Tiêu chí xong đợt

- Không lộ lỗi thô và không phục vụ cache khác active model; thiếu model/nguồn có error đúng contract.
- Test API forecast tự tạo artifact/cache trong tmp_path; full pytest không cần model thật.
- Payload GBP không bị hiển thị thành VND; số lẻ formatter giữ đúng, mismatch currency được báo lỗi.
- Kiểm tra sau sửa cuối đạt, dữ liệu/model hiện có giữ nguyên hash; báo giới hạn còn tồn tại.

## Sau đợt này

ML-01 xử lý split theo thời gian nhãn, Seasonal Naive, readiness, metric và interval/calibration. Sau contract ML ổn định, FE-02 xử lý unavailable/no-model và lời diễn giải forecast. Phase04 vẫn CHANGES_REQUESTED cho đến khi các gate khoa học được sửa và kiểm định lại; không phát hành lại model trong BE-01/FE-01.

Theo yêu cầu tiếp theo của người dùng, cả ML-01 và FE-02 được gộp thành [một prompt](prompts/ML-FE-02-single-agent.md) cho một agent làm tuần tự. Prompt yêu cầu checkpoint M0–M6 trong chat và nhật ký tiến độ riêng; chưa có agent ngoài được khởi chạy hoặc kết quả triển khai mới từ prompt này.
