# SIÊU PROMPT CHẶNG 2 — ĐẠI PHẪU & TỐI ƯU HOÀN HẢO GIAO DIỆN MOBILE TRÊN TRÌNH DUYỆT TOÀN HỆ THỐNG (SHOP · ADMIN SHOP · RETAIL) · CHỤP NGHIỆM THU & XÓA SẠCH 100% ẢNH TẠM

<context>
Bạn là Principal Mobile-First Frontend Architect & Design Systems Engineer (Next.js App Router + TypeScript strict + Tailwind CSS) thực hiện **CHẶNG 2 (Triển Khai Cải Thiện Toàn Diện Giao Diện Trình Duyệt Điện Thoại · Kiểm Chứng Thực Tế Từng Màn Hình · Dọn Sạch 100% Ảnh Chụp Tạm & Deploy Production)** cho toàn bộ hệ thống **Retail Decision AI** (`D:\luufilecode\DoAnTotNghiep`).

### Đầu vào bắt buộc của Chặng 2
1. Đọc kỹ toàn bộ hồ sơ chẩn đoán & đề xuất đã lập ở Chặng 1 tại:
   **`docs/orchestration/reports/MOBILE_WEB_UX_AUDIT_AND_PROPOSALS.md`**
2. Kết hợp **100% các yêu cầu bổ sung hoặc chỉnh sửa thêm của người dùng** (nếu người dùng nhắn kèm trong lệnh gọi Chặng 2 — ưu tiên cao nhất cho mọi ý kiến bổ sung trực tiếp của người dùng!).
3. Thực thi đại phẫu giao diện Mobile trên cả 3 mặt trận (**đặc biệt chăm chút tối đa cho `Shop` (`apps/storefront`) đẹp mượt như một siêu ứng dụng mua sắm thực thụ trên iPhone & Android**), đồng thời **BẢO TOÀN NGUYÊN VẸN 100% giao diện Desktop (`md:`, `lg:`, `xl:`) đang đẹp ổn định!**
</context>

<strict_rules>
1. **Bảo Toàn Tuyệt Đối Giao Diện Máy Tính (`Zero Desktop Regression`):**
   - Giao diện trên máy tính (`>= 768px` / `>= 1024px`) đã được người dùng xác nhận ổn định — mọi thay đổi cấu trúc chỉ được áp dụng có kiểm soát cho khung hình điện thoại (`< 768px`, tức các lớp mặc định trước `md:` hoặc component điều kiện mobile), **tuyệt đối không làm lệch, thu hẹp hay hỏng bố cục Desktop!**
2. **Bảo vệ tuyệt đối hạ tầng & quy tắc dự án (`AGENTS.md`):**
   - **TUYỆT ĐỐI KHÔNG** tắt, restart hoặc chạm vào tiến trình `9router` tại `http://localhost:20128/` (local) và `tp-9router` cũng như các container `tp-*` trên `server-pc`.
   - **TUYỆT ĐỐI KHÔNG** chạy `git push` hoặc `git push --force`.
   - 100% tiếng Việt chuẩn chính tả, không tạo nút bấm/bộ lọc giả, không để sót bất kỳ nhãn cấm nào (`demo`, `giả lập`, `dữ liệu mẫu`, `synthetic`, `mock`, `SKU`, `AI generated`).
3. **Tiêu Chuẩn Vàng Nghiệm Thu Khung Hình Điện Thoại (`360×800`, `375×812`, `390×844`):**
   - **`0px` tràn ngang (`scrollWidth === innerWidth`)** trên tất cả 100% màn hình và trạng thái mở modal/drawer.
   - **`0` va chạm phần tử nổi ở đáy màn hình:** Thanh `Bottom Navigation`, thanh `Sticky Checkout / Add-to-Cart Bar`, nút nổi `Trợ lý AI` (`ConciergeWidget`), `SmartPromoNudge` và `Toast` phải nhường chỗ thông minh theo từng route, không bao giờ đè lên nhau hoặc che khuất nút bấm mua hàng.
   - **`0` chữ bị ép dọc từng ký tự hoặc đè chồng lên nhau** trong bảng, thẻ voucher, thanh tiến độ đơn hàng hay bộ lọc.
   - Mọi vùng chạm chính đạt chuẩn ngón cái thoải mái (`min-h-[40px]` đến `44px`), font chữ trong ô `<input>` / `<textarea>` / `<select>` trên Mobile đạt tối thiểu **`16px` (`text-base sm:text-sm`)** để trình duyệt Safari trên iPhone **không bị tự động phóng to giật khung hình** khi khách bấm gõ phím!
