import assert from "node:assert/strict";
import test from "node:test";
import {
  DEDUP_STRATEGY_LABELS_VI,
  formatMissingPrerequisiteVi,
  formatStorageBytesVi,
  getMigrationStatusMetaVi,
  getProvisioningStatusMetaVi,
  getRestoreStatusMetaVi,
  getSchemaCompatResultMetaVi,
  mapToolDisplayNameVi,
} from "../../src/components/lakehouse/lakehouse-lifecycle-helpers.ts";

test("formatStorageBytesVi formats zero, KB, and MB cleanly in Vietnamese locale", () => {
  assert.equal(formatStorageBytesVi(0), "0 B");
  assert.equal(formatStorageBytesVi(512), "512 B");
  assert.equal(formatStorageBytesVi(2048), "2,0 KB");
  assert.equal(formatStorageBytesVi(2 * 1024 * 1024), "2,00 MB");
});

test("LAKE-72 lifecycle helpers return honest Vietnamese labels without banned technical jargon", () => {
  assert.equal(
    getProvisioningStatusMetaVi("NOT_PROVISIONED").label,
    "Chưa cấp phát hạ tầng",
  );
  assert.equal(
    getProvisioningStatusMetaVi("ACTIVE_LOCAL").variant,
    "success",
  );
  assert.equal(
    getSchemaCompatResultMetaVi("BREAKING_INCOMPATIBLE").variant,
    "danger",
  );
  assert.equal(
    getMigrationStatusMetaVi("BLOCKED_INFRA_NOT_PROVISIONED").variant,
    "warning",
  );
  assert.equal(getRestoreStatusMetaVi("PASSED").variant, "success");
  assert.equal(getRestoreStatusMetaVi("NOT_VERIFIED").variant, "neutral");

  const translated = [
    mapToolDisplayNameVi("duckdb"),
    mapToolDisplayNameVi("pyiceberg"),
    formatMissingPrerequisiteVi("MISSING_DRIVER:pyiceberg==0.8.1"),
    formatMissingPrerequisiteVi("MISSING_DUCKDB_EXTENSION:iceberg"),
    DEDUP_STRATEGY_LABELS_VI.STRICT_REJECT_DUPLICATE,
  ].join(" ");
  assert.doesNotMatch(
    translated,
    /DuckDB|Parquet|PostgreSQL|Bronze|Silver|Gold|Iceberg/i,
  );
});
