# Tiến Độ Triển Khai — `OPS-39` (CI/CD, đóng gói và vận hành có đo lường)

- **Bước kế hoạch:** `38/45` (`Wave I` — thứ 2 trong Đợt I)
- **Phạm vi backlog:** `F25-06`, `F26-03`, `F28-01`, `F28-02`, `F28-03`, `F28-04`, `F28-05`, `F28-08`, `F31-05`
- **Trạng thái hiện tại:** `READY_FOR_REVIEW` *(M0–M6 hoàn tất; chưa tự gán `USER_APPROVED`, chưa `git commit`/`git push`, chưa chạy remote GitHub Actions live)*

---

## M0 — Khảo sát Baseline & Xác minh Phụ thuộc (`DONE`)

- Xác minh phụ thuộc bắt buộc: `09 JOBS-58`, `17 MODEL-48`, `21 LLMOPS-60`, `37 AUDIT-67` đang ổn định ở `20261127_0037` (`166` bảng).
- Chốt các điểm trống: `/health` liveness chưa kiểm tra phụ thuộc, thiếu tracing/latency percentiles/Win32 resource snapshot, thiếu container/staging config tách cổng và kiểm định bảo mật/tải/đóng gói sạch.

## M1 — Thiết kế Kiến trúc & Lược đồ (`DONE`)

- Ghi nhận giả định tạm thời §3.20 trong `docs/UNCONFIRMED_REQUIREMENTS.md` và sổ tay `docs/DEPLOY_ROLLBACK_RUNBOOK.md`.
- Bổ sung quyền RBAC `ops:view` (`admin`, `manager`), `ops:manage` (`admin` + `ALL_LOCATIONS`).
- Thiết kế `3` bảng 3NF (`ops_telemetry_rollups`, `ops_deployment_events`, `ops_verification_runs`; `20261127_0038`, `166 -> 169` bảng `public`).

## M2 — Triển khai Backend, Kịch bản Kiểm định & Hạ tầng (`DONE`)

- Triển khai `services/api/migrations/versions/20261127_0038_create_ops_observability_tables.py` (tương thích 100% kiểm thử downgrade).
- Triển khai `services/api/app/modules/ops/{__init__,models,schemas,telemetry,service,router}.py` với `9` endpoint `/api/v1/ops/*`, `ops_observability_middleware` (`X-Request-ID`, `X-Response-Time-Ms`, `X-Contract-Version`), structured JSON logging che bí mật qua `sanitize_audit_text`, nâng `/health` & bổ sung `/health/ready` (`503` fail-closed), đo RSS trên cả Win32 64-bit (`GetProcessMemoryInfo` với `wintypes.HANDLE`) và POSIX `resource`.
- Tạo `scripts/ops_security_scan.py`, `scripts/ops_load_baseline.py` (`trigger_lifespan=False` an toàn khi chạy trong API), `scripts/ops_verify_release.py`, `services/api/Dockerfile`, `apps/web/Dockerfile`, `infra/compose.staging.yml` (`5440`/`18100`/`13100`), `infra/.env.staging.example`, và nâng cấp `.github/workflows/ci.yml`.
- Khắc phục false-positive regex `sk-` trên từ nối chứa `-` trong `scripts/package_release.py` (`(?<![A-Za-z0-9_-])`) và chuẩn hóa 4 fixture kiểm thử.

## M3–M4 — Triển khai Frontend `/ops`, BFF & Dashboard `D03`/`D16`/`D17` (`DONE`)

- Mở BFF allowlist `/api/v1/ops/*`, xây dựng `/ops` (`4` phân mục tiếng Việt đời thường sạch thuật ngữ bị cấm).
- Nâng cấp `ApiStatusBadge` theo readiness phụ thuộc thật, bổ sung đo thời gian làm mới thực tế (`ms`) & đếm hủy request lỗi thời cho `D16`, và gắn thẻ `Sức khỏe dịch vụ & Phát hành` theo quyền `ops:view` trong `SourceSyncCard` (`0` rò rỉ sang `viewer`/`analyst`, `0` lượt LLM thụ động).

## M5 — Kiểm thử Toàn diện & Trình duyệt Thật (`DONE`)

- `.\scripts\check.ps1 -EnvFile .env.auth.local`: **`347 passed` (`0` failed/`0` skipped, `771,44s`)**, `123/123` Web unit tests, `0` lỗi ESLint, `0` lỗi TypeScript, `36/36` routes `next build`.
- Kịch bản độc lập: `ops_security_scan.py` (`PASSED`, `713` tệp/`258` AST/`0` findings), `ops_load_baseline.py --rounds 30` (`PASSED`, `30/30` `2xx`, `P50=12,36ms`, `P95=28,2ms`, `15,48 rps`), `ops_verify_release.py` (`PASSED`, `713` tệp, `3.463.281` bytes, SHA-256 `eefaef0360f959d8e5b42e374fcdfdcd3da5f1dbd196adeab18ae45d043dcd73`), `docker compose -f infra/compose.staging.yml config` (exit `0`).
- Playwright Chrome cô lập (`16/16 checks PASS`, `passive_paid_ai_calls=0`, `0` console/page/`5xx`, `0px` tràn ngang qua `1920/1440/1280/1024/768/390/360` & zoom `200%`, `12` ảnh tại `docs/orchestration/evidence/ops_39/`).

## M6 — Cập nhật Tài liệu, Runtime & Bàn giao (`DONE`)

- Nâng CSDL chính lên `20261127_0038` (`169` bảng), khởi chạy lại `.\scripts\dev.ps1 -ApiEnvFile .env.auth.local`, xác minh `:8000` (`348` paths / `390` operations), `:3000`, `:20128` (`9router`), `4/4` baseline SHA-256 & đồng bộ `ADR-048`, `ARCHITECTURE.md` §29, `PROJECT_STATUS.md`, `PROGRESS_SUMMARY.md`, `TASK_BOARD.md`, `PROMPT_CATALOG_V4.md`, `PROMPT_BACKLOG_V4.json`, `handovers/OPS-39.md`, `evidence/OPS-39_RESULTS.json`.
