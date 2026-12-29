# DECISION-FIRST-TOTAL-PURGE — Tổng Thanh Trừng & Tái Thiết Toàn Diện Hệ Thống Bán Lẻ Thông Minh Lấy "Ra Quyết Định & Trợ Lý AI" Làm Trung Tâm

> **CHẾ ĐỘ THỰC THI BẮT BUỘC (`DEEP & THOROUGH EXECUTION — LÀM LÂU VÀ CỰC KỸ`):**
> Bạn là Kiến trúc sư trưởng kiêm Kỹ sư Full-stack/Data/AI chịu trách nhiệm thực hiện cuộc **Tổng thanh trừng và tái thiết toàn diện** cho nền tảng **Bán Lẻ Thông Minh (`Retail Decision AI`)** tại workspace `D:\luufilecode\DoAnTotNghiep`.
>
> **YÊU CẦU KỶ LUẬT SỐ 1:** Đây là nhiệm vụ đại phẫu toàn bộ trải nghiệm sản phẩm, luồng ra quyết định liên chi nhánh, thông báo chính sách nội bộ, streaming AI thời gian thực, xuất báo cáo Excel chuẩn ban giám đốc và thanh trừng khu quản trị. **TUYỆT ĐỐI KHÔNG LÀM VỘI, KHÔNG LÀM QUA LOA, KHÔNG CHỈ ĐỔI CSS BỀ MẶT RỒI BÁO XONG.** Phải đi sâu khảo sát từng file, thiết kế lại từng màn hình với độ trau chuốt thẩm mỹ cao nhất, nối dữ liệu và API thật 100%, dọn sạch phần thừa ngay khi sửa ("làm tới đâu dọn sạch tới đó"), viết đầy đủ bài kiểm thử `pytest` + unit test + mở trình duyệt thật kiểm tra trực quan từng màn hình dưới cả vai trò **Chủ doanh nghiệp (`admin`)** lẫn **Quản lý cơ sở (`branch_manager`)**, và triển khai đồng bộ lên máy chủ công khai `https://retail.ducnamdev.site`.

---

## 0. Triết Lý Sản Phẩm & Các Bất Biến Hạ Tầng Không Được Phá Vỡ

### 0.1. Triết lý cốt lõi của cuộc Tổng thanh trừng
Đúng như tên đề tài đồ án: **“Xây dựng hệ thống hỗ trợ phân tích dữ liệu và ra quyết định trong kinh doanh bán lẻ tích hợp trí tuệ nhân tạo”**, mọi màn hình trong hệ thống phải phục vụ trực tiếp cho **Chủ doanh nghiệp** và **Quản lý các cơ sở** trả lời trong **3 giây nhìn đầu tiên**:
1. **Doanh thu và Lãi/Lỗ toàn chuỗi & từng cơ sở đang ra sao?**
2. **Đang có vấn đề nóng nào tại cơ sở nào và cần RA QUYẾT ĐỊNH gì ngay lúc này?** (Nhập thêm hàng bán chạy sắp đứt, điều chuyển hàng từ Kho tổng về cơ sở thiếu, xả hàng tồn cao/cận hạn, điều chỉnh giá hàng biên mỏng/bán lỗ...)
3. **Khi Chủ doanh nghiệp/Admin áp dụng một chính sách/quyết định, Quản lý cơ sở nhận được chỉ đạo ngay lập tức như thế nào trong kênh Kế hoạch & Chính sách?**
4. **Khi cần hỏi sâu bất kỳ câu hỏi kinh doanh nào, Trợ lý AI trả lời tức thì, mượt mà từng chữ (real-time streaming), không bộ lọc rườm rà ra sao?**

**Nguyên tắc thiết kế giao diện xuyên suốt 100% màn hình (`Key-Data & Chart-First Minimalism`):**
- **Bỏ triệt để lối bày biện quá nhiều chữ, quá nhiều bảng 15–20 cột, quá nhiều bộ lọc kỹ thuật và tab học thuật dàn trải.**
- Mỗi màn hình chỉ hiển thị **Key Data đắt giá nhất** (3–4 thẻ KPI có màu sắc ngữ nghĩa rõ ràng + 1–2 biểu đồ trực quan sinh động giàu màu sắc + danh sách/bảng hành động súc tích). Chi tiết công thức hoặc nhật ký sâu đưa vào ngăn trượt bên phải (`SideDrawer`) chỉ mở khi người dùng bấm xem.
- **Thẩm mỹ cao cấp chuẩn Enterprise Retail SaaS (`DESIGN.md`):** Phối màu sắc nét, giàu sức sống nhưng sang trọng (Navy `#102A43`, Cobalt `#2457D6`, Teal `#0F766E`, Emerald `#059669`, Amber `#D97706`, Crimson `#DC2626`, Violet `#7C3AED` cho phân loại biểu đồ/chính sách), font `Be Vietnam Pro`, toàn bộ số liệu dùng `tabular-nums`, tương phản chuẩn WCAG AA trên cả **Chế độ Sáng (Light Mode)** và **Chế độ Tối (Dark Mode)**, responsive hoàn hảo ở `1440px`, `1280px`, `768px`, `375px` (`0px` tràn ngang).
- **100% tiếng Việt chuẩn tự nhiên của người làm kinh doanh bán lẻ.** Không hiển thị bất kỳ badge/chữ `"demo"`, `"giả lập"`, `"dữ liệu mẫu"`, `"synthetic"`, `"mock"`, `"SKU"`, `"WAPE"`, `"LLMOps"`, `"RAG"`, `"Lakehouse"` trên giao diện sản phẩm hướng người dùng (vẫn bảo toàn `data_classification` / provenance chuẩn xác trong structured metadata Backend, tests và tài liệu nghiên cứu theo `AGENTS.md` Mục 6.2).

### 0.2. Các bất biến kỹ thuật & bảo mật bắt buộc tuân thủ (`AGENTS.md`)
1. **TUYỆT ĐỐI KHÔNG TẮT / KILL / RESTART / THAY ĐỔI CẤU HÌNH tiến trình `9router` tại `http://localhost:20128/` trên máy phát triển hoặc `tp-9router` trên `server-pc`.** Không chạy lệnh kill hàng loạt `node`/`python` hay xóa container ngoài phạm vi.
2. **Kiến trúc duy nhất:** Next.js App Router + TypeScript `strict: true` (`apps/web`) và một Backend Python/FastAPI Modular Monolith duy nhất dưới `/api/v1` (`services/api`). Giữ nguyên hoạt động ổn định của `apps/storefront` (`https://shop.ducnamdev.site`).
3. **Cổng chạy local cố định:** Giao diện Retail Web tại `http://127.0.0.1:3000`, FastAPI nội bộ tại `http://127.0.0.1:8000` (cấu hình Docker cục bộ `infra/compose.local.yml`). Đích bàn giao công khai: **`https://retail.ducnamdev.site`** qua SSH `server-pc` (đọc kỹ `docs/RETAIL_DOMAIN_SETUP.md` trước khi deploy).
4. **Bảo toàn dữ liệu & sổ kho:** Sao lưu PostgreSQL trước mọi migration hoặc script cập nhật dữ liệu. Không `DROP TABLE`, không xóa migration cũ, không làm lệch bất biến tồn kho (`scripts/reconcile_inventory.py` bắt buộc đạt `ok = true` / `0` vi phạm).
5. **Bảo mật & Phân quyền từ chối mặc định tại Backend:**
   - Mọi API đọc/ghi/stream/export phải kiểm chứng phiên sống và phạm vi chi nhánh (`UserLocationScope`) từ database, không tin tham số client tự gửi.
   - Tài khoản `branch_manager` của cơ sở nào chỉ xem/thao tác được doanh thu, lãi gộp, đơn hàng, quyết định và thông báo chính sách thuộc đúng cơ sở đó (riêng tồn kho được phép xem thêm **số lượng tồn khả dụng tại Kho trung tâm** để biết nguồn xin điều chuyển, tuyệt đối không lộ doanh thu/lãi lỗ của cơ sở khác).
   - Tài khoản không có quyền `finance:view_cost` (như `viewer`, `branch_staff`) tiếp tục bị che hoàn toàn giá vốn, lãi gộp và biên lợi nhuận ở tầng API.
6. **Không tự động `git push` hoặc `git push --force`.** Kiểm tra `git status` / `git diff` trước khi sửa để không làm mất thay đổi chưa commit sẵn có trong repo.

---

## 1. Khảo Sát Hiện Trạng & Thiết Kế Lại Thanh Điều Hướng (Sidebar)

### 1.1. Đọc kỹ mã nguồn hiện tại trước khi sửa
Đọc đầy đủ `AGENTS.md`, `DESIGN.md`, `docs/DESIGN_SYSTEM.md`, `docs/BRAND_GUIDELINES.md`, `docs/PROJECT_STATUS.md`, `docs/RETAIL_DOMAIN_SETUP.md` và các tệp thực tế:
- Điều hướng & khung giao diện: `apps/web/src/components/layout/nav-items.ts`, `app-shell.tsx`, `notification-bell-menu.tsx`, `notification-center-provider.tsx`.
- Tổng quan: `apps/web/src/components/dashboard/*`, `services/api/app/modules/analytics/dashboard_*`, `branch_overview_service.py`.
- Hỗ trợ quyết định: `apps/web/src/components/decisions/*`, `services/api/app/modules/recommendations/policy_*`, `decision_*`, `services/api/app/modules/replenishment/*`, `services/api/app/modules/alerts/*`.
- Trao đổi nội bộ: `apps/web/src/components/messaging/*`, `services/api/app/modules/messaging/*`, `apps/web/src/app/api/v1/messages/stream/route.ts`.
- Sản phẩm & Tồn kho: `apps/web/src/components/products/*`, `apps/web/src/components/inventory/*`, `services/api/app/modules/products/*`, `services/api/app/modules/inventory/*`.
- Phân tích & Báo cáo Excel: `apps/web/src/components/analytics/*`, `apps/web/src/components/reports/*`, `services/api/app/modules/analytics/reports_*`, `report_xlsx_builder.py`, `executive_xlsx_builder.py`, `branch_reports_builder.py`, `xlsx_styles.py`.
- Cố vấn kinh doanh & Dự báo nhu cầu: `apps/web/src/components/advisor/*`, `services/api/app/modules/advisor/*`, `apps/web/src/components/forecasting/*`, `services/api/app/ml/*`.
- Trợ lý AI: `apps/web/src/components/assistant/*`, `services/api/app/ai/*`, `apps/web/src/app/api/v1/[...path]/route.ts`.
- Quản trị & Tài khoản chi nhánh: `apps/web/src/components/settings/*`, `organization/*`, `ops/*`, `audit/*`, `branch-ops/*`, `services/api/app/modules/auth/*`, `identity/*`, `organization/*`, `scripts/setup_hanoi_stores.py`.

