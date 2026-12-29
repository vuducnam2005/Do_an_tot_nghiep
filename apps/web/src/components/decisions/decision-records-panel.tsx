"use client";

import { useState } from "react";
import dynamic from "next/dynamic";
import { Skeleton } from "@/components/ui/skeleton";
import { AutoOutcomesScoreboard } from "@/components/decisions/auto-outcomes-scoreboard";
import type { ProposalStatusFilter } from "@/components/decisions/decision-proposals-tab";
import {
  useDecisionWorkspace,
  useProposalDetail,
} from "@/components/decisions/use-decision-workspace";
import { useRealtimeDomains } from "@/lib/realtime/system-pulse-client";
import type { DecisionWorkspaceResponse } from "@/types/decisions-governance";

const loading = () => <Skeleton className="h-96 w-full rounded-xl" />;
const DecisionProposalsTab = dynamic(
  () =>
    import("@/components/decisions/decision-proposals-tab").then((m) => m.DecisionProposalsTab),
  { loading },
);
const DecisionOutcomesTab = dynamic(
  () => import("@/components/decisions/decision-outcomes-tab").then((m) => m.DecisionOutcomesTab),
  { loading },
);

type RecordsMode = "records" | "outcomes";

function pickProposal(
  workspace: DecisionWorkspaceResponse | null,
  requested: string | null,
  mode: RecordsMode,
  statusFilter: ProposalStatusFilter,
): string | null {
  if (!workspace) return requested;
  const { proposals } = workspace;
  if (mode === "records") {
    if (requested && proposals.some((item) => item.proposal_id === requested)) return requested;
    const match = proposals.find(
      (item) => statusFilter === "ALL" || item.status === statusFilter,
    );
    return (match ?? proposals[0])?.proposal_id ?? null;
  }
  const approved = proposals.filter((item) => item.status === "APPROVED");
  if (requested && approved.some((item) => item.proposal_id === requested)) return requested;
  return (approved.find((item) => item.has_outcome) ?? approved[0])?.proposal_id ?? null;
}

/** Proposal files (create, review, assign) and the before/after results of approved ones. */
export function DecisionRecordsPanel({
  mode,
  locationId,
  proposalId,
  onSelectProposal,
  onOpenRecords,
  onOpenOutcomes,
  onOpenTask,
  onCreate,
  onChanged,
}: {
  mode: RecordsMode;
  locationId: string | null;
  proposalId: string | null;
  onSelectProposal: (proposalId: string | null) => void;
  onOpenRecords: () => void;
  onOpenOutcomes: (proposalId: string) => void;
  onOpenTask?: (taskId: string) => void;
  onCreate: () => void;
  onChanged: () => void;
}) {
  const [statusFilter, setStatusFilter] = useState<ProposalStatusFilter>("ALL");
  const { workspace, status, error, load } = useDecisionWorkspace(locationId, true);
  const selectedId = pickProposal(workspace, proposalId, mode, statusFilter);
  const detail = useProposalDetail(selectedId);

  useRealtimeDomains(
    ["decisions_alerts", "purchasing_finance", "inventory", "sales"],
    () => {
      void load();
      detail.reload();
    },
    { debounceMs: 300 },
  );

  const refresh = async () => {
    await load();
    onChanged();
  };

  if (mode === "outcomes") {
    return (
      <div className="space-y-5">
        <AutoOutcomesScoreboard locationId={locationId} />
        <DecisionOutcomesTab
          workspace={workspace}
          selectedProposalId={selectedId}
          onSelectProposal={onSelectProposal}
          detail={detail.detail}
          detailLoading={detail.loading || (!workspace && status === "loading")}
          detailError={detail.error || error}
          onProposalMutated={(updated) => {
            detail.replace(updated);
            void refresh();
          }}
          onRefreshWorkspace={refresh}
          onGoToProposalsTab={onOpenRecords}
        />
      </div>
    );
  }
  return (
    <DecisionProposalsTab
      workspace={workspace}
      workspaceStatus={status}
      workspaceError={error}
      onRetryWorkspace={() => void load()}
      selectedProposalId={selectedId}
      onSelectProposal={onSelectProposal}
      detail={detail.detail}
      detailLoading={detail.loading}
      detailError={detail.error}
      statusFilter={statusFilter}
      onStatusFilterChange={setStatusFilter}
      onOpenCreateDrawer={onCreate}
      onProposalMutated={(updated, nextTab) => {
        detail.replace(updated);
        onChanged();
        if (nextTab === "outcomes") onOpenOutcomes(updated.proposal.proposal_id);
      }}
      onRefreshWorkspace={refresh}
      onOpenLinkedTask={onOpenTask}
    />
  );
}
