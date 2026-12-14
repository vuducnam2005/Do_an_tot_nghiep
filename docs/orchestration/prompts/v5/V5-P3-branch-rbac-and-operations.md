# V5-P3 — Tài Khoản & Phân Quyền Chi Nhánh + Nghiệp Vụ Đặc Thù Chi Nhánh

> **LỆNH THỰC THI CHO ANTIGRAVITY:** Trực tiếp triển khai trọn gói **Giai đoạn 3** của [MASTER_PLAN_MULTI_BRANCH_PROFIT_AI_V5.md](../../MASTER_PLAN_MULTI_BRANCH_PROFIT_AI_V5.md): tách biệt hoàn toàn **Quản trị Hệ thống (`admin`)** với **Quản lý Chi nhánh (`branch_manager`)** và **Nhân viên Chi nhánh (`branch_staff`)**; hợp nhất quy trình **Admin tạo tài khoản + phân chia chi nhánh trong 1 bước**; bổ sung **4 nghiệp vụ đặc thù chi nhánh** để tài khoản chi nhánh có toàn quyền vận hành chi nhánh mình mà không giống Admin hệ thống; và khóa chặt cô lập dữ liệu chéo chi nhánh (`403`) trên 100% API/AI/Export.

---

## 1. Mục tiêu & Ngữ cảnh

- **Workspace:** `D:\luufilecode\DoAnTotNghiep`.
- **Đầu vào bắt buộc:** Đọc `docs/orchestration/handovers/V5-P2.md` (xác nhận `V5-P2` đã `PASS`).
- **Yêu cầu cốt lõi của người dùng:**
  - *“Các chi nhánh sẽ được admin tạo tài khoản và phân chia vào chi nhánh đó, tài khoản đó chỉ xem được toàn quyền của chi nhánh đó (bổ sung thêm nghiệp vụ phù hợp không để giống toàn bộ admin hệ thống).”*
- **Thành quả cuối GĐ 3:**
  1. Migration PostgreSQL `20261215_0046` mở rộng vai trò `branch_manager`, `branch_staff` (khóa cứng `SCOPED` bằng DB `CheckConstraint`) và tạo 3 bảng chuẩn 3NF: `branch_daily_closings`, `branch_operational_requests`, `branch_price_overrides`.
  2. Luồng **Admin tạo tài khoản & gán chi nhánh trong 1 màn hình** (`/settings` & `/organization`), đổi chi nhánh tự động thu hồi phiên cũ trong cùng transaction.
  3. **4 nghiệp vụ đặc thù chi nhánh thực tế** phân tách rõ với Admin hệ thống:
     - **Chốt sổ doanh thu – lợi nhuận cuối ngày (`branch_daily_closings`)**: chi nhánh chốt & gửi lên Tổng công ty; Admin theo dõi & đối soát toàn chuỗi.
     - **Quản lý nhân viên (`branch_staff`) thuộc đúng chi nhánh mình**: `branch_manager` tạo/khóa/thu hồi phiên nhân viên chi nhánh mình, tuyệt đối không nâng quyền hay đụng chi nhánh khác.
     - **Đề xuất vận hành 2 cấp (`branch_operational_requests`)**: chi nhánh lập đề xuất xin nhập hàng / xin điều chuyển kho / đề xuất giá bán cục bộ → Admin phê duyệt (tự sinh chứng từ nháp/áp dụng giá cục bộ idempotent).
     - **Theo dõi chỉ tiêu riêng chi nhánh**: chi nhánh xem tiến độ doanh thu/lợi nhuận so với mục tiêu Admin giao.
  4. Khóa chặt Row-Level Branch Isolation (`403 LOCATION_ACCESS_DENIED`) trên toàn bộ Backend, BFF, AI tools và Mobile API; Sidebar & Header thích ứng rõ ràng theo vai trò chi nhánh.

---

## 2. Ràng buộc bất biến

