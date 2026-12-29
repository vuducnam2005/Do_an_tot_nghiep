# SIÊU PROMPT TỔNG HỢP (ALL-IN-ONE MASTER PROMPT)
## HỆ THỐNG BẢNG TỰ ĐỘNG CĂN CHỈNH ĐA KHUNG HÌNH · ĐÍNH KÈM TÀI LIỆU TRƯỚC & SAU CUỘC HỌP · PHÁT HÀNH, LƯU & THANH TOÁN VOUCHER GIỚI HẠN SỐ LƯỢNG & THỜI GIAN

> **Mã gói hợp nhất:** `ALL-IN-ONE-TABLES-MEETING-DOCS-AND-VOUCHER-MASTER`
> **Quy tắc bất khả xâm phạm về hạ tầng:**
> - **TUYỆT ĐỐI KHÔNG** tắt, restart hoặc can thiệp tiến trình `9router` tại `http://localhost:20128/` trên máy local và `tp-9router` trên máy chủ `server-pc`.
> - **TUYỆT ĐỐI KHÔNG** tự ý `git push` / `git push --force`, không xóa/ghi đè thay đổi hiện có của người dùng trước khi kiểm tra `git status` / `git diff`.
> - Mọi migration cơ sở dữ liệu bắt buộc là **additive & idempotent** (không làm mất dữ liệu hiện hữu; nếu chạy trên máy chủ phải sao lưu PostgreSQL trước khi `alembic upgrade head`).
> - Giao diện hướng tới người dùng cuối 100% **tiếng Việt đúng chính tả**, đạt chuẩn thẩm mỹ **Enterprise SaaS & Modern Supermarket Storefront**, tuyệt đối không hiển thị bất kỳ nhãn cấm nào (`demo`, `giả lập`, `dữ liệu mẫu`, `synthetic`, `mock`, `SKU`, `AI generated`).
>
> **Cơ chế Nhận diện & Thực thi Thông minh Đa Phân hệ:**
> Trước khi sửa mã nguồn, hãy quét cấu trúc workspace hiện tại để thực thi đầy đủ mọi hạng mục tương ứng có trong repo:
> - **Hạng mục I (Áp dụng cho MỌI workspace — cả Văn phòng số lẫn Retail Decision AI & Storefront):** Tổng rà soát 100% các bảng dữ liệu (`<table>`, DataGrid, Lịch tuần, Bảng quản trị) để tự động căn chỉnh hoàn hảo trên mọi khung hình (`0` gãy chữ tiếng Việt giữa âm tiết, `0` vỡ badge, `0` chữ đè nhau).
> - **Hạng mục II (Thực thi đầy đủ khi workspace có phân hệ Văn phòng số / Đặt lịch họp và công tác):** Đính kèm tài liệu **Trước cuộc họp** (khi tạo/sửa lịch họp) và **Biên bản & Tài liệu Sau cuộc họp** (sau khi họp xong) theo chuẩn thẩm mỹ Enterprise.
> - **Hạng mục III (Thực thi đầy đủ khi workspace có phân hệ Admin Shop `apps/web` & Giao diện Shop `apps/storefront` + FastAPI `services/api`):** Hệ thống **Admin Shop phát hành Voucher giới hạn số lượng & khoảng thời gian hiệu lực chính xác**, tích hợp **Bộ 6 Icon Voucher 3D thiết kế sẵn**, ngoài Shop hiển thị nút **`Lưu` / `Đã lưu` / `Mã đã hết`**, **tự động biến mất khi hết thời gian**, **ẩn tuyệt đối số lượng mã còn lại đối với người mua**, và **áp dụng trừ tiền thực chất 100% khi mua hàng & thanh toán**.

---

# HẠNG MỤC I — TỔNG RÀ SOÁT & THIẾT KẾ LẠI 100% BẢNG BIỂU TỰ ĐỘNG CĂN CHỈNH ĐA KHUNG HÌNH (ZERO BROKEN TEXT / ZERO OVERLAP)

## 1.1. Các lỗi thực tế bắt buộc xử lý triệt để trên toàn bộ bảng
1. **Chấm dứt hoàn toàn lỗi gãy âm tiết tiếng Việt & vỡ huy hiệu (Broken Badge / Mid-Syllable Wrap):**
   - Khắc phục triệt để tình trạng cột hẹp ép huy hiệu trạng thái `[▶ Đang họp]` bị cắt thành 3 dòng rời rạc **`Đan` / `g` / `họp`** hoặc huy hiệu phạm vi `[Trong công ty]` bị ép thành **`Trong` / `công` / `ty`**, cũng như các badge trạng thái đơn hàng / voucher / tồn kho ở trang quản trị bị bẻ dòng.
   - **CẤM TUYỆT ĐỐI** sử dụng `word-break: break-all` hoặc `overflow-wrap: anywhere` trên văn bản tiếng Việt, tiêu đề cột (`<th>`), huy hiệu (`Badge`/`StatusPill`), tên người, mã đơn/mã voucher và khung giờ.
   - Áp dụng quy chuẩn ngắt dòng tiếng Việt bắt buộc:
     ```css
     word-break: normal;
     overflow-wrap: break-word;
     hyphens: none;
     ```
   - **100% Huy hiệu (`Badge`, `StatusPill`, `ScopePill`), khung giờ (`09:00 – 13:00`), ngày tháng (`28/12/2026`), tiền tệ (`150.000 ₫`) và cụm nút thao tác** bắt buộc có:
     ```css
     display: inline-flex;
     align-items: center;
     white-space: nowrap;
     flex-shrink: 0;
     font-variant-numeric: tabular-nums;
     ```
