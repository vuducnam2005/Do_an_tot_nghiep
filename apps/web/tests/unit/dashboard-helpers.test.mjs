import assert from "node:assert/strict";
import test from "node:test";
import {
  formatForecastDateRangeVi,
  formatReportSnapshotLabelVi,
} from "../../src/lib/formatters/retail.ts";
import {
  areDashboardFiltersEqual,
  buildAnalyticsHrefFromDashboardFilters,
  buildAssistantHrefFromDashboardFilters,
  buildCombinedTrendSeries,
  buildDefaultPermittedWidgets,
  buildExecutiveReportHrefFromDashboardFilters,
  buildForecastingHrefFromDashboardFilters,
  buildMetricTrendSeries,
  buildReconciledCategorySlices,
  buildReportsHrefFromDashboardFilters,
  computeCalendarMonthRange,
  computePresetDateRange,
  countInclusiveCalendarDays,
  countSecondaryDashboardFilters,
  DEFAULT_DASHBOARD_FILTERS,
  formFiltersToSavedFilterState,
  getAiStatusHeaderBadge,
  getForecastErrorCardInfo,
  getGrowthKpiDisplay,
  getMetricComparisonBadge,
  getQualitySummaryDisplay,
  getScopedForecastErrorCardInfo,
  getUserInitials,
  getWidgetColSpanClass,
  hasActiveScopeFilter,
  isDashboardFilterSupportedForScopedForecast,
  isDateRangeOutsideAvailableData,
  isForecastAlignedForDashboard,
  isScopedForecastAlignedForDashboard,
  moveVisibleWidgetPlacement,
  moveWidgetPlacement,
  parseDashboardFiltersFromSearchParams,
  reconcileProductOnCategoryChange,
  reorderWidgetById,
  resolveDashboardFetchPlan,
  resolveDashboardScopedForecastTarget,
  savedFilterStateToFormFilters,
  selectTopPriorityRecommendations,
  serializeDashboardFiltersToQuery,
  setWidgetSize,
  setWidgetVisibility,
  sliceTrendPointsByWindow,
  stripRawSnapshotIdsVi,
  validateDashboardDateRange,
} from "../../src/components/dashboard/dashboard-helpers.ts";

const SAMPLE_POINTS = [
  { date: "2026-11-20", revenue: 100000, orders_count: 2, units_sold: 5 },
  { date: "2026-11-21", revenue: 150000, orders_count: 3, units_sold: 7 },
  { date: "2026-11-22", revenue: 120000, orders_count: 2, units_sold: 4 },
];

const SAMPLE_FORECAST = {
  forecast_id: "fc-1",
  model_id: "m-1",
  model_type: "ridge",
  model_display_name: "Ridge",
  generated_at: "2026-11-23T00:00:00Z",
  cutoff_date: "2026-11-22",
  forecast_start_date: "2026-11-23",
  forecast_end_date: "2026-11-29",
  forecast_horizon: 7,
  total_forecast_revenue: 900000,
  currency: "VND",
  interval_status: "CALIBRATED",
  interval_method: "split_conformal_abs_residual_per_step",
  predictions: [
    {
      step: 1,
      date: "2026-11-23",
      predicted_revenue: 130000,
      lower_bound: 90000,
      upper_bound: 170000,
      confidence_level: 0.8,
    },
  ],
  historical_context: [],
  metrics_summary: {
    mae: 10000,
    rmse: 12000,
    wape: 0.1204,
    mape: null,
    test_days: 14,
  },
  data_classification: "DEMO_SYNTHETIC_DATA",
  is_demo: true,
  disclaimer: "Tham khảo",
};

const SAMPLE_FORECAST_STATUS = {
  status: "READY",
  model_status: "RELEASED",
  data_readiness: "READY",
  active_model_id: "m-1",
  active_model_type: "ridge",
  active_model_name: "Ridge",
  last_trained_at: "2026-11-23T00:00:00Z",
  training_data_days: 730,
  forecast_horizon: 7,
  active_mae: 10000,
  active_wape: 0.1204,
  data_classification: "DEMO_SYNTHETIC_DATA",
  message: "OK",
};

test("buildCombinedTrendSeries attaches forecast only for unfiltered revenue metric", () => {
  const aligned = isForecastAlignedForDashboard(
    SAMPLE_FORECAST_STATUS,
    SAMPLE_FORECAST,
    false,
  );
  assert.equal(aligned, true);
  assert.equal(
    isForecastAlignedForDashboard(SAMPLE_FORECAST_STATUS, SAMPLE_FORECAST, true),
    false,
  );

  const revenueSeries = buildCombinedTrendSeries(
    SAMPLE_POINTS,
    SAMPLE_FORECAST,
    "revenue",
    true,
  );
  assert.equal(revenueSeries.length, 4);
  assert.equal(revenueSeries[3].actualValue, null);
  assert.equal(revenueSeries[3].forecastValue, 130000);
  assert.deepEqual(revenueSeries[3].intervalRange, [90000, 170000]);

  const ordersSeries = buildCombinedTrendSeries(
    SAMPLE_POINTS,
    SAMPLE_FORECAST,
    "orders",
    true,
  );
  assert.equal(ordersSeries.length, 3);
  assert.equal(ordersSeries[0].actualValue, 2);
});

test("getForecastErrorCardInfo reports WAPE error cleanly and never computes 100-WAPE", () => {
  const info = getForecastErrorCardInfo(
    SAMPLE_FORECAST_STATUS,
    SAMPLE_FORECAST,
    false,
  );
  assert.equal(info.isAvailable, true);
  assert.equal(info.valueText, "12,04%");
  assert.doesNotMatch(info.valueText, /87,96|97,4/);

  const filtered = getForecastErrorCardInfo(
    SAMPLE_FORECAST_STATUS,
    SAMPLE_FORECAST,
    true,
  );
  assert.equal(filtered.isAvailable, false);
  assert.equal(filtered.valueText, "Không áp dụng");

  const mismatch = getForecastErrorCardInfo(
    { ...SAMPLE_FORECAST_STATUS, status: "SOURCE_MISMATCH" },
    SAMPLE_FORECAST,
    false,
  );
  assert.equal(mismatch.isAvailable, false);
  assert.equal(mismatch.valueText, "Cần cập nhật");
});

