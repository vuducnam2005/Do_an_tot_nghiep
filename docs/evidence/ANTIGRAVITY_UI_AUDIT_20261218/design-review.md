# Đánh Giá Thiết Kế & Đề Xuất Tinh Gọn Câu Chữ Giao Diện (`design-review.md`)

- **Mã phiên kiểm thử:** `ANTIGRAVITY_AUDIT_20261218_F9A4C2`
- **Nguồn quan sát:** Thao tác trực tiếp trên trình duyệt Antigravity (`https://shop.ducnamdev.site` & `https://retail.ducnamdev.site`) và `224` ảnh chụp thực tế tại `1440×900`, `1280×800`, `768×1024`, `390×844`, `375×812`.
- **Kim chỉ nam thiết kế bổ sung của người dùng:**
  > **“Các phần giao diện thì bố trí ít chữ thôi, đừng có dày đặc chữ quá, ít chữ nhưng đọc phát phải hiểu luôn.”**

---

## 1. Quy Tắc Rút Gọn Chữ Toàn Hệ Thống (Microcopy Design Rules)

Từ quan sát trực tiếp trên cả Storefront và Retail Admin, nguyên nhân khiến giao diện hiện tại dày đặc chữ nằm ở **4 thói quen lặp thông tin**:
1. **Lặp tiêu đề trang 2 lần:** Header `AppShell` đã có tiêu đề `h1`, nhưng thẻ đầu tiên trong trang lại in lại đúng tiêu đề đó kèm một câu mô tả giải thích hiển nhiên (18–28 từ).
2. **Giải thích cách bấm nút/tab bằng câu văn dài:** Ví dụ *"Chọn một tab bên trên (như Mục tiêu & Biến động) để mở các khối phân tích chuyên sâu theo nhu cầu"* — người dùng nhìn tab đã hiểu là bấm được, không cần câu hướng dẫn.
3. **Lặp cùng một thuộc tính 3–6 lần trên một thẻ/trang:** Thẻ sản phẩm lặp quy cách (`Túi 5kg`) + lặp khuyến mãi 3 chỗ (`Giảm 10%`, giá gạch ngang, `Tiết kiệm 11.800 ₫`); PDP lặp giờ nhận hàng 6 lần.
4. **Đưa quy chế kế toán/kỹ thuật dài 2–3 dòng ra đầu trang:** Thay vì đặt trong icon `?` (Tooltip/Popover), các trang `/reports`, `/assistant`, `/website-admin` in nguyên đoạn giải thích công thức ngay dưới tiêu đề.

**Chuẩn câu chữ mới đề xuất cho Phase sửa lỗi:**
- **Tiêu đề trang:** Chỉ xuất hiện **1 lần** duy nhất (`<= 4 từ`). Bỏ câu phụ giải thích nếu tiêu đề đã tự rõ nghĩa.
- **Thẻ KPI:** `Nhãn ngắn (2–4 từ)` + `Con số chính tabular-nums` + `1 chip phụ <= 4 từ` (tuyệt đối không viết câu giải thích công thức dưới số KPI).
- **Trạng thái Rỗng (Empty State):** `1 dòng tiêu đề <= 5 từ` + `1 nút hành động` (ví dụ: **`Chưa có giao dịch`** + nút `[Nhập tệp bán hàng]`).
- **Chính sách / Công thức:** Thu vào icon `Info` (`16px`) mở popover khi bấm hoặc di chuột.

---

## 2. Đánh Giá Chi Tiết Từng Route — Storefront (`https://shop.ducnamdev.site`)

### 2.1. Khung Chung Storefront (`SiteShell`) & Trang Chủ (`/`)
- **Screenshot minh họa:**
  - Desktop: `screenshots/desktop/sf_home__1440x900__normal__20261218T070924Z__ANTIGRAVITY_AUDIT_20261218_F9A4C2.png`, `screenshots/desktop/sf_home__1280x800__normal__20261218T071010Z__ANTIGRAVITY_AUDIT_20261218_F9A4C2.png`
  - Mega-menu: `screenshots/desktop/sf_home_mega_menu__1440x900__modal_open__20261218T070928Z__ANTIGRAVITY_AUDIT_20261218_F9A4C2.png`
  - Mobile `375×812`: `screenshots/mobile/sf_home__375x812__normal__20261218T071055Z__ANTIGRAVITY_AUDIT_20261218_F9A4C2.png`, `screenshots/mobile/sf_home_mobile_drawer__375x812__mobile_menu_open__20261218T071056Z__ANTIGRAVITY_AUDIT_20261218_F9A4C2.png`
