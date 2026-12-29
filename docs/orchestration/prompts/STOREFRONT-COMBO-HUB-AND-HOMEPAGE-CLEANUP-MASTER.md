# SIÊU PROMPT GỠ KỆ BỮA ĂN KHỎI TRANG CHỦ · XÂY DỰNG CHUYÊN TRANG "COMBO" (`/combos`) · NÂNG CẤP PHÁT HÀNH VOUCHER GIẢM `%` GIÁ TRỊ SẢN PHẨM TRONG ADMIN SHOP

> **Mã gói duy nhất:** `STOREFRONT-COMBO-HUB-AND-PERCENT-PRODUCT-VOUCHER-MASTER`
> **Đích bàn giao:** Cục bộ (`http://127.0.0.1:3000`, `http://127.0.0.1:8000`) & Máy chủ chạy thật **`https://shop.ducnamdev.site`** + **`https://retail.ducnamdev.site`** (`server-pc`).
> **Quy tắc hạ tầng & bảo mật bắt buộc:**
> - **TUYỆT ĐỐI KHÔNG** tắt, restart hoặc can thiệp tiến trình `9router` tại `http://localhost:20128/` (local) và `tp-9router` (`server-pc`).
> - **TUYỆT ĐỐI KHÔNG** `git push` / `git push --force`. Giữ nguyên toàn bộ dữ liệu PostgreSQL, phân quyền, Kho Voucher (`/vouchers`), Trợ lý Chat AI và luồng thanh toán hiện có (**0 migration DB** cần thêm).
> - **Tuân thủ tuyệt đối hệ màu sắc hài hòa của Shop (`Botanical Emerald #0E4429..#15803D`, `Warm Ivory #FCF9F2`, `Porcelain White #FFFFFF`, `24K Champagne Gold #F5C451`)** — tuyệt đối không dùng các mảng màu đỏ hồng cánh sen/tím/nâu chói lệch tông; giữ `.product-media-stage` nền trắng studio `#FFFFFF !important` sắc nét ở cả chế độ Sáng và Tối; không hiển thị bất kỳ từ khóa cấm nào (`demo`, `giả lập`, `dữ liệu mẫu`, `synthetic`, `mock`, `SKU`, `AI generated`).

---

## 1. MỤC TIÊU SẢN PHẨM & TRẢI NGHIỆM CỐT LÕI

1. **Làm gọn & thanh thoát hoàn toàn Trang chủ (`/`):**
   - Gỡ bỏ hoàn toàn phần **"Đi chợ theo Bữa ăn & Chu trình" (`bundles` / `<ShoppableBundlesShelf />`)** ra khỏi Trang chủ để Trang chủ thoáng đãng, tập trung vào Hero, Kho Voucher nổi bật, Lô cận hạn, Danh mục và Kệ sản phẩm, không còn bị kéo dài bởi hàng loạt thẻ danh sách dài.
2. **Tạo mục điều hướng chính thức `"Combo"` & Chuyên trang độc lập `/combos`:**
   - Đưa mục **`Combo`** lên ngay thanh Menu điều hướng chính của Shop (cạnh `Kho Voucher` và `Khuyến mãi` trên cả Desktop lẫn Mobile) dẫn tới trang chuyên biệt **`/combos`**.
   - Biến `/combos` thành **Trung tâm Gợi ý Mua Sắm Theo Bộ Sản Phẩm Liên Quan**: quy tụ đa dạng các bộ Combo thực tế theo từng nhu cầu đời sống (nấu lẩu, bữa sáng, cơm nhà, mì Ý, pha cà phê/trà, chăm sóc răng miệng, gội-xả-ủ tóc, dưỡng da, giặt xả thơm lâu, dọn bếp sạch bóng, vệ sinh nhà cửa, chăm sóc bé yêu...), nơi khách hàng có toàn quyền:
     - **Tích hoặc bỏ chọn bất kỳ món nào** đã có sẵn ở nhà;
     - **Khôi phục chọn hết 1 chạm** (`Chọn tất cả`);
     - **Tăng / giảm số lượng riêng cho từng món** ngay trong thẻ Combo (`- 1 +`);
     - **Thêm cả bộ đã chọn vào giỏ hàng** (kèm hiệu ứng chuỗi sản phẩm bay liên hoàn kéo đuôi sao băng vàng vào giỏ!) **HOẶC** bấm **`Mua ngay bộ này`** chuyển thẳng sang trang Thanh toán chỉ tính đúng các món trong Combo đó!
