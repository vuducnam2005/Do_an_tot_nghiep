# PROMPT GIAI ĐOẠN 1 — STOREFRONT MOTION ENGINE, FLY-TO-CART, GUEST CART, QUICK STEPPER & MINI-CART DRAWER

> **Tên gói:** `STOREFRONT-PHASE1-MOTION-GUESTCART-MINICART`
> **Đích bàn giao:** Cục bộ (`http://127.0.0.1:3000`, `http://127.0.0.1:8000`) & Máy chủ chạy thật **`https://shop.ducnamdev.site`** (`server-pc`, giữ nguyên `retail_ai_postgres`, `tp-9router :20128`, TPONE, Cloudflare tunnels và `9router :20128` laptop).
> **Tác động schema DB:** **0 migration Alembic mới** (tái sử dụng hoàn toàn API giỏ hàng & lịch sử đơn hiện có, chỉ bổ sung endpoint batch-merge giỏ hàng nếu cần).

---

## 1. Mục tiêu sản phẩm & Thẩm mỹ

Nâng cấp trải nghiệm mua sắm trên **`https://shop.ducnamdev.site`** đạt độ mượt, phản hồi xúc giác và tốc độ đi chợ ngang tầm **GrabMart / Bách Hóa Xanh / Shopee**, lấy **thẩm mỹ hiện đại (Fresh Modern Supermarket)** và **chuyển động 60fps tinh tế** làm trung tâm:

1. **Xóa rào cản mua sắm số 1:** Khách chưa đăng nhập vẫn bấm `Thêm vào giỏ` / `+ Thêm kèm` thoải mái (**Guest Cart**), xem/chỉnh số lượng/tích chọn ngay, và tự động gộp (`merge`) toàn bộ giỏ tạm vào tài khoản khi đăng nhập lúc thanh toán.
2. **Hệ thống chuyển động đặc trưng (Signature Tactile Motion):**
   - **Hiệu ứng Hàng Bay Parabol vào Giỏ (`Fly-to-Cart`) + Giỏ Hàng Zoom Phóng Nảy + Cập nhật Số Lượng tức thì** mỗi khi bấm thêm sản phẩm ở mọi nơi (Trang chủ, Danh mục, Trang chi tiết, Kệ gợi ý, Trang Sale).
   - **Biến hình nút `Thêm vào giỏ` → Bộ đếm `- 1 +` (`Quick Stepper Morph`)** ngay trên thẻ sản phẩm.
   - **Ngăn kéo Giỏ hàng trượt ngang (`Mini-Cart Slide-Over Drawer`)** với nền kính mờ nhẹ, tích chọn nhanh, cuộn số tiền mượt và xóa dòng co mượt.
   - **Hiệu ứng Tim Yêu thích bật tia (`Wishlist Spring Pop`)** & **Số tiền cuộn mượt (`AnimatedVndCounter`)**.
3. **Tăng độ bám và quay lại:** Bổ sung dải **Sản phẩm bạn vừa xem (`Recently Viewed`)** (mọi khách) và **Mua lại nhanh 1 chạm (`1-Click Reorder`)** từ đơn đã hoàn tất (khách đã đăng nhập) trên Trang chủ & `/orders`.

---

## 2. Đặc tả chi tiết Hệ thống Chuyển động & Thẩm mỹ (Motion & Aesthetic Spec)

Tuân thủ tuyệt đối bảng màu gốc trong `apps/storefront/src/app/globals.css` (`#15803D`, `#0B5329`, `#0E2419`, `#F7FAF8`, `.product-media-stage` nền `#FFFFFF` tinh khiết ở cả Light & Dark mode). **Chỉ dùng thuộc tính GPU (`transform`, `opacity`, `clip-path`) — KHÔNG animate `width`/`height`/`top`/`left` gây reflow giật khung hình.**

