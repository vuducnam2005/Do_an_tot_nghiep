# VERIFY-45 — Backend / Contract & Security / Isolation QA Report

**Scope Audited (Read-Only, Zero Edits, Zero Secret Disclosure):**
- **Prompts:** `01 BASE-40`, `05 ORG-45`, `08 SOURCE-44`, `09 JOBS-58`, `10 LAKE-59`, `11 QUALITY-42`, `37 AUDIT-67`, `39 IDENTITY-68`, `40 TENANT-69`, `41 SAAS-70`, `42 CONNECT-71`, `43 LAKE-72`.
- **Cross-Cutting Surfaces:** `services/api/app/core/errors.py`, `services/api/app/modules/auth/dependencies.py`, `services/api/app/modules/tenant/context.py`, `services/api/app/modules/audit/{backup.py,redaction.py,writer.py}`, `services/api/migrations/versions/20261127_0037_create_central_audit_privacy_backup_tables.py`, `apps/web/src/lib/auth/bff.ts`, `apps/web/src/app/api/v1/[...path]/route.ts`, and `apps/web/src/lib/api/client.ts` (445 client functions cross-checked against 460 `/api/v1/*` FastAPI route operations and 279 static + 147 dynamic BFF rules).

---

## Section A — Per-Prompt Implementation & Behavioral Audit

### Summary Matrix

| Prompt | Code | Status | Route Count | Key Verdict & Honest External / Isolation Notes |
| :--- | :--- | :---: | :---: | :--- |
| **01** | `BASE-40` | **IMPLEMENTED** | Foundation (`4` core lakehouse status/gold routes + baseline) | `probe_operational_db_status` (`READY`/`SCHEMA_NOT_READY`/`UNAVAILABLE`/`NOT_CONFIGURED`), `GoldDuckDbAnalyticsRepository` fail-closed (no silent CSV fallback when Gold manifest exists), `UNVERIFIED_LLM_OUTPUT` preserved. Note: legacy `/lakehouse/gold/*` lacks `ORG-45` branch scope (`F-05`). |
| **05** | `ORG-45` | **PARTIAL** | `12` ops (`9` paths) | Full 3NF org profile, locations, operating calendar, legacy channel mappings, user location memberships, `UserLocationScope` helper, and `/organization` UI implemented. Partial due to missing `TENANT-69` binding/`max_locations` quota wiring (`F-04`) and `SCOPED` leaks on channel-mappings/location create (`F-05`). |
| **08** | `SOURCE-44` | **IMPLEMENTED** | `9` ops (`7` paths) | Registry for `CSV_UPLOAD`, `SFTP_PULL`, `HTTP_REST_PULL`, `ERP_POS_GENERIC`, `WEBHOOK_PUSH`; CTR-HMAC-SHA256 secret encryption (`rdai_enc_v1:`), SSRF/redirect/private-IP blocking, HMAC webhook replay/skew guard, sync runs, `/sources` UI. Minor tenant/key-scope edge cases in `F-08`. |
| **09** | `JOBS-58` | **PARTIAL** | `11` ops (`9` paths) | Unified `PlatformJob` + `SalesImportJob` queue, leases, exponential backoff, `JobSchedule`, `NamespaceIngestionPolicy` watermark + audited reopen, `/jobs` UI. Partial due to missing `TENANT-69` isolation on schedules, `SalesImportJob`, watermark policy, and scheduled worker dispatch (`F-03`). |
| **10** | `LAKE-59` | **PARTIAL** | `9` ops (`8` paths) | Medallion dictionary (`DATASET_DICTIONARY`), `/catalog`, `/lineage`, `/snapshots`, pinned DuckDB `/as-of` time-travel, advisory-locked atomic `/activate` with SHA-256 + invariant check + rollback + `SOURCE_MISMATCH` forecast alignment, retention dry-run/cleanup keeping Bronze immutable. Partial due to `SCOPED` company-total leaks (`F-05`) and shared-namespace tenant gap (`F-04`). |
| **11** | `QUALITY-42` | **PARTIAL** | `7` ops (`7` paths) | Same-batch weighted quality score, halted-batch alert, DuckDB column profiling (outliers flagged, never auto-deleted), freshness SLA policy, versioned `DataContractVersion` approval + Silver pre-publish enforcement, human-reviewed `QualitySuggestionDraft` (`UNVERIFIED_LLM_OUTPUT` when AI used). Partial due to missing `TENANT-69` isolation (`F-04`) and `SCOPED` aggregate exposure (`F-05`). |
| **37** | `AUDIT-67` | **PARTIAL** | `11` ops (`11` paths) | `central_audit_events` + PostgreSQL `prevent_central_audit_mutation` trigger + `pg_advisory_xact_lock` SHA-256 chain, deterministic PII/secret/DSN/IP redaction, access reviews, threat matrix, REPEATABLE READ backup + encrypted `auth_partition.enc`. Partial due to `OPERATIONAL_NO_AUTH` (`include_auth_partition=False`) isolated restore `500` FK stub gap (`F-07`) and shared-namespace tenant gap (`F-04`). |
| **39** | `IDENTITY-68` | **PARTIAL** | `23` ops (`22` paths across `/auth` & `/identity`) | Self-profile, anti-enumeration recovery handoff, policy-gated self-registration (`viewer`/`analyst`), pure-Python RFC 6238 TOTP MFA + 8 one-time recovery codes + step replay guard, OIDC PKCE (`google`/`microsoft`) failing closed `503` when unconfigured, ABAC evaluator. Partial due to `decide_access_request` `LOCATION_SCOPE` `500` crash + incomplete revocation (`F-01`) and unenforced `require_mfa_for_roles` / partial `enforce_abac_access` (`F-06`). |
| **40** | `TENANT-69` | **PARTIAL** | `13` ops (`12` paths) | `TenantOrganization`, `TenantWorkspace`, `TenantMembership`, `TenantQuota`, `TenantResourceBinding`, global header/query spoof guard (`401`/`403` + audit), portability ZIP export, retention run, `CROSS_ORG_AUDITOR` summary. Partial because `TenantExecutionContext`/`TenantResourceBinding` is only wired into 8 modules and omitted from `organization`, `lakehouse`, `quality`, `audit`, etc. (`F-04`), plus `tier` escalation in `update_tenant` (`F-02`). |
| **41** | `SAAS-70` | **PARTIAL** | `10` ops (`10` paths across `/saas` & `/billing`) | Seeded plans (`STARTER`, `GROWTH`, `ENTERPRISE`), capabilities, subscription change, metered usage & `ISSUED_AWAITING_PROVIDER` invoices (DB `CheckConstraint` prevents fake `PAID`), HMAC billing webhook failing closed (`403`/`401`), branding & HTTPS/DNS policy check. Partial due to `PATCH /tenant/admin/tenants/{id}` tier bypass (`F-02`), partial `assert_tenant_entitlement` enforcement (`F-02`), and `saas:view` tenant-role / shared-namespace usage leak (`F-08`). |
| **42** | `CONNECT-71` | **IMPLEMENTED** | `12` ops (`12` paths) | Connector SDK (`POSTGRES_INCREMENTAL`, `MYSQL_INCREMENTAL`, `SQLSERVER_INCREMENTAL`, `REST_PAGINATED`, `GRAPHQL_CURSOR`, `SFTP_DROPZONE`, `WEBHOOK_SIGNED`, `POSTGRES_CDC`), read-only tx + identifier regex, schema drift snapshots, reconciliation, DLQ replay, scoped `rdai_live_*` machine keys. Honest `OPTIONAL_DRIVER_MISSING` -> `503` when `pymysql`/`pyodbc` absent. Minor tenant/scoped-key edge cases in `F-08`. |
| **43** | `LAKE-72` | **PARTIAL** | `9` ops (`9` paths) | Live runtime pin/extension probe, `LOCAL_DUCKDB_PARQUET` vs `ISOLATED_ICEBERG_REST_S3` (`CheckConstraint` + fail-closed `503` on unprovisioned Iceberg activation), versioned multi-source semantics, schema evolution compatibility gate, non-destructive partitioned compaction, shadow parity / staged backfill / rollback, restore evidence. Partial due to `SCOPED` monthly revenue leak (`F-05`) and shared-namespace tenant gap (`F-04`). |

