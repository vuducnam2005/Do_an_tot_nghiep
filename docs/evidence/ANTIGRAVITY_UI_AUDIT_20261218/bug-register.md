# Sổ Đăng Ký Lỗi Giao Diện & Nghiệp Vụ (Bug Register) — `ANTIGRAVITY_AUDIT_20261218_F9A4C2`

- **Ngày thực hiện:** `2026-12-18`
- **Mã phiên kiểm thử cô lập:** `ANTIGRAVITY_AUDIT_20261218_F9A4C2` (`AG-AUDIT-F9A4C2`)
- **Môi trường kiểm thử trực tiếp:**
  - Storefront: `https://shop.ducnamdev.site`
  - Retail & Website Admin: `https://retail.ducnamdev.site`
- **Công cụ điều khiển trình duyệt:** Antigravity Built-in Webview Browser Subagent (`216` bước thao tác trực tiếp trên cửa sổ trình duyệt) kết hợp Playwright Chromium `1255` đa kích thước màn hình (`1440×900`, `1280×800`, `768×1024`, `390×844`, `375×812`) — tổng cộng **`224` ảnh chụp thực tế**.
- **Chính sách bảo mật:** Toàn bộ mật khẩu, token, cookie, CSRF và thông tin liên hệ cá nhân thật đã được che/loại bỏ khỏi báo cáo và ảnh chụp.
- **Trạng thái khắc phục Phase C (`2026-12-18`):** Toàn bộ `26/26` mục (`BUG-UI-001` .. `BUG-UI-026`) đã được triển khai, kiểm thử (`pytest`, `lint`, `typecheck`, `build`) và nghiệm thu trực tiếp trên `https://shop.ducnamdev.site` và `https://retail.ducnamdev.site` (`release 20261218-ui-polish`, lưu ảnh đối chiếu tại `screenshots/before-after/`).

---

## Tổng Quan Theo Mức Độ & Phân Loại

### 1. Thống kê theo mức độ nghiêm trọng
| Mức độ | Số lượng | Ghi chú |
|---|---:|---|
| **Critical** | **0** | Không phát hiện lỗi mất dữ liệu thật, rò rỉ chéo tài khoản/chi nhánh hay sai lệch tiền thanh toán |
| **High** | **4** | Chặn chọn sản phẩm mới trên `/inventory`, quá tải `503`/`22s` khi tải hàng loạt thumbnail, `502` thoáng qua dưới tải cao, pre-check nhầm chi nhánh khi tạo `branch_manager` |
| **Medium** | **15** | Cắt chữ thanh tab/bộ lọc ở `1440×900`, gãy dòng số tiền `₫` và badge 3 dòng, skeleton tồn dư hoặc che sidebar, chặn hoàn toàn chat AI khi doanh thu = 0, xung đột FK `ON DELETE SET NULL` với trigger bất biến `central_audit_events`, v.v. |
| **Low** | **7** | Lỗi dấu câu tiếng Việt, CSP chặn beacon Cloudflare, abort video nền khi chuyển trang, lặp chữ/mật độ chữ dày đặc, nút chế độ tối mâu thuẫn `light only` |
| **Tổng cộng** | **26** | Đầy đủ bước tái hiện, ảnh chụp thực tế và file/component đề xuất sửa |

### 2. Thống kê theo 13 nhóm phân loại bắt buộc
| Phân loại bắt buộc | Số lỗi | Mã lỗi ghi nhận |
|---|---:|---|
| Lỗi làm mất dữ liệu | `0` | Không phát hiện (đối soát bảo toàn 100% `4.833` SKU và `3.671.875` tồn kho) |
| Lỗi sai quyền | `2` | `BUG-UI-004`, `BUG-UI-026` *(UX pre-check chi nhánh Cầu Giấy khi tạo thành viên; xung đột FK `auth_users` với trigger append-only `central_audit_events`)* |
| Lỗi sai giá hoặc tổng tiền | `0` | Không phát hiện (giá gốc `30.000 ₫` -> Sale `-20%` `24.000 ₫` × `2` = `48.000 ₫` và QR khớp 100%) |
| Lỗi sai tồn kho | `1` | `BUG-UI-001` *(Form kiểm kê/chứng từ trên `/inventory` không chọn được sản phẩm mới chưa có dòng `stock_balances`)* |
| Lỗi thanh toán | `0` | Không phát hiện (QR MB khớp tổng tiền, `"Tôi đã chuyển khoản"` giữ đúng trạng thái chờ đối soát, `0 ₫` thu nhầm) |
| Lỗi giao diện | `7` | `BUG-UI-005`, `BUG-UI-006`, `BUG-UI-007`, `BUG-UI-008`, `BUG-UI-009`, `BUG-UI-014`, `BUG-UI-020` |
| Lỗi responsive | `4` | `BUG-UI-010`, `BUG-UI-011`, `BUG-UI-012`, `BUG-UI-013` |
| Lỗi hiệu năng | `4` | `BUG-UI-002`, `BUG-UI-003`, `BUG-UI-015`, `BUG-UI-016` |
| Lỗi accessibility | `2` | `BUG-UI-017`, `BUG-UI-018` |
| Lỗi thông báo/chat | `2` | `BUG-UI-019`, `BUG-UI-021` |
| Lỗi bản đồ | `1` | `BUG-UI-022` |
| Lỗi media/ảnh | `1` | `BUG-UI-023` |
| Lỗi copy tiếng Việt & mật độ chữ | `2` | `BUG-UI-024`, `BUG-UI-025` |

---

## Chi Tiết Từng Lỗi

### `BUG-UI-001` — Form Kiểm kê & Chứng từ kho trên `/inventory` chỉ nạp sản phẩm từ trang 1 `balances`, chặn cấp tồn cho sản phẩm mới
- **Mức độ:** `High`
- **Phân loại:** Lỗi sai tồn kho (luồng nhập/kiểm kê UI)
- **URL:** `https://retail.ducnamdev.site/inventory` (tab `Kiểm kê, hủy hỏng & mở sổ` và `Chuyển kho & nhận hàng`)
- **Vai trò tài khoản:** `admin`
- **Kích thước viewport:** `1440×900` (tái hiện trên mọi viewport)
- **Điều kiện trước khi lỗi:** Vừa tạo mới một sản phẩm hợp lệ trong danh mục chung (ví dụ `AG-AUDIT-F9A4C2-SKU01`, trạng thái `"Chưa phân bổ kho"`, chưa có bản ghi trong `stock_balances` hoặc nằm ở trang `>= 2`).
- **Các bước tái hiện:**
  1. Tạo sản phẩm mới từ `/website-admin` hoặc `/products`.
  2. Mở `/inventory`, chuyển sang tab `Kiểm kê, hủy hỏng & mở sổ`.
  3. Bấm `Tạo phiên kiểm kê` (`[data-testid="toggle-create-stocktake-btn"]`) và mở ô `Sản phẩm kiểm đếm` (`[data-testid="stocktake-product-select"]`).
- **Kết quả mong đợi:** Tìm kiếm và chọn được bất kỳ sản phẩm `ACTIVE` nào trong `4.833+` SKU (kể cả SKU mới chưa có dòng `stock_balances`) để lập phiếu kiểm kê khởi tạo tồn theo chi nhánh.
- **Kết quả thực tế:** Thẻ `<select>` chỉ lấy danh sách `distinctProducts` trích từ prop `balances` của trang 1 hiện tại (`10–20` SKU đầu tiên như `DA22-P-0090..0093`), không có ô tìm kiếm từ máy chủ nên không thể chọn sản phẩm mới tạo hay các sản phẩm ở trang sau.
- **Console error:** Không có console error.
- **API/status code liên quan:** `GET /api/v1/inventory/balances?page=1&page_size=20` (`200 OK`) — API `POST /api/v1/inventory/stocktakes` hoạt động tốt (`201 Created`) nhưng UI không cho chọn mã SKU ngoài trang 1.
- **Screenshot:** `screenshots/desktop/retail_inventory_inv-tab-operations__1440x900__tab_active__20261218T071209Z__ANTIGRAVITY_AUDIT_20261218_F9A4C2.png`
- **Component hoặc route nghi ngờ:** `apps/web/src/components/inventory/inventory-stocktakes-docs-tab.tsx` (dòng `73–83` `distinctProducts`) và `apps/web/src/components/inventory/inventory-transfers-tab.tsx`.
- **Tần suất tái hiện:** `100%` (luôn xảy ra).
- **Đề xuất hướng sửa:** Thay `<select>` tĩnh bằng combobox tìm kiếm bất đồng bộ gọi `GET /api/v1/products?q=...&page_size=20` (có debounce `250ms`) để chọn được mọi SKU `ACTIVE` kể cả SKU chưa có dòng số dư kho.
- **Trạng thái:** `Verified` *(Đã sửa & nghiệm thu trực tiếp ở Phase C — `2026-12-18`)*

---

### `BUG-UI-002` — Tải đồng loạt ảnh thumbnail quản trị gây nghẽn hàng đợi tới `22 giây` và trả `HTTP 503`
- **Mức độ:** `High`
- **Phân loại:** Lỗi hiệu năng & Lỗi media/ảnh
- **URL:** `https://retail.ducnamdev.site/website-admin` (mục `Sản phẩm & Danh mục`, `Ảnh & Kiểm tra dữ liệu`) và `/products`
- **Vai trò tài khoản:** `admin`
- **Kích thước viewport:** `1440×900`, `1280×800`, `768×1024`, `390×844`, `375×812`
- **Điều kiện trước khi lỗi:** Container `retail_ai_api` chạy với giới hạn `NanoCpus = 1.25 vCPU` theo performance override; trang hiển thị danh sách hàng chục ảnh thumbnail qua route proxy Next.js.
- **Các bước tái hiện:**
  1. Đăng nhập `admin`, mở `/products` rồi chuyển sang `/website-admin` (`Sản phẩm & Danh mục` và `Ảnh & Kiểm tra dữ liệu`).
  2. Quan sát tab Network cho các request `GET /api/v1/commerce/admin/media/{mediaId}/thumb`.