### 2.1. Hiệu ứng #1 — Hàng Bay Parabol vào Giỏ (`Fly-to-Cart`) + Giỏ Hàng Zoom & Nhảy Số
Tạo `apps/storefront/src/components/cart-motion-provider.tsx` (bọc quanh `SiteShell` trong `layout.tsx`):
- **Định vị đích (Cart Anchor Ref):** Gắn `ref` / `data-cart-target="true"` lên nút icon Giỏ hàng đang hiển thị trên Header (tự động chọn phần tử có `rect.width > 0 && rect.height > 0` giữa Header Desktop và Header Mobile để luôn bay đúng đích ở mọi màn hình!).
- **Kích hoạt (`triggerFlyToCart({ imageUrl, sourceElement, fallbackText })`):**
  1. Đọc `srcRect = sourceElement.getBoundingClientRect()` (ưu tiên phần tử `<img>` của thẻ sản phẩm vừa bấm; nếu không có ảnh thì dùng khung placeholder hoặc nút bấm) và `dstRect = cartTarget.getBoundingClientRect()`.
  2. Tạo một phần tử bay (`position: fixed; z-index: 90; pointer-events: none; will-change: transform, opacity`) hình vuông bo góc `rounded-2xl`, nền `#FFFFFF`, viền `2px solid #15803D`, bóng mềm `0 14px 32px -8px rgba(21,128,61,0.42)`, kích thước ban đầu `min(72px, srcRect.width)` căn giữa tại tâm `srcRect`.
  3. **Quỹ đạo parabol mượt 2 pha (Web Animations API / `requestAnimationFrame`):**
     - Pha 1 (`0% -> 28%`, ~`160ms`): Nhấc bật nhẹ hướng lên (`-34px` theo trục Y) và hơi phóng `scale(1.08)` tạo cảm giác vật lý có quán tính.
     - Pha 2 (`28% -> 100%`, ~`400ms`, tổng `560ms`): Lượn cong parabol bậc 2 (`P(t) = (1-t)²P0 + 2(1-t)t·Pc + t²P2` với điểm điều khiển `Pc` nhô cao hơn điểm cao nhất `min(y0, y2) - 90px`) lao chính xác vào tâm `dstRect`, đồng thời thu nhỏ `scale(1.08) -> scale(0.24)` và mờ gọn `opacity: 1 -> 0.85 -> 0` ở 12% cuối.
  4. **Đúng thời điểm chạm đích (`t ≈ 530ms`):**
     - Icon Giỏ hàng trên Header kích hoạt class `.cart-impact-zoom` (`420ms cubic-bezier(0.34, 1.56, 0.64, 1)`):
       - `0%`: `scale(1)`
       - `35%`: `scale(1.28)` (giỏ hàng phóng to rõ rệt!)
       - `68%`: `scale(0.93)` (bật nén đàn hồi nhẹ)
       - `100%`: `scale(1)`
     - Đồng thời một vòng sóng xanh ngọc `.cart-impact-ring` (`border: 2px solid #22C55E`) nở từ `scale(0.9)` ra `scale(1.65)` và tan mượt `opacity: 0.7 -> 0` trong `480ms`.
     - Huy hiệu số lượng trên Giỏ hàng (`cartCount`) **chỉ nhảy số tăng đúng lúc chạm đích** (hoặc đồng bộ tức thì nếu `reduced-motion`), chạy animation `.cart-badge-pop` (`translateY(6px) scale(0.7)` → `translateY(-2px) scale(1.18)` → `translateY(0) scale(1)`).
  5. **Hỗ trợ click liên tiếp nhanh:** Quản lý mảng `flights[]` độc lập (tối đa 6 bóng bay đồng thời, tự dọn DOM khi xong), bấm liên tiếp 3 sản phẩm sẽ thấy 3 ảnh nối đuôi nhau bay vào giỏ mượt như app native!
  6. **Accessibility (`prefers-reduced-motion: reduce`):** Bỏ quỹ đạo bay không gian, chỉ nháy nhẹ viền xanh và cập nhật số lượng ngay lập tức.