2. **Thiết kế lại Tiêu đề bảng (`<thead>`) & Hệ thống Phân bổ Độ rộng 3 Nhóm Cột (`3-Tier Auto-Fit Column Engine`):**
   - Tiêu đề cột (`<th>`) ưu tiên **1 dòng gọn sắc nét (`white-space: nowrap`)**, dùng nhãn súc tích, căn lề đồng nhất tuyệt đối giữa `<th>` và `<td>` (chữ căn trái, trạng thái/buổi căn giữa hoặc trái đồng bộ, con số/tiền tệ căn phải `tabular-nums`).
   - Phân chia mọi bảng thành **3 nhóm cột thông minh**:
     - **Nhóm A — Cột Ôm Khít Tự Động (`Auto-Hug Compact`, `width: 1%; white-space: nowrap`):** Dành cho `Buổi`, `Thời gian`, `Phạm vi`, `Trạng thái`, `Loại giảm`, `Thao tác`. Cột tự động giãn vừa khít chiều rộng thực của huy hiệu/nút + `padding`, không thừa khoảng trống và **không bao giờ ép vỡ badge**.
     - **Nhóm B — Cột Định danh Cấu trúc (`Structured Identity`, `min-width: 110px–165px`):** Dành cho `Thứ / Ngày` (dòng 1 **Thứ hai** đậm, dòng 2 `28/12/2026` nhạt `tabular-nums`), `Chủ trì`, `Địa điểm`, `Mã chiến dịch`.
     - **Nhóm C — Cột Nội dung Đàn Hồi (`Fluid Elastic`, `min-width: 220px`):** Dành cho `Nội dung họp & Công tác`, `Thành phần tham dự`, `Tên chương trình / Điều kiện`. Với danh sách nhiều đơn vị/phòng ban dài, hiển thị dạng **Chip đơn vị gọn gàng** (3–4 chip đầu + pill `+N đơn vị` mở Popover xem đầy đủ) hoặc `line-clamp-2` có tooltip thay vì đổ đoạn chữ thô đẩy ép các cột cạnh bên.
3. **Chiến lược Tự động Thích ứng Đa Khung hình (`@container` + Responsive Breakpoints):**
   - Bọc mọi vùng bảng trong CSS Container Query (`@container`) để bảng tự thích ứng chính xác ngay cả khi người dùng **đóng hoặc mở thanh Sidebar trái**:
     - **Khung rộng (`>= 1440px`):** Hiển thị đầy đủ các cột `Auto-Hug` + `Fluid`, không cuộn ngang, không rớt dòng tiêu đề.
     - **Laptop chuẩn & nhỏ (`1024px – 1439px`):** Tự động gộp thông minh các thuộc tính phụ vào ô nội dung chính (ví dụ gắn pill `Phạm vi: Trong công ty` cạnh dòng tiêu đề cuộc họp; thu gọn cột `Chuẩn bị / Ghi chú` khi trống `—`). Với bảng nhiều cột số liệu bắt buộc giữ nguyên, bật `overflow-x: auto` mượt kèm **Sticky cột đầu & cột cuối (`Trạng thái` / `Thao tác`)** và hiệu ứng `scroll-shadow` tinh tế.
     - **Tablet (`768px – 1023px`):** Chuyển lịch tuần sang **Compact Day-Group Table** theo từng Thứ/Ngày; các bảng danh sách giữ 4–5 cột chính + nút mở Drawer chi tiết.
     - **Mobile (`< 768px`):** Tự động chuyển hoàn toàn sang **Agenda Card / Stacked Data Card** thoáng đẹp (khung giờ + badge `Đang họp` trên đỉnh thẻ, tiêu đề đậm, lưới Chủ trì / Địa điểm / Thành phần gọn gàng). Tuyệt đối không ép bảng 8–10 cột lên màn hình dọc điện thoại.
   - Với **Bảng Lịch họp và Công tác tuần**: thu gọn thanh mảnh các dòng `Không có lịch` để giảm nhiễu thị giác, làm nổi bật ngày **Hôm nay** bằng viền nhấn trái màu thương hiệu (`border-l-[3px]`).

---

# HẠNG MỤC II — ĐÍNH KÈM TÀI LIỆU TRƯỚC CUỘC HỌP & BIÊN BẢN / TÀI LIỆU SAU CUỘC HỌP (CHUẨN THẨM MỸ ENTERPRISE)

*(Thực thi đầy đủ trên phân hệ Văn phòng số → Đặt lịch họp và công tác)*

