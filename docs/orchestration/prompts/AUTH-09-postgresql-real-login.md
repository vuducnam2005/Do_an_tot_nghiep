# AUTH-09 — PostgreSQL, đăng nhập thật và tài khoản quản trị

## A. Task Metadata

- **Task ID: AUTH-09. Priority P0.** Một agent duy nhất: Claude Code **hoặc** Antigravity. Thực hiện code, migration, khởi tạo tài khoản, kiểm thử và bàn giao; không chỉ viết kế hoạch.
- Workspace: `D:/luufilecode/DoAnTotNghiep`. Ngày tạo **2026-11-22, Asia/Saigon**. Status **READY_FOR_HANDOFF**, chưa triển khai AUTH-09.
- Branch `main`, HEAD **UNBORN**. Baseline: `docs/orchestration/evidence/AUTH_09_BASELINE.json`; khảo sát: `AUTH_09_PRECHECK.json` cùng thư mục. Đọc thay đổi hiện hành trước sửa, không restore theo snapshot hoặc dùng Git diff trống để kết luận sạch.
- Người dùng **đã yêu cầu tài khoản ứng dụng `admin` với mật khẩu khởi tạo `admin123`**. Đây là tài khoản ứng dụng, không phải tài khoản PostgreSQL. Chỉ báo đã tạo sau khi ghi thật vào PostgreSQL và xác minh luồng đăng nhập.
- **Cổng cố định:** Web duy nhất `http://127.0.0.1:3000`, FastAPI nội bộ `127.0.0.1:8000`. Không đưa link3001/8001 cho người dùng; test tự động có thể dùng cổng tạm rồi dọn đúng tiến trình.

## B. Business Context

Hệ thống đã có nhận diện Retail Signal, /login, Dashboard, Analytics, Data Quality, Forecast, Assistant và Decisions. /login hiện mới là giao diện với form disabled; “Mở không gian phân tích” truy cập trực tiếp Dashboard, chưa có Auth/DB vận hành.

Đợt này hoàn thiện **đăng nhập thật**, lưu user/phiên tại PostgreSQL và bảo vệ cả FastAPI lẫn Web. Giữ logo, slogan **“Hiểu dữ liệu. Vững quyết định.”**, design tokens và UI tiếng Việt. Không thêm nhãn demo/giả lập trên UI, không mock runtime hoặc giả thành công.

Mật khẩu người dùng chọn là mật khẩu **khởi tạo local**. Băm Argon2id, chỉ dùng qua CLI bootstrap tường minh, bắt buộc đổi ở lần đăng nhập đầu trước khi dùng nghiệp vụ. Không tự tạo tài khoản mặc định ở startup, không hardcode credential vào frontend/Backend, không dùng thông tin này cho tài khoản database hoặc môi trường production.

## C. Current System Context

Đọc trước:

1. `AGENTS.md`, `apps/web/AGENTS.md`, `DESIGN.md`, `docs/DESIGN_SYSTEM.md`, `BRAND_GUIDELINES.md`, `REPOSITORY_STRUCTURE.md`, `ARCHITECTURE.md`, `DECISIONS.md`.
2. `docs/orchestration/PROJECT_CONTEXT.md`, `CURRENT_STATE.md`, `TASK_BOARD.md`, `HANDOFF_PROTOCOL.md`; `evidence/LOCAL_PORT_08_RESULTS.json`, `AUTH_09_PRECHECK.json`; các handover BRAND-UI-07/DS-06 nếu cần xác nhận behavior.
3. `services/api/app/{main.py,core/config.py,core/errors.py}`, routers business trong modules/analytics, modules/recommendations, ml, ai; schemas health; tests và dependency overrides hiện có.
4. `apps/web/src/components/auth/login-view.tsx`, `components/layout/{app-section-layout,app-shell}.tsx`, root/login/business routes, `lib/api/client.ts`, types và tests. Đọc installed Next guides `01-app/02-guides/authentication.md`, `authentication-with-cache-components.md`, route handlers và `cookies.md` dưới `apps/web/node_modules/next/dist/docs/`.
5. `.env.example`, requirements thường/optional, `.gitignore`, `scripts/dev.ps1`, `scripts/check.ps1`, `.github/workflows/ci.yml`; không đọc/in secret để làm báo cáo.

