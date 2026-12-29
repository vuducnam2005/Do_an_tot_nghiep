# PROMPT GIAI ĐOẠN 3 — VÒNG LẶP KHÉP KÍN STOREFRONT ↔ RETAIL DECISION AI (XẢ LÔ CẬN DATE FEFO, TÍN HIỆU NHU CẦU ẨN & TRỢ LÝ AI ĐI CHỢ STREAMING)

> **Tên gói:** `STOREFRONT-PHASE3-DECISION-AI-CLOSED-LOOP`
> **Điều kiện tiên quyết:** Đã hoàn tất Giai đoạn 1 & 2 (Motion Engine + Guest Cart + Mini-Cart + Voucher/Bundle).
> **Giá trị chiến lược cho Đồ án Tốt nghiệp:** Khép kín vòng phản hồi 2 chiều giữa **Kênh bán trực tuyến (`https://shop.ducnamdev.site`)** và **Hệ thống hỗ trợ phân tích & ra quyết định bán lẻ (`https://retail.ducnamdev.site`)** — biến Storefront thành cảm biến nhu cầu thời gian thực và kênh thực thi quyết định kinh doanh có kiểm duyệt của chủ doanh nghiệp.
> **Đích bàn giao:** Cục bộ & Máy chủ chạy thật **`https://shop.ducnamdev.site`** + **`https://retail.ducnamdev.site`** (`server-pc`, giữ nguyên `tp-9router :20128`, TPONE, Cloudflare tunnels và `9router :20128` laptop).

---

## 1. Mục tiêu sản phẩm & 3 Trụ cột Độc quyền

1. **Góc "Ưu Đãi Lô Cận Date Minh Bạch" (AI Expiry-Aware Markdown — Nối Kho Lô ↔ Bảng Quyết Định ↔ Storefront):**
   - Hệ thống đã có sẵn quản lý lô hàng & hạn dùng (`inventory/lot_flow.py`).
   - Khi một chi nhánh tồn lô hàng còn `7–30` ngày đến hạn sử dụng (có nguy cơ hủy bỏ gây lỗ vốn), bộ máy **Hỗ trợ Quyết định** tính toán mức giảm giá xả lô đề xuất (ví dụ `-20%`..`-40%`, giữ trên ngưỡng giá sàn hoặc giảm thiểu tổn thất hủy hàng) và trình chủ doanh nghiệp/quản lý duyệt **1 chạm**.
   - Ngay sau khi Admin/Quản lý bấm **Duyệt xuất bản xả lô**, hệ thống tự tạo chiến dịch giảm giá theo đúng chi nhánh đó (dùng chung `Pricing Engine`, không tạo giá ảo) và hiển thị dải **"Giá tốt lô cận hạn tại [Tên Cơ Sở]"** trên Trang chủ & `/sale`, **ghi rõ ngày hết hạn minh bạch** trên từng thẻ sản phẩm để khách yên tâm lựa chọn, đồng thời xuất kho theo đúng lô cận hạn trước (**FEFO**).
2. **Thu thập Nhu cầu Bị Bỏ Lỡ (Back-in-Stock Alerts + Search Miss Signals) chảy thẳng về Bảng Quyết Định:**
   - **Báo tôi khi có hàng (`Back-in-Stock`):** Ở sản phẩm tạm hết tại chi nhánh đang chọn, khách bấm nút **`Nhận thông báo khi có hàng`** (lưu `product_id`, `location_id`, `customer_account_id` hoặc `session_hash` ẩn danh — chống spam trùng lặp).
   - **Truy vấn tìm kiếm không có kết quả (`Search Miss`):** Ghi nhận ẩn danh (chỉ lưu từ khóa đã chuẩn hóa, `location_id`, ngày, đếm lượt — **tuyệt đối không lưu PII/IP thô**) khi tìm kiếm trên Storefront trả `0` sản phẩm.
   - **Hiển thị trong Bảng Quyết Định (`/decisions` & `/website-admin`):** Tổng hợp thành tín hiệu kinh doanh có căn cứ số liệu: *"14 khách tại Cơ sở Cầu Giấy đang chờ [Tên SP] — Kho trung tâm còn 220 đơn vị → Duyệt phiếu điều chuyển 1 chạm"* và *"Top từ khóa khách tìm nhiều nhưng shop chưa có hàng"*.
