# Nhật Ký Thay Đổi Kỹ Thuật — QA-46B (Giai Đoạn 2: Khắc Phục Toàn Diện & Hoàn Thiện Giao Diện)

- **Mã đợt kiểm toán đầu vào:** `QA46_20261128_1548` (`39` phát hiện: `1 P0`, `16 P1`, `18 P2`, `4 P3`)
- **Mã băm mã nguồn trước khi sửa (`QA-46A`):** `a746db54ab655cda917912886e4032aa693e229016fdb412f13954b201697c2a`
- **Mã băm mã nguồn sau khi sửa (`QA-46B`):** `d7a428bd2cdae38181fbf2e387f77c2b227336b0e7d9eea2b1a8a117822af7f5` (`525` tệp nguồn ứng dụng)
- **Thay đổi lược đồ CSDL (Alembic migrations):** **Không phát sinh migration mới** — giữ nguyên `alembic_version = 20261128_0044` (`208` bảng `public`), tương thích ngược 100% dữ liệu hiện hành.
- **Bản sao lưu nguồn trước khi sửa (ngoài kho mã):** `<Artifact Directory Path>/scratch/qa46b_pre_fix_source_backup.zip`

---

## 1. Hạch Toán Tồn Kho, Giá Vốn & Bảo Vệ Dữ Liệu Bán Hàng (`QA46-0001`, `QA46-0002`, `QA46-0032`, `QA46-0033`, `QA46-0035`)

- `services/api/app/modules/inventory/schemas.py`, `services/api/app/modules/inventory/service.py`, `services/api/app/modules/finance/service.py`:
  - Nối nguyên tử hạch toán bể giá vốn bình quân gia quyền (`ProductInventoryCostPool`) khi xuất/nhận phiếu chuyển kho nội bộ (`StockTransfer`) và khi chốt kiểm kê/điều chỉnh tồn kho dương hoặc âm (`Stocktake` / `StockAdjustment`) trong cùng giao dịch PostgreSQL (`QA46-0001` — `P0`).
  - Đồng bộ chỉ số tồn khả dụng, tồn sở hữu và hàng đang đi đường nhất quán giữa API kho và giao diện (`QA46-0032`).
- `services/api/app/modules/sales/parser.py`, `services/api/app/modules/sales/xlsx_parser.py`:
  - Chặn thống nhất các ô chứa tiền tố công thức độc hại (`=`, `+`, `-`, `@`, kể cả khi có khoảng trắng/tab dẫn đầu) trên toàn bộ các cột chuỗi của cả tệp `.csv` và `.xlsx` (`QA46-0002` — `P1`).
- `services/api/app/modules/sales/repository.py`, `services/api/app/modules/sales/router.py`, `services/api/app/modules/sales/service.py`:
  - Mở rộng tìm kiếm từ khóa `q` trên `/api/v1/sales` bao phủ cột `category` để liên kết drill-down `/sales?q=<danh_mục>` trả đúng tập đơn hàng (`QA46-0033`).
- `services/api/app/modules/products/schemas.py`, `services/api/app/modules/products/service.py`:
  - Cho phép ký tự `/` hợp lệ trong biểu thức chính quy mã `SKU` (vẫn chặn `..`) và kiểm tra chồng lấn khoảng ngày hiệu lực xuyên các bảng giá cùng cấp (`QA46-0035`).

---

## 2. Bảo Mật Định Danh, Đa Tổ Chức, Sao Lưu Khôi Phục & Tăng Trưởng (`QA46-0010`..`QA46-0012`, `QA46-0017`, `QA46-0028`, `QA46-0031`)

- `services/api/app/modules/identity/service.py`, `services/api/app/modules/identity/oidc_service.py`, `services/api/app/modules/auth/service.py`:
  - Sửa phê duyệt yêu cầu `LOCATION_SCOPE` điền đủ `source_namespace`, `is_active`, `granted_by_user_id` trên `UserLocationMembership` và gỡ quyền chi nhánh nguyên tử khi thu hồi (`QA46-0010`).
  - Thực thi chính sách `require_mfa_for_roles` ngay khi đăng nhập (`403 MFA_ENROLLMENT_REQUIRED_BY_POLICY`), bảo toàn `IdentitySessionMetadata` khi đổi mật khẩu và chặn thuật toán đối xứng `HS256` trong OIDC (`QA46-0031`).
- `services/api/app/modules/tenant/service.py`, `services/api/app/modules/tenant/saas_service.py`, `services/api/app/modules/jobs/service.py`, `services/api/app/modules/organization/{router.py,service.py}`:
  - Chặn tự nâng gói thuê bao đi vòng qua `PATCH /api/v1/tenant/admin/tenants/{id}` khi thiếu quyền `saas:manage` (`QA46-0011`).
  - Cô lập `shareable_users` theo đúng thành viên của `tenant` hiện tại, gắn `TenantResourceBinding(resource_type="JOB")` cho lịch tác vụ nền `JOBS-58` và kiểm tra hạn mức `max_locations` (`QA46-0012`).
