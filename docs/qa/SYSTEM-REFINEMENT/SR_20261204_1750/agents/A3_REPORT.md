# Báo Cáo Agent A3 — Business Workflows Lead (`SR_20261204_1750` · M3)

- **Agent thực thi:** A3 (Business Workflows Lead — 6 phân hệ nghiệp vụ bán lẻ: `/sales`, `/products`, `/inventory`, `/purchasing`, `/finance`, `/replenishment`)
- **Phạm vi khóa quyền sở hữu (Write Lock):**
  - `apps/web/src/app/{sales,products,inventory,purchasing,finance,replenishment}/page.tsx`
  - `apps/web/src/components/{sales,products,inventory,purchasing,finance,replenishment}/*`
  - `apps/web/tests/unit/replenishment-helpers.test.mjs`
  - `docs/qa/SYSTEM-REFINEMENT/SR_20261204_1750/agents/A3_REPORT.md`
- **Tuân thủ hàng rào bất biến:** Không dừng/kill/restart `9router` (`:20128`) hay tiến trình `:3000` / `:8000`; không chạy `npm run build` ghi đè `.next`; không chạm bất kỳ tệp dùng chung nào ngoài danh sách sở hữu của A3; bảo toàn 100% logic hạch toán, bất biến giao dịch, `data-testid` và trạng thái `Loading / Empty / Error`.

---

## 1. Tóm Tắt Các Lỗi Giao Diện Đã Xử Lý Triệt Để Trên 6 Phân Hệ

1. **Loại bỏ hoàn toàn Card tiêu đề lặp lại với `AppShell` Header trên cả 6 route (`REMOVE / COMBINE`):**
   - Xóa các thẻ `<Card>` lớn đầu trang lặp lại tên phân hệ và đoạn văn giải thích dài 3–4 dòng (đồng thời loại bỏ các thẻ `<h1>` lồng lặp bên trong `inventory-view.tsx` và màn hình từ chối quyền của `purchasing/page.tsx`, `finance/page.tsx`, `replenishment/page.tsx`, đảm bảo `AppShell` giữ `<h1>` và `<main>` duy nhất — quét toàn bộ 6 phân hệ còn `0` thẻ `<main>` và `0` thẻ `<h1>` con).
   - Thay thế bằng **1 thanh điều hướng Tab + Hành động chính (Workflow Toolbar) gọn 1 dòng** thống nhất trên cả 6 route:
     - **Bên trái:** Các Tab luồng công việc (`role="tablist"`, `h-9 shrink-0 whitespace-nowrap`, 1 hàng ngang trên desktop, cuộn ngang mượt `overflow-x-auto` trên mobile `375px`).
     - **Bên phải:** Nút mở rộng `Quy tắc nghiệp vụ ▾` (`aria-expanded`, `aria-controls`) cất gọn toàn bộ quy chuẩn hạch toán trung thực (tách đơn lịch sử vs đơn quầy, mở sổ tồn đầu kỳ chưa xác thực giá vốn, khóa giá vốn bình quân gia quyền lúc xuất, không tự động đặt hàng), các liên kết chéo gọn nhẹ và **nút CTA chính nổi bật** (`+ Tạo đơn bán`, `Nhập tệp bán hàng`, `+ Thêm sản phẩm`, `+ Tạo đơn mua`, `Ghi nhận khách trả`, `Tính đề xuất mới`).
2. **Xử lý dứt điểm lỗi bố cục trên `/products`:**
   - Khắc phục triệt để lỗi 2 ô `<select>` (`Tất cả danh mục`, `Tất cả trạng thái`) bị kéo giãn chiều cao thành hộp trắng trống ~80px do đứng trong CSS Grid cạnh cột bọc 2 dòng (`Tên A -> Z` + checkbox `Cần xem xét`).
   - Đưa toàn bộ điều khiển lọc tìm kiếm, danh mục, trạng thái, sắp xếp, hộp kiểm `Cần xem xét` và nút `Đặt lại` về thanh ngang `lg:flex-row lg:flex-wrap lg:items-center` với chiều cao đồng nhất `h-9`; làm gọn 4 thẻ chỉ số đầu trang (`p-4`, `tabular-nums whitespace-nowrap`).
