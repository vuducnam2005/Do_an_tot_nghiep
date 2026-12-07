# Sổ Lỗi Kiểm Định Toàn Hệ Thống & Giao Diện — QA-46A (`QA46_20261128_1548`)

- **Source Revision (`app_code_sha256`):** `a746db54ab655cda917912886e4032aa693e229016fdb412f13954b201697c2a` (0 chỉnh sửa mã ứng dụng trong Giai đoạn 1)
- **Tổng số phát hiện (`QA46-0001..QA46-0039`):** **`39`** (`P0`: 1, `P1`: 16, `P2`: 18, `P3`: 4)
- **Kế thừa & đối chiếu `VERIFY-45`:** Đầy đủ `24/24` mã `V45-0001..V45-0024` qua `origin_issue_refs`, cộng thêm **`15` phát hiện mới chuyên sâu về Giao diện, Token CSS, Biểu đồ, Tương phản, Trợ năng bàn phím và Lỗ hổng công thức CSV** từ quá trình điều khiển trực tiếp trình duyệt Antigravity và đọc `85` ảnh chụp thực tế.

## Bảng Tổng Hợp Nhanh

| ID | Mức độ | Ưu tiên UI | Nhóm | Route | Kế thừa V45 | Tóm tắt |
|---|---|---|---|---|---|---|
| `QA46-0001` | **P0** | `NA` | `BUSINESS` | `/inventory -> /finance` | `V45-0001` | Chuyển kho, kiểm kê và điều chỉnh tồn (STOCK-28) chưa kết chuyển/điều chỉnh bể giá vốn bình quân trong FINANCE-31 |
| `QA46-0002` | **P1** | `HIGH` | `SECURITY` | `/sales` | `V45-0018` | Trình nhập CSV bán hàng (/sales) bỏ lọt ô công thức độc hại bắt đầu bằng '=' ('=CMD|...'), dù giao diện công bố 'Ô công thức Excel được chặn mặc định' |
| `QA46-0003` | **P1** | `CRITICAL` | `FUNCTIONAL` | `/analytics; /dashboard; /sources` | `V45-0024` | Lỗi hủy fetch lần đầu dưới React StrictMode làm liệt hoàn toàn /analytics trên khung Skeleton, treo lần mở đầu của /dashboard & /sources desktop, và hủy chuyển kỳ hạn 14N/30N trên D12 |
| `QA46-0004` | **P1** | `CRITICAL` | `VISUAL` | `/inventory; /alerts; /knowledge` | `V45-0002` | Ba phân hệ cốt lõi (/inventory, /alerts, /knowledge) thiếu layout.tsx (AppSectionLayout): mất hoàn toàn Sidebar & Header khi đã đăng nhập và lộ màn hình lỗi/8x401 khi chưa đăng nhập |
| `QA46-0005` | **P1** | `CRITICAL` | `VISUAL` | `/organization; /dashboard; /assistant` | `Mới (QA-46A)` | 55 vị trí dùng lớp màu Tailwind v4 không tồn tại trong @theme (bg-surface-muted, bg-warning, bg-danger, text-danger, border-danger, text-success) làm mất thanh hạn mức tổ chức và nền tab/cảnh báo |
| `QA46-0006` | **P1** | `HIGH` | `ACCESSIBILITY` | `Global (/login, /dashboard, /forecasting)` | `Mới (QA-46A)` | Vi phạm độ tương phản WCAG AA trên chữ phụ, placeholder, trục biểu đồ và đường dữ liệu màu vàng #F59E0B trên nền sáng |
| `QA46-0007` | **P1** | `HIGH` | `ACCESSIBILITY` | `/dashboard; /products; /settings; /sales; /reports` | `Mới (QA-46A)` | Khiếm khuyết điều hướng bàn phím & nhãn trợ năng: 22/23 modal/drawer thiếu bẫy tiêu điểm Tab, 7 hộp thoại bỏ qua phím Escape, 5 bảng dữ liệu không mở được bằng bàn phím, và 9 ô OIDC/ABAC trên /settings không có label |
| `QA46-0008` | **P1** | `HIGH` | `DATA` | `/dashboard` | `V45-0012` | Lệch đồng bộ số liệu trên /dashboard: D08 bỏ qua bộ lọc chi nhánh, D09 giữ số tổng khi lọc chip kênh bán, và DashboardSnapshotModal hiển thị 0 tồn khả dụng / 0 bất thường so với 4.039 / 49 thực tế |
| `QA46-0009` | **P1** | `NA` | `FUNCTIONAL` | `apps/mobile -> /api/v1` | `V45-0003` | 5 điểm lệch hợp đồng API /api/v1 trong ứng dụng Mobile (apps/mobile) gây lỗi 404/422 trên Cảnh báo, Phê duyệt quyết định, Trợ lý AI và kẹt bước nhập mã MFA TOTP |
| `QA46-0010` | **P1** | `NA` | `FUNCTIONAL` | `/settings` | `V45-0004` | Phê duyệt yêu cầu cấp quyền phạm vi chi nhánh (LOCATION_SCOPE) trong IDENTITY-68 gây lỗi máy chủ HTTP 500 và thu hồi quyền không gỡ UserLocationMembership |
| `QA46-0011` | **P1** | `HIGH` | `SECURITY` | `/organization` | `V45-0005` | Tự nâng gói thuê bao qua PATCH /api/v1/tenant/admin/tenants/{id} bỏ qua quyền saas:manage, không tạo bảng kê thanh toán và thiếu kiểm tra assert_tenant_entitlement trên AI Agents / Simulation / CDC |
| `QA46-0012` | **P1** | `NA` | `SECURITY` | `/organization; /jobs; /scenarios` | `V45-0006` | Cô lập đa tổ chức (TENANT-69) chưa gắn kết đầy đủ sang Lịch tác vụ (JOBS-58), danh sách chia sẻ Dashboard, hạn mức max_locations (ORG-45) và các module dùng chung default_retail |
| `QA46-0013` | **P1** | `NA` | `DATA` | `/anomalies` | `V45-0007` | Cổng chặn chất lượng dữ liệu của ANOMALY-49 bị fail-open do sai tên thuộc tính (ce.status) và đồng bộ cảnh báo tự động ALERTS-36 cho Chất lượng dữ liệu / Trôi dự báo bị câm do lỗi đối số ngầm |
| `QA46-0014` | **P1** | `NA` | `SECURITY` | `/assistant` | `V45-0008` | Rò rỉ số liệu toàn chuỗi cho tài khoản giới hạn chi nhánh (SCOPED) trên công cụ AI giám sát dự báo (khi có >=2 chi nhánh) và một số endpoint đọc/ghi của Products, Sales Imports, Lakehouse, Quality, Recommender & Experiments |
| `QA46-0015` | **P1** | `NA` | `SECURITY` | `/decisions; /reports` | `V45-0009` | Endpoint cũ POST /api/v1/ai/insights (đang gắn trên /decisions và /reports) đi vòng qua toàn bộ quản trị LLMOPS-60 (hạn mức, ngân sách, bộ nhớ đệm, EvidenceLedger) và bộ tiền kiểm verifier.py chặn nhầm câu hỏi Marketing đã triển khai |
| `QA46-0016` | **P1** | `NA` | `BUSINESS` | `/scenarios; /decisions; /replenishment` | `V45-0010` | Lỗi tính toán và ghim phiên chụp trong SIMULATION-66 / DECISION-50 / REPLENISH-34: import sai tên module làm tắt phát hiện phiên chụp cũ, nhân đôi tồn dư kho cho trong Monte Carlo đa điểm, bỏ qua window_days trong kỳ nền đề xuất và cho phép vượt trần tồn dư khi chỉnh tay |
| `QA46-0017` | **P1** | `NA` | `BUSINESS` | `/marketing; /experiments; /customers` | `V45-0011` | Lỗi nghiệp vụ khuyến mãi, thống kê nhân quả và đồng thuận dữ liệu khách hàng trong MARKETING-62, CAUSAL-64, CUSTOMER-38 và RECOMMEND-63 |
| `QA46-0018` | **P2** | `HIGH` | `CHART` | `/dashboard; /forecasting; /scenarios` | `Mới (QA-46A)` | Lỗi hiển thị Tooltip biểu đồ Recharts: chữ tâm Donut D08 đè lên hộp tooltip trắng, tooltip /forecasting dính chữ sau dấu hai chấm, và biểu đồ tần suất Monte Carlo thiếu ký hiệu '₫' |
| `QA46-0019` | **P2** | `HIGH` | `VISUAL` | `AppShell (/sales, /finance, /assistant, /organization)` | `Mới (QA-46A)` | Thanh Header dính (sticky) tự rớt dòng thứ 2 ở 1440x900 gây cắt mép nội dung khi cuộn, đè lên nút CTA chính trên /sales mobile 375x812, và Sidebar cắt cụt 3 nhãn phân hệ |
| `QA46-0020` | **P2** | `HIGH` | `VISUAL` | `/marketing; /sales; /customers; /products; /assistant` | `Mới (QA-46A)` | Cắt mất dấu tiếng Việt, ký hiệu tiền tệ và chữ tiêu đề/placeholder trên nhiều thẻ KPI, bảng và ô nhập (/marketing, /sales, /customers, /products, /assistant) |
| `QA46-0021` | **P2** | `HIGH` | `VISUAL` | `/dashboard` | `Mới (QA-46A)` | Lưới 2 cột trên /dashboard kéo giãn chiều cao thẻ không đồng đều (items-stretch + h-full) tạo khoảng trắng chết 300–430px bên trong các thẻ ngắn |
| `QA46-0022` | **P2** | `NORMAL` | `UX` | `/jobs` | `Mới (QA-46A)` | Trang /jobs chớp hiển thị dữ liệu sai ('Chưa xuất bản', 'Chưa có bản dự báo') trong ~1,7 giây đầu trước khi API trả về mốc thật |
| `QA46-0023` | **P2** | `NORMAL` | `UX` | `/products; /dashboard; /inventory; /alerts; /organization; /replenishment; /scenarios; /ops; /jobs; /data-quality` | `Mới (QA-46A)` | Lộ mã kỹ thuật thô, cụm từ vi phạm quy tắc copy trung tính, lỗi chính tả lặp từ và trộn dấu thập phân tiếng Anh trên nhiều màn hình |
| `QA46-0024` | **P2** | `NORMAL` | `UX` | `/replenishment` | `Mới (QA-46A)` | Trang /replenishment kết xuất thẳng 360 dòng không phân trang (cao ~53.769px trên mobile), bật nút 'Lưu bản nháp' khi 0 dòng đề xuất & trống tiêu đề, và kẹt bộ lọc đơn vị khi đổi chế độ |
| `QA46-0025` | **P2** | `NORMAL` | `UX` | `/knowledge; /alerts; /login` | `Mới (QA-46A)` | Lỗi giữ trạng thái giao diện cũ trên /knowledge (còn thẻ kết quả sau khi xóa tài liệu), /alerts (tự đánh dấu đã đọc chỉ khi bấm xem trước) và /login (còn banner khôi phục xanh sau khi quay lại) |
| `QA46-0026` | **P2** | `NORMAL` | `ACCESSIBILITY` | `/purchasing; /replenishment; /marketing; /experiments; /audit; /ops; /products` | `Mới (QA-46A)` | Lỗi cấu trúc ngữ nghĩa HTML & ARIA: trùng 2 thẻ <h1> trên 6 trang (/purchasing, /replenishment, /marketing, /experiments, /audit, /ops), lồng 2 thẻ <main> trên /products và thiếu role='tablist'/'tabpanel' |
| `QA46-0027` | **P2** | `NORMAL` | `MOTION` | `/forecasting; /anomalies; /customers; /marketing; /product-recommendations; /experiments; /organization; /sources` | `Mới (QA-46A)` | Cảnh báo Next.js 'uncached data accessed outside of <Suspense>' trên 8 tuyến làm nổi huy hiệu dev che khuất giao diện góc trái dưới, kèm 13 chuỗi biểu đồ thiếu kiểm soát chuyển động prefers-reduced-motion |
| `QA46-0028` | **P2** | `NA` | `FUNCTIONAL` | `/audit` | `V45-0013` | Kiểm thử khôi phục cô lập (verify-restore) của AUDIT-67 lỗi HTTP 500 trên gói sao lưu không kèm phân vùng xác thực (include_auth_partition=False) do thiếu 46 cột khóa ngoại auth_users |
| `QA46-0029` | **P2** | `NA` | `SECURITY` | `/assistant` | `V45-0014` | AGENT-61 thiếu kiểm tra lại quyền truy cập tài liệu trích dẫn khi đọc lại phiên cũ, vẫn tạo đề xuất hành động khi bị chặn sai lệch số học, thiếu enforce_tenant_quota và thiếu 4 công cụ Đợt H trong CUSTOM_BOUNDED_GOAL |
| `QA46-0030` | **P2** | `NA` | `DATA` | `/anomalies; /forecasting` | `V45-0015` | Lỗi đường dẫn lặp namespace trong ANOMALY-49, hằng số cứng 0.80 độ phủ thực nghiệm phân tầng DQ và lỗi đọc meta.validation_metrics trong MODEL-48, cùng thứ tự chia cold-start theo doanh thu trong FORECAST-65 |
| `QA46-0031` | **P2** | `NA` | `SECURITY` | `/settings` | `V45-0016` | Chính sách bắt buộc MFA theo vai trò (require_mfa_for_roles) chưa chặn người dùng chưa kích hoạt MFA lúc đăng nhập, và enforce_abac_access mới chỉ gắn trên 2 router (audit, customers) |
| `QA46-0032` | **P2** | `NA` | `DATA` | `/finance -> /reports` | `V45-0017` | Phiếu khách trả hàng (FINANCE-31) chưa đối soát ngược về SalesOrder/Gold Parquet phân tích, và công thức tổng tồn sở hữu / hàng đang đi đường chưa đồng nhất giữa các endpoint kho và nhãn thẻ UI |
| `QA46-0033` | **P2** | `NORMAL` | `FUNCTIONAL` | `/sales` | `V45-0018` | Liên kết drill-down /sales?q=<danh_mục> trả về 0 dòng vì bộ lọc tìm kiếm đơn hàng bỏ qua cột category |
| `QA46-0034` | **P2** | `NORMAL` | `UX` | `/dashboard` | `V45-0019` | Chuyển đổi tổ chức (Tenant Switch) trên /dashboard làm khóa cứng ô chọn chi nhánh cho tới khi tải lại trang, để lại dữ liệu cũ ở một số thẻ phụ, và khối D10 / Modal chụp phiên chưa đồng bộ hết bộ lọc hoặc 6 widget mới |
| `QA46-0035` | **P2** | `NA` | `BUSINESS` | `/products` | `V45-0020` | Một số điểm lệch hợp đồng nhỏ ở PRODUCT-57 (chồng lấn ngày giữa 2 bảng giá cùng cấp, regex mã SKU chứa '/'), MARKETING-62 (PATCH xóa danh sách con khi bỏ trống, thứ tự ưu tiên giá research-facts), SAAS-70 (quyền saas:view/custom_branding) và MOBILE-54 (push test trả HTTP 200 thay vì 503 như tài liệu) |
| `QA46-0036` | **P3** | `NORMAL` | `VISUAL` | `/audit; /customers; /products; /finance; /decisions; /scenarios; /assistant` | `Mới (QA-46A)` | Các lỗi hoàn thiện giao diện nhỏ: ô Tài khoản trên /audit in lặp 'admin\nadmin', bảng /customers dính số '0' với '0,00%', chiều cao <select> trên /products lệch ô input, và ô ngày hiện dd/mm/yyyy mặc định trình duyệt |
| `QA46-0037` | **P3** | `NA` | `FUNCTIONAL` | `Backend / Tooling / BFF` | `V45-0021` | Kịch bản scripts/verify-gemini-sdk-offline.py lỗi ModuleNotFoundError ('google') trên .venv chuẩn, và check.ps1 / ci.yml chưa đưa kiểm thử Mobile (apps/mobile) cùng compose.lakehouse-iceberg.yml vào cổng tự động |
| `QA46-0038` | **P3** | `NA` | `PERFORMANCE` | `Backend / Tooling / BFF` | `V45-0022` | Bài kiểm thử tests/ai/test_launcher_env.py đặt ngưỡng subprocess 15s nhạy tải CPU khi chạy gộp toàn bộ 372 pytest, và thiếu 'type': 'module' gây cảnh báo Node trên apps/web & apps/mobile |
| `QA46-0039` | **P3** | `NA` | `FUNCTIONAL` | `Backend / Tooling / BFF` | `V45-0023` | Các điểm hoàn thiện nhỏ ở BFF (không chuyển tiếp User-Agent, dư 2 rule GET tĩnh), ml/router.py (sai tên thuộc tính platform_job_worker, ngược dấu signed_bias), định dạng số âm rút gọn formatCompactVnd, ReportsScreen.tsx (total_rows) và thông báo lỗi đăng xuất khi thu gọn Sidebar |

