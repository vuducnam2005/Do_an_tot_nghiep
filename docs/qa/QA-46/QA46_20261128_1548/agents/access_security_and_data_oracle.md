# Access/Security & Data/Metric Oracle Report (`QA46_20261128_1548`)

## 1. Independent Data & Metric Reconciliation (`student_retail_v2_1`, Snapshot `#27` `snap_ace19adddebb442dca41`)
| Metric / Invariant | Independent SQL / DuckDB Oracle | Live UI Observed (`/dashboard`, `/finance`, `/assistant`, `/lakehouse`) | Verdict |
|---|---:|---:|---|
| Total Gross Revenue (`730d`, `24/11/2024–23/11/2026`) | `4.618.756.400 ₫` | `4.618.756.400 ₫` (`/dashboard` D04, `/sales`, `/finance`, `/assistant` `[C1]`) | **PASS (100% Match)** |
| Distinct Order Count (`COUNT(DISTINCT order_id)`) | `41.136` | `41.136` (`/dashboard` D04, `/lakehouse`, `/assistant` `[C2]`) | **PASS (100% Match)** |
| Total Units Sold (`SUM(quantity)`) | `181.756` | `181.756` (`/dashboard` D04, `/assistant` `[C3]`) | **PASS (100% Match)** |
| Average Order Value (`ROUND(rev / distinct_orders)`) | `112.280 ₫` | `112.280 ₫` (`/dashboard` D04, `/assistant` `[C4]`) | **PASS (100% Match)** |
| Active Catalog SKUs / Stock Balances | `120` SKUs / `4.039` units (`0` in-transit) | `120` SKUs / `4.039` units (`/products`, `/inventory`, `/decisions`), **EXCEPT** `DashboardSnapshotModal` shows `Khả dụng: 0` (`QA46-0008`) | **FAIL on Snapshot Modal** |
| Verified Landed Cost Coverage | `0,0%` (`0 / 126.465` lines) | `0,0%` · `Chưa xác định giá vốn` (`/finance`, `/marketing` — zero fabricated `0 ₫` COGS) | **PASS** |
| Champion H7 Forecast (`suite_20261125_015345_081834_325dda`) | `45.388.931 ₫`, WAPE `14,31%` | `45.388.931 ₫`, `14,3%` / `14,31%` (`/dashboard` D05/D12, `/forecasting`) | **PASS** |
| Hierarchy WLS Reconciliation Discrepancy | `0 ₫` post-reconciliation (`132` nodes, non-negative) | `513.036 ₫ → 0 ₫`, `100%` non-negative (`/forecasting` Tab 2) | **PASS** |
| Central Audit SHA-256 Chain | Intact append-only trigger `prevent_central_audit_mutation()` | `chain_verified: true` across all `15` events (`/audit` Tab 1) | **PASS** |

## 2. Security, RBAC & Tenant Isolation Findings
1. **CSV Formula Injection Bypass (`QA46-0002`, `P1`, `SECURITY`):** Uploading `qa46_bad_sales.csv` proved `.csv` cells prefixed with `=CMD|' /C calc'!A0` bypass `"formula_policy": "REJECT"` in `POST /api/v1/sales/imports/preview` (`Dòng hợp lệ: 1`). Combined with `V45-0018` (`+`, `-`, `@` prefixes), spreadsheet injection must be enforced across both `.csv` and `.xlsx`.
2. **Unauthenticated Route Guard Leaks (`QA46-0004`, `P1`, `SECURITY`/`UX`):** Missing `layout.tsx` on `/alerts`, `/inventory`, `/knowledge` causes unauthenticated requests to mount client views directly (`8x 401` on `/inventory`, false RBAC message on `/alerts`).
3. **RBAC Role Switch & Back-Cache Verification (`PASS` with 1 UI Role-Label Defect):**
   - Logout revokes session immediately; Browser `Back` from `/login` renders zero cached admin data.
   - `qa46_viewer` Sidebar prunes from `28` to `16` links; direct navigation to `/audit` & `/ops` renders lock cards with zero data leakage; `/products` enforces `"Chế độ chỉ xem"`.
   - `qa46_manager` properly hides `/settings` admin tabs (`Quản lý thành viên`, `Liên kết & Bảo mật`) and `/ops` mutation buttons, **but** `/organization` Tab 4 (`Quản trị tổ chức & Cô lập`) labels `qa46_manager` as `"Quản trị viên tổ chức"` and leaves tenant admin buttons visible in the client (`QA46-0011`).
4. **Inherited Server-Side Security Findings Verified in Source/Runtime (`QA46-0010..0015`, `0029`, `0031`):** `PATCH /api/v1/tenant/admin/tenants/{id}` plan escalation bypass (`V45-0005`), cross-tenant `shareable_users` leak (`V45-0006`), `SCOPED` multi-branch leak in AI monitoring tool (`V45-0008`), legacy `/api/v1/ai/insights` bypassing `EvidenceLedger`/quotas (`V45-0009`), historical agent citation ACL re-check (`V45-0014`), and `require_mfa_for_roles` API enforcement (`V45-0016`).