3. **Bổ sung hoàn chỉnh cơ chế Phát hành & Áp dụng Voucher Giảm Theo `%` Giá Trị Sản Phẩm (Toàn bộ sản phẩm / Theo Danh mục / Theo Sản phẩm cụ thể) & Sửa giao diện Modal Admin Shop (`apps/web/src/components/website-admin/vouchers-panel.tsx`):**
   - Thay thế ô dropdown hẹp bị cắt chữ `"Giảm tiền cố định ("` trong Modal **Phát hành Voucher giới hạn mới** bằng **2 Thẻ Nút Chọn Lớn 50/50 trực quan** ngay trước mắt quản trị viên: **`% Giảm theo % giá trị sản phẩm`** và **`₫ Giảm số tiền cố định`**.
   - Hỗ trợ giảm **`X%` giá trị sản phẩm** linh hoạt ở cả 3 cấp độ phạm vi (**0 migration DB** vì bảng `marketing_campaigns.target_scope_mode` và `marketing_campaign_targets` đã có sẵn trong PostgreSQL!):
     1. *Giảm `X%` trên toàn bộ sản phẩm trong đơn* (`ALL_CATALOG`);
     2. *Giảm `X%` trên giá trị các sản phẩm thuộc Danh mục chỉ định* (`CATEGORY`);
     3. *Giảm `X%` trên giá trị các Sản phẩm cụ thể được chọn* (`PRODUCT` — tìm & tích chọn sản phẩm trực tiếp kèm ảnh ngay trong Modal!).
   - Sửa triệt để toàn bộ lỗi hẹp ô / cắt chữ (`Vé lục bả...`, `Giảm tiền cố định (`, `28/12/2026 02:(`, `Dùng được cùng sản phẩm đang g`) và lỗi thẻ Xem trước hiển thị cứng `-25K` khi đang cấu hình giảm `%`!

---

## 2. ĐẶC TẢ KỸ THUẬT CHI TIẾT TỪNG HẠNG MỤC

### HẠNG MỤC 1 — GỠ TRIỆT ĐỂ KỆ BỮA ĂN (`bundles`) KHỎI TRANG CHỦ (`apps/storefront/src/app/page.tsx`)
1. Trong `apps/storefront/src/app/page.tsx`:
   - Xóa `"bundles"` khỏi `DEFAULT_SECTION_ORDER`.
   - Xóa đoạn tự chèn `"bundles"` vào `baseOrder` (`if (!baseOrder.includes("bundles")) ...`).
   - Lọc loại bỏ hoàn toàn `"bundles"` khỏi `sectionOrder` (và trong `renderSection`, `case "bundles": return null;`) để **kể cả khi payload CMS đã lưu trong DB từ trước có chứa `"bundles"`, Trang chủ cũng tuyệt đối không render khối này nữa**!
   - Xóa import thừa `ShoppableBundlesShelf` trong `page.tsx` để giữ bundle JS Trang chủ nhẹ và sạch lỗi ESLint.
2. *(Tùy chọn tinh tế nâng giá trị điều hướng)*: Trong dải lối tắt hoặc thanh điều hướng đã có mục **`Combo`** nổi bật nên Trang chủ giữ độ thoáng tối đa; trên **Trang chi tiết sản phẩm (`/products/[slug]`)**, nếu mặt hàng đang xem xuất hiện trong một Combo khả dụng tại chi nhánh, có thể hiển thị 1 dải gợi ý nhỏ gọn sang trọng: *"Gợi ý tiết kiệm thời gian: Sản phẩm này nằm trong bộ Combo **[Tên Combo]** → Xem & tùy chọn mua theo bộ"* dẫn tới `/combos#<bundle_code>`.

---

### HẠNG MỤC 2 — ĐƯA MỤC `"Combo"` LÊN THANH ĐIỀU HƯỚNG TOÀN SHOP (`apps/storefront/src/components/site-shell.tsx`)
1. **Trên Thanh Điều Hướng Desktop (Tier C — ngay bên phải nút `Kho Voucher`):**
   - Thêm liên kết pill **`Combo`** (`href="/combos"`, `data-testid="sf-header-combos-link"`):
     - Dùng icon `PackagePlus` hoặc `Layers` (`h-3.5 w-3.5`) từ `lucide-react`, chữ `whitespace-nowrap`.
     - Màu sắc hài hòa tuyệt đối với Shop: khi chưa active dùng nền bạc hà kem dịu `border border-[#B7E4C7] bg-[#F2FAF5] text-[#0E6B38] hover:border-[#15803D] hover:bg-[#15803D] hover:text-white` (hỗ trợ đầy đủ Dark Mode); khi đang ở `/combos` (`pathname === "/combos"` hoặc `pathname.startsWith("/combos/")`) hiển thị trạng thái active `bg-[#15803D] text-white shadow-xs`.