---

## Chi Tiết Từng Phát Hiện

### QA46-0001 — [P0 | BUSINESS | UI: NA] Chuyển kho, kiểm kê và điều chỉnh tồn (STOCK-28) chưa kết chuyển/điều chỉnh bể giá vốn bình quân trong FINANCE-31
- **Route / Trạng thái:** `/inventory -> /finance` — Chuyển kho & nhận hàng / Định giá tồn kho
- **Vai trò / Khung hình:** `admin/manager (tenant default_retail)` | `1440x900` | **Nguồn gốc:** `V45-0001`
- **Thực tế quan sát:** Số lượng tồn tại Kho 2 tăng đúng nhưng bể giá vốn bình quân tại Kho 2 không được kết chuyển từ Kho 1, làm lệch giá vốn khi bán tại Kho 2.
- **Kỳ vọng chuẩn:** Giá trị vốn kết chuyển theo số lượng nhận thực tế; tổng giá trị hàng thuộc sở hữu toàn chuỗi bảo toàn không lệch.
- **Giả thuyết nguyên nhân gốc:** services/api/app/modules/inventory/service.py updates StockBalance/StockLedgerEntry without invoking finance cost-pool transfer/adjustment hooks.
- **Hướng sửa đề xuất cho QA-46B (`Backend Inventory & Finance Engineer`):** Cập nhật nguyên tử bể giá vốn bình quân gia quyền khi dispatch/receive transfer và khi chốt stocktake/adjustment dương/âm trong cùng transaction DB.
- **Điều kiện nghiệm thu đóng lỗi:** Chuyển 2 đơn vị giá vốn 70.000 ₫ từ Kho 1 sang Kho 2 bảo toàn tổng giá trị tồn toàn chuỗi và cập nhật đúng unit cost tại Kho 2.
- **Bằng chứng:** `evidence/w3_inventory_desktop.png`, `evidence/w3_finance_desktop.png`

### QA46-0002 — [P1 | SECURITY | UI: HIGH] Trình nhập CSV bán hàng (/sales) bỏ lọt ô công thức độc hại bắt đầu bằng '=' ('=CMD|...'), dù giao diện công bố 'Ô công thức Excel được chặn mặc định'
- **Route / Trạng thái:** `/sales` — Nhập CSV / Excel lịch sử — Bước 2 Xem trước & Kiểm tra lỗi
- **Vai trò / Khung hình:** `admin/manager` | `1440x900` | **Nguồn gốc:** `V45-0018`
- **Thực tế quan sát:** Chỉ Dòng 3 (số lượng âm -3) bị bắt lỗi; Dòng 2 chứa '=CMD|...' được tính là 'Dòng hợp lệ: 1' và không xuất hiện trong errors.csv.
- **Kỳ vọng chuẩn:** Cả các tiền tố công thức nguy hiểm ('=', '+', '-', '@') trong .csv lẫn .xlsx đều phải bị gắn lỗi FORMULA_INJECTION và chặn Commit.
- **Giả thuyết nguyên nhân gốc:** CSV parser path checks numeric/required fields while Excel formula inspection only checks openpyxl data_type == 'f', missing string prefixes '=', '+', '-', '@' on CSV/text cells.
- **Hướng sửa đề xuất cho QA-46B (`Backend Data/Security Engineer`):** Áp dụng bộ lọc tiền tố công thức ('=', '+', '-', '@', tab/CR-prefixed formulas) thống nhất cho mọi cột chuỗi ở cả .csv và .xlsx trong sales import validator.
- **Điều kiện nghiệm thu đóng lỗi:** Tải lại qa46_bad_sales.csv phải báo Dòng lỗi: 2, Dòng hợp lệ: 0, liệt kê lỗi công thức ở Dòng 2 và khóa nút Xác nhận nhập dữ liệu.
- **Bằng chứng:** `evidence/w3_sales_csv_bad_validation.png`

### QA46-0003 — [P1 | FUNCTIONAL | UI: CRITICAL] Lỗi hủy fetch lần đầu dưới React StrictMode làm liệt hoàn toàn /analytics trên khung Skeleton, treo lần mở đầu của /dashboard & /sources desktop, và hủy chuyển kỳ hạn 14N/30N trên D12
- **Route / Trạng thái:** `/analytics; /dashboard; /sources` — Initial Mount & D12 Horizon Switch
- **Vai trò / Khung hình:** `all_roles` | `1440x900` | **Nguồn gốc:** `V45-0024`
- **Thực tế quan sát:** /analytics kẹt vĩnh viễn ở <AnalyticsSkeleton /> (0 nút trong <main>, 0 request hoàn tất); /dashboard hủy 5 request đầu (net::ERR_ABORTED) phải bấm 'Tải lại'; /sources desktop treo 2 khối xám rỗng; D12 14N/30N bị abort.
- **Kỳ vọng chuẩn:** Mọi màn hình phải tự động hoàn tất tải dữ liệu lần đầu mà không cần bấm 'Tải lại' thủ công; /analytics hiển thị đầy đủ bộ lọc, biểu đồ và mục tiêu KPI.
- **Giả thuyết nguyên nhân gốc:** useEffect cleanup aborts shared AbortController ref or fails to reset inFlight/mounted guard during StrictMode double-invocation, leaving loading=true forever.
- **Hướng sửa đề xuất cho QA-46B (`Frontend Lead Engineer`):** Tạo AbortController cục bộ riêng cho từng lần chạy effect, trong catch bỏ qua AbortError mà không khóa cờ tải của lượt mount thứ hai, và luôn đặt lại trạng thái tải hợp lệ.
- **Điều kiện nghiệm thu đóng lỗi:** Mở mới /analytics, /dashboard, /sources tải dữ liệu ngay trong <2s không cần bấm Tải lại; chuyển 7N/14N/30N trên D12 cập nhật ngay.
- **Bằng chứng:** `evidence/w1b_analytics_bricked_skeleton_v45_0024.png`, `evidence/w1b_dashboard_initial_skeleton_v45_0024.png`, `evidence/w5a_sources_desktop.png`

