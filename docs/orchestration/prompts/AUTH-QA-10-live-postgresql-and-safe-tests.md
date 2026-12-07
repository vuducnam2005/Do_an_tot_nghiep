# AUTH-QA-10 — Chốt PostgreSQL thật, tài khoản admin và kiểm thử an toàn

## A. Task Metadata

- **Task ID: AUTH-QA-10. Priority P0.** Giao một agent duy nhất: Claude Code **hoặc** Antigravity, làm tuần tự M0–M6.
- Workspace `D:/luufilecode/DoAnTotNghiep`. Ngày tạo **2026-11-22, Asia/Saigon**. Status **READY_FOR_HANDOFF**, chưa triển khai AUTH-QA-10.
- Branch main, HEAD **UNBORN**. Baseline `docs/orchestration/evidence/AUTH_QA_10_BASELINE.json`. Review bắt buộc `AUTH_QA_10_REVIEW.md` và `POST_AUTH_09_LIVE_REVIEW.json` cùng thư mục.
- Tiếp nối AUTH-09, **không viết lại Auth/UI từ đầu**. User đã yêu cầu tài khoản ứng dụng **admin/admin123**, bootstrap idempotent và bắt buộc đổi mật khẩu lần đầu.
- Địa chỉ duy nhất cho người dùng **http://127.0.0.1:3000**, Backend8000, PostgreSQL native18 hiện5433. Không đưa link preview3001/8001; test tự động được dùng port tạm cô lập rồi dọn.

## B. Business Context

Người dùng đã chạy AUTH-09. Code đăng nhập/session/BFF/UI đã có, nhưng handover ghi PostgreSQL thật chưa cấu hình, admin chưa được tạo và3 integration tests bị skip. Codex vừa kiểm tra runtime: **login503 AUTH_NOT_CONFIGURED**, health200 không chứng minh Auth sử dụng được.

Hoàn thành phần còn thiếu để người dùng đăng nhập thật, đồng thời sửa fixture có lệnh TRUNCATE/downgrade chưa cô lập. Chưa triển khai SALES khi bước nền tảng này chưa chứng minh được. Không dùng harness in-memory hoặc fixture thành công để báo đã có account PostgreSQL.

## C. Current System Context

Đọc theo thứ tự:

1. `AGENTS.md`, `apps/web/AGENTS.md`, `docs/orchestration/PROJECT_CONTEXT.md`, `CURRENT_STATE.md`, `TASK_BOARD.md`, `HANDOFF_PROTOCOL.md`.
2. `docs/orchestration/handovers/AUTH-09.md`, `progress/AUTH-09.md`, `evidence/AUTH_09_RESULTS.json`, review/baseline AUTH-QA-10.
3. `services/api/app/{db,modules/auth}/`, `core/config.py`, `core/errors.py`, migrations/env.py, migrations/versions, alembic.ini; tests/auth toàn bộ, conftest và scripts/check.ps1.
4. `apps/web/src/lib/auth/`, BFF route, login/change-password, page guards; tests/e2e/auth-09*.playwright.txt và types/client để bảo toàn contract.
5. `.env.example`, `.gitignore`, `infra/compose.postgres.yml`, CI, `docs/AUTHENTICATION.md`, README. Giữ DESIGN.md/tokens/brand, không chú thích demo/giả lập trên UI.

Skills `.agents/skills/<name>/SKILL.md`: `ponytail`, `retail-api-development`, `retail-quality-assurance`, Playwright và React/UI skill nếu chạm phần đó. Không thêm auth framework/dịch vụ mới.

Bằng chứng Codex đã chạy ở lượt review: **8 auth tests pass +3 PG tests skipped**, **22 Web unit pass**, API login503. Không chạy lại full suite/build/browser trong review này. Các số112 pytest pass/3 skip và browser mock trong AUTH-09 là lịch sử bàn giao, chưa phải kết quả PostgreSQL thật.

## D. Objective

Sửa an toàn PG integration tests và gate nghiệm thu, thiết lập kết nối PostgreSQL local có kiểm chứng, chạy migrations, bootstrap admin thật, xác minh Web/API session với PostgreSQL thật và bàn giao tại3000. Không còn báo “hoàn tất Auth” khi3 tests PG chưa chạy.

## E. In Scope

- R1: local DB configuration/setup giúp nhập credential an toàn; migrations/bootstrap/run instructions thực sự tái chạy được.
- R2: cô lập fixture PG trước mọi DDL/DML, không TRUNCATE/downgrade DB app/public.
- R3: check bắt buộc PG cho nghiệm thu Auth, không skip silently; CI/test config và docs đồng bộ.
- Bootstrap môi trường local, real PostgreSQL tests +real authenticated E2E, giữ API/security/UI hiện tại trừ sửa lỗi liên quan được chứng minh.

