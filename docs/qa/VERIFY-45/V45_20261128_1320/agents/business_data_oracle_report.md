# VERIFY-45 — Business, Math, Data & Frontend Oracle QA Report (Prompts 03, 06, 07, 12, 13, 24, 25, 26, 27, 28, 29, 30, 31, 32, 33, 34, 36)

> **Scope & Mode:** Read-only code & contract audit across `docs/orchestration/prompts/v4/`, `services/api/app/`, `services/api/tests/`, and `apps/web/src/`. Zero files modified; zero `.env*` secrets read or printed.

---

## Section A — Per-Prompt Implementation & Invariant Audit (17 Prompts)

### Summary Matrix

| # | Prompt | Backend Module(s) | Status | Key Invariants Verified | Notable Gaps / Findings |
|---|---|---|---|---|---|
| 03 | `METRIC-41` | `app/modules/metrics/` | **IMPLEMENTED (Minor Gaps)** | Versioned registry (`2026.11-v1`), 4 core metrics, zero-denom AOV -> `null` + `ZERO_DENOMINATOR`, calendar-aligned `previous_period` & leap-safe `same_period_last_year`, DuckDB SQL aggregation | No request-level `snapshot_id` pin on `MetricQueryRequest`; missing `TRIM()` on `channel`; `ZERO_CURRENT` checked before `PARTIAL_COVERAGE` (`F-17`); customer returns not netted in Gold (`F-10`) |
| 06 | `PRODUCT-57` | `app/modules/products/` | **IMPLEMENTED (Gaps)** | Category cycle detection (`with_for_update` ancestor walk), variants, units, effective-dated price lists (`LOCATION > CHANNEL > GLOBAL`), historical `SalesOrderItem` immutability on catalog/price edits | `GET /products`, `/products/export.csv`, `/inventory/{id}/history` bypass `ORG-45` branch scope (`F-02`); cross-list date overlap not blocked & `'/'` regex mismatch (`F-16`) |
| 07 | `IMPORT-43` | `app/modules/sales/` (`xlsx_parser`, `parser`, `profiles`, `ai_mapping`, `service`, `worker`) | **IMPLEMENTED (Gaps)** | Pure-Python OOXML `.xlsx` zip/XML bomb caps, sheet inspection, saved mapping profiles, whole-order atomicity, `DUPLICATE_SKIP` vs `CONFLICT_REJECT`, historical import never deducts stock | `GET /sales/imports*` bypass `ORG-45` branch scope (`F-02`); CSV lacks `=,+,-,@` formula-injection rejection & XLSX only checks `=` (`F-13`) |
| 12 | `ANALYTICS-32` | `app/modules/analytics/` (`deep_*`, `router.py`) | **IMPLEMENTED (Gaps)** | Pareto cumulative share, ABC (`<=80/95/100%`) + XYZ (`CV`), exact midpoint price-volume-mix bridge (`price + vol + mix == delta` for common SKUs), targets & saved views | `/dashboard/summary` & `/dashboard/revenue-trend` bypass branch scope (`F-02`); category drill-down to `/sales?q=` fails & multi-channel store drill-down drops extra channels (`F-14`) |
| 13 | `REPORT-46` | `app/modules/analytics/` (`reports_*`, `xlsx_writer.py`) | **IMPLEMENTED** | Native OOXML `.xlsx` numeric cells + CSV formula-injection escaping (`'=,+,-,@` prefixed with `'`), `Decimal` precision, `X-Report-Snapshot-Token` (`409 REPORT_SNAPSHOT_CHANGED`), `EMAIL_DELIVERY_DISABLED` fail-closed | Sales reports read Gold Parquet gross of customer returns (`F-10`) |
| 24 | `SCENARIO-37` | `app/modules/scenarios/` | **IMPLEMENTED (Gaps)** | `Decimal` math, `DETERMINISTIC_WHAT_IF` + `is_causal=False` + `is_forecast=False`, versioned saves, RBAC/ACL sharing, stale-snapshot detection, on-demand AI explain | `price_sensitivity_series` ignores `USER_DECLARED_RATIO` (`F-12`); retains stale capability locks claiming stock/COGS/purchasing/marketing are unimplemented (`F-12`) |
| 25 | `DECISION-50` | `app/modules/recommendations/` (`decision_*`) | **IMPLEMENTED (Bug)** | Proposal lifecycle (`DRAFT -> PENDING_APPROVAL -> APPROVED/REJECTED`), `expected_version`, `DECISION_STALE_SNAPSHOT` guard, `idempotency_key`, non-causal outcome comparison | `_build_evidence_and_rank_for_version` ignores `window_days` (`7\|14\|30`) and loads **all-time** baseline revenue/orders/units (`F-05`); stale capability locks block replenishment/promo execution (`F-12`) |
| 26 | `STOCK-28` | `app/modules/inventory/` | **IMPLEMENTED (Critical Cost/Accounting Gaps)** | Physical unit conservation (`opening + receipts + returns + adjustments + transfers - sales == ending`), `SELECT ... FOR UPDATE` in deterministic `(location_id, product_id)` order, opening cutover cost kept `NULL` | Transfers, stocktakes, and adjustment/write-off docs **never update `verified_costed_quantity` / `verified_cost_pool_amount`** (`F-01`); contradictory `total_owned_units` / `in_transit` formulas across endpoints + UI card (`F-11`) |
| 27 | `PURCHASE-29` | `app/modules/purchasing/` | **IMPLEMENTED** | Supplier terms (`pack_size`, `MOQ`, `order_multiple`), `approve_purchase_order` does **not** touch `on_hand` (only `post_goods_receipt` increases stock), weighted-average cost snapshot on receipt & vendor return | Interacts with `F-01` once received warehouse stock is transferred to stores or written off |
| 28 | `SALES-30` | `app/modules/sales/` (`operational_*`, `worker.py`) | **IMPLEMENTED (Gaps)** | `DRAFT` does not deduct stock; `confirm_operational_sale` locks `StockBalance` (`FOR UPDATE`), deducts stock atomically, snapshots weighted-avg unit cost (`NULL` when unverified, never `0`); CSV imports never deduct stock | Transfer-supplied stores get `UNVERIFIED_OPENING_ONLY` (`cogs=None`) due to `F-01`; POS campaign hook skips target/segment/cap checks (`F-07`); customer returns never update `SalesOrder`/Gold (`F-10`) |
| 29 | `FINANCE-31` | `app/modules/finance/` | **IMPLEMENTED (Critical Valuation Bug)** | Partial/full customer returns (`RESTOCKABLE` restores stock + cost pool; `DAMAGED` writes off without inflating sellable stock), missing cost kept `NULL` (never `0`), profitability separates verified vs unverified revenue | `get_inventory_valuation_coverage` overstates inventory asset value after transfers/write-offs (`F-01`); posted returns never reconcile back to `SalesOrder` / Gold analytics (`F-10`) |
| 30 | `REPLENISH-34` | `app/modules/replenishment/` | **IMPLEMENTED (Bug)** | Strictly `UNITS`-only demand (`target_metric="quantity"`, never VND), transfer-before-buy logic, MOQ/pack/budget constraints, `NO_AUTO_ORDER` (creates `DRAFT` POs/transfers only after approval) | `adjust_replenishment_plan` checks donor surplus per-line instead of summing across stores sharing `(donor, product)` & leaves `budget_deferred_lines_count` stale (`F-06`); reads Silver sales unadjusted for returns (`F-10`) |
| 31 | `CUSTOMER-38` | `app/modules/customers/` | **IMPLEMENTED (Privacy/ABAC Gaps)** | 3NF PII separation (`customer_profiles` vs `customer_pii_identities`), zero PII in `app/ai/tools.py`, anonymous orders excluded from RFM/repeat denominators, irreversible anonymization | `mask_pii_by_default=False` exposes bulk plaintext PII without ABAC `SENSITIVE_PII` check or `PII_REVEALED` audit log while UI badge claims `"Đang che giấu bảo vệ"`; `address_region_display` leaked on `reveal_pii=False` (`F-09`) |
| 32 | `MARKETING-62` | `app/modules/marketing/` | **IMPLEMENTED (Bugs)** | `VND_INTEGER_HALF_UP` rounding, hard non-negative line/order floor (`0 <= disc <= gross`), `NO_AUTO_CUSTOMER_DELIVERY` (`409` + audit event), observational before-during-after (`is_causal_uplift=False`) | POS redemption hook skips product/category targets, customer segment & `max_discount_amount_vnd`; preview hardcodes segment rules (`AT_RISK`/`HIBERNATING` unreachable) & treats `EXCLUSIVE_NO_STACK` same as `BEST_DISCOUNT_WINS` (`F-07`); research facts price precedence & `PATCH` scope wipe (`F-15`) |
| 33 | `RECOMMEND-63` | `app/modules/product_recommender/` | **IMPLEMENTED (Consent/Scope Gaps)** | Anonymous-safe basket support/confidence/lift (`customer_id_required=False`), strict temporal split (`train_end <= cutoff_date < test_start`), separated from `/api/v1/recommendations/*`, `SUGGESTION_ONLY_NO_AUTO_TRANSACTION` | Treats `UNKNOWN_LEGACY` as consenting (`not in ('OPTED_OUT','ANONYMIZED_ERASED')`) and includes `OPTED_OUT` customer IDs in longitudinal item-KNN session vectors (`F-09`); merchandising rules lack branch-scope guard (`F-02`) |
| 34 | `CAUSAL-64` | `app/modules/experiments/` | **IMPLEMENTED (Statistical & Scope Bugs)** | Immutable protocol versions, `AB_WELCH_CUPED`, `DID_PANEL_CLUSTER`, `AIPW_DOUBLY_ROBUST`, `LOG_LOG_FE_ELASTICITY`, `uses_forecast_band_as_effect_ci=False` DB check + schema literal, Holm-Bonferroni MHT | `DID_PANEL_CLUSTER` uses unclustered 4-cell i.i.d. SEs & drops zero-sale days; unit-DiD fallback ignores `prim_metric` & can divide by zero; secondary/CATEs ignore DiD/AIPW design; CUPED covariate misalignment on missing GP (`F-08`); price panel leaks all-store data (`F-02`); `UNKNOWN_LEGACY` consent (`F-09`) |
| 36 | `SIMULATION-66` | `app/modules/simulation/` | **IMPLEMENTED (Math & Stale-Guard Bugs)** | Seeded `numpy.random.PCG64`, Gaussian Copula eigenvalue PSD check + Cholesky (`COPULA_CORRELATION_NOT_PSD`), `scipy.optimize.milp` with `EXCLUDED_MISSING_INPUTS` (never `cost=0`), `auto_execution_enabled=False` | Multi-store MILP Monte Carlo adds transfers to recipients without deducting from donors (`F-03`); broken import disables `is_snapshot_stale` & `propose-decision` skips stale-snapshot guard (`F-04`) + ignores `horizon_days` in baseline (`F-05`) |

