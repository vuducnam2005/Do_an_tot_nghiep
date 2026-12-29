# SIÊU PROMPT — HOÀN THIỆN TOÀN DIỆN HỆ THỐNG HỖ TRỢ KHÁCH HÀNG (CSKH): ĐÍNH KÈM NHIỀU ẢNH/TỆP TRỰC QUAN · GIAO DIỆN LUXURY STOREFRONT · ĐỒNG BỘ PHẢN HỒI REAL-TIME & HỒ SƠ SỐ ĐIỆN THOẠI / LIÊN LẠC KHÁCH HÀNG BÊN ADMIN

<context>
Bạn là Principal E-Commerce Customer Experience & Security-First Full-Stack Engineer (Python FastAPI + SQLAlchemy 2.0/Alembic + PostgreSQL + Pillow + Next.js App Router + TypeScript strict + Tailwind CSS) thực hiện nâng cấp toàn diện phân hệ **Hỗ trợ khách hàng (`CSKH`)** trên cả hai đầu của hệ thống **Retail Decision AI** (`D:\luufilecode\DoAnTotNghiep`):
1. **Giao diện Người mua (`apps/storefront/src/app/support/page.tsx` — `https://shop.ducnamdev.site/support`)**
2. **Giao diện Quản trị CSKH & Chuông thông báo Điều hành (`apps/web/src/components/website-admin/cskh-reviews-panel.tsx`, `website-admin-workspace.tsx`, `notification-center-provider.tsx`, `notification-bell-menu.tsx` — `https://retail.ducnamdev.site/website-admin?section=cskh`)**
3. **Backend API, Database & Bảo mật tệp đính kèm (`services/api/app/modules/cskh/*`)**

### Bối cảnh & Các điểm yếu thực tế cần khắc phục triệt để từ mã nguồn hiện tại
Qua khảo sát trực tiếp `apps/storefront/src/app/support/page.tsx`, `apps/web/src/components/website-admin/cskh-reviews-panel.tsx` và `services/api/app/modules/cskh/*`:
1. **Giao diện `/support` ngoài Storefront hiện quá sơ sài, trống trải và thiếu tính năng cốt lõi:**
   - Form `Tạo yêu cầu mới` chỉ có 2 ô input trắng trơn, dùng nhãn kỹ thuật khô khan `"Hàng chờ hỗ trợ chung"`, **KHÔNG hề có nút đính kèm ảnh/tệp khi tạo yêu cầu mới** (do endpoint upload hiện bắt buộc phải có `conversation_id` của hội thoại đã tạo rồi!), không cho chọn nhanh chủ đề, không cho chọn đơn hàng cần hỗ trợ và không có ô xác nhận Số điện thoại liên hệ.
   - Hai khung bên dưới khi chưa chọn yêu cầu chỉ là 2 hộp trắng trơn chữ xám nhạt, thiếu thẩm mỹ.
   - Ngay cả trong hội thoại đã mở, ảnh đính kèm của khách và nhân viên chỉ hiển thị dạng dòng chữ gạch chân (`<a>ten-file.jpg</a>`), **không hiển thị ảnh thu nhỏ (`thumbnail`) trực tiếp trong bong bóng chat**, không có Lightbox phóng to xem ảnh rõ nét, không có dải xem trước ảnh trước khi bấm `Gửi`, không hỗ trợ kéo-thả hay dán ảnh `Ctrl+V`.
2. **Phía Admin chưa biết được Số điện thoại & Thông tin liên lạc của khách hàng để chủ động gọi/liên hệ:**
   - Trong `services/api/app/modules/cskh/schemas.py` & `service.py`, API Staff hiện **chỉ trả về mỗi `customer_display_name`**, hoàn toàn **không trả về Số điện thoại tài khoản, Số điện thoại khách để lại trên phiếu hỗ trợ, SĐT người nhận đơn hàng, Email hay Địa chỉ/Lịch sử mua hàng của khách**.
   - Trên `cskh-reviews-panel.tsx`, phần chuyển chi nhánh đang bắt Admin tự gõ tay `"Mã chi nhánh mới"` vào ô text thô sơ thay vì chọn từ danh sách chi nhánh thật; đồng thời cũng chưa có nút đổi nhanh trạng thái xử lý (`Đang xử lý` / `Chờ khách` / `Đã giải quyết`).
   - Khi khách gửi phản hồi mới, người dùng Admin đang ở các màn hình điều hành khác của `apps/web` (`/dashboard`, `/orders`, `/decisions`) chưa thấy thông báo CSKH nổi ngay trong Chuông thông báo thời gian thực.
</context>