## 2.1. Vòng đời Tài liệu Cuộc họp 2 Giai đoạn Tách biệt Rõ ràng
1. **Giai đoạn 1 — Tài liệu Chuẩn bị Trước Cuộc họp (`stage = 'PRE_MEETING'`):**
   - Tích hợp ngay trong Modal/Drawer **Tạo cuộc họp mới** và **Chỉnh sửa cuộc họp**:
     - Vùng **Kéo-Thả Tệp Thông Minh (Drag & Drop Upload Zone)** bo góc `rounded-xl`, viền nét đứt tinh tế, chọn/thả nhiều tệp cùng lúc (`PDF`, `DOC/DOCX`, `XLS/XLSX`, `PPT/PPTX`, `PNG/JPG/WEBP`, `ZIP` — tối đa `25MB`/tệp).
     - Danh sách tệp hiển thị dạng thẻ ngang cao `50px` gồm: **Icon màu đặc trưng theo loại file** (`PDF` đỏ san hô, `Word` xanh lam, `Excel` xanh lá, `PPT` cam hổ phách, `Ảnh` indigo), tên tệp `truncate`, pill gắn nhãn nhanh (`Chương trình họp` | `Tài liệu báo cáo` | `Tờ trình` | `Tham khảo`), dung lượng `tabular-nums`, thanh tiến trình mượt và nút xóa tệp.
     - Nếu tải tệp khi đang tạo lịch mới, gắn tệp vào cuộc họp trong cùng 1 transaction lưu lịch để không sinh file mồ côi khi hủy form.
2. **Giai đoạn 2 — Biên bản & Tài liệu Sau Cuộc họp (`stage = 'POST_MEETING'`):**
   - Mở khu vực chuyên biệt **`Kết luận & Tài liệu sau cuộc họp`** (tông nhấn Xanh Ngọc / Navy trang trọng, tách biệt hoàn toàn với tài liệu dự thảo trước họp) khi cuộc họp ở trạng thái `Đang họp` hoặc `Đã kết thúc`, dành cho Chủ trì / Người tạo lịch / Thư ký / Quản trị viên:
     - Ô nhập **`Tóm tắt kết luận / Chỉ đạo sau họp`** (`post_meeting_summary`, 3–4 dòng súc tích).
     - Vùng tải tệp sau họp với nhãn nhanh: `Biên bản cuộc họp` | `Thông báo kết luận` | `Tài liệu chính thức` | `Phân công thực hiện`.
     - Ghi nhận minh bạch dưới mỗi tệp: `Người đăng tải · Ngày giờ cập nhật`.

## 2.2. Hiển thị Siêu Thẩm mỹ trên Bảng Lịch Tuần & Slide-over Drawer
- **Tuyệt đối không in tên file dài trực tiếp vào ô bảng làm vỡ cột!** Thay bằng các Pill đính kèm tinh gọn (`inline-flex items-center whitespace-nowrap`) ngay dưới tiêu đề cuộc họp hoặc cột `Chuẩn bị / Tài liệu`:
  - `[📎 2 tài liệu chuẩn bị]` (nền xanh lam nhạt `#EFF6FF`, chữ `#1D4ED8`)
  - `[📋 1 biên bản sau họp]` (nền xanh ngọc `#ECFDF5`, chữ `#047857`)
- Bấm vào pill mở ngay **Slide-over Drawer Chi tiết Cuộc họp & Tài liệu** hiển thị **Timeline 2 mốc trực quan** (*Trước cuộc họp* vs *Sau cuộc họp*), hỗ trợ **Xem trước trực tiếp PDF & Ảnh ngay trên trình duyệt** và **Tải xuống 1 chạm** (từng tệp hoặc tải trọn bộ).
- **Bảo mật bắt buộc:** Kiểm tra đuôi file + MIME + **Magic Bytes** (chặn tuyệt đối `.exe`, `.bat`, `.ps1`, `.sh`, `.html`, `.svg` chứa script, `.js`, `.php`), lưu file bằng khóa UUID chống Path Traversal, không phơi static URL công khai, kiểm tra quyền xem cuộc họp (RBAC) trên mọi request xem/tải tệp và ghi Audit Log khi thêm/xóa tài liệu.

---

# HẠNG MỤC III — HỆ THỐNG ADMIN SHOP PHÁT HÀNH VOUCHER GIỚI HẠN SỐ LƯỢNG & THỜI GIAN + NÚT LƯU / MÃ ĐÃ HẾT / TỰ BIẾN MẤT + BỘ 6 ICON 3D CAO CẤP & THANH TOÁN THỰC CHẤT

*(Thực thi đầy đủ trên `services/api`, `apps/web` Quản trị Website và `apps/storefront` Giao diện Shop)*

## 3.1. Bộ 6 Icon Voucher 3D Thiết kế sẵn đã có trên ổ đĩa (Sẵn sàng sử dụng ngay!)
Trong workspace đã được tạo sẵn **6 ảnh icon voucher 3D studio chất lượng cao (`320×320` WebP, nền sáng tinh tế, không chữ rác)** đồng bộ tại cả 2 thư mục:
- `apps/storefront/public/images/voucher-icons/`
- `apps/web/public/images/voucher-icons/`