- **Vấn đề bố cục:** Cấu trúc 3 tầng Header + Hero + 3 banner nhóm hàng cân đối, thoáng; tuy nhiên thanh danh mục ngang ở Tier C bị thiếu không gian bên phải khiến mục cuối bị cắt chữ, và pill chọn chi nhánh `"Cơ sở Huỳnh Thúc Kháng"` rớt thành 2 dòng.
- **Vấn đề màu sắc:** Bảng màu trắng `#F7FAF8` – xanh lá `#15803D` rất sạch, độ tương phản chữ `#0E2419` đạt `> 15:1`. Tuy nhiên nút mặt trăng (Dark Mode) trên Header mâu thuẫn với quy tắc `color-scheme: light only` của `DESIGN.md`.
- **Vấn đề typography:** Font `Be Vietnam Pro` hiển thị dấu tiếng Việt rõ nét; nhưng tên danh mục dài trong lưới `Danh mục nổi bật` chưa có `break-words`/`line-clamp-2` nên tràn khung.
- **Vấn đề điều hướng:** Mega-menu mở nhanh, đóng tốt bằng `Escape` và click ngoài; danh mục cuối trên thanh ngang (`"Gia vị"` -> `"Gia v"`) bị cắt sát nút `Đơn hàng`.
- **Vấn đề mật độ thông tin (Quá nhiều chữ lặp):**
  - Cùng một thông tin giờ mở cửa (`07:30 – 21:30`), nhận tại quầy, giao miễn phí `5 km` và thanh toán QR lặp lại **3 lần liên tiếp** trong `500px` đầu trang (Top bar xanh lá -> Thanh chữ đỏ dưới Hero -> 4 thẻ trắng dưới Hero), cộng thêm khối `"Vì sao nên mua sắm tại Cửa Hàng Trực Tuyến?"` lặp lại lần thứ 4 ở cuối trang!
  - **Bảng rút gọn chữ đề xuất:**
    | Vị trí | Hiện tại (dài / lặp) | Đề xuất rút gọn (đọc hiểu ngay) |
    |---|---|---|
    | Top bar trái | `Nhận tại quầy Cơ sở Phố Xốm · Nhận từ 14:40 hôm nay (chuẩn bị 30 phút)` | `Nhận quầy từ 14:40 · Giao miễn phí ≤ 5 km` |
    | Thanh đỏ dưới Hero | 5 câu khẩu hiệu dài chạy ngang dưới banner | **Bỏ hoàn toàn** (đã có 4 thẻ dịch vụ ngay bên dưới) |
    | 4 ô dịch vụ dưới Hero | 4 tiêu đề + 4 dòng mô tả phụ (8 dòng chữ) | Giữ **4 chip 1 dòng**: `Nhận quầy sau 30p` · `Tồn thật theo quầy` · `Mở cửa 07:30–21:30` · `Chuyển khoản VietQR` |
    | Khối "Vì sao nên mua sắm..." | Cả một section 5 thẻ chữ cuối trang lặp lại 4 ô trên | **Lược bỏ khối này**, đưa thẳng danh sách `Chi nhánh phục vụ` lên gần kệ hàng |
- **Vấn đề ảnh:** Ảnh Hero và 3 banner phụ sắc nét; video nền `/videos/noel-hero-loop.mp4` bị `ERR_ABORTED` lúc chuyển trang; một số ảnh trong khối `Siêu Sale` trên mobile `375×812` chậm giải mã khi cuộn nhanh.
- **Vấn đề bảng/card:** Thẻ sản phẩm đang xếp **7 tầng chữ** (xem mục `2.2` bên dưới).
- **Vấn đề mobile:** Lưới `2×2` sản phẩm trên `375×812` cân đối; drawer danh mục mở mượt; thanh điều hướng dưới cố định rõ ràng.
- **Vấn đề accessibility:** Đạt tương phản tốt, có `aria-label` trên giỏ hàng/yêu thích/hỗ trợ.
- **Vấn đề loading/empty/error:** Lần tải đầu kệ `Sản phẩm nổi bật` còn hiện 5 khung skeleton sau `1.4s` (nên SSR dữ liệu kệ đầu tiên).
- **Component nên tái sử dụng & File có thể sửa:** `SiteShell` (`apps/storefront/src/components/site-shell.tsx`), `HomeHeroCarousel` (`apps/storefront/src/components/home-hero-carousel.tsx`), `ProductCard` (`apps/storefront/src/components/product-card.tsx`), `apps/storefront/src/app/page.tsx`.
- **Mức ưu tiên:** **`P1`**

---

### 2.2. Danh Mục & Tìm Kiếm (`/products`, `/sale`) và Chi Tiết Sản Phẩm (`/products/[slug]`)
- **Screenshot minh họa:**
  - Catalog Desktop & Mobile Filter: `screenshots/desktop/sf_products__1440x900__normal__20261218T070936Z__ANTIGRAVITY_AUDIT_20261218_F9A4C2.png`, `screenshots/mobile/sf_products_mobile_filter__375x812__drawer_open__20261218T071058Z__ANTIGRAVITY_AUDIT_20261218_F9A4C2.png`
  - Empty Search: `screenshots/desktop/sf_products_search_empty__1440x900__empty__20261218T070934Z__ANTIGRAVITY_AUDIT_20261218_F9A4C2.png`
  - PDP & Sale Before/After: `screenshots/desktop/sf_products_gao-trang-tui-5kg-da22-p-0050__1440x900__normal__20261218T070939Z__ANTIGRAVITY_AUDIT_20261218_F9A4C2.png`, `screenshots/before-after/sf_pdp_test_product_sale_active_24k__1440x900__sale_active_24000vnd__20261218T072029Z__ANTIGRAVITY_AUDIT_20261218_F9A4C2.png`