<strict_rules>
1. **Tuân thủ tuyệt đối quy tắc hạ tầng & vận hành (`AGENTS.md`):**
   - **TUYỆT ĐỐI KHÔNG** tắt, restart hoặc can thiệp vào tiến trình `9router` tại `http://localhost:20128/` (local) và `tp-9router` cũng như các container `tp-*` trên `server-pc`.
   - **TUYỆT ĐỐI KHÔNG** chạy `git push` hoặc `git push --force`. Trước khi chạy `alembic upgrade head` trên `server-pc`, bắt buộc sao lưu PostgreSQL.
   - Toàn bộ giao diện tiếng Việt chuẩn xác, lịch sự, chuyên nghiệp; tuyệt đối không có nhãn cấm (`demo`, `giả lập`, `dữ liệu mẫu`, `synthetic`, `mock`, `SKU`, `AI generated`) và không dùng từ kỹ thuật nội bộ như `"Hàng chờ hỗ trợ chung"` hướng ra người mua.
2. **Bảo mật dữ liệu khách hàng & tệp đính kèm từ gốc (`Security-First — AGENTS.md Rule 8.7 & 8.9`):**
   - Tách biệt hoàn toàn danh tính khách hàng (`CustomerPrincipal` / cookie `storefront_customer_session`) với nhân viên nội bộ (`AuthUserPublic` / cookie `retail_decision_session`).
   - Mọi tệp tải lên bắt buộc kiểm tra magic bytes, dung lượng tối đa `5 MB/tệp` (tối đa `5 tệp/tin nhắn`), chỉ cho phép `JPG`, `PNG`, `WebP`, `PDF`; chặn tuyệt đối `SVG`, `HTML`, `XML`, script, file thực thi; ảnh bắt buộc strip EXIF qua Pillow và sinh thumbnail WebP an toàn dưới `settings.cskh_storage_dir`.
   - Tệp nháp `STAGED` chưa gắn hội thoại chỉ cho phép chính chủ tài khoản đã tải lên xem thumbnail, gắn vào phiếu hỗ trợ của mình hoặc xóa bỏ.
   - Hồ sơ liên lạc chi tiết của khách hàng (`Số điện thoại`, `Email`, `Địa chỉ`, `Lịch sử đơn`) **CHỈ trả về trên các endpoint dành cho Staff (`/api/v1/cskh/staff/*`)** sau khi đã qua `_assert_staff_conversation_access` (kiểm tra đúng quyền `cskh:use` và phạm vi chi nhánh / `cskh:manage_all`).
   - Giữ vững cách ly ở tầng SQL đối với `STAFF_INTERNAL_NOTE`: khách hàng không bao giờ đọc hay tải được ghi chú và tệp đính kèm nội bộ của nhân viên.
</strict_rules>

---

<architectural_blueprint>

## 1. NÂNG CẤP DATABASE & BACKEND CSKH: ĐÍNH KÈM ẢNH NGAY KHI TẠO PHIẾU + HỒ SƠ LIÊN LẠC ĐẦY ĐỦ CHO ADMIN (`services/api/app/modules/cskh/*`)

### 1.1. Alembic Migration Mở Rộng Bảng `cskh_conversations` & `cskh_attachments`
Kiểm tra revision head hiện tại bằng `alembic heads` trong `services/api/alembic/versions/` làm `down_revision` chuẩn xác, tạo migration mới thực hiện:
1. Bổ sung vào bảng **`cskh_conversations`**:
   - `topic_category`: `String(32)`, `nullable=False`, `server_default='GENERAL'`, kèm `CheckConstraint("topic_category IN ('ORDER_DELIVERY', 'PRODUCT_QUALITY', 'RETURN_REFUND', 'PAYMENT_VOUCHER', 'GENERAL')", name="ck_cskh_conv_topic")`.
   - `contact_phone`: `String(32)`, `nullable=True` *(Số điện thoại liên hệ trực tiếp do khách xác nhận/cung cấp trên phiếu hỗ trợ hoặc tự điền từ hồ sơ khách)*.
   - `preferred_contact_method`: `String(24)`, `nullable=False`, `server_default='WEB_AND_PHONE'`, kèm `CheckConstraint("preferred_contact_method IN ('WEB_AND_PHONE', 'PHONE_CALL', 'ZALO_MESSAGE')", name="ck_cskh_conv_contact_method")`.
2. Mở rộng bảng **`cskh_attachments`**:
   - Đổi cột `conversation_id` thành **`nullable=True`** để hỗ trợ tải ảnh/tệp nháp (`status = 'STAGED'`, `conversation_id IS NULL`) **ngay trong lúc người mua đang soạn form Tạo yêu cầu hỗ trợ mới** trước khi hội thoại được tạo!
   - Thêm `CheckConstraint("(status = 'STAGED') OR (conversation_id IS NOT NULL)", name="ck_cskh_att_conv_bound")` để đảm bảo mọi tệp `ATTACHED` luôn gắn chặt vào một hội thoại hợp lệ.

