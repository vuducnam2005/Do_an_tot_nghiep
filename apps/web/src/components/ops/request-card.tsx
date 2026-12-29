"use client";

import { useEffect, useRef } from "react";
import { MessageCircle } from "lucide-react";
import {
  REQUEST_KIND,
  REQUEST_PRIORITY,
  REQUEST_PROGRESS,
  REQUEST_STATE,
  toMoney,
} from "@/components/ops/ops-words";
import { ToneBadge } from "@/components/shared/tone-badge";
import { Button } from "@/components/ui/button";
import { formatCurrencyVnd, formatDateVi, formatMomentVi, formatNumberVi, formatPercentVi } from "@/lib/formatters/retail";
import { cn } from "@/lib/utils";
import type { BranchOperationalRequestItem } from "@/types/branch-ops";

export type RequestStep = "APPROVED" | "REJECTED" | "IN_PROGRESS" | "COMPLETED" | "VERIFIED_OUTCOME";

export const STEP_LABEL: Readonly<Record<RequestStep, string>> = {
  APPROVED: "Duyệt",
  REJECTED: "Từ chối",
  IN_PROGRESS: "Bắt đầu thực hiện",
  COMPLETED: "Đã làm xong",
  VERIFIED_OUTCOME: "Xác nhận kết quả",
};

/** What this person may do with the request now, the usual step last. */
function stepsFor(item: BranchOperationalRequestItem, canApprove: boolean, isOwn: boolean): RequestStep[] {
  if (item.status === "PENDING_APPROVAL") return canApprove && !isOwn ? ["REJECTED", "APPROVED"] : [];
  if (item.status !== "APPROVED") return [];
  switch (item.execution_status) {
    case "PENDING_EXECUTION":
      return ["IN_PROGRESS", "COMPLETED"];
    case "IN_PROGRESS":
      return ["COMPLETED"];
    case "COMPLETED":
      return canApprove ? ["VERIFIED_OUTCOME"] : [];
    default:
      return [];
  }
}

function factsOf(item: BranchOperationalRequestItem): [string, string][] {
  const { payload } = item;
  const facts: [string, string][] = [];
  // Requests written here already name the product and the quantity in their title.
  if (typeof payload.product_name === "string" && !item.title.includes(payload.product_name)) {
    facts.push(["Sản phẩm", payload.product_name]);
    if (typeof payload.requested_quantity === "number") {
      facts.push(["Số lượng", formatNumberVi(payload.requested_quantity)]);
    }
  }
  if (item.request_type === "LOCAL_PRICE_CHANGE") {
    const next = toMoney(payload.proposed_selling_price as string);
    const now = payload.current_selling_price;
    facts.push([
      "Giá bán",
      typeof now === "string" ? `${formatCurrencyVnd(toMoney(now))} → ${formatCurrencyVnd(next)}` : formatCurrencyVnd(next),
    ]);
    if (typeof payload.proposed_margin_pct === "number") {
      facts.push(["Biên lãi sau đổi", formatPercentVi(payload.proposed_margin_pct)]);
    }
    if (typeof payload.effective_from === "string") facts.push(["Áp dụng từ", formatDateVi(payload.effective_from)]);
  }
  if (item.execution_doc_ref) facts.push(["Chứng từ", item.execution_doc_ref]);
  return facts;
}

export function RequestCard({
  item,
  username,
  canApprove,
  highlighted,
  opening,
  onStep,
  onMessage,
}: {
  item: BranchOperationalRequestItem;
  username: string;
  canApprove: boolean;
  /** Opened from a link to this one request. */
  highlighted: boolean;
  opening: boolean;
  onStep: (step: RequestStep) => void;
  /** Left out when the person has no messages. */
  onMessage?: () => void;
}) {
  const ref = useRef<HTMLLIElement>(null);
  useEffect(() => {
    if (highlighted) ref.current?.scrollIntoView({ block: "center" });
  }, [highlighted]);
  const kind = REQUEST_KIND[item.request_type];
  const state = REQUEST_STATE[item.status];
  const steps = stepsFor(item, canApprove, item.requested_by_username === username);
  const progress = item.execution_status ? REQUEST_PROGRESS[item.execution_status] : "";
  const pressing = item.priority_level === "HIGH" || item.priority_level === "URGENT";
  return (
    <li
      ref={ref}
      data-testid={`request-${item.request_id}`}
      className={cn(
        `tone-${kind.tone}`,
        "relative overflow-hidden rounded-xl border bg-surface p-4 pl-5 shadow-[0_1px_3px_rgba(16,42,67,0.05)]",
        highlighted ? "border-primary ring-2 ring-primary/30" : "border-border",
      )}
    >
      <span aria-hidden="true" className="absolute inset-y-0 left-0 w-1 bg-[var(--tone)]" />
      <div className="flex flex-wrap items-center gap-2">
        <ToneBadge tone={kind.tone}>{kind.label}</ToneBadge>
        {pressing && item.priority_level ? (
          <ToneBadge tone="red">{REQUEST_PRIORITY[item.priority_level]}</ToneBadge>
        ) : null}
        <span className="ml-auto flex flex-wrap gap-1.5">
          <ToneBadge tone={state.tone}>{state.label}</ToneBadge>
          {progress ? <ToneBadge tone="slate">{progress}</ToneBadge> : null}
        </span>
      </div>
      <h3 className="mt-2.5 text-base font-semibold break-words text-on-surface">{item.title}</h3>
      <p className="mt-0.5 text-[13px] text-text-secondary tabular-nums">
        {item.location_name} · {item.requested_by_display_name ?? "Cơ sở"} · {formatMomentVi(item.created_at)}
      </p>
      <p className="mt-2 text-sm break-words whitespace-pre-line text-on-surface">{item.reason_vi}</p>
      <dl className="mt-3 flex flex-wrap gap-x-6 gap-y-2 empty:hidden">
        {factsOf(item).map(([label, value]) => (
          <div key={label} className="min-w-0">
            <dt className="text-[13px] text-text-secondary">{label}</dt>
            <dd className="text-sm font-semibold break-words text-on-surface tabular-nums">{value}</dd>
          </div>
        ))}
      </dl>
      {item.decided_at ? (
        <p className="mt-3 rounded-lg bg-surface-subtle px-3 py-2 text-[13px] break-words text-on-surface">
          <strong>{item.decided_by_display_name ?? "Tổng công ty"}</strong>{" "}
          {item.status === "APPROVED" ? "đã duyệt" : "đã từ chối"} lúc {formatMomentVi(item.decided_at)}
          {item.decision_note ? `: ${item.decision_note}` : "."}
          {item.execution_note ? (
            <span className="mt-1 block">
              <strong>Kết quả:</strong> {item.execution_note}
            </span>
          ) : null}
        </p>
      ) : null}
      {steps.length > 0 || onMessage ? (
        <div className="mt-3 flex flex-wrap justify-end gap-2">
          {onMessage ? (
            <Button variant="ghost" className="mr-auto" disabled={opening} onClick={onMessage}>
              <MessageCircle className="h-4 w-4" aria-hidden="true" />
              Trao đổi
            </Button>
          ) : null}
          {steps.map((step, index) => (
            <Button
              key={step}
              variant={index === steps.length - 1 ? "primary" : "outline"}
              onClick={() => onStep(step)}
              data-testid={`request-step-${step}`}
            >
              {STEP_LABEL[step]}
            </Button>
          ))}
        </div>
      ) : null}
    </li>
  );
}
