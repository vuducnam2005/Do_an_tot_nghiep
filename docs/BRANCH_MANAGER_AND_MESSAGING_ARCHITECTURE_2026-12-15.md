# Kiến Trúc Không Gian Quản Lý Cửa Hàng & Kênh Trao Đổi Nội Bộ

> Tài liệu Chặng 1 (2026-12-15) — Khảo sát mã nguồn thực tế, bảng đối chiếu tái sử dụng, ma trận phân quyền, chuẩn hóa nghiệp vụ vận hành và thiết kế kỹ thuật cho kênh Trao đổi nội bộ (`/messages`).

---

## 1. Bảng Đối Chiếu Hiện Trạng & Tái Sử Dụng

| Phân hệ / Yêu cầu | Trạng thái hiện tại (trước Chặng 2) | Nguồn đã xác minh | Hướng tiếp nối & bổ sung |
|---|---|---|---|
| Vai trò `admin`, `manager` (`ALL_LOCATIONS`/`SCOPED`), `branch_manager`, `branch_staff` | **Đã hoạt động** | `services/api/app/modules/auth/schemas.py`, `organization/access.py` | Tái sử dụng nguyên vẹn; bổ sung quyền `messages:use`, `messages:manage_groups`, `messages:broadcast` (không tạo vai trò `owner` dư thừa). |
| Chốt sổ cuối ngày (`branch_daily_closings`) | **Có nhưng cần hoàn thiện** | `organization/branch_ops_service.py`, `branch_ops_panels.tsx` | Đã có tính doanh thu/trả hàng/giá vốn và chống sửa sau `VERIFIED`. Cần tách rõ phạm vi **"Chốt doanh thu & khai báo thực thu"** (không gọi chênh lệch với tổng doanh thu là đối soát sổ quỹ tiền mặt đầy đủ khi chưa có số dư đầu kỳ/thu chi/nộp quỹ), hiển thị tách tiền mặt/phi tiền mặt từ đơn POS nếu có, lưu lịch sử `branch_daily_closing_events` (ai sửa/giải trình lúc nào) và chặn tự đối soát phiếu mình gửi. |
| Đề xuất vận hành 2 cấp (`branch_operational_requests`) | **Có nhưng cần hoàn thiện** | `organization/branch_ops_service.py`, `branch_ops_models.py` | Đã có `REPLENISHMENT_REQUEST`, `STOCK_TRANSFER_REQUEST`, `LOCAL_PRICE_CHANGE`, `STAFF_ACCOUNT_REQUEST` và `with_for_update()`. Cần bổ sung loại `EXPIRY_DAMAGE_HANDLING` (xử lý hàng cận hạn/hư hỏng), mức ưu tiên, sản phẩm/lô, bằng chứng đính kèm, chống tự duyệt (`403`), và **tách rõ trạng thái phê duyệt (`APPROVED`) khỏi trạng thái thực hiện (`PENDING_EXECUTION` -> `IN_PROGRESS` -> `COMPLETED` -> `VERIFIED_OUTCOME`)** gắn mã chứng từ kho/mua hàng thực tế (duyệt nhập/điều chuyển tuyệt đối không tự cộng/trừ tồn). |
| Quản lý nhân viên cửa hàng (`branch_users:manage_own`) | **Đã hoạt động** | `organization/branch_ops_service.py` | Đã khóa cứng `branch_manager` chỉ tạo/sửa `branch_staff` thuộc chi nhánh mình, thu hồi phiên khi vô hiệu/đổi chi nhánh. |
| Phân công công việc & cảnh báo (`AlertOperationalTask`) | **Đã hoạt động** | `alerts/models.py`, `alerts/router.py` | Tái sử dụng trực tiếp `alert_operational_tasks` (người phụ trách, hạn xử lý, ưu tiên, trạng thái, lịch sử) thay vì tạo hệ thống task trùng lặp; liên kết vào "Việc cần làm hôm nay" và tạo việc từ tin nhắn chat. |
| Dashboard dành cho `branch_manager` & `branch_staff` | **Có nhưng cần hoàn thiện** | `apps/web/src/components/dashboard/dashboard-view.tsx` | Hiện `/dashboard` chỉ có chế độ điều hành tổng quát. Cần thích ứng theo vai trò ngay trên `/dashboard`: Quản lý thấy ngay cửa hàng mình, 4 nút tác vụ nhanh (Chốt sổ, Tạo đề xuất, Nhắn chủ doanh nghiệp, Xuất báo cáo), KPI/biểu đồ đúng cửa hàng, "Việc cần làm hôm nay" thống nhất, tồn kho/hạn dùng có mốc thời điểm riêng và khối Đề xuất & Trao đổi gọn; `branch_staff` có màn hình tác nghiệp đúng quyền không bị gọi API `analytics:view` lỗi `403`. |
| Kênh Trao đổi nội bộ người–người (`/messages`) | **Chưa có** | `apps/web/src/app/messages/` chưa tồn tại | Xây mới module `services/api/app/modules/messaging/` + migration `20261217_0049` + BFF streaming SSE (`/api/v1/messages/stream`) + BFF multipart upload (`/api/v1/messages/attachments`) + giao diện `/messages` desktop/mobile + tích hợp thẻ nghiệp vụ & AI hỗ trợ theo yêu cầu. |
| Dữ liệu sổ quỹ tiền mặt (số dư đầu kỳ, thu/chi lẻ, nộp quỹ) & giờ giao dịch đầy đủ của đơn lịch sử | **Thiếu dữ liệu** | `sales/models.py` (`SalesOrder` chỉ có `order_date`, không có `payment_method` hay `order_timestamp`) | Trình bày trung thực: chốt sổ hiển thị phạm vi chốt doanh thu & thực thu (tách thêm đối chiếu POS nếu ngày đó có đơn `OperationalSalesOrder`); không dựng biểu đồ theo giờ từ dữ liệu chỉ có ngày; không bịa chỉ tiêu hay số nhân viên trực ca. |