### 1.2. API Đính Kèm Ảnh/Tệp Trước & Trong Hội Thoại + API Prefill Thông Tin Khách Hàng (`customer_router.py` & `service.py`)
1. **Endpoint Prefill thông minh cho trang `/support` (`GET /api/v1/storefront/cskh/prefill`):**
   - Dành cho khách hàng đã đăng nhập (`CustomerPrincipal`).
   - Trả về `CustomerSupportPrefillResponse`:
     - `full_name`: `str`
     - `email`: `str`
     - `suggested_phone`: `str | None` *(tự động lấy theo thứ tự ưu tiên: `account.phone_normalized` → `default_address.recipient_phone` → SĐT người nhận ở đơn hàng gần nhất của khách)*
     - `recent_orders`: tối đa `8` đơn hàng gần nhất của khách (`order_id`, `order_code`, `location_id`, `location_name`, `order_status`, `fulfillment_status`, `total_payable_vnd`, `created_at`) để khách bấm chọn đơn cần hỗ trợ chỉ với 1 chạm!
2. **Nâng cấp Upload, Xem Thumbnail & Xóa Tệp Nháp (`POST /api/v1/storefront/cskh/attachments`, `GET .../attachments/{attachment_id}/{action}`, `DELETE .../attachments/{attachment_id}`):**
   - Trong `POST /api/v1/storefront/cskh/attachments`: cho phép `conversation_id: str | None = Form(default=None)`.
     - Nếu `conversation_id` có giá trị: kiểm tra hội thoại thuộc `customer.id` như hiện tại.
     - Nếu `conversation_id` rỗng / `None`: kiểm tra số tệp `STAGED` chưa gắn hội thoại của `customer.public_id` trong 24h qua (giới hạn an toàn `<= 15` tệp nháp đang treo, tự dọn các tệp `STAGED` mồ côi quá 24h), lưu tệp với `conversation_id = None`, `status = 'STAGED'`, `uploaded_by_type = 'CUSTOMER'`, `uploaded_by_ref_id = customer.public_id`.
   - Trong `GET /api/v1/storefront/cskh/attachments/{attachment_id}/{action}` (`action` là `"thumbnail"` hoặc `"download"`):
     - Cho phép truy cập nếu:
       - Tệp đã gắn vào hội thoại của khách (`CskhConversation.customer_account_id == customer.id` và `visibility == 'PUBLIC_THREAD'`), **HOẶC**
       - Tệp đang ở trạng thái `STAGED`, `conversation_id IS NULL`, `uploaded_by_type == 'CUSTOMER'` và `uploaded_by_ref_id == customer.public_id`.
     - Khi `action == "download"` đối với ảnh (`image/webp`, `image/jpeg`, `image/png`) nếu có query `?inline=1` thì trả `Content-Disposition: inline` để Lightbox xem ảnh gốc sắc nét ngay trong trình duyệt mà không ép tải file về ổ cứng; nút `Tải xuống` vẫn tải file chuẩn với tên gốc! (Áp dụng tương tự cho cả endpoint Staff `/api/v1/cskh/staff/attachments/{attachment_id}/{action}`).
   - Thêm `DELETE /api/v1/storefront/cskh/attachments/{attachment_id}` (và `DELETE /api/v1/cskh/staff/attachments/{attachment_id}` cho nhân viên): cho phép người tải lên gỡ bỏ tệp `STAGED` khi bấm nút `×` trên thanh xem trước trước khi gửi (chuyển `status = 'DELETED'` và xóa file vật lý an toàn).
3. **Nâng cấp `CustomerCreateTicketRequest` & `customer_create_ticket`:**
   - Cho phép truyền thêm:
     - `topic_category`: `Literal["ORDER_DELIVERY", "PRODUCT_QUALITY", "RETURN_REFUND", "PAYMENT_VOUCHER", "GENERAL"] = "GENERAL"`
     - `contact_phone`: `str | None = Field(default=None, max_length=32)` *(validate định dạng SĐT Việt Nam hợp lệ `0[35789]xxxxxxxx` hoặc `+84...` sau khi bỏ khoảng trắng/dấu gạch; báo lỗi tiếng Việt thân thiện nếu nhập sai định dạng)*
     - `preferred_contact_method`: `Literal["WEB_AND_PHONE", "PHONE_CALL", "ZALO_MESSAGE"] = "WEB_AND_PHONE"`
     - `attachment_ids`: `list[str] = Field(default_factory=list, max_length=5)`
   - Cho phép `message_text` dài tới `3000` ký tự (hoặc tối thiểu có nội dung / ảnh đính kèm).
   - Khi tạo hội thoại:
     - Lưu `topic_category`, `contact_phone` (nếu khách không nhập thì tự fallback sang `suggested_phone` của khách để Admin luôn có SĐT liên lạc khi có thể!), và `preferred_contact_method`.
     - Nếu tài khoản `StorefrontCustomerAccount` của khách chưa có `phone_normalized` mà khách vừa điền `contact_phone` hợp lệ, cập nhật lưu `phone_normalized` cho tài khoản khách để đồng bộ hồ sơ.
     - Gắn toàn bộ `attachment_ids` hợp lệ (`status == 'STAGED'`, `uploaded_by_type == 'CUSTOMER'`, `uploaded_by_ref_id == customer.public_id`, `conversation_id IS NULL`) vào `conv.id` và `msg.id` (`seq = 1`), đổi `status = 'ATTACHED'`.
     - Ghi `CskhRealtimeEvent` (`event_type = "ticket_created"`) có kèm `subject`, `customer_display_name`, `contact_phone`, `topic_category` và gọi `notify_cskh_subscribers()` để đánh thức ngay lập tức màn hình Admin!

