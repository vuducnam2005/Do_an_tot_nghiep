# Bàn giao thực thi — Prompt 37 (`AUDIT-67`: Audit tập trung, riêng tư và khôi phục)

- **Mã công việc:** `AUDIT-67` (Bước `37/45` lộ trình v4 — **Đợt I**: mở đầu Đợt I)
- **Ngày hoàn tất:** `2026-11-27`
- **Trạng thái:** `READY_FOR_REVIEW` *(chưa tự gán `USER_APPROVED`, chưa chạy `git commit` hoặc `git push`)*
- **Mục ánh xạ backlog:** `F2-10`, `F26-01`, `F26-03`, `F26-04`, `F26-06`, `F28-07`
- **Cổng bàn giao trực tuyến:** Giao diện Web `http://127.0.0.1:3000` (`/audit` với 4 phân mục & thẻ `Nhật ký kiểm toán & An toàn dữ liệu` theo quyền trên `/dashboard`), FastAPI `http://127.0.0.1:8000` (`338` đường dẫn / `380` thao tác OpenAPI), bảo toàn nguyên vẹn tiến trình `9router` tại `http://localhost:20128/`.

---

## 1. Tóm tắt các hạng mục đã triển khai

### 1.1. Lược đồ CSDL 3NF & Bất biến cấp PostgreSQL (`20261127_0037`)
- Bổ sung `5` bảng chuẩn hóa 3NF trong PostgreSQL (`161 -> 166` bảng `public`, tương thích 100% kiểm thử hạ cấp Alembic `0006`..`0036`):
  - `central_audit_events`, `privacy_access_review_policies`, `access_review_attestations`, `security_threat_reviews`, `backup_recovery_manifests`.
- Cài đặt trigger PostgreSQL `prevent_central_audit_mutation()` (`BEFORE UPDATE OR DELETE ON central_audit_events`) chặn tuyệt đối mọi thao tác sửa/xóa bản ghi kiểm toán ngay cả từ câu lệnh SQL trực tiếp.

### 1.2. Nhật ký kiểm toán chuỗi băm, che bí mật/PII, rà soát quyền & sao lưu khôi phục cô lập (`services/api/app/modules/audit/`)
- Mở `11` đường dẫn / `11` thao tác mới dưới `/api/v1/audit/*` (`Cache-Control: private, no-store`), thực thi RBAC (`audit:view` cho `admin` & `manager` lọc theo `ORG-45` `UserLocationScope`, `audit:manage` & `backup:manage` cho `admin`; chặn `403` `viewer`/`analyst`, truy vấn chéo chi nhánh và hành vi tạo sao lưu/rà soát từ `manager`).
- **Chuỗi băm bất biến & Làm sạch (`F26-01`, `F26-03`, `F26-04`):** liên kết `previous_event_hash -> event_hash` (`SHA-256` chuẩn UTC dưới `pg_advisory_xact_lock`), tự động che mật khẩu, `postgresql://` DSN credentials, Bearer/JWT token, API key (`AIzaSy...`, `sk-...`, `rdai_live_...`), email, số điện thoại và mask IPv4/IPv6; gắn ghi nhận vào `auth`, `organization`, `recommendations/decisions` (`_record_decision_central_audit`) và `customers`.
- **Rà soát quyền truy cập & Ma trận kiểm soát (`F2-10`, `F26-06`):** quét/phê duyệt rà soát quyền truy cập, cấu hình chính sách lưu giữ & giới hạn xuất CSV theo phạm vi (`export_max_rows_scoped`) và quản lý ma trận kiểm soát `8` nhóm phân hệ (`AUTH`, `ORG_SCOPE`, `SALES_FINANCE`, `INVENTORY_PURCHASING`, `CUSTOMERS_PII`, `AI_RAG_AGENTS`, `LAKEHOUSE_ML`, `BACKUP_DR`).
- **Sao lưu đồng bộ & Diễn tập khôi phục cô lập (`F26-06`, `F28-07`):** mở kết nối `REPEATABLE READ READ ONLY` đóng gói bảng nghiệp vụ + Gold (`SHA-256`) + hồ sơ bộ dự báo hoạt động; **tách riêng phân vùng tài khoản/phiên đã thu hồi token sang `auth_partition.enc` mã hóa `CTR-HMAC-SHA256`**, chặn lộ `.env`/secret khi xuất gói; kèm `docs/RESTORE_RUNBOOK.md` và lệnh `POST /api/v1/audit/backups/{backup_id}/verify-restore` dựng lược đồ tạm cô lập `audit_restore_<hex>` trên `TEST_DATABASE_URL`, đối soát khớp 100% số bảng, số dòng từng bảng, DuckDB Gold Parquet & SHA-256 bộ dự báo rồi dọn sạch lược đồ tạm.