---

### Detailed Per-Prompt Breakdown (`01, 05, 08, 09, 10, 11, 37, 39, 40, 41, 42, 43`)

#### 1. `01-BASE-40` — Truthful Baseline Alignment
- **`implementation_status`:** `IMPLEMENTED`
- **`implementation_paths`:**
  - Docs/Baseline: `AGENTS.md`, `docs/PROJECT_STATUS.md`, `docs/ARCHITECTURE.md`, `docs/DATA_GOVERNANCE.md`, `docs/UNCONFIRMED_REQUIREMENTS.md`, `docs/orchestration/handovers/BASE-40.md`
  - Backend: `services/api/app/modules/analytics/repository.py`, `services/api/app/modules/analytics/lakehouse_router.py`, `services/api/app/ai/guardrails/validator.py`, `services/api/app/main.py`
  - Frontend: `apps/web/src/lib/auth/bff.ts`, `apps/web/src/app/api/v1/[...path]/route.ts`, `apps/web/src/lib/plain-language.ts`
- **`exposed_routes`:**
  - `GET /health`, `GET /api/v1/lakehouse/status`, `GET /api/v1/lakehouse/gold/daily-revenue`, `GET /api/v1/lakehouse/gold/products`, `GET /api/v1/lakehouse/quality/latest` (plus baseline `/api/v1/*` contract)
- **`related_tests`:**
  - `services/api/tests/test_lakehouse_operational_status.py`, `services/api/tests/test_dashboard_api.py`, `services/api/tests/ai/test_ai_insights.py`, `apps/web/tests/unit/auth-bff.test.mjs`, `apps/web/tests/unit/plain-language.test.mjs`
- **Behavioral & Honest Gap Notes:**
  - `probe_operational_db_status` (`analytics/repository.py:800-820`) executes a read-only `to_regclass(...)` probe and returns `NOT_CONFIGURED`, `READY`, `SCHEMA_NOT_READY`, or `UNAVAILABLE` without leaking DSNs.
  - `resolve_analytics_repository` (`analytics/repository.py:790-792`) never silently falls back to demo CSV once `published_gold_manifest.json` exists.
  - `validate_provider_answer` (`ai/guardrails/validator.py:23-28`) honestly checks non-empty/length bounds while keeping `UNVERIFIED_LLM_OUTPUT` disclaimers (`validator.py:31-49`). Runtime dataset remains `DEMO_SYNTHETIC_DATA` (`REAL_DATA` not yet confirmed by an enterprise).

#### 2. `05-ORG-45` — Multi-Branch Hierarchy, Store Scope & Channel Mapping
- **`implementation_status`:** `PARTIAL`
- **`implementation_paths`:**
  - Backend & Migration: `services/api/app/modules/organization/{models.py,schemas.py,access.py,service.py,router.py}`, `services/api/migrations/versions/20261124_0007_create_organization_locations_tables.py`
  - Frontend: `apps/web/src/app/organization/{layout.tsx,page.tsx}`, `apps/web/src/components/organization/organization-view.tsx`, `apps/web/src/components/dashboard/branch-performance-card.tsx`, `apps/web/src/types/organization.ts`
- **`exposed_routes`:**
  - `GET|PATCH /api/v1/org/profile`, `GET|POST /api/v1/org/locations`, `PATCH /api/v1/org/locations/{location_id}`, `GET /api/v1/org/calendar`, `PUT /api/v1/org/calendar/days`, `DELETE /api/v1/org/calendar/days/{calendar_id}`, `GET /api/v1/org/channel-mappings`, `PUT /api/v1/org/channel-mappings/{mapping_id}`, `GET /api/v1/org/memberships`, `PUT /api/v1/org/memberships/{user_id}`, `GET|PUT /api/v1/org/preference`, `GET /api/v1/org/branch-performance`
- **`related_tests`:**
  - `services/api/tests/organization/test_org_locations_and_access.py`
- **Behavioral & Honest Gap Notes:**
  - `UserLocationScope` (`organization/access.py:55-145`) enforces deny-by-default (`allowed_location_ids=()`) when `location_access_mode="SCOPED"` and no active `UserLocationMembership` exists; legacy `sales.channel` is honestly mapped via `OrgChannelLocationMapping` (`confidence_basis="LEGACY_CHANNEL_NOT_STORE"`).
  - **Gaps:** `organization/service.py` is not wired to `TENANT-69` (`TenantResourceBinding` for `LOCATION` is never inserted, leaving `max_locations` quota unenforced — see `F-04`), and `GET|PUT /org/channel-mappings*` + `POST /org/locations` miss `SCOPED` branch checks (see `F-05`).

#### 3. `08-SOURCE-44` — Multi-Source Connector Registry, Webhook HMAC & Secret Vault
- **`implementation_status`:** `IMPLEMENTED`
- **`implementation_paths`:**
  - Backend & Migration: `services/api/app/modules/sources/{models.py,schemas.py,security.py,connector.py,service.py,router.py}`, `services/api/migrations/versions/20261124_0008_create_data_sources_and_sync_tables.py`
  - Frontend: `apps/web/src/app/sources/{layout.tsx,page.tsx}`, `apps/web/src/components/sources/sources-view.tsx`, `apps/web/src/components/dashboard/source-sync-card.tsx`
- **`exposed_routes`:**
  - `GET|POST /api/v1/sources`, `PATCH /api/v1/sources/{source_id}`, `POST /api/v1/sources/{source_id}/test-connection`, `POST /api/v1/sources/{source_id}/sync`, `GET /api/v1/sources/{source_id}/runs`, `POST /api/v1/sources/{source_id}/webhook` (machine-to-machine HMAC, intentionally direct to FastAPI, not in BFF)
- **`related_tests`:**
  - `services/api/tests/sources/test_source_security_unit.py`, `services/api/tests/sources/test_sources_postgres_integration.py`
- **Behavioral & Honest Gap Notes:**
  - Credentials encrypted via HKDF-derived CTR-HMAC-SHA256 (`sources/security.py:86-152`, `rdai_enc_v1:`); plaintext secrets never returned in API schemas (`secret_mask` only). `validate_connector_url` (`security.py:213-305`) blocks loopback/private/link-local/metadata IPs and `follow_redirects=False` blocks 3xx SSRF redirects. `SFTP_PULL` without `paramiko` honestly fails closed (`503`). See `F-08` for cross-tenant name uniqueness and scoped API key vs global webhook source check.

#### 4. `09-JOBS-58` — Unified Background Job Queue, Schedules & Watermark Policy
- **`implementation_status`:** `PARTIAL`
- **`implementation_paths`:**
  - Backend & Migration: `services/api/app/modules/jobs/{models.py,schemas.py,policy.py,service.py,worker.py,router.py}`, `services/api/migrations/versions/20261124_0009_create_platform_jobs_schedules_watermarks.py`
  - Frontend: `apps/web/src/app/jobs/{layout.tsx,page.tsx}`, `apps/web/src/components/jobs/jobs-view.tsx`, `apps/web/src/types/jobs.ts`
- **`exposed_routes`:**
  - `GET|POST /api/v1/jobs`, `POST /api/v1/jobs/{job_id}/retry`, `POST /api/v1/jobs/{job_id}/cancel`, `GET /api/v1/jobs/{job_id}/artifact`, `GET /api/v1/jobs/{job_id}/artifact.csv`, `POST /api/v1/jobs/schedules`, `PATCH /api/v1/jobs/schedules/{schedule_id}`, `POST /api/v1/jobs/schedules/{schedule_id}/trigger`, `PUT /api/v1/jobs/policy`, `POST /api/v1/jobs/policy/reopen`
- **`related_tests`:**
  - `services/api/tests/jobs/test_jobs_unit_and_capabilities.py`, `services/api/tests/jobs/test_jobs_postgres_integration.py`
