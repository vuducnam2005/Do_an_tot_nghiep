# Review sau bàn giao AUTH-09

Ngày **2026-11-22, Asia/Saigon**, main/HEAD UNBORN. Kết luận **CHANGES_REQUESTED / LIVE_POSTGRES_NOT_READY**. AUTH-09 đã có code và checks offline; chưa đạt gate PostgreSQL/admin thật. Không yêu cầu làm lại từ đầu.

## Kiểm tra Codex đã thực chạy

- Đọc handover, results, progress, auth/db/migrations/test fixture. Handover tự ghi `CODE_AND_OFFLINE_CHECKS_PASS__LIVE_PG_PENDING_USER_ACTION`, `live_postgres_admin_created=false`.
- GET `/health` ở8000 và3000 đều200, auth_status IMPLEMENTED. Giá trị này chỉ nói có code, không xác nhận DB đã cấu hình.
- Một lần POST trực tiếp `/api/v1/auth/login` với tài khoản khởi tạo người dùng yêu cầu → **503 AUTH_NOT_CONFIGURED**. Không token được trả, không đổi password hay DB. [Bằng chứng live](POST_AUTH_09_LIVE_REVIEW.json).
- Backend `python -m pytest tests/auth -q -rs` → exit0, **8 passed,3 skipped,1 warning**;3 test PG skip do thiếu TEST_DATABASE_URL.
- Web `npm.cmd run test:unit` → exit0, **22 passed**. Node có warning MODULE_TYPELESS_PACKAGE_JSON đã hiện.
- Không chạy lại toàn suite/lint/typecheck/build/browser ở lượt này; các con số112 pytest,22 unit,97/29/82 browser thuộc agent bàn giao. Không gọi PG với credential đoán, không chạy destructive integration fixture.

## R1 — P0: PostgreSQL/runtime chưa được nối, account chưa được xác minh

Hiện process environment không có DATABASE_URL/TEST_DATABASE_URL, repo search chỉ thấy env template; runtime login503. PostgreSQL native5433 có listener nhưng chưa có bằng chứng kết nối với quyền phù hợp. Account admin chưa được tạo theo handover, không dùng successful in-memory E2E làm bằng chứng user PostgreSQL thật.

## R2 — P0: fixture PostgreSQL có thể phá dữ liệu nếu cấu hình nhầm

`services/api/tests/auth/test_postgres_auth_integration.py`:

- Dòng48 chạy migrations lên DSN lấy trực tiếp từ TEST_DATABASE_URL.
- Dòng52 chạy `TRUNCATE TABLE auth_sessions, auth_users RESTART IDENTITY CASCADE`, không có guard nhận diện database test hoặc schema tạm sở hữu.
- Dòng67 downgrade `base` trên cùng DSN, có thể drop bảng nếu cấu hình test trỏ nhầm DB ứng dụng.

Chưa quan sát mất dữ liệu; các tests đang skip. **Không chạy chúng với DSN được điền mới trước khi sửa cô lập.** Fixture phải chỉ tác động schema tạm được tạo riêng và xác minh quyền sở hữu, có guard reject app DB/public trước migration hoặc mutation.

## R3 — P1: full check có thể xanh dù gate Auth thật chưa chạy

Module-level skipif ở dòng26 tự bỏ3 integration tests khi thiếu URL; root check dùng pytest exit0 nên báo đạt. Phải có gate bắt buộc cấu hình/test PG cho nghiệm thu AUTH, không dùng skip là PASS/hoàn tất. Các unit-only commands có thể chạy riêng và báo đúng phạm vi.

## Điểm cần phủ thêm khi sửa

- `_alembic_config` dòng40 đưa DSN thẳng vào ConfigParser `set_main_option`; URL có percent-encoded password cần xử lý đúng, không in secrets. Đây là yêu cầu test cần bổ sung, chưa kết luận đã có sự cố với credential thật.
- CLI bootstrap hiện không có điều kiện môi trường rõ cho credential khởi tạo yếu theo yêu cầu local; bổ sung guard để không dùng cơ chế này ngoài local development, không hardcode secret.

Prompt tiếp theo duy nhất: [AUTH-QA-10](../prompts/AUTH-QA-10-live-postgresql-and-safe-tests.md), kết nối/khởi tạo thực và kiểm thử an toàn; SALES đợi gate này, không xây tiếp dựa trên Auth live503.
