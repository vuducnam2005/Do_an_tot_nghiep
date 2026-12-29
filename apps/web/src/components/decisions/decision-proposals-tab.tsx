"use client";

import { useMemo, useState } from "react";
import {
  Calendar,
  ClipboardCheck,
  FilePlus2,
  Info,
  RefreshCw,
  Search,
  UserCheck,
} from "lucide-react";
import {
  DecisionSlideDrawer,
  ProposalDetailContent,
} from "@/components/decisions/decision-drawers";
import {
  formatTaskStatusVi,
  getExecutionStatusLabel,
  getPriorityTierMeta,
  getProposalStatusMeta,
  getProposalTypeLabel,
} from "@/components/decisions/decision-helpers";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { formatDateVi, formatNumberVi } from "@/lib/formatters/retail";
import { cn } from "@/lib/utils";
import type {
  DecisionProposalDetailResponse,
  DecisionProposalStatus,
  DecisionWorkspaceResponse,
} from "@/types/decisions-governance";

export type ProposalStatusFilter = "ALL" | DecisionProposalStatus;

interface DecisionProposalsTabProps {
  workspace: DecisionWorkspaceResponse | null;
  workspaceStatus: "loading" | "ready" | "error";
  workspaceError: string;
  onRetryWorkspace: () => void;
  selectedProposalId: string | null;
  onSelectProposal: (proposalId: string | null) => void;
  detail: DecisionProposalDetailResponse | null;
  detailLoading: boolean;
  detailError: string;
  statusFilter: ProposalStatusFilter;
  onStatusFilterChange: (next: ProposalStatusFilter) => void;
  onOpenCreateDrawer: () => void;
  onProposalMutated: (
    detail: DecisionProposalDetailResponse,
    nextTab?: "proposals" | "outcomes",
  ) => void;
  onRefreshWorkspace: () => Promise<void>;
  onOpenLinkedTask?: (taskId: string) => void;
}

const STATUS_FILTER_DEFS: readonly {
  value: ProposalStatusFilter;
  label: string;
}[] = [
  { value: "ALL", label: "Tất cả" },
  { value: "PENDING_APPROVAL", label: "Chờ phê duyệt" },
  { value: "APPROVED", label: "Đã duyệt" },
  { value: "DRAFT", label: "Bản nháp" },
  { value: "REJECTED", label: "Từ chối" },
];