- **Behavioral & Honest Gap Notes:**
  - `PlatformJobWorker` (`jobs/worker.py`) runs out-of-band with DB lease tokens, stale-lease recovery, retry backoff, and non-destructive `FORECAST_TRAIN` / `SOURCE_SYNC` / `PIPELINE_REVALIDATE` / `REPORT_EXPORT` execution. `execution_mode="IN_PROCESS_THREAD_AND_CLI_WORKER"` honestly reports local Postgres queue (no fake Celery/Kafka/Airflow).
  - **Gaps:** `JobSchedule`, `SalesImportJob`, `NamespaceIngestionPolicy`, and `PlatformJobWorker.dispatch_due_schedules` lack `TENANT-69` isolation (`F-03`).

#### 5. `10-LAKE-59` — Data Catalog, Lineage, Time-Travel Snapshots & Retention
- **`implementation_status`:** `PARTIAL`
- **`implementation_paths`:**
  - Backend & Migration: `services/api/app/modules/lakehouse/{dictionary.py,models.py,schemas.py,service.py,router.py}`, `services/api/app/data_pipeline/gold_manifest.py`, `services/api/migrations/versions/20261124_0010_create_lakehouse_governance_tables.py`
  - Frontend: `apps/web/src/app/lakehouse/{layout.tsx,page.tsx}`, `apps/web/src/components/lakehouse/lakehouse-view.tsx`, `apps/web/src/types/lakehouse.ts`
- **`exposed_routes`:**
  - `GET /api/v1/lakehouse/catalog`, `GET /api/v1/lakehouse/lineage`, `GET /api/v1/lakehouse/snapshots`, `GET /api/v1/lakehouse/snapshots/{snapshot_ref}/as-of`, `POST /api/v1/lakehouse/snapshots/{snapshot_ref}/activate`, `GET /api/v1/lakehouse/retention-plan`, `PUT /api/v1/lakehouse/retention-policy`, `POST /api/v1/lakehouse/retention-plan/apply`, `GET /api/v1/lakehouse/governance-events`
- **`related_tests`:**
  - `services/api/tests/lakehouse/test_lakehouse_unit_and_guards.py`, `services/api/tests/lakehouse/test_lakehouse_postgres_integration.py`
- **Behavioral & Honest Gap Notes:**
  - Path containment (`resolve_safe_lakehouse_path`), SHA-256 verification, cross-dataset DuckDB invariant checks, optimistic `expected_active_snapshot_id` guard, atomic pointer swap + DB rollback compensation (`lakehouse/service.py:1916-2027`), forecast `SOURCE_MISMATCH` alignment check, and Bronze immutability during retention cleanup (`service.py:2191-2233`) are solid.
  - **Gaps:** `list_snapshots` and `SnapshotAsOfResponse.snapshot` expose company-wide revenue totals to `SCOPED` branch users (`F-05`); `lakehouse` does not isolate by `TENANT-69` context (`F-04`).

#### 6. `11-QUALITY-42` — Quality Scoring, Column Profiling, Freshness SLA & Data Contracts
- **`implementation_status`:** `PARTIAL`
- **`implementation_paths`:**
  - Backend & Migration: `services/api/app/modules/quality/{models.py,schemas.py,service.py,router.py}`, `services/api/migrations/versions/20261124_0011_create_quality_contracts_freshness_suggestions.py`
  - Frontend: `apps/web/src/app/data-quality/{layout.tsx,page.tsx}`, `apps/web/src/components/quality/data-quality-view.tsx`, `apps/web/src/types/quality.ts`
- **`exposed_routes`:**
  - `GET /api/v1/quality/overview`, `GET /api/v1/quality/profiling`, `PUT /api/v1/quality/freshness-policy`, `POST /api/v1/quality/contracts/proposals`, `POST /api/v1/quality/contracts/proposals/{contract_id}/review`, `POST /api/v1/quality/suggestions/generate`, `POST /api/v1/quality/suggestions/{suggestion_id}/review`
- **`related_tests`:**
  - `services/api/tests/quality/test_quality_unit_and_profiling.py`, `services/api/tests/quality/test_quality_postgres_integration.py`
- **Behavioral & Honest Gap Notes:**
  - Same-batch denominator discipline (`MATCHED_ACTIVE_SNAPSHOT_BATCH` at `quality/service.py:704`), halted-batch preservation (`active_gold_preserved=True` at `service.py:359-378`), non-destructive statistical outlier flagging (`outliers_preserved=True` at `service.py:1495`), pre-publish Silver contract gate (`enforce_active_contract_on_silver` at `service.py:1764-1815`), and mandatory human approval on `QualitySuggestionDraft` (`ck_quality_suggestion_human_approval_required`, `UNVERIFIED_LLM_OUTPUT` when `AI_GROUNDED_DRAFT`) are all verified.
  - **Gaps:** Missing `TENANT-69` isolation (`F-04`) and `SCOPED` branch filtering on `/quality/overview` & `/quality/profiling` (`F-05`).

#### 7. `37-AUDIT-67` — Central Append-Only Hash-Chained Audit, Privacy Policy & Backup/Restore
- **`implementation_status`:** `PARTIAL`
- **`implementation_paths`:**
  - Backend & Migration: `services/api/app/modules/audit/{models.py,schemas.py,redaction.py,writer.py,backup.py,service.py,router.py}`, `services/api/migrations/versions/20261127_0037_create_central_audit_privacy_backup_tables.py`
  - Frontend: `apps/web/src/app/audit/{layout.tsx,page.tsx}`, `apps/web/src/components/audit/{audit-helpers.ts,audit-security-view.tsx}`, `apps/web/src/types/audit.ts`
- **`exposed_routes`:**
  - `GET /api/v1/audit/overview-summary`, `GET /api/v1/audit/workspace`, `GET /api/v1/audit/events`, `GET /api/v1/audit/events/export`, `POST /api/v1/audit/verify-chain`, `PATCH /api/v1/audit/privacy-policy`, `POST /api/v1/audit/access-reviews/run`, `POST /api/v1/audit/access-reviews/{review_id}/decide`, `POST /api/v1/audit/threat-reviews/{review_id}/verify`, `POST /api/v1/audit/backups`, `POST /api/v1/audit/backups/{backup_id}/verify-restore`
- **`related_tests`:**
  - `services/api/tests/audit/test_audit_67_central_privacy_backup_restore.py`
- **Behavioral & Honest Gap Notes:**
  - Append-only PostgreSQL trigger `prevent_central_audit_mutation`, `pg_advisory_xact_lock` SHA-256 chain, deterministic PII/secret/DSN/IP redaction, formula-injection-safe CSV export (`_safe_csv_cell` at `audit/service.py:711`), `REPEATABLE READ READ ONLY` backup snapshot, `auth_partition.enc` encryption (`rdai-auth-enc-v1`), and isolated `audit_restore_<hex>` schema restore drill are verified.
  - **Gaps:** `run_isolated_restore_verification` crashes with `500 ForeignKeyViolation` on `OPERATIONAL_NO_AUTH` (`include_auth_partition=False`) when rows reference `auth_users.id` via any of 46 omitted FK columns (`F-07`); `audit` is not tenant-isolated per `TENANT-69` (`F-04`).

#### 8. `39-IDENTITY-68` — Self-Profile, Controlled Recovery/Registration, TOTP MFA, OIDC SSO & ABAC
- **`implementation_status`:** `PARTIAL`
- **`implementation_paths`:**
  - Backend & Migration: `services/api/app/modules/identity/{models.py,schemas.py,crypto.py,abac.py,oidc_service.py,service.py,router.py}`, `services/api/app/modules/auth/{router.py,service.py,dependencies.py,schemas.py}`, `services/api/migrations/versions/20261127_0039_create_identity_sso_mfa_abac_tables.py`
  - Frontend: `apps/web/src/app/settings/{layout.tsx,page.tsx}`, `apps/web/src/components/settings/{identity-helpers.ts,identity-security-panels.tsx,settings-view.tsx}`, `apps/web/src/components/auth/login-view.tsx`, `apps/web/src/types/identity.ts`
