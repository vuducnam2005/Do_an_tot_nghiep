# V5-P2 — Sản Phẩm Giá Gốc · Giá Bán · Lợi Nhuận Phân Chia Rõ Ràng

> **LỆNH THỰC THI CHO ANTIGRAVITY:** Trực tiếp triển khai trọn gói **Giai đoạn 2** của [MASTER_PLAN_MULTI_BRANCH_PROFIT_AI_V5.md](../../MASTER_PLAN_MULTI_BRANCH_PROFIT_AI_V5.md): xây dựng tầng tính toán lợi nhuận sản phẩm thống nhất (`Giá gốc → Giá bán → Lãi gộp/SP → Biên lợi nhuận % → Nhóm biên lãi`), phân tách quyền xem giá gốc (`finance:view_cost`), và nâng cấp toàn diện màn hình `/products` (bảng tách cột rõ ràng, bộ lọc nhóm biên lãi, form thêm/sửa có hộp tính lãi live + cảnh báo bán dưới giá gốc, ngăn kéo chi tiết cấu trúc giá).

---

## 1. Mục tiêu & Ngữ cảnh

- **Workspace:** `D:\luufilecode\DoAnTotNghiep`.
- **Đầu vào bắt buộc:** Đọc `docs/orchestration/handovers/V5-P1.md` (xác nhận `V5-P1` đã `PASS` và `alembic_version >= 20261214_0045`).
- **Thành quả cuối GĐ 2:**
  1. Single Source of Truth `services/api/app/modules/products/profitability.py` dùng `Decimal` chuẩn VND (không sai số float, không biến `NULL` thành `0`).
  2. API `/api/v1/products/*` mở rộng đầy đủ trường lợi nhuận, bộ lọc `margin_band`, `location_id`, sắp xếp theo biên lãi/lợi nhuận, và tước sạch dữ liệu giá gốc/lợi nhuận ở tầng serializer Backend khi user không có quyền `finance:view_cost`.
  3. Màn hình `/products` hiển thị tách bạch, dễ đọc **Giá gốc | Giá bán | Lãi gộp/SP | Biên lãi % | Lợi nhuận gộp kỳ**, có tính nhẩm lãi live và cảnh báo bán lỗ trong modal tạo/sửa sản phẩm.

---

## 2. Ràng buộc bất biến

1. Đọc `AGENTS.md` và `DESIGN.md` (`Retail Signal`). **TUYỆT ĐỐI KHÔNG tắt/restart `9router :20128`.**
2. Không gán `cost_price = NULL` thành `0`; nếu thiếu giá gốc hoặc giá bán, trả `unit_profit = None`, `gross_margin_pct = None`, `margin_band = "MISSING_COST"`.
3. Không gọi lợi nhuận gộp là lợi nhuận ròng; hiển thị rõ nhãn tiếng Việt nghiệp vụ thuần (không có từ “demo/giả lập/mock/SKU jargon thừa”).
4. Đủ 3 trạng thái Loading / Empty / Error; responsive `0px` tràn ngang trên desktop, tablet, mobile (`375px`) và zoom `200%`; tương thích ngược Mobile `/api/v1/products`.

---

## 3. Tài liệu & Mã nguồn cần đọc trước khi sửa

- `AGENTS.md`, `DESIGN.md`, `docs/orchestration/MASTER_PLAN_MULTI_BRANCH_PROFIT_AI_V5.md` (GĐ 2), `docs/orchestration/handovers/V5-P1.md`.
- `services/api/app/modules/auth/schemas.py` (`ROLE_PERMISSIONS`)
- `services/api/app/modules/products/{models.py, schemas.py, service.py, router.py, repository.py}`
- `apps/web/src/components/products/{products-view.tsx, product-form-modal.tsx, product-detail-drawer.tsx, product-helpers.ts}`
- `apps/web/src/types/products.ts`, `apps/web/src/lib/api/client.ts`

Áp dụng skills: `retail-api-development`, `retail-frontend-design`, `vercel-react-best-practices`, `retail-quality-assurance`, `ponytail`.

---

## 4. Đặc tả Triển khai Chi tiết