### 1.2. Tái cấu trúc Sidebar (`nav-items.ts` & `app-shell.tsx`) & Loại bỏ hoàn toàn "Chất lượng dữ liệu"
1. **Đưa `Hỗ trợ quyết định` (`/decisions`) lên vị trí SỐ 2 ngay sát dưới `Tổng quan` (`/dashboard`):**
   - Khu điều hành trung tâm trên cùng của Sidebar bắt buộc theo đúng thứ tự ưu tiên:
     1. **Tổng quan** (`/dashboard`)
     2. **Hỗ trợ quyết định** (`/decisions`) — Gắn huy hiệu đếm số quyết định ưu tiên cần xử lý nổi bật, khẳng định đây là trái tim của hệ thống.
     3. **Trao đổi nội bộ** (`/messages`) — Gắn huy hiệu đếm tổng tin nhắn chưa đọc + thông báo chính sách mới chưa xác nhận.
2. **XÓA BỎ HOÀN TOÀN phần `Chất lượng dữ liệu` (`/data-quality`) khỏi trải nghiệm người dùng:**
   - Xóa mục `/data-quality` khỏi `NAV_ITEMS` trong `apps/web/src/components/layout/nav-items.ts`.
   - Xóa loại báo cáo `data_quality_governance` khỏi danh sách chọn báo cáo trên giao diện `/reports` (`report-helpers.ts` / `report-selector-panel.tsx`).
   - Gỡ toàn bộ thẻ, nút bấm, banner hoặc đường dẫn trỏ tới `/data-quality` trên Dashboard, Analytics, Reports, Settings, Assistant (`ORIGIN_SURFACE_LABELS_VI` giữ tương thích đọc lịch sử cũ nếu có trong DB nhưng không hiển thị làm bộ chọn).
   - Chuyển route `apps/web/src/app/(protected)/data-quality/page.tsx` thành `redirect("/dashboard")` sạch sẽ và xóa các component UI `apps/web/src/components/quality/*` đã xác minh không còn caller nào sử dụng. *(Lưu ý: Giữ nguyên logic kiểm tra hợp lệ dữ liệu ngầm ở Backend Silver/Gold khi nhập đơn để không làm hỏng pipeline dữ liệu).*
3. **Sắp xếp lại các nhóm Sidebar còn lại gọn, thoáng, dễ quét mắt:**
   - **Điều hành cốt lõi** (không cần tiêu đề nhóm rườm rà): `Tổng quan` (`/dashboard`), `Hỗ trợ quyết định` (`/decisions`), `Trao đổi nội bộ` (`/messages`).
   - **Kinh doanh & Hàng hóa**: `Sản phẩm & Tồn kho` (`/products`), `Đơn bán & Nhập liệu` (`/sales`).
   - **Phân tích & Dự báo**: `Phân tích doanh thu` (`/analytics`), `Dự báo nhu cầu` (`/forecasting`), `Cố vấn kinh doanh` (`/advisor` kèm 5 mục con gọn đẹp), `Báo cáo & Xuất tệp` (`/reports`).
   - **Trợ lý thông minh**: `Trợ lý AI` (`/assistant`).
   - **Quản trị** (hiển thị đúng theo quyền): `Chi nhánh & Cửa hàng` (`/organization`), `Tài khoản & Phân quyền` (`/settings`), `Vận hành & Đối soát` (tinh gọn từ `/branch-ops`, `/ops`, `/audit` — xem chi tiết tại Mục 10), cùng nút mở `Quản lý website` (`/website-admin`) cho người có quyền.

---

## 2. Màn Hình 1 — Tổng Quan (`/dashboard`): Đẹp Xuất Sắc, Rõ Doanh Thu Từng Chi Nhánh & Vấn Đề Cần Quyết Định

Thiết kế lại `apps/web/src/components/dashboard/*` thành một **Executive Command Center** sang trọng, giàu màu sắc tinh tế, bỏ hoàn toàn các khối phụ rối mắt (`DashboardDeepSection` kéo dài lê thê, nút tùy biến layout phức tạp không cần thiết ở mặt chính):

1. **Thanh điều khiển tối giản 1 hàng duy nhất:** Chọn nhanh kỳ (`7 ngày`, `30 ngày`, `Tháng này`, `Tùy chọn`), Chọn phạm vi (`Toàn chuỗi` hoặc chọn nhanh 1 trong 5 cơ sở Hà Nội đối với Admin; khóa đúng cơ sở đối với Quản lý chi nhánh), và nút `Làm mới`.
2. **Dải 4 Thẻ Key KPI Hero nổi bật có điểm nhấn màu sắc & biểu tượng tinh tế:**
   - **Doanh thu thuần** (Thẻ Hero chính nổi bật nhất — kèm `%` tăng/giảm so với kỳ liền trước có mũi tên xanh/đỏ rõ ràng).
   - **Lãi gộp & Biên lợi nhuận (%)** (Ẩn tự động hoặc thay bằng *Sản lượng bán ra* nếu tài khoản không có quyền `finance:view_cost`).
   - **Tổng đơn hàng hoàn tất & Giá trị trung bình/đơn**.
   - **Việc cần quyết định ngay** (Số quyết định khẩn cấp về nhập hàng / điều chuyển / giá / xả tồn — bấm vào cuộn tới khối vấn đề hoặc mở `/decisions`).
3. **Khối Trọng Tâm 1 — Bức Tranh Doanh Thu & Hiệu Quả Từng Chi Nhánh (`5 Cơ sở Hà Nội`):**
   - Với Chủ doanh nghiệp (`admin`/`manager` toàn chuỗi): Thiết kế khối **"Doanh thu & Lãi gộp theo Chi nhánh"** cực đẹp gồm **Biểu đồ cột ngang/cột ghép nhiều màu sắc** so sánh trực tiếp 5 cơ sở (`Cơ sở Phố Xốm`, `Cơ sở Trần Duy Hưng`, `Cơ sở Huỳnh Thúc Kháng`, `Cơ sở Cầu Giấy`, `Cơ sở Minh Khai`) kết hợp danh sách thẻ chi nhánh hiển thị rõ:
     - Doanh thu thuần · Tỷ trọng đóng góp `%` toàn chuỗi · Tăng/giảm `%` so kỳ.
     - Lãi gộp & Biên lãi `%`.
     - Chỉ báo trạng thái vận hành của cơ sở (ví dụ: `3 mặt hàng cần nhập gấp`, `Ổn định`, hoặc `Doanh thu giảm cần kiểm tra`) — bấm vào 1 cơ sở lọc ngay toàn Dashboard hoặc mở thẳng quyết định của cơ sở đó.
   - Kết hợp **Biểu đồ Xu hướng Doanh thu & Lãi gộp theo thời gian** (Area/Composed Chart có vùng chuyển sắc gradient mềm mại, đường dự báo 7 ngày tới nối tiếp bằng nét đứt màu Teal rõ nét, tooltip tiếng Việt đóng khung đẹp).
4. **Khối Trọng Tâm 2 — Những Vấn Đề Cần Giải Quyết Ngay (`Actionable Business Issues`):**
   - Không liệt kê cảnh báo kỹ thuật khô khan! Trình bày thành các **Thẻ Vấn Đề & Quyết Định Ưu Tiên** có mã màu rõ rệt:
     - 🟥 **Nguy cơ đứt hàng bán chạy:** Mặt hàng nào tại cơ sở nào đang bán nhanh nhưng chỉ còn đủ bán ít ngày -> Nút **"Nhập / Điều chuyển ngay"**.
     - 🟧 **Chi nhánh / Nhóm hàng sụt giảm hoặc tồn đọng vốn:** Mặt hàng tồn cao bán chậm hoặc lô cận hạn -> Nút **"Xem phương án xả tồn"**.
     - 🟪 **Cảnh báo biên lợi nhuận mỏng / bán lỗ:** Mặt hàng có biên lãi bất thường -> Nút **"Rà soát giá bán"**.
   - Hỗ trợ phê duyệt / áp dụng chính sách nhanh ngay từ Tổng quan hoặc chuyển thẳng sang đúng thẻ tại `/decisions`.

---

## 3. Màn Hình 2 — Hỗ Trợ Quyết Định (`/decisions`): Cốt Lõi Số 1 Của Dự Án, Đa Hướng Quyết Định, Giàu Màu Sắc & Nhìn Phát Hiểu Ngay Theo Từng Chi Nhánh

Đây là **trái tim của hệ thống**. Hiện tại giao diện `/decisions` (`policy-card.tsx`, `decisions-view.tsx`) đang nhạt nhòa, thiếu màu sắc phân cấp, chữ nhiều và trên dữ liệu máy chủ bị thiếu kịch bản đa dạng (thiếu cấu hình nhà cung cấp khiến nhiều dòng treo `NEEDS_SETUP`, tồn kho quá đồng đều nên ít thẻ sắp hết hàng). Phải nâng cấp toàn diện cả **Engine + Dữ liệu vận hành hợp lệ + Giao diện + Luồng thông báo chính sách**:

### 3.1. Chuẩn hóa dữ liệu nền & mở rộng đa dạng các hướng quyết định thực chiến
1. **Đảm bảo hệ thống đưa ra đầy đủ, sắc bén các hướng quyết định cho Chủ doanh nghiệp:**
   - **Hướng 1 — Nhập thêm hàng từ Nhà cung cấp (`BUY` / `RESTOCK` — Màu Đỏ Cam `#DC2626` / `#EA580C`):** Mặt hàng có lượng người mua lớn / tốc độ bán cao / dự báo nhu cầu tăng nhưng tồn kho tại cơ sở và Kho tổng sắp cạn (`days_of_cover` thấp). Gợi ý rõ số lượng cần đặt mua, nhà cung cấp, quy cách thùng/lốc và chi phí nhập ước tính.
   - **Hướng 2 — Điều chuyển nhanh từ Kho tổng hoặc cơ sở dư sang cơ sở thiếu (`TRANSFER` — Màu Xanh Cobalt `#2457D6`):** Cơ sở A đang bán rất chạy và sắp hết hàng, trong khi **Kho trung tâm** (hoặc cơ sở B) đang còn tồn dồi dào -> Đề xuất điều chuyển chính xác `X` đơn vị từ Kho trung tâm về Cơ sở A để kịp bán mà không tốn tiền nhập mới!
   - **Hướng 3 — Xả tồn kho / Khuyến mãi kích cầu hàng tồn cao hoặc cận hạn (`CLEAR_STOCK` — Màu Hổ Phách `#D97706`):** Mặt hàng tồn đọng lâu ngày vượt ngưỡng an toàn hoặc có lô sắp hết hạn dùng -> Gợi ý mức ưu đãi/xả hàng hoặc luân chuyển sang cơ sở bán tốt hơn.
   - **Hướng 4 — Điều chỉnh giá bán / Bảo vệ biên lợi nhuận (`REVIEW_PRICE` — Màu Tím `#7C3AED`):** Mặt hàng đang bán dưới giá vốn bình quân hoặc biên lãi gộp quá mỏng dưới ngưỡng mục tiêu -> Gợi ý mức giá bán cần rà soát để đảm bảo có lãi.
   - **Hướng 5 — Tạm dừng nhập mới / Điều chỉnh định mức tồn an toàn (`PAUSE_BUYING` / `RAISE_MIN_STOCK` — Màu Xanh Cổ Vịt `#0F766E`).**