### 1.3. Giao diện `/audit` & Khối Admin trên `/dashboard` (`apps/web/`)
- Mở BFF allowlist `/api/v1/audit/*` (bao gồm tải CSV `UTF-8 BOM`), bổ sung điều hướng `/audit` theo quyền `audit:view`, xây dựng `AuditSecurityView` (`4` phân mục tiếng Việt đời thường, sạch 100% thuật ngữ kỹ thuật bị cấm) và gắn khối `Nhật ký kiểm toán & An toàn dữ liệu` theo quyền vào `/dashboard` (`viewer`/`analyst` không thấy liên kết hoặc khối dữ liệu quản trị nào; `0` lượt gọi AI thụ động).

---

## 2. Kết quả kiểm thử & Đối soát bất biến

1. **Cổng kiểm tra toàn kho (`.\scripts\check.ps1 -EnvFile .env.auth.local`):**
   - Backend `pytest`: **`345 passed` (`0` failed, `0` skipped, `895,13s`)**.
   - Frontend unit tests (`npm run test:unit`): **`122/122 passed`**.
   - ESLint (`npm run lint`): **`0` lỗi**. TypeScript (`npm run typecheck`): **`0` lỗi**. Production build (`npm run build`): **`35/35` routes thành công**.
2. **Kiểm thử trình duyệt cô lập Playwright Chrome (`scratch/run_audit67_qa.py`):**
   - **`16/16 checks PASS`**, `12` ảnh lưu tại `docs/orchestration/evidence/audit_67/`:
     - Admin xem thẻ `Nhật ký kiểm toán & An toàn dữ liệu` trên `/dashboard` (`passive_paid_ai_calls = 0`), kiểm tra chuỗi toàn vẹn `SHA-256`, lưu chính sách lưu giữ `540` ngày, quét và phê duyệt rà soát quyền truy cập, tạo gói sao lưu đồng bộ kèm phân vùng auth mã hóa và chạy **khôi phục cô lập đạt chuẩn (`163` bảng / `211` dòng)**, kiểm tra ma trận rủi ro `8` phân hệ sạch từ cấm.
     - Cô lập chi nhánh `ORG-45` (`mgr_q1_qa` chỉ thấy dữ liệu Quầy Q1, không thấy Quầy Q7, không có tab Sao lưu, bị chặn `403` khi gọi API chéo chi nhánh hoặc tạo sao lưu) và RBAC `viewer_qa` (`0` khối admin trên `/dashboard`, `0` link `/audit`, `403` từ API).
     - `0px` tràn ngang qua cả 7 khung hình (`1920x1080`, `1440x900`, `1280x800`, `1024x768`, `768x1024`, `390x844`, `360x800`) và `1280x800` thu phóng `200%`; `0` lỗi console/page/HTTP `5xx`.
3. **Đối soát CSDL chính & tài sản nền:**
   - `retail_decision_ai`: `alembic_version = 20261127_0037`, `166` bảng `public`, `1` `admin` hoạt động, `0` schema tạm hoặc schema khôi phục còn sót trên `DATABASE_URL`, `0` bản ghi kiểm toán/sao lưu giả.
   - `student_retail_v2_1`: `41.136` đơn hàng, `360` dòng `stock_balances` tổng `4.039 == 4.039`.
   - `default_retail`: `360` dòng `stock_balances` tổng `8.537 == 8.537`.
   - Bảo toàn `4/4` mã băm SHA-256 của Gold manifests & active forecast models cùng `active_suite_run_id = suite_20261125_015345_081834_325dda`.

---

## 3. Rủi ro còn mở & Bước tiếp theo

- **Giới hạn hiện tại (`UNCONFIRMED_REQUIREMENTS.md` §3.19):** Thời hạn lưu giữ mặc định (`365` ngày nhật ký kiểm toán, `14` gói sao lưu gần nhất) và ngưỡng dòng xuất tối đa cho phạm vi chi nhánh (`1.000` dòng) là giả định kỹ thuật tạm thời trước khi doanh nghiệp xác nhận chính sách tuân thủ nội bộ chính thức; bản sao lưu cục bộ là sao lưu vật lý tại máy chủ, chưa đồng bộ sang bộ nhớ đám mây ngoài vùng (`LAKE-72`).
- **Bước tiếp theo:** Sẵn sàng triển khai tiếp **Prompt 38 — `OPS-39`: CI/CD, đóng gói và vận hành có đo lường** (`docs/orchestration/prompts/v4/38-OPS-39-deployment-observability.md`).