test("selectTopPriorityRecommendations uses deterministic priority labels without fake percentages", () => {
  const items = selectTopPriorityRecommendations(
    {
      status: "READY",
      method: "RULE_BASED",
      rule_set_version: "ds-06-v1",
      data_mode: "DEMO_SYNTHETIC_DATA",
      is_demo: true,
      source_layer: "gold_parquet",
      currency: "VND",
      applied_filters: { window_days: 7, as_of_date: null, category: null },
      applied_product_filter: { q: null, alert_filter: "ALL" },
      available_categories: [],
      current_period: {
        start_date: null,
        end_date: null,
        expected_days: 7,
        observed_days: 7,
        total_revenue: 100,
        total_orders: 1,
        total_units_sold: 1,
        total_records: 1,
        average_order_value: 100,
      },
      previous_period: {
        start_date: null,
        end_date: null,
        expected_days: 7,
        observed_days: 7,
        total_revenue: 150,
        total_orders: 2,
        total_units_sold: 2,
        total_records: 2,
        average_order_value: 75,
      },
      rules: [
        {
          rule_id: "R1",
          rule_code: "REVENUE_DECLINE",
          title: "Doanh thu giảm so kỳ trước",
          status: "TRIGGERED",
          reason_code: null,
          severity: "WARNING",
          metric_name: "revenue_change_pct",
          threshold_label: "<= -10%",
          threshold_value: -10,
          observed_value: -33.3,
          summary: "Doanh thu giảm 33,3% trong 7 ngày gần nhất.",
          suggested_actions: [],
          limitations: [],
          evidence: null,
        },
      ],
      inventory_summary: {
        status: "READY",
        has_snapshot: true,
        provenance_status: "MATCHED",
        provenance_message: null,
        snapshot_date: "2026-11-23",
        total_active_products: 1,
        total_catalog_products: 1,
        total_on_hand_units: 0,
        locations_count: 1,
        out_of_stock_count: 1,
        low_stock_count: 0,
        attention_count: 1,
        high_stock_count: 0,
        missing_data_count: 0,
        unmatched_sales_products_count: 0,
      },
      forecast_context: {
        status: "READY",
        provenance_status: "MATCHED",
        scope: "overall_revenue",
        message: "OK",
        forecast_horizon: 7,
        forecast_start_date: null,
        forecast_end_date: null,
        total_forecast_revenue: null,
        currency: "VND",
      },
      product_alerts: [
        {
          target_key: "PRODUCT:P1",
          product_id: "P1",
          catalog_public_id: null,
          product_name: "Gạo thơm",
          category: "Thực phẩm",
          alert_type: "OUT_OF_STOCK_WITH_DEMAND",
          severity: "CRITICAL",
          summary: "Đã hết hàng tại kho nhưng vẫn có sức mua.",
          units_sold_in_window: 10,
          revenue_in_window: 1000000,
          on_hand_quantity: 0,
          pending_po_inbound_quantity: 24,
          reorder_point: 10,
          estimated_days_of_cover: 0,
          suggested_order_quantity: null,
          missing_inputs: [],
          limitations: [],
          evidence: {},
          latest_review: null,
        },
      ],
      limitations: [],
      disclaimer: "Tham khảo",
    },
    3,
  );
  assert.equal(items.length, 2);
  assert.equal(items[0].priorityLabel, "Ưu tiên cao");
  assert.match(items[1].subtitle, /Chờ nhập mua: 24/);
  assert.doesNotMatch(items[0].priorityLabel, /%/);
});

test("getQualitySummaryDisplay, getUserInitials, getAiStatusHeaderBadge, and sliceTrendPointsByWindow behave cleanly", () => {
  const qrSummary = getQualitySummaryDisplay({
    lakehouse_mode: "LIGHTWEIGHT_MEDALLION",
    storage_engine: "DuckDB + Apache Parquet",
    operational_db_status: "READY",
    gold_ready: true,
    bronze_batch_count: 1,
    bronze_batches: [],
    published_manifest: null,
    latest_quality_report: {
      batch_id: "b1",
      silver_run_id: "s1",
      source_name: "sales",
      source_checksum_sha256: "abc",
      data_classification: "DEMO_SYNTHETIC_DATA",
      checked_at: "2026-11-24T00:00:00Z",
      input_row_count: 1000,
      valid_row_count: 996,
      rejected_row_count: 4,
      rejection_rate: 0.004,
      warning_count: 0,
      error_breakdown: {},
      warning_breakdown: {},
      currencies_detected: ["VND"],
      excluded_cancelled_count: 0,
      assumptions_applied: [],
      quality_gate_passed: true,
      failure_reason: null,
    },
    rejected_records_preview: [],
  });
  assert.ok(qrSummary);
  assert.equal(qrSummary.passRatePercentText, "99,6%");
  assert.equal(qrSummary.operationalDbLabel, "Đã kết nối");

  assert.equal(getUserInitials("Quản trị viên", "admin"), "QV");
  assert.equal(getUserInitials("Admin", "admin"), "AD");
  assert.equal(sliceTrendPointsByWindow(SAMPLE_POINTS, "7d").length, 3);
  assert.equal(
    getAiStatusHeaderBadge({
      provider: "gemini",
      configured: true,
      sdk_installed: true,
      model_configured: true,
      generation_enabled: true,
      can_generate: true,
      status: "READY_WITH_API_KEY",
      capabilities_enabled_in_phase: "GROUNDED_ANALYTICS_INSIGHTS",
      message: "OK",
    }).label,
    "Trợ lý AI: Sẵn sàng",
  );
});

test("URL filter parsing, serialization, and analytics drilldown href enforce safe defaults", () => {
  const parsed = parseDashboardFiltersFromSearchParams(
    new URLSearchParams(
      "start_date=2026-10-01&end_date=2026-10-31&category=Đồ uống&channel=Trực tuyến&product_id=P-1&location_id=loc_0123456789abcdef&grain=month&compare_mode=previous_period",
    ),
  );
  assert.deepEqual(parsed, {
    startDate: "2026-10-01",
    endDate: "2026-10-31",
    category: "Đồ uống",
    productId: "P-1",
    channel: "Trực tuyến",
    locationId: "loc_0123456789abcdef",
    grain: "month",
    compareMode: "previous_period",
  });
  assert.equal(hasActiveScopeFilter(parsed), true);
  assert.equal(hasActiveScopeFilter(DEFAULT_DASHBOARD_FILTERS), false);

  const reserialized = serializeDashboardFiltersToQuery(parsed);
  assert.match(reserialized, /grain=month/);
  assert.match(reserialized, /compare_mode=previous_period/);
  assert.match(reserialized, /location_id=loc_0123456789abcdef/);
  assert.equal(serializeDashboardFiltersToQuery(DEFAULT_DASHBOARD_FILTERS), "");

  // Invalid date / reversed date / unknown grain fall back safely
  const sanitized = parseDashboardFiltersFromSearchParams(
    new URLSearchParams(
      "start_date=2026-11-10&end_date=2026-11-01&grain=bad&compare_mode=hack",
    ),
  );
  assert.equal(sanitized.startDate, "");
  assert.equal(sanitized.endDate, "");
  assert.equal(sanitized.grain, "day");
  assert.equal(sanitized.compareMode, "none");

  assert.equal(
    buildAnalyticsHrefFromDashboardFilters({
      startDate: "2026-10-01",
      endDate: "",
      category: "Bánh kẹo",
    }),
    "/analytics?start_date=2026-10-01&category=B%C3%A1nh+k%E1%BA%B9o",
  );
  assert.equal(
    buildAnalyticsHrefFromDashboardFilters(
      {
        startDate: "2026-10-01",
        endDate: "2026-10-31",
        category: "Đồ uống",
        productId: "P-1",
        channel: "Trực tuyến",
        locationId: "loc_0123456789abcdef",
        grain: "month",
        compareMode: "previous_period",
      },
      { tab: "decomposition" },
    ),
    "/analytics?start_date=2026-10-01&end_date=2026-10-31&category=%C4%90%E1%BB%93+u%E1%BB%91ng&product_id=P-1&channel=Tr%E1%BB%B1c+tuy%E1%BA%BFn&location_id=loc_0123456789abcdef&grain=month&compare_mode=previous_period&tab=decomposition",
  );
});