---

### Per-Prompt Detailed Verification

#### 1. `03 METRIC-41` — Semantic Metric Registry & Query Engine
- **`implementation_paths`**: `services/api/app/modules/metrics/{registry.py, schemas.py, service.py, router.py}`, `services/api/app/modules/analytics/repository.py`, `apps/web/src/components/metrics/metric-definitions-drawer.tsx`, `apps/web/src/types/metrics.ts`.
- **`exposed_routes`**: `GET /api/v1/metrics/definitions`, `POST /api/v1/metrics/query` (proxied in `apps/web/src/lib/auth/bff.ts:46-47`).
- **`related_tests`**: `services/api/tests/analytics/test_metrics_api.py`.
- **`implementation_status`**: `IMPLEMENTED` (with minor edge-case gaps).
- **Verified Invariants**: `METRIC_REGISTRY_VERSION = "2026.11-v1"`; `gross_revenue = SUM(line_revenue)`, `distinct_orders = COUNT(DISTINCT order_id)`, `units_sold = SUM(quantity)`, `average_order_value = gross_revenue / distinct_orders` returning `value=None` and `null_reason="ZERO_DENOMINATOR"` when `distinct_orders == 0` (`registry.py:139-151`); leap-day safe `same_period_last_year` (`Feb 29 -> Feb 28`, `service.py:157-166`); response returns `snapshot_id` from active Gold manifest.
- **Gaps**: Request schema `MetricQueryRequest` (`schemas.py:106-116`, `extra="forbid"`) has no `snapshot_id` field to pin historical snapshots (`F-17`); `channel` filter omits `TRIM()` (`service.py:219-221`, `F-17`); `total_records == 0` short-circuits before `PARTIAL_COVERAGE` (`service.py:563-595`, `F-17`); Gold sales do not deduct `FINANCE-31` customer returns (`F-10`).

#### 2. `06 PRODUCT-57` — Product Catalog Tree, Variants, Units & Effective-Dated Price Lists
- **`implementation_paths`**: `services/api/app/modules/products/{models.py, schemas.py, service.py, repository.py, parser.py, inventory_parser.py, router.py}`, `apps/web/src/components/products/{products-view.tsx, catalog-tree-and-pricing-panels.tsx, product-detail-drawer.tsx, product-form-modal.tsx}`.
- **`exposed_routes`**: `GET/POST /api/v1/products`, `GET /api/v1/products/export.csv`, `GET/POST /api/v1/products/categories`, `PATCH /api/v1/products/categories/{category_id}`, `GET/PATCH /api/v1/products/{product_id}`, `POST /api/v1/products/{product_id}/variants`, `PATCH /api/v1/products/{product_id}/variants/{variant_id}`, `GET/POST /api/v1/products/price-lists`, `POST /api/v1/products/price-lists/{price_list_id}/items`, `GET /api/v1/products/{product_id}/effective-price`, `POST /api/v1/products/preview`, `POST /api/v1/products/preview/{import_id}/commit`, `GET /api/v1/products/preview/{import_id}/errors`, `GET /api/v1/inventory`, `POST /api/v1/inventory/adjustments`, `GET /api/v1/inventory/{product_id}/history`, `POST /api/v1/inventory/imports/preview`, `POST /api/v1/inventory/imports/{import_id}/commit`, `GET /api/v1/inventory/imports/{import_id}/errors`.
- **`related_tests`**: `services/api/tests/products/{test_catalog_tree_variants_pricing.py, test_products_parser_and_schemas.py, test_products_postgres_integration.py}`.
- **`implementation_status`**: `IMPLEMENTED` (with branch-scope & price-overlap gaps).
- **Verified Invariants**: `_assert_no_category_cycle` locks category rows (`with_for_update`) and rejects self-parenting, multi-hop cycles, and depth `> 6` (`service.py:1650-1695`); `resolve_effective_price` enforces `LOCATION > CHANNEL > GLOBAL` specificity (`service.py:1985-2075`); editing `Product` or `PriceList` appends `ProductPriceAudit` and never mutates historical `SalesOrderItem` or `OperationalSaleLine` snapshots.
- **Gaps**: Branch-scope bypass on `GET /products`, `GET /products/export.csv`, and `GET /inventory/{product_id}/history` (`F-02`); date-overlap check only inspects the same `price_list_id` (`F-16`); `external_product_id` regex rejects `'/'` despite validator error text (`F-16`).

#### 3. `07 IMPORT-43` — Multi-Sheet XLSX/CSV Sales Ingestion, Mapping Profiles & Formula Defense
- **`implementation_paths`**: `services/api/app/modules/sales/{xlsx_parser.py, parser.py, profiles.py, ai_mapping.py, service.py, repository.py, worker.py, router.py}`, `apps/web/src/components/sales/{sales-import-wizard.tsx, sales-mapping-editor.tsx, sales-import-history-panel.tsx}`.
- **`exposed_routes`**: `GET /api/v1/sales/orders`, `GET /api/v1/sales/orders/{order_id}`, `GET /api/v1/sales/imports`, `POST /api/v1/sales/imports/inspect`, `GET/POST /api/v1/sales/imports/mapping-profiles`, `PUT /api/v1/sales/imports/mapping-profiles/{profile_id}`, `POST /api/v1/sales/imports/suggest-mapping`, `POST /api/v1/sales/imports/preview`, `POST /api/v1/sales/imports/batch-commit`, `GET /api/v1/sales/imports/{import_id}`, `GET /api/v1/sales/imports/{import_id}/errors`, `GET /api/v1/sales/imports/{import_id}/errors.csv`, `POST /api/v1/sales/imports/{import_id}/commit`, `POST /api/v1/sales/imports/{import_id}/retry`.
- **`related_tests`**: `services/api/tests/sales/{test_xlsx_parser_unit.py, test_xlsx_and_mapping_postgres.py, test_sales_parser_and_contract.py, test_sales_postgres_integration.py, test_sales_worker_resilience.py, test_sales_gold_versioned_publication.py}`.
- **`implementation_status`**: `IMPLEMENTED` (with formula-injection & branch-scope gaps).
- **Verified Invariants**: Pure-Python OOXML reader enforces entry count, uncompressed byte cap, compression ratio cap, and `defusedxml`/entity defense (`xlsx_parser.py:39-130`); multi-sheet selection; whole-order atomicity (1 bad line rejects the whole order in `parser.py:725-775`); exact `payload_hash` -> `DUPLICATE_SKIP` vs differing lines -> `CONFLICT_REJECT` (`service.py:310-365`); `SalesImportWorker` publishes Gold atomically without touching `StockBalance`.
- **Gaps**: `GET /api/v1/sales/imports*` endpoints ignore `ORG-45` branch scope (`F-02`); CSV parser does not reject/escape `=`, `+`, `-`, `@` on text fields and XLSX parser only checks leading `=` (`F-13`).

#### 4. `12 ANALYTICS-32` — Deep Multi-Dimensional Analytics, ABC-XYZ, Price-Volume Bridge & Targets
- **`implementation_paths`**: `services/api/app/modules/analytics/{deep_schemas.py, deep_service.py, models.py, router.py}`, `apps/web/src/components/analytics/analytics-view.tsx`.
- **`exposed_routes`**: `GET /api/v1/analytics/overview`, `GET /api/v1/analytics/deep-dive`, `GET/POST /api/v1/analytics/targets`, `PATCH /api/v1/analytics/targets/{target_id}`, `GET/POST /api/v1/analytics/saved-views`, `DELETE /api/v1/analytics/saved-views/{view_id}`, `GET /api/v1/dashboard/summary`, `GET /api/v1/dashboard/revenue-trend`.
- **`related_tests`**: `services/api/tests/analytics/{test_deep_analytics_unit.py, test_targets_and_saved_views_postgres.py}`.
- **`implementation_status`**: `IMPLEMENTED` (with drill-down & legacy dashboard scope gaps).
- **Verified Invariants**: Pareto cumulative revenue share (`A <= 80%`, `B <= 95%`, `C > 95%`, `ZERO_REVENUE` separated) + XYZ (`CV <= 0.50` X, `<= 1.00` Y, `> 1.00` Z, `< 3` buckets -> `INSUFFICIENT_HISTORY`, `deep_service.py:616-718`); midpoint symmetric Price-Volume-Mix decomposition where `price_effect + volume_effect + interaction_mix == delta_revenue` for common SKUs plus `new_items` and `discontinued_items` (`deep_service.py:740-845`); target pacing (`ON_TRACK`, `AT_RISK`, `BEHIND`, `ACHIEVED`).
- **Gaps**: `/api/v1/dashboard/summary` and `/api/v1/dashboard/revenue-trend` ignore `UserLocationScope` (`F-02`); category drill-down `/sales?q=<category>` does not match category in `SalesRepository`, and multi-channel store drill-down drops secondary channels (`F-14`).

#### 5. `13 REPORT-46` — Governed Reports, Native XLSX/CSV Exports, Templates & Delivery Guard
- **`implementation_paths`**: `services/api/app/modules/analytics/{reports_schemas.py, reports_service.py, reports_governance.py, reports_router.py, xlsx_writer.py}`, `apps/web/src/components/reports/{reports-view.tsx, report-preview-panels.tsx}`.
- **`exposed_routes`**: `GET /api/v1/reports/preview`, `GET /api/v1/reports/export.csv`, `GET /api/v1/reports/export.xlsx`, `GET /api/v1/reports/workspace`, `POST /api/v1/reports/templates`, `PATCH/DELETE /api/v1/reports/templates/{template_id}`, `POST /api/v1/reports/exports`, `GET /api/v1/reports/exports/{export_id}/download`, `PUT /api/v1/reports/delivery-policy`, `POST /api/v1/reports/exports/{export_id}/deliver`.
- **`related_tests`**: `services/api/tests/analytics/{test_reports_api.py, test_report_46_xlsx_and_types.py, test_report_46_templates_jobs_delivery_postgres.py}`.
- **`implementation_status`**: `IMPLEMENTED`.
- **Verified Invariants**: Native `.xlsx` writer emits typed numeric `<c t="n">` cells using `Decimal` without float drift and escapes `=`, `+`, `-`, `@` (including after leading whitespace/control chars) with a leading `'` in both `.xlsx` and `.csv` (`xlsx_writer.py:31-58`, `reports_service.py:139-151`); `expected_snapshot_token` verified with `hmac.compare_digest` (`409 REPORT_SNAPSHOT_CHANGED`, `reports_service.py:1244-1256`); email delivery fails closed with `409 EMAIL_DELIVERY_DISABLED` (`reports_governance.py:553-602`).
- **Gaps**: Sales report types query Gold Parquet without netting `FINANCE-31` customer returns (`F-10`).

