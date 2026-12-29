"use client";

import { useState } from "react";
import dynamic from "next/dynamic";
import { useRouter } from "next/navigation";
import { Plus, RefreshCw } from "lucide-react";
import { useNotificationCenter } from "@/components/layout/notification-center-provider";
import { BudgetOptimizerBar } from "@/components/decisions/budget-optimizer-bar";
import {
  resolveView,
  VIEW_TARGET,
  type DecisionView,
} from "@/components/decisions/decision-routes";
import { IssuedPolicies } from "@/components/decisions/issued-policies";
import { PolicyCommandKpis } from "@/components/decisions/policy-command-kpis";
import { PolicyDialogs, type OpenPolicy } from "@/components/decisions/policy-dialogs";
import {
  buildDecisionsHref,
  HORIZON_OPTIONS,
  parseHorizon,
  parseLane,
  parsePolicyGroup,
  parsePolicyKind,
  POLICY_GROUP_OPTIONS,
} from "@/components/decisions/policy-helpers";
import { PolicyLanes } from "@/components/decisions/policy-lanes";
import { PolicyPipeline } from "@/components/decisions/policy-pipeline";
import { PolicyQueue } from "@/components/decisions/policy-queue";
import { StorefrontSignalsStrip } from "@/components/decisions/storefront-signals-strip";
import { useDecisionWorkspace } from "@/components/decisions/use-decision-workspace";
import { usePolicyBoard } from "@/components/decisions/use-policy-board";
import { DataStatusBar } from "@/components/shared/data-status-bar";
import { SearchBox } from "@/components/shared/search-box";
import { StorePills } from "@/components/shared/store-pills";
import { Button } from "@/components/ui/button";
import { CountBadge } from "@/components/ui/count-badge";
import { PageTabs } from "@/components/ui/page-tabs";
import { Segmented } from "@/components/ui/segmented";
import { Skeleton } from "@/components/ui/skeleton";
import { formatDateVi } from "@/lib/formatters/retail";
import { useRealtimeDomains } from "@/lib/realtime/system-pulse-client";
import { useUrlParams } from "@/lib/use-url-params";
import { cn } from "@/lib/utils";

const panelLoading = () => <Skeleton className="h-96 w-full rounded-xl" />;
const AlertsView = dynamic(
  () => import("@/components/alerts/alerts-view").then((m) => m.AlertsView),
  { loading: panelLoading },
);
const DecisionRecordsPanel = dynamic(
  () => import("@/components/decisions/decision-records-panel").then((m) => m.DecisionRecordsPanel),
  { loading: panelLoading },
);
const ProposalCreateDrawer = dynamic(() =>
  import("@/components/decisions/decision-drawers").then((m) => m.ProposalCreateDrawer),
);

const HORIZONS = HORIZON_OPTIONS.map((days) => ({
  value: days,
  ariaLabel: days === 1 ? "Hôm nay" : `${days} ngày`,
  testId: days === 1 ? "decision-window-today" : `decision-window-${days}`,
  label:
    days === 1 ? (
      <span className="inline-flex items-center gap-1.5">
        <span
          aria-hidden="true"
          className="h-2 w-2 shrink-0 rounded-full bg-emerald-500"
        />
        <span>Hôm nay</span>
      </span>
    ) : (
      `${days} ngày`
    ),
}));

export interface DecisionAccess {
  userId: number | null;
  isScoped: boolean;
  canPropose: boolean;
  canApprove: boolean;
  canViewAlerts: boolean;
  canTriageAlerts: boolean;
  canCreateTasks: boolean;
  canManageAlertRules: boolean;
  canViewOrg: boolean;
  canViewDirectives: boolean;
}

