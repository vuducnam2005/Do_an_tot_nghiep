# Báo Cáo Agent A4 — Analytics & Decisions Lead (`SR_20261204_1750` · M3)

- **Agent thực thi:** A4 (Analytics & Decisions Lead — 11 phân hệ Phân tích, Dự báo, Quyết định & Tiếp thị: `/analytics`, `/reports`, `/forecasting`, `/anomalies`, `/decisions`, `/scenarios`, `/customers`, `/marketing`, `/product-recommendations`, `/experiments`, `/alerts`)
- **Phạm vi khóa quyền sở hữu (Write Lock):**
  - `apps/web/src/app/{analytics,reports,forecasting,anomalies,decisions,scenarios,customers,marketing,product-recommendations,experiments,alerts}/page.tsx`
  - `apps/web/src/components/{analytics,reports,forecasting,anomalies,decisions,scenarios,customers,marketing,product-recommender,experiments,alerts}/*`
  - `apps/web/tests/unit/{forecast,decision,scenario,anomaly,alert,customer,marketing,product-recommender,experiments,plain-language}*.test.mjs`
  - `docs/qa/SYSTEM-REFINEMENT/SR_20261204_1750/agents/A4_REPORT.md`
- **Tuân thủ hàng rào bất biến:** Không dừng/kill/restart `9router` (`:20128`) hay tiến trình `:3000` / `:8000`; không chạy `npm run build` ghi đè `.next`; không chạm bất kỳ tệp dùng chung nào ngoài danh sách sở hữu độc quyền của A4; bảo toàn 100% hợp đồng API, phân quyền RBAC, `data-testid`, trạng thái `Loading / Empty / Error`, và kỷ luật trung thực dữ liệu (không bao giờ gọi `100 - WAPE` là độ chính xác, không hiển thị nhãn `demo`/`giả lập`/`dữ liệu mẫu`/`synthetic`/`mock` trên UI).

---

## 1. Tóm Tắt Các Lỗi Giao Diện Đã Xử Lý Triệt Để Trên Cả 11 Phân Hệ

1. **Xóa sạch thẻ `<main>` / `<h1>` lồng lặp & thu gọn khối đầu trang trên cả 11 route (`REMOVE / COMBINE`):**
   - Đổi thẻ `<main>` bên trong `/scenarios` (`scenarios-view.tsx`) thành `<div>` và đổi toàn bộ thẻ `<h1>` trong màn hình thông báo phân quyền của `/customers`, `/marketing`, `/product-recommendations`, `/experiments` sang `<h2>`. Kết quả quét tự động trên toàn bộ 11 phân hệ: **`0` thẻ `<main>` con, `0` thẻ `<h1>` con** (toàn trang chỉ có duy nhất 1 `<main>` và 1 `<h1>` từ `AppShell`).
   - Loại bỏ toàn bộ các Card giới thiệu đầu trang lặp lại tiêu đề & đoạn mô tả của `AppShell` Header; gom các dải trạng thái, nút chọn tab và bộ lọc rời rạc thành **1 thanh Tab 1 hàng ngang (`overflow-x-auto`, `shrink-0 whitespace-nowrap`) kết hợp Thanh lọc / Hành động gọn gàng (`p-3.5`)**, giúp dải KPI, biểu đồ chính và bảng dữ liệu xuất hiện ngay trong khung nhìn đầu tiên (`1440×900`).