1. Đọc `AGENTS.md` và `DESIGN.md`. **TUYỆT ĐỐI KHÔNG tắt/restart `9router :20128`.**
2. **Tương thích ngược 100%:** Giữ nguyên các vai trò `admin`, `manager`, `analyst`, `viewer` và tài khoản `admin` hiện hữu (không đổi mật khẩu `admin`); với `manager` có `location_access_mode = 'SCOPED'`, áp lớp thu hẹp quyền hệ thống (`org:manage`, `sources:manage`, `jobs:manage`, `lakehouse:manage`, `assistant:manage`) để tránh leo thang đặc quyền.
3. **Fail-closed tuyệt đối:** Không cho phép tạo `branch_manager` hoặc `branch_staff` khi chưa chọn ít nhất 1 chi nhánh `ACTIVE` (không chấp nhận `UNKNOWN`); không cho phép `branch_manager` tạo tài khoản có role khác `branch_staff`.
4. Mọi mutation thay đổi vai trò, phạm vi chi nhánh, chốt sổ và duyệt đề xuất đều phải ghi `CentralAuditEvent` và dùng khóa hàng (`FOR UPDATE`) chống race condition.
5. Không tạo tài khoản QA còn sót trong CSDL canonical sau khi chạy kiểm thử.

---

## 3. Tài liệu & Mã nguồn cần đọc trước khi sửa

- `AGENTS.md`, `DESIGN.md`, `docs/orchestration/MASTER_PLAN_MULTI_BRANCH_PROFIT_AI_V5.md` (GĐ 3), `docs/orchestration/handovers/V5-P2.md`.
- `services/api/app/modules/auth/{models.py, schemas.py, service.py, router.py, dependencies.py}`
- `services/api/app/modules/organization/{models.py, access.py, service.py, router.py, schemas.py}`
- `services/api/app/modules/audit/writer.py`
- `services/api/app/ai/tools.py`, `services/api/app/ml/scoped.py`
- `apps/web/src/components/settings/{settings-view.tsx, user-role-helpers.ts}`
- `apps/web/src/components/organization/organization-view.tsx`
- `apps/web/src/components/layout/{nav-items.ts, app-shell.tsx}`
- `apps/web/src/lib/auth/bff.ts`

Áp dụng skills: `retail-domain-analysis`, `retail-api-development`, `retail-frontend-design`, `retail-quality-assurance`, `ponytail`.

---

## 4. Đặc tả Triển khai Chi tiết

### Bước 4.1 — Migration `20261215_0046` & Bảng Nghiệp vụ Chi nhánh
1. Tạo `services/api/migrations/versions/20261215_0046_branch_rbac_and_operations.py` (kế thừa từ `20261214_0045`):
   - Cập nhật `auth_users`:
     - Thay `ck_auth_users_valid_role`: `role IN ('admin', 'manager', 'branch_manager', 'branch_staff', 'analyst', 'viewer')`.
     - Thêm `ck_auth_users_branch_roles_scoped`: `role NOT IN ('branch_manager', 'branch_staff') OR location_access_mode = 'SCOPED'`.
   - Tạo `branch_daily_closings`:
     - `id`, `public_id` (unique), `source_namespace`, `location_id` (FK `org_locations.id`), `closing_date` (DATE), `status` (`DRAFT`, `SUBMITTED`, `VERIFIED`, `DISCREPANCY_FLAGGED`), các cột hệ thống tính (`system_orders_count`, `system_gross_revenue_vnd`, `system_returns_amount_vnd`, `system_net_revenue_vnd`, `system_cogs_vnd`, `system_gross_profit_vnd`, `cost_coverage_pct`), các cột kê khai (`declared_cash_vnd`, `declared_transfer_vnd`, `variance_vnd`, `variance_note`, `operational_notes`), `submitted_by_user_id`, `submitted_at`, `reviewed_by_user_id`, `reviewed_at`, `review_note`, `created_at`, `updated_at`.
     - `UniqueConstraint("source_namespace", "location_id", "closing_date")`.
   - Tạo `branch_operational_requests`:
     - `id`, `public_id` (unique), `source_namespace`, `location_id` (FK `org_locations.id`), `request_type` (`REPLENISHMENT_REQUEST`, `STOCK_TRANSFER_REQUEST`, `LOCAL_PRICE_CHANGE`, `STAFF_ACCOUNT_REQUEST`), `status` (`PENDING_APPROVAL`, `APPROVED`, `REJECTED`, `CANCELLED`), `title`, `reason_vi`, `payload_json`, `estimated_value_vnd`, `requested_by_user_id`, `decided_by_user_id`, `decision_note`, `decided_at`, `linked_artifact_type`, `linked_artifact_id`, `idempotency_key`, `created_at`, `updated_at`.
   - Tạo `branch_price_overrides`:
     - `id`, `public_id` (unique), `source_namespace`, `location_id` (FK `org_locations.id`), `product_id` (FK `products.id`), `override_selling_price NUMERIC(18,2) NOT NULL CHECK (>= 0)`, `effective_from DATE`, `effective_to DATE NULL`, `approved_request_id` (FK `branch_operational_requests.id`), `approved_by_user_id`, `is_active`, `created_at`, `updated_at`.
   - Đảm bảo `downgrade()` sạch sẽ và nâng `EXPECTED_ALEMBIC_HEAD = "20261215_0046"`.