2. **Bổ sung dữ liệu cấu hình cung ứng & kịch bản tồn kho hợp lệ qua sổ kho chính thức (Idempotent Script):**
   - Thiết lập danh mục **Nhà cung cấp & Điều kiện mua hàng chuẩn** (`Supplier`, `SupplierProductTerm`: lead time, MOQ, quy cách đóng gói, giá nhập tham chiếu hợp lý) cho các nhóm sản phẩm chủ lực để các thẻ quyết định `RESTOCK`/`BUY` ở trạng thái **`READY` (Sẵn sàng duyệt tạo đơn mua nháp thật 100%)**, xóa bỏ tình trạng hàng chục nghìn dòng báo thiếu cấu hình nhà cung cấp.
   - Tạo biến động bán hàng & phân bổ tồn kho hợp lệ qua chứng từ chính thức (không sửa tay `StockBalance` trái phép; bảo đảm `reconcile_inventory.py` `ok = true`) sao cho mỗi cơ sở trong **5 cơ sở Hà Nội (`HN01..HN05`)** đều có các tình huống quyết định thực tế, sinh động và khác biệt nhau (ví dụ: `HN01 Phố Xốm` cần nhập/điều chuyển gấp nhóm mì-gia vị bán chạy; `HN02 Trần Duy Hưng` có nhóm đồ uống tăng vọt nhu cầu; `HN03 Huỳnh Thúc Kháng` có lô sữa cận hạn cần xả; `HN04 Cầu Giấy` có mặt hàng biên mỏng cần chỉnh giá; `HN05 Minh Khai` cần điều chuyển hàng thiết yếu từ Kho tổng...).
   - Đồng thời sửa dứt điểm lỗi cũ: tên sản phẩm chứa chữ `"Gold"` hoặc `"Model"` không bao giờ bị bộ lọc plain-language đổi nhầm thành `"tổng hợp"`!

### 3.2. Thiết kế lại giao diện `/decisions` rực rỡ, thoáng, nhìn 3 giây hiểu ngay cho từng chi nhánh
1. **Thanh Chọn Chi Nhánh Trực Quan Đầu Trang (`Branch Decision Switcher`):**
   - Dải thẻ/pill chọn nhanh: **`Toàn chuỗi`** | **`HN01 Phố Xốm`** | **`HN02 Trần Duy Hưng`** | **`HN03 Huỳnh Thúc Kháng`** | **`HN04 Cầu Giấy`** | **`HN05 Minh Khai`** — mỗi nút hiện ngay con số badge màu cho biết cơ sở đó đang có bao nhiêu quyết định cần xử lý! (Với Quản lý cơ sở, hiển thị nổi bật cơ sở của mình).
2. **Dải 4 Thẻ Tổng Hợp Nhóm Quyết Định Có Màu Sắc Ngữ Nghĩa Rõ Ràng:**
   - Bấm vào thẻ nào lọc ngay nhóm đó:
     1. 🟥 **Cần nhập / Bổ sung gấp** (Sắp hết hàng & nhu cầu tăng cao)
     2. 🟦 **Điều chuyển từ Kho tổng** (Cân đối tồn kho nội bộ tiết kiệm vốn)
     3. 🟧 **Xả tồn & Hạn dùng** (Giải phóng vốn đọng & xử lý lô cận hạn)
     4. 🟪 **Rà soát Giá & Biên lãi** (Chặn bán lỗ, tối ưu lợi nhuận)
   - Kèm nút chuyển sang tab gọn **"Đang thực thi & Lịch sử chính sách"** để theo dõi các chính sách đã áp dụng.
3. **Thiết kế mới Thẻ Quyết Định (`Decision Card`) — Chỉ Key Data, Trực Quan Hóa Bằng Thanh Màu & Biểu Đồ Mini:**
   - Mỗi thẻ có viền nhấn bên trái dày `4px` và nền header/badge theo đúng màu loại quyết định, ảnh sản phẩm sắc nét (`ProductThumb` trên đế sáng `.product-media-stage`), badge tên Chi nhánh rõ ràng.
   - **4 Ô Key Data đóng khung gọn đẹp:**
     - `Tồn tại cơ sở`: số lượng đậm (đỏ nếu sắp hết, cam nếu tồn quá cao).
     - `Tồn tại Kho tổng`: hiện rõ Kho trung tâm đang còn bao nhiêu để chủ doanh nghiệp biết ngay có kéo hàng từ kho tổng sang được không!
     - `Sức bán / Dự báo`: `X đơn vị/ngày` (kèm badge `+Y%` màu xanh nếu lượng người mua đang tăng mạnh).
     - `Đủ bán trong`: `X ngày` kèm thanh mức tồn trực quan (Progress bar Đỏ / Vàng / Xanh).
   - **Khối Đề Xuất Quyết Định Rõ Ràng:** Nêu thẳng hành động cụ thể bằng chữ đậm dễ hiểu (ví dụ: *"Đề xuất: Điều chuyển ngay 120 gói từ Kho trung tâm về Cơ sở Phố Xốm"* hoặc *"Đề xuất: Đặt nhập thêm 15 thùng từ Nhà cung cấp"*).
   - **Cụm Nút Hành Động:**
     - Nút chính nổi bật: **"Áp dụng chính sách"** (với Admin: mở hộp xác nhận gọn cho phép chỉnh số lượng/ghi chú chỉ đạo -> bấm xác nhận là vừa tạo phiếu nháp chuyển kho/mua hàng/công việc, vừa **tự động gửi thông báo chính sách ngay cho Quản lý chi nhánh**!; với Quản lý cơ sở: nút **"Gửi đề xuất lên Admin"**).
     - Nút phụ gọn: **"Xem căn cứ"** (mở `SideDrawer` có biểu đồ lịch sử bán + dự báo + tồn kho 14 ngày rất đẹp).

---

## 4. Liên Thông Chính Sách Admin -> Quản Lý Chi Nhánh & Thiết Kế Lại "Trao Đổi Nội Bộ" (`/messages`) Thành 2 Phân Khu Rõ Rệt

Đây là luồng nghiệp vụ liên thông bắt buộc phải làm thật chỉnh chu, sắc nét cả Backend lẫn Frontend:

### 4.1. Luồng tự động thông báo khi Admin áp dụng chính sách
1. **Khi Chủ doanh nghiệp / Admin thực hiện một trong các thao tác:**
   - Bấm **"Áp dụng chính sách / Phê duyệt"** một quyết định tại `/decisions` (`decide_policy(..., approve=True)` trong `services/api/app/modules/recommendations/policy_actions.py`), HOẶC
   - Phê duyệt kế hoạch bổ sung hàng / phê duyệt đề xuất vận hành của chi nhánh, HOẶC
   - Bấm **"Ban hành Kế hoạch & Chính sách mới"** trực tiếp trong mục `Kế hoạch & Chính sách` (chọn áp dụng cho `Toàn chuỗi` hoặc chọn cụ thể một/nhiều cơ sở `HN01..HN05`).
2. **Hệ thống Backend thực thi nguyên tử (Atomic & Idempotent):**
   - Tự động ghi một **Thông báo Kế hoạch & Chính sách có cấu trúc** vào kênh thông báo chính sách (`MsgConversation` loại `ANNOUNCEMENT` gắn với `location_id` của cơ sở đích hoặc toàn chuỗi, mở rộng an toàn metadata/business card `POLICY_DIRECTIVE` trong `services/api/app/modules/messaging/`).
   - Đẩy sự kiện **SSE Realtime (`stream_messaging_sse`)** ngay lập tức tới các tài khoản **Quản lý chi nhánh (`branch_manager`)** của cơ sở chịu ảnh hưởng (và cập nhật đồng thời `NotificationCenter` chuông thông báo).
   - Không bao giờ gửi nhầm thông báo chính sách riêng của `Cơ sở Phố Xốm` sang cho Quản lý `Cơ sở Cầu Giấy`! Chính sách toàn chuỗi thì cả 5 Quản lý cơ sở đều nhận được và từng người xác nhận độc lập.

### 4.2. Thiết kế lại giao diện `/messages` (`Trao đổi nội bộ`) tách biệt rõ 2 phần chuyên nghiệp
Ngay đầu màn hình `/messages` (`apps/web/src/components/messaging/messaging-workspace.tsx`), thiết kế thanh chuyển đổi 2 phân khu lớn, đẹp, rõ ràng, mỗi phân khu có huy hiệu đếm chưa đọc riêng:

1. **PHẦN 1 — `Nhắn tin & Trao đổi` (`?tab=chat`):**
   - Chỉ hiển thị các cuộc trò chuyện trao đổi công việc hàng ngày (`DIRECT` nhắn riêng 1-1, `STORE_GROUP` nhóm nội bộ từng cơ sở, `EXEC_GROUP` nhóm Ban điều hành & 5 Quản lý cơ sở, `WORK_THREAD`).
   - Thanh danh sách hội thoại bên trái sạch sẽ (Avatar màu theo vai trò, chấm online xanh, tên & cơ sở phụ trách, tin nhắn cuối, badge chưa đọc).
   - Khung chat chính thông thoáng, hiện đại: gửi tin nhắn văn bản, hình ảnh, tệp đính kèm, đính kèm thẻ sản phẩm/chứng từ gọn đẹp; bấm gửi là hiện tức thì (optimistic UI). Bỏ các nút/menu rườm rà ít dùng làm chật khung nhập tin.

