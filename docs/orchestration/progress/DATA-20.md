# DATA-20 — Tiến độ thực thi

- **Ngày:** 2026-11-23 (Asia/Saigon)
- **Trạng thái:** `PENDING_USER_ACTION`
- **Lý do:** chưa có tệp dữ liệu doanh nghiệp thật và chưa có xác nhận nguồn từ người dùng.
- **Phạm vi đã thực hiện:** chỉ M0; chưa preview, import, publish snapshot, train, đổi pointer hoặc sửa DB.

## M0 — Đã kiểm tra và dừng an toàn

- Đã đọc `AGENTS.md`, `apps/web/AGENTS.md`, yêu cầu DATA-20, handover/evidence FORECAST-19 và skill `retail-domain-analysis`.
- Git workspace đang ở trạng thái HEAD unborn với các thư mục dự án chưa tracked; không reset/checkout/ghi đè thay đổi.
- Cổng bàn giao đang hoạt động: Web `http://127.0.0.1:3000`, FastAPI `http://127.0.0.1:8000`.
- Tệp dữ liệu hiện có chỉ gồm nguồn đã biết là `DEMO_SYNTHETIC_DATA`/benchmark, Gold/model run cũ và template CSV; không có tệp mới do người dùng cung cấp.
- Manifest/hash an toàn, không chứa raw rows, secret, DSN, token hoặc mật khẩu tại [DATA_20_INPUT_MANIFEST.json](../evidence/DATA_20_INPUT_MANIFEST.json).
- Không thay đổi `data/`, PostgreSQL, admin, snapshot Gold, active forecast pointer hoặc artifact.
- Đã lưu SHA-256 của 72 tệp hiện hữu trong `data/` và kiểm tra header của 3 template CSV; không đọc `.env`/thông tin đăng nhập, không truy vấn DB hay gọi Gemini.

## Điều kiện để tiếp tục M1

Người dùng cần cung cấp trong workspace một hoặc nhiều tệp gốc doanh nghiệp thật:

1. Sales **CSV UTF-8** theo template hiện có, kèm khoảng ngày, currency, source namespace và người xác nhận nguồn.
2. Nếu nghiệm thu Products/Inventory: tệp danh mục sản phẩm và snapshot tồn kho tương ứng, cùng currency/namespace và ngày snapshot.
3. Xác nhận rõ bằng văn bản: `REAL_DATA`, currency, namespace, phạm vi ngày, nguồn/đơn vị cung cấp và `provenance_confirmed_by`.

Sau khi có đủ, agent sẽ chỉ preview trước, báo lỗi/count/hash và chờ xác nhận preview trước khi commit. Không dùng lại bộ dữ liệu tổng hợp để thay thế.

## M1–M6

Chưa thực hiện vì thiếu đầu vào bắt buộc; không được gán `READY_FOR_REVIEW` cho nhánh dữ liệu thật.

## Lệnh và kiểm tra

- Đã chạy `git status --short`, `git diff --stat`, `git ls-files`, `rg --files` có bộ lọc loại dependency/cache/fixture sinh tự động, `Get-NetTCPConnection` cho cổng 3000/8000; đọc hướng dẫn và handover liên quan.
- Đã kiểm JSON manifest/results và SHA-256 bằng Python standard library. Không có source contract mới, không chỉnh ứng dụng.
- Full gate, pytest và browser E2E **chưa chạy cho DATA-20**: yêu cầu task bắt buộc dừng M0 khi thiếu tệp thật. Không lấy số test FORECAST-19 làm kết quả DATA-20.

## Phân biệt với thiết lập local — 2026-11-24

Người dùng đã cho phép sử dụng mật khẩu/khóa có sẵn để hoàn thiện thiết lập. Thiếu đầu vào doanh nghiệp vẫn chỉ chặn M1–M6 của DATA-20, không chặn khởi chạy Web/API, kết nối PostgreSQL/Gemini hoặc kiểm thử hệ thống hiện hữu. Đợt thiết lập và kiểm thử mới được ghi riêng tại `docs/orchestration/evidence/setup_20261124/`; không đổi trạng thái DATA-20 hoặc gán `REAL_DATA`.