### Bước 4.2 — Nâng cấp RBAC & Quy trình Tạo Tài khoản + Gán Chi nhánh 1 Bước
1. `auth/schemas.py`:
   - Mở rộng `UserRole = Literal["admin", "manager", "branch_manager", "branch_staff", "analyst", "viewer"]`.
   - Định nghĩa quyền rạch ròi theo ma trận GĐ 3 của `MASTER_PLAN_MULTI_BRANCH_PROFIT_AI_V5.md`:
     - `branch_manager`: toàn quyền vận hành, bán hàng, nhập dữ liệu, sản phẩm/tồn kho chi nhánh, xem giá gốc/lợi nhuận (`finance:view_cost`), báo cáo, dự báo, cảnh báo/quyết định, AI (`assistant:use`), cộng thêm `branch_users:manage_own`, `branch_closing:submit`, `branch_requests:create`; **TUYỆT ĐỐI KHÔNG CÓ** `users:manage`, `org:manage`, `sources:manage`, `jobs:manage`, `lakehouse:manage`, `assistant:manage`, `ops:view`, `ops:manage`, `audit:view`, `audit:manage`, `backup:manage`, `identity:manage`, `saas:view`, `saas:manage`, `branch_closing:review`, `branch_requests:approve`.
     - `branch_staff`: `dashboard:view`, `sales:view`, `sales:operate`, `products:view`, `inventory:view`, `org:view`, `branch_closing:view`; **TUYỆT ĐỐI KHÔNG CÓ** `finance:view_cost`, `assistant:use`, `reports:manage`, `sales:import`, `inventory:adjust`.
   - Mở rộng `CreateUserRequest` & `UpdateUserRequest` thêm `location_access_mode` và `location_ids: list[str]`.
   - Mở rộng `AuthUserPublic` thêm `assigned_locations: list[AssignedLocationSummary]`.
2. `auth/service.py` & `auth/router.py`:
   - Khi Admin gọi `POST /api/v1/auth/users` hoặc `PATCH /api/v1/auth/users/{id}`: ghi đồng bộ `auth_users.location_access_mode` + `user_location_memberships` trong cùng 1 transaction nguyên tử + ghi `CentralAuditEvent`.
   - Nếu `location_access_mode` hoặc `location_ids` thay đổi trên tài khoản đang hoạt động → **thu hồi ngay toàn bộ `auth_sessions` đang mở của tài khoản đó**.
   - Nếu `role` là `branch_manager`/`branch_staff` mà `location_ids` rỗng hoặc chứa `UNKNOWN` → trả `422 VALIDATION_ERROR`.
   - Khi `get_current_user` / `GET /api/v1/auth/me` chạy, đính kèm `assigned_locations` và tự động áp lớp thu hẹp quyền hệ thống nếu `role == 'manager'` ở chế độ `SCOPED`.