2. **Trên Mobile Menu Drawer (`menuOpen`) & Footer:**
   - Bổ sung mục **`Combo mua theo bộ`** (`/combos`, `data-testid="sf-mobile-combos-link"`) ở vị trí nổi bật ngay nhóm điều hướng ưu đãi cùng với `Kho Voucher` và `Khuyến mãi` để người dùng điện thoại truy cập trong 1 chạm.

---

### HẠNG MỤC 3 — MỞ RỘNG & CHUẨN HÓA KHO COMBO ĐA DẠNG, CHÂN THỰC 100% (`services/api/app/modules/commerce/bundle_service.py` & `schemas.py`)

1. **Mở rộng Schema `PublicShoppableBundle` (tương thích ngược 100%):**
   - Bổ sung trường phân nhóm chủ đề trên `PublicShoppableBundle` (trong `services/api/app/modules/commerce/schemas.py` và `apps/storefront/src/lib/api.ts`):
     - `group_code`: `'MEAL_COOKING' | 'BREAKFAST_DRINK' | 'PERSONAL_CARE' | 'HOME_CARE' | 'FAMILY_BABY_PET'` (có giá trị mặc định an toàn để không phá vỡ test cũ).
     - `group_label_vi`: Nhãn tiếng Việt chuẩn (`"Bữa ăn & Nấu nướng"`, `"Bữa sáng & Đồ uống"`, `"Chăm sóc Cá nhân"`, `"Nhà cửa & Bếp sạch"`, `"Gia đình & Bé yêu"`).
2. **Mở rộng Danh mục lên 14–16 Bộ Combo Thực Tế Cao & Sửa Triệt Để Các Lỗi Ghép Nhầm Ngữ Nghĩa:**
   - **SỬA NGAY LỖI GHÉP NHẦM HIỆN TẠI:**
     - Trong `BUA_MI_Y_CHUAN_VI` (slot `"Phô mai / thịt nguội"` hoặc `"Đồ ăn kèm mì Ý"`): **CHẶN TUYỆT ĐỐI** các loại bánh kẹo/snack ngọt có chữ *"phô mai"* như `banh xop`, `nabati`, `richeese`, `snack`, `bim bim`, `keo`, `banh quy`, `sua chua`! Chỉ được phép chọn đúng thực phẩm nấu ăn mặn (`xuc xich`, `thit nguoi`, `pho mai lat`, `pho mai bao`, `bo lat`, `thit hop`, `ca ngu ngam dau`, `nam`).
     - Kiểm tra chéo toàn bộ các slot của mọi Combo với danh sách `exclude_phrases` chặt chẽ để **100% món trong mỗi Combo ăn khớp hoàn hảo ngoài đời thực** (không bao giờ ghép bột làm bánh vào lẩu, bánh ngọt vào đồ nấu mặn, hay hàng khác công dụng vào cùng bộ).
   - **Bổ sung phong phú các Bộ Combo liên quan thực chất (chỉ hiển thị những bộ có `>= 3` món sẵn tồn kho thực tế `sellable_qty > 0` tại chi nhánh đang chọn):**
     - **Nhóm `MEAL_COOKING` (Bữa ăn & Nấu nướng):**
       1. *Nồi Lẩu Thái Chua Cay Gia Đình* (Nước cốt lẩu + Đồ viên thả lẩu + Nấm/Đậu nhúng + Bún/Mì ăn lẩu + Xốt chấm)
       2. *Bữa Mì Ý Chuẩn Vị Âu Tại Nhà* (Mì Ý sợi + Xốt nấu mì Ý + Dầu ô liu + Xúc xích/Phô mai/Cá ngừ nấu ăn)
       3. *Mâm Cơm Gia Đình Chuẩn Vị Việt* (Gạo thơm + Dầu ăn dinh dưỡng + Nước mắm cốt + Hạt nêm/Gia vị kho + Đồ ăn kèm/Rau củ)
       4. *Tiệc Chiên Giòn & Đồ Ăn Nhẹ Cuối Tuần* (Xúc xích/Cá viên/Đồ chiên đông lạnh + Dầu chiên/Bột chiên giòn + Tương ớt + Tương cà + Nước giải khát)
     - **Nhóm `BREAKFAST_DRINK` (Bữa sáng & Đồ uống):**
       5. *Bữa Sáng Granola, Sữa Chua & Hạt Dinh Dưỡng* (Ngũ cốc/Granola + Sữa chua + Mật ong + Sữa tươi/Sữa hạt + Hạt/Trái cây sấy)
       6. *Góc Pha Cà Phê Sữa & Bánh Sáng Tỉnh Táo* (Cà phê rang xay/hòa tan + Sữa đặc + Bánh quy ăn kèm + Đường/Mật ong)
       7. *Bàn Trà Chiều Thư Giãn & Bánh Ngọt* (Trà ô long/Trà túi lọc + Mật ong tự nhiên + Bánh quy bơ/Bánh bông lan + Hạt rang/Trái cây sấy)
       8. *Bữa Sáng Nhanh Gọn Cho Ngày Bận Rộn* (Mì/Phở/Cháo ăn liền cao cấp + Xúc xích ăn liền + Sữa tươi tiệt trùng)
     - **Nhóm `PERSONAL_CARE` (Chăm sóc Cá nhân):**
       9. *Trọn Bộ Chăm Sóc Răng Miệng Chuẩn Nha Khoa* (Kem đánh răng + Bàn chải lông mềm + Nước súc miệng + Chỉ nha khoa)
       10. *Bộ Gội – Xả – Ủ Phục Hồi Tóc Mượt Chuẩn Salon* (Dầu gội chính + Dầu xả khóa ẩm + Kem ủ dưỡng sâu + Lược gỡ rối)
       11. *Chu Trình Làm Sạch & Dưỡng Ẩm Da Sáng Mịn* (Nước tẩy trang/Bông tẩy trang + Sữa rửa mặt dịu nhẹ + Sữa tắm dưỡng ẩm + Sữa dưỡng thể/Kem dưỡng)
     - **Nhóm `HOME_CARE` (Nhà cửa & Bếp sạch):**
       12. *Bộ Giặt Xả Quần Áo Sạch Sâu & Thơm Lâu* (Nước giặt chuyên sâu + Nước xả vải lưu hương + Viên giặt/Tẩy trắng/Túi thơm quần áo)
       13. *Trọn Bộ Gian Bếp Sạch Bóng Tinh Tươm* (Nước rửa chén dịu nhẹ + Khăn lau/Miếng rửa chén + Túi đựng rác sinh hoạt + Nước lau bếp/Khăn giấy bếp)
       14. *Bộ Chăm Sóc Nhà Tắm & Sàn Nhà Sạch Khuẩn* (Nước lau sàn ngát hương + Nước tẩy rửa nhà tắm + Giấy vệ sinh lốc lớn + Sáp/Xịt khử mùi thơm phòng)
     - **Nhóm `FAMILY_BABY_PET` (Gia đình & Bé yêu):**
       15. *Bộ Chăm Sóc Bé Yêu Toàn Diện An Tâm* (Sữa tắm gội toàn thân bé + Khăn ướt tinh khiết + Kem chống hăm/Phấn rôm + Nước giặt xả quần áo bé)
       16. *Bộ Chăm Sóc Thú Cưng Cưng Chiều* (Thức ăn hạt/Pate thú cưng + Bánh thưởng + Cát vệ sinh/Sữa tắm thú cưng — tự động hiển thị nếu chi nhánh có sẵn hàng nhóm này).