2. **Khắc phục triệt để từng điểm nóng thị giác từ ảnh chụp Baseline M1:**
   - **`/forecasting` (`step_42_shot_1.png`):**
     + Sửa dứt điểm 3 thẻ KPI tiền tệ bị rớt ký tự `₫` xuống dòng riêng (`45.388.931` / `₫`) bằng cỡ chữ `text-xl xl:text-2xl font-bold tabular-nums whitespace-nowrap` và padding gọn `p-3.5`.
     + Đổi tiêu đề thẻ KPI từ chữ IN HOA toàn bộ (`TỔNG DỰ KIẾN 7 NGÀY`, `SAI LỆCH TRỌNG SỐ KIỂM CHỨNG`) sang chữ thường tiếng Việt chuẩn (`Tổng dự kiến 7 ngày`, `Bình quân mỗi ngày`, `Ngày dự kiến cao nhất`, `Sai số kiểm chứng`).
     + Chuyển khung xám 5 tab bị rớt thành 3 hàng lẻ tẻ thành **thanh Tab 1 hàng ngang sắc nét** (`overflow-x-auto` trên mobile, `whitespace-nowrap` từng tab) gộp chung dải chọn mục tiêu/chân trời dự báo.
     + Chuyển các thuật ngữ học thuật sâu (`MinT`, `Croston/SBA/TSB`, mã `model_...`, mã băm, bảng kiểm định chéo từng bước/lát cắt) vào khối thu gọn `<details>` **`Chi tiết phương pháp & kiểm định`**, giữ nổi bật biểu đồ dự báo, khoảng tham khảo và bảng đối chứng phương pháp cơ sở (tuyệt đối không gọi `100 - WAPE` là độ chính xác).
   - **`/analytics`:**
     + Thay thế 4 thẻ KPI gắn icon bên hẹp gây cắt chữ số `4.618.756.400 ₫` ở mép phải và cắt tiêu đề (`Số đơn hàng du...`, `Tổng sản lượng ...`) bằng 4 thẻ KPI toàn chiều rộng (`whitespace-nowrap tabular-nums`, tiêu đề đầy đủ `Số đơn hàng duy nhất`, `Tổng sản lượng bán`).
     + Gom card công cụ 3 nút xếp dọc để trống khoảng trắng lớn ở giữa với thanh 5 tab và bộ lọc thành **1 thanh công cụ ngang đồng nhất**; làm rõ đơn vị bảng `ABC-XYZ` và thu gọn công thức ngưỡng vào `<details data-testid="abc-xyz-policy-banner">`.
   - **`/decisions` (`step_44_shot_1.png`):**
     + Gom 3 card rời rạc đầu trang (card 3 nút tab + card 5 badge trạng thái + card `Khoảng thời gian & Bộ lọc` cao 3 dòng) thành **1 thanh Tab + thanh Lọc 1 dòng gọn gàng**; khóa `whitespace-nowrap` cho nút `30 ngày` (không còn gãy `30` / `ngày`), đẩy hàng 4 thẻ KPI (`Cần xem xét ngay: 34`...) lên ngay vùng nhìn đầu tiên.
     + Phân biệt rõ nghĩa 3 cấp hành động vận hành (`Đánh dấu đã xem` ≠ `Tạo đề xuất` ≠ `Phê duyệt`) và định dạng mã `snap_...` trong đề xuất thành nhãn tiếng Việt thân thiện (`formatDecisionSnapshotLabelVi`).
   - **`/scenarios`:**
     + Xóa hiển thị thô 20 mã `snap_ace19adddebb442dca41` trong dropdown và badge màn hình chính — định dạng qua `formatScenarioSnapshotOptionVi` / `formatScenarioSnapshotBadgeVi` thành **`Phiên dữ liệu hiện hành`** hoặc kèm ngày chụp (chỉ giữ mã kỹ thuật trong tooltip `title`).
     + Đưa 6 tab và nút `+ Tạo phương án mới` lên 1 hàng ngang; chuyển toàn bộ mô tả kỹ thuật sâu (`PCG64`, `Gaussian Copula`, `MILP HiGHS`, seed tái lập, ràng buộc đại số) vào khối mở rộng `<details>` **`Chi tiết mô hình tính toán`**, giữ biểu đồ so sánh phương án, ma trận độ nhạy `Giá × Sản lượng` và biểu đồ phân phối rủi ro nổi bật, dễ đọc.
   - **`/customers` (`route_customers_1440x900.png`):**
     + **Xóa dứt điểm câu lặp y hệt nhau 2 lần liên tiếp** trong banner khách lẻ không định danh (`"Toàn bộ 21.334 đơn hàng trong kỳ hiện là giao dịch khách lẻ..."`), gom gọn thành 1 dòng thông báo trung thực, súc tích (`customers-anonymous-only-banner`).
     + Đưa 4 tab lên thanh công cụ đầu trang (`whitespace-nowrap`), khóa `whitespace-nowrap tabular-nums` trên 5 thẻ KPI, và chuyển chi tiết tâm cụm `KMeans` / chỉ số Brier kiểm chứng thời gian vào phần mở rộng `<details>`.
   - **`/reports`, `/anomalies`, `/marketing`, `/product-recommendations`, `/experiments`, `/alerts`:**
     + Đưa toàn bộ thanh Tab trên cả 6 trang về đúng **1 hàng ngang (`overflow-x-auto`, `shrink-0 whitespace-nowrap`)** gộp chung thanh lọc & nút hành động đầu trang.
     + Trên `/reports`: chuyển lưới 8 thẻ loại báo cáo cao chiếm chỗ thành dải chọn nhanh dạng pill ngang (`report-type-card-*` giữ nguyên `data-testid`), đưa thẻ KPI và bảng dữ liệu báo cáo lên trước khối tóm tắt AI tùy chọn.
     + Trên `/anomalies` & `/alerts`: ẩn toàn bộ mã nội bộ `aevt_...`, `alrt_...`, `otask_...`, `arun_...`, `snap_...` khỏi tiêu đề/tóm tắt hiển thị (qua `cleanAlertVisibleTextVi` và tooltip `title`); gom 3 thanh điều khiển rời rạc trên `/alerts` thành 1 thanh công cụ duy nhất đặt ngay trên 5 thẻ KPI và khung Hộp thư 2 cột.
     + Trên `/marketing`, `/product-recommendations` & `/experiments`: xóa tiêu đề/mô tả lặp `AppShell`, ẩn mã `snap_...` thành `Phiên dữ liệu hiện hành`, chuyển thuật ngữ thống kê/xếp hạng chuyên sâu (`CUPED`, `AIPW`, `Holm-Bonferroni`, `E-value`, `MMR`, `Item-kNN`, bảng xếp hạng ứng viên chi tiết, 6 tiêu chí kiểm định giả định) vào khối mở rộng `<details>` và bộ lọc thuật ngữ tiếng Việt (`cleanExperimentMethodCopyVi`, `sanitizeRecommenderExplanationVi`).