### Bước 4.1 — Tầng Tính Lợi Nhuận Sản Phẩm Dùng Chung (Backend)
1. Tạo `services/api/app/modules/products/profitability.py`:
   - Hàm `compute_product_profitability(selling_price: Decimal | None, cost_price: Decimal | None) -> ProductProfitability`:
     - `unit_profit = selling_price - cost_price` (khi cả hai không `None`, ngược lại `None`).
     - `gross_margin_pct = ((selling_price - cost_price) / selling_price * 100).quantize(Decimal("0.01"), ROUND_HALF_UP)` (khi `selling_price > 0`, ngược lại `None`).
     - `markup_pct = ((selling_price - cost_price) / cost_price * 100).quantize(Decimal("0.01"), ROUND_HALF_UP)` (khi `cost_price > 0`, ngược lại `None`).
     - `margin_band`:
       - `"MISSING_COST"` nếu thiếu `selling_price` hoặc `cost_price`.
       - `"LOSS"` nếu `unit_profit < 0`.
       - `"LOW_MARGIN"` nếu `0 <= gross_margin_pct < 15`.
       - `"HEALTHY_MARGIN"` nếu `15 <= gross_margin_pct < 30`.
       - `"HIGH_MARGIN"` nếu `gross_margin_pct >= 30`.
2. Thêm quyền `"finance:view_cost"` vào `ROLE_PERMISSIONS` trong `services/api/app/modules/auth/schemas.py` (cấp cho `admin`, `manager`, `analyst`; không cấp cho `viewer` — chuẩn bị sẵn để GĐ 3 áp vào `branch_manager` có và `branch_staff` không có!).

### Bước 4.2 — Nâng cấp API `/api/v1/products/*`
1. `products/schemas.py`:
   - Thêm `MarginBandFilter = Literal["ALL", "LOSS", "LOW_MARGIN", "HEALTHY_MARGIN", "HIGH_MARGIN", "MISSING_COST"]`.
   - Mở rộng `ProductSortOption` thêm: `"margin_desc"`, `"margin_asc"`, `"unit_profit_desc"`, `"period_profit_desc"`.
   - Mở rộng `AttentionReason` thêm: `"SELLING_BELOW_COST"`, `"LOW_MARGIN_ALERT"`.
   - Mở rộng `ProductSummaryItem` & `ProductDetailResponse` thêm: `unit_profit`, `gross_margin_pct`, `markup_pct`, `margin_band`, `period_cogs`, `period_gross_profit`, `cost_basis_source`, `cost_visibility: Literal["VISIBLE", "RESTRICTED"]`.
   - Mở rộng `CatalogSummaryMetrics` thêm: `products_with_full_pricing_count`, `average_gross_margin_pct`, `loss_making_products_count`, `low_margin_products_count`, `high_margin_products_count`, `total_inventory_cost_value`, `total_inventory_retail_value`, `potential_inventory_gross_profit`, `cost_visibility`.
2. `products/service.py` & `products/router.py`:
   - Hỗ trợ query params `margin_band` và `location_id` (kiểm tra phạm vi qua `resolve_user_location_scope` + `assert_location_id_permitted`, lọc doanh thu/lợi nhuận/tồn kho theo đúng chi nhánh).
   - Khi `"finance:view_cost" not in current_user.permissions`: tước sạch `cost_price`, `unit_profit`, `gross_margin_pct`, `markup_pct`, `period_cogs`, `period_gross_profit`, `total_inventory_cost_value`, `potential_inventory_gross_profit` về `None` và gán `cost_visibility = "RESTRICTED"`; đồng thời bỏ qua/chặn sắp xếp hoặc lọc theo `margin_band` nếu không có quyền xem giá vốn (tránh side-channel suy ngược giá gốc!).
   - Cập nhật xuất CSV danh mục (`/api/v1/products/export.csv`) bổ sung cột `Giá gốc`, `Lãi gộp/SP`, `Biên lãi (%)` (chỉ xuất các cột này khi user có `finance:view_cost`).

### Bước 4.3 — Nâng cấp Giao diện `/products` (Next.js + Tailwind + Retail Signal)
1. **Dải 4 thẻ KPI đầu trang (`products-view.tsx`):**
   - Thẻ 1: `Tổng sản phẩm & Tồn khả dụng`.
   - Thẻ 2 *(ẩn khi `cost_visibility === "RESTRICTED"`)*: `Tổng giá trị tồn theo Giá gốc`.
   - Thẻ 3: `Tổng giá trị tồn theo Giá bán` (kèm tiềm năng lãi gộp khi có quyền xem giá gốc).
   - Thẻ 4 *(ẩn chi tiết giá gốc khi restricted)*: `Biên lợi nhuận gộp TB & Cảnh báo` — hiển thị chip bấm nhanh `Bán lỗ (N)` & `Biên mỏng <15% (N)`.