---

### HẠNG MỤC 4 — THIẾT KẾ CHUYÊN TRANG `/combos` SIÊU ĐẸP, MƯỢT 60FPS & TƯƠNG TÁC LINH HOẠT (`apps/storefront/src/app/combos/page.tsx` & `shoppable-bundles-shelf.tsx`)

Xây dựng trang **`apps/storefront/src/app/combos/page.tsx`** đạt đẳng cấp thẩm mỹ cao nhất, đồng bộ ngôn ngữ thiết kế với trang `/vouchers`:

1. **Sân Khấu Hero Chuyên Trang Combo (`Combo Boutique Hero Stage`):**
   - Khung Hero bo góc `rounded-3xl` nền Ngọc Lục Bảo Hoàng Gia trầm ấm (`#072316` → `#0E4429`) kết hợp hiệu ứng **Dải Lụa Ánh Sáng Vàng Kim – Ngọc Bích Uốn Lượn (`FlowingSilkRibbonCanvas`)** mượt mà 60fps phía sau (tự động tạm dừng khi cuộn khuất màn hình).
   - Breadcrumbs gọn sạch (`Trang chủ / Combo mua theo bộ`).
   - Tiêu đề lớn sắc nét: **`Combo Sản Phẩm Liên Quan — Tùy Chọn Linh Hoạt, Mua Trọn Bộ 1 Chạm`** + mô tả *"Mỗi bộ sản phẩm được ghép sẵn theo đúng nhu cầu sử dụng thực tế và tồn kho tại chi nhánh của bạn. Tự do bỏ tích món đã có ở nhà, chỉnh số lượng từng món hoặc mua trọn bộ ngay."*
   - **3 Thẻ Thống Kê Kính Mờ (`Glass Pills`):**
     - *Số bộ Combo sẵn hàng tại chi nhánh*;
     - *Tùy chỉnh tự do: Tích chọn & chỉnh số lượng từng món*;
     - *Chi nhánh phục vụ hiện tại* (tự động cập nhật tức thì khi khách đổi chi nhánh trên Header!).
