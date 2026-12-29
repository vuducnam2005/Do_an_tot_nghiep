# Báo cáo tiến độ & Nghiệm thu — Thiết kế lại UX Cố vấn kinh doanh & Dự báo nhu cầu (đồng bộ Hỗ trợ quyết định)

- **Ngày hoàn thiện:** 2026-12-19 (Asia/Saigon)
- **Phạm vi:** Phân hệ **Cố vấn kinh doanh** (`/advisor`, `/advisor/[tab]`), **Dự báo nhu cầu** (`/forecasting`) và liên kết hai chiều với **Hỗ trợ quyết định** (`/decisions`), giữ nguyên kiến trúc Next.js App Router + FastAPI Modular Monolith + PostgreSQL + DuckDB/Parquet.
- **Trạng thái hoàn thành:** Hoàn thiện mã nguồn Backend & Frontend, đã kiểm chứng tự động (`pytest`, Node unit tests, `tsc --noEmit`, `eslint`, `next build`, Playwright E2E 30/30 kiểm tra trên Desktop 1440×900 và Mobile 375×812), đã dựng lại stack Docker local tại `http://127.0.0.1:3000` và `http://127.0.0.1:8000`.

---

## 1. Các nhược điểm hiện trạng đã phát hiện và khắc phục

### A. Lỗi thực tế phát hiện ở Backend & tích hợp API
1. **Lỗi HTTP 500 trên `/api/v1/advisor/overview` khi có điều khoản nhà cung cấp (`SupplierProductTerm`):** `services/api/app/modules/advisor/service.py` từng gọi thuộc tính không tồn tại `term.min_order_qty`. Đã sửa sang tính MOQ và bội số đặt hàng theo đơn vị tồn cơ sở: `moq_purchase_units * unit_conversion_factor` và làm tròn theo `order_multiple_purchase_units * unit_conversion_factor`, kèm test hồi quy trong `test_business_advisor_and_lots.py`.
2. **Lỗi HTTP 422 trên `/api/v1/replenishment/preview` cho chế độ `CHAIN_SKU`:** Dịch vụ bổ sung hàng yêu cầu `target_location_id` (kho/chi nhánh nhận hàng đích) khi đánh giá cấp chuỗi theo mặt hàng/danh mục. Đã bổ sung bộ chọn `Kho/CN nhận` trong khối **Chuẩn bị hàng theo dự báo** (`ForecastReplenishmentBridge`), tự thừa kế chi nhánh từ ngữ cảnh Cố vấn hoặc kho/chi nhánh xác thực đầu tiên.
3. **Race condition khi bấm liên tiếp hai nút lọc trên trang Dự báo:** Hai cú click sát nhau (`Toàn hệ thống` → `Doanh thu`) trước đây đọc closure `searchParams` cũ nên lần bấm thứ hai ghi đè phạm vi trước đó. Đã bổ sung `pendingUrlRef` đồng bộ trong `syncUrl` để các thao tác đổi bộ lọc liên tiếp luôn nguyên tử.

### B. Điều hướng & Bố cục chung Cố vấn kinh doanh (`/advisor`)
1. **Xóa lặp thanh điều hướng 5 mục trên Desktop:** Khi sidebar đang mở rộng (`lg` trở lên), chỉ giữ điều hướng chính ở sidebar; thanh tab ngang chỉ hiển thị trên tablet hoặc khi người dùng thu gọn sidebar (`data-sidebar-collapsed="true"`). Trên điện thoại (`< 640px`), dùng dropdown chọn mục gọn kèm nút bật/tắt **Bộ lọc** để Tóm tắt điều hành hiển thị ngay màn hình đầu tiên.
2. **Nâng cấp phân cấp và accessibility của Sidebar:** Tăng cỡ chữ mục con lên `13px`, icon `16px` đồng bộ, trạng thái active/hover/focus rõ ràng, hỗ trợ phím mũi tên `ArrowUp`/`ArrowDown`/`Home`/`End` và đồng bộ `aria-current="page"` theo URL lẫn khi drilldown từ KPI.
3. **Phân tách mốc thời gian rõ ràng (Temporal Boundary Strip):** Mọi tab đều hiển thị riêng 3 mốc: **Bán hàng (từ–đến)**, **Đối chiếu kỳ**, và **Tồn kho & hạn dùng tại ngày hiện tại (không phải tồn lịch sử)**; kèm tìm kiếm có debounce 300ms không gây ghi đè kết quả cũ.

