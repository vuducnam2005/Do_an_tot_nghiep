"use client";

import { useState, type FormEvent, type ReactNode } from "react";
import {
  formatCatalogActionError,
  formatCatalogPriceVi,
  getDefaultPriceChangeDay,
  getNextPriceSourceLabel,
  getPriceChangeProblem,
  shiftIsoDay,
} from "@/components/products/product-helpers";
import { Button } from "@/components/ui/button";
import { endPriceListItem, replacePriceListItem } from "@/lib/api/client";
import { formatDateVi } from "@/lib/formatters/retail";
import type { PriceListItemEntry } from "@/types/products";

export type PriceRowAction = "replace" | "end";
type ProblemField = "price" | "from" | "to" | "reason" | "form";

interface PriceRowChangeFormProps {
  item: PriceListItemEntry;
  action: PriceRowAction;
  /** Vietnam day on the server. */
  today: string;
  onDone: (message: string, unsellable: boolean) => void;
  onCancel: () => void;
}

const INPUT =
  "h-10 w-full rounded-lg border border-border-strong bg-surface px-3 text-xs text-on-surface tabular-nums aria-invalid:border-danger-border";

/** Replaces or ends one list price from a day on. Prices of days already past are never touched. */
export function PriceRowChangeForm({ item, action, today, onDone, onCancel }: PriceRowChangeFormProps) {
  const [price, setPrice] = useState("");
  const [from, setFrom] = useState(() => getDefaultPriceChangeDay(item, today));
  const [to, setTo] = useState(item.effective_to ?? "");
  const [reason, setReason] = useState("");
  const [problem, setProblem] = useState<{ field: ProblemField; message: string } | null>(null);
  const [saving, setSaving] = useState(false);

  const replacing = action === "replace";
  const id = (field: ProblemField) => `price-change-${field}`;
  const oldPrice = formatCatalogPriceVi(item.unit_price);
  const hasEarlierDay = from > item.effective_from;
  const subject = `"${item.product_name}"${item.variant_sku ? ` (quy cách ${item.variant_sku})` : ""}`;

  const refuse = (field: ProblemField, message: string) => {
    setProblem({ field, message });
    document.getElementById(id(field))?.focus();
  };

  const handleSubmit = async (event: FormEvent) => {
    event.preventDefault();
    if (saving) return;
    const found = getPriceChangeProblem({
      period: item,
      today,
      from,
      reason,
      ...(replacing ? { price, to } : {}),
    });
    if (found) {
      refuse(found.field, found.message);
      return;
    }
    setProblem(null);
    setSaving(true);
    try {
      if (replacing) {
        const next = await replacePriceListItem(item, {
          unit_price: price.trim(),
          effective_from: from,
          effective_to: to || null,
          reason: reason.trim(),
        });
        onDone(
          `Từ ${formatDateVi(next.effective_from)}, ${subject} bán giá ${formatCatalogPriceVi(next.unit_price)}.`,
          false,
        );
      } else {
        const ended = await endPriceListItem(item, { end_from: from, reason: reason.trim() });
        onDone(
          `${subject} ngừng giá ${oldPrice} từ ${formatDateVi(ended.end_from)}. ` +
            (ended.next_price === null
              ? "Từ ngày đó không còn giá nào khác nên sẽ không bán được. Hãy đặt giá mới."
              : `Từ ngày đó áp dụng ${formatCatalogPriceVi(ended.next_price)} (${getNextPriceSourceLabel(ended.next_price_source)}).`),
          ended.next_price === null,
        );
      }
    } catch (error) {
      const code = (error as { errorCode?: unknown } | null)?.errorCode;
      if (code === "PRODUCT_CONFLICT") {
        refuse("to", "Khoảng ngày này trùng với một mức giá khác của cùng sản phẩm. Hãy chọn ngày kết thúc sớm hơn.");
      } else {
        const message = formatCatalogActionError(error, "Không thể đổi mức giá này. Vui lòng thử lại.");
        refuse(code === "PRICE_CHANGE_IN_PAST" || code === "PRICE_ALREADY_ENDED" ? "from" : "form", message);
      }
    } finally {
      setSaving(false);
    }
  };

  const field = (name: ProblemField, label: string, control: ReactNode) => (
    <div>
      <label htmlFor={id(name)} className="mb-1 block text-[11px] font-medium text-text-secondary">
        {label}
      </label>
      {control}
      {problem?.field === name ? (
        <p id={`${id(name)}-problem`} role="alert" className="mt-1 text-[11px] text-danger-text">
          {problem.message}
        </p>
      ) : null}
    </div>
  );
  const a11y = (name: ProblemField) => ({
    id: id(name),
    "aria-invalid": problem?.field === name || undefined,
    "aria-describedby": problem?.field === name ? `${id(name)}-problem` : undefined,
    "data-testid": id(name),
  });

  return (
    <form
      onSubmit={handleSubmit}
      noValidate
      className="mt-2 w-full space-y-3 rounded-lg border border-border bg-surface p-3"
      aria-label={replacing ? `Thay giá ${item.product_name}` : `Ngừng giá ${item.product_name}`}
      data-testid="price-change-form"
    >
      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
        {replacing
          ? field(
              "price",
              "Giá mới (VND) *",
              <input
                {...a11y("price")}
                type="text"
                inputMode="numeric"
                autoFocus
                value={price}
                onChange={(e) => setPrice(e.target.value)}
                placeholder={`Hiện là ${oldPrice}`}
                className={INPUT}
              />,
            )
          : null}
        {field(
          "from",
          replacing ? "Giá mới áp dụng từ ngày *" : "Ngừng áp dụng từ ngày *",
          <input
            {...a11y("from")}
            type="date"
            min={today}
            max={item.effective_to ?? undefined}
            value={from}
            onChange={(e) => setFrom(e.target.value)}
            className={INPUT}
          />,
        )}
        {replacing
          ? field(
              "to",
              "Đến hết ngày (để trống nếu không hẹn)",
              <input
                {...a11y("to")}
                type="date"
                min={from || today}
                value={to}
                onChange={(e) => setTo(e.target.value)}
                className={INPUT}
              />,
            )
          : null}
        {field(
          "reason",
          "Lý do *",
          <input
            {...a11y("reason")}
            type="text"
            maxLength={200}
            value={reason}
            onChange={(e) => setReason(e.target.value)}
            placeholder={replacing ? "VD: Nhà cung cấp tăng giá" : "VD: Hết chương trình"}
            className={INPUT}
          />,
        )}
      </div>

      <p className="text-[11px] text-text-secondary" data-testid="price-change-effect">
        {!from
          ? "Chọn ngày để xem giá cũ dừng khi nào."
          : hasEarlierDay
            ? `Giá ${oldPrice} áp dụng đến hết ngày ${formatDateVi(shiftIsoDay(from, -1))}.`
            : `Giá ${oldPrice} sẽ được bỏ khỏi bảng giá vì không còn ngày nào áp dụng. Lịch sử giá vẫn lưu lại.`}
        {replacing && to ? " Hết ngày kết thúc, hệ thống không tự quay về giá cũ." : ""} Đơn đã bán không đổi.
      </p>

      {problem?.field === "form" ? (
        <p role="alert" className="text-xs text-danger-text">
          {problem.message}
        </p>
      ) : null}

      <div className="flex justify-end gap-2">
        <Button type="button" size="sm" variant="ghost" disabled={saving} onClick={onCancel}>
          Đóng
        </Button>
        <Button type="submit" size="sm" disabled={saving} data-testid="price-change-submit">
          {saving ? "Đang lưu..." : replacing ? "Thay giá" : "Ngừng áp dụng"}
        </Button>
      </div>
    </form>
  );
}