---

## 2. Ma Trận Quyết Định Giao Diện (`KEEP / COMBINE / MOVE / REMOVE`) — 11 Route Của A4

| Route | Thành phần / Khối UI | Quyết định | Trước khi sửa | Sau khi sửa | Lý do nghiệp vụ & UX |
| --- | --- | --- | --- | --- | --- |
| `/analytics` | Card công cụ 3 nút dọc + Thanh 5 Tab + Khung lọc | **COMBINE** | Card công cụ xếp dọc để trống mảng trắng lớn, tách rời khỏi Tab và Bộ lọc | 1 thanh Toolbar ngang (5 Tab `whitespace-nowrap` + `Làm mới` / `Xuất CSV` / `Báo cáo`) nối liền lưới lọc gọn | Giải phóng ~220px chiều cao đầu trang, đưa KPI và biểu đồ lên ngay tầm mắt |
| `/analytics` | 4 thẻ KPI đầu trang & chính sách `ABC-XYZ` | **KEEP & REFINE / MOVE** | Thẻ gắn icon bên hẹp làm cắt chữ `4.618.756.400 ₫` và tiêu đề `Số đơn hàng du...` | Thẻ KPI toàn chiều rộng (`whitespace-nowrap tabular-nums`), tiêu đề hiển thị trọn chữ; thu gọn công thức ngưỡng `ABC-XYZ` vào `<details>` | Đọc số tiền lớn hàng tỷ đồng không bị tràn/cắt chữ |
| `/reports` | Thanh 3 Tab + Lưới 8 thẻ loại báo cáo + Nút xuất | **COMBINE** | Thanh tab bọc dòng + lưới 8 card lớn lặp lại tiêu đề bên dưới đẩy bảng tụt sâu | Thanh Tab 1 hàng ngang + dải pill chọn nhanh 8 mẫu báo cáo (`whitespace-nowrap`) cùng hàng nút `Xuất CSV` / `In PDF` | Chọn mẫu báo cáo nhanh trên 1 dải, thấy ngay thẻ tổng hợp và bảng chi tiết |
| `/reports` | Khối tóm tắt AI theo yêu cầu (`report-ai-card`) | **MOVE** | Đặt chắn ngang phía trên bảng dữ liệu báo cáo dù mặc định chưa bấm tạo | Đặt ngay bên dưới bảng dữ liệu chi tiết báo cáo | Ưu tiên số liệu gốc đã đối soát lên màn hình đầu tiên |
| `/forecasting` | 4 thẻ KPI dự báo & sai số kiểm chứng | **KEEP & REFINE** | Tiêu đề IN HOA toàn bộ; giá trị `45.388.931 ₫` bị rớt ký tự `₫` xuống dòng riêng | Tiêu đề chữ thường chuẩn (`Tổng dự kiến 7 ngày`...); cỡ chữ `text-xl xl:text-2xl whitespace-nowrap tabular-nums` | Chuẩn hóa thẩm mỹ Enterprise SaaS, chống gãy dòng đơn vị tiền tệ |
| `/forecasting` | Khung 5 Tab + Bộ chọn mục tiêu/chân trời + Thuật ngữ ML | **COMBINE / MOVE** | Khung xám 5 tab gãy thành 3 hàng lẻ tẻ; lộ mã `snap_...`, `model_...`, `MinT`, `Croston/SBA/TSB` dày đặc | Thanh 5 Tab 1 hàng ngang sắc nét + bộ lọc gọn; chuyển `MinT`, `Croston/SBA/TSB`, bảng fold/step vào `<details>` `Chi tiết phương pháp & kiểm định` | Nhà quản lý nắm ngay đường dự báo và đối chứng cơ sở mà không ngợp thuật ngữ học thuật |
| `/anomalies` | Card giới thiệu đầu trang & badge `arun_...` | **REMOVE / COMBINE / MOVE** | Lặp lại tiêu đề `AppShell`, hiện thô `Phiên dò: arun_...`; kịch bản tiêm kiểm chứng trải dài | Xóa header lặp; gộp 2 Tab `whitespace-nowrap` + cổng chất lượng + bộ lọc 6 cột vào 1 card; cất `arun_...` vào tooltip và chi tiết kiểm định vào `<details>` | Đưa 4 thẻ KPI và danh sách sự kiện bất thường lên ngay đầu màn hình |
| `/decisions` | 3 Card đầu trang (Tab + 5 Badge trạng thái + Bộ lọc 3 dòng) | **COMBINE** | 3 khối card rời rạc chiếm gần hết màn hình đầu tiên; nút `30 ngày` gãy thành 2 dòng | Gom thành **1 thanh Tab + Lọc gọn gàng**, khóa `whitespace-nowrap` cho `7 ngày` / `14 ngày` / `30 ngày` / `90 ngày` | Hàng KPI (`Cần xem xét ngay: 34`...) và danh sách cảnh báo xuất hiện ngay vùng nhìn đầu tiên |
| `/decisions` | Thao tác xử lý & mã phiên dữ liệu trên Đề xuất | **KEEP & REFINE** | Dễ nhầm giữa xem cảnh báo và duyệt quyết định; lộ mã `snap_...` thô | Tách rõ `Đánh dấu đã xem` / `Tạo đề xuất` / `Phê duyệt`; đổi `snap_...` sang nhãn tiếng Việt `formatDecisionSnapshotLabelVi` | Rõ trách nhiệm phân quyền RBAC và thân thiện với người duyệt |
| `/scenarios` | Thẻ `<main>` lồng nhau, 20 mã `snap_...` & thuật ngữ `PCG64` / `Copula` / `MILP HiGHS` | **REMOVE / KEEP & REFINE / MOVE** | `<main>` lồng trong `AppShell`; lộ 20 mã `snap_ace19adddebb442dca41` trong select/badge; chú thích toán học dài trên đầu biểu đồ | Đổi `<main>` → `<div>`; định dạng thành `Phiên dữ liệu hiện hành` (mã kỹ thuật trong tooltip); gom 6 Tab + CTA 1 dòng; chuyển `PCG64`, `Gaussian Copula`, `MILP HiGHS` vào `<details>` `Chi tiết mô hình tính toán` | Giữ đúng 1 `<main>`, làm nổi bật biểu đồ so sánh phương án, ma trận `Giá × Sản lượng` và phân phối rủi ro |
| `/customers` | Banner khách lẻ không định danh (`customers-anonymous-only-banner`) | **REMOVE / COMBINE** | Lặp nguyên văn 2 lần liên tiếp câu `"Toàn bộ 21.334 đơn hàng trong kỳ hiện là giao dịch khách lẻ..."` | Xóa câu lặp từ ghi chú phụ, gom thành **1 dòng thông báo trung thực, súc tích** kèm nút mở hướng dẫn gắn mã | Xóa lỗi lặp câu phản cảm trên baseline M1, tiết kiệm chiều cao màn hình đầu |
| `/customers` | Thanh 4 Tab, 5 thẻ KPI & chi tiết phân cụm `KMeans` | **COMBINE / MOVE** | Tab nằm dưới KPI, thuật ngữ tâm cụm `KMeans` & Brier trải rộng | Đưa 4 Tab `whitespace-nowrap` lên thanh công cụ đầu trang; khóa `whitespace-nowrap` cho KPI; chuyển chi tiết `KMeans` / Brier vào `<details>` | Giữ hành trình khách hàng và phân tầng mua lại 30 ngày nổi bật, dễ đọc |
| `/marketing` | Header lặp `AppShell` + Thanh 4 Tab + Khối thuyết minh 2 đoạn | **REMOVE / COMBINE / MOVE** | Lặp tiêu đề & phụ đề dài; thẻ KPI hẹp bên; hộp phương pháp 2 đoạn chiếm chỗ đầu trang | Xóa header lặp; gộp 4 Tab `whitespace-nowrap` + lọc 4 cột vào 1 thanh; thẻ KPI rộng `whitespace-nowrap`; chuyển hộp phương pháp xuống `<details>` cuối trang | Đưa ngay 4 thẻ KPI và bảng chiến dịch / mã ưu đãi lên đầu trang |
| `/product-recommendations` | Đoạn mô tả lặp + Thanh 4 Tab + Bảng ứng viên `MMR` / `Item-kNN` | **REMOVE / COMBINE / MOVE** | Đoạn mở đầu lặp `AppShell`; lộ thuật ngữ `MMR`, `Item-kNN` và bảng 7 cột kỹ thuật dài | Gộp 4 Tab `whitespace-nowrap` + bộ lọc vào 1 thanh gọn; lọc sạch `MMR`/`Item-kNN` qua `sanitizeRecommenderExplanationVi`; thu gọn bảng ứng viên kỹ thuật vào `<details>` dưới biểu đồ | Giữ giỏ hàng gợi ý mua kèm và biểu đồ đánh giá sạch sẽ, dễ hành động |
| `/experiments` | Header lặp + Mã `snap_...` thô + Thuật ngữ `CUPED`/`AIPW`/`Holm-Bonferroni`/`E-value` | **REMOVE / COMBINE / MOVE** | Lặp tiêu đề `AppShell`; hiện thô `snap_ace19adddebb442dca41`; trải rộng 6 ô kiểm định thống kê sâu trong ngăn kéo | Gộp 4 Tab 1 hàng ngang + nút hành động + lọc chi nhánh/thiết kế; đổi `snap_...` thành `Phiên dữ liệu hiện hành`; Việt hóa qua `cleanExperimentMethodCopyVi` và gom kiểm định thống kê sâu vào `<details>` | Làm nổi bật mức tác động, khoảng ước lượng, biểu đồ phân nhóm và bảng lợi ích ròng chính sách |
| `/alerts` | 3 thanh điều khiển rời rạc + Mã nội bộ `aevt_...` / `alrt_...` | **COMBINE / KEEP & REFINE** | Thanh chi nhánh trên cùng, sau đó 5 KPI, rồi thanh 3 Tab, rồi thanh lọc hộp thư/công việc tách rời | Gom cả 3 thanh thành **1 Toolbar hợp nhất đầu trang** (3 Tab `whitespace-nowrap` + Chi nhánh + Hành động + Lọc ngữ cảnh); lọc sạch mã `aevt_...`/`alrt_...` khỏi văn bản hiển thị (`cleanAlertVisibleTextVi`, chỉ giữ mã trong tooltip) | Đưa trọn vẹn 5 thẻ KPI và bố cục Hộp thư 2 cột lên ngay khung nhìn đầu tiên |

