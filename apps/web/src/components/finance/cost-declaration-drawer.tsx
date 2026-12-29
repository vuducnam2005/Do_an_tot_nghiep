"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { FileCheck2, RefreshCw, Undo2, X } from "lucide-react";
import { getCostDeclarationProblem } from "@/components/finance/cost-declaration-helpers";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { useDialogA11y } from "@/lib/a11y/use-dialog-a11y";
import { createCostDeclaration, fetchCostDeclarations, voidCostDeclaration } from "@/lib/api/client";
import { formatCurrency, formatDateTimeVi, formatDateVi, formatNumberVi } from "@/lib/formatters/retail";
import { formatUserFacingError } from "@/lib/plain-language";
import { createClientActionKey } from "@/lib/utils";
import type { CostDeclarationItem, ProductCostDeclarationsResponse } from "@/types/finance";

const FIELD =
  "h-9 w-full rounded-lg border border-border-strong bg-surface px-2.5 text-xs text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary";
const LABEL = "block space-y-1 font-medium text-text-secondary";

interface CostDeclarationDrawerProps {
  productId: string;
  /** Cửa hàng của dòng vừa bấm; các nơi khác để người dùng tự chọn. */
  locationId: string;
  canDeclare: boolean;
  onClose: () => void;
  onChanged: () => void;
}