## F. Out of Scope

- Không viết Sales/import CSV hoặc CRUD user/roles mới, OAuth/SSO/MFA, refresh framework, PostgreSQL replacement hoặc auth bypass.
- Không đổi/reset PostgreSQL password/service/port/pg_hba.conf, không dò credentials, không dùng app admin123 làm password DB.
- Không drop/truncate DB/tables có sẵn, restore snapshot, đổi user password đã có, thay data/Gold/models/KPI/ML hoặc gọi Gemini thật.
- Không commit/push/merge/deploy production hoặc cài/chỉnh OS/global tooling để vượt credential blocker.

## G. Implementation Requirements

### M0 — Baseline và tái hiện

- Kiểm tra Git/source hiện hành, handover và hash trước sửa. Tạo `docs/orchestration/progress/AUTH-QA-10.md` +snapshot/data hashes; không restore theo baseline hoặc ghi đè task khác.
- Kiểm tra live health/login một cách giới hạn, không brute force hoặc đổi password admin. Phân biệt code đã có với DB/user đã được xác minh.
- **Không chạy3 PG integration tests với DSN mới trước khi hoàn tất M1.** Đọc lệnh destructive trong fixture, lập allowlist tài nguyên test được tạo riêng. Không dùng skip cũ làm nghiệm thu.

### M1 — Cô lập PG tests và bỏ gate xanh giả

- Sửa `tests/auth/test_postgres_auth_integration.py` trước: không thực thi TRUNCATE auth_users/auth_sessions hoặc downgrade base trên namespace app/public.
- Dùng **database test riêng** và schema tạm tên sinh trong test, ví dụ `auth_test_<uuid>`. Tạo schema trước, mọi engine/session/Alembic version table/migration đều gắn đúng search_path/schema tạm; không fallback sang public.
- Guard validate TEST_DATABASE_URL trước kết nối/migration, database phải có tên test đã xác định và khác DB ứng dụng; xác minh `current_database()`/`current_schema()` khi kết nối. URL trỏ app DB hoặc public namespace bị từ chối **trước mutation**. Không cho thêm flag bỏ qua guard để suite xanh.
- Chỉ cleanup schema tạm được tạo bởi **chính run hiện tại**, tên do code sinh, đúng connection/DB đã xác minh và nằm trong registry tài nguyên test. Không nhận tên schema từ đầu vào tùy ý rồi DROP CASCADE; không DROP DATABASE hoặc sửa bảng public. Có thể kiểm tra downgrade trong schema tạm này, không trong DB app.
- Sửa Alembic env để dùng provided connection/schema phù hợp fixture mà không phá CLI app migration. DSN/password có `%`, `@`, `:`, Unicode phải được URL-encode/ConfigParser xử lý đúng; không in URL hoặc mật khẩu vào output/log.
- Thêm regression unit không cần DB để chứng minh app DSN/unsafe schema bị chặn trước call SQL, và PG sentinel test chứng minh user app/public không bị xóa khi integration suite chạy.
- Bỏ module skipif tự động che thiếu TEST_DATABASE_URL trong gate nghiệm thu. Full `check.ps1`/Auth verification phải fail rõ với trạng thái cấu hình thiếu, exit nonzero, thay vì báo pass với PG tests skip. Lệnh unit-only vẫn có thể chạy riêng và ghi đúng phạm vi, không gọi đó là full check.

### M2 — Kết nối local có thể dùng thật, không lộ credential