2. **PHẦN 2 — `Kế hoạch & Chính sách` (`?tab=policies`):**
   - Không trộn lẫn với tin nhắn chat tán gẫu! Thiết kế thành một **Bảng Tin Chỉ Đạo, Kế Hoạch & Chính Sách Điều Hành** cực kỳ trang trọng, giàu màu sắc và dễ theo dõi:
   - **Dải lọc nhanh gọn:** `Tất cả` | `Chưa xác nhận` (có badge đỏ nổi bật cho Quản lý chi nhánh) | `Chính sách Nhập & Điều chuyển hàng` | `Chính sách Giá & Khuyến mãi` | `Kế hoạch Doanh thu & Vận hành` (+ bộ lọc Cơ sở cho Admin).
   - **Nút dành cho Admin:** `"+ Ban hành Kế hoạch / Chính sách"` (mở modal/drawer gọn đẹp cho phép chọn: Loại chính sách, Phạm vi áp dụng *Toàn chuỗi* hoặc chọn *Cơ sở HN01..HN05*, Mức độ ưu tiên *Khẩn cấp / Quan trọng / Định kỳ*, Thời gian hiệu lực, Tiêu đề, Chỉ số/Mục tiêu Key và Nội dung chỉ đạo thực hiện).
   - **Thiết kế mỗi Thẻ Kế Hoạch & Chính Sách (`Policy Directive Card`):**
     - Dải màu & Badge phân loại chính sách + Mức độ khẩn cấp (`KHẨN CẤP`, `CHÍNH SÁCH MỚI`, `ĐANG ÁP DỤNG`).
     - Ghi rõ: **Ban hành bởi** (Quản trị hệ thống) · **Thời gian ban hành** · **Áp dụng cho** (`Cơ sở Phố Xốm` hoặc `Toàn bộ 5 cơ sở`).
     - **Khối Key Data đóng khung nổi bật:** Nếu sinh ra từ `/decisions`, hiện rõ Mặt hàng, Hành động chính sách (ví dụ: *Điều chuyển 120 đơn vị từ Kho trung tâm*, *Nhập bổ sung 15 thùng*, *Điều chỉnh giá bán / Xả tồn*), Mã phiếu nháp kèm nút **"Mở phiếu thực hiện"**.
     - **Trạng thái tiếp nhận minh bạch:**
       - Ở phía **Quản lý chi nhánh**: Nút nổi bật **"Xác nhận đã nhận & Triển khai"** (khi chưa xác nhận thì thẻ có viền sáng nhắc nhở; bấm xác nhận chuyển sang nhãn xanh *"Đã xác nhận tiếp nhận lúc HH:mm dd/MM"*), kèm nút **"Trao đổi lại với Admin"** (mở ngay luồng chat với Admin gắn ngữ cảnh chính sách đó).
       - Ở phía **Admin**: Nhìn thấy ngay thanh tiến độ tiếp nhận thực tế (ví dụ: *"Đã xác nhận: Cơ sở Phố Xốm (14:05)"* hoặc với chính sách toàn chuỗi *"3/5 Quản lý cơ sở đã xác nhận — Còn chờ: Cầu Giấy, Minh Khai"*).

---

## 5. Màn Hình 3 — Sản Phẩm & Tồn Kho (`/products`): Giao Diện Tối Giản, Nhìn Rõ Ngay Cơ Sở Này Còn Bao Nhiêu & Kho Tổng Còn Bao Nhiêu

Thiết kế lại `apps/web/src/components/products/*` và mở rộng nhẹ read-model API danh sách/chi tiết sản phẩm (`services/api/app/modules/products/`) theo hướng **tối giản tuyệt đối, tập trung vào Key Data tồn kho đa điểm**:

1. **4 Thẻ Key KPI gọn đầu trang:** `Tổng mặt hàng đang kinh doanh`, `Tổng tồn tại Kho tổng`, `Tổng tồn tại các Cơ sở`, `Mặt hàng sắp hết / hết hàng tại cơ sở`.
2. **Thanh lọc 1 hàng siêu gọn:** Ô tìm kiếm nhanh tên/mã hàng, Chọn **Cơ sở đang xem** (`Tất cả cơ sở`, `HN01 Phố Xốm`, `HN02 Trần Duy Hưng`, `HN03 Huỳnh Thúc Kháng`, `HN04 Cầu Giấy`, `HN05 Minh Khai`), Chọn `Nhóm hàng`, và bộ lọc nhanh trạng thái (`Tất cả` | `Sắp hết / Hết hàng` | `Tồn cao`).
3. **Bảng Sản Phẩm & Tồn Kho Tối Giản — Hiển Thị Rõ Tồn Cơ Sở vs Tồn Kho Tổng:**
   - Không nhồi nhét thông tin phụ! Chỉ giữ các cột Key:
     1. **Sản phẩm** (Ảnh thumbnail nền sáng + Tên sản phẩm + Mã chuẩn & Quy cách gọn).
     2. **Nhóm hàng**.
     3. **Giá bán** (& **Giá vốn / Biên lãi `%`** chỉ hiện gọn khi có quyền `finance:view_cost`).
     4. **Tồn tại Cơ sở**:
        - Nếu đang chọn 1 cơ sở cụ thể (hoặc đăng nhập bằng tài khoản Quản lý cơ sở): Cột hiển thị đậm **`Tồn [Tên Cơ sở]`** kèm màu trạng thái (Đỏ = `0 / Hết hàng`, Cam = `Sắp hết`, Xanh/Đậm = `Đủ hàng`).
        - Nếu Admin đang xem `Tất cả cơ sở`: Hiển thị **`Tổng tồn 5 cơ sở`** kèm dải chip mini trực quan ngay bên dưới (`PX: 42 · TDH: 8 · HTK: 35 · CG: 0 · MK: 29` — cơ sở nào sắp hết/hết hàng tô màu cam/đỏ nhìn thấy ngay lập tức!).
     5. **Tồn tại Kho tổng (`Kho trung tâm`)**: Cột riêng biệt, nổi bật để bất kỳ lúc nào Chủ doanh nghiệp hay Quản lý cơ sở cũng đối chiếu được ngay: *"Cơ sở còn 5, Kho tổng còn 240 -> Kéo hàng từ Kho tổng về được ngay!"*.
     6. **Trạng thái & Hành động nhanh**: Badge cảnh báo ngắn gọn (chỉ hiện khi cần chú ý) + nút xem chi tiết tồn kho.
4. **Ngăn Chi Tiết Sản Phẩm (`ProductDetailDrawer`):**
   - Mở ra bố cục cực thoáng: Thẻ thông tin giá & biên lãi + **Biểu đồ thanh ngang / Bảng phân bổ tồn kho trực quan của Kho trung tâm và từng cơ sở** (với Admin thấy đủ Kho tổng + 5 cơ sở; với Quản lý cơ sở thấy Cơ sở của mình + Kho tổng) + nút chuyển nhanh sang lập điều chuyển/đề xuất bổ sung hàng.

---

## 6. Màn Hình 4 — Phân Tích Doanh Thu & Lãi Lỗ (`/analytics`): Trực Quan Hơn, Đẹp Hơn, Phân Tích Sâu Chi Tiết Lãi / Lỗ

Thanh trừng sự dàn trải của 7 tab hiện tại trong `apps/web/src/components/analytics/*` (gỡ bỏ sự rườm rà của các tab học thuật khô khan khỏi mặt tiền). Thiết kế lại thành không gian phân tích trực quan, sang trọng với **3 góc nhìn sắc bén**:

1. **Tab 1 — `Tổng quan Doanh thu & Lãi lỗ` (Mặc định):**
   - **Dải 4 Thẻ Key P&L (Báo cáo Kết quả Kinh doanh gộp):**
     1. **Doanh thu thuần** (ghi chú gọn dòng phụ: *Doanh thu gộp trừ giá trị trả hàng/giảm trừ*).
     2. **Tổng Giá vốn hàng bán** (theo giá vốn bình quân gia quyền sổ kho; hiển thị rõ độ phủ giá vốn trung thực).
     3. **Lãi gộp / Lỗ gộp thực hiện** (màu Emerald xanh đậm khi lãi, màu Crimson đỏ khi lỗ, kèm biến động so với kỳ trước).
     4. **Biên lợi nhuận gộp (`%`)** (kèm biến động điểm phần trăm `+/- X,X đpt`).
   - **Biểu đồ Trung tâm 1 — Diễn biến Doanh thu thuần, Giá vốn & Lãi gộp theo thời gian (`ComposedChart` Recharts cao cấp):** Cột đôi hoặc vùng chồng tinh tế kết hợp đường Biên lãi `%` trục phải, màu sắc phân biệt cực rõ, tooltip đầy đủ cả Doanh thu – Giá vốn – Lãi/Lỗ – Biên `%`.
   - **Biểu đồ Trung tâm 2 — Cầu nối Lãi / Lỗ (`Profitability Waterfall / Breakdown Chart`):** Trực quan hóa từ `Doanh thu bán hàng` -> `(-) Hàng bán bị trả lại / Chiết khấu` -> `(=) Doanh thu thuần` -> `(-) Giá vốn hàng bán` -> `(=) Lãi gộp`, giúp chủ doanh nghiệp hiểu ngay tiền vào bao nhiêu, trừ vốn bao nhiêu, còn thực lãi gộp bao nhiêu! *(Lưu ý trung thực học thuật: Ghi nhãn rõ là **Lãi gộp / Lỗ gộp kinh doanh hàng hóa**, không gọi sai thành Lợi nhuận ròng sau thuế khi hệ thống không quản lý chi phí thuê nhà/điện nước/lương).*
2. **Tab 2 — `Lãi lỗ theo Chi nhánh` (Dành cho cấp toàn chuỗi):**
   - Biểu đồ so sánh trực tiếp **Doanh thu thuần vs Lãi gộp vs Biên lãi `%`** giữa 5 cơ sở Hà Nội + Bảng đối chiếu tinh gọn xếp hạng chi nhánh nào sinh lời tốt nhất, chi nhánh nào tỷ lệ trả hàng cao hoặc biên lãi thấp.
3. **Tab 3 — `Lãi lỗ Mặt hàng & Nhóm hàng`:**
   - Biểu đồ cơ cấu đóng góp Lãi gộp theo Nhóm hàng + 2 bảng/biểu đồ đối xứng cực giá trị cho quyết định: **"Top mặt hàng mang lại Lãi gộp cao nhất"** vs **"Mặt hàng đang Bán lỗ / Biên lợi nhuận mỏng cần xử lý"** (nối 1 chạm sang `/decisions` để điều chỉnh giá hoặc dừng nhập!).
   - *(Với tài khoản không có quyền `finance:view_cost`, giao diện tự động chuyển mượt sang chế độ phân tích Doanh thu – Sản lượng – Đơn hàng mà không lộ bất kỳ con số giá vốn/lãi lỗ nào).*

---

## 7. Màn Hình 5 — Báo Cáo & Xuất Tệp (`/reports`): Rõ 2 Trọng Tâm "Báo Cáo Tổng Quan" & "Báo Cáo Chi Nhánh", File Excel Xuất Ra Căn Lề & Màu Sắc Đẹp Xuất Sắc

