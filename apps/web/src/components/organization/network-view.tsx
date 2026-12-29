"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";
import { Boxes, Building2, CircleCheck, Megaphone, Plus, Wallet } from "lucide-react";
import { IssueDirectiveDialog } from "@/components/messaging/policies/issue-directive-dialog";
import { PlaceCard } from "@/components/organization/place-card";
import { PlaceDialog } from "@/components/organization/place-dialog";
import { ChangeBadge } from "@/components/shared/change-badge";
import { FigureCard, FigureRow } from "@/components/shared/figure-card";
import { LoadError } from "@/components/shared/load-state";
import { describePeriod, PeriodPicker, periodQuery, readPeriod } from "@/components/shared/period";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { openDirectConversation } from "@/lib/api/messaging-client";
import { fetchOrgNetwork } from "@/lib/api/network-client";
import { fetchPolicyBoard } from "@/lib/api/policy-client";
import { fetchProfitOverview } from "@/lib/api/profit-client";
import { formatCompactVnd, formatNumberVi } from "@/lib/formatters/retail";
import { formatUserFacingError } from "@/lib/plain-language";
import { useRealtimeDomains } from "@/lib/realtime/system-pulse-client";
import { useRequest } from "@/lib/use-request";
import { useUrlParams } from "@/lib/use-url-params";
import type { NetworkPerson, NetworkPlace } from "@/types/network";

type Open =
  | { kind: "edit"; place: NetworkPlace | null }
  | { kind: "policy"; place: NetworkPlace }
  | null;

