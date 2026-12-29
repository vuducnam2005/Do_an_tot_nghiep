import type {
  PolicyActionLine,
  PolicyCard,
  PolicyDecisionPayload,
  PolicyGroup,
  PolicyHorizon,
  PolicyKind,
  PolicyLane,
  PolicyServiceLevel,
} from "@/types/policy-board";

export type LaneTone = "red" | "orange" | "blue" | "amber" | "violet" | "teal";

/** The four piles of decisions, in the order the owner should read them. */
export const LANES: readonly {
  value: PolicyLane;
  label: string;
  hint: string;
  tone: LaneTone;
}[] = [
  {
    value: "RESTOCK",
    label: "Cần nhập / Bổ sung gấp",
    hint: "Sắp hết hàng, nhu cầu tăng cao",
    tone: "red",
  },
  {
    value: "TRANSFER",
    label: "Điều chuyển từ Kho tổng",
    hint: "Cân đối tồn kho, tiết kiệm vốn",
    tone: "blue",
  },
  {
    value: "CLEAR_STOCK",
    label: "Xả tồn & Hạn dùng",
    hint: "Giải phóng vốn đọng, lô cận hạn",
    tone: "amber",
  },
  {
    value: "REVIEW_PRICE",
    label: "Rà soát giá & Biên lãi",
    hint: "Chặn bán lỗ, giữ lợi nhuận",
    tone: "violet",
  },
];

export function parseLane(raw: string | null | undefined): PolicyLane | null {
  return LANES.find((lane) => lane.value === raw)?.value ?? null;
}

/** Colour of one card: transfer-first (central or peer) is blue, hybrid is violet, urgent buying red, ordinary buying orange. */
export function laneTone(
  card: Pick<PolicyCard, "kind" | "lane" | "severity" | "fulfillment_plan">,
): LaneTone {
  if (card.kind === "RAISE_MIN_STOCK") return "teal";
  if (card.kind === "RESTOCK" && card.fulfillment_plan) {
    if (
      card.fulfillment_plan.mode === "TRANSFER_FROM_CENTRAL" ||
      card.fulfillment_plan.mode === "TRANSFER_FROM_PEER_STORE"
    ) {
      return "blue";
    }
    if (card.fulfillment_plan.mode === "HYBRID_TRANSFER_AND_BUY") return "violet";
  }
  if (card.lane === "RESTOCK") return card.severity === "CRITICAL" ? "red" : "orange";
  return LANES.find((lane) => lane.value === card.lane)?.tone ?? "teal";
}

/** The kind of work, shown first on a card. */
export function describeWork(
  card: Pick<PolicyCard, "kind" | "lane" | "fulfillment_plan">,
): string {
  if (card.kind === "RAISE_MIN_STOCK") return "Nâng mức tồn an toàn";
  if (card.kind === "RESTOCK" && card.fulfillment_plan) {
    if (card.fulfillment_plan.mode === "TRANSFER_FROM_CENTRAL") return "Điều chuyển từ Kho tổng";
    if (card.fulfillment_plan.mode === "TRANSFER_FROM_PEER_STORE") return "Luân chuyển từ cơ sở dư";
    if (card.fulfillment_plan.mode === "HYBRID_TRANSFER_AND_BUY") return "Điều chuyển + Nhập thêm";
    return "Nhập hàng mới";
  }
  return {
    RESTOCK: "Nhập hàng",
    TRANSFER: "Điều chuyển",
    CLEAR_STOCK: "Xả tồn",
    REVIEW_PRICE: "Rà soát giá",
  }[card.lane];
}

export function getDailyBasisLabel(basis: PolicyCard["daily_basis"]): string {
  if (basis === "FORECAST") return "Dự báo nhu cầu ML";
  if (basis === "RECENT_SALES") return "Nhịp bán thực tế";
  if (basis === "BENCHMARK") return "Sức bán ước tính";
  return "Sức bán";
}