- **`exposed_routes`:**
  - Public `/auth`: `GET /api/v1/auth/public-options`, `POST /api/v1/auth/register`, `POST /api/v1/auth/recovery/request`, `POST /api/v1/auth/recovery/confirm`, `POST /api/v1/auth/oidc/{provider_key}/start`, `POST /api/v1/auth/oidc/{provider_key}/callback`
  - `/identity`: `GET /api/v1/identity/me/workspace`, `PATCH /api/v1/identity/me/profile`, `POST /api/v1/identity/mfa/enroll/start`, `POST /api/v1/identity/mfa/enroll/confirm`, `POST /api/v1/identity/mfa/disable`, `POST /api/v1/identity/mfa/verify-login`, `DELETE /api/v1/identity/oidc/links/{provider_key}`, `POST /api/v1/identity/access-requests`, `POST /api/v1/identity/access-requests/{request_id}/decide`, `POST /api/v1/identity/access-requests/{request_id}/revoke`, `GET /api/v1/identity/admin/workspace`, `PUT /api/v1/identity/admin/policy`, `POST /api/v1/identity/admin/registrations/{request_id}/decide`, `POST /api/v1/identity/admin/users/{user_id}/recovery-handoff`, `PUT /api/v1/identity/admin/oidc/providers/{provider_key}`, `POST /api/v1/identity/admin/oidc/links`, `POST /api/v1/identity/admin/abac/policies`, `PATCH /api/v1/identity/admin/abac/policies/{policy_id}`, `POST /api/v1/identity/admin/abac/evaluate`
- **`related_tests`:**
  - `services/api/tests/auth/test_identity_68_sso_mfa_abac_recovery.py`, `apps/web/tests/unit/identity-helpers.test.mjs`, `apps/web/tests/unit/auth-bff.test.mjs`
- **Behavioral & Honest Gap Notes:**
  - Unconfigured OIDC (`google`/`microsoft`) honestly reports `configured=False, enabled=False, live_verified=False` and fails closed with HTTP `503 OIDC_PROVIDER_NOT_CONFIGURED` (`oidc_service.py:314-317, 392-395`). MFA challenge token is stored in an `HttpOnly` BFF cookie (`retail_decision_mfa_challenge`) and stripped from browser JSON (`bff.ts:945-970`); TOTP enforces `last_verified_step` anti-replay (`crypto.py:92-96`); self-approval and admin role escalation are blocked (`identity/service.py:1275-1279, 1294-1298`). SMTP email delivery is not configured locally (`CONTROLLED_ADMIN_HANDOFF` default).
  - **Gaps:** `decide_access_request` crashes (`500`) on `LOCATION_SCOPE` location grants and `revoke_access_request` / `expires_at` fail to revoke location memberships (`F-01`); `require_mfa_for_roles` is not enforced at login/request time for unenrolled users and `enforce_abac_access` is only wired to 2 routers (`F-06`); BFF strips `User-Agent` and masks client IP (`F-09`).

#### 9. `40-TENANT-69` — Multi-Tenant Isolation, Quotas, Portability & Cross-Org Summary
- **`implementation_status`:** `PARTIAL`
- **`implementation_paths`:**
  - Backend & Migration: `services/api/app/modules/tenant/{models.py,schemas.py,context.py,service.py,router.py}`, `services/api/migrations/versions/20261127_0040_create_multi_tenant_isolation_tables.py`
  - Frontend: `apps/web/src/components/organization/{tenant-governance-panel.tsx,tenant-helpers.ts}`, `apps/web/src/types/tenant.ts`
- **`exposed_routes`:**
  - `GET /api/v1/tenant/context`, `POST /api/v1/tenant/context/switch`, `GET /api/v1/tenant/admin/workspace`, `POST /api/v1/tenant/admin/tenants`, `PATCH /api/v1/tenant/admin/tenants/{tenant_id}`, `POST /api/v1/tenant/admin/tenants/{tenant_id}/workspaces`, `POST /api/v1/tenant/admin/tenants/{tenant_id}/memberships`, `PUT /api/v1/tenant/admin/tenants/{tenant_id}/quotas`, `POST /api/v1/tenant/admin/tenants/{tenant_id}/retention-run`, `POST /api/v1/tenant/admin/tenants/{tenant_id}/export-portability`, `GET /api/v1/tenant/admin/tenants/{tenant_id}/portability/{bundle_id}/download`, `GET /api/v1/tenant/cross-org/summary`
- **`related_tests`:**
  - `services/api/tests/organization/test_tenant_69_isolation_quotas_portability.py`, `apps/web/tests/unit/tenant-helpers.test.mjs`
- **Behavioral & Honest Gap Notes:**
  - Global dependency `enforce_request_tenant_headers` (`main.py:101`, `tenant/context.py:643-766`) blocks unauthenticated header/query spoofing (`401`), cross-tenant membership spoofing (`403 TENANT_CROSS_ACCESS_DENIED`), workspace mismatch (`403`), and `SUSPENDED`/`ARCHIVED` tenant operations (`403`), logging `CROSS_TENANT_SPOOF_BLOCKED`. Portability ZIP (`tenant/service.py:1306-1435`) excludes secrets (`redacted_secrets_excluded=True`).
  - **Gaps:** `TenantExecutionContext` / `TenantResourceBinding` is only wired into `tenant`, `saas`, `sources`, `jobs` (partial), `reports_governance`, `knowledge`, `conversational_service`, and `mobile` — leaving `organization` (`max_locations` unenforced!), `lakehouse`, `quality`, `audit`, and transactional shared-namespace tables shared across tenants when `initial_source_namespace="default_retail"` (`F-04`), plus `update_tenant` allows `tier` self-escalation (`F-02`).

#### 10. `41-SAAS-70` — SaaS Plans, Entitlements, Metered Invoices, Billing Webhooks & Branding
- **`implementation_status`:** `PARTIAL`
- **`implementation_paths`:**
  - Backend & Migration: `services/api/app/modules/tenant/{saas_models.py,saas_schemas.py,saas_service.py,saas_router.py}`, `services/api/migrations/versions/20261127_0041_create_saas_plans_billing_branding_tables.py`
  - Frontend: `apps/web/src/components/organization/{saas-governance-panel.tsx,saas-helpers.ts}`, `apps/web/src/types/saas.ts`
- **`exposed_routes`:**
  - `GET /api/v1/saas/plans`, `GET /api/v1/saas/capabilities`, `GET /api/v1/saas/workspace`, `PUT /api/v1/saas/subscription`, `POST /api/v1/saas/usage/meter-invoice`, `GET /api/v1/saas/invoices/{invoice_id}/export`, `PUT /api/v1/saas/billing-provider`, `PUT /api/v1/saas/branding`, `POST /api/v1/saas/branding/verify-domain-policy`, `POST /api/v1/billing/webhooks/{tenant_id}/{provider_code}` (external HMAC webhook, direct to FastAPI)
- **`related_tests`:**
  - `services/api/tests/organization/test_saas_70_subscriptions_billing_branding.py`, `apps/web/tests/unit/saas-helpers.test.mjs`
- **Behavioral & Honest Gap Notes:**
  - Honest external billing boundary: no live Stripe/PayOS credentials exist locally; `live_billing_verified` defaults to `False`, paid invoices issue as `ISSUED_AWAITING_PROVIDER` (DB constraints `ck_saas_invoices_zero_paid_only` & `ck_saas_invoices_paid_requires_webhook` at `saas_models.py:300-307` forbid fake `PAID` status), and `/api/v1/billing/webhooks/{tenant_id}/{provider_code}` fails closed (`403 BILLING_WEBHOOK_NOT_CONFIGURED` or `401` HMAC signature check). Custom domains stay `POLICY_CHECKED_PENDING_DNS` without faking live TLS/DNS provisioning.
  - **Gaps:** `PATCH /api/v1/tenant/admin/tenants/{tenant_id}` bypasses `saas:manage` and `live_billing_verified` reset (`F-02`); `assert_tenant_entitlement` is not enforced on `ai_agents`/`simulation_optimization`/`connector_cdc` routes (`F-02`); `saas:view` missing tenant-owner/admin check & shared-namespace usage leakage (`F-08`).