/** The whole chain on one page: a card for each store and the central warehouse. */
export function NetworkView({
  canManagePeople,
  canViewDecisions,
}: {
  canManagePeople: boolean;
  canViewDecisions: boolean;
}) {
  const router = useRouter();
  const [params, update] = useUrlParams();
  const [open, setOpen] = useState<Open>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [problem, setProblem] = useState<string | null>(null);

  const choice = readPeriod(params);
  const query = periodQuery(choice);
  const network = useRequest("network", fetchOrgNetwork, "Chưa tải được danh sách cơ sở.", "stores");
  const sales = useRequest(
    JSON.stringify(query),
    (signal) => fetchProfitOverview(query, signal),
    "Chưa tải được doanh thu các cơ sở.",
    "stores-sales",
  );
  const board = useRequest(
    canViewDecisions ? "board" : null,
    (signal) => fetchPolicyBoard({ page: 1, pageSize: 1 }, signal),
    "Chưa tải được số việc cần quyết định.",
    "stores-decisions",
  );
  useRealtimeDomains(
    [
      "org_ops",
      "sales",
      "commerce_orders",
      "inventory",
      "purchasing_finance",
      "decisions_alerts",
      "messages_directives",
    ],
    () => {
      network.reload({ silent: true });
      sales.reload({ silent: true });
      board.reload({ silent: true });
    },
    { debounceMs: 300 },
  );

  const places = network.data?.places ?? [];
  const stores = places.filter((place) => place.location_type === "STORE" && place.status === "ACTIVE");
  const branchOf = (place: NetworkPlace) => {
    if (!sales.data) return sales.error ? null : undefined;
    const branch = sales.data.branches.find((item) => item.location_id === place.location_id);
    return branch
      ? { revenue: branch.net_revenue, growth: branch.previous?.net_revenue_growth_pct ?? null }
      : null;
  };
  const decisionsOf = (place: NetworkPlace) => {
    if (!board.data) return canViewDecisions && !board.error ? undefined : null;
    const row = board.data.locations.find((item) => item.location_id === place.location_id);
    return row ? { waiting: row.undecided_count, urgent: row.urgent_count } : null;
  };

  const message = async (person: NetworkPerson) => {
    setProblem(null);
    try {
      const conversation = await openDirectConversation(person.user_id);
      router.push(`/messages?conversation=${encodeURIComponent(conversation.conversation_id)}`);
    } catch (reason) {
      setProblem(formatUserFacingError(reason, "Chưa mở được cuộc trò chuyện. Vui lòng thử lại."));
    }
  };

  const period = describePeriod(sales.data?.period ?? null);
  return (
    <div className="space-y-4" data-testid="network-view">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <PeriodPicker choice={choice} range={sales.data?.available_range ?? null} onChange={update} />
        <Button className="h-10" onClick={() => setOpen({ kind: "edit", place: null })} data-testid="place-add">
          <Plus className="h-4 w-4" aria-hidden="true" />
          Thêm cơ sở
        </Button>
      </div>

      <FigureRow label="Toàn mạng lưới">
        <FigureCard
          hero
          icon={Wallet}
          label="Doanh thu toàn mạng lưới"
          value={sales.data ? formatCompactVnd(sales.data.totals.net_revenue) : "—"}
          change={<ChangeBadge value={sales.data?.previous?.net_revenue_growth_pct} />}
          note={period || undefined}
          loading={sales.loading && !sales.data}
          testId="network-revenue"
        />
        <FigureCard
          tone="blue"
          icon={Building2}
          label="Mạng lưới"
          value={
            network.data
              ? `${formatNumberVi(network.data.store_count)} cơ sở + ${formatNumberVi(network.data.warehouse_count)} kho`
              : "—"
          }
          note="Đang hoạt động"
          loading={network.loading && !network.data}
          testId="network-places"
        />
        <FigureCard
          tone="teal"
          icon={Boxes}
          label="Tồn kho toàn chuỗi"
          value={network.data ? formatNumberVi(network.data.stock_units) : "—"}
          note="Sản phẩm, gồm cả Kho trung tâm"
          loading={network.loading && !network.data}
          testId="network-stock"
        />
        <FigureCard
          tone="violet"
          icon={Megaphone}
          label="Quản lý cơ sở"
          value={
            network.data
              ? `${formatNumberVi(network.data.manager_count)} quản lý`
              : "—"
          }
          note={
            network.data
              ? `${formatNumberVi(network.data.policies_running)} chính sách đang triển khai`
              : undefined
          }
          loading={network.loading && !network.data}
          testId="network-people"
        />
      </FigureRow>

      {notice ? (
        <p
          role="status"
          className="flex items-center gap-2 rounded-xl border border-success-border bg-success-bg px-4 py-3 text-sm font-medium text-success-text"
        >
          <CircleCheck className="h-4 w-4 shrink-0" aria-hidden="true" />
          {notice}
        </p>
      ) : null}
      {problem ? <LoadError message={problem} /> : null}
      {network.error ? <LoadError message={network.error} onRetry={network.reload} /> : null}
      {sales.error ? <LoadError message={sales.error} onRetry={sales.reload} /> : null}
      {board.error ? <LoadError message={board.error} onRetry={board.reload} /> : null}

      <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
        {network.data
          ? places.map((place) => (
              <PlaceCard
                key={place.location_id}
                place={place}
                sales={branchOf(place)}
                decisions={decisionsOf(place)}
                chainStock={network.data?.stock_units ?? 0}
                canManagePeople={canManagePeople}
                onEdit={() => setOpen({ kind: "edit", place })}
                onMessage={(person) => void message(person)}
                onSendPolicy={() => setOpen({ kind: "policy", place })}
              />
            ))
          : network.loading
            ? [0, 1, 2, 3, 4, 5].map((item) => <Skeleton key={item} className="h-96 rounded-xl" />)
            : null}
      </div>

      {open?.kind === "edit" ? (
        <PlaceDialog
          place={open.place}
          onClose={() => setOpen(null)}
          onSaved={(text) => {
            setOpen(null);
            setNotice(text);
            network.reload();
          }}
        />
      ) : null}
      {open?.kind === "policy" ? (
        <IssueDirectiveDialog
          stores={stores.map((store) => ({
            location_id: store.location_id,
            location_name: store.location_name,
            manager_name: store.managers[0]?.display_name ?? null,
          }))}
          initialStoreId={open.place.location_id}
          onClose={() => setOpen(null)}
          onIssued={(item) => {
            setOpen(null);
            setNotice(`Đã gửi ${item.code} tới ${item.is_chain_wide ? "toàn chuỗi" : `${item.store_count} cơ sở`}.`);
            network.reload();
          }}
        />
      ) : null}
    </div>
  );
}