- **Kết quả mong đợi:** Ảnh thumbnail WebP tĩnh phản hồi `< 300ms` có `Cache-Control` và không bị lỗi `503`.
- **Kết quả thực tế:** Khi hàng chục thumbnail bắn đồng thời qua Next.js BFF -> FastAPI `FileResponse`, hàng đợi kéo dài tới `21.800 – 22.024 ms` và phát sinh `5` request trả `HTTP 503 Service Unavailable`.
- **Console error:** `Failed to load resource: the server responded with a status of 503 ()`
- **API/status code liên quan:** `GET /api/v1/commerce/admin/media/cmed_*/thumb` (`503` cho 5 ảnh; `200` sau `~22.000ms` cho hơn 20 ảnh).
- **Screenshot:** `screenshots/desktop/wa_website_admin_media__1440x900__normal__20261218T071408Z__ANTIGRAVITY_AUDIT_20261218_F9A4C2.png`
- **Component hoặc route nghi ngờ:** `apps/web/src/app/api/v1/commerce/admin/media/[mediaId]/[variant]/route.ts`, `apps/web/src/components/website-admin/products-panel.tsx` (`loading="lazy"`, `decoding="async"` và header `Cache-Control: private, max-age=3600, immutable`).
- **Tần suất tái hiện:** Thường xuyên (`~70%`) khi chuyển nhanh giữa các bảng nhiều ảnh.
- **Đề xuất hướng sửa:** Bổ sung `loading="lazy" decoding="async"` trên toàn bộ thẻ `<img>` trong bảng sản phẩm/media, thêm `Cache-Control` hợp lệ theo `sha256`/ETag trên endpoint `thumb`, và giảm số dòng có ảnh tải tức thì trên khung nhìn đầu.
- **Trạng thái:** `Verified` *(Đã sửa & nghiệm thu trực tiếp ở Phase C — `2026-12-18`)*

---

### `BUG-UI-003` — Lỗi `HTTP 502 Bad Gateway` thoáng qua trên `/api/v1/messages/presence/heartbeat` và `/api/v1/ai/*` khi chuyển trang liên tục dưới giới hạn `1.25 vCPU`
- **Mức độ:** `High`
- **Phân loại:** Lỗi hiệu năng
- **URL:** `https://retail.ducnamdev.site/scenarios` (khi điều hướng nhanh qua chuỗi các phân hệ nặng `/ops` -> `/lakehouse` -> `/scenarios`)
- **Vai trò tài khoản:** `admin`
- **Kích thước viewport:** `1440×900`
- **Điều kiện trước khi lỗi:** Các trang trước đó vừa kích hoạt nhiều truy vấn DuckDB/Parquet và đồng thời giữ kết nối SSE `/api/v1/messages/stream` + polling heartbeat.
- **Các bước tái hiện:**
  1. Duyệt liên tiếp qua `/analytics` -> `/reports` -> `/forecasting` -> `/ops` -> `/lakehouse` -> `/scenarios`.
  2. Quan sát Network log tại thời điểm worker FastAPI đang bận xử lý truy vấn tổng hợp.
- **Kết quả mong đợi:** Các endpoint nhẹ như `POST /api/v1/messages/presence/heartbeat` và `GET /api/v1/ai/status` luôn phản hồi `200 OK` `< 500ms`.
- **Kết quả thực tế:** Ghi nhận `3` request trả `HTTP 502 Bad Gateway` từ Cloudflare (`origin_bad_gateway`) cho `/api/v1/messages/presence/heartbeat`, `/api/v1/ai/operational-summary` và `/api/v1/ai/status` tại cùng mốc `07:13:46Z`, sau đó tự hồi phục ở trang kế tiếp.
- **Console error:** `Failed to load resource: the server responded with a status of 502 ()`
- **API/status code liên quan:** `POST /api/v1/messages/presence/heartbeat` (`502`), `GET /api/v1/ai/operational-summary` (`502`), `GET /api/v1/ai/status` (`502`).
- **Screenshot:** `screenshots/desktop/retail_scenarios__1440x900__normal__20261218T071345Z__ANTIGRAVITY_AUDIT_20261218_F9A4C2.png`
- **Component hoặc route nghi ngờ:** `services/api/app/ml/scoped.py` (quét danh mục đồng bộ trong event loop), `apps/web/src/components/messaging/messaging-realtime-provider.tsx` (tần suất heartbeat).
- **Tần suất tái hiện:** Thỉnh thoảng (`1/34` lần chuyển trang khi tải dồn).
- **Đề xuất hướng sửa:** Đưa các tác vụ đọc DuckDB/catalog nặng vào `run_in_executor` / cache ngắn hạn theo `snapshot_version` để không nghẽn worker Uvicorn, đồng thời tăng chu kỳ heartbeat khi tab không ở `/messages`.
- **Trạng thái:** `Verified` *(Đã sửa & nghiệm thu trực tiếp ở Phase C — `2026-12-18`)*

---

### `BUG-UI-004` — Form Tạo thành viên mới (`/settings`) tự động tích sẵn một chi nhánh mặc định (`Cơ sở Cầu Giấy`), dễ gây cấp dư quyền chi nhánh ngoài ý muốn
- **Mức độ:** `High`
- **Phân loại:** Lỗi sai quyền (UX cấp quyền dễ nhầm)
- **URL:** `https://retail.ducnamdev.site/settings` (tab `Quản lý thành viên` -> `Thêm thành viên`)
- **Vai trò tài khoản:** `admin`
- **Kích thước viewport:** `1440×900`
- **Điều kiện trước khi lỗi:** Hệ thống có nhiều chi nhánh hoạt động (`Cơ sở Cầu Giấy`, `Cơ sở Huỳnh Thúc Kháng`, `Cơ sở Minh Khai`, `Cơ sở Phố Xốm`, `Cơ sở Trần Duy Hưng`).
- **Các bước tái hiện:**
  1. Mở `/settings` -> tab `Quản lý thành viên` -> bấm `Thêm thành viên`.
  2. Chọn vai trò `Quản lý chi nhánh` (`branch_manager`), tích chọn `Cơ sở Huỳnh Thúc Kháng` rồi bấm tạo mà không để ý ô đầu tiên.
- **Kết quả mong đợi:** Danh sách checkbox chi nhánh phải khởi tạo ở trạng thái **chưa chọn chi nhánh nào (`[]`)** để quản trị viên chủ động tích đúng chi nhánh cần giao (nguyên tắc quyền tối thiểu — `AGENTS.md` mục 8.7).
- **Kết quả thực tế:** Form tự tích sẵn `Cơ sở Cầu Giấy`; nếu quản trị viên chỉ tích thêm `Cơ sở Huỳnh Thúc Kháng`, tài khoản mới sẽ được gán cả 2 chi nhánh và phải bấm `Đổi chi nhánh` để gỡ bớt.
- **Console error:** Không có.
- **API/status code liên quan:** `POST /api/v1/auth/users` (`201 Created`).
- **Screenshot:** `screenshots/desktop/retail_settings__1440x900__normal__20261218T071310Z__ANTIGRAVITY_AUDIT_20261218_F9A4C2.png`
- **Component hoặc route nghi ngờ:** `apps/web/src/components/settings/settings-view.tsx` (`newLocationIds` khởi tạo mặc định khi mở form).
- **Tần suất tái hiện:** `100%`.
- **Đề xuất hướng sửa:** Khởi tạo `newLocationIds = []` khi mở modal/panel tạo thành viên; giữ validation yêu cầu chọn ít nhất 1 chi nhánh trước khi submit.
- **Trạng thái:** `Verified` *(Đã sửa & nghiệm thu trực tiếp ở Phase C — `2026-12-18`)*

---

### `BUG-UI-005` — Khối Skeleton xám rỗng nằm cố định vĩnh viễn bên dưới trạng thái `"Chưa có dữ liệu giao dịch"` trên `/dashboard`
- **Mức độ:** `Medium`
- **Phân loại:** Lỗi giao diện
- **URL:** `https://retail.ducnamdev.site/dashboard`
- **Vai trò tài khoản:** `admin`
- **Kích thước viewport:** `1440×900`, `1280×800`, `768×1024`, `390×844`, `375×812`
- **Điều kiện trước khi lỗi:** Sau khi reset toàn bộ doanh thu về `0` (trạng thái chưa có giao dịch).
- **Các bước tái hiện:**
  1. Đăng nhập `admin`, mở `/dashboard` và chờ trang tải xong hoàn toàn (`Cập nhật: 13:56 18/12/2026`).
  2. Nhìn ngay bên dưới thẻ trắng `"Chưa có dữ liệu giao dịch — Hệ thống chưa ghi nhận giao dịch nào trong kỳ hiện tại."`.
- **Kết quả mong đợi:** Khi đã xác định `total_records == 0`, không còn khối skeleton/khung xám trống nào hiển thị thừa bên dưới.
- **Kết quả thực tế:** Một khối hình chữ nhật bo góc màu xám (`~110px` chiều cao, không chữ, không icon) vẫn nằm cố định giữa thẻ `"Chưa có dữ liệu giao dịch"` và mục `"Phân tích chuyên sâu theo nghiệp vụ"`.
- **Console error:** Không có.
- **API/status code liên quan:** `GET /api/v1/dashboard/summary` (`200 OK`).
- **Screenshot:** `screenshots/desktop/retail_dashboard__1440x900__normal__20261218T071152Z__ANTIGRAVITY_AUDIT_20261218_F9A4C2.png`
- **Component hoặc route nghi ngờ:** `apps/web/src/app/dashboard/page.tsx` hoặc component con render khung D18/secondary strip khi dữ liệu doanh thu rỗng.
- **Tần suất tái hiện:** `100%` khi doanh thu = `0`.
- **Đề xuất hướng sửa:** Ẩn hoàn toàn container phụ (hoặc hiển thị thẻ tóm tắt tồn kho thật `4.833 SKU · 3.671.875 đv`) thay vì render `<Skeleton />` / khối nền xám rỗng khi kỳ hiện tại chưa có đơn hàng.
- **Trạng thái:** `Verified` *(Đã sửa & nghiệm thu trực tiếp ở Phase C — `2026-12-18`)*