/** Khai giá vốn theo chứng từ cho hàng đang tồn chưa có giá, và xem lại các phiếu đã khai của mặt hàng. */
export function CostDeclarationDrawer({ productId, locationId, canDeclare, onClose, onChanged }: CostDeclarationDrawerProps) {
  const [data, setData] = useState<ProductCostDeclarationsResponse | null>(null);
  const [loadError, setLoadError] = useState("");
  const [quantities, setQuantities] = useState<Record<string, string>>({});
  const [unitCost, setUnitCost] = useState("");
  const [evidence, setEvidence] = useState("");
  const [evidenceDate, setEvidenceDate] = useState("");
  const [reason, setReason] = useState("");
  const [undoing, setUndoing] = useState<string | null>(null);
  const [undoReason, setUndoReason] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [message, setMessage] = useState("");
  const keyRef = useRef<string | null>(null);
  const panelRef = useRef<HTMLDivElement | null>(null);
  useDialogA11y(true, onClose, panelRef);

  const load = useCallback(
    async (signal?: AbortSignal) => {
      setLoadError("");
      try {
        const next = await fetchCostDeclarations(productId, signal);
        if (signal?.aborted) return;
        setData(next);
        setQuantities(
          Object.fromEntries(
            next.locations
              .filter((l) => l.location_id === locationId)
              .map((l) => [l.location_id, String(l.uncosted_quantity)]),
          ),
        );
      } catch (err) {
        if (!signal?.aborted) setLoadError(formatUserFacingError(err, "Không tải được số tồn chưa có giá vốn."));
      }
    },
    [productId, locationId],
  );

  useEffect(() => {
    const controller = new AbortController();
    const timer = window.setTimeout(() => void load(controller.signal), 0);
    return () => {
      window.clearTimeout(timer);
      controller.abort();
    };
  }, [load]);

  /** Sửa bất kỳ ô nào là một phiếu khác, nên cần mã gửi mới. */
  const edit = (change: () => void) => {
    keyRef.current = null;
    setError("");
    setMessage("");
    change();
  };

  const run = async (action: () => Promise<CostDeclarationItem>, done: (item: CostDeclarationItem) => string) => {
    if (busy) return;
    setBusy(true);
    setError("");
    setMessage("");
    try {
      const item = await action();
      keyRef.current = null;
      setMessage(done(item));
      setUndoing(null);
      setUndoReason("");
      onChanged();
      await load();
    } catch (err) {
      setError(formatUserFacingError(err, "Chưa ghi được. Vui lòng thử lại."));
    } finally {
      setBusy(false);
    }
  };

  const chosen = (data?.locations ?? [])
    .filter((l) => quantities[l.location_id] !== undefined)
    .map((l) => ({ ...l, quantity: Number(quantities[l.location_id]) }));
  const units = chosen.reduce((sum, l) => sum + (Number.isInteger(l.quantity) ? l.quantity : 0), 0);
  const cost = Number(unitCost);

  const submit = () => {
    const problem = getCostDeclarationProblem({ unitCost, evidence, evidenceDate, reason, lines: chosen });
    if (problem) {
      setError(problem);
      return;
    }
    // Bấm lại sau khi mất mạng thì vẫn là một phiếu.
    keyRef.current ??= createClientActionKey("khai-gia-von");
    const key = keyRef.current;
    void run(
      () =>
        createCostDeclaration({
          product_id: productId,
          unit_cost: unitCost.trim(),
          evidence_reference: evidence.trim(),
          evidence_date: evidenceDate,
          reason: reason.trim(),
          lines: chosen.map((l) => ({ location_id: l.location_id, quantity: l.quantity })),
          idempotency_key: key,
        }),
      (item) => {
        setUnitCost("");
        setEvidence("");
        setEvidenceDate("");
        setReason("");
        return `Đã ghi phiếu ${item.declaration_code}.`;
      },
    );
  };

  return (
    <div
      className="fixed inset-0 z-50 flex justify-end bg-slate-950/45 backdrop-blur-[1px]"
      role="dialog"
      aria-modal="true"
      aria-labelledby="cost-declaration-title"
      data-testid="cost-declaration-drawer"
      onClick={(event) => {
        if (event.target === event.currentTarget && !busy) onClose();
      }}
    >
      <div ref={panelRef} tabIndex={-1} className="flex h-full w-full max-w-xl flex-col bg-surface shadow-xl">
        <header className="flex items-start justify-between gap-3 border-b border-border p-4">
          <div className="min-w-0">
            <h2 id="cost-declaration-title" className="text-base font-semibold text-on-surface">
              Giá vốn hàng đang tồn
            </h2>
            <p className="mt-0.5 text-xs text-text-secondary">{data?.product_name ?? "Đang tải mặt hàng"}</p>
          </div>
          <Button type="button" variant="ghost" size="sm" onClick={onClose} disabled={busy} aria-label="Đóng">
            <X className="h-4 w-4" aria-hidden="true" />
          </Button>
        </header>

        <div className="flex-1 space-y-4 overflow-y-auto p-4 text-xs">
          {loadError ? (
            <div role="alert" className="rounded-lg border border-danger-border bg-danger-bg p-3 text-danger-text">
              <p>{loadError}</p>
              <Button type="button" variant="outline" size="sm" className="mt-2" onClick={() => void load()}>
                <RefreshCw className="h-4 w-4" aria-hidden="true" />
                <span>Thử lại</span>
              </Button>
            </div>
          ) : !data ? (
            <Skeleton className="h-64 w-full rounded-xl" />
          ) : (
            <>
              {data.locations.length === 0 ? (
                <p className="rounded-lg border border-success-border bg-success-bg p-3 text-success-text">
                  Toàn bộ hàng đang tồn của mặt hàng này đã có giá vốn.
                </p>
              ) : canDeclare ? (
                <form
                  noValidate
                  className="space-y-3"
                  onSubmit={(event) => {
                    event.preventDefault();
                    submit();
                  }}
                >
                  <p className="text-text-secondary">
                    Nhập giá trên hóa đơn hoặc phiếu nhập cũ. Số tồn và các đơn đã bán giữ nguyên; đơn bán sau này sẽ tính lãi
                    theo giá này.
                  </p>

                  <fieldset className="space-y-2" disabled={busy}>
                    <legend className="font-medium text-text-secondary">Nơi còn hàng chưa có giá vốn</legend>
                    {data.locations.map((loc) => {
                      const picked = quantities[loc.location_id] !== undefined;
                      return (
                        <div
                          key={loc.location_id}
                          className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-border px-3 py-2"
                        >
                          <label className="flex min-w-0 items-center gap-2 text-on-surface">
                            <input
                              type="checkbox"
                              checked={picked}
                              className="h-4 w-4 accent-primary"
                              onChange={() =>
                                edit(() =>
                                  setQuantities((now) => {
                                    const next = { ...now };
                                    if (picked) delete next[loc.location_id];
                                    else next[loc.location_id] = String(loc.uncosted_quantity);
                                    return next;
                                  }),
                                )
                              }
                            />
                            <span className="font-medium">{loc.location_name}</span>
                          </label>
                          <span className="flex items-center gap-1.5 text-text-secondary tabular-nums">
                            <input
                              type="number"
                              inputMode="numeric"
                              min={1}
                              max={loc.uncosted_quantity}
                              value={quantities[loc.location_id] ?? ""}
                              disabled={!picked}
                              aria-label={`Số lượng có chứng từ tại ${loc.location_name}`}
                              onChange={(e) => {
                                const value = e.target.value;
                                edit(() => setQuantities((now) => ({ ...now, [loc.location_id]: value })));
                              }}
                              className={`${FIELD} w-24 text-right tabular-nums disabled:opacity-50`}
                            />
                            <span className="whitespace-nowrap">
                              / {formatNumberVi(loc.uncosted_quantity)} {data.base_unit}
                            </span>
                          </span>
                        </div>
                      );
                    })}
                  </fieldset>

                  <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                    <label className={LABEL}>
                      <span>Giá vốn mỗi {data.base_unit} (₫)</span>
                      <input
                        type="number"
                        inputMode="decimal"
                        min={0}
                        step="any"
                        value={unitCost}
                        disabled={busy}
                        onChange={(e) => edit(() => setUnitCost(e.target.value))}
                        className={`${FIELD} tabular-nums`}
                        data-testid="cost-declaration-unit-cost"
                      />
                    </label>
                    <label className={LABEL}>
                      <span>Ngày chứng từ</span>
                      <input
                        type="date"
                        value={evidenceDate}
                        disabled={busy}
                        onChange={(e) => edit(() => setEvidenceDate(e.target.value))}
                        className={FIELD}
                        data-testid="cost-declaration-date"
                      />
                    </label>
                    <label className={LABEL}>
                      <span>Số hóa đơn hoặc phiếu nhập</span>
                      <input
                        type="text"
                        maxLength={120}
                        value={evidence}
                        disabled={busy}
                        onChange={(e) => edit(() => setEvidence(e.target.value))}
                        className={FIELD}
                        data-testid="cost-declaration-evidence"
                      />
                    </label>
                    <label className={LABEL}>
                      <span>Lý do khai</span>
                      <input
                        type="text"
                        maxLength={300}
                        value={reason}
                        disabled={busy}
                        onChange={(e) => edit(() => setReason(e.target.value))}
                        className={FIELD}
                        data-testid="cost-declaration-reason"
                      />
                    </label>
                  </div>

                  <div className="flex flex-wrap items-center justify-between gap-2 border-t border-border pt-3">
                    <p className="text-text-secondary tabular-nums" data-testid="cost-declaration-total">
                      {units > 0 && cost > 0
                        ? `${formatNumberVi(units)} ${data.base_unit}, giá trị ${formatCurrency(Math.round(units * cost), "VND")}`
                        : "Chọn nơi có hàng và nhập giá vốn"}
                    </p>
                    <Button type="submit" variant="primary" size="sm" disabled={busy} data-testid="cost-declaration-submit">
                      <FileCheck2 className="h-4 w-4" aria-hidden="true" />
                      <span>{busy ? "Đang ghi..." : "Khai giá vốn"}</span>
                    </Button>
                  </div>
                </form>
              ) : (
                <p className="rounded-lg border border-border bg-surface-subtle p-3 text-text-secondary">
                  Còn {formatNumberVi(data.locations.reduce((sum, l) => sum + l.uncosted_quantity, 0))} {data.base_unit} chưa có
                  giá vốn. Tài khoản cần quyền điều chỉnh kho để khai giá.
                </p>
              )}

              {error ? (
                <p role="alert" className="rounded-lg border border-danger-border bg-danger-bg p-2.5 text-danger-text">
                  {error}
                </p>
              ) : null}
              {message ? (
                <p role="status" className="rounded-lg border border-success-border bg-success-bg p-2.5 text-success-text">
                  {message}
                </p>
              ) : null}

              {data.declarations.length > 0 ? (
                <section aria-labelledby="cost-declaration-history" className="space-y-2">
                  <h3 id="cost-declaration-history" className="text-sm font-semibold text-on-surface">
                    Phiếu đã khai
                  </h3>
                  <ul className="divide-y divide-border rounded-lg border border-border" data-testid="cost-declaration-history">
                    {data.declarations.map((item) => (
                      <li key={item.declaration_id} className="space-y-2 p-3">
                        <div className="flex flex-wrap items-start justify-between gap-2">
                          <div className="min-w-0 space-y-0.5 text-text-secondary">
                            <p className="flex flex-wrap items-center gap-1.5">
                              <span className="font-mono font-semibold text-on-surface">{item.declaration_code}</span>
                              {item.status === "VOIDED" ? <Badge variant="neutral">Đã hủy</Badge> : null}
                            </p>
                            <p>
                              {item.evidence_reference}, ngày {formatDateVi(item.evidence_date)}
                            </p>
                            <p>{item.lines.map((l) => `${l.location_name}: ${formatNumberVi(l.quantity)}`).join(", ")}</p>
                            <p>Lý do: {item.reason}</p>
                            <p className="text-text-muted tabular-nums">
                              {item.created_by ?? "Không rõ người khai"}, {formatDateTimeVi(item.created_at)}
                            </p>
                            {item.status === "VOIDED" ? (
                              <p>
                                Hủy bởi {item.voided_by ?? "không rõ"}: {item.void_reason}
                              </p>
                            ) : null}
                          </div>
                          <div className="flex items-center gap-2">
                            <strong
                              className={
                                item.status === "VOIDED"
                                  ? "text-text-muted line-through tabular-nums"
                                  : "text-on-surface tabular-nums"
                              }
                            >
                              {Number(item.unit_cost).toLocaleString("vi-VN", { maximumFractionDigits: 2 })} ₫
                            </strong>
                            {canDeclare && item.status === "POSTED" && !item.covers_other_locations ? (
                              <Button
                                type="button"
                                variant="outline"
                                size="sm"
                                disabled={busy}
                                aria-expanded={undoing === item.declaration_id}
                                onClick={() => {
                                  setError("");
                                  setUndoReason("");
                                  setUndoing((now) => (now === item.declaration_id ? null : item.declaration_id));
                                }}
                              >
                                <Undo2 className="h-4 w-4" aria-hidden="true" />
                                <span>Hủy phiếu</span>
                              </Button>
                            ) : null}
                          </div>
                        </div>
                        {undoing === item.declaration_id ? (
                          <form
                            noValidate
                            className="flex flex-wrap items-end gap-2 rounded-lg bg-surface-subtle p-2.5"
                            onSubmit={(event) => {
                              event.preventDefault();
                              if (undoReason.trim().length < 5) {
                                setError("Vui lòng nhập lý do hủy (tối thiểu 5 ký tự).");
                                return;
                              }
                              void run(
                                () => voidCostDeclaration(item.declaration_id, undoReason.trim()),
                                (next) => `Đã hủy phiếu ${next.declaration_code}.`,
                              );
                            }}
                          >
                            <label className={`${LABEL} min-w-48 flex-1`}>
                              <span>Lý do hủy</span>
                              <input
                                type="text"
                                maxLength={300}
                                value={undoReason}
                                disabled={busy}
                                onChange={(e) => {
                                  setUndoReason(e.target.value);
                                  setError("");
                                }}
                                className={FIELD}
                              />
                            </label>
                            <Button type="submit" variant="outline" size="sm" className="h-9" disabled={busy}>
                              {busy ? "Đang hủy..." : "Xác nhận hủy"}
                            </Button>
                            <p className="w-full text-text-muted">Chỉ hủy được khi hàng này chưa bán, nhập hoặc chuyển sau khi khai.</p>
                          </form>
                        ) : null}
                      </li>
                    ))}
                  </ul>
                </section>
              ) : null}
            </>
          )}
        </div>
      </div>
    </div>
  );
}