---

## 3. Danh Sách Tệp Đã Tạo / Sửa (100% Thuộc Quyền Sở Hữu Độc Quyền Của A4)

1. `apps/web/src/app/analytics/page.tsx`
2. `apps/web/src/components/analytics/analytics-view.tsx`
3. `apps/web/src/components/reports/reports-view.tsx`
4. `apps/web/src/components/reports/report-preview-panels.tsx`
5. `apps/web/src/app/forecasting/page.tsx`
6. `apps/web/src/components/forecasting/forecast-helpers.ts`
7. `apps/web/src/components/forecasting/forecasting-view.tsx`
8. `apps/web/src/components/forecasting/forecast-research-panel.tsx`
9. `apps/web/src/components/forecasting/forecast-governance-panels.tsx`
10. `apps/web/src/components/anomalies/anomalies-view.tsx`
11. `apps/web/src/app/decisions/page.tsx`
12. `apps/web/src/components/decisions/decision-helpers.ts`
13. `apps/web/src/components/decisions/decisions-view.tsx`
14. `apps/web/src/components/decisions/decision-proposals-tab.tsx`
15. `apps/web/src/app/scenarios/page.tsx`
16. `apps/web/src/components/scenarios/scenario-helpers.ts`
17. `apps/web/src/components/scenarios/scenarios-view.tsx`
18. `apps/web/src/components/scenarios/simulation-optimization-panels.tsx`
19. `apps/web/src/app/customers/page.tsx`
20. `apps/web/src/components/customers/customer-helpers.ts`
21. `apps/web/src/components/customers/customers-view.tsx`
22. `apps/web/src/app/marketing/page.tsx`
23. `apps/web/src/components/marketing/marketing-view.tsx`
24. `apps/web/src/app/product-recommendations/page.tsx`
25. `apps/web/src/components/product-recommender/product-recommender-helpers.ts`
26. `apps/web/src/components/product-recommender/product-recommender-view.tsx`
27. `apps/web/src/app/experiments/page.tsx`
28. `apps/web/src/components/experiments/experiments-helpers.ts`
29. `apps/web/src/components/experiments/experiments-view.tsx`
30. `apps/web/src/components/experiments/experiment-detail-drawer.tsx`
31. `apps/web/src/components/alerts/alert-helpers.ts`
32. `apps/web/src/components/alerts/alerts-view.tsx`
33. `apps/web/tests/unit/experiments-helpers.test.mjs`
34. `apps/web/tests/unit/alert-helpers.test.mjs`
35. `docs/qa/SYSTEM-REFINEMENT/SR_20261204_1750/agents/A4_REPORT.md`