4. **Dọn Sạch 100% Ảnh Chụp Nghiệm Thu Trước Khi Bàn Giao:**
   - Sau khi dùng Playwright chụp lại từng màn hình Mobile (và kiểm tra chéo Desktop `1440×900`) vào thư mục tạm `tmp/mobile-viewport-verify/` và nhìn tận mắt xác nhận từng màn hình đã đẹp xuất sắc, **BẮT BUỘC XÓA SẠCH 100% thư mục `tmp/mobile-viewport-verify/` cùng mọi ảnh chụp tạm trước đó**, không để lại bất kỳ file ảnh chụp màn hình nào trong dự án!
</strict_rules>

---

<implementation_master_plan>

## 1. ĐẠI PHẪU GIAO DIỆN MOBILE CHO STOREFRONT (`SHOP` — `apps/storefront` — TRỌNG TÂM SỐ 1: ĐẸP MƯỢT NHƯ NATIVE APP!)

Thực hiện đầy đủ mọi đề xuất trong báo cáo Chặng 1 + các chuẩn mực thẩm mỹ Mobile E-Commerce hàng đầu sau:

1. **Header Mobile Tinh Gọn Thông Minh & Dải Lối Tắt Vàng (`apps/storefront/src/components/site-shell.tsx`):**
   - Tối ưu chiều cao khối `sticky top-0` trên Mobile:
     - Giữ dòng trên thật thoáng sạch: Logo gọn sắc nét + Nút Giỏ hàng có số lượng nổi bật + Nút Menu/Trang chủ cân đối, không để chữ thương hiệu bị chèn ép cụt lủn trên màn `360px`.
     - **Thu gọn thông minh khi cuộn (`Smart Compact-on-Scroll`):** Khi người dùng cuộn xuống qua `120px` trên điện thoại, dòng phụ (Chọn cơ sở + Trạng thái nhận đơn + nút Tuyết/Âm thanh) tự động trượt thu gọn êm ái bằng GPU/CSS để nhường tối đa diện tích màn hình cho sản phẩm, chỉ giữ lại thanh Tìm kiếm nhanh + Giỏ hàng cực gọn! Khi cuộn nhẹ lên đầu trang lại mở ra mượt mà.
     - **Bổ sung Thanh Lối Tắt Cuộn Ngang Ngay Tầm Mắt Mobile (`Mobile Quick-Access Pill Rail`):** Ngay dưới Header Mobile (hoặc đầu trang), hiển thị dải pill ngang vuốt mượt không thanh cuộn (`overflow-x-auto no-scrollbar`): **`🔥 Khuyến mãi` · `🎫 Kho Voucher` · `📦 Bộ Combo` · `📋 Đơn hàng` · `🎧 Hỗ trợ`** để người mua trên điện thoại bấm vào ngay 1 chạm không phải mở menu ẩn!

