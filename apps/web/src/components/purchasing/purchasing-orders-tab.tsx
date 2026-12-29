"use client";

import { useEffect, useMemo, useState } from "react";
import {
  FilePlus2,
  Package,
  Plus,
  ShoppingCart,
  Trash2,
} from "lucide-react";
import {
  getPaymentSettlementLabelVi,
  getPoStatusMeta,
  previewPurchaseLineConversion,
} from "@/components/purchasing/purchasing-helpers";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { ApiClientError, createPurchaseOrder } from "@/lib/api/client";
import {
  formatCostVnd,
  formatCurrency,
  formatDateVi,
  formatNumberVi,
} from "@/lib/formatters/retail";
import { formatUserFacingError } from "@/lib/plain-language";
import { createClientActionKey } from "@/lib/utils";
import type {
  PurchaseOrderItem,
  PurchasingLocationOption,
  PurchasingProductOption,
  SupplierItem,
  SupplierProductTermItem,
} from "@/types/purchasing";

interface PoLineDraft {
  product_id: string;
  ordered_purchase_qty: string;
  po_unit_price_purchase: string;
  line_note: string;
}

interface PurchasingOrdersTabProps {
  orders: PurchaseOrderItem[];
  suppliers: SupplierItem[];
  terms: SupplierProductTermItem[];
  locations: PurchasingLocationOption[];
  products: PurchasingProductOption[];
  canWrite: boolean;
  openCreateNonce?: number;
  statusFilter: string;
  locationFilter: string;
  supplierFilter: string;
  onStatusFilterChange: (value: string) => void;
  onLocationFilterChange: (value: string) => void;
  onSupplierFilterChange: (value: string) => void;
  onOpenOrder: (poId: string) => void;
  onCreatedOrder: (
    messageVi: string,
    created: PurchaseOrderItem,
  ) => Promise<void> | void;
}