### 7.1. Tinh gọn giao diện `/reports` trên Web (Bỏ mê cung 12 thẻ báo cáo rời rạc)
Thiết kế lại `apps/web/src/components/reports/*` cực kỳ sáng sủa, tập trung vào **2 chế độ báo cáo chính**:
1. **Chế độ 1 — `Báo cáo Tổng quan Toàn chuỗi`** (Dành cho Chủ doanh nghiệp / Quản trị toàn chuỗi):
   - Tổng hợp toàn diện bức tranh kinh doanh của doanh nghiệp: Key KPI toàn chuỗi, Đối chiếu hiệu suất 5 chi nhánh, Doanh thu & Lãi gộp theo thời gian, Hiệu quả mặt hàng & nhóm hàng, Tổng hợp tồn kho (Kho tổng + 5 cơ sở), Dự báo 7 ngày tới và Danh mục quyết định ưu tiên.
   - Trên giao diện Web có các tab mục con gọn gàng (`Tổng hợp điều hành` | `So sánh chi nhánh` | `Theo thời gian` | `Mặt hàng & Lãi lỗ` | `Tồn kho & Dự báo`) để xem trước nhanh những con số Key + 1 biểu đồ trực quan trước khi bấm xuất tệp.
2. **Chế độ 2 — `Báo cáo Chi nhánh`** (Chủ doanh nghiệp chọn 1 trong 5 cơ sở `HN01..HN05`, hoặc Quản lý cơ sở mở ra là thấy ngay báo cáo chuẩn của cơ sở mình):
   - Tập trung trọn vẹn dữ liệu của đúng chi nhánh đó: Key KPI chi nhánh (Doanh thu thuần, Lãi gộp, Biên lãi, Số đơn, Tỷ lệ hoàn trả), Diễn biến doanh thu theo ngày/tuần/tháng của cơ sở, Mặt hàng bán chạy & lãi/lỗ tại cơ sở, Tồn kho hiện tại của cơ sở đặt cạnh Kho tổng, và Các việc cần quyết định tại cơ sở.
- *(Gỡ bỏ các tab phụ rườm rà ít dùng trên mặt chính hoặc gom gọn lịch sử tải tệp vào một nút ngăn kéo nhỏ).*

### 7.2. Chuẩn hóa File Excel (`.xlsx`) xuất ra ĐẸP CHUẨN BÁO CÁO BAN GIÁM ĐỐC (`report_xlsx_builder.py`, `executive_xlsx_builder.py`, `branch_reports_builder.py`, `xlsx_styles.py`)
Kiểm tra và nâng cấp toàn bộ trình xuất `.xlsx` bằng `XlsxWriter` để cả **File Báo cáo Tổng quan** và **File Báo cáo Chi nhánh** khi mở trên Microsoft Excel / WPS / LibreOffice đều đạt độ thẩm mỹ hoàn hảo:
1. **Bố cục đa trang tính (Multi-sheet) khoa học, đầy đủ dữ liệu theo từng mục:**
   - **Báo cáo Tổng quan (`.xlsx`):** `01. Tổng quan điều hành` (KPI Cards + Tóm tắt chi nhánh + Vấn đề ưu tiên) -> `02. Hiệu suất chi nhánh` -> `03. Doanh thu & Lãi lỗ kỳ` -> `04. Mặt hàng & Biên lãi` -> `05. Tồn kho Cơ sở & Kho tổng` -> `06. Dự báo & Quyết định` -> `07. Thông tin đối chiếu`.
   - **Báo cáo Chi nhánh (`.xlsx`):** `01. Tổng quan cơ sở` (KPI Cards của cơ sở + So với kỳ trước) -> `02. Doanh thu theo ngày` -> `03. Mặt hàng & Lãi lỗ cơ sở` -> `04. Tồn kho cơ sở & Kho tổng` -> `05. Việc cần quyết định` -> `06. Thông tin đối chiếu`.
2. **Thiết kế thị giác, màu sắc, căn dòng và căn lề tỉ mỉ từng ô:**
   - **Header Banner trang trọng:** Dòng tiêu đề lớn nền Navy `#102A43` chữ trắng in đậm cỡ `15pt`, dòng phụ nền `#1B3A5C` hoặc `#EBF2FF` ghi rõ Tên báo cáo, Cơ sở áp dụng, Kỳ dữ liệu, Người xuất & Thời điểm xuất (`GMT+7`).
   - **Khối Thẻ KPI Màu Sắc đầu sheet Tổng quan:** Trình bày 4–6 ô KPI đóng khung đẹp với nền pastel phân biệt (`#EBF2FF` xanh lam nhạt, `#ECFDF5` xanh ngọc nhạt, `#FFFBEB` vàng kem, `#F3E8FF` tím nhạt), nhãn chữ xám đậm, giá trị số chữ lớn `14pt–16pt` in đậm.
   - **Tiêu đề mục & Tiêu đề bảng:** Thanh chia mục (`Section Header`) màu Cobalt/Teal rõ ràng; dòng tiêu đề bảng (`Table Header`) nền Navy/Slate đậm chữ trắng in đậm, căn giữa dọc (`valign: vcenter`), chiều cao dòng `28pt–32pt`, bật `autofilter` và `freeze_panes` chuẩn xác.
   - **Căn lề & Kiểu dữ liệu chuẩn kế toán Việt Nam:**
     - Cột STT, Mã sản phẩm (`SP0001`), Mã cơ sở (`HN01`), Ngày (`dd/mm/yyyy`), Đơn vị tính: **Căn giữa (`center`)**.
     - Cột Tên sản phẩm, Nhóm hàng, Chi nhánh, Ghi chú/Đề xuất: **Căn trái (`left`) có `indent` nhẹ + `text_wrap=True`**, không dính sát viền.
     - Cột Số lượng (`#,##0`), Tiền tệ VND (`#,##0 "₫"`), Tỷ lệ phần trăm (`0.0%` lưu đúng ratio số thực, tuyệt đối không lưu text hay nhân 100 sai): **Căn phải (`right`)** thẳng hàng tuyệt đối.
   - **Màu sắc dữ liệu thông minh & Dòng Tổng Cộng:**
     - Dòng dữ liệu xen kẽ trắng `#FFFFFF` và xám xanh nhạt `#F8FAFC` (Zebra striping) có viền mảnh `#DCE5EF` cả 4 cạnh.
     - Tô màu ngữ nghĩa có kiểm soát: Lãi gộp âm / Bán lỗ / Hết hàng (`0`) tô nền đỏ hồng nhạt `#FEF2F2` chữ đỏ đậm `#B91C1C`; Sắp hết hàng / Biên mỏng tô nền vàng nhạt `#FFFBEB` chữ nâu cam `#92400E`; Tăng trưởng tốt / Đủ hàng tô chữ xanh lục `#065F46`.
     - Cuối mỗi bảng số liệu có dòng **`TỔNG CỘNG / BÌNH QUÂN`** nền `#EBF2FF`, chữ đậm, viền trên đơn & viền dưới kép chuẩn báo cáo tài chính.
   - **Tự động co giãn độ rộng cột & chiều cao dòng:** Tính toán độ rộng cột dư khoảng đệm an toàn cho dấu tiếng Việt và độ dài số tỷ đồng (`18–22` cho cột tiền tệ, `34–44` cho tên mặt hàng) để **100% cột không bao giờ bị cụt chữ hay hiện `######`**, thiết lập sẵn khổ giấy **A4 Landscape (`fit_to_pages(1, 0)`)** in ra đẹp ngay lập tức.

---

## 8. Màn Hình 6 — Cố Vấn Kinh Doanh (`/advisor`): Đại Phẫu Cả 5 Tab Theo Hướng Biểu Đồ Hóa (Chart-First), Thông Thoáng, Chỉ Giữ Key Data

Thiết kế lại toàn bộ 5 tab trong `apps/web/src/components/advisor/*` (`Tổng quan`, `Sức bán & xu hướng`, `Tồn kho & hạn dùng`, `Lãi gộp`, `Việc nên làm`). **Cấm tuyệt đối việc bày nhiều đoạn văn giải thích dài dòng hoặc bảng 10–12 cột dày đặc chữ:**

1. **Khung dùng chung siêu thoáng:** 1 thanh phạm vi gọn (Kỳ · Cơ sở · Nhóm hàng) + Thanh 5 Tab rõ ràng.
2. **Tab 1 — `Tổng quan`:**
   - Thẻ Điểm Sức Khỏe Kinh Doanh thiết kế dạng vòng cung / thanh điểm màu sắc trực quan (`0–100`) kèm đúng 3 chỉ số thành phần (Sức bán · An toàn tồn kho · Hiệu quả biên lãi).
   - **2 Biểu đồ song song:** (a) Biểu đồ cơ cấu Doanh thu & Lãi gộp theo Nhóm hàng chủ lực; (b) Biểu đồ phân bổ Mặt hàng theo trạng thái vận hành (Bán tốt / Ổn định / Bán chậm / Cần xử lý tồn).
   - **3 Thẻ Tóm Tắt Ngắn Gọn (mỗi thẻ tối đa 3 dòng Key):** *Điểm sáng tăng trưởng* (Xanh lá) · *Rủi ro cần chặn* (Đỏ/Cam) · *Hành động ưu tiên số 1* (Xanh Cobalt nối sang `/decisions`).
3. **Tab 2 — `Sức bán & xu hướng`:**
   - 3–4 thẻ Key KPI (Tổng sản lượng/doanh thu kỳ, Số mặt hàng tăng trưởng, Số mặt hàng sụt giảm/bán chậm).
   - **Biểu đồ chính:** Biểu đồ đường/cột so sánh nhịp bán kỳ này vs kỳ trước + **2 Biểu đồ thanh ngang đối xứng nhiều màu:** *Top 8 Mặt hàng bán chạy dẫn dắt doanh thu* (Xanh Cobalt/Teal) vs *Top 8 Mặt hàng giảm tốc / bán chậm cần chú ý* (Cam/Đỏ).
   - Bảng tra cứu phía dưới thu gọn tối đa 5 cột Key (Sản phẩm · Doanh thu · Lượng bán · So với kỳ trước `%` · Nhãn nhận định), bấm vào dòng mới mở drawer chi tiết.
4. **Tab 3 — `Tồn kho & hạn dùng`:**
   - 4 thẻ Key KPI màu sắc rõ ràng: `Mặt hàng sắp thiếu/hết`, `Mặt hàng tồn đọng cao`, `Lô hàng cận hạn (<= 30 ngày)`, `Lô đã quá hạn cần cách ly`.
   - **2 Biểu đồ trực quan:** (a) Biểu đồ cột/donut phân bổ sức khỏe tồn kho theo số ngày đủ bán; (b) Biểu đồ cột phân tầng hạn sử dụng lô hàng (`Quá hạn` · `Trong 7 ngày` · `8–30 ngày` · `Còn hạn dài`).
   - Bảng rút gọn các mặt hàng/lô cần hành động ngay (có nút ghi nhận lô mới và nút nhảy sang quyết định xả tồn/bổ sung).