Skills `.agents/skills/<name>/SKILL.md`: `ponytail`, `retail-api-development`, `retail-quality-assurance`; UI dùng `retail-frontend-design`, `vercel-react-best-practices`, `playwright-cli` theo nhu cầu. Không thêm auth framework lớn hoặc Backend Node mới.

Khảo sát môi trường thực:

- Có **PostgreSQL18 native service `postgresql-x64-18` đang Running**, listener **5433**, psql tại `C:/Program Files/PostgreSQL/18/bin/psql.exe`. Ưu tiên dịch vụ này; không đổi port/service/pg_hba.conf, không đoán hoặc reset mật khẩu PostgreSQL.
- Docker CLI có sẵn nhưng `docker info` hiện không kết nối engine. Docker chỉ là phương án tùy chọn cho DB test mới, không phải điều kiện nếu dùng được PostgreSQL native.
- Chưa có SQLAlchemy/Alembic/driver/password-hash dependencies, module auth hoặc migrations trong source tại khảo sát.
- Lần kiểm chứng đầy đủ gần nhất: **104 pytest +17 Web unit**, lint/typecheck/build pass. Đó là mốc LOCAL-PORT-08, không phải AUTH-09 đã test; lượt viết brief này không chạy lại suite, chưa tạo user.

## D. Objective

Hoàn thành luồng **PostgreSQL → migrations → bootstrap admin → login → đổi mật khẩu lần đầu → truy cập nghiệp vụ → logout/phiên hết hạn**, có kiểm thử thật. Web vẫn3000, API vẫn8000; bảo toàn dữ liệu phân tích/ML và UI nhận diện hiện có.

## E. In Scope

- DB vận hành PostgreSQL, SQLAlchemy2 sync + Alembic + psycopg3 + thư viện Argon2id phù hợp đã pin.
- User, session, bootstrap CLI, login/me/logout/change-password, auth dependency trên mọi API nghiệp vụ.
- Next.js thin BFF cùng origin giữ session bằng HttpOnly cookie; FastAPI dùng Bearer token độc lập với Next.js, tái dùng cho Mobile tương lai.
- Login hoạt động thật, trang đổi mật khẩu, protected pages, logout và xử lý lỗi/expiry theo design system.
- DB/API/browser/CI tests, docs và tiến độ M0–M6; tạo `admin/admin123` thật ở local khi đủ kết nối DB.

## F. Out of Scope

- Không triển khai /sales/import POS, master products/orders, CRUD user management, multi-tenant, bảng quyền theo chi nhánh hoặc RBAC nhiều vai trò chưa được khảo sát. Chỉ thêm quyền quản trị tối thiểu `is_admin` theo tài khoản người dùng yêu cầu.
- Không OAuth/social login, reset mật khẩu qua email, tự đăng ký, MFA, refresh-token framework hoặc dịch vụ Auth bên thứ ba.
- Không chuyển DuckDB/Parquet thành Operational DB hoặc dùng SQLite/JSON/in-memory thay PostgreSQL runtime.
- Không thay Gold/models/KPI/ML/decision rules, không gọi Gemini thật hoặc triển khai production/commit/push.

## G. Implementation Requirements

### M0 — Baseline, kết nối và migration plan

- Đọc Git/source và mọi caller chịu tác động; tạo `docs/orchestration/progress/AUTH-09.md`, snapshot, hash data/model. Kiểm tra server3000/8000 đang chạy và định danh đúng process trước khi khởi chạy lại, không mở bản giao diện thứ hai.
- Kiểm tra PostgreSQL native5433 bằng công cụ có sẵn và cấu hình kết nối được cung cấp. Không tự sửa service, auth method, tài khoản database hoặc password; không thử một loạt credential mặc định. Không nhầm `admin123` ứng dụng với mật khẩu DB.
- Dùng `DATABASE_URL` cho DB app và `TEST_DATABASE_URL` riêng cho tests. Env secrets ở file ignored/process environment, không `NEXT_PUBLIC_*`, không CLI args/password log. Có thể tạo file env local riêng của task nếu chưa tồn tại, chạy bằng `-ApiEnvFile`; không ghi đè `.env` hiện có. Nếu cần quyền/kết nối DB chưa có, ghi PENDING_USER_ACTION cho đúng bước, vẫn hoàn thành code/contract/tests độc lập; không báo user đã được tạo.
- Chốt migration mới chỉ tạo bảng auth, không động tới database/tables của ứng dụng khác. Nếu DB được chỉ định có dữ liệu, kiểm tra schema/version trước; không drop/truncate/reset hoặc chạy migration phá hủy.