2. **Thanh Tìm Kiếm Nhanh & Bộ Lọc Chủ Đề Trượt Vật Lý (`Search + Sliding Filter Bar`):**
   - **Thanh tìm kiếm tức thì:** Tìm theo tên Combo hoặc tên bất kỳ món hàng nào bên trong Combo (ví dụ gõ `"lẩu"`, `"răng miệng"`, `"nước giặt"`, `"cà phê"` là lọc mượt ngay lập tức, có nút xóa nhanh `×`).
   - **Thanh Tab Nhóm Chủ Đề (`Sliding Pill Tabs`):**
     - `Tất cả Combo (N)` · `Bữa ăn & Nấu nướng` · `Bữa sáng & Đồ uống` · `Chăm sóc Cá nhân` · `Nhà cửa & Bếp sạch` · `Gia đình & Bé yêu` (chỉ hiển thị các tab có ít nhất 1 combo khả dụng; nền pill trượt êm khi chuyển tab).
3. **Thẻ Combo Tương Tác Thế Hệ Mới (Tích chọn / Chọn hết / Tăng giảm số lượng / Thêm giỏ / Mua ngay):**
   - **Màu sắc thẻ hài hòa tuyệt đối:** Bề mặt thẻ trắng sứ `#FFFFFF` (Dark mode `#111B16`), phần Header thẻ dùng tông **Kem Ngà Sứ – Lụa Ngọc Bích thanh lịch** (viền đỉnh mảnh tinh tế, hoàn toàn không dùng khối màu đỏ hồng gắt), hiển thị Tag chủ đề, Tên bộ Combo, Mô tả ngắn và Huy hiệu **`Tiết kiệm ... ₫`** ánh vàng champagne khi trong bộ có món đang ưu đãi.
   - **Thanh Điều Khiển Nhanh Đầu Danh Sách Món:**
     - Hiển thị rõ: `Đã chọn X/Y món` (`tabular-nums`).
     - Nút thao tác nhanh 1 chạm: Nếu khách đã bỏ tích một số món → hiện nút **`Chọn tất cả`** (bấm vào tích lại toàn bộ món kèm hiệu ứng nảy nhẹ); nếu đang chọn hết → hiện nút mảnh **`Bỏ chọn tất cả`** để khách chỉ tích 1–2 món mình cần nếu muốn!
   - **Danh Sách Từng Sản Phẩm Liên Quan Trong Combo:**
     - Mỗi dòng sản phẩm gồm:
       1. **Ô tích chọn (`Checkbox` bo tròn `#15803D`)** có hiệu ứng nảy lò xo (`spring bounce`) khi bật/tắt; dòng bị bỏ tích chuyển mờ dịu (`opacity-45`) nhưng vẫn bấm tích lại dễ dàng.
       2. **Khung ảnh sản phẩm `.product-media-stage` (`52×52px` nền trắng `#FFFFFF` sắc nét)** — bấm vào ảnh hoặc tên sản phẩm dẫn sang trang chi tiết sản phẩm đó.
       3. **Nhãn vai trò của món trong bộ** (ví dụ `NƯỚC CỐT LẨU`, `KEM ĐÁNH RĂNG`, `NƯỚC XẢ VẢI` chữ nhỏ in hoa màu lục bảo tinh tế) + **Tên sản phẩm** + Đơn giá `tabular-nums` (kèm giá gốc gạch ngang nếu món đó đang giảm giá).
       4. **Bộ Tăng / Giảm Số Lượng Riêng Từng Món (`- 1 +` Compact Stepper):** Khi món đang được tích chọn, cho phép khách bấm `-` hoặc `+` (từ `1` tới tối đa tồn kho khả dụng của chi nhánh, mặc định `1`) để lấy 2 gói bún hay 3 hộp sữa chua ngay trong Combo!
   - **Khu Vực Tổng Kết & 2 Nút Hành Động Mạnh Mẽ Dưới Đáy Thẻ:**
     - Bên trái: Tổng số đơn vị hàng sẽ mua + **Tổng tiền tạm tính lăn số mượt mà (`AnimatedVndCounter`)** tính chính xác theo `∑ (đơn giá × số lượng riêng)` của đúng các món đang được tích chọn! (Nếu khách bỏ tích hết 0 món thì khóa nhẹ 2 nút mua và nhắc *"Chọn ít nhất 1 món"*).
     - Bên phải / Dưới đáy gồm **2 nút CTA rõ ràng, sang trọng**:
       1. **Nút `Thêm vào giỏ (N)`** (hoặc `Thêm trọn bộ (N)` khi chọn đủ tất cả món):
          - Kích hoạt hiệu ứng **Chuỗi sản phẩm đã chọn bay liên hoàn theo đường Parabol kéo đuôi sao băng vàng (`triggerCascadeFlyToCart`)** bay thẳng vào Giỏ hàng trên Header + giỏ hàng phóng lớn lò xo + cập nhật số lượng tức thì!
       2. **Nút `Mua ngay`** (nút phụ viền ngọc thanh lịch bên cạnh):
          - Đưa đúng các món đã tích chọn (với đúng số lượng từng món) vào giỏ hàng, sau đó **điều hướng thẳng sang bước Thanh toán `/checkout?items=<danh_sách_cart_item_id_vừa_thêm>`** (hoặc luồng đăng nhập `/login?next=...` nếu là khách chưa đăng nhập cần vào checkout theo cơ chế chuẩn hiện tại của Shop) để chỉ tích thanh toán đúng bộ Combo vừa chọn!
