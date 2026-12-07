# Hồ Sơ Phát Hiện Lỗi & Khoảng Trống Nghiệp Vụ — `VERIFY-45` (`V45_20261128_1320`)

- **Tổng số phát hiện:** `24` (`P0`: `1`, `P1`: `12`, `P2`: `8`, `P3`: `3`)
- **Chế độ kỷ luật:** Chỉ ghi nhận trung thực từ mã nguồn thực tế và bằng chứng chạy kiểm thử độc lập; **chưa tự ý sửa mã ứng dụng trong `VERIFY-45`** (chuyển giao toàn bộ cho `QA-46A` / `QA-46B`).

## Bảng Tổng Hợp Nhanh

| Mã lỗi | Mức độ | Phân nhóm | Tiêu đề tóm tắt | Prompt ảnh hưởng | Mã tái hiện |
|---|:---:|---|---|---|---|
| `V45-0001` | **P0** | `ACCOUNTING_COSTING_INVENTORY_VALUATION` | Chuyển kho, kiểm kê và phiếu điều chỉnh (STOCK-28) không kết chuyển hoặc điều chỉnh bể giá vốn xác thực (verified_cost_pool_amount), làm sai lệch tài sản tồn kho và mất giá vốn COGS tại cửa hàng nhận | 26 STOCK-28, 27 PURCHASE-29, 28 SALES-30, 29 FINANCE-31 | `REPRO-09` |
| `V45-0002` | **P1** | `WEB_ROUTING_SHELL_AND_AUTH_GUARD` | Ba trang nghiệp vụ (/alerts, /inventory, /knowledge) thiếu tệp layout.tsx (AppSectionLayout), làm mất toàn bộ AppShell (Sidebar, Header, Tenant Switcher, Chuông thông báo) và bỏ qua redirect máy chủ khi chưa đăng nhập | 19 ALERTS-36, 22 KNOWLEDGE-51, 26 STOCK-28, 45 OVERVIEW-73 | `BROWSER-J03` |
| `V45-0003` | **P1** | `MOBILE_SHARED_API_CONTRACT` | 5 điểm lệch hợp đồng API /api/v1 trong ứng dụng Mobile (apps/mobile) gây lỗi 404/422 trên Cảnh báo, Phê duyệt quyết định, Trợ lý AI và kẹt bước nhập mã MFA TOTP | 44 MOBILE-54, 19 ALERTS-36, 20 ASSISTANT-35, 25 DECISION-50, 39 IDENTITY-68 | `REPRO-05` |
| `V45-0004` | **P1** | `IDENTITY_ACCESS_CONTROL_CRASH` | Phê duyệt yêu cầu cấp quyền phạm vi chi nhánh (LOCATION_SCOPE) trong IDENTITY-68 gây lỗi máy chủ HTTP 500 và thu hồi quyền không gỡ UserLocationMembership | 39 IDENTITY-68, 05 ORG-45 | `REPRO-03` |
| `V45-0005` | **P1** | `TENANT_SAAS_ENTITLEMENT_ESCALATION` | Tự nâng gói thuê bao qua PATCH /api/v1/tenant/admin/tenants/{id} bỏ qua quyền saas:manage, không tạo bảng kê thanh toán và thiếu kiểm tra assert_tenant_entitlement trên AI Agents / Simulation / CDC | 40 TENANT-69, 41 SAAS-70, 23 AGENT-61, 36 SIMULATION-66, 42 CONNECT-71 | `REPRO-04` |
| `V45-0006` | **P1** | `MULTI_TENANT_ISOLATION_AND_QUOTA` | Cô lập đa tổ chức (TENANT-69) chưa gắn kết đầy đủ sang Lịch tác vụ (JOBS-58), danh sách chia sẻ Dashboard, hạn mức max_locations (ORG-45) và các module dùng chung default_retail | 40 TENANT-69, 09 JOBS-58, 05 ORG-45, 10 LAKE-59, 11 QUALITY-42, 14 DASH-47, 37 AUDIT-67 | `REPRO-07` |
| `V45-0007` | **P1** | `ANOMALY_AND_ALERT_QUALITY_GATES` | Cổng chặn chất lượng dữ liệu của ANOMALY-49 bị fail-open do sai tên thuộc tính (ce.status) và đồng bộ cảnh báo tự động ALERTS-36 cho Chất lượng dữ liệu / Trôi dự báo bị câm do lỗi đối số ngầm | 18 ANOMALY-49, 19 ALERTS-36, 11 QUALITY-42, 17 MODEL-48 | `REPRO-01,REPRO-02` |
| `V45-0008` | **P1** | `BRANCH_SCOPE_ISOLATION_ORG45` | Rò rỉ số liệu toàn chuỗi cho tài khoản giới hạn chi nhánh (SCOPED) trên công cụ AI giám sát dự báo (khi có >=2 chi nhánh) và một số endpoint đọc/ghi của Products, Sales Imports, Lakehouse, Quality, Recommender & Experiments | 05 ORG-45, 06 PRODUCT-57, 07 IMPORT-43, 10 LAKE-59, 11 QUALITY-42, 20 ASSISTANT-35, 33 RECOMMEND-63, 34 CAUSAL-64, 43 LAKE-72 | `REPRO-06` |
| `V45-0009` | **P1** | `AI_LLMOPS_GOVERNANCE_AND_VERIFIER` | Endpoint cũ POST /api/v1/ai/insights (đang gắn trên /decisions và /reports) đi vòng qua toàn bộ quản trị LLMOPS-60 (hạn mức, ngân sách, bộ nhớ đệm, EvidenceLedger) và bộ tiền kiểm verifier.py chặn nhầm câu hỏi Marketing đã triển khai | 20 ASSISTANT-35, 21 LLMOPS-60, 32 MARKETING-62 | `REPRO-06` |
| `V45-0010` | **P1** | `SIMULATION_DECISION_REPLENISHMENT_MATH` | Lỗi tính toán và ghim phiên chụp trong SIMULATION-66 / DECISION-50 / REPLENISH-34: import sai tên module làm tắt phát hiện phiên chụp cũ, nhân đôi tồn dư kho cho trong Monte Carlo đa điểm, bỏ qua window_days trong kỳ nền đề xuất và cho phép vượt trần tồn dư khi chỉnh tay | 36 SIMULATION-66, 25 DECISION-50, 30 REPLENISH-34 | `REPRO-10` |
| `V45-0011` | **P1** | `MARKETING_CAUSAL_PRIVACY_CONSENT` | Lỗi nghiệp vụ khuyến mãi, thống kê nhân quả và đồng thuận dữ liệu khách hàng trong MARKETING-62, CAUSAL-64, CUSTOMER-38 và RECOMMEND-63 | 31 CUSTOMER-38, 32 MARKETING-62, 33 RECOMMEND-63, 34 CAUSAL-64 | `CODE+AUDIT` |
| `V45-0012` | **P1** | `DASHBOARD_FILTER_CONSISTENCY` | Khối Cơ cấu theo danh mục (D08) trên /dashboard bỏ qua bộ lọc chi nhánh (locationId), làm hiển thị tổng toàn chuỗi ngay cả khi người dùng đang lọc một cửa hàng cụ thể | 04 OVERVIEW-56, 05 ORG-45, 45 OVERVIEW-73 | `CODE+AUDIT` |
| `V45-0013` | **P2** | `AUDIT_BACKUP_RESTORE` | Kiểm thử khôi phục cô lập (verify-restore) của AUDIT-67 lỗi HTTP 500 trên gói sao lưu không kèm phân vùng xác thực (include_auth_partition=False) do thiếu 46 cột khóa ngoại auth_users | 37 AUDIT-67 | `REPRO-08` |
| `V45-0014` | **P2** | `AI_AGENT_GOVERNANCE_AND_RAG_ACL` | AGENT-61 thiếu kiểm tra lại quyền truy cập tài liệu trích dẫn khi đọc lại phiên cũ, vẫn tạo đề xuất hành động khi bị chặn sai lệch số học, thiếu enforce_tenant_quota và thiếu 4 công cụ Đợt H trong CUSTOM_BOUNDED_GOAL | 23 AGENT-61, 22 KNOWLEDGE-51, 40 TENANT-69 | `CODE+AUDIT` |
| `V45-0015` | **P2** | `ML_REGISTRY_AND_RESEARCH_METRICS` | Lỗi đường dẫn lặp namespace trong ANOMALY-49, hằng số cứng 0.80 độ phủ thực nghiệm phân tầng DQ và lỗi đọc meta.validation_metrics trong MODEL-48, cùng thứ tự chia cold-start theo doanh thu trong FORECAST-65 | 17 MODEL-48, 18 ANOMALY-49, 35 FORECAST-65 | `REPRO-01` |
| `V45-0016` | **P2** | `IDENTITY_MFA_ABAC_ENFORCEMENT` | Chính sách bắt buộc MFA theo vai trò (require_mfa_for_roles) chưa chặn người dùng chưa kích hoạt MFA lúc đăng nhập, và enforce_abac_access mới chỉ gắn trên 2 router (audit, customers) | 39 IDENTITY-68 | `CODE+AUDIT` |
| `V45-0017` | **P2** | `CROSS_MODULE_RETURNS_AND_STOCK_KPIS` | Phiếu khách trả hàng (FINANCE-31) chưa đối soát ngược về SalesOrder/Gold Parquet phân tích, và công thức tổng tồn sở hữu / hàng đang đi đường chưa đồng nhất giữa các endpoint kho và nhãn thẻ UI | 26 STOCK-28, 28 SALES-30, 29 FINANCE-31, 03 METRIC-41, 13 REPORT-46 | `CODE+AUDIT` |
| `V45-0018` | **P2** | `INGESTION_DRILLDOWN_AND_SCENARIO_RULES` | Thiếu kiểm tra tiền tố công thức (+, -, @) khi nhập CSV/XLSX bán hàng, lỗi lọc drill-down danh mục sang /sales?q=, và chuỗi độ nhạy giá USER_DECLARED_RATIO / khóa capability cũ trong SCENARIO-37 & DECISION-50 | 07 IMPORT-43, 12 ANALYTICS-32, 24 SCENARIO-37, 25 DECISION-50 | `CODE+AUDIT` |
| `V45-0019` | **P2** | `DASHBOARD_TENANT_SWITCH_AND_WIDGET_SYNC` | Chuyển đổi tổ chức (Tenant Switch) trên /dashboard làm khóa cứng ô chọn chi nhánh cho tới khi tải lại trang, để lại dữ liệu cũ ở một số thẻ phụ, và khối D10 / Modal chụp phiên chưa đồng bộ hết bộ lọc hoặc 6 widget mới | 04 OVERVIEW-56, 14 DASH-47, 40 TENANT-69, 45 OVERVIEW-73 | `CODE+AUDIT` |
| `V45-0020` | **P2** | `CATALOG_MARKETING_SAAS_CONTRACT_EDGES` | Một số điểm lệch hợp đồng nhỏ ở PRODUCT-57 (chồng lấn ngày giữa 2 bảng giá cùng cấp, regex mã SKU chứa '/'), MARKETING-62 (PATCH xóa danh sách con khi bỏ trống, thứ tự ưu tiên giá research-facts), SAAS-70 (quyền saas:view/custom_branding) và MOBILE-54 (push test trả HTTP 200 thay vì 503 như tài liệu) | 06 PRODUCT-57, 32 MARKETING-62, 41 SAAS-70, 42 CONNECT-71, 44 MOBILE-54 | `CHAIN-12` |
| `V45-0021` | **P3** | `DEVOPS_SCRIPT_AND_CI_GATES` | Kịch bản scripts/verify-gemini-sdk-offline.py lỗi ModuleNotFoundError ('google') trên .venv chuẩn, và check.ps1 / ci.yml chưa đưa kiểm thử Mobile (apps/mobile) cùng compose.lakehouse-iceberg.yml vào cổng tự động | 01 BASE-40, 38 OPS-39, 43 LAKE-72, 44 MOBILE-54 | `CMD-GEMINI-SDK-OFFLINE` |
| `V45-0022` | **P3** | `TEST_TIMEOUT_FLAKINESS_AND_PACKAGE_TYPE` | Bài kiểm thử tests/ai/test_launcher_env.py đặt ngưỡng subprocess 15s nhạy tải CPU khi chạy gộp toàn bộ 372 pytest, và thiếu 'type': 'module' gây cảnh báo Node trên apps/web & apps/mobile | 20 ASSISTANT-35, 38 OPS-39, 44 MOBILE-54 | `CMD-PYTEST-FULL,CMD-PYTEST-LAUNCHER-ISOLATED` |
| `V45-0023` | **P3** | `BFF_PROXY_HEADERS_AND_UI_POLISH` | Các điểm hoàn thiện nhỏ ở BFF (không chuyển tiếp User-Agent, dư 2 rule GET tĩnh), ml/router.py (sai tên thuộc tính platform_job_worker, ngược dấu signed_bias), định dạng số âm rút gọn formatCompactVnd, ReportsScreen.tsx (total_rows) và thông báo lỗi đăng xuất khi thu gọn Sidebar | 02 OVERVIEW-55, 17 MODEL-48, 35 FORECAST-65, 39 IDENTITY-68, 44 MOBILE-54 | `CODE+AUDIT` |
| `V45-0024` | **P1** | `FRONTEND_INITIAL_MOUNT_SKELETON_HANG` | Tải lần đầu trang /dashboard và /analytics dưới React StrictMode bị kẹt vô hạn ở khung xương xám (Skeleton) cho tới khi người dùng bấm thủ công 'Tải lại' hoặc 'Áp dụng' | 02 OVERVIEW-55, 04 OVERVIEW-56, 12 ANALYTICS-32, 45 OVERVIEW-73 | `BROWSER-J01,BROWSER-J04` |