#### 11. `42-CONNECT-71` — Connector SDK, Incremental DB/API/CDC Sync, Drift, Reconciliation & DLQ
- **`implementation_status`:** `IMPLEMENTED`
- **`implementation_paths`:**
  - Backend & Migration: `services/api/app/modules/sources/{sdk.py,governance_service.py,models.py,schemas.py,router.py}`, `services/api/migrations/versions/20261127_0042_create_connector_governance_cdc_dlq_tables.py`
  - Frontend: `apps/web/src/components/sources/{connect-helpers.ts,source-governance-panel.tsx,sources-view.tsx}`, `apps/web/tests/unit/connect-helpers.test.mjs`
- **`exposed_routes`:**
  - `GET /api/v1/sources/connector-catalog`, `GET /api/v1/sources/overview-summary`, `POST /api/v1/sources/{source_id}/discover`, `GET /api/v1/sources/{source_id}/governance`, `POST /api/v1/sources/{source_id}/backfill`, `POST /api/v1/sources/{source_id}/reconcile`, `POST /api/v1/sources/{source_id}/schema-snapshots/{snapshot_id}/acknowledge`, `POST /api/v1/sources/{source_id}/dead-letters/{dlq_id}/replay`, `POST /api/v1/sources/{source_id}/cdc-events` (machine-to-machine key/HMAC, direct to FastAPI), `GET|POST /api/v1/sources/api-keys`, `DELETE /api/v1/sources/api-keys/{key_id}`
- **`related_tests`:**
  - `services/api/tests/sources/test_connect_71_database_cdc_integrations.py`, `apps/web/tests/unit/connect-helpers.test.mjs`
- **Behavioral & Honest Gap Notes:**
  - `PostgresIncrementalConnector` enforces `SET TRANSACTION READ ONLY` and strict SQL identifier regex (`sources/sdk.py:570-630`). Optional drivers `pymysql` (`MYSQL_INCREMENTAL`) and `pyodbc`/`pytds` (`SQLSERVER_INCREMENTAL`) honestly report `status="OPTIONAL_DRIVER_MISSING"`, `driver_installed=False` in `/connector-catalog` and fail closed with HTTP `503 CONNECTOR_DRIVER_NOT_INSTALLED` (`sdk.py:766-774, 1001-1009`). Machine keys (`rdai_live_*`) store only SHA-256 `key_hash`. Minor edge cases noted in `F-08`.

#### 12. `43-LAKE-72` — Advanced Lakehouse Lifecycle, Partition Compaction, Schema Evolution & Isolated Iceberg Guard
- **`implementation_status`:** `PARTIAL`
- **`implementation_paths`:**
  - Backend, Infra & Migration: `services/api/app/modules/lakehouse/{lifecycle_service.py,models.py,schemas.py,router.py}`, `infra/compose.lakehouse-iceberg.yml`, `services/api/migrations/versions/20261127_0043_create_lakehouse_lifecycle_evolution_compaction_tables.py`
  - Frontend: `apps/web/src/components/lakehouse/{lakehouse-lifecycle-helpers.ts,lakehouse-lifecycle-panel.tsx,lakehouse-view.tsx}`
- **`exposed_routes`:**
  - `GET /api/v1/lakehouse/overview-summary`, `GET /api/v1/lakehouse/lifecycle/workspace`, `PUT /api/v1/lakehouse/lifecycle/storage-targets`, `POST /api/v1/lakehouse/lifecycle/source-semantics`, `POST /api/v1/lakehouse/lifecycle/schema-evolutions`, `POST /api/v1/lakehouse/lifecycle/schema-evolutions/{evolution_id}/decide`, `POST /api/v1/lakehouse/lifecycle/compaction-runs`, `POST /api/v1/lakehouse/lifecycle/migrations`, `POST /api/v1/lakehouse/lifecycle/migrations/{migration_id}/rollback`
- **`related_tests`:**
  - `services/api/tests/lakehouse/test_lake_72_advanced_lifecycle.py`, `apps/web/tests/unit/lakehouse-lifecycle-helpers.test.mjs`
- **Behavioral & Honest Gap Notes:**
  - Honest external/distributed boundary: `probe_lakehouse_runtime_compatibility()` (`lifecycle_service.py:163-257`) inspects real installed Python distributions (`pyiceberg`, `s3fs`, `boto3`) and `duckdb_extensions()`, reporting `iceberg_enabled=False, spark_enabled=False, streaming_enabled=False`. Activating `ISOLATED_ICEBERG_REST_S3` fails closed with HTTP `503 LAKEHOUSE_UPGRADE_NOT_PROVISIONED` (`lifecycle_service.py:996-1039`), backed by DB `CheckConstraint` `ck_lakehouse_targets_no_unprovisioned_active` (`lakehouse/models.py:143-147`) and port collision guard `_FORBIDDEN_CANONICAL_PORTS = {3000, 8000, 5433, 20128}` (`lifecycle_service.py:90, 296`). Compaction and staged backfill write strictly to `silver/compacted/` and `gold/_staging_backfill/` with 4-metric invariant parity checks, leaving canonical Bronze/Gold untouched.
  - **Gaps:** `GET /lifecycle/workspace` exposes company-wide monthly partition revenue to `SCOPED` branch users (`F-05`) and is not isolated per `TENANT-69` (`F-04`).

---

## Section B — Security, Contract, Isolation & BFF Audit Findings

### B.1 Verified Cross-Cutting Security & Contract Guards (Passing Areas with Exact Line Proofs)

1. **Global Error Sanitization & No Stack-Trace / Path Leaks (`VERIFIED`):**
   - `services/api/app/core/errors.py:2648-2689` (`register_exception_handlers`): All `AppServiceError`, `RequestValidationError`, `HTTPException`, and unhandled `Exception` (`errors.py:2682-2689`) return normalized `ErrorResponse` JSON (`error_code="INTERNAL_SERVER_ERROR"`, generic Vietnamese message, `details=None`). No Python tracebacks, SQL queries, DSNs, or filesystem paths are serialized to clients.
2. **Authentication Coverage Across All 12 Audited Modules (`VERIFIED`):**
   - Every business endpoint in `organization`, `sources`, `jobs`, `lakehouse`, `quality`, `audit`, `identity`, `tenant`, and `saas` enforces `require_business_user`, `require_admin_business_user`, or `require_permission(...)` (`services/api/app/modules/auth/dependencies.py:94-133`), which also blocks `must_change_password=True` sessions (`403 PASSWORD_CHANGE_REQUIRED` at `dependencies.py:98-99`).
   - Only intended public auth initiation/completion endpoints (`/api/v1/auth/{login,public-options,register,recovery/*,oidc/*}`, `/api/v1/identity/mfa/verify-login`) and HMAC/machine-key external ingestion endpoints (`/api/v1/billing/webhooks/*`, `/api/v1/sources/*/{webhook,cdc-events}`) omit bearer user session dependencies.
3. **Global Tenant Header/Query Spoofing & Lifecycle Guard (`VERIFIED`):**
   - `services/api/app/main.py:101` attaches `Depends(enforce_request_tenant_headers)` (`services/api/app/modules/tenant/context.py:643-766`) to the root FastAPI app:
     - Rejects unauthenticated `X-Tenant-ID`/`X-Workspace-ID`/`?tenant_id=`/`?workspace_id=` with `401` (`context.py:667-670`).
     - Rejects non-member tenant IDs with `403 TENANT_CROSS_ACCESS_DENIED` and records `CROSS_TENANT_SPOOF_BLOCKED` in both `TenantLifecycleEvent` and `CentralAuditEvent` (`context.py:424-476, 691-705`).
     - Rejects mismatched workspace IDs (`403 TENANT_WORKSPACE_MISMATCH` at `context.py:726-733`) and blocks `SUSPENDED`/`ARCHIVED` tenants on all routes outside tenant recovery/context paths (`context.py:707-722`).
