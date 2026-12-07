# AUTH-16 — Quản lý tài khoản, phân quyền và Cài đặt

## A. Metadata

- Task **AUTH-16**, priority **P1**, ngày **2026-11-23**, giao một agent duy nhất, làm tuần tự M0–M6.
- Nền đã có: Auth PostgreSQL thật, Sales-11, Gemini live, UI-14 và DATA-15. Không phụ thuộc dữ liệu bán hàng thật.
- Web `http://127.0.0.1:3000`, FastAPI `127.0.0.1:8000`, PostgreSQL `5433`.
- Không commit/push/deploy, không tự gán `USER_APPROVED`.

## B. Mục tiêu

Thay placeholder `/settings` bằng chức năng thật để quản trị viên có thể:

- xem thông tin tài khoản của mình;
- đổi mật khẩu;
- xem các phiên đăng nhập và thu hồi phiên;
- tạo tài khoản thành viên;
- phân quyền tối thiểu theo vai trò;
- khóa/mở tài khoản;
- bảo đảm người dùng chỉ nhìn thấy các màn hình và hành động mình được phép dùng.

## C. Quy tắc bảo mật

- Tất cả quyền phải kiểm tra ở FastAPI, không tin nút ẩn trên Web.
- Không trả password, password hash, raw token hoặc secret trong API/UI/log.
- Không cho tự hạ quyền hoặc khóa tài khoản quản trị viên cuối cùng.
- Không cho người dùng tự cấp quyền cao hơn quyền hiện tại.
- Khi khóa tài khoản, thu hồi toàn bộ phiên đang hoạt động của tài khoản đó.
- Khi đổi mật khẩu, giữ cơ chế Argon2id và thu hồi phiên cũ hiện có.
- Không reset mật khẩu admin hiện tại; dùng account test riêng.
- Không gửi email giả, không hiển thị mật khẩu tạm trong log. Nếu chưa có email service, admin có thể tạo mật khẩu tạm và chỉ hiển thị một lần trong giao diện quản trị sau HTTPS/local; ghi giới hạn rõ trong tài liệu kỹ thuật.

## D. Vai trò V1

Đây là đề xuất kỹ thuật cần ghi vào `docs/UNCONFIRMED_REQUIREMENTS.md` để người dùng xác nhận sau:

- `admin`: quản lý tài khoản, phân quyền, toàn bộ dữ liệu.
- `manager`: xem và nhập dữ liệu bán hàng, xem phân tích/dự báo/quyết định.
- `analyst`: xem phân tích, dự báo, trợ lý; không quản lý tài khoản và không nhập dữ liệu.
- `viewer`: chỉ xem các báo cáo được phép.

Giữ `is_admin` hiện tại để tương thích trong migration; `admin` luôn tương ứng `is_admin=true`. Không xóa cột cũ khi chưa có migration tương thích và test rollback.

## E. API cần triển khai

Tất cả dưới `/api/v1`, Pydantic strict, error envelope hiện có:

- `GET /auth/me` mở rộng thêm `role` và quyền đã tính.
- `GET /auth/users` admin בלבד: tìm kiếm, lọc trạng thái/vai trò, phân trang.
- `POST /auth/users` admin: tạo username/display name/role/mật khẩu tạm; `must_change_password=true`.
- `PATCH /auth/users/{id}` admin: đổi display name, role, active; chặn khóa/hạ quyền admin cuối cùng.
- `POST /auth/users/{id}/revoke-sessions` admin: thu hồi tất cả phiên của user.
- `GET /auth/sessions` user hiện tại: danh sách phiên an toàn, chỉ metadata thời gian/IP đã làm sạch, đánh dấu phiên hiện tại.
- `POST /auth/sessions/{id}/revoke` user hiện tại: thu hồi phiên của chính mình; admin có thể thu hồi phiên user khác qua route quản trị.

Định dạng ID chặt chẽ, query có giới hạn, SQL parameterized, không lộ đường dẫn/exception/secret. Cập nhật BFF allowlist, TypeScript types và OpenAPI.

