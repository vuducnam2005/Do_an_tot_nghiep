"use client";

import { useCallback, useEffect, useState } from "react";
import dynamic from "next/dynamic";
import { AlertTriangle } from "lucide-react";
import { Button } from "@/components/ui/button";
import { SideDrawer } from "@/components/ui/side-drawer";
import { Skeleton } from "@/components/ui/skeleton";
import type { PolicyConfirmOverrides } from "@/components/decisions/policy-confirm-dialog";
import { formatQuantity, getPrimaryLabel } from "@/components/decisions/policy-helpers";
import { PolicyWhatIfAndAi } from "@/components/decisions/policy-what-if-and-ai";
import { fetchPolicyEvidence } from "@/lib/api/policy-client";
import { formatDateVi } from "@/lib/formatters/retail";
import { formatUserFacingError } from "@/lib/plain-language";
import type {
  PolicyCard,
  PolicyEvidenceResponse,
  PolicyHorizon,
} from "@/types/policy-board";

const PolicyEvidenceChart = dynamic(
  () => import("@/components/decisions/policy-evidence-chart").then((m) => m.PolicyEvidenceChart),
  { ssr: false, loading: () => <Skeleton className="h-80 w-full rounded-xl" /> },
);

function Section({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <section className="space-y-2.5">
      <h3 className="text-sm font-semibold text-on-surface">{title}</h3>
      {children}
    </section>
  );
}

function EvidenceBody({
  evidence,
  horizonDays,
  canSubmit,
  onApplySimulation,
  onCloseDrawer,
}: {
  evidence: PolicyEvidenceResponse;
  horizonDays: PolicyHorizon;
  canSubmit: boolean;
  onApplySimulation: (overrides: PolicyConfirmOverrides) => void;
  onCloseDrawer: () => void;
}) {
  const { card } = evidence;
  return (
    <div className="space-y-6">
      <div className="rounded-lg bg-surface-subtle px-3.5 py-3">
        <p className="text-sm leading-5 font-bold text-on-surface">{card.proposal_vi}</p>
        {card.actions.length > 1 ? (
          <ul className="mt-1.5 list-disc space-y-0.5 pl-4 text-sm text-text-secondary">
            {card.actions.map((line) => (
              <li key={`${line.action}-${line.source_location_id ?? ""}`}>{line.text_vi}</li>
            ))}
          </ul>
        ) : null}
      </div>
      {card.conflicts.map((conflict) => (
        <p
          key={conflict.code}
          className="flex gap-2 rounded-lg border border-warning-border bg-warning-bg px-3 py-2 text-sm text-warning-text"
        >
          <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
          {conflict.message_vi}
        </p>
      ))}

      <PolicyWhatIfAndAi
        card={card}
        horizonDays={horizonDays}
        canSubmit={canSubmit}
        onApplySimulation={onApplySimulation}
        onCloseDrawer={onCloseDrawer}
      />

      <PolicyEvidenceChart
        days={evidence.days}
        unit={card.unit}
        minimumStock={evidence.minimum_stock_units}
      />

      {evidence.lots.length > 0 ? (
        <Section title="Lô hàng và hạn dùng">
          <ul className="divide-y divide-border rounded-xl border border-border text-sm">
            {evidence.lots.map((lot) => (
              <li key={lot.lot_code} className="flex justify-between gap-3 px-3.5 py-2.5">
                <span className="min-w-0">
                  <span className="font-medium text-on-surface">{lot.lot_code}</span>
                  <span className="block text-xs text-text-secondary">{lot.status_label_vi}</span>
                </span>
                <span className="shrink-0 text-right tabular-nums">
                  <span className="font-semibold text-on-surface">
                    {formatQuantity(lot.remaining_units, card.unit)}
                  </span>
                  <span className="block text-xs text-text-secondary">
                    {lot.expiry_date ? `HSD ${formatDateVi(lot.expiry_date)}` : "Chưa ghi hạn"}
                  </span>
                </span>
              </li>
            ))}
          </ul>
        </Section>
      ) : null}

      <details open className="rounded-xl border border-border">
        <summary className="cursor-pointer px-3.5 py-3 text-sm font-semibold text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary">
          Căn cứ &amp; công thức
        </summary>
        <dl className="divide-y divide-border border-t border-border">
          {evidence.formulas.map((row) => (
            <div key={row.label_vi} className="flex justify-between gap-4 px-3.5 py-2.5 text-sm">
              <dt className="min-w-0">
                <span className="text-on-surface">{row.label_vi}</span>
                <span className="block text-xs text-text-secondary">{row.expression_vi}</span>
              </dt>
              <dd className="shrink-0 font-semibold text-on-surface tabular-nums">
                {row.value_vi}
              </dd>
            </div>
          ))}
        </dl>
      </details>

      <p className="text-xs leading-relaxed text-text-secondary">
        {evidence.forecast_method_vi ? `Cách dự báo: ${evidence.forecast_method_vi}. ` : ""}
        {evidence.forecast_error_pct !== null
          ? `Sai số khi thử lại: ${formatQuantity(evidence.forecast_error_pct)}%. `
          : ""}
        {evidence.as_of_sales_date
          ? `Bán hàng tính đến ${formatDateVi(evidence.as_of_sales_date)}. `
          : ""}
        {evidence.verification_note_vi}
      </p>
    </div>
  );
}