4. **Central Audit Immutability Trigger, Hash-Chain Lock, Redaction & Encrypted Auth Backup (`VERIFIED`):**
   - **DB Trigger:** `services/api/migrations/versions/20261127_0037_create_central_audit_privacy_backup_tables.py:89-105` installs PL/pgSQL `prevent_central_audit_mutation()` + `BEFORE UPDATE OR DELETE ON central_audit_events` trigger raising `CENTRAL_AUDIT_APPEND_ONLY_IMMUTABLE`.
   - **Concurrency-Safe Hash Chain:** `services/api/app/modules/audit/writer.py:103-107, 117-157` acquires `pg_advisory_xact_lock` per namespace before computing monotonic `sequence_no` and canonical SHA-256 `entry_hash`.
   - **Redaction:** `services/api/app/modules/audit/redaction.py:9-136` strips PEM private keys, PostgreSQL DSN passwords, Bearer tokens, `AIzaSy*`/`sk-*`/`rdai_live_*`/`ses_*` keys, masks emails/phones/IPs, and redacts any dict key matching `_SENSITIVE_FIELD_TOKENS`.
   - **Backup Secret Exclusion & `auth_partition.enc`:** `services/api/app/modules/audit/backup.py:44-61` excludes all 16 auth/MFA/OIDC/API-key/billing-secret tables from `business_tables.json.gz`; `backup.py:228-230` scrubs `data_sources.secret_ciphertext=None`; `backup.py:249-255, 294-298` revokes exported session token hashes (`BACKUP_REVOKED_SESSION:*`) and encrypts `auth_partition.enc` via chunked CTR-HMAC-SHA256 (`rdai-auth-enc-v1`), enforced at DB level by `ck_backup_auth_must_be_encrypted` (`audit/models.py:279-280`).
5. **Next.js BFF Security & `client.ts` Contract Alignment (`VERIFIED` — 0 Blocked Client Calls):**
   - `apps/web/src/app/api/v1/[...path]/route.ts:52-76, 98-137, 158-173` enforces `Origin` CSRF validation on all non-`GET` requests, `Content-Type: application/json` (`415`), streaming `readBoundedRequestBody` (`64 KiB` default / `256 KiB` knowledge / `3 MB` CSV previews at `bff.ts:1064-1087`), `HttpOnly` cookie-to-Bearer injection (never forwarding raw browser `Cookie` or `Authorization`), `stripAccessTokenForBrowser` (`bff.ts:1237`), `stripMfaChallengeForBrowser` (`bff.ts:945`), and `sanitizeAttachmentContentDisposition` + `X-Content-Type-Options: nosniff` (`route.ts:230-253`).
   - Automated check across all **445** exported functions in `apps/web/src/lib/api/client.ts` against `bff.ts` (`279` static + `147` dynamic rules) and FastAPI (`460` `/api/v1/*` route operations) confirmed **0 blocked frontend calls** and **0 `_gen_id` hex-length regex mismatches**.

---

### B.2 Concrete Bugs, Isolation Weaknesses & Contract Flaws (`P1`–`P3` — `P0`: None Found)

#### `[P1]` F-01 — `IDENTITY-68` `decide_access_request` Runtime `500` Crash + Unrevoked `LOCATION_SCOPE` Grants & Unenforced `expires_at`
- **Locations:**
  - `services/api/app/modules/identity/service.py:1327-1334` vs `services/api/app/modules/organization/models.py:273-304`
  - `services/api/app/modules/identity/service.py:1216-1231, 1399-1402`
- **Expected:** Approving a `LOCATION_SCOPE` access request with `requested_location_public_ids` provisions valid `UserLocationMembership` rows (`200 OK`); revoking the grant (`POST /api/v1/identity/access-requests/{id}/revoke`) or passing `expires_at` removes/deactivates the granted branch memberships.
- **Actual:**
  1. `decide_access_request` (`identity/service.py:1328-1333`) instantiates `UserLocationMembership(user_id=target_user.id, location_id=loc.id, assigned_by_user_id=admin_user.id, created_at=now)`. `UserLocationMembership` (`organization/models.py:273-304`) has **no** `assigned_by_user_id` attribute (the column is `granted_by_user_id` at line `300`) and requires `source_namespace` (`nullable=False`, no default at line `293`), causing SQLAlchemy to raise `TypeError` -> HTTP **`500 INTERNAL_SERVER_ERROR`** whenever an admin approves a branch-list `LOCATION_SCOPE` request (and if an inactive membership row already exists, line `1326` skips setting `existing_mem.is_active = True`).
  2. `revoke_access_request` (`identity/service.py:1399-1402`) only restores `target_user.location_access_mode = req.prior_location_mode_snapshot` and **never** deactivates or deletes `UserLocationMembership` rows in `requested_location_public_ids_json`, leaving revoked branch access permanently active.
  3. `IdentityAccessRequest.expires_at` (`identity/service.py:1216-1231`) is stored on creation (`expires_in_hours`) but never checked or auto-expired anywhere in `auth` or `identity`.

#### `[P1]` F-02 — `TENANT-69` / `SAAS-70` Self-Upgrade Entitlement Escalation (`PATCH /tenant/admin/tenants/{id}`) & Partial `assert_tenant_entitlement` Enforcement
- **Locations:**
  - `services/api/app/modules/tenant/router.py:146-170`, `services/api/app/modules/tenant/service.py:234-238, 813-820`
  - `services/api/app/modules/tenant/saas_service.py:55-68, 419-449, 1165, 1188-1212`
- **Expected:** Changing subscription plans/entitlements requires `saas:manage` (`admin`), resets `live_billing_verified = False` when moving to a paid plan, issues an `ISSUED_AWAITING_PROVIDER` invoice, syncs quotas, and gates paid features (`ai_agents`, `simulation_optimization`, `connector_cdc`) on `STARTER` tenants.
- **Actual:**
  1. `PATCH /api/v1/tenant/admin/tenants/{tenant_id}` only requires `require_business_user` + tenant role `TENANT_OWNER`/`TENANT_ADMIN` (`tenant/service.py:234-238`). Supplying `{"tier": "ENTERPRISE"}` (`tenant/service.py:813-820`) directly mutates `tenant.tier = "ENTERPRISE"` and `sub.plan_id = target_plan.id`, bypassing `saas:manage` (`saas_service.py:1165`), failing to reset `sub.live_billing_verified = False` (`saas_service.py:1188`), skipping invoice creation, and leaving `TenantQuota` out of sync.
  2. Across the entire backend, `assert_tenant_entitlement` (`saas_service.py:419`) is only called in `saas_service.py:1608, 1615, 1710` (`custom_branding`, `custom_domain`, `webhook_integrations`) and `analytics/reports_governance.py:1219` (`scheduled_reports`). Endpoints for `ai_agents` (`/api/v1/ai/agents/*`), `simulation_optimization` (`/api/v1/simulation/*`), and `connector_cdc` (`/api/v1/sources/*`) never call `assert_tenant_entitlement`, allowing `STARTER` tenants (`ai_agents=False, simulation_optimization=False, connector_cdc=False`) to execute those features without `403 PLAN_ENTITLEMENT_REQUIRED`.

#### `[P1]` F-03 — `JOBS-58` / `TENANT-69` Cross-Tenant IDOR, Schedule Hijack, Quota Bypass & Worker Context Loss
- **Locations:**
  - `services/api/app/modules/jobs/service.py:134-147, 381-463, 486-560, 702-736, 824-862, 993-1084, 1135-1338`
  - `services/api/app/modules/jobs/worker.py:186-206, 238-298`