### Bước 4.3 — Module Backend Nghiệp vụ Đặc thù Chi nhánh (`/api/v1/branch-ops/*`)
1. Tạo `services/api/app/modules/organization/branch_ops_models.py`, `branch_ops_schemas.py`, `branch_ops_service.py`, `branch_ops_router.py` (đăng ký router trong `main.py` và mở allowlist trong `apps/web/src/lib/auth/bff.ts`):
   - **Chốt sổ cuối ngày:**
     - `GET /api/v1/branch-ops/closings` (Admin xem toàn chuỗi + bảng trạng thái *Đã chốt / Chưa chốt* hôm nay của từng chi nhánh; `branch_manager` chỉ xem chi nhánh mình).
     - `POST /api/v1/branch-ops/closings/preview` (hệ thống tự tính doanh thu, trả hàng, giá vốn, lợi nhuận gộp trong ngày cho chi nhánh chọn).
     - `POST /api/v1/branch-ops/closings` (chi nhánh lưu `DRAFT` hoặc gửi `SUBMITTED`).
     - `POST /api/v1/branch-ops/closings/{id}/review` (chỉ Admin `branch_closing:review`: xác nhận `VERIFIED` hoặc gắn cờ `DISCREPANCY_FLAGGED` kèm ghi chú).
   - **Đề xuất vận hành 2 cấp:**
     - `GET /api/v1/branch-ops/requests` (Admin xem hàng đợi chờ duyệt toàn chuỗi; `branch_manager` xem đề xuất của chi nhánh mình).
     - `POST /api/v1/branch-ops/requests` (`branch_requests:create`: lập đề xuất xin nhập hàng / điều chuyển kho / đổi giá bán cục bộ kèm xem trước tác động biên lợi nhuận!).
     - `POST /api/v1/branch-ops/requests/{id}/decide` (chỉ Admin `branch_requests:approve`: duyệt `APPROVED` — tự sinh `branch_price_overrides` nếu là `LOCAL_PRICE_CHANGE`, hoặc sinh bản nháp/ghi nhận artifact idempotent — hoặc `REJECTED` kèm lý do).
   - **Quản lý nhân viên trong chi nhánh mình (dành riêng cho `branch_manager`):**
     - `GET /api/v1/branch-ops/staff`
     - `POST /api/v1/branch-ops/staff` (chỉ được tạo `branch_staff` khóa cứng vào đúng `location_id` của `branch_manager`, chặn `403` mọi role khác hoặc chi nhánh khác).
     - `PATCH /api/v1/branch-ops/staff/{user_id}` (chỉ sửa tên/khóa/mở khóa/thu hồi phiên cho `branch_staff` thuộc đúng chi nhánh mình).

### Bước 4.4 — Rà soát Khóa Chặt Cô Lập Chi Nhánh (Row-Level Security Sweep)
Kiểm tra lại và bổ sung guard còn thiếu trên toàn bộ router:
- `analytics`, `metrics`, `sales`, `products`, `inventory`, `finance`, `reports`, `forecasting` (khi `SCOPED`, `/forecast/*` chỉ phục vụ scoped forecast của đúng chi nhánh, không trả dữ liệu toàn chuỗi), `recommendations`, `anomalies`, `alerts`, `decisions`, và `ai` (`router.py`, `tools.py`, `conversational_service.py`).
- Bảo đảm mọi yêu cầu có `location_id` ngoài `scope.allowed_location_public_ids` trả **`403 LOCATION_ACCESS_DENIED`**.

### Bước 4.5 — Giao diện Quản trị Tài khoản Chi nhánh & Không gian Vận hành Chi nhánh
1. **`/settings` (`settings-view.tsx`, `user-role-helpers.ts`):**
   - Nâng cấp form **Tạo thành viên mới**: chọn Vai trò (`Quản trị hệ thống`, `Quản lý chi nhánh`, `Nhân viên chi nhánh`, `Chuyên viên phân tích`, `Người xem`), hiển thị hộp mô tả rõ phạm vi quyền, và **bắt buộc chọn Chi nhánh phụ trách** ngay trên form khi chọn vai trò chi nhánh.
   - Bảng thành viên hiển thị cột `Chi nhánh phụ trách`, bộ lọc theo chi nhánh, và thao tác đổi chi nhánh nhanh (kèm cảnh báo tự động đăng xuất phiên cũ).
   - Khi đăng nhập bằng `branch_manager`: hiện tab **"Nhân viên chi nhánh tôi"** để quản lý `branch_staff` trong chi nhánh mình.
