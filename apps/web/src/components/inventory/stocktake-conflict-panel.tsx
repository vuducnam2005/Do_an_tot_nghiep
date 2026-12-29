"use client";

import { useEffect, useRef, useState } from "react";
import { AlertTriangle } from "lucide-react";
import {
  formatSignedDeltaVi,
  getMovementTypeMeta,
  stocktakeQuantityAfter,
} from "@/components/inventory/inventory-helpers";
import { Button } from "@/components/ui/button";
import { formatDateTimeVi, formatNumberVi } from "@/lib/formatters/retail";
import type {
  StocktakeConflict,
  StocktakeConflictLine,
  StocktakeConflictResolution,
} from "@/types/inventory";

const MOVEMENTS_SHOWN = 5;

interface StocktakeConflictPanelProps {
  /** Prefix of the element ids. */
  id: string;
  conflict: StocktakeConflict;
  /** Why the last try was refused, when the stock moved once more. */
  problem: string | null;
  busy: boolean;
  onConfirm: (choice: StocktakeConflictResolution) => void;
  onClose: () => void;
}

/** Stock moved after the count: shows what moved, where each choice leads, and asks for one. */
export function StocktakeConflictPanel({
  id,
  conflict,
  problem,
  busy,
  onConfirm,
  onClose,
}: StocktakeConflictPanelProps) {
  const headingRef = useRef<HTMLHeadingElement>(null);
  const [choice, setChoice] = useState<StocktakeConflictResolution | null>(
    conflict.can_keep_difference ? "KEEP_DIFFERENCE" : null,
  );

  useEffect(() => {
    headingRef.current?.focus();
  }, []);

  const options: {
    value: StocktakeConflictResolution;
    title: string;
    detail: string;
    disabled: boolean;
  }[] = [
    {
      value: "KEEP_DIFFERENCE",
      title: "Giữ chênh lệch lúc đếm",
      detail: conflict.can_keep_difference
        ? "Dùng khi đếm xong rồi hàng mới bán hoặc nhập thêm. Các giao dịch đó vẫn được tính đủ."
        : "Không đủ tồn để trừ phần chênh lệch. Hãy đếm lại và lập phiếu kiểm kê mới.",
      disabled: !conflict.can_keep_difference,
    },
    {
      value: "KEEP_COUNT",
      title: "Lấy theo số đếm",
      detail: "Chỉ dùng khi vừa đếm lại và trên kệ đang đúng bằng số đếm trong phiếu.",
      disabled: false,
    },
  ];

  return (
    <section
      aria-labelledby={`${id}-title`}
      className="space-y-3 rounded-lg border border-warning-border bg-warning-bg/50 p-3"
      data-testid={`${id}-panel`}
    >
      <h3
        id={`${id}-title`}
        ref={headingRef}
        tabIndex={-1}
        className="flex items-start gap-2 text-sm font-semibold text-on-surface focus-visible:outline-none"
      >
        <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-warning-text" aria-hidden="true" />
        <span>Tồn kho đã thay đổi sau khi đếm</span>
      </h3>
      {problem ? (
        <p role="alert" className="font-medium text-danger-text">
          {problem}
        </p>
      ) : null}

      <ul className="space-y-2">
        {conflict.lines.map((line) => (
          <ConflictLine key={line.product_id} line={line} choice={choice} />
        ))}
      </ul>

      <fieldset disabled={busy}>
        <legend className="mb-1.5 font-medium text-text-secondary">
          Chốt phiếu theo cách nào?
        </legend>
        <div className="grid grid-cols-1 gap-2 md:grid-cols-2">
          {options.map((option) => (
            <label
              key={option.value}
              className={`flex items-start gap-2.5 rounded-lg border bg-surface p-3 has-focus-visible:ring-2 has-focus-visible:ring-primary ${
                option.disabled ? "cursor-not-allowed" : "cursor-pointer"
              } ${choice === option.value ? "border-primary" : "border-border"}`}
            >
              <input
                type="radio"
                name={`${id}-choice`}
                value={option.value}
                checked={choice === option.value}
                disabled={option.disabled}
                onChange={() => setChoice(option.value)}
                className="mt-0.5 h-4 w-4 shrink-0 accent-primary outline-none"
                data-testid={`${id}-${option.value}`}
              />
              <span className="min-w-0">
                <span className="block text-sm font-semibold text-on-surface">
                  {option.title}
                </span>
                <span className="block text-text-secondary">{option.detail}</span>
              </span>
            </label>
          ))}
        </div>
      </fieldset>

      <div className="flex flex-wrap gap-2">
        <Button
          type="button"
          size="sm"
          disabled={busy || choice === null}
          onClick={() => (choice ? onConfirm(choice) : undefined)}
          data-testid={`${id}-confirm`}
        >
          {busy ? "Đang chốt sổ..." : "Chốt sổ kiểm kê"}
        </Button>
        <Button type="button" size="sm" variant="outline" disabled={busy} onClick={onClose}>
          Để sau
        </Button>
      </div>
    </section>
  );
}