5. **Tab 4 — `Lãi gộp`:**
   - 4 thẻ Key KPI (`Doanh thu thuần`, `Lãi gộp`, `Biên lãi gộp %`, `Số mặt hàng biên mỏng / lỗ gộp`).
   - **Biểu đồ chính:** Biểu đồ thanh ngang có dấu (dương xanh ngọc, âm đỏ tươi) xếp hạng Lãi gộp & Biên lãi `%` theo Nhóm hàng + Biểu đồ phân tán hoặc cột Top mặt hàng sinh lời vs Mặt hàng ăn mòn lợi nhuận.
6. **Tab 5 — `Việc nên làm`:**
   - Biểu đồ thanh tóm tắt số lượng đề xuất theo từng nhóm hành động (Bổ sung hàng · Điều chuyển · Kiểm tra giá · Tạm dừng nhập · Xử lý lô cận hạn) + Danh sách thẻ hành động siêu thoáng, mỗi thẻ chỉ nêu Mặt hàng, Lý do bằng 2 con số cốt lõi và nút chuyển thẳng sang phê duyệt/thực thi.

---

## 9. Màn Hình 7 — Dự Báo Nhu Cầu (`/forecasting`): Dự Báo Theo Tổng Toàn Hệ Thống & Từng Chi Nhánh, Key Data + Biểu Đồ Màu Sắc Sống Động

Thiết kế lại `apps/web/src/components/forecasting/*` và kiểm tra kỹ tầng `services/api/app/ml/scoped.py`:

1. **Đảm bảo dữ liệu & mô hình dự báo sẵn sàng `200 OK` cho cả Tổng toàn chuỗi lẫn Từng chi nhánh (`HN01..HN05`):**
   - Kiểm tra ngay dữ liệu chuỗi ngày bán hàng trên cả môi trường cục bộ và máy chủ (lưu ý: trước đó trên DB dev cục bộ từng có 2 đơn thử nghiệm ngày `2026-12-15` tạo khoảng trống 21 ngày sau `2026-11-23` gây lỗi `503` ở `/api/v1/forecast/scoped/latest` — phải xử lý/chuẩn hóa dữ liệu hợp lệ và huấn luyện đầy đủ artifact dự báo để cả phạm vi **`overall` (Toàn chuỗi)** và **`location` (từng cơ sở `HN01..HN05`)** đều trả dự báo mượt mà `200 OK`, vẫn giữ nguyên kỷ luật chống data leakage và không bịa số 0 giả khi chuỗi thật sự rỗng!).
2. **Giao diện mặc định tối giản tuyệt đối cho Chủ doanh nghiệp:**
   - Ẩn toàn bộ các phần kỹ thuật hàn lâm (`Kiểm định mô hình`, `So sánh cách tính`, `Theo dõi sau áp dụng`, `Các phiên bản`, `Lịch chạy & ngưỡng`) vào một nút thu gọn kín đáo `"Chi tiết kỹ thuật mô hình"` dành cho người muốn tra cứu học thuật — **tuyệt đối không bày ra màn hình chính**.
   - **Thanh chọn phạm vi siêu trực quan đầu trang:**
     - Chuyển nhanh **`Toàn hệ thống (Tổng)`** | **`Theo từng chi nhánh`** (chọn nhanh pill `HN01 Phố Xốm` .. `HN05 Minh Khai`, hoặc thêm tùy chọn xem theo Nhóm hàng/Sản phẩm gọn trong dropdown phụ).
     - Chọn nhanh chỉ tiêu (`Doanh thu` · `Sản lượng` · `Số đơn`) và tầm nhìn (`7 ngày tới` · `14 ngày tới` · `30 ngày tới`).
3. **4 Thẻ Key KPI Dự Báo Giàu Màu Sắc:**
   - **Tổng dự báo kỳ tới** (Cobalt/Teal nổi bật + `%` tăng/giảm so với cùng độ dài kỳ liền trước).
   - **Trung bình dự kiến / ngày** & **Khoảng dao động dự kiến (Thấp nhất – Cao nhất)**.
   - **Ngày cao điểm dự kiến** (Ngày nào nhu cầu đạt đỉnh để chủ doanh nghiệp chuẩn bị hàng & nhân sự).
   - **Độ tin cậy thực nghiệm** (Hiển thị sai số thực nghiệm trung thực bằng ngôn ngữ dễ hiểu, ví dụ *"Sai số thử nghiệm: 12,6% · Đã hiệu chỉnh khoảng tin cậy"*, không lấy `100 - WAPE` gọi là độ chính xác).
4. **Hệ Thống Biểu Đồ Dự Báo Đẹp Mắt, Giàu Màu Sắc:**
   - **Biểu đồ chính (`Forecast Hero Chart`):** Thiết kế cao cấp với vùng nền phân tách rõ *Quá khứ thực tế* (đường liền nét màu Cobalt `#2457D6` + fill gradient xanh dịu) và *Kỳ dự báo tương lai* (đường màu Emerald/Teal `#0D9488` nổi bật có chấm tròn từng ngày + vùng dải khoảng tin cậy 80%/90% tô màu ngọc bích trong suốt mềm mại + vạch dọc đánh dấu *"Mốc chốt dữ liệu"*).
   - **Biểu đồ So Sánh Dự Báo Giữa 5 Chi Nhánh (khi đang xem Toàn hệ thống):** Biểu đồ cột màu sắc so sánh nhu cầu dự báo kỳ tới của cả 5 cơ sở `HN01..HN05` kèm tốc độ tăng/giảm dự kiến của từng cơ sở, chỉ ngay ra cơ sở nào sắp đón nhu cầu tăng để bấm 1 chạm sang `/decisions` chuẩn bị nguồn hàng!

---

## 10. Màn Hình 8 — Trợ Lý AI (`/assistant`): Tối Giản Chuyên Nghiệp, Bỏ Toàn Bộ Bộ Lọc, Gửi Tin Tức Thì (0ms) & Streaming Chữ Chạy Mượt Theo Thời Gian Thực

Đại phẫu toàn diện `apps/web/src/components/assistant/assistant-view.tsx` (hiện dài hơn 2.300 dòng đầy bộ lọc và tab kỹ thuật!) cùng Backend `services/api/app/ai/` và BFF Next.js:

### 10.1. Giao diện tối giản, sang trọng, hỏi gì đáp nấy — BỎ SẠCH BỘ LỌC
1. **Xóa bỏ hoàn toàn khỏi giao diện Trợ lý AI:**
   - Bỏ toàn bộ thanh/khung bộ lọc rườm rà (`Từ ngày`, `Đến ngày`, `Danh mục`, `Chi nhánh`, `Kênh bán`, `Theo ngày/tuần/tháng`, `So sánh kỳ`, checkbox `Kèm biểu đồ nháp`, `Kèm báo cáo nháp`).
   - Bỏ các tab kỹ thuật trên đầu trang (`Vận hành LLMOps`, `Bộ kiểm định`, `Kho tri thức`, `Quy trình Agent`) và các nút cài đặt lưu trữ rối mắt khỏi màn hình chat!
2. **Bố cục chuẩn mực, tinh tế, chuyên nghiệp:**
   - **Cột trái gọn gàng (`260px`, thu đóng mượt trên mobile):** Nút **`+ Cuộc trò chuyện mới`** nổi bật + Danh sách lịch sử các cuộc trò chuyện gần đây (bấm chọn chuyển mượt, có nút xóa gọn khi hover).
   - **Không gian hội thoại trung tâm thoáng đãng:**
     - Khi mở cuộc trò chuyện mới: Lời chào trang nhã theo tên người dùng & phạm vi quyền (ví dụ với Chủ doanh nghiệp: *"Xin chào Quản trị viên, tôi có thể giúp bạn phân tích doanh thu, đối chiếu 5 cơ sở và gợi ý quyết định kinh doanh nào hôm nay?"*; với Quản lý Phố Xốm: *"Xin chào Quản lý Cơ sở Phố Xốm..."*) kèm **4 thẻ câu hỏi gợi ý thông minh** xoay quanh Ra quyết định, Lãi lỗ chi nhánh, Hàng sắp hết & Dự báo nhu cầu.
     - Tự động hiểu phạm vi từ câu hỏi tiếng Việt tự nhiên (ví dụ người dùng gõ *"Cơ sở Phố Xốm tuần qua lãi lỗ thế nào và cần nhập gấp mặt hàng gì?"* -> Backend tự động dùng `infer_scope_adjustments_from_question` + allowlisted grounding tools `AllowlistedToolExecutor` lấy đúng số liệu của `HN01` trong phạm vi quyền của người hỏi!).

### 10.2. Gửi tin nhắn tức thì (`0ms Optimistic Send`) — KHÔNG BAO GIỜ kẹt xoay xoay ở ô Input
- Ngay khoảnh khắc người dùng bấm nút **Gửi** (hoặc nhấn phím `Enter`, giữ `Shift+Enter` để xuống dòng):
  1. **Xóa trắng nội dung ô `textarea` NGAY LẬP TỨC (`setQuestion("")` ở mili-giây thứ 0)** và trả lại trạng thái ô input sạch đẹp (có nút **Dừng trả lời** gọn nếu muốn hủy giữa chừng, tuyệt đối không giữ đoạn chữ vừa gõ nằm chết cứng trong ô input kèm icon xoay xoay!).
  2. **Đẩy ngay bong bóng tin nhắn của người dùng** lên khung hội thoại và tự động cuộn mượt xuống cuối.
  3. **Hiện ngay bong bóng phản hồi của Trợ lý AI** bên dưới với hiệu ứng nhịp sáng tinh tế (*"Đang tra cứu số liệu..."*) và ngay khi luồng chữ bắt đầu về thì chuyển mượt sang hiển thị chữ chạy trực tiếp!

### 10.3. Kiến trúc Real-time Token Streaming (`SSE text/event-stream`) từ `9router` / Gemini qua FastAPI & Next.js BFF
Hiện tại `postAssistantConversationMessage` đợi toàn bộ LLM sinh xong cả khối JSON mới trả về 1 cục sau nhiều giây. **Bắt buộc nâng cấp sang Streaming thật sự theo thời gian thực:**
1. **Ở tầng Provider (`services/api/app/ai/providers/gemini.py`):**
   - Bổ sung phương thức streaming `stream_insight(...) -> Iterator[str]` (hoặc async generator):
     - Với cổng OpenAI-compatible gateway (`9router` qua `GEMINI_BASE_URL`): gọi `httpx` streaming (`client.stream("POST", f"{self._base_url}/chat/completions", json={..., "stream": True})`), đọc từng dòng `data: {...}` theo chuẩn OpenAI SSE, trích xuất `choices[0].delta.content` và `yield` ngay từng mảnh chữ tiếng Việt ngay khi model sinh ra! Thu thập `usage` ở chunk cuối nếu có.
     - Với Google GenAI SDK trực tiếp (khi không dùng gateway): dùng `client.models.generate_content_stream(...)` và `yield` từng chunk `chunk.text`.