2. **Thiết Kế Lại Thẻ Sản Phẩm 2 Cột Chuẩn App Mua Sắm Cao Cấp (`apps/storefront/src/components/product-card.tsx`):**
   - Khắc phục triệt để lỗi thẻ sản phẩm 2 cột trên điện thoại (`~165px/cột`) bị xếp chồng 2 nút to (`Mua ngay` đè trên `Thêm vào giỏ`) làm thẻ bị kéo dài thô kệch:
     - Trên khung thẻ hẹp của lưới 2 cột Mobile (`< 232px`), thiết kế cụm hành động đáy thẻ trên **1 hàng ngang tinh tế, cân đối tuyệt đẹp**:
       - Khi món chưa có trong giỏ: Nút chính **`Mua ngay`** (`flex-1 h-9 rounded-xl bg-[#15803D] text-white font-bold`) đi cặp cùng **nút Icon Thêm Giỏ Hàng nổi bật** (`h-9 w-9 shrink-0 rounded-xl border border-[#86EFAC] bg-[#EAF6EE] text-[#0E6B38]` có icon giỏ hàng + dấu `+`, bấm vẫn kích hoạt trọn vẹn hiệu ứng sản phẩm bay vào giỏ & âm thanh!).
       - Khi món đã có trong giỏ: Hiển thị bộ tăng giảm `- SL +` gọn sắc nét vừa khít bề ngang thẻ.
     - Cân chỉnh padding, cỡ chữ giá bán (`tabular-nums`), giá gốc gạch ngang và nhãn tồn kho gọn gàng trên 1 dòng sạch sẽ để tất cả các thẻ trên cùng một hàng ngang luôn bằng chiều cao nhau thẳng tắp!

3. **Chấm Dứt Hoàn Toàn Va Chạm Đáy Màn Hình (`Bottom Nav` · `ConciergeWidget` · `SmartPromoNudge` · `Sticky Action Bars`):**
   - **`ConciergeWidget` (`Trợ lý AI trực tuyến`):** Trên Mobile (`< 768px`), thu gọn nút nổi mặc định thành **Huy hiệu Trợ lý AI tròn ngọc lục bảo tinh tế (`46×46px`) có chấm xanh online** đặt ở cao độ an toàn phía trên `Bottom Navigation` (`bottom-[72px] right-3.5`), tự động ẩn hoặc nâng cao khi trang có `Sticky Checkout Bar` (`/cart`, `/checkout`, `/products/[slug]`) để **không bao giờ che khuất sản phẩm hay nút thanh toán**! Khi bấm mở chat Trợ lý AI trên điện thoại, mở dưới dạng **Bottom-Sheet cao `85dvh` bo góc trên `rounded-t-3xl`** mượt chuẩn iOS/Android, tôn trọng `safe-area-inset-bottom` và bàn phím ảo!
   - **`SmartPromoNudge` & `Toast`:** Điều phối vị trí và không bật chồng lên nhau trên màn hình nhỏ.