export function PurchasingOrdersTab({
  orders,
  suppliers,
  terms,
  locations,
  products,
  canWrite,
  openCreateNonce = 0,
  statusFilter,
  locationFilter,
  supplierFilter,
  onStatusFilterChange,
  onLocationFilterChange,
  onSupplierFilterChange,
  onOpenOrder,
  onCreatedOrder,
}: PurchasingOrdersTabProps) {
  const [showCreateForm, setShowCreateForm] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [formError, setFormError] = useState<string | null>(null);

  useEffect(() => {
    if (openCreateNonce <= 0 || !canWrite) {
      return;
    }
    const timer = window.setTimeout(() => {
      setShowCreateForm(true);
      setFormError(null);
    }, 0);
    return () => window.clearTimeout(timer);
  }, [openCreateNonce, canWrite]);

  const activeSuppliers = useMemo(
    () => suppliers.filter((s) => s.status === "ACTIVE"),
    [suppliers],
  );
  const receivingLocations = useMemo(
    () => locations.filter((l) => l.location_type !== "UNKNOWN"),
    [locations],
  );

  const [supplierId, setSupplierId] = useState("");
  const [destinationLocationId, setDestinationLocationId] = useState("");
  const [expectedDeliveryDate, setExpectedDeliveryDate] = useState("");
  const [note, setNote] = useState("");
  const [lineDrafts, setLineDrafts] = useState<PoLineDraft[]>([
    {
      product_id: "",
      ordered_purchase_qty: "1",
      po_unit_price_purchase: "",
      line_note: "",
    },
  ]);

  const effectiveSupplierId =
    supplierId || activeSuppliers[0]?.supplier_id || "";
  const effectiveLocationId =
    destinationLocationId ||
    receivingLocations[0]?.location_id ||
    locations[0]?.location_id ||
    "";

  const termsByProductForSupplier = useMemo(() => {
    const map = new Map<string, SupplierProductTermItem>();
    for (const t of terms) {
      if (t.supplier_id === effectiveSupplierId && t.is_active) {
        map.set(t.external_product_id, t);
      }
    }
    return map;
  }, [terms, effectiveSupplierId]);

  const productByCode = useMemo(() => {
    const map = new Map<string, PurchasingProductOption>();
    for (const p of products) {
      map.set(p.external_product_id, p);
    }
    return map;
  }, [products]);

  const filteredOrders = useMemo(() => {
    return orders.filter((po) => {
      if (statusFilter === "OVERDUE" && !po.is_overdue) {
        return false;
      }
      if (
        statusFilter &&
        statusFilter !== "ALL" &&
        statusFilter !== "OVERDUE" &&
        po.status !== statusFilter
      ) {
        return false;
      }
      if (
        locationFilter &&
        po.destination_location_id !== locationFilter
      ) {
        return false;
      }
      if (supplierFilter && po.supplier_id !== supplierFilter) {
        return false;
      }
      return true;
    });
  }, [orders, statusFilter, locationFilter, supplierFilter]);

  async function handleCreatePo(e: React.FormEvent) {
    e.preventDefault();
    if (!effectiveSupplierId || !effectiveLocationId) {
      setFormError("Vui lòng chọn nhà cung cấp và kho nhận hàng.");
      return;
    }

    const normalizedLines = lineDrafts
      .filter((l) => l.product_id.trim().length > 0)
      .map((l) => ({
        product_id: l.product_id.trim(),
        ordered_purchase_qty: Math.max(
          1,
          Math.trunc(Number(l.ordered_purchase_qty || "1")),
        ),
        po_unit_price_purchase: l.po_unit_price_purchase.trim() || null,
        line_note: l.line_note.trim() || null,
      }));

    if (normalizedLines.length === 0) {
      setFormError("Vui lòng thêm ít nhất một mặt hàng vào đơn mua.");
      return;
    }

    setSubmitting(true);
    setFormError(null);
    try {
      const created = await createPurchaseOrder({
        supplier_id: effectiveSupplierId,
        destination_location_id: effectiveLocationId,
        expected_delivery_date: expectedDeliveryDate.trim() || null,
        note: note.trim() || null,
        idempotency_key: createClientActionKey("po-new"),
        lines: normalizedLines,
      });
      setShowCreateForm(false);
      setNote("");
      setExpectedDeliveryDate("");
      setLineDrafts([
        {
          product_id: "",
          ordered_purchase_qty: "1",
          po_unit_price_purchase: "",
          line_note: "",
        },
      ]);
      await onCreatedOrder(
        `Đã tạo đơn mua nháp ${created.po_code}.`,
        created,
      );
    } catch (err) {
      setFormError(
        err instanceof ApiClientError
          ? formatUserFacingError(err.message)
          : "Không thể tạo đơn mua hàng. Vui lòng kiểm tra lại dữ liệu.",
      );
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <div className="space-y-4">
      {/* Filter Bar & Action Trigger */}
      <div className="flex flex-col gap-2.5 lg:flex-row lg:items-center lg:justify-between">
        <div className="grid flex-1 grid-cols-1 items-center gap-2.5 sm:grid-cols-3">
          <select
            value={statusFilter}
            onChange={(e) => onStatusFilterChange(e.target.value)}
            aria-label="Lọc theo trạng thái đơn mua"
            className="h-9 rounded-lg border border-border-strong bg-surface px-3 text-sm text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
            data-testid="po-status-filter"
          >
            <option value="ALL">Tất cả trạng thái đơn</option>
            <option value="DRAFT">Bản nháp</option>
            <option value="SUBMITTED">Chờ duyệt đặt</option>
            <option value="APPROVED">Đã duyệt đặt</option>
            <option value="PARTIALLY_RECEIVED">Nhận một phần</option>
            <option value="RECEIVED">Đã nhận đủ</option>
            <option value="CLOSED">Đã đóng phần thiếu</option>
            <option value="CANCELLED">Đã hủy</option>
            <option value="OVERDUE">Đơn quá hạn giao</option>
          </select>

          <select
            value={locationFilter}
            onChange={(e) => onLocationFilterChange(e.target.value)}
            aria-label="Lọc theo kho nhận"
            className="h-9 rounded-lg border border-border-strong bg-surface px-3 text-sm text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
            data-testid="po-location-filter"
          >
            <option value="">Tất cả kho nhận</option>
            {receivingLocations.map((loc) => (
              <option key={loc.location_id} value={loc.location_id}>
                {loc.location_name}
              </option>
            ))}
          </select>

          <select
            value={supplierFilter}
            onChange={(e) => onSupplierFilterChange(e.target.value)}
            aria-label="Lọc theo nhà cung cấp"
            className="h-9 rounded-lg border border-border-strong bg-surface px-3 text-sm text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
            data-testid="po-supplier-filter"
          >
            <option value="">Tất cả nhà cung cấp</option>
            {suppliers.map((sup) => (
              <option key={sup.supplier_id} value={sup.supplier_id}>
                {sup.supplier_name}
              </option>
            ))}
          </select>
        </div>

        {canWrite ? (
          <Button
            type="button"
            size="md"
            variant={showCreateForm ? "outline" : "primary"}
            onClick={() => {
              setShowCreateForm((prev) => !prev);
              setFormError(null);
            }}
            data-testid="po-open-create-btn"
          >
            <FilePlus2 className="h-4 w-4" aria-hidden="true" />
            <span>{showCreateForm ? "Đóng biểu mẫu" : "Tạo đơn mua mới"}</span>
          </Button>
        ) : null}
      </div>

      {/* Create PO Form */}
      {showCreateForm && canWrite ? (
        <form
          onSubmit={(e) => void handleCreatePo(e)}
          className="space-y-4 rounded-xl border border-primary/30 bg-surface-subtle/70 p-4"
          data-testid="po-create-form"
        >
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h2 className="text-sm font-semibold text-on-surface">
              Lập đơn mua hàng mới (bản nháp)
            </h2>
            <span className="text-xs text-text-muted">
              Hệ thống kiểm tra mức đặt tối thiểu, bội số đặt và quy đổi sang đơn
              vị cơ sở khi lưu.
            </span>
          </div>

          {formError ? (
            <div
              role="alert"
              className="rounded-lg border border-danger-border bg-danger-bg/60 px-3 py-2 text-xs font-medium text-danger-text"
              data-testid="po-create-error"
            >
              {formError}
            </div>
          ) : null}

          <div className="grid grid-cols-1 gap-3 md:grid-cols-4">
            <label className="space-y-1 text-xs">
              <span className="font-medium text-text-secondary">
                Nhà cung cấp
              </span>
              <select
                required
                value={effectiveSupplierId}
                onChange={(e) => setSupplierId(e.target.value)}
                className="w-full rounded-lg border border-border bg-surface px-3 py-2 text-sm text-on-surface"
                data-testid="po-create-supplier"
              >
                {activeSuppliers.length === 0 ? (
                  <option value="">Chưa có nhà cung cấp đang hợp tác</option>
                ) : (
                  activeSuppliers.map((s) => (
                    <option key={s.supplier_id} value={s.supplier_id}>
                      {s.supplier_name} ({s.supplier_code})
                    </option>
                  ))
                )}
              </select>
            </label>

            <label className="space-y-1 text-xs">
              <span className="font-medium text-text-secondary">
                Kho nhận hàng
              </span>
              <select
                required
                value={effectiveLocationId}
                onChange={(e) => setDestinationLocationId(e.target.value)}
                className="w-full rounded-lg border border-border bg-surface px-3 py-2 text-sm text-on-surface"
                data-testid="po-create-location"
              >
                {receivingLocations.map((loc) => (
                  <option key={loc.location_id} value={loc.location_id}>
                    {loc.location_name}
                  </option>
                ))}
              </select>
            </label>

            <label className="space-y-1 text-xs">
              <span className="font-medium text-text-secondary">
                Ngày giao dự kiến (tùy chọn)
              </span>
              <input
                type="date"
                value={expectedDeliveryDate}
                onChange={(e) => setExpectedDeliveryDate(e.target.value)}
                className="w-full rounded-lg border border-border bg-surface px-3 py-2 text-sm text-on-surface"
                data-testid="po-create-expected-date"
              />
            </label>

            <label className="space-y-1 text-xs">
              <span className="font-medium text-text-secondary">Ghi chú</span>
              <input
                type="text"
                value={note}
                onChange={(e) => setNote(e.target.value)}
                placeholder="Ghi chú giao nhận..."
                className="w-full rounded-lg border border-border bg-surface px-3 py-2 text-sm text-on-surface"
                data-testid="po-create-note"
              />
            </label>
          </div>

          <div className="space-y-2">
            <div className="flex items-center justify-between">
              <span className="text-xs font-semibold text-on-surface">
                Danh sách mặt hàng đặt mua
              </span>
              <Button
                type="button"
                size="sm"
                variant="outline"
                onClick={() =>
                  setLineDrafts((prev) => [
                    ...prev,
                    {
                      product_id: "",
                      ordered_purchase_qty: "1",
                      po_unit_price_purchase: "",
                      line_note: "",
                    },
                  ])
                }
                data-testid="po-add-line-btn"
              >
                <Plus className="h-3.5 w-3.5" aria-hidden="true" />
                <span>Thêm dòng hàng</span>
              </Button>
            </div>

            {lineDrafts.map((line, index) => {
              const prod = productByCode.get(line.product_id);
              const term = termsByProductForSupplier.get(line.product_id);
              const factor =
                term?.unit_conversion_factor ??
                prod?.default_conversion_factor ??
                1;
              const unitPrice = Number(
                line.po_unit_price_purchase ||
                  term?.contract_unit_price ||
                  prod?.reference_cost_price ||
                  "0",
              );
              const preview = previewPurchaseLineConversion({
                orderedPurchaseQty: Number(line.ordered_purchase_qty || "0"),
                conversionFactor: factor,
                unitPricePurchase: unitPrice,
                moqPurchaseUnits: term?.moq_purchase_units ?? 1,
                orderMultiplePurchaseUnits:
                  term?.order_multiple_purchase_units ?? 1,
              });
              const purchaseUnitName =
                term?.purchase_unit ??
                prod?.default_purchase_unit ??
                prod?.base_unit ??
                "đơn vị";
              const baseUnitName =
                term?.base_stock_unit ?? prod?.base_unit ?? "đơn vị";

              return (
                <div
                  key={`line-${index}`}
                  className="space-y-2 rounded-lg border border-border bg-surface p-3 text-xs"
                >
                  <div className="grid grid-cols-1 gap-2.5 md:grid-cols-12">
                    <div className="md:col-span-5">
                      <label className="space-y-1">
                        <span className="text-[11px] text-text-muted">
                          Mặt hàng
                        </span>
                        <select
                          required
                          value={line.product_id}
                          onChange={(e) => {
                            const chosen = e.target.value;
                            const matchedTerm =
                              termsByProductForSupplier.get(chosen);
                            setLineDrafts((prev) =>
                              prev.map((row, idx) =>
                                idx === index
                                  ? {
                                      ...row,
                                      product_id: chosen,
                                      ordered_purchase_qty: matchedTerm
                                        ? String(
                                            matchedTerm.moq_purchase_units,
                                          )
                                        : row.ordered_purchase_qty,
                                      po_unit_price_purchase: matchedTerm
                                        ? (matchedTerm.contract_unit_price ?? "")
                                        : "",
                                    }
                                  : row,
                              ),
                            );
                          }}
                          className="w-full rounded border border-border bg-surface px-2.5 py-2 text-sm text-on-surface"
                          data-testid={`po-line-product-${index}`}
                        >
                          <option value="">Chọn mặt hàng...</option>
                          {products.map((p) => {
                            const hasTerm = termsByProductForSupplier.has(
                              p.external_product_id,
                            );
                            return (
                              <option
                                key={p.product_id}
                                value={p.external_product_id}
                              >
                                {p.product_name} ({p.product_code || p.external_product_id})
                                {hasTerm ? " · Có điều khoản nhà cung cấp" : ""}
                              </option>
                            );
                          })}
                        </select>
                      </label>
                    </div>

                    <div className="md:col-span-3">
                      <label className="space-y-1">
                        <span className="text-[11px] text-text-muted">
                          Số lượng đặt ({purchaseUnitName})
                        </span>
                        <input
                          type="number"
                          min={1}
                          required
                          value={line.ordered_purchase_qty}
                          onChange={(e) =>
                            setLineDrafts((prev) =>
                              prev.map((row, idx) =>
                                idx === index
                                  ? {
                                      ...row,
                                      ordered_purchase_qty: e.target.value,
                                    }
                                  : row,
                              ),
                            )
                          }
                          className="w-full rounded border border-border bg-surface px-2.5 py-2 text-sm text-on-surface tabular-nums"
                          data-testid={`po-line-qty-${index}`}
                        />
                      </label>
                    </div>

                    <div className="md:col-span-3">
                      <label className="space-y-1">
                        <span className="text-[11px] text-text-muted">
                          Đơn giá đặt ({purchaseUnitName})
                        </span>
                        <input
                          type="number"
                          min={0}
                          step="100"
                          value={line.po_unit_price_purchase}
                          onChange={(e) =>
                            setLineDrafts((prev) =>
                              prev.map((row, idx) =>
                                idx === index
                                  ? {
                                      ...row,
                                      po_unit_price_purchase: e.target.value,
                                    }
                                  : row,
                              ),
                            )
                          }
                          placeholder={
                            term
                              ? (term.contract_unit_price ?? undefined)
                              : "Tự động theo điều khoản"
                          }
                          className="w-full rounded border border-border bg-surface px-2.5 py-2 text-sm text-on-surface tabular-nums"
                          data-testid={`po-line-price-${index}`}
                        />
                      </label>
                    </div>

                    <div className="flex items-end justify-end md:col-span-1">
                      {lineDrafts.length > 1 ? (
                        <Button
                          type="button"
                          size="icon"
                          variant="ghost"
                          aria-label="Xóa dòng mặt hàng"
                          onClick={() =>
                            setLineDrafts((prev) =>
                              prev.filter((_, idx) => idx !== index),
                            )
                          }
                        >
                          <Trash2 className="h-4 w-4 text-danger-text" aria-hidden="true" />
                        </Button>
                      ) : null}
                    </div>
                  </div>

                  {line.product_id ? (
                    <div className="flex flex-wrap items-center justify-between gap-2 text-[11px] text-text-secondary">
                      <span>
                        Quy đổi:{" "}
                        <strong className="text-on-surface tabular-nums">
                          {formatNumberVi(preview.orderedBaseQty)}{" "}
                          {baseUnitName}
                        </strong>{" "}
                        (1 {purchaseUnitName} = {formatNumberVi(factor)}{" "}
                        {baseUnitName})
                        {term
                          ? ` · Tối thiểu ${formatNumberVi(term.moq_purchase_units)} · Bội số ${formatNumberVi(term.order_multiple_purchase_units)}`
                          : ""}
                      </span>
                      <span className="font-mono font-semibold text-on-surface tabular-nums">
                        Thành tiền:{" "}
                        {formatCurrency(preview.lineOrderedAmount, "VND")}
                      </span>
                    </div>
                  ) : null}
                  {line.product_id && preview.validationErrorVi ? (
                    <p className="text-[11px] font-medium text-warning-text">
                      {preview.validationErrorVi}
                    </p>
                  ) : null}
                </div>
              );
            })}
          </div>

          <div className="flex justify-end gap-2">
            <Button
              type="button"
              size="sm"
              variant="outline"
              onClick={() => setShowCreateForm(false)}
            >
              Hủy
            </Button>
            <Button
              type="submit"
              size="sm"
              disabled={submitting || activeSuppliers.length === 0}
              data-testid="po-create-submit-btn"
            >
              <Package className="h-4 w-4" aria-hidden="true" />
              <span>Lưu đơn mua nháp</span>
            </Button>
          </div>
        </form>
      ) : null}

      {/* Orders Table / Empty State */}
      {filteredOrders.length === 0 ? (
        <div className="flex flex-col items-center justify-center rounded-xl border border-dashed border-border px-6 py-12 text-center">
          <ShoppingCart className="h-9 w-9 text-text-muted" aria-hidden="true" />
          <p className="mt-3 text-sm font-semibold text-on-surface">
            Chưa có đơn mua hàng phù hợp với bộ lọc
          </p>
          <p className="mt-1 text-xs text-text-secondary">
            Thử đổi bộ lọc trạng thái hoặc tạo đơn mua mới từ nhà cung cấp đã
            thiết lập điều khoản.
          </p>
        </div>
      ) : (
        <>
          <div className="hidden overflow-x-auto md:block">
            <table
              className="min-w-full divide-y divide-border text-left text-sm"
              data-testid="po-orders-table"
            >
              <thead className="bg-surface-subtle text-xs font-semibold text-text-secondary">
                <tr>
                  <th className="px-3 py-3">Mã đơn mua</th>
                  <th className="px-3 py-3">Nhà cung cấp &amp; kho nhận</th>
                  <th className="px-3 py-3">Ngày giao dự kiến</th>
                  <th className="px-3 py-3 text-right">Đã nhận / Đặt</th>
                  <th className="px-3 py-3 text-right">Giá trị đặt</th>
                  <th className="px-3 py-3">Trạng thái</th>
                  <th className="px-3 py-3">Thanh toán</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-border">
                {filteredOrders.map((po) => {
                  const stMeta = getPoStatusMeta(po.status);
                  return (
                    <tr
                      key={po.purchase_order_id}
                      onClick={() => onOpenOrder(po.purchase_order_id)}
                      className="cursor-pointer transition-colors hover:bg-neutral/70"
                      data-testid={`po-row-${po.po_code}`}
                    >
                      <td className="px-3 py-3">
                        <p className="font-mono font-semibold text-primary">
                          {po.po_code}
                        </p>
                        <p className="text-xs text-text-muted">
                          {formatDateVi(po.order_date)}
                        </p>
                      </td>
                      <td className="px-3 py-3">
                        <p className="font-medium text-on-surface">
                          {po.supplier_name}
                        </p>
                        <p className="text-xs text-text-muted">
                          Kho: {po.destination_location_name}
                        </p>
                      </td>
                      <td className="px-3 py-3 text-xs tabular-nums whitespace-nowrap">
                        <p className="text-on-surface">
                          {formatDateVi(po.expected_delivery_date)}
                        </p>
                        {po.is_overdue ? (
                          <Badge variant="danger" className="mt-1 whitespace-nowrap">
                            Quá hạn {formatNumberVi(po.days_overdue)} ngày
                          </Badge>
                        ) : null}
                      </td>
                      <td className="px-3 py-3 text-right font-mono tabular-nums whitespace-nowrap">
                        <span className="font-semibold text-on-surface">
                          {formatNumberVi(po.total_received_base_units)}
                        </span>{" "}
                        / {formatNumberVi(po.total_ordered_base_units)}
                      </td>
                      <td className="px-3 py-3 text-right font-mono font-semibold text-on-surface tabular-nums whitespace-nowrap">
                        {formatCostVnd(po.total_ordered_amount)}
                      </td>
                      <td className="px-3 py-3 whitespace-nowrap">
                        <Badge variant={stMeta.variant} className="whitespace-nowrap">
                          {stMeta.label}
                        </Badge>
                      </td>
                      <td className="px-3 py-3 text-xs whitespace-nowrap text-text-muted">
                        {getPaymentSettlementLabelVi(
                          po.payment_settlement_status,
                        )}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>

          <div className="space-y-2.5 md:hidden">
            {filteredOrders.map((po) => {
              const stMeta = getPoStatusMeta(po.status);
              return (
                <button
                  key={po.purchase_order_id}
                  type="button"
                  onClick={() => onOpenOrder(po.purchase_order_id)}
                  className="w-full rounded-xl border border-border bg-surface p-3.5 text-left transition-colors hover:bg-neutral"
                >
                  <div className="flex items-start justify-between gap-2">
                    <div className="min-w-0">
                      <p className="font-mono text-xs font-semibold text-primary">
                        {po.po_code}
                      </p>
                      <p className="truncate font-semibold text-on-surface">
                        {po.supplier_name}
                      </p>
                      <p className="text-xs text-text-muted">
                        {po.destination_location_name}
                      </p>
                    </div>
                    <Badge variant={stMeta.variant}>{stMeta.label}</Badge>
                  </div>
                  <div className="mt-2.5 grid grid-cols-2 gap-2 text-xs tabular-nums">
                    <div>
                      <p className="text-text-muted">Đã nhận / Đặt</p>
                      <p className="font-mono font-semibold text-on-surface">
                        {formatNumberVi(po.total_received_base_units)} /{" "}
                        {formatNumberVi(po.total_ordered_base_units)}
                      </p>
                    </div>
                    <div className="text-right">
                      <p className="text-text-muted">Giá trị đặt</p>
                      <p className="font-mono font-semibold text-on-surface">
                        {formatCostVnd(po.total_ordered_amount)}
                      </p>
                    </div>
                  </div>
                </button>
              );
            })}
          </div>
        </>
      )}
    </div>
  );
}