### QA46-0004 — [P1 | VISUAL | UI: CRITICAL] Ba phân hệ cốt lõi (/inventory, /alerts, /knowledge) thiếu layout.tsx (AppSectionLayout): mất hoàn toàn Sidebar & Header khi đã đăng nhập và lộ màn hình lỗi/8x401 khi chưa đăng nhập
- **Route / Trạng thái:** `/inventory; /alerts; /knowledge` — Authenticated Shell & Unauthenticated Entry
- **Vai trò / Khung hình:** `public & all authenticated roles` | `1440x900;375x812` | **Nguồn gốc:** `V45-0002`
- **Thực tế quan sát:** Khi đã đăng nhập, cả 3 trang mất hoàn toàn Sidebar & Top Header (/knowledge còn không có thẻ <h1>); khi chưa đăng nhập, /alerts báo sai lỗi thiếu quyền RBAC với 0 liên kết thoát, /inventory bắn 8 request 401 liên tiếp, /knowledge lặp nút Thử lại.
- **Kỳ vọng chuẩn:** Khi chưa đăng nhập phải chuyển hướng sạch về /login; khi đã đăng nhập phải bọc trong AppShell có Sidebar, Header, chuông thông báo và thẻ <h1> chuẩn.
- **Giả thuyết nguyên nhân gốc:** apps/web/src/app/{alerts,inventory,knowledge}/ lack layout.tsx wrapping children in AppSectionLayout / server session check.
- **Hướng sửa đề xuất cho QA-46B (`Frontend Shell Engineer`):** Bổ sung layout.tsx dùng AppSectionLayout kèm tiêu đề trang thống nhất cho /alerts, /inventory, /knowledge và chuẩn hóa thẻ <h1> trên /knowledge.
- **Điều kiện nghiệm thu đóng lỗi:** Chưa đăng nhập mở 3 route đều redirect 307/302 về /login; đã đăng nhập hiển thị đầy đủ AppShell Sidebar + Header trên cả desktop & mobile.
- **Bằng chứng:** `evidence/w1a_unauth_alerts_misleading_rbac_bug.png`, `evidence/w1a_unauth_inventory_no_shell_8x401_bug.png`, `evidence/w1a_unauth_knowledge_no_shell_bug.png`, `evidence/w3_inventory_desktop.png`, `evidence/w4_alerts_desktop.png`, `evidence/w4_knowledge_desktop.png`

### QA46-0005 — [P1 | VISUAL | UI: CRITICAL] 55 vị trí dùng lớp màu Tailwind v4 không tồn tại trong @theme (bg-surface-muted, bg-warning, bg-danger, text-danger, border-danger, text-success) làm mất thanh hạn mức tổ chức và nền tab/cảnh báo
- **Route / Trạng thái:** `/organization; /dashboard; /assistant` — Tab Quản trị tổ chức & Cô lập + Inactive Tabs + Error Banners
- **Vai trò / Khung hình:** `admin/manager` | `1440x900;375x812` | **Nguồn gốc:** `Phát hiện trực tiếp mới tại QA-46A`
- **Thực tế quan sát:** Cả 6 token không được khai báo trong @theme của globals.css nên tính ra rgba(0, 0, 0, 0) trong suốt hoàn toàn: các mục 0/30, 0/150 trắng trơn vô hình; 1/10, 5/200 lơ lửng vạch xanh nhỏ không rãnh; 4 nút tab phụ trên /organization mất nền.
- **Kỳ vọng chuẩn:** Thanh tiến trình hạn mức phải có rãnh nền xám rõ ràng và đổi màu vàng/đỏ khi đạt 80%/100%; các nút tab không chọn và khung lỗi có nền/viền đúng token.
- **Giả thuyết nguyên nhân gốc:** apps/web/src/app/globals.css defines --color-surface-subtle, --color-warning-fg/bg, --color-danger-fg/bg, --color-success-fg/bg, but components reference non-existent bg-surface-muted, bg-warning, bg-danger, text-danger, border-danger, text-success (55 occurrences).
- **Hướng sửa đề xuất cho QA-46B (`Design System & Frontend Engineer`):** Định nghĩa đầy đủ alias semantic tokens trong @theme của globals.css và chuẩn hóa 55 vị trí trong tenant-governance-panel.tsx, organization-view.tsx, branch-performance-card.tsx, assistant-agent-workflows-panel.tsx.
- **Điều kiện nghiệm thu đóng lỗi:** Mọi thanh hạn mức trên /organization hiển thị rõ rãnh nền và màu cảnh báo đạt tương phản >=3:1; 0 lớp màu semantic nào tính ra rgba(0,0,0,0).
- **Bằng chứng:** `evidence/w5a_organization_tenant_quota.png`, `evidence/w5a_organization_desktop.png`, `evidence/w5a_organization_mobile_375.png`, `agents/ui_visual_token_audit.md`

### QA46-0006 — [P1 | ACCESSIBILITY | UI: HIGH] Vi phạm độ tương phản WCAG AA trên chữ phụ, placeholder, trục biểu đồ và đường dữ liệu màu vàng #F59E0B trên nền sáng
- **Route / Trạng thái:** `Global (/login, /dashboard, /forecasting)` — Subtitles, Placeholders, Axis Ticks & Tab 2 Forecast Series
- **Vai trò / Khung hình:** `all_roles` | `1440x900` | **Nguồn gốc:** `Phát hiện trực tiếp mới tại QA-46A`
- **Thực tế quan sát:** text-neutral-400 chỉ đạt 2.52:1; nhãn trục #94a3b8 đạt 2.56:1; placeholder đạt 3.23–3.55:1; text-neutral-500 trên surface-subtle đạt 4.21:1; series #F59E0B trên nền trắng chỉ đạt 2.15:1 (trong khi token chuẩn chart-accent #B45309 đạt 5.02:1).
- **Kỳ vọng chuẩn:** Chữ thường đạt tối thiểu 4.5:1; thành phần đồ họa/đường biểu đồ đạt tối thiểu 3.0:1 theo WCAG 2.1 AA và DESIGN_SYSTEM.md.
- **Giả thuyết nguyên nhân gốc:** Direct use of Tailwind neutral-400 / slate-400 / raw #F59E0B hex instead of semantic --color-text-muted (#475569 / #64748B validated) and --color-chart-accent (#B45309).
- **Hướng sửa đề xuất cho QA-46B (`Design System & Chart Engineer`):** Nâng màu chữ phụ/nhãn trục/placeholder lên đạt >=4.5:1 và đổi series biểu đồ #F59E0B trên nền sáng sang #B45309 hoặc có viền đậm >=3:1.
- **Điều kiện nghiệm thu đóng lỗi:** Kiểm định tự động & thủ công xác nhận chữ thường >=4.5:1 và các series biểu đồ >=3.0:1 trên nền sáng.
- **Bằng chứng:** `evidence/w4_forecasting_desktop.png`, `evidence/w1a_login_1440x900.png`, `agents/ui_visual_token_audit.md`

### QA46-0007 — [P1 | ACCESSIBILITY | UI: HIGH] Khiếm khuyết điều hướng bàn phím & nhãn trợ năng: 22/23 modal/drawer thiếu bẫy tiêu điểm Tab, 7 hộp thoại bỏ qua phím Escape, 5 bảng dữ liệu không mở được bằng bàn phím, và 9 ô OIDC/ABAC trên /settings không có label
- **Route / Trạng thái:** `/dashboard; /products; /settings; /sales; /reports` — Modals, Drawers, Data Tables & /settings Tab 5
- **Vai trò / Khung hình:** `all_roles` | `1440x900` | **Nguồn gốc:** `Phát hiện trực tiếp mới tại QA-46A`
- **Thực tế quan sát:** DashboardBuilderDrawer & CreateProductModal không đóng khi nhấn Escape; 22/23 overlay lọt Tab ra nền sau; 5 bảng dùng <tr onClick> không nhận focus bàn phím; 9 ô nhập/select OIDC & ABAC ở cuối /settings Tab 5 hoàn toàn không có <label> hay aria-label.
- **Kỳ vọng chuẩn:** Mọi modal/drawer phải khóa vòng lặp Tab, đóng bằng Escape, trả lại focus về nút mở; dòng bảng có thể kích hoạt bằng Enter/Space; 100% input/select có label tường minh.
- **Giả thuyết nguyên nhân gốc:** Custom div-based modals/drawers built without shared accessible Dialog primitive; OIDC/ABAC inline grid inputs rendered with bare placeholders/selects and no <label htmlFor>.
- **Hướng sửa đề xuất cho QA-46B (`Frontend Accessibility Engineer`):** Chuẩn hóa hook/component Modal & Drawer có focus-trap + Escape + focus-restore + aria-label cho nút icon; gắn <label htmlFor> cho cả 9 trường OIDC/ABAC; thêm nút hành động hoặc tabIndex={0}+onKeyDown cho dòng bảng clickable.
- **Điều kiện nghiệm thu đóng lỗi:** 100% modal/drawer đóng bằng Escape và giữ vòng Tab; 0 ô form thiếu nhãn trên /settings; mọi chi tiết dòng bảng mở được bằng bàn phím.
- **Bằng chứng:** `evidence/w1b_dashboard_builder_drawer.png`, `evidence/w2_products_modal_neg_price_and_clip.png`, `evidence/w5b_settings_oidc_abac.png`, `agents/ui_visual_token_audit.md`

### QA46-0008 — [P1 | DATA | UI: HIGH] Lệch đồng bộ số liệu trên /dashboard: D08 bỏ qua bộ lọc chi nhánh, D09 giữ số tổng khi lọc chip kênh bán, và DashboardSnapshotModal hiển thị 0 tồn khả dụng / 0 bất thường so với 4.039 / 49 thực tế
- **Route / Trạng thái:** `/dashboard` — D08 Donut, D09 Channel Chips & DashboardSnapshotModal
- **Vai trò / Khung hình:** `admin/manager/analyst/viewer` | `1440x900` | **Nguồn gốc:** `V45-0012`
- **Thực tế quan sát:** D08 không truyền locationId; văn bản thân thẻ D09 vẫn ghi 4.618.756.400 ₫ khi đang lọc kênh Giao hàng; DashboardSnapshotModal hiển thị 'Khả dụng: 0 · Đang vận chuyển: 0 · Tổng sở hữu: 4.039', '0 bất thường' (so với 49 thực tế), chỉ lưu 11/17 khối và nút thùng rác thiếu aria-label.
- **Kỳ vọng chuẩn:** Mọi khối trên /dashboard và bản chụp điều hành phải phản ánh đồng nhất bộ lọc và số liệu thực tế đang hiển thị.
- **Giả thuyết nguyên nhân gốc:** Category breakdown query drops locationId; D09 prose binds to unfiltered total; snapshot serializer reads wrong nested field names for sellable stock & anomaly count.
- **Hướng sửa đề xuất cho QA-46B (`Frontend & Analytics API Engineer`):** Truyền đồng bộ locationId/channel vào D08 & D09; sửa ánh xạ trường sellable_quantity (4.039) và anomaly_total (49) trong DashboardSnapshotModal cùng aria-label cho nút xóa.
- **Điều kiện nghiệm thu đóng lỗi:** Bản chụp mới trên /dashboard khớp 100% tồn khả dụng 4.039 và 49 sự kiện bất thường; lọc chi nhánh/kênh cập nhật đồng bộ D08 và D09.
- **Bằng chứng:** `evidence/w1b_dashboard_snapshot_modal_mismatch.png`, `evidence/w1b_dashboard_d08_donut_tooltip_zindex_overlap.png`