4. **Tối Ưu Từng Trang Trọng Điểm Của Shop Trên Màn `360px – 430px`:**
   - **Banner Video Tết 2027 / Hero Trang chủ (`/`):** Tỷ lệ khung hình trên điện thoại cân đối gọn đẹp (không chiếm quá `55%` màn hình đầu tiên để khách thấy ngay kệ Voucher / Sản phẩm phía dưới), chữ tiêu đề vừa vặn sắc nét, 2 nút CTA xếp ngang gọn gàng.
   - **Kho Voucher (`/vouchers` & `VoucherWallet`):** Thiết kế vé Voucher trên Mobile gọn sắc nét, cuống vé 3D bên trái cân đối, tiêu đề & điều kiện không bị gãy chữ, nút `Lưu` / `Đã lưu` / `Mã đã hết` luôn nằm gọn đẹp bên phải không tràn khung trên màn `360px`.
   - **Bộ Combo (`/combos`):** Danh sách món trong combo có ô tích chọn nhạy, ảnh thumbnail rõ, thanh tổng tiền combo + `% tiết kiệm` + nút `Thêm trọn bộ` gọn trên 1 hàng rõ ràng.
   - **Chi tiết sản phẩm (`/products/[slug]`):** Khung ảnh vuông/4:3 vuốt mượt, thông tin giá & tồn kho cơ sở nổi bật, kèm **Thanh Mua Hàng Cố Định Đáy Màn Hình (`Sticky Bottom Purchase Bar`)** trên Mobile (gồm nút Giỏ hàng + `Thêm vào giỏ` + `Mua ngay`) đúng chuẩn Shopee!
   - **Giỏ hàng (`/cart`) & Thanh toán (`/checkout`):** Danh sách sản phẩm gọn gàng không tràn ngang, bộ chọn địa chỉ/khung giờ/phương thức thanh toán dạng thẻ chạm lớn dễ bấm, thanh **Tạm tính + Voucher + Nút Thanh Toán cố định dưới đáy** luôn thấy rõ số tiền thực trả.
   - **Đơn hàng (`/orders`, `/orders/[orderId]`):** Thiết kế **Thanh Tiến Độ Vận Chuyển Chuẩn Shopee trên Mobile** hiển thị rõ ràng cả 5 chặng mà không đè chữ trên màn `360px` (chặng hiện tại nổi bật rõ mô tả, các nốt chặng thẳng hàng có icon sắc nét), nút **`✓ Đã nhận được hàng`** to rõ full-width dễ bấm, và **Phiếu đánh giá dịch vụ** mở dạng Bottom-Sheet/Card mượt mà.
   - **Hỗ trợ khách hàng (`/support`) & Tài khoản (`/account`):** Trên Mobile (`< 1024px`), chuyển `/support` sang luồng **2 bước chuẩn ứng dụng nhắn tin**: khi chưa chọn phiếu thì hiện danh sách phiếu + nút `+ Tạo yêu cầu mới`; khi bấm vào 1 phiếu thì mở **khung hội thoại full màn hình di động có thanh tiêu đề ghim nút `← Danh sách yêu cầu`** và thanh nhập tin/đính kèm ảnh cố định gọn dưới đáy!

---

## 2. TỐI ƯU GIAO DIỆN MOBILE CHO ADMIN SHOP (`/website-admin`) & RETAIL (`apps/web`)

Thực hiện toàn bộ đề xuất ở Chặng 1 cho `apps/web` mà không ảnh hưởng tới giao diện Desktop:
1. **Thanh Chọn Phân Hệ & Bộ Lọc Kỳ / Chi Nhánh Trên Mobile (`website-admin-workspace.tsx`, `/dashboard`, `/analytics`, `/decisions`, `/orders`...):**
   - Thay vì để hàng chục nút Chi nhánh + Kỳ thời gian tự rớt xuống thành 4–5 dòng dày đặc chiếm nửa màn hình điện thoại, chuyển trên Mobile (`< 768px`) sang **Dải Pill Cuộn Ngang Mượt (`overflow-x-auto flex-nowrap no-scrollbar snap-x`)** hoặc bộ chọn gọn 1 dòng thông minh!
   - Trên `/website-admin` Mobile: nâng cấp thanh chuyển đổi 15 phân hệ thành thanh chọn trực quan có hiển thị rõ tổng số thông báo đỏ (`Đơn chờ`, `CSKH chưa đọc`, `Chuyển khoản chờ duyệt`).
2. **Bảng Dữ Liệu Đa Cột → Thẻ Tóm Tắt Điều Hành Trên Mobile (`Mobile Card / Compact View < 768px`):**
   - Tại các trang có bảng rộng (`/products`, `/purchasing`, `/sales`, `/orders`, `/reports`, và các bảng trong `/website-admin`), bổ sung hiển thị tối ưu cho Mobile (hoặc cấu trúc thẻ tóm tắt `md:hidden` song song bảng `hidden md:block` đối với các bảng dày cột nhất) giúp Chủ doanh nghiệp và Quản lý cơ sở mở điện thoại lên là đọc được ngay **Tên sản phẩm / Mã đơn · Cơ sở · Tồn kho / Giá nhập – Giá bán / Lãi gộp · Trạng thái · Nút thao tác nhanh** mà không bao giờ gặp cảnh chữ bị bẻ dọc từng chữ cái hay lệch cột!