- Ưu tiên PostgreSQL18 native hiện có tại127.0.0.1:5433; `C:/Program Files/PostgreSQL/18/bin/psql.exe` có sẵn. Không cài thêm PG hoặc đổi5433; Docker daemon lúc review không chạy và không phải điều kiện nếu dùng native.
- Dùng cấu hình được người dùng cung cấp qua env/file ignored. Không đoán password postgres, không reset hoặc đổi auth method; credential ứng dụng admin123 không phải credential DB.
- Tạo helper local nhỏ, ví dụ `scripts/configure-auth-db.py`: nhận DB username/host/port/names, password qua **getpass tại terminal local** hoặc secret env/PGPASSFILE đã được cấu hình hợp lệ; không plaintext CLI args, không hỏi người dùng dán password lên chat. Khi thiếu credential, hướng dẫn một lần cách người dùng nhập tại terminal hoặc điền file local, không chỉ lặp “thiếu DATABASE_URL”.
- Helper validate kết nối có timeout, escape password đúng bằng URL builder/driver; tạo env **`.env.auth.local`** (khớp ignore pattern) bằng cách không ghi đè file đã có. Không in DSN/password, không chép sang NEXT_PUBLIC_* và không ghi bootstrap password lâu dài vào file.
- App DB `retail_decision_ai` và test DB `retail_decision_ai_test` tách biệt. Nếu chưa có và account kết nối được cấp quyền CREATE DATABASE cho nhiệm vụ này, có thể tạo đúng hai DB mới đó; kiểm tra tên/owner trước. Không ALTER ROLE/grant superuser, không dùng hoặc xóa database của project khác.
- Nếu cần credential/quyền mà môi trường chưa cung cấp, ghi PENDING_USER_ACTION cho đúng bước; helper/code/docs/checks không phụ thuộc vẫn phải hoàn thành. Không fake kết nối để đạt DoD; không tự đánh dấu completed khi vẫn thiếu login thật.

### M3 — Migration, bootstrap và quy tắc account

- Chạy `alembic upgrade head` lên **DB app đã xác minh**, không downgrade/recreate/reset. Kiểm tra tables/version/constraints và quyền ghi tối thiểu cho app; ghi bằng chứng không có DSN/password.
- Bootstrap tài khoản theo yêu cầu **admin/admin123** qua CLI hiện có, environment tạm/getpass. Không hardcode password fallback hoặc seed ở startup; mật khẩu Argon2id, must_change_password=true.
- Nếu admin đã tồn tại, giữ nguyên password/is_active/is_admin, báo EXISTS và xác minh theo quyền hiện có; không reset về admin123. Không tự claim credential khởi tạo còn đúng nếu đã được người dùng đổi.
- Bổ sung guard bootstrap local-development cho credential khởi tạo cố định: chạy ở production/non-local không được dùng bootstrap password yếu này. Không tạo bypass qua tham số hoặc tests để lách guard; không cấm CLI tạo admin hợp lệ bằng password riêng trong scope khác nếu chưa khảo sát.
- Kiểm tra idempotence bằng query/hash hoặc session probe không lộ hash/token. Bootstrap lại không thay password/flags. Không ghi secret mới trong evidence.

### M4 — Chạy kiểm thử PostgreSQL thật và full check

- Chạy toàn bộ tests/auth trên test DB/schema tạm an toàn đã sửa. Ba test trước đây bị skip phải thực sự chạy; không SQLite, memory auth harness hoặc dependency override auth trong bằng chứng PG.
- Thêm edge cases DSN đặc biệt, cleanup chỉ schema được sở hữu, app/test DB trùng bị từ chối, bootstrap guard và non-escalation, migrations idempotent. Xác minh app user/phiên hiện có không bị fixture cleanup tác động.
- Chạy lifecycle thật trên account test riêng: login đúng/sai/inactive, first-change403, change-password rotate/revoke, me/business routes, expiry/deactivate/logout và DB outage503; session DB chỉ token hash, không plaintext.
- Cập nhật CI PG service/config nếu cần; CI YAML đã có không đồng nghĩa remote job đã chạy. Không commit credential thật, không thêm skip/ignore để đạt xanh.
- Cho `scripts/check.ps1` hoặc helper verification có cách nạp **file env explicit** an toàn cho tests khi cần; core settings vẫn không auto-scan dotenv. Không parse/eval nội dung dotenv bằng PowerShell. Full check phải có PG thực và không bỏ3 tests này.
- Chạy toàn suite Backend +Web unit +lint/typecheck/build sau sửa cuối, báo số quan sát thực. Build không gọi DB/network Auth lúc compile hoặc cache dữ liệu riêng tư.

### M5 — Runtime canonical và browser có PostgreSQL