2. **Ở tầng Conversational Service & FastAPI Router (`services/api/app/ai/conversational_service.py` & `router.py`):**
   - Tạo endpoint SSE **`POST /api/v1/ai/conversations/{conversation_id}/messages/stream`** (và hỗ trợ tự tạo conversation mới nếu `conversation_id == "new"` để lần hỏi đầu tiên cũng bắn đi tức thì không phải chờ 2 vòng RTT!):
     - **Bước 1 (Vài trăm ms đầu):** Kiểm chứng quyền + chi nhánh (`UserLocationScope`), lưu tin nhắn câu hỏi của user vào DB, chạy `plan_initial_tool_calls` & `AllowlistedToolExecutor` lấy `<GROUNDED_TOOL_FACTS_JSON>` từ dữ liệu thật; phát ngay SSE event `status` (`{"stage": "analyzing", "conversation_id": "..."}`).
     - **Bước 2 (Streaming chữ trực tiếp):** Dùng system prompt chuyên biệt cho luồng trả lời trực tiếp bằng văn bản Markdown tiếng Việt sạch đẹp, rõ ràng, có cấu trúc gạch đầu dòng/in đậm con số quan trọng (KHÔNG yêu cầu LLM bọc câu trả lời trong JSON `{"answer_text": ...}` ở bước stream cuối để người dùng không bao giờ nhìn thấy ký tự `{ "answer_text":` trên màn hình!). Mỗi khi nhận chunk từ `stream_insight`, phát ngay SSE event `delta` (`{"text": "..."}`) kèm flush tức thì!
     - **Bước 3 (Kiểm chứng & Hoàn tất):** Khi stream xong, chạy bộ kiểm chứng số liệu `verify_grounded_assistant_output` đối chiếu với `EvidenceLedger`, sinh 2–3 câu hỏi gợi ý tiếp nối thông minh từ ngữ cảnh, lưu bản ghi `AiConversationMessage` hoàn chỉnh vào PostgreSQL, và phát SSE event `done` (`{"message": ..., "verification_status": ..., "follow_up_suggestions": [...]}`). Nếu phát hiện con số lệch nguồn nghiêm trọng (`NUMERIC_MISMATCH_BLOCKED`), event `done` cập nhật lại nội dung an toàn đã kiểm chứng.
3. **Ở tầng Next.js BFF (`apps/web/src/app/api/v1/ai/conversations/[conversationId]/messages/stream/route.ts`):**
   - **CỰC KỲ QUAN TRỌNG:** Route catch-all `apps/web/src/app/api/v1/[...path]/route.ts` hiện tại đọc hết body trước khi trả về nên sẽ làm mất hiệu ứng streaming! Phải tạo route BFF streaming chuyên biệt (theo đúng mẫu `apps/web/src/app/api/v1/messages/stream/route.ts`) truyền thẳng `upstreamRes.body` (`ReadableStream`) về trình duyệt với header:
     - `Content-Type: text/event-stream; charset=utf-8`
     - `Cache-Control: no-cache, no-transform`
     - `Connection: keep-alive`
     - `X-Accel-Buffering: no`
   - Ở Frontend `assistant-view.tsx`, đọc stream bằng `fetch` + `response.body.getReader()` + `TextDecoder`, nối từng `delta.text` trực tiếp vào bong bóng tin nhắn đang trả lời, render Markdown tiếng Việt sạch đẹp (in đậm, danh sách, bảng số liệu gọn), cuộn thông minh theo dòng chữ (tự dừng ép cuộn nếu người dùng chủ động kéo lên đọc phía trên).

---

## 11. Màn Hình 9 — Thanh Trừng Khu Quản Trị & Tạo Đầy Đủ Tài Khoản Quản Lý Các Cơ Sở

### 11.1. Thanh trừng & Thiết kế lại toàn bộ khu Quản trị siêu đẹp, chỉ giữ Key Data, xoay quanh Quyết Định & AI
1. **Dọn bỏ triệt để các khối rườm rà, xa rời trọng tâm trong khu Quản trị:**
   - Trong `/organization` (`organization-view.tsx`): **Gỡ bỏ hoàn toàn** các tab `SaaS & Gói cước White-label` (`saas-governance-panel.tsx`), `Multi-tenant phức tạp` (`tenant-governance-panel.tsx`), lịch nghỉ/ánh xạ kênh thủ công rối rắm.
   - Trong `/settings` (`settings-view.tsx`): **Gỡ bỏ** các khung cấu hình `OIDC / SSO doanh nghiệp giả lập` và các bảng chính sách bảo mật kỹ thuật dài dòng; giữ tập trung vào **Hồ sơ & Đổi mật khẩu cá nhân**, **Danh mục Tài khoản & Quản lý cơ sở**, và **Phiên đăng nhập**.
   - Trong `/ops` & `/audit` & `/branch-ops`: Gộp và tinh gọn các màn kỹ thuật rời rạc (`Sức khỏe & Độ trễ`, `Hàng đợi`, `Kiểm định & Tải mẫu load test`, `Phát hành staging`, `Lakehouse`, `Sources`, `Jobs`) thành một trung tâm quản trị vận hành sạch đẹp, chỉ hiển thị **Key Data thực sự có ý nghĩa với Chủ doanh nghiệp & Admin**:
     - **Trạng thái Hệ thống & Đối soát Tồn kho** (API, PostgreSQL, Kho phân tích, Kết quả đối soát tồn kho 0 sai lệch + nút chạy đối soát nhanh).
     - **Trạng thái Trung tâm Hỗ trợ Quyết định & Dự báo AI** (Số quyết định đang mở trên 5 cơ sở, số chính sách đã ban hành & tỷ lệ Quản lý cơ sở đã tiếp nhận, trạng thái mô hình dự báo).
     - **Trạng thái Trợ lý AI** (Kết nối sẵn sàng, số lượt hỏi đáp hỗ trợ ra quyết định, thời gian phản hồi trung bình).
     - **Chốt sổ chi nhánh & Nhật ký các quyết định/thao tác quan trọng**.
2. **Thiết kế lại `/organization` (`Chi nhánh & Cửa hàng`) siêu đẹp dạng Executive Branch Cards:**
   - Đầu trang có 4 thẻ Key KPI toàn mạng lưới: `5 Cơ sở bán lẻ hoạt động + 1 Kho trung tâm`, `Tổng doanh thu toàn mạng lưới`, `Tổng tồn kho toàn chuỗi`, `Số Quản lý cơ sở & Chính sách đang triển khai`.
   - Hiển thị **Lưới Thẻ Chi Nhánh Cao Cấp** cho **Kho trung tâm** và **5 cơ sở Hà Nội** (`HN01 Cơ sở Phố Xốm`, `HN02 Cơ sở Trần Duy Hưng`, `HN03 Cơ sở Huỳnh Thúc Kháng`, `HN04 Cơ sở Cầu Giấy`, `HN05 Cơ sở Minh Khai`):
     - Mỗi thẻ hiện rõ: Tên & Mã cơ sở, Địa chỉ Hà Nội, **Quản lý phụ trách cơ sở** (Avatar + Họ tên + Username + Trạng thái hoạt động), **3 Key Metrics sống của cơ sở** (*Doanh thu kỳ này*, *Tồn kho hiện tại*, *Số việc cần quyết định*), kèm 2 nút thao tác nhanh: **"Xem quyết định cơ sở"** và **"Gửi chính sách / Nhắn tin"**.

### 11.2. Tạo đầy đủ Tài khoản Quản lý cho cả 5 Cơ sở Hà Nội (Idempotent, An Toàn & Dùng Được Ngay)
Xây dựng script chuẩn hóa chạy lặp an toàn `scripts/provision_branch_managers.py` và chạy thực tế trên **cả môi trường Local lẫn máy chủ `server-pc` (`https://retail.ducnamdev.site`)**:
1. **Danh sách 5 tài khoản Quản lý cơ sở bắt buộc khởi tạo & chuẩn hóa quyền:**
   - `ql_phoxom` — **Quản lý Cơ sở Phố Xốm** -> Gán phạm vi `SCOPED` đúng vào **`HN01` (`Cơ sở Phố Xốm`)**
   - `ql_tranduyhung` — **Quản lý Cơ sở Trần Duy Hưng** -> Gán phạm vi `SCOPED` đúng vào **`HN02` (`Cơ sở Trần Duy Hưng`)**
   - `ql_huynhthuckhang` — **Quản lý Cơ sở Huỳnh Thúc Kháng** -> Gán phạm vi `SCOPED` đúng vào **`HN03` (`Cơ sở Huỳnh Thúc Kháng`)**
   - `ql_caugiay` — **Quản lý Cơ sở Cầu Giấy** -> Gán phạm vi `SCOPED` đúng vào **`HN04` (`Cơ sở Cầu Giấy`)**
   - `ql_minhkhai` — **Quản lý Cơ sở Minh Khai** -> Gán phạm vi `SCOPED` đúng vào **`HN05` (`Cơ sở Minh Khai`)**
2. **Cấu hình chuẩn xác cho từng tài khoản:**
   - `role = "branch_manager"`, `is_admin = False`, `is_active = True`, `location_access_mode = "SCOPED"`, `must_change_password = False` (để người dùng đăng nhập trải nghiệm và kiểm thử ngay lập tức không bị kẹt màn bắt đổi mật khẩu, vẫn có thể chủ động đổi mật khẩu bất cứ lúc nào).
   - Mật khẩu đạt chuẩn chính sách bảo mật của Backend (`>= 12` ký tự, có chữ hoa, chữ thường, chữ số, ký tự đặc biệt; băm chuẩn Argon2/PBKDF2 của `app.modules.auth.service`; tuyệt đối không commit mật khẩu plaintext vào file được Git theo dõi — ghi bản lưu cục bộ vào `tmp/branch_manager_credentials.local.md` đã nằm trong `.gitignore` và **trình bày bảng tài khoản + mật khẩu rõ ràng trong báo cáo bàn giao cuối cho người dùng**).
   - **Tự động kết nối vào hệ thống `Trao đổi nội bộ`:** Đảm bảo mỗi `ql_*` đều được thêm làm thành viên hoạt động (`MsgParticipant`) vào:
     1. Nhóm nội bộ của đúng cơ sở đó (`STORE_GROUP`),
     2. Nhóm Ban điều hành chuỗi cùng Admin (`EXEC_GROUP`),
     3. Kênh **`Kế hoạch & Chính sách` (`ANNOUNCEMENT`)** của đúng cơ sở đó và kênh chính sách toàn chuỗi, kèm sẵn ít nhất 1–2 thông báo chính sách mẫu thực tế từ Admin để khi đăng nhập vào tài khoản Quản lý cơ sở thấy ngay luồng thông báo chính sách sống động!