3. **Thao Tác Vận Hành Nhanh Trên Điện Thoại Cho Admin & Quản Lý Cơ Sở:**
   - **Đóng gói & Giao hàng (`/orders` & `website-admin` Orders):** Thanh 3 bước **`1. Xác nhận đóng gói` → `2. Đã đóng gói hàng` → `3. Đang giao hàng`** hiển thị to, rõ, bấm 1 chạm cực nhạy trên màn hình điện thoại.
   - **Hộp thư CSKH Admin (`cskh-reviews-panel.tsx`) & Trao đổi nội bộ (`/messages`):** Trên Mobile chuyển mượt giữa *Danh sách hộp thư* ↔ *Chi tiết chat*, ghim ngay **Số điện thoại khách hàng + nút `📞 Gọi ngay` (`tel:`) + `💬 Zalo`** ở đầu hội thoại để Admin cầm điện thoại bấm gọi thẳng cho khách chỉ bằng 1 chạm!
   - **Modal Phát hành Voucher & các Dialog quản trị:** Tự động mở dạng full-width / bottom-sheet cuộn mượt trên điện thoại, không bị cắt mất ô nhập ngày giờ hay nút Lưu.

---

## 3. QUY TRÌNH CHỤP NGHIỆM THU BẮT BUỘC, XÓA SẠCH 100% ẢNH TẠM & DEPLOY PRODUCTION

1. **Kiểm tra Build & Typecheck nghiêm ngặt:**
   - Chạy `npm run lint`, `npx tsc --noEmit` và `npm run build` cho cả `apps/storefront` và `apps/web` đạt **PASS 100%**.
2. **Chụp Nghiệm Thu Thực Tế Trên Playwright (Mobile `360×800` + `390×844` VÀ Desktop `1440×900`):**
   - Lưu tạm ảnh nghiệm thu vào `tmp/mobile-viewport-verify/`.
   - Kiểm tra tự động **100% các trang đạt `horizontalOverflowPx === 0`** và **`0` lỗi đè phần tử cố định**.
   - Dùng `read_file` xem trực tiếp các ảnh nghiệm thu Mobile (và ảnh Desktop đối chứng) để xác nhận mọi màn hình của **Shop, Admin Shop và Retail** đều đẹp sắc sảo, thông thoáng, cân đối trên điện thoại và nguyên vẹn 100% trên máy tính. Nếu thấy bất kỳ chi tiết nhỏ nào chưa hoàn hảo trong ảnh, sửa ngay và chụp kiểm tra lại cho tới khi đẹp hoàn mỹ!
3. **BƯỚC BẮT BUỘC TRƯỚC KHI KẾT THÚC — XÓA SẠCH SẼ TOÀN BỘ ẢNH ĐÃ CHỤP:**
   - Xóa sạch toàn bộ thư mục `tmp/mobile-viewport-verify/`, `tmp/mobile-viewport-audit/` và bất kỳ file ảnh chụp màn hình tạm nào đã sinh ra trước đó.
   - Chạy lệnh kiểm tra xác nhận ổ đĩa dự án và `git status` hoàn toàn sạch bóng ảnh chụp tạm (`0` file screenshot thừa).
   - Cập nhật trạng thái hoàn thành vào `docs/orchestration/reports/MOBILE_WEB_UX_AUDIT_AND_PROPOSALS.md`.
4. **Deploy Hoàn Chỉnh Lên `server-pc` (`https://shop.ducnamdev.site` & `https://retail.ducnamdev.site`):**
   - Đồng bộ mã nguồn đã tối ưu lên `server-pc`, rebuild container `storefront` và `web` thuộc project `infra`.
   - Kiểm tra thực tế HTTPS trên cả `https://shop.ducnamdev.site` và `https://retail.ducnamdev.site` ở khung hình Mobile & Desktop hoạt động mượt mà, đồng thời xác nhận `9router` (`localhost:20128`) và các container `tp-*` trên `server-pc` nguyên vẹn 100%.
</implementation_master_plan>