---

## 2. Ma Trận Phân Quyền & Phạm Vi Cửa Hàng

| Năng lực | Chủ doanh nghiệp / Điều phối (`admin`, `manager` `ALL_LOCATIONS`) | Quản lý cửa hàng (`branch_manager`, `manager` `SCOPED`) | Nhân viên cửa hàng (`branch_staff`) |
|---|---|---|---|
| Phạm vi chi nhánh | Toàn chuỗi hoặc lọc 1 chi nhánh | Chỉ các chi nhánh được gán (`UserLocationMembership`). Nếu 0 chi nhánh: hiện trạng thái chờ cấp quyền, **tuyệt đối không fallback toàn chuỗi** | Chỉ chi nhánh được gán |
| Xem giá vốn & lãi gộp | Theo quyền `finance:view_cost` | Theo quyền `finance:view_cost` (có ở `branch_manager`) | **Không** (`403`/ẩn tuyệt đối, kể cả trong thẻ nghiệp vụ chat) |
| Chốt sổ cuối ngày | Xem bảng toàn chuỗi, đối soát (`VERIFIED` / `DISCREPANCY_FLAGGED`), không tự đối soát phiếu mình gửi | Xem, tính số liệu hệ thống, lưu nháp, gửi chốt sổ, giải trình khi bị gắn cờ (không sửa sau `VERIFIED`) | Chỉ xem (`branch_closing:view`) |
| Đề xuất vận hành 2 cấp | Xem toàn chuỗi, phê duyệt/từ chối (không tự duyệt đề xuất của mình), theo dõi thực hiện | Lập đề xuất (nhập hàng, điều chuyển, giá cục bộ, xử lý cận hạn/hư hỏng), cập nhật tiến độ thực hiện | Không có quyền lập/duyệt |
| Quản lý nhân viên chi nhánh | Quản trị toàn hệ thống tại `/settings` | Quản lý duy nhất tài khoản `branch_staff` thuộc cửa hàng mình | Không có quyền |
| Trao đổi nội bộ (`messages:use`) | Chat 1:1, tạo nhóm cửa hàng/nhóm điều hành/luồng công việc, đăng **Thông báo (`messages:broadcast`)**, xem ai đã xác nhận đọc. **Không tự động đọc chat riêng 1:1 mà mình không phải thành viên.** | Chat 1:1 với điều phối/đồng nghiệp cùng phạm vi, tạo nhóm thuộc cửa hàng mình (`messages:manage_groups`), mở luồng công việc thuộc cửa hàng mình, nhận & xác nhận đọc Thông báo. **Không đọc được nhóm hoặc chat riêng của cửa hàng khác (`403`).** | Tham gia các hội thoại/nhóm/thông báo được mời hợp lệ thuộc cửa hàng mình, nhắn tin/gửi ảnh/tệp, xác nhận đọc thông báo. |