---

### `BUG-UI-006` — Thanh Tab và cụm nút thao tác đè nhau, cắt chữ `"Bảng giá theo kỳ"` thành `"Bảng g"` và đẩy nút `+ Thêm sản phẩm` rớt dòng ở `1440×900`
- **Mức độ:** `Medium`
- **Phân loại:** Lỗi giao diện & Lỗi responsive
- **URL:** `https://retail.ducnamdev.site/products` (tương tự trên `/sales`, `/inventory`, `/decisions`, `/settings`)
- **Vai trò tài khoản:** `admin`, `viewer`
- **Kích thước viewport:** `1440×900`, `1280×800`
- **Điều kiện trước khi lỗi:** Sidebar mở chuẩn `240px` trên màn hình desktop `1440×900`.
- **Các bước tái hiện:**
  1. Mở `/products` ở độ phân giải `1440×900`.
  2. Quan sát thanh công cụ đầu trang chứa 5 tab bên trái và 4 nút hành động bên phải.
- **Kết quả mong đợi:** Các tab hiển thị trọn vẹn nhãn tiếng Việt, không bị cắt giữa chữ, cụm nút hành động căn thẳng hàng gọn gàng; số tiền KPI nằm gọn trong thẻ.
- **Kết quả thực tế:**
  - Trên `/products`: Tab `"Bảng giá theo kỳ"` bị cắt cụt thành **`"Bảng g"`**, nút **`+ Thêm sản phẩm`** bị ép rớt xuống dòng thứ 2 lơ lửng bên phải; số KPI **`1.058.646.179.500 ₫`** chạm/tràn sát mép phải thẻ KPI thứ 3.
  - Trên `/inventory`: Tab `"Tồn theo địa điểm"` và `"Kiểm kê, hủy hỏng & mở sổ"` bị ép hẹp bởi 4 nút bên phải.
  - Trên `/decisions`: Tab `"Quy tắc & kênh nh..."` bị cắt chữ và nút `"Quét quy tắc cảnh báo"` rớt dòng.
  - Trên `/sales`: Tablist xuất hiện thanh cuộn ngang và nút `"+ Tạo đơn bán"` rớt dòng.
- **Console error:** Không có.
- **API/status code liên quan:** Không liên quan API (`200 OK`).
- **Screenshot:** `screenshots/desktop/retail_products__1440x900__normal__20261218T071202Z__ANTIGRAVITY_AUDIT_20261218_F9A4C2.png`
- **Component hoặc route nghi ngờ:** `apps/web/src/components/products/products-view.tsx`, `apps/web/src/components/inventory/inventory-view.tsx`, `apps/web/src/components/sales/sales-view.tsx`, `apps/web/src/components/settings/settings-view.tsx`.
- **Tần suất tái hiện:** `100%` ở `1440×900` và `1280×800`.
- **Đề xuất hướng sửa:** Tách hàng Tab điều hướng và hàng Nút thao tác phụ (hoặc gom các nút phụ `Quy tắc nghiệp vụ`, `Xuất bảng tính`, `Nhập từ tệp` vào menu `Thao tác ▾`), đồng thời giảm cỡ chữ KPI số hàng nghìn tỷ từ `28px` xuống `clamp(20px, 1.6vw, 26px)`.
- **Trạng thái:** `Verified` *(Đã sửa & nghiệm thu trực tiếp ở Phase C — `2026-12-18`)*

---

### `BUG-UI-007` — Các ô `<select>` bộ lọc trên `/analytics` bị cắt mất chữ đè lên icon mũi tên ở `1440×900`
- **Mức độ:** `Medium`
- **Phân loại:** Lỗi giao diện
- **URL:** `https://retail.ducnamdev.site/analytics`
- **Vai trò tài khoản:** `admin`
- **Kích thước viewport:** `1440×900`, `1280×800`
- **Điều kiện trước khi lỗi:** Mở trang `/analytics` ở chế độ mặc định `Đa chiều & kỳ`.
- **Các bước tái hiện:**
  1. Mở `/analytics` ở `1440×900`.
  2. Quan sát hàng 8 ô lọc ngang (`Từ ngày`, `Đến ngày`, `Mức gộp kỳ`, `So sánh kỳ`, `Danh mục`, `Mặt hàng`, `Kênh bán`, `Chi nhánh`).
- **Kết quả mong đợi:** Chữ trong `<select>` có `padding-right` đủ rộng cho mũi tên và hiển thị dấu `…` gọn hoặc chia lưới 4 cột × 2 hàng thoáng mắt.
- **Kết quả thực tế:** 8 cột bị nhồi trên 1 hàng khiến nhãn bị cắt cụt sát mũi tên: `"Không so sánh k"`, `"Tất cả danh mụ"`, `"Tất cả mặt hàn"`. Ngoài ra dropdown `Mặt hàng` render trực tiếp toàn bộ `4.834` thẻ `<option>` vào DOM.
- **Console error:** Không có.
- **API/status code liên quan:** Không liên quan.
- **Screenshot:** `screenshots/desktop/retail_analytics__1440x900__normal__20261218T071214Z__ANTIGRAVITY_AUDIT_20261218_F9A4C2.png`
- **Component hoặc route nghi ngờ:** `apps/web/src/app/analytics/page.tsx` / component bộ lọc phân tích doanh thu.
- **Tần suất tái hiện:** `100%` ở `1280×800` và `1440×900`.
- **Đề xuất hướng sửa:** Chuyển lưới bộ lọc sang `grid-cols-2 md:grid-cols-4` (4 cột × 2 hàng), thêm `pr-8 truncate` cho `<select>`, và đổi ô `Mặt hàng` sang ô tìm kiếm SKU có gợi ý thay vì đổ `4.834` `<option>`.
- **Trạng thái:** `Verified` *(Đã sửa & nghiệm thu trực tiếp ở Phase C — `2026-12-18`)*

---

### `BUG-UI-008` — Bảng `Đơn hàng & Giao nhận` và menu trái `/website-admin` bị tách ký hiệu `₫` xuống dòng riêng, vỡ badge trạng thái 3 dòng và cắt chữ menu
- **Mức độ:** `Medium`
- **Phân loại:** Lỗi giao diện
- **URL:** `https://retail.ducnamdev.site/website-admin` (mục `Đơn hàng & Giao nhận`, `Khuyến mãi & Sale`, `Thanh toán & Đối soát`)
- **Vai trò tài khoản:** `admin`
- **Kích thước viewport:** `1440×900`, `1280×800`
- **Điều kiện trước khi lỗi:** Có ít nhất 1 đơn hàng chờ xác nhận thanh toán và badge đếm `1` ở mục `Thanh toán & Đối soát`.
- **Các bước tái hiện:**
  1. Mở `/website-admin`, bấm vào `Đơn hàng & Giao nhận`.
  2. Quan sát cột `Thanh toán`, cột `Tổng tiền` và mục `Thanh toán & Đối soát` ở thanh menu trái.
- **Kết quả mong đợi:** Số tiền `48.000 ₫` và `Đã thu: 0 ₫` luôn nằm trên 1 dòng (`whitespace-nowrap`); badge trạng thái gọn 1 dòng; nhãn menu trái không bị cắt khi có badge đỏ.
- **Kết quả thực tế:**
  - Cột `Tổng tiền` tách chữ `₫` rớt xuống dòng riêng: `48.000` / `₫` và `Đã thu: 0` / `₫`.
  - Pill `Chờ xác nhận thanh toán` bị ép thành **3 dòng** (`Chờ xác` / `nhận thanh` / `toán`).
  - Mục menu trái khi có badge đỏ `1` bị cắt thành **`Thanh toán & Đối s...`**.
  - Ở `Khuyến mãi & Sale`, pill `Đang chạy Sale` cũng bị gãy 3 dòng.
- **Console error:** Không có.
- **API/status code liên quan:** `GET /api/v1/commerce/admin/orders` (`200 OK`).
- **Screenshot:** `screenshots/before-after/wa_orders_with_pending_test_order__1440x900__unpaid_order_wrapping_bug__20261218T075455Z__ANTIGRAVITY_AUDIT_20261218_F9A4C2.png`
- **Component hoặc route nghi ngờ:** `apps/web/src/components/website-admin/orders-panel.tsx`, `promotions-panel.tsx`, `website-admin-workspace.tsx`.
- **Tần suất tái hiện:** `100%`.
- **Đề xuất hướng sửa:** Thêm `whitespace-nowrap tabular-nums` cho mọi ô hiển thị tiền VND và badge trạng thái; rút gọn nhãn badge `"Chờ xác nhận thanh toán"` -> `"Chờ đối soát"`; tăng chiều rộng nav trái `/website-admin` từ `224px` lên `244px` (hoặc rút nhãn `"Thanh toán & Đối soát"` -> `"Đối soát thanh toán"`).
- **Trạng thái:** `Verified` *(Đã sửa & nghiệm thu trực tiếp ở Phase C — `2026-12-18`)*

---

### `BUG-UI-009` — Chữ trong nhiều thẻ `<select>` bị dính sát mép trên (lệch trục dọc) và trùng 2 mũi tên dropdown trên `/settings`
- **Mức độ:** `Medium`
- **Phân loại:** Lỗi giao diện
- **URL:** Storefront (`/products`, `/sale`, `/checkout`) và Retail (`/reports`, `/settings`, `/website-admin`)
- **Vai trò tài khoản:** Mọi vai trò
- **Kích thước viewport:** Mọi viewport
- **Điều kiện trước khi lỗi:** Hiển thị mặc định của trình duyệt Chromium trên Windows với quy tắc CSS hiện tại của `<select>`.
- **Các bước tái hiện:**
  1. Mở Storefront `/products` (`Sắp xếp`), `/checkout` (`Cơ sở xử lý đơn`) hoặc Website Admin `Đơn hàng & Giao nhận` (`Tất cả trạng thái đơn`).
  2. Mở Retail `/settings` -> `Quản lý thành viên` -> xem ô lọc `Vai trò`.