### M1 — PostgreSQL và mô hình tối thiểu

- Thêm dependencies cần thiết với version thật tương thích FastAPI/Pydantic hiện có; tra tài liệu chính thức, pin và kiểm chứng, không đoán versions hoặc nâng toàn bộ stack.
- `app/db/` giữ engine/session/Base; resolve cấu hình đúng, không in DSN/password. Router sync dùng session theo request, rollback/close trên lỗi. Không mở network/DB khi import/build Next; không tự create_all/migrate tại HTTP startup/request.
- Alembic tạo `auth_users`: id, username normalized unique, display_name, password_hash, is_active, is_admin, must_change_password, created_at/updated_at UTC. Username nhận `admin`, không bắt phải là email.
- `auth_sessions`: id, user_id FK, token_hash unique, created_at/expires_at UTC và trạng thái thu hồi hoặc xóa row khi revoke. Index đủ cho token lookup/user revocation, không lưu token nguyên bản.
- Tách Operational PostgreSQL khỏi Analytical DuckDB/Parquet. DB lỗi/thiếu cấu hình → lỗi503 an toàn, **fail-closed**, không mở quyền truy cập hay fallback DB khác.

### M2 — Auth service, phiên và tài khoản admin thật

**Bootstrap tài khoản:**

- CLI trong Python, ví dụ `python -m app.modules.auth.cli create-admin --username admin`; password qua getpass hoặc env bootstrap riêng, không tham số dòng lệnh. Thực hiện local giá trị người dùng yêu cầu: **admin / admin123**.
- Chỉ chạy tường minh sau migrations; hash bằng **Argon2id** dùng thư viện được bảo trì. Không so sánh plaintext hardcode, không lưu mật khẩu trong DB/log/source/application config mặc định.
- Chạy lại CLI **không reset password, re-enable user hoặc nâng quyền** tài khoản cùng username đã tồn tại. Báo EXISTS/đòi thao tác quản trị riêng; không tự khẳng định account cũ vẫn dùng admin123. Unique constraint xử lý race trong transaction.
- Account mới `is_admin=true`, `is_active=true`, `must_change_password=true`. Credential khởi tạo này chỉ cho bootstrap local development; production không được tự seed account/mật khẩu cố định.

**Phiên xác thực:**

- Dùng **opaque Bearer token ngẫu nhiên tối thiểu32 bytes từ secrets**, DB chỉ lưu SHA-256 token hash, hết hạn tuyệt đối8 giờ, không auto-refresh trong task. Đây là token thật được kiểm tra DB mỗi request; không dùng JWT nếu không cần để tránh thêm key/refresh architecture.
- Password verify bằng thư viện Argon2id; sai user/password/disabled ở login đều401 message chung, không enumeration; unknown user vẫn thực hiện dummy hash verify phù hợp. Giới hạn username/password/body trước bước hash, không log request body.
- Mỗi login hợp lệ tạo token mới; bảo vệ fixation. Session expired/revoked/user inactive →401, thiếu cấu hình/DB down →503. Không chấp nhận token qua query string.
- Logout revoke đúng session hiện tại tại DB. Đổi mật khẩu yêu cầu mật khẩu hiện tại đúng, mật khẩu mới>=12 ký tự và khác mật khẩu cũ, giới hạn tối đa hợp lý; login vẫn phải nhận admin123 để xử lý lần đầu. Hash mới, xóa must_change_password và revoke mọi phiên cũ trong cùng transaction; cấp một session mới cho phiên đang đổi để tiếp tục.
- Trước khi đổi mật khẩu lần đầu, chỉ được me/change-password/logout; **mọi API nghiệp vụ trả403 PASSWORD_CHANGE_REQUIRED**, không chỉ redirect UI. Không tạo bypass cho admin.
- Chặn brute force local: guard nhỏ, bounded/thread-safe, tối đa5 lần thất bại/15 phút theo username normalized + client address, clock test được,429 khi vượt; không tin X-Forwarded-For tùy ý. Ghi giới hạn mỗi process, không coi là distributed production rate limit; không thêm Redis lúc này.

### M3 — API contract và bảo vệ nghiệp vụ