- **Vấn đề bố cục & thẻ `<select>`:** Ô `Sắp xếp` trên `/products` và `/sale` bị đẩy chữ sát mép trên; trên PDP, badge tên chiến dịch khuyến mãi dài bị cắt giữa chữ.
- **Vấn đề màu sắc & typography:** Giá đỏ/xanh lá nổi bật, số `tabular-nums` thẳng hàng.
- **Vấn đề điều hướng:** Breadcrumb trên PDP rõ ràng; bộ lọc Bottom Sheet trên mobile `375×812` dễ thao tác.
- **Vấn đề mật độ thông tin (Thẻ sản phẩm 7 tầng chữ & PDP lặp 3–6 lần):**
  - **Trên mỗi `ProductCard`:** Đang nhồi `Badge Giảm 10%` + `Pill Túi 5kg` + `GẠO VÀ NGŨ CỐC ĐÓNG GÓI` + `Tên sản phẩm (đã có chữ túi 5kg)` + `Còn 148 tại cơ sở` + `106.200 ₫ / túi` + `118.000 ₫` + `Tiết kiệm 11.800 ₫` + `Thêm vào giỏ`.
    -> **Đề xuất rút gọn `ProductCard` xuống 4 tầng thoáng sạch:**
    1. Khung ảnh vuông (góc trái gắn `-10%`, góc phải nút Tim).
    2. Tên sản phẩm tối đa 2 dòng *(bỏ dòng chữ hoa tên danh mục và bỏ pill `Túi 5kg` khi tên đã có quy cách)*.
    3. Giá bán `106.200 ₫` + giá cũ gạch ngang `118.000 ₫` trên cùng 1 dòng *(bỏ pill `Tiết kiệm 11.800 ₫` vì đã có `-10%`)*.
    4. Dòng `Còn 148` ngắn gọn + nút `+ Thêm vào giỏ`.
  - **Trên trang chi tiết sản phẩm (`/products/[slug]`):**
    | Khối trên PDP | Hiện tại (dư chữ) | Đề xuất rút gọn |
    |---|---|---|
    | Đoạn mô tả ngắn dưới giá | `Gạo trắng thơm A An túi 5kg (Túi 5 kg) — thương hiệu A An, nhóm gạo và ngũ cốc đóng gói.` *(lặp 100% tiêu đề & 3 chip ngay trên)* | **Ẩn nếu trùng thông số cơ bản**; chỉ hiện khi có ghi chú đặc tính riêng |
    | Bảng `Tình trạng theo chi nhánh` | Lặp cụm `· nhận từ 14:40 hôm nay` ở cả **5 dòng cơ sở** + 2 dòng chú thích dài bên dưới | Tiêu đề bảng ghi `Tồn theo cơ sở (nhận sau 30 phút)`, mỗi dòng chỉ hiện `Cơ sở Cầu Giấy` — **`Còn 167`** |
    | Khối `Chính sách nhận hàng & đổi trả` | Đoạn văn 38 từ giải thích quy trình | 3 gạch đầu dòng ngắn (`Kiểm hàng khi nhận`, `Đổi trả nếu rách/lỗi`, `Hỗ trợ trong mục Đơn hàng`) |
- **Vấn đề ảnh, mobile, accessibility, loading/empty/error:** Ảnh `object-contain` chuẩn tỷ lệ, không méo; trạng thái tìm kiếm rỗng (`0` kết quả) rõ ràng, có nút `Xóa bộ lọc`; mobile ẩn bottom-nav trên PDP đúng thiết kế để không che CTA mua hàng.
- **File/component có thể sửa:** `apps/storefront/src/components/product-card.tsx`, `apps/storefront/src/app/products/[slug]/page.tsx`, `apps/storefront/src/app/products/page.tsx`, `apps/storefront/src/app/sale/page.tsx`.
- **Mức ưu tiên:** **`P0`** (tác động trực tiếp tỷ lệ đọc & mua hàng trên mobile/desktop).

---

### 2.3. Hệ Thống Cửa Hàng (`/stores`), Giỏ Hàng (`/cart`), Thanh Toán (`/checkout`) & Chi Tiết Đơn QR (`/orders/[orderId]`)
- **Screenshot minh họa:**
  - Bản đồ & Autocomplete: `screenshots/desktop/sf_stores_nearest_branch__1440x900__resolved__20261218T071008Z__ANTIGRAVITY_AUDIT_20261218_F9A4C2.png`
  - Giỏ hàng & Đơn QR: `screenshots/desktop/sf_cart_populated_qty_2_48k__1440x900__populated_48000vnd__20261218T072039Z__ANTIGRAVITY_AUDIT_20261218_F9A4C2.png` *(luồng kiểm thử)*, `screenshots/before-after/sf_orders_cord_e0a38d53dd0efe401d99_qr_loaded__1440x900__qr_loaded_48000vnd_pending__20261218T075638Z__ANTIGRAVITY_AUDIT_20261218_F9A4C2.png`
  - Chặn xem đơn chéo (RBAC `404`): `screenshots/errors/sf_orders_cross_customer_b_blocked__1440x900__rbac_404_order_not_found__20261218T075428Z__ANTIGRAVITY_AUDIT_20261218_F9A4C2.png`
- **Vấn đề bố cục, màu sắc, typography, điều hướng:**
  - Bản đồ cơ sở + tính khoảng cách OSRM/Haversine trực quan; luồng QR VietQR MB hiển thị sắc nét, nút sao chép số tài khoản/nội dung tiện lợi.
  - Thẻ `<select>` `Cơ sở xử lý đơn` trên `/checkout` bị lệch chữ lên mép trên.