export function buildTransferPrefillHref(
  card: PolicyCard,
  options?: { overrideQty?: number; usePeerSource?: boolean },
): string {
  const plan = card.fulfillment_plan;
  const transferAction = card.actions.find((a) => a.action === "TRANSFER");
  const isPeer =
    options?.usePeerSource ||
    plan?.mode === "TRANSFER_FROM_PEER_STORE" ||
    ((plan?.central_transfer_qty ?? 0) === 0 && (plan?.peer_transfer_qty ?? 0) > 0);
  const rawQty =
    options?.overrideQty ??
    (isPeer ? plan?.peer_transfer_qty : plan?.central_transfer_qty || plan?.transfer_qty) ??
    plan?.transfer_qty ??
    transferAction?.base_qty ??
    Math.max(1, Math.ceil((card.minimum_stock_units || 10) - (card.sellable_units || 0)));
  const qty = Math.max(1, Math.trunc(rawQty));
  const sp = new URLSearchParams({
    tab: "transfers",
    fromDecision: "1",
    productId: card.product_id,
    qty: String(qty),
  });
  const sourceId = isPeer
    ? (plan?.peer_location_id ?? plan?.transfer_source_id ?? transferAction?.source_location_id ?? null)
    : (plan?.transfer_source_id ??
      plan?.central_location_id ??
      card.central_location_id ??
      transferAction?.source_location_id ??
      null);
  if (sourceId) sp.set("sourceId", sourceId);
  if (card.location_id) sp.set("destinationId", card.location_id);
  const sourceAvail = isPeer
    ? (plan?.peer_surplus_before ?? null)
    : (plan?.central_available_before ?? card.central_units);
  if (sourceAvail !== null && sourceAvail !== undefined) {
    sp.set("centralQty", String(Math.max(0, Math.trunc(sourceAvail))));
  }
  sp.set("branchQty", String(Math.max(0, Math.trunc(card.sellable_units || 0))));
  if (card.daily_units !== null && card.daily_units > 0) {
    sp.set("dailyRate", String(card.daily_units));
  }
  return `/inventory?${sp.toString()}`;
}

export function buildQuickReceiptPrefillHref(
  card: PolicyCard,
  options?: { forceBuyFullShortage?: boolean; overrideQty?: number },
): string {
  const plan = card.fulfillment_plan;
  const buyAction = card.actions.find(
    (a) => a.action === "BUY" || a.action === "REFERENCE_SHORTFALL" || a.action === "TRANSFER",
  );
  const rawQty =
    options?.overrideQty ??
    (options?.forceBuyFullShortage
      ? (plan?.required_units || plan?.transfer_qty || buyAction?.base_qty || 10)
      : (plan?.buy_qty && plan.buy_qty > 0
          ? plan.buy_qty
          : buyAction?.base_qty ??
            Math.max(10, Math.ceil((card.minimum_stock_units || 10) - (card.sellable_units || 0)))));
  const qty = Math.max(1, Math.trunc(rawQty));
  const sp = new URLSearchParams({
    quickReceipt: "1",
    fromDecision: "1",
    productId: card.product_id,
    qty: String(qty),
  });
  if (card.location_id) sp.set("locationId", card.location_id);
  if (plan?.supplier_id) sp.set("supplierId", plan.supplier_id);
  if (plan?.unit_cost_vnd !== null && plan?.unit_cost_vnd !== undefined && plan.unit_cost_vnd > 0) {
    sp.set("unitCost", String(Math.round(plan.unit_cost_vnd)));
  }
  const centralQty = plan?.central_available_before ?? card.central_units;
  if (centralQty !== null && centralQty !== undefined) {
    sp.set("centralQty", String(Math.max(0, Math.trunc(centralQty))));
  }
  sp.set("branchQty", String(Math.max(0, Math.trunc(card.sellable_units || 0))));
  if (card.daily_units !== null && card.daily_units > 0) {
    sp.set("dailyRate", String(card.daily_units));
  }
  if (plan?.transfer_qty && plan.transfer_qty > 0) {
    sp.set("transferFirstQty", String(Math.trunc(plan.transfer_qty)));
  }
  const centralId = plan?.central_location_id ?? card.central_location_id;
  if (centralId) sp.set("centralId", centralId);
  return `/purchasing?${sp.toString()}`;
}

/** A jump from almost nothing reads better as "gấp 16 lần" than as "+1550%". */
export function formatGrowth(percent: number): string {
  if (percent >= 300) return `gấp ${Math.round(percent / 100 + 1)} lần`;
  return `+${Math.round(percent)}%`;
}

