"use client";

import { useState } from "react";
import { Building2, FileText, Plus, Star } from "lucide-react";
import { getSupplierStatusMeta } from "@/components/purchasing/purchasing-helpers";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  ApiClientError,
  createSupplier,
  createSupplierTerm,
} from "@/lib/api/client";
import {
  formatCostVnd,
  formatCurrency,
  formatNumberVi,
} from "@/lib/formatters/retail";
import { formatUserFacingError } from "@/lib/plain-language";
import type {
  PurchasingProductOption,
  SupplierItem,
  SupplierProductTermItem,
} from "@/types/purchasing";

interface PurchasingSuppliersTermsTabProps {
  suppliers: SupplierItem[];
  terms: SupplierProductTermItem[];
  products: PurchasingProductOption[];
  canWrite: boolean;
  onMutated: (messageVi: string) => Promise<void> | void;
}

export function PurchasingSuppliersTermsTab({
  suppliers,
  terms,
  products,
  canWrite,
  onMutated,
}: PurchasingSuppliersTermsTabProps) {
  const [showSupplierForm, setShowSupplierForm] = useState(false);
  const [showTermForm, setShowTermForm] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);

  const [supCode, setSupCode] = useState("");
  const [supName, setSupName] = useState("");
  const [supPhone, setSupPhone] = useState("");
  const [supLeadDays, setSupLeadDays] = useState("3");

  const [termSupplierId, setTermSupplierId] = useState("");
  const [termProductCode, setTermProductCode] = useState("");
  const [termPurchaseUnit, setTermPurchaseUnit] = useState("Thùng");
  const [termFactor, setTermFactor] = useState("12");
  const [termPrice, setTermPrice] = useState("240000");
  const [termLeadDays, setTermLeadDays] = useState("3");
  const [termMoq, setTermMoq] = useState("1");
  const [termMultiple, setTermMultiple] = useState("1");
  const [termSafetyStock, setTermSafetyStock] = useState("10");
  const [termPreferred, setTermPreferred] = useState(true);

  const effectiveTermSupplierId =
    termSupplierId || suppliers[0]?.supplier_id || "";
  const effectiveTermProductCode =
    termProductCode || products[0]?.external_product_id || "";
  const termBaseUnit =
    products.find((p) => p.external_product_id === effectiveTermProductCode)
      ?.base_unit ?? "Hộp";

  const factorNum = Math.max(1, Math.trunc(Number(termFactor || "1")));
  const priceNum = Math.max(0, Number(termPrice || "0"));
  const baseUnitCostPreview = factorNum > 0 ? priceNum / factorNum : 0;

  async function handleCreateSupplier(e: React.FormEvent) {
    e.preventDefault();
    setSubmitting(true);
    setErrorMessage(null);
    try {
      const created = await createSupplier({
        supplier_code: supCode.trim(),
        supplier_name: supName.trim(),
        phone: supPhone.trim() || null,
        default_lead_time_days: Math.max(
          0,
          Math.trunc(Number(supLeadDays || "3")),
        ),
      });
      setSupCode("");
      setSupName("");
      setSupPhone("");
      setShowSupplierForm(false);
      await onMutated(`Đã thêm nhà cung cấp ${created.supplier_name}.`);
    } catch (err) {
      setErrorMessage(
        err instanceof ApiClientError
          ? formatUserFacingError(err.message)
          : "Không thể tạo nhà cung cấp.",
      );
    } finally {
      setSubmitting(false);
    }
  }

  async function handleCreateTerm(e: React.FormEvent) {
    e.preventDefault();
    if (!effectiveTermSupplierId || !effectiveTermProductCode) {
      setErrorMessage("Vui lòng chọn nhà cung cấp và mặt hàng.");
      return;
    }
    setSubmitting(true);
    setErrorMessage(null);
    try {
      const created = await createSupplierTerm({
        supplier_id: effectiveTermSupplierId,
        product_id: effectiveTermProductCode,
        purchase_unit: termPurchaseUnit.trim() || "Thùng",
        base_stock_unit: termBaseUnit.trim() || "Hộp",
        unit_conversion_factor: factorNum,
        contract_unit_price: priceNum,
        lead_time_days: Math.max(0, Math.trunc(Number(termLeadDays || "0"))),
        moq_purchase_units: Math.max(1, Math.trunc(Number(termMoq || "1"))),
        order_multiple_purchase_units: Math.max(
          1,
          Math.trunc(Number(termMultiple || "1")),
        ),
        safety_stock_units: termSafetyStock.trim()
          ? Math.max(0, Math.trunc(Number(termSafetyStock)))
          : null,
        is_preferred: termPreferred,
      });
      setShowTermForm(false);
      await onMutated(
        `Đã lưu điều khoản cung ứng cho ${created.product_name}.`,
      );
    } catch (err) {
      setErrorMessage(
        err instanceof ApiClientError
          ? formatUserFacingError(err.message)
          : "Không thể lưu điều khoản mặt hàng.",
      );
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <div className="space-y-6">
      {errorMessage ? (
        <div
          role="alert"
          className="rounded-lg border border-danger-border bg-danger-bg/60 px-3.5 py-2.5 text-xs font-medium text-danger-text"
        >
          {errorMessage}
        </div>
      ) : null}

      {/* Suppliers Section */}
      <section aria-label="Danh sách nhà cung cấp" className="space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-2">
            <Building2 className="h-4 w-4 text-primary" aria-hidden="true" />
            <h2 className="text-sm font-semibold text-on-surface">
              Danh bạ nhà cung cấp ({formatNumberVi(suppliers.length)})
            </h2>
          </div>
          {canWrite ? (
            <Button
              type="button"
              size="sm"
              variant={showSupplierForm ? "outline" : "primary"}
              onClick={() => {
                setShowSupplierForm((prev) => !prev);
                setErrorMessage(null);
              }}
              data-testid="sup-open-create-btn"
            >
              <Plus className="h-3.5 w-3.5" aria-hidden="true" />
              <span>
                {showSupplierForm ? "Đóng biểu mẫu" : "Thêm nhà cung cấp"}
              </span>
            </Button>
          ) : null}
        </div>

        {showSupplierForm && canWrite ? (
          <form
            onSubmit={(e) => void handleCreateSupplier(e)}
            className="grid grid-cols-1 gap-3 rounded-xl border border-primary/30 bg-surface-subtle/70 p-4 text-xs sm:grid-cols-4"
            data-testid="sup-create-form"
          >
            <label className="space-y-1">
              <span className="font-medium text-text-secondary">
                Mã nhà cung cấp
              </span>
              <input
                type="text"
                required
                value={supCode}
                onChange={(e) => setSupCode(e.target.value)}
                placeholder="NCC-CAPHE-01"
                className="w-full rounded-lg border border-border bg-surface px-3 py-2 text-sm text-on-surface"
                data-testid="sup-code-input"
              />
            </label>
            <label className="space-y-1 sm:col-span-2">
              <span className="font-medium text-text-secondary">
                Tên nhà cung cấp
              </span>
              <input
                type="text"
                required
                value={supName}
                onChange={(e) => setSupName(e.target.value)}
                placeholder="Công ty TNHH Thực Phẩm Miền Nam"
                className="w-full rounded-lg border border-border bg-surface px-3 py-2 text-sm text-on-surface"
                data-testid="sup-name-input"
              />
            </label>
            <label className="space-y-1">
              <span className="font-medium text-text-secondary">
                Thời gian giao chuẩn (ngày)
              </span>
              <input
                type="number"
                min={0}
                max={365}
                value={supLeadDays}
                onChange={(e) => setSupLeadDays(e.target.value)}
                className="w-full rounded-lg border border-border bg-surface px-3 py-2 text-sm text-on-surface tabular-nums"
              />
            </label>
            <label className="space-y-1 sm:col-span-2">
              <span className="font-medium text-text-secondary">
                Số điện thoại liên hệ
              </span>
              <input
                type="text"
                value={supPhone}
                onChange={(e) => setSupPhone(e.target.value)}
                placeholder="02839998888"
                className="w-full rounded-lg border border-border bg-surface px-3 py-2 text-sm text-on-surface"
              />
            </label>
            <div className="flex items-end justify-end sm:col-span-2">
              <Button
                type="submit"
                size="sm"
                disabled={submitting}
                data-testid="sup-create-submit-btn"
              >
                Lưu nhà cung cấp
              </Button>
            </div>
          </form>
        ) : null}

        {suppliers.length === 0 ? (
          <div className="rounded-xl border border-dashed border-border p-8 text-center text-xs text-text-muted">
            Chưa có hồ sơ nhà cung cấp nào.
          </div>
        ) : (
          <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
            {suppliers.map((sup) => {
              const stMeta = getSupplierStatusMeta(sup.status);
              return (
                <div
                  key={sup.supplier_id}
                  className="rounded-xl border border-border bg-surface p-4 text-xs"
                  data-testid={`sup-card-${sup.supplier_code}`}
                >
                  <div className="flex items-start justify-between gap-2">
                    <div>
                      <p className="font-mono font-semibold text-primary">
                        {sup.supplier_code}
                      </p>
                      <p className="mt-0.5 text-sm font-semibold text-on-surface">
                        {sup.supplier_name}
                      </p>
                    </div>
                    <Badge variant={stMeta.variant}>{stMeta.label}</Badge>
                  </div>
                  <p className="mt-2 text-text-secondary">
                    Giao chuẩn: {formatNumberVi(sup.default_lead_time_days)} ngày ·
                    Điều khoản mặt hàng:{" "}
                    <strong>{formatNumberVi(sup.active_terms_count)}</strong> ·
                    Đơn đang mở:{" "}
                    <strong>{formatNumberVi(sup.open_pos_count)}</strong>
                  </p>
                </div>
              );
            })}
          </div>
        )}
      </section>

      {/* Supplier Terms Section */}
      <section aria-label="Điều khoản cung ứng theo mặt hàng" className="space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-2">
            <FileText className="h-4 w-4 text-primary" aria-hidden="true" />
            <h2 className="text-sm font-semibold text-on-surface">
              Điều khoản cung ứng &amp; quy đổi đơn vị ({formatNumberVi(terms.length)})
            </h2>
          </div>
          {canWrite ? (
            <Button
              type="button"
              size="sm"
              variant={showTermForm ? "outline" : "primary"}
              disabled={suppliers.length === 0 || products.length === 0}
              onClick={() => {
                setShowTermForm((prev) => !prev);
                setErrorMessage(null);
              }}
              data-testid="term-open-create-btn"
            >
              <Plus className="h-3.5 w-3.5" aria-hidden="true" />
              <span>
                {showTermForm ? "Đóng biểu mẫu" : "Gắn điều khoản mặt hàng"}
              </span>
            </Button>
          ) : null}
        </div>

        {showTermForm && canWrite ? (
          <form
            onSubmit={(e) => void handleCreateTerm(e)}
            className="space-y-3 rounded-xl border border-primary/30 bg-surface-subtle/70 p-4 text-xs"
            data-testid="term-create-form"
          >
            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 md:grid-cols-4">
              <label className="space-y-1">
                <span className="font-medium text-text-secondary">
                  Nhà cung cấp
                </span>
                <select
                  value={effectiveTermSupplierId}
                  onChange={(e) => setTermSupplierId(e.target.value)}
                  className="w-full rounded-lg border border-border bg-surface px-3 py-2 text-sm text-on-surface"
                  data-testid="term-supplier-select"
                >
                  {suppliers.map((s) => (
                    <option key={s.supplier_id} value={s.supplier_id}>
                      {s.supplier_name}
                    </option>
                  ))}
                </select>
              </label>

              <label className="space-y-1">
                <span className="font-medium text-text-secondary">
                  Mặt hàng
                </span>
                <select
                  value={effectiveTermProductCode}
                  onChange={(e) => setTermProductCode(e.target.value)}
                  className="w-full rounded-lg border border-border bg-surface px-3 py-2 text-sm text-on-surface"
                  data-testid="term-product-select"
                >
                  {products.map((p) => (
                    <option
                      key={p.product_id}
                      value={p.external_product_id}
                    >
                      {p.product_name} ({p.product_code || p.external_product_id})
                    </option>
                  ))}
                </select>
              </label>

              <label className="space-y-1">
                <span className="font-medium text-text-secondary">
                  Đơn vị đặt mua
                </span>
                <input
                  type="text"
                  required
                  value={termPurchaseUnit}
                  onChange={(e) => setTermPurchaseUnit(e.target.value)}
                  className="w-full rounded-lg border border-border bg-surface px-3 py-2 text-sm text-on-surface"
                />
              </label>

              <label className="space-y-1">
                <span className="font-medium text-text-secondary">
                  Hệ số quy đổi ({termBaseUnit}/{termPurchaseUnit})
                </span>
                <input
                  type="number"
                  min={1}
                  max={100000}
                  value={termFactor}
                  onChange={(e) => setTermFactor(e.target.value)}
                  className="w-full rounded-lg border border-border bg-surface px-3 py-2 text-sm text-on-surface tabular-nums"
                  data-testid="term-factor-input"
                />
              </label>

              <label className="space-y-1">
                <span className="font-medium text-text-secondary">
                  Đơn giá theo đơn vị mua (đ)
                </span>
                <input
                  type="number"
                  min={0}
                  step="100"
                  value={termPrice}
                  onChange={(e) => setTermPrice(e.target.value)}
                  className="w-full rounded-lg border border-border bg-surface px-3 py-2 text-sm text-on-surface tabular-nums"
                  data-testid="term-price-input"
                />
              </label>

              <label className="space-y-1">
                <span className="font-medium text-text-secondary">
                  Mức đặt tối thiểu ({termPurchaseUnit})
                </span>
                <input
                  type="number"
                  min={1}
                  value={termMoq}
                  onChange={(e) => setTermMoq(e.target.value)}
                  className="w-full rounded-lg border border-border bg-surface px-3 py-2 text-sm text-on-surface tabular-nums"
                />
              </label>

              <label className="space-y-1">
                <span className="font-medium text-text-secondary">
                  Bội số đặt ({termPurchaseUnit})
                </span>
                <input
                  type="number"
                  min={1}
                  value={termMultiple}
                  onChange={(e) => setTermMultiple(e.target.value)}
                  className="w-full rounded-lg border border-border bg-surface px-3 py-2 text-sm text-on-surface tabular-nums"
                />
              </label>

              <label className="space-y-1">
                <span className="font-medium text-text-secondary">
                  Thời gian giao (ngày) &amp; Tồn an toàn
                </span>
                <div className="grid grid-cols-2 gap-1.5">
                  <input
                    type="number"
                    min={0}
                    max={365}
                    value={termLeadDays}
                    onChange={(e) => setTermLeadDays(e.target.value)}
                    aria-label="Thời gian giao hàng tính theo ngày"
                    className="w-full rounded-lg border border-border bg-surface px-2.5 py-2 text-sm text-on-surface tabular-nums"
                  />
                  <input
                    type="number"
                    min={0}
                    value={termSafetyStock}
                    onChange={(e) => setTermSafetyStock(e.target.value)}
                    aria-label="Mức tồn an toàn"
                    placeholder="An toàn"
                    className="w-full rounded-lg border border-border bg-surface px-2.5 py-2 text-sm text-on-surface tabular-nums"
                  />
                </div>
              </label>
            </div>

            <div className="flex flex-wrap items-center justify-between gap-2 pt-1">
              <label className="inline-flex items-center gap-2 font-medium text-on-surface">
                <input
                  type="checkbox"
                  checked={termPreferred}
                  onChange={(e) => setTermPreferred(e.target.checked)}
                />
                <span>Đánh dấu làm nhà cung cấp ưu tiên</span>
              </label>
              <div className="flex items-center gap-3">
                <span className="font-mono text-text-secondary tabular-nums">
                  Quy đổi đơn vị cơ sở:{" "}
                  <strong className="text-primary">
                    {formatCurrency(baseUnitCostPreview, "VND")}/{termBaseUnit}
                  </strong>
                </span>
                <Button
                  type="submit"
                  size="sm"
                  disabled={submitting}
                  data-testid="term-create-submit-btn"
                >
                  Lưu điều khoản
                </Button>
              </div>
            </div>
          </form>
        ) : null}

        {terms.length === 0 ? (
          <div className="rounded-xl border border-dashed border-border p-8 text-center text-xs text-text-muted">
            Chưa có điều khoản cung ứng nào. Thiết lập quy đổi đơn vị, thời
            gian giao và mức đặt tối thiểu cho từng mặt hàng.
          </div>
        ) : (
          <div className="space-y-2">
            {terms.map((t) => (
              <div
                key={t.term_id}
                className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-border bg-surface p-3.5 text-xs"
              >
                <div>
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="font-semibold text-on-surface">
                      {t.product_name} ({t.product_code || t.external_product_id})
                    </span>
                    {t.is_preferred ? (
                      <Badge variant="teal">
                        <Star className="mr-1 h-3 w-3" aria-hidden="true" />
                        Ưu tiên
                      </Badge>
                    ) : null}
                  </div>
                  <p className="mt-1 text-text-secondary">
                    {t.supplier_name} · 1 {t.purchase_unit} ={" "}
                    {formatNumberVi(t.unit_conversion_factor)}{" "}
                    {t.base_stock_unit} · Tối thiểu{" "}
                    {formatNumberVi(t.moq_purchase_units)} {t.purchase_unit} ·
                    Giao {formatNumberVi(t.lead_time_days)} ngày
                  </p>
                </div>
                <div className="text-right font-mono tabular-nums whitespace-nowrap">
                  <p className="font-semibold text-on-surface">
                    {formatCostVnd(t.contract_unit_price)}/
                    {t.purchase_unit}
                  </p>
                  <p className="text-[11px] text-text-muted">
                    {formatCostVnd(t.contract_base_unit_cost)}/
                    {t.base_stock_unit}
                  </p>
                </div>
              </div>
            ))}
          </div>
        )}
      </section>
    </div>
  );
}