---

## 3. Thiết Kế CSDL (Alembic Migration `20261217_0049`)

### 3.1. Nâng cấp bảng `branch_ops`
- `branch_daily_closings`: bổ sung `reconciliation_scope` (`REVENUE_DECLARATION_ONLY`), `pos_cash_revenue_vnd`, `pos_non_cash_revenue_vnd`, `pos_orders_count`, `imported_orders_count`, `revision_number`.
- `branch_daily_closing_events`: lịch sử bất biến mỗi lần lưu nháp / gửi / giải trình lại / xác nhận / gắn cờ chênh lệch (`actor_user_id`, `event_type`, `from_status`, `to_status`, `declared_cash_vnd`, `declared_transfer_vnd`, `variance_vnd`, `note`, `created_at`).
- `branch_operational_requests`: mở rộng `request_type` thêm `EXPIRY_DAMAGE_HANDLING`; bổ sung `priority_level` (`LOW`/`MEDIUM`/`HIGH`/`URGENT`), `product_id`, `lot_id`, `assigned_to_user_id`, `evidence_summary_json`, `attachment_ids_json`, `source_message_id`, `execution_status` (`NOT_APPLICABLE`/`PENDING_EXECUTION`/`IN_PROGRESS`/`COMPLETED`/`VERIFIED_OUTCOME`), `execution_note`, `executed_by_user_id`, `executed_at`, `execution_doc_ref`.

### 3.2. Các bảng Trao đổi nội bộ (`msg_*`)
1. `msg_conversations`: `public_id` (`mconv_...`), `source_namespace`, `conversation_type` (`DIRECT`, `STORE_GROUP`, `EXEC_GROUP`, `WORK_THREAD`, `ANNOUNCEMENT`), `title`, `description`, `location_id`, `work_entity_type`, `work_entity_id`, `direct_pair_key` (duy nhất theo namespace để chống trùng hội thoại 1:1), `created_by_user_id`, `last_seq`, `last_message_at`, `last_message_preview`, `is_archived`.
2. `msg_participants`: `conversation_id`, `user_id`, `member_role`, `is_active`, **`visible_from_seq`** (mặc định bằng `conversation.last_seq` khi thêm thành viên mới vào nhóm để không tự mở toàn bộ lịch sử cũ nhạy cảm), `joined_at`, `removed_at`, `last_read_seq`, `last_read_at`, `last_delivered_seq`, `last_delivered_at`, `is_pinned`, `is_muted`, `announcement_ack_seq`, `announcement_ack_at`.
3. `msg_messages`: `public_id` (`mmsg_...`), `conversation_id`, `seq` (tăng đơn điệu theo hội thoại), `sender_user_id`, `message_type` (`TEXT`, `MEDIA`, `BUSINESS_CARD`, `SYSTEM_EVENT`, `ANNOUNCEMENT`), `body_text`, `client_message_id` (unique cục bộ theo `(conversation_id, sender_user_id, client_message_id)` để retry an toàn không trùng tin), `reply_to_message_id`, `forwarded_from_message_id`, `mentions_json`, `business_card_json` (chỉ lưu tham chiếu đối tượng tối giản — không chép cứng số liệu nhạy cảm), `edited_at`, `edit_count`, `recalled_at`, `recalled_by_user_id`.
4. `msg_message_hidden_users`: ẩn tin phía cá nhân (`Xóa khỏi phía mình`).
5. `msg_attachments`: `public_id` (`matt_...`), `source_namespace`, `uploaded_by_user_id`, `conversation_id`, `message_id`, `original_filename`, `storage_relpath`, `thumbnail_relpath`, `detected_mime`, `file_kind`, `size_bytes`, `sha256_hex`, `image_width`, `image_height`, `status` (`STAGED`, `ATTACHED`, `ORPHANED_DELETED`).
6. `msg_reactions`: `(message_id, user_id, emoji)` unique.
7. `msg_pins`: `(conversation_id, message_id)` unique.
8. `msg_realtime_events`: nhật ký sự kiện tăng đơn điệu (`id` làm cursor SSE `Last-Event-ID` / `since_event_id`), PostgreSQL là nguồn sự thật duy nhất (không cần Redis/Kafka).
9. `msg_user_presence`: `user_id` PK, `source_namespace`, `last_seen_at` (timeout 60 giây), `typing_conversation_id`, `typing_until` (timeout 8 giây).