- **Vấn đề mật độ thông tin & lỗi chính tả:**
  - Lỗi dấu chấm: `"5.000đ/km. làm tròn lên."`.
  - Trang `/orders/[orderId]` hiển thị **4 badge trạng thái cạnh nhau** (`Chờ thanh toán`, `Chưa thanh toán`, `Đang chờ`, `Chờ chuyển khoản`) gây rối mắt, kèm 3 hộp hướng dẫn chuyển khoản dài dòng.
  - **Bảng rút gọn chữ đề xuất:**
    | Màn hình | Hiện tại | Đề xuất rút gọn |
    |---|---|---|
    | `/stores` & `/checkout` subtitle | `Mỗi đơn được xử lý bởi một cơ sở duy nhất. Miễn phí giao trong bán kính 5 km; phần vượt tính 5.000đ/km. làm tròn lên.` | `Giao miễn phí ≤ 5 km · Vượt tính 5.000 ₫/km` |
    | `/checkout` ô ghi chú địa chỉ | `Ghi chú giao hàng (số tầng, căn hộ, cổng vào — không ảnh hưởng tọa độ)` | `Ghi chú địa chỉ (tầng, tòa nhà, cổng...)` |
    | `/orders/[orderId]` cụm trạng thái | 4 pill: `Chờ thanh toán` + `Chưa thanh toán` + `Đang chờ` + `Chờ chuyển khoản` | Giữ **1 badge chính**: `Chờ chuyển khoản` (hoặc `Chờ đối soát` sau khi khách bấm báo chuyển) |
    | `/orders/[orderId]` hướng dẫn QR | `Mã QR nhận tiền cố định. Sau khi quét, vui lòng nhập đúng số tiền và nội dung chuyển khoản bên cạnh trên ứng dụng ngân hàng.` | `Quét mã QR, nhập đúng số tiền và nội dung bên cạnh.` |
    | `/orders/[orderId]` thời hạn giữ hàng | `Thời hạn giữ hàng cho đơn: 15:05 18/12/2026. Việc bấm báo đã chuyển khoản không kéo dài thời hạn giữ hàng.` | `Giữ hàng đến 15:05 18/12/2026.` |
- **Vấn đề bản đồ & loading/empty/error:** Autocomplete trả một vài gợi ý trùng nhãn (cần khử trùng theo `display`); trang `/orders/[id]` khi đang tải hiện dòng chữ đơn giản `"Đang tải chi tiết đơn..."` suốt ~2s (nên dùng khung Skeleton 2 cột đồng bộ).
- **File/component có thể sửa:** `apps/storefront/src/components/address-picker.tsx`, `apps/storefront/src/app/checkout/page.tsx`, `apps/storefront/src/app/orders/[orderId]/page.tsx`, `apps/storefront/src/app/stores/page.tsx`.
- **Mức ưu tiên:** **`P1`**

---

### 2.4. Đăng Nhập, Đăng Ký, Tài Khoản, Yêu Thích & CSKH Storefront (`/login`, `/register`, `/account`, `/wishlist`, `/support`)
- **Screenshot minh họa:**
  - `screenshots/desktop/sf_login__1440x900__normal__20261218T070953Z__ANTIGRAVITY_AUDIT_20261218_F9A4C2.png`
  - `screenshots/errors/sf_login_invalid_credentials__1440x900__error__20261218T071003Z__ANTIGRAVITY_AUDIT_20261218_F9A4C2.png`
  - `screenshots/mobile/sf_support__375x812__normal__20261218T071110Z__ANTIGRAVITY_AUDIT_20261218_F9A4C2.png`
- **Đánh giá tổng hợp:** Đây là nhóm trang **gọn gàng và ít chữ nhất** trên Storefront — form `/login` và `/register` sạch, chiều cao nút `44px` chuẩn cảm ứng mobile, lỗi đăng nhập sai rõ ràng không lộ stack trace, `/support` đồng bộ tin nhắn CSKH và huy hiệu đếm màu đỏ chính xác.
- **Đề xuất tinh chỉnh nhỏ (`P2`):** Rút câu phụ `/register` thành `"Theo dõi đơn hàng và sổ địa chỉ giao nhanh."`.
- **File liên quan:** `apps/storefront/src/app/{login,register,account,support,wishlist}/page.tsx`.

---

## 3. Đánh Giá Chi Tiết Từng Route — Retail & Website Admin (`https://retail.ducnamdev.site`)

### 3.1. Cổng Đăng Nhập (`/login`), Đổi Mật Khẩu (`/change-password`) & Khung `AppShell`
- **Screenshot minh họa:**
  - `screenshots/desktop/retail_login__1440x900__normal__20261218T071145Z__ANTIGRAVITY_AUDIT_20261218_F9A4C2.png`
  - `screenshots/mobile/retail_login__375x812__normal__20261218T071638Z__ANTIGRAVITY_AUDIT_20261218_F9A4C2.png`
  - `screenshots/desktop/retail_change-password__1440x900__normal__20261218T071349Z__ANTIGRAVITY_AUDIT_20261218_F9A4C2.png`
  - `screenshots/mobile/retail_dashboard_mobile_sidebar__375x812__mobile_menu_open__20261218T071605Z__ANTIGRAVITY_AUDIT_20261218_F9A4C2.png`
- **Vấn đề bố cục, màu sắc, điều hướng:**
  - `/login` chia 2 cột Navy `#102A43` / Surface `#FFFFFF` rất chuyên nghiệp, trên `375×812` đưa thẳng form lên khung nhìn đầu.
  - Trên `AppShell`: cần bỏ `uppercase` khỏi tiêu đề nhóm Sidebar, bỏ chip tài khoản bị lặp & cắt chữ `"QT Quản trị viên hệ t..."` ở góc phải Header (giữ ở chân Sidebar), và bỏ nút `Nền tối` / mặt trăng để tuân thủ `color-scheme: light only`.
- **Rút gọn chữ đề xuất:**
  - Trên `/login`: 3 đoạn mô tả dài ở chân cột Navy (`Tổng quan doanh thu`, `Kiểm soát chất lượng`, `Dự báo & Quyết định` — tổng 48 từ) -> rút thành **3 gạch ngắn 4 từ**: `Doanh thu theo kỳ` · `Kiểm định dữ liệu` · `Dự báo có đối chứng`.
  - Trên `/change-password`: Hộp cảnh báo vàng 29 từ -> rút thành **`"Đổi mật khẩu khởi tạo (tối thiểu 12 ký tự) để bắt đầu."`** (11 từ).
