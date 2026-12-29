# Yêu Cầu Nghiệp Vụ Chưa Xác Nhận & Giả Định Tạm Thời

> **Yêu cầu xác nhận mới — 2026-11-24:** Người dùng muốn xây hệ thống đầy đủ như bản đồ chức năng đã gửi, gồm Dashboard siêu tổng quan theo ảnh, chia bước để giao AI code. [Kế hoạch v4](orchestration/PRODUCT_PLAN_V4.md) và [45 prompt](orchestration/PROMPT_CATALOG_V4.md) ghi phạm vi mục tiêu; [dashboard spec](orchestration/DASHBOARD_OVERVIEW_SPEC_V4.md) phân biệt cấu trúc UI được yêu cầu với số liệu/chính sách chưa xác minh. Không coi 97,4% accuracy, confidence98%, interval95%, H30, sync15phút hoặc số chi nhánh/sản phẩm trong ảnh là business requirement đã được đo/phê duyệt. Định nghĩa compare/calendar/money/store mapping/cost/lead time/tenant/provider vẫn cần đặc tả trước ticket tương ứng; tiếp tục đồ án bằng nguồn tổng hợp đúng provenance.

> **Bản đồ chức năng v3 — 2026-11-24:** Người dùng yêu cầu đối chiếu bản đồ chức năng và chia giai đoạn. [Audit](orchestration/FEATURE_AUDIT_V3.md) và [kế hoạch](orchestration/PRODUCT_PLAN_V3.md) xác định thêm các giả định phải đặc tả: metric ID/version/owner/calendar/time grain/currency/null policy; hợp đồng schema/mapping/late-arrival/freshness SLA; store membership so với namespace provenance; target/horizon/segment readiness; anomaly labels và false-alert policy; scenario assumptions so với causal claim; decision approval/outcome windows; conversation retention/tool ACL/document ACL; usage/cost từ nhà cung cấp; tenant/billing và native mobile nếu triển khai. Danh mục rộng trong tài liệu người dùng là phạm vi để xem xét, không phải mọi mục P3 đã được duyệt code/deploy ngay. Không dùng thiếu REAL_DATA làm blocker đồ án; provenance tiếp tục đúng nguồn. Chưa triển khai những tính năng bổ sung trong lượt kiểm tra/lập kế hoạch.

> **Yêu cầu bổ sung tính năng — 2026-11-24:** Người dùng xác nhận tiếp tục phát triển hệ thống; chưa ưu tiên viết báo cáo bảo vệ. [Lộ trình v2](orchestration/PRODUCT_ROADMAP_V2.md) đề xuất 12 nhóm tính năng, chưa được xem là toàn bộ chi tiết đã phê duyệt. Trước các chặng liên quan phải đặc tả: định danh cửa hàng/kho và mapping nguồn cũ; mốc mở sổ và chính sách âm tồn; quy tắc thuế/giảm giá/làm tròn/thanh toán; giá vốn mở sổ và phương pháp bình quân gia quyền đề xuất; hàng trả/đảo chứng từ; lead time/MOQ/tồn an toàn và hàng giữ chỗ; quyền theo địa điểm và retention hội thoại/khách hàng. Chưa có nghiệp vụ nào trong danh sách mới được triển khai trong lượt lập kế hoạch này. Không yêu cầu REAL_DATA để tiếp tục đồ án, không đổi provenance hoặc số liệu lịch sử để lấp đầu vào thiếu.

> Tài liệu này lưu giữ minh bạch toàn bộ định nghĩa KPI tạm thời, giả định nghiệp vụ và các câu hỏi cần xác nhận với giảng viên hướng dẫn hoặc đơn vị bán lẻ mẫu trước khi triển khai dữ liệu thật và mô hình AI.

> **Phạm vi do người dùng xác nhận — 2026-11-24:** Đây là đồ án sinh viên, hiện chưa có dữ liệu doanh nghiệp. Người dùng muốn tạo dữ liệu tổng hợp có quan hệ nghiệp vụ hợp lý bằng ChatGPT/Python để tiếp tục phát triển, kiểm thử và nghiên cứu dự báo. Không lấy việc có CSV `REAL_DATA` làm điều kiện chặn toàn dự án. Bộ mới vẫn là `DEMO_SYNTHETIC_DATA`, các cơ chế nhu cầu/giá/tồn kho là giả định nghiên cứu; kết quả trên dữ liệu này không chứng minh hiệu năng tại doanh nghiệp và không thay xác nhận yêu cầu của giảng viên. [Brief DATA-GEN-22](orchestration/prompts/DATA-GEN-22-student-realistic-retail-pack.md) mới được soạn, chưa có dữ liệu được tạo/nhập trong lượt này.

---

## 1. Quy Ước Tạm Thời Cho Phase 01 (`DEMO_SYNTHETIC_DATA`)

Các công thức dưới đây đang dùng cho `data/demo_sales.csv` và **chưa phải** định nghĩa kế toán/vận hành chính thức của doanh nghiệp:

| Chỉ số | Quy ước tạm thời Phase 01 | Trạng thái |
|---|---|---|
| Doanh thu dòng | `quantity × unit_price` (VND nguyên) | `DEMO_CONVENTION` |
| Tổng doanh thu | Tổng doanh thu dòng của tất cả bản ghi hợp lệ | `DEMO_CONVENTION` |
| Số đơn hàng | Số lượng `order_id` duy nhất | `DEMO_CONVENTION` |
| Số lượng đã bán | Tổng `quantity` trên các dòng đơn | `DEMO_CONVENTION` |
| Top 5 sản phẩm bán chạy | Xếp hạng theo tổng doanh thu giảm dần (nếu bằng nhau ưu tiên số lượng bán cao hơn) | `DEMO_CONVENTION` |

### 1.1. Giả Định Bổ Sung Ở Phase 02 (Silver Validation)
- **Số lượng âm/bằng 0 (`quantity <= 0`):** Tạm thời bị từ chối ở tầng Silver (`INVALID_QUANTITY`) cho tới khi chốt quy trình xử lý đơn hoàn/trả hàng.
- **Trùng cặp `(order_id, product_id)`:** Tạm thời coi là dòng lặp trong cùng đơn hàng (`DUPLICATE_LINE_ITEM`) và đưa vào `rejected_records.parquet`; nếu dữ liệu POS thực tế cho phép tách nhiều dòng cùng SKU trên một hóa đơn sẽ chuyển sang quy tắc cộng gộp sau khi xác nhận.
- **Đơn giá bằng 0 (`unit_price == 0`):** Tạm giữ ở tập hợp lệ (coi như hàng tặng/khuyến mãi) nhưng ghi nhận cảnh báo `ZERO_PRICE_PROMO_WARNING`.

### 1.2. Ngưỡng Quy Tắc Hỗ Trợ Quyết Định Tạm Thời (`DS-06`, `UNCONFIRMED_ASSUMPTION`)
- Các ngưỡng thống kê tham khảo trong bộ quy tắc `ds-06-v1` là **giả định kỹ thuật ban đầu**, chưa phải ngưỡng vận hành được doanh nghiệp phê duyệt chính thức:
  - `R1 — REVENUE_DECLINE`: giảm `>= 10%` (`change_percent <= -10`) khi cả hai kỳ đủ `observed_days == window_days` (mặc định `7` ngày).
  - `R2 — PRODUCT_REVENUE_CONCENTRATION`: sản phẩm dẫn đầu chiếm `>= 40%` doanh thu kỳ hiện tại.
  - `R3 — CATEGORY_REVENUE_CONCENTRATION`: danh mục dẫn đầu chiếm `>= 60%` doanh thu kỳ hiện tại.
- Câu hỏi mở kèm theo (cần xác nhận ở phase dữ liệu thật):
  15. **Ngưỡng cảnh báo hỗ trợ quyết định theo ngành hàng:** Doanh nghiệp muốn áp dụng ngưỡng cố định (`-10%`, `40%`, `60%`) hay cấu hình ngưỡng riêng theo từng ngành hàng / quy mô cửa hàng / mùa vụ?
  16. **Ràng buộc tồn kho & nhập hàng:** Khi bổ sung dữ liệu tồn kho, giá vốn và `lead_time` từ PostgreSQL/POS, quy tắc ưu tiên gợi ý nhập hàng theo tỷ trọng doanh thu, tốc độ bán bình quân hay điểm đặt hàng lại (`reorder point`)?

---

## 2. Câu Hỏi Nghiệp Vụ Cần Xác Nhận (Open Questions)

### 2.1. Dữ liệu & Định nghĩa KPI Bán Lẻ
1. **Doanh thu gộp vs. Doanh thu thuần:** Doanh thu hiển thị trên Dashboard chính thức có trừ chiết khấu, mã giảm giá, đơn hủy và hàng trả lại không? Có tính trước hay sau thuế VAT? **Trả lời một phần 2026-12-24:** số chính là doanh thu thuần, đã trừ hàng trả lại. Câu hỏi về thuế vẫn mở.
2. **Tiêu chí "Top sản phẩm bán chạy":** Doanh nghiệp ưu tiên xếp hạng theo **Doanh thu**, **Số lượng bán**, hay **Lợi nhuận gộp**?
3. **Đơn vị quản lý cửa hàng / kênh bán:** Hệ thống mục tiêu phục vụ một cửa hàng độc lập hay chuỗi nhiều chi nhánh + kênh trực tuyến? Có cần phân quyền xem dữ liệu theo chi nhánh không?
4. **Thông tin giá vốn & tồn kho:** Dữ liệu thực tế sắp tới có cung cấp giá vốn (`cost_price`), tồn kho đầu kỳ/cuối kỳ và thời gian giao hàng của nhà cung cấp (`lead_time`) không?

### 2.2. Nghiệp Vụ Dự Báo AI & Hỗ Trợ Quyết Định (Phase Sau)
5. **Đối tượng dự báo:** Người quản lý cần dự báo ở cấp độ **tổng doanh thu toàn cửa hàng**, **theo nhóm ngành hàng**, hay **nhu cầu từng SKU theo ngày/tuần**?
6. **Chân trời dự báo (Forecast Horizon):** Khoảng thời gian cần dự báo trước là bao nhiêu ngày (`7 ngày`, `14 ngày`, hay `30 ngày`) để kịp chu kỳ nhập hàng?
7. **Quy tắc hỗ trợ quyết định:** Khi gợi ý nhập hàng hoặc cảnh báo tồn kho thấp, ngưỡng tồn kho an toàn (`safety stock`) được thiết lập cố định theo ngày bán hay tính động theo độ biến động nhu cầu và mức độ phục vụ mong muốn?

### 2.3. Quy Định Vận Hành & Bảo Mật
8. **Vai trò người dùng (RBAC):** Dự án cần tối thiểu những vai trò nào (`Admin`, `Quản lý cửa hàng`, `Nhân viên phân tích`) khi triển khai `auth`?
9. **Nguồn dữ liệu thực tế cho đồ án:** Dữ liệu thử nghiệm ở phase sau sẽ dùng bộ dữ liệu bán lẻ công khai nào (có bản quyền/giấy phép rõ ràng) hay dữ liệu ẩn danh từ doanh nghiệp thực tế?

## 3. Câu hỏi bổ sung từ audit điều phối 2026-11-22

10. **Ngày thiếu và lịch vận hành:** Là ngày không bán, đóng cửa hay mất dữ liệu? Múi giờ/ngày chốt giao dịch nào được dùng? Chưa được tự fill mọi ngày thiếu bằng 0 cho nguồn thật.
11. **Precision tiền tệ:** Ngoại tệ có phần lẻ được lưu/làm tròn thế nào? Backend hiện tổng hợp revenue nguyên; không tự quy đổi sang VND hoặc coi mất phần lẻ là quy tắc đã duyệt.
12. **Nguồn benchmark và khả năng suy rộng:** Benchmark120 ngày là dữ liệu giả lập, gồm ngày đến2026-11-28 sau ngày audit; chỉ là lịch mô phỏng. Nguồn nghiên cứu thật cần giấy phép, provenance và quyền chia sẻ context AI rõ ràng.
13. **Nghiệm thu phương pháp dự báo:** Chốt fixed-origin/rolling-origin, embargo theo H=7, ngưỡng đủ mẫu sau lag/split, xử lý WAPE khi tổng actual=0 và coverage/calibration interval trước khi dùng nhãn RELEASED. Kết quả audit chưa cho phép gọi khoảng80% là đã được kiểm định.
14. **Gemini và dữ liệu được gửi (`AI-12` cập nhật 2026-11-23):** Kỹ thuật Backend chỉ gửi `AiContextSummary` (KPI tổng hợp, tối đa 5 sản phẩm/danh mục, không raw transactions/`order_id`/PII/path) và đã xác minh live trên local gateway (`9router`). Trước khi vận hành production/dữ liệu thật `REAL_DATA`, doanh nghiệp vẫn cần chốt: danh mục trường tổng hợp được phép đưa ra ngoài theo quy định nội bộ, lựa chọn Direct Google API hay gateway quản trị tập trung, hạn mức chi phí/token và ngưỡng rate limit phân tán đa tiến trình.

### 3.1. Giả Định Tạm Thời Cho Nhập & Quản Lý Bán Hàng (`SALES-11`, `UNCONFIRMED_ASSUMPTION`)

Các quy ước dưới đây được áp dụng trong phân hệ **Sales V1** (`docs/SALES_IMPORT.md`) và cần doanh nghiệp xác nhận trước khi vận hành chính thức:

1. **Một namespace nguồn cấu hình mặc định (`default_retail` / `standard_retail_vnd`):** V1 chưa có quản lý nhiều chi nhánh/tenant hoặc bảng cửa hàng riêng; mọi đơn nhập vào cùng môi trường dùng chung không gian định danh `(source_namespace, external_order_id)`.
2. **Đơn giá và doanh thu nguyên đồng VND:** V1 chỉ hỗ trợ tiền tệ `VND` với độ chính xác nguyên đồng (`NUMERIC(18,0)`), từ chối số thập phân lẻ đồng (ví dụ `50000.5`) và mọi ngoại tệ chưa có tỷ giá chính thức.
3. **Không lặp SKU trong một đơn hàng & bất biến lịch sử giao dịch:** Trong một `order_id`, mỗi `product_id` chỉ xuất hiện tối đa 1 dòng; đơn hàng đã nhập không hỗ trợ chỉnh sửa/ghi đè bằng file sau (xung đột nội dung trả `409 ORDER_CONFLICT`). Tên sản phẩm và đơn giá trong `sales_order_items` là ảnh chụp tại thời điểm giao dịch cho tới khi có module danh mục sản phẩm chính thức.
4. **Chưa nhập đơn hoàn trả/hủy và chưa phân tách thuế/chiết khấu:** Giao dịch có trạng thái hủy hoặc `quantity <= 0` bị từ chối ở bước kiểm tra hợp lệ thay vì nhập thành đơn âm.
5. **Phân loại nguồn dữ liệu khi tải CSV:** Tệp tải lên qua `/sales` mặc định gắn phân loại theo cấu hình hệ thống (`DEMO_SYNTHETIC_DATA`) và không tự động nâng cấp thành `REAL_DATA` cho tới khi có nguồn doanh nghiệp thật được xác nhận (`provenance_confirmed_by`).
6. **Xác nhận nguồn từ phía người vận hành (DATA-15):** Việc người dùng chọn cấu hình nguồn và tích xác nhận trên giao diện `/sales` chỉ xác nhận ý định nhập liệu vào `source_namespace` hiện hành; phân loại `REAL_DATA` vẫn chỉ được kích hoạt khi có tệp doanh nghiệp thật và cấu hình quản trị `SALES_DEFAULT_CLASSIFICATION=REAL_DATA` + `SALES_PROVENANCE_CONFIRMED_BY` từ người dùng thật.

### 3.2. Ma Trận Phân Quyền Đề Xuất V1 (`AUTH-16`, `UNCONFIRMED_ASSUMPTION`)