export function DecisionsView({ access }: { access: DecisionAccess }) {
  const router = useRouter();
  const [params, update] = useUrlParams();
  const { summary } = useNotificationCenter();

  const view = resolveView(params, {
    alerts: access.canViewAlerts,
    directives: access.canViewDirectives,
  });
  const locationId = params.get("location_id") || null;
  const productId = params.get("product_id") || null;
  const proposalId = params.get("proposal_id");
  const policyKind = parsePolicyKind(params.get("policy"));
  const lane = parseLane(params.get("lane"));
  const group = parsePolicyGroup(params.get("group"));
  const search = params.get("q");
  const showMinor = params.get("minor") === "1";
  const horizonDays = parseHorizon(params.get("window"));
  const state = usePolicyBoard({
    locationId,
    productId,
    lane,
    group,
    showMinor,
    horizonDays,
    q: search,
  });
  const { board } = state;

  useRealtimeDomains(
    [
      "decisions_alerts",
      "inventory",
      "sales",
      "commerce_orders",
      "purchasing_finance",
      "promotions_vouchers",
      "customers_reviews",
      "messages_directives",
    ],
    () => {
      state.reload();
    },
    { debounceMs: 300 },
  );

  const [open, setOpen] = useState<OpenPolicy | null>(null);
  const [closedLink, setClosedLink] = useState<string | null>(null);
  const [creating, setCreating] = useState(0);
  const create = useDecisionWorkspace(locationId, creating > 0);

  const canApprove = access.canApprove && board?.can_approve !== false;
  const canSubmit = access.canPropose && board?.can_submit !== false;

  // A link from the bell names one product: show its policy at once, until the user closes it.
  const linkKey =
    productId && policyKind ? `${locationId ?? ""}:${productId}:${policyKind}` : null;
  const linked =
    linkKey && linkKey !== closedLink && state.status === "ready"
      ? (board?.cards.find((card) => card.product_id === productId && card.kind === policyKind) ??
        null)
      : null;
  const opened: OpenPolicy | null =
    open ??
    (linked
      ? { mode: linked.state === "READY" && canSubmit ? "decide" : "evidence", card: linked }
      : null);

  const show = (next: DecisionView, extra: Record<string, string | null> = {}) =>
    update({ ...VIEW_TARGET[next], proposal_id: null, task_id: null, alert_id: null, ...extra });

  const stores = (board?.locations ?? [])
    .filter((place) => place.is_store || place.undecided_count > 0)
    .map((place) => ({
      id: place.location_id,
      code: place.location_code,
      name: place.location_name,
      count: place.undecided_count,
      urgent: place.urgent_count > 0,
    }));

  const subViews: { id: DecisionView; label: string; count?: number }[] = [
    { id: "running", label: "Đang thực thi", count: board?.kpis.pending_approval_count },
    ...(access.canViewDirectives
      ? [{ id: "issued" as const, label: "Chính sách đã ban hành" }]
      : []),
    { id: "outcomes", label: "Kết quả sau áp dụng" },
    ...(access.canViewAlerts
      ? [
          { id: "tasks" as const, label: "Việc cần làm" },
          { id: "inbox" as const, label: "Cảnh báo", count: summary?.alerts.unread_count },
        ]
      : []),
  ];
  const chips = [
    ...(productId
      ? [
          {
            key: "product",
            label: "Đang xem một mặt hàng",
            onClear: () => update({ product_id: null, policy: null }),
          },
        ]
      : []),
    ...(group
      ? [
          {
            key: "group",
            label: POLICY_GROUP_OPTIONS.find((option) => option.value === group)?.label ?? "",
            onClear: () => update({ group: null }),
          },
        ]
      : []),
  ];
  const filtered = Boolean(lane || group || search || productId);

  return (
    <div data-testid="decisions-workbench" className="space-y-4">
      <DataStatusBar quiet onNewFigures={state.reload} />
      <StorePills
        testId="decision-stores"
        stores={stores}
        value={locationId}
        locked={access.isScoped && stores.length <= 1}
        allCount={board?.chain_undecided_count}
        onChange={(id) => update({ location_id: id, product_id: null, policy: null })}
      />
      <PageTabs
        label="Quyết định"
        active={view === "queue" ? "queue" : "follow"}
        tabs={[
          { id: "queue", label: "Cần quyết định", testId: "tab-queue" },
          {
            id: "follow",
            label: "Đang thực thi & Lịch sử chính sách",
            short: "Thực thi & Lịch sử",
            testId: "tab-follow",
          },
        ]}
        onSelect={(tab) => show(tab === "queue" ? "queue" : "running")}
      >
        {board?.as_of_sales_date ? (
          <span className="hidden text-xs text-text-secondary tabular-nums md:inline">
            Bán hàng đến {formatDateVi(board.as_of_sales_date)}
          </span>
        ) : null}
        <Button
          variant="ghost"
          size="icon"
          aria-label="Làm mới"
          data-testid="policy-refresh"
          disabled={state.refreshing}
          onClick={state.reload}
        >
          <RefreshCw
            className={cn("h-4 w-4", state.refreshing && "motion-safe:animate-spin")}
            aria-hidden="true"
          />
        </Button>
      </PageTabs>

      {view === "queue" ? (
        <>
          <PolicyCommandKpis
            board={board}
            activeLane={lane}
            onSelectLane={(next) => update({ lane: next, group: null, minor: null })}
            onOpenOutcomes={() => show("outcomes")}
          />
          <BudgetOptimizerBar
            locationId={locationId}
            horizonDays={horizonDays}
            costVisible={board?.cost_visible !== false}
            canApprove={canApprove}
            onExecuted={state.reload}
          />
          <StorefrontSignalsStrip
            locationId={locationId}
            canApprove={canApprove}
            canPropose={canSubmit}
          />
          <PolicyLanes
            board={board}
            active={lane}
            onSelect={(next) => update({ lane: next, group: null, minor: null })}
          />
          <div className="flex flex-wrap items-center gap-2">
            <SearchBox
              className="min-w-0 flex-1 sm:max-w-sm"
              testId="policy-search"
              placeholder="Tìm mặt hàng"
              value={search}
              onCommit={(next) => update({ q: next })}
            />
            <Segmented
              label="Tính nhu cầu cho số ngày tới"
              options={HORIZONS}
              value={horizonDays}
              onChange={(days) => update({ window: days === 7 ? null : String(days) })}
            />
          </div>
          <PolicyQueue
            state={state}
            chips={chips}
            highlightedProductId={productId}
            canApprove={canApprove}
            canSubmit={canSubmit}
            onDecide={(card) => setOpen({ mode: "decide", card })}
            onEvidence={(card) => setOpen({ mode: "evidence", card })}
            onShowMinor={() => update({ lane: "CLEAR_STOCK", group: null, minor: "1" })}
            onClearFilters={
              filtered
                ? () => update({ lane: null, group: null, q: null, product_id: null, policy: null })
                : null
            }
          />
        </>
      ) : (
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div
            role="group"
            aria-label="Theo dõi sau quyết định"
            className="flex min-w-0 gap-1.5 overflow-x-auto p-0.5 [scrollbar-width:none]"
          >
            {subViews.map((item) => {
              const chosen = item.id === view || (view === "records" && item.id === "running");
              return (
                <button
                  key={item.id}
                  type="button"
                  aria-pressed={chosen}
                  data-testid={`follow-${item.id}`}
                  onClick={() => show(item.id)}
                  className={cn(
                    "inline-flex h-9 shrink-0 cursor-pointer items-center gap-1.5 rounded-full border px-3.5 text-[13px] font-medium whitespace-nowrap transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary",
                    chosen
                      ? "border-primary bg-primary-soft text-primary"
                      : "border-border-strong bg-surface text-on-surface hover:border-primary",
                  )}
                >
                  {item.label}
                  <CountBadge count={item.count} label="việc đang chờ" size="xs" />
                </button>
              );
            })}
          </div>
          {access.canPropose && (view === "running" || view === "records") ? (
            <Button
              variant="outline"
              className="h-9"
              data-testid="proposal-create"
              onClick={() => setCreating((value) => value + 1)}
            >
              <Plus className="h-4 w-4" aria-hidden="true" />
              Tạo đề xuất khác
            </Button>
          ) : null}
        </div>
      )}

      {view === "running" ? (
        <PolicyPipeline locationId={locationId} onChanged={state.reload} />
      ) : null}
      {view === "issued" ? <IssuedPolicies locationId={locationId} /> : null}
      {view === "records" || view === "outcomes" ? (
        <DecisionRecordsPanel
          mode={view}
          locationId={locationId}
          proposalId={proposalId}
          onSelectProposal={(id) => show(view, { proposal_id: id })}
          onOpenRecords={() => show("records")}
          onOpenOutcomes={(id) => show("outcomes", { proposal_id: id })}
          onOpenTask={
            access.canViewAlerts ? (taskId) => show("tasks", { task_id: taskId }) : undefined
          }
          onCreate={() => setCreating((value) => value + 1)}
          onChanged={state.reload}
        />
      ) : null}
      {view === "inbox" || view === "tasks" ? (
        <AlertsView
          key={`${view}-${locationId ?? "all"}`}
          currentUserId={access.userId}
          canViewAlerts={access.canViewAlerts}
          canTriageAlerts={access.canTriageAlerts}
          canCreateTasks={access.canCreateTasks}
          canManageRules={access.canManageAlertRules}
          canViewOrg={access.canViewOrg}
          isScopedUser={access.isScoped}
          embedded
          defaultSubtab={view === "tasks" ? "tasks" : "inbox"}
          externalLocationId={locationId ?? undefined}
        />
      ) : null}

      <PolicyDialogs
        open={opened}
        horizonDays={horizonDays}
        canApprove={canApprove}
        canSubmit={canSubmit}
        onChange={(next) => {
          setOpen(next);
          if (!next) setClosedLink(linkKey);
        }}
        onDone={state.reload}
      />
      {creating > 0 ? (
        <ProposalCreateDrawer
          key={creating}
          open
          workspace={create.workspace}
          canApproveDecisions={access.canApprove}
          initialPrefill={null}
          onClose={() => setCreating(0)}
          onOpenExistingProposal={(id) => {
            setCreating(0);
            show("records", { proposal_id: id });
          }}
          onRefreshWorkspace={create.load}
          onCreated={(created) => {
            setCreating(0);
            state.reload();
            router.push(
              buildDecisionsHref({
                ...VIEW_TARGET.records,
                locationId,
                proposalId: created.proposal.proposal_id,
              }),
              { scroll: false },
            );
          }}
        />
      ) : null}
    </div>
  );
}