- **File có thể sửa:** `apps/web/src/components/auth/login-view.tsx`, `apps/web/src/app/change-password/page.tsx`, `apps/web/src/components/layout/app-shell.tsx`.
- **Mức ưu tiên:** **`P1`**

---

### 3.2. Tổng Quan Kinh Doanh (`/dashboard`)
- **Screenshot minh họa:**
  - Desktop: `screenshots/desktop/retail_dashboard__1440x900__normal__20261218T071152Z__ANTIGRAVITY_AUDIT_20261218_F9A4C2.png`
  - Sidebar thu gọn `68px`: `screenshots/desktop/retail_dashboard_sidebar_collapsed__1440x900__sidebar_collapsed__20261218T071153Z__ANTIGRAVITY_AUDIT_20261218_F9A4C2.png`
  - Mobile `375×812`: `screenshots/mobile/retail_dashboard__375x812__normal__20261218T071605Z__ANTIGRAVITY_AUDIT_20261218_F9A4C2.png`
- **Vấn đề bố cục & trạng thái rỗng:**
  - Lặp tiêu đề `"Tổng quan kinh doanh"` 2 lần ở đầu trang.
  - Khối skeleton xám rỗng nằm cố định bên dưới `"Chưa có dữ liệu giao dịch"` (`BUG-UI-005`).
  - Trên giao diện `branch_manager`, badge `"1 mục"` bị bóp thành 2 dòng (`BUG-UI-013`).
- **Rút gọn chữ đề xuất:**
  | Khối hiện tại | Đề xuất rút gọn |
  |---|---|
  | Tiêu đề thẻ đầu trang lặp lại `Tổng quan kinh doanh` + 4 mảnh metadata | Bỏ tiêu đề lặp; gộp metadata + bộ lọc kỳ vào **1 thanh toolbar ngang gọn** |
  | `Phân tích chuyên sâu theo nghiệp vụ` + `Dữ liệu chuyên sâu được tải tức thì khi mở từng nhóm nghiệp vụ` + `Chọn một tab bên trên (như Mục tiêu & Biến động) để mở các khối phân tích chuyên sâu theo nhu cầu.` (3 dòng hướng dẫn) | Giữ đúng tiêu đề **`Phân tích chuyên sâu`** cạnh 3 nút tab; tự động mở sẵn tab `Tồn kho & Chất lượng` khi doanh thu = `0` thay vì hiện hộp chữ hướng dẫn bấm tab |
- **File có thể sửa:** `apps/web/src/app/dashboard/page.tsx` và các component trong `apps/web/src/components/dashboard/`.
- **Mức ưu tiên:** **`P0`**

---

### 3.3. Sản Phẩm & Tồn Kho (`/products`) và Sổ Kho & Điều Chuyển (`/inventory`)
- **Screenshot minh họa:**
  - `/products` Desktop & Mobile: `screenshots/desktop/retail_products__1440x900__normal__20261218T071202Z__ANTIGRAVITY_AUDIT_20261218_F9A4C2.png`, `screenshots/mobile/retail_products__375x812__normal__20261218T071607Z__ANTIGRAVITY_AUDIT_20261218_F9A4C2.png`, `screenshots/desktop/retail_products_detail_drawer__1440x900__drawer_open__20261218T071204Z__ANTIGRAVITY_AUDIT_20261218_F9A4C2.png`
  - `/products` RBAC `viewer` & `branch_staff`: `screenshots/desktop/retail_products_rbac_viewer__1440x900__rbac_viewer__20261218T075429Z__ANTIGRAVITY_AUDIT_20261218_F9A4C2.png`, `screenshots/desktop/retail_products_rbac_branch_staff__1440x900__rbac_branch_staff__20261218T075432Z__ANTIGRAVITY_AUDIT_20261218_F9A4C2.png`
  - `/inventory`: `screenshots/desktop/retail_inventory__1440x900__normal__20261218T071206Z__ANTIGRAVITY_AUDIT_20261218_F9A4C2.png`
- **Vấn đề bố cục, bảng/card & hiệu năng:**
  - Thanh tab `/products` và `/inventory` đụng cụm nút bên phải ở `1440×900`, cắt `"Bảng giá theo kỳ"` thành `"Bảng g"` và làm rớt dòng `+ Thêm sản phẩm` (`BUG-UI-006`).
  - Số tiền `1.058.646.179.500 ₫` tràn sát mép phải thẻ KPI.
  - Trên mobile `375×812`, `/products` chuyển từ bảng sang thẻ dọc rất tốt (không tràn ngang!), dễ đọc.
  - Trên `/inventory`, bắt buộc sửa combobox tìm sản phẩm kiểm kê (`BUG-UI-001`) và thu gọn dòng SKU trong lịch sử phiếu (`BUG-UI-016`).
- **Rút gọn chữ đề xuất trong bảng `/products`:**
  - Cột `Biên lãi %`: Đang lặp chữ `· Ổn định` ở cả 20 dòng (`22,22% · Ổn định`). **Đề xuất:** Chỉ hiện **`22,2%`** (chỉ gắn nhãn chữ `Biên mỏng` hoặc `Bán lỗ` khi thực sự cần cảnh báo!).
  - Cột `Doanh thu & Lãi gộp kỳ`: Khi = 0 đang in 2 dòng `-` và `DT: 0 ₫ · 0 đv` lặp 20 lần. **Đề xuất:** Chỉ hiện **`0 ₫`** nhạt màu (`text-text-muted`).
- **File có thể sửa:** `apps/web/src/components/products/products-view.tsx`, `apps/web/src/components/inventory/{inventory-view.tsx,inventory-stocktakes-docs-tab.tsx,inventory-transfers-tab.tsx}`.
- **Mức ưu tiên:** **`P0`**