### 1.3. Mở Rộng Schema Staff CSKH — Hồ Sơ Số Điện Thoại & Liên Lạc Toàn Diện Của Khách Hàng (`schemas.py` & `service.py`)
1. Trên **`CskhConversationSummary`**:
   - Bổ sung cho cả hai phía: `topic_category`, `preferred_contact_method`, `has_attachments: bool`.
   - Bổ sung các trường chỉ điền khi `for_staff=True` (`None` khi trả về cho Customer):
     - `customer_phone`: `str | None` *(SĐT liên hệ ưu tiên số 1 của khách)*
     - `customer_email`: `str | None`
2. Tạo DTO **`CskhCustomerContactDossier`** (gắn vào `CskhConversationDetail.customer_contact: CskhCustomerContactDossier | None = None`, **chỉ populate khi `for_staff=True`**):
   - `customer_public_id`: `str`
   - `full_name`: `str`
   - `primary_phone`: `str | None` *(Ưu tiên: `conv.contact_phone` → `account.phone_normalized` → SĐT người nhận trong `linked_order.shipping_snapshot_json` → `default_address.recipient_phone`)*
   - `primary_phone_zalo_digits`: `str | None` *(chuẩn hóa `0xxxxxxxxx` / `84xxxxxxxxx` để mở nhanh `https://zalo.me/...`)*
   - `phone_source_label_vi`: `str | None` *(VD: `"SĐT khách ghi trên phiếu hỗ trợ"`, `"SĐT tài khoản thành viên"`, `"SĐT nhận hàng đơn gần nhất"`)*
   - `ticket_contact_phone`: `str | None`
   - `account_phone`: `str | None`
   - `email`: `str`
   - `preferred_contact_method`: `str`
   - `preferred_contact_label_vi`: `str` *(VD: `"Phản hồi trên web & Gọi điện"`, `"Ưu tiên Gọi điện trực tiếp"`, `"Ưu tiên nhắn Zalo theo SĐT"`)*
   - `default_address_summary`: `str | None` *(Địa chỉ nhận hàng mặc định / gần nhất của khách)*
   - `member_since`: `datetime`
   - `total_orders_count`: `int`
   - `completed_orders_count`: `int`
   - `total_spent_vnd`: `int`
   - `recent_orders`: `list[CskhOrderCardSummary]` *(3 đơn hàng gần nhất của khách)*

---

## 2. THIẾT KẾ LẠI GIAO DIỆN HỖ TRỢ KHÁCH HÀNG NGOÀI STOREFRONT (`apps/storefront/src/app/support/page.tsx`) — THẨM MỸ CAO CẤP, ĐÍNH KÈM ẢNH MƯỢT MÀ

Xóa bỏ hoàn toàn vẻ ngoài thô sơ, trắng bệch hiện tại. Xây dựng trung tâm **Hỗ trợ & Chăm sóc khách hàng** sang trọng, ấm áp, đồng bộ hoàn hảo với ngôn ngữ thiết kế Emerald & Warm Ivory của `Cửa Hàng Trực Tuyến`:

### 2.1. Banner Đầu Trang Tinh Tế & Thẻ Cam Kết Hỗ Trợ
- Thiết kế khối Header CSKH sang trọng (bo góc `rounded-3xl`, nền chuyển sắc ngọc lục bảo sâu hoặc kem ngọc bích có họa tiết ánh sáng tinh tế, tương phản chữ tuyệt đối):
  - Tiêu đề lớn: **Trung tâm Hỗ trợ & Chăm sóc khách hàng**
  - 3 pill thông tin thực tế: `⏰ Trực hỗ trợ 07:30 – 21:30` · `⚡ Phản hồi trực tiếp theo thời gian thực` · `📸 Hỗ trợ đính kèm ảnh & chứng từ đổi trả`
  - Nút CTA nổi bật **`+ Tạo yêu cầu hỗ trợ mới`** (tự động mở sẵn form tạo yêu cầu nếu khách chưa có yêu cầu nào hoặc vừa bấm từ trang Đơn hàng sang `/support?order_id=...`!).

### 2.2. Form "Gửi Yêu Cầu Hỗ Trợ Mới" Đa Phương Tiện (Đẹp, Trực Quan, Có Đính Kèm Ảnh Ngay Từ Đầu)
1. **Bước chọn nhanh Chủ đề bằng Chip có Icon (`1 chạm`):**
   - `📦 Đơn hàng & Giao nhận` (`ORDER_DELIVERY`)
   - `🥬 Chất lượng & Đổi trả sản phẩm` (`PRODUCT_QUALITY`)
   - `💳 Thanh toán & Mã giảm giá` (`PAYMENT_VOUCHER`)
   - `🔄 Hoàn tiền & Đối soát` (`RETURN_REFUND`)
   - `💬 Tư vấn & Góp ý chung` (`GENERAL`)
