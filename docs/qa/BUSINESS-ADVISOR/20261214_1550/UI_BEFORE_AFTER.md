# Đối chiếu Giao diện Trước – Sau (`BUSINESS-ADVISOR`, Run ID `20261214_1550`)

> **Ngày kiểm chứng:** 2026-12-14 · **Địa chỉ thực tế:** `http://127.0.0.1:3000` (FastAPI `127.0.0.1:8000`, `9router :20128` bảo toàn nguyên vẹn)
> **Lưu ý trung thực dữ liệu:** Mọi ảnh chụp đều trên nguồn tổng hợp cấu trúc hiện hành (`student_retail_v2_1`, `DEMO_SYNTHETIC_DATA`); **không chèn lô hàng hay sản phẩm lỗ giả vào DB chính** (các kịch bản hàng quá hạn/lỗ gộp/FEFO được kiểm chứng bằng oracle trên schema PostgreSQL cô lập tại `retail_decision_ai_test`).

---

## 1. Bảng so sánh Trước – Sau theo từng vấn đề thực tế

| Hạng mục | Trạng thái TRƯỚC (Baseline) | Trạng thái SAU (`BUSINESS-ADVISOR`) | Bằng chứng ảnh |
| --- | --- | --- | --- |
| **Thanh tab `/analytics` Desktop `1440×900`** | Dải 6 tab ngang cố định `582px` bị thanh cuộn ngang Windows dày che cắt 4 tab cuối (`Đa chiều`, `ABC/XYZ`, `Cầu nối`, `Mùa vụ`, `Chỉ tiêu`). | Rút gọn thành **3 tab chính bọc dòng sạch** (`Cố vấn kinh doanh`, `Sức khỏe doanh nghiệp`, `Đa chiều & kỳ`) + menu thả gọn **`Công cụ chuyên sâu…`** giữ nguyên 100% deep link cũ; `0px` tràn ngang, `0` thanh cuộn ngang. | [before_analytics_1440.png](screenshots/before_analytics_1440.png) → [after_advisor_overview_1440.png](screenshots/after_advisor_overview_1440.png) |
| **Mobile `375×812` trên `/analytics`** | Hai thanh cuộn ngang chồng lên nhau cắt mất chữ trên cả hàng tab và hàng nút hành động. | Thanh điều hướng cấp trên bọc gọn tự nhiên + bộ chọn dropdown thân thiện cảm ứng cho 5 nội dung Cố vấn; **`0px` tràn ngang**, **`0` thanh cuộn ngang chồng chéo**. | [before_analytics_mobile_375.png](screenshots/before_analytics_mobile_375.png) → [after_advisor_mobile_375.png](screenshots/after_advisor_mobile_375.png) |
| **Thẻ điểm `/analytics?tab=health`** | Chuỗi `/ 100 điểm` bị bẻ xuống 3 dòng dọc chật hẹp cạnh chữ số điểm. | Thêm `whitespace-nowrap`, `/ 100 điểm` nằm gọn trên **đúng 1 dòng (`height: 20px`)**, giữ nguyên biểu đồ 6 trụ cột và tái dùng tóm tắt vào Tab 1 Cố vấn. | [before_analytics_health_1440.png](screenshots/before_analytics_health_1440.png) → [after_analytics_health_1440.png](screenshots/after_analytics_health_1440.png) |
| **Lối vào từ `/dashboard`** | Không có khu vực tổng hợp trả lời đồng thời 6 câu hỏi điều hành (bán tốt/chậm, tồn/hạn, lãi gộp, việc nên làm). | Bổ sung 1 dải lối vào gọn **`Cố vấn kinh doanh trực quan`** giữ nguyên chi nhánh, danh mục và khoảng ngày đang lọc khi chuyển sang `/analytics?tab=advisor`; `0px` tràn ngang, giữ nguyên 6 nhóm sidebar đã thu gọn. | [before_dashboard_1440.png](screenshots/before_dashboard_1440.png) → [after_dashboard_1440.png](screenshots/after_dashboard_1440.png) |
| **Tồn kho & Hạn dùng theo lô** | `/inventory` hoàn toàn không có bảng lô, hạn dùng hay luồng ghi nhận lô; chỉ hiển thị tồn tổng hợp. | Bổ sung Migration `20261216_0048` (`inventory_lots`, `inventory_lot_movements`), đối soát FEFO trong cùng giao dịch xuất kho, form nhập từng lô + nhập CSV 2 bước, lối tắt `Lô & hạn dùng` từ `/inventory`, và **Tab 3 `Tồn kho & hạn dùng`** báo trung thực `Chưa có thông tin hạn dùng` (`4.039` đơn vị chưa gắn lô, mốc đánh giá `14/12/2026` tách biệt với kỳ bán `25/10–23/11/2026`). | [before_inventory_1440.png](screenshots/before_inventory_1440.png) → [after_advisor_inventory_1440.png](screenshots/after_advisor_inventory_1440.png) |
| **Sức bán, Tỷ trọng & Ngăn kéo chi tiết** | Phải tự đối chiếu rời rạc nhiều màn hình; dễ hiểu nhầm đơn vị hỗn hợp hoặc mặt hàng bán `0` bị mất do `INNER JOIN`. | **Tab 2 `Sức bán & xu hướng`** xếp hạng trên toàn bộ 120 mặt hàng trước khi phân trang, cảnh báo đơn vị hỗn hợp (`MIXED_UNITS`), biểu đồ xu hướng + cơ cấu danh mục, xuất CSV thật (`co_van_suc_ban_2026-12-14.csv`), và **Ngăn chi tiết mặt hàng** hiển thị đúng mẫu số toàn phạm vi (VD: `Bánh quy bơ 120g`: `270 đơn (14,5%)`, `379 gói`, `160 gói` tồn, `3.790.000 ₫` lãi gộp / `37,7%`), đóng bằng `Escape`. | [after_advisor_sales_and_drawer_1440.png](screenshots/after_advisor_sales_and_drawer_1440.png) |
| **Lãi gộp & Bảo vệ quyền `finance:view_cost`** | Chưa có màn hình riêng đối chiếu tổng lãi gộp / tỷ số tổng biên / biểu đồ thanh có dấu / kiểm soát ẩn giá vốn trực tiếp trong luồng Cố vấn. | **Tab 4 `Lãi gộp`** tính tỷ số tổng chuẩn (`51.369.800 ₫` / `206.799.600 ₫` = `24,84%`, `+0,27 điểm %`), ghi rõ KHÔNG phải lợi nhuận ròng, biểu đồ thanh có dấu; tài khoản `viewer` bị chặn sạch trên API (`403`) và hiển thị màn hình hạn chế quyền sạch sẽ không rò 1 đồng giá vốn. | [after_advisor_profit_1440.png](screenshots/after_advisor_profit_1440.png) · [after_advisor_profit_restricted_1440.png](screenshots/after_advisor_profit_restricted_1440.png) |
| **Việc nên làm & Trợ lý AI chủ động theo ngữ cảnh** | Chưa có bộ giải xung đột tự động (bán tốt vs cận hạn, 0 đơn do hết hàng vs bán chậm) và bảng giải thích AI theo đúng bộ lọc đang xem. | **Tab 5 `Việc nên làm`** phân loại 120 mặt hàng theo bộ quy tắc `advisor-rules-v1.0` có giải thích xung đột, ghi rõ điểm ưu tiên không phải xác suất, tạo bản nháp `DecisionProposal` qua hộp xác nhận. **Bảng Trợ lý AI** gọi **`0` lượt thụ động**, chỉ chạy khi bấm hỏi (đã kiểm live 2 lượt qua `9router`, hậu kiểm số liệu `EvidenceLedger`, cảnh báo stale khi đổi chi nhánh). | [after_advisor_actions_1440.png](screenshots/after_advisor_actions_1440.png) · [after_advisor_ai_live_1440.png](screenshots/after_advisor_ai_live_1440.png) |

