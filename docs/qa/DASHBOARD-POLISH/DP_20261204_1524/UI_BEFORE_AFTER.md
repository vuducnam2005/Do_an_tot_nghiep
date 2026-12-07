# UI BEFORE / AFTER — Đối chiếu trực quan & định lượng (`DP_20261204_1524`)

Tất cả ảnh chụp được thực hiện bằng **Antigravity built-in browser** trực tiếp trên `http://127.0.0.1:3000/dashboard`, cùng tập dữ liệu `student_retail_v2_1` (`24/11/2024 – 23/11/2026`, snapshot `suite_20261125_015345_081834_325dda`), đã kiểm tra trực quan từng tệp ảnh và đối chiếu `BROWSER_HOST_FACTS` (`visited_origins: http://127.0.0.1:3000`, `blocked_origins: none`).

---

## 1. Bảng so sánh tổng hợp Trước → Sau

| Hạng mục / Màn hình | Ảnh TRƯỚC (`BEFORE`) | Ảnh SAU (`AFTER` / Production) | Thay đổi & Cải thiện đã xác minh |
| --- | --- | --- | --- |
| **Đầu trang Desktop `1440×900` (Above the fold)** | `screenshots/before_01_top_1440.png` | `screenshots/after_01_top_1440.png` · `screenshots/post_deploy_01_top_1440.png` | Khối lọc & ngữ cảnh rút gọn từ `520px → 112px` (`-78,5%`); thẻ KPI chính đẩy lên từ `y=632px` (bị cắt ở nếp gấp) thành `y=294,5px`; 5 ô ngữ cảnh sạch, Hero Navy nổi bật `4.618.756.400 ₫`, thấy ngay cả 6 KPI + phần đầu biểu đồ `D06` & bảng `D07`. |
| **Desktop rộng `1920×1080` (Toàn cảnh điều hành)** | *(Không vừa 1 hàng trên baseline do cụm lọc & D15 dài)* | `screenshots/post_deploy_05_desktop_1920.png` | Thanh lọc nằm gọn đúng **1 dòng duy nhất**; cả **6 thẻ KPI thẳng hàng `y=245,5px`** (Hero `317px` + 5 thẻ `223px`); toàn bộ `D06` Xu hướng 90 ngày + `D07` Top 5 sản phẩm hiển thị trọn vẹn trong 1 màn hình không cuộn. |
| **Laptop `1280×800` (Responsive KPI Grid)** | *(KPI bị bó hẹp ở chiều ngang nhỏ)* | `screenshots/post_deploy_02_laptop_1280_fixed.png` | Phát hiện lỗi CSS Grid nén Hero card ở lần chạy thử đầu; đã khắc phục bằng `min-w-0` + lưới `3×2` (`307px`/thẻ) ở `1280px` và chuyển sang 6 thẻ 1 hàng từ `2xl` (`1536px`). |
| **Biểu đồ Xu hướng (`D06`) & Top sản phẩm (`D07`)** | `screenshots/before_02_kpi_trend_1440.png` · `screenshots/before_02b_top_products_1440.png` | `screenshots/after_02_core_charts_1440.png` · `screenshots/after_05_d07_top_products_1440.png` | `D06`: tiêu đề 1 dòng, vạch đứng `Bắt đầu dự báo`, banner giải thích `90N` vs `KPI đủ 730 ngày`, bật/tắt chuỗi qua legend và `Bảng số liệu`. `D07`: chuyển `table-fixed` loại bỏ hoàn toàn thanh cuộn ngang ở `1440px`, bổ sung sort `SL bán`/`Doanh thu`, `% kỳ`, `Xem Top 10` và menu `⋮` gọn 4 drill-down. |
| **Tooltip biểu đồ Xu hướng (`D06` Hover)** | `screenshots/before_03_trend_hover_1440.png` | `screenshots/after_03_trend_hover_1440.png` | Tooltip nổi gọn, không tràn khung (`allowEscapeViewBox`), hiển thị rõ ngày `16/11/2026`, Doanh thu `6.267.200 ₫`, Đơn hàng `59`, Sản lượng `271` và chênh lệch kỳ đối chiếu khi bật so sánh. |
| **Cơ cấu danh mục (`D08` Donut — Sửa sai lệch 16,91%)** | `screenshots/before_04_mid_widgets_1440.png` · `screenshots/before_05_d08_hover_1440.png` | `screenshots/after_04_d08_hover_other_1440.png` | **Trước:** chỉ hiện 6/10 danh mục (`83,09%`), mất `781,2 tr ₫`. **Sau:** `Top 5 (72,97%) + Khác (5 danh mục · 27,03% · 1.248.379.200 ₫) = 100,0%` (`4.618.756.400 ₫`); mở rộng nhóm `Khác` trực tiếp, tiêu đề đầy đủ, có toggle `Bảng` 10 dòng. |
| **Trạng thái kết nối (`D17` SourceSyncCard — Xóa khoảng trắng chết)** | `screenshots/before_06b_d17_sync_1440.png` | `screenshots/after_07_deep_tab_ops_1440.png` | **Trước:** xếp dọc `984,8px` một mình bên cột trái, để trống `~388×985px` khoảng trắng chết bên phải. **Sau:** lưới `@container` 3 cột toàn chiều ngang (`501,7px × 1.109px`), giảm `-49,1%` chiều cao, 0 khoảng trắng thừa. |
| **Phân tích chuyên sâu & Chiều cao trang (`1440×900`)** | `screenshots/before_06_lower_widgets_1440.png` · `before_07_deep_widgets_1440.png` · `before_07b_deep_bottom_1440.png` | `screenshots/after_06_deep_tabs_goals_1440.png` · `screenshots/after_08_deep_tab_inventory_1440.png` | Gom 9 khối chuyên sâu thành nhóm tab nghiệp vụ (`Mục tiêu & Phương án`, `Kho hàng & Lợi nhuận`, `Khách hàng & Marketing`, `Kết nối & Hệ thống`, `Trợ lý phân tích`, `Tất cả`) giúp chiều cao trang mặc định giảm **`-63%`** (`8.554px → 3.138px`). |
| **Chế độ cá nhân hóa kéo-thả (`D15`)** | *(Chiếm thanh riêng cố định đầu trang)* | `screenshots/after_09_customize_mode_1440.png` | Khi chọn `Tùy chỉnh ▾ → Sắp xếp trên trang`, tự động mở lưới phẳng với thanh tiêu đề từng khối, đổi cỡ `7/12`, `1/2`, `Toàn chiều ngang`, `↑/↓/Ẩn`, `Lưu bố cục` và `Xong`. |
| **Tablet `768×1024`** | *(Không có baseline riêng)* | `screenshots/after_12_tablet_768.png` | Bố cục 2 cột mượt mà, Hero doanh thu toàn chiều ngang phía trên 5 thẻ KPI gọn, `0px` tràn ngang. |
| **Mobile `375×812` (Đầu trang & Bảng D07)** | `screenshots/before_08_mobile_top_375.png` · `screenshots/before_09_mobile_kpi_375.png` | `screenshots/post_deploy_03_mobile_375_clean.png` · `screenshots/post_deploy_03b_mobile_d07_375.png` · `screenshots/after_14_mobile_kpi_375.png` | Thanh lọc rút từ **`1.347px → 58px`** (`-95,7%`), tổng chiều cao trang giảm từ `16.874px → 8.545px` (`-49,4%`), bảng `D07` vừa gọn `288px`, xác nhận **`0px` tràn ngang** bằng thao tác cuộn ngang thực tế. |
| **Phân quyền RBAC `Viewer` (`1440×900`)** | *(Chưa có bằng chứng tách biệt)* | `screenshots/post_deploy_04_viewer_dedup_1440.png` | Tab `Kết nối & Hệ thống`, `Trợ lý AI`, `Dữ liệu bán hàng` được ẩn sạch; khử trùng lặp còn đúng **`1`** banner cảnh báo phạm vi chi nhánh trung thực (thay vì 2 banner giống hệt nhau). |