2. **Thanh lọc mới:** Thêm bộ lọc `Nhóm biên lợi nhuận` (`Tất cả`, `Biên cao >= 30%`, `Ổn định 15–30%`, `Biên mỏng < 15%`, `Bán dưới giá gốc`, `Thiếu giá gốc`), bộ chọn `Chi nhánh` (nếu có quyền nhiều chi nhánh), và tùy chọn sắp xếp `Biên lãi cao → thấp`, `Biên lãi thấp → cao`, `Lãi gộp kỳ cao nhất`.
3. **Bảng Sản phẩm phân cụm cột siêu rõ ràng:**
   - Desktop: Nhóm cột `Sản phẩm & Danh mục` | Cụm tô nền tinh tế **`Giá gốc`** · **`Giá bán`** · **`Lãi gộp/SP`** · **`Biên lãi %`** (pill màu chuẩn tương phản WCAG AA) | Cụm `Tồn kho` · `Doanh thu kỳ` · `Lợi nhuận gộp kỳ`.
   - Mobile (`375px`): Card gọn tách 2 hàng rõ `Giá gốc` ↔ `Giá bán` và nổi bật `Lãi gộp + Biên %`.
4. **Form Thêm/Sửa Sản phẩm (`product-form-modal.tsx`):**
   - Bố trí 2 ô `Giá gốc (VND)` và `Giá bán (VND)` song song cùng hàng.
   - Thêm **Hộp Tính Nhẩm Lợi Nhuận Trực Tiếp (Live Margin Preview)** bên dưới tự động tính `Lãi gộp/SP`, `Biên lợi nhuận gộp (%)`, `Tỷ lệ lãi trên giá gốc (%)` ngay khi nhập liệu.
   - Nếu `selling_price < cost_price`: hiển thị cảnh báo đỏ rõ ràng + yêu cầu tích xác nhận *"Tôi xác nhận đặt giá bán thấp hơn giá gốc"* mới cho bấm Lưu.
5. **Ngăn kéo Chi tiết Sản phẩm (`product-detail-drawer.tsx`):**
   - Thêm khối **Cấu trúc Giá & Biên Lợi Nhuận** với thanh tỷ trọng trực quan (`% Giá gốc` màu slate vs `% Lãi gộp` màu teal `#0F766E`, hoặc đỏ khi lỗ), đối chiếu `Giá gốc danh mục` với `Giá vốn bình quân thực tế (WAC)` từ sổ kho (nếu có).

---

## 5. Cổng Kiểm Chứng Bắt Buộc (Gate 2)

1. Viết và chạy `services/api/tests/test_product_profitability_v5.py`:
   - Test `Decimal` chính xác cho mọi trường hợp (`LOSS`, `LOW_MARGIN`, `HEALTHY_MARGIN`, `HIGH_MARGIN`, `MISSING_COST`, `selling_price == 0`, `cost_price == 0`).
   - Test lọc `margin_band`, sắp xếp `margin_desc`/`margin_asc`, lọc `location_id`.
   - Test **bảo mật ẩn giá gốc**: gọi `/api/v1/products`, `/api/v1/products/{id}`, `/api/v1/products/export.csv` bằng user không có `finance:view_cost` -> 0 giá trị `cost_price`/`unit_profit`/`gross_margin_pct` bị lộ và không dò được qua filter `margin_band`.
2. Chạy toàn bộ Backend `pytest` (`0` fail, `0` skip).
3. Viết/cập nhật Web unit tests `apps/web/tests/unit/product-helpers.test.mjs` và chạy:
   - `npm.cmd run test:unit`
   - `npm.cmd run lint`
   - `npm.cmd run typecheck`
   - `npm.cmd run build`
4. Kiểm tra trực quan `/products` trên trình duyệt (`1440px` và `375px`, `0px` tràn ngang, 0 lỗi console/network) và xác minh `9router :20128` còn sống nguyên trạng.
5. Ghi handover tại `docs/orchestration/handovers/V5-P2.md`.

---

## 6. Định dạng Báo cáo Kết thúc

Báo cáo đủ 6 mục chuẩn `AGENTS.md` §10 và nêu rõ tổng số sản phẩm theo từng nhóm biên lợi nhuận trên dữ liệu hiện hành.