Trước khi doanh nghiệp chốt quy chế phân quyền chính thức (Câu hỏi #8), hệ thống áp dụng 4 vai trò kỹ thuật V1 sau:
- **`admin`** (`is_admin=true`): toàn quyền xem báo cáo, chất lượng dữ liệu, nhập CSV bán hàng, dùng Trợ lý phân tích và quản lý tài khoản / phân quyền / thu hồi phiên thành viên.
- **`manager`**: xem toàn bộ báo cáo, chất lượng dữ liệu, Trợ lý phân tích, xem & nhập/xác nhận CSV bán hàng; không quản lý tài khoản thành viên.
- **`analyst`**: xem báo cáo Tổng quan, Phân tích, Chất lượng dữ liệu, Dự báo, Hỗ trợ quyết định, dùng Trợ lý phân tích và xem sổ đơn hàng bán lẻ; không nhập CSV và không quản lý tài khoản.
- **`viewer`**: chỉ xem các màn hình báo cáo tổng hợp được phép (Tổng quan, Phân tích, Dự báo, Hỗ trợ quyết định) và quản lý tài khoản/phiên cá nhân tại Cài đặt; không nhập/xem chi tiết vận hành bán hàng hay Trợ lý phân tích.
- **Tạo tài khoản khi chưa có Email Service:** Quản trị viên cấp mật khẩu tạm một lần trên giao diện `/settings` (tối thiểu 12 ký tự), thành viên bắt buộc đổi mật khẩu ở lần đăng nhập đầu tiên (`must_change_password=true`).

### 3.3. Giả Định Tạm Thời Cho Danh Mục Sản Phẩm & Tồn Kho (`PRODUCTS-17`, `UNCONFIRMED_ASSUMPTION`)

Các quy ước dưới đây phục vụ phân hệ **Danh mục sản phẩm & Tồn kho V1** và vẫn là giả định kỹ thuật cho tới khi doanh nghiệp xác nhận quy chế vận hành thật:

1. **Giá vốn, điểm đặt hàng lại, tồn kho an toàn và thời gian giao hàng (`cost_price`, `reorder_point`, `safety_stock`, `lead_time`):** Chưa được cung cấp trong dữ liệu bán hàng ban đầu nên ở V1 là trường tùy chọn (`nullable`). Hệ thống không tự suy diễn giá vốn hay công thức tính `safety_stock`/`lead_time`; nhãn "Cần xem xét" trên UI dựa theo điều kiện minh bạch hiện có (hết hàng `on_hand_quantity == 0`, dưới ngưỡng `reorder_point` nếu đã khai báo, hoặc chưa khai báo giá bán/giá vốn).
2. **Tiền tệ & độ chính xác `Decimal` (`NUMERIC(18, 2)`, `VND`):** V1 chỉ hỗ trợ tiền tệ `VND` với tối đa 2 chữ số thập phân (`NUMERIC(18, 2)` trong PostgreSQL, truyền qua API bằng chuỗi `Decimal` chính xác không dùng float); không tự động quy đổi ngoại tệ khi chưa có bảng tỷ giá được phê duyệt.
3. **Không tự trừ/suy ra tồn kho từ doanh thu lịch sử:** Tồn kho `inventory_items.on_hand_quantity` chỉ thay đổi khi có nhập ban đầu hoặc phiếu điều chỉnh tồn kho được `admin`/`manager` xác nhận (`inventory_adjustments`), tuyệt đối không suy ngược tồn kho từ `sales_orders`/`sales_order_items` khi chưa có nghiệp vụ xuất/nhập kho POS đồng bộ.
4. **Ngừng bán (soft-deactivate) thay vì xóa vật lý & bất biến giao dịch Sales cũ:** Thao tác xóa/ngừng kinh doanh chuyển trạng thái sản phẩm sang `INACTIVE` để bảo toàn lịch sử điều chỉnh và đối chiếu đơn hàng; chỉnh sửa tên/giá bán trong `products` không sửa hoặc ghi đè `sales_order_items` lịch sử.
5. **Quyền V1 cho `Sản phẩm & tồn kho`:** `admin` và `manager` có quyền tạo/sửa sản phẩm, import CSV danh mục và điều chỉnh tồn kho; `analyst` và `viewer` chỉ có quyền xem danh mục, tồn kho và lịch sử điều chỉnh.

### 3.4. Giả Định Tạm Thời Cho Hỗ Trợ Quyết Định Dựa Trên Tồn Kho & Dự Báo (`DECISIONS-18`, `UNCONFIRMED_ASSUMPTION`)

1. **Chưa có `safety_stock` và `lead_time` từ nhà cung cấp:** `cost_price`, `reorder_point`, `safety_stock`, `lead_time` tiếp tục được xem là giả định chưa xác nhận từ doanh nghiệp. Vì thiếu `safety_stock`, `lead_time` và MOQ, hệ thống **không tự sinh số lượng đề xuất nhập hàng** (`suggested_order_quantity = null`, hiển thị `"Chưa đủ thông tin để đề xuất"`), chỉ đối chiếu mức tồn kho hiện tại với `reorder_point` đã khai báo (nếu có).
2. **Xử lý ngày thiếu và tốc độ bán bình quân (`avg_daily_units_sold`):** Ngày không có giao dịch trong cửa sổ `7/14/30` ngày không được tự điền `0` cho quy tắc so sánh doanh thu (`R1`). Tốc độ bán bình quân sản phẩm được tính tham khảo trên độ dài cửa sổ (`units_sold_in_window / window_days`) và số ngày đủ bán ước tính (`on_hand_quantity / avg_daily_units_sold`) chỉ mang tính tham khảo tuyến tính, không tính mùa vụ hay biến động nhu cầu từng SKU. Khi `units_sold_in_window == 0`, không chia cho `0` (`estimated_days_of_cover = null`).
3. **Ngưỡng cảnh báo sản phẩm – tồn kho:** Các điều kiện phân loại `HIGH_DEMAND_LOW_STOCK` (tồn kho `<= reorder_point` và `estimated_days_of_cover <= 7` hoặc sản lượng bán `>=` tồn kho hiện có hoặc thuộc nhóm top doanh thu), `SLOW_MOVING_HIGH_STOCK` (`on_hand_quantity > reorder_point * 3` và `units_sold_in_window == 0` hoặc `estimated_days_of_cover >= 60`) là giả định kỹ thuật ban đầu cần doanh nghiệp hiệu chỉnh theo ngành hàng.
4. **Rà soát nội bộ (`decision_alert_reviews`):** Thao tác đánh dấu "Đã xem" / lưu ghi chú chỉ là trạng thái cộng tác nội bộ của `manager`/`admin`, không phải phê duyệt đơn đặt hàng và không làm thay đổi số lượng tồn kho.

Các mục trên là UNCONFIRMED/PROPOSED, không sửa định nghĩa doanh nghiệp hoặc KPI hiện tại. Xem [BUSINESS_DOMAIN](orchestration/BUSINESS_DOMAIN.md) và [SOURCE_OF_TRUTH](orchestration/SOURCE_OF_TRUTH.md) để phân biệt triển khai với yêu cầu được xác nhận.


### 3.5. Lịch quan sát và dự báo tổng doanh thu (FORECAST-19)

- Bằng chứng pack hiện tại chỉ chứng minh calendar của A+B khớp snapshot `snap_22a77a49e9631574ab88` (2025-01-01..2026-11-22, 63 ngày không đơn), không phải một quy tắc chung rằng ngày thiếu luôn là không bán hàng. Nguồn/namespace/snapshot khác phải cung cấp bằng chứng đầy đủ mới được fill 0.
- Nguồn vẫn `DEMO_SYNTHETIC_DATA`; chưa có xác nhận nguồn doanh nghiệp `REAL_DATA`. Chưa dùng kết quả này để cam kết doanh thu, suy nhu cầu từng SKU hoặc tính lượng đặt hàng.
- Chưa có safety_stock, lead_time, MOQ chính thức; forecast tổng thể không thay căn cứ tồn kho và không thay quy tắc nhập hàng đã ghi ở 3.4. Sai số Test còn cao; cần kiểm chứng khi có dữ liệu thực và kỳ đánh giá dài hơn.

### 3.6. Giả Định Tạm Thời Cho Mô Phỏng Phương Án Giá – Sản Lượng – Doanh Thu (`SCENARIO-37`, `UNCONFIRMED_ASSUMPTION`)

1. **Tham số giá/sản lượng do người dùng khai báo — không phải độ co giãn cầu học từ dữ liệu (`is_learned_elasticity = false`):** Trong chế độ `INDEPENDENT_ASSUMPTION`, người dùng nhập trực tiếp mức thay đổi đơn giá (%) và sản lượng (%); trong chế độ `USER_DECLARED_RATIO`, người dùng tự khai báo tỷ số độ nhạy giả định giữa sản lượng và giá (`declared_price_to_volume_ratio` trong `[-5.00, 0.00]`) kèm biến động ngoại sinh. Cả hai đều là giả định mô phỏng để tham khảo kế hoạch, tuyệt đối không diễn giải là mô hình nhân quả hay độ co giãn giá kinh tế lượng đã kiểm định.
2. **Ước tính số đơn hàng ở bước mô phỏng:** Khi người dùng điều chỉnh sản lượng bán, số đơn hàng ước tính được tính tham khảo theo giả định giữ nguyên số lượng sản phẩm trung bình trên mỗi đơn hàng của kỳ nền (`baseline_units / baseline_orders`) và xử lý an toàn trường hợp kỳ nền bằng `0`. Kết quả mô phỏng không phải dự báo cam kết doanh thu và không được ghi thành thực tế dự báo.
3. **Điểm hòa vốn doanh thu gộp & Giới hạn dữ liệu giá vốn/khuyến mãi/tồn kho:** Hệ thống hiện tính mức thay đổi sản lượng tối thiểu cần thiết để tổng doanh thu gộp không giảm (`1 / (1 + ΔGiá%) - 1`), **chưa tính giá vốn hàng bán (COGS), biên lợi nhuận, dòng chiết khấu khuyến mãi chuyên sâu hay điểm đặt hàng từ nhà cung cấp (`lead time`, `MOQ`, sổ kho giao dịch)**. Các kịch bản khuyến mãi (`PROMOTION_CAMPAIGN`) và tồn kho–bổ sung hàng (`INVENTORY_REPLENISHMENT`) được khóa tường minh ở trạng thái chưa sẵn sàng (`409 SCENARIO_CAPABILITY_NOT_READY`) cho tới khi hoàn tất Đợt G (`STOCK-28..FINANCE-31`, `MARKETING-62`).
4. **Đóng băng phiên chụp cho phương án đã lưu:** Mỗi phương án lưu giữ cứng `pinned_snapshot_id`, bộ lọc, bộ số liệu nền và kết quả mô phỏng tại thời điểm lưu; khi có phiên chụp dữ liệu mới hơn, hệ thống gắn cờ thông báo sai khác nguồn để người dùng chủ động tạo phiên bản mới nếu muốn, tuyệt đối không âm thầm thay đổi số liệu phương án đã lưu hoặc ghi vào dữ liệu bán hàng/tồn kho vận hành.

### 3.7. Giả Định Tạm Thời Cho Quy Trình Quyết Định Có Duyệt & Theo Dõi Kết Quả (`DECISION-50`, `UNCONFIRMED_ASSUMPTION`)

1. **Công thức xếp hạng ưu tiên vận hành (`decision-rank-v1.0`):** `priority_score = clamp_[0,100](0.45 * impact_score + 0.35 * urgency_score + 0.20 * evidence_completeness_score - 0.50 * risk_penalty)` bằng số học `Decimal` (`ROUND_HALF_UP`). Trọng số `0,45 / 0,35 / 0,20 / -0,50` là giả định kỹ thuật ban đầu để sắp thứ tự rà soát; điểm số **không phải xác suất thành công**, không thay thế quyết định nghiệp vụ, và luôn công khai các ràng buộc còn thiếu (chưa có giá vốn/biên lợi nhuận từ `FINANCE-31`, chưa có thời gian giao hàng/MOQ từ `PURCHASE-29` và chưa có sổ kho chi tiết từ `STOCK-28`).
2. **Tách biệt đánh dấu đã xem (`ACKNOWLEDGED`) với phê duyệt chính thức (`APPROVED`):** Thao tác đánh dấu "Đã xem" trên bảng cảnh báo (`/api/v1/recommendations/reviews`) vẫn chỉ là ghi chú rà soát nội bộ và **không bao giờ** tự tạo hay phê duyệt đề xuất quyết định (`decision_proposals`). Đề xuất chỉ có hiệu lực sau khi người có quyền `decisions:approve` (`admin` hoặc `manager`) phê duyệt tường minh trên phiên chụp dữ liệu còn khớp (`pinned_snapshot_id == active_snapshot_id`) và phạm vi chi nhánh hợp lệ.
3. **Khóa thực thi tự động với miền chưa có hợp đồng dữ liệu:** Không cho phép nhập hay tự tính số lượng đặt mua hàng (`proposed_purchase_quantity`) khi thiếu `safety_stock`, `lead_time` và `MOQ`. Mọi đề xuất thuộc nhóm `STOCK_REPLENISHMENT_ADVISORY` hoặc `PROMOTION_CAMPAIGN_ADVISORY` buộc giữ chế độ `DRAFT_ONLY_UNSUPPORTED_DOMAIN` (`409 DECISION_ACTION_CAPABILITY_NOT_READY` nếu thử thực thi tự động) cho tới khi hoàn tất Đợt G–H (`STOCK-28..FINANCE-31`, `MARKETING-62`).
4. **Đánh giá kết quả trước–sau chỉ mang tính quan sát (`OBSERVATIONAL_BEFORE_AFTER_ONLY`):** Cửa sổ theo dõi kết quả sau phê duyệt (`7`, `14` hoặc `30` ngày, bắt buộc tách rời sau `baseline_end_date`) chỉ phản ánh biến động quan sát được kèm mức độ tuân thủ thực thi (`adherence_pct`) và danh sách yếu tố nhiễu (`confounders` như ngày nghỉ lịch cửa hàng, thiếu ngày ghi nhận, biến động danh mục/khuyến mãi ngoài). Không khẳng định quan hệ nhân quả từ so sánh trước–sau; thiết kế đối chứng nhân quả/thí nghiệm thuộc phạm vi Prompt 34 (`CAUSAL-64`).

### 3.8. Giả Định Tạm Thời Cho Sổ Kho Giao Dịch, Kiểm Kê & Chuyển Kho (`STOCK-28`, `UNCONFIRMED_ASSUMPTION`)

1. **Mốc mở sổ (`OPENING_CUTOVER`) từ ảnh chụp tồn kho — không trừ lùi `sales_orders` lịch sử:** Số dư mở sổ ban đầu được khởi tạo và đối soát từ bảng ảnh chụp tồn kho hiện hữu (`inventory_location_stocks` / `inventory_items` tại `snapshot_date`), tuyệt đối không trừ ngược lịch sử bán hàng `sales_orders` (`730` ngày) phát sinh trước mốc mở sổ để tránh ghi âm tồn kho hoặc sai lệch quá khứ.
2. **Không bịa giá vốn mở sổ & địa điểm chưa xác định:** Giá vốn lô mở sổ được giữ là `NULL` (`opening_cost_status = 'UNVERIFIED_OPENING_COST'`), còn `Product.cost_price` chỉ được trình bày là giá vốn danh mục tham chiếu cho tới khi hoàn thành nhập mua/giá vốn thực tế ở `PURCHASE-29` và `FINANCE-31`. Nếu tồn kho nguồn có phần chưa gắn cửa hàng/kho cụ thể, hệ thống quy về đơn vị hệ thống `UNKNOWN` (`is_system_unknown = TRUE`) thay vì tự bịa kho hàng mới.
3. **Ranh giới tồn khả dụng, hàng đang chuyển (`in_transit`) và hàng sở hữu:** Hàng đang trên đường chuyển kho (`OUT_IN_TRANSIT` / `inbound_in_transit_quantity`) chưa được cộng vào tồn khả dụng để bán tại kho nhận và không làm tăng tổng hàng sở hữu toàn hệ thống (`tổng sở hữu = tổng khả dụng các kho + tổng hàng đang chuyển`). Chứng từ nhập từ nhà cung cấp chính thức thuộc phạm vi Prompt 27 (`PURCHASE-29`); ở `STOCK-28` chỉ mở phiếu nhận từ chuyển kho nội bộ (`StockTransferReceipt`, `PNK-...`).
4. **Đo lường `F6-05` (Vòng quay tồn kho & tỷ lệ hết hàng):** Tỷ lệ sản phẩm-địa điểm hết hàng hiện tại (`stockout_rate_pct`) được tính trực tiếp trên số dư sổ kho; chỉ số vòng quay tồn kho theo giá vốn (`inventory_turnover_cogs`) được giữ trạng thái chờ dữ liệu giá vốn và xuất bán sổ kho kiểm chứng ở `PURCHASE-29` / `SALES-30` / `FINANCE-31` (`AWAITING_VERIFIED_COST_AND_SALES_LEDGER`).

### 3.9. Giả Định Tạm Thời Cho Nhà Cung Cấp, Đơn Mua Hàng & Nhập Kho (`PURCHASE-29`, `UNCONFIRMED_ASSUMPTION`)

1. **Quy đổi đơn vị nhập sang đơn vị tồn cơ bản (`unit_conversion_factor` nguyên dương):** Mỗi điều khoản `(nhà cung cấp, sản phẩm)` khai báo đơn vị mua (`purchase_unit`), đơn vị tồn cơ bản (`base_stock_unit`) và hệ số quy đổi nguyên dương (`1..100.000`) sao cho mọi bút toán nhập/trả kho trong `stock_balances` và `stock_ledger_entries` luôn chính xác đến từng đơn vị tồn mà không phát sinh sai số làm tròn phân số.
2. **Thời gian giao hàng (`lead_time_days`), MOQ, bội số đặt và `safety_stock_units`:** Các tham số cung ứng này được nhập trực tiếp cho từng cặp `(nhà cung cấp, sản phẩm)` và đính bản chụp vào dòng đơn mua hàng tại thời điểm tạo đơn; hệ thống tuyệt đối không suy ngược `lead_time` hay `MOQ` từ dữ liệu doanh thu lịch sử.
3. **Chính sách nhận hàng (`STRICT_NO_OVER_RECEIPT`), hủy phần còn lại & trả hàng nhà cung cấp:** Duyệt đơn mua (`APPROVED`) chỉ tăng lượng `pending_po_inbound_quantity` và **không** tăng tồn thực có (`on_hand_quantity`); chỉ phiếu nhận hàng đã ghi sổ (`PNM-...`, `POSTED`) mới đồng thời ghi nhận sổ cái `PURCHASE_RECEIPT` và bản chụp giá vốn thực tế `PurchaseCostSnapshot`. Không cho phép nhận vượt (`accepted_base_qty + close_discrepancy_qty <= remaining_base_qty`), thao tác đóng phần còn lại (`CLOSED`) giữ nguyên toàn bộ lịch sử phiếu nhận trước đó, và phiếu trả hàng nhà cung cấp (`THN-...`, `VENDOR_RETURN_OUT`) bị giới hạn bởi số đã nhận tốt chưa trả và lượng tồn khả dụng (`sellable_quantity`) tại kho nhận.
4. **Phân tách giá vốn kiểm chứng với tồn đầu kỳ & ngoài phạm vi công nợ (`UNTRACKED_NO_AP_SCOPE`):** Số lượng tồn từ kỳ mở sổ giữ nguyên trạng thái `UNVERIFIED_OPENING_COST` (không gán `0 VND`) và không bị giá nhập mới ghi đè hồi tố; đồng thời giá vốn danh mục `Product.cost_price` không bị ghi đè âm thầm khi nhận hàng. Do phân hệ công nợ/thanh toán (AP) chưa thuộc phạm vi hiện tại, mọi đơn mua và phiếu nhận khóa cứng `payment_settlement_status = 'UNTRACKED_NO_AP_SCOPE'` và không tự gán trạng thái đã thanh toán.

### 3.10. Giả Định Tạm Thời Cho Đơn Bán Vận Hành Mới, Chiết Khấu – Thuế & Xuất Kho (`SALES-30`, `UNCONFIRMED_ASSUMPTION`)

1. **Tách biệt hoàn toàn lịch sử nhập tệp CSV/XLSX với đơn bán vận hành mới (`OperationalSaleOrder`):** Luồng nhập tệp giao dịch lịch sử (`batch_origin = 'HISTORICAL_FILE_IMPORT'`, `order_origin = 'HISTORICAL_IMPORT'`) tiếp tục chỉ ghi dữ liệu doanh thu/đơn hàng phục vụ đối soát và báo cáo phân tích, **tuyệt đối không tự trừ tồn kho** (`StockBalance` / `StockLedgerEntry`) để không trừ kép lên số dư mở sổ đầu kỳ (`STOCK-28`). Chỉ đơn bán vận hành mới (`HDB-...`, `order_origin = 'OPERATIONAL_POS'`) khi chuyển từ `DRAFT -> CONFIRMED` mới thực hiện xuất kho nguyên tử (`SALE_ISSUE`). Sau khi `CONFIRMED`, đơn bán là bất biến (`409 OPERATIONAL_SALE_IMMUTABLE`); nghiệp vụ khách trả hàng/hoàn tiền thuộc phạm vi Prompt 29 (`FINANCE-31`).
2. **Chính sách chiết khấu, thuế GTGT (VAT) và làm tròn tiền tệ (`VND_INTEGER_HALF_UP`):**
   - Mọi phép tính tiền tệ thực hiện bằng `Decimal` làm tròn `ROUND_HALF_UP` về số nguyên `1 VND` (không dùng số thực dấu phẩy động).
   - Chiết khấu dòng (`NONE | PERCENT | FIXED_AMOUNT`) được trừ trước trên từng dòng; chiết khấu toàn đơn (`NONE | PERCENT | FIXED_AMOUNT`) được phân bổ tỷ lệ theo giá trị dòng sau chiết khấu dòng và điều chỉnh phần dư làm tròn vào dòng dương cuối cùng sao cho `tổng chiết khấu phân bổ == chiết khấu toàn đơn` chính xác tới `1 VND`.
   - **Doanh thu thuần trước thuế (`net_revenue_amount = subtotal_amount - total_discount_amount`)** là chỉ số được đồng bộ sang `SalesOrder` và tầng phân tích Gold để giữ nhất quán 100% với định nghĩa doanh thu của `METRIC-41`; thuế GTGT đầu ra (`tax_mode = 'TAX_EXEMPT_OR_EXCLUDED' | 'VAT_EXCLUSIVE'`, `tax_rate_pct` `0..20%`) được tách riêng thành `tax_amount` và cộng vào tổng thanh toán trên hóa đơn in (`grand_total_amount = net_revenue_amount + tax_amount`).
3. **Phương thức thanh toán thủ công không kết nối ngân hàng trực tuyến (`MANUAL_RECORD_ONLY_NO_LIVE_BANK`):** Các phương thức `CASH_MANUAL`, `BANK_TRANSFER_MANUAL`, `CARD_POS_MANUAL`, `EWALLET_MANUAL` cùng trạng thái `UNPAID_MANUAL | PAID_MANUAL` chỉ là bản ghi thu ngân nội bộ tại quầy; hệ thống tuyệt đối không gọi cổng thanh toán, quẹt thẻ hay chuyển khoản ngân hàng thực tế.
4. **Bán hàng khách lẻ ẩn danh, liên kết chờ mở cho Khách hàng/Chiến dịch & bảo toàn giá vốn khi xuất kho:** Mặc định hỗ trợ bán ẩn danh (`customer_mode = 'ANONYMOUS'`, không ép nhập thông tin định danh cá nhân) đồng thời chuẩn bị trường tham chiếu nhẹ (`external_customer_ref`, `external_campaign_code`) mà không tạo sẵn module rỗng trước `CUSTOMER-38` / `MARKETING-62` và không suy chiến dịch từ chiết khấu `0 VND`. Khi xuất kho `SALE_ISSUE`, hệ thống chỉ ghi nhận `verified_unit_cost_at_issue` nếu lô tồn tại điểm bán có độ phủ giá nhập xác thực đầy đủ (`FULL_VERIFIED`); nếu còn trộn số dư mở sổ chưa xác minh giá vốn thì giữ `NULL` (`UNVERIFIED_OPENING_ONLY` / `PARTIAL_OPENING_UNVERIFIED`) chờ `FINANCE-31` xử lý trung thực.

### 3.11. Giả Định Tạm Thời Cho Trả Hàng Khách, Đảo Giá Vốn Lịch Sử & Lợi Nhuận Gộp (`FINANCE-31`, `UNCONFIRMED_ASSUMPTION`)

1. **Phạm vi trả hàng gắn dòng đơn bán vận hành gốc (`OperationalSaleLine` ở trạng thái `CONFIRMED`):** Chỉ đơn bán vận hành đã xác nhận xuất kho (`HDB-...`) mới được lập phiếu khách trả hàng từng phần hoặc toàn bộ (`THB-...`, kiểm soát chặt không vượt số lượng đã bán `return_quantity_sold <= remaining_returnable_qty_sold` và không hoàn tiền vượt mức khách đã thanh toán `refund_amount <= max_refundable_amount` theo phương pháp bù sai số làm tròn lũy kế `VND_INTEGER_HALF_UP` khớp `1 VND`). Các đơn nhập tệp CSV/Excel lịch sử không phát sinh bút toán xuất kho nên không cho phép nhập trả lại vào tồn kho hiện hành nhằm tránh nhân đôi số dư mở sổ đầu kỳ; mọi bản ghi hoàn tiền đều mang tính ghi nhận thủ công tại quầy (`MANUAL_RECORD_ONLY_NO_LIVE_BANK`).
2. **Tình trạng hàng trả (`RESTOCKABLE` vs `DAMAGED`) và nguyên tắc đảo đúng giá vốn lịch sử:**
   - Hàng còn nguyên vẹn (`RESTOCKABLE`) được nhập lại tồn khả dụng (`CUSTOMER_RETURN_RESTOCK`) và khôi phục vào quỹ giá vốn bình quân gia quyền theo **đúng đơn giá vốn gốc tại thời điểm xuất bán của dòng đơn đó** (`original_unit_cost_base`), tuyệt đối không dùng giá nhập mua hiện hành để sửa ngược lợi nhuận quá khứ hoặc thổi phồng giá trị kho.
   - Hàng hư hỏng/lỗi khi khách trả (`DAMAGED`) được ghi nhận đối ứng hai bút toán kiểm toán (`CUSTOMER_RETURN_DAMAGED_IN` và `CUSTOMER_RETURN_DAMAGE_WRITEOFF`) để giữ nguyên tồn khả dụng tại quầy bằng `0` thay đổi ròng, đồng thời **không** đảo giảm giá vốn hàng bán mà giữ nguyên phần giá vốn đã tiêu hao làm hao hụt hàng trả lỗi (`damaged_return_cost_amount`).
3. **Không gán `0 VND` cho dòng bán thiếu giá vốn & Định giá mở sổ chưa xác định (`UNVERIFIED_OPENING_COST_UNKNOWN`):** Các giao dịch xuất bán từ lô mở sổ đầu kỳ chưa có hóa đơn nhập mua xác thực hoặc từ tệp nhập lịch sử giữ nguyên giá vốn là `NULL` (`NO_VERIFIED_COST` / `PARTIAL_VERIFIED`), tuyệt đối không gán giá vốn bằng `0 VND` làm sai lệch biên lợi nhuận lên `100%`. Tổng giá vốn và tổng lợi nhuận gộp toàn kỳ chỉ hiển thị số tổng hợp toàn phần khi độ phủ giá vốn đạt `100%` (`FULL_VERIFIED`); khi độ phủ một phần, hệ thống tách bạch rõ **phạm vi đã xác thực giá vốn** (`verified_scope_*`) kèm tỷ lệ độ phủ doanh thu (`cost_coverage_revenue_pct`) và phần doanh thu chưa xác thực giá vốn.
4. **Ranh giới Lợi nhuận gộp vận hành vs Lợi nhuận ròng / Kế toán doanh nghiệp:** Chỉ số tính được (`Doanh thu thuần sau hoàn trả - Giá vốn xác thực sau đảo hàng trả tốt`) được định danh nghiêm ngặt là **lợi nhuận gộp vận hành trước chi phí quản lý/bán hàng/tài chính** (`GROSS_PROFIT_PRE_OPERATING_EXPENSE_UNAPPROVED`, `is_net_profit = false`, `is_enterprise_approved_accounting_standard = false`), không gọi là lợi nhuận ròng hay báo cáo tài chính kế toán đã được doanh nghiệp phê duyệt.

### 3.12. Giả Định Tạm Thời Cho Đề Xuất Bổ Sung, Phân Bổ Chuyển Kho – Đặt Mua & Duyệt Tạo Bản Nháp (`REPLENISH-34`, `UNCONFIRMED_ASSUMPTION`)

1. **Vị thế tồn kho hiệu dụng (`inventory_position_qty`) không tính trùng hàng đang về:**
   - Với mỗi cặp `(địa điểm, sản phẩm)` sau khi đã áp dụng Mở sổ đầu kỳ (`STOCK-28`), lượng tồn khả dụng tại quầy là `sellable_qty = on_hand_quantity - reserved_quantity`.
   - Lượng đang về đã xác nhận gồm `inbound_in_transit_qty` (phiếu chuyển kho đã xuất `IN_TRANSIT`/`PARTIALLY_RECEIVED` chưa nhận vào `on_hand_quantity`) và `confirmed_open_po_inbound_qty` (`StockBalance.pending_po_inbound_quantity` đối soát khớp với `remaining_base_qty` của đơn mua `APPROVED`/`PARTIALLY_RECEIVED` — chỉ cộng **một lần**, tuyệt đối không cộng chồng bảng `purchase_order_lines` lên `pending_po_inbound_quantity`). Lượng `outbound_in_transit_quantity` tại kho xuất đã được trừ khỏi `on_hand_quantity` lúc xuất đi nên không trừ lần hai.
   - Các phiếu nháp chưa duyệt/chưa xuất (`DRAFT`/`SUBMITTED` `PurchaseOrder` và `DRAFT` `StockTransfer`) được tách riêng thành `unconfirmed_pipeline_qty` và mặc định tính vào vị thế tồn kho (`include_open_drafts_in_position = true`) để ngăn đề xuất đặt lặp khi đã có phiếu nháp chờ xử lý.
2. **Dự báo nhu cầu sản lượng cùng phạm vi (`UNITS`) & nguyên tắc từ chối đề xuất khi thiếu dữ liệu:**
   - Hệ thống **chỉ** sử dụng dự báo sản lượng (`target_metric = 'quantity'`, đơn vị `UNITS`), **tuyệt đối không lấy dự báo doanh thu (`VND`) chia cho giá bán/AOV và không chia nhỏ dự báo toàn chuỗi xuống SKU theo tỷ trọng doanh thu**.
   - Ở phạm vi toàn chuỗi (`CHAIN_SKU` nhập về một kho đích), hệ thống đọc trực tiếp mô hình dự báo sản lượng mặt hàng đã huấn luyện của `FORECAST-33B` (`scope_type = 'product', target_metric = 'quantity'`) khớp đúng `snapshot_id`/`data_fingerprint`. Ở phạm vi từng cửa hàng (`STORE_SKU`), cửa hàng bắt buộc có ánh xạ kênh bán `VERIFIED` (`ORG-45`) và chuỗi lịch sử sản lượng `(location_id, product_id)` đủ điều kiện kiểm chứng lùi nhân quả (`>= 14` ngày quan sát trong vòng đời và `>= 5` ngày có bán); nếu thiếu ánh xạ kênh, thiếu lịch sử sản lượng, chưa mở sổ kho hoặc thiếu điều khoản nhà cung cấp (`lead_time_days`, `MOQ`, `order_multiple`, đơn giá hợp đồng) khi cần mua ngoài, dòng đó giữ trạng thái `ABSTAINED_MISSING_INPUTS` với `suggested_quantity = null` (không bao giờ gán bằng `0` khi thiếu dữ liệu).
3. **Công thức mức tồn mục tiêu, mức phục vụ giả định (`SL_80 | SL_90 | SL_95`), làm tròn MOQ/bội số và trần ngân sách (`replenish-policy-v1.0`):**
   - Cửa sổ bảo vệ $P = R + L$ (ngày), với $R \in \{7, 14, 30\}$ là chu kỳ rà soát và $L$ là `lead_time_days` trên điều khoản nhà cung cấp (hoặc $L_{\text{trf}} = 1$ ngày cho phần điều chuyển nội bộ). Hệ số an toàn $z \in \{0.8416, 1.2816, 1.6449\}$ ứng với giả định tham khảo `SL_80 / SL_90 / SL_95` (công khai rõ là giả định phân phối sai số thực nghiệm để tính đệm an toàn $\text{SS}_{\text{stat}} = \lceil z \cdot \hat{\sigma}_d \cdot \sqrt{\max(1, P)} \rceil$, không phải cam kết xác suất có hàng tuyệt đối). Tồn an toàn hiệu dụng $\text{SS}_{\text{eff}} = \max(\text{safety\_stock\_units}, \text{SS}_{\text{stat}})$, mức tồn mục tiêu $S = \lceil \hat{D}_P + \text{SS}_{\text{eff}} \rceil$, thiếu hụt thuần $\Delta = \max(0, S - \text{IP})$.
   - Khi bật ưu tiên điều chuyển nội bộ (`allow_internal_transfer_before_buy = true`), chỉ phần tồn dư thực sự vượt ngưỡng tự bảo vệ của kho/cửa hàng cho đi mới được phân bổ điều chuyển (ưu tiên kho trung tâm trước cửa hàng, trừ dần tồn dư khả dụng để không phân bổ trùng một lượng hàng dư cho hai nơi nhận). Phần thiếu còn lại $\Delta_{\text{buy}}$ được quy đổi sang đơn vị mua ($k = \text{unit\_conversion\_factor}$) và làm tròn lên theo `moq_purchase_units` cùng `order_multiple_purchase_units`; khi đặt trần ngân sách `budget_cap_vnd` (`Decimal` đồng nguyên), các dòng mua được phân bổ theo thứ tự điểm ưu tiên giảm dần (`is_probability_of_success = false`) mà vẫn giữ nguyên bội số/MOQ hợp lệ (hạ bậc bội số hoặc hoãn `BUDGET_DEFERRED` nếu không đủ ngân sách cho mức MOQ tối thiểu).
4. **Không tự động đặt hàng (`NO AUTO-ORDER`) & liên kết theo dõi kết quả phi nhân quả:** Mọi kế hoạch bổ sung bắt buộc qua quản lý xem xét/điều chỉnh phiên bản bất biến (`v1 -> v2`) và phê duyệt tường minh (`decisions:approve`); bước sinh chứng từ chỉ tạo bản nháp `PurchaseOrder(status='DRAFT')` và `StockTransfer(status='DRAFT')` có khóa chống trùng `idempotency_key` (tuyệt đối không tự gửi đơn ra nhà cung cấp hay tự trừ tồn kho). Theo dõi kết quả sau phê duyệt đối chiếu tỷ lệ thực thi phiếu nhận (`GoodsReceipt` / `StockTransferReceipt`) và biến động thiếu hàng/sản lượng trước–sau ở chế độ quan sát `OBSERVATIONAL_BEFORE_AFTER_ONLY` (không suy diễn nhân quả trước `CAUSAL-64`).

### 3.13. Giả Định Tạm Thời Cho Khách Hàng, Phân Nhóm Sức Mua (RFM), Cohort & Quyền Riêng Tư (`CUSTOMER-38`, `UNCONFIRMED_ASSUMPTION`)

1. **Định danh khách hàng tùy chọn, không suy diễn từ tên hiển thị & bảo toàn tuyệt đối bán hàng ẩn danh (`ANONYMOUS`):**
   - Giao dịch khách lẻ không định danh (`OperationalSaleOrder.customer_mode = 'ANONYMOUS'` hoặc `SalesOrder` lịch sử không có liên kết mã khách hàng trong `customer_order_links`) được giữ nguyên `100%` là giao dịch ẩn danh. Hệ thống **tuyệt đối không suy diễn hay gom danh tính khách hàng từ `customer_display_label` / tên người mua ghi chú** và **không bao giờ tự sinh khách hàng giả vào các không gian dữ liệu hiện hữu (`student_retail_v2_1`, `default_retail`)**.
   - Tỷ lệ khách quay lại (`returning_customer_rate_pct`), phân nhóm sức mua (RFM) và ma trận giữ chân theo kỳ mua đầu (Cohort) chỉ tính mẫu số trên tập khách hàng đã định danh hợp lệ và chưa từ chối phân tích (`privacy_status = 'ACTIVE'`), đồng thời luôn công khai tỷ trọng đơn hàng đã định danh so với đơn ẩn danh (`identified_order_share_pct`) trên mọi API và thẻ giao diện.
2. **Tách biệt lưu trữ PII chuẩn 3NF, phân quyền che giấu dữ liệu cá nhân & tường lửa chặn gửi PII sang LLM:**
   - Thông tin nhận dạng cá nhân (`full_name`, `phone`, `email`, `address_note`) được tách riêng sang bảng 1–1 `customer_pii_identities`, chỉ hiển thị cho vai trò có quyền `customers:view_pii` (`admin`, `manager` trong đúng phạm vi chi nhánh `ORG-45`); vai trò `analyst` (`customers:view`) chỉ nhìn thấy mã nội bộ ẩn danh (`KH-...`) và chỉ số hành vi, còn `viewer` không truy cập danh bạ cá nhân.
   - Khách hàng có thể từ chối phân tích hành vi (`OPTED_OUT_ANALYTICS` — loại khỏi phân nhóm cá nhân nhưng giữ nguyên đối soát tổng giao dịch) hoặc yêu cầu xóa ẩn danh vĩnh viễn (`ANONYMIZED` — xóa cứng bản ghi `customer_pii_identities`, thay `external_customer_ref` bằng mã băm một chiều không thể khôi phục `ANON-...`); chính sách thời hạn lưu trữ mặc định `inactive_pii_retention_days = 365` ngày là tham số kỹ thuật tạm thời cần doanh nghiệp phê duyệt theo quy định bảo vệ dữ liệu cá nhân.
   - Tuyệt đối không đưa họ tên, số điện thoại, thư điện tử, địa chỉ hoặc mã khách hàng cá nhân vào ngữ cảnh/công cụ của LLM (`app/ai/`); công cụ đọc của trợ lý chỉ nhận thống kê tổng hợp cấp độ phân nhóm đã ẩn danh.
3. **Định nghĩa cửa sổ thời gian, khấu trừ hoàn trả (`FINANCE-31`), xử lý giao dịch đến muộn & quy tắc chấm điểm RFM (`rfm-quantile-v1.0`):**
   - Cửa sổ quan sát mặc định `rfm_window_days = 365` ngày tính lùi từ `as_of_date` (mặc định là ngày giao dịch hợp lệ mới nhất trong phạm vi lọc). Giá trị chi tiêu (`monetary_net_vnd`) là **doanh thu thuần sau khi trừ hoàn trả đã ghi sổ** (`net_revenue_amount - reversed_net_revenue_amount` từ `SalesCustomerReturn`, số nguyên `Decimal` VND); khách hàng có toàn bộ đơn đã hoàn trả `100%` (`monetary_net_vnd == 0`) được tách riêng sang nhóm `RETURNED_ONLY` thay vì xếp vào nhóm sức mua dương.
   - Kỳ mua đầu tiên của khách hàng (`cohort_month = YYYY-MM`) được xác định từ `MIN(order_date)` trên toàn bộ lịch sử hợp lệ tính tới `as_of_date`; khi có giao dịch lịch sử đến muộn (`late-arriving data`) mang ngày mua sớm hơn, kỳ mua đầu và bậc tháng lặp lại (`+0..+11`) tự động cập nhật nhất quán, còn các ô tháng tương lai vượt quá `as_of_date` giữ `NULL` (`is_observed = false`, không gán `0%`).
   - Khi số khách đủ điều kiện $N \ge 5$ và phân phối có phương sai dương, điểm `R, F, M` (`1..5`) tính theo bách phân vị hạng trung điểm bất biến thứ tự dòng (xử lý an toàn các điểm đồng hạng ở `frequency = 1`); khi $1 \le N < 5$, hệ thống chuyển sang chế độ mẫu nhỏ (`SMALL_SAMPLE_FIXED_THRESHOLD`) thay vì ép chia ngũ phân vị sai lệch. Các ngưỡng ngày ngưng mua tham khảo (`at_risk_inactivity_days = 60`, `lapsed_inactivity_days = 120`) là giả định ban đầu cần doanh nghiệp hiệu chỉnh theo chu kỳ mua của ngành hàng.
4. **Ranh giới Giá trị tích lũy lịch sử vs Dự báo mua lại 30 ngày (`F7-03`, `temporal-holdout-30d-v1`):**
   - Hệ thống báo cáo **giá trị chi tiêu ròng thực tế đã ghi nhận** (`realized_net_spend_vnd`, `is_predictive_clv = false`), không tự công bố số tiền CLV dự đoán trọn đời khi chưa có mô hình dòng tiền chiết khấu được doanh nghiệp xác nhận.
   - Đánh giá xác suất mua lại trong `30` ngày tới chỉ kích hoạt khi tập dữ liệu đạt tối thiểu `>= 90` ngày lịch sử, `>= 30` khách định danh trước ngày cắt và đủ lớp nhãn trên cả tập huấn luyện lẫn tập kiểm định lùi theo thời gian (`LogisticRegression` chuẩn hóa đối chứng bắt buộc với `RecencyBaseline` qua chỉ số Brier Score và Log Loss, tuyệt đối không rò rỉ giao dịch sau ngày cắt); khi chưa đủ mẫu, hệ thống từ chối kết luận an toàn (`INSUFFICIENT_HISTORY_FOR_REPURCHASE_MODEL`).




### 3.14. Giả Định Tạm Thời Cho Chiến Dịch Khuyến Mãi, Xung Đột Chiết Khấu & Phân Tích Trước–Trong–Sau (`MARKETING-62`, `UNCONFIRMED_ASSUMPTION`)

1. **Không suy diễn chiến dịch từ chiết khấu `0 VND` & bảo vệ tuyệt đối không gian dữ liệu gốc:**
   - Giao dịch bán hàng chỉ được quy thuộc vào một chiến dịch khi mang mã chiến dịch/mã ưu đãi tường minh (`OperationalSaleOrder.external_campaign_code` khớp `campaign_code` hoặc `coupon_code`) hoặc có bản ghi liên kết tường minh trong `marketing_order_attributions`. Hệ thống **tuyệt đối không suy diễn** đơn hàng phát sinh trong khoảng ngày khuyến mãi hay đơn có giảm giá bằng `0 VND` là đơn thuộc chiến dịch, và **nghiêm cấm tự sinh/backfill chiến dịch giả vào các không gian dữ liệu hiện hữu (`student_retail_v2_1`, `default_retail`)**.
2. **Chính sách kết hợp – xung đột khuyến mãi, giới hạn không âm (`VND_INTEGER_HALF_UP`) & tính bất biến của đơn bán đã xác nhận:**
   - Mọi phép tính chiết khấu thực hiện bằng `Decimal` làm tròn `ROUND_HALF_UP` về đồng nguyên (`1 VND`). Khi nhiều chiến dịch hoặc mã ưu đãi cùng thỏa điều kiện ngày hiệu lực, điểm bán (`ORG-45`), sản phẩm/danh mục, giá trị đơn tối thiểu, hạn mức lượt dùng và nhóm khách hàng (`CUSTOMER-38`), hệ thống giải quyết theo chính sách tường minh:
     - `EXCLUSIVE_NO_STACK`: chiến dịch độc quyền không gộp với bất kỳ chương trình nào khác; nếu có nhiều chương trình độc quyền hoặc trộn độc quyền với chương trình khác, chọn phương án hợp lệ có mức giảm tiền mặt cao nhất (hòa điểm xét theo `priority_rank ASC, campaign_code ASC`).
     - `BEST_DISCOUNT_WINS`: tự động chọn **một** chương trình đem lại số tiền giảm giá toàn giỏ cao nhất mà không cộng dồn.
     - `STACKABLE_CAPPED`: cho phép cộng dồn các chương trình có cùng chế độ cho phép gộp theo thứ tự `priority_rank ASC, campaign_code ASC`, nhưng tổng mức giảm cộng dồn bị khóa cứng bởi trần phần trăm tối đa (`max_stack_discount_pct`, mặc định `50%`, tối đa `100%`) và trần tiền mặt của từng chương trình.
   - **Bất biến không âm:** trên mọi dòng hàng, `chiết khấu dòng + chiết khấu toàn đơn phân bổ <= thành tiền gộp của dòng` (`doanh thu thuần dòng >= 0 VND`, `tổng thanh toán >= 0 VND`). Việc sửa đổi, tạm dừng hoặc kết thúc chiến dịch trong `marketing_*` **không bao giờ sửa ngược bản chụp tiền tệ đã chốt** trên các `OperationalSaleOrder` ở trạng thái `CONFIRMED`.
3. **So sánh Trước – Trong – Sau mang tính quan sát (`OBSERVATIONAL_BEFORE_DURING_AFTER_ONLY`), mẫu số độ phủ & lợi nhuận gộp theo độ phủ giá vốn (`FINANCE-31`):**
   - Với chiến dịch diễn ra trong `[start_date, end_date]` có độ dài $L = (\text{end\_date} - \text{start\_date}) + 1$ ngày, hệ thống đối chiếu ba cửa sổ có **cùng độ dài $L$ ngày**: kỳ trước `[start_date - L, start_date - 1]`, kỳ trong chiến dịch `[start_date, end_date]` và kỳ sau `[end_date + 1, end_date + L]`. Nếu dữ liệu thực tế chưa phủ hết kỳ trong hoặc kỳ sau, hệ thống đánh dấu rõ `PARTIAL_OBSERVED` / `NOT_YET_OBSERVED` thay vì gán `0 VND` cho ngày chưa quan sát.
   - Mọi báo cáo công khai đồng thời hai mẫu số: **tổng giao dịch trong phạm vi tiếp cận** (`exposed_scope_orders` — toàn bộ đơn thuộc cửa hàng và ngành hàng/sản phẩm mục tiêu trong kỳ) và **giao dịch gắn mã chiến dịch** (`attributed_orders`), từ đó tính tỷ lệ áp dụng mã (`redemption_rate_pct`) minh bạch.
   - Doanh thu đánh giá đã trừ hoàn trả khách hàng (`SalesCustomerReturn`), còn lợi nhuận gộp và đóng góp ròng sau chi phí chiến dịch (`fixed_campaign_cost_vnd + variable_cost_per_order_vnd * attributed_orders`) tuân thủ nghiêm ngặt quy tắc giá vốn của `FINANCE-31`: **không bao giờ gán giá vốn `0 VND` cho dòng thiếu giá vốn xác thực**; tổng lợi nhuận ròng chiến dịch chỉ xuất số toàn phần khi độ phủ giá vốn đạt `FULL_VERIFIED`, ngược lại giữ `NULL` cho phần chưa xác thực và tách riêng phạm vi đã xác thực (`verified_scope_*`).
   - **Ranh giới nhân quả:** chênh lệch trước – trong – sau được gắn cờ cứng `attribution_mode = 'OBSERVATIONAL_BEFORE_DURING_AFTER_ONLY'`, `is_causal_uplift = false` (tuyệt đối không gọi biến động trước–sau bị nhiễu bởi mùa vụ/xu hướng là tác động nhân quả; ước lượng độ co giãn giá và tác động nhân quả có nhóm đối chứng được tách riêng cho bước `34 CAUSAL-64`).
4. **Dữ liệu lịch sử giá – phân bổ cho nghiên cứu kế tiếp & khóa cứng không tự động gửi thông điệp khách hàng (`NO_AUTO_CUSTOMER_DELIVERY`):**
   - Bảng dữ liệu ngày–điểm bán–sản phẩm kết hợp lịch sử giá niêm yết (`ProductPriceList`, `ProductPriceAudit` từ `PRODUCT-57`), đơn giá thực thu, độ sâu chiết khấu và trạng thái chiến dịch hoạt động được xuất cấu trúc chuẩn không rò rỉ tương lai để làm đầu vào cho nghiên cứu độ co giãn/nhân quả (`34 CAUSAL-64`).
   - Toàn bộ chiến dịch khóa cứng `delivery_execution_mode = 'NO_AUTO_CUSTOMER_DELIVERY'`; hệ thống **tuyệt đối không tự động gửi thư điện tử, tin nhắn SMS hay thông báo quảng cáo tới khách hàng** khi chưa có cấu hình nhà cung cấp và phê duyệt vận hành riêng của người dùng.

### 3.15. Giả Định Tạm Thời Cho Luật Mua Kèm Giỏ Hàng, Gợi Ý Sản Phẩm Cá Nhân Hóa & Đánh Giá Tách Mốc Thời Gian (`RECOMMEND-63`, `UNCONFIRMED_ASSUMPTION`)

1. **Tách bạch hoàn toàn cảnh báo vận hành quy tắc (`DS-06`) với hệ thống gợi ý mặt hàng (`RECOMMEND-63`):**
   - Module `services/api/app/modules/recommendations/` (`/api/v1/recommendations/overview`, `/api/v1/recommendations/reviews`) được giữ nguyên làm phân hệ cảnh báo hỗ trợ quyết định quy tắc thống kê (`DS-06`), **tuyệt đối không bị ghi đè hoặc gọi nhầm là hệ thống gợi ý cá nhân hóa**.
   - Hệ thống gợi ý mặt hàng được triển khai độc lập tại `services/api/app/modules/product_recommender/` (`/api/v1/product-recommender/*`) và giao diện `/product-recommendations` với chế độ `SUGGESTION_ONLY_NO_AUTO_TRANSACTION` (chỉ đề xuất có giải trình liên kết danh mục sản phẩm, **chưa tự động thêm vào hóa đơn bán hay tự động đặt mua hàng**).
2. **Ranh giới gợi ý theo giỏ hàng không cần định danh vs Gợi ý cá nhân hóa bắt buộc mã khách hàng hợp lệ & đồng thuận (`CUSTOMER-38`):**
   - **Luật kết hợp giỏ hàng (`A -> B`), mua kèm (`Cross-sell`) và gợi ý nâng cấp cùng ngành hàng (`Up-sell`):** tính trực tiếp từ tập mặt hàng cùng xuất hiện trên một đơn bán hợp lệ (đơn lịch sử `SalesOrder` không trùng đơn POS và đơn vận hành `OperationalSaleOrder` `CONFIRMED` sau khi trừ số lượng hoàn trả `SalesCustomerReturn`), **hoàn toàn không yêu cầu `customer_id`** để phục vụ 100% đơn khách lẻ ẩn danh.
   - **Gợi ý cá nhân hóa (`Collaborative / Content-based / Hybrid`):** bắt buộc truyền `customer_id` hợp lệ thuộc đúng phạm vi chi nhánh `ORG-45` (`422 PERSONALIZED_REQUIRES_CUSTOMER_ID` nếu để trống). Nếu khách hàng đã từ chối phân tích (`consent_status = 'OPTED_OUT'` hoặc `privacy_status != 'ACTIVE'`), hồ sơ đã ẩn danh vĩnh viễn (`ANONYMIZED`), hoặc chính sách không gian dữ liệu tắt phân tích hành vi, hệ thống chặn cứng `409 PERSONALIZATION_CONSENT_BLOCKED`. Dịch vụ gợi ý tuyệt đối không đọc bảng kho thông tin liên hệ `customer_pii_identities`.
3. **Ngưỡng mặc định cho luật mua kèm, nâng cấp giá trị, đa dạng hóa danh mục (MMR) & xử lý mặt hàng/khách hàng mới (`Cold-start`):**
   - Các tham số khởi tạo trên `recommender_policies` (`min_pair_support_count = 3` đơn đồng xuất hiện, `min_confidence = 0.05`, `min_lift = 1.05`, tỷ lệ giá gợi ý nâng cấp cùng danh mục `1.10x .. 2.50x` đơn giá mặt hàng gốc, hệ số cân bằng độ liên quan – đa dạng `mmr_diversity_lambda = 0.70`, `default_top_k = 5`, `lookback_days = 365`, ưu tiên lọc bỏ mặt hàng hết tồn khả dụng `exclude_out_of_stock = true` khi cửa hàng đã mở sổ kho `STOCK-28`) là cấu hình kỹ thuật mặc định có thể điều chỉnh qua API quản trị, chưa phải định mức thương mại đã được doanh nghiệp phê duyệt.
   - Chỉ số `lift` của luật kết hợp giỏ hàng $\text{lift}(A \to B) = \frac{P(A \cap B)}{P(A)P(B)}$ được giải thích rõ trên giao diện là **hệ số đồng xuất hiện thống kê trong cùng hóa đơn**, **tuyệt đối không tuyên bố là mức tăng doanh thu nhân quả (`is_causal_lift = false`)**.
   - Khi mặt hàng gốc mới mở bán chưa đủ số đơn mua kèm hoặc khách hàng mới chưa có lịch sử giao dịch, hệ thống chuyển minh bạch sang chế độ khởi đầu lạnh (`COLD_START_COMPLEMENTARY_POPULARITY` / `COLD_START_POPULAR_DIVERSIFIED`) đa dạng hóa theo ngành hàng thay vì trả kết quả rỗng hoặc bịa điểm tương đồng.
4. **Đánh giá ngoại tuyến tách mốc thời gian nghiêm ngặt (`TEMPORAL_CHRONOLOGICAL_SPLIT_V1`) & không giả mạo tỷ lệ nhấp/chuyển đổi trực tuyến:**
   - Mọi đợt đánh giá `Top-K` (`Precision@K`, `Recall@K`, `HitRate@K`, `NDCG@K`, độ phủ danh mục, độ đa dạng ngành hàng) bắt buộc chia tập huấn luyện `order_date <= cutoff_date` và tập kiểm tra `order_date > cutoff_date` không chồng lấn thời gian, đối chứng bắt buộc với tối thiểu 2 phương pháp cơ sở (`popularity_baseline`, `category_complement_baseline`).
   - Hệ thống hiện là nền tảng phân tích & vận hành nội bộ tại quầy (chưa có cổng thương mại điện tử theo dõi lượt hiển thị/nhấp chuột của người tiêu dùng cuối), nên khóa cứng `online_ctr_status = 'NOT_TRACKED_NO_STOREFRONT_TELEMETRY'` và `online_conversion_lift_status = 'NOT_CLAIMED_OFFLINE_EVAL_ONLY'`; phản hồi `HELPFUL | NOT_RELEVANT | DO_NOT_PAIR` được ghi nhận trung thực là **đánh giá nghiệp vụ của nhân viên/quản lý nội bộ**.


### 3.16. Giả Định Tạm Thời Cho Thiết Kế Thử Nghiệm Đối Chứng, Ước Lượng Tác Động Nhân Quả & Đánh Giá Hiệu Quả Quyết Định (`CAUSAL-64`, `UNCONFIRMED_ASSUMPTION`)

1. **Không giả mạo phân bổ ngẫu nhiên hoặc tác động thực tế của doanh nghiệp & bảo vệ không gian dữ liệu gốc:**
   - Một nghiên cứu chỉ được phép chạy bộ ước lượng thử nghiệm ngẫu nhiên (`RANDOMIZED_AB`) khi có bằng chứng phân bổ ngẫu nhiên tường minh (`EXPLICIT_RANDOMIZED_ASSIGNMENT` hoặc gói nghiên cứu có hạt giống tái lập `SYNTHETIC_SEEDED_RESEARCH` gắn nhãn `DEMO_SYNTHETIC_DATA`, `is_demo = true`). Khi dữ liệu chỉ là lịch sử vận hành quan sát không phân bổ ngẫu nhiên (`QUASI_EXPERIMENTAL_OBSERVED`), hệ thống chặn cứng ước lượng A/B ngẫu nhiên (`409 RANDOMIZATION_EVIDENCE_MISSING`) và yêu cầu sử dụng thiết kế có kiểm tra giả định quan sát (`DIFFERENCE_IN_DIFFERENCES`, `PROPENSITY_DOUBLY_ROBUST`, `PRICE_ELASTICITY_PANEL`).
   - Tuyệt đối không tự gán lùi (`backfill`) nhãn thử nghiệm tổng hợp vào các không gian dữ liệu chuẩn lịch sử (`student_retail_v2_1`, `default_retail` -> `409 LEGACY_NAMESPACE_BACKFILL_FORBIDDEN`).
2. **Tách biệt dải dự báo chuỗi thời gian với khoảng ước lượng tác động nhân quả (`uses_forecast_band_as_effect_ci = false`):**
   - Khoảng dự báo doanh thu/sản lượng (`ForecastRepository` / `ScopedForecastRepository` conformal prediction band) là khoảng bất định của giá trị dự báo chuỗi thời gian, **tuyệt đối không bao giờ được dùng làm khoảng tin cậy của tác động nhân quả**. Mọi khoảng ước lượng tác động trên `/api/v1/experiments/*` và khối `D20` trên `/dashboard` được tính độc lập từ sai số chuẩn của bộ ước lượng nhân quả tương ứng (Welch-Neyman + giảm phương sai hiệp biến kỳ trước, sai số chuẩn gộp cụm của chênh lệch kép, hoặc hàm ảnh hưởng Doubly Robust AIPW) và khóa cứng bằng ràng buộc CSDL `uses_forecast_band_as_effect_ci IS FALSE`.
3. **Ngưỡng kiểm định giả định mặc định, kiểm soát đa kiểm định & độ nhạy yếu tố nhiễu ẩn:**
   - Các tham số kiểm định kỹ thuật mặc định (`alpha = 0.05`, lực thống kê mục tiêu `power_target = 0.80`, ngưỡng phát hiện lệch tỷ lệ phân bổ mẫu `srm_p_value < 0.001`, ngưỡng cân bằng hiệp biến kỳ trước `|SMD| <= 0.10`, vùng trùng lặp điểm xu hướng `propensity in [0.05, 0.95]` tối thiểu `>= 60%` mẫu, kiểm định xu hướng song song kỳ trước `parallel_trends_p_value >= 0.05`, hiệu chỉnh đa kiểm định `HOLM_BONFERRONI` khi đánh giá đồng thời nhiều chỉ số phụ hoặc nhiều phân khúc khách hàng, và chỉ số độ nhạy nhiễu ẩn `E-value` cho nghiên cứu quan sát) là quy ước thống kê tiêu chuẩn phục vụ đồ án, cần bộ phận phân tích của doanh nghiệp hiệu chỉnh theo khẩu vị rủi ro từng ngành hàng.
4. **Đo lường hiệu quả chính sách & quyết định có khấu trừ hoàn trả (`FINANCE-31`) và chi phí chiến dịch (`MARKETING-62`):**
   - Khi đối chiếu hiệu quả đề xuất quyết định (`DECISION-50`) hoặc chính sách nhắm chọn ưu đãi theo phân khúc khách hàng (`CUSTOMER-38`), chỉ tiêu doanh thu ròng đã khấu trừ hoàn trả khách hàng và chỉ tiêu đóng góp lợi nhuận gộp tuân thủ quy tắc giá vốn xác thực (`NULL` khi thiếu giá vốn nhập kho, không bao giờ gán giá vốn `0 VND`), đồng thời chỉ xuất báo cáo đánh giá để con người phê duyệt — không tự động thay đổi giá bán hay tự động triển khai chiến dịch.


### 3.17. Giả Định Tạm Thời Cho Đối Chiếu Dự Báo Đa Cấp, Thực Nghiệm Phân Vị/Cầu Ngắt Quãng/Kết Hợp & Giải Thích Phi Nhân Quả (`FORECAST-65`, `UNCONFIRMED_ASSUMPTION`)

1. **Cấu trúc phân cấp nhất quán cộng gộp (`total -> category -> store -> SKU`) & xử lý kênh chưa ánh xạ (`ORG-45`):**
   - Với chỉ tiêu cộng gộp tuyến tính theo dòng giao dịch (`revenue` bằng VND và `quantity` bằng đơn vị bán), cây phân cấp 4 tầng `Toàn hệ thống -> Danh mục ngành hàng -> Cửa hàng/Chi nhánh (kèm nhóm kênh chưa xác minh ánh xạ nếu có) -> Mặt hàng` thỏa mãn đẳng thức bảo toàn tổng tại mọi bước dự báo $h \in \{1..H\}$. Nếu không gian dữ liệu còn kênh bán chưa có ánh xạ `VERIFIED` sang `OrgLocation`, doanh thu/sản lượng của các kênh đó được tách minh bạch vào nút phần dư `UNMAPPED_CHANNELS` ở cấp toàn chuỗi (chỉ hiển thị cho tài khoản `ALL_LOCATIONS`, tuyệt đối không gán nhầm cho chi nhánh bất kỳ và không tự xóa làm lệch tổng hệ thống).
   - Với chỉ tiêu `order_count` (`COUNT(DISTINCT order_id)`), do một hóa đơn nhiều mặt hàng có thể trải qua nhiều sản phẩm và danh mục khác nhau ($\sum_p \text{orders}(p) \ge \text{orders}(\text{total})$), hệ thống **chỉ thực hiện đối chiếu cộng gộp `order_count` theo trục cửa hàng/kênh bán rời nhau**, và đánh dấu `NON_ADDITIVE_ACROSS_ITEMS` đối với phân rã mặt hàng/danh mục thay vì ép chia tỷ lệ làm sai bản chất số đơn hàng.
   - Phương pháp đối chiếu được chọn (`BOTTOM_UP`, `TOP_DOWN_PROPORTIONS`, `MINT_WLS_VARIANCE`) được quyết định nghiêm ngặt trên cửa sổ kiểm chứng (`Validation`) theo sai số tổng hợp đa cấp, sau đó chiếu không âm và làm tròn bảo toàn phần dư lớn nhất (Hamilton rounding) để độ lệch cộng gộp sau đối chiếu đạt `0` đơn vị/VND.
2. **Chính sách tách biệt thực nghiệm, hàm mất mát chuyên biệt & gắn nhãn `NOT_VALIDATED` trung thực (`F17-11`):**
   - Bốn nhánh nghiên cứu nâng cao được tách rời độc lập, không gộp chung thành tuyên bố "mọi thuật toán nâng cao đều vượt phương pháp cơ sở":
     - `QUANTILE_PROBABILISTIC`: dự báo phân vị $q_{10}, q_{50}, q_{90}$ (`80%` dải trung tâm) được chấm bằng hàm mất mát Pinball trung bình, độ rộng khoảng và độ phủ thực nghiệm trên tập kiểm tra độc lập, kèm bước sắp xếp đơn điệu bắt buộc bảo đảm `0 <= q10 <= q50 <= q90` (`0` điểm cắt chéo sau hiệu chỉnh).
     - `INTERMITTENT_SPARSE`: các phương pháp `CrostonClassic`, `CrostonSBA`, `TSB` (Teunter–Syntetos–Babai có suy giảm xác suất phát sinh cho mặt hàng giảm cầu) được đối chứng với `Naive`, `SeasonalNaive`, `MovingAverage` trên nhóm chuỗi `intermittent` / `lumpy` / `low_count_sparse` (`ADI >= 1.32` hoặc mật độ ngày bán thấp); nếu phạm vi đang lọc không có chuỗi ngắt quãng đủ ngày quan sát, nhánh này trả trạng thái `NOT_VALIDATED`.
     - `COLD_START_SHORT_HISTORY`: mặt hàng hoặc đơn vị mới mở bán có số ngày quan sát nhỏ hơn ngưỡng tối thiểu của giao thức (`< 93` ngày với `H=7`, `< 125` ngày với `H=14`, `< 231` ngày với `H=30`) được gắn cứng `validation_status = 'NOT_VALIDATED'` đối với chính chuỗi đó (tuyệt đối không tuyên bố đã kiểm định hoàn chỉnh); ước lượng thu hẹp thực nghiệm theo tốc độ bán trung vị cùng danh mục (`Shrinkage Prior`) chỉ được cung cấp như giá trị tham chiếu ban đầu có cảnh báo rõ, còn đánh giá sai số chỉ chạy trên thực nghiệm cắt ngắn lịch sử có kiểm soát của các mặt hàng trưởng thành cùng danh mục khi đủ cỡ mẫu (`>= 5` mặt hàng).
     - `VALIDATION_WEIGHTED_ENSEMBLE`: trọng số tổ hợp lồi ($\sum w_m = 1, w_m \ge 0$) giữa nhóm đối chứng cơ sở và học máy (`Ridge`, `HistGradientBoosting`) được tối ưu duy nhất trên dự báo ngoài mẫu của tập `Validation`; nếu một phương pháp đơn lẻ hoặc baseline đạt sai số `Validation` thấp hơn hoặc bằng tổ hợp, phương pháp đơn lẻ đó vẫn giữ vai trò phương án chính thức.
3. **Giải thích mức đóng góp yếu tố dự báo phi nhân quả (`is_causal_claim = false`) & giám sát độ lệch theo phân khúc (`F17-12`):**
   - Khi gói `shap` không được cài đặt trong môi trường Python chuẩn của dự án để tránh phình phụ thuộc không cần thiết, hệ thống công bố minh bạch trạng thái công cụ (`STANDARDIZED_LINEAR_AND_PERMUTATION`) và tính mức đóng góp đặc trưng bằng hệ số chuẩn hóa chính xác cho hồi quy điều chuẩn kết hợp hoán vị ngoài mẫu (`Permutation Importance` theo mức tăng sai số tuyệt đối trên cửa sổ kiểm chứng) cho mô hình học máy, hoặc chỉ rõ phụ thuộc trễ tất định cho phương pháp cơ sở.
   - Mọi kết quả đóng góp đặc trưng trên CSDL, API, công cụ trợ lý AI và giao diện `/forecasting` + `/dashboard` (`D05`, `D06`, `D12`) bị khóa cứng `is_causal_claim = false` — chỉ phản ánh tương quan dự báo lịch sử, **tuyệt đối không được diễn giải là tác động nhân quả**.
   - Độ lệch có dấu được định nghĩa thống nhất là $\text{Signed Error} = \hat{y} - y$ (dương = dự báo cao hơn thực tế, âm = dự báo thấp hơn thực tế); ngưỡng cảnh báo lệch một chiều theo phân khúc mặc định `|signed_bias_pct| >= 10%` là tham số kỹ thuật tạm thời cần doanh nghiệp hiệu chỉnh theo chi phí tồn kho dư thừa so với chi phí đứt hàng của từng ngành hàng.


### 3.18. Giả Định Tạm Thời Cho Mô Phỏng Monte Carlo, Tối Ưu Hóa Ngân Sách – Tồn Kho Đa Mục Tiêu & Đề Xuất Điều Chỉnh Rủi Ro (`SIMULATION-66`, `UNCONFIRMED_ASSUMPTION`)

1. **Giả định phân phối xác suất, ma trận tương quan Copula & hạt giống tái lập tất định (`F20-03`, `F19-02`):**
   - Mọi lượt chạy Monte Carlo sử dụng bộ sinh số giả ngẫu nhiên `PCG64` với hạt giống nguyên tường minh `random_seed` (`1..2.147.483.647`, mặc định `42`) và số kịch bản `num_trials` (`200..10.000`, mặc định `2.000`). Chạy lại trên cùng phiên chụp dữ liệu (`pinned_snapshot_id`), cùng hạt giống và cùng bộ tham số luôn cho kết quả bách phân vị, `VaR 95%`, `CVaR 95%` và thứ hạng độ nhạy trùng khớp tuyệt đối (`100%`).
   - Bốn họ phân phối hỗ trợ cho biến động cầu, đơn giá thực thu, đơn giá vốn và độ trễ giao hàng (`NORMAL_TRUNCATED`, `LOGNORMAL`, `TRIANGULAR`, và `EMPIRICAL_BOOTSTRAP` khi chuỗi ngày lịch sử của lát cắt có tối thiểu `>= 14` ngày quan sát) đều được chặn dưới tại biên vật lý không âm (`sản lượng >= 0`, `đơn giá >= 0`, `giá vốn >= 0`, `độ trễ giao hàng >= 0 ngày`).
   - Tương quan đồng thời giữa các biến ngẫu nhiên (`corr_price_demand`, `corr_cost_price`, `corr_demand_lead_time`) được mô hình hóa bằng Gaussian Copula (`Cholesky`); nếu ma trận tương quan người dùng nhập không xác định dương bán phần (ví dụ các hệ số tương quan mâu thuẫn toán học), hệ thống từ chối `422` thay vì tự sửa ngầm. Hệ số tương quan mặc định được gắn nhãn rõ là **giả định do người dùng khai báo** (`USER_DECLARED_CORRELATION`), chỉ gắn liên kết thực nghiệm khi người dùng neo vào một lượt phân tích `CAUSAL-64` hợp lệ.
   - Các chỉ số `downside_prob_pct` và `threshold_attainment_prob_pct` được công bố tường minh trên giao diện là **tỷ lệ kịch bản mô phỏng dưới phân phối giả định**, không phải xác suất cam kết xảy ra ngoài thực tế.
2. **Chặn tuyệt đối tối ưu hóa trên giá vốn / thời gian giao hàng giả không khai báo & kiểm định tập khả thi (`F6-08`, `F20-04`):**
   - Trong bài toán tối ưu phân bổ tồn kho – ngân sách mua hàng & khuyến mãi, hệ thống chỉ lấy đơn giá mua/giá vốn từ điều khoản nhà cung cấp đang hiệu lực (`SupplierProductTerm.contract_unit_price` quy đổi theo `unit_conversion_factor`) hoặc giá vốn bình quân gia quyền đã xác thực (`SaleLineCostSnapshot` / `StockBalance`), và chỉ lấy thời gian giao hàng (`lead_time_days`), mức đặt tối thiểu (`MOQ`), bội số đặt hàng từ `SupplierProductTerm`.
   - Mặt hàng thiếu giá vốn xác thực hoặc thiếu điều khoản thời gian giao hàng bị đưa vào danh sách loại trừ minh bạch (`EXCLUDED_MISSING_INPUTS`), **tuyệt đối không tự gán giá vốn `0 VND`, biên lợi nhuận giả định hay thời gian giao hàng mặc định ngầm**. Chỉ khi người lập phương án chủ động nhập bảng tham số giả định tường minh (`declared_overrides`), dòng đó mới được tính toán và bắt buộc mang nhãn nguồn `USER_DECLARED_ASSUMPTION`.
   - Trước và sau khi gọi bộ giải quy hoạch nguyên hỗn hợp `scipy.optimize.milp` (HiGHS), hệ thống kiểm tra toàn bộ ràng buộc (`số lượng >= 0`, `tổng chi <= budget_cap_vnd`, `tổng đơn vị <= max_capacity_units`, `MOQ` & bội số đặt hàng, bảo toàn tồn dư kho nguồn điều chuyển và ngưỡng tỷ lệ đáp ứng tối thiểu `mandatory_min_fill_rate_pct`). Khi không tồn tại nghiệm thỏa mãn đồng thời các ràng buộc, hệ thống trả trạng thái tường minh `INFEASIBLE_EMPTY_SET` kèm ngân sách/sức chứa tối thiểu cần thiết để mở tập khả thi — không bao giờ trả nghiệm vi phạm ràng buộc.
3. **Đối chứng bắt buộc với chính sách cơ sở đơn giản & vòng khép kín không tự thực thi (`PROPOSAL_ONLY_NO_AUTO_EXECUTION`):**
   - Mọi phương án tối ưu khả thi được chấm đối chứng trên cùng ma trận kịch bản Monte Carlo với chính sách `DO_NOTHING_BASELINE` (`giữ nguyên vị thế tồn hiện tại`) và `SIMPLE_SHORTAGE_PRIORITY_POLICY` (`phân bổ tuần tự theo thiếu hụt ròng đến hết ngân sách`). Hàm hữu ích điều chỉnh rủi ro Mean–CVaR $U_\lambda = \mathbb{E}[Y] - \lambda \cdot \max(0, \mathbb{E}[Y] - \text{CVaR}_{95}(Y))$ sử dụng hệ số khẩu vị rủi ro tạm thời $\lambda \in \{0.0, 0.5, 1.0\}$ (`Ưu tiên kỳ vọng`, `Cân bằng`, `Thận trọng`); nếu chính sách đơn giản đạt điểm $U_\lambda$ cao hơn hoặc bằng bộ giải đa mục tiêu, hệ thống trung thực khuyến nghị giữ chính sách đơn giản.
   - Mọi kết quả mô phỏng và tối ưu khóa cứng `auto_execution_enabled = false`, không tự ghi sổ kho, không tự phát hành đơn mua và không trộn vào chuỗi số liệu thực tế (`Actual`) trên `/dashboard`; bước chuyển giao duy nhất là tạo đề xuất `DecisionProposal` (`DECISION-50`) để người có thẩm quyền xét duyệt và theo dõi kết quả thực tế sau thực hiện.


### 3.19. Giả Định Tạm Thời Cho Nhật Ký Kiểm Toán Tập Trung, Bảo Vệ Dữ Liệu Riêng Tư, Sao Lưu Đồng Bộ & Khôi Phục Thử Cô Lập (`AUDIT-67`, `UNCONFIRMED_ASSUMPTION`)

1. **Chính sách nhật ký kiểm toán chỉ thêm mới (`APPEND_ONLY`) & thời hạn lưu giữ mặc định (`F2-10`, `F26-04`):**
   - Toàn bộ sự kiện bảo mật, đăng nhập thành công/thất bại, thay đổi mật khẩu/phiên, phân quyền chi nhánh (`ORG-45`), phê duyệt quyết định (`DECISION-50`), mở xem/xóa ẩn danh dữ liệu riêng tư (`CUSTOMER-38`) và thao tác sao lưu/khôi phục được ghi vào bảng tập trung `central_audit_events` nối chuỗi băm SHA-256 liên tiếp (`prev_entry_hash -> entry_hash`), có trigger CSDL ngăn chặn `UPDATE` và `DELETE` ở mọi vai trò nghiệp vụ kể cả `admin`.
   - Thời hạn lưu giữ mặc định `365` ngày (`90..3.650` ngày cấu hình được bởi quản trị viên) và quy tắc che giấu mặc định địa chỉ IP, email, số điện thoại cùng khóa cứng loại bỏ mật khẩu/token/API key/DSN trước khi lưu là giả định quản trị kỹ thuật tạm thời của đồ án, cần bộ phận an toàn thông tin doanh nghiệp phê duyệt khi vận hành chính thức.
2. **Chính sách sao lưu đồng bộ & tách phân vùng xác thực (`F26-03`, `F26-06`, `F28-07`):**
   - Gói sao lưu tại thư mục nội bộ cô lập đóng gói đồng thời ảnh chụp giao dịch nhất quán (`REPEATABLE READ`), tệp dữ liệu tổng hợp Gold và mô hình dự báo đang kích hoạt kèm danh sách kiểm tra băm SHA-256 (`SHA256SUMS.txt`). Tuyệt đối không sao chép tệp `.env*`, khóa API ngoài hay phiên trình duyệt `.playwright*`.
   - Dữ liệu tài khoản/phiên (`auth_users`, `auth_sessions` đã ẩn giá trị bí mật nhạy cảm hoặc chỉ metadata phiên) khi đưa vào gói sao lưu phải tách riêng vào phân vùng mã hóa xác thực HMAC-SHA256 (`auth_partition.enc`), chỉ cho phép vai trò `admin` khởi tạo hoặc kiểm thử khôi phục.
   - Quyền xem nhật ký trên `/dashboard` và `/audit` áp dụng nguyên tắc tối thiểu: `analyst` và `viewer` bị chặn hoàn toàn (`403`); quản lý chi nhánh (`SCOPED`) chỉ xem sự kiện thuộc đơn vị được cấp quyền; chỉ `admin` được chạy kiểm thử khôi phục cô lập và duyệt rà soát quyền.


### 3.20. Giả Định Tạm Thời Cho Đóng Gói Phát Hành, Môi Trường Thử Nghiệm Tách Biệt & Đo Lường Vận Hành (`OPS-39`, `UNCONFIRMED_ASSUMPTION`)

1. **Môi trường thử nghiệm (`Staging`) cô lập cổng & dữ liệu vận hành:**
   - Cấu hình `infra/compose.staging.yml` và `infra/.env.staging.example` tách biệt hoàn toàn khỏi cổng chuẩn cục bộ (`http://127.0.0.1:3000` / `http://127.0.0.1:8000` / `retail_decision_ai` / `9router` `:20128`): sử dụng PostgreSQL `127.0.0.1:5440`, API `127.0.0.1:18100`, Web `127.0.0.1:13100` cùng volume riêng và không gian dữ liệu `staging_retail`.
2. **Ngưỡng đo tải cơ sở cục bộ & ngân sách bộ đệm đo lường (`F28-02`, `F28-05`, `F28-08`):**
   - Bộ đệm theo dõi độ trễ HTTP trong tiến trình lưu tối đa `2.000` mẫu gần nhất trước khi chụp xuống bảng `ops_telemetry_rollups`; bài đo tải cơ sở mặc định (`30..100` lượt truy vấn có kiểm soát vào `/health/ready` và các điểm cuối đọc nội bộ) áp dụng ngưỡng tham khảo `p95 <= 500 ms` và `5xx = 0%` trên môi trường cục bộ, không đại diện cam kết SLA đám mây ngoài khi chưa kiểm định hạ tầng đích.
3. **Trạng thái sự kiện phát hành & tích hợp CI/CD từ xa (`F28-03`):**
   - Tệp cấu hình `.github/workflows/ci.yml` đại diện định nghĩa kiểm thử tự động trong kho mã nguồn; trạng thái `CI remote` chỉ được xác nhận khi có lượt chạy thực tế trên hạ tầng GitHub Actions (không tự suy diễn từ kiểm thử cục bộ). Mọi bản ghi `ops_deployment_events` phản ánh đúng sự kiện phát hành/kiểm thử cục bộ hoặc staging thực tế (`is_live_cloud_deploy = false`).


### 3.21. Giả Định Tạm Thời Cho Hồ Sơ Cá Nhân, Khôi Phục Tài Khoản, MFA, SSO & Chính Sách ABAC (`IDENTITY-68`, `UNCONFIRMED_ASSUMPTION`)

1. **Chính sách tự đăng ký, khôi phục tài khoản & hạn mức phiên mặc định (`F2-02`, `F2-06`):**
   - Mặc định tổ chức áp dụng `self_registration_mode = 'DISABLED_ADMIN_ONLY'` (đóng tự đăng ký công khai, chỉ mở quy trình nộp đơn chờ quản trị viên phê duyệt `APPROVAL_REQUIRED` khi được cấu hình; vai trò được cấp qua tự đăng ký bị giới hạn không vượt quá `viewer`/`analyst`).
   - Khôi phục mật khẩu mặc định qua cơ chế mã dùng một lần kiểm soát bởi quản trị viên (`CONTROLLED_ADMIN_HANDOFF`, hiệu lực `15` phút, khóa sau `5` lần thử sai, thu hồi toàn bộ phiên cũ khi đặt lại) vì máy chủ gửi thư điện tử doanh nghiệp (`SMTP`) và nhà cung cấp danh tính ngoài (`Google` / `Microsoft`) chưa được cấp bí mật trực tiếp trong môi trường phát triển cục bộ.
   - Giới hạn phiên mặc định là `8` giờ mỗi phiên và tối đa `5` phiên đồng thời mỗi tài khoản (cấu hình được bởi quản trị viên).
2. **Xác thực hai bước (`MFA TOTP`), đăng nhập liên kết (`OIDC Google / Microsoft`) & chính sách thuộc tính (`ABAC`) (`F2-05`, `F2-08`, `F26-02`):**
   - Không bật ép buộc MFA toàn hệ thống mặc định (`require_mfa_for_roles = ""`) khi chưa có ít nhất một quản trị viên kích hoạt MFA thành công, nhằm ngăn tự khóa tài khoản quản trị cuối cùng; khi người dùng hoặc vai trò bật MFA, bước đăng nhập yêu cầu hoàn tất challenge hai bước (`TOTP` có chống phát lại theo khung thời gian 30 giây hoặc 8 mã dự phòng dùng một lần) trước khi tạo phiên hợp lệ.
   - Tích hợp `OIDC` (`Google` / `Microsoft`, dùng `PKCE S256` + `state` + `nonce` dùng một lần) hỗ trợ cấu hình động và kiểm thử mô phỏng đầy đủ; mọi lần đăng nhập liên kết từ chối tự tạo tài khoản quản trị và đánh dấu rõ `NOT_LIVE_VERIFIED` cho tới khi doanh nghiệp cấp `Client ID` / `Client Secret` thực tế.


### 3.22. Giả Định Tạm Thời Cho Đa Tổ Chức, Không Gian Làm Việc, Hạn Mức & Cách Ly Dữ Liệu (`TENANT-69`, `UNCONFIRMED_ASSUMPTION`)

1. **Ranh giới Tổ chức / Không gian làm việc tách biệt với `source_namespace` (`F2-09`, `F29-01`):**
   - `source_namespace` (`default_retail`, `student_retail_v2_1`, v.v.) giữ nguyên vai trò **nhãn nguồn gốc dữ liệu (`provenance`)** và tuyệt đối không được coi là ranh giới bảo mật hay tổ chức (`tenant`). Mỗi tổ chức (`tenants`) quản lý một hoặc nhiều không gian làm việc (`tenant_workspaces`) và liên kết tài nguyên tường minh qua `tenant_resource_bindings` + thành viên `tenant_memberships`.
   - Khởi tạo mặc định an toàn theo nhu cầu khi một tài khoản hợp lệ đầu tiên truy cập không gian làm việc trên CSDL trống hồ sơ tổ chức (tự liên kết với cấu hình doanh nghiệp hiện hành mà **không thay đổi doanh số, tồn kho, mật khẩu quản trị hay bộ dự báo chuẩn**).
2. **Hồ sơ hạn mức kỹ thuật mặc định & ranh giới chờ `SAAS-70` (`F29-02`, `F29-04`):**
   - Các gói hạn mức kỹ thuật nội bộ (`FREE | PRO | ENTERPRISE`, mặc định `STANDARD_LOCAL`: tối đa `5` không gian làm việc, `50` thành viên, `20` chi nhánh, `10` nguồn dữ liệu, `100` tài liệu kiến thức, `200` lượt trợ lý AI/ngày, `50` tác vụ nền/ngày) và chính sách lưu giữ mặc định `365` ngày (`30..3.650` ngày) là **tham số kỹ thuật tạm thời**, **chưa bao gồm thanh toán hóa đơn hay tính cước tự động** (thuê bao/cổng thanh toán thực tế được tách sang Prompt 41 — `SAAS-70`).
   - Gói xuất dữ liệu chuyển đổi tổ chức (`TENANT_PORTABILITY_EXPORT`) chỉ đóng gói siêu dữ liệu tổ chức, không gian làm việc, danh bạ phân quyền đã che, đơn vị và nhật ký sự kiện tổ chức kèm `SHA-256`; tuyệt đối loại trừ mật khẩu, token phiên, khóa bí mật OIDC/TOTP và khóa tích hợp.
   - Tổng hợp đa tổ chức (`GET /api/v1/tenant/cross-org/summary`) chỉ mở cho thành viên có quyền `can_cross_org_aggregate = true` hoặc `admin` phạm vi `ALL_LOCATIONS`, và chỉ cộng gộp đúng các tổ chức `ACTIVE` mà người gọi có tư cách thành viên hợp lệ.







### 3.23. Giả Định Tạm Thời Cho Gói Thuê Bao, Tính Cước Theo Mức Dùng, Cổng Thu Hộ & Thương Hiệu Tổ Chức (`SAAS-70`, `UNCONFIRMED_ASSUMPTION`)

1. **Biểu giá gói & đơn giá phát sinh tạm thời (`F29-02`):**
   - Các mức giá VND mặc định cho `STANDARD_LOCAL` (`0 ₫`, mở toàn bộ quyền lợi thử nghiệm nội bộ), `FREE` (`0 ₫/tháng`, khóa tính năng thương hiệu riêng, tên miền riêng, mô phỏng tối ưu nâng cao và lập lịch gửi báo cáo tự động), `PRO` (`1.490.000 ₫/tháng`, mục tiêu sẵn sàng `99,50%`), `ENTERPRISE` (`4.990.000 ₫/tháng`, mục tiêu sẵn sàng `99,90%`) cùng đơn giá tính cước theo phần sử dụng thực tế vượt định mức (`500 ₫/lượt trợ lý vượt định mức`, `1.000 ₫/tác vụ nền vượt định mức`, `150.000 ₫/không gian làm việc bổ sung`, `50.000 ₫/thành viên bổ sung`) là **tham số kỹ thuật – thương mại giả định tạm thời** chưa qua phê duyệt hợp đồng chính thức của doanh nghiệp.
2. **Cổng thanh toán & tên miền tùy chỉnh ở môi trường phát triển cục bộ (`F29-02`, `F29-03`):**
   - Hệ thống chưa gắn tài khoản thanh toán thương mại live (`Stripe` / `VNPay` production) hay máy chủ DNS/TLS ACME ngoài (`live_billing_verified = False`, `tls_verified = False`). Mọi bảng kê có tổng tiền lớn hơn `0 ₫` mặc định ở trạng thái `ISSUED_AWAITING_PROVIDER` (chờ xác nhận cổng thanh toán) và chỉ chuyển sang `PAID_PROVIDER_VERIFIED` khi nhận được sự kiện callback có chữ ký HMAC-SHA256 hợp lệ (có chống phát lại theo `(provider_code, provider_event_id)`). Không tự thu tiền hay giả trạng thái đã thanh toán.
   - Tên miền riêng thực hiện kiểm tra cú pháp tên miền công cộng hợp lệ (chặn `.local`, `.internal`, `localhost`, địa chỉ IP nội bộ) và cấp mã bản ghi TXT (`rdai-verify=...`), đồng thời đánh dấu rõ trạng thái chờ xác minh DNS/chứng chỉ ngoài thay vì can thiệp tệp cấu hình reverse proxy hệ thống toàn cục.
3. **Chỉ số cam kết mức độ sẵn sàng (`SLA`) (`F29-04`):**
   - Tỷ lệ sẵn sàng và độ trễ P95 đối chiếu theo gói chỉ tính toán từ bảng đo lường thực `ops_telemetry_rollups`; khi tổ chức chưa phát sinh bản ghi đo lường, hệ thống báo trung thực `Chưa đủ dữ liệu đo` thay vì hiển thị giả định `99,9%`.

24. **Giả định tạm thời cho `CONNECT-71` (Connector CSDL, POS/ERP và CDC — Prompt 42):**
   - **Phạm vi truy cập CSDL nguồn chỉ đọc:** Mỗi kết nối `POSTGRES_READ` / `MYSQL_READ` / `SQLSERVER_READ` phải chỉ định tường minh một `allowed_schema` + một `source_table` + `watermark_column` + `tiebreaker_column` hợp lệ; hệ thống không tự quét toàn mạng, không liệt kê toàn bộ database/table ngoài phạm vi được cấp và ép giao dịch chỉ đọc (`READ ONLY`).
   - **Trình điều khiển CSDL tùy chọn:** PostgreSQL sử dụng driver `psycopg` đã cài đặt và kiểm chứng live trên PostgreSQL thật; MySQL (`pymysql`) và SQL Server (`pyodbc`/`pytds`) có hợp đồng cấu hình, sinh truy vấn chỉ đọc, bảo mật TLS/SSRF và luồng thực thi DB-API hoàn chỉnh, nhưng báo trung thực `CONNECTOR_DRIVER_NOT_INSTALLED` (HTTP 503) trên runtime hiện tại khi driver tùy chọn chưa được cài trong môi trường `.venv`.
   - **Hợp đồng POS/ERP & CDC:** Các đầu nối `POS_HTTP_READ` (`KIOTVIET_V1`, `SAPO_POS_V1`, `HARAVAN_POS_V1`, `GENERIC_POS_V1`) và `ERP_HTTP_READ` (`MISA_AMIS_V1`, `ODOO_REST_V1`, `SAP_ODATA_READ_V1`, `GENERIC_ERP_V1`) chạy qua HTTPS GET chỉ đọc, khóa SSRF/redirect/proxy mặc định; khi doanh nghiệp chưa cấp endpoint/token thật, trạng thái kiểm chứng live ngoài được ghi rõ là chưa kiểm.
   - **Xử lý `DELETE` tombstone & xung đột trong CDC:** Tuân thủ nguyên tắc bất biến giao dịch lịch sử (`§5 FEATURE_BACKLOG_V3`), sự kiện `DELETE` hoặc `UPDATE` xung đột với đơn đã chốt không tự xóa/ghi đè `sales_orders`, mà được cách ly sang `source_cdc_events` (`QUARANTINED`) và hàng đợi khôi phục (`source_dead_letter_events`) để đối soát và xử lý có kiểm soát.
   - **Độ trễ thực đo & phân biệt Batch/Event-driven:** Mọi độ trễ (`observed_latency_ms`, `observed_lag_seconds`) trên `/sources` và `/dashboard` đều phản ánh phép đo thực từ các lần đồng bộ/sự kiện CDC đã chạy; tác vụ đồng bộ theo lịch nền (`SOURCE_SYNC`) luôn được phân loại là đồng bộ định kỳ theo lô (`SCHEDULED_BATCH`), tuyệt đối không gán nhãn streaming/real-time khi chưa có nguồn sự kiện `CDC_EVENT_INTAKE` hoạt động thực tế.

25. **Giả định tạm thời cho phân hệ Lakehouse nâng cao và quản trị vòng đời (`LAKE-72`, 2026-11-28):**
   - **Kiến trúc hiện hành & ranh giới hạ tầng tách biệt:** Môi trường cục bộ tiếp tục vận hành chế độ `LIGHTWEIGHT_LOCAL_DUCKDB_PARQUET` (DuckDB `1.1.3` + PyArrow `18.1.0` + tệp Parquet cục bộ có phiên bản). Định dạng bảng phân tán Apache Iceberg (`pyiceberg`), kho đối tượng S3/MinIO và catalog REST tách biệt (`infra/compose.lakehouse-iceberg.yml`, cổng cô lập `19000/19001/18181/5441`) chỉ là bản thiết kế sẵn sàng cho môi trường tách biệt; khi chưa cài trình điều khiển tùy chọn (`pyiceberg`, DuckDB `iceberg`/`httpfs`) hoặc chưa cấp phát hạ tầng ngoài, hệ thống bắt buộc báo trung thực `NOT_PROVISIONED` / `503 LAKEHOUSE_UPGRADE_INFRA_NOT_PROVISIONED` và tuyệt đối không tuyên bố đã triển khai Iceberg, Spark hay streaming.
   - **Chính sách phân vùng, nén gộp (compaction) không phá hủy & bảo toàn canonical:** Mặc định phân vùng theo `YEAR_MONTH` (`year=YYYY/month=MM`) với nén `ZSTD` và ngưỡng tệp nhỏ `1 MiB` (tạm quy ước cho quy mô đồ án vừa/nhỏ). Thao tác compaction và staged backfill ghi ra thư mục phiên bản độc lập (`silver/compacted/<run_id>/...` và `gold/_staging_backfill/<run_id>/...`) kèm kiểm tra bất biến tổng doanh thu/số đơn/sản lượng và mã SHA-256, tuyệt đối không chỉnh sửa hoặc xóa các tệp Bronze gốc hay Gold canonical đang hoạt động.
   - **Ngữ nghĩa đa nguồn có phiên bản (`lakehouse_source_semantics`) & tiến hóa cấu trúc (`lakehouse_schema_evolutions`):** Giá trị mặc định khởi tạo cho không gian nguồn là `dedup_strategy = STRICT_REJECT_DUPLICATE`, `cancellation_policy = EXCLUDE_CANCELLED`, `currency_policy = SINGLE_CURRENCY_VND`, `late_arrival_mode = WATERMARK_QUARANTINE` gắn khớp với `METRIC_REGISTRY_VERSION`; mọi thay đổi cấu trúc mang tính phá vỡ (`BREAKING_INCOMPATIBLE`) bị chặn duyệt cho tới khi có mã kế hoạch chuyển đổi/backfill (`migration_plan_ref`) được khai báo tường minh.
   - **Bằng chứng khôi phục thử (`restore evidence`):** Trạng thái khôi phục hiển thị trong quản trị vòng đời và Tổng quan đọc trực tiếp từ bản ghi `BackupRecoveryManifest` mới nhất của `AUDIT-67`; khi chưa chạy lượt khôi phục thử cô lập, hệ thống báo trung thực `Chưa có lượt khôi phục thử`.

26. **Giả định tạm thời cho ứng dụng Mobile dùng chung Backend (`MOBILE-54`, 2026-11-28):**
   - **Một Backend duy nhất & tương thích phiên bản hợp đồng (`F30-04`):** Ứng dụng React Native / Expo tại `apps/mobile` dùng trực tiếp cùng FastAPI `/api/v1` (không tạo Backend Node.js/Express thứ hai, không phụ thuộc cookie trình duyệt Next.js, không đổi địa chỉ bàn giao Web `http://127.0.0.1:3000` hay API nội bộ `http://127.0.0.1:8000`). Phiên bản hợp đồng mặc định `v1` và phiên bản ứng dụng tối thiểu `1.0.0` là tham số kỹ thuật tạm thời của đồ án.
   - **Lưu trữ bảo mật token & chính sách sinh trắc học (`F30-03`):** Bearer token trên iOS/Android chỉ lưu trong `expo-secure-store` (`AFTER_FIRST_UNLOCK_THIS_DEVICE_ONLY`), tuyệt đối không lưu trong `AsyncStorage`, `localStorage`, URL hay log; trên bản xem thử trình duyệt chỉ giữ trong bộ nhớ tiến trình (`Map` trong RAM). Mở khóa sinh trắc học (`Face ID / Touch ID / Vân tay`) chỉ mở khóa cục bộ trên thiết bị và **bắt buộc kiểm chứng phiên sống với máy chủ (`/api/v1/mobile/bootstrap`)** — mọi lệnh thu hồi phiên/thiết bị hoặc đổi mật khẩu trên máy chủ lập tức làm mất hiệu lực truy cập (`401`) và xóa trắng bộ nhớ đệm ngoại tuyến.
   - **Chính sách thông báo đẩy (Push) trung thực (`F30-02`):** Do môi trường đồ án cục bộ chưa cấp tài khoản dịch vụ thông báo đẩy ngoài (`Expo Push / FCM / APNs`), hệ thống mã hóa mã thiết bị bằng `CTR-HMAC-SHA256`, lưu trạng thái quyền hệ điều hành thực tế và khóa cứng mọi yêu cầu gửi thử ở trạng thái `BLOCKED_PROVIDER_UNCONFIGURED` (`live_push_delivery_enabled = False`, kiểm ràng buộc `CheckConstraint` tầng CSDL cấm trạng thái gửi live khi chưa cấu hình dịch vụ ngoài) — tuyệt đối không giả lập đã gửi thông báo đẩy.
   - **Phạm vi ngoại tuyến chỉ đọc (`read-first offline cache`, `F30-03`):** Bộ nhớ đệm ngoại tuyến chỉ lưu các bản tóm tắt chỉ đọc (Tổng quan, Báo cáo gần nhất, Dự báo, Cảnh báo, Quyết định) gắn theo `(user_id, tenant_context_key, snapshot_token)` với thời gian cảnh báo cũ mặc định `60` phút; không cho phép phê duyệt quyết định, ghi xử lý cảnh báo hay gọi trợ lý AI khi mất mạng, và tự xóa khi đăng xuất, bị thu hồi `401` hoặc đổi tổ chức.
   - **Ranh giới kiểm thử phần cứng thiết bị thật:** Máy phát triển Windows cục bộ không cài đặt Android Emulator (`adb`) hoặc Xcode iOS Simulator; do đó đã kiểm chứng đóng gói Metro native bundle (Android/iOS), kiểm thử đơn vị thiết bị/mạng/ngoại tuyến/quyền/sinh trắc học, kiểm thử tích hợp PostgreSQL trên `/api/v1/mobile/*`, và kiểm thử giao diện trực tiếp qua bản xuất Expo Web trên trình duyệt Chrome cô lập với FastAPI thật, đồng thời ghi rõ kiểm thử trên phần cứng iOS/Android vật lý ở trạng thái chưa chạy (`NOT_RUN_PHYSICAL_DEVICE`).

27. **Giả định tạm thời cho Phân bổ Chi nhánh & Giá vốn tham chiếu trên Dữ liệu Lịch sử Tổng hợp (`V5-P1`, 2026-12-14):**
    - **Phân bổ tất định lịch sử cho dữ liệu tổng hợp (`HISTORICAL_SYNTHETIC_SPLIT`):** Với tập dữ liệu tổng hợp hiện hành (`student_retail_v2_1`, `DEMO_SYNTHETIC_DATA`) vốn chưa ghi mã chi nhánh trên từng dòng hóa đơn lịch sử, công cụ backfill phân bổ tất định theo mã băm `SHA-256(source_namespace:external_order_id)` các đơn kênh `Tại cửa hàng` sang các chi nhánh cửa hàng đang hoạt động (`Cửa hàng An Bình` 54%, `Cửa hàng Bình Minh` 46%) và kênh `Trực tuyến` / `Giao hàng` sang đơn vị `Kênh Trực tuyến & Giao hàng` (`ONLINE`). Quy tắc này bảo toàn `0 ₫` sai lệch tổng doanh thu/số đơn/sản lượng và được gắn dấu nguồn `branch_attribution_basis = 'HISTORICAL_SYNTHETIC_SPLIT'` — khi kết nối dữ liệu doanh nghiệp thật (`REAL_DATA`), từng hóa đơn phải mang mã chi nhánh gốc (`EXPLICIT_ORDER` / `OPERATIONAL_POS`).
    - **Giá vốn tham chiếu danh mục (`CATALOG_REFERENCE_COST`) vs Giá vốn sổ kho (`VERIFIED_LEDGER_WAC`):** Đối với các dòng bán lịch sử chưa có bút toán xuất kho bình quân gia quyền (`sale_line_cost_snapshots`), hệ thống ghi nhận ảnh chụp `products.cost_price` với nhãn rõ `CATALOG_REFERENCE_COST`; mọi dòng mà mặt hàng không có giá vốn (`cost_price IS NULL`) được giữ nguyên `NULL` (`UNVERIFIED_MISSING_COST`, tuyệt đối không gán `0 ₫`). Các chỉ số lợi nhuận gộp (`gross_profit`, `gross_margin_pct`) là lợi nhuận gộp trước chi phí vận hành/quản lý/thuế (`pre-operating-expense gross profit`), không thay thế báo cáo kế toán doanh nghiệp đã kiểm toán.

28. **Giả định tạm thời cho Cố vấn kinh doanh trực quan & Quản lý Lô – Hạn sử dụng (`BUSINESS-ADVISOR`, `2026-12-14`):**
    - **Ngưỡng phân nhóm hạn sử dụng mặc định (`7 ngày` / `30 ngày`, múi giờ `Asia/Ho_Chi_Minh`):** Các phân nhóm loại trừ nhau `EXPIRED (< today)`, `EXPIRING_TODAY (== today)`, `EXPIRING_7D (1..7 ngày)`, `EXPIRING_30D (8..30 ngày)`, `HEALTHY (> 30 ngày)`, `NO_EXPIRY` là quy ước vận hành mặc định (cho phép truyền `short_days`/`medium_days` khi truy vấn), chưa phải chuẩn hạn dùng riêng theo từng nhóm ngành hàng tươi sống/đồ khô của doanh nghiệp.
    - **Tồn kho cũ chưa gắn lô (`untracked_stock_units`) & Đối soát FEFO:** Toàn bộ tồn kho hiện hữu trước khi triển khai migration `20261216_0048` (`4.039` đơn vị trên `student_retail_v2_1`) được giữ trung thực ở nhóm chưa gắn lô; hệ thống không tự suy đoán hạn dùng từ tên hàng hay ngày nhập. Khi phát sinh xuất kho (`SALE_ISSUE` / `TRANSFER_OUT` / hao hụt) trên mặt hàng đã có lô, phân bổ FEFO tự động trừ trên các lô hợp lệ chưa quá hạn và không cách ly, đồng thời áp trần cứng `SUM(remaining_quantity) <= StockBalance.on_hand_quantity` mà không trừ kép sổ tồn hay giá vốn; không khẳng định đã biết lô xuất cho các giao dịch lịch sử trước thời điểm theo dõi lô.
    - **Quy tắc xếp loại sức bán & hành động (`advisor-rules-v1.0`):** Ngưỡng mặt hàng mới quan sát `< 14` ngày, biên mỏng `< 15%`, biên tốt `>= 20%`, tồn cao `>= 60` ngày đủ bán hoặc `>= 3×` ngưỡng đặt hàng, cùng trọng số điểm ưu tiên (`is_probability_of_success = false`) là bộ quy ước điều hành có phiên bản cần quản lý rà soát thực tế. Khi thiếu `supplier_product_terms` (`lead_time_days`, `MOQ`), hệ thống để `suggested_order_qty = null` thay vì bịa số lượng nhập; khi thiếu định danh khách hàng, chỉ phân tích xu hướng giao dịch/mặt hàng và không suy diễn tỷ lệ mua lại cá nhân hay lợi nhuận ròng.

29. **Giả định tạm thời cho Không gian Quản lý Cửa hàng, Chuẩn hóa Chốt sổ/Đề xuất & Kênh Trao đổi Nội bộ (`BRANCH-WORKSPACE & INTERNAL-MESSAGING`, `2026-12-15`):**
    - **Phạm vi Chốt sổ cuối ngày (`REVENUE_DECLARATION_ONLY`):** Khi hệ thống chưa có phân hệ sổ quỹ tiền mặt đầy đủ (số dư tiền mặt đầu ca, phiếu thu/chi lẻ tại cửa hàng, phiếu nộp tiền về ngân hàng/tổng công ty, điều chỉnh quỹ), phiếu chốt sổ được trình bày trung thực trong phạm vi **"Chốt doanh thu & khai báo thực thu cuối ngày"** (so tổng tiền mặt + chuyển khoản khai báo với doanh thu thuần hệ thống, kèm tách tham chiếu doanh thu tiền mặt/phi tiền mặt từ các đơn POS nếu phát sinh trong ngày), **không** gọi là đối soát tồn két tiền mặt kế toán đầy đủ và không tự tạo khái niệm chia nhiều ca khi dữ liệu bán hàng chưa có ca làm việc.
    - **Chính sách tách Phê duyệt & Thực hiện đề xuất vận hành:** Phê duyệt đề xuất nhập hàng (`REPLENISHMENT_REQUEST`), điều chuyển (`STOCK_TRANSFER_REQUEST`) hoặc xử lý hàng cận hạn/hư hỏng (`EXPIRY_DAMAGE_HANDLING`) chỉ chuyển `status = 'APPROVED'` và `execution_status = 'PENDING_EXECUTION'`, tuyệt đối không tự cộng/trừ số dư tồn kho; quản lý hoặc bộ phận kho phải lập chứng từ thực tế và cập nhật trạng thái thực hiện (`IN_PROGRESS` -> `COMPLETED` -> `VERIFIED_OUTCOME`) kèm mã chứng từ đối chiếu. Quy tắc cấm tự phê duyệt đề xuất của chính mình và cấm tự đối soát phiếu chốt sổ do chính mình gửi là kiểm soát tách nhiệm mặc định.
    - **Chính sách Kênh Trao đổi Nội bộ (`/messages`):**
      - Thời hạn chỉnh sửa tin nhắn của bản thân: `15` phút sau khi gửi (`edit_window_minutes = 15`), có gắn nhãn `Đã chỉnh sửa`.
      - Thời hạn thu hồi tin nhắn của bản thân: `24` giờ sau khi gửi (`recall_window_hours = 24`), giữ lại dấu vết trung thực `"Tin nhắn đã được thu hồi"` để không làm đứt chuỗi trả lời (reply).
      - Quyền xem lịch sử của thành viên mới vào nhóm: mặc định chỉ xem từ thời điểm được thêm vào (`visible_from_seq = conversation.last_seq`), không tự mở toàn bộ lịch sử cũ nhạy cảm trừ khi được quy định khác sau này.
      - Quyền riêng tư hội thoại trực tiếp (`DIRECT`): chỉ đúng hai thành viên tham gia mới có quyền đọc/gửi/tải tệp; kể cả tài khoản `admin` không phải thành viên sẽ nhận `403` (không có chế độ đọc lén toàn bộ chat riêng).
      - Giới hạn tệp đính kèm cấu hình mặc định: tối đa `10 MB`/tệp, `5` tệp và tổng `25 MB`/lượt gửi; tối đa `25.000.000` điểm ảnh sau giải mã cho ảnh JPG/PNG/WebP; hỗ trợ JPG/PNG/WebP/PDF/XLSX/CSV/DOCX; từ chối HTML/SVG/thực thi. Chưa tích hợp dịch vụ quét virus (antivirus) ngoài và chưa triển khai mã hóa đầu cuối (E2EE) — bảo mật hiện hành dựa trên TLS/HTTPS, phiên `HttpOnly`, kiểm quyền thành viên ở từng yêu cầu tải tệp và tách lưu trữ ngoài thư mục công khai.
      - Thời gian hết hạn trạng thái trực tuyến (`presence`): `60` giây tính từ heartbeat hợp lệ gần nhất; trạng thái đang nhập (`typing`): tự tắt sau `8` giây.
      - Dọn tệp đính kèm mồ côi (`STAGED` chưa gắn vào tin nhắn hợp lệ nào): chỉ dọn tệp cũ hơn `120` phút, tuyệt đối không xóa tệp đang được tin nhắn hợp lệ tham chiếu.

30. **Đề xuất Storefront / Commerce tích hợp Retail (`PROPOSAL_ONLY`):**
    - Người dùng yêu cầu website bán hàng công khai: catalog/ảnh/giá/lượt mua/review, giỏ hàng, nhận tại chi nhánh, đặt trước khi thiếu hàng, giao tận nơi; chỉ trả trước bằng chuyển khoản/QR hoặc Visa, không COD; admin website mở từ Retail, quản trị toàn chuỗi và quản lý theo cửa hàng; CSKH khách–cửa hàng có phạm vi riêng.
    - Chưa chọn provider ngân hàng/thẻ, chưa cấu hình merchant hoặc bật thanh toán live. Source bán hàng vận hành hiện có ghi nhận thanh toán thủ công; không coi đó là tích hợp live.
    - Kiến trúc đề xuất chưa triển khai: một monorepo, thêm `apps/storefront`, tái sử dụng FastAPI/PostgreSQL, khu `/website-admin` trong Web hiện hành. Một đơn thuộc một chi nhánh xử lý trong bản đầu là đề xuất, chưa phải yêu cầu đã chốt.
    - Cần chốt thời hạn giữ hàng, thu tiền khi chờ bổ sung/điều chuyển, xử lý khách không nhận, mốc ghi doanh thu, quy doanh thu chi nhánh, phí/phạm vi giao hàng, hoàn tiền và quyền thay giá. Đề xuất theo dõi tách tiền đã thu và doanh thu đơn hoàn tất; chưa thay công thức KPI hiện hành.
    - CSKH cho phép cấp có quyền xem toàn bộ hội thoại hỗ trợ theo yêu cầu người dùng; không thay chính sách riêng tư DIRECT của chat nội bộ. Khách hàng không được cấp vai trò nhân viên để dùng lại chat.
    - Tên miền tương lai người dùng nêu là `reatail.vn`, storefront là subdomain. Chưa xác minh khả dụng/sở hữu/cách viết cuối cùng; chưa đổi DNS hay địa chỉ triển khai hiện hành `https://retail.ducnamdev.site`.
    - Xem `docs/STOREFRONT_COMMERCE_PROPOSAL.md` để biết phân tích, luồng và các lựa chọn còn cần chốt. Tác vụ chỉ lập đề xuất, chưa code/deploy storefront.

31. **Bổ sung nghiệp vụ storefront (`PROPOSED_NOT_APPROVED`):**
    - Đề xuất thêm năng lực nhận đơn/giờ phục vụ của chi nhánh; giữ hàng có hạn và xử lý tiền đến muộn; đặt trước trễ hẹn; mã nhận hàng/khách không đến; hủy–đổi trả–hoàn một phần; đối soát PAID/SETTLED và phí; giao thất bại; phiếu CSKH; thay thế sản phẩm có khách đồng ý; lô/hạn còn lại; khuyến mãi; đánh giá sau mua; nháp/xuất bản; chứng từ; phễu mua hàng và hiệu quả kênh.
    - Đây là đề xuất theo mức P0/P1/P2 trong `docs/STOREFRONT_COMMERCE_PROPOSAL.md`, chưa phải phê duyệt triển khai toàn bộ. Không tự đặt hạn giữ/nhận hàng, mức phí, thời hạn hoàn, SLA, số ngày hạn dùng tối thiểu, công thức điểm hay quy tắc thuế.
    - Phân biệt trả hàng/nhập lại kho/hoàn tiền, PAID/SETTLED, lãi gộp/đóng góp kênh/lợi nhuận ròng. Bảo toàn quyền khách và phân công chi nhánh; không dùng chức năng chat để thay phê duyệt hoặc xác nhận thanh toán.

32. **VNPAY sandbox — Yêu cầu chuẩn bị được xác nhận:** Người dùng chọn tích hợp theo video VNPAY, sau đó xác nhận chưa có mã merchant/khóa sandbox và cho phép chuẩn bị code trước. Bản này chỉ sandbox, không nhận tiền thật; 15 phút hiệu lực attempt là quy ước ban đầu có thể rà soát sau. Không có dữ liệu sandbox nào được ghi thành POS payment/doanh thu thực. Nối checkout/live, thời hạn reservation, mốc doanh thu, QueryDr/Refund và merchant production vẫn cần phát triển/kiểm chứng ở chặng tương ứng. Xem `docs/VNPAY_SANDBOX_INTEGRATION.md`.


33. **Chuyển khoản ngân hàng thủ công QR MB (`CONFIRMED_BY_USER`, `2026-12-15`) & Các hạng mục ngoài còn mở (`PENDING_USER_ACTION`):**
    - Đã xác nhận tạm dùng phương thức `BANK_TRANSFER_MANUAL` với ảnh QR tĩnh MB Bank (`BIN 970422`, STK `023620059999`, chủ tài khoản `VU DUC NAM`, không chứa số tiền/nội dung cố định) thay vì TPBank; giữ nguyên toàn bộ tích hợp `VNPAY` v2.1.0 và ranh giới `SEPAY_ENABLED=false` để kích hoạt lại bằng cấu hình sau này.
    - **Chưa xác minh giao dịch thật:** Chưa có giao dịch sao kê ngân hàng MB thật được đối soát trong môi trường production.
    - **Chưa cấu hình / chờ người dùng (`PENDING_USER_ACTION`):**
      - Thông tin merchant `VNPAY_SANDBOX_*` / `VNPAY_PROD_*` và cấu hình **SePay** production.
      - Gắn tên miền công khai (DNS + Cloudflare tunnel ingress) cho `apps/storefront` (ví dụ `shop.reatail.vn` hoặc subdomain được chốt — hiện chạy nội bộ `http://127.0.0.1:13200`).
      - Dịch vụ SMTP / SMS OTP, trình quét antivirus tệp đính kèm ngoài, nhà cung cấp hóa đơn điện tử VAT.
      - Kiểm thử `apps/mobile` trên thiết bị Android/iOS vật lý và rà soát nâng cấp Expo SDK major khi xử lý 26 cảnh báo CLI/build-time.

34. **Quy hoạch 5 Cơ Sở Hà Nội, Tích Hợp VietMap v4 & Mở Rộng Danh Mục 300 SKU (`2026-12-16`):**
    - **Hai cơ sở bổ sung (`HN04 Cơ sở Cầu Giấy — Số 100 Cầu Giấy, Hà Nội` và `HN05 Cơ sở Minh Khai — Số 458 Minh Khai, Hà Nội`) (`UNCONFIRMED_PROJECT_PROPOSAL`):** Được đánh dấu tường minh trong DB (`is_project_configured_proposal = true`) và hồ sơ kỹ thuật là lựa chọn cấu hình cho quy mô đồ án để đủ 5 cơ sở tại Hà Nội, **không** khẳng định là điểm bán đã được doanh nghiệp thực tế xác nhận.
    - **Khóa VietMap chính thức & tọa độ 5 cơ sở (`PENDING_USER_ACTION`):** Môi trường `server-pc` hiện chưa có `DEPLOY_VIETMAP_SERVICES_API_KEY` và `DEPLOY_VIETMAP_TILEMAP_API_KEY`. Cả 5 cơ sở (`HN01..HN05`) được giữ trung thực ở trạng thái `PENDING_VIETMAP_VERIFICATION` với `latitude = NULL`, `longitude = NULL`, `normalized_address = NULL` cho tới khi người dùng nạp khóa vào `C:\Deploy\retail-decision-ai\.env.deploy.local` và chạy bước xác minh VietMap (tuyệt đối không tự tạo tọa độ giả hay fallback phí giao `0 ₫`).
    - **Dữ liệu mở rộng 186 SKU mới & tồn mở bán (`DEMO_SYNTHETIC_DATA`):** 186 mã sản phẩm bổ sung, giá bán/giá vốn tham chiếu, 220 ảnh packshot studio không thương hiệu (`AI_GENERATED_STUDIO`, `GENERIC_UNBRANDED_SKU_EXACT_PACK`) và `12` phiếu `StockAdjustmentDoc` nạp định mức tồn kho ban đầu tại 5 cơ sở + Kho trung tâm đều được phân loại `DEMO_SYNTHETIC_DATA` (cấu hình đồ án), tạo qua chứng từ hợp lệ có kiểm soát và không được trình bày là giao dịch mua hàng hay doanh thu doanh nghiệp thật.
    - **Bán kính giao hàng tối đa & thời hạn báo giá (`25 km`, `15 phút`):** `max_delivery_distance_m = 25000` và `quote_ttl_seconds = 900` trong chính sách `v1` là tham số mặc định có thể điều chỉnh qua phiên bản chính sách trong `/website-admin` (không ảnh hưởng đơn đã xác nhận). Giờ mở cửa (`07:30–21:30`, chốt đơn `19:30`) kế thừa từ cấu hình chi nhánh sẵn có; không tự tạo số điện thoại hay ảnh cửa hàng thật.

35. **Quy tắc giá theo quy cách (ODOO-W1-02, `2026-12-22`):**
    - Lốc, thùng không có giá riêng thì không bán được, hệ thống không tự nhân giá đơn vị gốc. Nếu doanh nghiệp muốn tự nhân thì cần xác nhận quy tắc đó.
    - Chưa có quy định thứ tự ưu tiên cho giá riêng chi nhánh từ đề xuất đã duyệt (`branch_price_overrides`). Giá này được lưu nhưng chưa kênh nào dùng.

36. **Quy tắc giá vốn (ODOO-W1-03, `2026-12-22`):**
    - Chênh lệch giữa giá trị hàng rời kho và số tiền nhà cung cấp hoàn đang được ghi nhận riêng. Doanh nghiệp chưa xác nhận khoản này tính vào giá vốn, chi phí hay để riêng trong báo cáo.
    - **Đã xác nhận 2026-12-24 (ODOO-W3-03):** mặt hàng được xem là đủ giá khi toàn bộ hàng đang tồn có giá. Hàng mở sổ được khai giá theo chứng từ.
    - Hàng khách trả bị hỏng không vào tồn bán được, giá vốn của nó giữ là khoản lỗ. Chưa có quy định thu hồi hoặc thanh lý.

37. **Doanh thu gộp, hàng trả và doanh thu thuần (ODOO-W1-04, `2026-12-22`):** các quy tắc dưới đây đang được áp dụng nhưng doanh nghiệp chưa xác nhận.
    - **Đã xác nhận 2026-12-24 (ODOO-W3-03):** thẻ chính hiển thị doanh thu thuần, kèm tổng doanh thu và hàng trả lại ngay bên dưới.
    - Hàng trả được tính vào ngày cửa hàng chấp nhận trả, không tính ngược về ngày bán. Kỳ xem kết thúc trước ngày đó thì chưa thấy khoản trả.
    - Hoàn tiền không kèm yêu cầu trả hàng không làm giảm doanh thu thuần.
    - Đơn đã hoàn tất vẫn được tính vào tổng doanh thu dù sau đó đang hoàn tiền hoặc thừa tiền cần kiểm tra.
    - Dự báo và tăng trưởng dùng tổng doanh thu; lãi gộp dùng doanh thu thuần của hàng có giá vốn.
    - Nút cập nhật báo cáo cần quyền `sales:import`.

38. **Lô, hạn dùng và hàng cách ly (ODOO-W1-05, `2026-12-22`):** các quy tắc dưới đây đang được áp dụng nhưng doanh nghiệp chưa xác nhận.
    - "Bắt buộc hạn dùng" mặc định tắt cho mọi sản phẩm. Chưa có danh sách ngành hàng phải bật.
    - Giá trị tồn vẫn gồm hàng cách ly cho tới khi có chứng từ hủy.
    - Hàng còn từ 30 ngày trở xuống được xem là cận hạn.
    - Chỉ chi nhánh gửi được hủy phiếu chuyển hoặc nhận lại hàng đang trên đường.
    - 791 dòng phiếu chuyển cũ không có lô: chưa xác định người và thời hạn kiểm đếm.

39. **Hoàn tiền chưa rõ kết quả (ODOO-W1-06, `2026-12-22`):** các quy tắc dưới đây đang được áp dụng nhưng doanh nghiệp chưa xác nhận.
    - Chỉ người có quyền duyệt hoàn mới ghi nhận kết quả đối chiếu. Người duyệt lệnh cũng được phép tự đối chiếu.
    - Ghi nhận kết quả mở sau khi gửi 60 giây. Lệnh VNPAY đang xử lý quá 3 ngày được đưa vào danh sách cần kiểm tra.
    - Hạn mức của lệnh chưa rõ được giữ tới khi có người đối chiếu, không tự hết hạn.
    - Chưa có người chịu trách nhiệm và thời hạn xử lý lệnh chưa rõ kết quả.

40. **Ghi lùi ngày bán tại quầy (ODOO-W1-07, `2026-12-22`):** các điểm dưới đây doanh nghiệp chưa xác nhận.
    - Được ghi lùi tối đa bao nhiêu ngày? Hiện không giới hạn.
    - Có được ghi lùi vào ngày chi nhánh đã chốt sổ không? Hiện vẫn được, và số đã chốt không tự đổi theo.
    - Quyền ghi lùi đang thuộc quản trị, quản lý và quản lý chi nhánh. Chưa có bước người thứ hai duyệt.

41. **Chốt kiểm kê khi tồn đã đổi (ODOO-W1-08, `2026-12-23`):** các điểm dưới đây doanh nghiệp chưa xác nhận.
    - Chênh lệch bao nhiêu thì cần người thứ hai duyệt, tính theo số lượng, phần trăm hay giá trị? Hiện chưa có bước duyệt.
    - Màn hình chọn sẵn "Giữ chênh lệch lúc đếm".
    - Người đếm được tự chốt phiếu của mình.

42. **Hàng trong ngày hết hạn (ODOO-W1-10, `2026-12-23`):** người dùng đã xác nhận ngày `2026-12-23`: **cho bán trong ngày hết hạn**.
    - Hàng còn bán và chuyển kho được tới hết ngày ghi trên hạn dùng, theo giờ Việt Nam. **Đã xác nhận**, áp dụng chung cho mọi ngành hàng.
    - Bán online có thể đặt số ngày hạn dùng tối thiểu cho từng sản phẩm; hiện mọi sản phẩm đều đặt 0.

43. **Nhận hàng qua điều chuyển và đặt trước (ODOO-W2-01, `2026-12-23`):** các quy tắc dưới đây đang được áp dụng nhưng doanh nghiệp chưa xác nhận.
    - Khách có 48 giờ để trả lời lịch hẹn, không muộn hơn giờ hẹn.
    - Khách phải đồng ý lịch trước khi trả tiền, và trả đủ một lần. Chưa có đặt cọc.
    - Giá giữ theo lúc khách gửi yêu cầu, dù hàng về sau có giá khác.
    - Hàng của đơn đã trả tiền được giữ tới ngày hẹn cộng số giờ giữ tại quầy của cửa hàng, rồi chuyển "quá hạn nhận". Hệ thống không tự hủy hay tự hoàn tiền.
    - Hàng nhập về được giữ cho đơn đặt trước theo thứ tự đơn.
    - Đơn đã trả tiền mà khách không đồng ý đổi lịch thì giữ lịch đã chốt.
    - Chưa định mức bồi hoàn hoặc quyền hủy của khách khi cửa hàng trễ hẹn.

44. **Tiền chuyển thiếu, thừa, muộn (ODOO-W2-02, `2026-12-23`):** các quy tắc dưới đây đang được áp dụng nhưng doanh nghiệp chưa xác nhận.
    - Không bỏ qua khoản thiếu nào, dù nhỏ. Đơn thiếu 1.000 ₫ cũng chưa được giao.
    - Khoản chuyển thiếu đầu tiên tự giữ hàng thêm 120 phút (`COMMERCE_SHORT_PAYMENT_HOLD_MINUTES`). Muốn giữ tiếp thì nhân viên phải quyết định.
    - Người có quyền đối soát thanh toán được nhận đơn, gia hạn hoặc hủy đơn. Hoàn tiền vẫn cần quyền duyệt hoàn và nhập lại mật khẩu.
    - Khoản thừa luôn trả lại khách, không để làm số dư cho đơn sau.
    - Đơn đủ tiền nhưng sai nội dung chuyển khoản được giữ hàng tới khi cửa hàng quyết định. Chưa có thời hạn hoặc người chịu trách nhiệm cụ thể.

45. **Thu tiền sau cho đơn tại quầy (ODOO-W2-03, `2026-12-24`):** trừ quy tắc ghi là đã chốt, các quy tắc dưới đây đang được áp dụng nhưng doanh nghiệp chưa xác nhận.
    - Ai được bán hàng ở chi nhánh thì được ghi phiếu thu. Chỉ quản lý và quản trị được đảo phiếu.
    - Ngày thu luôn là hôm nay theo giờ Việt Nam. Chưa cho ghi lùi ngày thu.
    - Hàng khách trả lại trừ vào khoản nợ trước, phần dư mới hoàn tiền.
    - Bán chưa thu tiền chưa bắt buộc có hạn trả hoặc hạn mức nợ.
    - **Người dùng đã chốt (`2026-12-24`):** bán chưa thu tiền bắt buộc có tên khách.
    - Không đảo được phiếu thu khi đang chờ hoàn tiền, hoặc khi tiền của phiếu đã được hoàn cho khách.
46. **Đổi giá theo ngày (`ODOO-W2-05`, 2026-12-24)** — Các điểm hệ thống đang chọn, chờ cửa hàng xác nhận:
    - Đổi giá được áp dụng ngay trong ngày. Đơn quầy đã lập, kể cả đơn nháp, giữ giá lúc lập; đơn lập sau dùng giá mới.
    - Quản lý được thêm, thay và ngừng giá mà không cần người thứ hai duyệt.
    - Giá mới có ngày kết thúc thì hết ngày đó không tự quay về giá trước.
    - Thêm một mức giá mới vẫn cho chọn ngày bắt đầu đã qua, như trước. Cần chốt có khóa lại hay không.
47. **Đổi đơn vị gốc (`ODOO-W2-06`, 2026-12-24)** — Các điểm hệ thống đang chọn, chờ cửa hàng xác nhận:
    - Người được sửa danh mục toàn chuỗi thì được đổi tên đơn vị, không cần người thứ hai duyệt.
    - Đơn vị nhập mua của sản phẩm và của nhà cung cấp không tự đổi theo.
    - Sản phẩm chỉ mới có bảng giá, chưa có tồn và giao dịch, thì đổi đơn vị không cần xác nhận.
48. **Đối soát kho hằng ngày (`ODOO-W3-01`, 2026-12-24)** — Các điểm hệ thống đang chọn, chờ cửa hàng xác nhận:
    - Giờ chạy là sau 2 giờ sáng.
    - Kết quả chỉ dành cho người xem được toàn chuỗi. Quản lý cửa hàng không thấy phần lệch của cửa hàng mình.
    - Hàng bắt buộc hạn dùng mà chưa ghi đủ hạn được tính là một chỗ lệch.
49. **Nhập tệp chốt tồn (`ODOO-W3-02`, 2026-12-24)** — Các điểm hệ thống đang chọn, chờ cửa hàng xác nhận:
    - Hàng đã di chuyển trong ngày chốt thì bắt buộc cho biết giờ đếm.
    - Đã kiểm kê hoặc điều chỉnh tay sau giờ đếm thì phải đếm lại, không nhận tệp cũ.
    - Chức năng này hiện chỉ gọi được qua API. Chưa rõ cửa hàng còn cần nhập tồn bằng tệp trên giao diện hay chỉ dùng phiếu kiểm kê.
50. **Khai giá vốn và giới hạn giảm giá (`ODOO-W3-03`, 2026-12-24)** — Các điểm hệ thống đang chọn, chờ cửa hàng xác nhận:
    - Người có quyền xem giá vốn và điều chỉnh kho thì tự khai được, không cần người thứ hai duyệt.
    - Chứng từ chỉ ghi số và ngày, chưa bắt buộc đính kèm ảnh.
    - Giá khai có thể tới 2 chữ số thập phân. Khai bằng tệp thì có cảnh báo khi giá khai cao hơn giá bán nhưng vẫn cho ghi; khai từng mặt hàng thì chưa cảnh báo.
    - Khai bằng tệp: để trống số lượng nghĩa là toàn bộ số chưa có giá vốn ở những nơi người khai được xem. Còn một dòng sai thì cả tệp chưa được ghi.
    - Mức 10% của nhân viên áp dụng cho mọi mặt hàng và mọi cửa hàng.
51. **Bảng quyết định nhập – xuất – điều phối (`UI-DECISION-CORE`, 2026-12-25)** — Các ngưỡng hệ thống đang chọn, chờ cửa hàng xác nhận:
    - Sắp hết hàng: đủ bán không quá 3 ngày. Nhu cầu tăng vọt: tăng từ 50%, ít nhất 5 đơn vị trong 3 đơn.
    - Tồn cao: đủ bán từ 60 ngày, hoặc không bán được mà tồn gấp ba mức tối thiểu. Biên mỏng: dưới 15%. Cận hạn: còn 30 ngày. Gấp: còn 7 ngày.
    - Việc sinh ra khi duyệt có hạn làm là 3 ngày.
    - Quét tự động ba giờ một lần, chỉ cho hai loại sắp hết hàng và nhu cầu tăng vọt.