Danh mục 6 `icon_key` chuẩn để Admin Shop chọn ngay bằng 1 cú chạm (kèm hỗ trợ tải ảnh icon riêng nếu Admin muốn):
1. `emerald-percent` → `/images/voucher-icons/emerald-percent.webp` *(Vé xanh lục bảo đính ký hiệu `%` vàng kim — Giảm theo phần trăm)*
2. `gold-cash` → `/images/voucher-icons/gold-cash.webp` *(Thẻ quà tặng nơ lụa & đồng xu sao vàng — Giảm tiền mặt trực tiếp)*
3. `flash-lightning` → `/images/voucher-icons/flash-lightning.webp` *(Vé cam hổ phách tia sét phát sáng — Flash Voucher khung giờ vàng)*
4. `fresh-basket` → `/images/voucher-icons/fresh-basket.webp` *(Giỏ siêu thị thực phẩm tươi đính thẻ vàng — Ưu đãi đơn hàng bách hóa/thực phẩm)*
5. `vip-crown` → `/images/voucher-icons/vip-crown.webp` *(Huy hiệu ngọc lục bảo vương miện vàng — Đặc quyền khách hàng thân thiết)*
6. `freeship-truck` → `/images/voucher-icons/freeship-truck.webp` *(Xe giao hàng nhanh xanh-trắng gắn vé vàng — Ưu đãi đơn giao tận nơi)*

## 3.2. Kiến trúc Cơ sở Dữ liệu & Migration An toàn (`services/api/migrations/versions/`)
Kiểm tra `alembic heads` hiện tại (ví dụ `20270117_0075`) và tạo **1 migration Alembic additive & idempotent duy nhất** mở rộng hệ thống `MarketingCampaign` / `MarketingCoupon` hiện có mà không phá vỡ bất kỳ chức năng khuyến mãi nào đang chạy:

1. **Mở rộng bảng `marketing_coupons`:**
   - `starts_at`: `DateTime(timezone=True)` (`nullable=True`, backfill từ đầu ngày `start_date 00:00:00+07:00` của campaign liên kết cho dữ liệu cũ; bắt buộc `NOT NULL` về logic khi phát hành mới từ Admin Shop).
   - `ends_at`: `DateTime(timezone=True)` (`nullable=True`, backfill từ cuối ngày `end_date 23:59:59+07:00` của campaign liên kết; đảm bảo `ends_at > starts_at`).
   - `total_claim_limit`: `Integer` (`nullable=True`, `CHECK (total_claim_limit IS NULL OR total_claim_limit >= 1)` — tổng số lượng mã phát hành giới hạn do Admin Shop đặt).
   - `claimed_count`: `Integer` (`NOT NULL`, `server_default='0'`, `CHECK (claimed_count >= 0)` — tổng số mã khách đã bấm `Lưu` giữ suất).
   - `icon_key`: `String(64)` (`NOT NULL`, `server_default="'emerald-percent'"` — nhận 1 trong 6 key thiết kế sẵn ở mục 3.1 hoặc `'custom'`).
   - `custom_icon_url`: `String(500)` (`nullable=True` — đường dẫn media nội bộ hợp lệ nếu Admin tải ảnh icon riêng).
   - `is_public_listed`: `Boolean` (`NOT NULL`, `server_default='true'` — hiển thị công khai trên kệ Voucher ngoài Shop để khách bấm `Lưu`).

2. **Tạo bảng mới `storefront_customer_vouchers` (Ví Voucher Đã Lưu của từng Khách hàng):**
   - `id`: `BigInteger` PK autoincrement.
   - `public_id`: `String(36)` unique `NOT NULL`.
   - `source_namespace`: `String(64)` `NOT NULL`.
   - `customer_account_id`: `BigInteger` `ForeignKey("commerce_customer_accounts.id", ondelete="CASCADE")`, `NOT NULL`.
   - `coupon_id`: `BigInteger` `ForeignKey("marketing_coupons.id", ondelete="CASCADE")`, `NOT NULL`.
   - `status`: `String(20)` `NOT NULL`, `server_default="'SAVED'"` (`CHECK (status IN ('SAVED', 'REDEEMED', 'EXPIRED', 'REVOKED'))`).
   - `claimed_at`: `DateTime(timezone=True)` `NOT NULL`.
   - `redeemed_at`: `DateTime(timezone=True)` `nullable=True`.
   - `redeemed_order_id`: `BigInteger` `ForeignKey("commerce_orders.id", ondelete="SET NULL")`, `nullable=True`.
   - `UniqueConstraint("customer_account_id", "coupon_id", name="uq_sf_customer_voucher_once")` (mỗi khách lưu mỗi đợt mã tối đa theo quy định, chống bấm lưu trùng lặp!).
   - Index `(customer_account_id, status)` và `(coupon_id, status)`.

## 3.3. Quyền Phát hành & Quản trị Voucher ở Admin Shop (`apps/web`)
Bổ sung khu vực / tab chuyên biệt **`Phát hành Voucher`** trong **Quản trị Website (`apps/web/src/components/website-admin/`)** (tách bạch rõ với *Chương trình giảm giá trực tiếp trên giá sản phẩm* để Admin vận hành cực kỳ trực quan):