4. **Đầy đủ 3 trạng thái chuẩn Enterprise UI:**
   - **Loading:** Skeleton thẻ Combo mượt mà khớp kích thước thật (`CLS = 0`).
   - **Empty:** Khi lọc tìm kiếm không khớp hoặc chi nhánh tạm hết hàng bộ đó, hiển thị trạng thái trống trang nhã kèm nút `Xóa bộ lọc tìm kiếm` hoặc `Xem toàn bộ sản phẩm`.
   - **Error:** Thông báo tiếng Việt lịch sự kèm nút `Thử tải lại` khi mất kết nối API.

---

### HẠNG MỤC 5 — NÂNG CẤP VOUCHER GIẢM THEO `%` GIÁ TRỊ SẢN PHẨM / DANH MỤC / TOÀN ĐƠN & CHẤM DỨT CẮT CHỮ TRONG MODAL ADMIN SHOP (`vouchers-panel.tsx`, `voucher_service.py`, `cart_checkout_service.py`)

Qua kiểm tra màn hình **Phát hành Voucher giới hạn mới** (`apps/web/src/components/website-admin/vouchers-panel.tsx`), hiện đang có 3 bất cập lớn cần nâng cấp triệt để:

1. **Thiết kế lại Khu vực chọn Hình Thức Giảm & Mức `%` Giá Trị Sản Phẩm siêu trực quan (`vouchers-panel.tsx`):**
   - **Bỏ hoàn toàn `<select>` hẹp 1/3 cột bị cắt cụt chữ `"Giảm tiền cố định ("`!** Thay bằng **Bộ Nút Chuyển 2 Thẻ Trực Quan Nổi Bật (`Segmented Mode Cards` 2 cột rộng rãi)**:
     - **Thẻ 1 — `% Giảm theo % giá trị sản phẩm` (`PERCENT_DISCOUNT`):**
       - Ô nhập **`Phần trăm giảm (%) *`** (`1` – `100`, cho phép cả mức lẻ như `12.5` hoặc nguyên `15`, có hậu tố `%` rõ ràng) kèm dải **Chip chọn nhanh 1 chạm**: `5%` · `10%` · `15%` · `20%` · `25%` · `30%` · `50%`.
       - Ô **`Mức giảm tối đa (₫)` (Không bắt buộc):** Ghi rõ placeholder `"Bỏ trống = giảm đúng % không giới hạn trần"` (hoặc nhập trần ví dụ `50000` → giảm tối đa `50.000 ₫`).
       - Ô **`Đơn tối thiểu (₫)`:** Mặc định `0` (áp dụng cho mọi đơn có sản phẩm hợp lệ).
     - **Thẻ 2 — `₫ Giảm số tiền cố định` (`FIXED_AMOUNT_DISCOUNT`):**
       - Ô nhập **`Số tiền giảm (₫) *`** kèm dải **Chip chọn nhanh**: `15.000 ₫` · `25.000 ₫` · `35.000 ₫` · `50.000 ₫` · `100.000 ₫` và ô **`Đơn tối thiểu (₫)`**.
   - **Tự động nhận diện thông minh (Smart Sync & Live Preview chuẩn 100%):**
     - Khi tạo mới: nếu Admin bấm chọn biểu tượng `Vé lục bảo %` (`emerald-percent`) **HOẶC** gõ tiêu đề chứa mẫu `(\d+(?:[.,]\d+)?)\s*%` (ví dụ `"Giảm 15% cho tất cả..."`), tự động bật sang thẻ **`% Giảm theo % giá trị sản phẩm`** (và nếu ô mức giảm đang trống thì tự điền luôn con số `15`!).
     - Khung **Xem trước thẻ hiển thị ngoài trang bán hàng** bên phải: hiển thị đúng huy hiệu `-{discountValue}%` khi ở chế độ `%` (nếu ô đang trống thì hiện `-%` hoặc `-0₫`, **tuyệt đối không fallback sai sang `-25K`** như lỗi hiện tại!).