## F. UI Cài đặt

Thiết kế theo UI-14, tiếng Việt đời thường, không hiển thị API/Backend/PostgreSQL/Argon2/model/endpoint/mã lỗi:

- Trang `Cài đặt tài khoản`: tên hiển thị, tên đăng nhập, vai trò dễ hiểu, nút đổi mật khẩu.
- `Phiên đăng nhập`: thời gian tạo/hết hạn, phiên hiện tại, nút thu hồi.
- Chỉ admin thấy `Người dùng`: bảng phân trang, tìm kiếm, vai trò, trạng thái, tạo người dùng, khóa/mở, đổi vai trò, thu hồi phiên.
- Trạng thái loading/empty/error/retry thật; không có nút giả.
- Modal tạo tài khoản có validation rõ, cảnh báo mật khẩu tạm chỉ hiển thị một lần; không lưu vào localStorage.
- Responsive 1440/768/375, keyboard/focus-visible, không tràn ngang.

## G. M0–M6

### M0 — Baseline

Đọc Auth handover, UI-14, schema hiện tại, placeholder `/settings`; kiểm tra DB counts/admin state; không sửa mật khẩu admin và không dùng dữ liệu bán hàng thật.

### M1 — Schema & contract

Thiết kế migration role/audit/session metadata tối thiểu; cập nhật docs architecture/decisions/unconfirmed requirements. Migration app chỉ upgrade sau khi test schema cô lập đạt.

### M2 — Backend RBAC

Tạo dependency quyền rõ ràng (`require_role` hoặc tương đương), service/repository/router/schemas; kiểm tra last-admin invariant, session revocation và race conditions.

### M3 — BFF/Web client

Mở allowlist đúng các route mới, giữ Origin/Content-Type/cookie/Bearer contract. Không proxy tự do hoặc để browser gọi FastAPI trực tiếp.

### M4 — Settings UI

Thay placeholder bằng giao diện thật, copy đời thường, role visibility thật và trạng thái đầy đủ. Không thay đổi AppShell/brand ngoài phần cần thiết.

### M5 — Kiểm thử

Chạy PostgreSQL integration trong database/schema test riêng: migration, tạo user, role matrix, last-admin, khóa user, revoke sessions, password change, concurrent updates, auth guard. Dùng account test và cleanup đúng ownership.

Chạy:

```powershell
.\scripts\check.ps1 -EnvFile .env.auth.local
```

Browser E2E thật tại 3000/8000: admin tạo member, member đăng nhập đổi mật khẩu, member bị chặn Settings quản trị, admin khóa member, session bị thu hồi, responsive 3 viewport, không console/page/5xx.

### M6 — Bàn giao

Cập nhật:

- `docs/orchestration/progress/AUTH-16.md`
- `docs/orchestration/handovers/AUTH-16.md`
- `docs/orchestration/evidence/AUTH_16_RESULTS.json`
- `docs/AUTHENTICATION.md`, `docs/ARCHITECTURE.md`, `docs/DECISIONS.md`, `docs/UNCONFIRMED_REQUIREMENTS.md`
- `docs/PROJECT_STATUS.md` và trạng thái orchestration.

## H. Definition of Done

1. `/settings` không còn placeholder; tài khoản, phiên và quản trị người dùng hoạt động thật.
2. Quyền được kiểm tra ở Backend, UI chỉ phản ánh quyền đã xác minh.
3. Không khóa/xóa được admin cuối cùng; khóa user thu hồi phiên.
4. Password/session secrets không lộ ở bất kỳ response/UI/log/evidence nào.
5. Full gate và browser E2E đạt sau lần sửa cuối.
6. UI không dùng technical jargon, không tạo dữ liệu bán hàng hoặc yêu cầu dữ liệu doanh nghiệp thật.

**Bắt đầu M0 ngay và cập nhật tiến độ sau từng mốc.**