test("buildMetricTrendSeries & growth/comparison helpers follow grain, zero-denominator, and forecast gates", () => {
  // Forecast disallowed when grain !== "day"
  assert.equal(
    isForecastAlignedForDashboard(SAMPLE_FORECAST_STATUS, SAMPLE_FORECAST, false, "month"),
    false,
  );

  const metricSeries = [
    {
      bucket_start: "2026-11-20",
      bucket_end: "2026-11-20",
      is_missing_day: false,
      values: {
        gross_revenue: 100000,
        distinct_orders: 2,
        units_sold: 5,
        average_order_value: 50000,
      },
    },
    {
      bucket_start: "2026-11-21",
      bucket_end: "2026-11-21",
      is_missing_day: false,
      values: {
        gross_revenue: 150000,
        distinct_orders: 3,
        units_sold: 7,
        average_order_value: 50000,
      },
    },
  ];
  const compSeries = [
    {
      bucket_start: "2026-11-13",
      bucket_end: "2026-11-13",
      is_missing_day: false,
      values: {
        gross_revenue: 80000,
        distinct_orders: 1,
        units_sold: 4,
        average_order_value: 80000,
      },
    },
  ];

  const combined = buildMetricTrendSeries({
    series: metricSeries,
    comparisonSeries: compSeries,
    forecast: SAMPLE_FORECAST,
    metric: "revenue",
    grain: "day",
    canOverlayForecast: true,
  });
  assert.equal(combined.length, 3);
  assert.equal(combined[0].comparisonValue, 80000);
  assert.equal(combined[0].comparisonDate, "2026-11-13");
  assert.equal(combined[1].comparisonValue, null);
  assert.equal(combined[2].forecastValue, 130000);

  // Month grain must never include forecast overlay even if passed true
  const monthSeries = buildMetricTrendSeries({
    series: metricSeries,
    comparisonSeries: compSeries,
    forecast: SAMPLE_FORECAST,
    metric: "revenue",
    grain: "month",
    canOverlayForecast: true,
  });
  assert.equal(monthSeries.length, 2);

  // Growth display edge cases
  assert.equal(getGrowthKpiDisplay(null, "none", "VND").valueText, "Chưa bật");
  assert.equal(
    getGrowthKpiDisplay(
      {
        compare_mode: "previous_period",
        comparison_period: null,
        comparison_status: "NO_DATA_IN_COMPARISON_PERIOD",
        previous_value: null,
        delta: null,
        pct_change: null,
        pct_change_status: "NOT_APPLICABLE",
        expected_days: 7,
        observed_days: 0,
        coverage_ratio: 0,
      },
      "previous_period",
      "VND",
    ).badgeText,
    "Thiếu kỳ trước",
  );
  const zeroDenom = getGrowthKpiDisplay(
    {
      compare_mode: "previous_period",
      comparison_period: null,
      comparison_status: "READY",
      previous_value: 0,
      delta: 500000,
      pct_change: null,
      pct_change_status: "ZERO_DENOMINATOR",
      expected_days: 7,
      observed_days: 7,
      coverage_ratio: 1,
    },
    "previous_period",
    "VND",
  );
  assert.equal(zeroDenom.badgeText, "Kỳ trước = 0");
  assert.equal(
    getMetricComparisonBadge(
      {
        compare_mode: "previous_period",
        comparison_period: null,
        comparison_status: "READY",
        previous_value: 100000,
        delta: 25000,
        pct_change: 25.0,
        pct_change_status: "COMPUTED",
        expected_days: 7,
        observed_days: 7,
        coverage_ratio: 1,
      },
      "previous_period",
    )?.text,
    "+25,0%",
  );
});

test("buildReportsHrefFromDashboardFilters maps dashboard filters to all contextual report types", () => {
  const baseFilters = {
    startDate: "2026-10-01",
    endDate: "2026-10-31",
    category: "Đồ uống",
    productId: "P-1",
    channel: "Trực tuyến",
    locationId: "loc_0123456789abcdef",
    grain: "month",
    compareMode: "previous_period",
  };

  const d14Href = buildReportsHrefFromDashboardFilters(baseFilters);
  assert.match(d14Href, /^\/reports\?/);
  assert.match(d14Href, /report_type=period_revenue/);
  assert.match(d14Href, /grain=month/);
  assert.match(d14Href, /compare_mode=previous_period/);
  assert.match(d14Href, /location_id=loc_0123456789abcdef/);

  const varianceHref = buildReportsHrefFromDashboardFilters(
    { ...baseFilters, compareMode: "none" },
    { reportType: "variance_comparison" },
  );
  assert.match(varianceHref, /report_type=variance_comparison/);
  assert.match(varianceHref, /compare_mode=previous_period/);

  assert.equal(
    buildReportsHrefFromDashboardFilters(baseFilters, {
      reportType: "data_quality_governance",
    }),
    "/reports?report_type=data_quality_governance",
  );
  assert.equal(
    buildReportsHrefFromDashboardFilters(baseFilters, {
      reportType: "revenue_forecast_7d",
    }),
    "/reports?report_type=revenue_forecast_7d",
  );
});