---

## 4. Kiến Trúc Realtime (SSE qua Next.js BFF & Cloudflare Tunnel) & Bảo Mật Tệp

- **Realtime SSE (`GET /api/v1/messages/stream`):**
  - Không dùng WebSocket vì Next.js Route Handler không proxy WebSocket tự nhiên và Cloudflare Named Tunnel chạy HTTP/1.1–H2 ngược ổn định với SSE (`Content-Type: text/event-stream`, `Cache-Control: no-cache, no-transform`, `X-Accel-Buffering: no`, heartbeat comment mỗi 20 giây).
  - Route riêng `apps/web/src/app/api/v1/messages/stream/route.ts` đọc cookie `HttpOnly` và chèn `Authorization: Bearer` lên FastAPI nội bộ — **không bao giờ đưa token vào URL query**.
  - Một kết nối `EventSource` dùng chung toàn phiên trong `AppShell` (`MessagingRealtimeProvider`), có backoff khi reconnect, gửi `since_event_id` lấy bù toàn bộ sự kiện bỏ lỡ từ `msg_realtime_events`.
  - **Kiểm tra phiên & quyền sống ngay trong stream:** mỗi vòng kiểm tra định kỳ (mỗi ~5 giây và trước mỗi đợt phát sự kiện), FastAPI kiểm tra lại `AuthSession` chưa bị thu hồi/hết hạn và chỉ gửi sự kiện thuộc các `conversation_id` mà người dùng hiện vẫn là thành viên `is_active = true`. Nếu phiên bị thu hồi hoặc đăng xuất, stream đóng ngay lập tức.
