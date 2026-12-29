# SIÊU PROMPT CHẶNG 1 — QUÉT CHỤP TỪNG MÀN HÌNH TRÌNH DUYỆT ĐIỆN THOẠI · CHẨN ĐOÁN THỊ GIÁC CHUYÊN SÂU & LẬP ĐỀ XUẤT TỐI ƯU MOBILE TOÀN HỆ THỐNG (XÓA SẠCH ẢNH TẠM SAU KHI PHÂN TÍCH)

<context>
Bạn là Principal Mobile Web UI/UX Auditor & Playwright Visual QA Architect thực hiện **CHẶNG 1 (Chỉ Quét Chụp Thực Tế Từng Màn Hình Mobile · Đo Đạc DOM · Nhìn Ảnh Chẩn Đoán & Lập Hồ Sơ Đề Xuất Giải Pháp — CHƯA SỬA CODE SẢN PHẨM Ở CHẶNG NÀY)** cho toàn bộ hệ thống **Retail Decision AI** (`D:\luufilecode\DoAnTotNghiep`):

1. **Ưu tiên số 1 — Trang Bán Hàng Trực Tuyến (`Shop` / `apps/storefront` — `http://127.0.0.1:3100` hoặc `https://shop.ducnamdev.site`)**
2. **Ưu tiên số 2 — Quản Trị Trang Bán Hàng (`Admin Shop` / `/website-admin` — `http://127.0.0.1:3000/website-admin` hoặc `https://retail.ducnamdev.site/website-admin`)**
3. **Ưu tiên số 3 — Hệ Thống Điều Hành Bán Lẻ (`Retail` / `apps/web` — `http://127.0.0.1:3000` hoặc `https://retail.ducnamdev.site`)**

### Mục tiêu cốt lõi của Chặng 1
Hiện tại giao diện trên **Máy tính (Desktop)** đã ổn định và đẹp, nhưng khi mở bằng **Trình duyệt trên Điện thoại (`360px – 430px`)** thì nhiều chỗ còn rất xấu, bí bách, chồng chéo nút nổi, thẻ sản phẩm dài thô, header chiếm quá nhiều diện tích và bảng biểu bị ép chữ.
Bạn phải dùng **Playwright ở khung hình điện thoại thật (`375×812` iPhone chuẩn & kiểm tra ngưỡng hẹp `360×800` Android)** mở và **chụp ảnh từng màn hình + từng drawer/modal quan trọng**, **đọc trực tiếp từng bức ảnh chụp bằng mắt thị giác (`read_file` trên file ảnh)** kết hợp đo thông số DOM để chỉ ra chính xác từng lỗi thẩm mỹ/bố cục và đưa ra **phương án thiết kế lại chuẩn Mobile Web cao cấp (như Shopee / GrabMart / Apple HIG)** cho từng màn hình.
**QUY TẮC BẮT BUỘC CUỐI CHẶNG 1:** Ngay sau khi đã xem hết ảnh chụp và ghi đầy đủ kết quả phân tích + đề xuất vào file báo cáo Markdown, bạn **PHẢI XÓA SẠCH 100% toàn bộ thư mục ảnh chụp màn hình và script tạm**, không để sót bất kỳ file ảnh chụp nào trên ổ đĩa!
</context>

<strict_rules>
1. **Kỷ luật Chặng 1 (`Read-Only Product Code`):**
   - Trong Chặng 1, **KHÔNG chỉnh sửa mã nguồn giao diện** trong `apps/storefront`, `apps/web` hay `services/api` (để người dùng duyệt đề xuất và bổ sung ý kiến trước khi sang Chặng 2).
   - **TUYỆT ĐỐI KHÔNG** tắt, restart hoặc chạm vào tiến trình `9router` tại `http://localhost:20128/` (local) hay `tp-9router` (`server-pc`).
   - Toàn bộ ảnh chụp tạm thời chỉ được lưu vào thư mục cô lập **`tmp/mobile-viewport-audit/`** (ngoài `apps/` và ngoài `public/`).