1. **Form Phát hành / Chỉnh sửa Voucher chuẩn Enterprise:**
   - **Bộ chọn Icon Voucher Trực quan (Visual Icon Gallery Picker):** Hiển thị lưới 6 icon 3D thiết kế sẵn (`emerald-percent`, `gold-cash`, `flash-lightning`, `fresh-basket`, `vip-crown`, `freeship-truck`) với khung viền chọn nổi bật + tùy chọn tải lên icon tùy chỉnh (kiểm tra MIME ảnh an toàn `PNG/JPG/WEBP <= 2MB`) + **Khung Xem Trước Thẻ Voucher Thực Tế (Live Ticket Preview)** ngay bên cạnh!
   - **Thông tin & Quy tắc giảm giá:**
     - Mã voucher (`coupon_code`, tự chuẩn hóa in hoa không dấu, ví dụ `UUDAI50K`, hoặc nút sinh mã nhanh).
     - Tiêu đề hiển thị ngắn gọn (ví dụ: `Giảm 35.000 ₫ đơn thực phẩm từ 299K`) & mô tả điều kiện.
     - Hình thức giảm: **Giảm theo %** (`discount_value` 1–100% + **Mức giảm tối đa VND** `max_discount_amount_vnd`) hoặc **Giảm số tiền cố định VND** (`FIXED_AMOUNT_DISCOUNT`).
     - Giá trị đơn hàng tối thiểu (`min_order_subtotal_vnd`).
     - Phạm vi chi nhánh áp dụng (`Toàn chuỗi` hoặc `Chọn chi nhánh cụ thể` tuân thủ phân quyền RBAC của tài khoản Admin/Quản lý chi nhánh).
   - **Giới hạn Số lượng & Khung Thời gian Chính xác:**
     - **Số lượng voucher phát hành (`total_claim_limit`):** Số nguyên dương (ví dụ `20`, `50`, `100` mã). Đồng bộ an toàn với `max_redemptions` để tổng lượt sử dụng không bao giờ vượt số lượng phát hành.
     - **Thời gian bắt đầu (`starts_at`) & Thời gian kết thúc (`ends_at`):** Bộ chọn **Ngày + Giờ:Phút** (`datetime-local` chuẩn múi giờ Việt Nam `UTC+7`), cho phép tạo cả Voucher theo tuần lẫn Flash Voucher khung giờ ngắn (ví dụ `11:00` đến `13:00` trong ngày).
2. **Bảng Quản trị Voucher Tự động Căn chỉnh (tuân thủ Hạng mục I):**
   - Chỉ riêng Admin Shop nhìn thấy đầy đủ các cột số liệu vận hành: **Icon & Mã**, **Mức giảm & Điều kiện**, **Khung thời gian hiệu lực**, **Tiến độ phát hành (`Đã lưu / Tổng phát hành` & `Đã dùng thanh toán`)**, **Trạng thái thực tế** (`Sắp mở`, `Đang phát hành`, `Đã hết mã`, `Đã hết hạn`, `Tạm dừng`) và cụm thao tác nhanh (`Tạm dừng / Mở lại`, `Tăng số lượng / Gia hạn`, `Kết thúc sớm`).
   - API Admin đặt dưới `/api/v1/commerce/admin/vouchers` (`GET`, `POST`, `PATCH /{coupon_id}`, `POST /{coupon_id}/status`, `POST /icon-upload`) và **bắt buộc khai báo đầy đủ trong `apps/web/src/lib/auth/bff.ts`**.

## 3.4. Logic & Giao diện Voucher Ngoài Giao diện Shop (`apps/storefront`) — Đúng Tuyệt Đối Từng Yêu Cầu

### Quy tắc Nghiệp vụ & Bảo mật Dữ liệu Bắt buộc:
1. **NGƯỜI MUA TUYỆT ĐỐI KHÔNG XEM ĐƯỢC SỐ LƯỢNG MÃ CÒN BAO NHIÊU:**
   - Trong `PublicVoucherItem` (`services/api/app/modules/commerce/schemas.py` & `voucher_service.py`), **XÓA HOÀN TOÀN** trường `usage_remaining`, `total_claim_limit`, `claimed_count`, `redeemed_count`, `max_redemptions`.
   - Trên giao diện `apps/storefront/src/components/voucher-wallet.tsx` (và mọi màn hình Shop), **XÓA BỎ HOÀN TOÀN** mọi dòng chữ dạng `"Còn X lượt"` / `"Còn X mã"`.
   - API công khai chỉ trả về các cờ trạng thái boolean/enum an toàn:
     - `icon_url`: đường dẫn icon 3D của voucher (`/images/voucher-icons/<icon_key>.webp` hoặc URL icon tùy chỉnh).
     - `claim_state`: `'CAN_CLAIM'` | `'SAVED'` | `'USED'` | `'EXHAUSTED'`
     - `is_exhausted`: `bool` (`True` khi `total_claim_limit` hoặc `max_redemptions` đã đạt ngưỡng tối đa trong khi vẫn còn thời gian hiệu lực).
     - `starts_at`, `ends_at` (ISO-8601 `timestamptz` chuẩn xác).