- **Expected:** Tenant B users with `jobs:view` / `jobs:manage` cannot view, bind to, trigger, modify, cancel, or retry Tenant A's `DataSource`s, `JobSchedule`s, `SalesImportJob`s, or `NamespaceIngestionPolicy`; scheduled jobs enforce tenant bindings and daily job quotas.
- **Actual:**
  1. `_validate_target_binding` (`jobs/service.py:134-147`) looks up `DataSource` by `(source_namespace, public_id)` without `assert_resource_accessible_in_tenant`, allowing a `manager` in Tenant B to create a job or schedule targeting Tenant A's `DataSource.public_id` and leaking Tenant A's `source_name` (`service.py:147, 400`).
  2. `JobSchedule` is never bound to `TenantResourceBinding`: `list_jobs_overview` (`jobs/service.py:1135-1158, 1205-1338`) leaks all `JobSchedule`s, `SalesImportJob`s, `multi_file_queues`, `NamespaceIngestionPolicy`, and `reopen_events` in `default_retail` across tenants; `update_schedule` (`service.py:411-463`) and `trigger_schedule_now` (`service.py:486-560`) allow Tenant B to edit/disable/trigger Tenant A's schedules; `retry_unified_job` (`702-736`), `cancel_unified_job` (`824-862`), `update_ingestion_policy` (`993-1036`), and `reopen_ingestion_watermark` (`1039-1084`) allow cross-tenant mutation of `SalesImportJob`s and watermark policies.
  3. `PlatformJobWorker.dispatch_due_schedules` (`jobs/worker.py:186-206`) inserts scheduled `PlatformJob` rows without `bind_resource_to_tenant(resource_type="JOB")` or `enforce_tenant_quota`, bypassing `max_jobs_per_day` and causing non-default tenants to hit `403 TENANT_CROSS_ACCESS_DENIED` (`tenant/context.py:844`) on their own scheduled jobs. `PlatformJobWorker.run_once` (`worker.py:238-298`) also never sets `_TENANT_CTX_VAR` from the job's tenant binding, breaking background `SOURCE_SYNC` if a multi-tenant requester switches active tenant context before worker pickup.

#### `[P1]` F-04 — `TENANT-69` Shared-Namespace Cross-Tenant Isolation Gap & Unenforced `max_locations` Quota (`ORG-45`, `LAKE-59`/`72`, `QUALITY-42`, `AUDIT-67`)
- **Locations:**
  - `services/api/app/modules/tenant/schemas.py:131`, `services/api/app/modules/tenant/context.py:927-956, 1071`
  - `services/api/app/modules/organization/service.py:420-456, 832`
  - `services/api/app/modules/lakehouse/service.py:935, 1415, 1884`, `services/api/app/modules/lakehouse/lifecycle_service.py:766, 965`
  - `services/api/app/modules/quality/service.py:1120, 1609`
  - `services/api/app/modules/audit/service.py:160, 609, 933`
- **Expected:** Creating a second tenant (`Tenant B`) isolates organization profile/branches, enforces `max_locations` quota, and prevents reading/mutating `Tenant A`'s user directory, lakehouse governance, quality contracts, and central audit ledger.
- **Actual:**
  1. `CreateTenantRequest.initial_source_namespace` defaults to `"default_retail"` (`tenant/schemas.py:131`), while `organization`, `lakehouse`, `quality`, and `audit` hardcode `resolve_sales_source_profile(settings, None)` (`"default_retail"`) without reading `TenantExecutionContext`.
  2. `create_org_location` (`organization/service.py:420-456`) never calls `enforce_tenant_quota(..., resource_kind="location")` or `bind_resource_to_tenant(..., resource_type="LOCATION")`. As a result, `locations_count` in `tenant/context.py:955` remains `0` for non-default tenants and **`max_locations` quota is completely unenforced**.
  3. `GET /api/v1/org/memberships` (`organization/service.py:832`), `audit/service.py:609`, and `run_access_review_scan` (`audit/service.py:933`) query `select(AuthUser)` globally across the entire database without filtering to `TenantMembership` of the active tenant.

#### `[P2]` F-05 — `ORG-45` Branch Scope (`SCOPED`) Leaks on Lakehouse, Quality & Organization Endpoints
- **Locations:**
  - `services/api/app/modules/analytics/lakehouse_router.py:41-73`
  - `services/api/app/modules/lakehouse/service.py:886, 1410-1497, 1612-1626`
  - `services/api/app/modules/lakehouse/lifecycle_service.py:670-698, 761-857`
  - `services/api/app/modules/quality/service.py:1114-1520`
  - `services/api/app/modules/organization/service.py:420-456, 698-818`
- **Expected:** Users with `location_access_mode="SCOPED"` only see revenue/order aggregates and channel mappings for their assigned `allowed_location_ids`, and cannot create branches or remap sibling branches' channels.
- **Actual:**
  1. `GET /api/v1/lakehouse/gold/daily-revenue` and `GET /api/v1/lakehouse/gold/products` (`lakehouse_router.py:41-73`) only check `require_permission("data_quality:view")` (`manager`/`analyst`) and never call `resolve_user_location_scope`, returning unfiltered company-wide Gold daily revenue and top products even to a `SCOPED` user with `0` assigned locations.
  2. `GET /api/v1/lakehouse/snapshots` (`lakehouse/service.py:1410`) and `GET /api/v1/lakehouse/snapshots/{snapshot_ref}/as-of` (`service.py:1612-1626`, via `response.snapshot.total_revenue` / `total_orders` / `total_quantity_sold` read from `summary_parquet` at line `886`) return unfiltered company-wide revenue totals even when `applied_location_scope == "SCOPED"`. Likewise, `GET /api/v1/lakehouse/lifecycle/workspace` (`lifecycle_service.py:670-698`) returns company-wide `logical_month_partitions[*].total_revenue` and `compaction_runs[*].revenue_verified`, and `GET /api/v1/quality/profiling` (`quality/service.py:1248`) exposes company-wide `sales_summary`/`daily_revenue` min/max/quantile distributions to `SCOPED` users.
  3. `GET /api/v1/org/channel-mappings` (`organization/service.py:698-756`, `org:view` — all 4 roles including `viewer`) returns all `OrgChannelLocationMapping` rows and sibling `location_name`s; `PUT /api/v1/org/channel-mappings/{mapping_id}` (`service.py:759-818`) and `POST /api/v1/org/locations` (`service.py:420-456`) allow a `SCOPED` `manager` (`org:manage`) to remap channels across arbitrary branches or create new active locations without `_require_all_locations_scope`.

#### `[P2]` F-06 — `IDENTITY-68` Unenforced `require_mfa_for_roles`, Partial `enforce_abac_access` Wiring, MFA State Loss on Password Change & Live OIDC `HS256` Fallback
- **Locations:**
  - `services/api/app/modules/identity/service.py:331-374, 678-683, 1571-1595`
  - `services/api/app/modules/identity/abac.py:158-233`, `services/api/app/modules/identity/models.py:427`
  - `services/api/app/modules/auth/service.py:293-319`
  - `services/api/app/modules/identity/oidc_service.py:461-480`, `services/api/app/modules/identity/crypto.py:245, 280-285`
- **Expected:** Enabling `require_mfa_for_roles` requires MFA enrollment/verification for all users in those roles; active ABAC `DENY` policies block matching requests across all declared `AbacDomain`s (`REPORTS_EXPORT`, `SENSITIVE_PII`, `ANALYTICS`, `FINANCE`, `OPS`, `ALL`); password rotation preserves policy TTL/MFA metadata; live OIDC (`google`/`microsoft`) only accepts asymmetric `RS256` JWKS signatures.
- **Actual:**
  1. `require_mfa_for_roles_csv` (`identity/service.py:1594`) is only enforced in `disable_mfa` (`service.py:678-683`). In `issue_session_or_mfa_challenge_for_user` (`service.py:334`) and `auth/dependencies.py:57-84`, a user in a mandatory-MFA role who has **not** enrolled MFA (`mfa_row is None` or `is_enabled=False`) is issued a normal `AuthSession` and allowed onto all business endpoints without MFA.
  2. `enforce_abac_access` (`identity/abac.py:158`) is only called in `audit/router.py:141` (`GET /audit/events/export`) and `customers/router.py:222` (`SENSITIVE_PII`). Active ABAC `DENY` policies for `ANALYTICS`, `FINANCE`, `OPS`, `ALL`, or `/api/v1/reports/*` (`REPORTS_EXPORT`) return `allowed=False` in `/api/v1/identity/admin/abac/evaluate` (`identity/router.py:485`), yet actual requests to `/analytics/*`, `/finance/*`, `/reports/*`, and `/ops/*` succeed (`200`) without calling `enforce_abac_access`.
  3. `change_user_password` (`auth/service.py:293-319`) creates a new `AuthSession` with hardcoded `SESSION_TTL` (ignoring `IdentitySecurityPolicy.session_max_ttl_hours`) and omits `IdentitySessionMetadata`, dropping `mfa_verified` to `False` for MFA-authenticated users right after changing password.
  4. `complete_oidc_callback` (`identity/oidc_service.py:479`) passes `shared_hs256_secret=eff["client_secret"]` to `verify_oidc_id_token` (`crypto.py:280`) unconditionally rather than gating `HS256` to test transports (`transport is not None`), and silently leaves `jwks_keys=None` if `jwks_resp.status_code != 200` (`oidc_service.py:463`).