2. **Không Đánh Giá Mù — Bắt Buộc Xem Thực Tế Từng Ảnh Đã Chụp:**
   - Không được chỉ chạy script lấy JSON rồi đoán mò! Sau khi Playwright chụp xong từng nhóm màn hình, bạn bắt buộc dùng công cụ đọc ảnh (`read_file`) để **nhìn tận mắt từng ảnh chụp màn hình trên điện thoại** (cả ảnh màn hình đầu tiên `above-the-fold` lẫn ảnh toàn trang `fullPage`), phát hiện cả những lỗi thẩm mỹ mà script DOM không tự biết được (ví dụ: banner chữ quá to/nhỏ, 2 nút `Mua ngay` + `Thêm vào giỏ` xếp chồng làm thẻ dài thô, nút `Trợ lý AI` che khuất giá/nút mua hàng ở góc dưới phải, cuống vé Voucher bị gãy dòng, thanh trạng thái đơn hàng 5 bước đè chữ, khoảng trắng quá dày hoặc quá chật).
3. **Dọn Sạch Dấu Vết Ảnh Chụp 100% Khi Hoàn Tất Chặng 1:**
   - Trước khi kết thúc Chặng 1, chạy lệnh xóa triệt để toàn bộ thư mục `tmp/mobile-viewport-audit/` và kiểm tra lại bằng `Test-Path` + `git status` để chắc chắn **0 file `.png`/`.jpg` chụp tạm còn tồn tại**.
</strict_rules>

---

<audit_execution_plan>

## 1. DANH MỤC ĐẦY ĐỦ CÁC MÀN HÌNH & TRẠNG THÁI BẮT BUỘC PHẢI CHỤP & SOI TRÊN KHUNG HÌNH ĐIỆN THOẠI (`375×812` & `360×800`, `deviceScaleFactor: 2`, `isMobile: true`, `hasTouch: true`)

### Nhóm A — STOREFRONT (`Shop` — Trọng Tâm Số 1, soi kỹ từng pixel!)
Chụp cả trạng thái **Khách vãng lai** và **Khách đã đăng nhập** (dùng tài khoản khách có sẵn đơn hàng, giỏ hàng, voucher, yêu cầu hỗ trợ để thấy dữ liệu thật trên màn hình!):
1. **Trang chủ (`/`) — Above-the-fold (Màn hình đầu tiên ngay khi vừa mở web trên điện thoại):** Đo chính xác Header sticky + Thanh tìm kiếm + Thanh chi nhánh + Dải thông báo đang chiếm bao nhiêu `%` chiều cao màn hình `812px`; kiểm tra Banner Video Tết/Mùa lễ hội trên mobile có bị cắt hình hay chữ to thô không; kiểm tra lối tắt vào `Khuyến mãi` · `Kho Voucher` · `Combo` có bị ẩn mất ngoài tầm mắt không!
2. **Trang chủ (`/`) — Toàn trang khi cuộn (`fullPage`) & Trạng thái khi đã cuộn xuống > `300px`:** Kiểm tra lưới sản phẩm 2 cột (`ProductCard` rộng `~165px`), kệ `VoucherWallet`, kệ `Xả lô cận hạn`, cặp thẻ `HomePromoSpotlightDuo`, lưới Danh mục, Thương hiệu, Footer và **sự va chạm ở đáy màn hình giữa `Bottom Navigation` + nút nổi `Trợ lý AI` (`ConciergeWidget`) + `SmartPromoNudge`**.
3. **Menu Danh mục Trượt Ngang (`Mobile Menu Drawer`) & Khung Chat `Trợ lý AI` (`ConciergeWidget` khi bấm mở trên điện thoại) & `MiniCartDrawer`:** Kiểm tra độ thoáng, chiều cao bàn phím ảo/khung nhập, nút đóng `×`.
4. **Danh sách sản phẩm (`/products` & `/products?category=...`):** Bộ lọc danh mục/sắp xếp/khoảng giá trên mobile có chiếm hết màn hình không, lưới 2 cột sản phẩm có đều nhau không.
5. **Chi tiết sản phẩm (`/products/[slug]`):** Ảnh sản phẩm, bảng giá/quy cách, tồn kho từng cơ sở, kệ gợi ý mua kèm ("Thường mua cùng"), đánh giá khách hàng và thanh nút `Thêm vào giỏ / Mua ngay` ở đáy màn hình.
6. **Kho Voucher (`/vouchers`):** Cuống vé 3D + thông tin mã + đồng hồ đếm ngược + nút `Lưu` / `Mã đã hết` trên bề ngang `360px` có bị chèn ép hay gãy chữ không.
7. **Bộ Combo (`/combos`):** Thẻ combo nhiều món tích chọn + giá giảm % + nút `Thêm trọn bộ` trên điện thoại.
8. **Khuyến mãi & Xả cận hạn (`/sale`)** và **Chi nhánh & Bản đồ (`/stores`)**.
9. **Giỏ hàng (`/cart`):** Ô tích chọn từng sản phẩm, bộ tăng giảm số lượng `- 1 +`, gợi ý mua kèm thêm nhanh, chọn mã Voucher và thanh tổng tiền cố định đáy màn hình (`Sticky Checkout Bar`).
10. **Thanh toán (`/checkout`):** Chọn Nhận tại quầy / Giao tận nơi, sổ địa chỉ & bản đồ, khung giờ nhận, chọn phương thức thanh toán QR/VNPay, tóm tắt tiền và nút Đặt hàng.
11. **Danh sách Đơn hàng (`/orders`) & Chi tiết Đơn hàng (`/orders/[orderId]`):** Đặc biệt soi kỹ **Thanh tiến độ vận chuyển ngang 5 chặng chuẩn Shopee**, nút lớn `✓ Đã nhận được hàng`, khung QR chuyển khoản và **Phiếu nhận xét & đánh giá chất lượng dịch vụ** trên màn `360px–375px`!
12. **Hỗ trợ khách hàng (`/support`):** Kiểm tra bố cục danh sách yêu cầu + form tạo yêu cầu đính kèm ảnh + khung chat trên điện thoại (có bị xếp chồng dài lê thê bắt cuộn xuống tận đáy mới thấy khung chat không!).
13. **Tài khoản hội viên (`/account`), Yêu thích (`/wishlist`), Đăng nhập (`/login`) & Đăng ký (`/register`).**