- Khởi chạy lại **đúng các process dự án đã xác định** ở8000/3000 với env app thực; không kill hàng loạt, không đổi port hoặc đưa link kiểm thử tạm cho người dùng.
- Xác minh /login→đổi password→Dashboard→reload→logout qua BFF cookie thật và PostgreSQL thật bằng **account/DB test**, không đổi password của admin local người dùng cần dùng.
- Với admin local: nếu mới bootstrap, chỉ xác minh login khởi tạo trả must-change, me hoạt động, business API403 trước đổi; logout session probe sau đó. Giữ admin123 để người dùng tự đổi lần đầu; không reset account có sẵn để làm điều này.
- Browser phải còn logo/slogan/tokens Retail Signal, lỗi/pending/focus/responsive đúng; không thêm nhãn demo/giả lập hoặc nút bypass. Kiểm tra không token trong JS JSON/storage/URL, no-store/cookie HttpOnly/Origin protection giữ đúng.
- Luồng authenticated E2E phải dùng PostgreSQL thật, không page.route login-success hoặc in-memory harness cho gate này. Fault injection được dùng riêng để kiểm tra lỗi và ghi rõ phạm vi mock.
- Có evidence API statuses/browser/network/pageErrors/PG migration+account, không password/token. Chỉ health200 hoặc auth_status IMPLEMENTED là chưa đủ.

### M6 — Docs và bàn giao không gây hiểu nhầm

- Cập nhật docs/AUTHENTICATION.md, README, PROJECT_STATUS, env example/ignore/scripts docs theo cách chạy đã thực kiểm chứng. Không sửa historical AUTH-09 evidence thành “đã pass PG” hoặc xóa thông tin skip cũ.
- Tạo `docs/orchestration/handovers/AUTH-QA-10.md`, evidence kết quả và source snapshot mới, hash analytical data/model giữ nguyên. Ghi app DB/test DB identity đã redacted, schema tạm đã cleanup, account status CREATED/EXISTS/NOT_CREATED và lý do.
- READY_FOR_REVIEW chỉ khi **login canonical +PG suite thật không skip +bootstrap đúng +test isolation** đạt. Thiếu credential thì báo **PENDING_USER_ACTION / LIVE_PG_NOT_VERIFIED**, không tuyên bố hoàn tất và không tự chuyển sang SALES.

**Bắt buộc tiến độ:** sau mỗi mốc **M0–M6**, cập nhật cả chat và `docs/orchestration/progress/AUTH-QA-10.md`: thời gian Asia/Saigon, đã làm, file chạm, lệnh/cwd/exit và kết quả thực, blocker, bước tiếp. Mốc dài có cập nhật khi có tiến triển; không bịa phần trăm, không dừng ở kế hoạch hoặc yêu cầu người dùng chạy lại nguyên AUTH-09.

## H. Data & API Contract

- Giữ Auth-09 APIs/login/me/logout/change-password, opaque Bearer8h, HttpOnly BFF, first-password-change, status401/403/429/503 và business success schemas hiện có.
- Mục tiêu: cấu hình/migrate thành công thì login trả200 session thật; không cấu hình vẫn503 an toàn, không fake thành200. Password sai401 không bị biến thành503 hoặc bypass.
- `/health` vẫn public; không lộ connection string, user details hoặc secret. Không dùng health200 làm DB readiness; readiness helper kiểm tra connection/migration theo code rõ.
- Schema app/public không là vùng fixture cleanup. Migrations/cleanup tests chỉ được tác động schema tạm do run sở hữu; guard trước SQL mutation, không option tắt.
- Không thay classification/Gold/models/KPI, không đổi API quyền truy cập để có ảnh đẹp; không gọi Gemini thật hoặc mở SALES trong task.

## I. File Ownership & Directory Structure

```text
services/api/                                  # Backend Python duy nhất
  tests/auth/test_postgres_auth_integration.py  # Fix fixture/isolation/real tests
  tests/auth/                                  # Guard/DSN/bootstrap regression
  migrations/env.py                            # Provided connection/schema đúng khi test
  app/db/session.py                            # Chỉ connection/error fixes có chứng cứ
  app/modules/auth/cli.py                      # Bootstrap guard/idempotence, không reset
scripts/configure-auth-db.py                   # Local credential input/getpass, no secret output
scripts/check.ps1                             # Required real-PG gate +explicit env nếu cần
.github/workflows/ci.yml                       # PG tests thực, không skip gate
.env.example, .gitignore                       # Template và ignore, không credential thật
.env.auth.local                               # File ignored local được user cung cấp, không commit
apps/web/                                     # Chỉ fix Auth integration có lỗi thực; giữ brand
docs/AUTHENTICATION.md                         # Kết nối/setup/verify thực
docs/orchestration/progress/AUTH-QA-10.md       # M0–M6
docs/orchestration/handovers/AUTH-QA-10.md       # Bàn giao
docs/orchestration/evidence/AUTH_QA_10_*       # No secrets, no fabricated PG pass
data/                                         # Bảo toàn analytical/model
```