### C. Thiết kế lại 5 mục Cố vấn kinh doanh
1. **Tổng quan:**
   - Thêm **Tóm tắt điều hành** sinh từ quy tắc backend (`executive_summary_vi`), không tự động gọi AI mỗi lần tải/chuyển tab (đã kiểm chứng `0` request `/advisor/ai-explain`), chỉ gọi khi bấm **"Hỏi AI giải thích thêm"**.
   - 3–4 KPI trọng tâm (ẩn hoàn toàn Lãi gộp với tài khoản không có quyền `finance:view_cost`), có đơn vị, mốc ngày và bấm drilldown thẳng sang tab đích.
   - Biểu đồ xu hướng doanh thu đơn chuỗi với tùy chọn bật/tắt đường kỳ so sánh; hai khối song song **"Đang bán tốt"** và **"Cần chú ý"**; khối **"Việc ưu tiên cần xử lý"** tái sử dụng nguồn Việc nên làm và dẫn thẳng sang Dự báo / Hỗ trợ quyết định.
2. **Sức bán & xu hướng:**
   - 6 chế độ lọc có đếm số lượng mặt hàng (`Tất cả`, `Bán chạy`, `Bán chậm`, `Chưa phát sinh bán`, `Đang tăng`, `Đang giảm`), thu gọn dạng `<select>` trên mobile.
   - Chuyển đổi chuỗi thời gian `Doanh thu` / `Số đơn`, biểu đồ ngang xếp hạng ghi rõ `Top N / tổng M mặt hàng`, cơ cấu danh mục theo doanh thu (tính cộng 100%, không dùng biểu đồ tròn cho tỷ lệ đơn có thể vượt 100%).
   - Bảng mặc định gọn 7 cột (có nút mở rộng cột phụ), phân trang đầy đủ, xử lý trung thực kỳ trước bằng 0 / thiếu kỳ so sánh / kỳ chưa trọn / hết hàng nên không phát sinh bán / nhiều đơn vị tính khác nhau không cộng gộp.
3. **Tồn kho & hạn dùng:**
   - Chia rõ 2 vùng: **A. Tình trạng tồn kho hiện tại** (tách rõ tồn khả dụng được phép bán, tổng tồn, đang đặt giữ, hàng đang về; hiển thị ước tính đủ bán 1 chữ số thập phân rõ ràng, bỏ dấu `~` dễ nhầm thành âm; gắn cột chi nhánh, nút `Dự báo` và `Nhập lô`) và **B. Lô hàng và hạn sử dụng** (6 khoảng hoàn toàn **không chồng lấn**: `Đã hết hạn`, `Còn 0–7 ngày`, `Còn 8–14 ngày`, `Còn 15–30 ngày`, `Còn trên 30 ngày`, `Chưa có hạn dùng`, đếm tách biệt Lô / Sản phẩm / Đơn vị hàng).
   - Không đánh dấu `an toàn` cho hàng chưa có hạn dùng (nhãn trung tính `"Bình thường"` cho mức tồn ổn định), hiển thị ngày hết hạn & số ngày còn lại trực tiếp (không tự chế thanh phần trăm rủi ro), và gắn trạng thái `"Đã khóa hết hạn"` cho lô đã quá hạn.
4. **Lãi gộp:**
   - Giữ đúng thuật ngữ **Lãi gộp** (nêu rõ không phải lãi ròng), công bố độ phủ giá vốn ngay trên thẻ KPI và biểu ngữ cảnh báo (không coi thiếu giá vốn là 0₫, không lấy trung bình đơn giản biên %).
   - Biểu đồ cột ngang tách trục giá trị âm sang trái trục 0₫ (màu đỏ), chuyển đổi độc lập `Lãi gộp (VND)` và `Biên lãi gộp (%)` (không trộn 2 thang đo). Các mặt hàng doanh thu `0₫` chưa có biên kỳ hiển thị nhãn trung tính `"Chưa phát sinh bán"`.
   - Khóa chặt quyền `finance:view_cost` ở cả Backend (403), API, KPI, biểu đồ, xuất file và tóm tắt/AI.
