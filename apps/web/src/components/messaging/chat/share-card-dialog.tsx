"use client";

import { useState } from "react";
import type { AttachedCard } from "@/components/messaging/chat/composer";
import { EmptyNote, LoadError } from "@/components/shared/load-state";
import { SearchBox } from "@/components/shared/search-box";
import { Dialog } from "@/components/ui/dialog";
import { Segmented } from "@/components/ui/segmented";
import { Skeleton } from "@/components/ui/skeleton";
import {
  fetchBranchClosings,
  fetchBranchRequests,
  fetchProducts,
  fetchReportsWorkspace,
} from "@/lib/api/client";
import { shareReportToConversation } from "@/lib/api/messaging-client";
import { formatDateVi, formatNumberVi } from "@/lib/formatters/retail";
import { formatUserFacingError } from "@/lib/plain-language";
import { useRequest } from "@/lib/use-request";
import type { AuthUserPublic } from "@/types/auth";
import type { MessageItem } from "@/types/messaging";

type Kind = "PRODUCT" | "BRANCH_REQUEST" | "DAILY_CLOSING" | "REPORT_EXPORT";

interface Choice {
  id: string;
  title: string;
  note: string;
}

async function loadChoices(kind: Kind, needle: string, signal: AbortSignal): Promise<Choice[]> {
  if (kind === "PRODUCT") {
    const { items } = await fetchProducts({ pageSize: 30, q: needle || undefined }, signal);
    return items.map((item) => ({
      id: item.external_product_id,
      title: item.product_name,
      note: [item.product_code, item.category].filter(Boolean).join(" · "),
    }));
  }
  if (kind === "BRANCH_REQUEST") {
    const { items } = await fetchBranchRequests({ limit: 20 }, signal);
    return items.map((item) => ({
      id: item.request_id,
      title: item.title,
      note: item.location_name,
    }));
  }
  if (kind === "DAILY_CLOSING") {
    const { items } = await fetchBranchClosings({ limit: 20 }, signal);
    return items.map((item) => ({
      id: item.closing_id,
      title: `Chốt sổ ${item.location_name}`,
      note: `${formatDateVi(item.closing_date)} · ${formatNumberVi(item.system_orders_count)} đơn`,
    }));
  }
  const { export_runs } = await fetchReportsWorkspace(signal);
  return export_runs
    .filter((run) => run.status === "SUCCEEDED")
    .slice(0, 15)
    .map((run) => ({
      id: run.export_id,
      title: run.report_title || run.artifact_filename || "Báo cáo",
      note: run.export_format.toUpperCase(),
    }));
}

/** Pick a product or document to send. A report goes out at once; the others wait beside the text. */
export function ShareCardDialog({
  conversationId,
  user,
  onClose,
  onPick,
  onShared,
}: {
  conversationId: string;
  user: AuthUserPublic;
  onClose: () => void;
  onPick: (card: AttachedCard) => void;
  onShared: (message: MessageItem) => void;
}) {
  const [kind, setKind] = useState<Kind>("PRODUCT");
  const [needle, setNeedle] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [failure, setFailure] = useState<string | null>(null);
  const can = (permission: string) => user.permissions.includes(permission);
  const { data, error, loading, reload } = useRequest(
    `${kind}|${kind === "PRODUCT" ? (needle ?? "") : ""}`,
    (signal) => loadChoices(kind, needle ?? "", signal),
    "Chưa tải được danh sách.",
  );
  const kinds: { value: Kind; label: string }[] = [{ value: "PRODUCT", label: "Sản phẩm" }];
  if (can("branch_requests:create") || can("branch_requests:approve")) {
    kinds.push({ value: "BRANCH_REQUEST", label: "Đề xuất" });
  }
  if (can("branch_closing:view")) kinds.push({ value: "DAILY_CLOSING", label: "Chốt sổ" });
  if (can("analytics:view")) kinds.push({ value: "REPORT_EXPORT", label: "Báo cáo" });

  const choose = async (choice: Choice) => {
    if (kind !== "REPORT_EXPORT") {
      onPick({ card_type: kind, entity_id: choice.id, label: choice.title });
      return;
    }
    setBusy(true);
    setFailure(null);
    try {
      onShared(await shareReportToConversation(conversationId, choice.id));
    } catch (reason) {
      setFailure(formatUserFacingError(reason, "Chưa gửi được báo cáo."));
      setBusy(false);
    }
  };

  return (
    <Dialog title="Đính kèm sản phẩm hoặc chứng từ" onClose={onClose} testId="share-card">
      <div className="space-y-3">
        {kinds.length > 1 ? (
          <Segmented label="Loại thẻ" options={kinds} value={kind} onChange={setKind} />
        ) : null}
        {kind === "PRODUCT" ? (
          <SearchBox value={needle} onCommit={setNeedle} placeholder="Tìm mặt hàng" />
        ) : null}
        {failure ? <LoadError message={failure} /> : null}
        {error ? (
          <LoadError message={error} onRetry={reload} />
        ) : loading || !data ? (
          <Skeleton className="h-48 w-full rounded-xl" />
        ) : data.length === 0 ? (
          <EmptyNote title="Chưa có mục nào để đính kèm" />
        ) : (
          <ul className="divide-y divide-border">
            {data.map((choice) => (
              <li key={choice.id}>
                <button
                  type="button"
                  disabled={busy}
                  onClick={() => void choose(choice)}
                  className="w-full cursor-pointer rounded-lg px-2 py-2.5 text-left hover:bg-surface-subtle focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary disabled:opacity-60"
                >
                  <span className="block text-sm font-semibold text-on-surface">{choice.title}</span>
                  <span className="block text-xs text-text-secondary">{choice.note}</span>
                </button>
              </li>
            ))}
          </ul>
        )}
      </div>
    </Dialog>
  );
}