2. **XỬ LÝ ĐÚNG 3 TRẠNG THÁI THEO THỜI GIAN & SỐ LƯỢNG:**
   - **Trường hợp A — Đã hết thời gian (`now > ends_at`) hoặc chưa tới giờ mở (`now < starts_at`) hoặc Admin tạm dừng (`status != 'ACTIVE'`):**
     - **Voucher TỰ ĐỘNG BIẾN MẤT HOÀN TOÀN** khỏi kệ voucher ngoài giao diện Shop!
     - Phía Backend (`voucher_service.py`): Lọc chặt theo thời gian thực `starts_at <= current_dt AND ends_at > current_dt` (so sánh `datetime` có múi giờ đến từng giây, không chỉ so sánh `date`!).
     - Phía Frontend (`voucher-wallet.tsx`): Có bộ đếm kiểm tra định kỳ mỗi giây/vài giây (`useEffect` timer theo mốc `ends_at` gần nhất) để **ngay khoảnh khắc đồng hồ vượt qua `ends_at`, thẻ voucher tự động trượt thu gọn và biến mất mượt mà khỏi màn hình mà người mua không cần tải lại trang**!
   - **Trường hợp B — Chưa hết thời gian (`starts_at <= now <= ends_at`) NHƯNG SỐ LƯỢNG MÃ ĐÃ HẾT (`is_exhausted == True` và khách hiện tại chưa lưu mã này):**
     - **KHÔNG ẩn thẻ voucher!** Vẫn giữ thẻ trên kệ trong suốt thời gian còn lại để tạo hiệu ứng khan hiếm thực tế, nhưng chuyển thẻ sang giao diện đã hết mã trang nhã (`opacity-75`, viền xám nhạt, con dấu tinh tế) và nút bấm ở góc phải bị khóa (`disabled`) hiển thị rõ chữ **`Mã đã hết`**!
   - **Trường hợp C — Chưa hết thời gian (`starts_at <= now <= ends_at`) VÀ CÒN MÃ (hoặc khách đã lưu mã này từ trước):**
     - Nếu khách **chưa lưu** (`claim_state === 'CAN_CLAIM'`): Hiển thị nút **`Lưu`** nổi bật màu xanh Emerald (`bg-[#15803D] text-white hover:bg-[#126B32]`), luôn hiển thị ở **mọi nơi** có kệ Voucher (kể cả Trang chủ `https://shop.ducnamdev.site` — khắc phục triệt để lỗi cũ trên Trang chủ không có nút bấm!).
     - Khi người mua bấm **`Lưu`**:
       - Nếu đã đăng nhập tài khoản khách hàng: Gọi `POST /api/v1/storefront/vouchers/{coupon_code}/claim`. Backend khóa dòng `MarketingCoupon` bằng **`SELECT ... FOR UPDATE`**:
         - Kiểm tra lại `status == 'ACTIVE'`, `starts_at <= now <= ends_at`. Nếu vừa hết giờ ngay giây đó → trả `410 VOUCHER_EXPIRED` (Frontend tự ẩn thẻ ngay).
         - Kiểm tra nếu khách đã lưu rồi → trả idempotent trạng thái `SAVED`.
         - Kiểm tra nếu `total_claim_limit is not None and claimed_count >= total_claim_limit` (hoặc `max_redemptions` đã cạn) → trả `409 VOUCHER_EXHAUSTED` (Frontend cập nhật ngay nút của thẻ đó sang **`Mã đã hết`**!).
         - Nếu hợp lệ → tăng `claimed_count += 1` và tạo bản ghi `storefront_customer_vouchers(status='SAVED')` trong cùng 1 transaction nguyên tử! Trên UI chạy hiệu ứng đóng dấu lò xo (`sf-voucher-stamp`) chuyển nút thành **`Đã lưu`** (hoặc **`Dùng ngay`** khi đang ở Giỏ hàng / Thanh toán).
       - Nếu khách **chưa đăng nhập**: Lưu mã muốn nhận vào `sessionStorage` (`pending_voucher_claim`) và điều hướng mượt tới `/login?next=...` kèm thông báo thân thiện *"Đăng nhập để lưu voucher vào ví ưu đãi của bạn"* (ngay sau khi đăng nhập thành công, `StorefrontProvider` tự động gọi claim mã đó vào ví khách hàng!).
     - Nếu khách **đã lưu** (`claim_state === 'SAVED'`):
       - Trên Trang chủ / Trang sản phẩm: Hiển thị huy hiệu/nút **`Đã lưu`** (`✓ Đã lưu`, bấm mở nhanh Giỏ hàng hoặc sao chép/dẫn tới mua sắm).
       - Trên Giỏ hàng (`/cart`), Mini-Cart Drawer và Trang Thanh toán (`/checkout`): Hiển thị nút **`Áp dụng`** / **`Đang áp dụng`** 1 chạm cực mượt!
     - Nếu khách đã sử dụng hết lượt của mình cho mã đó (`claim_state === 'USED'`): Hiển thị nhãn nhẹ **`Đã sử dụng`** (disabled).