#### 6. `24 SCENARIO-37` — Deterministic What-If Scenario Engine
- **`implementation_paths`**: `services/api/app/modules/scenarios/{models.py, schemas.py, engine.py, service.py, router.py}`, `apps/web/src/components/scenarios/{scenarios-view.tsx, scenario-helpers.ts}`.
- **`exposed_routes`**: `GET /api/v1/scenarios/workspace`, `GET/PUT /api/v1/scenarios/overview-selection`, `POST /api/v1/scenarios/preview`, `POST /api/v1/scenarios`, `GET/PUT/DELETE /api/v1/scenarios/{scenario_id}`, `PUT /api/v1/scenarios/{scenario_id}/share`, `POST /api/v1/scenarios/compare`, `POST /api/v1/scenarios/explain`.
- **`related_tests`**: `services/api/tests/scenarios/test_scenario_37_what_if.py`.
- **`implementation_status`**: `IMPLEMENTED` (with sensitivity & stale-lock gaps).
- **Verified Invariants**: Pure `Decimal` arithmetic (`ROUND_HALF_UP`), `simulation_nature="DETERMINISTIC_WHAT_IF"`, `is_causal=False`, `is_forecast=False`, immutable scenario version history, snapshot pinning & `rebind_to_active_snapshot`, on-demand AI explain only.
- **Gaps**: `price_sensitivity_series` ignores `declared_price_volume_ratio` when `volume_mode == "USER_DECLARED_RATIO"` (`F-12`); `build_capability_locks` still claims COGS, stock ledger, and promotions are unimplemented (`F-12`).

#### 7. `25 DECISION-50` — Governed Decision Proposals, Approvals & Non-Causal Outcome Tracking
- **`implementation_paths`**: `services/api/app/modules/recommendations/{models.py, decision_schemas.py, decision_service.py, decision_router.py}`, `apps/web/src/components/decisions/{decisions-view.tsx, decision-proposals-tab.tsx, decision-outcomes-tab.tsx, decision-helpers.ts}`.
- **`exposed_routes`**: `GET /api/v1/decisions/workspace`, `GET /api/v1/decisions/overview-summary`, `POST /api/v1/decisions/proposals`, `GET /api/v1/decisions/proposals/{proposal_id}`, `POST /api/v1/decisions/proposals/{proposal_id}/{versions,submit,approve,reject,assign,execute-action}`, `POST /api/v1/decisions/proposals/{proposal_id}/outcomes/evaluate`.
- **`related_tests`**: `services/api/tests/recommendations/test_decision_50_approval_and_outcomes.py`.
- **`implementation_status`**: `IMPLEMENTED` (with `P1` baseline window bug).
- **Verified Invariants**: Optimistic concurrency `expected_version` (`409 DECISION_VERSION_CONFLICT`), stale-snapshot block on submit/approve (`409 DECISION_STALE_SNAPSHOT`), `idempotency_key` deduplication, `BEFORE_AFTER_OBSERVATIONAL` (`is_causal=False`) outcome evaluation with confounder flags.
- **Gaps**: `_build_evidence_and_rank_for_version` ignores `window_days` (`7|14|30`) and queries **all-time** baseline metrics (`F-05`); `STOCK_REPLENISHMENT_ADVISORY` and `PROMOTION_CAMPAIGN_ADVISORY` remain hard-locked to `ADVISORY_ONLY` (`F-12`).

#### 8. `26 STOCK-28` — Multi-Location Stock Ledger, Cutover, Transfers, Stocktakes & Adjustments
- **`implementation_paths`**: `services/api/app/modules/inventory/{models.py, schemas.py, service.py, router.py}`, `apps/web/src/components/inventory/{inventory-view.tsx, inventory-transfers-tab.tsx, inventory-stocktakes-docs-tab.tsx, inventory-balance-drawer.tsx}`.
- **`exposed_routes`**: `GET /api/v1/inventory/workspace`, `GET /api/v1/inventory/overview-summary`, `GET /api/v1/inventory/balances`, `GET /api/v1/inventory/balances/{location_id}/{product_id}`, `GET /api/v1/inventory/movements`, `GET /api/v1/inventory/cutover`, `POST /api/v1/inventory/cutover/stage`, `POST /api/v1/inventory/cutover/{cutover_id}/apply`, `GET /api/v1/inventory/reconcile`, `GET/POST /api/v1/inventory/stocktakes`, `GET /api/v1/inventory/stocktakes/{stocktake_id}`, `POST /api/v1/inventory/stocktakes/{stocktake_id}/post`, `GET/POST /api/v1/inventory/transfers`, `GET /api/v1/inventory/transfers/{transfer_id}`, `POST /api/v1/inventory/transfers/{transfer_id}/{dispatch,receive}`, `GET/POST /api/v1/inventory/documents`, `POST /api/v1/inventory/documents/{doc_id}/reverse`.
- **`related_tests`**: `services/api/tests/inventory/test_stock_28_ledger_transfers_and_cutover.py`.
- **`implementation_status`**: `IMPLEMENTED` (with **`P0`** cost-pool propagation/adjustment bug & **`P2`** `in_transit`/`owned` inconsistency).
- **Verified Invariants**: Physical unit conservation verified in `get_stock_reconciliation` (`opening + receipts + returns + adjustments + transfers - sales == ending`); `in_transit` excluded from `sellable_quantity` (`on_hand - reserved`); sorted `(location_id, product_id)` `SELECT ... FOR UPDATE` prevents deadlocks; opening cutover keeps `unit_cost = NULL` (`OPENING_COST_UNVERIFIED`).
- **Gaps**: None of `dispatch_transfer`, `receive_transfer`, `post_stocktake_session`, `create_adjustment_doc`, or `reverse_adjustment_doc` updates `verified_costed_quantity` or `verified_cost_pool_amount` (`F-01`); `total_owned_units` and `in_transit` definitions contradict each other across `workspace`, `reconcile`, `overview-summary`, and `inventory-view.tsx` (`F-11`).

#### 9. `27 PURCHASE-29` — Suppliers, Terms, Purchase Orders, Goods Receipts & Vendor Returns
- **`implementation_paths`**: `services/api/app/modules/purchasing/{models.py, schemas.py, service.py, router.py}`, `apps/web/src/components/purchasing/{purchasing-view.tsx, purchasing-orders-tab.tsx, purchasing-order-drawer.tsx, purchasing-receipts-returns-tab.tsx, purchasing-suppliers-terms-tab.tsx}`.
- **`exposed_routes`**: `GET /api/v1/purchasing/workspace`, `GET/POST /api/v1/purchasing/suppliers`, `GET/PATCH /api/v1/purchasing/suppliers/{supplier_id}`, `GET/POST /api/v1/purchasing/terms`, `PATCH /api/v1/purchasing/terms/{term_id}`, `GET/POST /api/v1/purchasing/orders`, `GET /api/v1/purchasing/orders/{po_id}`, `POST /api/v1/purchasing/orders/{po_id}/{submit,approve,close,cancel}`, `POST /api/v1/purchasing/orders/{po_id}/receipts`, `GET /api/v1/purchasing/receipts`, `GET /api/v1/purchasing/receipts/{receipt_id}`, `POST /api/v1/purchasing/receipts/{receipt_id}/vendor-returns`, `GET /api/v1/purchasing/vendor-returns`, `GET /api/v1/purchasing/cost-snapshots`.
- **`related_tests`**: `services/api/tests/purchasing/test_purchase_29_suppliers_pos_and_receipts.py`.
- **`implementation_status`**: `IMPLEMENTED`.
- **Verified Invariants**: `approve_purchase_order` updates `pending_po_inbound_quantity` only and **never** increases `on_hand_quantity` (`service.py:1395-1465`); `post_goods_receipt` locks PO + `StockBalance` (`FOR UPDATE`), converts purchase units via `pack_size`, prevents over-receipt (`received <= ordered`), updates `verified_costed_quantity` + `verified_cost_pool_amount`, and writes `PurchaseCostSnapshot`; `post_vendor_return` enforces `returned <= received` and `on_hand` sufficiency.
- **Gaps**: Downstream warehouse-to-store transfers of received PO stock lose their verified cost pool due to `F-01`.

#### 10. `28 SALES-30` — Operational POS Sales, Atomic Stock Issue & Async Gold Publication
- **`implementation_paths`**: `services/api/app/modules/sales/{models.py, operational_schemas.py, operational_service.py, worker.py, router.py}`, `apps/web/src/components/sales/{sales-operational-panel.tsx, operational-sale-drawer.tsx, operational-sale-receipt-modal.tsx}`.
- **`exposed_routes`**: `GET /api/v1/sales/operational-workspace`, `POST /api/v1/sales/operational-orders/quote`, `GET/POST /api/v1/sales/operational-orders`, `GET/PATCH /api/v1/sales/operational-orders/{sale_id}`, `POST /api/v1/sales/operational-orders/{sale_id}/{confirm,cancel,publish}`, `GET /api/v1/sales/operational-orders/{sale_id}/receipt`.
- **`related_tests`**: `services/api/tests/sales/test_sales_30_operational_sales_and_stock_issue.py`.
- **`implementation_status`**: `IMPLEMENTED` (affected by `F-01`, `F-07`, `F-10`).
- **Verified Invariants**: `DRAFT` orders never deduct `StockBalance`; `confirm_operational_sale` locks `StockBalance` (`FOR UPDATE` in sorted product order), rejects overselling (`INSUFFICIENT_SELLABLE_STOCK`), deducts `on_hand_quantity`, snapshots weighted-average `unit_cost_at_issue` when `verified_costed_quantity >= qty_base` (else `unit_cost_at_issue = None`, never `0`), and enqueues `SalesPublishJob` so Gold publishing runs asynchronously; historical CSV/XLSX imports never deduct stock.
- **Gaps**: Stores replenished via internal transfer from warehouse always get `UNVERIFIED_OPENING_ONLY` (`cogs=None`) due to `F-01`; POS campaign redemption hook omits product/segment/cap rules (`F-07`); customer returns do not update published `SalesOrder` (`F-10`).