2. **`/organization` (`organization-view.tsx` — chỉ Admin):**
   - Mỗi chi nhánh hiện danh sách tài khoản phụ trách + nút **"Tạo tài khoản cho chi nhánh này"** mở sẵn luồng gán đúng chi nhánh đó.
   - Thêm tab **"Điều phối Chốt sổ & Duyệt đề xuất chi nhánh"** cho Admin xử lý tập trung.
3. **Tuyến mới `/branch-ops` (`Vận hành chi nhánh`):**
   - Tạo `apps/web/src/app/branch-ops/page.tsx` + `apps/web/src/components/branch-ops/` (bọc trong `AppSectionLayout` chuẩn):
     - Với `branch_manager`: 3 tab gọn **Chốt sổ cuối ngày** · **Đề xuất gửi Tổng công ty** · **Nhân viên chi nhánh tôi**.
     - Với `admin`: 2 tab **Đối soát chốt sổ các chi nhánh** · **Phê duyệt đề xuất chi nhánh**.
4. **Sidebar (`nav-items.ts`) & Header (`app-shell.tsx`):**
   - Thêm mục `Vận hành chi nhánh` (`/branch-ops`) cho `branch_manager` và `admin`.
   - Ẩn hoàn toàn `/organization`, `/ops`, `/audit` với `branch_manager` và `branch_staff`.
   - Trên Header: khi user là `SCOPED`, hiển thị rõ huy hiệu cố định **`Chi nhánh: <Tên chi nhánh>`** (không có nút chuyển toàn chuỗi).

---

## 5. Cổng Kiểm Chứng Bắt Buộc (Gate 3)

1. Viết và chạy `services/api/tests/test_branch_rbac_isolation_v5.py`:
   - Kiểm migration `0046` `upgrade -> downgrade -> upgrade`.
   - Test Admin tạo `branch_manager` (CN1, CN2) & `branch_staff` (CN1) trong 1 request; test chặn tạo `branch_manager` không có chi nhánh (`422`).
   - Test `branch_manager` CN1 thực hiện thành công: chốt sổ ngày CN1, gửi đề xuất đổi giá/nhập hàng CN1, tạo `branch_staff` CN1.
   - **Ma trận kiểm thử chống vượt quyền (`403` bắt buộc):**
     - `branch_manager` CN1 đọc/xuất/chốt sổ/gửi đề xuất/hỏi AI cho CN2 → `403`.
     - `branch_manager` CN1 gọi `/organization`, `/ops`, `/audit`, `/auth/users`, `/ai/llmops/*`, duyệt đề xuất/duyệt chốt sổ → `403`.
     - `branch_manager` CN1 cố tạo user role `admin` hoặc `branch_manager` hoặc gán sang CN2 → `403`.
     - `branch_staff` CN1 gọi `/products` ẩn `cost_price`, gọi chốt sổ/AI → `403`.
     - Admin đổi chi nhánh của `branch_manager` CN1 → token phiên cũ bị `401`.
2. Chạy `alembic upgrade head` trên canonical DB sau khi test schema cô lập PASS; chạy trọn bộ `pytest` (`0` fail, `0` skip).
3. Chạy `apps/web`: `npm.cmd run test:unit`, `npm.cmd run lint`, `npm.cmd run typecheck`, `npm.cmd run build`; kiểm `apps/mobile` `npm test` + `typecheck`.
4. Kiểm tra `9router :20128` còn sống nguyên trạng; đảm bảo `active_admins == ["admin"]` và không sót user QA.
5. Ghi handover tại `docs/orchestration/handovers/V5-P3.md`.

---

## 6. Định dạng Báo cáo Kết thúc

Báo cáo đủ 6 mục chuẩn `AGENTS.md` §10 + bảng tóm tắt kiểm thử ma trận phân quyền `403`.