3. **Xử lý dứt điểm lỗi `<select>`, luồng nhập tệp & mã kỹ thuật trên `/sales`:**
   - Sửa lỗi lưới bộ lọc đơn hàng làm cắt chữ ô `Kênh bán` (`Tất c`) và bó hẹp `Nguồn đơn hàng`; chuẩn hóa lưới `xl:grid-cols-6` với chiều cao `h-9` và nhãn rõ nghĩa (`Tất cả kênh bán`, `Tất cả nguồn đơn`, `Đơn bán tại quầy`).
   - Đồng bộ vị trí thanh Tab ở đỉnh `sales-view.tsx` (không còn nhảy vị trí dọc khi chuyển sang tab `Đơn bán mới & xuất kho`).
   - Trình bày mạch lạc 3 bước nhập tệp `1. Chọn tệp & Ghép cột -> 2. Xem trước & Kiểm lỗi -> 3. Xác nhận nhập`; tách bạch rõ **Theo đơn hàng (gộp theo mã đơn)** và **Theo dòng mặt hàng trong tệp** ở cả bước Xem trước lẫn bảng `Lịch sử nhập dữ liệu`; đổi nhãn `(XLSX)` thô thành `(Excel)` và cất `import_id` / `SHA-256` vào khung mở rộng `Mã định danh & kiểm toàn vẹn tệp` bên trong hộp thoại chi tiết phiên nhập.
4. **Xử lý dứt điểm lỗi rớt dòng badge & bảng tồn trên `/inventory`:**
   - Bổ sung `whitespace-nowrap` cho toàn bộ `<Badge>` trạng thái trong bảng và thẻ kho (do `components/ui/badge.tsx` mặc định `whitespace-normal break-words` khiến nhãn `Hết hàng` bị gãy 2 dòng trên cột hẹp).
   - Làm gọn 4 thẻ chỉ số kho (`Tồn khả dụng để bán`, `Đang vận chuyển nội bộ`, `Tổng tồn thuộc sở hữu`, `Cặp kho - hàng cạn quầy`) và làm rõ tiêu đề cột bảng cân đối theo địa điểm (`Mở sổ`, `Phát sinh ròng`, `Tồn khả dụng`, `Đang chuyển (đến / đi)`, `Ngưỡng`, `Trạng thái`).
5. **Làm gọn thanh lọc ngày/đơn vị & thẻ tiền tệ trên `/purchasing` và `/finance`:**
   - Trên `/purchasing`: gom gọn thanh công cụ 4 tab + CTA `+ Tạo đơn mua` mở trực tiếp biểu mẫu đơn mua, chuẩn hóa các hàng lọc `h-9 items-center`, khóa `tabular-nums whitespace-nowrap` trên mọi ô tiền tệ và `<Badge>` qua cả 3 tab (`Đơn mua hàng`, `Phiếu nhận & Trả hàng NCC`, `Nhà cung cấp & Điều khoản`).
   - Trên `/finance`: gom bộ lọc `Từ ngày`, `Đến ngày`, `Cửa hàng / đơn vị`, `Danh mục mặt hàng`, `Lọc báo cáo` và `Đặt lại` thành **1 hàng ngang 12 cột sắc nét (`lg:grid-cols-12 items-end`, `h-9`)**; bổ sung `tabular-nums whitespace-nowrap` trên toàn bộ thẻ lợi nhuận gộp / định giá tồn kho / bảng đối soát / ngăn kéo phiếu trả hàng để ký hiệu `₫` không bao giờ rớt dòng; bổ sung nút `Thử lại` thật cho trạng thái lỗi của danh sách phiếu trả hàng và bảng định giá tồn kho.