2. **Bổ sung Bộ Chọn Phạm Vi Sản Phẩm Áp Dụng Giảm `%` (`target_scope_mode`: Tất cả sản phẩm / Danh mục / Sản phẩm cụ thể):**
   - Tận dụng trực tiếp cột `MarketingCampaign.target_scope_mode` (`'ALL_CATALOG' | 'CATEGORY' | 'PRODUCT'`) và bảng `MarketingCampaignTarget` đã có sẵn trong PostgreSQL (**không cần thêm migration mới**):
     - Trên Form Phát hành / Chỉnh sửa Voucher trong `vouchers-panel.tsx`, bổ sung khối **`Phạm vi sản phẩm tính giảm giá`**:
       1. **`Tất cả sản phẩm`** (`ALL_CATALOG` — tính giảm `%` trên toàn bộ giá trị hàng hóa được chọn thanh toán).
       2. **`Theo danh mục sản phẩm`** (`CATEGORY` — hiển thị danh sách pill danh mục của Shop để tích chọn 1 hoặc nhiều nhóm hàng, ví dụ *Chăm sóc cá nhân*, *Đồ uống*, *Thực phẩm tươi*).
       3. **`Theo sản phẩm cụ thể`** (`PRODUCT` — ô tìm kiếm sản phẩm trực tiếp qua `/api/v1/commerce/admin/products?q=...`, hiển thị ảnh + tên + giá bán để bấm tích chọn nhanh 1 hoặc nhiều sản phẩm được hưởng mức giảm `%` giá trị sản phẩm đó!).
   - **Tính toán chuẩn xác 100% ở Backend (`voucher_service.py` & `_resolve_coupon_discount` trong `cart_checkout_service.py`):**
     - Khi lưu/cập nhật voucher ở `voucher_service.py`: Lưu đồng bộ `camp.target_scope_mode` và các dòng `MarketingCampaignTarget` (`CATEGORY` hoặc `PRODUCT`), đồng thời trả đầy đủ `target_scope_mode`, `target_categories`, `target_products` về API Admin & tóm tắt phạm vi rõ ràng bằng tiếng Việt trong `condition_summary_vi` ngoài Storefront (ví dụ: `"Giảm 15% giá trị sản phẩm · Mọi đơn hàng"`, `"Giảm 20% nhóm Đồ uống · Tối đa 50.000 ₫"`, `"Giảm 25% cho sản phẩm áp dụng"` + hiển thị danh sách danh mục/sản phẩm áp dụng trong Modal `Chi tiết` Voucher!).
     - Khi tính tiền giảm tại `_resolve_coupon_discount` (`cart_checkout_service.py`) và ước tính mức giảm trong Giỏ hàng / Thanh toán:
       - Xác định **`eligible_product_subtotal_vnd`** = tổng thành tiền của các dòng sản phẩm trong đơn thuộc phạm vi `target_scope_mode` của voucher (`ALL_CATALOG` = toàn bộ `subtotal_vnd`; `CATEGORY` = tổng tiền các sản phẩm thuộc danh mục mục tiêu; `PRODUCT` = tổng tiền các sản phẩm nằm trong danh sách `target_product_ids`).
       - Nếu `eligible_product_subtotal_vnd <= 0`: trả thông báo tiếng Việt thân thiện, chính xác (*"Giỏ hàng hiện chưa có sản phẩm thuộc phạm vi áp dụng của mã ưu đãi này."*).
       - Nếu `campaign_type == 'PERCENT_DISCOUNT'`: tính `raw_disc = round_vnd(eligible_product_subtotal_vnd * discount_value / Decimal("100"))`, áp trần `max_discount_amount_vnd` (nếu có), và giới hạn không vượt quá `eligible_product_subtotal_vnd`.

3. **Chấm dứt 100% lỗi hẹp ô / cắt chữ trong Modal `Phát hành Voucher giới hạn mới` (`vouchers-panel.tsx`):**
   - Nới rộng Modal lên `max-w-5xl` thoáng đẹp; sửa nhãn ngắn dưới 6 icon 3D vừa khít 1 dòng không bao giờ bị cắt `...` (`Giảm %`, `Tiền mặt`, `Giờ vàng`, `Thực phẩm`, `Đặc quyền`, `Giao hàng`).
   - Trong khối *Số lượng giới hạn & Khung giờ hiệu lực*: tách **`Bắt đầu mở *`** và **`Hết hạn (tự ẩn) *`** thành hàng 2 cột rộng (`sm:grid-cols-2`) để ô `datetime-local` hiển thị trọn vẹn cả ngày lẫn giờ:phút (chấm dứt lỗi bị che mất số phút thành `28/12/2026 02:(`!).
   - Đặt `Phạm vi chi nhánh` và `Chính sách cộng dồn` đủ độ rộng để toàn bộ chữ hiển thị đầy đủ 100%, không bị cắt cụt chữ cuối.