5. **Việc nên làm & Trợ lý AI:**
   - Trình bày đủ 6 phần theo thứ tự: Cần làm gì → Sản phẩm & chi nhánh → Vì sao cần làm → Số liệu căn cứ → Điều kiện còn thiếu/cần kiểm tra → Bước tiếp theo. Ưu tiên bằng chữ & màu (không biến điểm nội bộ thành xác suất thành công).
   - Nút hành động cụ thể theo loại việc (`Lập đề xuất bổ sung hàng`, `Xem xét điều chỉnh giá`, `Kiểm tra lô hàng`, `Lập đề xuất tạm dừng nhập`), kèm nút `Xem dự báo` và **lưu bền vững trạng thái `"Mở đề xuất đã tạo (DEC-...)"` từ CSDL sau khi tải lại trang**.
   - Trợ lý AI mở dạng panel gọn bên phải (không che/ngắt biểu đồ phân tích), hiển thị phạm vi chi nhánh/thời gian/nhóm hàng đang hỏi và các câu hỏi gợi ý đúng ngữ cảnh.

### D. Quy hoạch lại Dự báo nhu cầu (`/forecasting`) & Liên kết 3 phân hệ
1. **Hai lớp rõ ràng:**
   - **Lớp điều hành mặc định (`Dự báo & chuẩn bị hàng`):** Bộ chọn chỉ tiêu (`Doanh thu` / `Số lượng bán` / `Số đơn`), phạm vi (`Toàn hệ thống` / `Danh mục` / `Mặt hàng` / `Chi nhánh`), kỳ hạn (`7` / `14` / `30` ngày), combobox tìm sản phẩm có gợi ý & trạng thái đủ lịch sử theo ngưỡng Backend.
   - **Lớp chuyên sâu (`Chuyên sâu & kiểm định`):** Chuyển toàn bộ kiểm định lịch sử (`MAE`/`RMSE`/`WAPE` có giải thích tiếng Việt, đối chiếu Baselines vs ML trên Holdout/Expanding/Rolling, sai số từng bước, độ phủ danh nghĩa vs quan sát, phân biệt quy trình hợp lệ ≠ dự báo chính xác, không tự tạo `"độ chính xác 95%"`), Nghiên cứu & đa cấp, Giám sát sau triển khai, Sổ phiên bản và Lịch chạy & ngưỡng sang khu vực riêng; không tự khởi chạy huấn luyện khi mở trang hoặc đổi bộ lọc.
2. **Trung thực với mốc dữ liệu và khoảng trống lịch sử:**
   - Backend trả `evaluated_as_of_date`, `forecast_window_status` (`UPCOMING` / `PARTIAL_PAST` / `HISTORICAL_PAST`), `forecast_window_note_vi` và `actual_value` ở thời điểm đọc mà không làm thay đổi artifact SHA-256. Khi kỳ dự báo nằm trong quá khứ (dữ liệu cuối `09/12/2026`, kỳ dự báo `10–16/12/2026`), giao diện hiển thị badge `"Kỳ dự báo thuộc quá khứ"` và biểu ngữ giải thích thay vì gọi là `"7 ngày tới"`.
   - Biểu đồ chính dùng nét liền cho lịch sử đã quan sát (giữ ngắt quãng với ngày không có dữ liệu, không tự điền 0), mốc đứng `"Mốc bắt đầu dự báo"`, nét đứt cho dự báo và chỉ tô vùng khoảng dự báo khi `interval_status === "CALIBRATED"`. Bảng chi tiết từng ngày có thể đóng/mở gọn và ghi rõ không cộng các cận từng ngày thành khoảng tổng kỳ.
3. **Kết nối chuẩn bị hàng & liên kết xuyên suốt 3 phân hệ:**
   - Trên phạm vi khớp chỉ tiêu `Số lượng bán`, khối **Chuẩn bị hàng theo dự báo** gọi trực tiếp `/api/v1/replenishment/preview` hiển thị cùng lúc: Số lượng dự kiến bán, Tồn khả dụng hiện tại, Hàng đang về, Thời gian giao hàng/MOQ và Đề nghị bổ sung (có quy đổi quy cách) kèm nút lập đề xuất nháp trong **Hỗ trợ quyết định** (không tự đặt hàng, không lấy doanh thu chia giá bán trung bình).
   - Khi chuyển từ Cố vấn (đang lọc chi nhánh + mặt hàng) sang Dự báo, hiển thị rõ biểu ngữ **Lưu ý phạm vi kết hợp** (chưa hỗ trợ tách đồng thời chi nhánh + mặt hàng, có nút mở dự báo riêng cho chi nhánh đó), không âm thầm hiển thị số toàn chuỗi như số chi nhánh.
   - Từ chi tiết đề xuất/cảnh báo trong **Hỗ trợ quyết định** (`/decisions?tab=proposals&proposal_id=...`), có nút quay lại đúng căn cứ Cố vấn (mở thẳng drawer sản phẩm tương ứng) và mở Dự báo liên quan.