6. **Xử lý dứt điểm cắt chữ `<select>`, nhãn học thuật `z = 1,2816` & đẩy bảng đề xuất lên ngay tầm mắt trên `/replenishment`:**
   - Chuyển lưới cấu hình chính sách từ 5 cột hẹp sang lưới 12 cột rộng rãi (`xl:col-span-3` ~265px cho từng ô `Chế độ phạm vi`, `Đơn vị / cửa hàng`, `Danh mục mặt hàng`, `Mức phục vụ mục tiêu`), xóa sạch hiện tượng cắt chữ `Theo từng cửa hàng / kho...` và `Toàn bộ đơn vị được phân q...`.
   - Đổi hoàn toàn nhãn học thuật `Mức đệm 90% (z = 1,2816)` sang ngôn ngữ bán lẻ dễ hiểu: **`Mức phục vụ 80% — Tiết kiệm vốn`**, **`Mức phục vụ 90% — Tiêu chuẩn`**, **`Mức phục vụ 95% — Ưu tiên đủ hàng`** (đưa hệ số `z = 0,84 / 1,28 / 1,64` vào chú thích phụ nhẹ cạnh nhãn và trong `Quy tắc nghiệp vụ ▾`).
   - Thu gọn khung lưu kế hoạch từ hộp 3 tầng cồng kềnh thành **1 dải lưu kế hoạch 1 dòng (`Lưu kế hoạch (v1)` + ô tiêu đề + ghi chú + `Lưu bản nháp` + `Lưu & gửi duyệt`)**, tiết kiệm ~260px chiều cao đầu trang để **Bảng phân tích vị thế tồn kho, điều chuyển nội bộ & đặt mua** xuất hiện ngay trong khung nhìn đầu tiên (`1440x900`).

---

## 2. Ma Trận Quyết Định Giao Diện (`KEEP / COMBINE / MOVE / REMOVE`) — 6 Route Của A3