2. **Chọn Đơn hàng liên quan & Cơ sở tiếp nhận:**
   - Dropdown / dải thẻ chọn đơn hàng gần đây từ `cskh/prefill` (`Đơn #... · Cơ sở ... · 185.000 ₫`). Khi chọn một đơn hàng, tự động đồng bộ luôn Cơ sở xử lý đơn hàng đó!
   - Ô chọn nơi tiếp nhận dùng ngôn ngữ thân thiện: **`"Bộ phận Chăm sóc khách hàng toàn hệ thống"`** (tuyệt đối xóa bỏ chữ `"Hàng chờ hỗ trợ chung"`!) cùng danh sách các cơ sở thực tế (`Cơ sở Trần Duy Hưng`, `Cơ sở Phố Xốm`...).
3. **Khối Thông Tin Liên Hệ Của Bạn (Để Admin chủ động gọi / liên hệ hỗ trợ):**
   - Ô **`Số điện thoại nhận hỗ trợ`** (tự động điền sẵn `suggested_phone`, có icon điện thoại, placeholder `"Ví dụ: 0912 345 678"`, cho phép sửa thoải mái).
   - Lựa chọn hình thức mong muốn cửa hàng liên hệ lại (3 nút chọn gọn đẹp): `Nhắn tại đây & Gọi điện` · `Gọi điện trực tiếp` · `Liên hệ Zalo`.
4. **Khối Đính Kèm Hình Ảnh & Tệp Minh Chứng (`Dropzone` sang trọng + `Ctrl+V` dán ảnh):**
   - Cho phép bấm chọn nhiều tệp cùng lúc (`multiple`), **kéo-thả ảnh trực tiếp vào khung** hoặc **`Ctrl+V` dán ảnh chụp màn hình** ngay vào ô mô tả!
   - Hỗ trợ tối đa **5 tệp** (`JPG`, `PNG`, `WebP`, `PDF`, ≤ `5 MB`/tệp).
   - Hiển thị ngay **Dải Thumbnail xem trước sắc nét** (ảnh vuông bo góc `rounded-xl` có hiệu ứng loading mượt khi đang tải lên, hiển thị dung lượng, thẻ PDF có icon tài liệu đỏ/xanh chuyên nghiệp, kèm nút `×` gỡ tệp nháp gọi `DELETE`).

### 2.3. Giao Diện Hộp Thư & Khung Chat Hỗ Trợ Real-Time Chuẩn Cao Cấp
1. **Danh sách hội thoại bên trái:**
   - Có tab lọc nhanh (`Tất cả`, `Đang hỗ trợ`, `Đã hoàn tất`).
   - Mỗi thẻ yêu cầu hiển thị: Badge chủ đề, Tiêu đề đậm rõ, Trạng thái tiếng Việt có chấm màu (`Đã tiếp nhận`, `Đang xử lý`, `Chờ bạn phản hồi`, `Đã giải quyết`), Mã đơn hàng (nếu có), Icon `📷` nếu có ảnh đính kèm, Thời gian và Badge số tin nhắn mới.
   - Khi danh sách trống: hiển thị thẻ Empty State thẩm mỹ cao với icon minh họa tinh tế, lời dẫn ấm áp và nút mở nhanh theo từng chủ đề.
2. **Khung hội thoại bên phải:**
   - **Header hội thoại:** Hiển thị Tiêu đề, Cơ sở phụ trách, Số điện thoại liên hệ đã ghi nhận và **Thanh tiến trình xử lý 4 bước trực quan** (`Đã tiếp nhận` → `Đang kiểm tra & xử lý` → `Phản hồi phương án` → `Đã giải quyết`).
   - **Luồng tin nhắn đa phương tiện:**
     - Bong bóng chat phân cấp rõ ràng giữa Khách hàng và Nhân viên cửa hàng (có Avatar cửa hàng, tên nhân viên, giờ gửi).
     - Thẻ Đơn hàng đính kèm (`Order Card`) thiết kế đẹp như thẻ Shopee (Mã đơn, Cơ sở, Tổng tiền, nút `Xem đơn hàng →`).
     - **Lưới Ảnh Đính Kèm Trực Tiếp (`Inline Image Gallery`):** Hiển thị ảnh thu nhỏ sắc nét ngay trong bong bóng tin nhắn (1 ảnh hiển thị khung lớn vừa phải max-width `260px`, 2–5 ảnh xếp lưới 2–3 cột tinh tế). Bấm vào bất kỳ ảnh nào sẽ mở **Modal Lightbox Toàn Màn Hình** (nền mờ kính sang trọng, xem ảnh độ phân giải cao, chuyển qua lại giữa các ảnh, nút `Tải ảnh về` và phím `Esc` để đóng).
     - **Thẻ Tài Liệu PDF:** Hiển thị khung thẻ trắng viền mảnh có biểu tượng PDF, tên tệp, dung lượng (`KB`/`MB`) và nút `Mở xem / Tải về`.
   - **Khung soạn tin phản hồi phía dưới:**
     - Hỗ trợ kéo-thả ảnh, dán ảnh `Ctrl+V`, chọn nhiều tệp cùng lúc với **thanh xem trước Thumbnail các tệp sắp gửi + nút `×` xóa từng tệp**, nút đính kèm thêm đơn hàng, nhấn `Enter` để gửi nhanh (`Shift+Enter` xuống dòng), tự động cuộn mượt xuống tin nhắn mới nhất khi nhân viên trả lời Real-time qua SSE!