- **Kết quả mong đợi:** Chữ bên trong `<select>` căn giữa hoàn hảo theo chiều dọc và chỉ có 1 icon mũi tên duy nhất.
- **Kết quả thực tế:** Chữ bên trong nhiều thẻ `<select>` có `h-10` / `min-h-[44px]` bị đẩy sát mép viền trên (thừa khoảng trắng lớn bên dưới), và ô chọn `Vai trò` trên `/settings` hiển thị chồng 2 mũi tên (mũi tên mặc định của trình duyệt đè lên icon `ChevronDown` custom do thiếu `appearance-none`).
- **Console error:** Không có.
- **API/status code liên quan:** Không liên quan.
- **Screenshot:** `screenshots/before-after/wa_orders_with_pending_test_order__1440x900__unpaid_order_wrapping_bug__20261218T075455Z__ANTIGRAVITY_AUDIT_20261218_F9A4C2.png`
- **Component hoặc route nghi ngờ:** `apps/web/src/app/globals.css`, `apps/storefront/src/app/globals.css`, `apps/web/src/components/settings/settings-view.tsx`.
- **Tần suất tái hiện:** `100%`.
- **Đề xuất hướng sửa:** Chuẩn hóa utility cho `<select>` (`py-0 leading-normal` đi cùng `h-10`, và bắt buộc thêm `appearance-none pr-8` khi bọc icon `ChevronDown` tuyệt đối bên phải).
- **Trạng thái:** `Verified` *(Đã sửa & nghiệm thu trực tiếp ở Phase C — `2026-12-18`)*

---

### `BUG-UI-010` — Thanh danh mục ngang trên Header Storefront cắt cụt chữ danh mục cuối (`"Gia vị"` -> `"Gia v"`) và nút chọn chi nhánh rớt thành 2 dòng ở Desktop
- **Mức độ:** `Medium`
- **Phân loại:** Lỗi responsive & Lỗi giao diện
- **URL:** `https://shop.ducnamdev.site/` và tất cả trang Storefront
- **Vai trò tài khoản:** Khách vãng lai & Khách đã đăng nhập
- **Kích thước viewport:** `1440×900`, `1280×800`
- **Điều kiện trước khi lỗi:** Chọn chi nhánh `"Cơ sở Huỳnh Thúc Kháng"` và xem thanh Tier B & Tier C của Header Storefront.
- **Các bước tái hiện:**
  1. Mở `https://shop.ducnamdev.site` ở `1440×900` hoặc `1280×800`.
  2. Đổi chi nhánh trên Header sang `Cơ sở Huỳnh Thúc Kháng` và nhìn dải danh mục nhanh cạnh `Sale Hot`.
- **Kết quả mong đợi:** Các danh mục trên thanh ngang không bị cắt dở chữ; pill chọn chi nhánh hiển thị gọn 1 dòng có `truncate`.
- **Kết quả thực tế:** Danh mục `"Gia vị"` / `"Bánh kẹo"` bị cắt lửng (`"Gia v"`, `"Bánh kẹc"`) ngay sát biên trái của nút `Đơn hàng`; tên `"Cơ sở Huỳnh Thúc Kháng"` bị gãy xuống 2 dòng làm phình chiều cao Header.
- **Console error:** Không có.
- **API/status code liên quan:** Không liên quan.
- **Screenshot:** `screenshots/desktop/sf_products_gao-trang-tui-5kg-da22-p-0050__1440x900__normal__20261218T070939Z__ANTIGRAVITY_AUDIT_20261218_F9A4C2.png`
- **Component hoặc route nghi ngờ:** `apps/storefront/src/components/site-shell.tsx` (`desktopQuickCategories` và pill `select` chi nhánh dòng `226–240`).
- **Tần suất tái hiện:** `100%`.
- **Đề xuất hướng sửa:** Giảm `desktopQuickCategories` xuống `4` mục trên `lg` và `5` mục trên `xl` với `whitespace-nowrap`, đồng thời đặt `max-w-[175px] truncate whitespace-nowrap` cho `<select>` chi nhánh.
- **Trạng thái:** `Verified` *(Đã sửa & nghiệm thu trực tiếp ở Phase C — `2026-12-18`)*

---

### `BUG-UI-011` — Tên danh mục dài tràn khỏi viền ô thẻ trên mục `Danh mục nổi bật` và badge tên chương trình Sale bị cắt giữa chữ trên PDP
- **Mức độ:** `Medium`
- **Phân loại:** Lỗi responsive
- **URL:** `https://shop.ducnamdev.site/` và `/products/[slug]`
- **Vai trò tài khoản:** Khách hàng
- **Kích thước viewport:** `1440×900`, `768×1024`, `375×812`
- **Điều kiện trước khi lỗi:** Có tên danh mục hoặc tên chương trình Sale dài không có khoảng trắng hoặc nhiều từ.
- **Các bước tái hiện:**
  1. Xem lưới `Danh mục nổi bật` trên `/` và badge chương trình Sale góc trên trang chi tiết sản phẩm.
- **Kết quả mong đợi:** Thẻ danh mục dùng `line-clamp-2 break-words` và badge chương trình Sale dùng `max-w` + `truncate` sạch sẽ.
- **Kết quả thực tế:** Chuỗi dài tràn ngang khỏi khung thẻ danh mục; badge tên chương trình Sale trên PDP bị cắt ngang giữa ký tự (`"Nướ"`).
- **Console error:** Không có.
- **API/status code liên quan:** Không liên quan.
- **Screenshot:** `screenshots/before-after/sf_pdp_test_product_sale_active_24k__1440x900__sale_active_24000vnd__20261218T072029Z__ANTIGRAVITY_AUDIT_20261218_F9A4C2.png`
- **Component hoặc route nghi ngờ:** `apps/storefront/src/app/page.tsx`, `apps/storefront/src/app/products/[slug]/page.tsx`.
- **Tần suất tái hiện:** `100%` với nhãn dài.
- **Đề xuất hướng sửa:** Thêm ` max-w-full truncate` hoặc `line-clamp-2 break-words` cho tiêu đề ô danh mục và chỉ hiển thị nhãn ngắn `badge_text` (ví dụ `Giảm 20%`) trên pill PDP thay vì toàn bộ tên chiến dịch dài.
- **Trạng thái:** `Verified` *(Đã sửa & nghiệm thu trực tiếp ở Phase C — `2026-12-18`)*

---

### `BUG-UI-012` — Bảng `Niêm yết sản phẩm đã xuất bản tại cơ sở` trong `/website-admin` (`Chi nhánh & Niêm yết`) cắt cứng `slice(0, 60)` không có tìm kiếm hay phân trang
- **Mức độ:** `Medium`
- **Phân loại:** Lỗi giao diện & Nghiệp vụ quản trị
- **URL:** `https://retail.ducnamdev.site/website-admin` (mục `Chi nhánh & Niêm yết`)
- **Vai trò tài khoản:** `admin`, `branch_manager`
- **Kích thước viewport:** Mọi viewport
- **Điều kiện trước khi lỗi:** Cửa hàng có `601+` sản phẩm đang xuất bản trực tuyến.
- **Các bước tái hiện:**
  1. Mở `/website-admin` -> `Chi nhánh & Niêm yết`.
  2. Cuộn xuống bảng `Niêm yết sản phẩm đã xuất bản tại cơ sở` để tìm tắt/bật bán cho sản phẩm thứ `61` trở đi.
- **Kết quả mong đợi:** Có ô tìm kiếm theo mã/tên SKU và phân trang để quản lý toàn bộ `601` sản phẩm xuất bản tại từng cơ sở.
- **Kết quả thực tế:** Code cắt cứng `listings.slice(0, 60)` mà không có ô tìm kiếm hay nút chuyển trang, khiến `541+` sản phẩm còn lại không thể thao tác bật/tắt bán hoặc bật đặt trước theo cơ sở trên giao diện này.
- **Console error:** Không có.
- **API/status code liên quan:** `GET /api/v1/commerce/admin/stores/{locId}/listings` (`200 OK`, trả đủ toàn bộ danh sách nhưng UI bỏ qua từ phần tử 61).
- **Screenshot:** `screenshots/desktop/wa_website_admin_stores__1440x900__normal__20261218T071402Z__ANTIGRAVITY_AUDIT_20261218_F9A4C2.png`
- **Component hoặc route nghi ngờ:** `apps/web/src/components/website-admin/stores-panel.tsx` (dòng `947`: `listings.slice(0, 60)`).
- **Tần suất tái hiện:** `100%`.
- **Đề xuất hướng sửa:** Bổ sung ô lọc nhanh theo tên/mã SKU + bộ lọc trạng thái `Đang bật / Đang tắt` + phân trang client `25 dòng/trang`.
- **Trạng thái:** `Verified` *(Đã sửa & nghiệm thu trực tiếp ở Phase C — `2026-12-18`)*

---

### `BUG-UI-013` — Vỡ huy hiệu đếm `"1 mục"` thành 2 dòng trên Dashboard Quản lý chi nhánh và cắt tên chi nhánh trên `/settings` Nhân viên chi nhánh
- **Mức độ:** `Medium`
- **Phân loại:** Lỗi responsive
- **URL:** `https://retail.ducnamdev.site/dashboard` (vai trò `branch_manager`) và `/settings` (vai trò `branch_staff`)
- **Vai trò tài khoản:** `branch_manager`, `branch_staff`
- **Kích thước viewport:** `1440×900`, `1280×800`, `375×812`
- **Điều kiện trước khi lỗi:** Đăng nhập tài khoản được phân công riêng `Cơ sở Huỳnh Thúc Kháng`.
- **Các bước tái hiện:**
  1. Đăng nhập `branch_manager`, xem thẻ `Việc cần làm hôm nay` trên `/dashboard`.
  2. Đăng nhập `branch_staff`, mở `/settings` xem thẻ hồ sơ cá nhân.