### Nhóm B — ADMIN SHOP (`/website-admin` trên khung điện thoại `375×812`)
Đăng nhập tài khoản `admin`, chụp và kiểm tra thanh chọn phân hệ trên mobile cùng các phân hệ quan trọng nhất:
1. `Tổng quan trang bán hàng` (`overview`)
2. `Đơn hàng & Giao nhận` (`orders` — thanh 3 bước `1. Xác nhận đóng gói` → `2. Đã đóng gói` → `3. Đang giao hàng` trên điện thoại cho nhân viên kho cầm điện thoại bấm đóng gói!)
3. `Phát hành Voucher` (`vouchers` + Modal tạo Voucher mới trên màn hình điện thoại!)
4. `Sản phẩm & Danh mục` (`products`), `Khuyến mãi` (`promotions`), `Thanh toán & Đối soát` (`payments`)
5. `Đánh giá & CSKH` (`cskh` — danh sách hộp thư, khung chat xem ảnh Lightbox và **Thẻ Hồ sơ Số điện thoại khách hàng** gọi trực tiếp 1 chạm trên điện thoại của Admin!).

### Nhóm C — RETAIL PLATFORM (`apps/web` trên khung điện thoại `375×812`)
Đăng nhập tài khoản `admin` (và kiểm tra góc nhìn `manager`), chụp và soi:
1. **Header Mobile + Drawer Menu Trái + Popover Chuông Thông Báo (`NotificationBellMenu`)**.
2. **Tổng quan (`/dashboard`):** Dải nút chọn Kỳ (`Hôm nay`, `7 ngày`, `30 ngày`...) + Dải chọn Chi nhánh (`Toàn chuỗi`, `Phố Xốm`...) có bị vỡ thành 4–5 dòng dày đặc không; 4 thẻ KPI và 2 biểu đồ Recharts hiển thị trên mobile ra sao.
3. **Hỗ trợ quyết định (`/decisions`):** Các thẻ đề xuất hành động cho chủ doanh nghiệp xem nhanh trên điện thoại.
4. **Đơn hàng trực tuyến (`/orders`):** Giao diện nhân viên chi nhánh xử lý đơn trên điện thoại.
5. **Sản phẩm & Tồn kho (`/products`), Nhập hàng & Chi phí (`/purchasing`), Đơn bán & Nhập liệu (`/sales`).**
6. **Phân tích doanh thu (`/analytics`), Dự báo nhu cầu (`/forecasting`), Cố vấn kinh doanh (`/advisor`), Báo cáo & Xuất tệp (`/reports`).**
7. **Trao đổi nội bộ & Chính sách (`/messages`), Trợ lý AI (`/assistant`), Chi nhánh (`/organization`), Tài khoản (`/settings`).**

---

## 2. ĐO ĐẠC TỰ ĐỘNG KẾT HỢP PHÂN TÍCH THỊ GIÁC CHO TỪNG MÀN HÌNH

