"use client";

import { useState } from "react";
import {
  AlertTriangle,
  BookOpenCheck,
  CheckCircle2,
  ClipboardCheck,
  FileWarning,
  Plus,
  RotateCcw,
} from "lucide-react";
import {
  formatSignedDeltaVi,
  getAdjustmentDocStatusMeta,
  getAdjustmentDocTypeMeta,
  getCutoverReconcileMeta,
  getCutoverStatusMeta,
  getStocktakeStatusMeta,
} from "@/components/inventory/inventory-helpers";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { createClientActionKey } from "@/lib/utils";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import {
  ApiClientError,
  applyOpeningCutover,
  createStockAdjustmentDoc,
  createStocktakeSession,
  postStocktakeSession,
  reverseStockAdjustmentDoc,
  stageOpeningCutover,
} from "@/lib/api/client";
import {
  formatDateTimeVi,
  formatDateVi,
  formatNumberVi,
} from "@/lib/formatters/retail";
import { formatUserFacingError } from "@/lib/plain-language";
import type {
  CutoverResponse,
  StockAdjustmentDocItem,
  StockBalanceRow,
  StockLocationOption,
  StockReconcileResponse,
  StocktakeSessionItem,
} from "@/types/inventory";

interface InventoryStocktakesDocsTabProps {
  canAdjust: boolean;
  isSystemScope: boolean;
  locations: StockLocationOption[];
  balances: StockBalanceRow[];
  stocktakes: StocktakeSessionItem[];
  documents: StockAdjustmentDocItem[];
  cutoverData: CutoverResponse | null;
  reconcileData: StockReconcileResponse | null;
  onRefreshAll: () => Promise<void>;
}