- Implement mục H với schema Pydantic request/response rõ, OpenAPI Bearer security; lỗi chuẩn ErrorResponse hiện có. Không trả password_hash, token_hash, DSN/SQL exception hoặc secret.
- `get_current_user` xác minh session + active user từ DB, không cookie/username/avatar do client tự khai. `require_business_user` kiểm tra thêm must_change_password.
- Áp dụng lên toàn bộ routers `/api/v1/dashboard`, `/analytics`, `/lakehouse`, `/forecast`, `/ai` (cả status/POST), `/recommendations`; inventory các endpoint để không sót đường đọc trực tiếp Gold/artifact.
- `/health` public, minimal và không chứa chi tiết tài khoản/DB secrets; auth_status schema/client/tests đổi từ NOT_IMPLEMENTED sang IMPLEMENTED đúng khi code đã có. Health200 không đồng nghĩa DB đang khả dụng: me/login phải fail503 khi DB không có.
- Không thêm flag AUTH_DISABLED hoặc development bypass runtime. Auth dependency override chỉ dùng trong test được scope rõ; không autouse override mọi test khiến suite auth không còn ý nghĩa.

### M4 — Web login/session thật, giữ giao diện

- Giữ logo/slogan/tokens/layout Retail Signal. Bỏ banner “đăng nhập chưa khả dụng”, bật form username/password, loading/error/invalid credentials/429/503 có nội dung tiếng Việt rõ; không prefill mật khẩu hoặc hiển thị credential trên màn hình.
- Bỏ link truy cập thẳng Dashboard cho người chưa đăng nhập. `/` và `/login` kiểm tra phiên thật; hợp lệ và đã đổi password thì về Dashboard, must-change thì /change-password, chưa có phiên thì login. `next` redirect chỉ cho path nội bộ hợp lệ/allowlist, chặn //host/absolute URL/encoded bypass/loop.
- Dùng **thin BFF Next Route Handlers cùng origin3000**, ví dụ `/api/v1/[...path]`, upstream FastAPI8000 qua env server-only `API_INTERNAL_BASE_URL`. BFF chỉ vận chuyển request/cookie, không chứa nghiệp vụ xác thực, không DB hoặc Backend Node riêng.
- FastAPI login/password-change trả token cho client API chuẩn; **BFF giữ token trong cookie HttpOnly** host-only, SameSite=Lax, Path=/, Max-Age theo expires_at. Secure=true ngoài local HTTP development; không access token trong localStorage/sessionStorage/JS-readable cookie hoặc JSON BFF trả cho browser.
- Browser API client dùng relative same-origin `/api/v1/...`; BFF gắn Bearer từ cookie khi gọi FastAPI, strip cookie/Authorization do browser tự chèn và không forward token tới host do user chọn. Allowlist upstream paths/methods, fixed server origin, giữ query validation; không thành open proxy/SSRF.
- Với BFF mutation (cả login/logout/change password), kiểm tra Origin chính xác theo origin cấu hình và JSON content type, reject cross-origin hoặc thiếu Origin không hợp lệ. Cookie SameSite không phải kiểm soát duy nhất. API Mobile tương lai gọi FastAPI bằng Bearer, không phụ thuộc cookie Next.js.
- Protected page/layout phải xác minh me với Backend server-side trước khi trả nội dung nghiệp vụ; chỉ kiểm tra cookie tồn tại là không đủ. Tuân thủ installed guide authentication-with-cache-components, không gọi DB/API me lúc build; private response no-store, không cache chéo user. Tránh flash nội dung nhạy cảm trước redirect.
- `/change-password` dùng thiết kế cùng brand; auth bắt buộc, không bị vòng redirect khi must-change. Logout thật trong shell/user control hiển thị user từ me; không có avatar/role giả.
- Xử lý401/403/503 tập trung, không retry POST tự động, không vòng redirect vô hạn. Logout thu hồi server rồi clear cookie; lỗi DB phải được thông báo đúng, không giả đã revoke. Không lộ token vào URL/log/error; không forward raw upstream Set-Cookie tùy ý.

### M5 — Kiểm chứng thật và regression