### 2.2. Hiệu ứng #2 — Biến Hình Nút → Bộ Đếm `- 1 +` (`Quick Stepper Morph`)
Trên `apps/storefront/src/components/product-card.tsx` và `recommendation-shelf.tsx`:
- Khi sản phẩm (không có biến thể quy cách) đã có trong giỏ với số lượng `q >= 1`:
  - Nút `Thêm vào giỏ` chuyển mượt (`transition-all duration-200`) sang cụm stepper xanh ngọc mảnh đẹp: `[ − |  q  | + ]` chiều cao tối thiểu `36px`, số ở giữa dùng `tabular-nums` có keyframe trượt lên/xuống nhẹ khi tăng/giảm.
  - Bấm `+` vừa tăng số lượng, vừa kích hoạt `triggerFlyToCart(...)` (hình nhỏ bay vào giỏ) và bật zoom giỏ hàng!
  - Giảm về `0` xóa món khỏi giỏ và chuyển mượt lại về nút `Thêm vào giỏ`.
  - Mọi nút đều có phản hồi nhấn `active:scale-[0.96] transition-transform`.

### 2.3. Hiệu ứng #3 — Ngăn Kéo Giỏ Hàng Trượt Ngang (`Mini-Cart Slide-Over Drawer`)
Tạo `apps/storefront/src/components/mini-cart-drawer.tsx`:
- Bấm vào icon Giỏ hàng trên Header mở ngăn kéo rộng `420px` (Desktop) / `100vw` max-w-md (Mobile) trượt mượt từ cạnh phải (`cubic-bezier(0.22, 1, 0.36, 1)`, `300ms`) kèm lớp nền phủ `bg-[#0E2419]/35 backdrop-blur-[2px]`.
- Hỗ trợ đóng bằng phím `Esc`, bấm ra ngoài nền phủ, hoặc nút `X` (có `role="dialog" aria-modal="true"` và quản lý focus chuẩn accessibility).
- Nội dung bên trong gọn, sắc nét:
  - Header: `Giỏ hàng của bạn (X)` + tên cơ sở đang chọn + link `Xem trang giỏ đầy đủ`.
  - Danh sách món có ảnh `.product-media-stage`, ô tích chọn thanh toán (đồng bộ 100% với `unselectedIds` trong `checkout-selection.ts`!), bộ `- 1 +` và nút xóa (xóa dòng chạy hiệu ứng trượt mờ gọn `200ms`).
  - Footer cố định dưới đáy: **Tạm tính đã chọn** dùng **`AnimatedVndCounter`** (chữ số cuộn mượt khi tăng/giảm/tích chọn) + nút **`Tiến hành đặt hàng (X)`** dẫn thẳng `/checkout?items=...` (nếu là khách vãng lai thì dẫn `/login?next=/checkout` và tự merge giỏ sau khi đăng nhập!).

### 2.4. Hiệu ứng #4 — Tim Yêu Thích Bật Tia & Số Tiền Cuộn Mượt
- **Wishlist Heart Pop (`product-card.tsx` & PDP):** Khi bấm tim lưu yêu thích, icon tim phóng nảy `1 -> 1.32 -> 0.9 -> 1` kèm 6 chấm tia nhỏ màu `#E11D48` bắn tỏa nhẹ trong `380ms` bằng thuần CSS (`::before`/`::after` box-shadow keyframes).
- **`AnimatedVndCounter` (`apps/storefront/src/components/animated-vnd-counter.tsx`):** Component nhỏ (`requestAnimationFrame` nội suy ease-out trong `240ms`, giữ `tabular-nums`, tắt nội suy khi `prefers-reduced-motion: reduce`), gắn vào tổng tạm tính ở Mini-Cart, `/cart` và `/checkout`.
- **Card Hover Elevation & Micro-Zoom:** Tinh chỉnh mượt mà độ nâng bóng thẻ sản phẩm (`hover:-translate-y-0.5 hover:shadow-[0_14px_28px_-14px_rgba(11,83,41,0.22)] transition-all duration-200`), giữ ảnh sáng sắc nét trong `.product-media-stage`.

