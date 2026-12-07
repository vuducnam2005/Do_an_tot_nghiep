import type {
  ScenarioAssumptionsInput,
  ScenarioAssumptionNature,
  ScenarioScopeFilters,
  ScenarioShareMode,
} from "@/types/scenarios";
import type {
  CostProvenanceStatus,
  DistributionFamily,
  FeasibilityStatus,
  MonteCarloAssumptionsInput,
  OptimizationAssumptionsInput,
  RiskAversionProfile,
  SimulationObjectiveMetric,
  SimulationStudyKind,
} from "@/types/simulation";

export type ScenarioWorkspaceTab =
  | "builder"
  | "monte_carlo"
  | "optimization"
  | "risk_compare"
  | "saved"
  | "compare";

export const DEFAULT_SCENARIO_ASSUMPTIONS: ScenarioAssumptionsInput = {
  price_change_pct: 5,
  volume_mode: "INDEPENDENT_ASSUMPTION",
  volume_change_pct: 0,
  declared_price_to_volume_ratio: -0.5,
  exogenous_volume_shift_pct: 0,
  optimistic_volume_upside_pct: 10,
  optimistic_price_delta_pct: 0,
  pessimistic_volume_downside_pct: 10,
  pessimistic_price_delta_pct: 0,
};

export const DEFAULT_MONTE_CARLO_ASSUMPTIONS: MonteCarloAssumptionsInput = {
  random_seed: 42,
  num_trials: 2000,
  horizon_days: 14,
  objective_metric: "REVENUE_VND",
  distribution_family: "NORMAL_TRUNCATED",
  base_price_change_pct: 2,
  base_volume_change_pct: 0,
  demand_volatility_pct: 15,
  price_volatility_pct: 4,
  cost_volatility_pct: 6,
  lead_time_max_delay_days: 3,
  corr_price_demand: -0.35,
  corr_cost_price: 0.25,
  corr_demand_lead_time: 0.15,
  target_threshold_value: null,
  declared_unit_cost_vnd: null,
  declared_lead_time_days: null,
  declared_promo_fixed_cost_vnd: 0,
  linked_causal_experiment_id: null,
};

export const DEFAULT_OPTIMIZATION_ASSUMPTIONS: OptimizationAssumptionsInput = {
  random_seed: 42,
  num_trials: 1000,
  horizon_days: 14,
  budget_cap_vnd: 50_000_000,
  max_total_units_capacity: null,
  max_units_per_location: null,
  allow_internal_transfer: true,
  transfer_unit_cost_vnd: 1500,
  holding_cost_pct_of_unit_cost: 2,
  stockout_penalty_pct_of_margin: 30,
  mandatory_min_fill_rate_pct: null,
  weight_expected_profit: 0.55,
  weight_service_fill: 0.3,
  weight_downside_risk: 0.15,
  risk_aversion_profile: "BALANCED",
  demand_volatility_pct: 15,
  lead_time_max_delay_days: 2,
  declared_overrides: [],
};

export interface ScenarioDeepLinkParams {
  from?: string;
  contextLabel?: string;
  startDate?: string;
  endDate?: string;
  category?: string;
  productId?: string;
  channel?: string;
  locationId?: string;
  scenarioId?: string;
  studyId?: string;
  tab?: ScenarioWorkspaceTab;
}

export function buildScenariosHref(params: ScenarioDeepLinkParams = {}): string {
  const sp = new URLSearchParams();
  if (params.tab) sp.set("tab", params.tab);
  if (params.scenarioId) sp.set("scenario_id", params.scenarioId);
  if (params.studyId) sp.set("study_id", params.studyId);
  if (params.from) sp.set("from", params.from);
  if (params.contextLabel) sp.set("context_label", params.contextLabel);
  if (params.startDate) sp.set("start_date", params.startDate);
  if (params.endDate) sp.set("end_date", params.endDate);
  if (params.category) sp.set("category", params.category);
  if (params.productId) sp.set("product_id", params.productId);
  if (params.channel) sp.set("channel", params.channel);
  if (params.locationId) sp.set("location_id", params.locationId);
  const qs = sp.toString();
  return qs ? `/scenarios?${qs}` : "/scenarios";
}