---

## Chi Tiết Từng Phát Hiện

### `V45-0001` [P0] — Chuyển kho, kiểm kê và phiếu điều chỉnh (STOCK-28) không kết chuyển hoặc điều chỉnh bể giá vốn xác thực (verified_cost_pool_amount), làm sai lệch tài sản tồn kho và mất giá vốn COGS tại cửa hàng nhận
- **Phân nhóm:** `ACCOUNTING_COSTING_INVENTORY_VALUATION`
- **Prompt liên quan:** `26 STOCK-28`, `27 PURCHASE-29`, `28 SALES-30`, `29 FINANCE-31`
- **Tính năng / Khối Dashboard liên quan:** F6-01, F6-02, F6-03, F5-06, F5-07, F5-08 | D18
- **Vị trí mã nguồn xác thực:**
  - `services/api/app/modules/inventory/service.py:1877-1913`
  - `services/api/app/modules/inventory/service.py:2296-2326`
  - `services/api/app/modules/inventory/service.py:2491-2590`
  - `services/api/app/modules/inventory/service.py:2882-2920`
  - `services/api/app/modules/finance/service.py:2458-2501`
  - `services/api/app/modules/sales/operational_service.py:1864-1890`
- **Các bước tái hiện:**
  1. Nhập mua 100 đơn vị tại Kho Trung Tâm với đơn giá 10.000 VND (on_hand=100, verified_costed_quantity=100, verified_cost_pool_amount=1.000.000).
  1. Xuất và nhận điều chuyển 60 đơn vị từ Kho Trung Tâm sang Cửa hàng Quận 1.
  1. Xác nhận bán 10 đơn vị tại Cửa hàng Quận 1, sau đó truy vấn /api/v1/finance/cost-coverage và /api/v1/finance/profitability.
- **Kỳ vọng (Expected):** Kho Trung Tâm còn 40 đơn vị trị giá 400.000 VND; Cửa hàng Quận 1 nhận 60 đơn vị kèm bể giá vốn 600.000 VND (10.000 VND/đv), bán 10 đơn vị ghi nhận COGS = 100.000 VND và lợi nhuận gộp xác thực.
- **Thực tế (Actual):** dispatch_transfer/receive_transfer/stocktake/adjustment chỉ cập nhật on_hand_quantity mà không cập nhật verified_costed_quantity và verified_cost_pool_amount: Kho Trung Tâm còn 40 đơn vị nhưng báo total_inventory_value_vnd = 1.000.000 VND (phóng đại 2,5 lần), còn Cửa hàng Quận 1 có verified_costed_quantity = 0 nên mọi đơn bán bị gắn UNVERIFIED_OPENING_ONLY (COGS = null).
- **Mã ca kiểm thử tái hiện / Bằng chứng:** `REPRO-09` — `evidence/reproducers_runtime.json`, `agents/business_data_oracle_report.md`
- **Định hướng xử lý tại `QA-46B`:** Bổ sung kết chuyển tỷ lệ bể giá vốn xác thực qua trạng thái đang vận chuyển (in_transit_verified_cost_pool) khi dispatch/receive transfer, và điều chỉnh tương ứng verified_costed_quantity + verified_cost_pool_amount khi kiểm kê hao hụt hoặc xuất hủy.

### `V45-0002` [P1] — Ba trang nghiệp vụ (/alerts, /inventory, /knowledge) thiếu tệp layout.tsx (AppSectionLayout), làm mất toàn bộ AppShell (Sidebar, Header, Tenant Switcher, Chuông thông báo) và bỏ qua redirect máy chủ khi chưa đăng nhập
- **Phân nhóm:** `WEB_ROUTING_SHELL_AND_AUTH_GUARD`
- **Prompt liên quan:** `19 ALERTS-36`, `22 KNOWLEDGE-51`, `26 STOCK-28`, `45 OVERVIEW-73`
- **Tính năng / Khối Dashboard liên quan:** F16-01, F22-01, F6-01, F12-01 | D01, D13, D18, D19
- **Vị trí mã nguồn xác thực:**
  - `apps/web/src/app/alerts/page.tsx:1-58`
  - `apps/web/src/app/inventory/page.tsx:1-46`
  - `apps/web/src/app/knowledge/page.tsx:1-28`
  - `apps/web/src/app/dashboard/layout.tsx:1`
- **Các bước tái hiện:**
  1. Đăng nhập trên http://127.0.0.1:3000 rồi điều hướng tới /alerts, /inventory hoặc /knowledge từ thanh bên.
  1. Quan sát cây DOM giao diện (không còn aside/header của AppShell) hoặc mở /knowledge khi chưa đăng nhập.
