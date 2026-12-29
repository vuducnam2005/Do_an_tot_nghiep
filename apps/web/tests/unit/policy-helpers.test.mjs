import assert from "node:assert/strict";
import test from "node:test";
import { resolveView, VIEW_TARGET } from "../../src/components/decisions/decision-routes.ts";
import {
  countOpenDecisions,
  getAlertHref,
  groupBellAlerts,
  shortHeadline,
} from "../../src/components/layout/notification-groups.ts";
import {
  buildDecisionPayload,
  buildDecisionsHref,
  buildQuickReceiptPrefillHref,
  buildTransferPrefillHref,
  describeBuyProblem,
  coverShare,
  describeTransferProblem,
  describeWork,
  findAction,
  formatCover,
  formatGrowth,
  formatQuantity,
  getDailyBasisLabel,
  getPrimaryLabel,
  isStockMovement,
  laneTone,
  parseHorizon,
  parseLane,
  parsePolicyGroup,
  parsePolicyKind,
  parseQuantityInput,
  readStockLevel,
  scaleEstimatedCost,
} from "../../src/components/decisions/policy-helpers.ts";

const transferLine = { action: "TRANSFER", source_surplus_units: 15 };
const buyLine = {
  action: "BUY",
  purchase_unit: "thùng",
  purchase_qty: 24,
  min_purchase_qty: 12,
  purchase_multiple: 6,
  estimated_cost_vnd: "2400000",
};

test("links to the board are parsed safely and old links still work", () => {
  assert.equal(parsePolicyGroup("STOCKOUT"), "STOCKOUT");
  assert.equal(parsePolicyGroup("REPLENISH"), "STOCKOUT");
  assert.equal(parsePolicyGroup("EXPIRING"), "OVERSTOCK_EXPIRY");
  assert.equal(parsePolicyGroup("<script>"), null);
  assert.equal(parsePolicyKind("RESTOCK"), "RESTOCK");
  assert.equal(parsePolicyKind("DELETE"), null);
});

test("decision links keep the filters and leave out default values", () => {
  assert.equal(buildDecisionsHref({ horizonDays: 7, q: "  " }), "/decisions");
  const params = new URLSearchParams(
    buildDecisionsHref({
      group: "SURGE",
      horizonDays: 14,
      lane: "RESTOCK",
      productId: "SP 01&x",
      locationId: "loc_1",
      policy: "RESTOCK",
    }).split("?")[1],
  );
  assert.equal(params.get("group"), "SURGE");
  assert.equal(params.get("window"), "14");
  assert.equal(params.get("lane"), "RESTOCK");
  assert.equal(params.get("product_id"), "SP 01&x");
  assert.equal(params.get("policy"), "RESTOCK");
});

test("numbers are shown for people, with a dash when the server has none", () => {
  assert.equal(formatQuantity(1234.56, "hộp"), "1.234,6 hộp");
  assert.equal(formatQuantity(null, "hộp"), "—");
  assert.equal(formatQuantity(0), "0");
  assert.equal(formatCover(4.2), "4,2 ngày");
  assert.equal(formatCover(500), "Trên 180 ngày");
  assert.equal(formatCover(null), "—");
});

test("edited quantities must be whole and cannot be negative", () => {
  assert.equal(parseQuantityInput(" 12 "), 12);
  assert.equal(parseQuantityInput(""), 0);
  assert.equal(parseQuantityInput("0"), 0);
  for (const bad of ["-1", "1.5", "1e3", "abc", "99999999"]) {
    assert.equal(parseQuantityInput(bad), null, bad);
  }
});

test("a transfer cannot take more than the sending store has spare", () => {
  assert.equal(describeTransferProblem(transferLine, 15, "hộp"), null);
  assert.match(describeTransferProblem(transferLine, 16, "hộp"), /chỉ dư 15 hộp/);
  assert.match(describeTransferProblem(transferLine, null, "hộp"), /số nguyên/);
});

test("a purchase follows the supplier's minimum and pack size", () => {
  assert.equal(describeBuyProblem(buyLine, 0), null);
  assert.equal(describeBuyProblem(buyLine, 24), null);
  assert.match(describeBuyProblem(buyLine, 6), /tối thiểu 12 thùng/);
  assert.match(describeBuyProblem(buyLine, 20), /bội số 6 thùng/);
  assert.equal(scaleEstimatedCost(buyLine, 12), 1_200_000);
  assert.equal(scaleEstimatedCost({ ...buyLine, estimated_cost_vnd: null }, 12), null);
});

test("without the right to approve, the button only sends for approval", () => {
  assert.equal(getPrimaryLabel(true), "Áp dụng chính sách");
  assert.equal(getPrimaryLabel(false), "Gửi đề xuất lên quản trị viên");
});

