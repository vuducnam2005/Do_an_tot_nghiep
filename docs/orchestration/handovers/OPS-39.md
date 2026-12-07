# Bàn giao thực thi — Prompt 38 (`OPS-39`: CI/CD, đóng gói và vận hành có đo lường)

- **Mã công việc:** `OPS-39` (Bước `38/45` lộ trình v4 — **Đợt I**: thứ 2 trong Đợt I)
- **Ngày hoàn tất:** `2026-11-27`
- **Trạng thái:** `READY_FOR_REVIEW` *(chưa tự gán `USER_APPROVED`, chưa `git commit`/`git push`; `.github/workflows/ci.yml` là cấu hình CI đã kiểm hợp lệ nhưng chưa có bằng chứng chạy trực tiếp trên GitHub Actions từ xa)*
- **Mục ánh xạ backlog:** `F25-06`, `F26-03`, `F28-01`, `F28-02`, `F28-03`, `F28-04`, `F28-05`, `F28-08`, `F31-05`
- **Cổng bàn giao trực tuyến:** Giao diện Web `http://127.0.0.1:3000` (`/ops` với 4 phân mục, `ApiStatusBadge` readiness thật & thẻ `Sức khỏe dịch vụ & Phát hành` theo quyền trên `/dashboard`), FastAPI `http://127.0.0.1:8000` (`348` đường dẫn / `390` thao tác OpenAPI), bảo toàn nguyên vẹn tiến trình `9router` tại `http://localhost:20128/`.

---

## 1. Tóm tắt các hạng mục đã triển khai

### 1.1. Lược đồ CSDL 3NF (`20261127_0038`) & Quan sát Vận hành (`services/api/app/modules/ops/`)
- Bổ sung `3` bảng chuẩn hóa 3NF trong PostgreSQL (`166 -> 169` bảng `public`, tương thích 100% kiểm thử hạ cấp Alembic `0006`..`0037`): `ops_telemetry_rollups`, `ops_deployment_events`, `ops_verification_runs`.
- Mở `9` đường dẫn / `9` thao tác mới dưới `/api/v1/ops/*` (`overview`, `overview-summary`, `readiness`, `compat`, `telemetry/flush`, `verify/security-scan`, `verify/load-baseline`, `verify/release-repro`, `deployments`, gắn `Cache-Control: private, no-store`), nâng cấp `/health` và thêm cổng fail-closed `/health/ready` (`503` khi mất kết nối CSDL hoặc lệch phiên bản schema).
- Gắn middleware `ops_observability_middleware` (`X-Request-ID`, `X-Response-Time-Ms`, `X-Contract-Version`), ghi structured JSON log che bí mật qua `sanitize_audit_text`, đo trượt `P50`/`P95`/`P99` & lỗi `4xx`/`5xx`, đọc RSS/CPU/threads/disk thực tế trên cả Linux (`resource`) và Windows 64-bit (`GetProcessMemoryInfo` với `wintypes.HANDLE`), và tổng hợp hàng đợi nền từ `PlatformJob`, `JobSchedule`, `SalesImportBatch`.
- Thực thi phân quyền RBAC: `ops:view` cho `admin` và `manager` (chỉ đọc); `ops:manage` chỉ cho `admin` + `ALL_LOCATIONS` (`manager` POST trả `403`, `viewer`/`analyst` chặn `403` toàn phần).

### 1.2. Đóng gói, Staging Tách Cổng & Kịch bản Kiểm định (`scripts/`, `infra/`, `.github/workflows/`)
- Bổ sung `services/api/Dockerfile`, `apps/web/Dockerfile`, `infra/compose.staging.yml` (`127.0.0.1:5440` PG, `127.0.0.1:18100` API, `127.0.0.1:13100` Web tách biệt hoàn toàn với canonical `:3000/:8000`), `infra/.env.staging.example`, `docs/DEPLOY_ROLLBACK_RUNBOOK.md`, và nâng cấp `.github/workflows/ci.yml`.
- Triển khai `scripts/ops_security_scan.py`, `scripts/ops_load_baseline.py`, `scripts/ops_verify_release.py` và sửa chính xác biên từ `_LIVE_API_KEY_RE` trong `scripts/package_release.py` để tránh nhận nhầm tiền tố HTML/CSS `sk-` giữa chuỗi gạch ngang.

### 1.3. Giao diện `/ops` & Dashboard `D03`/`D16`/`D17` (`apps/web/`)
- Mở BFF allowlist `/api/v1/ops/*`, xây dựng không gian `/ops` (`4` phân mục tiếng Việt đời thường sạch từ cấm: `Sức khỏe & Độ trễ`, `Hàng đợi & Tài nguyên`, `Kiểm định & Tải mẫu`, `Phát hành & Hoàn nguyên`).
- Nâng cấp `ApiStatusBadge` trên Header theo readiness phụ thuộc thật, nối đo thời gian làm mới thực tế (`ms`) & đếm hủy request lỗi thời trên `D16`, và hiển thị thẻ `Sức khỏe dịch vụ & Phát hành` theo quyền `ops:view` trong `SourceSyncCard` trên `/dashboard` (`0` rò rỉ sang `viewer`/`analyst`, `0` lượt LLM thụ động).

