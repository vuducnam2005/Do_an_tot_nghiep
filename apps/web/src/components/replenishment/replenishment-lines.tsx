"use client";

import { useState } from "react";
import { ArrowLeftRight, ChevronDown, ShoppingCart } from "lucide-react";
import {
  getBlockingReasonLabelVi,
  getRiskFlagLabelVi,
} from "@/components/replenishment/replenishment-helpers";
import { Button } from "@/components/ui/button";
import { Pager } from "@/components/ui/pager";
import { Segmented } from "@/components/ui/segmented";
import { formatCostVnd, formatNumberVi } from "@/lib/formatters/retail";
import { sanitizeBusinessNote } from "@/lib/plain-language";
import { cn } from "@/lib/utils";
import type {
  ReplenishmentComputationResult,
  ReplenishmentEvaluatedLine,
} from "@/types/replenishment";

const PAGE_SIZE = 15;

type LineGroup = "todo" | "missing" | "enough";

function groupOf(line: ReplenishmentEvaluatedLine): LineGroup {
  if (line.eligibility_status === "ABSTAINED_MISSING_INPUTS") return "missing";
  if (line.eligibility_status === "SUFFICIENT_INVENTORY_POSITION") return "enough";
  return "todo";
}

function Suggestion({
  icon: Icon,
  title,
  text,
  detail,
  strong,
}: {
  icon: typeof ShoppingCart;
  title: string;
  text: string;
  detail?: string | null;
  strong: boolean;
}) {
  return (
    <div
      className={cn(
        "flex min-w-0 gap-2.5 rounded-lg px-3 py-2",
        strong ? "bg-primary-soft" : "bg-surface-subtle",
      )}
    >
      <Icon
        className={cn("mt-0.5 h-4 w-4 shrink-0", strong ? "text-primary" : "text-text-muted")}
        aria-hidden="true"
      />
      <div className="min-w-0">
        <p className="text-xs text-text-secondary md:sr-only">{title}</p>
        <p
          className={cn(
            "text-sm",
            strong ? "font-semibold text-on-surface" : "text-text-secondary",
          )}
        >
          {text}
        </p>
        {detail ? <p className="text-xs text-text-secondary">{detail}</p> : null}
      </div>
    </div>
  );
}

function Fact({ label, value }: { label: string; value: string }) {
  return (
    <div>
      <dt className="text-xs text-text-secondary">{label}</dt>
      <dd className="font-medium text-on-surface tabular-nums">{value}</dd>
    </div>
  );
}

function LineRow({ line, showCost }: { line: ReplenishmentEvaluatedLine; showCost: boolean }) {
  const [open, setOpen] = useState(false);
  const missing = groupOf(line) === "missing";
  const amount = (value: number | null) =>
    value === null ? "—" : `${formatNumberVi(Math.round(value))} ${line.base_unit}`;
  const transfer = line.effective_transfer_base_qty ?? 0;
  const buyBase = line.effective_buy_base_qty ?? 0;
  const buyPacks = line.effective_buy_purchase_qty ?? 0;
  const packed = line.purchase_unit && line.purchase_unit !== line.base_unit && buyPacks > 0;
  const buyText = packed
    ? `${formatNumberVi(buyPacks)} ${line.purchase_unit} (= ${amount(buyBase)})`
    : amount(buyBase);
  const drafts = line.open_draft_po_inbound_qty + line.open_draft_transfer_inbound_qty;
  return (
    <li
      data-testid={`preview-line-${line.destination_location_code}-${line.external_product_id}`}
      className="py-3.5"
    >
      <div className="grid gap-x-4 gap-y-2.5 md:grid-cols-[minmax(0,1.25fr)_6.5rem_minmax(0,1fr)_minmax(0,1fr)_2.25rem] md:items-center">
        <div className="min-w-0">
          <p className="text-sm font-semibold text-on-surface">{line.product_name}</p>
          <p className="text-xs text-text-secondary">{line.destination_location_name}</p>
        </div>
        <p className="text-sm text-text-secondary tabular-nums md:text-right">
          <span className="md:hidden">Đang có </span>
          <strong className="text-on-surface">{formatNumberVi(line.inventory_position_qty)}</strong>
          {" / "}
          {line.target_stock_level_units === null
            ? "—"
            : formatNumberVi(Math.round(line.target_stock_level_units))}
          <span className="md:hidden"> cần có</span>
        </p>
        {missing ? (
          <p className="text-sm text-warning-text md:col-span-2">
            {line.blocking_reasons.map(getBlockingReasonLabelVi).join(" · ") ||
              "Chưa đủ thông tin để đề xuất"}
          </p>
        ) : (
          <>
            <Suggestion
              icon={ArrowLeftRight}
              title="Nên điều chuyển từ đâu"
              strong={transfer > 0}
              text={
                transfer > 0
                  ? `${amount(transfer)} từ ${line.donor_location_name ?? "nơi đang dư"}`
                  : "Không cần chuyển"
              }
            />
            <Suggestion
              icon={ShoppingCart}
              title="Nên đặt mua thêm bao nhiêu"
              strong={buyBase > 0}
              text={buyBase > 0 ? buyText : "Không cần mua"}
              detail={
                buyBase > 0
                  ? [
                      showCost && line.effective_buy_cost_vnd !== null
                        ? formatCostVnd(line.effective_buy_cost_vnd)
                        : null,
                      line.supplier_name,
                    ]
                      .filter(Boolean)
                      .join(" · ")
                  : null
              }
            />
          </>
        )}
        <Button
          variant="ghost"
          size="icon"
          aria-expanded={open}
          aria-label={`Xem căn cứ của ${line.product_name}`}
          onClick={() => setOpen((shown) => !shown)}
          className="hidden md:inline-flex"
        >
          <ChevronDown
            className={cn("h-4 w-4 transition-transform", open && "rotate-180")}
            aria-hidden="true"
          />
        </Button>
        <button
          type="button"
          aria-expanded={open}
          onClick={() => setOpen((shown) => !shown)}
          className="min-h-9 cursor-pointer justify-self-start rounded text-sm font-medium text-primary focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary md:hidden"
        >
          {open ? "Ẩn căn cứ" : "Xem căn cứ"}
        </button>
      </div>
      {open ? (
        <div className="mt-3 space-y-3 rounded-lg border border-border bg-surface-subtle p-3 text-sm">
          <dl className="grid grid-cols-2 gap-3 md:grid-cols-4 lg:grid-cols-7">
            <Fact label="Bán được ngay" value={amount(line.sellable_qty)} />
            <Fact
              label="Đang về"
              value={amount(line.inbound_in_transit_qty + line.confirmed_open_po_inbound_qty)}
            />
            <Fact label="Phiếu nháp" value={amount(drafts)} />
            <Fact
              label={`Dự báo ${line.forecast_horizon_days} ngày`}
              value={amount(line.forecast_window_units)}
            />
            <Fact label="Đệm an toàn" value={amount(line.effective_safety_stock_units)} />
            <Fact
              label="Chờ hàng"
              value={line.lead_time_days === null ? "—" : `${formatNumberVi(line.lead_time_days)} ngày`}
            />
            <Fact
              label="Làm tròn thêm"
              value={line.rounding_uplift_base_qty ? amount(line.rounding_uplift_base_qty) : "—"}
            />
          </dl>
          <p className="text-xs leading-relaxed text-text-secondary">
            {sanitizeBusinessNote(line.explanation_vi)}
          </p>
          {line.risk_flags.length > 0 ? (
            <p className="text-xs text-warning-text">
              {line.risk_flags.map(getRiskFlagLabelVi).join(" · ")}
            </p>
          ) : null}
        </div>
      ) : null}
    </li>
  );
}

