# Sổ Phát Hiện Bảo Mật & Kết Quả Khắc Phục (COMMERCE-SECURE-PLATFORM)

> Tổng hợp toàn bộ **25 phát hiện nền tảng M0** (11 Backend `SEC-01..SEC-11`, 7 Web/BFF `BFF-01..BFF-07`, 3 Mobile `MOB-01..MOB-03`, 4 Hạ tầng `INFRA-01..INFRA-04`) phát hiện qua rà soát mã nguồn độc lập trước khi mở kênh thương mại điện tử. Không xóa phát hiện, không hạ chuẩn kiểm thử, không tuyên bố "không còn bất kỳ lỗi nào".

---

## Bảng Tổng Hợp Trạng Thái (Cập Nhật Theo Chặng)

| ID | Mức độ | Phân hệ | Tài sản bị ảnh hưởng | Vị trí (`file:line`) | Trạng thái |
| --- | --- | --- | --- | --- | --- |
| **SEC-01** | **Critical** | Multi-tenant / Data | Cách ly dữ liệu giữa các tenant | `modules/sales/profiles.py:30-71`, `modules/organization/access.py:55-127`, `modules/tenant/context.py:726-766` | `OPEN (M0)` |
| **SEC-02** | **High** | Tenant RBAC | Leo thang `SCOPED manager` -> `TENANT_OWNER` & export portability | `modules/tenant/context.py:213-220`, `modules/tenant/service.py:963-1060` | `OPEN (M0)` |
| **SEC-03** | **High** | Financial Confidentiality | Rò rỉ `total_cogs`, `gross_profit`, `gross_margin_pct` thiếu `finance:view_cost` | `modules/metrics/router.py:68-114`, `ai/tools.py:679-788`, `modules/analytics/router.py:133-231` | `OPEN (M0)` |
| **SEC-04** | **High** | Cross-Branch AI | AI `query_semantic_metrics` bỏ sót `allowed_location_ids` với user đa chi nhánh | `ai/tools.py:465-474, 687-710` | `OPEN (M0)` |
| **SEC-05** | **High** | Catalog Integrity | `branch_manager` / `SCOPED manager` sửa giá/SKU/trạng thái toàn chuỗi | `modules/auth/schemas.py:156,206`, `modules/products/service.py:165-405` | `OPEN (M0)` |
| **SEC-06** | **High** | Messaging / Report Export | Tải file `.xlsx`/`.csv` chia sẻ trong chat không kiểm `finance:view_cost`/chi nhánh | `modules/messaging/service.py:3057-3136, 1749-1814` | `OPEN (M0)` |
| **SEC-07** | **High** | BOLA / CSV Import | Endpoint đọc batch/preview/errors không lọc chi nhánh & upload thiếu `branch_code` | `modules/sales/router.py:300-314,498-561`, `modules/sales/service.py:431-493,634-800`, `modules/products/router.py:706-749` | `OPEN (M0)` |
| **SEC-08** | **Medium** | Auth / Rate Limit | LRU eviction 2.048 key, khóa chung IP proxy, thiếu rate-limit `/change-password` & `/mfa/disable` | `modules/auth/rate_limiter.py:12,61-77`, `modules/auth/router.py:83-87,330-374`, `modules/identity/router.py:178-197` | `OPEN (M0)` |
| **SEC-09** | **Medium** | Session / MFA Step-Up | Thiếu thu hồi phiên khi đổi vai trò/duyệt quyền; thiếu step-up tài chính; `branch_staff` tự hoàn tiền POS | `modules/auth/service.py:889,931-941`, `modules/identity/service.py:1322-1363`, `modules/finance/router.py:196-265` | `OPEN (M0)` |
| **SEC-10** | **Medium** | Messaging / AI Quota | Rời chi nhánh còn quyền `STORE_GROUP`/`WORK_THREAD`; `visible_from_seq=0`; AI chat bỏ qua quota | `modules/messaging/service.py:1416-1428,2791`, `modules/organization/service.py:865-935`, `modules/messaging/ai_helper.py:198-215` | `OPEN (M0)` |
| **SEC-11** | **Low-Medium** | Scope / Parser / Policy | Fallback `ALL_LOCATIONS` khi `org_locations` rỗng (`11b`); XLSX DOCTYPE quét 4KB (`11c`); mật khẩu API (`11a`) | `modules/organization/access.py:75-97`, `modules/sales/xlsx_parser.py:99`, `modules/auth/schemas.py:324-336` | `OPEN (M0)` |
| **BFF-01** | **High** | Web BFF DoS | Chunked multipart upload gọi `request.arrayBuffer()` không giới hạn stream | `apps/web/src/app/api/v1/messages/attachments/route.ts:57-83` | `OPEN (M0)` |
| **BFF-02** | **High** | Web Security Headers | Thiếu `CSP`, `X-Frame-Options`, `frame-ancestors`, `Referrer-Policy`, `HSTS`, `nosniff` | `apps/web/next.config.ts:5-18`, `apps/web/src/app/api/v1/[...path]/route.ts:25-32` | `OPEN (M0)` |
| **BFF-03** | **Medium** | Attachment Proxy | Thumbnail cho phép MIME không phải ảnh & chưa sanitize `Content-Disposition` | `apps/web/src/app/api/v1/messages/attachments/[attachmentId]/[action]/route.ts:9-17,106-133` | `OPEN (M0)` |
| **BFF-04** | **Medium** | Cookie / Logout | Thiếu tiền tố `__Host-` trên HTTPS; logout chưa xóa MFA cookie & `sessionStorage` draft | `apps/web/src/lib/auth/bff.ts`, `apps/web/src/app/api/v1/[...path]/route.ts:366-389`, `runtime-cache.ts:151-156` | `OPEN (M0)` |
| **BFF-05** | **Low-Medium** | Open Redirect | OIDC `authorize_url` thiếu kiểm tra scheme `https:` phía client | `apps/web/src/components/auth/login-view.tsx:340-353` | `OPEN (M0)` |
| **BFF-06** | **Low-Medium** | Cache Guard | `runtime-cache.ts` thiếu guard `window === undefined` & key probe `app-shell` thiếu `tenantId` | `apps/web/src/lib/api/runtime-cache.ts:1-20`, `app-shell.tsx:832-842` | `OPEN (M0)` |
| **BFF-07** | **Low** | Availability | Thiếu `AbortSignal.timeout` ở `/health/route.ts` và `getServerAuthState()` | `apps/web/src/app/health/route.ts:20-25`, `apps/web/src/lib/auth/server.ts:39-46` | `OPEN (M0)` |
| **MOB-01** | **High** | Mobile Cross-Branch | `_fast_alerts_summary` / `_fast_decisions_summary` bỏ sót `UserLocationScope` khi thiếu `location_id` | `services/api/app/modules/mobile/service.py:768-780,816-820,843-928` | `OPEN (M0)` |
| **MOB-02** | **High** | Mobile RBAC / Crash | `build_mobile_read_sync_bundle` chạy analytics không kiểm `analytics:view` & thiếu catch `LocationAccessDeniedError` | `services/api/app/modules/mobile/service.py:967-978` | `OPEN (M0)` |
| **MOB-03** | **Medium** | Mobile Push / UX | `title_vi` push preview chưa qua `sanitize_audit_text()`; nút tắt Dashboard chưa ẩn theo quyền | `services/api/app/modules/mobile/service.py:627,706`, `apps/mobile/src/screens/DashboardScreen.tsx:180-275` | `OPEN (M0)` |
| **INFRA-01** | **High** | Container Secret Leak | `.dockerignore` chưa chặn đệ quy `**/.env.*`; `COPY infra ./infra` trong Dockerfile API | `.dockerignore:28-31`, `services/api/Dockerfile:29` | `OPEN (M0)` |
| **INFRA-02** | **Medium** | Container Hardening | Mã nguồn ứng dụng thuộc sở hữu `appusr` có quyền ghi trong container | `services/api/Dockerfile:33-34`, `apps/web/Dockerfile:26-32` | `OPEN (M0)` |
| **INFRA-03** | **Medium** | Security Scanner Gap | `ops_security_scan.py` chưa chặn bind `0.0.0.0` toàn bộ Compose; `package_release.py` thiếu quét `**/.env*` | `scripts/ops_security_scan.py:40-94`, `scripts/package_release.py:135-156` | `OPEN (M0)` |
| **INFRA-04** | **Low-Medium** | Compose Drift | Quick tunnel unpinned `:latest` chạy mặc định; `compose.staging.yml` thiếu `MESSAGING_STORAGE_DIR` | `infra/compose.deploy.yml:91-97`, `infra/compose.staging.yml:49-68`, `scripts/check.ps1:135-153` | `OPEN (M0)` |