### Thiết kế Thẩm mỹ Thẻ Voucher Mới (Luxury Supermarket Ticket UI):
- Cuống trái của thẻ voucher hiển thị **Icon 3D sắc nét (`48×48px` / `56×56px`, `rounded-xl` nền sáng sạch sẽ)** kết hợp mức giảm đậm rõ (`-15K`, `-10%`, `-35K`), đường răng cưa đục lỗ bán nguyệt (`perforated notch`) tinh xảo ngăn cách với phần thân phải.
- Phần thân phải bố cục thoáng, **100% badge và nút bấm `whitespace-nowrap`** (không bao giờ gãy chữ), hiển thị:
  - Dòng tag: `Tiết kiệm tốt nhất` / `Ưu đãi khung giờ vàng` (nếu là Flash Voucher hoặc sắp hết giờ < 6 tiếng thì hiện đồng hồ đếm ngược thời gian còn lại dạng `Kết thúc sau 01:42:18` `tabular-nums`, **chỉ đếm thời gian, tuyệt đối không lộ số lượng mã còn lại!**).
  - Tiêu đề voucher rõ ràng + Tóm tắt điều kiện (`Đơn từ 150.000 ₫ · Tối đa 50.000 ₫ · HSD 28/12 23:59`).
  - Cụm hành động góc phải: Nút **`Lưu`** | **`Đã lưu`** | **`Áp dụng`** | **`Đã áp dụng`** | **`Mã đã hết`** với chiều cao chuẩn touch-target `>= 34px`.

## 3.5. Đảm bảo Voucher Hoạt Động Thực Chất 100% Khi Mua Hàng & Thanh Toán (`/cart` → `/checkout` → Đặt đơn)

1. **Ví Voucher Của Tôi khi Mua hàng (`GET /api/v1/storefront/vouchers` & `GET /api/v1/storefront/account/vouchers`):**
   - Trong Giỏ hàng (`/cart`), Mini-Cart Drawer và bước Thanh toán (`/checkout`), hiển thị nổi bật các **Voucher đã lưu còn hiệu lực** của khách hàng (đồng thời vẫn cho phép bấm **`Lưu & Áp dụng`** luôn tại chỗ nếu trên kệ còn mã công khai chưa lưu!).
   - Tự động tính toán chính xác bằng `Decimal` (`ROUND_HALF_UP`) phía Server và gợi ý mã giảm sâu nhất (`Tiết kiệm tốt nhất`).
2. **Kiểm tra & Khấu trừ Toàn vẹn khi Xem trước (`checkout/preview`) và Đặt đơn (`checkout/orders`):**
   - Cập nhật `_resolve_coupon_discount` trong `services/api/app/modules/commerce/cart_checkout_service.py`:
     - Kiểm tra chính xác thời hạn `starts_at <= now <= ends_at` đến từng giây (`DateTime(timezone=True)`).
     - Kiểm tra chi nhánh được chọn (`location_id`), giá trị đơn tối thiểu (`min_order_subtotal_vnd` tính trên đúng các sản phẩm được tích chọn thanh toán `selected_cart_item_ids`), chính sách cộng dồn (`conflict_policy`) và giới hạn mỗi khách (`per_customer_limit`).
     - Bắt buộc khách hàng sử dụng voucher phát hành giới hạn phải có bản ghi hợp lệ trong `storefront_customer_vouchers` (`status == 'SAVED'`) **hoặc** nếu khách gõ mã tay trực tiếp ở ô nhập mã mà mã vẫn còn suất `claimed_count < total_claim_limit` thì tự động giữ suất + tạo bản ghi claim nguyên tử dưới khóa **`SELECT ... FOR UPDATE`** (nếu đã hết suất `claimed_count >= total_claim_limit` mà khách chưa lưu từ trước → từ chối rõ ràng `"Mã ưu đãi này đã hết số lượng phát hành."`).
   - Khi tạo đơn hàng thành công (`place_order`) và xác nhận thanh toán (`payment_service.py` / `bank_transfer_service.py`):
     - Khóa dòng `MarketingCoupon` + `storefront_customer_vouchers` theo đúng thứ tự sau `StockBalance` (chống deadlock AB-BA!).
     - Chuyển trạng thái ví voucher của khách sang `'REDEEMED'`, gắn `redeemed_order_id = order.id`, `redeemed_at = now`, và cập nhật chính xác `redeemed_count` / `redeemed_orders_count` (đảm bảo không cộng trùng 2 lần giữa bước tạo đơn và webhook thanh toán!).
     - **Hoàn lượt thông minh khi hủy đơn chưa thanh toán:** Nếu đơn hàng ở trạng thái chưa hoàn tất thanh toán bị hủy (`cancel_unpaid_order_in_tx`), tự động khôi phục bản ghi `storefront_customer_vouchers` của khách về lại `'SAVED'` (nếu `now < ends_at`) để khách không bị mất oan voucher đã lưu!
3. **Cập nhật Đầy đủ BFF Route Allowlists (Không để xảy ra lỗi `404 ROUTE_NOT_ALLOWED`):**
   - Trong `apps/storefront/src/lib/bff.ts` (và unit test `apps/storefront/tests/unit/storefront-bff.test.mjs`): Mở đầy đủ các route mới như `account/vouchers` (`GET`), `vouchers/claim-batch` (`POST`), và dynamic route `/^vouchers\/[A-Za-z0-9._:-]{2,64}\/claim$/` (`POST`).
   - Trong `apps/web/src/lib/auth/bff.ts`: Mở đầy đủ `/api/v1/commerce/admin/vouchers` (`GET`, `POST`), `/api/v1/commerce/admin/vouchers/icon-upload` (`POST`) và dynamic routes `PATCH / POST` theo `coupon_id`.