- **Kỳ vọng (Expected):** Cả 3 thư mục tuyến đều xuất AppSectionLayout trong layout.tsx giống 22 tuyến bảo vệ còn lại để giữ AppShell nhất quán và kiểm tra phiên đăng nhập/đổi mật khẩu bắt buộc phía máy chủ.
- **Thực tế (Actual):** Thiếu layout.tsx ở cả 3 thư mục khiến trang hiển thị trần không có Sidebar/Header/Bộ chuyển tổ chức; /knowledge/page.tsx không gọi getServerAuthState() nên render khung client trước khi bị API trả 401.
- **Mã ca kiểm thử tái hiện / Bằng chứng:** `BROWSER-J03` — `evidence/browser/browser_journeys_summary.json`, `agents/web_mobile_traceability_report.md`
- **Định hướng xử lý tại `QA-46B`:** Tạo layout.tsx xuất AppSectionLayout cho apps/web/src/app/{alerts,inventory,knowledge}/layout.tsx và bổ sung kiểm thử unit kiểm kê mọi tuyến trong nav-items.ts đều có layout bảo vệ.

### `V45-0003` [P1] — 5 điểm lệch hợp đồng API /api/v1 trong ứng dụng Mobile (apps/mobile) gây lỗi 404/422 trên Cảnh báo, Phê duyệt quyết định, Trợ lý AI và kẹt bước nhập mã MFA TOTP
- **Phân nhóm:** `MOBILE_SHARED_API_CONTRACT`
- **Prompt liên quan:** `44 MOBILE-54`, `19 ALERTS-36`, `20 ASSISTANT-35`, `25 DECISION-50`, `39 IDENTITY-68`
- **Tính năng / Khối Dashboard liên quan:** F30-01, F30-02, F30-03, F30-04 | D17
- **Vị trí mã nguồn xác thực:**
  - `apps/mobile/src/api/client.ts:249`
  - `apps/mobile/src/api/client.ts:260`
  - `apps/mobile/src/api/client.ts:281`
  - `apps/mobile/src/api/client.ts:296-297`
  - `apps/mobile/src/api/client.ts:332`
  - `apps/mobile/App.tsx:286`
  - `apps/mobile/src/screens/LoginScreen.tsx:129`
- **Các bước tái hiện:**
  1. Gọi các đường dẫn/payload của apps/mobile/src/api/client.ts trực tiếp tới FastAPI /api/v1: POST /alerts/{id}/read, POST /alerts/{id}/triage, POST /ai/conversations/{id}/turns, POST /decisions/proposals/{id}/approve với decision_note.
  1. Đăng nhập tài khoản bật MFA trên Mobile: FastAPI trả MfaLoginChallengeResponse không có trường message khiến mfaChallengeMessage là undefined.
- **Kỳ vọng (Expected):** Mobile gọi đúng /alerts/events/{id}/read, /alerts/events/{id}/triage, /ai/conversations/{id}/messages, gửi decision_reason cho approve/reject và mở khung nhập mã MFA dựa trên mfa_required === true.
- **Thực tế (Actual):** 3 đường dẫn trả 404 Not Found, approve/reject trả 422 extra_forbidden (decision_note/rejection_reason), và màn hình MFA không hiển thị ô nhập mã TOTP (bị che khuất trong unit test do mock fetchImpl).
- **Mã ca kiểm thử tái hiện / Bằng chứng:** `REPRO-05` — `evidence/reproducers_runtime.json`, `agents/web_mobile_traceability_report.md`
- **Định hướng xử lý tại `QA-46B`:** Đồng bộ đường dẫn và schema trong apps/mobile/src/api/client.ts + App.tsx/LoginScreen.tsx khớp OpenAPI /api/v1 và thêm contract test đối chiếu trực tiếp schema OpenAPI của FastAPI.

### `V45-0004` [P1] — Phê duyệt yêu cầu cấp quyền phạm vi chi nhánh (LOCATION_SCOPE) trong IDENTITY-68 gây lỗi máy chủ HTTP 500 và thu hồi quyền không gỡ UserLocationMembership
- **Phân nhóm:** `IDENTITY_ACCESS_CONTROL_CRASH`
- **Prompt liên quan:** `39 IDENTITY-68`, `05 ORG-45`
- **Tính năng / Khối Dashboard liên quan:** F2-05, F2-09, F3-05 | N/A
- **Vị trí mã nguồn xác thực:**
  - `services/api/app/modules/identity/service.py:1327-1334`
  - `services/api/app/modules/identity/service.py:1216-1231`
  - `services/api/app/modules/identity/service.py:1399-1402`
  - `services/api/app/modules/organization/models.py:273-304`
- **Các bước tái hiện:**
  1. Người dùng SCOPED gửi POST /api/v1/identity/access-requests với request_type='LOCATION_SCOPE' và requested_location_public_ids.
  1. Admin gọi POST /api/v1/identity/access-requests/{id}/decide với decision='APPROVED'.
- **Kỳ vọng (Expected):** HTTP 200 tạo/kích hoạt bản ghi UserLocationMembership hợp lệ và gỡ/vô hiệu hóa khi gọi /revoke hoặc khi quá hạn expires_at.
- **Thực tế (Actual):** decide_access_request khởi tạo UserLocationMembership với tham số không tồn tại assigned_by_user_id (cột đúng là granted_by_user_id) và thiếu source_namespace NOT NULL, ném TypeError -> HTTP 500; hàm revoke_access_request không thu hồi các chi nhánh đã cấp và expires_at chưa được kiểm tra tự động.
- **Mã ca kiểm thử tái hiện / Bằng chứng:** `REPRO-03` — `evidence/reproducers_runtime.json`, `agents/backend_security_qa_report.md`
- **Định hướng xử lý tại `QA-46B`:** Truyền đúng source_namespace + granted_by_user_id (kèm kích hoạt lại nếu đã có dòng ẩn), vô hiệu hóa membership khi revoke và kiểm tra expires_at trong luồng xác thực quyền.

### `V45-0005` [P1] — Tự nâng gói thuê bao qua PATCH /api/v1/tenant/admin/tenants/{id} bỏ qua quyền saas:manage, không tạo bảng kê thanh toán và thiếu kiểm tra assert_tenant_entitlement trên AI Agents / Simulation / CDC
- **Phân nhóm:** `TENANT_SAAS_ENTITLEMENT_ESCALATION`
- **Prompt liên quan:** `40 TENANT-69`, `41 SAAS-70`, `23 AGENT-61`, `36 SIMULATION-66`, `42 CONNECT-71`
- **Tính năng / Khối Dashboard liên quan:** F29-01, F29-02, F29-03, F29-04 | D01
- **Vị trí mã nguồn xác thực:**
  - `services/api/app/modules/tenant/service.py:813-820`
  - `services/api/app/modules/tenant/saas_service.py:419-449`
  - `services/api/app/modules/tenant/saas_service.py:1165-1212`
- **Các bước tái hiện:**
  1. Tạo tổ chức gói FREE do tài khoản manager làm TENANT_OWNER (không có quyền saas:manage): gọi PUT /api/v1/saas/subscription trả 403.
  1. Gọi PATCH /api/v1/tenant/admin/tenants/{tenant_id} với {'tier': 'ENTERPRISE'} -> trả 200 và nâng trực tiếp gói thuê bao lên ENTERPRISE.