- Thực hiện mục K sau sửa cuối, gồm PostgreSQL thật. Không dùng SQLite/in-memory DB để thay integration Auth. CI thêm PostgreSQL service/test DB riêng; không giả CI remote đã chạy khi chỉ sửa YAML.
- Tests/E2E đổi password dùng **user/DB test riêng**, không đổi password của tài khoản admin local mà người dùng cần dùng lần đầu. Chỉ bootstrap admin app local sau migrations; có thể xác minh login admin123→must-change/403 và logout mà không thay mật khẩu của người dùng.
- Cập nhật scripts/check/fixtures/CI đủ để tests cũ chạy trong contract mới. Tests tính toán thuần có thể inject user trong fixture test riêng; tests auth/bypass bắt buộc không override dependency auth.
- Không kết luận đã tạo account hoặc Auth hoàn tất nếu chưa có DB integration. Nếu kết nối DB vẫn thiếu, ghi chính xác code đã xong, test nào chưa chạy và PENDING_USER_ACTION cho connection; không dựng user giả để bàn giao.

### M6 — Tài liệu và bàn giao

- Tạo `docs/AUTHENTICATION.md`: DB setup/migrate/bootstrap/login/change/logout, cookie/Bearer/BFF/CSRF, expiry/revocation/rate limit, env và giới hạn local.
- Cập nhật README, ARCHITECTURE, DECISIONS, REPOSITORY_STRUCTURE, PROJECT_STATUS, `.env.example`/ignore cần thiết; không đưa mật khẩu/DSN/token thật vào tài liệu commit hoặc evidence. Credential khởi tạo người dùng yêu cầu chỉ là chỉ dẫn bootstrap trong brief này, không hằng runtime hoặc giá trị seed tự chạy.
- Tạo handover `docs/orchestration/handovers/AUTH-09.md`, evidence và source snapshot; hash dữ liệu/model phân tích giữ nguyên. Ghi DB/migration/user thực tế, không secret.
- Khởi chạy lại trên **3000/8000** và mở /login để người dùng sử dụng. Status **READY_FOR_REVIEW** chỉ khi DoD đạt; không tự USER_APPROVED/INTEGRATED/CLOSED hoặc deploy.

**Bắt buộc tiến độ:** Sau **mỗi mốc M0–M6**, cập nhật cả chat và `docs/orchestration/progress/AUTH-09.md`: thời gian Asia/Saigon, đã làm, file chạm, lệnh/cwd/exit/kết quả thực, blocker, bước tiếp. Mốc dài báo khi có thay đổi đáng kể; không bịa phần trăm hoặc dừng sau kế hoạch để hỏi có làm tiếp không.

## H. Data & API Contract

FastAPI Bearer auth dưới `/api/v1/auth`:

| Endpoint | Request/response và quyền |
|---|---|
| POST /login | Public. JSON username/password;200 `{access_token, token_type:"bearer", expires_at, user}`; login invalid401 chung,429 nếu bị giới hạn |
| GET /me | Bearer hợp lệ, kể cả must-change;200 `{id,username,display_name,is_admin,must_change_password}` |
| POST /logout | Bearer hợp lệ; revoke session hiện tại,200 `{success:true}`; session đã revoke không truy cập được nữa |
| POST /change-password | Bearer hợp lệ kể cả must-change. JSON current_password/new_password;200 token mới/expiry/user như login, mọi token cũ invalid |

Username normalize thống nhất trim/lower với unique DB; không email bắt buộc. Login password không trim để không thay bí mật người dùng; Argon2id hash chỉ ở server. Các request extra fields bị từ chối.

- BFF dùng cùng đường dẫn3000, nhưng login/change response chỉ `{user,expires_at}` và Set-Cookie HttpOnly; không trả access_token cho JavaScript. Logout xóa cookie đúng path/options sau revoke.
- Business API success payload/KPI/currency/classification giữ nguyên, **hợp đồng truy cập đổi sang cần xác thực**; đồng bộ toàn bộ client/tests/docs, không âm thầm coi đây là non-breaking.
- 401 AUTHENTICATION_REQUIRED cho missing/invalid/expired/revoked session; login401 INVALID_CREDENTIALS không phân biệt username sai/inactive/password sai.403 PASSWORD_CHANGE_REQUIRED cho nghiệp vụ khi cần đổi password.422 VALIDATION_ERROR,429 AUTH_RATE_LIMITED,503 AUTH_NOT_CONFIGURED hoặc DATABASE_UNAVAILABLE an toàn. BFF CSRF/cross-origin rejection403 REQUEST_ORIGIN_REJECTED; không map DB down thành401.
- Không giảm những giới hạn ML/data thiếu/AI unavailable; auth không làm nguồn dữ liệu mẫu thành REAL_DATA. UI giữ copy sản phẩm trung tính, không badge demo/giả lập.