- **Tải lên & Tải xuống Tệp An Toàn:**
  - Lưu trữ tại `Settings.messaging_storage_dir` (`/app/data/messaging` trong container, gắn volume bền vững `retail_deploy_data`, tách hẳn thư mục `public`, bổ sung vào quy trình sao lưu `audit/backup.py`).
  - Route BFF riêng `apps/web/src/app/api/v1/messages/attachments/route.ts` kiểm tra Origin CSRF + cookie phiên + giới hạn dung lượng, chuyển tiếp `multipart/form-data` lên FastAPI.
  - FastAPI kiểm tra magic bytes & giải mã thực (`Pillow` với `MAX_IMAGE_PIXELS = 25_000_000` cho JPG/PNG/WebP, mã hóa lại để xóa EXIF/GPS và tạo thumbnail 480px; kiểm `%PDF-` cho PDF; kiểm cấu trúc ZIP/XML cho XLSX/DOCX; kiểm UTF-8 sạch không chứa thẻ script/SVG cho CSV; từ chối tuyệt đối HTML/SVG/EXE).
  - Giới hạn cấu hình hiển thị trước khi tải: tối đa `10 MB`/tệp, `5` tệp và tổng `25 MB`/lượt gửi.
  - Tải xuống và thumbnail đều kiểm tra phiên + tư cách thành viên hiện tại (`403` ngay sau khi rời/bị xóa khỏi nhóm), trả `Content-Disposition: attachment` (download) và `X-Content-Type-Options: nosniff`, `Cache-Control: private, no-store`.
  - Không tự tải URL ngoài để tạo preview (chống SSRF); không gắn nhãn "đã quét virus" vì chưa tích hợp engine diệt virus riêng; không tuyên bố mã hóa đầu cuối (E2EE) — mô tả trung thực bảo vệ bằng HTTPS/TLS khi truyền tải, xác thực phiên `HttpOnly`, kiểm quyền theo hội thoại và lưu trữ nội bộ ngoài thư mục công khai.

---

## 5. Sơ Đồ Bố Cục Giao Diện

1. **Sidebar (`nav-items.ts`):**
   - Đưa **Trao đổi nội bộ (`/messages`)** vào nhóm `Tổng quan` (ngay dưới `Tổng quan`, kèm huy hiệu số tin chưa đọc thực từ realtime store) để chủ doanh nghiệp, quản lý và nhân viên tìm thấy ngay lập tức, phân tách rõ với **Trợ lý phân tích (`/assistant`)**.
   - Đưa **Vận hành chi nhánh (`/branch-ops`)** lên vị trí dễ tiếp cận cho quản lý cửa hàng và chủ doanh nghiệp.
2. **Dashboard (`/dashboard`):**
   - Tự thích ứng vai trò (cùng một route `/dashboard`, không nhân đôi mã nguồn):
     - **Chủ doanh nghiệp / Điều phối:** Giữ trọn bố cục điều hành mới nhất + bổ sung khối tóm tắt cửa hàng cần hỗ trợ & nút mở nhanh `Trao đổi nội bộ` / `Vận hành chi nhánh`.
     - **Quản lý cửa hàng (`branch_manager` / `SCOPED`):** Đầu trang tên cửa hàng + ngày/kỳ + 4 nút nhanh (`Chốt sổ`, `Tạo đề xuất`, `Nhắn chủ doanh nghiệp`, `Xuất báo cáo`) -> Dải KPI cửa hàng -> Biểu đồ xu hướng & cơ cấu/sản phẩm -> **Việc cần làm hôm nay** (gom duy nhất, không lặp) -> Tồn kho & hạn dùng (mốc riêng) -> Đề xuất & Trao đổi gần đây.
     - **Nhân viên cửa hàng (`branch_staff`):** Màn hình tác nghiệp gọn theo đúng quyền (`Đơn bán`, `Sản phẩm & Tồn kho`, `Lịch sử chốt sổ`, `Trao đổi nội bộ`).
3. **Trang Trao đổi nội bộ (`/messages`):**
   - Desktop 3 cột: Danh sách hội thoại (tìm kiếm, lọc Loại/Chưa đọc, tạo chat/nhóm/thông báo) | Vùng tin nhắn (phân ngày, gom tin, reply/quote, reaction, pin bar, tìm trong hội thoại, nút về tin mới nhất, khung nhập đa dòng an toàn bộ gõ tiếng Việt, dán/kéo-thả ảnh/tệp, gắn thẻ nghiệp vụ) | Panel phải bật/tắt (Thông tin nhóm & thành viên, tab Ảnh / Tệp / Thẻ công việc, trợ lý AI tóm tắt/trích việc/soạn nháp theo yêu cầu).
   - Mobile: Chuyển màn hình rõ giữa Danh sách ↔ Hội thoại ↔ Thông tin, thanh nhập tin ghim đáy gọn khi mở bàn phím, không tràn ngang `0px`.