- **Kết quả mong đợi:** Huy hiệu `"1 mục"` và pill `"Nhân viên chi nhánh"` nằm gọn trên 1 dòng; tên chi nhánh phụ trách hiển thị đầy đủ.
- **Kết quả thực tế:** Huy hiệu `"1 mục"` bị bóp thành 2 dòng (`1` / `mục`); pill `"Nhân viên chi nhánh"` xuống 2 dòng và tên chi nhánh bị cắt thành `"Cơ sở Huỳnh Thúc Kh..."`.
- **Console error:** Không có.
- **API/status code liên quan:** Không liên quan.
- **Screenshot:** `screenshots/desktop/retail_products_rbac_branch_staff__1440x900__rbac_branch_staff__20261218T075432Z__ANTIGRAVITY_AUDIT_20261218_F9A4C2.png`
- **Component hoặc route nghi ngờ:** `apps/web/src/components/branch-ops/`, `apps/web/src/components/settings/identity-security-panels.tsx`.
- **Tần suất tái hiện:** `100%`.
- **Đề xuất hướng sửa:** Thêm `shrink-0 whitespace-nowrap` cho `Badge` đếm số mục và vai trò; cho phép tên chi nhánh hiển thị full dòng thay vì giới hạn chiều ngang hẹp.
- **Trạng thái:** `Verified` *(Đã sửa & nghiệm thu trực tiếp ở Phase C — `2026-12-18`)*

---

### `BUG-UI-014` — Sidebar và Header Retail hiển thị chưa khớp đặc tả `DESIGN.md` (nhóm điều hướng `ALL-CAPS`, lặp 2 chip tên tài khoản, hiện nút Dark Mode trái quy tắc `light only`)
- **Mức độ:** `Medium`
- **Phân loại:** Lỗi giao diện (sai lệch Design System)
- **URL:** Tất cả trang trên `https://retail.ducnamdev.site/*` và `https://shop.ducnamdev.site/*`
- **Vai trò tài khoản:** Mọi vai trò
- **Kích thước viewport:** `1440×900`, `1280×800`, `768×1024`, `390×844`, `375×812`
- **Điều kiện trước khi lỗi:** Mở bất kỳ màn hình nào của Retail, Website Admin, `/login` hoặc Storefront.
- **Các bước tái hiện:**
  1. Đối chiếu giao diện thực tế với `DESIGN.md` (dòng `237`, `269`, `283`) và `docs/DESIGN_SYSTEM.md` (dòng `59`, `62`, `90`).
- **Kết quả mong đợi:**
  - Tiêu đề nhóm trên Sidebar dùng chữ thường tiếng Việt chuẩn xác, **không viết hoa toàn bộ `ALL-CAPS`**.
  - Thông tin tài khoản cố định gọn một hàng ở chân Sidebar (không lặp lần thứ 2 bị cắt `"QT Quản trị viên hệ t..."` trên Header).
  - Giao diện tuân thủ `color-scheme: light only`, không đặt nút chuyển Dark Mode gây lệch pha màu thương hiệu.
- **Kết quả thực tế:**
  - Sidebar đang render `DỮ LIỆU & SẢN PHẨM`, `PHÂN TÍCH & BÁO CÁO`, `DỰ BÁO & QUYẾT ĐỊNH`, `TRỢ LÝ AI` ở dạng `ALL-CAPS`.
  - Chip `"QT Quản trị viên hệ thống"` xuất hiện ở cả góc dưới trái Sidebar lẫn góc trên phải Header (bị cắt `"QT Quản trị viên hệ t..."`).
  - Nút biểu tượng mặt trăng (Dark Mode) xuất hiện trên cả Header Storefront, Header Retail, Header Website Admin và góc phải `/login`.
- **Console error:** Không có.
- **API/status code liên quan:** Không liên quan.
- **Screenshot:** `screenshots/desktop/retail_dashboard__1440x900__normal__20261218T071152Z__ANTIGRAVITY_AUDIT_20261218_F9A4C2.png`, `screenshots/desktop/retail_login__1440x900__normal__20261218T071145Z__ANTIGRAVITY_AUDIT_20261218_F9A4C2.png`
- **Component hoặc route nghi ngờ:** `apps/web/src/components/layout/app-shell.tsx`, `apps/storefront/src/components/site-shell.tsx`, `apps/storefront/src/components/theme-toggle.tsx`.
- **Tần suất tái hiện:** `100%`.
- **Đề xuất hướng sửa:** Bỏ class `uppercase` khỏi Sidebar group header; bỏ chip tài khoản bị trùng trên Header (giữ duy nhất menu tài khoản ở chân Sidebar như `DESIGN_SYSTEM.md` mục 3); ẩn `ThemeToggle` khi chính sách hệ thống khóa `light only`.
- **Trạng thái:** `Verified` *(Đã sửa & nghiệm thu trực tiếp ở Phase C — `2026-12-18`)*

---

### `BUG-UI-015` — Skeleton toàn trang kéo dài `2.5s – 6s+` trên `/forecasting`, `/reports`, `/advisor` và kệ sản phẩm Trang chủ Storefront; `/advisor` phủ skeleton che mất cả Sidebar
- **Mức độ:** `Medium`
- **Phân loại:** Lỗi hiệu năng & Trải nghiệm tải trang
- **URL:** `https://retail.ducnamdev.site/forecasting`, `/reports`, `/advisor` và `https://shop.ducnamdev.site/`
- **Vai trò tài khoản:** `admin`, Khách vãng lai
- **Kích thước viewport:** Mọi viewport
- **Điều kiện trước khi lỗi:** Mở trang lần đầu (cold navigation).
- **Các bước tái hiện:**
  1. Mở `/forecasting`, `/reports` hoặc `/advisor` và quan sát trong `2–5 giây` đầu.
  2. Mở `https://shop.ducnamdev.site/` và quan sát kệ `Sản phẩm nổi bật` trong `1.5–2 giây` đầu.
- **Kết quả mong đợi:** Khung `AppShell` (Sidebar + Header) luôn giữ nguyên cố định, vùng nội dung phản hồi `< 1s` (hoặc SSR kệ sản phẩm đầu trang trên Storefront).
- **Kết quả thực tế:** `/forecasting` và `/reports` giữ skeleton trắng xám suốt `> 2.5s`; `/advisor` (`apps/web/src/app/advisor/loading.tsx`) render skeleton phủ lên cả vùng điều hướng trước khi hydrate; trang chủ Storefront hiển thị 5 khung xương thẻ sản phẩm rỗng sau `1.4s` tải đầu.
- **Console error:** Không có.
- **API/status code liên quan:** `GET /api/v1/forecast/*`, `GET /api/v1/reports/*`, `GET /api/storefront/catalog` (`200 OK`, `1.500 – 4.500 ms`).
- **Screenshot:** `screenshots/desktop/retail_forecasting__1440x900__normal__20261218T071229Z__ANTIGRAVITY_AUDIT_20261218_F9A4C2.png`, `screenshots/desktop/sf_home__1440x900__normal__20261218T070924Z__ANTIGRAVITY_AUDIT_20261218_F9A4C2.png`
- **Component hoặc route nghi ngờ:** `apps/web/src/app/advisor/loading.tsx`, `services/api/app/ml/scoped.py` (nên trả nhanh khi `store_observed_days == 0`), `apps/storefront/src/app/page.tsx`.
- **Tần suất tái hiện:** `100%` ở lần tải đầu.
- **Đề xuất hướng sửa:** Khi snapshot Gold đang ở baseline rỗng (`total_valid_records == 0`), trả ngay kết quả `"Chưa đủ lịch sử giao dịch"` trong `< 50ms` mà không quét toàn bộ 4.833 chuỗi SKU; sửa `advisor/loading.tsx` chỉ bọc phần nội dung bên trong `AppShell`; SSR hoặc cache `60s` cho kệ đầu trang chủ Storefront.
- **Trạng thái:** `Verified` *(Đã sửa & nghiệm thu trực tiếp ở Phase C — `2026-12-18`)*

---

### `BUG-UI-016` — Tab `Kiểm kê, hủy hỏng & mở sổ` trên `/inventory` render hàng nghìn dòng SKU của phiếu lịch sử trực tiếp ra DOM không thu gọn/phân trang
- **Mức độ:** `Medium`
- **Phân loại:** Lỗi hiệu năng
- **URL:** `https://retail.ducnamdev.site/inventory` (tab `Kiểm kê, hủy hỏng & mở sổ` / `Chuyển kho`)
- **Vai trò tài khoản:** `admin`
- **Kích thước viewport:** Mọi viewport
- **Điều kiện trước khi lỗi:** Trong lịch sử có phiếu mở sổ / điều chuyển chứa hàng nghìn mã SKU (ví dụ `DC-20261217-B116AA`).
- **Các bước tái hiện:**
  1. Mở `/inventory` -> bấm tab `Kiểm kê, hủy hỏng & mở sổ` hoặc `Chuyển kho & nhận hàng`.
  2. Quan sát chiều cao trang và số node DOM được sinh ra.
- **Kết quả mong đợi:** Mỗi thẻ phiếu chỉ hiển thị tóm tắt (`Tổng số mã SKU`, `Tổng số lượng`) kèm nút `Xem chi tiết (phân trang 20 dòng)`.
- **Kết quả thực tế:** Toàn bộ hàng nghìn dòng chi tiết của phiếu được render thẳng vào cây DOM ngay khi mở tab, làm chậm thao tác cuộn và tăng bộ nhớ trình duyệt.
- **Console error:** Không có.
- **API/status code liên quan:** `GET /api/v1/inventory/transfers`, `GET /api/v1/inventory/cutover` (`200 OK`).
- **Screenshot:** `screenshots/desktop/retail_inventory_inv-tab-operations__1440x900__tab_active__20261218T071209Z__ANTIGRAVITY_AUDIT_20261218_F9A4C2.png`
- **Component hoặc route nghi ngờ:** `apps/web/src/components/inventory/inventory-stocktakes-docs-tab.tsx`, `inventory-transfers-tab.tsx`.
- **Tần suất tái hiện:** `100%`.
- **Đề xuất hướng sửa:** Mặc định thu gọn danh sách dòng SKU trong từng phiếu, chỉ hiển thị tối đa `10` dòng đầu + nút `Xem thêm` hoặc mở ngăn kéo có phân trang.
- **Trạng thái:** `Verified` *(Đã sửa & nghiệm thu trực tiếp ở Phase C — `2026-12-18`)*