## I. File Ownership & Directory Structure

```text
services/api/                                 # Backend nghiệp vụ duy nhất
  app/db/                                     # Engine/Base/session, không DB auth giả
  app/modules/auth/                           # models/schemas/service/router/dependencies/CLI
  app/main.py, core/config.py, core/errors.py  # Router guards/settings/error integration
  alembic.ini, migrations/                     # Migration auth mới, không reset DB
  requirements.txt                            # ORM/driver/Alembic/Argon2id đã pin
  tests/auth/                                 # Real PG auth/session/bootstrap integration
  tests/conftest.py, tests/...                 # Scoped fixtures và consumer regression
apps/web/                                    # Frontend, cùng origin3000
  src/app/api/v1/[...path]/route.ts           # Thin BFF, cookie→Bearer, Origin check
  src/lib/auth/                               # Server-only session guard/transport helpers
  src/types/auth.ts                           # Public user/login UI contract
  src/components/auth/                        # Login + change password, shared visual brand
  src/app/login/, change-password/            # Public layout, auth-aware flow
  src/components/layout/                      # Protected boundary + logout/user thật
  src/lib/api/client.ts                       # Same-origin requests,401/403 handling
  tests/unit/, tests/e2e/                     # Auth/UI/CSRF/redirect/regression
docs/AUTHENTICATION.md                        # Hướng dẫn đúng với implementation
docs/orchestration/progress/AUTH-09.md        # M0–M6
docs/orchestration/handovers/AUTH-09.md        # Bàn giao thực tế
docs/orchestration/evidence/AUTH_09_*        # No passwords/tokens/DSNs
scripts/, .github/workflows/ci.yml            # Setup/check/CI PG service nếu cần
data/                                        # Phân tích/ML bảo toàn
```

Nếu cần Compose cho DB test riêng, đặt `infra/compose.postgres.yml`, env local ignored, chỉ container/volume của task; ưu tiên PG native đã có, không cài/chỉnh hệ thống/global/Docker context hoặc xoá volume. Không tạo root frontend/backend trùng.

Agent được sửa source cần cho auth và cập nhật tests/UI/docs chịu tác động, không mở rộng nghiệp vụ sales/ML. Codex giữ prompt/review/PROJECT_CONTEXT/CURRENT_STATE/TASK_BOARD; agent ghi tiến độ/handover/evidence riêng. Nếu thay contract khác mục H phải báo rõ trước, tiếp tục phần độc lập đã được giao.

## J. Quality Requirements

- Python/FastAPI Modular Monolith, TypeScript strict, Next version thực có; không `any`, ts-ignore, disable tests/lint hoặc auth bypass runtime.
- Argon2id/session thật, transaction/password rotation/revocation đúng, fail-closed khi DB/config thiếu; không hằng secret/token fallback.
- DB auth và data analysis tách biệt, HTTP không train/publish pipeline hoặc chạy migrations. Không table generic/pattern/repository factory không cần.
- UI giữ DESIGN.md/brand/accessibility, keyboard/form labels/aria-live, responsive1440/768/375 và các trạng thái pending/empty/error phù hợp.

## K. Testing Plan

1. Migration trên **PostgreSQL test DB riêng**: upgrade head, schema constraints/indexes, lần chạy lại không reset user; rollback chỉ trong DB/schema test đã xác định rõ. Không DROP database/service thật.
2. Bootstrap: admin mới được hash Argon2id/must-change; chạy lại không thay hash/active/admin flags, existing non-admin không bị nâng quyền; concurrency unique xử lý đúng. Không log password/DSN/sentinel.
3. Auth integration không override auth: login đúng/sai/unknown/inactive, token random/hash DB, expiry/revoke/logout, DB unavailable503, giới hạn request bằng clock giả.
4. Must-change: me/logout/change được phép, mỗi router nghiệp vụ403; sau đổi password token cũ invalid, password cũ sai, token mới hoạt động. User bị deactivate không dùng session cũ.
5. Unauthenticated/forged/expired Bearer tới **mọi nhóm API** bị401 kể cả đường đọc Gold/forecast/status; query token không được nhận. `/health` public, auth schema/client/tests đồng bộ.
6. BFF real-cookie flow: token không trong browser JSON/storage; flags/path/expiry đúng, CSRF Origin check (login/logout/password/AI POST), cannot forward arbitrary Authorization/Cookie/URL; internal redirect validation không open redirect; no cache chéo user.
7. Existing Backend104+ tests và Web17+ unit được cập nhật theo contract mới, thêm testDB CI service. Chạy `.\scripts\check.ps1` hoặc lệnh tương đương sau sửa cuối với cấu hình testDB rõ; báo số thực tế, không đoán theo mốc cũ, không skip để ép xanh.
8. Browser thật với tài khoản **test riêng**: login sai/đúng, first-change, navigation toàn trang, reload giữ phiên, logout/back không lộ dữ liệu, expiry/DB outage/retry, keyboard và responsive; không thay password admin local để test.
9. Smoke local tài khoản yêu cầu: bootstrap thật, xác nhận login admin123 trả must-change, truy cập nghiệp vụ bị403 trước đổi; revoke session probe và để password khởi tạo cho người dùng tự đổi lần đầu. Không ghi token vào evidence.
10. Dừng/restart đúng process dự án nếu cần deploy local, build mặc định mới và mở3000/login; không link3001/8001. So hash data/model, không gọi Gemini thật.