| Route | Thành phần / Khối UI | Quyết định | Trước khi sửa | Sau khi sửa | Lý do nghiệp vụ & UX |
| --- | --- | --- | --- | --- | --- |
| `/sales` | Card giới thiệu đầu trang & đoạn giải thích dài | **REMOVE / COMBINE** | Card trắng đầu trang lặp lại tiêu đề & đoạn văn, tab nằm lệch vị trí giữa các view | Thanh Toolbar 1 dòng: 3 Tab cuộn ngang bên trái + `Quy tắc nghiệp vụ ▾` + `Nhập tệp bán hàng` + `+ Tạo đơn bán` bên phải | Xóa lặp với `AppShell` Header, cố định tọa độ thanh Tab không bị giật dọc |
| `/sales` | Bộ lọc đơn hàng (`sales-orders-panel.tsx`) | **KEEP & REFINE** | Lưới 12 cột chia `col-span-1` làm ô `Kênh bán` cắt chữ thành `Tất c` | Lưới `xl:grid-cols-6` đồng nhất `h-9`, nhãn rõ `Tất cả kênh bán`, `Tất cả nguồn đơn` | Hiển thị trọn chữ trong mọi `<select>`, căn thẳng hàng sắc nét |
| `/sales` | Bước Xem trước & Bảng lịch sử nhập tệp | **KEEP & REFINE** | Gộp chung số liệu dễ nhầm đơn vs dòng; lộ mã `import_id`, `SHA-256`, `(XLSX)` ngoài mặt bảng | Tách rõ nhóm/cột **Đơn hàng** vs **Dòng mặt hàng**; đổi `(XLSX)` → `(Excel)`; cất `SHA-256`/`import_id` vào `<details>` trong hộp thoại chi tiết | Người vận hành nắm ngay số đơn thực tế vs số dòng chi tiết, không ngợp mã kỹ thuật |
| `/products` | Card tiêu đề lặp `<h2>Sản phẩm và tồn kho</h2>` | **REMOVE / COMBINE** | Card lớn lặp lại tiêu đề, đoạn mô tả và cụm nút rời rạc | Thanh Toolbar 1 dòng: 4 Tab (`Danh mục`, `Tồn kho hiện tại`, `Cây danh mục`, `Bảng giá theo kỳ`) + `Quy tắc nghiệp vụ ▾` + Xuất/Nhập tệp + `+ Thêm sản phẩm` | Đưa 4 thẻ chỉ số và bảng sản phẩm lên ngay đầu màn hình |
| `/products` | Thanh bộ lọc danh mục & trạng thái (`products-view.tsx`) | **KEEP & REFINE** | Ô `<select>` bị kéo cao ~80px thành hộp trắng rỗng do đứng cạnh khối 2 dòng | Hàng ngang `lg:flex-row lg:items-center` đồng bộ mọi ô lọc và hộp kiểm `Cần xem xét` đúng `h-9` | Triệt tiêu hoàn toàn lỗi biến dạng chiều cao `<select>` |
| `/inventory` | Card tiêu đề `<h1>` lặp & hộp giải thích 4 dòng | **REMOVE / MOVE** | Card đầu trang chứa `<h1>` trùng lặp + hộp ghi chú 4 dòng chiếm chỗ lớn | Toolbar 1 dòng (4 Tab `inv-tab-*` + badge `Đã khóa mở sổ kỳ đầu` + liên kết `Đơn mua`, `Danh mục` + `Làm mới`); chuyển 3 ghi chú hạch toán vào `Quy tắc nghiệp vụ ▾` | Giữ duy nhất 1 `<h1>` của `AppShell`, bảo toàn 100% thuyết minh tồn mở sổ |
| `/inventory` | 4 thẻ chỉ số & bảng cân đối tồn kho | **KEEP & REFINE** | Nhãn `<Badge>` `Hết hàng` bị rớt 2 dòng; tiêu đề cột chưa tách rõ | Thêm `whitespace-nowrap` cho toàn bộ `<Badge>`; chuẩn hóa cột `Mở sổ`, `Phát sinh ròng`, `Tồn khả dụng`, `Đang chuyển (đến / đi)` | Đọc nhanh trạng thái cạn quầy và đối chiếu phương trình bảo toàn tồn kho |
| `/purchasing` | Card tiêu đề & hộp quy tắc mua hàng đầu trang | **REMOVE / COMBINE** | Card lặp tiêu đề + hộp thông tin dài trước khi tới KPI và bảng PO | Toolbar 1 dòng: 3 Tab `pur-tab-*` + badge trạng thái sổ kho + `Quy tắc nghiệp vụ ▾` + liên kết `Sổ kho` + `Làm mới` + CTA `+ Tạo đơn mua` | Mở biểu mẫu tạo PO ngay từ mọi tab, đưa danh sách đơn mua lên tầm mắt |
| `/purchasing` | Các tab Đơn mua, Phiếu nhận/Trả NCC, Nhà cung cấp | **KEEP & REFINE** | Một số badge và ô tiền tệ có nguy cơ xuống dòng trên màn hình vừa | Chuẩn hóa thanh lọc `h-9 items-center`, khóa `tabular-nums whitespace-nowrap` cho tiền tệ (`₫`) và `<Badge>` | Giữ trọn vẹn 100% quy trình tạo NCC, điều khoản quy đổi, PO, GRN và trả hàng NCC |
| `/finance` | Card quy chuẩn hạch toán 4 dòng & thanh Tab | **COMBINE / MOVE** | Card lớn đầu trang chứa đoạn văn dài + 2 tầng nút và tab | Toolbar 1 dòng: 3 Tab `finance-tab-*` + badge `Giá vốn bình quân gia quyền` + `Quy tắc nghiệp vụ ▾` + liên kết chéo + `Làm mới` + CTA `Ghi nhận khách trả` | Giữ nguyên cam kết không gán giá vốn thiếu bằng `0 ₫` và không mạo nhận lợi nhuận ròng, nhưng gọn trên 1 dòng |
| `/finance` | Bộ lọc báo cáo lợi nhuận gộp & 8 thẻ tiền tệ | **KEEP & REFINE** | Bộ lọc 5 cột rời; ô tiền tệ thiếu khóa chống rớt ký hiệu `₫`; thiếu nút `Thử lại` ở lỗi tab 2 & 3 | Thanh lọc 1 hàng ngang `lg:grid-cols-12 items-end` (`h-9`); thêm `tabular-nums whitespace-nowrap` cho mọi thẻ/bảng `₫`; bổ sung nút `Thử lại` thật cho cả 3 tab | Chống rớt dòng chữ `₫`, đảm bảo đủ `Loading / Empty / Error` có `Thử lại` |
| `/replenishment` | Card tiêu đề khổng lồ chứa chung mô tả + 4 KPI + Tab | **COMBINE / MOVE** | Một Card lớn nhồi chung `<h2>`, đoạn văn, liên kết, 4 KPI và thanh Tab | Tách thành Toolbar 1 dòng (`Tính toán & Lập kế hoạch`, `Danh sách kế hoạch & Phê duyệt`, `Quy tắc nghiệp vụ ▾`, CTA `Tính đề xuất mới`) + dải 4 thẻ chỉ số gọn `p-3` | Phân tách rõ điều hướng luồng công việc và tóm tắt trạng thái kế hoạch |
| `/replenishment` | Các `<select>` chính sách & nhãn `Mức đệm 90% (z = 1,2816)` | **KEEP & REFINE** | Lưới 5 cột hẹp cắt chữ `Theo từng cửa hàng...`; nhãn học thuật `z = 1,2816` khó hiểu | Lưới 12 cột rộng (`xl:col-span-3` ~265px/ô); đổi thành `Mức phục vụ 80% — Tiết kiệm vốn`, `90% — Tiêu chuẩn`, `95% — Ưu tiên đủ hàng` (chú thích phụ `z = 1,28`) | Thân thiện với quản lý cửa hàng/ngành hàng, hiển thị đủ 100% chữ trong `<select>` |
| `/replenishment` | Khung lưu kế hoạch bổ sung (v1) | **COMBINE** | Hộp 3 hàng cao ~140px đẩy bảng đề xuất tụt xuống dưới màn hình | Gom thành **1 dải ngang gọn (`h-8`)** ngay chân khung chính sách (`Lưu kế hoạch (v1)` + tiêu đề + ghi chú + `Lưu bản nháp` + `Lưu & gửi duyệt`) | Đưa bảng đề xuất mặt hàng (`rep-preview-results-card`) xuất hiện ngay trên màn hình đầu tiên |