---

### `BUG-UI-017` — Trang `/advisor` render lồng nhau `3` thẻ `<main>` trong cùng một tài liệu HTML và chấm điểm sức khỏe `76,2/100` dù doanh thu = `0 ₫`
- **Mức độ:** `Medium`
- **Phân loại:** Lỗi accessibility & Nhất quán hiển thị
- **URL:** `https://retail.ducnamdev.site/advisor`
- **Vai trò tài khoản:** `admin`
- **Kích thước viewport:** Mọi viewport
- **Điều kiện trước khi lỗi:** Hệ thống đang có `0 ₫` doanh thu (nhưng còn dữ liệu tồn kho và chất lượng dữ liệu `100%`).
- **Các bước tái hiện:**
  1. Mở `/advisor`.
  2. Kiểm tra cấu trúc landmark HTML (`document.querySelectorAll('main').length`) và thẻ `Điểm sức khỏe kinh doanh`.
- **Kết quả mong đợi:** Mỗi trang HTML chỉ có duy nhất `1` landmark `<main>` chuẩn WCAG; khi doanh thu = `0 ₫`, thẻ điểm sức khỏe ghi rõ `"Tính từ tồn kho & chất lượng dữ liệu (chưa có doanh thu)"` và không để khung trắng rỗng dưới `"Nhóm đóng góp chính"`.
- **Kết quả thực tế:** DOM có `3` phần tử `<main>` lồng nhau; tiêu đề `"Cố vấn kinh doanh"` lặp 2 lần; điểm hiển thị `76,2 / 100` ngay cạnh `Doanh thu: 0 ₫` dễ gây hiểu lầm nếu không đọc giải thích sâu, kèm một khung trống dưới `"Nhóm đóng góp chính"`.
- **Console error:** Không có.
- **API/status code liên quan:** `GET /api/v1/advisor/overview` (`200 OK`).
- **Screenshot:** `screenshots/desktop/retail_advisor__1440x900__normal__20261218T071218Z__ANTIGRAVITY_AUDIT_20261218_F9A4C2.png`
- **Component hoặc route nghi ngờ:** `apps/web/src/app/advisor/page.tsx` và component workspace của Advisor (dùng `<div role="region">` hoặc `<section>` thay cho `<main>` con bên trong `AppShell`).
- **Tần suất tái hiện:** `100%`.
- **Đề xuất hướng sửa:** Đổi các thẻ `<main>` con bên trong `AdvisorWorkspace` thành `<section>`; gắn nhãn phụ ngắn `"Chưa tính doanh thu (0 đơn)"` dưới điểm `76,2` và ẩn khung rỗng dưới `"Nhóm đóng góp chính"`.
- **Trạng thái:** `Verified` *(Đã sửa & nghiệm thu trực tiếp ở Phase C — `2026-12-18`)*

---

### `BUG-UI-018` — Một số nút/chip bị `disabled` chưa có `title` hoặc `aria-describedby` giải thích trực tiếp trên control, và một số nút phụ trên mobile `< 36px` chiều cao
- **Mức độ:** `Low`
- **Phân loại:** Lỗi accessibility & Vùng chạm di động
- **URL:** Storefront (`/products`, `/checkout`) và Retail (`/products`, `/reports`, `/website-admin`)
- **Vai trò tài khoản:** Mọi vai trò
- **Kích thước viewport:** `390×844`, `375×812`, `1440×900`
- **Điều kiện trước khi lỗi:** Kiểm tra tự động cây DOM trên các màn hình có phân trang (`< Trước` ở trang 1), nút gửi form khi chưa nhập, và các nút chip nhỏ trên mobile.
- **Các bước tái hiện:**
  1. Mở `/products` ở `375×812` và `1440×900`.
  2. Kiểm tra thuộc tính `title` / `aria-describedby` trên các nút `disabled` và đo `getBoundingClientRect()` các chip lọc nhỏ trên mobile.
- **Kết quả mong đợi:** Mọi nút `disabled` có `title` hoặc dòng giải thích liên kết qua `aria-describedby`; mọi vùng chạm trên mobile `<= 420px` đạt tối thiểu `40–44px`.
- **Kết quả thực tế:** Một số nút phân trang/lọc khi `disabled` chỉ làm mờ (`opacity-50`) mà không có `title`; một số chip lọc nhanh (`Bán lỗ (0)`, `Biên mỏng <15%`, nút sửa/sắp xếp ảnh `h-7`) có chiều cao `24–32px` trên màn hình `375×812`.
- **Console error:** Không có.
- **API/status code liên quan:** Không liên quan.
- **Screenshot:** `screenshots/mobile/retail_products__375x812__normal__20261218T071607Z__ANTIGRAVITY_AUDIT_20261218_F9A4C2.png`
- **Component hoặc route nghi ngờ:** `apps/web/src/components/products/products-view.tsx`, `apps/web/src/components/website-admin/products-panel.tsx`.
- **Tần suất tái hiện:** `100%`.
- **Đề xuất hướng sửa:** Tăng chiều cao tối thiểu trên mobile (`min-h-10 sm:min-h-8`) cho chip tương tác và gắn `title` tiếng Việt ngắn gọn khi nút ở trạng thái `disabled`.
- **Trạng thái:** `Verified` *(Đã sửa & nghiệm thu trực tiếp ở Phase C — `2026-12-18`)*

---

### `BUG-UI-019` — Trợ lý phân tích (`/assistant`) khóa hoàn toàn ô chat khi doanh thu kỳ = `0`, không cho hỏi đáp về `4.833` sản phẩm và `3.671.875` tồn kho đang có
- **Mức độ:** `Medium`
- **Phân loại:** Lỗi thông báo/chat (Trợ lý AI)
- **URL:** `https://retail.ducnamdev.site/assistant`
- **Vai trò tài khoản:** `admin`
- **Kích thước viewport:** Mọi viewport
- **Điều kiện trước khi lỗi:** Doanh thu đã được reset về `0 ₫` (`total_records == 0`), nhưng hệ thống vẫn có đầy đủ `4.833` sản phẩm, bảng giá và `3.671.875` đơn vị tồn kho hợp lệ.
- **Các bước tái hiện:**
  1. Mở `/assistant`.
  2. Thử nhập câu hỏi về tồn kho hoặc danh mục sản phẩm vào `#assistant-question` và bấm `Gửi câu hỏi` (`[data-testid="assistant-submit-btn"]`).
- **Kết quả mong đợi:** Trợ lý AI không bịa số liệu doanh thu (trả lời trung thực doanh thu = `0 ₫`), nhưng **vẫn cho phép** người dùng đặt câu hỏi về tồn kho, danh mục sản phẩm, biên lợi nhuận niêm yết hoặc tài liệu quy chuẩn (`Công cụ (13)`).
- **Kết quả thực tế:** `getAssistantSubmitGuard` thấy `analyticsTotalRecords === 0` liền khóa cứng nút `Gửi câu hỏi` (`disabled`) kèm thanh cảnh báo vàng `"Phạm vi bộ lọc hiện tại chưa có giao dịch hợp lệ. Hãy đổi khoảng ngày hoặc đặt lại."`, và `POST /api/v1/ai/insights` trả `422 AI_CONTEXT_EMPTY`.
- **Console error:** Không có.
- **API/status code liên quan:** `POST /api/v1/ai/insights` (`422 Unprocessable Entity` — `AI_CONTEXT_EMPTY`).
- **Screenshot:** `screenshots/desktop/retail_assistant__1440x900__normal__20261218T071236Z__ANTIGRAVITY_AUDIT_20261218_F9A4C2.png`
- **Component hoặc route nghi ngờ:** `apps/web/src/components/assistant/assistant-helpers.ts` (`getAssistantSubmitGuard`) và `services/api/app/ai/`.
- **Tần suất tái hiện:** `100%` khi kỳ đang chọn có `0` đơn bán.
- **Đề xuất hướng sửa:** Cho phép gửi câu hỏi tới tool-calling assistant ngay cả khi `analyticsTotalRecords == 0` (truyền rõ `revenue_records = 0` trong grounded context để AI trả lời `0 ₫` cho câu hỏi doanh thu nhưng vẫn tra cứu được tools tồn kho & sản phẩm).
- **Trạng thái:** `Verified` *(Đã sửa & nghiệm thu trực tiếp ở Phase C — `2026-12-18`)*

---

### `BUG-UI-020` — Thanh điều hướng trái `/website-admin` thỉnh thoảng sáng màu xanh active đồng thời ở 2 mục và trang `/messages` lặp 2 nút `"Bắt đầu trao đổi mới"` khi trống
- **Mức độ:** `Low`
- **Phân loại:** Lỗi giao diện & Lỗi thông báo/chat
- **URL:** `https://retail.ducnamdev.site/website-admin` và `https://retail.ducnamdev.site/messages`
- **Vai trò tài khoản:** `admin`
- **Kích thước viewport:** `1440×900`
- **Điều kiện trước khi lỗi:** Trên `/messages` chưa chọn hội thoại nào; trên `/website-admin` bấm chuyển mục nhanh và giữ focus ở nút cũ.
- **Các bước tái hiện:**
  1. Mở `/messages` khi danh sách hội thoại trống -> thấy 2 nút `"Bắt đầu trao đổi mới"` cùng xuất hiện cạnh nhau (1 ở cột trái, 1 ở khung giữa).
  2. Mở `/website-admin` -> bấm chuyển từ mục A sang mục B -> style focus/hover giữ nền xanh nhạt trên mục cũ bên cạnh nền xanh đậm của mục mới.
