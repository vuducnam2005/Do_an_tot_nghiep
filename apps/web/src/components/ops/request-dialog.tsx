"use client";

import { useId, useState } from "react";
import { Loader2, Send } from "lucide-react";
import { InventoryProductCombobox } from "@/components/inventory/inventory-product-combobox";
import { fromDigits, groupDigits, REQUEST_KIND, REQUEST_PRIORITY, toMoney } from "@/components/ops/ops-words";
import { Button } from "@/components/ui/button";
import { Dialog } from "@/components/ui/dialog";
import { FormError, FormField, INPUT, TEXTAREA } from "@/components/ui/form-field";
import { createBranchRequest, fetchProductDetail } from "@/lib/api/client";
import { formatCurrencyVnd, formatNumberVi, formatPercentVi } from "@/lib/formatters/retail";
import { formatUserFacingError } from "@/lib/plain-language";
import { useRequest } from "@/lib/use-request";
import type { BranchRequestPriority, BranchRequestType } from "@/types/branch-ops";

const KINDS = Object.keys(REQUEST_KIND) as BranchRequestType[];
const PRIORITIES = Object.keys(REQUEST_PRIORITY) as BranchRequestPriority[];

/** A store asks head office for stock, a price, or people. */
export function RequestDialog({
  stores,
  today,
  onClose,
  onSent,
}: {
  stores: readonly { location_id: string; location_name: string }[];
  today: string;
  onClose: () => void;
  onSent: (message: string) => void;
}) {
  const id = useId();
  const [storeId, setStoreId] = useState(stores[0]?.location_id ?? "");
  const [kind, setKind] = useState<BranchRequestType>("REPLENISHMENT_REQUEST");
  const [productId, setProductId] = useState("");
  const [quantity, setQuantity] = useState("");
  const [price, setPrice] = useState("");
  const [from, setFrom] = useState(today);
  const [priority, setPriority] = useState<BranchRequestPriority>("MEDIUM");
  const [reason, setReason] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const aboutProduct = kind !== "STAFF_ACCOUNT_REQUEST";
  const aboutPrice = kind === "LOCAL_PRICE_CHANGE";
  const detail = useRequest(
    aboutProduct && productId ? productId : null,
    (signal) => fetchProductDetail(productId, signal),
    "Chưa đọc được sản phẩm này.",
  );
  const product =
    detail.data?.product.external_product_id === productId ? detail.data.product : null;
  const newPrice = fromDigits(price);
  const units = fromDigits(quantity);
  const cost = product?.cost_price ? toMoney(product.cost_price) : null;
  const profit = aboutPrice && newPrice && cost !== null ? newPrice - cost : null;

  const ready =
    storeId !== "" &&
    reason.trim().length >= 5 &&
    (!aboutProduct || (product !== null && (aboutPrice ? newPrice !== null && newPrice > 0 : units !== null && units > 0)));

  const send = async () => {
    if (!ready || busy) return;
    setBusy(true);
    setError(null);
    const what = product?.product_name ?? "";
    const title = !aboutProduct
      ? REQUEST_KIND[kind].label
      : aboutPrice
        ? `${REQUEST_KIND[kind].label}: ${what} còn ${formatCurrencyVnd(newPrice ?? 0)}`
        : `${REQUEST_KIND[kind].label}: ${formatNumberVi(units ?? 0)} ${what}`;
    try {
      await createBranchRequest({
        location_id: storeId,
        request_type: kind,
        title: title.length > 160 ? `${title.slice(0, 159)}…` : title,
        reason_vi: reason.trim(),
        priority_level: priority,
        product_id: aboutProduct ? productId : null,
        payload: !aboutProduct
          ? {}
          : aboutPrice
            ? { product_id: productId, proposed_selling_price: String(newPrice), effective_from: from }
            : { product_id: productId, requested_quantity: units },
      });
      onSent("Đã gửi đề xuất. Tổng công ty sẽ duyệt và trả lời tại đây.");
    } catch (failure) {
      setError(formatUserFacingError(failure, "Chưa gửi được đề xuất. Vui lòng thử lại."));
      setBusy(false);
    }
  };

  return (
    <Dialog
      title="Gửi đề xuất"
      subtitle={stores.length === 1 ? stores[0]?.location_name : undefined}
      onClose={onClose}
      testId="request-dialog"
      footer={
        <div className="flex justify-end gap-2">
          <Button variant="outline" className="h-10" onClick={onClose}>
            Hủy
          </Button>
          <Button className="h-10" disabled={!ready || busy} onClick={() => void send()} data-testid="request-send">
            {busy ? (
              <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
            ) : (
              <Send className="h-4 w-4" aria-hidden="true" />
            )}
            Gửi đề xuất
          </Button>
        </div>
      }
    >
      <div className="space-y-4">
        <div className="grid gap-4 sm:grid-cols-2">
          {stores.length > 1 ? (
            <FormField label="Cơ sở" htmlFor={`${id}-store`} className="sm:col-span-2">
              <select id={`${id}-store`} className={INPUT} value={storeId} onChange={(event) => setStoreId(event.target.value)}>
                {stores.map((store) => (
                  <option key={store.location_id} value={store.location_id}>
                    {store.location_name}
                  </option>
                ))}
              </select>
            </FormField>
          ) : null}
          <FormField label="Việc cần đề xuất" htmlFor={`${id}-kind`}>
            <select
              id={`${id}-kind`}
              className={INPUT}
              value={kind}
              onChange={(event) => setKind(event.target.value as BranchRequestType)}
              data-testid="request-kind"
            >
              {KINDS.map((value) => (
                <option key={value} value={value}>
                  {REQUEST_KIND[value].label}
                </option>
              ))}
            </select>
          </FormField>
          <FormField label="Mức độ" htmlFor={`${id}-priority`}>
            <select
              id={`${id}-priority`}
              className={INPUT}
              value={priority}
              onChange={(event) => setPriority(event.target.value as BranchRequestPriority)}
            >
              {PRIORITIES.map((value) => (
                <option key={value} value={value}>
                  {REQUEST_PRIORITY[value]}
                </option>
              ))}
            </select>
          </FormField>
        </div>
        {aboutProduct ? (
          <>
            <FormField label="Sản phẩm" problem={detail.error}>
              <InventoryProductCombobox value={productId} onChange={setProductId} testId="request-product" />
            </FormField>
            {aboutPrice ? (
              <div className="grid gap-4 sm:grid-cols-2">
                <FormField
                  label="Giá bán mới (₫)"
                  htmlFor={`${id}-price`}
                  help={product ? `Đang bán ${formatCurrencyVnd(toMoney(product.selling_price))}` : undefined}
                >
                  <input
                    id={`${id}-price`}
                    inputMode="numeric"
                    autoComplete="off"
                    className={`${INPUT} text-right font-semibold tabular-nums`}
                    value={price}
                    onChange={(event) => setPrice(groupDigits(event.target.value).slice(0, 15))}
                    data-testid="request-price"
                  />
                </FormField>
                <FormField label="Áp dụng từ ngày" htmlFor={`${id}-from`}>
                  <input
                    id={`${id}-from`}
                    type="date"
                    className={INPUT}
                    min={today}
                    value={from}
                    onChange={(event) => setFrom(event.target.value || today)}
                  />
                </FormField>
                {profit !== null && newPrice ? (
                  <p
                    className={`${profit < 0 ? "tone-red" : "tone-green"} rounded-lg bg-[var(--tone-soft)] px-3 py-2 text-sm font-medium text-[var(--tone-text)] tabular-nums sm:col-span-2`}
                  >
                    {profit < 0
                      ? `Lỗ ${formatCurrencyVnd(-profit)} mỗi sản phẩm so với giá vốn.`
                      : `Lãi ${formatCurrencyVnd(profit)} mỗi sản phẩm, bằng ${formatPercentVi((profit / newPrice) * 100)} giá bán.`}
                  </p>
                ) : null}
              </div>
            ) : (
              <FormField label="Số lượng" htmlFor={`${id}-quantity`}>
                <input
                  id={`${id}-quantity`}
                  inputMode="numeric"
                  autoComplete="off"
                  className={`${INPUT} tabular-nums sm:w-48`}
                  value={quantity}
                  onChange={(event) => setQuantity(groupDigits(event.target.value).slice(0, 9))}
                  data-testid="request-quantity"
                />
              </FormField>
            )}
          </>
        ) : null}
        <FormField label="Lý do" htmlFor={`${id}-reason`} help="Từ 5 ký tự. Nêu số bán, tồn kho hoặc yêu cầu của khách nếu có.">
          <textarea
            id={`${id}-reason`}
            className={TEXTAREA}
            maxLength={1500}
            value={reason}
            onChange={(event) => setReason(event.target.value)}
            data-testid="request-reason"
          />
        </FormField>
        <FormError>{error}</FormError>
      </div>
    </Dialog>
  );
}