test("DASH-47 widget catalog defaults, reorder, resize, visibility guard, and filter roundtrip behave deterministically", () => {
  const adminWidgets = buildDefaultPermittedWidgets({
    canViewAnalytics: true,
    canViewOrg: true,
    canViewDecisions: true,
    canViewAnomalies: true,
    canViewForecast: true,
    canViewDataQuality: true,
    canViewInventory: true,
  });
  assert.equal(adminWidgets.length, 12);
  assert.equal(adminWidgets[0].widget_id, "kpi_summary_strip");
  assert.equal(
    adminWidgets.some((w) => w.widget_id === "inventory_operations"),
    true,
  );
  assert.equal(
    adminWidgets.some((w) => w.widget_id === "anomaly_summary"),
    true,
  );
  assert.equal(
    adminWidgets.some((w) => w.widget_id === "customer_analytics"),
    false,
  );
  assert.equal(
    buildAssistantHrefFromDashboardFilters(
      { ...DEFAULT_DASHBOARD_FILTERS, category: "Đồ uống", compareMode: "previous_period" },
      "D19",
    ),
    "/assistant?from=dashboard&widget=D19&category=%C4%90%E1%BB%93+u%E1%BB%91ng&compare_mode=previous_period",
  );

  const viewerWidgets = buildDefaultPermittedWidgets({
    canViewAnalytics: true,
    canViewOrg: true,
    canViewDecisions: true,
    canViewForecast: true,
    canViewDataQuality: false,
    canViewInventory: false,
  });
  assert.equal(
    viewerWidgets.some((w) => w.widget_id === "inventory_operations"),
    false,
  );
  assert.equal(
    viewerWidgets.some((w) => w.widget_id === "data_quality_summary"),
    false,
  );

  // Move up/down and drag reorder
  const movedDown = moveWidgetPlacement(
    adminWidgets,
    "kpi_summary_strip",
    "down",
  );
  assert.equal(movedDown[0].widget_id, "revenue_trend_chart");
  assert.equal(movedDown[1].widget_id, "kpi_summary_strip");

  const reordered = reorderWidgetById(
    adminWidgets,
    "branch_performance",
    "kpi_summary_strip",
  );
  assert.equal(reordered[0].widget_id, "branch_performance");

  // Inline visible move skips hidden items
  const withHidden = setWidgetVisibility(
    adminWidgets,
    "revenue_trend_chart",
    false,
  );
  const inlineMoved = moveVisibleWidgetPlacement(
    withHidden,
    "category_breakdown",
    "up",
  );
  assert.equal(inlineMoved[0].widget_id, "category_breakdown");

  // Never allow hiding all widgets (at least 1 must remain visible)
  let current = viewerWidgets;
  for (const w of viewerWidgets) {
    current = setWidgetVisibility(current, w.widget_id, false);
  }
  assert.equal(
    current.filter((w) => w.visible).length,
    1,
    "Expected at least 1 widget to remain visible",
  );

  // Resize and grid col spans
  const resized = setWidgetSize(adminWidgets, "revenue_trend_chart", "full");
  assert.equal(
    resized.find((w) => w.widget_id === "revenue_trend_chart")?.size,
    "full",
  );
  assert.equal(getWidgetColSpanClass("third"), "lg:col-span-6 xl:col-span-4");
  assert.equal(getWidgetColSpanClass("half"), "lg:col-span-6");
  assert.equal(getWidgetColSpanClass("full"), "lg:col-span-12");

  // Saved filter roundtrip
  const savedState = formFiltersToSavedFilterState({
    startDate: "2026-10-01",
    endDate: "2026-10-31",
    category: "Đồ uống",
    productId: "",
    channel: "Trực tuyến",
    locationId: "loc_0123456789abcdef",
    grain: "week",
    compareMode: "previous_period",
  });
  assert.equal(savedState.product_id, null);
  assert.equal(savedState.grain, "week");
  const roundtrip = savedFilterStateToFormFilters(savedState);
  assert.equal(roundtrip.startDate, "2026-10-01");
  assert.equal(roundtrip.productId, "");
  assert.equal(roundtrip.locationId, "loc_0123456789abcdef");
});

test("FORECAST-33A scoped forecast helpers support overall + category and block unsupported sub-filters", () => {
  const categoryFilters = {
    ...DEFAULT_DASHBOARD_FILTERS,
    category: "Đồ uống",
  };
  const branchFilters = {
    ...DEFAULT_DASHBOARD_FILTERS,
    category: "Đồ uống",
    locationId: "loc_01",
  };

  assert.equal(isDashboardFilterSupportedForScopedForecast(DEFAULT_DASHBOARD_FILTERS), true);
  assert.equal(isDashboardFilterSupportedForScopedForecast(categoryFilters), true);
  assert.equal(isDashboardFilterSupportedForScopedForecast(branchFilters), false);

  const readyCategoryScoped = {
    status: "READY",
    scope_type: "category",
    segment_key: "Đồ uống",
    category: "Đồ uống",
    target_metric: "revenue",
    unit_code: "VND",
    currency: "VND",
    horizon: 14,
    protocol_version: "target-aware-h14-multifold-v2",
    suite_run_id: "suite_1",
    model_id: "m_1",
    model_type: "ridge",
    model_status: "RELEASED",
    champion_is_ml: true,
    ml_beats_best_baseline_cv: true,
    ml_beats_best_baseline_holdout: true,
    data_readiness: "READY",
    observed_days: 730,
    active_sales_days: 730,
    in_life_zero_days: 0,
    pre_introduction_days: 0,
    minimum_required_days: 125,
    readiness_message_vi: "Đủ điều kiện",
    generated_at: "2026-11-24T00:00:00Z",
    cutoff_date: "2026-11-23",
    forecast_start_date: "2026-11-24",
    forecast_end_date: "2026-12-07",
    total_predicted_value: 4_500_000,
    average_daily_predicted: 321_429,
    holdout_mae: 25_000,
    holdout_rmse: 31_000,
    holdout_wape: 0.112,
    cv_mean_wape: 0.125,
    interval_status: "CALIBRATED",
    interval_method: "split_conformal_abs_residual_per_step",
    nominal_coverage: 0.8,
    empirical_coverage: 0.82,
    snapshot_id: "snap_1",
    data_fingerprint: "fp_1",
    data_classification: "DEMO_SYNTHETIC_DATA",
    is_demo: true,
    historical_context: [{ date: "2026-11-23", actual_value: 310_000 }],
    predictions: [
      {
        step: 1,
        date: "2026-11-24",
        predicted_value: 320_000,
        lower_bound: 280_000,
        upper_bound: 360_000,
        confidence_level: 0.8,
      },
    ],
  };

  assert.equal(isScopedForecastAlignedForDashboard(readyCategoryScoped, categoryFilters), true);
  assert.equal(isScopedForecastAlignedForDashboard(readyCategoryScoped, branchFilters), false);

  const errCard = getScopedForecastErrorCardInfo(readyCategoryScoped, categoryFilters);
  assert.equal(errCard.isAvailable, true);
  assert.equal(errCard.valueText, "12,50%");
  assert.match(errCard.subtitle, /Danh mục Đồ uống/);
  assert.equal(errCard.statusLabel, "14 ngày");

  const insufficientScoped = {
    ...readyCategoryScoped,
    status: "INSUFFICIENT_DATA",
    observed_days: 88,
    minimum_required_days: 93,
    predictions: [],
  };
  const insCard = getScopedForecastErrorCardInfo(insufficientScoped, {
    ...DEFAULT_DASHBOARD_FILTERS,
    category: "Đồ gia dụng nhỏ",
  });
  assert.equal(insCard.isAvailable, false);
  assert.equal(insCard.valueText, "Chưa đủ lịch sử");
  assert.match(insCard.subtitle, /88\/93/);

  // Overlay works for units (quantity) as well as revenue
  const unitsOverlay = buildMetricTrendSeries({
    series: [
      {
        bucket_start: "2026-11-23",
        bucket_end: "2026-11-23",
        values: { gross_revenue: 310_000, distinct_orders: 10, units_sold: 42 },
      },
    ],
    comparisonSeries: [],
    forecast: null,
    scopedForecast: {
      ...readyCategoryScoped,
      target_metric: "quantity",
      unit_code: "UNITS",
      predictions: [
        {
          step: 1,
          date: "2026-11-24",
          predicted_value: 48,
          lower_bound: 40,
          upper_bound: 56,
          confidence_level: 0.8,
        },
      ],
    },
    metric: "units",
    grain: "day",
    canOverlayForecast: true,
  });
  assert.equal(unitsOverlay.length, 2);
  assert.equal(unitsOverlay[1].forecastValue, 48);
  assert.deepEqual(unitsOverlay[1].intervalRange, [40, 56]);
});