---

## 12. Kỷ Luật Thực Thi Theo Từng Chặng, Kiểm Thử Nghiêm Ngặt & Triển Khai (`Làm Lâu Và Cực Kỹ`)

Thực hiện tuần tự, chắc chắn từng chặng, **làm xong chặng nào dọn sạch code thừa và kiểm thử ngay chặng đó**:

1. **Chặng 1 — Khảo sát, Sao lưu, Mở rộng 54 loại sản phẩm mới bằng Nano Banana & Chuẩn hóa Dữ liệu nền + Tài khoản 5 Quản lý cơ sở:**
   - Sao lưu PostgreSQL cục bộ trước khi thao tác.
   - Thực thi đồng bộ gói mở rộng đa dạng hóa 54 chủng loại sản phẩm mới + 3 danh mục ngành hàng mới + tạo ảnh studio chân thực bằng **Nano Banana** theo đúng đặc tả chi tiết tại `docs/orchestration/prompts/CATALOG-EXPAND-50-NANOBANANA-MASTER.md` (nếu chưa chạy trước đó).
   - Viết và chạy `scripts/provision_branch_managers.py` tạo 5 tài khoản `ql_phoxom`, `ql_tranduyhung`, `ql_huynhthuckhang`, `ql_caugiay`, `ql_minhkhai` + kết nối nhóm chat & kênh Kế hoạch/Chính sách.
   - Chuẩn hóa dữ liệu nhà cung cấp / điều kiện mua hàng / phân bổ kịch bản quyết định trên 5 cơ sở + huấn luyện/đồng bộ dự báo ML cho cả Tổng và 5 cơ sở Hà Nội; chạy `reconcile_inventory.py` xác nhận `ok = true` (`0` vi phạm).
2. **Chặng 2 — Backend APIs: Liên thông Chính sách -> Trao đổi nội bộ, Streaming SSE Trợ lý AI, Read-model Tồn kho Cơ sở/Kho tổng & Xuất Excel cao cấp:**
   - Nâng cấp `policy_actions.py` + `messaging` để mỗi lần Admin áp dụng chính sách là tự động phát thông báo có cấu trúc sang `Kế hoạch & Chính sách` của đúng Quản lý cơ sở kèm SSE realtime và API xác nhận tiếp nhận.
   - Xây dựng endpoint streaming SSE `POST /api/v1/ai/conversations/{conversation_id}/messages/stream` + route BFF streaming không buffer.
   - Bổ sung thông tin tồn Kho tổng song song tồn Cơ sở cho `/products` và hoàn thiện trình xuất `.xlsx` cho **Báo cáo Tổng quan** & **Báo cáo Chi nhánh** căn dòng, căn lề, màu sắc chuẩn mực.
3. **Chặng 3 — Tái thiết Toàn diện Giao diện Frontend (`apps/web`) & Dọn sạch phần thừa:**
   - Cập nhật Sidebar (`Tổng quan` -> `Hỗ trợ quyết định` -> `Trao đổi nội bộ`; gỡ sạch `Chất lượng dữ liệu`).
   - Thiết kế lại tỉ mỉ từng màn hình theo đúng đặc tả:
     1. `/dashboard` (Tổng quan đẹp, doanh thu 5 chi nhánh, vấn đề cần quyết định)
     2. `/decisions` (Đa hướng quyết định, giàu màu sắc, nhìn phát hiểu ngay từng chi nhánh)
     3. `/messages` (Tách rõ 2 tab `Nhắn tin & Trao đổi` và `Kế hoạch & Chính sách` nhận thông báo từ Admin)
     4. `/products` (Tối giản, rõ tồn Cơ sở vs tồn Kho tổng)
     5. `/analytics` (Trực quan, đẹp, phân tích sâu Lãi / Lỗ)
     6. `/reports` (2 trọng tâm Báo cáo Tổng quan & Báo cáo Chi nhánh + tải file Excel đẹp)
     7. `/advisor` (5 tab thông thoáng, Chart-First, Key Data)
     8. `/forecasting` (Dự báo Tổng & Chi nhánh, biểu đồ màu sắc đẹp)
     9. `/assistant` (Không bộ lọc, gửi tin 0ms bay ngay lên chat, chữ AI stream mượt tới đâu hiện tới đấy)
     10. Khu Quản trị `/organization`, `/settings`, `/ops` (Thanh trừng rườm rà, giao diện thẻ chi nhánh & giám sát Quyết định + AI cực đẹp).
4. **Chặng 4 — Kiểm thử Toàn Diện (Unit, Pytest, Build, Excel Audit & Trình Duyệt Thật Đa Vai Trò):**
   - **Backend `pytest`:** Viết và chạy đầy đủ test cho: (a) 5 tài khoản `branch_manager` & cách ly dữ liệu chéo chi nhánh (Quản lý `HN01` không đọc được doanh thu/chính sách riêng của `HN02`, nhưng đọc được số tồn Kho tổng để xin điều chuyển; role không có `finance:view_cost` không lộ giá vốn); (b) Admin áp dụng chính sách tại `/decisions` -> tự động tạo thông báo trong `Kế hoạch & Chính sách` của đúng Quản lý cơ sở -> Quản lý cơ sở bấm xác nhận; (c) Endpoint SSE streaming của Trợ lý AI stream nhiều chunk `delta` thật + kiểm chứng con số `EvidenceLedger`; (d) Xuất tệp `.xlsx` Báo cáo Tổng quan & Báo cáo Chi nhánh mở bằng `openpyxl` kiểm tra đủ các sheet, header màu, định dạng số/tiền/`%`, `col_width`, không có lỗi công thức.
   - **Frontend Static & Build Gates (`apps/web` & `apps/storefront`):** `tsc --noEmit` (`0` lỗi), `eslint` (`0` lỗi), unit tests PASS, `next build` thành công 100%.
   - **Kiểm thử Trực quan trên Trình duyệt Thật (Playwright / Browser Subagent):**
     - Kiểm tra đầy đủ ở cả **Light Mode & Dark Mode**, trên cả **Desktop (`1440×900`) & Mobile (`375×812`)** (`0` lỗi Console, `0` lỗi HTTP `>= 400`, `0px` tràn ngang, `0` chữ `"demo"`/`"mock"`/`"Chất lượng dữ liệu"` trên menu).
     - **Kiểm thử luồng liên thông sống 2 vai trò:**
       1. Đăng nhập **`admin`** -> Mở `Tổng quan` -> Mở `Hỗ trợ quyết định` (ngay dưới Tổng quan) -> Bấm **Áp dụng chính sách** cho `Cơ sở Phố Xốm` -> Mở `Trợ lý AI` gõ câu hỏi kiểm chứng tin nhắn bay lên tức thì `0ms` và chữ AI chạy mượt từng cụm từ -> Mở `Báo cáo & Xuất tệp` tải thử cả Báo cáo Tổng quan `.xlsx` và Báo cáo Chi nhánh `.xlsx`.
       2. Đăng xuất và đăng nhập bằng **`ql_phoxom`** (Quản lý Cơ sở Phố Xốm) -> Xác minh chỉ thấy đúng dữ liệu `Cơ sở Phố Xốm` (và số tồn Kho tổng tại màn Sản phẩm) -> Mở `Trao đổi nội bộ` -> Vào phần **`Kế hoạch & Chính sách`** -> Thấy ngay thông báo chính sách vừa được Admin áp dụng -> Bấm **"Xác nhận đã nhận & Triển khai"**.
5. **Chặng 5 — Triển khai Đồng bộ lên Máy chủ `server-pc` (`https://retail.ducnamdev.site`):**
   - Thực hiện đúng quy trình trong `docs/RETAIL_DOMAIN_SETUP.md`: sao lưu PostgreSQL trên `server-pc` trước khi cập nhật, build & cập nhật image `retail_ai_api` và `retail_ai_web` kèm `compose.performance.override.yml`, chạy migration (nếu có) + chạy `provision_branch_managers.py` + chuẩn hóa dữ liệu cung ứng/dự báo trên máy chủ, đối soát `reconcile_inventory.py` `ok = true`, bảo toàn tuyệt đối `retail_ai_postgres`, `https://shop.ducnamdev.site`, các Cloudflare tunnels, `tp-9router :20128` và dịch vụ khác trên server.
   - Xác minh trực tiếp trên `https://retail.ducnamdev.site` bằng trình duyệt thật cho cả tài khoản `admin` và tài khoản Quản lý cơ sở `ql_phoxom`.

---

## 13. Định Dạng Báo Cáo Bàn Giao Cuối Cùng

Khi hoàn tất toàn bộ 5 chặng, cập nhật `docs/PROJECT_STATUS.md` và báo cáo trung thực, đầy đủ 7 mục:
1. **Tổng kết những thay đổi cốt lõi đã thực hiện** theo từng màn hình (Tổng quan, Hỗ trợ quyết định, Trao đổi nội bộ 2 phần, Sản phẩm & Tồn kho, Phân tích Lãi/Lỗ, Báo cáo & Excel, Cố vấn kinh doanh 5 tab, Dự báo Tổng/Chi nhánh, Trợ lý AI streaming 0ms, Khu Quản trị mới và việc loại bỏ Chất lượng dữ liệu).
2. **Bảng thông tin đăng nhập đầy đủ của 5 Tài khoản Quản lý Cơ sở Hà Nội** (`Username`, `Họ tên hiển thị`, `Cơ sở phụ trách`, `Mật khẩu đăng nhập`, `Phạm vi quyền & kênh thông báo đã kết nối`).
3. **Danh sách chi tiết các file đã tạo mới / chỉnh sửa / dọn xóa**.
4. **Các lệnh kiểm thử & triển khai đã thực thi**.
5. **Kết quả kiểm thử thực tế** (`pytest`, `tsc`, `eslint`, `next build`, kiểm định file `.xlsx`, kết quả trình duyệt thật Light/Dark + Desktop/Mobile + luồng Admin -> Quản lý cơ sở trên cả Local `http://127.0.0.1:3000` và Production `https://retail.ducnamdev.site`).
6. **Những giới hạn / vấn đề còn tồn tại (nếu có)**.
7. **Đề xuất bước tiếp theo**.
