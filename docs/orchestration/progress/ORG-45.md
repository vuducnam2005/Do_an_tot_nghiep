# Prompt 05 — ORG-45 Progress Log

- **Task ID:** `ORG-45` (Prompt 05/45, Wave B)
- **Started:** `2026-11-24`
- **Completed:** `2026-11-24`
- **Status:** **`READY_FOR_REVIEW`**
- **Owner:** Coding Agent

## M0: Prerequisite & Live Baseline Verification (Completed)
- Verified `METRIC-41` (`READY_FOR_REVIEW`, 219 pytest) and `OVERVIEW-56` (`READY_FOR_REVIEW`, 222 pytest, 51 Web unit) are complete.
- Audited live PostgreSQL operational schema (`alembic_version = 20261123_0006`):
  - `inventory_location_stocks`: `student_retail_v2_1` (`Cửa hàng An Bình`, `Cửa hàng Bình Minh`, `Kho trung tâm`) & `default_retail`.
  - `sales_orders`: `student_retail_v2_1` (`41.136` orders, generic `channel` `'Tại cửa hàng'`, `'Trực tuyến'`, `'Giao hàng'`, no `store_id`), `default_retail` (`1.800` orders).

## M1–M2: Organization Models, Migration 0007 & Access Control (Completed)
- Added `20261124_0007_create_org_locations_calendar_memberships.py`:
  - `organization_profiles`, `org_locations` (including protected `is_system_unknown` bucket), `org_channel_location_mappings`, `org_business_calendar_days`, `user_location_memberships`, `user_org_preferences`, and `auth_users.location_access_mode` (`ALL_LOCATIONS` for `admin`, default `SCOPED` for non-admin).
  - Conservative backfill: never equates `source_namespace` with tenant or `'Tại cửa hàng'` with a physical store.
- Implemented `services/api/app/modules/organization/{models,schemas,access,service,router}.py` with 15 API endpoints under `/api/v1/org/*` and `pg_advisory_xact_lock` on `ensure_org_baseline_for_namespace` (preventing concurrent bootstrap `503` race).

## M3: Cross-Module Location Scope Enforcement & Parity (Completed)
- Enforced `UserLocationScope` across `metrics`, `analytics`, `reports`, `products` / `inventory` (read + adjust + CSV import preview/commit), and `ai` (`reports`/`analytics`/`decisions`), rejecting unpermitted/cross-location/zero-membership scoped calls with `403 LOCATION_ACCESS_DENIED`.
- Added reconciled `compute_branch_performance` (`D09`: honest `NOT_APPLICABLE` + `0.0%` coverage when channels are unmapped, and `APPLICABLE` with `mapped_revenue + unmapped_revenue == total_revenue` when verified mappings exist).

## M4–M5: Frontend `/organization`, BFF PUT/DELETE Support & Dashboard `D09` (Completed)
- Fixed BFF Route Handler `apps/web/src/app/api/v1/[...path]/route.ts` to export `PUT`/`DELETE` and support `204 No Content`.
- Updated `bff.ts`, `redirect.ts`, `nav-items.ts`, `client.ts`, `types/auth.ts`, `types/metrics.ts`, `types/organization.ts`.
- Built `/organization` (`organization-view.tsx`) with tabs for `Đơn vị & Kho hàng`, `Hồ sơ & Lịch kinh doanh`, and `Ánh xạ kênh & Phân quyền`.
- Built `BranchPerformanceCard` (`D09`) and integrated saved unit preference + `location_id` filter bar + URL sync into `/dashboard`.

## M6: Full Verification & Clean Handover (Completed)
- Applied migration `20261124_0007` cleanly to canonical `retail_decision_ai` (1 `admin`, `42.936` sales orders, `240` products, Gold/model checksums preserved).
- Full gate `.\scripts\check.ps1 -EnvFile .env.auth.local`: **224 pytest (`87.58s`, 0 failed, 0 skipped)**, **51 Web unit**, **ESLint 0**, **TypeScript 0**, **`next build` 19/19 routes**.
- Isolated Playwright QA (`run_org_45_qa.py`, `:18058`/`:13058`): verified `1920/1440/1280/768/375/640(200%)`, `D09` `NOT_APPLICABLE` vs `APPLICABLE` reconciliation, saved preference persistence, `SCOPED` cross-location filtering, `0`-membership `403 LOCATION_ACCESS_DENIED`, zero overflow, zero banned copy, zero `5xx`/`consoleErrors`/`pageErrors`.
