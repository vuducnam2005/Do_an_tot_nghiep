import assert from "node:assert/strict";
import test from "node:test";
import {
  CONNECTOR_TYPE_LABELS_VI,
  defaultPortForDatabaseType,
  defaultSchemaForDatabaseType,
  ERP_PROFILE_OPTIONS,
  formatObservedLagVi,
  formatObservedLatencyVi,
  getOverviewSlaBadgeMeta,
  isDatabaseConnectorType,
  isPosErpConnectorType,
  isPullConnectorType,
  POS_PROFILE_OPTIONS,
} from "../../src/components/sources/connect-helpers.ts";
import { containsTechnicalTerms } from "../../src/lib/plain-language.ts";

test("connector type classification and database defaults are accurate", () => {
  assert.equal(isDatabaseConnectorType("POSTGRES_READ"), true);
  assert.equal(isDatabaseConnectorType("MYSQL_READ"), true);
  assert.equal(isDatabaseConnectorType("SQLSERVER_READ"), true);
  assert.equal(isDatabaseConnectorType("POS_HTTP_READ"), false);

  assert.equal(isPosErpConnectorType("POS_HTTP_READ"), true);
  assert.equal(isPosErpConnectorType("ERP_HTTP_READ"), true);
  assert.equal(isPosErpConnectorType("CDC_EVENT_INTAKE"), false);

  assert.equal(isPullConnectorType("POSTGRES_READ"), true);
  assert.equal(isPullConnectorType("POS_HTTP_READ"), true);
  assert.equal(isPullConnectorType("CDC_EVENT_INTAKE"), false);
  assert.equal(isPullConnectorType("MANUAL_FILE"), false);

  assert.equal(defaultPortForDatabaseType("POSTGRES_READ"), 5432);
  assert.equal(defaultPortForDatabaseType("MYSQL_READ"), 3306);
  assert.equal(defaultPortForDatabaseType("SQLSERVER_READ"), 1433);
  assert.equal(defaultSchemaForDatabaseType("SQLSERVER_READ"), "dbo");
});

test("observed latency, lag formatters and SLA badge meta stay honest without fake values", () => {
  assert.equal(formatObservedLatencyVi(null), "Chưa có phép đo");
  assert.equal(formatObservedLatencyVi(42), "42 ms");
  assert.equal(formatObservedLatencyVi(1850), "1,85 giây");

  assert.equal(formatObservedLagVi(null), "Chưa có phép đo");
  assert.equal(formatObservedLagVi(25), "25 giây");
  assert.equal(formatObservedLagVi(300), "5 phút");
  assert.equal(formatObservedLagVi(7200), "2,0 giờ");

  assert.equal(getOverviewSlaBadgeMeta("UNMEASURED").variant, "neutral");
  assert.equal(getOverviewSlaBadgeMeta("WITHIN_SLA").variant, "success");
  assert.equal(getOverviewSlaBadgeMeta("SLA_BREACHED").variant, "warning");
});

test("all connector labels and POS/ERP profile descriptions contain clean Vietnamese copy", () => {
  for (const label of Object.values(CONNECTOR_TYPE_LABELS_VI)) {
    assert.equal(containsTechnicalTerms(label), false, `Forbidden term in: ${label}`);
  }
  for (const item of [...POS_PROFILE_OPTIONS, ...ERP_PROFILE_OPTIONS]) {
    assert.equal(containsTechnicalTerms(item.label), false, `Forbidden term in: ${item.label}`);
  }
});