---

### 3.4. Phân Tích Doanh Thu (`/analytics`) và Báo Cáo & Xuất Tệp (`/reports`)
- **Screenshot minh họa:**
  - `/analytics`: `screenshots/desktop/retail_analytics__1440x900__normal__20261218T071214Z__ANTIGRAVITY_AUDIT_20261218_F9A4C2.png`
  - `/reports`: `screenshots/desktop/retail_reports__1440x900__normal__20261218T071216Z__ANTIGRAVITY_AUDIT_20261218_F9A4C2.png`, `screenshots/desktop/retail_reports_loaded_zero_revenue__1440x900__loaded_empty_revenue__20261218T075451Z__ANTIGRAVITY_AUDIT_20261218_F9A4C2.png`
- **Vấn đề bố cục & điều hướng:**
  - `/analytics`: 8 ô lọc trên 1 hàng cắt chữ `<select>` (`"Không so sánh k"`, `"Tất cả danh mụ"`, `"Tất cả mặt hàn"` — `BUG-UI-007`).
  - `/reports`: Hiển thị cùng lúc **11 nút chọn loại báo cáo** thành 2 hàng dày đặc + 6 nút hành động xuất tệp + 5 ô lọc ngày/đơn vị, đẩy phần bảng xem trước xuống cuối màn hình.
- **Rút gọn chữ đề xuất:**
  - Trên `/analytics`: Thẻ KPI `Giá trị đơn bình quân` khi `0` đơn đang hiện chữ khổng lồ **`Không xác định`** kèm dòng `"Doanh thu chia số đơn duy nhất"`, và thẻ `Chênh lệch so kỳ` hiện **`Chưa bật`** kèm `"Chọn chế độ so sánh kỳ để đối chiếu"`. -> Đổi cả 2 giá trị rỗng thành dấu **`—`** gọn sạch với chú thích 2–3 từ (`Chưa có đơn`, `Tắt so sánh`); bỏ hẳn dòng giải thích công thức `"Đơn riêng biệt, không cộng trùng"`, `"Đơn vị hàng hóa đã xuất bán"`.
  - Trên `/reports`: Gom 11 nút báo cáo vào **1 `<select>` hoặc 3 nhóm tab gọn** (`Doanh thu` · `Sản phẩm & Tồn kho` · `Quản trị & Dự báo`) và ẩn câu mô tả dài `"Báo cáo quản trị đầy đủ gồm Tổng quan kèm biểu đồ, Xu hướng..."` vào tooltip `?`.
- **File có thể sửa:** `apps/web/src/app/analytics/page.tsx`, `apps/web/src/components/reports/reports-view.tsx`.
- **Mức ưu tiên:** **`P1`**

---

### 3.5. Cố Vấn Kinh Doanh (`/advisor`), Dự Báo Nhu Cầu (`/forecasting`), Hỗ Trợ Quyết Định (`/decisions`) & Trợ Lý AI (`/assistant`)
- **Screenshot minh họa:**
  - `/advisor`: `screenshots/desktop/retail_advisor__1440x900__normal__20261218T071218Z__ANTIGRAVITY_AUDIT_20261218_F9A4C2.png`
  - `/forecasting`: `screenshots/desktop/retail_forecasting_loaded_zero_revenue__1440x900__loaded_honest_stop__20261218T075445Z__ANTIGRAVITY_AUDIT_20261218_F9A4C2.png`
  - `/decisions`: `screenshots/desktop/retail_decisions__1440x900__normal__20261218T071230Z__ANTIGRAVITY_AUDIT_20261218_F9A4C2.png`
  - `/assistant`: `screenshots/desktop/retail_assistant__1440x900__normal__20261218T071236Z__ANTIGRAVITY_AUDIT_20261218_F9A4C2.png`
- **Vấn đề chính & hướng thiết kế:**
  1. **`/forecasting`:** Trạng thái dừng dự báo khi doanh thu = 0 rất trung thực, nhưng hiện đang lặp 3 badge + 1 tiêu đề dài + 1 câu phụ cùng nói về một việc (*chưa đủ ngày giao dịch*).
     - **Rút gọn:** Tiêu đề **`Chưa đủ dữ liệu để dự báo (0/93 ngày)`** + câu phụ ngắn **`Cần tối thiểu 93 ngày có giao dịch bán hàng.`** (giảm 60% chữ, hiểu ngay trong 1 giây!), đồng thời tối ưu API trả kết quả ngay `< 50ms` khi `store_observed_days == 0`.
  2. **`/assistant`:** Mở khóa cho phép hỏi đáp về Sản phẩm & Tồn kho khi doanh thu = `0` (`BUG-UI-019`), và tinh gọn màn hình chào mừng:
     - Ẩn hàng chip kỹ thuật thứ 2 (`Công cụ (13)`, `Lưu trữ (90 ngày)`, `Còn 50/50 lượt hôm nay`) vào popover `Thông tin phiên` góc trên phải.
     - Rút gọn 4 câu hỏi gợi ý dài thành 4 chip ngắn 4–5 từ: **`Top doanh thu kỳ này`** · **`So sánh kỳ liền trước`** · **`Cơ cấu theo danh mục`** · **`Tóm tắt tồn kho hiện tại`**.
  3. **`/advisor`:** Xóa `<main>` lồng nhau (`BUG-UI-017`), bỏ tiêu đề lặp, sửa `advisor/loading.tsx` không đè lên Sidebar.
  4. **`/decisions`:** Tách nút `Quét quy tắc cảnh báo` khỏi dòng tab để không cắt chữ tab `"Quy tắc & kênh nhận"`.