export type StockLevel = "low" | "tight" | "fine" | "high";

/** How the stock at a store reads against its own sales, for the figure and the bar under it. */
export function readStockLevel(
  card: Pick<
    PolicyCard,
    "sellable_units" | "days_of_cover" | "excess_units" | "minimum_stock_units"
  >,
  imminentDays: number,
): StockLevel {
  const days = card.days_of_cover;
  if (card.sellable_units === 0 || (days !== null && days <= imminentDays)) return "low";
  if (card.excess_units > 0) return "high";
  if ((days !== null && days <= 14) || card.sellable_units < card.minimum_stock_units) {
    return "tight";
  }
  return "fine";
}

/** Share of the bar to fill: 30 days of sales fill it completely. */
export function coverShare(days: number | null): number {
  return days === null ? 100 : Math.round(Math.min(Math.max(days / 30, 0.03), 1) * 100);
}

export const POLICY_GROUP_OPTIONS: readonly { value: PolicyGroup; label: string }[] = [
  { value: "STOCKOUT", label: "Sắp hết hàng" },
  { value: "SURGE", label: "Sức mua tăng cao" },
  { value: "OVERSTOCK_EXPIRY", label: "Tồn cao & Cận hạn" },
  { value: "THIN_MARGIN", label: "Biên lãi mỏng" },
];

export const SERVICE_LEVEL_OPTIONS: readonly {
  value: PolicyServiceLevel;
  label: string;
  hint: string;
}[] = [
  { value: "SL_80", label: "Tiết kiệm 80%", hint: "Ít vốn, chấp nhận đôi lúc hết hàng" },
  { value: "SL_90", label: "Cân bằng 90%", hint: "Dùng cho đa số mặt hàng" },
  { value: "SL_95", label: "Cao điểm 95%", hint: "Dịp lễ, hàng bắt buộc luôn có" },
];

export const HORIZON_OPTIONS: readonly PolicyHorizon[] = [1, 7, 14, 30];

// Links saved before the policy board used these group names.
const LEGACY_GROUPS: Readonly<Record<string, PolicyGroup>> = {
  REPLENISH: "STOCKOUT",
  SLOW_MOVING: "OVERSTOCK_EXPIRY",
  EXPIRING: "OVERSTOCK_EXPIRY",
};

export function parsePolicyGroup(raw: string | null | undefined): PolicyGroup | null {
  if (!raw) return null;
  return (
    POLICY_GROUP_OPTIONS.find((option) => option.value === raw)?.value ??
    LEGACY_GROUPS[raw] ??
    null
  );
}

export function parseHorizon(raw: string | null | undefined): PolicyHorizon {
  return HORIZON_OPTIONS.find((days) => String(days) === raw) ?? 7;
}

export function parsePolicyKind(raw: string | null | undefined): PolicyKind | null {
  return raw === "RESTOCK" ||
    raw === "RAISE_MIN_STOCK" ||
    raw === "CLEAR_STOCK" ||
    raw === "REVIEW_PRICE"
    ? raw
    : null;
}

export function formatQuantity(value: number | null | undefined, unit?: string): string {
  if (value === null || value === undefined || Number.isNaN(value)) return "—";
  const text = new Intl.NumberFormat("vi-VN", { maximumFractionDigits: 1 }).format(value);
  return unit ? `${text} ${unit}` : text;
}

export function formatCover(days: number | null | undefined): string {
  if (days === null || days === undefined) return "—";
  if (days > 180) return "Trên 180 ngày";
  return `${formatQuantity(days)} ngày`;
}

/** Restock cards turn into draft documents; the other kinds become a decision with a task. */
export function isStockMovement(kind: PolicyKind): boolean {
  return kind === "RESTOCK";
}

export function getPrimaryLabel(canApprove: boolean): string {
  return canApprove ? "Áp dụng chính sách" : "Gửi đề xuất lên quản trị viên";
}

export function findAction(
  card: Pick<PolicyCard, "actions">,
  code: PolicyActionLine["action"],
): PolicyActionLine | null {
  return card.actions.find((line) => line.action === code) ?? null;
}

/** Accepts only whole, non-negative numbers; an empty box counts as zero. */
export function parseQuantityInput(raw: string): number | null {
  const text = raw.trim();
  if (text === "") return 0;
  return /^\d{1,7}$/.test(text) ? Number(text) : null;
}

