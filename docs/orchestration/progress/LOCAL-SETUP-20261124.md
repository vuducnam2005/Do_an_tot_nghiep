# LOCAL-SETUP — Hoàn thiện thiết lập ngày 2026-11-24

## Yêu cầu và quyền thực hiện

Người dùng yêu cầu tự hoàn tất thiết lập và trực tiếp cho phép sử dụng mật khẩu/API key đã lưu local. Secret chỉ được dùng trong process/config cần thiết, không hiển thị trong chat/log/evidence. Không thay cấu hình coding agent toàn cục và không đặt lại mật khẩu quản trị.

## Tiến độ thực tế

- Kiểm tra đầu vào: PostgreSQL 5433 và gateway 20128 đang chạy; Web 3000/API 8000 chưa chạy. `.env.auth.local` đủ cấu hình, DB test tách biệt DB app, dependencies đã cài.
- Kiểm tra DB read-only: migration `20261123_0006`, 1.800 đơn, 120 sản phẩm, tổng tồn 8.537, 1 người dùng. Admin đang active và không còn yêu cầu đổi mật khẩu; mật khẩu đã khác giá trị bootstrap trước đây, không reset hoặc cố khôi phục plaintext.
- Khởi chạy lại dự án bằng `scripts/dev.ps1 -ApiEnvFile .env.auth.local`, giữ đúng 3000/8000, chỉ dừng/khởi động lại cây tiến trình do đợt này tạo khi cập nhật cấu hình.
- Lượt khảo sát: UI chính hoạt động nhưng Gemini timeout; giữ bằng chứng lỗi thay vì xóa hoặc báo PASS giả.
- Tuyến Gemini nhẹ hơn được gateway công bố trả lời tối thiểu thành công; cấu hình local chỉ đổi `GEMINI_MODEL` sang `gemini/gemini-3.5-flash-lite`. Khóa, DB và mật khẩu giữ nguyên.
- Yêu cầu có ngữ cảnh đầy đủ thành công khi ngân sách output là 600 tokens. Cập nhật default gateway theo ngân sách này, cùng mức Direct SDK; giữ timeout 25s/BFF 30s, guard và no-retry. Kiểm thử adapter vẫn xác nhận Bearer, route, payload, override và xử lý lỗi.
- Full gate sau sửa source cuối đạt `196 pytest`, `43 Web unit`, ESLint, TypeScript, build `17 routes`. Hai warnings thư viện được giữ trong log, không tắt hoặc skip test.
- Kiểm tra data/model: 72/72 tệp trùng hash manifest DATA-20, không mất tệp; Analytics 667.340.000 VND/1.800 đơn; forecast và decisions cùng 5.757.997 VND, nguồn vẫn `DEMO_SYNTHETIC_DATA`.
- Browser sau sửa cuối: `119/119 PASS`, `1` live Gemini call thành công; không có console/page/5xx ngoài dự kiến. Kiểm ba viewport 1440/768/375, bốn vai trò, chín trang có đăng nhập, login canonical, nguồn lệch, ngày thiếu, loading và outage/retry. Schema và tiến trình test được dọn; Web/API canonical tiếp tục chạy.

## Phạm vi dữ liệu thật

DATA-20 vẫn `PENDING_USER_ACTION` riêng cho việc nhập CSV doanh nghiệp thật. Việc thiếu tệp này không chặn dùng website, kiểm thử hoặc tiếp tục phát triển bằng dữ liệu hiện hữu. Không tạo dữ liệu doanh nghiệp thay thế và không đổi provenance.

## Bằng chứng

`docs/orchestration/evidence/setup_20261124/`: full gate đã che secret, kết quả từng lượt AI, runtime audit và browser screenshots. Bàn giao `READY_FOR_REVIEW` tại `handovers/LOCAL-SETUP-20261124.md`; không tự gán `USER_APPROVED`, không commit/push/deploy.
