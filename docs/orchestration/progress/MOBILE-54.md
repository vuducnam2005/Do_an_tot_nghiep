# Tiến Độ Triển Khai — `MOBILE-54` (Ứng dụng Mobile dùng chung Backend)

- **Bước kế hoạch:** `44/45` (`Wave J` — mở đầu Đợt J)
- **Phạm vi backlog:** `F30-01`, `F30-02`, `F30-03`, `F30-04`
- **Trạng thái hiện tại:** `READY_FOR_REVIEW` (`M0–M6 DONE`, ngày `2026-11-28`)

---

## M0 — Khảo sát Phụ thuộc, Hợp đồng `/api/v1` & Công cụ Expo (`DONE`)

- Xác minh đủ `6` phụ thuộc đã đạt `READY_FOR_REVIEW` và chạy hoàn toàn bằng `Authorization: Bearer` trên FastAPI `/api/v1` (không phụ thuộc cookie trình duyệt): `REPORT-46`, `MODEL-48`, `ALERTS-36`, `ASSISTANT-35`, `DECISION-50`, `IDENTITY-68` (cùng `METRIC-41`, `ANALYTICS-32`, `TENANT-69`, `SAAS-70`, `OPS-39`).
- Xác minh môi trường cục bộ: `Node v24.15.0`, `npm 12.2.0`, Expo SDK `54.0.38` khả dụng trên npm registry; máy cục bộ chưa có `adb`/Android Emulator hoặc Xcode Simulator (ghi trung thực phần kiểm thử thiết bị iOS/Android vật lý là `NOT_RUN_PHYSICAL_DEVICE`).

## M1 — Thiết kế Lược đồ `20261128_0044`, Hợp đồng Mobile & Bảo mật (`DONE`)

- Bổ sung giả định tạm thời mục `26` trong [UNCONFIRMED_REQUIREMENTS.md](file:///d:/luufilecode/DoAnTotNghiep/docs/UNCONFIRMED_REQUIREMENTS.md).
- Cập nhật `.gitignore`, [scripts/package_release.py](file:///d:/luufilecode/DoAnTotNghiep/scripts/package_release.py) (loại `.expo`), [scripts/ops_security_scan.py](file:///d:/luufilecode/DoAnTotNghiep/scripts/ops_security_scan.py) (kiểm ghim lockfile `apps/mobile/package-lock.json`) và [services/api/app/modules/audit/backup.py](file:///d:/luufilecode/DoAnTotNghiep/services/api/app/modules/audit/backup.py) (loại `mobile_push_subscriptions` khỏi sao lưu văn bản thường).
- Tạo Alembic migration [20261128_0044_create_mobile_54_device_push_sync_tables.py](file:///d:/luufilecode/DoAnTotNghiep/services/api/migrations/versions/20261128_0044_create_mobile_54_device_push_sync_tables.py) (`205 -> 208` bảng `public`: `mobile_devices`, `mobile_push_subscriptions`, `mobile_push_dispatch_logs` kèm `ck_mobile_push_log_no_fake_sent`) và nâng `EXPECTED_ALEMBIC_HEAD = "20261128_0044"`.

## M2 — Triển khai Backend `/api/v1/mobile/*` & Kiểm thử PostgreSQL (`DONE`)

- Triển khai [services/api/app/modules/mobile/](file:///d:/luufilecode/DoAnTotNghiep/services/api/app/modules/mobile/router.py) (`8` endpoint nâng OpenAPI lên `420` paths / `462` operations), lỗi chuyên biệt trong [errors.py](file:///d:/luufilecode/DoAnTotNghiep/services/api/app/core/errors.py), mở rộng `expose_headers` trong [main.py](file:///d:/luufilecode/DoAnTotNghiep/services/api/app/main.py) và truy vấn đơn phiên nhanh cho `/bootstrap`.
- Viết `4` bài kiểm thử tích hợp PostgreSQL trong [test_mobile_54_shared_api.py](file:///d:/luufilecode/DoAnTotNghiep/services/api/tests/mobile/test_mobile_54_shared_api.py) (vòng đời hạ/nâng cấp `0044`, chặn `SENT_LIVE` ở tầng DB, thu hồi phiên không cho sinh trắc học vượt qua, mã hóa token đẩy + loại khỏi backup + `503` khi `UNCONFIGURED`, đồng bộ KPI khớp `METRIC-41` & RBAC).

## M3–M4 — Xây dựng Ứng dụng React Native / Expo `apps/mobile` & Kiểm thử Đơn vị (`DONE`)

- Khởi tạo ứng dụng React Native + Expo SDK `54.0.38` TypeScript strict tại [apps/mobile/](file:///d:/luufilecode/DoAnTotNghiep/apps/mobile/App.tsx) với biểu tượng Retail Signal, lưu token an toàn (`expo-secure-store` / RAM bay hơi web preview), sinh trắc học cục bộ bắt buộc xác thực phiên máy chủ, deep link `retaildecision://` danh sách trắng, cache đọc trước cô lập theo `userId + tenantScopeKey` (chặn ghi ngoại tuyến), biểu đồ `react-native-svg` và đủ `7` màn hình tiếng Việt nghiệp vụ thuần.
- Kết quả kiểm tra Mobile: **`8/8` unit tests PASSED (`136ms`)**, **`0` lỗi TypeScript**, **Expo Web export (`241` modules -> `dist/web`)**, **Android Metro Hermes bundle (`728` modules / `2,12 MB` `.hbc` -> `dist/android`)**.

## M5 — Kiểm định Toàn kho, Playwright Cô lập & Security Scan (`DONE`)

- Playwright Chrome cô lập trên Expo Web (`:19084 -> :18084`): **`14/14` checks PASSED** (`console=0`, `4xx=0`, `pageErr=0`, `5xx=0`, `localStorage=0`, `sessionStorage=0`, `passiveAiCalls=0`, `0px` tràn ngang qua `360x800`, `390x844`, `768x1024`, `8` ảnh sạch tại `docs/orchestration/evidence/mobile_54/`).
- `.\scripts\check.ps1 -EnvFile .env.auth.local`: **`371 passed, 0 failed, 0 skipped` (`1147,80s`), `135/135` Web unit, ESLint `0`, TypeScript `0`, `next build` `36/36` routes**.

## M6 — Nâng cấp DB `0044`, Đối soát Live & Bàn giao (`DONE`)

- Nâng cấp `retail_decision_ai` lên `20261128_0044` (`208` bảng `public`), khởi động lại dịch vụ chuẩn `:8000/:3000`, bảo toàn `9router :20128`, `0` schema tạm còn sót, `0` bản ghi giả ở `mobile_*` và `4/4` SHA-256 nguyên vẹn.
- Hoàn thiện ADR-054, `ARCHITECTURE.md` §35, trạng thái dự án, [handover](handovers/MOBILE-54.md) và [evidence](evidence/MOBILE-54_RESULTS.json).