test("FORECAST-33B dashboard helpers support product, location, order_count overlay, and H=30 deep-link", () => {
  const productFilters = {
    ...DEFAULT_DASHBOARD_FILTERS,
    productId: "DA22-P-0052",
  };
  const locationFilters = {
    ...DEFAULT_DASHBOARD_FILTERS,
    locationId: "loc_branch_01",
  };
  const crossSliceFilters = {
    ...DEFAULT_DASHBOARD_FILTERS,
    productId: "DA22-P-0052",
    locationId: "loc_branch_01",
  };

  assert.deepEqual(resolveDashboardScopedForecastTarget(productFilters), {
    supported: true,
    scopeType: "product",
    productId: "DA22-P-0052",
  });
  assert.deepEqual(resolveDashboardScopedForecastTarget(locationFilters), {
    supported: true,
    scopeType: "location",
    locationId: "loc_branch_01",
  });
  assert.equal(resolveDashboardScopedForecastTarget(crossSliceFilters).supported, false);

  assert.equal(
    buildForecastingHrefFromDashboardFilters(productFilters, 30),
    "/forecasting?scope_type=product&product_id=DA22-P-0052&horizon=30",
  );
  assert.equal(
    buildForecastingHrefFromDashboardFilters(locationFilters, 14),
    "/forecasting?scope_type=location&location_id=loc_branch_01&horizon=14",
  );

  const readyProductH30 = {
    status: "READY",
    scope_type: "product",
    segment_key: "DA22-P-0052",
    category: "Gạo và ngũ cốc đóng gói",
    product_id: "DA22-P-0052",
    product_name: "Gạo thơm túi 5kg",
    target_metric: "revenue",
    unit_code: "VND",
    currency: "VND",
    horizon: 30,
    protocol_version: "target-aware-h30-multifold-v2",
    model_status: "RELEASED",
    data_readiness: "READY",
    observed_days: 730,
    active_sales_days: 720,
    in_life_zero_days: 10,
    pre_introduction_days: 0,
    minimum_required_days: 231,
    readiness_message_vi: "Đủ điều kiện",
    cv_mean_wape: 0.141,
    interval_status: "CALIBRATED",
    data_classification: "DEMO_SYNTHETIC_DATA",
    is_demo: true,
    historical_context: [],
    predictions: [
      {
        step: 1,
        date: "2026-11-24",
        predicted_value: 450_000,
        lower_bound: 380_000,
        upper_bound: 520_000,
        confidence_level: 0.8,
      },
    ],
  };
  assert.equal(isScopedForecastAlignedForDashboard(readyProductH30, productFilters), true);
  assert.equal(isScopedForecastAlignedForDashboard(readyProductH30, locationFilters), false);
  const prodCard = getScopedForecastErrorCardInfo(readyProductH30, productFilters);
  assert.equal(prodCard.isAvailable, true);
  assert.equal(prodCard.valueText, "14,10%");
  assert.match(prodCard.subtitle, /Mặt hàng Gạo thơm túi 5kg/);
  assert.equal(prodCard.statusLabel, "30 ngày");

  const unmappedLocForecast = {
    ...readyProductH30,
    status: "INSUFFICIENT_DATA",
    scope_type: "location",
    location_id: "loc_branch_01",
    location_name: "Cửa hàng An Bình",
    policy_mode: "abstain_unmapped",
    predictions: [],
  };
  const unmappedCard = getScopedForecastErrorCardInfo(unmappedLocForecast, locationFilters);
  assert.equal(unmappedCard.isAvailable, false);
  assert.equal(unmappedCard.valueText, "Chưa ánh xạ");

  const ordersOverlay = buildMetricTrendSeries({
    series: [
      {
        bucket_start: "2026-11-23",
        bucket_end: "2026-11-23",
        values: { gross_revenue: 310_000, distinct_orders: 55, units_sold: 140 },
      },
    ],
    comparisonSeries: [],
    forecast: null,
    scopedForecast: {
      ...readyProductH30,
      scope_type: "overall",
      target_metric: "order_count",
      unit_code: "ORDERS",
      predictions: [
        {
          step: 1,
          date: "2026-11-24",
          predicted_value: 62,
          lower_bound: 50,
          upper_bound: 74,
          confidence_level: 0.8,
        },
      ],
    },
    metric: "orders",
    grain: "day",
    canOverlayForecast: true,
  });
  assert.equal(ordersOverlay.length, 2);
  assert.equal(ordersOverlay[1].forecastValue, 62);
  assert.deepEqual(ordersOverlay[1].intervalRange, [50, 74]);

  // MODEL-48: Dashboard monitoring deep-link & post-cutoff realized error card
  assert.equal(
    buildForecastingHrefFromDashboardFilters(productFilters, 30, "monitoring"),
    "/forecasting?view=monitoring&scope_type=product&product_id=DA22-P-0052&horizon=30",
  );
  const liveMonitoredCard = getScopedForecastErrorCardInfo(
    readyProductH30,
    productFilters,
    {
      health_status: "MODEL_DEGRADATION",
      sufficient_live_window: true,
      matched_post_cutoff_days: 7,
      live_wape: 0.246,
    },
  );
  assert.equal(liveMonitoredCard.isAvailable, true);
  assert.equal(liveMonitoredCard.valueText, "24,60%");
  assert.match(liveMonitoredCard.subtitle, /7N sau ngày chốt/);
  assert.equal(liveMonitoredCard.badgeText, "Cần rà soát sai số");
  assert.equal(liveMonitoredCard.badgeTone, "negative");
});