3. **Trợ lý AI Đi Chợ trên Shop (`AI Shopping Concierge` — Grounded 100% Tồn Kho Thật & Streaming):**
   - Khung trợ lý thông minh, tối giản ở góc dưới bên phải Storefront (tách biệt rạch ròi với CSKH nhân viên thật `/support`).
   - Khách hỏi tự nhiên: *"Tôi bị tóc dầu dễ rụng, ngân sách 350k mua bộ gội xả nào?"*, *"Cuối tuần nhà 4 người ăn lẩu Thái cần mua gì?"*, *"Tìm đồ ăn sáng nhanh cho bé tiểu học"*.
   - **Kiến trúc an toàn & chống bịa (Zero-Hallucination Grounding):**
     - Chỉ truy vấn trực tiếp sản phẩm **đang mở bán, có ảnh xác minh và còn tồn bán được tại chi nhánh khách đang chọn** (kết hợp `taxonomy.py`, `storefront_recommender.py` và `catalog_service.py`).
     - Truyền duy nhất ngữ cảnh công khai (tên SP, quy cách, giá bán, tồn kho, danh mục, nhóm công dụng) vào Gemini gateway cục bộ — **tuyệt đối không đưa giá vốn, biên lợi nhuận, NCC hay dữ liệu khách khác vào prompt**.
     - Giữ hàng rào an toàn 18+ (không gợi ý bia/cồn cho câu hỏi về trẻ em/học sinh/bà bầu).
     - Giữ đánh dấu nội bộ `UNVERIFIED_LLM_OUTPUT` ở tầng metadata/audit, **không hiển thị nhãn kỹ thuật hay nhãn demo trên UI khách hàng**.
     - **Gửi đi ngay không xoay ô nhập + trả chữ trực tiếp dạng SSE Streaming** (nghĩ đến đâu chữ hiện đến đó), kèm **thẻ sản phẩm đính kèm ngay dưới tin nhắn** có ảnh thật, giá thật, tồn thật, nút **`+ Thêm kèm`** (chạy ngay *Parabolic Fly-to-Cart* bay từ khung chat AI lên Giỏ hàng!) và nút **`Thêm cả bộ gợi ý`**.

---

## 2. Đặc tả Thẩm mỹ & Hiệu ứng Chuyển động Giai đoạn 3

1. **Nút Trợ lý AI Đi Chợ (`Concierge FAB`) & Cửa sổ Chat Kính Mờ:**
   - Nút nổi hình viên thuốc gọn gàng (`bg-gradient-to-br from-[#15803D] to-[#0B5329]`, bóng mềm xanh ngọc, icon `Sparkles` + nhãn ngắn `Tư vấn chọn hàng` tự thu gọn thành icon tròn khi cuộn sâu để không che nội dung Mobile).
   - Mở khung chat (`400px × 560px` Desktop, bottom-sheet trượt mượt `82vh` trên Mobile) với hiệu ứng bung từ góc nút (`transform-origin: bottom right`, `scale(0.92) translateY(14px) -> scale(1) translateY(0)`, `260ms cubic-bezier(0.22, 1, 0.36, 1)`).
   - **Gợi ý câu hỏi nhanh dạng chip** trượt ngang (*"Bộ gội xả giảm rụng tóc"*, *"Nấu mì Ý cho 2 người"*, *"Đồ ăn sáng dưới 150k"*, *"Đồ dùng chăm bé"*).
   - **Streaming mượt mắt:** Tin nhắn người dùng xuất hiện ngay lập tức với slide-up (`160ms`); AI hiện 3 chấm sóng nhẹ (`typing-wave`) trong lúc truy xuất tồn kho, sau đó chữ chạy mượt từng cụm từ (`ReadableStream` / SSE) và các thẻ sản phẩm đính kèm trượt nổi lần lượt (`stagger 60ms`) bên dưới câu trả lời.
   - Bấm `+ Thêm` trên thẻ sản phẩm trong khung AI gọi trực tiếp `triggerFlyToCart(...)` — ảnh sản phẩm bay vút từ khung chat AI thẳng lên Giỏ hàng trên Header!
