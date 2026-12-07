# Báo Cáo Thẩm Định Chuyên Sâu: Design Tokens, Độ Tương Phản WCAG AA, Bố Cục & Accessibility (`agents/ui_visual_token_audit.md`)

- **Vai trò:** Principal UI, Design Token, Contrast & Accessibility Auditor (`subagent: 1ef28772-fd6e-4be0-9575-ab3dadb133ad`)
- **Run ID:** `QA46_20261128_1548`
- **Phạm vi:** Toàn bộ `apps/web/src/app/**` (`30` UI routes), `apps/web/src/components/**`, `design-tokens.generated.css`, `globals.css`, `next.config.ts`.

---

## 1. Bảng Tóm Tắt Phát Hiện Mã Nguồn Giao Diện

| Mã nội bộ | Mức độ | Ưu tiên thị giác | Tóm tắt phát hiện & Phạm vi |
|---|:---:|:---:|---|
| `TOK-01` | **P1** | **CRITICAL** | **55 vị trí dùng class token Tailwind v4 không tồn tại trong `@theme`** (`bg-surface-muted`, `bg-danger`, `bg-warning`, `text-danger`, `border-danger`, `text-success`) khiến thanh tiến độ hạn ngạch lúc chạm ngưỡng nguy cấp và nhiều banner lỗi/rãnh tiến độ bị render trong suốt trên `/organization`, `/dashboard` (`branch-performance-card.tsx`), `/assistant`. |
| `TOK-02` | **P1** | **HIGH** | **Vi phạm tỷ lệ tương phản WCAG AA** (tính theo Relative Luminance): `text-neutral-400` (`2,52:1`), `text-[#94a3b8]` (`2,56:1`), `placeholder:text-text-muted/70..75` (`3,23–3,55:1`), `text-neutral-500` trên nền `#EDF2F7` (`4,21:1`), đường/cột biểu đồ `#F59E0B` trên nền trắng (`2,15:1` thay vì `chart-accent: #B45309` `5,02:1`), chữ `text-amber-600` (`3,19:1`). |
| `LAY-01` | **P1** | **CRITICAL** | **3 tuyến nghiệp vụ thiếu `layout.tsx` (`AppSectionLayout`):** `/alerts`, `/inventory`, `/knowledge` mất hoàn toàn `AppShell` (Sidebar + Header) và cổng chặn `redirect("/login")` / `must_change_password` phía máy chủ (`origin: V45-0002`). |
| `LAY-02` | **P1** | **HIGH** | **Lưới Dashboard dùng `items-stretch` (`dashboard-view.tsx:4726`) + `flex-1` (`:4905`) + `h-full` trên 12 thẻ widget**, vi phạm `DESIGN.md:233` (`items-start`), kéo giãn các thẻ ngắn tạo khoảng trắng dọc `300–430px`. |
| `INT-01` | **P1** | **HIGH** | **Lỗ hổng A11y trên 22/23 Dialog/Drawer/Modal:** `7` modal liệt phím `Escape` & click nền (`product-form-modal`, `product-detail-drawer`, `product-import-wizard`, `inventory-import-wizard`, Share modals của `decisions`/`scenarios`/`simulation`); `22/23` thiếu bẫy phím `Tab` (Focus Trap); `16/23` không hoàn trả focus (`previousFocusRef`). |
| `INT-02` | **P1** | **HIGH** | **5 bảng dữ liệu Desktop dùng `<tr onClick>` không có hỗ trợ bàn phím (`tabIndex`/`onKeyDown`/nút nội dòng):** `products-view.tsx:698,858`, `inventory-view.tsx:608`, `purchasing-orders-tab.tsx:664`, `purchasing-receipts-returns-tab.tsx:69`. |
| `TOK-03` | **P2** | **HIGH** | **Màu cứng lệch bảng màu `Retail Signal`:** tím `#7C3AED` / chàm `#4F46E5` trên Donut `D08`, `>350` mã hex cũ (`#0f172a`, `#e2e8f0`, `#64748b`, `#1e40af`) trong `products/*`, và mã hex tự do trên Recharts của `anomalies`, `customers`, `forecasting`, `recommender`, `scenarios`, `marketing`, `finance`. |
| `LAY-03` | **P2** | **HIGH** | **Huy hiệu Next.js DevTools (`bottom-left`) đè lên chân Sidebar** (`next.config.ts` thiếu cấu hình ẩn/đổi góc) và khối footer Sidebar cao `180px` bóp nghẹt vùng cuộn `28` mục điều hướng khi màn hình `768px` hoặc zoom `200%`. |
| `LAY-04` | **P2** | **HIGH** | **6 `<thead>` sticky thiếu `z-10`** (`forecast-research-panel.tsx:758,1250,1350`, `forecasting-view.tsx:2339`, `sales-import-wizard.tsx:1219`, `sales-mapping-editor.tsx:265`) và **2 khung chi tiết `lg:sticky` trên `/alerts` (`:1234, 1799`) thiếu `max-h` cuộn dọc**. |
| `LAY-05` | **P2** | **HIGH** | **5 Modal/Popover thiếu `max-h-[90vh] overflow-y-auto`** (`decisions-view.tsx:1916`, `scenarios-view.tsx:2616`, `simulation-optimization-panels.tsx:4093`, `assistant-view.tsx:2137`, `notification-bell-menu.tsx:216` tràn ở zoom `200%`). |
| `TOK-04` | **P2** | **NORMAL** | **18 Recharts `<Tooltip>` và 7 bảng số liệu thiếu `tabular-nums`**; phân hệ `products/*` dùng nhầm `font-mono` (`JetBrains Mono`) cho KPI, giá bán, giá vốn và số lượng tồn (trái `DESIGN.md:226-227`). |
| `TOK-05` | **P2** | **NORMAL** | **23 vị trí dùng cỡ chữ `text-[10px]`** nhỏ hơn ngưỡng `label-sm: 12px` (bao gồm cả `<label>` biểu mẫu trong `replenishment-plan-drawer.tsx:1091,1109`). |
| `INT-03` | **P2** | **NORMAL** | **55 thẻ `<button>` thuần trên 19 file thiếu `cursor-pointer` và/hoặc `focus-visible:ring-2`** (kể cả 4 tab chính của `/products` và `/inventory`). |
| `INT-04` | **P2** | **NORMAL** | **13 chuỗi biểu đồ Recharts bật animation JS mặc định** (`assistant-draft-cards`, `experiment-detail-drawer`, `finance-view`, `product-recommender-view`, `scenarios-view`, `simulation-optimization-panels`), bỏ qua `prefers-reduced-motion: reduce`. |
| `INT-05` | **P2** | **NORMAL** | **70 ô `<input>`/`<select>` chỉ dùng `placeholder` thay cho `<label>` / thiếu `aria-label`** (nặng nhất tại `/settings` OIDC 12 ô, `/products` 13 ô, `/organization` 8 ô, `/decisions` 7 ô, `/sales` 5 ô) và nhiều `<label>` rời thiếu `htmlFor`/`id`. |
| `INT-06` | **P2** | **NORMAL** | **Copy & Nhãn hiển thị:** `0` vi phạm từ cấm `demo`/`giả lập`/`mock`/`synthetic`, nhưng `products-view.tsx:670` ghi `"Nhập dữ liệu thật từ CSV"` (chưa trung tính theo `AGENTS.md` §6.2), `metric-definitions-drawer.tsx:281` lộ chuỗi kỹ thuật `"location_id"`, `ops-view.tsx:531` còn nhãn `"P95 (ms)"`, và `identity-security-panels.tsx:1264-1324` còn `"Client ID"`/`"Redirect URI"`. |
| `TOK-06` | **P3** | **NORMAL** | **8 backdrop modal/drawer chưa đồng nhất token phủ mờ** và 5 thanh tiến độ dùng `transition-all` thay vì chỉ định thuộc tính chuyển tiếp. |