---

## 3. HỘP THƯ ADMIN CSKH REAL-TIME, CHUÔNG THÔNG BÁO & HỒ SƠ SỐ ĐIỆN THOẠI KHÁCH HÀNG (`apps/web`)

### 3.1. Đồng Bộ Thông Báo Phản Hồi Khách Hàng Real-Time Trên Toàn Hệ Thống Admin (`apps/web`)
1. **Trên toàn bộ ứng dụng quản trị Retail (`NotificationCenterProvider` & `NotificationBellMenu`):**
   - Trong `NotificationCenterProvider` (`apps/web/src/components/layout/notification-center-provider.tsx`): với tài khoản có quyền `cskh:use` (hoặc `website_admin.can_cskh`), mở kết nối SSE nhẹ tới `/api/v1/cskh/staff/stream` (tự động reconnect an toàn) để ngay khi khách hàng gửi yêu cầu hỗ trợ mới hoặc gửi tin nhắn/ảnh mới ngoài Storefront, `refreshSummary()` được kích hoạt tức thì (`< 1 giây`) mà không cần đợi chu kỳ poll 45 giây!
   - Trong `NotificationBellMenu` (`apps/web/src/components/layout/notification-bell-menu.tsx`):
     - Cộng số hội thoại CSKH chưa đọc (`navSummary?.website_admin?.cskh_unread_tickets_count ?? 0`) vào tổng chỉ báo thông báo của chuông (cho người có quyền `can_cskh`) và hiển thị một khối nổi bật ngay trong popover Chuông thông báo: **`Phản hồi & Hỗ trợ khách hàng`** (ví dụ: *"Có X yêu cầu hỗ trợ khách hàng chưa đọc"*) kèm nút bấm chuyển thẳng tới **`/website-admin?section=cskh`**!
2. **Trên khu Quản trị Trang bán hàng (`/website-admin` — `website-admin-workspace.tsx`):**
   - Hỗ trợ đọc query param `?section=cskh&ticket_id=...` để mở thẳng đúng hội thoại vừa có thông báo.
   - Khi đang mở `/website-admin` ở bất kỳ tab nào mà có sự kiện `ticket_created` hoặc `message_created` từ khách hàng qua SSE `/api/v1/cskh/staff/stream`, hiển thị một **thông báo nổi (Toast Banner) tinh tế góc phải trên** trong 6 giây: *"📩 Khách hàng [Tên] ([SĐT]) vừa gửi phản hồi hỗ trợ mới"* kèm nút **`Xem & Liên hệ ngay`**!

### 3.2. Thiết Kế Lại Hộp Thư CSKH Bên Admin (`apps/web/src/components/website-admin/cskh-reviews-panel.tsx`) — Thấy Ngay SĐT & Liên Hệ Khách 1 Chạm
Thiết kế giao diện `subView === "cskh"` chuẩn **Enterprise Helpdesk 3 Vùng Thông Minh** (responsive mượt trên mọi khung hình `1280px`, `1440px`, tablet và mobile):

1. **Vùng 1 — Cột Danh Sách Yêu Cầu & Bộ Lọc Nhanh:**
   - Ô tìm kiếm tức thì theo **Tên khách hàng, Số điện thoại, Mã đơn hàng hoặc Tiêu đề**.
   - Các chip lọc trạng thái có đếm số lượng: `Tất cả` · `Chưa đọc` · `Mới mở` · `Đang xử lý` · `Đã giải quyết`.
   - Mỗi dòng hội thoại hiển thị rõ:
     - **Tên khách hàng** + **Số điện thoại (`tabular-nums`, ví dụ `0912 345 678`)** ngay trên thẻ tóm tắt!
     - Nhãn chủ đề màu sắc + Cờ `📷 Đính kèm` (nếu có ảnh/PDF) + Tên chi nhánh phụ trách + Badge đỏ số tin chưa đọc.