test("only restock decisions carry quantities, and every one carries its own key", () => {
  const base = {
    horizonDays: 7,
    serviceLevel: "SL_90",
    transferQty: 10,
    buyQty: 12,
    acknowledged: false,
    note: "  ",
    idempotencyKey: "policy-key-1",
  };
  const card = { product_id: "SP01", location_id: "loc_1" };
  const restock = buildDecisionPayload({ ...base, card: { ...card, kind: "RESTOCK" } });
  assert.equal(restock.transfer_base_qty, 10);
  assert.equal(restock.buy_purchase_qty, 12);
  assert.equal(restock.note, null);
  assert.equal(restock.idempotency_key, "policy-key-1");
  const clear = buildDecisionPayload({ ...base, card: { ...card, kind: "CLEAR_STOCK" } });
  assert.equal(clear.transfer_base_qty, null);
  assert.equal(clear.buy_purchase_qty, null);
});

const alert = (id, rule, link = "/decisions?product_id=SP01&policy=RESTOCK") => ({
  alert_id: id,
  rule_code: rule,
  source_link_path: link,
});

test("the bell groups alerts by urgency and opens the matching policy", () => {
  const groups = groupBellAlerts(
    [
      alert("a1", "HIGH_DEMAND_SURGE"),
      ...["a2", "a3", "a4", "a5", "a6"].map((id) => alert(id, "STOCKOUT_IMMINENT")),
      alert("a7", "DATA_LATE", "/data-quality"),
    ],
    { stockout: 24, surge: 1, other: 30 },
  );
  assert.deepEqual(
    groups.map((group) => [group.id, group.total, group.items.length, group.allHref]),
    [
      ["stockout", 24, 4, "/decisions?group=STOCKOUT"],
      ["surge", 1, 1, null],
      ["other", 30, 1, "/decisions?tab=inbox"],
    ],
  );
  assert.equal(
    getAlertHref(alert("a2", "STOCKOUT_IMMINENT")),
    "/decisions?product_id=SP01&policy=RESTOCK",
  );
  assert.equal(
    getAlertHref(alert("a/7", "DATA_LATE", "/data-quality")),
    "/decisions?tab=inbox&alert_id=a%2F7",
  );
  // A link that leaves the site is never followed.
  assert.equal(
    getAlertHref(alert("a8", "STOCKOUT_IMMINENT", "https://example.com/decisions?x=1")),
    "/decisions?tab=inbox&alert_id=a8",
  );
  assert.deepEqual(groupBellAlerts([], {}), []);
  assert.equal(
    shortHeadline("[Sắp hết hàng] Sữa A tại B — Cần điều chỉnh chính sách nhập xuất"),
    "Sữa A tại B",
  );
});

test("the four piles and the planning window are read from the address bar, never trusted", () => {
  assert.equal(parseLane("TRANSFER"), "TRANSFER");
  assert.equal(parseLane("DROP"), null);
  assert.equal(parseHorizon("30"), 30);
  assert.equal(parseHorizon("9999"), 7);
  assert.equal(parseHorizon(null), 7);
});

test("the colour of a card says how urgent the work is", () => {
  const card = (kind, lane, severity = "WARNING") => ({ kind, lane, severity });
  assert.equal(laneTone(card("RESTOCK", "RESTOCK", "CRITICAL")), "red");
  assert.equal(laneTone(card("RESTOCK", "RESTOCK")), "orange");
  assert.equal(laneTone(card("RESTOCK", "TRANSFER", "CRITICAL")), "blue");
  assert.equal(laneTone(card("RAISE_MIN_STOCK", "RESTOCK", "CRITICAL")), "teal");
  assert.equal(describeWork(card("RESTOCK", "TRANSFER")), "Điều chuyển");
  assert.equal(describeWork(card("RAISE_MIN_STOCK", "RESTOCK")), "Nâng mức tồn an toàn");
  assert.equal(isStockMovement("RESTOCK"), true);
  assert.equal(isStockMovement("REVIEW_PRICE"), false);
});

test("stock is judged against the store's own sales", () => {
  const stock = (over) => ({
    sellable_units: 40,
    days_of_cover: 20,
    excess_units: 0,
    minimum_stock_units: 10,
    ...over,
  });
  assert.equal(readStockLevel(stock({}), 3), "fine");
  assert.equal(readStockLevel(stock({ sellable_units: 0, days_of_cover: null }), 3), "low");
  assert.equal(readStockLevel(stock({ days_of_cover: 3 }), 3), "low");
  assert.equal(readStockLevel(stock({ days_of_cover: 14 }), 3), "tight");
  assert.equal(readStockLevel(stock({ sellable_units: 5 }), 3), "tight");
  assert.equal(readStockLevel(stock({ days_of_cover: 200, excess_units: 12 }), 3), "high");
  assert.equal(coverShare(null), 100);
  assert.equal(coverShare(0), 3);
  assert.equal(coverShare(15), 50);
  assert.equal(coverShare(400), 100);
});

test("a jump from almost nothing is told as a multiple", () => {
  assert.equal(formatGrowth(42.4), "+42%");
  assert.equal(formatGrowth(1550), "gấp 17 lần");
});