#### 11. `29 FINANCE-31` — Customer Returns, Weighted-Average Costing & Verified Gross Profit
- **`implementation_paths`**: `services/api/app/modules/finance/{models.py, schemas.py, service.py, router.py}`, `apps/web/src/components/finance/{finance-view.tsx, customer-return-drawer.tsx, finance-helpers.ts}`.
- **`exposed_routes`**: `GET /api/v1/finance/profitability`, `GET /api/v1/finance/cost-coverage`, `GET /api/v1/finance/returnable-sales`, `POST /api/v1/finance/returns/quote`, `GET/POST /api/v1/finance/returns`, `GET /api/v1/finance/returns/{return_id}`, `PATCH /api/v1/finance/returns/{return_id}/refund`.
- **`related_tests`**: `services/api/tests/finance/test_finance_31_returns_costing_and_gross_profit.py`.
- **`implementation_status`**: `IMPLEMENTED` (with **`P0`** valuation bug & **`P2`** Gold reconciliation gap).
- **Verified Invariants**: Partial returns lock `OperationalSaleOrder` (`FOR UPDATE`), cap `cumulative_returned + return_qty <= sold_qty`, pro-rate `net_revenue` exact to remaining balance on final return, restore `on_hand_quantity` + `verified_cost_pool_amount` for `RESTOCKABLE`, and post balanced `+CUSTOMER_RETURN_DAMAGED` / `-DAMAGE_WRITE_OFF` movements for `DAMAGED` so `sellable_quantity` never increases; missing opening cost stays `None` (never `0`), and `total_gross_profit` is `None` unless `100%` of revenue has verified cost.
- **Gaps**: `get_inventory_valuation_coverage` (`finance/service.py:2458-2501`) reports unadjusted `verified_cost_pool_amount` when `on_hand < verified_costed_quantity` after transfers/write-offs (`F-01`); posted returns never reconcile back to `SalesOrder` or Gold Parquet (`F-10`).

#### 12. `30 REPLENISH-34` — Units-Driven Replenishment, Transfer-First Allocation & Draft Handoff
- **`implementation_paths`**: `services/api/app/modules/replenishment/{models.py, schemas.py, service.py, router.py}`, `apps/web/src/components/replenishment/{replenishment-view.tsx, replenishment-plan-drawer.tsx, replenishment-helpers.ts}`.
- **`exposed_routes`**: `GET /api/v1/replenishment/workspace`, `GET /api/v1/replenishment/overview-summary`, `POST /api/v1/replenishment/preview`, `GET/POST /api/v1/replenishment/plans`, `GET /api/v1/replenishment/plans/{plan_id}`, `POST /api/v1/replenishment/plans/{plan_id}/{adjust,submit,approve,reject,create-drafts,evaluate-outcome}`.
- **`related_tests`**: `services/api/tests/replenishment/test_replenish_34_plans_allocation_and_drafts.py`.
- **`implementation_status`**: `IMPLEMENTED` (with **`P1`** multi-store donor adjustment bug).
- **Verified Invariants**: `_load_scoped_quantity_forecast` queries `target_metric="quantity"` exclusively (never revenue VND, falling back to trailing units history when unavailable, `service.py:390-439`); `execution_safety_mode = "SUGGEST_AND_DRAFT_ONLY_NO_AUTO_ORDER"`; `create_replenishment_drafts` requires `APPROVED` status and creates `DRAFT` `StockTransfer` + `DRAFT` `PurchaseOrder` without mutating `on_hand_quantity`.
- **Gaps**: `adjust_replenishment_plan` validates `recommended_transfer_qty <= ln.donor_surplus_available_qty` per line rather than summing across destination stores sharing `(donor_location_id, product_id)` and leaves `plan.budget_deferred_lines_count` stale (`F-06`); Silver demand spine ignores customer returns (`F-10`).

#### 13. `31 CUSTOMER-38` — Privacy-First Customer RFM, Cohorts & PII Vault
- **`implementation_paths`**: `services/api/app/modules/customers/{models.py, schemas.py, service.py, router.py}`, `apps/web/src/components/customers/{customers-view.tsx, customer-detail-drawer.tsx, customer-helpers.ts}`.
- **`exposed_routes`**: `GET /api/v1/customers/workspace`, `GET /api/v1/customers/overview-summary`, `GET/POST /api/v1/customers`, `GET/PATCH /api/v1/customers/{customer_id}`, `POST /api/v1/customers/{customer_id}/privacy-actions`, `PUT /api/v1/customers/privacy-policy`, `POST /api/v1/customers/privacy-policy/run-retention`, `POST /api/v1/customers/imports/links`.
- **`related_tests`**: `services/api/tests/customers/test_customer_38_rfm_cohort_and_privacy.py`.
- **`implementation_status`**: `IMPLEMENTED` (with **`P1`** ABAC/masking/audit bypass).
- **Verified Invariants**: Strict 3NF table split (`CustomerProfile` behavioral keys vs `CustomerPiiIdentity` contact vault); `app/ai/tools.py` `query_customer_segments_overview` exposes aggregate RFM/anonymous share only (`0` PII fields); anonymous POS/CSV orders are counted separately and never merged into a fake `"Guest"` customer or repeat-rate denominator; `ANONYMIZE_PII` hard-deletes `CustomerPiiIdentity` and hashes `external_customer_ref`.
- **Gaps**: Setting `mask_pii_by_default=False` exposes plaintext PII in bulk on directory & detail endpoints while bypassing `enforce_abac_access(resource_domain="SENSITIVE_PII")`, writing zero `PII_REVEALED` audit events, and displaying `"Đang che giấu bảo vệ"` in `customer-detail-drawer.tsx`; `address_region_display` is returned unmasked even when `reveal_pii=False` (`F-09`).

#### 14. `32 MARKETING-62` — Promotion Campaigns, Stacking Rules, Rounding & Observational Analytics
- **`implementation_paths`**: `services/api/app/modules/marketing/{models.py, schemas.py, service.py, router.py}`, `apps/web/src/components/marketing/{marketing-view.tsx, campaign-detail-drawer.tsx, marketing-helpers.ts}`.
- **`exposed_routes`**: `GET /api/v1/marketing/workspace`, `GET /api/v1/marketing/overview-summary`, `POST /api/v1/marketing/campaigns`, `GET/PATCH /api/v1/marketing/campaigns/{campaign_id}`, `POST /api/v1/marketing/campaigns/{campaign_id}/status`, `POST /api/v1/marketing/campaigns/{campaign_id}/coupons`, `PATCH /api/v1/marketing/coupons/{coupon_id}`, `POST /api/v1/marketing/preview-discount`, `GET /api/v1/marketing/research-facts`, `POST /api/v1/marketing/imports/attributions`.
- **`related_tests`**: `services/api/tests/marketing/test_marketing_62_campaigns_discounts_and_analytics.py`.
- **`implementation_status`**: `IMPLEMENTED` (with **`P1`** POS validation & segment/conflict bugs).
- **Verified Invariants**: `_round_vnd_int` uses `ROUND_HALF_UP` to integer VND; `preview_marketing_discount` clamps every line `0 <= disc <= gross_line` (`non_negative_floor_enforced=True`); `delivery_execution_mode="NO_AUTO_CUSTOMER_DELIVERY"` blocks `dispatch_customer_notifications=True` with `409 OUTBOUND_CUSTOMER_MESSAGING_DISABLED` + `OUTBOUND_DISPATCH_BLOCKED` event; campaign evaluation nets customer returns, separates unverified COGS (`None` instead of `0`), and labels `is_causal_uplift=False`.
- **Gaps**: `record_operational_sale_campaign_redemption_in_tx` skips product/category scope, customer segment, and `max_discount_amount_vnd`; `preview_marketing_discount` hardcodes segment logic (`AT_RISK`/`HIBERNATING` unreachable) and makes `EXCLUSIVE_NO_STACK` identical to `BEST_DISCOUNT_WINS` (`F-07`); `get_marketing_research_facts` ignores `LOCATION > CHANNEL > GLOBAL` price precedence and leaks current `selling_price`, while `PATCH /campaigns/{id}` wipes scopes when list fields are omitted (`F-15`).

#### 15. `33 RECOMMEND-63` — Market Basket Association Rules, Personalized Ranking & Temporal Top-K Eval
- **`implementation_paths`**: `services/api/app/modules/product_recommender/{models.py, schemas.py, service.py, router.py}`, `apps/web/src/components/product-recommender/{product-recommender-view.tsx, product-recommender-helpers.ts}`.
- **`exposed_routes`**: `GET /api/v1/product-recommender/workspace`, `GET /api/v1/product-recommender/overview-summary`, `POST /api/v1/product-recommender/basket-suggestions`, `POST /api/v1/product-recommender/personalized-suggestions`, `GET /api/v1/product-recommender/evaluation`, `POST /api/v1/product-recommender/evaluate`, `PUT /api/v1/product-recommender/policy`, `POST /api/v1/product-recommender/merchandising-rules`, `PATCH /api/v1/product-recommender/merchandising-rules/{rule_id}`, `POST /api/v1/product-recommender/feedback`.
- **`related_tests`**: `services/api/tests/product_recommender/test_recommend_63_basket_personalization_and_eval.py`.
- **`implementation_status`**: `IMPLEMENTED` (with **`P1`** consent & branch-scope gaps).
- **Verified Invariants**: Completely separate module/router from `/api/v1/recommendations/*`; never imports `CustomerPiiIdentity`; `compute_basket_suggestions` requires zero `customer_id` (`customer_id_required=False`) and computes exact support, confidence, and lift net of `FINANCE-31` customer returns; offline evaluation enforces chronological split `assert train_end <= cutoff_d < test_start` (`service.py:955, 1303`) and labels `online_ctr_status="NOT_TRACKED_NO_STOREFRONT_TELEMETRY"`.
- **Gaps**: Treats `consent_status == "UNKNOWN_LEGACY"` as consenting instead of requiring `"ANALYTICS_OPT_IN"`, and `_build_item_knn_similarity` aggregates cross-order baskets by `customer_db_id` even for `OPTED_OUT` / `ANONYMIZED_ERASED` customers (`F-09`); `create_merchandising_rule` / `update_merchandising_rule` omit branch-scope checks and `overview-summary` leaks global eval run to multi-branch `SCOPED` users (`F-02`).