---

## 2. Danh sách tệp đã tạo mới / chỉnh sửa

### Backend (`services/api/`)
- `services/api/app/modules/advisor/schemas.py` — Bổ sung `AdvisorExistingProposalSummary`, `existing_proposal`, `executive_summary_vi`, `view_mode_counts`, `AdvisorExpiryWindowItem`, `expiry_windows`, bộ lọc `"healthy"`, thống kê số lượng Lãi gộp.
- `services/api/app/modules/advisor/service.py` — Sửa lỗi `SupplierProductTerm.moq_purchase_units * unit_conversion_factor`, bổ sung gắn đề xuất bền vững từ DB theo phạm vi chi nhánh, tóm tắt điều hành tuân thủ `finance:view_cost`, đếm 6 nhóm sức bán, 6 khoảng hạn dùng không chồng lấn, nhãn `"Bình thường"`, liên kết chéo sang Dự báo và Hỗ trợ quyết định.
- `services/api/app/ml/scoped_schemas.py` & `services/api/app/ml/scoped.py` — Bổ sung `actual_value`, `evaluated_as_of_date`, `forecast_window_status`, `forecast_window_note_vi` ở bước đọc, bảo toàn vẹn toàn SHA-256 của artifact.
- `services/api/tests/test_business_advisor_and_lots.py` — Bổ sung `test_advisor_ux_redesign_contracts_and_persistence` (bao gồm kiểm thử hồi quy `SupplierProductTerm` MOQ/bội số đặt hàng).
- `services/api/tests/ml/test_forecast_33a.py` — Bổ sung kiểm chứng `evaluated_as_of_date`, `forecast_window_status` và `forecast_window_note_vi`.

### Frontend (`apps/web/`)
- `apps/web/src/types/advisor.ts` & `apps/web/src/types/forecasting.ts`
- `apps/web/src/components/layout/app-shell.tsx`
- `apps/web/src/components/advisor/advisor-helpers.ts`
- `apps/web/src/components/advisor/business-advisor-workspace.tsx`
- `apps/web/src/components/advisor/advisor-overview-tab.tsx`
- `apps/web/src/components/advisor/advisor-sales-trend-tab.tsx`
- `apps/web/src/components/advisor/advisor-inventory-expiry-tab.tsx`
- `apps/web/src/components/advisor/advisor-profit-tab.tsx`
- `apps/web/src/components/advisor/advisor-actions-tab.tsx`
- `apps/web/src/components/advisor/advisor-item-drawer.tsx`
- `apps/web/src/components/advisor/advisor-ai-panel.tsx`
- `apps/web/src/app/(protected)/forecasting/page.tsx`
- `apps/web/src/components/forecasting/forecast-helpers.ts`
- `apps/web/src/components/forecasting/forecast-product-combobox.tsx` *(tạo mới)*
- `apps/web/src/components/forecasting/forecast-daily-table.tsx` *(tạo mới)*
- `apps/web/src/components/forecasting/forecast-replenishment-bridge.tsx` *(tạo mới)*
- `apps/web/src/components/forecasting/forecast-quality-panel.tsx` *(tạo mới)*
- `apps/web/src/components/forecasting/forecasting-view.tsx`
- `apps/web/src/components/decisions/decision-drawers.tsx` & `apps/web/src/components/decisions/decisions-view.tsx`
- `apps/web/tests/unit/advisor-helpers.test.mjs`, `apps/web/tests/unit/forecast-ux-helpers.test.mjs` *(tạo mới)*, `apps/web/package.json`

---

## 3. Ảnh chụp Trước / Sau (Desktop 1440×900 & Mobile 375×812)

