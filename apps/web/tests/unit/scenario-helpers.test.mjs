import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import test from "node:test";
import {
  buildDashboardWithScenarioHref,
  buildScenariosHref,
  computeEffectiveVolumePreview,
  DEFAULT_OPTIMIZATION_ASSUMPTIONS,
  DEFAULT_SCENARIO_ASSUMPTIONS,
  formatSignedPercentVi,
  getAssumptionNatureLabel,
  getCostProvenanceMetaVi,
  getDistributionFamilyLabelVi,
  getFeasibilityMetaVi,
  getRiskAversionLabelVi,
  getShareModeLabelVi,
  getSimulationAuditEventLabelVi,
  normalizeObjectiveWeightsPct,
  parseScenarioInitialContextFromSearchParams,
} from "../../src/components/scenarios/scenario-helpers.ts";

test("buildScenariosHref and parseScenarioInitialContextFromSearchParams roundtrip scoped deep links", () => {
  const href = buildScenariosHref({
    tab: "compare",
    scenarioId: "scen_0123456789abcdef01",
    from: "decisions",
    contextLabel: "Cảnh báo danh mục Điện máy",
    startDate: "2026-10-01",
    endDate: "2026-10-31",
    category: "Điện máy",
    productId: "SKU_01",
    channel: "ONLINE",
    locationId: "loc_hn",
  });

  assert.ok(href.startsWith("/scenarios?"));
  const qs = href.split("?")[1];
  const parsed = parseScenarioInitialContextFromSearchParams(new URLSearchParams(qs));

  assert.equal(parsed.tab, "compare");
  assert.equal(parsed.scenarioId, "scen_0123456789abcdef01");
  assert.equal(parsed.originSurface, "decisions");
  assert.equal(parsed.originContextLabel, "Cảnh báo danh mục Điện máy");
  assert.deepEqual(parsed.filters, {
    start_date: "2026-10-01",
    end_date: "2026-10-31",
    category: "Điện máy",
    product_id: "SKU_01",
    channel: "ONLINE",
    location_id: "loc_hn",
    pinned_snapshot_id: null,
  });

  assert.equal(buildScenariosHref({}), "/scenarios");
  const fallbackParsed = parseScenarioInitialContextFromSearchParams(new URLSearchParams("tab=invalid"));
  assert.equal(fallbackParsed.tab, "builder");

  const simHref = buildScenariosHref({
    tab: "optimization",
    studyId: "sstd_0123456789abcdef0123",
    locationId: "loc_q1",
  });
  const simParsed = parseScenarioInitialContextFromSearchParams(
    new URLSearchParams(simHref.split("?")[1]),
  );
  assert.equal(simParsed.tab, "optimization");
  assert.equal(simParsed.studyId, "sstd_0123456789abcdef0123");
  assert.equal(
    getDistributionFamilyLabelVi("EMPIRICAL_BOOTSTRAP"),
    "Lấy mẫu thực nghiệm từ chuỗi ngày lịch sử",
  );
  assert.equal(getFeasibilityMetaVi("INFEASIBLE_EMPTY_SET").variant, "danger");
  assert.equal(
    getCostProvenanceMetaVi("USER_DECLARED_ASSUMPTION").variant,
    "warning",
  );
  assert.match(getRiskAversionLabelVi("CONSERVATIVE"), /CVaR|đuôi rủi ro/i);
});

test("computeEffectiveVolumePreview computes independent and user-declared ratio modes cleanly", () => {
  assert.equal(
    computeEffectiveVolumePreview({
      ...DEFAULT_SCENARIO_ASSUMPTIONS,
      volume_mode: "INDEPENDENT_ASSUMPTION",
      price_change_pct: 10,
      volume_change_pct: -4.25,
    }),
    -4.25,
  );

  assert.equal(
    computeEffectiveVolumePreview({
      ...DEFAULT_SCENARIO_ASSUMPTIONS,
      volume_mode: "USER_DECLARED_RATIO",
      price_change_pct: 10,
      declared_price_to_volume_ratio: -0.6,
      exogenous_volume_shift_pct: 2,
    }),
    -4,
  );
});

test("formatting and Vietnamese label helpers return crisp enterprise copy", () => {
  assert.equal(formatSignedPercentVi(null), "Chưa xác định");
  assert.equal(formatSignedPercentVi(5.5, 1), "+5,5%");
  assert.equal(formatSignedPercentVi(-3.2, 1), "-3,2%");
  assert.equal(formatSignedPercentVi(0, 1), "0,0%");

  assert.equal(
    getAssumptionNatureLabel("USER_DECLARED_SENSITIVITY_RATIO"),
    "Giả định tỷ số do người dùng tự khai báo",
  );
  assert.equal(
    getAssumptionNatureLabel("EXPLICIT_ASSUMPTION"),
    "Giả định đơn giá & sản lượng độc lập",
  );

  assert.equal(getShareModeLabelVi("PRIVATE"), "Chỉ mình tôi");
  assert.equal(getShareModeLabelVi("ROLES"), "Chia sẻ theo vai trò");
  assert.equal(getShareModeLabelVi("USERS"), "Chia sẻ cho thành viên");
  assert.equal(DEFAULT_OPTIMIZATION_ASSUMPTIONS.lead_time_max_delay_days, 2);
  assert.equal(
    getSimulationAuditEventLabelVi("DECISION_PROPOSAL_LINKED"),
    "Chuyển đề xuất phê duyệt",
  );
  assert.equal(
    getSimulationAuditEventLabelVi("STUDY_ARCHIVED"),
    "Lưu trữ phương án",
  );
  assert.deepEqual(normalizeObjectiveWeightsPct(0.55, 0.3, 0.15), {
    profitPct: 55,
    fillPct: 30,
    riskPct: 15,
  });
  assert.deepEqual(normalizeObjectiveWeightsPct(0, 0, 0), {
    profitPct: 55,
    fillPct: 30,
    riskPct: 15,
  });
  const wCustom = normalizeObjectiveWeightsPct(2, 1, 1);
  assert.equal(wCustom.profitPct + wCustom.fillPct + wCustom.riskPct, 100);
  assert.equal(
    buildDashboardWithScenarioHref("scen_abc 123"),
    "/dashboard?scenario_id=scen_abc%20123",
  );
});

test("SCENARIO-37 frontend files do not leak forbidden demo/technical jargon", () => {
  const webRoot = path.resolve(import.meta.dirname, "../..");
  for (const rel of [
    "src/components/scenarios/scenarios-view.tsx",
    "src/components/scenarios/simulation-optimization-panels.tsx",
    "src/app/scenarios/page.tsx",
  ]) {
    const content = fs.readFileSync(path.join(webRoot, rel), "utf8");
    assert.equal(/\bdemo\b|giả lập|dữ liệu mẫu|\bsynthetic\b|\bmock\b/i.test(content), false, `Forbidden term found in ${rel}`);
  }
});