function ConflictLine({
  line,
  choice,
}: {
  line: StocktakeConflictLine;
  choice: StocktakeConflictResolution | null;
}) {
  const after = stocktakeQuantityAfter(line, choice);
  const shown = line.movements.slice(0, MOVEMENTS_SHOWN);
  const more = line.movements_total - shown.length;
  const figures: [string, string][] = [
    ["Sổ sách lúc đếm", formatNumberVi(line.book_quantity)],
    ["Thực đếm", formatNumberVi(line.counted_quantity)],
    ["Tồn hiện tại", formatNumberVi(line.current_quantity)],
  ];

  return (
    <li className="space-y-2.5 rounded-lg border border-border bg-surface p-3">
      <p className="font-medium text-on-surface">
        {line.product_name}
        {line.product_code ? (
          <span className="font-mono text-[11px] font-semibold text-primary">
            {" "}
            ({line.product_code})
          </span>
        ) : null}
      </p>
      <dl className="grid grid-cols-2 gap-x-3 gap-y-2 sm:grid-cols-4">
        {figures.map(([label, value]) => (
          <div key={label}>
            <dt className="text-text-secondary">{label}</dt>
            <dd className="text-base font-semibold text-on-surface tabular-nums">{value}</dd>
          </div>
        ))}
        <div aria-live="polite">
          <dt className="text-text-secondary">Tồn sau khi chốt</dt>
          <dd
            className={
              after === null
                ? "text-sm leading-6 text-text-secondary"
                : "text-base font-bold text-primary tabular-nums"
            }
            data-testid="stocktake-quantity-after"
          >
            {after === null ? "Chưa chọn" : formatNumberVi(after)}
          </dd>
        </div>
      </dl>
      <div>
        <p className="font-medium text-text-secondary">Giao dịch sau khi đếm</p>
        <ul className="divide-y divide-border">
          {shown.map((move) => (
            <li
              key={`${move.reference_code}-${move.occurred_at}-${move.quantity_delta}`}
              className="flex items-start justify-between gap-3 py-1.5"
            >
              <span className="min-w-0 text-text-secondary">
                <span className="text-on-surface">
                  {getMovementTypeMeta(move.movement_type).label}
                </span>{" "}
                <span className="font-mono text-[11px] break-words">{move.reference_code}</span>
                <span className="block">{formatDateTimeVi(move.occurred_at)}</span>
              </span>
              <strong className="shrink-0 text-on-surface tabular-nums">
                {formatSignedDeltaVi(move.quantity_delta)}
              </strong>
            </li>
          ))}
        </ul>
        {more > 0 ? (
          <p className="text-text-secondary">
            Còn {formatNumberVi(more)} giao dịch khác, xem trong lịch sử kho.
          </p>
        ) : null}
        {line.unexplained_delta !== 0 ? (
          <p className="text-warning-text">
            Còn {formatSignedDeltaVi(line.unexplained_delta)} chưa rõ giao dịch nào, nên kiểm tra lịch sử
            kho trước khi chốt.
          </p>
        ) : null}
      </div>
    </li>
  );
}