- **Kỳ vọng (Expected):** Mọi thay đổi gói thuê bao phải đi qua dịch vụ SaaS có kiểm quyền saas:manage, đặt lại live_billing_verified=False, đồng bộ hạn mức và áp assert_tenant_entitlement đồng nhất trên các phân hệ cao cấp.
- **Thực tế (Actual):** update_tenant ghi đè trực tiếp sub.plan_id sang ENTERPRISE mà không cần saas:manage hay hóa đơn; đồng thời các router /ai/agents/*, /simulation/* và /sources/* (CDC) chưa gọi assert_tenant_entitlement.
- **Mã ca kiểm thử tái hiện / Bằng chứng:** `REPRO-04` — `evidence/reproducers_runtime.json`, `agents/backend_security_qa_report.md`
- **Định hướng xử lý tại `QA-46B`:** Loại bỏ tự đổi tier trong PATCH /tenant/admin/tenants/{id} (hoặc bắt buộc saas:manage và ủy quyền sang update_tenant_subscription) và gắn assert_tenant_entitlement vào các endpoint được khai báo trong bảng quyền lợi gói.

### `V45-0006` [P1] — Cô lập đa tổ chức (TENANT-69) chưa gắn kết đầy đủ sang Lịch tác vụ (JOBS-58), danh sách chia sẻ Dashboard, hạn mức max_locations (ORG-45) và các module dùng chung default_retail
- **Phân nhóm:** `MULTI_TENANT_ISOLATION_AND_QUOTA`
- **Prompt liên quan:** `40 TENANT-69`, `09 JOBS-58`, `05 ORG-45`, `10 LAKE-59`, `11 QUALITY-42`, `14 DASH-47`, `37 AUDIT-67`
- **Tính năng / Khối Dashboard liên quan:** F29-01, F29-02, F28-01, F12-06, F3-01 | D15, D17
- **Vị trí mã nguồn xác thực:**
  - `services/api/app/modules/jobs/service.py:134-147,411-560,1135-1338`
  - `services/api/app/modules/jobs/worker.py:186-206,238-298`
  - `services/api/app/modules/analytics/dashboard_service.py:1022-1039`
  - `services/api/app/modules/organization/service.py:420-456,832`
  - `services/api/app/modules/tenant/schemas.py:131`
- **Các bước tái hiện:**
  1. Tạo DataSource ở Tenant A và chuyển sang tài khoản manager thuộc Tenant B.
  1. Từ Tenant B gọi GET /api/v1/dashboard/workspace (thấy toàn bộ user của Tenant A trong shareable_users) và gọi POST /api/v1/jobs/schedules trỏ tới source_id của Tenant A (thành công 201 và lộ tên nguồn của Tenant A).
- **Kỳ vọng (Expected):** Mọi tài nguyên và danh bạ người dùng trong ngữ cảnh Tenant B chỉ hiển thị thành viên/tài nguyên thuộc Tenant B; tạo chi nhánh phải kiểm tra hạn mức max_locations.
- **Thực tế (Actual):** JobSchedule/SalesImportJob chưa gắn TenantResourceBinding; dashboard shareable_users và org/audit user lists truy vấn AuthUser toàn cục; create_org_location chưa gọi enforce_tenant_quota/bind_resource_to_tenant; các module phân tích dùng chung source_namespace mặc định khi tạo tenant mới không tách namespace riêng.
- **Mã ca kiểm thử tái hiện / Bằng chứng:** `REPRO-07` — `evidence/reproducers_runtime.json`, `agents/backend_security_qa_report.md`
- **Định hướng xử lý tại `QA-46B`:** Gắn TenantResourceBinding cho JobSchedule/Location, lọc danh sách người dùng theo TenantMembership của tenant hiện hành, và sinh/ràng buộc source_namespace riêng hoặc bộ lọc tenant cho từng tổ chức mới.

### `V45-0007` [P1] — Cổng chặn chất lượng dữ liệu của ANOMALY-49 bị fail-open do sai tên thuộc tính (ce.status) và đồng bộ cảnh báo tự động ALERTS-36 cho Chất lượng dữ liệu / Trôi dự báo bị câm do lỗi đối số ngầm
- **Phân nhóm:** `ANOMALY_AND_ALERT_QUALITY_GATES`
- **Prompt liên quan:** `18 ANOMALY-49`, `19 ALERTS-36`, `11 QUALITY-42`, `17 MODEL-48`
- **Tính năng / Khối Dashboard liên quan:** F18-01, F18-04, F16-01, F16-02 | D11, D13
- **Vị trí mã nguồn xác thực:**
  - `services/api/app/modules/anomalies/service.py:174-185`
  - `services/api/app/modules/alerts/service.py:827,847,856`
  - `services/api/app/modules/alerts/service.py:967,985,993`
- **Các bước tái hiện:**
  1. Tạo lô nhập lỗi publish (FAILED_PUBLISH) và hợp đồng dữ liệu bị vi phạm trên daily_revenue.
  1. Gọi POST /api/v1/anomalies/runs và POST /api/v1/alerts/sync.
- **Kỳ vọng (Expected):** ANOMALY-49 chặn phát hiện bất thường kinh doanh khi pipeline đang lỗi/vi phạm hợp đồng (pipeline_gate_blocked=True); ALERTS-36 sinh sự kiện cảnh báo chất lượng dữ liệu và trôi mô hình tương ứng.
- **Thực tế (Actual):** anomalies/service.py:179 đọc ce.status (schema thực tế là compliance_status) gây AttributeError bị except nuốt và đặt lại has_halted_batch=False; alerts/service.py:827 truyền thừa current_user=sys_user vào get_quality_overview gây TypeError bị except nuốt, còn dòng 967 kiểm tra mã trạng thái không tồn tại ('DRIFT_DETECTED'/'SOURCE_OUTDATED').
- **Mã ca kiểm thử tái hiện / Bằng chứng:** `REPRO-01,REPRO-02` — `evidence/reproducers_runtime.json`, `agents/ml_ai_qa_report.md`
- **Định hướng xử lý tại `QA-46B`:** Sửa ce.status -> ce.compliance_status (tách riêng khối try không reset has_halted_batch), bỏ đối số thừa current_user khi gọi get_quality_overview và khớp đúng enum MonitoringHealthStatus ('DEGRADED_DRIFT', 'STALE_SOURCE_CHANGED').

### `V45-0008` [P1] — Rò rỉ số liệu toàn chuỗi cho tài khoản giới hạn chi nhánh (SCOPED) trên công cụ AI giám sát dự báo (khi có >=2 chi nhánh) và một số endpoint đọc/ghi của Products, Sales Imports, Lakehouse, Quality, Recommender & Experiments
- **Phân nhóm:** `BRANCH_SCOPE_ISOLATION_ORG45`
- **Prompt liên quan:** `05 ORG-45`, `06 PRODUCT-57`, `07 IMPORT-43`, `10 LAKE-59`, `11 QUALITY-42`, `20 ASSISTANT-35`, `33 RECOMMEND-63`, `34 CAUSAL-64`, `43 LAKE-72`
- **Tính năng / Khối Dashboard liên quan:** F3-05, F4-01, F5-01, F9-03, F21-02, F23-04, F24-03 | D05, D11, D12
- **Vị trí mã nguồn xác thực:**
  - `services/api/app/ai/tools.py:421-430,1906,1927`
  - `services/api/app/modules/products/router.py:175-198,302-320,721-736`
  - `services/api/app/modules/sales/router.py:276-294,475-546`
  - `services/api/app/modules/analytics/router.py:87-114`
  - `services/api/app/modules/analytics/lakehouse_router.py:41-73`
  - `services/api/app/modules/lakehouse/service.py:886,1410-1497,1612-1626`
  - `services/api/app/modules/organization/service.py:420-456,698-818`
  - `services/api/app/modules/experiments/service.py:1803-1855`
  - `services/api/app/modules/product_recommender/service.py:1552-1564,2532-2643`
- **Các bước tái hiện:**
  1. Đăng nhập tài khoản SCOPED được gán 2 chi nhánh (CN-Q1, CN-Q7) nhưng không có quyền xem CN-TD; gọi công cụ AI get_forecast_and_anomaly_summary không truyền location_id -> công cụ rơi về scope 'overall' toàn chuỗi.
  1. Gọi GET /api/v1/products, /api/v1/sales/imports, /api/v1/lakehouse/gold/daily-revenue hoặc /api/v1/dashboard/summary bằng tài khoản SCOPED.
- **Kỳ vọng (Expected):** Tài khoản SCOPED chỉ nhận tổng hợp trong tập allowed_location_ids và không thể tạo chi nhánh mới hoặc sửa quy tắc gợi ý cấp toàn chuỗi.
- **Thực tế (Actual):** Khi SCOPED có >=2 chi nhánh, _resolve_effective_location_id trả None khiến công cụ giám sát dự báo đọc 'overall'; một số endpoint danh mục/lô nhập/lakehouse legacy chưa áp bộ lọc UserLocationScope.
- **Mã ca kiểm thử tái hiện / Bằng chứng:** `REPRO-06` — `evidence/reproducers_runtime.json`, `agents/ml_ai_qa_report.md`, `agents/backend_security_qa_report.md`, `agents/business_data_oracle_report.md`
- **Định hướng xử lý tại `QA-46B`:** Bắt buộc lọc theo tập allowed_location_ids (hoặc yêu cầu chọn 1 chi nhánh hợp lệ thay vì rơi về overall) trên toàn bộ công cụ AI và các endpoint danh mục, lô nhập, lakehouse, recommender và experiments.

### `V45-0009` [P1] — Endpoint cũ POST /api/v1/ai/insights (đang gắn trên /decisions và /reports) đi vòng qua toàn bộ quản trị LLMOPS-60 (hạn mức, ngân sách, bộ nhớ đệm, EvidenceLedger) và bộ tiền kiểm verifier.py chặn nhầm câu hỏi Marketing đã triển khai
- **Phân nhóm:** `AI_LLMOPS_GOVERNANCE_AND_VERIFIER`
- **Prompt liên quan:** `20 ASSISTANT-35`, `21 LLMOPS-60`, `32 MARKETING-62`
- **Tính năng / Khối Dashboard liên quan:** F21-01, F21-04, F21-06, F27-05, F27-06 | D19
- **Vị trí mã nguồn xác thực:**
  - `services/api/app/ai/router.py:567`
  - `services/api/app/ai/service.py:51-122`
  - `services/api/app/ai/verifier.py:32-55`
  - `apps/web/src/components/decisions/decisions-view.tsx:761`
  - `apps/web/src/components/reports/reports-view.tsx:664`
- **Các bước tái hiện:**
  1. Gọi evaluate_pre_generation_abstain('Phân tích hiệu quả chiến dịch marketing hiện tại?') -> bị chặn DOMAIN_NOT_AVAILABLE dù công cụ query_marketing_campaigns_overview đã đăng ký.
  1. Gọi POST /api/v1/ai/insights từ trang /decisions hoặc /reports và kiểm tra bảng ai_usage_events / hạn mức ngày.
- **Kỳ vọng (Expected):** Mọi lượt gọi sinh văn bản AI đều được ghi nhận token/chi phí, áp hạn mức LLMOPS-60 và đối chiếu số học; các câu hỏi về chiến dịch khuyến mãi/lợi nhuận gộp/đơn mua hàng đã có công cụ phải được phép truy vấn.
- **Thực tế (Actual):** POST /api/v1/ai/insights gọi thẳng provider không ghi AiUsageEvent hay kiểm tra EvidenceLedger; _UNAVAILABLE_DOMAIN_PATTERNS trong verifier.py vẫn giữ danh sách từ khóa cấm từ giai đoạn trước Đợt G/H.
- **Mã ca kiểm thử tái hiện / Bằng chứng:** `REPRO-06` — `evidence/reproducers_runtime.json`, `agents/ml_ai_qa_report.md`
- **Định hướng xử lý tại `QA-46B`:** Đưa POST /api/v1/ai/insights qua cổng quota/telemetry/verifier chung của LLMOPS-60 và cập nhật _UNAVAILABLE_DOMAIN_PATTERNS khớp đúng 11 công cụ hiện có.

### `V45-0010` [P1] — Lỗi tính toán và ghim phiên chụp trong SIMULATION-66 / DECISION-50 / REPLENISH-34: import sai tên module làm tắt phát hiện phiên chụp cũ, nhân đôi tồn dư kho cho trong Monte Carlo đa điểm, bỏ qua window_days trong kỳ nền đề xuất và cho phép vượt trần tồn dư khi chỉnh tay
- **Phân nhóm:** `SIMULATION_DECISION_REPLENISHMENT_MATH`
- **Prompt liên quan:** `36 SIMULATION-66`, `25 DECISION-50`, `30 REPLENISH-34`
- **Tính năng / Khối Dashboard liên quan:** F20-03, F20-04, F19-01, F19-03, F6-07 | D10, D20
- **Vị trí mã nguồn xác thực:**
  - `services/api/app/modules/simulation/service.py:152-163,1897-2059`
  - `services/api/app/modules/simulation/engine.py:1112-1114,1818`
  - `services/api/app/modules/recommendations/decision_service.py:374-383,485-512`
  - `services/api/app/modules/replenishment/service.py:2925-2940,2984-3007`
- **Các bước tái hiện:**
  1. Gọi _resolve_active_gold_snapshot_id(settings, ns) khi đã có published_gold_manifest.json -> hàm luôn trả None vì import nhầm 'app.data_pipeline.metadata' không tồn tại.
  1. Tạo đề xuất quyết định với window_days=7 trên tập dữ liệu 100 ngày -> baseline_revenue_vnd cộng toàn bộ 100 ngày thay vì 7 ngày cuối.
- **Kỳ vọng (Expected):** _resolve_active_gold_snapshot_id đọc đúng app.data_pipeline.gold_manifest; Monte Carlo trừ tồn xuất điều chuyển tại kho cho; kỳ nền DecisionProposal lọc đúng window_days; chỉnh tay kế hoạch bổ sung kiểm tra tổng điều chuyển theo từng (kho cho, sản phẩm).
- **Thực tế (Actual):** is_snapshot_stale luôn False trên chi tiết nghiên cứu mô phỏng; kho cho vẫn giữ 100% tồn khi mô phỏng bán hàng; baseline_revenue_vnd lấy lũy kế toàn lịch sử; adjust_replenishment_plan chỉ kiểm tra tồn dư từng dòng đơn lẻ.
- **Mã ca kiểm thử tái hiện / Bằng chứng:** `REPRO-10` — `evidence/reproducers_runtime.json`, `agents/business_data_oracle_report.md`
- **Định hướng xử lý tại `QA-46B`:** Sửa import sang app.data_pipeline.gold_manifest + chặn propose-decision khi snapshot cũ; trừ lượng xuất điều chuyển khỏi kho cho trong _evaluate_policy_trials; truyền start_date/end_date theo window_days khi dựng DecisionEvidenceBundle; gom nhóm tổng điều chuyển theo (donor_location_id, product_id) khi adjust.

### `V45-0011` [P1] — Lỗi nghiệp vụ khuyến mãi, thống kê nhân quả và đồng thuận dữ liệu khách hàng trong MARKETING-62, CAUSAL-64, CUSTOMER-38 và RECOMMEND-63
- **Phân nhóm:** `MARKETING_CAUSAL_PRIVACY_CONSENT`
- **Prompt liên quan:** `31 CUSTOMER-38`, `32 MARKETING-62`, `33 RECOMMEND-63`, `34 CAUSAL-64`
- **Tính năng / Khối Dashboard liên quan:** F7-05, F15-02, F15-04, F23-02, F24-02, F24-04 | D20
- **Vị trí mã nguồn xác thực:**
  - `services/api/app/modules/marketing/service.py:785-915,1013-1028,1492-1505`
  - `services/api/app/modules/experiments/service.py:1751-1799,1997-2050,2236-2277,2505-2512`
  - `services/api/app/modules/customers/router.py:139-170,221-238`
  - `services/api/app/modules/customers/service.py:2090-2125,2195-2200`
  - `services/api/app/modules/product_recommender/service.py:847-853,1470,2242`
- **Các bước tái hiện:**
  1. Tạo chiến dịch giới hạn theo sản phẩm/phân khúc AT_RISK: preview không bao giờ khớp AT_RISK, còn xác nhận đơn POS gắn mã chiến dịch bỏ qua kiểm tra sản phẩm/phân khúc/trần giảm giá.
  1. Tắt mask_pii_by_default=False trong chính sách riêng tư rồi mở danh sách/chi tiết khách hàng với reveal_pii=false: PII hiển thị rõ không qua ABAC/nhật ký PII_REVEALED trong khi huy hiệu UI vẫn báo 'Đang che giấu bảo vệ'.
- **Kỳ vọng (Expected):** POS và preview dùng chung bộ kiểm tra điều kiện & phân khúc RFM thực, EXCLUSIVE_NO_STACK tôn trọng thứ tự ưu tiên; DID_PANEL_CLUSTER tính sai số chuẩn cụm theo cửa hàng + hiệu ứng cố định và căn thẳng biến đồng hành CUPED; mở khóa PII luôn qua ABAC + ghi kiểm toán, cá nhân hóa chỉ chạy khi consent_status == 'ANALYTICS_OPT_IN'.
- **Thực tế (Actual):** Ghi nhận chiến dịch ở POS bỏ qua kiểm tra phạm vi mục tiêu/trần; DiD tính phương sai 4 ô độc lập không cụm và lệch chỉ số mảng CUPED khi có giá trị null; mask_pii_by_default=False lộ PII hàng loạt không ghi audit và coi UNKNOWN_LEGACY như đã đồng thuận.
- **Mã ca kiểm thử tái hiện / Bằng chứng:** `CODE_AUDIT` — `agents/business_data_oracle_report.md`
- **Định hướng xử lý tại `QA-46B`:** Dùng chung hàm kiểm tra điều kiện chiến dịch giữa preview và POS confirm; cập nhật bộ ước lượng DiD có hiệu ứng cố định + SE cụm và lọc cặp (Y_i, X_i) đồng bộ trong CUPED; bắt buộc ABAC + audit mỗi khi trả PII rõ và yêu cầu ANALYTICS_OPT_IN tường minh.

### `V45-0012` [P1] — Khối Cơ cấu theo danh mục (D08) trên /dashboard bỏ qua bộ lọc chi nhánh (locationId), làm hiển thị tổng toàn chuỗi ngay cả khi người dùng đang lọc một cửa hàng cụ thể
- **Phân nhóm:** `DASHBOARD_FILTER_CONSISTENCY`
- **Prompt liên quan:** `04 OVERVIEW-56`, `05 ORG-45`, `45 OVERVIEW-73`
- **Tính năng / Khối Dashboard liên quan:** F12-02, F12-04 | D02, D08
- **Vị trí mã nguồn xác thực:**
  - `apps/web/src/components/dashboard/dashboard-view.tsx:3096-3113`
- **Các bước tái hiện:**
  1. Trên /dashboard, chọn một chi nhánh cụ thể trong bộ lọc Địa điểm (locationId) khi có ánh xạ kênh-chi nhánh.
  1. So sánh tổng doanh thu trong thẻ Cơ cấu theo danh mục (D08) với thẻ KPI Tổng doanh thu (D04).
- **Kỳ vọng (Expected):** D08 tính tỷ trọng danh mục trên cùng tập dữ liệu đã lọc theo locationId khớp với D04/D06/D07.
- **Thực tế (Actual):** Điều kiện nhánh rút gọn tại dòng 3096 thiếu !appliedFilters.locationId nên lấy analytics.revenue_by_category của toàn hệ thống thay vì kết quả đã lọc theo chi nhánh.
- **Mã ca kiểm thử tái hiện / Bằng chứng:** `CODE_AUDIT` — `agents/web_mobile_traceability_report.md`
- **Định hướng xử lý tại `QA-46B`:** Thêm điều kiện !appliedFilters.locationId (hoặc truyền location_id xuống endpoint tổng hợp danh mục) để D08 luôn đồng bộ bộ lọc với D04.

### `V45-0013` [P2] — Kiểm thử khôi phục cô lập (verify-restore) của AUDIT-67 lỗi HTTP 500 trên gói sao lưu không kèm phân vùng xác thực (include_auth_partition=False) do thiếu 46 cột khóa ngoại auth_users
- **Phân nhóm:** `AUDIT_BACKUP_RESTORE`
- **Prompt liên quan:** `37 AUDIT-67`
- **Tính năng / Khối Dashboard liên quan:** F26-05, F26-06 | D17
- **Vị trí mã nguồn xác thực:**
  - `services/api/app/modules/audit/backup.py:562-613`
- **Các bước tái hiện:**
  1. Tạo đề xuất quyết định bởi một người dùng riêng (cột proposer_user_id), tạo bản sao lưu với include_auth_partition=False, sau đó gọi POST /api/v1/audit/backups/{id}/verify-restore.
- **Kỳ vọng (Expected):** verify-restore tự động dò mọi cột ForeignKey('auth_users.id') từ Base.metadata để tạo dòng stub không hoạt động và khôi phục thành công HTTP 200.
- **Thực tế (Actual):** backup.py chỉ quét 12 tên cột cố định, bỏ sót 46 cột FK (như proposer_user_id, received_by_user_id, requested_by_user_id), dẫn tới lỗi ForeignKeyViolation -> HTTP 500 (schema tạm audit_restore_* vẫn được dọn sạch an toàn).
- **Mã ca kiểm thử tái hiện / Bằng chứng:** `REPRO-08` — `evidence/reproducers_runtime.json`, `agents/backend_security_qa_report.md`
- **Định hướng xử lý tại `QA-46B`:** Duyệt tự động tất cả cột có ForeignKey trỏ tới auth_users.id trong Base.metadata.sorted_tables thay vì danh sách tên cột cứng.

### `V45-0014` [P2] — AGENT-61 thiếu kiểm tra lại quyền truy cập tài liệu trích dẫn khi đọc lại phiên cũ, vẫn tạo đề xuất hành động khi bị chặn sai lệch số học, thiếu enforce_tenant_quota và thiếu 4 công cụ Đợt H trong CUSTOM_BOUNDED_GOAL
- **Phân nhóm:** `AI_AGENT_GOVERNANCE_AND_RAG_ACL`
- **Prompt liên quan:** `23 AGENT-61`, `22 KNOWLEDGE-51`, `40 TENANT-69`
- **Tính năng / Khối Dashboard liên quan:** F21-08, F21-09, F22-04 | D19
- **Vị trí mã nguồn xác thực:**
  - `services/api/app/ai/agent_service.py:523-531,840,1703,1897`
- **Các bước tái hiện:**
  1. Chạy quy trình Agent trích dẫn tài liệu nội bộ, sau đó thu hồi quyền/xóa tài liệu rồi đọc lại chi tiết lượt chạy Agent đã lưu.
  1. Chạy quy trình Agent khi đầu ra tổng hợp bị gắn NUMERIC_MISMATCH_BLOCKED nhưng cờ propose_operational_task=True.
- **Kỳ vọng (Expected):** Đọc lại lượt chạy phải lọc lại trích dẫn qua recheck_document_citations_access_in_tx; không sinh đề xuất hành động khi câu trả lời bị chặn sai số; áp hạn mức AI của tenant và ánh xạ đủ 11 công cụ đọc.
- **Thực tế (Actual):** agent_service.py trả nguyên JSON trích dẫn đã lưu, vẫn tạo đề xuất PENDING_APPROVAL khi bị chặn sai số học, chưa gọi enforce_tenant_quota và thiếu 4 công cụ mới trong role_map của CUSTOM_BOUNDED_GOAL.
- **Mã ca kiểm thử tái hiện / Bằng chứng:** `CODE_AUDIT` — `agents/ml_ai_qa_report.md`
- **Định hướng xử lý tại `QA-46B`:** Gọi recheck_document_citations_access_in_tx khi tải lịch sử Agent run, chặn tạo action proposal nếu trạng thái xác thực khác VERIFIED, bổ sung enforce_tenant_quota và cập nhật role_map đủ 11 công cụ.

### `V45-0015` [P2] — Lỗi đường dẫn lặp namespace trong ANOMALY-49, hằng số cứng 0.80 độ phủ thực nghiệm phân tầng DQ và lỗi đọc meta.validation_metrics trong MODEL-48, cùng thứ tự chia cold-start theo doanh thu trong FORECAST-65
- **Phân nhóm:** `ML_REGISTRY_AND_RESEARCH_METRICS`
- **Prompt liên quan:** `17 MODEL-48`, `18 ANOMALY-49`, `35 FORECAST-65`
- **Tính năng / Khối Dashboard liên quan:** F17-07, F17-11, F18-02, F27-02 | D05, D12, D13
- **Vị trí mã nguồn xác thực:**
  - `services/api/app/modules/anomalies/service.py:102-106`
  - `services/api/app/ml/registry_service.py:701,2096`
  - `services/api/app/ml/research_service.py:1971-2002`
- **Các bước tái hiện:**
  1. Chạy POST /api/v1/anomalies/runs và kiểm tra cây thư mục data/models/<ns>/<ns>/anomalies/runs.
  1. Đọc báo cáo phân tầng DQ trong /api/v1/forecast/registry/workspace và kiểm tra legacy_root_model.
- **Kỳ vọng (Expected):** Artifact bất thường lưu đúng data/models/<ns>/anomalies/runs; median_empirical_coverage tính từ dữ liệu thực nghiệm từng tầng; legacy_root_model đọc đúng chỉ số validation; cold-start tách mặt hàng trưởng thành/mới theo ngày mở bán.
- **Thực tế (Actual):** Đường dẫn lặp hai lần source_namespace; median_empirical_coverage gán cứng 0.80; meta.validation_metrics ném AttributeError làm legacy_root_model luôn None; cold-start duyệt theo thứ tự doanh thu toàn kỳ.
- **Mã ca kiểm thử tái hiện / Bằng chứng:** `REPRO-01` — `evidence/reproducers_runtime.json`, `agents/ml_ai_qa_report.md`
- **Định hướng xử lý tại `QA-46B`:** Bỏ ghép lặp source_namespace trong anomalies/service.py, tính đúng phân vị độ phủ thực tế trong registry_service.py, sửa khóa đọc metadata của mô hình gốc và sắp xếp mặt hàng cold-start theo first_active_date.

### `V45-0016` [P2] — Chính sách bắt buộc MFA theo vai trò (require_mfa_for_roles) chưa chặn người dùng chưa kích hoạt MFA lúc đăng nhập, và enforce_abac_access mới chỉ gắn trên 2 router (audit, customers)
- **Phân nhóm:** `IDENTITY_MFA_ABAC_ENFORCEMENT`
- **Prompt liên quan:** `39 IDENTITY-68`
- **Tính năng / Khối Dashboard liên quan:** F2-05, F2-07, F2-08 | N/A
- **Vị trí mã nguồn xác thực:**
  - `services/api/app/modules/identity/service.py:331-374,1594`
  - `services/api/app/modules/identity/abac.py:158-233`
  - `services/api/app/modules/auth/service.py:293-319`
  - `services/api/app/modules/identity/oidc_service.py:461-480`
- **Các bước tái hiện:**
  1. Bật require_mfa_for_roles=['admin','manager'] trong /api/v1/identity/admin/policy rồi đăng nhập bằng tài khoản manager chưa đăng ký TOTP MFA.
  1. Tạo quy tắc ABAC DENY cho miền ANALYTICS hoặc FINANCE rồi gọi GET /api/v1/analytics/overview hoặc /api/v1/finance/profitability.
- **Kỳ vọng (Expected):** Tài khoản thuộc vai trò bắt buộc MFA chưa kích hoạt MFA phải bị yêu cầu thiết lập MFA trước khi truy cập nghiệp vụ; quy tắc ABAC DENY có hiệu lực thực thi trên toàn bộ các miền đã khai báo.
- **Thực tế (Actual):** Người dùng chưa bật MFA vẫn nhận phiên đăng nhập đầy đủ; quy tắc ABAC DENY cho ANALYTICS/FINANCE/REPORTS/OPS chỉ báo chặn trong công cụ mô phỏng /abac/evaluate nhưng chưa chặn trên các router tương ứng; đổi mật khẩu làm rơi cờ mfa_verified của phiên mới.
- **Mã ca kiểm thử tái hiện / Bằng chứng:** `CODE_AUDIT` — `agents/backend_security_qa_report.md`
- **Định hướng xử lý tại `QA-46B`:** Kiểm tra require_mfa_for_roles trong luồng đăng nhập/dependency xác thực, gắn dependency enforce_abac_access vào các router miền tương ứng, bảo toàn IdentitySessionMetadata khi đổi mật khẩu và giới hạn HS256 OIDC chỉ cho môi trường test transport.

### `V45-0017` [P2] — Phiếu khách trả hàng (FINANCE-31) chưa đối soát ngược về SalesOrder/Gold Parquet phân tích, và công thức tổng tồn sở hữu / hàng đang đi đường chưa đồng nhất giữa các endpoint kho và nhãn thẻ UI
- **Phân nhóm:** `CROSS_MODULE_RETURNS_AND_STOCK_KPIS`
- **Prompt liên quan:** `26 STOCK-28`, `28 SALES-30`, `29 FINANCE-31`, `03 METRIC-41`, `13 REPORT-46`
- **Tính năng / Khối Dashboard liên quan:** F5-06, F6-02, F11-01, F14-01 | D04, D18
- **Vị trí mã nguồn xác thực:**
  - `services/api/app/modules/finance/service.py:949-1264`
  - `services/api/app/modules/inventory/service.py:1078,1135,1239,3173`
  - `apps/web/src/components/inventory/inventory-view.tsx:336-358`
- **Các bước tái hiện:**
  1. Xuất bản đơn bán vận hành sang Gold rồi lập phiếu khách trả hàng 100%: báo cáo lợi nhuận trên /finance đã trừ hoàn trả nhưng doanh thu gộp trên Gold (/metrics/query, /reports) giữ nguyên doanh thu trước trả hàng.
  1. Xuất chuyển kho 20 đơn vị từ Kho A sang Kho B rồi xem 3 thẻ KPI đầu trang /inventory theo từng kho.
- **Kỳ vọng (Expected):** Định nghĩa doanh thu gộp vs doanh thu thuần sau hoàn trả được hiển thị/đối soát rõ ràng; công thức tồn sở hữu = tồn tại quầy + hàng đang vận chuyển thống nhất một chiều giữa workspace, reconcile, overview-summary và chú thích UI.
- **Thực tế (Actual):** workspace tính owned = on_hand + outbound_in_transit trong khi reconcile tính on_hand + inbound_in_transit, còn thẻ số 2 trên InventoryView hiển thị inbound_in_transit khiến phép cộng trên giao diện lệch tại kho xuất/nhận.
- **Mã ca kiểm thử tái hiện / Bằng chứng:** `CODE_AUDIT` — `agents/business_data_oracle_report.md`
- **Định hướng xử lý tại `QA-46B`:** Chuẩn hóa một quy ước sở hữu hàng đang đi đường duy nhất trên tất cả endpoint kho & thẻ UI, và bổ sung chỉ số net_revenue_after_returns hoặc dòng điều chỉnh hoàn trả vào tầng phân tích.

### `V45-0018` [P2] — Thiếu kiểm tra tiền tố công thức (+, -, @) khi nhập CSV/XLSX bán hàng, lỗi lọc drill-down danh mục sang /sales?q=, và chuỗi độ nhạy giá USER_DECLARED_RATIO / khóa capability cũ trong SCENARIO-37 & DECISION-50
- **Phân nhóm:** `INGESTION_DRILLDOWN_AND_SCENARIO_RULES`
- **Prompt liên quan:** `07 IMPORT-43`, `12 ANALYTICS-32`, `24 SCENARIO-37`, `25 DECISION-50`
- **Tính năng / Khối Dashboard liên quan:** F8-02, F13-04, F20-01, F19-04 | D07, D08, D20
- **Vị trí mã nguồn xác thực:**
  - `services/api/app/modules/sales/parser.py:683-687`
  - `services/api/app/modules/sales/xlsx_parser.py:367`
  - `services/api/app/modules/analytics/deep_service.py:534,593-596,973-976`
  - `services/api/app/modules/sales/repository.py:277-294`
  - `services/api/app/modules/scenarios/engine.py:373-381`
  - `services/api/app/modules/recommendations/decision_service.py:322-324,530-537`
- **Các bước tái hiện:**
  1. Trên /analytics bấm drill-down một danh mục sang /sales?q=<tên danh mục> -> danh sách đơn hàng không lọc theo cột category nên trả rỗng hoặc thiếu.
  1. Chạy POST /api/v1/scenarios/preview với volume_mode='USER_DECLARED_RATIO', declared_price_volume_ratio='-1.5' -> mảng price_sensitivity_series giữ sản lượng không đổi.
- **Kỳ vọng (Expected):** CSV/XLSX chặn/làm sạch đủ (=, +, -, @) ngay đầu vào; /sales hỗ trợ tham số lọc category và nhiều kênh; độ nhạy giá áp đúng hệ số co giãn người dùng khai báo và cập nhật trạng thái capability sau khi đã có kho/mua hàng/khuyến mãi.
- **Thực tế (Actual):** xlsx_parser chỉ chặn dấu '=', parser CSV chưa chặn công thức trên cột chuỗi; SalesRepository.list_orders không tìm q trên cột category; price_sensitivity_series bỏ qua USER_DECLARED_RATIO.
- **Mã ca kiểm thử tái hiện / Bằng chứng:** `CODE_AUDIT` — `agents/business_data_oracle_report.md`
- **Định hướng xử lý tại `QA-46B`:** Bổ sung kiểm tra tiền tố công thức (=,+,-,@) ở sales/parser.py & xlsx_parser.py, thêm bộ lọc category cho /api/v1/sales/orders, áp declared_price_volume_ratio trong chuỗi độ nhạy và gỡ thông báo khóa cũ.

### `V45-0019` [P2] — Chuyển đổi tổ chức (Tenant Switch) trên /dashboard làm khóa cứng ô chọn chi nhánh cho tới khi tải lại trang, để lại dữ liệu cũ ở một số thẻ phụ, và khối D10 / Modal chụp phiên chưa đồng bộ hết bộ lọc hoặc 6 widget mới
- **Phân nhóm:** `DASHBOARD_TENANT_SWITCH_AND_WIDGET_SYNC`
- **Prompt liên quan:** `04 OVERVIEW-56`, `14 DASH-47`, `40 TENANT-69`, `45 OVERVIEW-73`
- **Tính năng / Khối Dashboard liên quan:** F12-02, F12-06, F12-07, F29-01 | D02, D10, D15
- **Vị trí mã nguồn xác thực:**
  - `apps/web/src/components/dashboard/dashboard-view.tsx:956-987,1748-1774`
  - `apps/web/src/components/dashboard/dashboard-snapshot-modal.tsx:79-191`
- **Các bước tái hiện:**
  1. Trên /dashboard, chuyển tổ chức từ thanh Header: sự kiện TENANT_CONTEXT_CHANGED_EVENT xóa orgLocations về mảng rỗng nhưng effect nạp lại danh sách địa điểm chỉ chạy một lần lúc mount.
  1. Mở một bản chụp chia sẻ Dashboard (Snapshot Modal): 6 widget từ Đợt G–J đã lưu trong payload nhưng chưa có nhánh hiển thị trong modal.
- **Kỳ vọng (Expected):** Chuyển tổ chức tự động tải lại danh sách địa điểm và toàn bộ các thẻ phụ của tổ chức mới; D10 cập nhật theo bộ lọc; Snapshot Modal hiển thị đầy đủ 17 widget đã chụp.
- **Thực tế (Actual):** Ô lọc #dashboard-location-filter bị vô hiệu hóa sau khi đổi tenant cho đến khi F5; D10 gọi fetchRecommendationsOverview() không truyền bộ lọc; Snapshot Modal mới render 11/17 khối.
- **Mã ca kiểm thử tái hiện / Bằng chứng:** `CODE_AUDIT` — `agents/web_mobile_traceability_report.md`
- **Định hướng xử lý tại `QA-46B`:** Gọi lại hàm tải danh sách chi nhánh và dữ liệu các thẻ phụ trong trình lắng nghe TENANT_CONTEXT_CHANGED_EVENT, truyền tham số lọc cho D10 và bổ sung 6 khối còn thiếu vào dashboard-snapshot-modal.tsx.

### `V45-0020` [P2] — Một số điểm lệch hợp đồng nhỏ ở PRODUCT-57 (chồng lấn ngày giữa 2 bảng giá cùng cấp, regex mã SKU chứa '/'), MARKETING-62 (PATCH xóa danh sách con khi bỏ trống, thứ tự ưu tiên giá research-facts), SAAS-70 (quyền saas:view/custom_branding) và MOBILE-54 (push test trả HTTP 200 thay vì 503 như tài liệu)
- **Phân nhóm:** `CATALOG_MARKETING_SAAS_CONTRACT_EDGES`
- **Prompt liên quan:** `06 PRODUCT-57`, `32 MARKETING-62`, `41 SAAS-70`, `42 CONNECT-71`, `44 MOBILE-54`
- **Tính năng / Khối Dashboard liên quan:** F4-04, F15-01, F29-03, F30-03 | D17
- **Vị trí mã nguồn xác thực:**
  - `services/api/app/modules/products/service.py:1930-1950`
  - `services/api/app/modules/products/schemas.py:49,168-171`
  - `services/api/app/modules/marketing/service.py:3124-3159,3652-3668`
  - `services/api/app/modules/tenant/saas_service.py:853,919,1595,1755`
  - `services/api/app/modules/mobile/service.py:691-738`
- **Các bước tái hiện:**
  1. Gọi POST /api/v1/mobile/push/test-dispatch khi chưa cấu hình nhà cung cấp đẩy: API trả HTTP 200 kèm delivery_status='BLOCKED_PROVIDER_UNCONFIGURED' trong khi tài liệu bàn giao MOBILE-54 và ma trận nghiệm thu ghi HTTP 503.
  1. Gửi PATCH /api/v1/marketing/campaigns/{id} chỉ sửa tên chiến dịch trên chiến dịch đang chọn cửa hàng -> danh sách cửa hàng bị đặt về rỗng.
- **Kỳ vọng (Expected):** Kiểm tra chồng lấn bảng giá trên toàn bộ bảng giá hoạt động cùng phạm vi; PATCH giữ nguyên danh sách con khi trường là None; quyền hiển thị cờ custom_branding khớp quyền PUT; mã HTTP push test thống nhất giữa code và tài liệu.
- **Thực tế (Actual):** Chồng lấn chỉ kiểm trong cùng price_list_id; PATCH ghi đè danh sách con khi None; custom_branding báo allowed=True cho manager nhưng PUT chặn 403 saas:manage; push/test-dispatch trả 200 thay vì 503.
- **Mã ca kiểm thử tái hiện / Bằng chứng:** `CHAIN-12` — `evidence/twelve_chains_runtime.json`, `agents/backend_security_qa_report.md`, `agents/business_data_oracle_report.md`, `agents/web_mobile_traceability_report.md`
- **Định hướng xử lý tại `QA-46B`:** Đồng bộ kiểm tra chồng lấn bảng giá, bảo toàn quan hệ con khi PATCH không truyền trường, khớp cờ capability custom_branding với saas:manage và thống nhất mã phản hồi/tài liệu cho push/test-dispatch.

### `V45-0021` [P3] — Kịch bản scripts/verify-gemini-sdk-offline.py lỗi ModuleNotFoundError ('google') trên .venv chuẩn, và check.ps1 / ci.yml chưa đưa kiểm thử Mobile (apps/mobile) cùng compose.lakehouse-iceberg.yml vào cổng tự động
- **Phân nhóm:** `DEVOPS_SCRIPT_AND_CI_GATES`
- **Prompt liên quan:** `01 BASE-40`, `38 OPS-39`, `43 LAKE-72`, `44 MOBILE-54`
- **Tính năng / Khối Dashboard liên quan:** F28-04, F30-01 | N/A
- **Vị trí mã nguồn xác thực:**
  - `scripts/verify-gemini-sdk-offline.py:19`
  - `scripts/check.ps1:1-120`
  - `.github/workflows/ci.yml:1-140`
- **Các bước tái hiện:**
  1. Chạy .\services\api\.venv\Scripts\python.exe scripts\verify-gemini-sdk-offline.py -> exit code 1 (ModuleNotFoundError: No module named 'google').
- **Kỳ vọng (Expected):** Kịch bản kiểm tra offline xử lý an toàn trường hợp dùng cổng OpenAI-compatible không cài google-genai; check.ps1 và ci.yml chạy cả unit/typecheck cho apps/mobile và kiểm tra cú pháp compose.lakehouse-iceberg.yml.
- **Thực tế (Actual):** Import cứng from google import genai ở đầu tệp làm crash kịch bản; check.ps1 và ci.yml mới kiểm tra services/api và apps/web.
- **Mã ca kiểm thử tái hiện / Bằng chứng:** `CMD-GEMINI-SDK-OFFLINE` — `COMMAND_RESULTS.json`, `agents/web_mobile_traceability_report.md`
- **Định hướng xử lý tại `QA-46B`:** Bọc try/except ImportError trong verify-gemini-sdk-offline.py khớp kiến trúc gateway hiện hành và thêm bước npm test:unit + typecheck của apps/mobile vào scripts/check.ps1 và .github/workflows/ci.yml.

### `V45-0022` [P3] — Bài kiểm thử tests/ai/test_launcher_env.py đặt ngưỡng subprocess 15s nhạy tải CPU khi chạy gộp toàn bộ 372 pytest, và thiếu 'type': 'module' gây cảnh báo Node trên apps/web & apps/mobile
- **Phân nhóm:** `TEST_TIMEOUT_FLAKINESS_AND_PACKAGE_TYPE`
- **Prompt liên quan:** `20 ASSISTANT-35`, `38 OPS-39`, `44 MOBILE-54`
- **Tính năng / Khối Dashboard liên quan:** F28-04 | N/A
- **Vị trí mã nguồn xác thực:**
  - `services/api/tests/ai/test_launcher_env.py:59`
  - `apps/web/package.json:1-20`
  - `apps/mobile/package.json:1-20`
- **Các bước tái hiện:**
  1. Chạy pytest toàn bộ 372 bài song song với tác vụ biên dịch nặng trên Windows -> cold import FastAPI/sklearn/scipy vượt 15s làm timeout 2 ca subprocess (chạy cô lập đạt 7/7 PASS trong 40,35s).
- **Kỳ vọng (Expected):** Timeout khởi chạy subprocess kiểm thử đủ biên độ an toàn cho cold import trên Windows (ví dụ 45s) và unit test Node không phát cảnh báo MODULE_TYPELESS_PACKAGE_JSON.
- **Thực tế (Actual):** timeout_seconds = 15.0 quá sát khi đĩa/CPU bận; Node in cảnh báo MODULE_TYPELESS_PACKAGE_JSON khi chạy tệp .mjs.
- **Mã ca kiểm thử tái hiện / Bằng chứng:** `CMD-PYTEST-FULL,CMD-PYTEST-LAUNCHER-ISOLATED` — `evidence/cmd_pytest_full.txt`, `evidence/cmd_pytest_launcher_isolated.txt`
- **Định hướng xử lý tại `QA-46B`:** Nâng timeout_seconds trong test_launcher_env.py lên 45.0s và cấu hình rõ định dạng module cho thư mục tests.

### `V45-0023` [P3] — Các điểm hoàn thiện nhỏ ở BFF (không chuyển tiếp User-Agent, dư 2 rule GET tĩnh), ml/router.py (sai tên thuộc tính platform_job_worker, ngược dấu signed_bias), định dạng số âm rút gọn formatCompactVnd, ReportsScreen.tsx (total_rows) và thông báo lỗi đăng xuất khi thu gọn Sidebar
- **Phân nhóm:** `BFF_PROXY_HEADERS_AND_UI_POLISH`
- **Prompt liên quan:** `02 OVERVIEW-55`, `17 MODEL-48`, `35 FORECAST-65`, `39 IDENTITY-68`, `44 MOBILE-54`
- **Tính năng / Khối Dashboard liên quan:** F2-06, F12-01, F17-09, F30-02 | D01, D04
- **Vị trí mã nguồn xác thực:**
  - `apps/web/src/app/api/v1/[...path]/route.ts:99-112`
  - `apps/web/src/lib/auth/bff.ts:40-41`
  - `services/api/app/ml/router.py:400`
  - `apps/web/src/lib/formatters/retail.ts:26-41`
  - `apps/mobile/src/screens/ReportsScreen.tsx:124`
  - `apps/web/src/components/layout/app-shell.tsx:241`
- **Các bước tái hiện:**
  1. Kiểm tra danh sách phiên thiết bị sau khi đăng nhập qua BFF :3000 -> user_agent_summary ghi 'node'.
  1. Gọi formatCompactVnd(-2500000) -> trả '-2.500.000' thay vì '-2,5 tr'.
- **Kỳ vọng (Expected):** BFF chuyển tiếp User-Agent đã làm sạch; ml/router.py gọi đúng request.app.state.platform_worker; thống nhất quy ước dấu sai số có hướng; formatCompactVnd dùng Math.abs(amount); ReportsScreen.tsx đọc đúng trường total; hiển thị lỗi đăng xuất cả khi thu gọn thanh bên.
- **Thực tế (Actual):** Các chi tiết hiển thị/thuộc tính phụ trên chưa đồng bộ hoàn toàn nhưng không làm sai lệch luồng dữ liệu chính.
- **Mã ca kiểm thử tái hiện / Bằng chứng:** `CODE_AUDIT` — `agents/backend_security_qa_report.md`, `agents/business_data_oracle_report.md`, `agents/ml_ai_qa_report.md`, `agents/web_mobile_traceability_report.md`
- **Định hướng xử lý tại `QA-46B`:** Chuyển tiếp User-Agent giới hạn độ dài tại route.ts, dọn 2 dòng GET dư trong bff.ts, sửa tên thuộc tính worker ở ml/router.py, dùng Math.abs trong formatCompactVnd và sửa nhãn dòng trên Mobile/Sidebar.

### `V45-0024` [P1] — Tải lần đầu trang /dashboard và /analytics dưới React StrictMode bị kẹt vô hạn ở khung xương xám (Skeleton) cho tới khi người dùng bấm thủ công 'Tải lại' hoặc 'Áp dụng'
- **Phân nhóm:** `FRONTEND_INITIAL_MOUNT_SKELETON_HANG`
- **Prompt liên quan:** `02 OVERVIEW-55`, `04 OVERVIEW-56`, `12 ANALYTICS-32`, `45 OVERVIEW-73`
- **Tính năng / Khối Dashboard liên quan:** F12-01, F12-02, F13-01 | D04, D06, D07, D08
- **Vị trí mã nguồn xác thực:**
  - `apps/web/src/components/dashboard/dashboard-view.tsx:1951-2003`
  - `apps/web/src/components/analytics/analytics-view.tsx:477-513`
- **Các bước tái hiện:**
  1. Đăng nhập vào http://127.0.0.1:3000/login để chuyển hướng sang /dashboard (hoặc mở trực tiếp /dashboard, /analytics khi máy chủ chạy React StrictMode) và quan sát trong >3,5 giây mà không bấm nút.
  1. Bấm nút 'Tải lại' hoặc 'Áp dụng' trên thanh bộ lọc -> dữ liệu lập tức nạp đầy đủ (4.618.756.400 ₫, 41.136 đơn, 181.756 sản lượng).
- **Kỳ vọng (Expected):** Mở /dashboard và /analytics lần đầu phải tự động gọi GET /api/v1/analytics/overview + POST /api/v1/metrics/query (hoặc deep-dive) và hiển thị đầy đủ thẻ KPI, biểu đồ ngay khi tải xong mà không cần thao tác tay.
- **Thực tế (Actual):** Trong useEffect đồng bộ URL -> dữ liệu, lastSeenSearchParamsRef.current (dashboard-view.tsx:1955) và committedQueryRef.current (analytics-view.tsx:495) bị gán đồng bộ TRƯỚC khi window.setTimeout(..., 0) kịp chạy; hàm cleanup của React StrictMode (hoặc cập nhật visibleWidgetIdSet) gọi clearTimeout hủy timer, rồi lần chạy effect thứ hai thấy ref đã khớp chuỗi query nên return sớm, bỏ qua fetchCoreAsync / loadWorkspace.
- **Mã ca kiểm thử tái hiện / Bằng chứng:** `BROWSER-J01,BROWSER-J04` — `evidence/browser/j01_dashboard_initial_skeleton_v45_0024.png`, `evidence/browser/j01_dashboard_desktop_1920.png`, `evidence/browser/browser_journeys_summary.json`
- **Định hướng xử lý tại `QA-46B`:** Chỉ cập nhật lastSeenSearchParamsRef.current / committedQueryRef.current bên trong callback sau khi thực sự phát lệnh fetch (hoặc gọi trực tiếp fetchCoreAsync/loadWorkspace kèm AbortController mà không bọc qua setTimeout(..., 0) dễ bị clearTimeout hủy sớm).