2. **Thẻ "Giá tốt lô cận hạn" (Expiry Clearance Card):**
   - Thiết kế tinh tế, tin cậy (KHÔNG dùng màu đỏ cảnh báo gây cảm giác hàng hỏng): dùng bảng màu hổ phách ấm nhẹ (`#FFFBEB` / `#B45309` viền `#FDE68A`) + chấm thở dịu (`.soft-breathe-dot`, `2.4s ease-in-out infinite`) ghi rõ **`HSD: DD/MM/YYYY · Tiết kiệm -30%`**, giữ ảnh `.product-media-stage` sáng sạch.
3. **Nút Chuông "Báo tôi khi có hàng" (`Back-in-Stock Bell Ring`):**
   - Khi bấm đăng ký nhận thông báo có hàng, icon `Bell` rung lắc 2 nhịp tinh tế (`bell-ring 450ms`) rồi đổi sang `BellCheck` xanh ngọc *"Đã đăng ký nhận thông báo"*.
4. **Biểu đồ Phễu & Hiệu quả Gợi ý trong `/website-admin`:**
   - Tối giản, thoáng, dùng Recharts chuẩn design token của `apps/web` (hiển thị tỷ lệ thêm-kèm theo điểm chạm PDP/Cart/Checkout, doanh thu từ Combo & Xả lô cận date, danh sách nhu cầu bị bỏ lỡ).

---

## 3. Thiết kế Backend, DB & Bảo mật chi tiết

1. **Migration Alembic additive sạch (sao lưu PG trước khi chạy):**
   - `commerce_back_in_stock_alerts`: `(id, public_id, source_namespace, product_id, location_id, customer_account_id nullable, session_hash, status ['WAITING','NOTIFIED','CANCELLED'], created_at, notified_at)` + unique constraint chống đăng ký trùng.
   - `commerce_search_miss_daily`: `(id, source_namespace, location_id nullable, query_normalized, event_date, miss_count, updated_at)` + unique `(source_namespace, COALESCE(location_id, 0), query_normalized, event_date)` — hoàn toàn ẩn danh, không lưu PII.
   - `commerce_expiry_markdown_offers`: liên kết `(product_id, location_id, lot_id, campaign_id, expiry_date_snapshot, discount_pct, status ['PROPOSED','APPROVED','ACTIVE','ENDED'], approved_by_user_id, created_at)` để truy vết đầy đủ quyết định xả lô của quản trị viên!