export function describeTransferProblem(
  line: PolicyActionLine,
  quantity: number | null,
  unit: string,
): string | null {
  if (quantity === null) return "Nhập số nguyên, không âm.";
  const surplus = line.source_surplus_units;
  if (surplus !== null && quantity > surplus) {
    return `Nơi xuất chỉ dư ${formatQuantity(surplus, unit)}.`;
  }
  return null;
}

export function describeBuyProblem(
  line: PolicyActionLine,
  quantity: number | null,
): string | null {
  if (quantity === null) return "Nhập số nguyên, không âm.";
  if (quantity === 0) return null;
  const unit = line.purchase_unit ?? "";
  const minimum = line.min_purchase_qty ?? 1;
  const multiple = line.purchase_multiple ?? 1;
  if (quantity < minimum) return `Nhà cung cấp nhận tối thiểu ${formatQuantity(minimum, unit)}.`;
  if (multiple > 1 && quantity % multiple !== 0) {
    return `Đặt theo bội số ${formatQuantity(multiple, unit)}.`;
  }
  return null;
}

/** Cost follows the edited quantity because the unit price of the quote is fixed. */
export function scaleEstimatedCost(line: PolicyActionLine, quantity: number): number | null {
  if (!line.estimated_cost_vnd || !line.purchase_qty) return null;
  const total = Number(line.estimated_cost_vnd);
  if (!Number.isFinite(total)) return null;
  return Math.round((total / line.purchase_qty) * quantity);
}

export function buildDecisionPayload(input: {
  card: PolicyCard;
  horizonDays: PolicyHorizon;
  serviceLevel: PolicyServiceLevel;
  transferQty: number | null;
  buyQty: number | null;
  newSellingPriceVnd?: number | null;
  discountPct?: number | null;
  publishToShop?: boolean;
  notifyBranchManagers?: boolean;
  newReorderLevel?: number | null;
  acknowledged: boolean;
  note: string;
  idempotencyKey: string;
}): PolicyDecisionPayload {
  const movement = isStockMovement(input.card.kind);
  return {
    kind: input.card.kind,
    product_id: input.card.product_id,
    location_id: input.card.location_id,
    horizon_days: input.horizonDays,
    service_level: input.serviceLevel,
    transfer_base_qty: movement ? (input.transferQty ?? 0) : null,
    buy_purchase_qty: movement ? (input.buyQty ?? 0) : null,
    new_selling_price_vnd:
      input.card.kind === "REVIEW_PRICE" ? (input.newSellingPriceVnd ?? null) : null,
    discount_pct: input.card.kind === "CLEAR_STOCK" ? (input.discountPct ?? null) : null,
    publish_to_shop: input.publishToShop ?? true,
    notify_branch_managers: input.notifyBranchManagers ?? true,
    new_reorder_level:
      input.card.kind === "RAISE_MIN_STOCK" ? (input.newReorderLevel ?? null) : null,
    acknowledge_conflicts: input.acknowledged,
    note: input.note.trim() || null,
    idempotency_key: input.idempotencyKey,
  };
}

export interface DecisionsLocation {
  tab?: "inbox" | "proposals" | "outcomes" | null;
  subtab?: string | null;
  proposalId?: string | null;
  locationId?: string | null;
  lane?: PolicyLane | null;
  group?: PolicyGroup | null;
  horizonDays?: PolicyHorizon;
  q?: string | null;
  productId?: string | null;
  policy?: PolicyKind | null;
}

export function buildDecisionsHref(target: DecisionsLocation): string {
  const search = new URLSearchParams();
  const put = (key: string, value: string | null | undefined) => {
    if (value && value.trim()) search.set(key, value.trim());
  };
  put("tab", target.tab);
  put("subtab", target.subtab);
  put("proposal_id", target.proposalId);
  put("location_id", target.locationId);
  put("lane", target.lane);
  put("group", target.group);
  if (target.horizonDays && target.horizonDays !== 7) {
    search.set("window", String(target.horizonDays));
  }
  put("q", target.q);
  put("product_id", target.productId);
  put("policy", target.policy);
  const text = search.toString();
  return text ? `/decisions?${text}` : "/decisions";
}