#### 16. `34 CAUSAL-64` — Experimentation, Quasi-Experimental Causal Estimators & Policy Evaluation
- **`implementation_paths`**: `services/api/app/modules/experiments/{models.py, schemas.py, service.py, router.py}`, `apps/web/src/components/experiments/{experiments-view.tsx, experiment-detail-drawer.tsx, experiments-helpers.ts}`.
- **`exposed_routes`**: `GET /api/v1/experiments/workspace`, `GET /api/v1/experiments/overview-summary`, `POST /api/v1/experiments/power-check`, `POST /api/v1/experiments`, `GET /api/v1/experiments/{experiment_id}`, `POST /api/v1/experiments/{experiment_id}/{protocols,status,assign-customers,units/import,analyze}`.
- **`related_tests`**: `services/api/tests/experiments/test_causal_64_experiments_impact_and_policy.py`.
- **`implementation_status`**: `IMPLEMENTED` (with **`P1`** statistical estimator & branch-isolation bugs).
- **Verified Invariants**: `uses_forecast_band_as_effect_ci` enforced `FALSE` at DB `CheckConstraint` (`models.py:448`) and Pydantic `Literal[False]`; blocks fake `RANDOMIZED_AB` on `QUASI_EXPERIMENTAL_OBSERVED` or canonical legacy namespaces (`service.py:1058-1075`); enforces `post_period_start > pre_period_end`; implements SRM $\chi^2$, positivity overlap `[0.05..0.95]`, ESS, weighted SMD, Holm-Bonferroni MHT, VanderWeele-Ding E-value, and `auto_execution_enabled=False`.
- **Gaps**: `DID_PANEL_CLUSTER` computes unclustered 4-cell i.i.d. SEs without store/day fixed effects while `BUILD_OBSERVATIONAL_STORE_PANEL` drops zero-sale days and ignores customer returns; unit-level DiD fallback ignores `prim_metric` and can divide by zero; `secondary_effects` and CATEs run raw Welch tests on pooled pre+post rows even for DiD/AIPW; CUPED misaligns covariates when `VERIFIED_GROSS_PROFIT_VND` has nulls (`F-08`); `BUILD_OBSERVATIONAL_PRICE_PANEL` leaks global sales across branches (`F-02`); `assign_consenting_customers_to_experiment` includes `UNKNOWN_LEGACY` consent (`F-09`).

#### 17. `36 SIMULATION-66` — Seeded Monte Carlo Risk Simulation & Cost-Aware MILP Optimization
- **`implementation_paths`**: `services/api/app/modules/simulation/{models.py, schemas.py, engine.py, service.py, router.py}`, `apps/web/src/components/scenarios/simulation-optimization-panels.tsx`.
- **`exposed_routes`**: `GET /api/v1/simulation/workspace`, `GET /api/v1/simulation/overview-summary`, `POST /api/v1/simulation/monte-carlo/preview`, `POST /api/v1/simulation/optimization/preview`, `POST /api/v1/simulation/studies`, `GET/PUT/DELETE /api/v1/simulation/studies/{study_id}`, `PUT /api/v1/simulation/studies/{study_id}/share`, `POST /api/v1/simulation/studies/{study_id}/propose-decision`, `POST /api/v1/simulation/comparisons`, `POST /api/v1/simulation/explain`.
- **`related_tests`**: `services/api/tests/simulation/test_simulation_66_monte_carlo_milp_and_proposals.py`.
- **`implementation_status`**: `IMPLEMENTED` (with **`P1`** donor double-counting & stale-snapshot bugs).
- **Verified Invariants**: Deterministic `np.random.Generator(np.random.PCG64(seed))` (`engine.py:424`); Gaussian Copula checks symmetry, `[-0.95, 0.95]` off-diagonals, and `min(eigvalsh) >= 1e-6` before Cholesky (`COPULA_CORRELATION_NOT_PSD`, `engine.py:394-418`); `scipy.optimize.milp` enforces binary MOQ activation + integer `order_multiple` lots + budget cap (`engine.py:1138-1325`); SKUs without verified cost/terms are marked `EXCLUDED_MISSING_INPUTS` (never substituted with `0`); `auto_execution_enabled=False` and `operational_write_executed=False`.
- **Gaps**: Multi-store MILP Monte Carlo adds transfer units to recipient stores without deducting outbound transfers from donor stores (`F-03`); `_resolve_active_gold_snapshot_id` imports non-existent `app.data_pipeline.metadata` so `is_snapshot_stale` is permanently `False` and `propose-decision` bypasses stale-snapshot checks (`F-04`) + loads all-time baseline (`F-05`); minor downside probability & UI classification state bugs (`F-17`).

---

## Section B — Concrete Business, Math, Data & Frontend Findings (`P0`–`P3`)

### `F-01` [`P0` — Accounting / Inventory Valuation / COGS] `STOCK-28` Movements Never Propagate or Adjust Weighted-Average Cost Pools, Corrupting Both Balance Sheet Valuation and Store COGS
- **Exact Locations**:
  - `services/api/app/modules/inventory/service.py:1877-1913` (`post_stocktake_session`)
  - `services/api/app/modules/inventory/service.py:2296-2326` (`dispatch_transfer`) & `2491-2590` (`receive_transfer`)
  - `services/api/app/modules/inventory/service.py:2882-2920` (`create_adjustment_doc`) & `3051-3083` (`reverse_adjustment_doc`)
  - `services/api/app/modules/finance/service.py:2458-2501` (`get_inventory_valuation_coverage`)
  - `services/api/app/modules/sales/operational_service.py:1864-1890` (`confirm_operational_sale`)
- **Reproduction Conditions**:
  1. At Central Warehouse (`opening_quantity = 0`), post a Goods Receipt (`PURCHASE-29`) of `100` units at `10,000 VND/unit` -> Warehouse `StockBalance` has `on_hand_quantity = 100`, `verified_costed_quantity = 100`, `verified_cost_pool_amount = 1,000,000`.
  2. Dispatch & receive a `StockTransfer` of `60` units from Central Warehouse to Store A (or post a `DAMAGE_WRITE_OFF` / `STOCKTAKE_LOSS` of `60` units at Central Warehouse).
  3. Confirm a POS sale of `10` units at Store A, and query `GET /api/v1/finance/cost-coverage` and `GET /api/v1/finance/profitability`.
- **Expected Business Invariant**:
  - Dispatching/receiving a transfer of `60` verified-cost units must deduct `60` units and `600,000 VND` (`60 * 10,000`) from the sender's verified cost pool (via an in-transit cost pool) and credit `60` units and `600,000 VND` to the recipient store's verified cost pool.
  - Write-offs/stocktake losses of verified units must proportionally reduce `verified_costed_quantity` and `verified_cost_pool_amount` so remaining inventory stays valued at `10,000 VND/unit` (`400,000 VND` for `40` remaining units).
- **Actual Code Behavior**:
  1. **0% Verified COGS at Transfer-Supplied Stores**: `dispatch_transfer` and `receive_transfer` mutate `on_hand_quantity` and `inbound/outbound_in_transit_quantity` only, leaving Store A with `verified_costed_quantity = 0` and `verified_cost_pool_amount = 0`. Every subsequent POS sale at Store A fails `bal.verified_costed_quantity >= req_base` (`sales/operational_service.py:1864`) and is stamped `UNVERIFIED_OPENING_ONLY` with `cogs = None`.
  2. **2.5x Overstated Asset Valuation & Residual Phantom Pool**: At Central Warehouse (or after write-off/loss of `60` units), `on_hand_quantity = 40` while `verified_costed_quantity = 100` and `verified_cost_pool_amount = 1,000,000`. In `get_inventory_valuation_coverage` (`finance/service.py:2458-2462, 2491-2501`), `ver_eff = min(on_hand=40, ver_raw=100) = 40`, `unver_u = 0`, and `pool` (`1,000,000`) is summed **unscaled** into `total_inventory_value_vnd` (`1,000,000 VND` reported for `40` units = `25,000 VND/unit`!). If those `40` units are later sold (`sales/operational_service.py:1870-1890`), `on_hand_quantity` becomes `0` while `verified_costed_quantity = 60` and `verified_cost_pool_amount = 600,000` remain behind to corrupt future receipts' weighted average.

---

### `F-02` [`P1` — Security / Branch Isolation (`ORG-45`)] Multiple Read & Write Endpoints Bypass `UserLocationScope`
- **Exact Locations**:
  1. `services/api/app/modules/products/router.py:175-198` (`GET /api/v1/products`), `302-320` (`GET /api/v1/products/export.csv`), `721-736` (`GET /api/v1/inventory/{product_id}/history`)
  2. `services/api/app/modules/sales/router.py:276-294` (`GET /api/v1/sales/imports`), `475-491` (`/{import_id}`), `495-515` (`/{import_id}/errors`), `519-546` (`/{import_id}/errors.csv`)
  3. `services/api/app/modules/analytics/router.py:87-114` (`GET /api/v1/dashboard/summary`, `GET /api/v1/dashboard/revenue-trend`)
  4. `services/api/app/modules/experiments/service.py:1803-1855` (`import_or_build_experiment_units` -> `BUILD_OBSERVATIONAL_PRICE_PANEL`)
  5. `services/api/app/modules/product_recommender/service.py:1552-1564` (`get_product_recommender_overview_summary`), `2532-2643` (`create_merchandising_rule`, `update_merchandising_rule`)
- **Reproduction Conditions**: Authenticate as a `SCOPED` branch manager/analyst assigned only to Branch A (`scope.enforced=True, has_all_access=False`) and invoke any of the endpoints above.
- **Expected Business Invariant**: `SCOPED` users must only read stock/sales/imports/experiments scoped to `allowed_location_ids`, and must not mutate namespace-wide merchandising rules.
- **Actual Code Behavior**:
  - `GET /products` and `/products/export.csv` return global chain-wide `on_hand_quantity` and `summary.total_on_hand_units` (even though `GET /api/v1/inventory` scopes by branch!), and `GET /inventory/{product_id}/history` returns manual adjustments from all branches.
  - `GET /sales/imports*` return all import batches and raw `preview_rows` across all branches in the namespace.
  - `GET /dashboard/summary` and `/dashboard/revenue-trend` return chain-wide revenue/orders/trend without calling `resolve_user_location_scope`.
  - `BUILD_OBSERVATIONAL_PRICE_PANEL` queries `SalesOrderItem` across the entire namespace without filtering by `exp.location_public_id` or `scope.allowed_location_public_ids`, then stamps `location_public_id = exp.location_public_id` (`line 1848`) onto chain-wide aggregated revenue/units.
  - `create_merchandising_rule` and `update_merchandising_rule` never check `UserLocationScope` (unlike `update_recommender_policy` at `line 2512`), allowing a single-branch manager to block/boost product pairs globally; `get_product_recommender_overview_summary` (`line 1557`) queries `RecommenderEvalRun.location_id == None` whenever a `SCOPED` user has `>= 2` branches (`loc_obj is None` at `line 248`), leaking the global evaluation run.