export function DecisionProposalsTab({
  workspace,
  workspaceStatus,
  workspaceError,
  onRetryWorkspace,
  selectedProposalId,
  onSelectProposal,
  detail,
  detailLoading,
  detailError,
  statusFilter,
  onStatusFilterChange,
  onOpenCreateDrawer,
  onProposalMutated,
  onRefreshWorkspace,
  onOpenLinkedTask,
}: DecisionProposalsTabProps) {
  const [searchQuery, setSearchQuery] = useState("");
  const [mobileDrawerOpen, setMobileDrawerOpen] = useState(false);
  const [actionError, setActionError] = useState("");
  const [actionFeedback, setActionFeedback] = useState("");

  const allProposals = useMemo(
    () => workspace?.proposals ?? [],
    [workspace?.proposals],
  );

  const countByStatus = useMemo(() => {
    const counts: Record<ProposalStatusFilter, number> = {
      ALL: allProposals.length,
      PENDING_APPROVAL: 0,
      APPROVED: 0,
      DRAFT: 0,
      REJECTED: 0,
      SUPERSEDED: 0,
      CANCELLED: 0,
    };
    for (const item of allProposals) {
      counts[item.status] = (counts[item.status] ?? 0) + 1;
    }
    return counts;
  }, [allProposals]);

  const filteredProposals = useMemo(() => {
    const needle = searchQuery.trim().toLowerCase();
    return allProposals.filter((item) => {
      if (statusFilter !== "ALL" && item.status !== statusFilter) {
        return false;
      }
      if (!needle) return true;
      return (
        item.title.toLowerCase().includes(needle) ||
        item.proposal_code.toLowerCase().includes(needle) ||
        item.scope_summary_vi.toLowerCase().includes(needle) ||
        (item.assignee_display_name ?? "").toLowerCase().includes(needle)
      );
    });
  }, [allProposals, statusFilter, searchQuery]);

  const handlePickProposal = (pid: string) => {
    if (pid !== selectedProposalId) {
      setActionError("");
      setActionFeedback("");
    }
    onSelectProposal(pid);
    setMobileDrawerOpen(true);
  };

  if (workspaceStatus === "loading") {
    return (
      <div className="space-y-4" aria-label="Đang tải danh sách đề xuất quyết định">
        <Skeleton className="h-16 w-full rounded-xl" />
        <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
          <Skeleton className="h-80 w-full rounded-xl lg:col-span-5" />
          <Skeleton className="h-80 w-full rounded-xl lg:col-span-7" />
        </div>
      </div>
    );
  }

  if (workspaceStatus === "error") {
    return (
      <Card className="border-danger-border bg-danger-bg/50" role="alert">
        <CardHeader>
          <CardTitle className="text-danger-text">
            Không thể tải danh sách đề xuất và phê duyệt
          </CardTitle>
          <CardDescription className="text-danger-text/90">
            {workspaceError}
          </CardDescription>
        </CardHeader>
        <CardContent>
          <Button type="button" variant="outline" size="sm" onClick={onRetryWorkspace}>
            <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />
            <span>Thử tải lại</span>
          </Button>
        </CardContent>
      </Card>
    );
  }

  const detailNode = !selectedProposalId ? (
    <Card className="border-dashed bg-neutral">
      <CardContent className="flex min-h-[280px] flex-col items-center justify-center text-center">
        <Info className="h-8 w-8 text-text-muted" aria-hidden="true" />
        <p className="mt-2 text-sm font-medium text-on-surface">
          Chọn một đề xuất bên trái để xem chi tiết, phê duyệt và lịch sử xử lý
        </p>
      </CardContent>
    </Card>
  ) : detailLoading ? (
    <div className="space-y-3">
      <Skeleton className="h-36 w-full rounded-xl" />
      <Skeleton className="h-44 w-full rounded-xl" />
      <Skeleton className="h-36 w-full rounded-xl" />
    </div>
  ) : detailError ? (
    <Card className="border-danger-border bg-danger-bg/50" role="alert">
      <CardContent className="p-4 text-xs text-danger-text">
        {detailError}
      </CardContent>
    </Card>
  ) : detail ? (
    <ProposalDetailContent
      key={`${detail.proposal.proposal_id}-v${detail.proposal.current_version}-${detail.proposal.status}-${detail.proposal.assignee_user_id ?? "none"}-${detail.proposal.is_evidence_stale}-${detail.proposal.linked_task_id ?? "notask"}`}
      workspace={workspace}
      detail={detail}
      actionError={actionError}
      actionFeedback={actionFeedback}
      onSetActionError={setActionError}
      onSetActionFeedback={setActionFeedback}
      onProposalMutated={onProposalMutated}
      onRefreshWorkspace={onRefreshWorkspace}
      onOpenLinkedTask={onOpenLinkedTask}
    />
  ) : null;

  return (
    <div className="space-y-4">
      {/* Toolbar: Status pills + Search + Create CTA */}
      <div className="flex flex-col gap-3 rounded-xl border border-border bg-surface p-3.5 sm:flex-row sm:flex-wrap sm:items-center sm:justify-between">
        <div
          className="flex flex-wrap items-center gap-1.5"
          role="group"
          aria-label="Lọc trạng thái đề xuất"
        >
          {STATUS_FILTER_DEFS.map((opt) => {
            const active = statusFilter === opt.value;
            const cnt = countByStatus[opt.value] ?? 0;
            return (
              <button
                key={opt.value}
                type="button"
                aria-pressed={active}
                data-testid={`proposal-status-filter-${opt.value}`}
                onClick={() => onStatusFilterChange(opt.value)}
                className={cn(
                  "inline-flex cursor-pointer items-center gap-1.5 rounded-full border px-3 py-1.5 text-xs font-medium transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary",
                  active
                    ? "border-primary bg-primary text-white"
                    : "border-border bg-surface text-text-secondary hover:bg-neutral",
                )}
              >
                <span>{opt.label}</span>
                <span
                  className={cn(
                    "rounded-full px-1.5 py-0.2 text-[11px] font-semibold tabular-nums",
                    active
                      ? "bg-white/20 text-white"
                      : opt.value === "PENDING_APPROVAL" && cnt > 0
                        ? "bg-warning-bg text-warning-text"
                        : "bg-surface-subtle text-text-secondary",
                  )}
                >
                  {formatNumberVi(cnt)}
                </span>
              </button>
            );
          })}
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <div className="relative min-w-[200px] flex-1 sm:flex-initial">
            <Search
              className="pointer-events-none absolute top-2.5 left-2.5 h-3.5 w-3.5 text-text-muted"
              aria-hidden="true"
            />
            <input
              type="search"
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              placeholder="Tìm đề xuất, chi nhánh, người phụ trách..."
              aria-label="Tìm kiếm đề xuất"
              className="h-9 w-full rounded-lg border border-border-strong bg-surface pr-2.5 pl-8 text-xs text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
            />
          </div>

          {workspace?.can_propose ? (
            <Button
              type="button"
              size="sm"
              data-testid="decision-open-create-btn"
              onClick={onOpenCreateDrawer}
            >
              <FilePlus2 className="h-4 w-4" aria-hidden="true" />
              <span>
                {workspace.can_approve
                  ? "Ban hành quyết định mới"
                  : "Lập đề xuất mới"}
              </span>
            </Button>
          ) : null}
        </div>
      </div>

      {/* Master-Detail Layout (Desktop split / Mobile slide drawer) */}
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-12 items-start">
        <div className="space-y-2.5 lg:col-span-5">
          {filteredProposals.length === 0 ? (
            <Card className="border-dashed bg-neutral">
              <CardContent className="flex flex-col items-center justify-center py-10 text-center">
                <ClipboardCheck className="h-8 w-8 text-text-muted" aria-hidden="true" />
                <p className="mt-2 text-sm font-semibold text-on-surface">
                  Không có đề xuất nào trong bộ lọc này
                </p>
                <p className="mt-1 max-w-sm text-xs text-text-secondary">
                  Bạn có thể đổi trạng thái lọc hoặc tạo đề xuất trực tiếp từ danh sách Cần xử lý.
                </p>
                {statusFilter !== "ALL" || searchQuery ? (
                  <Button
                    type="button"
                    size="sm"
                    variant="outline"
                    className="mt-3"
                    onClick={() => {
                      onStatusFilterChange("ALL");
                      setSearchQuery("");
                    }}
                  >
                    Xem toàn bộ đề xuất
                  </Button>
                ) : null}
              </CardContent>
            </Card>
          ) : (
            <div className="space-y-2.5" data-testid="decision-proposals-list">
              {filteredProposals.map((item) => {
                const stMeta = getProposalStatusMeta(item.status);
                const tierMeta = getPriorityTierMeta(item.priority_tier);
                const isSelected = selectedProposalId === item.proposal_id;
                const execLabel = item.execution_status
                  ? getExecutionStatusLabel(item.execution_status)
                  : item.linked_task_status
                    ? formatTaskStatusVi(item.linked_task_status)
                    : null;

                return (
                  <button
                    key={item.proposal_id}
                    type="button"
                    data-testid={`proposal-list-item-${item.proposal_id}`}
                    onClick={() => handlePickProposal(item.proposal_id)}
                    className={cn(
                      "w-full cursor-pointer rounded-xl border p-4 text-left transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary",
                      isSelected
                        ? "border-primary bg-primary-soft/45 ring-1 ring-primary/20"
                        : "border-border bg-surface hover:border-border-strong hover:bg-neutral/50",
                    )}
                  >
                    <div className="flex flex-wrap items-start justify-between gap-2">
                      <div className="min-w-0 flex-1">
                        <div className="flex flex-wrap items-center gap-1.5 text-[11px] text-text-muted">
                          <span className="font-medium">{item.proposal_code}</span>
                          <span>·</span>
                          <span>{getProposalTypeLabel(item.proposal_type)}</span>
                        </div>
                        <h3 className="mt-0.5 text-sm font-semibold text-on-surface">
                          {item.title}
                        </h3>
                      </div>
                      <Badge variant={stMeta.variant}>{stMeta.label}</Badge>
                    </div>

                    <div className="mt-2 flex flex-wrap items-center gap-1.5">
                      <Badge variant={tierMeta.variant}>{tierMeta.label}</Badge>
                      {execLabel ? (
                        <Badge variant="teal">Thực hiện: {execLabel}</Badge>
                      ) : null}
                      {item.is_evidence_stale ? (
                        <Badge variant="warning">Cần đồng bộ số liệu mới</Badge>
                      ) : null}
                      {item.has_outcome ? (
                        <Badge variant="success">Đã ghi nhận kết quả</Badge>
                      ) : null}
                    </div>

                    <div className="mt-2.5 flex flex-wrap items-center justify-between gap-2 border-t border-border/60 pt-2 text-xs text-text-secondary">
                      <span className="truncate">{item.scope_summary_vi}</span>
                      <div className="flex flex-wrap items-center gap-3 tabular-nums">
                        <span className="inline-flex items-center gap-1">
                          <UserCheck className="h-3.5 w-3.5 text-text-muted" aria-hidden="true" />
                          <strong className="font-medium text-on-surface">
                            {item.assignee_display_name ?? "Chưa giao"}
                          </strong>
                        </span>
                        {item.due_date ? (
                          <span className="inline-flex items-center gap-1 text-text-muted">
                            <Calendar className="h-3.5 w-3.5" aria-hidden="true" />
                            <span>{formatDateVi(item.due_date)}</span>
                          </span>
                        ) : null}
                      </div>
                    </div>
                  </button>
                );
              })}
            </div>
          )}
        </div>

        {/* Desktop Detail Panel */}
        <div className="hidden lg:col-span-7 lg:block">{detailNode}</div>
      </div>

      {/* Mobile / Tablet Slide-over Drawer for Selected Proposal */}
      <div className="lg:hidden">
        <DecisionSlideDrawer
          open={mobileDrawerOpen && Boolean(selectedProposalId)}
          title={detail?.proposal.title ?? "Chi tiết đề xuất"}
          subtitle={detail?.proposal.scope_summary_vi}
          onClose={() => setMobileDrawerOpen(false)}
          testId="proposal-mobile-detail-drawer"
        >
          {detailNode}
        </DecisionSlideDrawer>
      </div>
    </div>
  );
}