Thư mục bằng chứng: `docs/orchestration/evidence/advisor_forecast_ux_redesign/` (cùng bộ dữ liệu kiểm thử cô lập 145 ngày bán hàng, 11 sản phẩm, 2 chi nhánh, 6 lô hàng, điều khoản nhà cung cấp và suite dự báo đã huấn luyện):

### Trước khi sửa (`before/` — 13 ảnh từ image bản trước chỉnh sửa)
- Desktop: `01-desktop-advisor-overview-top.png`, `02-desktop-advisor-overview-full.png`, `03-desktop-advisor-sales.png`, `04-desktop-advisor-inventory.png`, `05-desktop-advisor-profit.png`, `06-desktop-advisor-actions.png`, `07-desktop-advisor-drawer.png`, `08-desktop-forecast-overall-top.png`, `09-desktop-forecast-overall-full.png`, `10-desktop-forecast-product.png`.
- Mobile (375×812): `11-mobile-advisor-overview-top.png`, `12-mobile-advisor-sales-top.png`, `13-mobile-forecast-top.png`.

### Sau khi sửa (`after/` — 15 ảnh, 0 tràn ngang trên mọi khung hình)
- Desktop: `01-desktop-advisor-overview-top.png`, `02-desktop-advisor-overview-full.png`, `03-desktop-advisor-sales.png`, `04-desktop-advisor-inventory.png`, `05-desktop-advisor-profit.png`, `06-desktop-advisor-actions.png`, `07-desktop-decisions-linked-proposal.png`, `08-desktop-advisor-drawer.png`, `09-desktop-advisor-ai-panel.png`, `10-desktop-forecast-overall-top.png`, `11-desktop-forecast-product-replenish.png`, `12-desktop-forecast-advanced-quality.png`.
- Mobile (375×812): `13-mobile-advisor-overview.png`, `14-mobile-advisor-sales.png`, `15-mobile-forecast-top.png`.

---

## 4. Kết quả kiểm thử thực tế sau lần sửa cuối

| Hạng mục kiểm thử | Lệnh đã chạy | Kết quả thực tế |
| --- | --- | --- |
| Backend Advisor & Lots (PostgreSQL cô lập) | `pytest tests/test_business_advisor_and_lots.py -v` | **PASS (6/6)** |
| Backend Forecasting 33A & 33B (non-PG-integration) | `pytest tests/ml/test_forecast_33a.py tests/ml/test_forecast_33b.py -m "not postgres_integration" -v` | **PASS (8/8)** *(2 bài `postgres_integration` bỏ chọn vì cần biến môi trường `TEST_DATABASE_URL` riêng biệt)* |
| Frontend Unit Tests phạm vi Cố vấn, Dự báo, Quyết định, Ngôn ngữ thuần Việt | `node --test tests/unit/plain-language.test.mjs tests/unit/advisor-helpers.test.mjs tests/unit/forecast-helpers.test.mjs tests/unit/forecast-ux-helpers.test.mjs tests/unit/decision-helpers.test.mjs` | **PASS (29/29)** |
| Frontend TypeScript strict | `npx.cmd tsc --noEmit` | **PASS (0 lỗi toàn repo)** |
| Frontend ESLint (toàn bộ tệp sửa/tạo mới) | `npx.cmd eslint src/components/advisor src/components/forecasting ...` | **PASS (0 lỗi, 0 cảnh báo)** |
| Frontend Production Build | `npm.cmd run build` | **PASS (Next.js 16.4.6 Turbopack, 47/47 routes)** |
| Trình duyệt Playwright E2E toàn diện (Desktop 1440×900 + Mobile 375×812 + 3 vai trò `owner` / `viewer` / `branch_manager`) | Harness cô lập + `verify_after.mjs` | **PASS (30/30 kiểm tra, 0 lỗi trang, 0 tràn ngang)** |

*Lưu ý minh bạch:* Khi chạy `npm.cmd run test:unit` cho toàn bộ repo, có **1** bài test ngoài phạm vi là `tests/unit/product-helpers.test.mjs:66` (liên quan thay đổi mã sản phẩm `SP0001` của tác vụ song song khác trong workspace) đang fail; không chỉnh sửa tệp đó để bảo toàn thay đổi của tác vụ khác.

---

## 5. Giới hạn còn lại

