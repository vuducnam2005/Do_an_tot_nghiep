# Chart, Hover & Motion Specialist Review (`QA46_20261128_1548`)

## 1. Live Chart & Tooltip Verification Summary
- **Dashboard `D06` (`RevenueTrendChart`):** Hovered 5 distinct dates (`first`, `peak`, `trough`, `mid`, `cutoff`) across `Doanh thu`, `Số đơn hàng`, `Sản lượng` and `Ngày`/`Tuần`/`Tháng` grains. Numbers match DuckDB Gold Snapshot `#27` (`4.618.756.400 ₫`, `41.136` đơn, `181.756` đơn vị). Actual vs comparison vs forecast line styles are visually distinct.
- **Dashboard `D08` (`CategoryBreakdownDonut`):** Category shares sum to `100,0%`; clicking slice cross-filters dashboard, **but**:
  1. Center SVG text (`"Tổng kỳ 4,6 tỷ"`) bleeds on top of the white hover tooltip (`QA46-0018`, `evidence/w1b_dashboard_d08_donut_tooltip_zindex_overlap.png`).
  2. Ignores `locationId` filter (`QA46-0008` / `V45-0012`).
- **Dashboard `D12` (`ForecastSummaryCard`):** `7N` sparkline renders `45.388.931 ₫` (`WAPE 14,31%`, never mislabeled as `85,69%` accuracy), **but** clicking `14N` / `30N` aborts (`net::ERR_ABORTED`) and stays stuck on `7N` (`QA46-0003`).
- **`/finance` (`Profitability & Cost Coverage`):** Hovered 4 points (`28/10`, `07/11`, `17/11`, `21/11`); VND tooltips stay inside `701x260` bounds without clipping and **honestly omit null gross-profit series** rather than plotting fake `0 ₫` profit.
- **`/forecasting` (Tabs 1 & 2):**
  1. Tab 1 (`Dự báo & đối chứng`): 4-point hover across actual + forecast + `80%` split-conformal band (`4.541.431 ₫ – 8.547.258 ₫` on `26/11/2026`). **Tooltip formatting defect:** missing space after colon (`Doanh thu thực tế:6.608.300 ₫`, `QA46-0018`).
  2. Tab 2 (`Đối chiếu đa cấp & thực nghiệm`): Uses `#F59E0B` amber series on `#FFFFFF`/`#F8FAFC` (`2.15:1` contrast < `3.0:1` WCAG AA non-text minimum; should use `--color-chart-accent: #B45309` at `5.02:1`, `QA46-0006`).
- **`/scenarios` (Tabs 1 & 2):**
  1. Tab 1 Compare & Sensitivity curves: clean VND tooltips (`4.364.724.798 ₫`, `4.849.694.220 ₫`).
  2. Tab 2 Monte Carlo Distribution Histogram: x-axis bin header in tooltip omits `₫` (`58.113.771 → Số lượt : 15 kịch bản`, `QA46-0018`).
- **`/product-recommendations` (Tab 4 Temporal Split Eval):** 3-point hover on `1033x262` bar chart renders clean Vietnamese `%` tooltips without clipping.
- **Keyboard / Screen-Reader Chart Fallback:** Charts rely on mouse hover for point-level values where adjacent summary tables are collapsed; 13 Recharts `<Line>`/`<Bar>`/`<Area>`/`<Pie>` series omit `isAnimationActive={false}` (`QA46-0027`), replaying entry sweeps on filter toggles even under `prefers-reduced-motion: reduce`.

## 2. Hover, Focus, Transition & Skeleton Motion Findings
- **StrictMode Skeleton Stalls (`QA46-0003`):** `/analytics` permanently stuck on `<AnalyticsSkeleton />`; `/dashboard` and `/sources` desktop require manual refresh/tab toggle after initial mount abort.
- **Misleading Pre-Load Flash (`QA46-0022`):** `/jobs` flashes `"Chưa xuất bản"` / `"Chưa có bản dự báo"` for `~1.73s` before API resolves (`evidence/w5b_jobs_desktop_initial_flash_bug.png`).
- **Sidebar Resize Transition (`QA46-0027`):** `AppShell` `transition-all` shifts `<main>` horizontally for `~150ms` during viewport breakpoint crossing before settling at `x=0`.
- **Inactive Tab Affordance Loss (`QA46-0005`):** Missing `bg-surface-muted` token removes resting background fill from inactive tab pills on `/organization`, making interactive tabs look like plain static labels until hovered.