---

## 2. Ghi nhận điểm nhỏ đã soi kỹ & còn lại (Minh bạch)

- **Đã phát hiện và sửa ngay trong phiên (4 vòng soi ảnh thật):**
  1. Thanh cuộn ngang bên trong `D07` ở `1440px` che cột `Doanh thu`/`⋮` → Đã sửa bằng `table-fixed` & căn cột chuẩn.
  2. Cắt chữ tiêu đề `D06` (`"thu"` xuống dòng), `D08` (`"Phân bổ theo dan..."`) và ngày trên `D03` → Đã sửa trọn vẹn 1 dòng.
  3. Lỗi CSS Grid nén thẻ Hero KPI ở `1280px` → Đã sửa bằng `min-w-0` + lưới `3×2` (`307px`/thẻ).
  4. Trùng lặp 2 banner lỗi đỏ trên `Viewer` & tràn ngang `44px` trên `375px` do `max-sm:min-w-[400px]` → Đã sửa sạch, xác nhận lại `1` banner & `0px` tràn ngang trên production build cuối `wHjdwu9ZZN8UnU5I9-Tnh`.
- **Ghi chú hiển thị nhỏ còn lại (không phải lỗi chức năng, ưu tiên thấp):**
  - Ở mobile `375px`, trong ô `Sản phẩm` của bảng `D07` (`post_deploy_03b_mobile_d07_375.png`), hậu tố `· SL 1.976` đặt ở cuối dòng phụ cùng mã SKU và tên danh mục nên bị dấu `...` rút gọn khi tên danh mục dài (người dùng vẫn xem đầy đủ khi mở `Xem chi tiết →` hoặc xoay ngang).
  - Trên sidebar của `Viewer`, 2 nhóm `Dữ liệu & Tài liệu (1)` và `Hệ thống (1)` vẫn hiển thị 1 mục con được cấp quyền đọc (giữ nguyên đúng cấu hình RBAC hiện hành của `nav-items.ts`, không tự ý sửa phạm vi quyền).