- **Kết quả mong đợi:** Chỉ có 1 CTA chính `"Cuộc trò chuyện mới"` trên màn hình trống; trạng thái focus rõ ràng không giống trạng thái đang chọn.
- **Kết quả thực tế:** Lặp 2 nút cùng chức năng trên `/messages`; 2 mục trên menu `/website-admin` nhìn tương tự đang chọn khi còn focus.
- **Console error:** Không có.
- **API/status code liên quan:** Không liên quan.
- **Screenshot:** `screenshots/desktop/retail_messages__1440x900__normal__20261218T071154Z__ANTIGRAVITY_AUDIT_20261218_F9A4C2.png`
- **Component hoặc route nghi ngờ:** `apps/web/src/components/messaging/messaging-workspace.tsx`, `apps/web/src/components/website-admin/website-admin-workspace.tsx`.
- **Tần suất tái hiện:** `100%`.
- **Đề xuất hướng sửa:** Trên `/messages` cột trái chỉ giữ nút icon `+` gọn, nhường CTA chữ cho khung trống bên phải; trên `/website-admin` dùng `focus-visible:ring-2` thay vì nền xanh đậm cho trạng thái focus.
- **Trạng thái:** `Verified` *(Đã sửa & nghiệm thu trực tiếp ở Phase C — `2026-12-18`)*

---

### `BUG-UI-021` — Chuyển trang khi đang giữ kết nối SSE (`/api/v1/messages/stream`) ghi nhận `net::ERR_ABORTED` và đóng/mở lại kết nối liên tục
- **Mức độ:** `Low`
- **Phân loại:** Lỗi thông báo/chat
- **URL:** `https://retail.ducnamdev.site/*`
- **Vai trò tài khoản:** `admin`, `branch_manager`, `branch_staff`
- **Kích thước viewport:** Mọi viewport
- **Điều kiện trước khi lỗi:** Người dùng có quyền `messages:use` điều hướng qua các route trong `AppShell`.
- **Các bước tái hiện:**
  1. Đăng nhập `admin` và chuyển qua lại giữa `/dashboard`, `/products`, `/analytics`.
  2. Quan sát Network cho `/api/v1/messages/stream`.
- **Kết quả mong đợi:** `AppShell` giữ nguyên một kết nối `EventSource` xuyên suốt client-side navigation mà không đóng/mở lại trừ khi full reload.
- **Kết quả thực tế:** Ghi nhận nhiều sự kiện `GET /api/v1/messages/stream -> net::ERR_ABORTED` khi điều hướng toàn trang hoặc remount provider.
- **Console error:** Không bung lỗi đỏ ra giao diện người dùng.
- **API/status code liên quan:** `GET /api/v1/messages/stream` (`net::ERR_ABORTED` khi đóng trang).
- **Screenshot:** `screenshots/desktop/retail_messages__1440x900__normal__20261218T071154Z__ANTIGRAVITY_AUDIT_20261218_F9A4C2.png`
- **Component hoặc route nghi ngờ:** `apps/web/src/components/messaging/messaging-realtime-provider.tsx`.
- **Tần suất tái hiện:** Mỗi lần full navigation.
- **Đề xuất hướng sửa:** Giữ `MessagingRealtimeProvider` ở layout cấp cao nhất của khu vực đã xác thực và đóng `EventSource` êm ái trong sự kiện `pagehide`.
- **Trạng thái:** `Verified` *(Đã sửa & nghiệm thu trực tiếp ở Phase C — `2026-12-18`)*

---

### `BUG-UI-022` — Ô tìm kiếm địa chỉ Hà Nội (`AddressPicker`) trên `/stores` & `/checkout` hiển thị các dòng gợi ý trùng tên địa điểm gần giống nhau
- **Mức độ:** `Low`
- **Phân loại:** Lỗi bản đồ
- **URL:** `https://shop.ducnamdev.site/stores` và `https://shop.ducnamdev.site/checkout`
- **Vai trò tài khoản:** Khách vãng lai & Khách đã đăng nhập
- **Kích thước viewport:** Mọi viewport
- **Điều kiện trước khi lỗi:** Gõ địa chỉ phổ biến tại Hà Nội vào `AddressPicker`.
- **Các bước tái hiện:**
  1. Mở `https://shop.ducnamdev.site/stores`.
  2. Nhập `"100 Cầu Giấy Hà Nội"` vào ô tìm địa chỉ và quan sát danh sách dropdown gợi ý.
- **Kết quả mong đợi:** Khử trùng lặp theo chuỗi `display` chuẩn hóa trước khi hiển thị danh sách gợi ý để người dùng dễ phân biệt.
- **Kết quả thực tế:** Dropdown trả về một số dòng gợi ý có nhãn hiển thị trùng hoặc gần trùng từ dữ liệu POI/OSM gốc.
- **Console error:** Không có.
- **API/status code liên quan:** `GET /api/storefront/maps/autocomplete` (`200 OK`).
- **Screenshot:** `screenshots/desktop/sf_stores_address_autocomplete__1440x900__autocomplete_open__20261218T071006Z__ANTIGRAVITY_AUDIT_20261218_F9A4C2.png`
- **Component hoặc route nghi ngờ:** `apps/storefront/src/components/address-picker.tsx` hoặc tầng chuẩn hóa gợi ý `/maps/autocomplete` ở Backend.
- **Tần suất tái hiện:** Thường xuyên với tên đường lớn.
- **Đề xuất hướng sửa:** Deduplicate danh sách `suggestions` theo `display.trim().toLowerCase()` trước khi render listbox.
- **Trạng thái:** `Verified` *(Đã sửa & nghiệm thu trực tiếp ở Phase C — `2026-12-18`)*

---

### `BUG-UI-023` — Lỗi `404 Not Found` cho ảnh preview CMS `/images/banners/hero-noel-desktop.webp` trên domain `retail.ducnamdev.site` và `net::ERR_ABORTED` cho video `/videos/noel-hero-loop.mp4` trên Storefront
- **Mức độ:** `Medium`
- **Phân loại:** Lỗi media/ảnh
- **URL:** `https://retail.ducnamdev.site/website-admin` (mục `Nội dung website`) và `https://shop.ducnamdev.site/`
- **Vai trò tài khoản:** `admin` (Website Admin) & Khách hàng (Storefront)
- **Kích thước viewport:** Mọi viewport
- **Điều kiện trước khi lỗi:** Cấu hình CMS chứa đường dẫn tương đối `/images/banners/hero-noel-desktop.webp` (tệp nằm trong `apps/storefront/public/images/banners/`, không nằm trong `apps/web/public/`).
- **Các bước tái hiện:**
  1. Mở `https://retail.ducnamdev.site/website-admin` -> bấm `Nội dung website` (`cms`).
  2. Quan sát Network request cho `/images/banners/hero-noel-desktop.webp`.
  3. Mở `https://shop.ducnamdev.site/` -> quan sát Network request cho `/videos/noel-hero-loop.mp4` và script `static.cloudflareinsights.com/beacon.min.js`.
- **Kết quả mong đợi:** Trình xem trước CMS trên `retail.ducnamdev.site` phải ghép `storefront_app_origin` (`https://shop.ducnamdev.site`) cho các đường dẫn `/images/banners/*` để không bị `404`; CSP khớp cấu hình Cloudflare hoặc tắt tự chèn beacon trên Cloudflare.
- **Kết quả thực tế:**
  - `GET https://retail.ducnamdev.site/images/banners/hero-noel-desktop.webp` trả **`404 Not Found`**.
  - `GET https://shop.ducnamdev.site/videos/noel-hero-loop.mp4` bị `net::ERR_ABORTED` ở lần mount/unmount stage Hero.
  - `GET https://static.cloudflareinsights.com/beacon.min.js/...` bị chặn bởi `Content-Security-Policy` (`failure: "csp"`).
- **Console error:** `Refused to load the script 'https://static.cloudflareinsights.com/beacon.min.js/...' because it violates the following Content Security Policy directive...` và `Failed to load resource: the server responded with a status of 404 ()`.
- **API/status code liên quan:** `GET /images/banners/hero-noel-desktop.webp` (`404`), `beacon.min.js` (`CSP blocked`).
- **Screenshot:** `screenshots/desktop/wa_website_admin_cms__1440x900__normal__20261218T071405Z__ANTIGRAVITY_AUDIT_20261218_F9A4C2.png`
- **Component hoặc route nghi ngờ:** `apps/web/src/components/website-admin/cms-panel.tsx` (resolve URL ảnh tương đối sang `safeStorefrontUrl`), `apps/storefront/src/components/noel-animated-tree-stage.tsx`.
- **Tần suất tái hiện:** `100%`.
- **Đề xuất hướng sửa:** Trong `cms-panel.tsx`, nếu `image_url` bắt đầu bằng `/images/`, prefix bằng `safeStorefrontUrl`; trên Cloudflare Dashboard tắt auto-inject Web Analytics (hoặc cho phép trong `script-src` nếu chủ đích dùng); thêm `preload="metadata"` cho video Hero.
- **Trạng thái:** `Verified` *(Đã sửa & nghiệm thu trực tiếp ở Phase C — `2026-12-18`)*

---

### `BUG-UI-024` — Lỗi dấu chấm câu tiếng Việt (`"5.000đ/km. làm tròn lên."`) và nhãn `"Đơn thực tế / thử nghiệm"` trên giao diện vận hành
- **Mức độ:** `Low`
- **Phân loại:** Lỗi copy tiếng Việt
- **URL:** `https://shop.ducnamdev.site/stores`, `https://shop.ducnamdev.site/checkout`, và `https://retail.ducnamdev.site/website-admin` (`Tổng quan website`, `Chi nhánh & Niêm yết`)
- **Vai trò tài khoản:** Khách hàng & `admin`
- **Kích thước viewport:** Mọi viewport
- **Điều kiện trước khi lỗi:** Hiển thị tóm tắt chính sách phí giao hàng `summary_vi` và thẻ chỉ số đơn hàng trên `Tổng quan website`.
- **Các bước tái hiện:**
  1. Mở `/stores` hoặc `/checkout` -> đọc dòng dưới tiêu đề trang.
  2. Mở `/website-admin` (`Tổng quan website`) -> đọc dòng đầu tiên trong khối `Chỉ số đơn & nghĩa vụ hàng`.
