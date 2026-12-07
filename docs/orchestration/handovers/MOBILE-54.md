# Bàn giao thực thi — Prompt 44 (`MOBILE-54`: Ứng dụng Mobile dùng chung Backend)

- **Mã công việc:** `MOBILE-54` (Bước `44/45` lộ trình v4 — **mở đầu Đợt J**)
- **Ngày hoàn tất:** `2026-11-28`
- **Trạng thái:** `READY_FOR_REVIEW` *(chưa tự gán `USER_APPROVED`, chưa `git commit`/`git push`; giả định tạm thời về chính sách nhà cung cấp thông báo đẩy, chế độ cache ngoại tuyến đọc trước và độ rộng màn hình Mobile ghi tại `UNCONFIRMED_REQUIREMENTS.md` §3.26)*
- **Mục ánh xạ backlog:** `F30-01`, `F30-02`, `F30-03`, `F30-04`
- **Cổng bàn giao trực tuyến:** Giao diện Web chuẩn giữ nguyên tại `http://127.0.0.1:3000`, Backend Python FastAPI dùng chung duy nhất tại `http://127.0.0.1:8000` (`420` đường dẫn / `462` thao tác OpenAPI, `8` đường dẫn `/api/v1/mobile/*`), ứng dụng di động React Native + Expo SDK `54.0.38` tại `apps/mobile/`, bảo toàn nguyên vẹn tiến trình `9router` tại `http://localhost:20128/`.

---

## 1. Tóm tắt các hạng mục đã triển khai