---

## Chi Tiết Kỹ Thuật Từng Phát Hiện (Tái Hiện An Toàn & Kế Hoạch Sửa)

### Nhóm Backend (`SEC-01` .. `SEC-11`)

- **SEC-01 (Critical):** `resolve_sales_source_profile(settings)` luôn trả `settings.sales_default_namespace` thay vì đọc `TenantExecutionContext.bound_source_namespace`; `resolve_user_location_scope` không giới hạn địa điểm theo `TenantResourceBinding` khi tenant khác `default_retail`. **Phương án:** Đọc `TenantExecutionContext` trong `sales/profiles.py`, khóa địa điểm theo `TenantResourceBinding(resource_type='LOCATION')` trong `organization/access.py` đối với tenant phụ, và bắt buộc cột `tenant_id` + `source_namespace` trên toàn bộ bảng `commerce_*`, `storefront_customer_*`, `cskh_*`.
- **SEC-02 (High):** `_default_tenant_role_for_user` cấp `TENANT_ADMIN` cho mọi `manager` kể cả `SCOPED`, và `upsert_tenant_membership` cho phép `TENANT_ADMIN` tự nâng mình thành `TENANT_OWNER` / `can_export_portability=True`. **Phương án:** Chỉ `ALL_LOCATIONS manager` mới mặc định `TENANT_ADMIN`; cấm `TENANT_ADMIN` (không phải `TENANT_OWNER` hoặc `admin`) gán `TENANT_OWNER`, `can_export_portability`, `can_cross_org_aggregate` hoặc tự nâng quyền chính mình.
- **SEC-03 (High):** `POST /api/v1/metrics/query`, AI tool `query_semantic_metrics`, `/api/v1/dashboard/summary` và `/revenue-trend` trả `total_cogs`/`gross_profit`/`gross_margin_pct`/`cost_coverage_pct` khi thiếu `finance:view_cost`. **Phương án:** Chặn/làm rỗng toàn bộ 4 trường giá vốn/lãi gộp khi người gọi thiếu `finance:view_cost`.
- **SEC-04 (High):** `AllowlistedToolExecutor._run_semantic_metrics` không truyền `allowed_location_ids` vào `execute_metric_query` đối với user `SCOPED` có `>= 2` chi nhánh. **Phương án:** Truyền rõ `allowed_location_ids` từ `self._location_scope`.
- **SEC-05 (High):** `branch_manager` và `SCOPED manager` có `products:write` nên sửa thẳng giá/trạng thái catalog toàn chuỗi qua `PATCH /api/v1/products/{id}` thay vì đi qua đề xuất `BranchOperationalRequest`. **Phương án:** Bổ sung quyền `products:manage_chain` (chỉ cấp cho `admin` và `ALL_LOCATIONS manager` ở tầng service) cho thao tác tạo/sửa sản phẩm, danh mục, biến thể và import sản phẩm toàn chuỗi.
- **SEC-06 (High):** `share_report_to_conversation` gắn tệp `.xlsx`/`.csv` nguyên bản vào tin nhắn; `load_attachment_for_download` chỉ kiểm thành viên nhóm mà không kiểm `finance:view_cost`/phạm vi chi nhánh của báo cáo. **Phương án:** Lưu siêu dữ liệu quyền của báo cáo chia sẻ (`requires_cost_permission`, `scoped_location_id`) và kiểm tra live trước khi tải tệp.
- **SEC-07 (High):** `GET /api/v1/sales/imports*` và `GET /api/v1/inventory/{product_id}/history` không lọc theo `UserLocationScope`; `create_import_preview` không từ chối ngay user `SCOPED` 0 chi nhánh hoặc yêu cầu `branch_code` khi có `>= 2` chi nhánh, `enqueue_import_commit` chưa kiểm lại quyền. **Phương án:** Lọc đọc theo `source_namespace` + `UserLocationScope`; fail-closed khi `0` chi nhánh; yêu cầu `branch_code` hợp lệ từng dòng khi `> 1` chi nhánh; kiểm lại quyền khi commit.
- **SEC-08 (Medium):** `LocalLoginRateLimiter` bị evict ở ngưỡng 2.048 cặp `(user, ip)`; chung IP proxy có thể khóa `admin` từ ngoài; `/change-password`, `/mfa/verify`, `/mfa/disable` chưa gắn rate limit. **Phương án:** Tách bucket per-username và per-IP có giới hạn cứng không evict bản ghi khóa đang hoạt động, tin `CF-Connecting-IP`/`X-Real-Client-IP` chỉ từ proxy loopback/Docker bridge đáng tin, gắn rate limit `5/15m` cho đổi mật khẩu & MFA.
- **SEC-09 (Medium):** Đổi vai trò trong `update_member_user` và duyệt `decide_access_request` chưa thu hồi phiên cũ; thiếu helper step-up mật khẩu/TOTP cho hoàn tiền/quản trị nhạy cảm; `branch_staff` tự gọi được `PATCH /api/v1/finance/returns/{id}/refund`. **Phương án:** Thu hồi phiên khi đổi vai trò/duyệt quyền; bổ sung `verify_step_up_credentials`; khóa hoàn tiền chỉ cho `admin`/`manager`/`branch_manager` kèm step-up ở luồng thương mại điện tử.
- **SEC-10 (Medium):** Gỡ chi nhánh khỏi `UserLocationMembership` chưa gỡ `MsgParticipant` trong nhóm cửa hàng/work thread cũ; `open_or_create_work_thread` gán `visible_from_seq=0` khi tham gia lại; `messaging/ai_helper.py` chưa kiểm rate limit/quota. **Phương án:** Tự vô hiệu hóa `MsgParticipant` thuộc chi nhánh bị thu hồi; đặt `visible_from_seq=conv.last_seq` cho `FROM_JOIN_TIME` và kiểm chi nhánh cho `INVENTORY_ITEM`; gọi `LocalAiRateLimiter` + quota tenant trong AI chat.
- **SEC-11 (Low-Medium):** `organization/access.py:75-97` mở quyền toàn chuỗi khi bảng `org_locations` rỗng (`11b`); `sales/xlsx_parser.py:99` chỉ quét `DOCTYPE` trong 4.096 byte đầu (`11c`); `_validate_raw_password` yếu hơn CLI bootstrap (`11a`). **Phương án:** Fail-closed cho role `SCOPED` khi `org_locations` rỗng; quét toàn bộ buffer XML; tăng cường độ phức tạp mật khẩu API (tương thích password test hợp lệ).