Không dựng root Backend/Frontend khác, không framework/service mới. Agent ghi progress/handover/evidence riêng; Codex giữ prompt/review/PROJECT_CONTEXT/CURRENT_STATE/TASK_BOARD. File ngoài allowlist phải có lý do cụ thể trước sửa; không sửa nghiệp vụ Sales/ML.

## J. Quality Requirements

- Giải quyết lỗi gốc tối thiểu, không bỏ code Auth đã có. DB thật, fail-closed, Argon2id/session/revocation đúng; không seed ở request/startup.
- Password/DSN/token không xuất hiện trong logs, error, CLI args, screenshot hoặc evidence. File env mới ignored, không ghi đè file người dùng.
- Không sửa global config/security/pg_hba để tiện kết nối. Không auto-destructive fallback khi test schema không hợp lệ.
- Giữ TypeScript strict/design/accessibility, cổng3000/8000; không nhãn demo/giả lập trên UI, metadata nội bộ trung thực.

## K. Testing Plan

1. Guard tests: TEST URL thiếu/sai/same-app DB/unsafe schema phải fail trước SQL; không có destructive call nếu guard fail. Percent-encoded secret không rò lỗi/config.
2. PG thật: schema isolation, migration up/down chỉ trong schema sở hữu, bootstrap idempotent/concurrency/non-escalation, account/session lifecycle, public/app sentinel vẫn còn sau suite.
3. Release gate: thiếu TEST_DATABASE_URL → nonzero/PENDING rõ; đủ config → tất cả PG tests chạy, không skipped hoặc harness thay thế.
4. CLI: local bootstrap theo yêu cầu, existing user không bị ghi đè, non-local credential guard, no password command-line/log.
5. Full `scripts/check.ps1` sau sửa cuối với env explicit/secret-safe: pytest gồm PG tests, Web unit/lint/typecheck/build; ghi pass/fail/skip thực, không đổi tests để xanh.
6. Real authenticated browser E2E trên test account +real PG, canonical runtime admin probe giữ password user, regression toàn business routes, cookie/Origin/logout/expired/session behavior đúng.
7. Analytical data/model hashes và backup account hiện có được bảo toàn; test cleanup tài nguyên tạm xác minh đúng identity trước khi thực hiện.

## L. Definition of Done

- PostgreSQL app/test cấu hình đúng, migrations/admin thật được xác minh, login không còn503 do thiếu config.
- Không fixture TRUNCATE/downgrade app/public, cleanup chỉ tài nguyên tạm sở hữu, guard có tests.
- PG suite/full check/browser thật chạy không skip gate, không memory substitute; report không lộ secret, không đổi password admin của user.
- Docs/progress/handover/snapshot đủ, UI hiện hành tại3000 và quyền Auth giữ đúng; READY_FOR_REVIEW khi đạt, không tự USER_APPROVED/commit/push.

## M. Handover Format

1. Đã hoàn tất phần còn thiếu của AUTH-09 như thế nào; trước503/3 skip, sau kết quả gì.
2. File tạo/sửa theo scripts/tests/migrations/Backend/Web/docs.
3. DB app/test và schema ownership đã kiểm chứng, migration revision, admin CREATED/EXISTS hoặc NOT_CREATED; không DSN/password/token.
4. Lệnh/cwd/exit và test counts thực, tách real PG/live browser/mock faults; bằng chứng không3 tests PG bị skip.
5. URL3000/login, trạng thái account khởi tạo và first-change; không tiết lộ mật khẩu mới của người dùng. Hash analytical/model và app/test isolation.
6. Giới hạn/PENDING cụ thể nếu còn; chỉ đề xuất Sales sau khi real Auth gate đạt, không tự mở rộng scope.

## N. Prohibited Actions

- Không chạy fixture PG destructive cũ với credential mới trước sửa isolation, không TRUNCATE/downgrade/drop app/public/DB/volume, không flag bỏ guard.
- Không đoán/reset PostgreSQL password/pg_hba/service, log secrets, yêu cầu dán mật khẩu trên chat hoặc ghi token vào evidence.
- Không báo đã tạo admin/hoàn tất Auth dựa health200 hoặc mock harness, không skip/ignore PG gate để suite xanh, không bypass Auth.
- Không reset password/flags account tồn tại, tự đổi mật khẩu admin để chụp ảnh, giả dữ liệu hoặc thay Gold/models/ML/rules.
- Không đổi port giao diện, commit/push/merge/deploy, cài/chỉnh global/system hoặc gọi Gemini thật.
- **Hoàn tất patch +setup có thể dùng +kiểm chứng thật +tiến độ và bàn giao; không chỉ lặp lời nhắc thiếu DATABASE_URL.**