---

### `F-03` [`P1` — Optimization & Simulation Math] `SIMULATION-66` Multi-Store MILP Monte Carlo Double-Counts Transferred Donor Stock & Permits Mutual Donor Loops
- **Exact Locations**: `services/api/app/modules/simulation/engine.py:1030-1040, 1112-1114, 1584-1596, 1818`.
- **Reproduction Conditions**: Run `POST /api/v1/simulation/optimization/preview` across all locations (`location_id=None`) when Store A has surplus (`inventory_position_qty > reorder_point + mu_H`, populating `donor_pool_by_prod`) and Store B has deficit (`opt_trf[B] > 0`).
- **Expected Business Invariant**: Every unit transferred into Store B from `donor_pool_by_prod` must be deducted from donor Store A's available stock during `_evaluate_policy_trials`, and a SKU at two stores cannot simultaneously donate to and receive from each other.
- **Actual Code Behavior**:
  - In `_evaluate_policy_trials` (`engine.py:1818`), `imm_avail_i = float(it.raw.inventory_position_qty + int(trf_vec[idx_i]))` adds `trf_vec[B] > 0` to recipient Store B, while donor Store A retains `100%` of `it.raw.inventory_position_qty` (`trf_vec[A] == 0`, zero outbound deduction!). On upper-tail demand draws at Store A, the same physical units are sold at **both** Store A and Store B, artificially inflating `expected_net_benefit_vnd`, `expected_revenue_vnd`, and `expected_fill_rate_pct` for `MILP_OPTIMAL` and `GREEDY_MARGIN_PER_VND` relative to `DO_NOTHING_BASELINE`.
  - At `engine.py:1112-1114`, `donor_cap = sum(v for k, v in p_donors.items() if k != it.raw.location_id)` allows two stores that both have `surplus > 0` to simultaneously receive transfers from each other's surplus pool.

---

### `F-04` [`P1` — Governance / Snapshot Pinning] `SIMULATION-66` Broken Import Permanently Disables Stale-Snapshot Detection & Allows Submitting Stale `DecisionProposal`s
- **Exact Locations**:
  - `services/api/app/modules/simulation/service.py:152-163` (`_resolve_active_gold_snapshot_id`)
  - `services/api/app/modules/simulation/service.py:890, 1242, 1647, 1688`
  - `services/api/app/modules/simulation/service.py:1897-2059` (`propose_decision_from_simulation`)
- **Reproduction Conditions**:
  1. Save a `SimulationStudy` (`pinned_snapshot_id = "gold_snap_1"`).
  2. Publish a new Gold snapshot (`"gold_snap_2"`).
  3. Call `GET /api/v1/simulation/studies/{study_id}`, `GET /api/v1/simulation/overview-summary`, and `POST /api/v1/simulation/studies/{study_id}/propose-decision` with `{"submit_immediately": true}`.
- **Expected Business Invariant**: When the active Gold snapshot advances past `study.pinned_snapshot_id`, `is_snapshot_stale` must be `True` across all read endpoints, and `propose-decision` with `submit_immediately=True` must fail closed (`DECISION_STALE_SNAPSHOT`) rather than placing a stale proposal into `PENDING_APPROVAL`.
- **Actual Code Behavior**:
  - `_resolve_active_gold_snapshot_id` (`lines 154-162`) executes `from app.data_pipeline.metadata import read_published_gold_manifest` — **a module that does not exist in the codebase** (actual module: `app.data_pipeline.gold_manifest`) — catches `Exception`, and **always returns `None`**. Because `_is_stale(pinned, None)` returns `False`, `is_snapshot_stale` is permanently `False` on study detail, overview summary, share, and comparison endpoints (contradicting `get_simulation_workspace` at `line 731`, which uses `ctx.active_snapshot_id` and reports `is_snapshot_stale = True`).
  - `propose_decision_from_simulation` (`lines 1897-2059`) never checks `active_snapshot_id != study.pinned_snapshot_id`, writing a `PENDING_APPROVAL` `DecisionProposal` pinned to `"gold_snap_1"` even after `"gold_snap_2"` is active.

---

### `F-05` [`P1` — Decision Ranking & Baseline Math] `DECISION-50` & `SIMULATION-66` Ignore `window_days` (`7|14|30`) When Loading Baseline Revenue, Orders, Units & Observed Days
- **Exact Locations**:
  - `services/api/app/modules/recommendations/decision_service.py:240, 374-383, 485-512`
  - `services/api/app/modules/simulation/service.py:1980-2016`
- **Reproduction Conditions**: Create a `DecisionProposal` (`POST /api/v1/decisions/proposals` with `window_days=7`) or hand off a `7`-day `SimulationStudy` (`POST /api/v1/simulation/studies/{id}/propose-decision`) on a dataset spanning 365+ days.
- **Expected Business Invariant**: A `7`-day (or `14`/`30`-day) proposal's `DecisionEvidenceBundle` (`baseline_revenue_vnd`, `baseline_orders_count`, `baseline_units_sold`, `observed_days`) must aggregate only the trailing `window_days` window ending at the dataset's max date, matching the horizon of `target_revenue_vnd` and `projected_delta_vnd`.
- **Actual Code Behavior**: `decision_service.py:374-383` and `simulation/service.py:1980-1988` call `load_scenario_baseline_context(..., start_date=None, end_date=None)`, loading **all-time cumulative totals** across the entire multi-year Gold dataset while stamping `window_days=7` onto `DecisionEvidenceBundle` (`line 507`). This misstates multi-year revenue as 7-day baseline revenue, prevents `observed_days < window_days` data-completeness penalties (`line 214`) from ever triggering, and compares all-time revenue against single-period `target_revenue_vnd` (`line 240`), corrupting `impact_score`, `confidence_score`, and `composite_priority_score`.

---

### `F-06` [`P1` — Replenishment Conservation & Budget State] `REPLENISH-34` `adjust_replenishment_plan` Allows Over-Allocating Shared Donor Surplus Across Destination Stores & Leaves `budget_deferred_lines_count` Stale
- **Exact Locations**: `services/api/app/modules/replenishment/service.py:1284-1289, 2925-2940, 2984-3007, 3186-3194`.
- **Reproduction Conditions**:
  1. Create a multi-store `ReplenishmentPlan` (`scope_mode="CHAIN_SKU"` or all stores) where Central Warehouse has `10` units of donor surplus for SKU `P1`: Store A gets `donor_surplus_available_qty=10, recommended_transfer_qty=6`, and Store B gets `donor_surplus_available_qty=4, recommended_transfer_qty=4` (total `10`).
  2. Call `POST /api/v1/replenishment/plans/{plan_id}/adjust` setting Store A's `recommended_transfer_qty = 10` (leaving Store B at `4`).
- **Expected Business Invariant**: Cumulative `recommended_transfer_qty` across all plan lines sharing `(donor_location_id, product_id)` must never exceed the donor's total surplus above its safety/reorder floor (`10` units), and `plan.budget_deferred_lines_count` must match the updated lines.
- **Actual Code Behavior**:
  - `adjust_replenishment_plan` (`lines 2933-2938`) only checks `q_trf > int(ln.donor_surplus_available_qty or 0)` per individual line (`10 <= 10` passes for Store A while Store B keeps `4`), committing a `14`-unit transfer plan from a `10`-unit surplus pool! When `create-drafts` is later called (`lines 3186-3194`), `_create_drafts_in_tx` only checks `req_q <= sellable_now` (not `surplus`), either cannibalizing Central Warehouse's safety stock / reorder point or failing mid-execution.
  - At `lines 2984-3007`, adjusting `recommended_buy_qty` mutates `ln.eligibility_status` to/from `"BUDGET_DEFERRED"` without recalculating `plan.budget_deferred_lines_count`.

---

### `F-07` [`P1` — Promotion Rules & POS Attribution] `MARKETING-62` POS Redemption Skips Product/Category Targets, Customer Segment & Max-Discount Cap; Preview Hardcodes Segment Rules & `EXCLUSIVE_NO_STACK`
- **Exact Locations**:
  - `services/api/app/modules/marketing/service.py:759-915` (`record_operational_sale_campaign_redemption_in_tx`)
  - `services/api/app/modules/marketing/service.py:1003-1028, 1249-1262, 1491-1505` (`preview_marketing_discount`)
- **Reproduction Conditions**:
  1. Create an `ACTIVE` campaign `VIP_COFFEE` with `target_scope_mode="PRODUCT"` (targeting `SKU-COFFEE`, `min_quantity=2`), `target_customer_segment="AT_RISK"`, `max_discount_amount_vnd=50000`, `conflict_policy="EXCLUSIVE_NO_STACK"`, `priority_rank=1`.
  2. **Case A (Preview)**: Run `POST /api/v1/marketing/preview-discount` with an `AT_RISK` customer buying 2 `SKU-COFFEE`.
  3. **Case B (POS Confirm)**: Confirm a POS sale (`POST /api/v1/sales/operational-orders/{id}/confirm`) for an `ANONYMOUS` customer buying 1 `SKU-TEA` with manual order discount `200,000 VND` and `external_campaign_code="VIP_COFFEE"`.
- **Expected Business Invariant**:
  - Preview and POS confirmation must enforce the same eligibility rules (`target_scope_mode`, `min_quantity`, `target_customer_segment` aligned with `CUSTOMER-38` RFM segments, and `max_discount_amount_vnd`), and `EXCLUSIVE_NO_STACK` must enforce priority/exclusivity distinct from `BEST_DISCOUNT_WINS`.