---

## 3. Tính năng cốt lõi Giai đoạn 1

### 3.1. Giỏ Hàng Khách Vãng Lai (`Guest Cart`) + Gộp Tự Động Khi Đăng Nhập
- **Phía Frontend (`apps/storefront/src/lib/guest-cart.ts` + `storefront-provider.tsx`):**
  - Lưu giỏ vãng lai tại `localStorage` (`sf.guest_cart.v1`) gồm `{ sku, variant_id, quantity, snapshot: { product_name, slug, selling_price_vnd, primary_image_url, unit, min_order_qty, max_order_qty, qty_step } }`.
  - Khi `customer === null`: `addToCart`, `updateCartQty`, `removeCartItem` thao tác ngay trên `guestCart`, cập nhật `cartCount` & `cartQtyBySku` tức thì, chạy đầy đủ hiệu ứng **Fly-to-Cart** và mở được cả **Mini-Cart Drawer** lẫn trang **`/cart`**!
  - Tại `/cart` khi chưa đăng nhập: vẫn hiển thị đủ danh sách sản phẩm trong giỏ vãng lai, cho tích chọn, tăng/giảm số lượng, xem gợi ý mua kèm; khi bấm **`Đăng nhập để đặt hàng (X)`** sẽ dẫn sang `/login?next=/cart` (hoặc `/login?next=/checkout`).
  - **Auto-Merge khi đăng nhập thành công:** Trong `storefront-provider.tsx` (hoặc ngay sau `auth/login` / `auth/register` thành công), gọi endpoint mới **`POST /api/v1/storefront/cart/merge`** gửi danh sách `{ product_sku, variant_id, quantity }` từ `guestCart` → Backend cộng dồn an toàn theo `max_order_qty`, bỏ qua món không còn bán và trả về `CartViewResponse` + danh sách cảnh báo nếu có → xóa `sf.guest_cart.v1` và giữ nguyên trạng thái đã tích chọn!
- **Phía Backend (`services/api/app/modules/commerce/`):**
  - Thêm schema `CartMergeRequest` (`items: list[CartItemUpsertRequest]`, tối đa 50 dòng) và `CartMergeResponse` (`cart: CartViewResponse`, `merged_count: int`, `skipped_reasons_vi: list[str]`) trong `schemas.py`.
  - Thêm `merge_guest_cart_items` trong `cart_checkout_service.py` (cộng dồn số lượng an toàn, kẹp theo `min_order_qty`/`max_order_qty`/`qty_step`, không làm mất món cũ đã có trong tài khoản).
  - Mở `POST /api/v1/storefront/cart/merge` trong `public_router.py` và khai báo `"cart/merge": ["POST"]` trong `apps/storefront/src/lib/bff.ts`!

### 3.2. Kệ "Sản phẩm bạn vừa xem" & "Mua lại nhanh 1 chạm"
- **Sản phẩm bạn vừa xem (`apps/storefront/src/lib/recently-viewed.ts`):**
  - Ghi tối đa 12 SKU gần nhất vào `localStorage` (`sf.recently_viewed.v1`) khi vào PDP.
  - Trên Trang chủ (`apps/storefront/src/app/page.tsx`) và cuối trang PDP: gọi `GET /api/v1/storefront/catalog?skus=...&location_id=...` để lấy **giá & tồn thật theo chi nhánh hiện tại**, hiển thị dải cuộn ngang sạch đẹp.