---

## 4. Kết Quả Kiểm Thử Tự Động Thực Tế

1. **Bộ 10 Unit Test Suites của A4 (`42/42 PASS — 0 fail`):**
   - Lệnh chạy:
     ```bash
     node --test apps/web/tests/unit/forecast-helpers.test.mjs apps/web/tests/unit/decision-helpers.test.mjs apps/web/tests/unit/scenario-helpers.test.mjs apps/web/tests/unit/anomaly-helpers.test.mjs apps/web/tests/unit/alert-helpers.test.mjs apps/web/tests/unit/customer-helpers.test.mjs apps/web/tests/unit/marketing-helpers.test.mjs apps/web/tests/unit/product-recommender-helpers.test.mjs apps/web/tests/unit/experiments-helpers.test.mjs apps/web/tests/unit/plain-language.test.mjs
     ```
   - Kết quả thực tế: **`tests 42 | pass 42 | fail 0 | duration_ms 314.4937`** (bao gồm toàn bộ kiểm định chống lộ thuật ngữ kỹ thuật/demo của `plain-language.test.mjs`, `customer-helpers.test.mjs`, `scenario-helpers.test.mjs`, `product-recommender-helpers.test.mjs`).

2. **Kiểm tra ESLint trên toàn bộ 11 trang & 11 thư mục component của A4 (`PASS — 0 errors, 0 warnings`):**
   - Lệnh chạy:
     ```bash
     cd apps/web && npx eslint src/app/analytics/page.tsx src/app/reports/page.tsx src/app/forecasting/page.tsx src/app/anomalies/page.tsx src/app/decisions/page.tsx src/app/scenarios/page.tsx src/app/customers/page.tsx src/app/marketing/page.tsx src/app/product-recommendations/page.tsx src/app/experiments/page.tsx src/app/alerts/page.tsx src/components/analytics src/components/reports src/components/forecasting src/components/anomalies src/components/decisions src/components/scenarios src/components/customers src/components/marketing src/components/product-recommender src/components/experiments src/components/alerts
     ```
   - Kết quả thực tế: **Exit code `0` (`0` lỗi, `0` cảnh báo).**