test("the action of a card is found by its code", () => {
  const card = { actions: [buyLine, transferLine] };
  assert.equal(findAction(card, "TRANSFER"), transferLine);
  assert.equal(findAction({ actions: [] }, "BUY"), null);
});

test("old and new addresses of the decision page open the right list", () => {
  const all = { alerts: true, directives: true };
  const open = (query, access = all) => resolveView(new URLSearchParams(query), access);
  assert.equal(open(""), "queue");
  assert.equal(open("tab=proposals"), "running");
  assert.equal(open("tab=proposals&proposal_id=dprop_1"), "records");
  assert.equal(open("tab=proposals&subtab=issued"), "issued");
  assert.equal(open("tab=proposals&subtab=issued", { ...all, directives: false }), "running");
  assert.equal(open("tab=inbox"), "inbox");
  assert.equal(open("tab=inbox&subtab=tasks"), "tasks");
  assert.equal(open("tab=inbox", { ...all, alerts: false }), "queue");
  for (const [view, target] of Object.entries(VIEW_TARGET)) {
    assert.equal(open(buildDecisionsHref(target).split("?")[1] ?? ""), view);
  }
});

test("the badge counts only what this person may see and approve", () => {
  const alerts = { can_view: true, stockout_open_count: 21, surge_open_count: 9 };
  const decisions = { can_approve: true, pending_proposals_count: 2, pending_plans_count: 1 };
  assert.deepEqual(countOpenDecisions({ alerts, decisions }), {
    stockout: 21,
    surge: 9,
    approvals: 3,
    total: 33,
  });
  assert.equal(
    countOpenDecisions({ alerts, decisions: { ...decisions, can_approve: false } }).total,
    30,
  );
  assert.equal(countOpenDecisions({ alerts: { ...alerts, can_view: false }, decisions }).total, 3);
  assert.equal(countOpenDecisions(null).total, 0);
});

test("transfer-first fulfillment plan builds complete prefill URLs and labels", () => {
  assert.equal(getDailyBasisLabel("FORECAST"), "Dự báo nhu cầu ML");
  assert.equal(getDailyBasisLabel("RECENT_SALES"), "Nhịp bán thực tế");
  assert.equal(getDailyBasisLabel("BENCHMARK"), "Sức bán ước tính");

  const card = {
    kind: "RESTOCK",
    lane: "TRANSFER",
    severity: "CRITICAL",
    product_id: "SKU-1",
    location_id: "loc_store1",
    sellable_units: 5,
    minimum_stock_units: 15,
    central_units: 740,
    central_location_id: "loc_wh1",
    daily_units: 3.5,
    actions: [],
    fulfillment_plan: {
      mode: "TRANSFER_FROM_CENTRAL",
      required_units: 20,
      target_stock_units: 25,
      transfer_qty: 20,
      buy_qty: 0,
      central_location_id: "loc_wh1",
      central_location_name: "Kho tổng",
      central_available_before: 740,
      central_remaining_after: 720,
      branch_stock_after: 25,
      branch_cover_days_after: 7.1,
      supplier_id: "sup_1",
      supplier_name: "NCC A",
      unit_cost_vnd: 12000,
      estimated_buy_cost_vnd: 0,
      estimated_savings_vnd: 240000,
      expected_gross_margin_pct: 25,
      summary_vi: "Điều chuyển 20 gói",
    },
  };
  assert.equal(laneTone(card), "blue");
  assert.equal(describeWork(card), "Điều chuyển từ Kho tổng");

  const trfUrl = buildTransferPrefillHref(card);
  const trfParams = new URLSearchParams(trfUrl.split("?")[1]);
  assert.equal(trfParams.get("tab"), "transfers");
  assert.equal(trfParams.get("fromDecision"), "1");
  assert.equal(trfParams.get("sourceId"), "loc_wh1");
  assert.equal(trfParams.get("destinationId"), "loc_store1");
  assert.equal(trfParams.get("productId"), "SKU-1");
  assert.equal(trfParams.get("qty"), "20");
  assert.equal(trfParams.get("centralQty"), "740");
  assert.equal(trfParams.get("branchQty"), "5");

  const buyCard = {
    ...card,
    lane: "RESTOCK",
    central_units: 0,
    fulfillment_plan: {
      ...card.fulfillment_plan,
      mode: "BUY_FROM_SUPPLIER",
      transfer_qty: 0,
      buy_qty: 24,
      central_available_before: 0,
      estimated_buy_cost_vnd: 288000,
    },
  };
  const purUrl = buildQuickReceiptPrefillHref(buyCard);
  const purParams = new URLSearchParams(purUrl.split("?")[1]);
  assert.equal(purParams.get("quickReceipt"), "1");
  assert.equal(purParams.get("fromDecision"), "1");
  assert.equal(purParams.get("productId"), "SKU-1");
  assert.equal(purParams.get("locationId"), "loc_store1");
  assert.equal(purParams.get("qty"), "24");
  assert.equal(purParams.get("supplierId"), "sup_1");
  assert.equal(purParams.get("unitCost"), "12000");
  assert.equal(purParams.get("centralQty"), "0");
});