---

# HẠNG MỤC IV — QUY TRÌNH KIỂM THỬ BẮT BUỘC & NGHIỆM THU TRÌNH DUYỆT THẬT

Tuyệt đối không báo hoàn thành nếu chưa chạy thực tế và quan sát PASS toàn bộ các bước kiểm thử sau sau lần sửa cuối cùng:

1. **Kiểm thử Backend (`pytest`):**
   - Viết bộ test đầy đủ kiểm chứng:
     - Admin tạo voucher giới hạn `total_claim_limit = 2`, thời hạn `starts_at .. ends_at` -> 2 khách đầu bấm `Lưu` thành công (`SAVED`), khách thứ 3 bấm `Lưu` nhận `409 VOUCHER_EXHAUSTED`.
     - Khi `claimed_count == 2` và `now < ends_at`: API `GET /api/v1/storefront/vouchers` cho khách thứ 3 vẫn trả về thẻ voucher với `is_exhausted = True`, `claim_state = 'EXHAUSTED'`, và **100% JSON payload KHÔNG chứa** bất kỳ khóa nào lộ số lượng còn lại (`usage_remaining`, `total_claim_limit`, `claimed_count`, `redeemed_count`).
     - Khi `now > ends_at`: API `GET /api/v1/storefront/vouchers` **không còn trả về** voucher đó nữa (tự biến mất 100%).
     - Khách đã lưu hợp lệ đem voucher vào `checkout/preview` và `checkout/orders` -> trừ đúng số tiền VND (`Decimal`), `total_payable_vnd` khớp tuyệt đối, ví voucher chuyển sang `REDEEMED`; nếu hủy đơn chưa thanh toán khi voucher còn hạn -> ví khôi phục về `SAVED`.
     - (Nếu có phân hệ Lịch họp) Test đính kèm tệp `PRE_MEETING` & `POST_MEETING`, chặn tệp giả mạo Magic Bytes và chặn tải trái quyền `HTTP 403`.
2. **Kiểm thử Frontend Static Gates:**
   - Chạy `tsc --noEmit`, `eslint` và `next build` trên toàn bộ ứng dụng bị ảnh hưởng (`apps/storefront`, `apps/web`...) đạt **`0` lỗi**.
3. **Kiểm thử Thực tế trên Trình duyệt bằng Playwright (E2E + Đo Hình học Đa Khung hình):**
   - Kiểm chứng trọn luồng thật trên trình duyệt:
     1. Đăng nhập Admin Shop -> vào **Phát hành Voucher** -> chọn icon từ bộ **6 icon 3D Nano Banana**, đặt số lượng giới hạn (ví dụ `1` hoặc `2` mã) và khoảng thời gian hiệu lực -> phát hành thành công.
     2. Mở Giao diện Shop -> xác nhận thẻ voucher hiển thị đúng icon 3D cực đẹp, có nút **`Lưu`**, hoàn toàn **không lộ số lượng mã còn lại**.
     3. Bấm **`Lưu`** -> hiệu ứng đóng dấu chuyển thành **`Đã lưu`**; mở bằng phiên khách khác khi mã vừa chạm trần số lượng (nhưng chưa hết giờ) -> xác nhận thẻ hiển thị đúng trạng thái khóa **`Mã đã hết`**; xác nhận voucher đã quá `ends_at` tự động biến mất hoàn toàn.
     4. Thêm hàng vào giỏ -> vào Giỏ hàng & Thanh toán -> chọn áp dụng voucher vừa lưu -> tiền giảm trừ chuẩn xác đến từng đồng -> đặt đơn thành công (`0` console error, `0` HTTP `>= 400`, `0` broken image).
   - Chạy script đo hình học DOM trên các màn hình có bảng ở nhiều kích thước khung hình (`1920×1080`, `1440×900`, `1366×768`, `1280×800` mở/đóng Sidebar, `1024×768`, `390×844`) khẳng định: **`0` huy hiệu bị gãy dòng, `0` từ tiếng Việt đứt âm tiết, `0` chữ chồng đè lên nhau, `0` tràn ngang ngoài viewport**.
4. **Triển khai (nếu thực thi trên hệ thống có cấu hình máy chủ `server-pc`):**
   - Sao lưu PostgreSQL trước khi migrate, build & cập nhật các container liên quan dưới đúng Compose project đang chạy trên `server-pc`, giữ nguyên `tp-9router` và các dịch vụ song song, sau đó kiểm tra HTTPS thực tế trên `https://shop.ducnamdev.site` và `https://retail.ducnamdev.site`.

---

# ĐỊNH DẠNG BÁO CÁO KẾT QUẢ BÀN GIAO
Báo cáo ngắn gọn, trung thực theo đúng 6 mục:
1. **Đã làm gì** (tóm tắt kết quả thực tế từng hạng mục).
2. **Những file đã tạo/sửa** (kèm đường dẫn cụ thể).
3. **Những lệnh đã chạy**.
4. **Kết quả kiểm thử** (`pytest`, `typecheck/lint/build`, kết quả E2E & đo hình học bảng trên trình duyệt thật).
5. **Những vấn đề còn tồn tại / Blocker** (nếu có).
6. **Bước tiếp theo được đề xuất**.