---

## 2. Chi Tiết Vị Trí Tệp & Dòng Mã Nguồn Xác Thực

1. **Class token hỏng (`TOK-01`):**
   - `apps/web/src/components/organization/tenant-governance-panel.tsx:423,426,533,542,551,557,813-821,1068`
   - `apps/web/src/components/organization/organization-view.tsx:470,473,555,556,560,562,605,753,913,964,1161,1246,1266,1301`
   - `apps/web/src/components/organization/saas-governance-panel.tsx:353,443,500,612,716,921,934,987,1000,1014,1025,1061,1132,1138,1146,1154`
   - `apps/web/src/components/dashboard/branch-performance-card.tsx:73,82,156,241,264,277,300,302`
   - `apps/web/src/components/assistant/assistant-agent-workflows-panel.tsx:311,558,723,754,772,789`
2. **Tương phản WCAG AA (`TOK-02`):**
   - `organization-view.tsx:722,946`, `tenant-governance-panel.tsx:1185` (`text-neutral-400` `2,52:1`)
   - `products-view.tsx:519,653,834`, `catalog-tree-and-pricing-panels.tsx:283` (`#94a3b8` `2,56:1`)
   - `login-view.tsx:452,473`, `change-password-view.tsx:260,282,304`, `assistant-overview-card.tsx:402`, `assistant-view.tsx:1928`, `knowledge-view.tsx:634` (`placeholder` `3,23–3,55:1`)
   - `forecast-research-panel.tsx:704`, `marketing-view.tsx:2402` (`#F59E0B` `2,15:1`)
3. **Lưới kéo giãn chiều cao (`LAY-02`):**
   - `apps/web/src/components/dashboard/dashboard-view.tsx:4726,4905` và `h-full` tại `category-breakdown-card.tsx:105`, `dashboard-side-widgets.tsx:140,587,929,1194`, `dashboard-target-variance-cards.tsx:106,122,151,512,528,564`, `source-sync-card.tsx:147`, `inventory-operations-card.tsx:90`, `customer-overview-card.tsx:65`, `marketing-overview-card.tsx:60`, `product-recommendation-overview-card.tsx:57`.
4. **Ma trận 23 Overlay & Bảng thiếu bàn phím (`INT-01`, `INT-02`):**
   - Thiếu `Escape` & backdrop click: `product-form-modal.tsx:146`, `product-detail-drawer.tsx:256`, `product-import-wizard.tsx:178`, `inventory-import-wizard.tsx:180`, `decisions-view.tsx:1911`, `scenarios-view.tsx:2611`, `simulation-optimization-panels.tsx:4088`.
   - Bảng `<tr onClick>` thiếu bàn phím: `products-view.tsx:698,858`, `inventory-view.tsx:608`, `purchasing-orders-tab.tsx:664`, `purchasing-receipts-returns-tab.tsx:69`.