Mock chỉ cho lỗi transport/clock/unit cô lập, không thay PostgreSQL/session trong bằng chứng hoàn thành Auth. Nếu chưa có kết nối/quyền DB, kết quả phải ghi chưa tạo tài khoản/chưa chạy integration tương ứng; không giả đầy đủ.

## L. Definition of Done

- PostgreSQL/migrations/app auth thật hoạt động; tài khoản admin được tạo theo yêu cầu hoặc lý do không thể tạo được ghi rõ là blocker, không tự nhận task complete.
- Login→first password change→business→logout/expired flow đúng trên Web và Backend, không bypass, không lộ token/password, đúng cookie/CSRF/access contract.
- UI đồng bộ nhận diện, không chú thích demo/giả lập, không còn nút truy cập vô điều kiện hoặc form login disabled giả hoàn thành.
- Tests PG/API/Web/browser/static checks sau sửa cuối có evidence; analytical data/model giữ nguyên, runtime duy nhất3000/8000.
- Progress M0–M6, docs/handover/snapshot đủ; **READY_FOR_REVIEW** khi đạt, không tự USER_APPROVED/commit/push/deploy production.

## M. Handover Format

1. Đã làm gì và luồng trước/sau; file tạo/sửa theo Backend/DB/Frontend/tests/docs/scripts.
2. DB instance/port và migration revision/schema đã áp dụng (không password/DSN), account bootstrap đã tạo hay EXISTS/blocker; không khẳng định admin123 đúng khi không verify.
3. API/BFF/auth security contract, cookie/session/expiry/rotation/must-change, route/API guards và behavior khi DB down.
4. Lệnh/cwd/exit/số tests thực, fixture/mock khác real PG/browser, ảnh phù hợp không lộ credentials/token; link evidence/snapshot.
5. Địa chỉ3000/login, cách người dùng đăng nhập tài khoản đã yêu cầu và đổi mật khẩu; không ghi mật khẩu mới hoặc token vào báo cáo/log. Tài khoản DB khác tài khoản app.
6. Hash dữ liệu/model, giới hạn còn lại/PENDING_USER_ACTION thực; bước tiếp theo Codex review rồi mới Sales10, không mở rộng task.

## N. Prohibited Actions

- Không fake auth, hardcode success/admin session, seed/reset password mỗi startup, plaintext hash substitute, user/DB SQLite fallback hoặc AUTH_DISABLED flag runtime.
- Không in/hash metadata có thể phục hồi password, không log request bodies/token/DSN; không commit env/secrets hoặc dùng app admin123 làm DB/server credential.
- Không reset mật khẩu PostgreSQL/pg_hba/service, đoán credentials hoặc sửa global/system config. Nếu cần quyền DB/tài khoản ngoài phạm vi, báo PENDING_USER_ACTION cho bước đó sau khi hoàn thiện phần được phép.
- Không drop/truncate DB/volume/tables có sẵn, ghi đè data/model/code khác, push/commit/merge/deploy hoặc gọi Gemini thật.
- Không đổi port giao diện, giảm chuẩn/skip test, lấy fixture/mock làm bằng chứng tạo user thật hoặc tuyên bố production security chưa kiểm chứng.
- **Triển khai code và tài khoản theo đúng yêu cầu, kiểm thử, cập nhật tiến độ từng mốc và bàn giao trung thực; không chỉ trả kế hoạch.**
