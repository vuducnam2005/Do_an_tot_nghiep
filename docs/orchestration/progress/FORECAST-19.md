# FORECAST-19 — Tiến độ thực thi

- Ngày: 2026-11-23 (Asia/Saigon). Một coding agent, không commit/push/deploy.
- Phạm vi: dự báo **tổng doanh thu** 7 ngày từ snapshot Sales hiện hành; giữ fail-closed, provenance và dữ liệu lịch sử.

## M0 — Đã xác minh

- Đã đọc brief, AGENTS.md, handover/evidence DECISIONS-18 và source ML/Gold/consumer liên quan.
- Git HEAD chưa có commit; toàn bộ cây dự án là untracked. Không dùng reset/checkout hay ghi đè thay đổi có sẵn. Sẽ lưu hash trước sửa để đối chiếu.
- Cổng 3000/8000 đang có tiến trình; chưa khởi chạy thêm hay dừng tiến trình.
- Đang pin/kiểm checksum snapshot, lưu hash dữ liệu/artifact và đối chiếu DB bằng truy vấn read-only.
- Chưa chạy train, chưa thay pointer, chưa ghi dữ liệu vận hành.

### Kết quả M0

- Snapshot `snap_22a77a49e9631574ab88`, Gold `gold_20261123T071524846185Z_e6b47519`, namespace `default_retail`, `VND`, `DEMO_SYNTHETIC_DATA`.
- Đo lại: 628 ngày có đơn (2025-01-01..2026-11-22), 6.486 dòng, 1.800 đơn, doanh thu 667.340.000 VND. DB: 120 sản phẩm, 8.537 tổng tồn, 1 admin. Hash bảo vệ tại `evidence/forecast_19/protection_before.json` (không chứa password/DSN/token).
- Nguyên nhân: artifact benchmark cũ khác nguồn; metadata `dataset_checksum` là checksum tệp, runtime trước đây đem so với checksum export/fingerprint nghiệp vụ.

## M1 — Đạt

- Kiểm checksum 34 tệp của pack, gồm manifest/expected results/generator; đối chiếu **từng dòng** A+B với Silver (định danh đơn/sản phẩm, ngày, tên, danh mục, kênh, currency, số lượng, đơn giá, doanh thu, classification), rồi đối chiếu Gold theo ngày.
- Khoảng quan sát 691 ngày; đúng 63 ngày không phát sinh đơn theo danh sách nguồn. Chỉ cho `explicit_zero_fill` trên fingerprint/snapshot/namespace/checksum đã kiểm chứng; mặc định nguồn khác vẫn reject.
- Calendar spine chỉ nằm trong `training_daily.csv` của run dẫn xuất. Không sửa Gold hoặc thêm giao dịch 0. Giữ ngưỡng 93 ngày.

## M2 — Đạt

- CLI yêu cầu chọn `--source` hoặc `--active-snapshot`; active snapshot yêu cầu output tường minh. Có `--calendar-pack` để kiểm chứng lịch trước khi train.
- Đã chạy ngoài HTTP vào `tmp/forecast19-run`, rồi `data/models`; seed 42, protocol `target-aware-h7-v1`, Train/Validation/Calibration/Test và embargo 7 ngày.
- So sánh đủ 5 ứng viên. Moving Average thắng Validation (MAE 413.110,79 VND); giữ champion trên Test dù Ridge có MAE Test thấp hơn. Tổng dự báo 7 ngày 5.757.997 VND; MAE Test 575.084,55; WAPE 63,96%, không khẳng định độ chính xác cao.

## M3 — Đạt kiểm định local

- Run `model_moving_average_20261123_144931_910677_b2fe70` nằm trong `data/models/runs/`; metadata/forecast/evaluation cùng source identity.
- Checksum dataset vẫn là SHA-256 thực của `daily_revenue.parquet`, checksum binary vẫn là SHA-256 `.joblib`; fingerprint nguồn là trường riêng.
- Staging kiểm schema/protocol, checksum tất cả file, readiness và nguồn trước khi đổi duy nhất pointer atomic. Lưu pointer cũ để rollback; kiểm nguồn ngay sau đổi pointer và rollback nếu có thay đổi ở ranh giới kích hoạt. Runtime mỗi lần đọc resolve pointer mới, không cache kết quả cũ.
- Các regression nguồn đổi trong train/kích hoạt, publish lỗi, file hỏng và cache refresh đều thực sự chạy trên fixture tách biệt.

## M4 — Đã triển khai

- Forecasting ghi rõ tổng doanh thu, ngày cutoff, 7 ngày, VND và khoảng hợp lệ. Loading/empty/error/retry giữ hoạt động; ngày thiếu chưa xác nhận có số ngày thật và câu hướng dẫn ngắn.
- Decisions loại forecast khi lọc danh mục/từ khóa hoặc kỳ lịch sử; phần doanh thu/tồn kho độc lập vẫn dùng được.
- Assistant toàn kỳ nhận `forecast_summary` chỉ khi nguồn khớp; scope có ngày/danh mục lọc không nhận số dự báo tổng thể. Giữ metadata provenance, context giới hạn và RBAC; không gửi raw orders/path/secret sang Gemini.
- Xem ảnh phát hiện câu nghiên cứu chưa thuần Việt và dòng lặp; đã chỉnh copy/helper và chỉ dẫn Gemini, đang kiểm tra lại sau lần sửa cuối.

## M5 — Đạt

- Lần cuối sau mọi chỉnh sửa: `.\scripts\check.ps1 -EnvFile .env.auth.local` đạt **196 pytest (0 fail, 0 skip), 43 Web unit (0 fail), ESLint, TypeScript và Next build 17/17 route**. Log đầy đủ tại `evidence/forecast_19/final_gate_output.txt`.
- Browser harness PostgreSQL/schema/Lakehouse/model cô lập: lượt bình thường trước chỉnh copy đạt **61/61**; lượt sau khi copy chỉnh, giữ bằng chứng provider timeout 504 và kiểm tra quyền/khôi phục đạt **58 checks + 1 timeout evidence**; smoke copy cuối đạt **3/3 route**. Viewports 1440/768/375, roles viewer/analyst/manager/admin, mismatch, missing days, outage/retry, loading skeleton, 14 ảnh.
- Provider Gemini: **2 lượt 200 OK và 1 lượt 504 timeout** (tổng 3 lượt trong task; không gọi thêm sau timeout). 504 được hiển thị lỗi thử lại, không câu trả lời giả; metadata `provider_timeout_results.json`.

## M6 — Đã hoàn tất

- Smoke read-only sau run: forecast/decisions/assistant đều dùng `5.757.997` VND; analytics `667.340.000` VND/1.800 đơn; inventory `8.537`; fingerprint `5b743a8f...`; context AI 2.356 ký tự.
- Đối chiếu bảo toàn sau browser: 63 file data/model trước đó, 62 giữ hash; chỉ `data/models/active_model.json` đổi hợp lệ và 9 file run mới; không file gốc mất; toàn bộ bảng DB bảo vệ giữ hash/count.
- `docs/orchestration/handovers/FORECAST-19.md`, `evidence/FORECAST_19_RESULTS.json`, `evaluation_report.md` và ảnh đã hoàn tất. Trạng thái code/test: `READY_FOR_REVIEW`; trạng thái dữ liệu: `READY` cho snapshot hiện tại nhưng vẫn `DEMO_SYNTHETIC_DATA`, không phải xác nhận dữ liệu doanh nghiệp.
- Chưa tự gán USER_APPROVED, chưa commit/push/deploy.