- **File có thể sửa:** `apps/web/src/components/assistant/{assistant-view.tsx,assistant-helpers.ts}`, `apps/web/src/app/forecasting/page.tsx`, `apps/web/src/app/advisor/{page.tsx,loading.tsx}`, `apps/web/src/app/decisions/page.tsx`.
- **Mức ưu tiên:** **`P1`**

---

### 3.6. Đơn Bán & Nhập Liệu (`/sales`), Chất Lượng Dữ Liệu (`/data-quality`), Trao Đổi Nội Bộ (`/messages`) & Các Trang Quản Trị (`/branch-ops`, `/settings`, `/organization`, `/audit`, `/ops`, `/account`)
- **Screenshot minh họa:**
  - `/sales`: `screenshots/desktop/retail_sales__1440x900__normal__20261218T071158Z__ANTIGRAVITY_AUDIT_20261218_F9A4C2.png`
  - `/data-quality`: `screenshots/desktop/retail_data-quality__1440x900__normal__20261218T071200Z__ANTIGRAVITY_AUDIT_20261218_F9A4C2.png`
  - `/settings`: `screenshots/desktop/retail_settings__1440x900__normal__20261218T071310Z__ANTIGRAVITY_AUDIT_20261218_F9A4C2.png`
- **Điểm mạnh & Vấn đề cần chỉnh:**
  - `/data-quality` hiển thị điểm `100,00%` và `Hợp đồng 5/5` rất rõ; chỉ cần thu gọn khối `"Bảng giải trình công thức điểm chất lượng đa chiều (Công thức: 0,35 × Hợp lệ dòng + ...)"` vào accordion đóng sẵn `Xem công thức tính điểm` để trang nhẹ mắt hơn.
  - `/settings`: Khắc phục ngay lỗi pre-check sẵn `Cơ sở Cầu Giấy` khi tạo thành viên mới (`BUG-UI-004`), lỗi trùng 2 mũi tên trên `<select>` Vai trò (`BUG-UI-009`), và thanh tab bị cuộn ngang cắt chữ.
  - `/messages`: Bỏ nút `"Bắt đầu trao đổi mới"` bị lặp ở khung trái khi khung phải đang hiển thị màn hình trống có sẵn nút này (`BUG-UI-020`).
- **File có thể sửa:** `apps/web/src/components/quality/data-quality-view.tsx`, `apps/web/src/components/settings/settings-view.tsx`, `apps/web/src/components/messaging/messaging-workspace.tsx`, `apps/web/src/components/sales/sales-view.tsx`.
- **Mức ưu tiên:** **`P1`** (`/settings` `BUG-UI-004` ưu tiên **`P0`**)

---

### 3.7. Khu Quản Trị Website (`/website-admin` — Đủ 12 Phân Mục)
- **Screenshot minh họa:**
  - Tổng quan: `screenshots/desktop/wa_website_admin_overview__1440x900__normal__20261218T071352Z__ANTIGRAVITY_AUDIT_20261218_F9A4C2.png`
  - Sản phẩm & Drawer tải ảnh: `screenshots/desktop/wa_website_admin_products__1440x900__normal__20261218T071354Z__ANTIGRAVITY_AUDIT_20261218_F9A4C2.png`, `screenshots/desktop/wa_edit_test_product_drawer_with_media__1440x900__drawer_open__20261218T072003Z__ANTIGRAVITY_AUDIT_20261218_F9A4C2.png`
  - Khuyến mãi & Preview giá: `screenshots/before-after/wa_create_test_promo_preview_modal__1440x900__promo_preview_30k_to_24k__20261218T072026Z__ANTIGRAVITY_AUDIT_20261218_F9A4C2.png`
  - Đơn hàng & Đối soát chuyển khoản: `screenshots/before-after/wa_orders_with_pending_test_order__1440x900__unpaid_order_wrapping_bug__20261218T075455Z__ANTIGRAVITY_AUDIT_20261218_F9A4C2.png`, `screenshots/before-after/wa_payments_with_customer_reported_badge__1440x900__pending_reconciliation_not_confirmed__20261218T075457Z__ANTIGRAVITY_AUDIT_20261218_F9A4C2.png`
  - Khách hàng (đã che PII) & Phân tích khách hàng: `screenshots/desktop/wa_website_admin_customers__1440x900__normal__20261218T071359Z__ANTIGRAVITY_AUDIT_20261218_F9A4C2.png`, `screenshots/desktop/wa_website_admin_customer_analytics__1440x900__normal__20261218T071400Z__ANTIGRAVITY_AUDIT_20261218_F9A4C2.png`
- **Vấn đề bố cục, bảng/card, ảnh & responsive:**
  1. **Menu điều hướng trái (`224px`):** Khi mục `Thanh toán & Đối soát` có badge đỏ `1`, chữ bị cắt thành `Thanh toán & Đối s...` -> Tăng bề rộng cột trái lên `244px` hoặc đổi nhãn ngắn **`Đối soát thanh toán`**.
  2. **Bảng `Đơn hàng & Giao nhận` & `Khuyến mãi & Sale` (`BUG-UI-008`):** Bổ sung `whitespace-nowrap` cho cột tiền (`48.000 ₫`) và badge (`Chờ đối soát`, `Đang chạy`).
  3. **Bảng `Chi nhánh & Niêm yết` (`BUG-UI-012`):** Bỏ giới hạn cứng `listings.slice(0, 60)`, thêm tìm kiếm SKU & phân trang.
  4. **Trình quản lý `Nội dung website` (`BUG-UI-023`):** Prefix `safeStorefrontUrl` cho đường dẫn `/images/banners/*` để ảnh preview không bị `404` trên domain `retail.ducnamdev.site`.
  5. **Tối ưu tải thumbnail (`BUG-UI-002`):** Thêm `loading="lazy"` + HTTP `Cache-Control` để triệt tiêu nghẽn `22s` / `503`.
  6. **Che mặc định số tài khoản nhận tiền trên `Tổng quan website`:** Hiển thị dạng `0236****9999` kèm nút con mắt mở xem khi cần để tránh lộ trên màn hình văn phòng.
