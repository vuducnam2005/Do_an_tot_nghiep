"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import Link from "next/link";
import { CheckCircle2, FileText } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { approveDecisionProposal, approveReplenishmentPlan } from "@/lib/api/client";
import { fetchPolicyPipeline } from "@/lib/api/policy-client";
import { formatDateTimeVi } from "@/lib/formatters/retail";
import { formatUserFacingError } from "@/lib/plain-language";
import { useRealtimeDomains } from "@/lib/realtime/system-pulse-client";
import type { PolicyPipelineItem, PolicyPipelineResponse } from "@/types/policy-board";

function PipelineRow({
  item,
  canApprove,
  onApproved,
}: {
  item: PolicyPipelineItem;
  canApprove: boolean;
  onApproved: () => void;
}) {
  const [confirming, setConfirming] = useState(false);
  const [sending, setSending] = useState(false);
  const [error, setError] = useState("");
  const keyRef = useRef<string | null>(null);
  const pending = item.stage === "PENDING";

  const approve = async () => {
    keyRef.current ??= crypto.randomUUID();
    setSending(true);
    setError("");
    try {
      if (item.kind === "PLAN") {
        await approveReplenishmentPlan(item.item_id, {
          expected_version: item.version,
          idempotency_key: keyRef.current,
          create_drafts_immediately: true,
        });
      } else {
        await approveDecisionProposal(item.item_id, {
          expected_version: item.version,
          idempotency_key: keyRef.current,
          create_operational_task: true,
        });
      }
      onApproved();
    } catch (failure) {
      setError(formatUserFacingError(failure, "Chưa duyệt được. Vui lòng thử lại."));
      setConfirming(false);
    } finally {
      setSending(false);
    }
  };

  return (
    <li
      data-testid="pipeline-item"
      data-stage={item.stage}
      className="grid gap-3 p-4 lg:grid-cols-[minmax(0,1fr)_auto] lg:items-center"
    >
      <div className="min-w-0">
        <div className="flex flex-wrap items-center gap-2">
          <Badge variant={pending ? "warning" : "teal"}>{item.status_label_vi}</Badge>
          <span className="text-xs text-text-secondary">{item.location_name}</span>
        </div>
        <p className="mt-1.5 text-sm font-semibold text-on-surface">{item.title}</p>
        <p className="mt-0.5 text-sm text-text-secondary">{item.summary_vi}</p>
        <p className="mt-1 text-xs text-text-muted tabular-nums">
          {item.code}
          {item.created_by_name ? ` · ${item.created_by_name}` : ""} ·{" "}
          {formatDateTimeVi(item.decided_at ?? item.created_at)}
        </p>
        {item.documents.length > 0 ? (
          <div className="mt-2 flex flex-wrap gap-2">
            {item.documents.map((document) => (
              <Link
                key={document.document_id}
                href={document.href}
                className="inline-flex min-h-8 items-center gap-1.5 rounded-full border border-border px-3 text-xs font-medium text-primary hover:bg-primary-soft focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
              >
                <FileText className="h-3.5 w-3.5" aria-hidden="true" />
                {document.code}
                <span className="text-text-secondary">{document.status_label_vi}</span>
              </Link>
            ))}
          </div>
        ) : null}
        {error ? (
          <p role="alert" className="mt-2 text-xs text-danger-text">
            {error}
          </p>
        ) : null}
      </div>
      <div className="flex flex-wrap gap-2">
        {pending && canApprove ? (
          confirming ? (
            <>
              <Button
                className="h-10"
                data-testid="pipeline-confirm"
                disabled={sending}
                onClick={() => void approve()}
              >
                {sending ? "Đang duyệt…" : "Xác nhận duyệt"}
              </Button>
              <Button
                variant="ghost"
                className="h-10"
                disabled={sending}
                onClick={() => setConfirming(false)}
              >
                Thôi
              </Button>
            </>
          ) : (
            <Button
              className="h-10"
              data-testid="pipeline-approve"
              onClick={() => setConfirming(true)}
            >
              {item.kind === "PLAN" ? "Duyệt & Tạo phiếu nháp" : "Duyệt"}
            </Button>
          )
        ) : null}
        <Link
          href={item.href}
          className="inline-flex h-10 items-center rounded-lg border border-border-strong px-3.5 text-sm font-medium text-on-surface hover:bg-surface-subtle focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
        >
          Xem chi tiết
        </Link>
      </div>
    </li>
  );
}