---

## 3. Danh Sách Tệp Đã Tạo / Sửa (100% Thuộc Quyền Sở Hữu Của A3)

1. `apps/web/src/app/sales/page.tsx`
2. `apps/web/src/components/sales/sales-view.tsx`
3. `apps/web/src/components/sales/sales-orders-panel.tsx`
4. `apps/web/src/components/sales/sales-operational-panel.tsx`
5. `apps/web/src/components/sales/sales-import-wizard.tsx`
6. `apps/web/src/components/sales/sales-mapping-editor.tsx`
7. `apps/web/src/components/sales/sales-import-history-panel.tsx`
8. `apps/web/src/app/products/page.tsx`
9. `apps/web/src/components/products/products-view.tsx`
10. `apps/web/src/app/inventory/page.tsx`
11. `apps/web/src/components/inventory/inventory-view.tsx`
12. `apps/web/src/app/purchasing/page.tsx`
13. `apps/web/src/components/purchasing/purchasing-view.tsx`
14. `apps/web/src/components/purchasing/purchasing-orders-tab.tsx`
15. `apps/web/src/components/purchasing/purchasing-receipts-returns-tab.tsx`
16. `apps/web/src/components/purchasing/purchasing-suppliers-terms-tab.tsx`
17. `apps/web/src/app/finance/page.tsx`
18. `apps/web/src/components/finance/finance-view.tsx`
19. `apps/web/src/components/finance/customer-return-drawer.tsx`
20. `apps/web/src/app/replenishment/page.tsx`
21. `apps/web/src/components/replenishment/replenishment-helpers.ts`
22. `apps/web/src/components/replenishment/replenishment-view.tsx`
23. `apps/web/src/components/replenishment/replenishment-plan-drawer.tsx`
24. `apps/web/tests/unit/replenishment-helpers.test.mjs`
25. `docs/qa/SYSTEM-REFINEMENT/SR_20261204_1750/agents/A3_REPORT.md`