export function parseScenarioInitialContextFromSearchParams(
  sp: Pick<URLSearchParams, "get">,
): {
  tab: ScenarioWorkspaceTab;
  scenarioId: string | null;
  studyId: string | null;
  originSurface: string | null;
  originContextLabel: string | null;
  filters: ScenarioScopeFilters;
} {
  const rawTab = sp.get("tab");
  const studyId = sp.get("study_id") || null;
  const tab: ScenarioWorkspaceTab =
    rawTab === "monte_carlo" ||
    rawTab === "optimization" ||
    rawTab === "risk_compare" ||
    rawTab === "saved" ||
    rawTab === "compare"
      ? rawTab
      : studyId
        ? "monte_carlo"
        : "builder";

  const filters: ScenarioScopeFilters = {
    start_date: sp.get("start_date") || null,
    end_date: sp.get("end_date") || null,
    category: sp.get("category") || null,
    product_id: sp.get("product_id") || null,
    channel: sp.get("channel") || null,
    location_id: sp.get("location_id") || null,
    pinned_snapshot_id: null,
  };

  return {
    tab,
    scenarioId: sp.get("scenario_id") || null,
    studyId,
    originSurface: sp.get("from") || null,
    originContextLabel: sp.get("context_label") || null,
    filters,
  };
}

export function computeEffectiveVolumePreview(
  assumptions: ScenarioAssumptionsInput,
): number {
  if (assumptions.volume_mode === "USER_DECLARED_RATIO") {
    const price = Number(assumptions.price_change_pct) || 0;
    const ratio = Number(assumptions.declared_price_to_volume_ratio) || 0;
    const exo = Number(assumptions.exogenous_volume_shift_pct) || 0;
    return Math.round((price * ratio + exo) * 100) / 100;
  }
  return Math.round((Number(assumptions.volume_change_pct) || 0) * 100) / 100;
}

export function formatSignedPercentVi(
  value: number | null | undefined,
  digits = 2,
): string {
  if (value === null || value === undefined || !Number.isFinite(value)) {
    return "Chưa xác định";
  }
  const absFormatted = Math.abs(value).toLocaleString("vi-VN", {
    minimumFractionDigits: digits,
    maximumFractionDigits: digits,
  });
  if (value > 0) return `+${absFormatted}%`;
  if (value < 0) return `-${absFormatted}%`;
  return `0${digits > 0 ? `,${"0".repeat(digits)}` : ""}%`;
}

export function getAssumptionNatureLabel(
  nature: ScenarioAssumptionNature,
): string {
  if (nature === "USER_DECLARED_SENSITIVITY_RATIO") {
    return "Giả định tỷ số do người dùng tự khai báo";
  }
  return "Giả định đơn giá & sản lượng độc lập";
}

export function getShareModeLabelVi(mode: ScenarioShareMode): string {
  if (mode === "ROLES") return "Chia sẻ theo vai trò";
  if (mode === "USERS") return "Chia sẻ cho thành viên";
  return "Chỉ mình tôi";
}

export function buildDashboardWithScenarioHref(scenarioId: string): string {
  return `/dashboard?scenario_id=${encodeURIComponent(scenarioId)}`;
}

export function getDistributionFamilyLabelVi(
  family: DistributionFamily,
): string {
  switch (family) {
    case "LOGNORMAL":
      return "Phân phối lệch phải (không âm)";
    case "TRIANGULAR":
      return "Phân phối tam giác (cận dưới – trọng tâm – cận trên)";
    case "EMPIRICAL_BOOTSTRAP":
      return "Lấy mẫu thực nghiệm từ chuỗi ngày lịch sử";
    default:
      return "Phân phối chuẩn cắt ngưỡng không âm";
  }
}

export function getSimulationObjectiveLabelVi(
  metric: SimulationObjectiveMetric,
): string {
  switch (metric) {
    case "GROSS_PROFIT_VND":
      return "Lợi nhuận gộp vận hành";
    case "NET_CASH_BENEFIT_VND":
      return "Lợi ích dòng tiền ròng";
    case "FILL_RATE_PCT":
      return "Tỷ lệ đáp ứng nhu cầu (%)";
    default:
      return "Doanh thu thuần";
  }
}

export function getRiskAversionLabelVi(profile: RiskAversionProfile): string {
  switch (profile) {
    case "RISK_NEUTRAL":
      return "Ưu tiên kỳ vọng trung bình (λ = 0,0)";
    case "CONSERVATIVE":
      return "Thận trọng bảo vệ đuôi rủi ro (λ = 1,0)";
    default:
      return "Cân bằng kỳ vọng & rủi ro đuôi (λ = 0,5)";
  }
}

export function getFeasibilityMetaVi(status: FeasibilityStatus): {
  label: string;
  variant: "success" | "warning" | "danger";
} {
  switch (status) {
    case "FEASIBLE":
      return { label: "Thỏa mãn mọi ràng buộc", variant: "success" };
    case "EMPTY_ELIGIBLE_CANDIDATES":
      return { label: "Chưa đủ dữ liệu giá vốn / giao hàng", variant: "warning" };
    default:
      return { label: "Tập khả thi rỗng (mâu thuẫn ràng buộc)", variant: "danger" };
  }
}