/** Everything behind a suggestion: sales, stock projection, lots and formulas. */
export function PolicyEvidenceDrawer({
  card,
  horizonDays,
  canApprove,
  canSubmit,
  onClose,
  onDecide,
}: {
  card: PolicyCard;
  horizonDays: PolicyHorizon;
  canApprove: boolean;
  canSubmit: boolean;
  onClose: () => void;
  onDecide: (card: PolicyCard, overrides?: PolicyConfirmOverrides) => void;
}) {
  const [evidence, setEvidence] = useState<PolicyEvidenceResponse | null>(null);
  const [error, setError] = useState("");
  const [attempt, setAttempt] = useState(0);

  const load = useCallback(
    async (signal: AbortSignal) => {
      try {
        const response = await fetchPolicyEvidence(
          {
            kind: card.kind,
            productId: card.product_id,
            locationId: card.location_id,
            horizonDays,
                    },
          signal,
        );
        setEvidence(response);
      } catch (failure) {
        if (failure instanceof DOMException && failure.name === "AbortError") return;
        setError(formatUserFacingError(failure, "Chưa tải được căn cứ. Vui lòng thử lại."));
      }
    },
    [card.kind, card.location_id, card.product_id, horizonDays],
  );

  useEffect(() => {
    const controller = new AbortController();
    const timer = window.setTimeout(() => void load(controller.signal), 0);
    return () => {
      window.clearTimeout(timer);
      controller.abort();
    };
  }, [attempt, load]);

  return (
    <SideDrawer
      open
      testId="policy-evidence-drawer"
      title="Căn cứ đề xuất"
      subtitle={`${card.product_name} · ${card.location_name}`}
      onClose={onClose}
      footer={
        canSubmit && card.state === "READY" ? (
          <div className="flex justify-end">
            <Button className="h-10" onClick={() => onDecide(card)}>
              {getPrimaryLabel(canApprove)}
            </Button>
          </div>
        ) : null
      }
    >
      {error ? (
        <div role="alert" className="space-y-3 text-sm text-danger-text">
          <p>{error}</p>
          <Button
            variant="outline"
            onClick={() => {
              setError("");
              setAttempt((value) => value + 1);
            }}
          >
            Thử lại
          </Button>
        </div>
      ) : evidence ? (
        <EvidenceBody
          evidence={evidence}
          horizonDays={horizonDays}
          canSubmit={canSubmit}
          onApplySimulation={(overrides) => onDecide(evidence.card, overrides)}
          onCloseDrawer={onClose}
        />
      ) : (
        <div className="space-y-4" aria-label="Đang tải căn cứ">
          <Skeleton className="h-16 w-full rounded-xl" />
          <Skeleton className="h-52 w-full rounded-xl" />
          <Skeleton className="h-40 w-full rounded-xl" />
        </div>
      )}
    </SideDrawer>
  );
}