---

## 4. Lệnh Kiểm Thử Đã Chạy & Kết Quả Thực Tế

- **Unit Tests bắt buộc cho cả 6 phân hệ:**
  `node --test apps/web/tests/unit/sales-helpers.test.mjs apps/web/tests/unit/product-helpers.test.mjs apps/web/tests/unit/inventory-helpers.test.mjs apps/web/tests/unit/purchasing-helpers.test.mjs apps/web/tests/unit/finance-helpers.test.mjs apps/web/tests/unit/replenishment-helpers.test.mjs`
  → **PASS 100%** (`23/23` tests pass, `0` fail, bao gồm kiểm tra không lọt thuật ngữ kỹ thuật/demo qua `containsTechnicalTerms` và kiểm tra nhãn `Mức phục vụ 80% / 90% / 95%`).
- **ESLint trên toàn bộ 6 route & 6 thư mục component của A3:**
  `npx eslint "src/app/sales/page.tsx" "src/app/products/page.tsx" "src/app/inventory/page.tsx" "src/app/purchasing/page.tsx" "src/app/finance/page.tsx" "src/app/replenishment/page.tsx" "src/components/sales" "src/components/products" "src/components/inventory" "src/components/purchasing" "src/components/finance" "src/components/replenishment"`
  → **PASS 100%** (`0` errors, `0` warnings).
- **Kiểm tra kiểu TypeScript (`npx tsc --noEmit` tại `apps/web`):**
  → **0 lỗi TypeScript trên toàn bộ 24 tệp mã nguồn của A3** *(ghi nhận trung thực: chỉ xuất hiện lỗi tạm thời bên trong `src/components/dashboard/*` thuộc phạm vi đang sửa song song của Agent A2, A3 tuyệt đối không chạm vào).*
- **Quét cấu trúc thẻ ngữ nghĩa (`Select-String` trên toàn bộ tệp của A3):**
  - Thẻ `<main>` lồng nhau: **`0` kết quả**.
  - Thẻ `<h1>` lồng lặp với `AppShell`: **`0` kết quả**.

---

## 5. Vấn Đề Tồn Tại / Đề Xuất Cho M4–M5

- **Blocker của A3:** Không có (`0` blocker).
- **Đề xuất cho M4–M5 (Coordinator & A7):** Sau khi hoàn tất hợp nhất toàn đội và dựng bản build kiểm thử cô lập ở M4/M5, chụp đối chiếu `after` trên `1440x900` và `375x812` cho cả 6 route (`/sales`, `/products`, `/inventory`, `/purchasing`, `/finance`, `/replenishment`) để xác nhận trực quan thanh Toolbar 1 dòng, chiều cao đồng nhất `h-9` của bộ lọc `/products`, nhãn `Hết hàng` 1 dòng trên `/inventory`, và bảng đề xuất xuất hiện ngay trên khung nhìn đầu tiên của `/replenishment`.