### QA46-0009 — [P1 | FUNCTIONAL | UI: NA] 5 điểm lệch hợp đồng API /api/v1 trong ứng dụng Mobile (apps/mobile) gây lỗi 404/422 trên Cảnh báo, Phê duyệt quyết định, Trợ lý AI và kẹt bước nhập mã MFA TOTP
- **Route / Trạng thái:** `apps/mobile -> /api/v1` — Mobile Shared API Calls
- **Vai trò / Khung hình:** `all_mobile_roles` | `1440x900` | **Nguồn gốc:** `V45-0003`
- **Thực tế quan sát:** 3 đường dẫn trả 404 Not Found, approve/reject trả 422 extra_forbidden (decision_note/rejection_reason), và màn hình MFA không hiển thị ô nhập mã TOTP (bị che khuất trong unit test do mock fetchImpl).
- **Kỳ vọng chuẩn:** Mobile gọi đúng /alerts/events/{id}/read, /alerts/events/{id}/triage, /ai/conversations/{id}/messages, gửi decision_reason cho approve/reject và mở khung nhập mã MFA dựa trên mfa_required === true.
- **Giả thuyết nguyên nhân gốc:** Confirmed in source & runtime reproducer.
- **Hướng sửa đề xuất cho QA-46B (`Mobile API Engineer`):** Sửa tại module tương ứng ở Phase 2 (QA-46B) kèm regression test.
- **Điều kiện nghiệm thu đóng lỗi:** Chạy lại reproducer của VERIFY-45 và kiểm tra lại trên trình duyệt Antigravity đạt PASS.
- **Bằng chứng:** `docs/qa/VERIFY-45/V45_20261128_1320/FINDINGS.md#V45-0003`

### QA46-0010 — [P1 | FUNCTIONAL | UI: NA] Phê duyệt yêu cầu cấp quyền phạm vi chi nhánh (LOCATION_SCOPE) trong IDENTITY-68 gây lỗi máy chủ HTTP 500 và thu hồi quyền không gỡ UserLocationMembership
- **Route / Trạng thái:** `/settings` — Tab Yêu cầu quyền (LOCATION_SCOPE approval)
- **Vai trò / Khung hình:** `admin` | `1440x900` | **Nguồn gốc:** `V45-0004`
- **Thực tế quan sát:** decide_access_request khởi tạo UserLocationMembership với tham số không tồn tại assigned_by_user_id (cột đúng là granted_by_user_id) và thiếu source_namespace NOT NULL, ném TypeError -> HTTP 500; hàm revoke_access_request không thu hồi các chi nhánh đã cấp và expires_at chưa được kiểm tra tự động.
- **Kỳ vọng chuẩn:** HTTP 200 tạo/kích hoạt bản ghi UserLocationMembership hợp lệ và gỡ/vô hiệu hóa khi gọi /revoke hoặc khi quá hạn expires_at.
- **Giả thuyết nguyên nhân gốc:** Confirmed in source & runtime reproducer.
- **Hướng sửa đề xuất cho QA-46B (`Backend Identity Engineer`):** Sửa tại module tương ứng ở Phase 2 (QA-46B) kèm regression test.
- **Điều kiện nghiệm thu đóng lỗi:** Chạy lại reproducer của VERIFY-45 và kiểm tra lại trên trình duyệt Antigravity đạt PASS.
- **Bằng chứng:** `docs/qa/VERIFY-45/V45_20261128_1320/FINDINGS.md#V45-0004`