- **Rút gọn chữ đề xuất trên `/website-admin`:**
  | Phân mục | Câu chữ hiện tại (dài) | Câu chữ mới (ngắn, hiểu ngay) |
  |---|---|---|
  | `Tổng quan website` | `Đơn thực tế / thử nghiệm` | `Đơn hoàn tất / Chờ xử lý` |
  | `Sản phẩm & Danh mục` | `Dùng chung một danh mục gốc với Retail — chỉ mở bán những sản phẩm đủ giá bán, mô tả và hình ảnh.` | `Đồng bộ từ Retail · Cần đủ giá, ảnh và mô tả để mở bán.` |
  | `Khách hàng` | `Phân quyền chặt theo phạm vi chi nhánh, không hiển thị mật khẩu hay mã đăng nhập và tự động lưu nhật ký khi mở xem hồ sơ chi tiết.` | **Bỏ dòng này** (quy tắc bảo mật nền, người dùng không cần đọc mỗi ngày) |
  | `Phân tích khách hàng` | `Doanh thu thực thu chỉ tính trên đơn hàng đã thanh toán hợp lệ (không tính đơn đã hủy hoặc chưa thanh toán) và đã trừ số tiền hoàn trả. Toàn bộ chỉ số là thống kê mô tả trực tiếp từ dữ liệu đơn hàng thực tế.` (43 từ) | `Chỉ tính đơn đã thanh toán (đã trừ hoàn trả).` (9 từ) |
  | `Thanh toán & Đối soát` | `Chỉ xác nhận sau khi đã đối chiếu trực tiếp sao kê ngân hàng.` | `Chỉ xác nhận khi đã khớp sao kê.` |
- **Component tái sử dụng & File có thể sửa:** `CountBadge` (`apps/web/src/components/ui/count-badge.tsx`), `apps/web/src/components/website-admin/{website-admin-workspace.tsx,orders-panel.tsx,promotions-panel.tsx,stores-panel.tsx,cms-panel.tsx,products-panel.tsx,customers-panel.tsx,customer-analytics-panel.tsx,payments-returns-panel.tsx}`.
- **Mức ưu tiên:** **`P0`** cho lỗi vỡ dòng tiền/badge & `slice(0,60)`; **`P1`** cho tinh gọn câu chữ và lazy-load media.

---

## 4. Thứ Tự Ưu Tiên Cho Phase Sửa Lỗi Tiếp Theo

1. **Nhóm `P0` (Sửa ngay đầu tiên — Nghiệp vụ & Bố cục cốt lõi):**
   - `BUG-UI-001`: Combobox tìm kiếm toàn bộ SKU trên `/inventory` (Kiểm kê / Chứng từ / Chuyển kho).
   - `BUG-UI-004`: Bỏ pre-check chi nhánh mặc định khi tạo thành viên mới trên `/settings`.
   - `BUG-UI-005`: Xóa khối skeleton xám thừa dưới empty state trên `/dashboard`.
   - `BUG-UI-006` & `BUG-UI-008`: Sửa cắt chữ thanh tab ở `1440×900` (`/products`, `/inventory`, `/sales`, `/decisions`, `/settings`) và chống rớt dòng chữ `₫` / badge 3 dòng trên `/website-admin`.
   - `BUG-UI-012`: Thêm tìm kiếm + phân trang cho bảng niêm yết cơ sở (`stores-panel.tsx`, bỏ `slice(0, 60)`).
   - Tinh gọn `ProductCard` Storefront từ 7 tầng chữ xuống 4 tầng chữ và bỏ lặp 6 lần giờ nhận hàng trên PDP.
2. **Nhóm `P1` (Hiệu năng, Chuẩn hóa Design System & Rút gọn câu chữ toàn diện):**
   - `BUG-UI-002` & `BUG-UI-015`: Lazy-load + cache ảnh thumbnail quản trị; trả nhanh `< 50ms` cho `/forecasting` khi baseline doanh thu = `0`; sửa `advisor/loading.tsx`.
   - `BUG-UI-007`, `BUG-UI-009`, `BUG-UI-010`: Sửa lưới 8 bộ lọc `/analytics`, căn giữa chữ `<select>`, sửa cắt chữ thanh danh mục & tên chi nhánh trên Header Storefront.
   - `BUG-UI-014`, `BUG-UI-019`, `BUG-UI-023`: Chuẩn hóa Sidebar/Header theo `DESIGN.md`, mở hỏi đáp Tồn kho/Sản phẩm trên `/assistant` khi doanh thu = `0`, sửa URL ảnh preview CMS.
   - Áp dụng bảng rút gọn câu chữ (`Microcopy Overhaul`) trên `/dashboard`, `/reports`, `/orders/[id]`, `/change-password`, `/website-admin`.
3. **Nhóm `P2` (Hoàn thiện chi tiết nhỏ & Accessibility):**
   - `BUG-UI-017`, `BUG-UI-018`, `BUG-UI-020`, `BUG-UI-022`, `BUG-UI-024`: Landmark `<main>` trên `/advisor`, `title` cho nút `disabled`, khử trùng gợi ý `AddressPicker`, sửa dấu câu `"5.000đ/km, làm tròn lên."`.