3. **Kiểm tra TypeScript Strict (`npx tsc --noEmit`) & Quét Semantic `<main>` / `<h1>` (`PASS cho toàn bộ phạm vi A4`):**
   - Quét `<main\b|<h1\b` trên toàn bộ 11 `page.tsx` và 11 thư mục `components/*` của A4: **`0` kết quả** (chỉ có duy nhất `<main>` và `<h1>` của `AppShell`).
   - Chạy `npx tsc --noEmit` tại `apps/web`: **`0` lỗi TypeScript trên toàn bộ 34 tệp của A4** *(ghi chú trung thực: tiến trình `tsc --noEmit` toàn cục chỉ còn báo lỗi tạm thời ở `dashboard-view.tsx`, `dashboard-side-widgets.tsx` thuộc phạm vi A2 và `audit-security-view.tsx` thuộc phạm vi A5 đang chỉnh sửa song song).*

---

## 5. Vấn Đề Tồn Tại / Blocker & Bước Tiếp Theo

- **Blocker thuộc phạm vi A4:** Không có (`0` blocker).
- **Bước tiếp theo đề xuất (M4):** Sau khi toàn bộ các nhánh M2/M3 hợp nhất xong TypeScript toàn cục, chạy build cô lập và bàn giao cho Agent **A7 (Browser QA & Release Verifier)** chụp ảnh đối chiếu `before/after` trên cả 11 route của A4 ở kích thước `1440×900` và `375×812`.