### QA46-0011 — [P1 | SECURITY | UI: HIGH] Tự nâng gói thuê bao qua PATCH /api/v1/tenant/admin/tenants/{id} bỏ qua quyền saas:manage, không tạo bảng kê thanh toán và thiếu kiểm tra assert_tenant_entitlement trên AI Agents / Simulation / CDC
- **Route / Trạng thái:** `/organization` — Tab 4 Quản trị tổ chức & PATCH /tenant/admin
- **Vai trò / Khung hình:** `manager/tenant_admin` | `1440x900` | **Nguồn gốc:** `V45-0005`
- **Thực tế quan sát:** update_tenant ghi đè trực tiếp sub.plan_id sang ENTERPRISE mà không cần saas:manage hay hóa đơn; đồng thời các router /ai/agents/*, /simulation/* và /sources/* (CDC) chưa gọi assert_tenant_entitlement. Trên giao diện /organization Tab 4 (w5b_rbac_manager_view.png), tài khoản qa46_manager còn bị hiển thị nhãn 'Vai trò tổ chức: Quản trị viên tổ chức' kèm các nút quản trị tổ chức.
- **Kỳ vọng chuẩn:** Mọi thay đổi gói thuê bao phải đi qua dịch vụ SaaS có kiểm quyền saas:manage, đặt lại live_billing_verified=False, đồng bộ hạn mức và áp assert_tenant_entitlement đồng nhất trên các phân hệ cao cấp.
- **Giả thuyết nguyên nhân gốc:** Confirmed in source & runtime reproducer.
- **Hướng sửa đề xuất cho QA-46B (`Backend Tenant/SaaS Engineer`):** Sửa tại module tương ứng ở Phase 2 (QA-46B) kèm regression test.
- **Điều kiện nghiệm thu đóng lỗi:** Chạy lại reproducer của VERIFY-45 và kiểm tra lại trên trình duyệt Antigravity đạt PASS.
- **Bằng chứng:** `evidence/w5b_rbac_manager_view.png`

### QA46-0012 — [P1 | SECURITY | UI: NA] Cô lập đa tổ chức (TENANT-69) chưa gắn kết đầy đủ sang Lịch tác vụ (JOBS-58), danh sách chia sẻ Dashboard, hạn mức max_locations (ORG-45) và các module dùng chung default_retail
- **Route / Trạng thái:** `/organization; /jobs; /scenarios` — Cross-Tenant Schedules & Shareable Users
- **Vai trò / Khung hình:** `multi-tenant` | `1440x900` | **Nguồn gốc:** `V45-0006`
- **Thực tế quan sát:** JobSchedule/SalesImportJob chưa gắn TenantResourceBinding; dashboard shareable_users và org/audit user lists truy vấn AuthUser toàn cục; create_org_location chưa gọi enforce_tenant_quota/bind_resource_to_tenant; các module phân tích dùng chung source_namespace mặc định khi tạo tenant mới không tách namespace riêng.
- **Kỳ vọng chuẩn:** Mọi tài nguyên và danh bạ người dùng trong ngữ cảnh Tenant B chỉ hiển thị thành viên/tài nguyên thuộc Tenant B; tạo chi nhánh phải kiểm tra hạn mức max_locations.
- **Giả thuyết nguyên nhân gốc:** Confirmed in source & runtime reproducer.
- **Hướng sửa đề xuất cho QA-46B (`Backend Platform Engineer`):** Sửa tại module tương ứng ở Phase 2 (QA-46B) kèm regression test.
- **Điều kiện nghiệm thu đóng lỗi:** Chạy lại reproducer của VERIFY-45 và kiểm tra lại trên trình duyệt Antigravity đạt PASS.
- **Bằng chứng:** `docs/qa/VERIFY-45/V45_20261128_1320/FINDINGS.md#V45-0006`

### QA46-0013 — [P1 | DATA | UI: NA] Cổng chặn chất lượng dữ liệu của ANOMALY-49 bị fail-open do sai tên thuộc tính (ce.status) và đồng bộ cảnh báo tự động ALERTS-36 cho Chất lượng dữ liệu / Trôi dự báo bị câm do lỗi đối số ngầm
- **Route / Trạng thái:** `/anomalies` — Data Quality Gate (ce.status typo)
- **Vai trò / Khung hình:** `admin/analyst` | `1440x900` | **Nguồn gốc:** `V45-0007`
- **Thực tế quan sát:** anomalies/service.py:179 đọc ce.status (schema thực tế là compliance_status) gây AttributeError bị except nuốt và đặt lại has_halted_batch=False; alerts/service.py:827 truyền thừa current_user=sys_user vào get_quality_overview gây TypeError bị except nuốt, còn dòng 967 kiểm tra mã trạng thái không tồn tại ('DRIFT_DETECTED'/'SOURCE_OUTDATED').
- **Kỳ vọng chuẩn:** ANOMALY-49 chặn phát hiện bất thường kinh doanh khi pipeline đang lỗi/vi phạm hợp đồng (pipeline_gate_blocked=True); ALERTS-36 sinh sự kiện cảnh báo chất lượng dữ liệu và trôi mô hình tương ứng.
- **Giả thuyết nguyên nhân gốc:** Confirmed in source & runtime reproducer.
- **Hướng sửa đề xuất cho QA-46B (`Backend ML/Anomaly Engineer`):** Sửa tại module tương ứng ở Phase 2 (QA-46B) kèm regression test.
- **Điều kiện nghiệm thu đóng lỗi:** Chạy lại reproducer của VERIFY-45 và kiểm tra lại trên trình duyệt Antigravity đạt PASS.
- **Bằng chứng:** `docs/qa/VERIFY-45/V45_20261128_1320/FINDINGS.md#V45-0007`

### QA46-0014 — [P1 | SECURITY | UI: NA] Rò rỉ số liệu toàn chuỗi cho tài khoản giới hạn chi nhánh (SCOPED) trên công cụ AI giám sát dự báo (khi có >=2 chi nhánh) và một số endpoint đọc/ghi của Products, Sales Imports, Lakehouse, Quality, Recommender & Experiments
- **Route / Trạng thái:** `/assistant` — AI Monitoring Tool under SCOPED multi-branch user
- **Vai trò / Khung hình:** `scoped_manager_analyst` | `1440x900` | **Nguồn gốc:** `V45-0008`
- **Thực tế quan sát:** Khi SCOPED có >=2 chi nhánh, _resolve_effective_location_id trả None khiến công cụ giám sát dự báo đọc 'overall'; một số endpoint danh mục/lô nhập/lakehouse legacy chưa áp bộ lọc UserLocationScope.
- **Kỳ vọng chuẩn:** Tài khoản SCOPED chỉ nhận tổng hợp trong tập allowed_location_ids và không thể tạo chi nhánh mới hoặc sửa quy tắc gợi ý cấp toàn chuỗi.
- **Giả thuyết nguyên nhân gốc:** Confirmed in source & runtime reproducer.
- **Hướng sửa đề xuất cho QA-46B (`Backend AI Engineer`):** Sửa tại module tương ứng ở Phase 2 (QA-46B) kèm regression test.
- **Điều kiện nghiệm thu đóng lỗi:** Chạy lại reproducer của VERIFY-45 và kiểm tra lại trên trình duyệt Antigravity đạt PASS.
- **Bằng chứng:** `docs/qa/VERIFY-45/V45_20261128_1320/FINDINGS.md#V45-0008`

### QA46-0015 — [P1 | SECURITY | UI: NA] Endpoint cũ POST /api/v1/ai/insights (đang gắn trên /decisions và /reports) đi vòng qua toàn bộ quản trị LLMOPS-60 (hạn mức, ngân sách, bộ nhớ đệm, EvidenceLedger) và bộ tiền kiểm verifier.py chặn nhầm câu hỏi Marketing đã triển khai
- **Route / Trạng thái:** `/decisions; /reports` — Legacy POST /api/v1/ai/insights bypasses EvidenceLedger & quotas
- **Vai trò / Khung hình:** `admin/manager/analyst` | `1440x900` | **Nguồn gốc:** `V45-0009`
- **Thực tế quan sát:** POST /api/v1/ai/insights gọi thẳng provider không ghi AiUsageEvent hay kiểm tra EvidenceLedger; _UNAVAILABLE_DOMAIN_PATTERNS trong verifier.py vẫn giữ danh sách từ khóa cấm từ giai đoạn trước Đợt G/H.
- **Kỳ vọng chuẩn:** Mọi lượt gọi sinh văn bản AI đều được ghi nhận token/chi phí, áp hạn mức LLMOPS-60 và đối chiếu số học; các câu hỏi về chiến dịch khuyến mãi/lợi nhuận gộp/đơn mua hàng đã có công cụ phải được phép truy vấn.
- **Giả thuyết nguyên nhân gốc:** Confirmed in source & runtime reproducer.
- **Hướng sửa đề xuất cho QA-46B (`Backend AI Governance Engineer`):** Sửa tại module tương ứng ở Phase 2 (QA-46B) kèm regression test.
- **Điều kiện nghiệm thu đóng lỗi:** Chạy lại reproducer của VERIFY-45 và kiểm tra lại trên trình duyệt Antigravity đạt PASS.
- **Bằng chứng:** `docs/qa/VERIFY-45/V45_20261128_1320/FINDINGS.md#V45-0009`

### QA46-0016 — [P1 | BUSINESS | UI: NA] Lỗi tính toán và ghim phiên chụp trong SIMULATION-66 / DECISION-50 / REPLENISH-34: import sai tên module làm tắt phát hiện phiên chụp cũ, nhân đôi tồn dư kho cho trong Monte Carlo đa điểm, bỏ qua window_days trong kỳ nền đề xuất và cho phép vượt trần tồn dư khi chỉnh tay
- **Route / Trạng thái:** `/scenarios; /decisions; /replenishment` — Snapshot pinning & solver/proposal edge cases
- **Vai trò / Khung hình:** `admin/manager` | `1440x900` | **Nguồn gốc:** `V45-0010`
- **Thực tế quan sát:** is_snapshot_stale luôn False trên chi tiết nghiên cứu mô phỏng; kho cho vẫn giữ 100% tồn khi mô phỏng bán hàng; baseline_revenue_vnd lấy lũy kế toàn lịch sử; adjust_replenishment_plan chỉ kiểm tra tồn dư từng dòng đơn lẻ.
- **Kỳ vọng chuẩn:** _resolve_active_gold_snapshot_id đọc đúng app.data_pipeline.gold_manifest; Monte Carlo trừ tồn xuất điều chuyển tại kho cho; kỳ nền DecisionProposal lọc đúng window_days; chỉnh tay kế hoạch bổ sung kiểm tra tổng điều chuyển theo từng (kho cho, sản phẩm).
- **Giả thuyết nguyên nhân gốc:** Confirmed in source & runtime reproducer.
- **Hướng sửa đề xuất cho QA-46B (`Backend Decision/Simulation Engineer`):** Sửa tại module tương ứng ở Phase 2 (QA-46B) kèm regression test.
- **Điều kiện nghiệm thu đóng lỗi:** Chạy lại reproducer của VERIFY-45 và kiểm tra lại trên trình duyệt Antigravity đạt PASS.
- **Bằng chứng:** `docs/qa/VERIFY-45/V45_20261128_1320/FINDINGS.md#V45-0010`

### QA46-0017 — [P1 | BUSINESS | UI: NA] Lỗi nghiệp vụ khuyến mãi, thống kê nhân quả và đồng thuận dữ liệu khách hàng trong MARKETING-62, CAUSAL-64, CUSTOMER-38 và RECOMMEND-63
- **Route / Trạng thái:** `/marketing; /experiments; /customers` — Promo stacking, causal edge cases & consent boundaries
- **Vai trò / Khung hình:** `admin/manager/analyst` | `1440x900` | **Nguồn gốc:** `V45-0011`
- **Thực tế quan sát:** Ghi nhận chiến dịch ở POS bỏ qua kiểm tra phạm vi mục tiêu/trần; DiD tính phương sai 4 ô độc lập không cụm và lệch chỉ số mảng CUPED khi có giá trị null; mask_pii_by_default=False lộ PII hàng loạt không ghi audit và coi UNKNOWN_LEGACY như đã đồng thuận.
- **Kỳ vọng chuẩn:** POS và preview dùng chung bộ kiểm tra điều kiện & phân khúc RFM thực, EXCLUSIVE_NO_STACK tôn trọng thứ tự ưu tiên; DID_PANEL_CLUSTER tính sai số chuẩn cụm theo cửa hàng + hiệu ứng cố định và căn thẳng biến đồng hành CUPED; mở khóa PII luôn qua ABAC + ghi kiểm toán, cá nhân hóa chỉ chạy khi consent_status == 'ANALYTICS_OPT_IN'.
- **Giả thuyết nguyên nhân gốc:** Confirmed in source & runtime reproducer.
- **Hướng sửa đề xuất cho QA-46B (`Backend Growth/Analytics Engineer`):** Sửa tại module tương ứng ở Phase 2 (QA-46B) kèm regression test.
- **Điều kiện nghiệm thu đóng lỗi:** Chạy lại reproducer của VERIFY-45 và kiểm tra lại trên trình duyệt Antigravity đạt PASS.
- **Bằng chứng:** `docs/qa/VERIFY-45/V45_20261128_1320/FINDINGS.md#V45-0011`

### QA46-0018 — [P2 | CHART | UI: HIGH] Lỗi hiển thị Tooltip biểu đồ Recharts: chữ tâm Donut D08 đè lên hộp tooltip trắng, tooltip /forecasting dính chữ sau dấu hai chấm, và biểu đồ tần suất Monte Carlo thiếu ký hiệu '₫'
- **Route / Trạng thái:** `/dashboard; /forecasting; /scenarios` — D08 Donut, Forecast Chart & Monte Carlo Histogram
- **Vai trò / Khung hình:** `all_roles` | `1440x900` | **Nguồn gốc:** `Phát hiện trực tiếp mới tại QA-46A`
- **Thực tế quan sát:** Chữ SVG 'Tổng kỳ 4,6 tỷ' nằm đè lên trên hộp tooltip trắng của D08; tooltip /forecasting in dính 'Doanh thu thực tế:6.608.300 ₫'; trục ngang tooltip Monte Carlo in '58.113.771' thiếu '₫'.
- **Kỳ vọng chuẩn:** Hộp tooltip nổi trên mọi nhãn SVG, có khoảng trắng chuẩn sau dấu ':' và hiển thị rõ đơn vị '₫' cho các mốc doanh thu.
- **Giả thuyết nguyên nhân gốc:** Center overlay div/text in D08 has higher stacking context than .recharts-tooltip-wrapper; missing space in formatter string on /forecasting; raw number bin label in Monte Carlo histogram.
- **Hướng sửa đề xuất cho QA-46B (`Chart/UI Engineer`):** Đặt z-index cao hơn cho wrapper tooltip của D08 (hoặc pointer-events-none + z-0 cho nhãn tâm), thêm khoảng cách sau ':' ở /forecasting và định dạng VND cho nhãn mốc Monte Carlo.
- **Điều kiện nghiệm thu đóng lỗi:** Hover mọi lát của D08 không bị chữ tâm đè lên tooltip; tooltip /forecasting và /scenarios định dạng chuẩn tiếng Việt có '₫'.
- **Bằng chứng:** `evidence/w1b_dashboard_d08_donut_tooltip_zindex_overlap.png`, `evidence/w4_forecasting_desktop.png`, `evidence/w4_scenarios_desktop.png`

### QA46-0019 — [P2 | VISUAL | UI: HIGH] Thanh Header dính (sticky) tự rớt dòng thứ 2 ở 1440x900 gây cắt mép nội dung khi cuộn, đè lên nút CTA chính trên /sales mobile 375x812, và Sidebar cắt cụt 3 nhãn phân hệ
- **Route / Trạng thái:** `AppShell (/sales, /finance, /assistant, /organization)` — Sticky Top Header & Left Sidebar
- **Vai trò / Khung hình:** `authenticated` | `1440x900;375x812` | **Nguồn gốc:** `Phát hiện trực tiếp mới tại QA-46A`
- **Thực tế quan sát:** Ở 1440x900, chuông (26) và nút người dùng rớt xuống dòng thứ 2 làm tăng chiều cao Header và cắt ngang dòng đầu khi cuộn (/finance, /assistant); ở 375x812 trên /sales, Header đè lên nút 'Tạo đơn bán mới'; Sidebar cắt chữ 'Mua hàng & nhà cung ...', 'Khách hàng & phân nh...', 'Khuyến mãi & chiến dị...'.
- **Kỳ vọng chuẩn:** Header giữ gọn chiều cao ổn định, không che nội dung khi cuộn và không đè nút CTA trên mobile; nhãn Sidebar hiển thị trọn nghĩa.
- **Giả thuyết nguyên nhân gốc:** Too many verbose status pills rendered inline in top banner without responsive compaction; sidebar width/label copy slightly exceeds single-line budget.
- **Hướng sửa đề xuất cho QA-46B (`Frontend Layout Engineer`):** Gộp gọn các huy hiệu trạng thái trên Header ở <=1440px và <=640px, đồng bộ bù chiều cao vùng cuộn dưới sticky header, và rút gọn tự nhiên 3 nhãn điều hướng Sidebar.
- **Điều kiện nghiệm thu đóng lỗi:** Ở 1440x900 cụm huy hiệu + chuông + tài khoản nằm gọn trên 1 hàng; ở 375x812 không đè bất kỳ nút hành động nào; Sidebar không cắt chữ vô nghĩa.
- **Bằng chứng:** `evidence/w2_sales_mobile_375x812_header_overlap.png`, `evidence/w3_finance_desktop.png`, `evidence/w4_assistant_desktop.png`, `evidence/w5a_organization_desktop.png`

### QA46-0020 — [P2 | VISUAL | UI: HIGH] Cắt mất dấu tiếng Việt, ký hiệu tiền tệ và chữ tiêu đề/placeholder trên nhiều thẻ KPI, bảng và ô nhập (/marketing, /sales, /customers, /products, /assistant)
- **Route / Trạng thái:** `/marketing; /sales; /customers; /products; /assistant` — KPI Cards, Filter Selects, Table Headers & Inputs
- **Vai trò / Khung hình:** `all_roles` | `1440x900;375x812` | **Nguồn gốc:** `Phát hiện trực tiếp mới tại QA-46A`
- **Thực tế quan sát:** (1) /marketing cắt 'Chưa đủ giá vốn' thành 'Chưa đủ giá von'; (2) /sales cắt mép ký hiệu '₫' ở thẻ Tổng doanh thu và bó hẹp ô Kênh bán; (3) /customers cắt tiêu đề cột 'Tra cứu' thành 'Tra cı'; (4) modal /products cắt placeholder 'Để trống nếu chưc...'; (5) <textarea> trên /assistant 375x812 bị tràn placeholder sinh thanh cuộn dọc.
- **Kỳ vọng chuẩn:** Không có chữ tiếng Việt nào bị cắt mất dấu thanh/dấu mũ, không cắt ký hiệu '₫', tiêu đề cột hoặc sinh thanh cuộn dọc trong ô nhập trống.
- **Giả thuyết nguyên nhân gốc:** Fixed text-2xl/nowrap/overflow-hidden inside narrow 4-col/5-col cards, tight table padding without whitespace-nowrap, and multi-sentence placeholder inside fixed rows=2/3 textarea.
- **Hướng sửa đề xuất cho QA-46B (`Frontend UI Polish Engineer`):** Dùng cỡ chữ linh hoạt (clamp/text-xl) cho chuỗi trạng thái dài trên thẻ KPI, nới độ rộng select Kênh bán & cột Tra cứu, rút gọn placeholder ngắn gọn đúng chuẩn UX.
- **Điều kiện nghiệm thu đóng lỗi:** Chữ 'Chưa đủ giá vốn', '4.618.756.400 ₫', 'Tra cứu' hiển thị trọn vẹn ở 1440x900 và 1280x800; <textarea> trống trên mobile không hiện thanh cuộn.
- **Bằng chứng:** `evidence/w5a_marketing_desktop.png`, `evidence/w5a_customers_desktop.png`, `evidence/w2_products_modal_neg_price_and_clip.png`, `evidence/w4_assistant_mobile_375.png`

### QA46-0021 — [P2 | VISUAL | UI: HIGH] Lưới 2 cột trên /dashboard kéo giãn chiều cao thẻ không đồng đều (items-stretch + h-full) tạo khoảng trắng chết 300–430px bên trong các thẻ ngắn
- **Route / Trạng thái:** `/dashboard` — 2-Column Widget Grid (dashboard-view.tsx:4726)
- **Vai trò / Khung hình:** `all_roles` | `1920x1080;1440x900` | **Nguồn gốc:** `Phát hiện trực tiếp mới tại QA-46A`
- **Thực tế quan sát:** Do ép items-stretch + flex-1 + h-full trên 12 thẻ con có lượng nội dung lệch nhau, thẻ ít dữ liệu bị kéo dài để lộ 300–430px nền trắng rỗng.
- **Kỳ vọng chuẩn:** Các thẻ có bố cục cân đối, mật độ thông tin hài hòa, không để mảng trắng rỗng hàng trăm pixel giữa thẻ.
- **Giả thuyết nguyên nhân gốc:** dashboard-view.tsx pairs tall analytical tables/charts with compact summary cards inside equal-height flex/grid stretch containers.
- **Hướng sửa đề xuất cho QA-46B (`Principal UI/Dashboard Engineer`):** Ghép cặp các thẻ có chiều cao tương đồng vào cùng hàng hoặc dùng items-start / bố cục cột độc lập để loại bỏ khoảng trắng rỗng lớn.
- **Điều kiện nghiệm thu đóng lỗi:** Không còn thẻ nào trên /dashboard desktop có vùng trắng rỗng vô ích >120px.
- **Bằng chứng:** `evidence/w1b_dashboard_d06_hover_tooltip_and_header_wrap.png`, `agents/ui_visual_token_audit.md`

### QA46-0022 — [P2 | UX | UI: NORMAL] Trang /jobs chớp hiển thị dữ liệu sai ('Chưa xuất bản', 'Chưa có bản dự báo') trong ~1,7 giây đầu trước khi API trả về mốc thật
- **Route / Trạng thái:** `/jobs` — Initial Loading State of Top 4 KPI Cards
- **Vai trò / Khung hình:** `admin/manager/analyst` | `1440x900` | **Nguồn gốc:** `Phát hiện trực tiếp mới tại QA-46A`
- **Thực tế quan sát:** 4 ô đầu trang hiện chữ 'Chưa xuất bản' và 'Chưa có bản dự báo' trong ~1,73s rồi mới nhảy sang '03:38 24/11/2026' và '03:39 24/11/2026'.
- **Kỳ vọng chuẩn:** Trong lúc đang tải API lần đầu, 4 ô chỉ số phải hiển thị thanh skeleton đồng bộ, không hiển thị văn bản khẳng định chưa xuất bản.
- **Giả thuyết nguyên nhân gốc:** Summary strip renders fallback null-state strings when data === null && loading === true instead of checking loading first.
- **Hướng sửa đề xuất cho QA-46B (`Frontend Engineer`):** Hiển thị skeleton shimmer cho 4 ô tóm tắt trên /jobs khi isLoading === true và chưa có dữ liệu lần đầu.
- **Điều kiện nghiệm thu đóng lỗi:** Mở /jobs không còn chớp dòng chữ 'Chưa xuất bản' trước khi dữ liệu tải xong.
- **Bằng chứng:** `evidence/w5b_jobs_desktop_initial_flash_bug.png`, `evidence/w5b_jobs_desktop.png`

### QA46-0023 — [P2 | UX | UI: NORMAL] Lộ mã kỹ thuật thô, cụm từ vi phạm quy tắc copy trung tính, lỗi chính tả lặp từ và trộn dấu thập phân tiếng Anh trên nhiều màn hình
- **Route / Trạng thái:** `/products; /dashboard; /inventory; /alerts; /organization; /replenishment; /scenarios; /ops; /jobs; /data-quality` — Copywriting, Location Codes & Number Formatting
- **Vai trò / Khung hình:** `all_roles` | `1440x900` | **Nguồn gốc:** `Phát hiện trực tiếp mới tại QA-46A`
- **Thực tế quan sát:** (1) products-view.tsx:670 ghi 'Nhập dữ liệu thật từ CSV'; (2) metric-definitions-drawer.tsx:281 lộ 'location_id'; (3) /inventory, /alerts, /organization in mã thô 'CỬA_HÀNG_AN_BÌNH', 'KHO_TRUNG_TÂM', 'UNKNOWN'; (4) /alerts Tab 3 lặp từ 'để kiểm kiểm kê'; (5) /replenishment in chữ 'cửa hàng...' cho dòng Kho trung tâm; (6) /scenarios giữ copy cũ nói chưa có sổ kho & khuyến mãi; (7) /ops, /jobs, /data-quality trộn dấu chấm thập phân ('312.5 ms', '8.0 giây', '115.9 giờ').
- **Kỳ vọng chuẩn:** 100% giao diện người dùng cuối dùng tiếng Việt chuẩn, trung tính (không dùng chữ 'dữ liệu thật'/'demo'/'mock'), không lộ mã cột/snake_case và thống nhất dấu phẩy thập phân tiếng Việt.
- **Giả thuyết nguyên nhân gốc:** Inconsistent localization helpers and stale Phase-02/early-wave copy strings left unrefreshed after Waves G–J.
- **Hướng sửa đề xuất cho QA-46B (`Frontend Localization & UX Engineer`):** Chuẩn hóa toàn bộ 7 nhóm chuỗi văn bản, ẩn/format mã đơn vị nội bộ và dùng Intl.NumberFormat('vi-VN') thống nhất cho thời lượng/độ trễ/giờ.
- **Điều kiện nghiệm thu đóng lỗi:** Quét tự động & kiểm tra trực quan xác nhận 0 mã SNAKE_CASE/location_id/từ cấm, sửa lỗi 'kiểm kiểm kê', cập nhật đúng copy /scenarios & /replenishment.
- **Bằng chứng:** `evidence/w3_inventory_desktop.png`, `evidence/w4_alerts_desktop.png`, `evidence/w4_scenarios_desktop.png`, `evidence/w5b_ops_desktop.png`, `evidence/w5b_data_quality_desktop.png`

### QA46-0024 — [P2 | UX | UI: NORMAL] Trang /replenishment kết xuất thẳng 360 dòng không phân trang (cao ~53.769px trên mobile), bật nút 'Lưu bản nháp' khi 0 dòng đề xuất & trống tiêu đề, và kẹt bộ lọc đơn vị khi đổi chế độ
- **Route / Trạng thái:** `/replenishment` — Tab Tính toán & Lập kế hoạch bổ sung
- **Vai trò / Khung hình:** `admin/manager/analyst` | `1440x900;375x812` | **Nguồn gốc:** `Phát hiện trực tiếp mới tại QA-46A`
- **Thực tế quan sát:** Bảng kết xuất toàn bộ 360 dòng cùng lúc (cao 53.769px ở 375px); nút 'Lưu bản nháp kế hoạch' vẫn sáng dù 0 dòng đề xuất và tiêu đề rỗng; chuyển về chế độ cửa hàng bị dính cứng 'Cửa hàng An Bình'.
- **Kỳ vọng chuẩn:** Bảng phân tích có phân trang (25/50 dòng/trang); nút Lưu bản nháp khóa khi chưa nhập tiêu đề hoặc 0 dòng đề xuất hợp lệ; đổi chế độ phạm vi không làm kẹt bộ lọc cửa hàng.
- **Giả thuyết nguyên nhân gốc:** Abstained lines table lacks pagination slice; draft button disabled condition omits title.trim() && actionableLines > 0; mode change handler leaves stale location filter.
- **Hướng sửa đề xuất cho QA-46B (`Frontend Replenishment Engineer`):** Thêm phân trang bảng phân tích /replenishment, khóa nút Lưu nháp khi thiếu điều kiện hợp lệ và khôi phục bộ lọc đơn vị đúng ngữ cảnh khi đổi chế độ.
- **Điều kiện nghiệm thu đóng lỗi:** Chiều cao trang hợp lý có phân trang 25/50 dòng; nút Lưu nháp khóa đúng điều kiện; chuyển qua lại chế độ chuỗi/kho giữ đúng bộ lọc.
- **Bằng chứng:** `evidence/w3_replenishment_desktop.png`, `evidence/w3_replenishment_mobile_375.png`, `evidence/w3_host_verified_replenishment_final.png`

### QA46-0025 — [P2 | UX | UI: NORMAL] Lỗi giữ trạng thái giao diện cũ trên /knowledge (còn thẻ kết quả sau khi xóa tài liệu), /alerts (tự đánh dấu đã đọc chỉ khi bấm xem trước) và /login (còn banner khôi phục xanh sau khi quay lại)
- **Route / Trạng thái:** `/knowledge; /alerts; /login` — State Reset & Preview Interactions
- **Vai trò / Khung hình:** `public & authenticated` | `1440x900;375x812` | **Nguồn gốc:** `Phát hiện trực tiếp mới tại QA-46A`
- **Thực tế quan sát:** /knowledge vẫn giữ nguyên các thẻ [T1]/[T2] của tài liệu đã xóa; /alerts tự giảm số chưa đọc 26->25 ngay khi bấm chọn dòng; /login giữ nguyên thông báo xanh của bước khôi phục trên form đăng nhập.
- **Kỳ vọng chuẩn:** Xóa tài liệu phải làm mới/dọn kết quả tìm kiếm liên quan; xem chi tiết cảnh báo tách bạch hoặc nêu rõ tự đánh dấu đọc; quay lại đăng nhập phải xóa thông báo của màn khôi phục và xóa lỗi cũ khi gõ lại.
- **Giả thuyết nguyên nhân gốc:** Missing state invalidation on delete/mode-switch and implicit mark-read side effect inside row selection handler.
- **Hướng sửa đề xuất cho QA-46B (`Frontend UX Engineer`):** Lọc bỏ hoặc chạy lại kết quả tìm kiếm sau khi xóa tài liệu trên /knowledge; xóa banner/error khi chuyển chế độ hoặc gõ lại trên /login; làm rõ hành vi đọc trên /alerts.
- **Điều kiện nghiệm thu đóng lỗi:** Xóa tài liệu trên /knowledge dọn ngay thẻ tìm kiếm cũ; quay lại /login sạch thông báo cũ.
- **Bằng chứng:** `evidence/w4_knowledge_mobile_375.png`, `evidence/w4_alerts_desktop.png`, `evidence/w1a_login_recovery_step2_anti_enum.png`

### QA46-0026 — [P2 | ACCESSIBILITY | UI: NORMAL] Lỗi cấu trúc ngữ nghĩa HTML & ARIA: trùng 2 thẻ <h1> trên 6 trang (/purchasing, /replenishment, /marketing, /experiments, /audit, /ops), lồng 2 thẻ <main> trên /products và thiếu role='tablist'/'tabpanel'
- **Route / Trạng thái:** `/purchasing; /replenishment; /marketing; /experiments; /audit; /ops; /products` — Document Landmarks & Tabs
- **Vai trò / Khung hình:** `all_roles` | `1440x900` | **Nguồn gốc:** `Phát hiện trực tiếp mới tại QA-46A`
- **Thực tế quan sát:** 6 trang kết xuất cả <h1> ở Header AppShell lẫn <h1> thứ hai trong <main>; /products lồng <main> bên trong <main> của AppShell và thiếu role='tabpanel'; /replenishment dùng nút thường thay vì tablist.
- **Kỳ vọng chuẩn:** Mỗi trang chỉ có đúng 1 thẻ <h1> và 1 thẻ <main>; các thanh chuyển phân mục dùng đúng mẫu ARIA tablist/tab/tabpanel.
- **Giả thuyết nguyên nhân gốc:** Page view components render their own hero <h1> and <main> even though AppShell already renders top banner <h1> and outer <main>.
- **Hướng sửa đề xuất cho QA-46B (`Frontend Semantic/A11y Engineer`):** Chuyển tiêu đề thẻ giới thiệu bên trong <main> sang <h2>, đổi <main> lồng nhau trên /products thành <div>/<section>, và bổ sung đầy đủ ARIA tablist/tabpanel.
- **Điều kiện nghiệm thu đóng lỗi:** Mỗi route đã đăng nhập có đúng 1 thẻ <h1> và 1 thẻ <main>.
- **Bằng chứng:** `evidence/w3_purchasing_desktop.png`, `evidence/w3_replenishment_desktop.png`, `evidence/w5a_marketing_desktop.png`, `evidence/w5a_experiments_desktop.png`, `evidence/w5b_audit_desktop.png`, `evidence/w5b_ops_desktop.png`

### QA46-0027 — [P2 | MOTION | UI: NORMAL] Cảnh báo Next.js 'uncached data accessed outside of <Suspense>' trên 8 tuyến làm nổi huy hiệu dev che khuất giao diện góc trái dưới, kèm 13 chuỗi biểu đồ thiếu kiểm soát chuyển động prefers-reduced-motion
- **Route / Trạng thái:** `/forecasting; /anomalies; /customers; /marketing; /product-recommendations; /experiments; /organization; /sources` — RSC Streaming Suspense & Chart Motion
- **Vai trò / Khung hình:** `all_roles` | `1440x900;375x812` | **Nguồn gốc:** `Phát hiện trực tiếp mới tại QA-46A`
- **Thực tế quan sát:** 8 tuyến phát cảnh báo uncached data ngoài <Suspense> làm bật huy hiệu 'N 1 Insight' đè lên chân Sidebar và đè chữ thẻ KPI/ô nhập ở góc dưới trái mobile; 13 series Recharts chưa tắt animation khi reduced-motion.
- **Kỳ vọng chuẩn:** Không phát sinh lỗi/cảnh báo truy cập dữ liệu ngoài <Suspense>; biểu đồ tắt hoạt ảnh quét lại khi người dùng bật prefers-reduced-motion: reduce.
- **Giả thuyết nguyên nhân gốc:** Async server checks/headers accessed in route trees without Suspense boundary; Recharts defaults to isAnimationActive={true} on 13 series.
- **Hướng sửa đề xuất cho QA-46B (`Frontend Platform & Motion Engineer`):** Bọc đúng ranh giới <Suspense> hoặc cấu hình dynamic phù hợp trên các route App Router và truyền isAnimationActive={false} (hoặc theo hook useReducedMotion) cho toàn bộ series Recharts.
- **Điều kiện nghiệm thu đóng lỗi:** 0 cảnh báo uncached data ngoài <Suspense> trên Console; tôn trọng đầy đủ prefers-reduced-motion: reduce.
- **Bằng chứng:** `evidence/w4_forecasting_desktop.png`, `evidence/w5a_organization_mobile_375.png`, `evidence/w3_inventory_mobile_375.png`, `agents/chart_and_motion_review.md`

### QA46-0028 — [P2 | FUNCTIONAL | UI: NA] Kiểm thử khôi phục cô lập (verify-restore) của AUDIT-67 lỗi HTTP 500 trên gói sao lưu không kèm phân vùng xác thực (include_auth_partition=False) do thiếu 46 cột khóa ngoại auth_users
- **Route / Trạng thái:** `/audit` — Tab 4 Sao lưu & Khôi phục thử (verify-restore)
- **Vai trò / Khung hình:** `admin` | `1440x900` | **Nguồn gốc:** `V45-0013`
- **Thực tế quan sát:** backup.py chỉ quét 12 tên cột cố định, bỏ sót 46 cột FK (như proposer_user_id, received_by_user_id, requested_by_user_id), dẫn tới lỗi ForeignKeyViolation -> HTTP 500 (schema tạm audit_restore_* vẫn được dọn sạch an toàn).
- **Kỳ vọng chuẩn:** verify-restore tự động dò mọi cột ForeignKey('auth_users.id') từ Base.metadata để tạo dòng stub không hoạt động và khôi phục thành công HTTP 200.
- **Giả thuyết nguyên nhân gốc:** Confirmed in source & runtime.
- **Hướng sửa đề xuất cho QA-46B (`Backend Audit/DR Engineer`):** Khắc phục trong đợt QA-46B và bổ sung kiểm thử hồi quy.
- **Điều kiện nghiệm thu đóng lỗi:** Kiểm thử lại đạt PASS.
- **Bằng chứng:** `docs/qa/VERIFY-45/V45_20261128_1320/FINDINGS.md#V45-0013`

### QA46-0029 — [P2 | SECURITY | UI: NA] AGENT-61 thiếu kiểm tra lại quyền truy cập tài liệu trích dẫn khi đọc lại phiên cũ, vẫn tạo đề xuất hành động khi bị chặn sai lệch số học, thiếu enforce_tenant_quota và thiếu 4 công cụ Đợt H trong CUSTOM_BOUNDED_GOAL
- **Route / Trạng thái:** `/assistant` — Tab 2 Quy trình tự động (historical session citation ACL)
- **Vai trò / Khung hình:** `scoped_roles` | `1440x900` | **Nguồn gốc:** `V45-0014`
- **Thực tế quan sát:** agent_service.py trả nguyên JSON trích dẫn đã lưu, vẫn tạo đề xuất PENDING_APPROVAL khi bị chặn sai số học, chưa gọi enforce_tenant_quota và thiếu 4 công cụ mới trong role_map của CUSTOM_BOUNDED_GOAL.
- **Kỳ vọng chuẩn:** Đọc lại lượt chạy phải lọc lại trích dẫn qua recheck_document_citations_access_in_tx; không sinh đề xuất hành động khi câu trả lời bị chặn sai số; áp hạn mức AI của tenant và ánh xạ đủ 11 công cụ đọc.
- **Giả thuyết nguyên nhân gốc:** Confirmed in source & runtime.
- **Hướng sửa đề xuất cho QA-46B (`Backend AI/RAG Engineer`):** Khắc phục trong đợt QA-46B và bổ sung kiểm thử hồi quy.
- **Điều kiện nghiệm thu đóng lỗi:** Kiểm thử lại đạt PASS.
- **Bằng chứng:** `docs/qa/VERIFY-45/V45_20261128_1320/FINDINGS.md#V45-0014`

### QA46-0030 — [P2 | DATA | UI: NA] Lỗi đường dẫn lặp namespace trong ANOMALY-49, hằng số cứng 0.80 độ phủ thực nghiệm phân tầng DQ và lỗi đọc meta.validation_metrics trong MODEL-48, cùng thứ tự chia cold-start theo doanh thu trong FORECAST-65
- **Route / Trạng thái:** `/anomalies; /forecasting` — Namespace path & hierarchical coverage metadata
- **Vai trò / Khung hình:** `admin/analyst` | `1440x900` | **Nguồn gốc:** `V45-0015`
- **Thực tế quan sát:** Đường dẫn lặp hai lần source_namespace; median_empirical_coverage gán cứng 0.80; meta.validation_metrics ném AttributeError làm legacy_root_model luôn None; cold-start duyệt theo thứ tự doanh thu toàn kỳ.
- **Kỳ vọng chuẩn:** Artifact bất thường lưu đúng data/models/<ns>/anomalies/runs; median_empirical_coverage tính từ dữ liệu thực nghiệm từng tầng; legacy_root_model đọc đúng chỉ số validation; cold-start tách mặt hàng trưởng thành/mới theo ngày mở bán.
- **Giả thuyết nguyên nhân gốc:** Confirmed in source & runtime.
- **Hướng sửa đề xuất cho QA-46B (`Backend ML Engineer`):** Khắc phục trong đợt QA-46B và bổ sung kiểm thử hồi quy.
- **Điều kiện nghiệm thu đóng lỗi:** Kiểm thử lại đạt PASS.
- **Bằng chứng:** `docs/qa/VERIFY-45/V45_20261128_1320/FINDINGS.md#V45-0015`

### QA46-0031 — [P2 | SECURITY | UI: NA] Chính sách bắt buộc MFA theo vai trò (require_mfa_for_roles) chưa chặn người dùng chưa kích hoạt MFA lúc đăng nhập, và enforce_abac_access mới chỉ gắn trên 2 router (audit, customers)
- **Route / Trạng thái:** `/settings` — Org policy require_mfa_for_roles enforcement
- **Vai trò / Khung hình:** `admin` | `1440x900` | **Nguồn gốc:** `V45-0016`
- **Thực tế quan sát:** Người dùng chưa bật MFA vẫn nhận phiên đăng nhập đầy đủ; quy tắc ABAC DENY cho ANALYTICS/FINANCE/REPORTS/OPS chỉ báo chặn trong công cụ mô phỏng /abac/evaluate nhưng chưa chặn trên các router tương ứng; đổi mật khẩu làm rơi cờ mfa_verified của phiên mới.
- **Kỳ vọng chuẩn:** Tài khoản thuộc vai trò bắt buộc MFA chưa kích hoạt MFA phải bị yêu cầu thiết lập MFA trước khi truy cập nghiệp vụ; quy tắc ABAC DENY có hiệu lực thực thi trên toàn bộ các miền đã khai báo.
- **Giả thuyết nguyên nhân gốc:** Confirmed in source & runtime.
- **Hướng sửa đề xuất cho QA-46B (`Backend Identity Engineer`):** Khắc phục trong đợt QA-46B và bổ sung kiểm thử hồi quy.
- **Điều kiện nghiệm thu đóng lỗi:** Kiểm thử lại đạt PASS.
- **Bằng chứng:** `docs/qa/VERIFY-45/V45_20261128_1320/FINDINGS.md#V45-0016`

### QA46-0032 — [P2 | DATA | UI: NA] Phiếu khách trả hàng (FINANCE-31) chưa đối soát ngược về SalesOrder/Gold Parquet phân tích, và công thức tổng tồn sở hữu / hàng đang đi đường chưa đồng nhất giữa các endpoint kho và nhãn thẻ UI
- **Route / Trạng thái:** `/finance -> /reports` — Customer returns reconciliation vs Gold gross metrics
- **Vai trò / Khung hình:** `admin/manager/analyst` | `1440x900` | **Nguồn gốc:** `V45-0017`
- **Thực tế quan sát:** workspace tính owned = on_hand + outbound_in_transit trong khi reconcile tính on_hand + inbound_in_transit, còn thẻ số 2 trên InventoryView hiển thị inbound_in_transit khiến phép cộng trên giao diện lệch tại kho xuất/nhận.
- **Kỳ vọng chuẩn:** Định nghĩa doanh thu gộp vs doanh thu thuần sau hoàn trả được hiển thị/đối soát rõ ràng; công thức tồn sở hữu = tồn tại quầy + hàng đang vận chuyển thống nhất một chiều giữa workspace, reconcile, overview-summary và chú thích UI.
- **Giả thuyết nguyên nhân gốc:** Confirmed in source & runtime.
- **Hướng sửa đề xuất cho QA-46B (`Backend Analytics/Finance Engineer`):** Khắc phục trong đợt QA-46B và bổ sung kiểm thử hồi quy.
- **Điều kiện nghiệm thu đóng lỗi:** Kiểm thử lại đạt PASS.
- **Bằng chứng:** `docs/qa/VERIFY-45/V45_20261128_1320/FINDINGS.md#V45-0017`

### QA46-0033 — [P2 | FUNCTIONAL | UI: NORMAL] Liên kết drill-down /sales?q=<danh_mục> trả về 0 dòng vì bộ lọc tìm kiếm đơn hàng bỏ qua cột category
- **Route / Trạng thái:** `/sales` — Search ?q=<category> from Dashboard drilldown returns 0 rows
- **Vai trò / Khung hình:** `admin/manager/analyst` | `1440x900` | **Nguồn gốc:** `V45-0018`
- **Thực tế quan sát:** xlsx_parser chỉ chặn dấu '=', parser CSV chưa chặn công thức trên cột chuỗi; SalesRepository.list_orders không tìm q trên cột category; price_sensitivity_series bỏ qua USER_DECLARED_RATIO.
- **Kỳ vọng chuẩn:** CSV/XLSX chặn/làm sạch đủ (=, +, -, @) ngay đầu vào; /sales hỗ trợ tham số lọc category và nhiều kênh; độ nhạy giá áp đúng hệ số co giãn người dùng khai báo và cập nhật trạng thái capability sau khi đã có kho/mua hàng/khuyến mãi.
- **Giả thuyết nguyên nhân gốc:** Confirmed in source & runtime.
- **Hướng sửa đề xuất cho QA-46B (`Backend/Frontend Sales Engineer`):** Khắc phục trong đợt QA-46B và bổ sung kiểm thử hồi quy.
- **Điều kiện nghiệm thu đóng lỗi:** Kiểm thử lại đạt PASS.
- **Bằng chứng:** `evidence/w2_sales_order_detail_drawer.png`

### QA46-0034 — [P2 | UX | UI: NORMAL] Chuyển đổi tổ chức (Tenant Switch) trên /dashboard làm khóa cứng ô chọn chi nhánh cho tới khi tải lại trang, để lại dữ liệu cũ ở một số thẻ phụ, và khối D10 / Modal chụp phiên chưa đồng bộ hết bộ lọc hoặc 6 widget mới
- **Route / Trạng thái:** `/dashboard` — Tenant switch locks branch selector until hard reload
- **Vai trò / Khung hình:** `multi-tenant` | `1440x900` | **Nguồn gốc:** `V45-0019`
- **Thực tế quan sát:** Ô lọc #dashboard-location-filter bị vô hiệu hóa sau khi đổi tenant cho đến khi F5; D10 gọi fetchRecommendationsOverview() không truyền bộ lọc; Snapshot Modal mới render 11/17 khối.
- **Kỳ vọng chuẩn:** Chuyển tổ chức tự động tải lại danh sách địa điểm và toàn bộ các thẻ phụ của tổ chức mới; D10 cập nhật theo bộ lọc; Snapshot Modal hiển thị đầy đủ 17 widget đã chụp.
- **Giả thuyết nguyên nhân gốc:** Confirmed in source & runtime.
- **Hướng sửa đề xuất cho QA-46B (`Frontend Dashboard Engineer`):** Khắc phục trong đợt QA-46B và bổ sung kiểm thử hồi quy.
- **Điều kiện nghiệm thu đóng lỗi:** Kiểm thử lại đạt PASS.
- **Bằng chứng:** `docs/qa/VERIFY-45/V45_20261128_1320/FINDINGS.md#V45-0019`

### QA46-0035 — [P2 | BUSINESS | UI: NA] Một số điểm lệch hợp đồng nhỏ ở PRODUCT-57 (chồng lấn ngày giữa 2 bảng giá cùng cấp, regex mã SKU chứa '/'), MARKETING-62 (PATCH xóa danh sách con khi bỏ trống, thứ tự ưu tiên giá research-facts), SAAS-70 (quyền saas:view/custom_branding) và MOBILE-54 (push test trả HTTP 200 thay vì 503 như tài liệu)
- **Route / Trạng thái:** `/products` — Tab 4 Bảng giá theo kỳ (overlapping effective dates)
- **Vai trò / Khung hình:** `admin/manager` | `1440x900` | **Nguồn gốc:** `V45-0020`
- **Thực tế quan sát:** Chồng lấn chỉ kiểm trong cùng price_list_id; PATCH ghi đè danh sách con khi None; custom_branding báo allowed=True cho manager nhưng PUT chặn 403 saas:manage; push/test-dispatch trả 200 thay vì 503.
- **Kỳ vọng chuẩn:** Kiểm tra chồng lấn bảng giá trên toàn bộ bảng giá hoạt động cùng phạm vi; PATCH giữ nguyên danh sách con khi trường là None; quyền hiển thị cờ custom_branding khớp quyền PUT; mã HTTP push test thống nhất giữa code và tài liệu.
- **Giả thuyết nguyên nhân gốc:** Confirmed in source & runtime.
- **Hướng sửa đề xuất cho QA-46B (`Backend Catalog Engineer`):** Khắc phục trong đợt QA-46B và bổ sung kiểm thử hồi quy.
- **Điều kiện nghiệm thu đóng lỗi:** Kiểm thử lại đạt PASS.
- **Bằng chứng:** `docs/qa/VERIFY-45/V45_20261128_1320/FINDINGS.md#V45-0020`

### QA46-0036 — [P3 | VISUAL | UI: NORMAL] Các lỗi hoàn thiện giao diện nhỏ: ô Tài khoản trên /audit in lặp 'admin\nadmin', bảng /customers dính số '0' với '0,00%', chiều cao <select> trên /products lệch ô input, và ô ngày hiện dd/mm/yyyy mặc định trình duyệt
- **Route / Trạng thái:** `/audit; /customers; /products; /finance; /decisions; /scenarios; /assistant` — Table Cells & Form Controls Polish
- **Vai trò / Khung hình:** `all_roles` | `1440x900` | **Nguồn gốc:** `Phát hiện trực tiếp mới tại QA-46A`
- **Thực tế quan sát:** Ô Tài khoản trên /audit in 'admin' hai dòng giống hệt nhau; ô 0 khách dính sát 0,00%; chiều cao <select> trên /products cao hơn ô tìm kiếm kế bên.
- **Kỳ vọng chuẩn:** Hiển thị gọn một dòng định danh hoặc phân biệt rõ tên hiển thị vs @username; khoảng cách số và chiều cao ô chọn đồng nhất.
- **Giả thuyết nguyên nhân gốc:** Actor display_name equals username ('admin') without deduping subtitle; missing gap/block separator in zero-count cell; mismatched py-2.5 vs h-10 classes.
- **Hướng sửa đề xuất cho QA-46B (`Frontend UI Polish Engineer`):** Ẩn dòng phụ khi username trùng display_name trên /audit, tách dòng rõ trong bảng /customers và đồng bộ chiều cao h-10 cho tất cả input/select.
- **Điều kiện nghiệm thu đóng lỗi:** Cột Tài khoản trên /audit không lặp 2 dòng giống nhau; chiều cao các ô lọc bằng nhau trên toàn hệ thống.
- **Bằng chứng:** `evidence/w5b_audit_desktop.png`, `evidence/w5a_customers_desktop.png`, `evidence/w3_finance_desktop.png`

### QA46-0037 — [P3 | FUNCTIONAL | UI: NA] Kịch bản scripts/verify-gemini-sdk-offline.py lỗi ModuleNotFoundError ('google') trên .venv chuẩn, và check.ps1 / ci.yml chưa đưa kiểm thử Mobile (apps/mobile) cùng compose.lakehouse-iceberg.yml vào cổng tự động
- **Route / Trạng thái:** `Backend / Tooling / BFF` — Verification & Hygiene
- **Vai trò / Khung hình:** `developer/ops` | `NA` | **Nguồn gốc:** `V45-0021`
- **Thực tế quan sát:** Import cứng from google import genai ở đầu tệp làm crash kịch bản; check.ps1 và ci.yml mới kiểm tra services/api và apps/web.
- **Kỳ vọng chuẩn:** Kịch bản kiểm tra offline xử lý an toàn trường hợp dùng cổng OpenAI-compatible không cài google-genai; check.ps1 và ci.yml chạy cả unit/typecheck cho apps/mobile và kiểm tra cú pháp compose.lakehouse-iceberg.yml.
- **Giả thuyết nguyên nhân gốc:** Confirmed in VERIFY-45.
- **Hướng sửa đề xuất cho QA-46B (`Platform/Tooling Engineer`):** Xử lý trong đợt QA-46B.
- **Điều kiện nghiệm thu đóng lỗi:** Chạy lại đạt PASS ổn định.
- **Bằng chứng:** `docs/qa/VERIFY-45/V45_20261128_1320/FINDINGS.md#V45-0021`

### QA46-0038 — [P3 | PERFORMANCE | UI: NA] Bài kiểm thử tests/ai/test_launcher_env.py đặt ngưỡng subprocess 15s nhạy tải CPU khi chạy gộp toàn bộ 372 pytest, và thiếu 'type': 'module' gây cảnh báo Node trên apps/web & apps/mobile
- **Route / Trạng thái:** `Backend / Tooling / BFF` — Verification & Hygiene
- **Vai trò / Khung hình:** `developer/ops` | `NA` | **Nguồn gốc:** `V45-0022`
- **Thực tế quan sát:** timeout_seconds = 15.0 quá sát khi đĩa/CPU bận; Node in cảnh báo MODULE_TYPELESS_PACKAGE_JSON khi chạy tệp .mjs.
- **Kỳ vọng chuẩn:** Timeout khởi chạy subprocess kiểm thử đủ biên độ an toàn cho cold import trên Windows (ví dụ 45s) và unit test Node không phát cảnh báo MODULE_TYPELESS_PACKAGE_JSON.
- **Giả thuyết nguyên nhân gốc:** Confirmed in VERIFY-45.
- **Hướng sửa đề xuất cho QA-46B (`Platform/Tooling Engineer`):** Xử lý trong đợt QA-46B.
- **Điều kiện nghiệm thu đóng lỗi:** Chạy lại đạt PASS ổn định.
- **Bằng chứng:** `docs/qa/VERIFY-45/V45_20261128_1320/FINDINGS.md#V45-0022`

### QA46-0039 — [P3 | FUNCTIONAL | UI: NA] Các điểm hoàn thiện nhỏ ở BFF (không chuyển tiếp User-Agent, dư 2 rule GET tĩnh), ml/router.py (sai tên thuộc tính platform_job_worker, ngược dấu signed_bias), định dạng số âm rút gọn formatCompactVnd, ReportsScreen.tsx (total_rows) và thông báo lỗi đăng xuất khi thu gọn Sidebar
- **Route / Trạng thái:** `Backend / Tooling / BFF` — Verification & Hygiene
- **Vai trò / Khung hình:** `developer/ops` | `NA` | **Nguồn gốc:** `V45-0023`
- **Thực tế quan sát:** Các chi tiết hiển thị/thuộc tính phụ trên chưa đồng bộ hoàn toàn nhưng không làm sai lệch luồng dữ liệu chính.
- **Kỳ vọng chuẩn:** BFF chuyển tiếp User-Agent đã làm sạch; ml/router.py gọi đúng request.app.state.platform_worker; thống nhất quy ước dấu sai số có hướng; formatCompactVnd dùng Math.abs(amount); ReportsScreen.tsx đọc đúng trường total; hiển thị lỗi đăng xuất cả khi thu gọn thanh bên.
- **Giả thuyết nguyên nhân gốc:** Confirmed in VERIFY-45.
- **Hướng sửa đề xuất cho QA-46B (`Platform/Tooling Engineer`):** Xử lý trong đợt QA-46B.
- **Điều kiện nghiệm thu đóng lỗi:** Chạy lại đạt PASS ổn định.
- **Bằng chứng:** `docs/qa/VERIFY-45/V45_20261128_1320/FINDINGS.md#V45-0023`