function PipelineGroup({
  title,
  items,
  empty,
  canApprove,
  onApproved,
}: {
  title: string;
  items: PolicyPipelineItem[];
  empty: string;
  canApprove: boolean;
  onApproved: () => void;
}) {
  return (
    <section className="space-y-2">
      <h2 className="text-sm font-semibold text-on-surface">
        {title} <span className="font-normal text-text-secondary">({items.length})</span>
      </h2>
      {items.length === 0 ? (
        <p className="rounded-xl border border-border bg-surface px-4 py-6 text-center text-sm text-text-secondary">
          {empty}
        </p>
      ) : (
        <ul className="divide-y divide-border rounded-xl border border-border bg-surface">
          {items.map((item) => (
            <PipelineRow
              key={item.item_id}
              item={item}
              canApprove={canApprove}
              onApproved={onApproved}
            />
          ))}
        </ul>
      )}
    </section>
  );
}

/** Step 2: what waits for approval and what is already moving, with the documents each one created. */
export function PolicyPipeline({
  locationId,
  onChanged,
}: {
  locationId: string | null;
  onChanged: () => void;
}) {
  const [loaded, setLoaded] = useState<{
    locationId: string | null;
    data: PolicyPipelineResponse;
  } | null>(null);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [attempt, setAttempt] = useState(0);

  const load = useCallback(
    async (signal: AbortSignal) => {
      try {
        const data = await fetchPolicyPipeline(locationId, signal);
        setLoaded({ locationId, data });
        setError("");
      } catch (failure) {
        if (failure instanceof DOMException && failure.name === "AbortError") return;
        setError(formatUserFacingError(failure, "Chưa tải được danh sách. Vui lòng thử lại."));
      }
    },
    [locationId],
  );

  useEffect(() => {
    const controller = new AbortController();
    const timer = window.setTimeout(() => void load(controller.signal), 0);
    return () => {
      window.clearTimeout(timer);
      controller.abort();
    };
  }, [attempt, load]);

  useRealtimeDomains(
    ["decisions_alerts", "purchasing_finance", "inventory", "messages_directives"],
    () => {
      setAttempt((value) => value + 1);
    },
    { debounceMs: 300 },
  );

  if (error) {
    return (
      <div
        role="alert"
        className="flex flex-col items-start gap-3 rounded-xl border border-danger-border bg-danger-bg p-4 text-sm text-danger-text"
      >
        <p>{error}</p>
        <Button variant="outline" onClick={() => setAttempt((value) => value + 1)}>
          Thử lại
        </Button>
      </div>
    );
  }
  if (!loaded || loaded.locationId !== locationId) {
    return (
      <div className="space-y-3" aria-label="Đang tải danh sách chờ duyệt">
        <Skeleton className="h-28 w-full rounded-xl" />
        <Skeleton className="h-28 w-full rounded-xl" />
      </div>
    );
  }

  const { data } = loaded;
  const onApproved = () => {
    setNotice("Đã duyệt. Phiếu nháp nằm trong nhóm đang thực hiện.");
    setAttempt((value) => value + 1);
    onChanged();
  };
  return (
    <div data-testid="policy-pipeline" className="space-y-6">
      {notice ? (
        <p
          role="status"
          className="flex items-center gap-2 rounded-lg border border-success-border bg-success-bg px-3 py-2 text-sm text-success-text"
        >
          <CheckCircle2 className="h-4 w-4 shrink-0" aria-hidden="true" />
          {notice}
        </p>
      ) : null}
      <PipelineGroup
        title="Chờ duyệt"
        items={data.items.filter((item) => item.stage === "PENDING")}
        empty="Không có đề xuất nào chờ duyệt."
        canApprove={data.can_approve}
        onApproved={onApproved}
      />
      <PipelineGroup
        title="Đang thực hiện"
        items={data.items.filter((item) => item.stage === "IN_PROGRESS")}
        empty="Chưa có quyết định nào đang thực hiện."
        canApprove={data.can_approve}
        onApproved={onApproved}
      />
    </div>
  );
}