### Nhóm Web BFF (`BFF-01` .. `BFF-07`), Mobile (`MOB-01` .. `MOB-03`) & Infra (`INFRA-01` .. `INFRA-04`)

- Các chi tiết vị trí dòng, tiền điều kiện và hướng khắc phục khớp với bảng tổng hợp phía trên và được cập nhật kèm bằng chứng retest sau khi hoàn tất M1, M5 và M6.

---

## Phụ Thuộc Bên Ngoài / Chưa Kiểm Chứng (`PENDING_USER_ACTION` / `NOT_RUN`)

- `VNPAY_SANDBOX_TMN_CODE`, `VNPAY_SANDBOX_HASH_SECRET`, `VNPAY_PROD_TMN_CODE`, `VNPAY_PROD_HASH_SECRET`: chưa được cấp cấu hình -> endpoint thanh toán live/sandbox ở trạng thái fail-closed `503 PAYMENT_PROVIDER_UNCONFIGURED` (unit/protocol verification dùng fixture khóa HMAC cô lập và tách biệt rõ với sandbox/live integration).
- **SePay webhook** (`SEPAY_ENABLED=false`): chưa được cấp cấu hình.
- Tên miền Storefront công khai (`shop.reatail.vn` hoặc hostname được duyệt): `PENDING_USER_ACTION`.
- Dịch vụ SMS/Email OTP, quét virus (antivirus) ngoài, hóa đơn điện tử VAT provider, thiết bị iOS/Android vật lý, và đối soát giao dịch sao kê MB thật đầu tiên trên production: ghi nhận trung thực là `UNCONFIGURED` / `NOT_RUN_PHYSICAL_DEVICE` / `PENDING_USER_ACTION`.