#### `[P2]` F-07 — `AUDIT-67` Isolated Restore Verification Crashes (`500`) on `OPERATIONAL_NO_AUTH` (`include_auth_partition=False`) Backups
- **Locations:**
  - `services/api/app/modules/audit/backup.py:562-613`
- **Expected:** `POST /api/v1/audit/backups/{backup_id}/verify-restore` succeeds cleanly on `OPERATIONAL_NO_AUTH` (`include_auth_partition=False`) bundles by synthesizing inactive `auth_users` FK placeholder rows for all referenced user IDs in exported business tables.
- **Actual:** `backup.py:566-579` only scans 12 hardcoded column names (`actor_user_id`, `created_by_user_id`, etc.) and misses **46** `ForeignKey("auth_users.id")` columns across `Base.metadata.sorted_tables` — including `NOT NULL` columns `decision_proposals.proposer_user_id`, `goods_receipts.received_by_user_id`, `inventory_adjustments.adjusted_by_user_id`, `stock_transfer_receipts.received_by_user_id`, plus `platform_jobs.requested_by_user_id`, `data_contract_versions.proposed_by_user_id`, `lakehouse_schema_evolutions.proposed_by_user_id`, and `access_review_attestations.subject_user_id`. If any user ID appears only in those 46 columns, `scoped_conn.execute(t_obj.insert(), decoded)` (`backup.py:613`) raises an unhandled `sqlalchemy.exc.IntegrityError` (`ForeignKeyViolation` -> HTTP `500`).

#### `[P2]` F-08 — `SAAS-70` & `SOURCE-44`/`CONNECT-71` Tenant RBAC, Capability & Scoped Integration Key Edge Cases
- **Locations:**
  - `services/api/app/modules/tenant/saas_service.py:608-633, 691-751, 853, 919, 1595, 1755`
  - `services/api/app/modules/sources/models.py:34, 293`, `services/api/app/modules/sources/service.py:1492-1496`, `services/api/app/modules/sources/governance_service.py:790-794, 2005-2023`
- **Expected:** Tenant billing/branding secrets require tenant admin/owner membership; capability flags match mutation RBAC; metered counters isolate per tenant; branch-scoped integration keys cannot push to global sources.
- **Actual:**
  1. `get_saas_workspace` (`saas_service.py:919`) and `get_invoice_for_export` (`saas_service.py:1755`) check global `"saas:view" in current_user.permissions` without verifying `exec_ctx.tenant_role in {"TENANT_OWNER", "TENANT_ADMIN"}` (unlike `get_tenant_admin_workspace` at `tenant/service.py:530-536`), allowing a global `manager` invited to Tenant B merely as `MEMBER` or `CROSS_ORG_AUDITOR` to view/export Tenant B's invoices, `webhook_secret_preview`, and `domain_verification_token`.
  2. `get_saas_capabilities` (`saas_service.py:853`) sets `custom_branding.allowed = True` when `"org:manage" in perms` (true for `manager`), whereas `PUT /api/v1/saas/branding` (`saas_service.py:1595`) requires `"saas:manage"` (`admin`-only), causing a UI/API `403` contract mismatch for `manager`.
  3. `_compute_period_usage_lines` (`saas_service.py:608-633, 691-698`) and `_build_sla_monitoring_summary` (`saas_service.py:728-751`) aggregate `ReportExportRun` and `OpsTelemetryRollup` by `source_namespace` (`default_retail`), leaking Tenant A's export counts and SLA telemetry into Tenant B (and comparing `report_exports_period` run count against `max_export_rows` row ceiling at line `696`).
  4. `DataSource` (`uq_data_sources_ns_name`, `sources/models.py:34`) and `IntegrationApiKey` (`uq_integration_api_keys_ns_name`, `sources/models.py:293`) enforce uniqueness on `(source_namespace, name)`, causing cross-tenant `409 SOURCE_CONFLICT` on matching names; `get_sources_overview_summary` (`governance_service.py:2005-2023`) queries `JobSchedule` globally without `tenant_ctx`; `process_signed_webhook` (`sources/service.py:1492-1496`) and `_verify_machine_integration_key` (`governance_service.py:790-794`) only reject `key_row.location_id != source.location_id` when `source.location_id is not None`, allowing a branch-scoped `IntegrationApiKey` (`key_row.location_id = Store A`) to authenticate against a company-wide (`source.location_id = None`) webhook/CDC source.

#### `[P3]` F-09 — Next.js BFF Drops `User-Agent` & Masks Browser IP Behind `127.0.0.1` (`IDENTITY-68` Device Sessions & `lock_on_ip_change`)
- **Locations:**
  - `apps/web/src/app/api/v1/[...path]/route.ts:99-112, 178-184`
  - `services/api/app/modules/auth/dependencies.py:71-83`, `services/api/app/modules/identity/crypto.py:185-203`
- **Expected:** Device session inventory (`IdentitySessionMetadata`) reflects the browser's `User-Agent`, and `IdentitySecurityPolicy.lock_on_ip_change` detects client network changes consistently.
- **Actual:** `route.ts:99-103` constructs a fresh `upstreamHeaders` without forwarding `User-Agent`, so Node `fetch()` sends `User-Agent: node` on every BFF-proxied login/MFA/OIDC call (`device_label="Trình duyệt / Ứng dụng"`, `user_agent_summary="node"`), and FastAPI always sees `request.client.host == "127.0.0.1"` for all BFF requests, making `lock_on_ip_change` (`auth/dependencies.py:71-83`) blind to browser IP changes through `:3000` while revoking sessions if the same token is used directly against `:8000` from another IP.

#### `[P3]` F-10 — Dead Static Methods in `bff.ts` & Unlocked Lazy Bootstrap Commits on `GET` Endpoints
- **Locations:**
  - `apps/web/src/lib/auth/bff.ts:40-41`
  - `services/api/app/modules/lakehouse/service.py:2061-2062`, `services/api/app/modules/lakehouse/lifecycle_service.py:770-775, 869-874`, `services/api/app/modules/audit/service.py:481-482, 581-584`
- **Expected:** `bff.ts` allowlist methods match upstream FastAPI handlers 1:1, and concurrent cold-start `GET` requests are idempotent without race-condition `IntegrityError`s.
- **Actual:**
  1. `bff.ts:40-41` allowlists `GET` on `"dashboard/layouts"` and `"dashboard/snapshots"`, whereas FastAPI only registers `POST /api/v1/dashboard/layouts` and `POST /api/v1/dashboard/snapshots` (not called by `client.ts`, dead allowlist entries).
  2. `GET /api/v1/lakehouse/retention-plan`, `GET /api/v1/lakehouse/lifecycle/workspace`, `GET /api/v1/lakehouse/overview-summary`, `GET /api/v1/audit/overview-summary`, and `GET /api/v1/audit/workspace` perform lazy bootstrap `INSERT` + `session.commit()` without an advisory lock or `IntegrityError` retry, risking a one-time `500` race if parallel dashboard/page `GET` requests initialize an empty namespace simultaneously.
