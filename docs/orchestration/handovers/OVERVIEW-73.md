# Bàn giao thực thi — Prompt 45 (`OVERVIEW-73`: Dashboard điều hành đầy đủ và nghiệm thu tích hợp)

- **Mã công việc:** `OVERVIEW-73` (Bước `45/45` lộ trình v4 — **khép lại Đợt J và toàn bộ chuỗi 45 prompt v4 theo phạm vi kiểm chứng cục bộ**)
- **Ngày hoàn tất:** `2026-11-28`
- **Trạng thái:** `READY_FOR_REVIEW` *(chưa tự gán `USER_APPROVED`, chưa `git commit`/`git push`, không tuyên bố hoàn tất production doanh nghiệp khi còn các hạng mục ngoài/chưa có `REAL_DATA` — xem [ACCEPTANCE_MATRIX_V4.md](../ACCEPTANCE_MATRIX_V4.md))*
- **Cổng bàn giao trực tuyến:** Giao diện Web chuẩn tại `http://127.0.0.1:3000/dashboard`, Backend Python FastAPI dùng chung duy nhất tại `http://127.0.0.1:8000` (`420` đường dẫn / `462` thao tác OpenAPI), bảo toàn nguyên vẹn tiến trình `9router` tại `http://localhost:20128/`.

---

## 1. Tóm tắt các hạng mục đã triển khai