export function getCostProvenanceMetaVi(status: CostProvenanceStatus): {
  label: string;
  variant: "success" | "warning" | "neutral";
} {
  switch (status) {
    case "VERIFIED_SYSTEM_COST":
      return { label: "Giá vốn xác thực từ sổ nhập / mua hàng", variant: "success" };
    case "USER_DECLARED_ASSUMPTION":
      return { label: "Giả định giá vốn do người dùng khai báo", variant: "warning" };
    case "MIXED_DECLARED_ASSUMPTION":
      return { label: "Kết hợp giá vốn xác thực & giả định khai báo", variant: "warning" };
    case "NOT_REQUIRED_REVENUE_ONLY":
      return { label: "Chỉ xét doanh thu (không dùng giá vốn)", variant: "neutral" };
    default:
      return { label: "Chưa có giá vốn xác thực", variant: "warning" };
  }
}

export function getStudyKindLabelVi(kind: SimulationStudyKind): string {
  return kind === "STOCK_BUDGET_OPTIMIZATION"
    ? "Tối ưu ngân sách & tồn kho"
    : "Mô phỏng rủi ro Monte Carlo";
}

export function getSimulationAuditEventLabelVi(eventType: string): string {
  switch (eventType) {
    case "STUDY_CREATED":
      return "Khởi tạo phương án";
    case "VERSION_ADDED":
      return "Lưu phiên bản mới";
    case "SHARE_UPDATED":
      return "Cập nhật chia sẻ";
    case "DECISION_PROPOSAL_LINKED":
      return "Chuyển đề xuất phê duyệt";
    case "STUDY_ARCHIVED":
      return "Lưu trữ phương án";
    default:
      return "Cập nhật hồ sơ";
  }
}

function formatSnapshotDateShortVi(isoRaw: string | null | undefined): string | null {
  if (!isoRaw) return null;
  const parsed = new Date(isoRaw);
  if (Number.isNaN(parsed.getTime())) {
    const m = isoRaw.match(/^(\d{4})-(\d{2})-(\d{2})/);
    return m ? `${m[3]}/${m[2]}/${m[1]}` : null;
  }
  const dd = String(parsed.getDate()).padStart(2, "0");
  const mm = String(parsed.getMonth() + 1).padStart(2, "0");
  const yyyy = parsed.getFullYear();
  return `${dd}/${mm}/${yyyy}`;
}

export function formatScenarioSnapshotOptionVi(
  sn: {
    snapshot_id: string;
    published_at?: string | null;
    is_active?: string | boolean;
  },
  index?: number,
): string {
  const isActive = sn.is_active === "true" || sn.is_active === true;
  const dateLabel = formatSnapshotDateShortVi(sn.published_at);
  if (isActive) {
    return dateLabel
      ? `Phiên dữ liệu hiện hành (${dateLabel})`
      : "Phiên dữ liệu hiện hành";
  }
  if (dateLabel) {
    return index !== undefined
      ? `Phiên chụp ${dateLabel} (bản #${index + 1})`
      : `Phiên chụp ${dateLabel}`;
  }
  return index !== undefined
    ? `Phiên dữ liệu lịch sử #${index + 1}`
    : "Phiên dữ liệu lịch sử";
}

export function formatScenarioSnapshotBadgeVi(
  snapshotId: string | null | undefined,
  options?: {
    activeSnapshotId?: string | null;
    availableSnapshots?: ReadonlyArray<{
      snapshot_id: string;
      published_at?: string | null;
      is_active?: string | boolean;
    }>;
  },
): string {
  if (!snapshotId || !snapshotId.trim()) {
    return "Phiên dữ liệu hiện hành";
  }
  if (options?.activeSnapshotId && snapshotId === options.activeSnapshotId) {
    return "Phiên dữ liệu hiện hành";
  }
  const matched = options?.availableSnapshots?.find(
    (s) => s.snapshot_id === snapshotId,
  );
  if (matched) {
    if (matched.is_active === "true" || matched.is_active === true) {
      return "Phiên dữ liệu hiện hành";
    }
    const dateLabel = formatSnapshotDateShortVi(matched.published_at);
    if (dateLabel) {
      return `Phiên chụp ${dateLabel}`;
    }
  }
  return "Phiên dữ liệu đã chốt";
}

export function normalizeObjectiveWeightsPct(
  wProfit: number | string,
  wFill: number | string,
  wRisk: number | string,
): { profitPct: number; fillPct: number; riskPct: number } {
  const p = Math.max(0, Number(wProfit) || 0);
  const f = Math.max(0, Number(wFill) || 0);
  const r = Math.max(0, Number(wRisk) || 0);
  const sum = p + f + r;
  if (sum <= 0) {
    return { profitPct: 55, fillPct: 30, riskPct: 15 };
  }
  const profitPct = Math.round((p / sum) * 100);
  const fillPct = Math.round((f / sum) * 100);
  const riskPct = Math.max(0, 100 - profitPct - fillPct);
  return { profitPct, fillPct, riskPct };
}