---

## 2. Các lỗi thực tế phát hiện khi đọc ảnh chụp lần 1 và đã vá dứt điểm (v2)

1. **Mẫu số tỷ lệ đơn trong ngăn chi tiết (`get_advisor_item_detail`):** Lần chụp đầu hiển thị `270 đơn (100,0%)` do lọc `product_id` trước khi tính `total_distinct_orders`. Đã sửa đọc tổng toàn phạm vi kỳ trước khi chọn sản phẩm -> khớp chính xác **`270 đơn (14,5%)`** (`270 / 1.863`), bổ sung ca kiểm thử hồi quy trong `test_business_advisor_and_lots.py` và chụp xác minh lại v2.
2. **Hiệu ứng `transition-colors` trên 5 nút tab & lịch sử Back/Forward:** Khi chuyển tab nhanh từng xuất hiện khung hình trung gian 2 nút cùng xanh và `router.replace` không đẩy vào lịch sử duyệt. Đã chuyển sang chuyển trạng thái tức thời (`border-primary bg-primary text-white`) và dùng `router.push` cho thao tác đổi `advisor_tab` -> kiểm chứng lại v2 chỉ 1 tab xanh duy nhất và `goBack()` / `goForward()` chuyển đúng `profit ↔ actions`.
3. **Sót cụm tiếng Anh `lead time/MOQ` trên thẻ đề xuất:** Đã thay bằng tiếng Việt thuần *"thời gian giao hàng và lượng đặt tối thiểu"* trong `services/api/app/modules/advisor/rules.py` và xác minh lại v2 (`0` chuỗi `lead time` / `MOQ`).

---

## 3. Đo tràn ngang đa màn hình (`scrollWidth - clientWidth`)

| Khung hình | Route | `scrollWidth - clientWidth` | Ghi chú |
| --- | --- | --- | --- |
| Desktop `1440×900` | `/dashboard`, `/analytics?tab=advisor`, `/analytics?tab=health` | **`0 px`** | Toàn bộ biểu đồ, bảng, drawer, AI panel cân đối |
| Laptop `1280×800` | `/analytics?tab=advisor` | **`0 px`** | 5 tab nội dung nằm gọn 1 hàng, không cắt chữ |
| Tablet `768×1024` | `/analytics?tab=advisor` | **`0 px`** | [after_advisor_tablet_768.png](screenshots/after_advisor_tablet_768.png) |
| Mobile `375×812` | `/analytics?tab=advisor` | **`0 px`** | Dropdown chọn tab gọn gàng, 0 thanh cuộn kép ([after_advisor_mobile_375.png](screenshots/after_advisor_mobile_375.png)) |
| Zoom `200%` (`720×450`) | `/analytics?tab=advisor` | **`0 px`** | Các khối xếp chồng đọc rõ, không chồng đè |