export function InventoryStocktakesDocsTab({
  canAdjust,
  isSystemScope,
  locations,
  balances,
  stocktakes,
  documents,
  cutoverData,
  reconcileData,
  onRefreshAll,
}: InventoryStocktakesDocsTabProps) {
  const nonUnknownLocations = locations.filter((l) => !l.is_system_unknown);
  const distinctProducts = Array.from(
    new Map(
      balances.map((b) => [
        b.external_product_id,
        {
          external_product_id: b.external_product_id,
          product_name: b.product_name,
        },
      ]),
    ).values(),
  ).sort((a, b) => a.product_name.localeCompare(b.product_name, "vi"));

  const [stkLocId, setStkLocId] = useState(
    nonUnknownLocations[0]?.location_id ?? "",
  );
  const [stkProdRef, setStkProdRef] = useState(
    distinctProducts[0]?.external_product_id ?? "",
  );
  const [stkCountedQty, setStkCountedQty] = useState("0");
  const [stkNotes, setStkNotes] = useState("");
  const [showStkForm, setShowStkForm] = useState(false);

  const [docLocId, setDocLocId] = useState(
    nonUnknownLocations[0]?.location_id ?? "",
  );
  const [docType, setDocType] = useState<
    "DAMAGE_WRITE_OFF" | "DISCREPANCY_ADJUSTMENT"
  >("DAMAGE_WRITE_OFF");
  const [docProdRef, setDocProdRef] = useState(
    distinctProducts[0]?.external_product_id ?? "",
  );
  const [docDelta, setDocDelta] = useState("-1");
  const [docReason, setDocReason] = useState("");
  const [showDocForm, setShowDocForm] = useState(false);

  const [driftConflictId, setDriftConflictId] = useState<string | null>(null);
  const [reverseDocTarget, setReverseDocTarget] =
    useState<StockAdjustmentDocItem | null>(null);
  const [reverseReason, setReverseReason] = useState("");
  const [busyKey, setBusyKey] = useState<string | null>(null);
  const [feedback, setFeedback] = useState<{
    kind: "success" | "error";
    text: string;
  } | null>(null);

  const effectiveStkLoc =
    stkLocId || nonUnknownLocations[0]?.location_id || "";
  const effectiveStkProd =
    stkProdRef || distinctProducts[0]?.external_product_id || "";
  const effectiveDocLoc =
    docLocId || nonUnknownLocations[0]?.location_id || "";
  const effectiveDocProd =
    docProdRef || distinctProducts[0]?.external_product_id || "";

  const handleCreateStocktake = async (
    event: React.FormEvent<HTMLFormElement>,
  ) => {
    event.preventDefault();
    if (!canAdjust) return;
    const counted = Number(stkCountedQty);
    if (!Number.isInteger(counted) || counted < 0) {
      setFeedback({
        kind: "error",
        text: "Số lượng kiểm đếm phải là số nguyên không âm.",
      });
      return;
    }
    setBusyKey("create-stk");
    setFeedback(null);
    try {
      const created = await createStocktakeSession({
        location_id: effectiveStkLoc,
        notes: stkNotes.trim() || null,
        lines: [
          {
            product_id: effectiveStkProd,
            counted_quantity: counted,
          },
        ],
      });
      setShowStkForm(false);
      setStkNotes("");
      await onRefreshAll();
      setFeedback({
        kind: "success",
        text: `Đã tạo phiên kiểm kê nháp ${created.stocktake_code}.`,
      });
    } catch (error) {
      setFeedback({
        kind: "error",
        text: formatUserFacingError(
          error,
          "Không thể tạo phiên kiểm kê lúc này.",
        ),
      });
    } finally {
      setBusyKey(null);
    }
  };

  const handlePostStocktake = async (
    stocktakeId: string,
    refreshIfChanged: boolean,
  ) => {
    if (!canAdjust) return;
    setBusyKey(`post-stk-${stocktakeId}`);
    setFeedback(null);
    try {
      const posted = await postStocktakeSession(stocktakeId, {
        refresh_book_if_changed: refreshIfChanged,
        idempotency_key: createClientActionKey("ui_stk"),
      });
      setDriftConflictId(null);
      await onRefreshAll();
      setFeedback({
        kind: "success",
        text: `Đã chốt sổ phiên kiểm kê ${posted.stocktake_code}.`,
      });
    } catch (error) {
      if (
        error instanceof ApiClientError &&
        error.errorCode === "STOCKTAKE_BOOK_CHANGED"
      ) {
        setDriftConflictId(stocktakeId);
      }
      setFeedback({
        kind: "error",
        text: formatUserFacingError(
          error,
          "Không thể chốt sổ phiên kiểm kê.",
        ),
      });
    } finally {
      setBusyKey(null);
    }
  };

  const handleCreateDoc = async (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (!canAdjust) return;
    const deltaVal = Number(docDelta);
    if (!Number.isInteger(deltaVal) || deltaVal === 0) {
      setFeedback({
        kind: "error",
        text: "Số lượng biến động phải là số nguyên khác 0.",
      });
      return;
    }
    if (docType === "DAMAGE_WRITE_OFF" && deltaVal >= 0) {
      setFeedback({
        kind: "error",
        text: "Phiếu xuất hủy / hư hỏng chỉ chấp nhận số lượng âm (< 0).",
      });
      return;
    }
    if (docReason.trim().length < 3) {
      setFeedback({
        kind: "error",
        text: "Vui lòng nhập lý do chứng từ tối thiểu 3 ký tự.",
      });
      return;
    }
    setBusyKey("create-doc");
    setFeedback(null);
    try {
      const created = await createStockAdjustmentDoc({
        location_id: effectiveDocLoc,
        doc_type: docType,
        reason: docReason.trim(),
        idempotency_key: createClientActionKey("ui_doc"),
        lines: [{ product_id: effectiveDocProd, quantity_delta: deltaVal }],
      });
      setShowDocForm(false);
      setDocReason("");
      await onRefreshAll();
      setFeedback({
        kind: "success",
        text: `Đã ghi sổ chứng từ ${created.doc_code}.`,
      });
    } catch (error) {
      setFeedback({
        kind: "error",
        text: formatUserFacingError(error, "Không thể lập chứng từ kho."),
      });
    } finally {
      setBusyKey(null);
    }
  };

  const handleConfirmReverse = async (
    event: React.FormEvent<HTMLFormElement>,
  ) => {
    event.preventDefault();
    if (!reverseDocTarget || !canAdjust) return;
    if (reverseReason.trim().length < 3) {
      setFeedback({
        kind: "error",
        text: "Vui lòng nhập lý do đảo bút toán tối thiểu 3 ký tự.",
      });
      return;
    }
    setBusyKey(`rev-${reverseDocTarget.doc_id}`);
    setFeedback(null);
    try {
      const rev = await reverseStockAdjustmentDoc(reverseDocTarget.doc_id, {
        reason: reverseReason.trim(),
        idempotency_key: createClientActionKey("ui_rev"),
      });
      setReverseDocTarget(null);
      setReverseReason("");
      await onRefreshAll();
      setFeedback({
        kind: "success",
        text: `Đã lập chứng từ đảo ${rev.doc_code} cho ${reverseDocTarget.doc_code}.`,
      });
    } catch (error) {
      setFeedback({
        kind: "error",
        text: formatUserFacingError(
          error,
          "Không thể đảo bút toán chứng từ này.",
        ),
      });
    } finally {
      setBusyKey(null);
    }
  };

  const handleStageCutover = async () => {
    if (!canAdjust || !isSystemScope) return;
    setBusyKey("stage-cutover");
    setFeedback(null);
    try {
      const res = await stageOpeningCutover(
        "Kiểm tra đối soát mở sổ đầu kỳ từ giao diện quản trị",
      );
      await onRefreshAll();
      setFeedback({
        kind: res.cutover?.reconcile_status === "RECONCILED_OK" ? "success" : "error",
        text:
          res.cutover?.reconcile_status === "RECONCILED_OK"
            ? `Đã đối soát nháp ${res.cutover.cutover_code}: khớp ${formatNumberVi(res.cutover.total_snapshot_qty)} đơn vị.`
            : "Bản đối soát đang có chênh lệch, chưa thể áp dụng mở sổ.",
      });
    } catch (error) {
      setFeedback({
        kind: "error",
        text: formatUserFacingError(error, "Không thể chạy đối soát mở sổ."),
      });
    } finally {
      setBusyKey(null);
    }
  };

  const handleApplyCutover = async (cutoverId: string) => {
    if (!canAdjust || !isSystemScope) return;
    setBusyKey("apply-cutover");
    setFeedback(null);
    try {
      const res = await applyOpeningCutover(cutoverId);
      await onRefreshAll();
      setFeedback({
        kind: "success",
        text: `Đã áp dụng mở sổ đầu kỳ ${res.cutover?.cutover_code ?? ""}.`,
      });
    } catch (error) {
      setFeedback({
        kind: "error",
        text: formatUserFacingError(error, "Không thể áp dụng mở sổ đầu kỳ."),
      });
    } finally {
      setBusyKey(null);
    }
  };

  const latestCutover = cutoverData?.cutover ?? null;

  return (
    <div className="space-y-6">
      {feedback ? (
        <div
          role={feedback.kind === "error" ? "alert" : "status"}
          className={
            feedback.kind === "error"
              ? "flex items-start gap-2 rounded-lg border border-danger-border bg-danger-bg/60 px-3.5 py-2.5 text-xs text-danger-text"
              : "flex items-start gap-2 rounded-lg border border-success-border bg-success-bg/70 px-3.5 py-2.5 text-xs text-success-text"
          }
        >
          {feedback.kind === "error" ? (
            <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
          ) : (
            <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
          )}
          <span>{feedback.text}</span>
        </div>
      ) : null}

      {/* Section 1: Stocktakes */}
      <section className="space-y-3" aria-label="Phiên kiểm kê tồn kho">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h2 className="flex items-center gap-2 text-base font-semibold text-on-surface">
              <ClipboardCheck className="h-4 w-4 text-primary" aria-hidden="true" />
              <span>Kiểm kê thực tế &amp; chốt chênh lệch</span>
            </h2>
            <p className="text-xs text-text-secondary">
              Hệ thống kiểm tra tồn sổ sách tại thời điểm chốt; nếu có phát sinh
              xen giữa sẽ yêu cầu làm mới tồn trước khi ghi sổ.
            </p>
          </div>
          {canAdjust ? (
            <Button
              type="button"
              size="sm"
              onClick={() => setShowStkForm((prev) => !prev)}
              data-testid="toggle-create-stocktake-btn"
            >
              <Plus className="h-4 w-4" aria-hidden="true" />
              <span>Tạo phiên kiểm kê</span>
            </Button>
          ) : null}
        </div>

        {showStkForm && canAdjust ? (
          <Card data-testid="create-stocktake-form-card">
            <CardContent className="p-4">
              <form
                onSubmit={(e) => void handleCreateStocktake(e)}
                className="grid grid-cols-1 gap-3 md:grid-cols-4"
              >
                <label className="block text-xs">
                  <span className="font-medium text-text-secondary">
                    Địa điểm kiểm kê
                  </span>
                  <select
                    value={effectiveStkLoc}
                    onChange={(e) => setStkLocId(e.target.value)}
                    className="mt-1 w-full rounded-lg border border-border bg-surface px-3 py-2 text-sm text-on-surface"
                    data-testid="stocktake-loc-select"
                  >
                    {nonUnknownLocations.map((loc) => (
                      <option key={loc.location_id} value={loc.location_id}>
                        {loc.location_name}
                      </option>
                    ))}
                  </select>
                </label>

                <label className="block text-xs">
                  <span className="font-medium text-text-secondary">
                    Sản phẩm kiểm đếm
                  </span>
                  <select
                    value={effectiveStkProd}
                    onChange={(e) => setStkProdRef(e.target.value)}
                    className="mt-1 w-full rounded-lg border border-border bg-surface px-3 py-2 text-sm text-on-surface"
                    data-testid="stocktake-product-select"
                  >
                    {distinctProducts.map((p) => (
                      <option
                        key={p.external_product_id}
                        value={p.external_product_id}
                      >
                        {p.product_name} ({p.external_product_id})
                      </option>
                    ))}
                  </select>
                </label>

                <label className="block text-xs">
                  <span className="font-medium text-text-secondary">
                    Số lượng thực đếm
                  </span>
                  <input
                    type="number"
                    min={0}
                    max={1000000}
                    value={stkCountedQty}
                    onChange={(e) => setStkCountedQty(e.target.value)}
                    className="mt-1 w-full rounded-lg border border-border bg-surface px-3 py-2 text-sm text-on-surface tabular-nums"
                    data-testid="stocktake-counted-input"
                  />
                </label>

                <div className="flex items-end gap-2">
                  <Button
                    type="submit"
                    size="sm"
                    disabled={busyKey === "create-stk"}
                    data-testid="stocktake-submit-btn"
                  >
                    Tạo phiếu nháp
                  </Button>
                  <Button
                    type="button"
                    size="sm"
                    variant="outline"
                    onClick={() => setShowStkForm(false)}
                  >
                    Hủy
                  </Button>
                </div>

                <label className="block text-xs md:col-span-4">
                  <span className="font-medium text-text-secondary">Ghi chú</span>
                  <input
                    type="text"
                    placeholder="Ví dụ: Kiểm kê định kỳ quầy"
                    value={stkNotes}
                    onChange={(e) => setStkNotes(e.target.value)}
                    className="mt-1 w-full rounded-lg border border-border bg-surface px-3 py-2 text-sm text-on-surface"
                  />
                </label>
              </form>
            </CardContent>
          </Card>
        ) : null}

        {stocktakes.length === 0 ? (
          <p className="rounded-xl border border-dashed border-border bg-surface p-6 text-center text-xs text-text-muted">
            Chưa có phiên kiểm kê nào được ghi nhận.
          </p>
        ) : (
          <div className="space-y-2.5" data-testid="stocktakes-list">
            {stocktakes.map((stk) => {
              const stMeta = getStocktakeStatusMeta(stk.status);
              const showDriftRetry = driftConflictId === stk.stocktake_id;
              return (
                <Card
                  key={stk.stocktake_id}
                  data-testid={`stocktake-card-${stk.stocktake_code}`}
                >
                  <CardContent className="space-y-2.5 p-4 text-xs">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div className="flex flex-wrap items-center gap-2">
                        <span className="font-mono text-sm font-bold text-on-surface">
                          {stk.stocktake_code}
                        </span>
                        <Badge variant={stMeta.variant}>{stMeta.label}</Badge>
                        <span className="font-medium text-text-secondary">
                          {stk.location_name}
                        </span>
                      </div>
                      {canAdjust && stk.status === "DRAFT" ? (
                        <div className="flex flex-wrap items-center gap-2">
                          <Button
                            type="button"
                            size="sm"
                            disabled={busyKey === `post-stk-${stk.stocktake_id}`}
                            onClick={() =>
                              void handlePostStocktake(stk.stocktake_id, false)
                            }
                            data-testid={`post-stocktake-${stk.stocktake_code}`}
                          >
                            Chốt sổ kiểm kê
                          </Button>
                          {showDriftRetry ? (
                            <Button
                              type="button"
                              size="sm"
                              variant="outline"
                              disabled={
                                busyKey === `post-stk-${stk.stocktake_id}`
                              }
                              onClick={() =>
                                void handlePostStocktake(stk.stocktake_id, true)
                              }
                              data-testid={`refresh-post-stocktake-${stk.stocktake_code}`}
                            >
                              Làm mới tồn &amp; chốt lại
                            </Button>
                          ) : null}
                        </div>
                      ) : null}
                    </div>

                    <div className="divide-y divide-border rounded-lg border border-border bg-surface-subtle/40">
                      {stk.lines.map((line) => (
                        <div
                          key={line.product_id}
                          className="flex flex-wrap items-center justify-between gap-2 px-3 py-1.5"
                        >
                          <span className="font-medium text-on-surface">
                            {line.product_name} ({line.external_product_id})
                          </span>
                          <span className="text-text-secondary tabular-nums">
                            Sổ sách: {formatNumberVi(line.book_quantity)} · Thực
                            đếm: {formatNumberVi(line.counted_quantity)} · Chênh
                            lệch:{" "}
                            <strong className="text-on-surface">
                              {formatSignedDeltaVi(line.variance_quantity)}
                            </strong>
                          </span>
                        </div>
                      ))}
                    </div>
                  </CardContent>
                </Card>
              );
            })}
          </div>
        )}
      </section>

      {/* Section 2: Damage Write-Offs & Reversal Docs */}
      <section className="space-y-3" aria-label="Chứng từ xuất hủy và đảo bút toán">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h2 className="flex items-center gap-2 text-base font-semibold text-on-surface">
              <FileWarning className="h-4 w-4 text-warning-text" aria-hidden="true" />
              <span>Chứng từ hủy hỏng, xử lý chênh lệch &amp; đảo bút toán</span>
            </h2>
            <p className="text-xs text-text-secondary">
              Mọi chứng từ chỉ ghi bổ sung; sai sót được xử lý bằng chứng từ đảo
              độc lập và không cho phép đảo trùng hai lần.
            </p>
          </div>
          {canAdjust ? (
            <Button
              type="button"
              size="sm"
              variant="outline"
              onClick={() => setShowDocForm((prev) => !prev)}
              data-testid="toggle-create-doc-btn"
            >
              <Plus className="h-4 w-4" aria-hidden="true" />
              <span>Lập chứng từ kho</span>
            </Button>
          ) : null}
        </div>

        {showDocForm && canAdjust ? (
          <Card data-testid="create-doc-form-card">
            <CardContent className="p-4">
              <form
                onSubmit={(e) => void handleCreateDoc(e)}
                className="grid grid-cols-1 gap-3 md:grid-cols-2 lg:grid-cols-4"
              >
                <label className="block text-xs">
                  <span className="font-medium text-text-secondary">Loại chứng từ</span>
                  <select
                    value={docType}
                    onChange={(e) => {
                      const next = e.target.value as
                        | "DAMAGE_WRITE_OFF"
                        | "DISCREPANCY_ADJUSTMENT";
                      setDocType(next);
                      if (next === "DAMAGE_WRITE_OFF" && Number(docDelta) > 0) {
                        setDocDelta("-1");
                      }
                    }}
                    className="mt-1 w-full rounded-lg border border-border bg-surface px-3 py-2 text-sm text-on-surface"
                    data-testid="doc-type-select"
                  >
                    <option value="DAMAGE_WRITE_OFF">Xuất hủy / hư hỏng</option>
                    <option value="DISCREPANCY_ADJUSTMENT">
                      Điều chỉnh chênh lệch kho
                    </option>
                  </select>
                </label>

                <label className="block text-xs">
                  <span className="font-medium text-text-secondary">Địa điểm</span>
                  <select
                    value={effectiveDocLoc}
                    onChange={(e) => setDocLocId(e.target.value)}
                    className="mt-1 w-full rounded-lg border border-border bg-surface px-3 py-2 text-sm text-on-surface"
                    data-testid="doc-loc-select"
                  >
                    {nonUnknownLocations.map((loc) => (
                      <option key={loc.location_id} value={loc.location_id}>
                        {loc.location_name}
                      </option>
                    ))}
                  </select>
                </label>

                <label className="block text-xs">
                  <span className="font-medium text-text-secondary">Sản phẩm</span>
                  <select
                    value={effectiveDocProd}
                    onChange={(e) => setDocProdRef(e.target.value)}
                    className="mt-1 w-full rounded-lg border border-border bg-surface px-3 py-2 text-sm text-on-surface"
                    data-testid="doc-product-select"
                  >
                    {distinctProducts.map((p) => (
                      <option
                        key={p.external_product_id}
                        value={p.external_product_id}
                      >
                        {p.product_name} ({p.external_product_id})
                      </option>
                    ))}
                  </select>
                </label>

                <label className="block text-xs">
                  <span className="font-medium text-text-secondary">
                    Số lượng biến động (khác 0)
                  </span>
                  <input
                    type="number"
                    value={docDelta}
                    onChange={(e) => setDocDelta(e.target.value)}
                    className="mt-1 w-full rounded-lg border border-border bg-surface px-3 py-2 text-sm text-on-surface tabular-nums"
                    data-testid="doc-delta-input"
                  />
                </label>

                <label className="block text-xs md:col-span-3">
                  <span className="font-medium text-text-secondary">
                    Lý do ghi nhận chứng từ
                  </span>
                  <input
                    type="text"
                    required
                    minLength={3}
                    placeholder="Ví dụ: Hư hỏng bao bì do ẩm ướt tại quầy"
                    value={docReason}
                    onChange={(e) => setDocReason(e.target.value)}
                    className="mt-1 w-full rounded-lg border border-border bg-surface px-3 py-2 text-sm text-on-surface"
                    data-testid="doc-reason-input"
                  />
                </label>

                <div className="flex items-end gap-2">
                  <Button
                    type="submit"
                    size="sm"
                    disabled={busyKey === "create-doc"}
                    data-testid="doc-submit-btn"
                  >
                    Ghi sổ chứng từ
                  </Button>
                  <Button
                    type="button"
                    size="sm"
                    variant="outline"
                    onClick={() => setShowDocForm(false)}
                  >
                    Hủy
                  </Button>
                </div>
              </form>
            </CardContent>
          </Card>
        ) : null}

        {reverseDocTarget && canAdjust ? (
          <Card
            className="border-primary/40 bg-primary-soft/20"
            data-testid="reverse-doc-card"
          >
            <CardContent className="p-4">
              <form
                onSubmit={(e) => void handleConfirmReverse(e)}
                className="flex flex-col gap-3 md:flex-row md:items-end"
              >
                <div className="flex-1 text-xs">
                  <p className="font-semibold text-on-surface">
                    Lập chứng từ đảo bút toán cho {reverseDocTarget.doc_code}
                  </p>
                  <input
                    type="text"
                    required
                    minLength={3}
                    placeholder="Nhập lý do đảo bút toán..."
                    value={reverseReason}
                    onChange={(e) => setReverseReason(e.target.value)}
                    className="mt-1.5 w-full rounded-lg border border-border bg-surface px-3 py-2 text-sm text-on-surface"
                    data-testid="reverse-reason-input"
                  />
                </div>
                <div className="flex items-center gap-2">
                  <Button
                    type="submit"
                    size="sm"
                    disabled={busyKey === `rev-${reverseDocTarget.doc_id}`}
                    data-testid="confirm-reverse-btn"
                  >
                    Xác nhận đảo bút toán
                  </Button>
                  <Button
                    type="button"
                    size="sm"
                    variant="outline"
                    onClick={() => setReverseDocTarget(null)}
                  >
                    Hủy
                  </Button>
                </div>
              </form>
            </CardContent>
          </Card>
        ) : null}

        {documents.length === 0 ? (
          <p className="rounded-xl border border-dashed border-border bg-surface p-6 text-center text-xs text-text-muted">
            Chưa có chứng từ hủy hỏng hoặc điều chỉnh chênh lệch nào.
          </p>
        ) : (
          <div className="space-y-2.5" data-testid="docs-list">
            {documents.map((doc) => {
              const dtMeta = getAdjustmentDocTypeMeta(doc.doc_type);
              const dsMeta = getAdjustmentDocStatusMeta(doc.status);
              const canReverse =
                canAdjust &&
                doc.status === "POSTED" &&
                doc.doc_type !== "REVERSAL";
              return (
                <Card key={doc.doc_id} data-testid={`doc-card-${doc.doc_code}`}>
                  <CardContent className="space-y-2 p-4 text-xs">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div className="flex flex-wrap items-center gap-2">
                        <span className="font-mono text-sm font-bold text-on-surface">
                          {doc.doc_code}
                        </span>
                        <Badge variant={dtMeta.variant}>{dtMeta.label}</Badge>
                        <Badge variant={dsMeta.variant}>{dsMeta.label}</Badge>
                        <span className="text-text-secondary">
                          {doc.location_name}
                        </span>
                      </div>
                      {canReverse ? (
                        <Button
                          type="button"
                          size="sm"
                          variant="outline"
                          onClick={() => {
                            setReverseDocTarget(doc);
                            setReverseReason("");
                          }}
                          data-testid={`reverse-doc-${doc.doc_code}`}
                        >
                          <RotateCcw className="h-3.5 w-3.5" aria-hidden="true" />
                          <span>Đảo bút toán</span>
                        </Button>
                      ) : null}
                    </div>
                    <p className="text-text-secondary">{doc.reason}</p>
                    <div className="flex flex-wrap items-center justify-between gap-2 text-[11px] text-text-muted">
                      <div className="flex flex-wrap gap-3 tabular-nums">
                        {doc.lines.map((l) => (
                          <span key={l.product_id}>
                            {l.product_name}:{" "}
                            <strong className="text-on-surface">
                              {formatSignedDeltaVi(l.quantity_delta)}
                            </strong>{" "}
                            ({formatNumberVi(l.quantity_before)} →{" "}
                            {formatNumberVi(l.quantity_after)})
                          </span>
                        ))}
                      </div>
                      <span className="tabular-nums">
                        {doc.created_by_display_name} ·{" "}
                        {formatDateTimeVi(doc.created_at)}
                      </span>
                    </div>
                  </CardContent>
                </Card>
              );
            })}
          </div>
        )}
      </section>

      {/* Section 3: Opening Cutover & Reconciliation */}
      <section className="space-y-3" aria-label="Mở sổ đầu kỳ và đối soát sổ kho">
        <Card data-testid="cutover-reconcile-card">
          <CardHeader className="flex flex-col gap-2 pb-3 sm:flex-row sm:items-center sm:justify-between">
            <div>
              <CardTitle className="flex items-center gap-2 text-base">
                <BookOpenCheck
                  className="h-4 w-4 text-secondary"
                  aria-hidden="true"
                />
                <span>Mở sổ đầu kỳ &amp; đối soát sổ kho toàn hệ thống</span>
              </CardTitle>
              <p className="mt-1 text-xs text-text-secondary">
                Mở sổ dùng số chụp tồn kho đã xác minh, không trừ lùi doanh số
                lịch sử quá khứ và tách rõ phần chưa xác định đơn vị.
              </p>
            </div>
            {canAdjust && isSystemScope ? (
              <div className="flex flex-wrap items-center gap-2">
                <Button
                  type="button"
                  size="sm"
                  variant="outline"
                  disabled={busyKey === "stage-cutover"}
                  onClick={() => void handleStageCutover()}
                  data-testid="stage-cutover-btn"
                >
                  Chạy đối soát nháp
                </Button>
                {latestCutover &&
                latestCutover.status === "STAGED" &&
                latestCutover.reconcile_status === "RECONCILED_OK" ? (
                  <Button
                    type="button"
                    size="sm"
                    disabled={busyKey === "apply-cutover"}
                    onClick={() =>
                      void handleApplyCutover(latestCutover.cutover_id)
                    }
                    data-testid="apply-cutover-btn"
                  >
                    Áp dụng mở sổ
                  </Button>
                ) : null}
              </div>
            ) : null}
          </CardHeader>
          <CardContent className="space-y-4 text-xs">
            {latestCutover ? (
              <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
                <div className="rounded-lg border border-border bg-surface-subtle/60 p-3">
                  <p className="text-text-muted">Đợt mở sổ gần nhất</p>
                  <p className="mt-1 font-mono text-sm font-bold text-on-surface">
                    {latestCutover.cutover_code}
                  </p>
                  <div className="mt-1.5 flex flex-wrap gap-1.5">
                    <Badge
                      variant={getCutoverStatusMeta(latestCutover.status).variant}
                    >
                      {getCutoverStatusMeta(latestCutover.status).label}
                    </Badge>
                    <Badge
                      variant={
                        getCutoverReconcileMeta(latestCutover.reconcile_status)
                          .variant
                      }
                    >
                      {
                        getCutoverReconcileMeta(latestCutover.reconcile_status)
                          .label
                      }
                    </Badge>
                  </div>
                </div>
                <div className="rounded-lg border border-border bg-surface-subtle/60 p-3">
                  <p className="text-text-muted">Số liệu mở sổ theo bản chụp</p>
                  <p className="mt-1 text-base font-bold text-on-surface tabular-nums">
                    {formatNumberVi(latestCutover.total_snapshot_qty)} đơn vị
                  </p>
                  <p className="mt-0.5 text-text-secondary">
                    Mốc chụp:{" "}
                    {latestCutover.snapshot_date
                      ? formatDateVi(latestCutover.snapshot_date)
                      : "Chưa xác định"}
                  </p>
                </div>
                <div className="rounded-lg border border-border bg-surface-subtle/60 p-3">
                  <p className="text-text-muted">Nhóm chưa xác định đơn vị</p>
                  <p className="mt-1 text-base font-bold text-on-surface tabular-nums">
                    {formatNumberVi(latestCutover.unknown_bucket_qty)} đơn vị
                  </p>
                  <p className="mt-0.5 text-text-secondary tabular-nums">
                    {formatNumberVi(latestCutover.unmapped_locations_count)} tên
                    kho chưa gắn
                  </p>
                </div>
                <div className="rounded-lg border border-border bg-surface-subtle/60 p-3">
                  <p className="text-text-muted">Nguyên tắc bảo toàn lịch sử</p>
                  <p className="mt-1 font-semibold text-on-surface">
                    {latestCutover.historical_sales_deducted
                      ? "Đã đối trừ đơn bán cũ"
                      : "Không trừ lùi bán hàng lịch sử"}
                  </p>
                  <p className="mt-0.5 text-text-secondary">
                    Giá vốn mở sổ giữ trống đến khi có chứng từ nhập chuẩn
                  </p>
                </div>
              </div>
            ) : (
              <p className="text-text-muted">
                Chưa có bản ghi mở sổ đầu kỳ nào trong hệ thống.
              </p>
            )}

            {reconcileData ? (
              <div className="rounded-xl border border-border bg-surface-subtle/40 p-3.5">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span className="font-semibold text-on-surface">
                    Kiểm tra phương trình kế toán kho theo thời gian thực
                  </span>
                  <div className="flex flex-wrap gap-1.5">
                    <Badge
                      variant={
                        reconcileData.equation_all_balanced ? "success" : "danger"
                      }
                    >
                      {reconcileData.equation_all_balanced
                        ? "Khớp phương trình mở + phát sinh"
                        : "Lệch phương trình sổ"}
                    </Badge>
                    <Badge
                      variant={
                        reconcileData.in_transit_symmetrical ? "success" : "danger"
                      }
                    >
                      {reconcileData.in_transit_symmetrical
                        ? "Cân bằng hàng đi đường"
                        : "Lệch hàng đi đường"}
                    </Badge>
                    <Badge
                      variant={
                        reconcileData.legacy_inventory_items_match
                          ? "success"
                          : "warning"
                      }
                    >
                      {reconcileData.legacy_inventory_items_match
                        ? "Khớp danh mục sản phẩm"
                        : "Chưa đồng bộ danh mục"}
                    </Badge>
                  </div>
                </div>
                <p className="mt-2 text-text-secondary tabular-nums">
                  Mở sổ:{" "}
                  <strong className="text-on-surface">
                    {formatNumberVi(reconcileData.total_opening_units)}
                  </strong>{" "}
                  · Phát sinh ròng:{" "}
                  <strong className="text-on-surface">
                    {formatSignedDeltaVi(reconcileData.total_posted_net_units)}
                  </strong>{" "}
                  · Tồn tại quầy:{" "}
                  <strong className="text-on-surface">
                    {formatNumberVi(reconcileData.total_on_hand_units)}
                  </strong>{" "}
                  · Đang chuyển:{" "}
                  <strong className="text-on-surface">
                    {formatNumberVi(reconcileData.total_inbound_in_transit_units)}
                  </strong>{" "}
                  · Tổng sở hữu:{" "}
                  <strong className="text-on-surface">
                    {formatNumberVi(reconcileData.total_owned_units)}
                  </strong>
                </p>
              </div>
            ) : null}
          </CardContent>
        </Card>
      </section>
    </div>
  );
}