### 1.1. Lược đồ CSDL 3NF (`20261128_0044`) & Backend Mobile dùng chung (`services/api/app/modules/mobile/`)
- Tạo Alembic migration [20261128_0044_create_mobile_54_device_push_sync_tables.py](file:///d:/luufilecode/DoAnTotNghiep/services/api/migrations/versions/20261128_0044_create_mobile_54_device_push_sync_tables.py) (`205 -> 208` bảng `public`, bảo toàn 100% kiểm thử hạ cấp lịch sử `0006`..`0043`, nâng `EXPECTED_ALEMBIC_HEAD = "20261128_0044"`):
  - `mobile_devices`: đăng ký thiết bị di động (`IOS | ANDROID | WEB_PREVIEW`) gắn `user_id`, `session_id`, phiên bản ứng dụng, cờ mở khóa sinh trắc học cục bộ và trạng thái thu hồi (`ACTIVE | REVOKED`).
  - `mobile_push_subscriptions`: lưu đăng ký thông báo đẩy với token mã hóa `CTR-HMAC-SHA256` (`token_ciphertext`, `token_fingerprint`), được loại trừ hoàn toàn khỏi sao lưu văn bản thường trong [audit/backup.py](file:///d:/luufilecode/DoAnTotNghiep/services/api/app/modules/audit/backup.py).
  - `mobile_push_dispatch_logs`: nhật ký kiểm tra/phát thông báo đẩy kèm ràng buộc `CheckConstraint` (`ck_mobile_push_log_no_fake_sent`) ngay tầng PostgreSQL **cấm ghi `SENT_LIVE` khi nhà cung cấp chưa cấu hình (`UNCONFIGURED`) hoặc thiếu biên nhận phát thực**.
- Triển khai [models.py](file:///d:/luufilecode/DoAnTotNghiep/services/api/app/modules/mobile/models.py), [schemas.py](file:///d:/luufilecode/DoAnTotNghiep/services/api/app/modules/mobile/schemas.py), [service.py](file:///d:/luufilecode/DoAnTotNghiep/services/api/app/modules/mobile/service.py), [router.py](file:///d:/luufilecode/DoAnTotNghiep/services/api/app/modules/mobile/router.py) và bổ sung lỗi chuyên biệt trong [errors.py](file:///d:/luufilecode/DoAnTotNghiep/services/api/app/core/errors.py) (`404`, `409`, `422`, `503 MOBILE_PUSH_PROVIDER_NOT_CONFIGURED`) cùng CORS `expose_headers` trong [main.py](file:///d:/luufilecode/DoAnTotNghiep/services/api/app/main.py).
- Mở `8` endpoint dưới `/api/v1/mobile/*`:
  - `GET /api/v1/mobile/compatibility` (công khai tương thích phiên bản hợp đồng `v1`, trạng thái nhà cung cấp đẩy trung thực `UNCONFIGURED`).
  - `GET /api/v1/mobile/bootstrap` (xác thực lại phiên sống + tải nhanh hồ sơ người dùng, tổ chức, snapshot `METRIC-41` và tóm tắt cảnh báo/quyết định đơn phiên).
  - `GET /api/v1/mobile/devices`, `POST /api/v1/mobile/devices/register`, `POST /api/v1/mobile/devices/{device_id}/revoke`.
  - `PUT /api/v1/mobile/devices/{device_id}/push-subscription` và `POST /api/v1/mobile/push/test-dispatch` (fail-closed `503` khi chưa cấu hình FCM/APNs/Expo Push).
  - `GET /api/v1/mobile/sync/read-bundle` (gói đồng bộ đọc trước dùng chung ngữ nghĩa `METRIC-41` và `snapshot_id` với Web `/dashboard`, tuân thủ RBAC).

### 1.2. Ứng dụng React Native + Expo SDK `54.0.38` TypeScript Strict (`apps/mobile/`)
- Khởi tạo ứng dụng di động thật tại [apps/mobile/](file:///d:/luufilecode/DoAnTotNghiep/apps/mobile/package.json) ([App.tsx](file:///d:/luufilecode/DoAnTotNghiep/apps/mobile/App.tsx), [app.json](file:///d:/luufilecode/DoAnTotNghiep/apps/mobile/app.json), [tsconfig.json](file:///d:/luufilecode/DoAnTotNghiep/apps/mobile/tsconfig.json), [README.md](file:///d:/luufilecode/DoAnTotNghiep/apps/mobile/README.md)) dùng chung duy nhất FastAPI `/api/v1` qua `Authorization: Bearer` (không tạo Backend thứ hai, đồng bộ biểu tượng Retail Signal `assets/icon.png` và bảng màu `src/theme/tokens.ts`).
- Bảo mật & ngoại tuyến:
  - [secureStorage.ts](file:///d:/luufilecode/DoAnTotNghiep/apps/mobile/src/auth/secureStorage.ts): dùng `expo-secure-store` (`AFTER_FIRST_UNLOCK_THIS_DEVICE_ONLY`) trên iOS/Android và bộ nhớ RAM bay hơi trên web preview — tuyệt đối không ghi token vào `localStorage`, `sessionStorage`, `AsyncStorage` hay nhật ký.
  - [biometrics.ts](file:///d:/luufilecode/DoAnTotNghiep/apps/mobile/src/auth/biometrics.ts): mở khóa sinh trắc học (`expo-local-authentication`) chỉ là tiện ích cục bộ và **bắt buộc xác thực lại phiên máy chủ qua `/api/v1/mobile/bootstrap`**; khi phiên bị thu hồi (`401`), tự động xóa sạch phiên & cache.
  - [deepLinks.ts](file:///d:/luufilecode/DoAnTotNghiep/apps/mobile/src/navigation/deepLinks.ts): định tuyến liên kết sâu `retaildecision://` qua danh sách trắng tuyến đích an toàn.
  - [cacheStore.ts](file:///d:/luufilecode/DoAnTotNghiep/apps/mobile/src/offline/cacheStore.ts): cache đọc trước cô lập theo `userId + tenantScopeKey`, chặn lưu trường bí mật, khóa mọi thao tác ghi khi ngoại tuyến và xóa sạch khi đăng xuất / `401` / đổi tổ chức.
- Đủ `7` màn hình tiếng Việt nghiệp vụ thuần nối trực tiếp `/api/v1`: [LoginScreen.tsx](file:///d:/luufilecode/DoAnTotNghiep/apps/mobile/src/screens/LoginScreen.tsx) (Argon2id + MFA TOTP + đổi mật khẩu bắt buộc), [DashboardScreen.tsx](file:///d:/luufilecode/DoAnTotNghiep/apps/mobile/src/screens/DashboardScreen.tsx) (KPI khớp Web + biểu đồ doanh thu SVG [NativeCharts.tsx](file:///d:/luufilecode/DoAnTotNghiep/apps/mobile/src/components/charts/NativeCharts.tsx)), [ReportsScreen.tsx](file:///d:/luufilecode/DoAnTotNghiep/apps/mobile/src/screens/ReportsScreen.tsx), [ForecastScreen.tsx](file:///d:/luufilecode/DoAnTotNghiep/apps/mobile/src/screens/ForecastScreen.tsx), [AlertsScreen.tsx](file:///d:/luufilecode/DoAnTotNghiep/apps/mobile/src/screens/AlertsScreen.tsx), [DecisionsScreen.tsx](file:///d:/luufilecode/DoAnTotNghiep/apps/mobile/src/screens/DecisionsScreen.tsx), [AssistantScreen.tsx](file:///d:/luufilecode/DoAnTotNghiep/apps/mobile/src/screens/AssistantScreen.tsx) (tuân thủ RBAC, `0` lượt LLM thụ động), [DeviceSecurityScreen.tsx](file:///d:/luufilecode/DoAnTotNghiep/apps/mobile/src/screens/DeviceSecurityScreen.tsx).
- Cập nhật vệ sinh phát hành & an ninh: `.gitignore`, [scripts/package_release.py](file:///d:/luufilecode/DoAnTotNghiep/scripts/package_release.py) (loại `.expo`), [scripts/ops_security_scan.py](file:///d:/luufilecode/DoAnTotNghiep/scripts/ops_security_scan.py) (giám sát khóa `apps/mobile/package-lock.json`).

---

## 2. Kết quả kiểm thử & Đối soát bất biến

1. **Cổng kiểm tra toàn kho (`.\scripts\check.ps1 -EnvFile .env.auth.local`):**
   - Backend `pytest`: **`371 passed` (`0` failed, `0` skipped, `24` warnings, `1147,80s`)** — bao gồm 4 bài kiểm thử tích hợp PostgreSQL mới trong [test_mobile_54_shared_api.py](file:///d:/luufilecode/DoAnTotNghiep/services/api/tests/mobile/test_mobile_54_shared_api.py).
   - Frontend Web unit tests (`npm run test:unit`): **`135/135 passed`**. ESLint: **`0` lỗi**. TypeScript: **`0` lỗi**. Next.js build: **`36/36` routes thành công**.
2. **Kiểm tra ứng dụng Mobile (`apps/mobile/`):**
   - Mobile unit tests (`npm run test:unit`): **`8/8 passed` (`136ms`)** (`mobile-contract.test.mjs`, `mobile-security-offline.test.mjs`, `plain-language.test.mjs`).
   - Mobile TypeScript (`npm run typecheck`): **`0` lỗi**.
   - Expo Web export (`npm run export:web`): **`241` modules + `favicon.ico` -> `dist/web`**.
   - Android Metro native Hermes bundle export (`npm run export:android`): **`728` modules (`2,12 MB` `.hbc`) -> `dist/android`**.
3. **Kiểm thử trình duyệt cô lập Playwright Chrome trên Expo Web (`scratch/run_mobile54_qa.py`, ports `:19084 -> :18084`):**
   - **`14/14 checks PASSED`**, `8` ảnh đã kiểm duyệt trực quan tại `docs/orchestration/evidence/mobile_54/` (`console=0`, `4xx=0`, `pageErr=0`, `5xx=0`, `localStorage=0`, `sessionStorage=0`, `passiveAiCalls=0`, `0px` tràn ngang qua `360x800`, `390x844`, `768x1024`; kiểm chứng handshake `v1`, KPI & biểu đồ SVG khớp nguồn chuẩn, xem trước báo cáo, dải dự báo, chặn trung thực thông báo đẩy chưa cấu hình, đọc lại cache ngoại tuyến, xóa sạch trạng thái khi đăng xuất và RBAC ẩn tab Trợ lý AI với `viewer`).
4. **Quét an toàn mã nguồn (`scripts/ops_security_scan.py` sau lần sửa cuối):**
   - **`PASSED`** (`0` phát hiện bí mật/AST, `dependency_pins_ok=true`, `staging_isolation_ok=true`).
5. **Đối soát CSDL chính & tài sản nền (`verify_mobile54_live.py`):**
   - `retail_decision_ai`: `alembic_version = 20261128_0044`, `208` bảng `public`, `1` `admin` hoạt động (mật khẩu giữ nguyên), `0` bản ghi giả trong cả `3` bảng mới (`mobile_devices`, `mobile_push_subscriptions`, `mobile_push_dispatch_logs`), `0` schema tạm còn sót trên cả DB chính và DB test.
   - `student_retail_v2_1`: `41.136` đơn hàng, `360` dòng `stock_balances` tổng `4.039 == 4.039`. `default_retail`: `360` dòng `stock_balances` tổng `8.537 == 8.537`.
   - Bảo toàn `4/4` SHA-256 của Gold manifests & active models và `active_scoped_suite_run_id = suite_20261125_015345_081834_325dda`.
   - Runtime chuẩn `:8000/:3000` (`/health` `200 READY`, `/health/ready` `200 READY` 4/4 `HEALTHY`, `/api/v1/mobile/compatibility` `200` `v1`/`UNCONFIGURED`, `/openapi.json` `420` paths / `462` operations / `8` `/api/v1/mobile/*` paths, `/login` & `/dashboard` `200`) và `9router` tại `http://localhost:20128/` (`200`) nguyên vẹn.

---

## 3. Giới hạn trung thực còn mở & Bước tiếp theo

- **Kiểm thử trên thiết bị iOS / Android vật lý (`NOT_RUN_PHYSICAL_DEVICE`):**
  - Máy phát triển Windows cục bộ chưa có `adb` / Android Emulator hoặc macOS Xcode Simulator. Đã kiểm chứng thật biên dịch Metro native Hermes cho Android (`728` modules, `2,12 MB` `.hbc`), kiểm thử đơn vị bảo mật/ngoại tuyến (`8/8`) và kiểm thử runtime tương tác trên Expo Web qua Playwright Chrome cô lập (`14/14` checks ở các khung hình di động `360x800`, `390x844`, `768x1024`), nhưng **chưa chạy thử trực tiếp trên phần cứng iOS/Android vật lý** (`physical_ios_android_hardware_test: "NOT_RUN_PHYSICAL_DEVICE"`).
- **Nhà cung cấp thông báo đẩy bên ngoài chưa cấu hình (`UNCONFIGURED`):**
  - FCM / APNs / Expo Push credentials chưa được cấp phát ở môi trường cục bộ; hệ thống luôn trả fail-closed `503 MOBILE_PUSH_PROVIDER_NOT_CONFIGURED` kèm `CheckConstraint` ở CSDL, không bao giờ giả trạng thái đã gửi.
- **Bước tiếp theo:** Sẵn sàng bước cuối cùng của toàn bộ lộ trình v4 — **Prompt 45 — `OVERVIEW-73`: Dashboard điều hành đầy đủ và nghiệm thu tích hợp** (`docs/orchestration/prompts/v4/45-OVERVIEW-73-final-integration.md`).