test("LLMOPS-60 getAiStatusHeaderBadge distinguishes config-only readiness from observed 24h status", () => {
  const baseStatus = {
    provider: "google_gemini",
    configured: true,
    sdk_installed: true,
    model_configured: true,
    generation_enabled: true,
    can_generate: true,
    status: "READY_WITH_API_KEY",
    capabilities_enabled_in_phase: "GROUNDED_ANALYTICS_INSIGHTS",
    message: "OK",
  };

  const unobserved = getAiStatusHeaderBadge(baseStatus, {
    config_status: "READY_WITH_API_KEY",
    can_generate: true,
    live_observation_status: "UNOBSERVED_CONFIG_ONLY",
    live_observation_label_vi: "Chưa phát sinh lượt gọi",
    last_live_success_at: null,
    last_live_error_at: null,
    active_conversational_prompt_version: "v1",
    active_insight_prompt_version: "v1",
    cache_enabled: true,
    cache_ttl_seconds: 900,
    user_requests_today: 0,
    user_daily_limit: 50,
    user_quota_remaining_today: 50,
    window_24h_requests: 0,
    window_24h_cache_hits: 0,
    window_24h_known_tokens: null,
    window_24h_unknown_usage_count: 0,
    can_manage_llmops: true,
    latest_eval_run_id: null,
    latest_eval_passed_cases: null,
    latest_eval_total_cases: null,
    latest_eval_human_review_status: null,
  });
  assert.equal(unobserved.label, "Trợ lý AI: Đã bật (0 lượt 24h)");
  assert.equal(unobserved.variant, "neutral");

  const observedOk = getAiStatusHeaderBadge(baseStatus, {
    ...unobserved,
    config_status: "READY_WITH_API_KEY",
    can_generate: true,
    live_observation_status: "RECENTLY_OBSERVED_OK",
    live_observation_label_vi: "Ổn định",
    user_quota_remaining_today: 49,
  });
  assert.equal(observedOk.label, "Trợ lý AI: Ổn định 24h");
  assert.equal(observedOk.variant, "success");

  const recentErr = getAiStatusHeaderBadge(baseStatus, {
    ...unobserved,
    config_status: "READY_WITH_API_KEY",
    can_generate: true,
    live_observation_status: "RECENT_PROVIDER_ERROR",
    live_observation_label_vi: "Gián đoạn",
  });
  assert.equal(recentErr.label, "Trợ lý AI: Gián đoạn gần đây");
  assert.equal(recentErr.variant, "warning");
});

test("selectTopPriorityRecommendations appends inbound in-transit badge text when > 0", () => {
  const picked = selectTopPriorityRecommendations(
    {
      rules: [],
      product_alerts: [
        {
          target_key: "alert_sp1",
          product_id: "SP-1",
          product_name: "Cà phê Rang",
          alert_type: "HIGH_DEMAND_LOW_STOCK",
          severity: "CRITICAL",
          summary: "Tồn khả dụng thấp tại quầy",
          in_transit_inbound_quantity: 8,
        },
      ],
    },
    3,
  );
  assert.equal(picked.length, 1);
  assert.match(picked[0].subtitle, /Đang chuyển đến:\s*8/);
});

test("buildReconciledCategorySlices reconciles 8 categories into 5 primary + Khác summing to 100%", () => {
  const cats = [
    { category: "Gạo", revenue: 189, orders_count: 10, units_sold: 20, share_percent: 18.9 },
    { category: "Chăm sóc cá nhân", revenue: 164, orders_count: 9, units_sold: 18, share_percent: 16.4 },
    { category: "Vệ sinh", revenue: 159, orders_count: 8, units_sold: 16, share_percent: 15.9 },
    { category: "Bánh kẹo", revenue: 117, orders_count: 7, units_sold: 14, share_percent: 11.7 },
    { category: "Đồ hộp", revenue: 101, orders_count: 6, units_sold: 12, share_percent: 10.1 },
    { category: "Sữa", revenue: 101, orders_count: 5, units_sold: 10, share_percent: 10.1 },
    { category: "Đồ uống", revenue: 95, orders_count: 4, units_sold: 8, share_percent: 9.5 },
    { category: "Gia vị", revenue: 74, orders_count: 3, units_sold: 6, share_percent: 7.4 },
  ];
  const total = 1000;
  const slices = buildReconciledCategorySlices(cats, total, 5);
  assert.equal(slices.length, 6);
  assert.equal(slices[5].isOtherGroup, true);
  assert.equal(slices[5].category, "Khác (3 danh mục)");
  assert.equal(slices[5].revenue, 270);
  assert.equal(slices[5].groupedItems.length, 3);
  const revSum = slices.reduce((s, x) => s + x.revenue, 0);
  const pctSum = Math.round(slices.reduce((s, x) => s + x.share_percent, 0) * 10) / 10;
  assert.equal(revSum, total);
  assert.equal(pctSum, 100);

  // <= 6 categories remain individual without Khác
  const small = buildReconciledCategorySlices(cats.slice(0, 4), 629, 5);
  assert.equal(small.length, 4);
  assert.equal(small.every((s) => !s.isOtherGroup), true);

  // Filters non-positive revenue safely
  assert.deepEqual(
    buildReconciledCategorySlices(
      [{ category: "Zero", revenue: 0, orders_count: 0, units_sold: 0, share_percent: 0 }],
      0,
    ),
    [],
  );
});

test("countInclusiveCalendarDays and computePresetDateRange avoid timezone drift", () => {
  assert.equal(countInclusiveCalendarDays("2024-11-24", "2026-11-23"), 730);
  assert.equal(countInclusiveCalendarDays("2026-11-23", "2026-11-23"), 1);
  assert.equal(countInclusiveCalendarDays("2026-11-24", "2026-11-23"), null);

  assert.deepEqual(computePresetDateRange("2026-11-23", 7, "2024-11-24"), {
    startDate: "2026-11-17",
    endDate: "2026-11-23",
  });
  assert.deepEqual(computePresetDateRange("2026-11-23", 90, "2026-11-01"), {
    startDate: "2026-11-01",
    endDate: "2026-11-23",
  });
});

test("stripRawSnapshotIdsVi and countSecondaryDashboardFilters keep UI clean and accurate", () => {
  assert.equal(
    stripRawSnapshotIdsVi("Phiên dữ liệu snap_20261124T045917Z_74b926a6 đã kiểm tra"),
    "phiên hiện hành đã kiểm tra",
  );
  assert.equal(
    stripRawSnapshotIdsVi("Đối chiếu từ dck_abc123_999 hợp lệ"),
    "Đối chiếu từ phiên hiện hành hợp lệ",
  );
  assert.equal(stripRawSnapshotIdsVi(null), "");

  assert.equal(countSecondaryDashboardFilters(DEFAULT_DASHBOARD_FILTERS), 0);
  assert.equal(
    countSecondaryDashboardFilters({
      ...DEFAULT_DASHBOARD_FILTERS,
      category: "Đồ uống",
      channel: "Cửa hàng",
      grain: "week",
    }),
    3,
  );
});