1. **Tổ hợp phạm vi kết hợp trên Dự báo:** Backend dự báo hiện hỗ trợ độc lập `Toàn hệ thống`, `Danh mục`, `Mặt hàng` và `Chi nhánh` — chưa huấn luyện mô hình giao cắt `Chi nhánh × Mặt hàng` hoặc `Chi nhánh × Danh mục`. Giao diện đã hiển thị biểu ngữ thông báo rõ ràng khi chuyển ngữ cảnh kết hợp từ Cố vấn sang Dự báo.
2. **Ngưỡng lịch sử cho kỳ hạn 30 ngày & mặt hàng mới:** Các mặt hàng mới mở bán hoặc bộ dữ liệu chưa đủ ngưỡng lịch sử của Backend (ví dụ 145/231 ngày cho H=30) được giữ nguyên ở trạng thái trung thực `INSUFFICIENT_DATA` thay vì dự báo gượng ép.
3. **Kiểm định `postgres_integration` riêng của `test_forecast_33a.py` / `test_forecast_33b.py`:** Chưa chạy 2 bài đánh dấu `@pytest.mark.postgres_integration` đòi hỏi cơ sở dữ liệu kiểm thử tách biệt (`TEST_DATABASE_URL` khác `DATABASE_URL`).

---

## 6. Trạng thái triển khai thực tế

- **Môi trường Local Docker (`http://127.0.0.1:3000` & `http://127.0.0.1:8000`):** **ĐÃ CẬP NHẬT & XÁC MINH LIVE.**
  - Đã chạy `docker compose -p retail-local --env-file .env.docker.local -f infra/compose.local.yml up -d --build api web`.
  - Cả `retail_local_api` (`127.0.0.1:8000/health` → HTTP 200; `/api/v1/advisor/overview` & `/api/v1/forecast/capabilities` chưa đăng nhập → HTTP 401) và `retail_local_web` (`127.0.0.1:3000/login` → HTTP 200) đều báo `healthy`.
  - Tiến trình `9router` tại `http://localhost:20128/` vẫn hoạt động bình thường (HTTP 200), không bị dừng hoặc tác động.
- **Môi trường công khai `https://retail.ducnamdev.site` & `https://shop.ducnamdev.site` (PC Server `server-pc`):** **ĐÃ TRIỂN KHAI & XÁC MINH HTTPS LIVE (2026-12-19).**
  - `retail_ai_api` (`retail-api:20261219-sqp-ux-v1`, `NanoCpus=1250000000`, `Init=true`, Alembic `20261228_0061 (head)`) và `retail_ai_web` (`retail-web:20261219-sqp-ux-v1`) trên `server-pc` khớp SHA-256 100% với bản thiết kế lại Cố vấn kinh doanh & Dự báo nhu cầu và đang chạy `healthy`.
  - Đã đóng gói, đối chiếu SHA-256 (`8CB54597...`), build và khởi tạo lại riêng `retail_ai_storefront` bản `retail-storefront:20261219-storefront-checkout-reprice` (`sha256:e6ffb96af6714bc06f451c09a50f2f068d53269ba614779882030f1c3f624dbd`) bổ sung sửa lỗi đổi cơ sở/địa chỉ và tự động cập nhật giá thanh toán + đổi cơ sở tại Giỏ hàng.
  - Xác minh thực tế qua Playwright HTTPS: `https://retail.ducnamdev.site/login` (HTTP 200), chuyển hướng bảo vệ `/dashboard`, `/advisor`, `/forecasting` → `/login`, `/api/v1/advisor/overview` chưa đăng nhập → HTTP 401; `https://shop.ducnamdev.site/` (HTTP 200, 5 chi nhánh Hà Nội), `/checkout` & `/cart` (HTTP 200, xác nhận bundle công khai đã chứa bản sửa `checkout-branch-select` & `checkout-repricing-indicator`). Lưu ý: chưa chạy xác minh sau đăng nhập bằng tài khoản production thật trên tên miền công khai.
  - Giữ nguyên toàn vẹn dữ liệu, volume PostgreSQL, tunnel Cloudflare (`retail_ai_named_cloudflared`, `retail_ai_storefront_cloudflared`), `tp-9router` trên `server-pc` và `9router` tại `http://localhost:20128/`. Bản sao lưu manifest `current-release.json.bak-20261219_pre_checkout_reprice` và image cũ `retail-storefront:20261219-checkout-media-specs` được giữ nguyên để rollback nếu cần.