2. **Vùng 2 — Khung Hội Thoại Đa Phương Tiện, Đổi Trạng Thái & Điều Phối Chi Nhánh:**
   - **Thanh điều khiển trạng thái & phân công chuyên nghiệp:**
     - Các nút chuyển nhanh trạng thái phiếu hỗ trợ (`PATCH /api/v1/cskh/staff/tickets/{id}/status`): `Mới tiếp nhận` · `Đang xử lý` · `Chờ khách phản hồi` · `✓ Đã giải quyết` + Chọn mức ưu tiên (`Thường` / `Cao` / `Khẩn`).
     - **Dropdown chọn Chi nhánh phụ trách bằng tên chi nhánh thực tế** (lấy từ danh sách chi nhánh trong `overview` / `/api/v1/commerce/admin/stores`, tuyệt đối bỏ ô nhập tay `"Mã chi nhánh mới"` thô sơ!).
   - **Luồng hội thoại & Xem ảnh minh chứng sắc nét:**
     - Hiển thị trực tiếp **Ảnh đính kèm của khách hàng dạng Thumbnail lớn sắc nét ngay trong tin nhắn** + bấm vào mở **Modal Lightbox Phóng To Toàn Màn Hình** (xem rõ ảnh sản phẩm, hóa đơn, bill chuyển khoản + nút `Tải tệp gốc`).
     - Hiển thị thẻ PDF chuyên nghiệp và thẻ Đơn hàng bấm mở thẳng sang chi tiết đơn hàng.
     - Giữ rõ 2 chế độ phản hồi: **`Phản hồi gửi khách hàng`** (màu xanh lục bảo) và **`Ghi chú nội bộ nhân viên`** (màu vàng hổ phách, có nhãn bảo mật *"Khách hàng không nhìn thấy"*).
   - **Khung trả lời của Admin:**
     - Hỗ trợ đính kèm nhiều ảnh/PDF (chọn file, kéo-thả, `Ctrl+V` dán ảnh) với **dải Thumbnail xem trước & nút `×` gỡ tệp**, các **Chip câu trả lời mẫu nhanh** (*"Đã tiếp nhận & đang kiểm tra"*, *"Xin phép liên hệ qua SĐT của anh/chị"*, *"Hướng dẫn đổi trả nhanh"*) + nút **`✨ Gợi ý câu trả lời AI`**.
3. **Vùng 3 — THẺ HỒ SƠ LIÊN LẠC & LỊCH SỬ MUA HÀNG CỦA KHÁCH (`Customer Contact Dossier`):**
   - Đặt ở cột phải trên màn hình rộng (`xl:grid-cols-12`: Hộp thư `3 cột` · Hội thoại `6 cột` · Hồ sơ liên lạc khách `3 cột`) và tự động hiển thị dạng thẻ ghim gọn gàng ngay phía trên khung chat ở màn hình vừa/nhỏ để Admin **luôn nhìn thấy ngay Số điện thoại khách hàng mà không cần bấm thêm**:
     - **Khối Thông Tin Liên Hệ Chính (Nổi bật nhất):**
       - Avatar + **Họ và tên khách hàng** + Nhãn phương thức khách mong muốn liên hệ (*"Ưu tiên Gọi điện trực tiếp"*, *"Liên hệ qua Zalo"*, *"Nhắn web & Gọi điện"*).
       - **Hộp Số Điện Thoại Liên Hệ Cỡ Lớn (`text-base font-bold tabular-nums`):**
         - Hiển thị rõ `primary_phone` và nhãn nguồn (`phone_source_label_vi`, ví dụ *"SĐT khách để lại trên phiếu hỗ trợ"*). Nếu khách chưa có bất kỳ SĐT nào, hiển thị rõ *"Khách chưa cập nhật SĐT — liên hệ qua Email hoặc nhắn trực tiếp tại đây"*.
         - 3 nút thao tác liên hệ tức thì 1 chạm khi có SĐT:
           1. **`Sao chép SĐT`** (copy vào clipboard + hiện phản hồi `"Đã sao chép"`).
           2. **`Gọi điện`** (`href="tel:..."`).
           3. **`Nhắn Zalo`** (`href="https://zalo.me/..."` mở tab mới).
         - Nếu `ticket_contact_phone` khác với `account_phone`, hiển thị rõ thêm dòng `SĐT tài khoản gốc: ...` kèm nút sao chép riêng để đối chiếu minh bạch.
       - **Email liên hệ:** Hiển thị `email` + nút `Sao chép Email` + nút `Gửi Email` (`mailto:...`).
       - **Địa chỉ giao hàng gần nhất / mặc định:** Hiển thị rõ địa chỉ để nhân viên nắm khu vực hỗ trợ giao nhận.
     - **Khối Tóm Tắt Lịch Sử Mua Hàng Của Khách:**
       - 2 ô chỉ số gọn đẹp: **Tổng số đơn hàng** (`completed_orders_count / total_orders_count`) và **Tổng giá trị đã mua** (`formatVnd(total_spent_vnd)`).
       - Danh sách **3 đơn hàng gần nhất** của khách (Mã đơn, Cơ sở, Trạng thái, Tổng tiền — bấm vào mở xem ngay đơn hàng đó trong tab Đơn hàng).