### 1.1. Hoàn thiện AppShell & Dashboard Điều hành `D01`–`D20` (`apps/web/src/`)
- **`D01` Điều hướng chuẩn 4 nhóm & xóa mã chết:** Chuẩn hóa [nav-items.ts](file:///d:/luufilecode/DoAnTotNghiep/apps/web/src/components/layout/nav-items.ts) thành đúng `4` nhóm tiếng Việt (`Phân tích & Vận hành`, `AI & Quyết định`, `Dữ liệu & Nền tảng`, `Hệ thống`) với `28` tuyến duy nhất khớp 1-1 `ALLOWED_INTERNAL_PATHS`, sửa lỗi khai báo trùng `/knowledge`, xóa tệp mã chết `placeholder-module.tsx`, và khóa hồi quy bằng [nav-items.test.mjs](file:///d:/luufilecode/DoAnTotNghiep/apps/web/tests/unit/nav-items.test.mjs).
- **`D04` Drill-down giữ nguyên bộ lọc trên 6 thẻ KPI:** Mở rộng [kpi-card.tsx](file:///d:/luufilecode/DoAnTotNghiep/apps/web/src/components/dashboard/kpi-card.tsx) và [dashboard-view.tsx](file:///d:/luufilecode/DoAnTotNghiep/apps/web/src/components/dashboard/dashboard-view.tsx) gắn lối tắt điều hướng bảo toàn bộ lọc/kỳ phân tích cho cả `6` thẻ (`Tổng doanh thu`, `Số đơn hàng`, `Số lượng đã bán`, `Giá trị đơn TB`, `Biến động doanh thu`, `Sai số dự báo`) theo đúng quyền từng vai trò.
- **`D09` Tách bạch chi nhánh vật lý vs kênh bán hàng:** Mở rộng [branch-performance-card.tsx](file:///d:/luufilecode/DoAnTotNghiep/apps/web/src/components/dashboard/branch-performance-card.tsx) giữ nguyên báo cáo trung thực `Chưa áp dụng (0,0%)` khi dữ liệu lịch sử chưa gắn mã chi nhánh vật lý, đồng thời cung cấp chip lọc nhanh theo kênh bán hàng (`dashboard-d09-channel-chips`) có ghi chú minh bạch kênh bán không thay thế chi nhánh vật lý.
- **`D17` Đồng nhất ứng dụng di động & sửa tràn ngang / timeout tải lạnh:**
  - Allowlist đọc `GET /api/v1/mobile/compatibility` và `GET /api/v1/mobile/devices` trong [bff.ts](file:///d:/luufilecode/DoAnTotNghiep/apps/web/src/lib/auth/bff.ts) (vẫn chặn `404` các thao tác ghi mobile từ trình duyệt), thêm kiểu [mobile.ts](file:///d:/luufilecode/DoAnTotNghiep/apps/web/src/types/mobile.ts) và client [client.ts](file:///d:/luufilecode/DoAnTotNghiep/apps/web/src/lib/api/client.ts), nối dải **Ứng dụng di động & Đồng nhất dữ liệu** (`dashboard-mobile54-consistency`) vào [source-sync-card.tsx](file:///d:/luufilecode/DoAnTotNghiep/apps/web/src/components/dashboard/source-sync-card.tsx) (`Hợp đồng chung v1`, số thiết bị hoạt động, `Chưa cấu hình kênh đẩy`; ẩn hoàn toàn với `viewer`, `0` lượt LLM thụ động).
  - Sửa tràn ngang `23px` tại khung hình `768x1024` và zoom `200%` (`720x450`) trong [saved-scenario-overview-card.tsx](file:///d:/luufilecode/DoAnTotNghiep/apps/web/src/components/dashboard/saved-scenario-overview-card.tsx) (`md:flex-row` + `min-w-0 flex-1`).
  - Nâng timeout proxy BFF tại [route.ts](file:///d:/luufilecode/DoAnTotNghiep/apps/web/src/app/api/v1/%5B...path%5D/route.ts) lên `60_000ms` bảo đảm không cắt `504` khi quét bất thường lạnh lần đầu trên `126.465` dòng.

### 1.2. Kiểm thử Chuỗi Hệ thống & Ma trận Nghiệm thu 206 mục
- Bổ sung bài kiểm thử tích hợp PostgreSQL cô lập [test_overview_73_system_workflows.py](file:///d:/luufilecode/DoAnTotNghiep/services/api/tests/analytics/test_overview_73_system_workflows.py) xác minh đầy đủ chuỗi `ingest -> Gold -> METRIC-41 -> Web Dashboard == Mobile Sync parity -> D09 0% trung thực -> Forecast/AI readiness -> Scenario What-if -> Decision Proposal -> RBAC chặn analyst tự duyệt -> Manager phê duyệt + idempotent replay -> D20 Decision Overview -> 4-role RBAC & cross-tenant spoofing fail-closed -> honest unconfigured provider guards`.
- Lập [ACCEPTANCE_MATRIX_V4.md](../ACCEPTANCE_MATRIX_V4.md) đối chiếu minh bạch toàn bộ `20` khối `D01`–`D20` và `30` nhóm / `206` mục tính năng (bảo toàn nguyên vẹn cột `audit_status_20261124` lịch sử trong `PROMPT_BACKLOG_V4.json`).

---

## 2. Kết quả kiểm thử & Đối soát bất biến

1. **Cổng kiểm tra toàn kho (`.\scripts\check.ps1 -EnvFile .env.auth.local` & Web gate sau lần sửa cuối):**
   - Backend `pytest`: **`372 passed` (`0` failed, `0` skipped, `24` warnings, `869,24s`)** — gồm bài kiểm thử mới `test_overview_73_system_workflows.py`.
   - Web unit tests (`npm run test:unit`): **`137/137 passed`** (gồm `nav-items.test.mjs`, `auth-bff.test.mjs`, `plain-language.test.mjs`).
   - Web ESLint: **`0` lỗi**. TypeScript (`tsc --noEmit`): **`0` lỗi**. Next.js build: **`36/36` routes thành công**.
2. **Kiểm tra ứng dụng Mobile (`apps/mobile/`):**
   - Unit tests (`npm run test:unit`): **`8/8 passed` (`144,74ms`)**. TypeScript (`npm run typecheck`): **`0` lỗi**.
3. **Đo tải cơ sở, Đóng gói phát hành sạch & Quét an toàn mã nguồn:**
   - `scripts/ops_load_baseline.py`: **`PASSED`** (`30/30` `2xx`, `0` `5xx`, `P50 = 10,73ms`, `P95 = 16,58ms`, `21,22 rps`).
   - `scripts/ops_verify_release.py`: **`PASSED`** (`805` tệp, `3.999.631` bytes, `0` phát hiện bí mật, `0` rò rỉ `.env`, giữ nguyên ZIP lịch sử `RELEASE-26`).
   - `scripts/ops_security_scan.py` (sau lần sửa cuối): **`PASSED`** (`0` phát hiện bí mật/AST, `dependency_pins_ok=true`, `staging_isolation_ok=true`).
4. **Kiểm thử trình duyệt thực Playwright Chrome cô lập (`scratch/run_overview73_qa.py`, ports `:18085/:13085`):**
   - **`18/18 checks PASSED`**, **`9` ảnh đã kiểm duyệt trực quan** tại `docs/orchestration/evidence/overview_73/`:
     - `console=0`, `4xx=0`, `pageErr=0`, `5xx=0`, `passivePaidAiCalls=0`, `0` từ cấm hiển thị.
     - Tràn ngang **`0px`** trên toàn bộ `6` khung hình: `1920x1080`, `1440x900`, `1280x800`, `768x1024`, `375x812`, và **zoom `200%` (`720x450`)** + mở/đóng mobile drawer bằng phím `Escape` + `prefers-reduced-motion: reduce`.
     - Kiểm chứng đầy đủ phân quyền `4` vai trò (`admin`, `manager`, `analyst`, `viewer`): `viewer` chỉ thấy `11/11` khối, ẩn `ops`/`audit`/`mobile`/`assistant` và bị chặn `403` phía Backend; `analyst` bị chặn `403` `ops`/`audit`; `admin` & `manager` thấy đủ `17/17` khối.
     - Đối chiếu khớp tuyệt đối `4.618.756.400 ₫` giữa Web `/dashboard` và Mobile `/api/v1/mobile/sync/read-bundle`.
5. **Đối soát CSDL chính & tài sản nền (`verify_mobile54_live.py`):**
   - `retail_decision_ai`: `alembic_version = 20261128_0044`, `208` bảng `public`, `1` `admin` hoạt động, `0` schema tạm còn sót (DB chính & DB test), `0` bản ghi giả trong `mobile_*`.
   - `student_retail_v2_1`: `41.136` đơn, `360` `stock_balances` tổng `4.039 == 4.039`; `default_retail`: `360` balances tổng `8.537 == 8.537`.
   - Bảo toàn `4/4` SHA-256 của Gold manifests & active models và `active_scoped_suite_run_id = suite_20261125_015345_081834_325dda`.
   - Runtime chuẩn `:8000/:3000` (`/health` `200`, `/health/ready` `200` `4/4 HEALTHY`, `/api/v1/mobile/compatibility` `200`, `/openapi.json` `420` paths / `462` ops, Web `/login` & `/dashboard` `200`) và `9router` tại `http://localhost:20128/` (`200`) nguyên vẹn.

---

## 3. Giới hạn trung thực còn mở & Bước tiếp theo

- **Các phần CHƯA live / CHƯA xác thực ngoài (chi tiết tại [ACCEPTANCE_MATRIX_V4.md](../ACCEPTANCE_MATRIX_V4.md)):**
  1. Dữ liệu doanh nghiệp thật (`REAL_DATA`) và phê duyệt định nghĩa KPI từ doanh nghiệp (`UNCONFIRMED_REQUIREMENTS.md`).
  2. Kiểm thử phần cứng điện thoại iOS / Android vật lý (`NOT_RUN_PHYSICAL_DEVICE`).
  3. Cấu hình & xác thực live dịch vụ/hạ tầng ngoài (`OIDC Google/Microsoft`, cổng thanh toán SaaS, `FCM/APNs/Expo Push`, gửi email/SMS ngoài, driver tùy chọn `pymysql`/`pyodbc`/`pytds`, cụm Docker Iceberg REST + MinIO, và chứng minh chạy remote live trên GitHub Actions).
- **Bước tiếp theo đề xuất:** Toàn bộ chuỗi `01..45` của lộ trình v4 đã đạt **`READY_FOR_REVIEW`** theo phạm vi cục bộ. Người dùng có thể nghiệm thu trực tiếp tại `http://127.0.0.1:3000/dashboard`, xem [ACCEPTANCE_MATRIX_V4.md](../ACCEPTANCE_MATRIX_V4.md), hoặc kích hoạt bộ kiểm định chuyên sâu hậu-45 **QA46** ([QA46_TWO_PHASE_README.md](../QA46_TWO_PHASE_README.md)) nếu muốn audit sâu từng nút/biểu đồ toàn ứng dụng.