2. **Endpoints mới & BFF Allowlist:**
   - Storefront Public (`apps/storefront/src/lib/bff.ts` + `public_router.py`):
     - `GET /api/v1/storefront/expiry-deals?location_id=...`
     - `POST /api/v1/storefront/alerts/back-in-stock` (rate-limit theo IP/session)
     - `POST /api/v1/storefront/concierge/chat/stream` (SSE streaming, giới hạn độ dài prompt ≤ 500 ký tự, rate-limit chống lạm dụng API công khai, không đòi đăng nhập nhưng vẫn tôn trọng `location_id` đang chọn, fallback mượt sang bộ lọc gợi ý xác định nếu LLM gateway tạm bận — **không bao giờ lỗi 500 trắng màn hình!**).
     - Ghi nhận `commerce_search_miss_daily` tự động và nhẹ nhàng khi `list_public_catalog` với `q` (độ dài ≥ 2 ký tự) trả về `total == 0` (chỉ tính với request không phải bot).
   - Admin & Decisions (`apps/web/src/lib/auth/bff.ts` + `admin_router.py` + `decisions`):
     - `GET /api/v1/commerce/admin/demand-signals` (top sản phẩm có khách bấm *Báo khi có hàng* theo chi nhánh + top *Search Miss* + đề xuất điều chuyển/nhập hàng).
     - `GET /api/v1/commerce/admin/expiry-markdowns` + `POST .../propose` + `POST .../{id}/approve` (kiểm tra RBAC `website_admin:manage_chain` / `decisions:approve` + phân quyền chi nhánh chặt chẽ + ghi `central_audit_events`).
     - Tích hợp thẻ tín hiệu nhu cầu & xả lô cận date vào màn hình `/decisions` để chủ doanh nghiệp xử lý tập trung tại một chỗ.

---

## 4. Quy tắc an toàn & Tiêu chí nghiệm thu

- **Chống lạm dụng & Bảo vệ dữ liệu:**
  - Giới hạn tốc độ (`rate limit`) rõ ràng cho `/concierge/chat/stream` và `/alerts/back-in-stock`.
  - Mọi câu trả lời AI đi chợ chỉ trích xuất sản phẩm từ danh sách ứng viên đã truy vấn từ DB (validate lại `product_id`/`sku` trước khi đính thẻ sản phẩm về client — chống LLM bịa SKU hoặc bịa giá!).
  - Không gửi PII khách hàng, `cost_price`, biên lợi nhuận hay dữ liệu chi nhánh nội bộ cho LLM.
- **Kiểm thử `pytest`:** Viết `services/api/tests/commerce/test_decision_closed_loop_storefront.py` kiểm chứng:
  - Tạo lô cận date → đề xuất xả lô → duyệt xả lô → xuất hiện ở `/storefront/expiry-deals` đúng chi nhánh với hạn dùng minh bạch và giá giảm từ `Pricing Engine`.
  - Đăng ký `back-in-stock` (chống trùng lặp) + tìm kiếm không có kết quả → xuất hiện đúng trong `/commerce/admin/demand-signals` và cô lập theo phạm vi chi nhánh của quản lý.
  - `/storefront/concierge/chat/stream` (test với provider mock/fallback): trả SSE hợp lệ, chỉ đính kèm sản phẩm có thật & còn tồn, chặn 18+ cho truy vấn trẻ em, 0 trường `cost_price`/margin.
- **Build, Triển khai `server-pc` & Xác minh Trình duyệt thật:**
  - `apps/storefront` & `apps/web`: `tsc` `0`, `eslint` `0`, `next build` `0`.
  - Sao lưu PostgreSQL máy chủ → áp dụng migration additive → build tuần tự `api`, `storefront`, `web` → giữ nguyên `NanoCpus=1250000000`, `Init=true`, `tp-9router :20128`, `9router :20128` laptop → chạy `reconcile_inventory.py` (`ok: true`).
  - Xác minh trực tiếp trên `https://shop.ducnamdev.site` (Desktop `1440×900` & Mobile `390×844`) & `https://retail.ducnamdev.site`: mở Trợ lý AI Đi Chợ hỏi thật → chữ chạy streaming mượt + thẻ sản phẩm hiện ảnh thật + bấm `+ Thêm` bay parabol vào giỏ; kiểm tra kệ lô cận hạn (nếu có lô duyệt) và nút *Báo khi có hàng* trên món hết tồn; `0` lỗi Console, `0` HTTP `>= 400`, `0` ảnh vỡ, `0px` tràn ngang.
  - Cập nhật `docs/PROJECT_STATUS.md` và `docs/ARCHITECTURE.md`.