---

## 2. Kết quả kiểm thử & Đối soát bất biến

1. **Cổng kiểm tra toàn kho (`.\scripts\check.ps1 -EnvFile .env.auth.local`):**
   - Backend `pytest`: **`347 passed` (`0` failed, `0` skipped, `24` warnings, `771,44s`)**.
   - Frontend unit tests (`npm run test:unit`): **`123/123 passed`**.
   - ESLint (`npm run lint`): **`0` lỗi**. TypeScript (`npm run typecheck`): **`0` lỗi**. Production build (`npm run build`): **`36/36` routes thành công**.
2. **Kiểm định OPS độc lập & Compose:**
   - `scripts/ops_security_scan.py`: **`PASSED`** (`713` tệp nguồn, `258` AST Python, `0` phát hiện bí mật/AST, `dependency_pins_ok=true`, `staging_isolation_ok=true`).
   - `scripts/ops_load_baseline.py --rounds 30`: **`PASSED`** (`30/30` `2xx`, `0` `5xx`, `P50=12,36 ms`, `P95=28,2 ms`, `P99=1091,86 ms`, `avg=63,95 ms`, `15,48 rps`).
   - `scripts/ops_verify_release.py`: **`PASSED`** (`713` tệp, `3.463.281` bytes, `sha256=eefaef0360f959d8e5b42e374fcdfdcd3da5f1dbd196adeab18ae45d043dcd73`, `0` tệp `.env`/bí mật).
   - `docker compose -f infra/compose.staging.yml config`: **thoát mã `0`**.
3. **Kiểm thử trình duyệt cô lập Playwright Chrome (`scratch/run_ops39_qa.py`):**
   - **`16/16 checks PASS`**, `12` ảnh lưu tại `docs/orchestration/evidence/ops_39/`:
     - Admin xem `D03`/`D16`/`D17` & Header readiness badge `Đang hoạt động` (`passive_paid_ai_calls = 0`), mở `/ops` kiểm tra `4` phân mục (hiển thị bộ nhớ tiến trình thực tế `569.1 MB`, chụp mốc telemetry, chạy quét an toàn/đo tải/đóng gói phát hành & ghi nhận sự kiện `STAGING_PREFLIGHT`).
     - RBAC `manager` chỉ đọc (`0` nút chạy kiểm định/lưu sự kiện, `POST /verify/security-scan = 403`) và `viewer` (`0` thẻ ops trên `/dashboard`, `0` liên kết `/ops`, `GET /api/v1/ops/overview = 403`).
     - `0px` tràn ngang qua cả 7 khung hình (`1920x1080`, `1440x900`, `1280x800`, `1024x768`, `768x1024`, `390x844`, `360x800`) và `1280x800` thu phóng `200%`; `0` lỗi console/page/HTTP `5xx`.
4. **Đối soát CSDL chính & tài sản nền:**
   - `retail_decision_ai`: `alembic_version = 20261127_0038`, `169` bảng `public`, `1` `admin` hoạt động, `0` schema tạm hoặc schema khôi phục còn sót trên `DATABASE_URL`, `0` bản ghi ops giả.
   - `student_retail_v2_1`: `41.136` đơn hàng, `360` dòng `stock_balances` tổng `4.039 == 4.039`. `default_retail`: `360` dòng `stock_balances` tổng `8.537 == 8.537`.
   - Bảo toàn `4/4` mã băm SHA-256 của Gold manifests & active forecast models cùng `active_suite_run_id = suite_20261125_015345_081834_325dda`.

---

## 3. Rủi ro còn mở & Bước tiếp theo

- **Giới hạn hiện tại (`UNCONFIRMED_REQUIREMENTS.md` §3.20):**
  - Chưa chạy kiểm chứng thực tế `.github/workflows/ci.yml` trên runner GitHub Actions từ xa (`ci_remote_live_verified = false`) và chưa có target/ủy quyền triển khai cloud ngoài.
  - Ngưỡng cảnh báo mặc định (`P95 > 500 ms`, tỷ lệ lỗi `5xx >= 1%`, bộ nhớ `85%`, đĩa `90%`) và bộ nhớ đệm trượt cục bộ `2.000` mẫu là cấu hình kỹ thuật tạm thời trước khi chuyển sang hệ thống thu thập tập trung ở hạ tầng sản xuất thực tế.
- **Bước tiếp theo:** Sẵn sàng triển khai tiếp **Prompt 39 — `IDENTITY-68`: Hồ sơ, khôi phục tài khoản, SSO và MFA** (`docs/orchestration/prompts/v4/39-IDENTITY-68-account-recovery-sso-mfa.md`).