- **Actual Code Behavior**:
  - **Case A**: `preview_marketing_discount` (`lines 1013-1028`) derives `customer_segment_code` solely from `CustomerOrderLink` row count (`>=4 -> CHAMPIONS`, `>=2 -> LOYAL`, `==1 -> NEW_PROMISING`), **never producing `REGULAR`, `AT_RISK`, or `HIBERNATING`** (even though `filter_options.customer_segments` at `line 2746` offers all `SEGMENT_META_VI` segments!). Any campaign targeting `AT_RISK`, `HIBERNATING`, or `REGULAR` permanently fails eligibility (`0%` match) in preview. Also, `EXCLUSIVE_NO_STACK` (`lines 1492-1498`) sorts by `(-candidate_discount_vnd, priority_rank)` — **identical** to `BEST_DISCOUNT_WINS` (`lines 1500-1505`), ignoring higher-priority exclusivity when another promo has a larger discount.
  - **Case B**: `record_operational_sale_campaign_redemption_in_tx` (`lines 785-915`) doesn't even `selectinload(MarketingCampaign.targets)` and **never checks `target_scope_mode`, `targets`, `target_customer_segment`, or `max_discount_amount_vnd`**. It accepts the anonymous `SKU-TEA` sale, increments `redeemed_orders_count`, and attributes the full `200,000 VND` manual discount (`line 895`) against `VIP_COFFEE`.

---

### `F-08` [`P1` — Causal & Statistical Validity] `CAUSAL-64` `DID_PANEL_CLUSTER`, Unit-DiD Fallback, Secondary/Subgroup Estimators, and CUPED Have Concrete Statistical Defects
- **Exact Locations**: `services/api/app/modules/experiments/service.py:528, 658-685, 1751-1799, 1997-1998, 2049-2050, 2124, 2236-2277, 2504-2513`.
- **Reproduction Conditions**:
  1. Create a `DIFFERENCE_IN_DIFFERENCES` study (`primary_outcome_metric="UNITS_SOLD"`, `secondary_metrics=["NET_REVENUE_AFTER_RETURNS_VND"]`), import a store panel via `BUILD_OBSERVATIONAL_STORE_PANEL` (or explicit customer units without `observed_date`), and call `POST /api/v1/experiments/{id}/analyze`.
  2. Create a `RANDOMIZED_AB` study with `primary_outcome_metric="VERIFIED_GROSS_PROFIT_VND"` where unit #0 has `post_verified_gross_profit_vnd = None` and remaining units have valid values, then run `/analyze`.
- **Expected Business / Statistical Invariant**:
  - `DID_PANEL_CLUSTER` (`Hồi quy chênh lệch kép hai chiều sai số chuẩn vững`) must include store + day fixed effects, cluster standard errors by store, include zero-sale store-days in balanced panels, and net customer returns when computing `NET_REVENUE_AFTER_RETURNS_VND`.
  - Secondary metrics & CATEs must use a design-consistent estimator (DiD / AIPW), and CUPED must pair each unit's own `Y_i` with its own `X_i`.
- **Actual Code Behavior**:
  1. **Unclustered 4-Cell Difference-in-Means Masquerading as Cluster-Robust TWFE DiD**: `lines 2236-2253` compute `(mean(t_post) - mean(t_pre)) - (mean(c_post) - mean(c_pre))` with independent 4-cell variance `var(t_post)/N + ...` and `df = N_obs - 4` — zero store FEs, zero day FEs, and zero cluster-robust covariance. Meanwhile `BUILD_OBSERVATIONAL_STORE_PANEL` (`lines 1751-1799`) omits zero-sale store-days and ignores `OperationalSaleOrder` & `SalesCustomerReturn` (`post_returned_vnd = 0`).
  2. **Unit-DiD Fallback Ignores `prim_metric` & Can Crash (`ZeroDivisionError`)**: When `len(panel_units) < 8` (`lines 2261-2277`), DiD hardcodes `post_net_revenue_vnd - pre_net_revenue_vnd` even when `prim_metric` is `UNITS_SOLD` or `CONVERSION_RATE`, hardcodes `parallel_trends_passed = True`, and omits sample-size guards (if `nt == 0` or `nc == 0`, `_welch_two_sample_stats` at `line 528` divides `vt / nt` -> `ZeroDivisionError`).
  3. **Secondary Metrics & Subgroup CATEs Pool Pre+Post Rows in DiD and Ignore IPW in AIPW**: `lines 2505-2512` and `673-684` run raw `_welch_two_sample_stats` across **all** `t_units` vs `c_units`. In store-panel DiD, `t_units` contains both pre-period and post-period daily rows (both stored in `post_net_revenue_vnd` at `line 1791`!), so `secondary_effects` compares `mean(T_pre + T_post)` vs `mean(C_pre + C_post)` instead of DiD; in `PROPENSITY_DOUBLY_ROBUST`, secondary/subgroup estimates are completely unweighted.
  4. **CUPED Covariate Misalignment**: `line 1997` filters `yt_list` to non-null `prim_metric` (`len = nt`), but `line 2049` slices `xt_pre = [u.pre_net_revenue_vnd for u in t_units[:nt]]`, pairing unit `k`'s post profit with unit `k-1`'s pre-period revenue whenever an earlier unit has `post_verified_gross_profit_vnd = None`.

---

### `F-09` [`P1` — Privacy / ABAC / Consent Governance] `CUSTOMER-38` Leaks Unmasked PII Without ABAC/Audit When `mask_pii_by_default=False` (and `address_region` Always); `RECOMMEND-63` & `CAUSAL-64` Violate Explicit Opt-In Consent
- **Exact Locations**:
  - `services/api/app/modules/customers/router.py:139-170, 221-238`
  - `services/api/app/modules/customers/service.py:1772-1781, 2017-2025, 2090-2125, 2195-2200`
  - `apps/web/src/components/customers/customer-detail-drawer.tsx:492-498, 575-580`
  - `services/api/app/modules/product_recommender/service.py:447-458, 560-567, 847-853, 1470, 2242`
  - `services/api/app/modules/experiments/service.py:1494-1498`
- **Reproduction Conditions**:
  1. Admin sets `mask_pii_by_default = False` via `PUT /api/v1/customers/privacy-policy`, then a manager calls `GET /api/v1/customers` or opens Customer Detail Drawer (`reveal_pii=false`). Or keep `mask_pii_by_default = True` and call `GET /api/v1/customers/{id}?reveal_pii=false` as a user with `customers:view_pii`.
  2. Create a customer with default `consent_status="UNKNOWN_LEGACY"` (or opt a customer out via `OPT_OUT_ANALYTICS`) and run `POST /api/v1/product-recommender/personalized-suggestions` or `POST /api/v1/experiments/{id}/assign-customers`.
- **Expected Business Invariant**:
  - Unmasking `SENSITIVE_PII` must always pass `enforce_abac_access(resource_domain="SENSITIVE_PII")`, write `PII_REVEALED` / central privacy audit logs, and display `"Đang hiển thị rõ"` in the UI.
  - Personalized recommendations and customer experiment assignments must require `consent_status == "ANALYTICS_OPT_IN"`, and `OPTED_OUT` customers must not have longitudinal cross-basket histories tracked in collaborative filtering.
- **Actual Code Behavior**:
  1. When `mask_pii_by_default=False`, `GET /api/v1/customers` and `GET /api/v1/customers/{id}?reveal_pii=false` return plaintext `full_name`, `phone`, and `email` in bulk while **skipping** `enforce_abac_access` (`router.py:221` only runs `if reveal_pii:`), recording **zero** `PII_REVEALED` audit events (`service.py:2102` only logs when `reveal_pii=True`), and setting `pii_revealed=False` so `customer-detail-drawer.tsx:495-497` displays badge **"Đang che giấu bảo vệ"** directly above plaintext phone/email! Furthermore, `address_region_display` (`service.py:2200`) is always returned unmasked whenever `can_view_pii` is true, even when `mask_pii_by_default=True` and `reveal_pii=False`.
  2. Both `RECOMMEND-63` (`service.py:1470, 2242`) and `CAUSAL-64` (`service.py:1497`) check `consent_status != "OPTED_OUT"` rather than `consent_status == "ANALYTICS_OPT_IN"`, treating `UNKNOWN_LEGACY` profiles as opted-in. Worse, `_load_unified_baskets` (`product_recommender/service.py:447-458, 560-567`) attaches `customer_db_id` without checking `consent_status` or `privacy_status`, so `_build_item_knn_similarity` (`lines 847-853`) groups all historical orders of `OPTED_OUT` customers into longitudinal user-session vectors (`session_key = int(b.customer_db_id)`).

---

### `F-10` [`P2` — Cross-Module Data Consistency] Posted `FINANCE-31` Customer Returns Never Reconcile Back to `SalesOrder` or Analytical Gold Parquet
- **Exact Locations**: `services/api/app/modules/sales/operational_service.py:1972-2076` vs `services/api/app/modules/finance/service.py:949-1264`.
- **Reproduction Conditions**: Confirm a POS sale of `10` units (`1,000,000 VND`), wait for `SalesPublishJob` to publish Gold, then post a `100%` customer return (`POST /api/v1/finance/returns`). Compare `/api/v1/finance/profitability` against `/api/v1/metrics/query`, `/api/v1/analytics/overview`, `/api/v1/reports/preview`, and `/api/v1/replenishment/preview`.
- **Expected Business Invariant**: Analytical revenue/units/demand spine must either net posted customer returns or republish adjusted `SalesOrder` / Gold datasets so analytics, reports, ML demand forecasts, and replenishment do not treat returned goods as sold demand.
- **Actual Code Behavior**: `create_customer_return` updates `SalesCustomerReturn` and `StockBalance` only; `SalesOrder`, `SalesOrderItem`, Silver `valid_sales.parquet`, and Gold Parquet snapshots remain permanently at `1,000,000 VND` and `10` units sold.

---

### `F-11` [`P2` — Stock Ledger & Frontend KPI Mismatch] Contradictory `total_owned_units` & `in_transit` Formulas Across Backend Endpoints and False Formula Caption in `InventoryView`
- **Exact Locations**:
  - `services/api/app/modules/inventory/service.py:1078` (`get_stock_reconciliation`), `1135` (`_balance_to_row`), `1239` (`get_inventory_workspace`), `3173, 3362-3363` (`get_dashboard_inventory_overview_summary`)
  - `apps/web/src/components/inventory/inventory-view.tsx:336-358`