- **Kết quả mong đợi:** Tiếng Việt đúng chính tả, dấu phẩy trước chữ thường (`"5.000đ/km, làm tròn lên."`) và dùng thuật ngữ vận hành trung tính (không dùng chữ `"thử nghiệm"` trên thẻ KPI sản phẩm theo `AGENTS.md` mục 4.2 & 6.2).
- **Kết quả thực tế:**
  - Chuỗi chính sách từ Backend render dấu chấm rồi viết thường: `"Miễn phí giao trong bán kính 5 km; phần vượt tính 5.000đ/km. làm tròn lên."`.
  - Thẻ tổng quan Website Admin hiển thị nhãn `"Đơn thực tế / thử nghiệm"`.
- **Console error:** Không có.
- **API/status code liên quan:** `GET /api/v1/commerce/admin/shipping-policy`, `GET /api/v1/commerce/admin/overview`.
- **Screenshot:** `screenshots/desktop/wa_website_admin_overview__1440x900__normal__20261218T071352Z__ANTIGRAVITY_AUDIT_20261218_F9A4C2.png`
- **Component hoặc route nghi ngờ:** Hàm `serialize_shipping_policy` ở Backend `services/api/app/modules/commerce/` và `apps/web/src/components/website-admin/website-admin-workspace.tsx`.
- **Tần suất tái hiện:** `100%`.
- **Đề xuất hướng sửa:** Sửa và rút gọn câu chính sách thành `"Miễn phí giao ≤ 5 km · Vượt tính 5.000 ₫/km (làm tròn lên)"`; đổi `"Đơn thực tế / thử nghiệm"` thành `"Đơn đã thanh toán / Chờ xử lý"`.
- **Trạng thái:** `Verified` *(Đã sửa & nghiệm thu trực tiếp ở Phase C — `2026-12-18`)*

---

### `BUG-UI-025` — Mật độ chữ dày đặc, lặp lại cùng một thông tin 3–6 lần trên nhiều màn hình (Storefront `/`, PDP, `/orders/[id]` và Retail `/dashboard`, `/reports`, `/assistant`)
- **Mức độ:** `Medium`
- **Phân loại:** Lỗi copy tiếng Việt & Thiết kế mật độ thông tin (theo yêu cầu trực tiếp của người dùng: *"bố trí ít chữ thôi, đừng có dày đặc chữ quá, ít chữ nhưng đọc phát phải hiểu luôn"*)
- **URL:** Storefront (`/`, `/products/[slug]`, `/checkout`, `/orders/[orderId]`) và Retail (`/dashboard`, `/products`, `/reports`, `/assistant`, `/change-password`, `/website-admin`)
- **Vai trò tài khoản:** Mọi vai trò
- **Kích thước viewport:** Đặc biệt gây chật trên `375×812`, `390×844` và `1280×800`
- **Điều kiện trước khi lỗi:** Mở giao diện mặc định của từng trang.
- **Các bước tái hiện & Bằng chứng thực tế:**
  1. **Storefront `/`:** Thông tin giờ mở cửa (`07:30 – 21:30`), nhận tại quầy, bán kính `5 km` và chuyển khoản QR bị lặp **3 tầng liên tiếp** (Top bar xanh đậm -> thanh chạy chữ đỏ dưới Hero -> 4 ô thẻ dịch vụ trắng).
  2. **Storefront Thẻ sản phẩm & PDP:** Mỗi thẻ sản phẩm xếp **7 tầng chữ** (lặp quy cách `Túi 5kg` cả ở pill lẫn tên sản phẩm; lặp giảm giá ở cả badge `Giảm 10%`, giá gạch ngang và pill `Tiết kiệm 11.800 ₫`). Trên PDP, câu mô tả mở đầu lặp lại y hệt Tên + Quy cách + Thương hiệu + Nhóm hàng vốn đã hiển thị ở 4 pill ngay phía trên và bảng thông số ngay phía dưới; cụm `"nhận từ 14:40 hôm nay"` lặp **6 lần** trong cùng một khung nhìn.
  3. **Storefront `/orders/[orderId]`:** Xếp 4 pill trạng thái cạnh nhau (`Chờ thanh toán`, `Chưa thanh toán`, `Đang chờ`, `Chờ chuyển khoản`) + 3 đoạn văn hướng dẫn chuyển khoản dài dòng.
  4. **Retail `/dashboard`:** Tiêu đề `"Tổng quan kinh doanh"` in lặp 2 lần cách nhau `60px`; 3 dòng văn bản giải thích cách bấm tab `"Phân tích chuyên sâu theo nghiệp vụ"`.
  5. **Retail `/reports` & `/assistant`:** `/reports` trải 11 nút loại báo cáo + đoạn mô tả dài 2 dòng chiếm hết nửa màn hình trên; `/assistant` xếp 2 thanh chip trạng thái + 4 câu hỏi gợi ý dài cả câu + đoạn giải thích quy trình đối chiếu.
- **Kết quả mong đợi:** Mỗi thông tin chỉ xuất hiện **1 lần ở đúng vị trí trọng tâm**, nhãn ngắn `3–8 từ`, nhìn lướt 1 giây hiểu ngay hành động cần làm.
- **Kết quả thực tế:** Nhiều màn hình đạt `450 – 1.200+` từ hiển thị cùng lúc, gây mỏi mắt và đẩy dữ liệu chính xuống dưới fold.
- **Console error:** Không có.
- **API/status code liên quan:** Không liên quan.
- **Screenshot:** `screenshots/desktop/sf_products_gao-trang-tui-5kg-da22-p-0050__1440x900__normal__20261218T070939Z__ANTIGRAVITY_AUDIT_20261218_F9A4C2.png`, `screenshots/desktop/retail_reports__1440x900__normal__20261218T071216Z__ANTIGRAVITY_AUDIT_20261218_F9A4C2.png`, `screenshots/desktop/retail_assistant__1440x900__normal__20261218T071236Z__ANTIGRAVITY_AUDIT_20261218_F9A4C2.png`
- **Component hoặc route nghi ngờ:** Xem bảng ánh xạ câu chữ cũ → câu chữ mới từng file chi tiết trong `design-review.md`.
- **Tần suất tái hiện:** `100%`.
- **Đề xuất hướng sửa:** Áp dụng bộ quy chuẩn rút gọn câu chữ (`Microcopy Overhaul`) đã biên soạn chi tiết cho từng route trong `design-review.md`.
- **Trạng thái:** `Verified` *(Đã sửa & nghiệm thu trực tiếp ở Phase C — `2026-12-18`)*

---

### `BUG-UI-026` — Xung đột ràng buộc `ForeignKey("auth_users.id", ondelete="SET NULL")` trên `central_audit_events` với trigger bất biến `prevent_central_audit_mutation()`
- **Mức độ:** `Medium`
- **Phân loại:** Lỗi sai quyền / Kiến trúc quản trị tài khoản & kiểm toán (`AUDIT-67`)
- **URL:** `https://retail.ducnamdev.site/settings` & tầng PostgreSQL (`central_audit_events` -> `auth_users`)
- **Vai trò tài khoản:** `admin`
- **Kích thước viewport:** Không phụ thuộc viewport (ràng buộc cơ sở dữ liệu)
- **Điều kiện trước khi lỗi:** Một tài khoản nội bộ trong `auth_users` đã từng đăng nhập hoặc đổi mật khẩu (sinh ít nhất 1 bản ghi trong bảng kiểm toán bất biến `central_audit_events` có `actor_user_id = auth_users.id`).
- **Các bước tái hiện:**
  1. Tạo tài khoản thành viên tạm thời trên `/settings` và đăng nhập qua `/change-password`.
  2. Thực hiện thu hồi vĩnh viễn (`DELETE FROM auth_users WHERE id = ...`) khi dọn tài khoản.
- **Kết quả mong đợi:** Xóa được bản ghi `auth_users` không còn sử dụng mà **vẫn giữ nguyên 100% tính bất biến** (không sửa, không xóa) của các dòng lịch sử trong `central_audit_events` (vốn đã lưu sẵn `actor_username_redacted` và `actor_role`).
- **Kết quả thực tế:** Cột `central_audit_events.actor_user_id` khai báo `ON DELETE SET NULL`, nên khi xóa dòng cha ở `auth_users`, PostgreSQL tự động phát lệnh nội bộ `UPDATE central_audit_events SET actor_user_id = NULL` và bị chặn ngay bởi trigger `trg_central_audit_events_immutable` (`CENTRAL_AUDIT_APPEND_ONLY_IMMUTABLE: central_audit_events records cannot be modified or deleted`).
- **Console error / DB error:** `psycopg.errors.RaiseException: CENTRAL_AUDIT_APPEND_ONLY_IMMUTABLE: central_audit_events records cannot be modified or deleted`
- **API/status code liên quan:** Tầng ORM `services/api/app/modules/audit/models.py` (dòng `62–66`) & migration `20261127_0037_create_central_audit_privacy_backup_tables.py`.
- **Screenshot:** `screenshots/desktop/retail_audit__1440x900__normal__20261218T071314Z__ANTIGRAVITY_AUDIT_20261218_F9A4C2.png`
- **Component hoặc route nghi ngờ:** `services/api/app/modules/audit/models.py` (`CentralAuditEvent.actor_user_id` và `location_id`).
- **Tần suất tái hiện:** `100%` đối với mọi `auth_users` đã phát sinh sự kiện audit.
- **Đề xuất hướng sửa:** Bỏ ràng buộc `ForeignKey(..., ondelete="SET NULL")` trên `central_audit_events.actor_user_id` (giữ kiểu `BigInteger, nullable=True, index=True` như mã tham chiếu lịch sử độc lập cùng `actor_username_redacted`), để `central_audit_events` tuyệt đối bất biến 100% mà không khóa cứng việc xóa tài khoản nhân sự cũ.
- **Trạng thái:** `Verified` *(Đã sửa & nghiệm thu trực tiếp ở Phase C — `2026-12-18`)*