---

## 4. CẬP NHẬT ĐẦY ĐỦ BFF ROUTE ALLOWLIST & PROXY ĐÍNH KÈM (`apps/storefront` & `apps/web`)

1. **Tại `apps/storefront/src/lib/bff.ts` (và cập nhật test `storefront-bff.test.mjs`):**
   - Thêm `"cskh/prefill": ["GET"]` vào `STATIC_STOREFRONT_ROUTES`.
   - Mở rộng `apps/storefront/src/app/api/storefront/cskh/attachments/[attachmentId]/[action]/route.ts` (hoặc tạo thêm `apps/storefront/src/app/api/storefront/cskh/attachments/[attachmentId]/route.ts` cho `DELETE`):
     - Hỗ trợ truyền tiếp `?inline=1` an toàn khi xem ảnh lớn trong Lightbox (`Content-Disposition: inline` cho `image/webp`, `image/jpeg`, `image/png` với CSP `default-src 'none'; img-src 'self' data: blob:; style-src 'unsafe-inline'; sandbox`).
     - Hỗ trợ `DELETE` có kiểm tra `validateStorefrontOrigin` + cookie phiên khách hàng để xóa tệp `STAGED` trước khi gửi.
2. **Tại `apps/web/src/app/api/v1/cskh/staff/attachments/...` & `apps/web/src/lib/auth/bff.ts`:**
   - Đảm bảo route `/api/v1/cskh/staff/attachments/[attachmentId]/[action]` hỗ trợ mượt cả `thumbnail`, `download` và `?inline=1` cho Lightbox bên Admin, đồng thời hỗ trợ `DELETE` tệp `STAGED` của nhân viên có kiểm tra CSRF Origin chặt chẽ.

---

## 5. QUY TRÌNH KIỂM THỬ BẮT BUỘC & DEPLOY LÊN PRODUCTION (`server-pc`)

1. **Kiểm thử tự động Backend (`pytest`):**
   - Viết test đầy đủ trong `services/api/tests/` kiểm chứng:
     1. Khách hàng tải lên nhiều ảnh (`PNG`/`JPEG`) ở trạng thái nháp `STAGED` chưa có `conversation_id`, xem được `thumbnail`, xóa được ảnh nháp thừa, sau đó gọi `POST /api/v1/storefront/cskh/tickets` kèm `attachment_ids`, `contact_phone`, `topic_category`, `preferred_contact_method` → ảnh tự động gắn vào tin nhắn mở đầu (`ATTACHED`).
     2. Chặn tuyệt đối khách hàng A gắn hoặc xem ảnh nháp `STAGED` / ảnh hội thoại của khách hàng B (`404`).
     3. Chặn tệp độc hại (`SVG`, `HTML`, `.exe`, tệp > `5 MB`).
     4. Endpoint Staff `GET /api/v1/cskh/staff/tickets` và `GET /api/v1/cskh/staff/tickets/{id}` trả về đầy đủ `customer_phone`, `customer_contact` (`primary_phone`, `email`, `default_address_summary`, `total_orders_count`, `total_spent_vnd`, `recent_orders`), trong khi endpoint của Customer không lộ `STAFF_INTERNAL_NOTE` và phân quyền chi nhánh vẫn chặt chẽ 100%.
2. **Kiểm thử Frontend (`lint`, `typecheck`, `build` & BFF unit tests):**
   - Chạy pass 100% cho cả `apps/storefront` và `apps/web`.
3. **Triển khai & Nghiệm thu thực tế trên `server-pc` (`https://shop.ducnamdev.site` & `https://retail.ducnamdev.site`):**
   - Sao lưu PostgreSQL trên `server-pc`, đồng bộ code, build lại các service thuộc dự án (`api`, `web`, `storefront`), chạy `alembic upgrade head`.
   - Kiểm tra thực tế luồng khép kín 2 chiều:
     - Khách đăng nhập trên `https://shop.ducnamdev.site/support`, tạo yêu cầu mới có chọn Chủ đề, xác nhận Số điện thoại liên hệ, đính kèm ảnh thật và bấm Gửi → ảnh hiển thị thumbnail sắc nét ngay trong bong bóng chat và bấm mở được Lightbox.
     - Bên `https://retail.ducnamdev.site` nhận thông báo CSKH mới theo thời gian thực, Admin mở `/website-admin?section=cskh` nhìn thấy ngay **Số điện thoại, Email, Địa chỉ, Lịch sử đơn hàng của khách**, xem phóng to được ảnh khách gửi, bấm sao chép SĐT / phản hồi kèm ảnh lại cho khách → màn hình khách tự động hiển thị phản hồi của Admin ngay lập tức không cần F5!
   - Xác nhận `9router` (`localhost:20128`) và toàn bộ container `tp-*` trên `server-pc` hoạt động bình thường, nguyên vẹn 100%.
</architectural_blueprint>