- **Reproduction Conditions**: Dispatch `20` units from Store A (`on_hand=100 -> 80, outbound_in_transit=20, inbound_in_transit=0`) to Store B (`on_hand=50, inbound_in_transit=20, outbound_in_transit=0`). View `/inventory` and `/dashboard` as a user scoped to Store A (or Store B).
- **Expected Business Invariant**: Ownership of in-transit stock must follow one consistent accounting convention across `workspace`, `reconcile`, `overview-summary`, and UI KPI cards.
- **Actual Code Behavior**:
  - `workspace` (`line 1239`) and `_balance_to_row` (`line 1135`) compute `owned = on_hand + outbound_in_transit` (sender owns in-transit stock: Store A = `100`, Store B = `50`).
  - `reconcile` (`line 1078`) computes `total_owned_units = tot_on_hand + tot_in_tr` (receiver owns in-transit stock: Store A = `80`, Store B = `70`).
  - `overview-summary` (`lines 3173, 3362`) reports `tot_in_tr` whenever `location_id` is passed or user is `SCOPED`, so Store A's overview shows `total_in_transit_units = 0` alongside `in_transit_transfers_count = 1`!
  - In `inventory-view.tsx:336-358`, KPI Card 2 renders `workspace.total_inbound_in_transit_units` (`0` at Store A, `20` at Store B) while KPI Card 3 renders `workspace.total_owned_units` (`100` at Store A, `50` at Store B) with the caption `"Bằng tồn tại quầy cộng hàng đang vận chuyển"` — visibly failing basic addition (`80 + 0 != 100` at Store A; `50 + 20 != 50` at Store B).

---

### `F-12` [`P2` — Scenario Math & Stale Governance Locks] `SCENARIO-37` `price_sensitivity_series` Ignores `USER_DECLARED_RATIO` & Both `SCENARIO-37` and `DECISION-50` Still Claim Stock/COGS/Purchasing/Marketing Are Unimplemented
- **Exact Locations**:
  - `services/api/app/modules/scenarios/engine.py:69-87, 137-141, 373-381`
  - `services/api/app/modules/recommendations/decision_schemas.py:21-26, 206-211` & `decision_service.py:322-324, 530-537`
- **Reproduction Conditions**:
  1. Run `POST /api/v1/scenarios/preview` with `volume_mode="USER_DECLARED_RATIO"` and `declared_price_volume_ratio="-1.5"`, then inspect `computation.price_sensitivity_series`.
  2. Inspect `capability_locks` on `/scenarios` or try creating an executable `STOCK_REPLENISHMENT_ADVISORY` / `PROMOTION_CAMPAIGN_ADVISORY` proposal on `/decisions`.
- **Expected Business Invariant**: When `volume_mode == "USER_DECLARED_RATIO"`, sweeping price `-30%..+30%` must apply `declared_price_volume_ratio` (`p_step * ratio`); capability metadata should reflect implemented `STOCK-28`, `PURCHASE-29`, `FINANCE-31`, `REPLENISH-34`, and `MARKETING-62` modules.
- **Actual Code Behavior**: `engine.py:373-381` only adjusts `v_eff` when `volume_mode == "OBSERVED_RATIO"`, holding volume constant across all price steps when `USER_DECLARED_RATIO` is active; both modules still emit hardcoded warnings/locks stating supplier lead time/MOQ, COGS, stock ledger, and promotion campaigns do not exist in the system.

---

### `F-13` [`P2` — Ingestion Security] `IMPORT-43` Incomplete Spreadsheet Formula-Injection Defense on Sales CSV & XLSX Imports
- **Exact Locations**: `services/api/app/modules/sales/parser.py:683-687` & `services/api/app/modules/sales/xlsx_parser.py:367`.
- **Reproduction Conditions**: Upload a sales CSV containing `product_name="+cmd|' /C calc'!A0"` or `@SUM(1,1)` (or an `.xlsx` string cell starting with `+`, `-`, or `@`) to `POST /api/v1/sales/imports/preview`.
- **Expected Business Invariant**: Prompt `07 IMPORT-43` requires formula-injection defense across all four spreadsheet trigger prefixes (`=`, `+`, `-`, `@`) on untrusted text fields.
- **Actual Code Behavior**: `sales/parser.py` performs no formula-prefix check on text columns at all, and `xlsx_parser.py:367` only checks `s_strip.startswith("=")` on string cells (missing `+`, `-`, `@`, though downstream `REPORT-46` exports do escape them).

---

### `F-14` [`P2` — Analytics Drill-Down Contract Mismatch] `ANALYTICS-32` Category Drill-Down to `/sales` Returns Empty/Wrong Orders & Multi-Channel Store Drill-Down Drops Secondary Channels
- **Exact Locations**: `services/api/app/modules/analytics/deep_service.py:534, 593-596, 973-976` vs `services/api/app/modules/sales/repository.py:277-294`.
- **Reproduction Conditions**: On `/analytics`, click a category drill-down link (navigates to `/sales?start_date=...&q=<category_name>`) or click a store drill-down for a branch mapped to 2 verified channels (e.g. `POS` + `Grab`).
- **Expected Business Invariant**: Drill-down order lists on `/sales` must match the exact category or full set of store channels aggregated on `/analytics`.
- **Actual Code Behavior**: `SalesRepository.list_orders` (`repository.py:277-294`) filters `q` against `external_order_id`, `product_id`, and `product_name` only — **never `SalesOrderItem.category`** — so category drill-downs return `0` orders (unless a product name happens to contain the category string). Store drill-down (`deep_service.py:534, 593`) passes `channel = b.channels[0]`, silently dropping all orders from any 2nd/3rd channel mapped to that store.

---

### `F-15` [`P2` — Marketing Research Facts & Campaign PATCH] `MARKETING-62` Research Facts Violate `PRODUCT-57` Price Precedence & Leak Current Price Backwards; `PATCH /campaigns/{id}` Wipes Existing Scopes
- **Exact Locations**: `services/api/app/modules/marketing/service.py:3124-3159, 3652-3668, 3786-3796`.
- **Reproduction Conditions**:
  1. Create a `LOCATION` price list (`effective_from=2026-11-01`, `45,000 VND`) and a `GLOBAL` price list (`effective_from=2026-11-02`, `50,000 VND`), change base `Product.selling_price` on `2026-11-15` to `60,000 VND`, and call `GET /api/v1/marketing/research-facts`.
  2. Send `PATCH /api/v1/marketing/campaigns/{id}` with `{"location_scope_mode": "SELECTED_LOCATIONS"}` (omitting `location_ids`) on a campaign that already has saved locations.
- **Expected Business Invariant**: `effective_list_price_vnd` on `f_date` must follow `LOCATION > CHANNEL > GLOBAL` (`priority_rank ASC`), `catalog_base_price_vnd` must not leak future base-price edits onto earlier dates, and partial `PATCH` must preserve existing child collections when omitted.
- **Actual Code Behavior**: `pl_items` (`line 3659`) is sorted solely by `effective_from DESC` and skips `CHANNEL` scope, so `GLOBAL` overrides `LOCATION` (`line 3793`); `catalog_base_price_vnd` (`line 3786`) always stamps today's `p_obj.selling_price` across historical dates; `update_marketing_campaign` (`lines 3126, 3144`) defaults omitted `location_ids`/`targets` to `[]`, wiping existing rows or throwing a validation error.

---

### `F-16` [`P2` — Catalog Pricing & Schema Validation] `PRODUCT-57` Allows Overlapping Active Price Lists of Same Scope & Contradicts `'/'` in `external_product_id`
- **Exact Locations**: `services/api/app/modules/products/service.py:1930-1950`; `services/api/app/modules/products/schemas.py:49, 168-171`.
- **Reproduction Conditions**:
  1. Create two active `GLOBAL` price lists with identical `priority_rank=100` and add overlapping date ranges for SKU `SP-001`.
  2. Submit `external_product_id="SKU/01"` to `POST /api/v1/products`.
- **Expected Business Invariant**: Overlapping effective-date ranges for the same `(product, variant, scope_type, location, channel, priority_rank)` must be rejected across all active price lists; validation error copy must match regex rules.
- **Actual Code Behavior**: `upsert_price_list_item` (`lines 1930-1950`) checks `ProductPriceListItem.price_list_id == pl.id` only, allowing ambiguous overlapping active price lists of identical scope/priority; `schemas.py:170` tells users `'/'` is allowed while `_EXTERNAL_ID_PATTERN` (`line 49`) rejects `'/'`.

---

### `F-17` [`P3` — Minor Metric, Simulation, Protocol & UI Formatter Edge Cases]
- **Exact Locations & Behaviors**:
  1. **`METRIC-41` (`services/api/app/modules/metrics/schemas.py:106-116`, `service.py:219-221, 563-595`)**: `MetricQueryRequest` (`extra="forbid"`) has no `snapshot_id` input field for historical snapshot pinning; `channel` SQL predicate omits `TRIM()`; `total_records == 0` sets `ZERO_CURRENT` before checking `PARTIAL_COVERAGE` when the requested current window lies outside dataset date bounds.
  2. **`SIMULATION-66` (`services/api/app/modules/simulation/engine.py:668`, `apps/web/src/components/scenarios/simulation-optimization-panels.tsx:350, 375`, `apps/web/src/lib/api/client.ts:6480-6493`, `apps/web/src/components/customers/customer-detail-drawer.tsx:191-201`)**:
     - `engine.py:668`: `downside_prob_vs_reference_pct` returns `0.0` whenever `ref_val <= 0` (`else 0.0`), understating downside probability on break-even (`0`) or negative reference baselines.
     - `simulation-optimization-panels.tsx:350, 375`: `loadSavedStudy` hardcodes `data_classification: "DEMO_SYNTHETIC_DATA"` in client preview state instead of preserving `detail.study.data_classification`.
     - `client.ts:6480-6493`: `deleteSimulationStudy` omits `handleCentralizedAuthRedirect(response.status, errorCode)`.
     - `customer-detail-drawer.tsx:191-201`: `handleToggleRevealPii` does not populate `editFullName`/`editPhone`/`editEmail`/`editRegion` after revealing PII (unlike `loadDetail` at `lines 123-131`).
  3. **`CAUSAL-64` (`services/api/app/modules/experiments/service.py:190, 1363-1391`)**: `append_protocol_version` omits `required_sample_per_arm` calculation (leaving `None` on protocol versions `v >= 2`), and `_active_gold_snapshot_id` reads `settings.sales_default_namespace` instead of `resolve_sales_source_profile(settings).source_namespace`.
  4. **Frontend Compact Currency Formatter (`apps/web/src/lib/formatters/retail.ts:26-41`)**: `formatCompactVnd(amount)` checks `amount >= 1_000_000_000` / `amount >= 1_000_000` / `amount >= 1_000` without `Math.abs(amount)`, so negative millions/billions (e.g., negative scenario deltas or downside VaR/CVaR in `SCENARIO-37` / `SIMULATION-66`) render uncompacted (`-2.500.000` instead of `-2,5 tr`).