---

## Cập Nhật Khắc Phục M1–M6 & Chuyển Khoản Thủ Công QR MB (`2026-12-15`)

- **Phát hiện M0 (`SEC-01..11`, `BFF-01..07`, `MOB-01..03`, `INFRA-01..04`):** Đã được gia cố trong mã nguồn và kiểm chứng bằng `tests/commerce/` (**41/41 PASS** gồm `test_m1_security_remediations.py`, `test_cskh_isolation_and_attachments.py`, `test_bank_transfer_manual_qr.py`, VNPAY/reservation/fulfillment), các bộ hồi quy lõi (`53/53`, `15/15`, `5/5`), `scripts/ops_security_scan.py` (`0` phát hiện trên `1.447` tệp / `349` AST), và kiểm thử trình duyệt thật đa ngữ cảnh Playwright (`CSRF 403`, cô lập cookie `:3000`/`:3100` `401`, `IDOR 404`, kiểm tra chéo chi nhánh `403`, ẩn ghi chú nội bộ CSKH, chặn SVG giả PNG `415`). *Ghi chú bảo mật:* không tuyên bố "an toàn tuyệt đối 100%".
- **Kiểm soát bổ sung cho `BANK_TRANSFER_MANUAL` (ảnh QR tĩnh MB):**
  - Ảnh QR tĩnh `services/api/app/modules/commerce/assets/mb-bank-transfer-qr.png` (SHA-256 `aff33a7ef76de1ee88b910b482bda65b514eeaa44bbbd9387ed6cdcaeb0c26cd`, BIN `970422`, STK `023620059999`, `VU DUC NAM`, `CRC-16 == B6C5`, không chứa Tag `54`/`62`) được kiểm tra SHA-256 + khớp cấu hình người nhận fail-closed (`503` nếu sai).
  - Bấm `"Tôi đã chuyển khoản"` chỉ chuyển `CUSTOMER_REPORTED` (`payment_status=PENDING`), không trừ kho, không kéo dài `reservation_expires_at`, không ghi nhận tiền thu.
  - Xác minh sao kê yêu cầu `commerce_payments:reconcile` + phạm vi chi nhánh, khóa dòng `SELECT FOR UPDATE`, ràng buộc duy nhất mã giao dịch ngân hàng không phân biệt hoa/thường/khoảng trắng (`uq_com_btr_ns_bank_tx_ref`), chặn xác nhận kép (`409`), chặn chuyển âm thầm giữa `VNPAY` `PENDING` và chuyển khoản thủ công (`409`), tự đẩy thiếu/thừa/đến muộn sau hủy hoặc hết hạn sang `RECONCILIATION_REQUIRED`.
  - Hoàn tiền kênh `BANK_TRANSFER_MANUAL` tuyệt đối không gọi API hoàn tiền VNPAY, yêu cầu step-up mật khẩu/MFA và mã chứng từ chi hoàn (`payout_reference`).
  - Ghi nhận nhật ký bất biến `central_audit_events` với `event_domain='APPROVAL'` (đã sửa lỗi kiểm tra CHECK constraint `ck_central_audit_domain` trong bước rà soát trước triển khai).
- **Đánh giá phụ thuộc (`npm audit --omit=dev --audit-level=high`):**
  - `apps/web`: **0** lỗ hổng mức High/Critical.
  - `apps/storefront`: **0** lỗ hổng mức High/Critical.
  - `apps/mobile`: **26** cảnh báo bắc cầu thuộc chuỗi công cụ CLI/build-time của Expo 54 (không chạy trực tiếp trong runtime client web/API). **Không** chạy `npm audit fix --force` để tránh phá tương thích Expo SDK 54; theo dõi nâng cấp theo đợt nâng major SDK tiếp theo.