---

## 3. KIỂM THỬ NGHIỆM THU BẮT BUỘC & TRIỂN KHAI

1. **Kiểm thử Backend (`pytest`):**
   - Test `bundle_service.py`: Khẳng định trả về đầy đủ 15+ Combo thuộc 5 nhóm `group_code`, không ghép nhầm bột mì vào `LAU_THAI_GIA_DINH` và không ghép nhầm bánh xốp ngọt (`Nabati`) vào `BUA_MI_Y_CHUAN_VI`.
   - Test `voucher_service.py` & `cart_checkout_service.py`:
     - Phát hành voucher **`PERCENT_DISCOUNT` 15%** cho `ALL_CATALOG` (có trần và không trần `max_discount_amount_vnd`) → áp vào đơn `200.000 ₫` giảm đúng `30.000 ₫`.
     - Phát hành voucher **`PERCENT_DISCOUNT` 20%** chỉ áp cho **`PRODUCT` / `CATEGORY` cụ thể** → đơn hàng gồm 1 sản phẩm thuộc phạm vi (`100.000 ₫`) + 1 sản phẩm ngoài phạm vi (`150.000 ₫`) → tính giảm chuẩn xác **`20.000 ₫`** (đúng 20% giá trị sản phẩm áp dụng, không tính lố sang sản phẩm ngoài phạm vi!), và từ chối rõ ràng khi giỏ không có sản phẩm hợp lệ.
2. **Kiểm thử Frontend Static Gates (`0 error`):**
   - Chạy `tsc --noEmit`, `eslint` và `next build` sạch `0` lỗi trên **cả `apps/storefront` và `apps/web`**.
3. **Kiểm thử Trực Tiếp Trên Trình Duyệt Thật Bằng Playwright:**
   - Trên **`apps/web` (Quản trị Website → Phát hành Voucher):**
     - Mở Modal `Phát hành Voucher giới hạn mới` → xác nhận 2 thẻ chọn **`% Giảm theo % giá trị sản phẩm`** & **`₫ Giảm số tiền cố định`** nổi bật rõ ràng, chọn phạm vi sản phẩm/danh mục mượt mà, thẻ Xem trước bên phải nhảy đúng `-15%`, không còn bất kỳ ô input hay dropdown nào bị cắt cụt chữ (`02:(`, `Vé lục bả...`).
     - Phát hành thử 1 voucher giảm `15%` giá trị sản phẩm → ra ngoài Shop bấm `Lưu` và áp vào Thanh toán kiểm chứng tiền giảm khớp 100%.
   - Trên **`apps/storefront` (`/` và `/combos`):**
     - Xác nhận Trang chủ (`/`) đã gỡ bỏ hoàn toàn phần *"Đi chợ theo Bữa ăn & Chu trình"*.
     - Xác nhận mục **`Combo`** trên Menu Header & Mobile dẫn tới chuyên trang `/combos` hoạt động mượt mà (lọc chủ đề, tìm kiếm, tích/bỏ chọn, `Chọn tất cả`, chỉnh `- 1 +` số lượng từng món, `Thêm vào giỏ` bay liên hoàn và `Mua ngay`).
     - Xác nhận `0` lỗi Console, `0` lỗi CSP, `0` HTTP `>= 400`.
4. **Triển khai Lên Máy Chủ `server-pc` (nếu thực thi bao gồm deploy):**
   - Cập nhật an toàn cả 3 container `api`, `storefront`, `web` dưới đúng Compose project `infra` trên `server-pc`, giữ nguyên `tp-9router` và PostgreSQL, sau đó kiểm tra HTTPS thực tế tại **`https://shop.ducnamdev.site`**, **`https://shop.ducnamdev.site/combos`** và **`https://retail.ducnamdev.site`**.

---

## 4. ĐỊNH DẠNG BÁO CÁO BÀN GIAO
Báo cáo rõ ràng, trung thực theo 6 mục:
1. **Đã làm gì** (gỡ kệ Bữa ăn khỏi Trang chủ, thêm mục `Combo` `/combos`, và nâng cấp phát hành/thanh toán Voucher giảm `%` giá trị sản phẩm + sửa cắt chữ Modal Admin).
2. **Những file đã tạo/sửa** (kèm đường dẫn cụ thể).
3. **Những lệnh đã chạy**.
4. **Kết quả kiểm thử** (`pytest`, `tsc/eslint/build` cả 2 app, kết quả kiểm thử trình duyệt thật kèm ảnh chụp xác minh).
5. **Những vấn đề còn tồn tại / Blocker** (nếu có).
6. **Bước tiếp theo được đề xuất**.
