# AUTH-QA-10 — Nghiệm thu local với PostgreSQL thật

Ngày 2026-11-22, Asia/Saigon. **READY_FOR_REVIEW / LIVE_PG_VERIFIED**. Người dùng đã cấu hình PostgreSQL native `127.0.0.1:5433` qua helper; `.env.auth.local` được Git ignore. Báo cáo này thay thế trạng thái chờ credential trong các bàn giao trước, không thay thế lịch sử kiểm thử của các mốc đó.

Ứng dụng truy cập tại **http://127.0.0.1:3000/login**, FastAPI nội bộ `127.0.0.1:8000`. App DB `retail_decision_ai` đã upgrade đến `20261122_0001`. Tài khoản ứng dụng `admin` được tạo thật bằng CLI, băm Argon2id, active/admin và bắt buộc đổi mật khẩu lần đầu. Đăng nhập bằng mật khẩu khởi tạo theo yêu cầu local đã xác minh qua API và trình duyệt; mật khẩu/hash/quyền/cờ first-change của admin được giữ nguyên sau kiểm thử.

## Thay đổi và lỗi được sửa

| File | Thay đổi |
|---|---|
| `services/api/tests/ai/test_launcher_env.py` | Loại DSN app/test khỏi môi trường subprocess của test launcher; thêm regression bảo đảm credential không bị kế thừa. Không sửa kỳ vọng 503 của ca thiếu cấu hình. |
| `apps/web/src/components/auth/login-view.tsx` | Điều hướng document mới sau login, ngăn trạng thái pending và mật khẩu còn trong trang được Next.js giữ lại. Dùng POST và khóa form trước hydration. |
| `apps/web/src/components/auth/change-password-view.tsx` | Điều hướng document mới sau đổi mật khẩu/logout; form POST và khóa nhập/gửi trước hydration. |
| `apps/web/src/components/layout/app-shell.tsx` | Logout thành công hoặc phiên đã hết hạn trở về document login mới. |
| `apps/web/src/lib/use-hydrated.ts` | Hook nhỏ dùng `useSyncExternalStore`, cùng cách nhận biết client đã có trong repository. |
| `apps/web/tests/e2e/auth-09-authenticated-flow.playwright.txt` | Regression no-JS/pre-hydration, logout rồi login lại không reload thủ công; kiểm tra body BFF thật qua request context để không bị document navigation hủy response body. |

Lần full gate đầu sau khi cấp credential: **1 failed, 132 passed** do test launcher vốn giả định không có DATABASE_URL nhưng kế thừa DSN của parent. Browser cũng tái hiện pending state giữ lại sau logout và native form GET nếu submit trước hydration. Các lỗi này đã được sửa, không skip hoặc hạ assertion.

## Lệnh đã chạy và kết quả

| Hạng mục | Lệnh / cách chạy | Kết quả quan sát |
|---|---|---|
| PG integration | Python trong `.venv`, nạp dotenv trong memory rồi `python -m pytest tests/auth/test_postgres_auth_integration.py -q --strict-markers` tại `services/api` | **4 passed**, không skip; schema cách ly và sentinel đạt |
| App migration | Alembic `command.upgrade(cfg, "head")`, DSN truyền trong `config.attributes`, cwd `services/api` | Revision **20261122_0001**, chỉ upgrade app DB |
| Admin bootstrap | `app.modules.auth.cli.main(["create-admin", "--username", "admin"])`, mật khẩu qua env tạm trong process | **CREATED**, không ghi credential vào tham số tiến trình hoặc báo cáo |
| Full gate sau sửa runtime | `.\scripts\check.ps1 -EnvFile .env.auth.local` | **134 pytest passed, 0 failed/skipped** (gồm 4 PG); **22 Web unit passed**; lint/typecheck/build exit **0** |
| Runtime | `.\scripts\dev.ps1 -ApiEnvFile .env.auth.local -SkipWeb`; `npm.cmd run start` tại `apps/web` | API8000 + Web3000; không dùng 3001/8001 |
| API smoke | HTTP client thật, token chỉ giữ trong memory | health/login/me/logout **200**; nghiệp vụ trước first-change **403**; phiên thu hồi **401** |
| Browser chính | `playwright-cli -s=authqapglive run-code --filename=tmp/auth-live/browser-live.js` | **44 checks**, 0 JS/unexpected console errors; admin first-change, cookie, rotation, các route và responsive |
| Backend outage | Dừng đúng cây tiến trình API dự án; `browser-outage.js` | **4 checks**; error UI tiếng Việt, nội dung bảo vệ ẩn, BFF **503** thật |
| Recovery / logout | Restart API với env local; `browser-finish.js` | **10 checks**; nút retry phục hồi, logout thu hồi phiên, đăng nhập lại bằng mật khẩu đã đổi |
| E2E regression cập nhật | Bản chạy từ file E2E trong repository, chỉ thay tài khoản/mật khẩu kiểm thử bằng account tạm sở hữu và đường dẫn evidence | **38 checks**, 0 JS errors; body BFF login/change-password không có bearer token |

Tổng **96 browser checks** trên Next.js/FastAPI/PostgreSQL thật, không dùng API mock. Dashboard kiểm tra ở 1440×900, 768×1024, 375×812; login kiểm tra tại ba độ rộng tương ứng. Các trang `/sales`, `/settings` chỉ xác minh auth/navigation/layout, không tính là đã triển khai nghiệp vụ.

Full gate được chạy sau lần sửa runtime cuối cùng. Sau đó chỉ điều chỉnh script E2E để đọc response trước/sau document navigation đúng cách và gửi Content-Type JSON đúng contract; chính regression đã chạy lại đạt 38 checks. Output full gate: [full-check-output.txt](auth_qa_10_live/full-check-output.txt). Có hai warning Backend không chặn gate (AnyIO deprecation và Joblib đếm core Windows), cùng warning Node module type đã có.

## Bảo toàn và bàn giao

- Tài khoản tạm `auth_e2e_<random>` được tạo riêng trong app DB để kiểm thử mật khẩu trên stack canonical, rồi xóa đúng ID + username sở hữu cùng sessions phụ thuộc. Sau dọn còn một user app là admin. Không đổi mật khẩu admin để chạy test.
- Test DB `retail_decision_ai_test` không còn schema `auth_test_<16hex>` hoặc `auth_sentinel_<16hex>` của các lượt kiểm thử. Không downgrade app DB hoặc xóa bảng public.
- **26/26 file dữ liệu/model** khớp SHA-256 với `AUTH_QA_10_BASELINE.json`. Provenance analytical được giữ nguyên, không khẳng định là dữ liệu doanh nghiệp thật.
- Browser kiểm thử đã đóng. API8000/Web3000 được giữ chạy. Script/log tạm chứa credential kiểm thử được dọn; JSON và ảnh evidence không chứa DSN, bearer token hay password hash.
- Không commit, push, deploy hoặc tự gán USER_APPROVED. Full RBAC, quản lý Sales/Settings, Gemini qua internet và nghiệm thu production là phạm vi tiếp theo.

Chi tiết máy đọc và hash source: [AUTH_QA_10_LIVE_ACCEPTANCE.json](AUTH_QA_10_LIVE_ACCEPTANCE.json). Bước đề xuất: triển khai nghiệp vụ nhập và quản lý dữ liệu bán hàng sau khi người dùng review mốc Auth này.