test("selectTopPriorityRecommendations enforces inventory permission and scoped suppression", () => {
  const sampleOverview = {
    rules: [
      {
        rule_id: "r_low",
        status: "TRIGGERED",
        severity: "INFO",
        title: "Theo dõi doanh thu tuần",
        summary: "Biến động nhẹ theo mùa",
      },
    ],
    product_alerts: [
      {
        target_key: "alert_sp1",
        product_id: "SP-1",
        product_name: "Sữa tươi tiệt trùng",
        alert_type: "HIGH_DEMAND_LOW_STOCK",
        severity: "CRITICAL",
        summary: "Tồn kho thấp toàn chuỗi",
        in_transit_inbound_quantity: 0,
      },
    ],
  };

  // Full access: critical inventory alert comes first
  const fullList = selectTopPriorityRecommendations(sampleOverview, 3);
  assert.equal(fullList.length, 2);
  assert.equal(fullList[0].priorityLabel, "Ưu tiên cao");
  assert.match(fullList[0].title, /Sữa tươi tiệt trùng/);

  // Viewer without inventory access: excludes product inventory alerts
  const noInvList = selectTopPriorityRecommendations(sampleOverview, 3, {
    includeInventoryAlerts: false,
  });
  assert.equal(noInvList.length, 1);
  assert.equal(noInvList[0].id, "rule-r_low");

  // Scoped or errored context: suppresses global un-scoped recommendations completely
  const suppressedList = selectTopPriorityRecommendations(sampleOverview, 3, {
    suppressAll: true,
  });
  assert.equal(suppressedList.length, 0);
});

test("resolveDashboardFetchPlan schedules 3-tier waterfall and blocks all 403s for SCOPED viewer", () => {
  const adminPerms = {
    canViewAnalytics: true,
    canViewOrg: true,
    canViewForecast: true,
    canViewDecisions: true,
    canViewAnomalies: true,
    canViewAlerts: true,
    canViewDataQuality: true,
    canViewInventory: true,
  };
  const allVisible = new Set(
    buildDefaultPermittedWidgets(adminPerms).map((w) => w.widget_id),
  );

  // 1) Tier 1 mount (tier1Settled = false): ONLY core sales runs, zero Tier 2 or Deep Tab calls
  const tier1Plan = resolveDashboardFetchPlan({
    tier1Settled: false,
    activeDeepTab: null,
    useStructuredExecutiveView: true,
    visibleWidgetIds: allVisible,
    locationAccessMode: "ALL_LOCATIONS",
    scopedLocationsLoaded: true,
    permittedLocationsCount: 3,
    hasVerifiedSalesChannel: true,
    selectedLocationId: "",
    permissions: adminPerms,
  });
  assert.equal(tier1Plan.canFetchCoreSales, true);
  assert.equal(tier1Plan.shouldFetchTier2Forecast, false);
  assert.equal(tier1Plan.shouldFetchTier2GlobalRecommendations, false);
  assert.equal(tier1Plan.shouldFetchGoalsTab, false);
  assert.equal(tier1Plan.shouldFetchInventoryTab, false);
  assert.equal(tier1Plan.shouldFetchQualityCardFull, false);

  // 2) Tier 2 settled with Deep Tabs closed (activeDeepTab = null): Tier 2 runs, Deep Tabs stay lazy
  const tier2Plan = resolveDashboardFetchPlan({
    tier1Settled: true,
    activeDeepTab: null,
    useStructuredExecutiveView: true,
    visibleWidgetIds: allVisible,
    locationAccessMode: "ALL_LOCATIONS",
    scopedLocationsLoaded: true,
    permittedLocationsCount: 3,
    hasVerifiedSalesChannel: true,
    selectedLocationId: "",
    permissions: adminPerms,
  });
  assert.equal(tier2Plan.shouldFetchTier2Forecast, true);
  assert.equal(tier2Plan.shouldFetchTier2GlobalRecommendations, true);
  assert.equal(tier2Plan.shouldFetchTier2Anomalies, true);
  assert.equal(tier2Plan.shouldFetchTier2QualityStrip, true);
  assert.equal(tier2Plan.shouldFetchGoalsTab, false);
  assert.equal(tier2Plan.shouldFetchBranchCard, false);
  assert.equal(tier2Plan.shouldFetchInventoryTab, false);
  assert.equal(tier2Plan.shouldFetchQualityCardFull, false);

  // 3) Opening "operations" tab activates ONLY inventory & quality endpoints
  const operationsTabPlan = resolveDashboardFetchPlan({
    tier1Settled: true,
    activeDeepTab: "operations",
    useStructuredExecutiveView: true,
    visibleWidgetIds: allVisible,
    locationAccessMode: "ALL_LOCATIONS",
    scopedLocationsLoaded: true,
    permittedLocationsCount: 3,
    hasVerifiedSalesChannel: true,
    selectedLocationId: "",
    permissions: adminPerms,
  });
  assert.equal(operationsTabPlan.shouldFetchInventoryTab, true);
  assert.equal(operationsTabPlan.shouldFetchQualityCardFull, true);
  assert.equal(operationsTabPlan.shouldFetchGoalsTab, false);
  assert.equal(operationsTabPlan.shouldFetchBranchCard, false);

  // 4) SCOPED unassigned viewer (permittedLocationsCount = 0): zero 403-prone calls
  const viewerPerms = {
    canViewAnalytics: true,
    canViewOrg: true,
    canViewForecast: true,
    canViewDecisions: true,
    canViewAnomalies: true,
    canViewAlerts: true,
    canViewDataQuality: false,
    canViewInventory: false,
  };
  const scopedUnassignedPlan = resolveDashboardFetchPlan({
    tier1Settled: true,
    activeDeepTab: "all",
    useStructuredExecutiveView: true,
    visibleWidgetIds: new Set(
      buildDefaultPermittedWidgets(viewerPerms).map((w) => w.widget_id),
    ),
    locationAccessMode: "SCOPED",
    scopedLocationsLoaded: true,
    permittedLocationsCount: 0,
    hasVerifiedSalesChannel: false,
    selectedLocationId: "",
    permissions: viewerPerms,
  });
  assert.equal(scopedUnassignedPlan.isScopedUnassigned, true);
  assert.equal(scopedUnassignedPlan.canFetchCoreSales, false);
  assert.equal(scopedUnassignedPlan.shouldFetchTier2Forecast, false);
  assert.equal(scopedUnassignedPlan.shouldFetchTier2GlobalRecommendations, false);
  assert.equal(scopedUnassignedPlan.shouldFetchTier2DecisionOverview, false);
  assert.equal(scopedUnassignedPlan.shouldFetchTier2Replenishment, false);
  assert.equal(scopedUnassignedPlan.shouldFetchTier2Anomalies, false);
  assert.equal(scopedUnassignedPlan.shouldFetchTier2Tasks, false);
  assert.equal(scopedUnassignedPlan.shouldFetchGoalsTab, false);
  assert.equal(scopedUnassignedPlan.shouldFetchBranchCard, false);

  // 5) SCOPED viewer WITH assigned & verified branch: fetches branch-scoped data, blocks global recommendations
  const scopedAssignedPlan = resolveDashboardFetchPlan({
    tier1Settled: true,
    activeDeepTab: "goals",
    useStructuredExecutiveView: true,
    visibleWidgetIds: new Set(
      buildDefaultPermittedWidgets(viewerPerms).map((w) => w.widget_id),
    ),
    locationAccessMode: "SCOPED",
    scopedLocationsLoaded: true,
    permittedLocationsCount: 1,
    hasVerifiedSalesChannel: true,
    selectedLocationId: "loc_01",
    permissions: viewerPerms,
  });
  assert.equal(scopedAssignedPlan.isScopedUnassigned, false);
  assert.equal(scopedAssignedPlan.canFetchCoreSales, true);
  assert.equal(scopedAssignedPlan.shouldFetchTier2Forecast, true);
  assert.equal(scopedAssignedPlan.shouldFetchTier2GlobalRecommendations, false);
  assert.equal(scopedAssignedPlan.shouldFetchTier2Anomalies, true);
  assert.equal(scopedAssignedPlan.shouldFetchGoalsTab, true);
  assert.equal(scopedAssignedPlan.shouldFetchBranchCard, true);
});

