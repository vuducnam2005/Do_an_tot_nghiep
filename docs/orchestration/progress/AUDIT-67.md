# Tiến Độ Triển Khai — `AUDIT-67` (Audit tập trung, riêng tư và khôi phục)

- **Bước kế hoạch:** `37/45` (`Wave I` — mở đầu Đợt I)
- **Phạm vi backlog:** `F2-10`, `F26-01`, `F26-03`, `F26-04`, `F26-06`, `F28-07`
- **Trạng thái hiện tại:** **`READY_FOR_REVIEW`** (`M0–M6 DONE`, hoàn tất ngày `2026-11-27`)

---

## M0 — Khảo sát Baseline & Xác minh Phụ thuộc (`DONE`)

- Xác minh phụ thuộc bắt buộc: `05 ORG-45` (`OrgLocation`, `UserLocationScope`) và `09 JOBS-58` (`PlatformJob`, `JobSchedule`) hoạt động ổn định.
- Ghi nhận và đóng toàn bộ khoảng trống bảo mật mục tiêu cho chặng `37`: nhật ký tập trung chỉ thêm mới có chuỗi băm `SHA-256` & trigger CSDL, làm sạch bí mật/PII/IP, chính sách riêng tư & giới hạn xuất CSV theo phạm vi, rà soát quyền định kỳ, ma trận kiểm soát mối đe dọa theo phân hệ và gói sao lưu đồng bộ kèm diễn tập khôi phục trên lược đồ tạm cô lập.

---

## M1 — Thiết kế Kiến trúc & Lược đồ (`DONE`)

- Ghi nhận giả định tạm thời §3.19 tại `docs/UNCONFIRMED_REQUIREMENTS.md` và sổ tay khôi phục tại `docs/RESTORE_RUNBOOK.md`.
- Bổ sung quyền RBAC tại `app/modules/auth/schemas.py`: `audit:view` (`admin`, `manager` lọc theo `ORG-45`), `audit:manage` (`admin`), `backup:manage` (`admin`).
- Triển khai lược đồ 3NF `5` bảng tại migration `20261127_0037`: `central_audit_events` (kèm trigger PostgreSQL `prevent_central_audit_mutation()` chống `UPDATE`/`DELETE`), `privacy_access_review_policies`, `access_review_attestations`, `security_threat_reviews`, `backup_recovery_manifests`.

---

## M2–M6 — Thực thi, Kiểm thử & Hoàn tất (`DONE`)

- [x] **M2:** Hoàn thiện `services/api/app/modules/audit/` (`models.py`, `redaction.py`, `writer.py`, `schemas.py`, `backup.py`, `service.py`, `router.py`), gắn ghi nhận kiểm toán vào `auth/router.py`, `organization/service.py`, `recommendations/decision_service.py` (`_record_decision_central_audit`) và `customers/service.py`; bổ sung bộ `pytest` `tests/audit/test_audit_67_central_privacy_backup_restore.py` (`3/3` test passed, bao gồm kiểm thử downgrade/upgrade `0037`, trigger chặn `UPDATE`/`DELETE`, che bí mật/`DSN`/token/PII/IP, cô lập `ORG-45` & `403`, sao lưu đồng bộ phân vùng auth mã hóa CTR-HMAC-SHA256 và khôi phục thật trên lược đồ tạm cô lập).
- [x] **M3 & M4:** Mở BFF allowlist `/api/v1/audit/*` (kèm luồng tải CSV `UTF-8 BOM`), bổ sung `/audit` (`AuditSecurityView` `4` phân mục tiếng Việt đời thường, vượt qua bộ kiểm tra thuật ngữ `plain-language.test.mjs`), cập nhật `nav-items.ts` & `redirect.ts`, và nối thẻ `Nhật ký kiểm toán & An toàn dữ liệu` theo quyền `audit:view` trên `/dashboard` (`0` rò rỉ kỹ thuật sang `viewer`/`analyst`, `0` lượt LLM thụ động).
- [x] **M5:** Vượt qua Playwright Chrome QA (`PLAYWRIGHT_AUDIT67_QA_PASS: 16/16`, `0px` tràn ngang across `1920/1440/1280/1024/768/390/360` & zoom `200%`, khôi phục cô lập `163` bảng / `211` dòng `PASS`, `12` ảnh tại `docs/orchestration/evidence/audit_67/`) và toàn cổng `.\scripts\check.ps1 -EnvFile .env.auth.local` (**345 pytest `895,13s`, 122 Web unit, ESLint `0`, TS `0`, `next build` `35` routes**).
- [x] **M6:** Nâng cấp CSDL chính `retail_decision_ai` lên `20261127_0037` (`166` bảng `public`), xác minh `:8000` (`338` paths / `380` ops) / `:3000` / `:20128` (`9router`) và `4/4` baseline SHA-256 nguyên vẹn; cập nhật `DECISIONS.md` (`ADR-047`), `ARCHITECTURE.md` (§28), `PROJECT_STATUS.md`, `PROGRESS_SUMMARY.md`, `TASK_BOARD.md`, catalog v4, handover & `AUDIT-67_RESULTS.json`.