- `services/api/app/modules/audit/backup.py`:
  - Quét động mọi cột khóa ngoại tham chiếu `auth_users.id` từ `Base.metadata` khi chạy `verify-restore` với `include_auth_partition=False` (`QA46-0028`).
- `services/api/app/modules/marketing/service.py`, `services/api/app/modules/experiments/service.py`, `services/api/app/modules/customers/{router.py,service.py}`, `services/api/app/modules/product_recommender/service.py`:
  - Sắp xếp tất định ưu tiên `EXCLUSIVE_NO_STACK` & bảo toàn danh sách con khi `PATCH` chiến dịch bỏ trống (`QA46-0017`, `QA46-0035`), căn chỉnh cặp đồng bộ `(u, v)` trong `AB_WELCH_CUPED`, bắt buộc kiểm tra ABAC + ghi sự kiện kiểm toán `PII_REVEALED` khi mở che giấu PII và chỉ cá nhân hóa gợi ý khi `consent_status == "ANALYTICS_OPT_IN"` (`QA46-0017`).

---

## 3. Dự Báo ML, Bất Thường, Mô Phỏng Monte Carlo & Quản Trị AI (`QA46-0008`, `QA46-0013`..`QA46-0016`, `QA46-0029`, `QA46-0030`)

- `services/api/app/modules/analytics/dashboard_service.py`:
  - Sửa dữ liệu chụp phiên xem (`DashboardSnapshotModal`) đọc đúng `total_sellable_units` (`4.039`) và tổng bất thường `scope_type=None` (`49` sự kiện) (`QA46-0008`).
- `services/api/app/modules/anomalies/service.py`, `services/api/app/modules/alerts/service.py`:
  - Đọc đúng `ce.compliance_status` cho cổng chặn chất lượng dữ liệu, xóa lỗi lặp đường dẫn `<namespace>/<namespace>`, và sửa đối số `get_quality_overview(session, settings=settings)` cùng mã trạng thái `DEGRADED_DRIFT` / `STALE_SOURCE_CHANGED` (`QA46-0013`, `QA46-0030`).
- `services/api/app/ai/{router.py,tools.py,verifier.py,agent_service.py}`:
  - Lọc chặt phạm vi đa chi nhánh `SCOPED` trên công cụ giám sát dự báo (`QA46-0014`).
  - Đưa `POST /api/v1/ai/insights` vào vòng kiểm soát hạn mức tenant + ngân sách/nhật ký `LLMOPS-60`; mở khóa từ khóa Marketing/Khách hàng/Gợi ý/Thực nghiệm trong `verifier.py` trong khi giữ nghiêm rubric từ chối giá vốn/lead-time nhà cung cấp chưa nối công cụ đọc (`QA46-0015`).
  - Kiểm tra lại quyền truy cập tài liệu trích dẫn khi mở lại phiên Agent cũ, chặn sinh đề xuất khi `NUMERIC_MISMATCH_BLOCKED`/`ABSTAINED_INSUFFICIENT_EVIDENCE`, gắn `enforce_tenant_quota` và mở đủ `11` công cụ đọc cho `CUSTOM_BOUNDED_GOAL` (`QA46-0029`).
- `services/api/app/modules/simulation/{service.py,engine.py}`, `services/api/app/modules/replenishment/service.py`, `services/api/app/modules/scenarios/engine.py`, `services/api/app/modules/recommendations/decision_service.py`:
  - Đọc đúng `load_active_gold_snapshot` để chặn `409 SIMULATION_SNAPSHOT_STALE`, trừ đúng lượng xuất điều chuyển kho nguồn trong Monte Carlo đa điểm, kiểm tra tổng tồn dư kho cho theo nhóm `(donor_location_id, product_id)` khi chỉnh tay kế hoạch bổ sung và áp đúng `window_days` (`QA46-0016`).
- `services/api/app/ml/{router.py,registry_service.py,research_service.py}`:
  - Đọc đúng `meta.metrics.mae` và trung vị độ phủ thực nghiệm, sắp xếp nhóm cold-start theo `p.segment_key` + ngày mở bán thay vì tổng doanh thu tương lai, và sửa fallback thuộc tính `platform_worker` (`QA46-0030`, `QA46-0039`).

---

## 4. Giao Diện Web Next.js, Design Tokens, Biểu Đồ, Trợ Năng & Đa Khung Hình (`QA46-0003`..`QA46-0008`, `QA46-0018`..`QA46-0027`, `QA46-0034`, `QA46-0036`)