- **Mua lại nhanh (`1-Click Reorder`):**
  - Thêm endpoint `GET /api/v1/storefront/account/frequent-items?location_id=...&limit=8` (chỉ trả dữ liệu của chính `customer.id` đang đăng nhập, gom các sản phẩm từ đơn `PAID`/`CONFIRMED`/`COMPLETED` của khách, lọc còn bán & còn tồn, trả về `list[PublicProductCard]` kèm `last_ordered_at` và `times_ordered`). Khai báo `"account/frequent-items": ["GET"]` trong `apps/storefront/src/lib/bff.ts`.
  - Trên Trang chủ (khi đã đăng nhập & có ≥ 1 món từng mua): hiện kệ **`Mua lại nhanh — Món nhà bạn hay dùng`** với nút `- 1 +` / `Thêm lại` (chạy *Fly-to-Cart*!).
  - Trên trang `/orders` & `/orders/[orderId]`: thêm nút **`Đặt lại đơn này`** (gọi `cart/merge` đẩy toàn bộ món còn bán của đơn đó vào giỏ và mở Mini-Cart Drawer ngay!).

---

## 4. Quy tắc bắt buộc & Ràng buộc chất lượng

- Tuyệt đối không động chạm tiến trình `9router` (`localhost:20128`) và `tp-9router`.
- Tiếng Việt đúng chính tả 100%, không để lộ các từ `"demo"`, `"giả lập"`, `"dữ liệu mẫu"`, `"synthetic"`, `"mock"`, `"SKU"` trên giao diện khách hàng.
- Giữ TypeScript `strict: true` (0 `any`), không gọi `setState` đồng bộ trong `useEffect` (tuân thủ React 19 ESLint `react-hooks/set-state-in-effect` & React Compiler).
- Không rò rỉ `cost_price`, biên lợi nhuận hay nhà cung cấp ở bất kỳ endpoint công khai nào.
- Không `git push`.

---

## 5. Tiêu chí nghiệm thu & Kiểm thử bắt buộc

1. **Backend `pytest`:** Viết bài test mới `services/api/tests/commerce/test_guest_cart_merge_and_reorder.py` kiểm chứng:
   - `POST /api/v1/storefront/cart/merge` gộp đúng món mới + cộng dồn món trùng (tôn trọng `max_order_qty`), bỏ qua an toàn món `INACTIVE`, không chạm giỏ khách khác.
   - `GET /api/v1/storefront/account/frequent-items` cô lập hoàn toàn theo tài khoản đăng nhập, không lộ `cost_price`.
   - Chạy lại toàn bộ `test_storefront_recommendations.py` & `test_pricing_sale_customers_and_buy_now.py` → 100% PASS.
2. **Frontend Build Gates:** `apps/storefront`: `npx tsc --noEmit` (`0` lỗi), `npx eslint` các tệp sửa (`0` lỗi), `npm run build` (`0` lỗi).
3. **Triển khai `server-pc` & Xác minh trình duyệt thật (`https://shop.ducnamdev.site`):**
   - Build và cập nhật `retail-api` & `retail-storefront` dưới project `infra` cùng `compose.performance.override.yml` (giữ `NanoCpus=1250000000`, `Init=true`).
   - Kiểm thử trình duyệt thật ở cả **Desktop `1440×900`** và **Mobile `390×844`**:
     - Khi **chưa đăng nhập**: bấm `Thêm vào giỏ` trên thẻ sản phẩm → quan sát phần tử bay parabol, icon Giỏ hàng bật zoom, số lượng tăng `0 → 1`, nút đổi sang `- 1 +`, mở Mini-Cart Drawer thấy đúng món + tổng tiền + nút thanh toán.
     - Vào `/cart` chưa đăng nhập: thấy đủ sản phẩm, ô tích chọn hoạt động, tạm tính chạy đúng.
     - `0` lỗi Console, `0` HTTP `>= 400`, `0` ảnh vỡ, `0px` tràn ngang Mobile.
   - Cập nhật `docs/PROJECT_STATUS.md`.