test("formatForecastDateRangeVi, formatReportSnapshotLabelVi, and trailing-30d forecast alignment behave cleanly", () => {
  assert.equal(
    formatForecastDateRangeVi("2026-11-24", "2026-11-30"),
    "24–30/11/2026",
  );
  assert.equal(
    formatForecastDateRangeVi("2026-11-24", "2026-12-07"),
    "24/11–07/12/2026",
  );
  assert.equal(
    formatForecastDateRangeVi("2026-12-28", "2027-01-03"),
    "28/12/2026–03/01/2027",
  );
  assert.equal(formatForecastDateRangeVi(null, null), "");

  assert.equal(
    formatReportSnapshotLabelVi("Phiên bản dữ liệu snap_ace19adddebb442dca41"),
    "Phiên bản dữ liệu hiện hành",
  );
  assert.equal(
    formatReportSnapshotLabelVi("Dữ liệu đã chốt"),
    "Dữ liệu đã chốt",
  );
  assert.equal(
    formatReportSnapshotLabelVi(null),
    "Phiên bản dữ liệu hiện hành",
  );

  // Trailing 30-day window ending at latest available date allows forecast overlay
  const trailing30d = {
    ...DEFAULT_DASHBOARD_FILTERS,
    startDate: "2026-10-25",
    endDate: "2026-11-23",
  };
  assert.equal(
    resolveDashboardScopedForecastTarget(trailing30d, "2026-11-23").supported,
    true,
  );
  // Older historical slice NOT ending at latest available date still blocks overlay
  const oldSlice = {
    ...DEFAULT_DASHBOARD_FILTERS,
    startDate: "2025-01-01",
    endDate: "2025-01-30",
  };
  assert.equal(
    resolveDashboardScopedForecastTarget(oldSlice, "2026-11-23").supported,
    false,
  );
  // Without availableMaxDate argument, legacy behavior remains conservative
  assert.equal(
    resolveDashboardScopedForecastTarget(trailing30d).supported,
    false,
  );
});

test("calendar month ranges, out-of-range detection, draft equality, validation, and category->product reconciliation", () => {
  // Real calendar month range never mislabels stale historical data as 'this month'
  const thisMonth = computeCalendarMonthRange("this_month", "2026-12-15");
  assert.deepEqual(thisMonth, {
    startDate: "2026-12-01",
    endDate: "2026-12-15",
    monthLabelVi: "Tháng 12/2026",
  });
  const lastMonth = computeCalendarMonthRange("last_month", "2026-12-15");
  assert.deepEqual(lastMonth, {
    startDate: "2026-11-01",
    endDate: "2026-11-30",
    monthLabelVi: "Tháng 11/2026",
  });
  const janLastMonth = computeCalendarMonthRange("last_month", "2026-01-10");
  assert.deepEqual(janLastMonth, {
    startDate: "2025-12-01",
    endDate: "2025-12-31",
    monthLabelVi: "Tháng 12/2025",
  });

  // Detect calendar window outside available dataset dates
  assert.equal(
    isDateRangeOutsideAvailableData("2026-12-01", "2026-12-15", "2024-01-01", "2026-11-23"),
    true,
  );
  assert.equal(
    isDateRangeOutsideAvailableData("2026-11-01", "2026-11-23", "2024-01-01", "2026-11-23"),
    false,
  );

  // Date validation rejects startDate > endDate
  assert.ok(validateDashboardDateRange("2026-11-25", "2026-11-01").length > 0);
  assert.equal(validateDashboardDateRange("2026-11-01", "2026-11-25"), "");

  // Draft vs applied equality
  const a = { ...DEFAULT_DASHBOARD_FILTERS, startDate: "2026-10-25", endDate: "2026-11-23" };
  const b = { ...a };
  assert.equal(areDashboardFiltersEqual(a, b), true);
  assert.equal(areDashboardFiltersEqual(a, { ...b, category: "Đồ uống" }), false);

  // Changing category clears incompatible productId, keeps compatible productId
  const catalog = [
    { id: "P1", category: "Đồ uống" },
    { id: "P2", category: "Thực phẩm" },
  ];
  const withP1 = { ...DEFAULT_DASHBOARD_FILTERS, category: "Đồ uống", productId: "P1" };
  assert.equal(reconcileProductOnCategoryChange(withP1, "Thực phẩm", catalog).productId, "");
  assert.equal(reconcileProductOnCategoryChange(withP1, "Đồ uống", catalog).productId, "P1");
  assert.equal(reconcileProductOnCategoryChange(withP1, "", catalog).productId, "P1");

  // Executive report href carries applied filters cleanly
  const href = buildExecutiveReportHrefFromDashboardFilters({
    ...a,
    category: "Đồ uống",
    channel: "Cửa hàng Q1",
    locationId: "loc_01",
    compareMode: "previous_period",
    grain: "week",
  });
  assert.match(href, /^\/reports\?/);
  assert.match(href, /report_type=executive_overview/);
  assert.match(href, /location_id=loc_01/);
  assert.match(href, /compare_mode=previous_period/);
  assert.match(href, /grain=week/);
});