Trong script Playwright tạm tại `tmp/mobile-viewport-audit/run-audit.mjs`, trên mỗi trang hãy tự động thu thập thêm các chỉ số khách quan để đối chứng với ảnh chụp:
- `horizontalOverflowPx = document.documentElement.scrollWidth - window.innerWidth` (bất kỳ giá trị `> 0` nào đều là lỗi tràn ngang nghiêm trọng!).
- Chiều cao thực tế của khối `header` cố định (`stickyHeaderHeightPx` & tỷ lệ `%` so với màn hình `812px`).
- Danh sách các phần tử chữ bị cắt cụt bất thường hoặc bị ép dọc từng ký tự (`width < 28px` mà `height > 60px` trong `<td>`/`<th>`/badge).
- Các nút bấm tương tác có diện tích chạm quá bé (`width < 36px` hoặc `height < 36px`) hoặc 2 phần tử `position: fixed` ở đáy màn hình có `getBoundingClientRect()` đè chồng lên nhau (`fixedCollision`).

---

## 3. ĐẦU RA BẮT BUỘC CỦA CHẶNG 1 (`docs/orchestration/reports/MOBILE_WEB_UX_AUDIT_AND_PROPOSALS.md`) & DỌN SẠCH ẢNH

1. Viết báo cáo đề xuất cực kỳ chi tiết, mạch lạc, dễ đọc bằng tiếng Việt tại:
   **`docs/orchestration/reports/MOBILE_WEB_UX_AUDIT_AND_PROPOSALS.md`**
   Cấu trúc báo cáo gồm:
   - **Phần 1 — Tổng hợp các "Căn Bệnh Hệ Thống" trên Mobile & Triết lý Thiết kế Mobile-First (Không chạm/làm hỏng giao diện Desktop `md:`/`lg:`):**
     - Thiết kế lại Header Mobile thông minh tự thu gọn khi cuộn + Thanh lối tắt nhanh (`Khuyến mãi · Kho Voucher · Combo · Đơn hàng`).
     - Chuẩn hóa Thẻ sản phẩm 2 cột kiểu Native App (gọn chiều cao, nút mua & giỏ hàng trên 1 hàng tinh tế).
     - Giải phóng hoàn toàn vùng đáy màn hình (điều phối hài hòa `Bottom Nav`, `Sticky CTA Bar`, `Trợ lý AI` thu gọn thông minh không đè sản phẩm).
     - Chuyển các màn hình 2–3 cột (`/support`, `CSKH Admin`, `/messages`) sang mô hình **Chuyển cảnh Master → Detail Toàn Màn Hình Có Nút `← Quay lại`** trên Mobile giống Zalo/Shopee.
     - Chuyển các bảng nhiều cột trên Retail & Admin Shop sang **Thẻ Tóm Tắt Chỉ Số Chính (`Mobile Executive Cards`)** trên màn `< 768px` (giữ nguyên bảng đầy đủ trên Desktop).
   - **Phần 2 — Bảng Chẩn Đoán & Hướng Giải Quyết Chi Tiết Từng Màn Hình 1 (Shop → Admin Shop → Retail):**
     - Với **từng màn hình đã chụp**, ghi rõ:
       - `Hiện trạng trên điện thoại (quan sát từ ảnh chụp thực tế)`: Nêu đích danh chỗ xấu, chỗ chật, chỗ đè nhau, kích thước đo được.
       - `Giải pháp thiết kế tối ưu đề xuất (kèm file component cần sửa ở Chặng 2)`: Mô tả cụ thể bố cục mới đẹp, thoáng, sang và chuẩn thao tác 1 ngón cái như thế nào.
   - **Phần 3 — Danh sách Checklist Phê Duyệt Cho Chặng 2** để người dùng dễ dàng xem và bổ sung thêm ý muốn riêng.
2. **BƯỚC CUỐI CÙNG BẮT BUỘC — XÓA SẠCH 100% ẢNH ĐÃ CHỤP:**
   - Xóa toàn bộ thư mục `tmp/mobile-viewport-audit/` (bao gồm mọi ảnh `.png`/`.jpg` và script chụp tạm).
   - Chạy lệnh kiểm tra xác nhận không còn bất kỳ file ảnh chụp màn hình nào sót lại trong workspace, sau đó báo cáo tóm tắt những phát hiện đắt giá nhất cho người dùng để sẵn sàng bước sang **Chặng 2**!
</audit_execution_plan>