/** What to move and what to buy, one line per product and branch. The reasoning opens on demand. */
export function ReplenishmentLines({ result }: { result: ReplenishmentComputationResult }) {
  const [picked, setPicked] = useState<LineGroup | null>(null);
  const [page, setPage] = useState(1);
  // The lines are only the first ones of each group, so the counts come from the totals
  const counts = {
    missing: result.abstained_missing_data_lines_count,
    enough: result.sufficient_stock_lines_count,
    todo: Math.max(
      0,
      result.evaluated_lines_count -
        result.abstained_missing_data_lines_count -
        result.sufficient_stock_lines_count,
    ),
  };
  const group = picked ?? (counts.todo > 0 || counts.missing === 0 ? "todo" : "missing");
  const lines = result.lines.filter((line) => groupOf(line) === group);
  const pages = Math.max(1, Math.ceil(lines.length / PAGE_SIZE));
  const current = Math.min(page, pages);
  const showCost = result.estimated_total_buy_cost_vnd !== null;
  const options = [
    { value: "todo" as const, label: `Cần bù (${formatNumberVi(counts.todo)})` },
    { value: "missing" as const, label: `Thiếu thông tin (${formatNumberVi(counts.missing)})` },
    { value: "enough" as const, label: `Đủ hàng (${formatNumberVi(counts.enough)})` },
  ];

  return (
    <section
      data-testid="rep-preview-results-card"
      aria-label="Đề xuất nhập và điều chuyển"
      className="rounded-xl border border-border bg-surface px-4 pt-3.5 sm:px-5"
    >
      <Segmented
        label="Nhóm mặt hàng"
        options={options}
        value={group}
        onChange={(next) => {
          setPicked(next);
          setPage(1);
        }}
        className="w-full sm:w-fit"
      />
      {lines.length === 0 ? (
        <p className="py-8 text-center text-sm text-text-secondary">
          {group === "todo" ? "Chưa có mặt hàng nào cần bù." : "Không có mặt hàng nào."}
        </p>
      ) : (
        <>
          <div
            aria-hidden="true"
            className="mt-3 hidden gap-x-4 border-b border-border pb-2 text-xs font-semibold text-text-secondary md:grid md:grid-cols-[minmax(0,1.25fr)_6.5rem_minmax(0,1fr)_minmax(0,1fr)_2.25rem]"
          >
            <span>Mặt hàng</span>
            <span className="text-right">Đang có / Cần</span>
            {group === "missing" ? (
              <span className="col-span-2">Còn thiếu</span>
            ) : (
              <>
                <span>Nên điều chuyển từ đâu</span>
                <span>Nên đặt mua thêm bao nhiêu</span>
              </>
            )}
            <span />
          </div>
          <ul className="divide-y divide-border">
            {lines.slice((current - 1) * PAGE_SIZE, current * PAGE_SIZE).map((line) => (
              <LineRow
                key={`${line.destination_location_id}-${line.external_product_id}`}
                line={line}
                showCost={showCost}
              />
            ))}
          </ul>
          {counts[group] > lines.length ? (
            <p className="border-t border-border py-3 text-xs text-text-secondary">
              Hiện {formatNumberVi(lines.length)} trong {formatNumberVi(counts[group])} mặt hàng. Chọn
              chi nhánh hoặc danh mục để thu hẹp.
            </p>
          ) : null}
        </>
      )}
      <Pager page={current} pages={pages} onPage={setPage} />
    </section>
  );
}