- **Mở khóa React StrictMode (`QA46-0003`):** `analytics-view.tsx`, `dashboard-view.tsx`, `sources-view.tsx` — tách `AbortController` cục bộ cho từng lần chạy `useEffect`, giải phóng hoàn toàn trang `/analytics` khỏi khung xương bị treo và sửa dứt điểm chuyển kỳ hạn `7N`/`14N`/`30N` trên `D12`.
- **Khôi phục khung `AppShell` (`QA46-0004`):** Tạo mới `apps/web/src/app/{alerts,inventory,knowledge}/layout.tsx` bọc `AppSectionLayout`.
- **Hệ thống màu Tailwind v4 & Tương phản WCAG AA (`QA46-0005`, `QA46-0006`):** Khai báo đầy đủ `--color-surface-muted`, `--color-danger`, `--color-warning`, `--color-success` trong `apps/web/src/app/globals.css`, nâng tương phản chữ phụ và đổi màu chuỗi biểu đồ `#F59E0B -> #B45309`.
- **Trợ năng bàn phím & Nhãn biểu mẫu (`QA46-0007`, `QA46-0026`):** Tạo mới `apps/web/src/lib/a11y/use-dialog-a11y.ts` (`Escape`, bẫy `Tab`, hoàn trả tiêu điểm), bổ sung `26` nhãn `<label htmlFor>` trên `/settings` Tab 5, điều hướng bàn phím trên dòng bảng và chuẩn hóa duy nhất `1 <h1>` + `1 <main>` trên mọi trang.
- **Bố cục, Thẻ KPI, Tooltip Biểu đồ & Hoàn thiện UI (`QA46-0008`, `QA46-0018`..`QA46-0025`, `QA46-0027`, `QA46-0034`, `QA46-0036`):**
  - Sửa đè chữ tâm lên tooltip Donut `D08`, thêm `'₫'` vào tooltip tần suất Monte Carlo `/scenarios`, thêm dấu cách sau `':'` trên tooltip `/forecasting`.
  - Gọn hóa Header dính trên 1 dòng ở `1440×900` và mobile `375×812` (`/sales` không còn bị che nút chính), hiển thị trọn nhãn Sidebar.
  - Tự động co cỡ chữ thông minh trên `kpi-card.tsx` cho chuỗi số tiền dài (`"1.770.252.600 ₫"`) và chuỗi trạng thái (`"Chưa đủ giá vốn"`), xếp dọc các ô tham số bổ sung trên `/scenarios`, thêm `whitespace-nowrap` cho cột `"Tra cứu"` trên `/customers`.
  - Xóa khoảng trắng chết `300–430px` trên `/dashboard` (`items-start`), thêm `<Skeleton />` chống chớp chữ sai trên `/jobs`, phân trang `25` dòng/trang trên `/replenishment`, khử lặp `"admin"` trên `/audit`, tắt `devIndicators: false` và truyền `isAnimationActive={false}` cho các chuỗi biểu đồ Recharts.

---

## 5. Ứng Dụng Di Động (`apps/mobile`), BFF, Công Cụ Kiểm Chứng & Kiểm Thử Hồi Quy (`QA46-0009`, `QA46-0037`..`QA46-0039`)

- `apps/mobile/{App.tsx,package.json,src/api/client.ts,src/api/types.ts,src/screens/LoginScreen.tsx,src/screens/ReportsScreen.tsx,tests/mobile-contract.test.mjs}`:
  - Khắc phục đủ 5 điểm lệch hợp đồng `/api/v1` trên Cảnh báo, Phê duyệt quyết định, Trợ lý AI, MFA TOTP và Báo cáo (`9/9` bài kiểm thử Mobile PASS, `0` cảnh báo ESM).
- `apps/web/src/lib/auth/bff.ts`, `apps/web/src/app/api/v1/[...path]/route.ts`, `apps/web/tests/unit/auth-bff.test.mjs`, `apps/web/package.json`:
  - Chuyển tiếp `User-Agent`, siết rule `POST`-only cho `dashboard/{layouts,snapshots}` và thêm `"type": "module"`.
- `scripts/verify-gemini-sdk-offline.py`, `scripts/check.ps1`, `.github/workflows/ci.yml`, `services/api/tests/ai/test_launcher_env.py`, `services/api/tests/test_qa46b_remediation.py`:
  - Hỗ trợ kiểm chứng ngoại tuyến gateway tương thích OpenAI, tích hợp cổng kiểm thử Mobile & `compose.lakehouse-iceberg.yml`, nâng timeout subprocess lên `45s` và bổ sung bộ kiểm thử hồi quy chuyên biệt `test_qa46b_remediation.py`.
