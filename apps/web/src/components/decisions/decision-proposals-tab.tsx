"use client";

import { useRef, useState, type FormEvent } from "react";
import Link from "next/link";
import {
  AlertTriangle,
  CheckCircle2,
  ClipboardCheck,
  Clock,
  FilePlus2,
  History,
  Info,
  RefreshCw,
  Send,
  ShieldAlert,
  UserCheck,
  XCircle,
} from "lucide-react";
import {
  classifyDecisionGovernanceError,
  DECISION_PROPOSAL_TYPE_OPTIONS,
  formatDecisionSnapshotLabelVi,
  getAuditEventLabel,
  getExecutionModeMeta,
  getPriorityTierMeta,
  getProposalStatusMeta,
  getProposalTypeLabel,
  getRiskLevelMeta,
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
import {
  approveDecisionProposal,
  assignDecisionProposal,
  createDecisionProposal,
  createDecisionProposalVersion,
  executeDecisionProposalAction,
  rejectDecisionProposal,
  submitDecisionProposal,
} from "@/lib/api/client";
import {
  formatCurrency,
  formatDateTimeVi,
  formatDateVi,
  formatNumberVi,
} from "@/lib/formatters/retail";
import { sanitizeBusinessNote } from "@/lib/plain-language";
import { cn } from "@/lib/utils";
import type {
  CreateDecisionProposalPayload,
  DecisionProposalDetailResponse,
  DecisionProposalStatus,
  DecisionProposalType,
  DecisionWorkspaceResponse,
} from "@/types/decisions-governance";
import type { WindowDays } from "@/types/recommendations";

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
  prefillRequest: CreateDecisionProposalPayload | null;
  onClearPrefill: () => void;
  onProposalMutated: (
    detail: DecisionProposalDetailResponse,
    nextTab?: "proposals" | "outcomes",
  ) => void;
  onRefreshWorkspace: () => Promise<void>;
}

type StatusFilter = "ALL" | DecisionProposalStatus;

const STATUS_FILTERS: readonly { value: StatusFilter; label: string }[] = [
  { value: "ALL", label: "Tất cả" },
  { value: "PENDING_APPROVAL", label: "Chờ phê duyệt" },
  { value: "APPROVED", label: "Đã phê duyệt" },
  { value: "DRAFT", label: "Nháp" },
  { value: "REJECTED", label: "Từ chối" },
];

function CreateProposalFormCard({
  workspace,
  initialPrefill,
  onClose,
  onCreated,
  onRefreshWorkspace,
}: {
  workspace: DecisionWorkspaceResponse;
  initialPrefill: CreateDecisionProposalPayload | null;
  onClose: () => void;
  onCreated: (detail: DecisionProposalDetailResponse) => void;
  onRefreshWorkspace: () => Promise<void>;
}) {
  const [title, setTitle] = useState(initialPrefill?.title ?? "");
  const [summary, setSummary] = useState(initialPrefill?.summary ?? "");
  const [proposalType, setProposalType] = useState<DecisionProposalType>(
    initialPrefill?.proposal_type ?? "PRICE_ADJUSTMENT",
  );
  const [locationId, setLocationId] = useState(
    initialPrefill?.scope_filters?.location_id ?? "",
  );
  const [category, setCategory] = useState(
    initialPrefill?.scope_filters?.category ?? "",
  );
  const [externalProductId] = useState(
    initialPrefill?.scope_filters?.external_product_id ?? "",
  );
  const [windowDays, setWindowDays] = useState<WindowDays>(
    initialPrefill?.scope_filters?.window_days ?? 7,
  );
  const [sourceAlertKey] = useState<string | null>(
    initialPrefill?.source_alert_target_key ?? null,
  );
  const [linkedScenarioId, setLinkedScenarioId] = useState(
    initialPrefill?.linked_scenario_id ?? "",
  );
  const [linkedTargetId, setLinkedTargetId] = useState(
    initialPrefill?.linked_target_id ?? "",
  );
  const [assigneeId, setAssigneeId] = useState("");
  const [dueDate, setDueDate] = useState("");
  const [actionSummaryVi, setActionSummaryVi] = useState(
    initialPrefill?.action_summary_vi ?? "",
  );
  const [actionStepsRaw, setActionStepsRaw] = useState(
    (initialPrefill?.action_steps_vi ?? []).join("\n"),
  );
  const [submitImmediately, setSubmitImmediately] = useState(
    initialPrefill?.submit_immediately ?? true,
  );
  const [createBusy, setCreateBusy] = useState(false);
  const [createError, setCreateError] = useState("");

  const selectedTypeMeta = DECISION_PROPOSAL_TYPE_OPTIONS.find(
    (opt) => opt.value === proposalType,
  );

  const handleSubmit = async (event: FormEvent) => {
    event.preventDefault();
    if (!workspace.can_propose || createBusy) {
      return;
    }
    setCreateBusy(true);
    setCreateError("");
    try {
      const steps = actionStepsRaw
        .split("\n")
        .map((line) => line.trim())
        .filter(Boolean);
      const res = await createDecisionProposal({
        title: title.trim(),
        summary: summary.trim() || null,
        proposal_type: proposalType,
        scope_filters: {
          location_id: locationId || null,
          category: category || null,
          external_product_id: externalProductId || null,
          window_days: windowDays,
        },
        source_alert_target_key: sourceAlertKey,
        linked_scenario_id: linkedScenarioId || null,
        linked_target_id: linkedTargetId || null,
        assignee_user_id: assigneeId ? Number(assigneeId) : null,
        due_date: dueDate || null,
        action_summary_vi: actionSummaryVi.trim(),
        action_steps_vi: steps,
        submit_immediately: submitImmediately,
      });
      onCreated(res);
      await onRefreshWorkspace();
    } catch (error) {
      setCreateError(classifyDecisionGovernanceError(error));
    } finally {
      setCreateBusy(false);
    }
  };

  return (
    <Card data-testid="decision-create-form-card" className="border-primary/35">
      <CardHeader>
        <CardTitle className="text-base">Tạo đề xuất quyết định mới</CardTitle>
        <CardDescription>
          Đề xuất tự động chốt theo phiên dữ liệu phân tích hiện hành, tính điểm xếp hạng điều hành và lưu lịch sử kiểm toán.
        </CardDescription>
      </CardHeader>
      <CardContent>
        <form onSubmit={handleSubmit} className="space-y-4">
          {createError ? (
            <div
              role="alert"
              className="rounded-lg border border-danger-border bg-danger-bg px-3 py-2 text-xs text-danger-text"
            >
              {createError}
            </div>
          ) : null}

          <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
            <div>
              <label
                htmlFor="prop-title"
                className="mb-1 block text-xs font-medium text-text-secondary"
              >
                Tiêu đề đề xuất *
              </label>
              <input
                id="prop-title"
                type="text"
                required
                minLength={3}
                maxLength={160}
                value={title}
                onChange={(e) => setTitle(e.target.value)}
                placeholder="Ví dụ: Điều chỉnh giá bán nhóm Đồ uống tại Quận 1"
                className="h-9 w-full rounded-lg border border-border-strong bg-surface px-3 text-sm text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
              />
            </div>

            <div>
              <label
                htmlFor="prop-type"
                className="mb-1 block text-xs font-medium text-text-secondary"
              >
                Loại đề xuất *
              </label>
              <select
                id="prop-type"
                value={proposalType}
                onChange={(e) =>
                  setProposalType(e.target.value as DecisionProposalType)
                }
                className="h-9 w-full rounded-lg border border-border-strong bg-surface px-3 text-sm text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
              >
                {DECISION_PROPOSAL_TYPE_OPTIONS.map((opt) => (
                  <option key={opt.value} value={opt.value}>
                    {opt.label}
                  </option>
                ))}
              </select>
            </div>

            <div>
              <label
                htmlFor="prop-location"
                className="mb-1 block text-xs font-medium text-text-secondary"
              >
                Chi nhánh áp dụng
              </label>
              <select
                id="prop-location"
                value={locationId}
                onChange={(e) => setLocationId(e.target.value)}
                className="h-9 w-full rounded-lg border border-border-strong bg-surface px-3 text-sm text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
              >
                <option value="">Toàn hệ thống (hoặc chi nhánh mặc định)</option>
                {workspace.location_options.map((loc) => (
                  <option key={loc.location_id} value={loc.location_id}>
                    {loc.location_name}
                  </option>
                ))}
              </select>
            </div>

            <div className="grid grid-cols-2 gap-2">
              <div>
                <label
                  htmlFor="prop-category"
                  className="mb-1 block text-xs font-medium text-text-secondary"
                >
                  Danh mục
                </label>
                <select
                  id="prop-category"
                  value={category}
                  onChange={(e) => setCategory(e.target.value)}
                  className="h-9 w-full rounded-lg border border-border-strong bg-surface px-2.5 text-sm text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                >
                  <option value="">Tất cả</option>
                  {workspace.category_options.map((cat) => (
                    <option key={cat} value={cat}>
                      {cat}
                    </option>
                  ))}
                </select>
              </div>

              <div>
                <label
                  htmlFor="prop-window"
                  className="mb-1 block text-xs font-medium text-text-secondary"
                >
                  Cửa sổ căn cứ
                </label>
                <select
                  id="prop-window"
                  value={windowDays}
                  onChange={(e) =>
                    setWindowDays(Number(e.target.value) as WindowDays)
                  }
                  className="h-9 w-full rounded-lg border border-border-strong bg-surface px-2.5 text-sm text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                >
                  <option value={7}>7 ngày</option>
                  <option value={14}>14 ngày</option>
                  <option value={30}>30 ngày</option>
                </select>
              </div>
            </div>

            <div>
              <label
                htmlFor="prop-scenario"
                className="mb-1 block text-xs font-medium text-text-secondary"
              >
                Gắn phương án mô phỏng
              </label>
              <select
                id="prop-scenario"
                value={linkedScenarioId}
                onChange={(e) => setLinkedScenarioId(e.target.value)}
                className="h-9 w-full rounded-lg border border-border-strong bg-surface px-3 text-sm text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
              >
                <option value="">Không gắn phương án</option>
                {workspace.scenario_options.map((scen) => (
                  <option key={scen.scenario_id} value={scen.scenario_id}>
                    {scen.scenario_name} (v{scen.current_version})
                  </option>
                ))}
              </select>
            </div>

            <div>
              <label
                htmlFor="prop-target"
                className="mb-1 block text-xs font-medium text-text-secondary"
              >
                Đối chiếu mục tiêu doanh thu
              </label>
              <select
                id="prop-target"
                value={linkedTargetId}
                onChange={(e) => setLinkedTargetId(e.target.value)}
                className="h-9 w-full rounded-lg border border-border-strong bg-surface px-3 text-sm text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
              >
                <option value="">Không gắn mục tiêu</option>
                {workspace.target_options.map((tgt) => (
                  <option key={tgt.target_id} value={tgt.target_id}>
                    {tgt.title} ({formatCurrency(tgt.target_revenue_vnd, "VND")})
                  </option>
                ))}
              </select>
            </div>

            <div>
              <label
                htmlFor="prop-assignee"
                className="mb-1 block text-xs font-medium text-text-secondary"
              >
                Người phụ trách dự kiến
              </label>
              <select
                id="prop-assignee"
                value={assigneeId}
                onChange={(e) => setAssigneeId(e.target.value)}
                className="h-9 w-full rounded-lg border border-border-strong bg-surface px-3 text-sm text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
              >
                <option value="">Chưa phân công</option>
                {workspace.assignee_options.map((u) => (
                  <option key={u.user_id} value={String(u.user_id)}>
                    {u.display_name} (@{u.username})
                  </option>
                ))}
              </select>
            </div>

            <div>
              <label
                htmlFor="prop-due"
                className="mb-1 block text-xs font-medium text-text-secondary"
              >
                Hạn thực hiện dự kiến
              </label>
              <input
                id="prop-due"
                type="date"
                value={dueDate}
                onChange={(e) => setDueDate(e.target.value)}
                className="h-9 w-full rounded-lg border border-border-strong bg-surface px-3 text-sm text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
              />
            </div>
          </div>

          {selectedTypeMeta && !selectedTypeMeta.supportsTaskExecution ? (
            <div className="flex items-start gap-2 rounded-lg border border-warning-border bg-warning-bg px-3 py-2.5 text-xs text-warning-text">
              <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
              <p>
                Hệ thống hiện chưa có dữ liệu nhà cung cấp, thời gian giao hàng, tồn kho an toàn, mức đặt tối thiểu hoặc ngân sách khuyến mãi nên đề xuất thuộc loại này chỉ lưu tham khảo, không tự tạo số lượng đặt mua và không mở lệnh thực thi tự động.
              </p>
            </div>
          ) : null}

          <div>
            <label
              htmlFor="prop-action-summary"
              className="mb-1 block text-xs font-medium text-text-secondary"
            >
              Nội dung hành động dự kiến *
            </label>
            <input
              id="prop-action-summary"
              type="text"
              required
              minLength={3}
              maxLength={500}
              value={actionSummaryVi}
              onChange={(e) => setActionSummaryVi(e.target.value)}
              placeholder="Mô tả rõ việc cần triển khai và phạm vi theo dõi..."
              className="h-9 w-full rounded-lg border border-border-strong bg-surface px-3 text-sm text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
            />
          </div>

          <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
            <div>
              <label
                htmlFor="prop-summary"
                className="mb-1 block text-xs font-medium text-text-secondary"
              >
                Tóm tắt bối cảnh (tùy chọn)
              </label>
              <textarea
                id="prop-summary"
                rows={2}
                maxLength={1000}
                value={summary}
                onChange={(e) => setSummary(e.target.value)}
                className="w-full rounded-lg border border-border-strong bg-surface px-3 py-2 text-sm text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
              />
            </div>
            <div>
              <label
                htmlFor="prop-steps"
                className="mb-1 block text-xs font-medium text-text-secondary"
              >
                Các bước kiểm tra (mỗi dòng 1 bước)
              </label>
              <textarea
                id="prop-steps"
                rows={2}
                value={actionStepsRaw}
                onChange={(e) => setActionStepsRaw(e.target.value)}
                placeholder={"Bước 1: Rà soát bảng giá\nBước 2: Theo dõi đơn 7 ngày"}
                className="w-full rounded-lg border border-border-strong bg-surface px-3 py-2 text-sm text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
              />
            </div>
          </div>

          <div className="flex flex-wrap items-center justify-between gap-3">
            <label className="inline-flex items-center gap-2 text-xs text-on-surface">
              <input
                type="checkbox"
                checked={submitImmediately}
                onChange={(e) => setSubmitImmediately(e.target.checked)}
                className="h-4 w-4 rounded border-border-strong text-primary focus:ring-primary"
              />
              <span>Gửi sang trạng thái Chờ phê duyệt ngay sau khi lưu</span>
            </label>

            <div className="flex items-center gap-2">
              <Button
                type="button"
                variant="outline"
                size="sm"
                disabled={createBusy}
                onClick={onClose}
              >
                Hủy
              </Button>
              <Button
                type="submit"
                size="sm"
                data-testid="decision-create-submit-btn"
                disabled={createBusy}
              >
                {createBusy ? "Đang lưu đề xuất..." : "Lưu đề xuất v1"}
              </Button>
            </div>
          </div>
        </form>
      </CardContent>
    </Card>
  );
}

function ProposalDetailPanel({
  workspace,
  detail,
  actionError,
  actionFeedback,
  onSetActionError,
  onSetActionFeedback,
  onProposalMutated,
  onRefreshWorkspace,
}: {
  workspace: DecisionWorkspaceResponse | null;
  detail: DecisionProposalDetailResponse;
  actionError: string;
  actionFeedback: string;
  onSetActionError: (msg: string) => void;
  onSetActionFeedback: (msg: string) => void;
  onProposalMutated: (
    detail: DecisionProposalDetailResponse,
    nextTab?: "proposals" | "outcomes",
  ) => void;
  onRefreshWorkspace: () => Promise<void>;
}) {
  const [showVersionForm, setShowVersionForm] = useState(false);
  const [revTitle, setRevTitle] = useState(detail.proposal.title);
  const [revActionSummary, setRevActionSummary] = useState(
    detail.active_version.action_plan.summary_vi,
  );
  const [revChangeNote, setRevChangeNote] = useState("");
  const [revRebindSnapshot, setRevRebindSnapshot] = useState(true);

  const [actionBusy, setActionBusy] = useState(false);
  const [approveReason, setApproveReason] = useState("");
  const [approveCreateTask, setApproveCreateTask] = useState(false);
  const [rejectReason, setRejectReason] = useState("");
  const [assignUserId, setAssignUserId] = useState(
    detail.proposal.assignee_user_id
      ? String(detail.proposal.assignee_user_id)
      : "",
  );
  const [assignDueDate, setAssignDueDate] = useState(
    detail.proposal.due_date ?? "",
  );
  const [assignNote, setAssignNote] = useState("");
  const approveKeyRef = useRef<string>(
    `idem-${detail.proposal.proposal_id}-v${detail.proposal.current_version}-${detail.audit_events.length}`,
  );

  const handleRefreshEvidenceSnapshot = async () => {
    if (actionBusy) {
      return;
    }
    setActionBusy(true);
    onSetActionError("");
    onSetActionFeedback("");
    try {
      const updated = await createDecisionProposalVersion(
        detail.proposal.proposal_id,
        {
          rebind_to_active_snapshot: true,
          change_note:
            "Đồng bộ căn cứ lên phiên dữ liệu phân tích mới nhất trước khi phê duyệt.",
        },
      );
      onSetActionFeedback(
        `Đã tạo phiên bản v${updated.proposal.current_version} với căn cứ dữ liệu mới nhất.`,
      );
      onProposalMutated(updated);
      await onRefreshWorkspace();
    } catch (error) {
      onSetActionError(classifyDecisionGovernanceError(error));
    } finally {
      setActionBusy(false);
    }
  };

  const handleCreateNewVersion = async (event: FormEvent) => {
    event.preventDefault();
    if (actionBusy) {
      return;
    }
    setActionBusy(true);
    onSetActionError("");
    onSetActionFeedback("");
    try {
      const updated = await createDecisionProposalVersion(
        detail.proposal.proposal_id,
        {
          title: revTitle.trim() || null,
          action_summary_vi: revActionSummary.trim() || null,
          rebind_to_active_snapshot: revRebindSnapshot,
          change_note: revChangeNote.trim(),
        },
      );
      setShowVersionForm(false);
      onSetActionFeedback(
        `Đã lưu phiên bản bất biến v${updated.proposal.current_version}.`,
      );
      onProposalMutated(updated);
      await onRefreshWorkspace();
    } catch (error) {
      onSetActionError(classifyDecisionGovernanceError(error));
    } finally {
      setActionBusy(false);
    }
  };

  const handleSubmitForApproval = async () => {
    if (actionBusy) {
      return;
    }
    setActionBusy(true);
    onSetActionError("");
    onSetActionFeedback("");
    try {
      const updated = await submitDecisionProposal(detail.proposal.proposal_id, {
        note: "Gửi đề xuất chờ người có thẩm quyền phê duyệt.",
      });
      onSetActionFeedback("Đã chuyển đề xuất sang trạng thái Chờ phê duyệt.");
      onProposalMutated(updated);
      await onRefreshWorkspace();
    } catch (error) {
      onSetActionError(classifyDecisionGovernanceError(error));
    } finally {
      setActionBusy(false);
    }
  };

  const handleApprove = async () => {
    if (actionBusy) {
      return;
    }
    setActionBusy(true);
    onSetActionError("");
    onSetActionFeedback("");
    try {
      const updated = await approveDecisionProposal(detail.proposal.proposal_id, {
        expected_version: detail.proposal.current_version,
        idempotency_key: approveKeyRef.current,
        decision_reason: approveReason.trim() || null,
        assignee_user_id: assignUserId ? Number(assignUserId) : null,
        due_date: assignDueDate || null,
        create_operational_task: approveCreateTask,
      });
      onSetActionFeedback("Đã phê duyệt chính thức đề xuất quyết định.");
      onProposalMutated(updated);
      await onRefreshWorkspace();
    } catch (error) {
      onSetActionError(classifyDecisionGovernanceError(error));
    } finally {
      setActionBusy(false);
    }
  };

  const handleReject = async () => {
    if (actionBusy) {
      return;
    }
    if (rejectReason.trim().length < 5) {
      onSetActionError("Vui lòng nhập lý do từ chối dài ít nhất 5 ký tự.");
      return;
    }
    setActionBusy(true);
    onSetActionError("");
    onSetActionFeedback("");
    try {
      const updated = await rejectDecisionProposal(detail.proposal.proposal_id, {
        expected_version: detail.proposal.current_version,
        decision_reason: rejectReason.trim(),
      });
      onSetActionFeedback("Đã ghi nhận từ chối đề xuất kèm lý do kiểm toán.");
      onProposalMutated(updated);
      await onRefreshWorkspace();
    } catch (error) {
      onSetActionError(classifyDecisionGovernanceError(error));
    } finally {
      setActionBusy(false);
    }
  };

  const handleAssign = async (event: FormEvent) => {
    event.preventDefault();
    if (actionBusy) {
      return;
    }
    setActionBusy(true);
    onSetActionError("");
    onSetActionFeedback("");
    try {
      const updated = await assignDecisionProposal(detail.proposal.proposal_id, {
        assignee_user_id: assignUserId ? Number(assignUserId) : null,
        due_date: assignDueDate || null,
        note: assignNote.trim() || null,
      });
      onSetActionFeedback("Đã cập nhật người phụ trách và hạn xử lý.");
      setAssignNote("");
      onProposalMutated(updated);
      await onRefreshWorkspace();
    } catch (error) {
      onSetActionError(classifyDecisionGovernanceError(error));
    } finally {
      setActionBusy(false);
    }
  };

  const handleExecuteTask = async () => {
    if (actionBusy) {
      return;
    }
    setActionBusy(true);
    onSetActionError("");
    onSetActionFeedback("");
    try {
      const updated = await executeDecisionProposalAction(
        detail.proposal.proposal_id,
        {
          priority:
            detail.proposal.priority_tier === "P1_CRITICAL" ? "CRITICAL" : "HIGH",
          assignee_user_id: assignUserId ? Number(assignUserId) : null,
          due_date: assignDueDate || null,
        },
      );
      onSetActionFeedback(
        "Đã chuyển đề xuất thành công việc vận hành thủ công trong hàng đợi xử lý.",
      );
      onProposalMutated(updated);
      await onRefreshWorkspace();
    } catch (error) {
      onSetActionError(classifyDecisionGovernanceError(error));
    } finally {
      setActionBusy(false);
    }
  };

  return (
    <div
      className="space-y-4"
      data-testid="decision-proposal-detail"
      data-proposal-id={detail.proposal.proposal_id}
    >
      <Card>
        <CardHeader className="pb-3">
          <div className="flex flex-wrap items-start justify-between gap-2">
            <div className="space-y-1">
              <div className="flex flex-wrap items-center gap-2">
                <span className="text-xs font-medium text-text-muted">
                  {detail.proposal.proposal_code} · Phiên bản v
                  {detail.proposal.current_version}
                </span>
                <Badge
                  variant={getProposalStatusMeta(detail.proposal.status).variant}
                  data-testid="proposal-detail-status-badge"
                >
                  {getProposalStatusMeta(detail.proposal.status).label}
                </Badge>
                <Badge
                  variant={
                    getExecutionModeMeta(detail.proposal.execution_mode).variant
                  }
                >
                  {getExecutionModeMeta(detail.proposal.execution_mode).label}
                </Badge>
              </div>
              <CardTitle className="text-lg">{detail.proposal.title}</CardTitle>
              <CardDescription>
                {getProposalTypeLabel(detail.proposal.proposal_type)} ·{" "}
                {detail.proposal.scope_summary_vi}
              </CardDescription>
            </div>
          </div>
        </CardHeader>
        <CardContent className="space-y-4">
          {detail.proposal.summary ? (
            <p className="text-sm text-text-secondary">
              {detail.proposal.summary}
            </p>
          ) : null}

          {detail.proposal.is_evidence_stale ? (
            <div
              data-testid="proposal-stale-evidence-banner"
              className="flex flex-col gap-2 rounded-lg border border-warning-border bg-warning-bg p-3 text-xs text-warning-text sm:flex-row sm:items-center sm:justify-between"
            >
              <p>
                {detail.stale_evidence_warning_vi ??
                  "Phiên dữ liệu phân tích đã thay đổi sau khi tạo đề xuất. Cần đồng bộ phiên bản mới trước khi phê duyệt."}
              </p>
              {workspace?.can_propose &&
              (detail.proposal.status === "DRAFT" ||
                detail.proposal.status === "PENDING_APPROVAL") ? (
                <Button
                  type="button"
                  size="sm"
                  variant="outline"
                  data-testid="proposal-refresh-snapshot-btn"
                  disabled={actionBusy}
                  onClick={() => void handleRefreshEvidenceSnapshot()}
                >
                  <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />
                  <span>Đồng bộ số liệu mới nhất</span>
                </Button>
              ) : null}
            </div>
          ) : null}

          {/* Deterministic Ranking Score Card */}
          <div
            data-testid="decision-ranking-breakdown"
            className="space-y-2.5 rounded-xl border border-border bg-neutral p-3.5 text-xs"
          >
            <div className="flex flex-wrap items-center justify-between gap-2">
              <span className="font-semibold text-on-surface">
                Xếp hạng ưu tiên điều hành (
                {detail.active_version.ranking_score.formula_version})
              </span>
              <div className="flex flex-wrap items-center gap-1.5">
                <Badge
                  variant={
                    getPriorityTierMeta(
                      detail.active_version.ranking_score.priority_tier,
                    ).variant
                  }
                >
                  {detail.active_version.ranking_score.priority_score.toFixed(1)}{" "}
                  / 100 ·{" "}
                  {
                    getPriorityTierMeta(
                      detail.active_version.ranking_score.priority_tier,
                    ).label
                  }
                </Badge>
                <Badge
                  variant={
                    getRiskLevelMeta(
                      detail.active_version.ranking_score.risk_level,
                    ).variant
                  }
                >
                  {
                    getRiskLevelMeta(
                      detail.active_version.ranking_score.risk_level,
                    ).label
                  }
                </Badge>
              </div>
            </div>

            <div className="grid grid-cols-2 gap-2 sm:grid-cols-4 tabular-nums">
              <div className="rounded-lg bg-surface p-2">
                <span className="text-text-muted">Tác động (0,45)</span>
                <p className="font-semibold text-on-surface">
                  {detail.active_version.ranking_score.impact_score.toFixed(1)}
                </p>
              </div>
              <div className="rounded-lg bg-surface p-2">
                <span className="text-text-muted">Mức gấp (0,35)</span>
                <p className="font-semibold text-on-surface">
                  {detail.active_version.ranking_score.urgency_score.toFixed(1)}
                </p>
              </div>
              <div className="rounded-lg bg-surface p-2">
                <span className="text-text-muted">Đủ căn cứ (0,20)</span>
                <p className="font-semibold text-on-surface">
                  {detail.active_version.ranking_score.evidence_completeness_score.toFixed(
                    1,
                  )}
                </p>
              </div>
              <div className="rounded-lg bg-surface p-2">
                <span className="text-text-muted">Rủi ro (-0,50)</span>
                <p className="font-semibold text-danger-text">
                  -{detail.active_version.ranking_score.risk_penalty.toFixed(1)}
                </p>
              </div>
            </div>

            <p className="text-text-secondary">
              {detail.active_version.ranking_score.formula_expression_vi}
            </p>
            <ul className="list-disc space-y-0.5 pl-4 text-text-muted">
              {detail.active_version.ranking_score.constraints.map((c) => (
                <li key={c}>{sanitizeBusinessNote(c)}</li>
              ))}
            </ul>
          </div>

          {/* Evidence Summary */}
          <div className="grid grid-cols-2 gap-2.5 sm:grid-cols-4 text-xs tabular-nums">
            <div className="rounded-lg border border-border p-2.5">
              <span className="text-text-muted">Doanh thu nền</span>
              <p className="mt-0.5 font-semibold text-on-surface">
                {formatCurrency(
                  detail.active_version.evidence_bundle.baseline_revenue_vnd,
                  "VND",
                )}
              </p>
            </div>
            <div className="rounded-lg border border-border p-2.5">
              <span className="text-text-muted">Số đơn nền</span>
              <p className="mt-0.5 font-semibold text-on-surface">
                {formatNumberVi(
                  detail.active_version.evidence_bundle.baseline_orders,
                )}
              </p>
            </div>
            <div className="rounded-lg border border-border p-2.5">
              <span className="text-text-muted">Ngày ghi nhận</span>
              <p className="mt-0.5 font-semibold text-on-surface">
                {detail.active_version.evidence_bundle.observed_days}/
                {detail.active_version.evidence_bundle.window_days} ngày
              </p>
            </div>
            <div className="rounded-lg border border-border p-2.5">
              <span className="text-text-muted">Phiên dữ liệu &amp; Hạn</span>
              <p
                title={detail.proposal.pinned_snapshot_id ?? undefined}
                className="mt-0.5 truncate font-semibold text-on-surface"
              >
                {formatDecisionSnapshotLabelVi(
                  detail.proposal.pinned_snapshot_id,
                )}
                {detail.proposal.due_date
                  ? ` · Hạn ${formatDateVi(detail.proposal.due_date)}`
                  : ""}
              </p>
            </div>
          </div>

          {/* Action Plan */}
          <div className="space-y-1.5 rounded-lg border border-border p-3 text-xs">
            <p className="font-semibold text-on-surface">
              Kế hoạch hành động đề xuất
            </p>
            <p className="text-text-secondary">
              {detail.active_version.action_plan.summary_vi}
            </p>
            {detail.active_version.action_plan.steps_vi.length > 0 ? (
              <ul className="list-disc space-y-0.5 pl-4 text-text-secondary">
                {detail.active_version.action_plan.steps_vi.map((st) => (
                  <li key={st}>{st}</li>
                ))}
              </ul>
            ) : null}
          </div>

          {actionError ? (
            <div
              role="alert"
              data-testid="proposal-action-error"
              className="rounded-lg border border-danger-border bg-danger-bg px-3 py-2 text-xs text-danger-text"
            >
              {actionError}
            </div>
          ) : null}
          {actionFeedback ? (
            <div
              role="status"
              data-testid="proposal-action-feedback"
              className="rounded-lg border border-success-border bg-success-bg px-3 py-2 text-xs text-success-text"
            >
              {actionFeedback}
            </div>
          ) : null}

          {workspace?.can_propose &&
          detail.proposal.status !== "APPROVED" &&
          detail.proposal.status !== "CANCELLED" ? (
            <div className="flex flex-wrap items-center gap-2 border-t border-border pt-3">
              {detail.proposal.status === "DRAFT" ? (
                <Button
                  type="button"
                  size="sm"
                  data-testid="proposal-submit-btn"
                  disabled={actionBusy}
                  onClick={() => void handleSubmitForApproval()}
                >
                  <Send className="h-3.5 w-3.5" aria-hidden="true" />
                  <span>Gửi chờ phê duyệt</span>
                </Button>
              ) : null}
              <Button
                type="button"
                size="sm"
                variant="outline"
                data-testid="proposal-new-version-toggle-btn"
                disabled={actionBusy}
                onClick={() => setShowVersionForm((prev) => !prev)}
              >
                <History className="h-3.5 w-3.5" aria-hidden="true" />
                <span>
                  {showVersionForm
                    ? "Đóng cập nhật"
                    : "Chỉnh sửa (tạo phiên bản mới)"}
                </span>
              </Button>
            </div>
          ) : null}

          {showVersionForm ? (
            <form
              onSubmit={handleCreateNewVersion}
              className="space-y-3 rounded-lg border border-border bg-neutral p-3"
            >
              <p className="text-xs font-semibold text-on-surface">
                Tạo phiên bản bất biến v{detail.proposal.current_version + 1}
              </p>
              <input
                type="text"
                value={revTitle}
                onChange={(e) => setRevTitle(e.target.value)}
                placeholder="Tiêu đề cập nhật"
                className="h-9 w-full rounded-lg border border-border-strong bg-surface px-3 text-sm"
              />
              <input
                type="text"
                value={revActionSummary}
                onChange={(e) => setRevActionSummary(e.target.value)}
                placeholder="Nội dung hành động cập nhật"
                className="h-9 w-full rounded-lg border border-border-strong bg-surface px-3 text-sm"
              />
              <input
                type="text"
                required
                minLength={2}
                value={revChangeNote}
                onChange={(e) => setRevChangeNote(e.target.value)}
                placeholder="Ghi chú lý do chỉnh sửa phiên bản *"
                className="h-9 w-full rounded-lg border border-border-strong bg-surface px-3 text-sm"
              />
              <div className="flex flex-wrap items-center justify-between gap-2">
                <label className="inline-flex items-center gap-2 text-xs text-on-surface">
                  <input
                    type="checkbox"
                    checked={revRebindSnapshot}
                    onChange={(e) => setRevRebindSnapshot(e.target.checked)}
                    className="h-4 w-4 rounded"
                  />
                  <span>Đồng bộ lên phiên dữ liệu phân tích mới nhất</span>
                </label>
                <Button type="submit" size="sm" disabled={actionBusy}>
                  Lưu phiên bản v{detail.proposal.current_version + 1}
                </Button>
              </div>
            </form>
          ) : null}

          {workspace?.can_approve ? (
            <form
              onSubmit={handleAssign}
              className="space-y-2.5 rounded-lg border border-border p-3"
            >
              <p className="flex items-center gap-1.5 text-xs font-semibold text-on-surface">
                <UserCheck className="h-3.5 w-3.5 text-primary" aria-hidden="true" />
                <span>Phân công người phụ trách &amp; Hạn xử lý</span>
              </p>
              <div className="grid grid-cols-1 gap-2 sm:grid-cols-3">
                <select
                  aria-label="Chọn người phụ trách"
                  value={assignUserId}
                  onChange={(e) => setAssignUserId(e.target.value)}
                  className="h-9 rounded-lg border border-border-strong bg-surface px-2.5 text-xs"
                >
                  <option value="">Chưa phân công</option>
                  {workspace.assignee_options.map((u) => (
                    <option key={u.user_id} value={String(u.user_id)}>
                      {u.display_name} ({u.role})
                    </option>
                  ))}
                </select>
                <input
                  type="date"
                  aria-label="Hạn xử lý"
                  value={assignDueDate}
                  onChange={(e) => setAssignDueDate(e.target.value)}
                  className="h-9 rounded-lg border border-border-strong bg-surface px-2.5 text-xs"
                />
                <Button
                  type="submit"
                  size="sm"
                  variant="outline"
                  data-testid="proposal-assign-submit-btn"
                  disabled={actionBusy}
                >
                  Lưu phân công
                </Button>
              </div>
              <input
                type="text"
                value={assignNote}
                onChange={(e) => setAssignNote(e.target.value)}
                placeholder="Ghi chú giao việc (tùy chọn)"
                className="h-8 w-full rounded-lg border border-border bg-surface px-2.5 text-xs"
              />
            </form>
          ) : null}

          {workspace?.can_approve &&
          (detail.proposal.status === "DRAFT" ||
            detail.proposal.status === "PENDING_APPROVAL") ? (
            <div
              data-testid="proposal-approval-gate"
              className="space-y-3 rounded-xl border border-primary/30 bg-primary-soft/25 p-3.5"
            >
              <p className="text-xs font-semibold text-on-surface">
                Cổng phê duyệt quyết định (v{detail.proposal.current_version})
              </p>
              <input
                type="text"
                value={approveReason}
                onChange={(e) => setApproveReason(e.target.value)}
                placeholder="Lý do phê duyệt / lưu ý triển khai (tùy chọn)"
                className="h-9 w-full rounded-lg border border-border-strong bg-surface px-3 text-xs"
              />
              <label className="flex items-start gap-2 text-xs text-on-surface">
                <input
                  type="checkbox"
                  disabled={
                    detail.proposal.execution_mode ===
                    "DRAFT_ONLY_UNSUPPORTED_DOMAIN"
                  }
                  checked={approveCreateTask}
                  onChange={(e) => setApproveCreateTask(e.target.checked)}
                  className="mt-0.5 h-4 w-4 rounded"
                />
                <span>
                  Đồng thời tạo công việc vận hành cho người phụ trách ngay khi duyệt
                  {detail.proposal.execution_mode ===
                  "DRAFT_ONLY_UNSUPPORTED_DOMAIN"
                    ? " (Chưa hỗ trợ tự tạo lệnh cho miền đặt hàng / khuyến mãi)"
                    : ""}
                </span>
              </label>
              <div className="flex flex-wrap items-center gap-2">
                <Button
                  type="button"
                  size="sm"
                  data-testid="proposal-approve-btn"
                  disabled={actionBusy}
                  onClick={() => void handleApprove()}
                >
                  <CheckCircle2 className="h-3.5 w-3.5" aria-hidden="true" />
                  <span>Phê duyệt đề xuất</span>
                </Button>
              </div>

              <div className="space-y-2 border-t border-border/70 pt-2.5">
                <div className="flex flex-col gap-2 sm:flex-row">
                  <input
                    type="text"
                    value={rejectReason}
                    onChange={(e) => setRejectReason(e.target.value)}
                    placeholder="Nhập lý do từ chối (tối thiểu 5 ký tự)..."
                    className="h-9 flex-1 rounded-lg border border-border-strong bg-surface px-3 text-xs"
                  />
                  <Button
                    type="button"
                    size="sm"
                    variant="outline"
                    data-testid="proposal-reject-btn"
                    disabled={actionBusy}
                    onClick={() => void handleReject()}
                  >
                    <XCircle
                      className="h-3.5 w-3.5 text-danger-text"
                      aria-hidden="true"
                    />
                    <span>Từ chối</span>
                  </Button>
                </div>
              </div>
            </div>
          ) : null}

          {detail.proposal.status === "APPROVED" ? (
            <div className="space-y-3 rounded-xl border border-success-border bg-success-bg/40 p-3.5 text-xs">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div>
                  <p className="font-semibold text-on-surface">
                    Đã phê duyệt bởi{" "}
                    {detail.proposal.decided_by_display_name ?? "Quản lý"}
                    {detail.proposal.decided_at
                      ? ` · ${formatDateTimeVi(detail.proposal.decided_at)}`
                      : ""}
                  </p>
                  {detail.proposal.decision_reason ? (
                    <p className="mt-0.5 text-text-secondary">
                      Ghi chú duyệt: {detail.proposal.decision_reason}
                    </p>
                  ) : null}
                </div>

                <Button
                  type="button"
                  size="sm"
                  variant="outline"
                  data-testid="proposal-open-outcome-btn"
                  onClick={() => onProposalMutated(detail, "outcomes")}
                >
                  <Clock className="h-3.5 w-3.5" aria-hidden="true" />
                  <span>Mở theo dõi kết quả trước–sau</span>
                </Button>
              </div>

              {detail.proposal.linked_task_id ? (
                <div className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-border bg-surface p-2.5">
                  <span>
                    Đã gắn công việc vận hành:{" "}
                    <strong className="text-on-surface">
                      {detail.proposal.linked_task_id}
                    </strong>{" "}
                    ({detail.proposal.linked_task_status ?? "Đang mở"})
                  </span>
                  <Link
                    href={`/decisions?tab=inbox&subtab=tasks&task_id=${encodeURIComponent(
                      detail.proposal.linked_task_id,
                    )}`}
                    data-testid="proposal-linked-task-link"
                    className="font-semibold text-primary hover:underline"
                  >
                    Mở công việc ở Hộp thư &amp; Giao việc →
                  </Link>
                </div>
              ) : detail.proposal.execution_mode ===
                "DRAFT_ONLY_UNSUPPORTED_DOMAIN" ? (
                <div
                  data-testid="decision-unsupported-execution-notice"
                  className="flex flex-col gap-2 rounded-lg border border-warning-border bg-warning-bg p-2.5 text-warning-text sm:flex-row sm:items-center sm:justify-between"
                >
                  <p>
                    {detail.active_version.action_plan.blocking_reason_vi ??
                      "Loại đề xuất này chưa đủ tham số triển khai tự động và chỉ lưu ở chế độ tham khảo."}
                  </p>
                  {workspace?.can_approve ? (
                    <Button
                      type="button"
                      size="sm"
                      variant="outline"
                      data-testid="proposal-try-unsupported-exec-btn"
                      disabled={actionBusy}
                      onClick={() => void handleExecuteTask()}
                    >
                      Thử tạo lệnh thực thi
                    </Button>
                  ) : null}
                </div>
              ) : workspace?.can_approve ? (
                <Button
                  type="button"
                  size="sm"
                  data-testid="proposal-execute-task-btn"
                  disabled={actionBusy}
                  onClick={() => void handleExecuteTask()}
                >
                  Chuyển thành công việc vận hành
                </Button>
              ) : null}
            </div>
          ) : null}
        </CardContent>
      </Card>

      <Card>
        <CardHeader className="pb-3">
          <CardTitle className="text-base">
            Lịch sử phiên bản &amp; Nhật ký kiểm toán ({detail.audit_events.length})
          </CardTitle>
        </CardHeader>
        <CardContent className="grid grid-cols-1 gap-4 md:grid-cols-2 text-xs">
          <div className="space-y-2">
            <p className="font-semibold text-on-surface">
              Các phiên bản bất biến ({detail.versions.length})
            </p>
            {detail.versions.map((ver) => (
              <div
                key={ver.version_id}
                className="rounded-lg border border-border bg-neutral/60 p-2.5"
              >
                <div className="flex items-center justify-between gap-2 font-semibold text-on-surface">
                  <span>Phiên bản v{ver.version_number}</span>
                  <span>
                    Điểm {ver.ranking_score.priority_score.toFixed(1)}
                  </span>
                </div>
                <p className="mt-0.5 text-text-secondary">
                  {ver.change_note ?? "Cập nhật phiên bản"}
                </p>
                <p className="mt-1 text-[11px] text-text-muted">
                  Chụp dữ liệu: {ver.pinned_snapshot_id ?? "—"} ·{" "}
                  {formatDateTimeVi(ver.created_at)}
                </p>
              </div>
            ))}
          </div>

          <div className="space-y-2">
            <p className="font-semibold text-on-surface">Nhật ký kiểm toán</p>
            {detail.audit_events.map((ev) => (
              <div
                key={ev.event_id}
                className="rounded-lg border border-border bg-surface p-2.5"
              >
                <div className="flex items-center justify-between gap-2">
                  <span className="font-semibold text-on-surface">
                    {getAuditEventLabel(ev.event_type)} (v
                    {ev.proposal_version_number})
                  </span>
                  <span className="text-[11px] text-text-muted">
                    {formatDateTimeVi(ev.created_at)}
                  </span>
                </div>
                <p className="mt-0.5 text-text-secondary">{ev.note ?? "—"}</p>
                <p className="mt-0.5 text-[11px] text-text-muted">
                  Người thực hiện:{" "}
                  {ev.actor_display_name ?? ev.actor_username ?? "Hệ thống"}
                </p>
              </div>
            ))}
          </div>
        </CardContent>
      </Card>
    </div>
  );
}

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
  prefillRequest,
  onClearPrefill,
  onProposalMutated,
  onRefreshWorkspace,
}: DecisionProposalsTabProps) {
  const [statusFilter, setStatusFilter] = useState<StatusFilter>("ALL");
  const [manualShowForm, setManualShowForm] = useState(false);
  const [actionError, setActionError] = useState("");
  const [actionFeedback, setActionFeedback] = useState("");

  const handlePickProposal = (pid: string | null) => {
    if (pid !== selectedProposalId) {
      setActionError("");
      setActionFeedback("");
    }
    onSelectProposal(pid);
  };

  const isCreateVisible = manualShowForm || prefillRequest !== null;
  const formKey = prefillRequest
    ? `${prefillRequest.proposal_type}:${prefillRequest.source_alert_target_key ?? prefillRequest.title}`
    : "manual";

  const filteredProposals = (workspace?.proposals ?? []).filter((item) =>
    statusFilter === "ALL" ? true : item.status === statusFilter,
  );

  if (workspaceStatus === "loading") {
    return (
      <div className="space-y-4" aria-label="Đang tải danh sách đề xuất quyết định">
        <Skeleton className="h-20 w-full rounded-xl" />
        <Skeleton className="h-72 w-full rounded-xl" />
      </div>
    );
  }

  if (workspaceStatus === "error") {
    return (
      <Card className="border-danger-border bg-danger-bg/50">
        <CardHeader>
          <CardTitle className="text-danger-text">
            Không thể tải không gian đề xuất quyết định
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

  return (
    <div className="space-y-6">
      <Card
        data-testid="decisions-ack-vs-approval-banner"
        className="border-primary/25 bg-primary-soft/35"
      >
        <CardContent className="flex flex-col gap-3 p-4 sm:flex-row sm:items-center sm:justify-between">
          <div className="flex items-start gap-2.5 text-xs leading-relaxed text-on-surface">
            <Info className="mt-0.5 h-4 w-4 shrink-0 text-primary" aria-hidden="true" />
            <div className="space-y-1">
              <p className="font-semibold">
                Tách biệt rà soát cảnh báo và phê duyệt chính thức
              </p>
              <p className="text-text-secondary">
                {sanitizeBusinessNote(
                  workspace?.acknowledge_vs_approval_note_vi ??
                    "Đánh dấu Đã xem chỉ là ghi nhận rà soát nội bộ, không tự tạo hoặc phê duyệt đề xuất quyết định.",
                )}
              </p>
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <Badge variant="warning">
              Chờ duyệt: {formatNumberVi(workspace?.pending_approval_count ?? 0)}
            </Badge>
            <Badge variant="success">
              Đã duyệt: {formatNumberVi(workspace?.approved_count ?? 0)}
            </Badge>
            {workspace?.can_propose ? (
              <Button
                type="button"
                size="sm"
                data-testid="decision-open-create-btn"
                onClick={() => {
                  if (isCreateVisible) {
                    setManualShowForm(false);
                    onClearPrefill();
                  } else {
                    setManualShowForm(true);
                  }
                }}
              >
                <FilePlus2 className="h-3.5 w-3.5" aria-hidden="true" />
                <span>{isCreateVisible ? "Đóng biểu mẫu" : "Lập đề xuất duyệt"}</span>
              </Button>
            ) : null}
          </div>
        </CardContent>
      </Card>

      {isCreateVisible && workspace && workspace.can_propose ? (
        <CreateProposalFormCard
          key={formKey}
          workspace={workspace}
          initialPrefill={prefillRequest}
          onClose={() => {
            setManualShowForm(false);
            onClearPrefill();
          }}
          onCreated={(res) => {
            setManualShowForm(false);
            onClearPrefill();
            onProposalMutated(res);
          }}
          onRefreshWorkspace={onRefreshWorkspace}
        />
      ) : null}

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
        <div className="space-y-4 lg:col-span-5">
          <div className="flex flex-wrap gap-1.5" role="group" aria-label="Lọc trạng thái đề xuất">
            {STATUS_FILTERS.map((opt) => (
              <button
                key={opt.value}
                type="button"
                onClick={() => setStatusFilter(opt.value)}
                className={cn(
                  "cursor-pointer rounded-full border px-3 py-1 text-xs font-medium transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary",
                  statusFilter === opt.value
                    ? "border-primary bg-primary-soft text-primary"
                    : "border-border bg-surface text-text-secondary hover:bg-neutral",
                )}
              >
                {opt.label}
              </button>
            ))}
          </div>

          {filteredProposals.length === 0 ? (
            <Card className="border-dashed bg-neutral">
              <CardContent className="flex flex-col items-center justify-center py-10 text-center">
                <ClipboardCheck className="h-8 w-8 text-text-muted" aria-hidden="true" />
                <p className="mt-2 text-sm font-semibold text-on-surface">
                  Chưa có đề xuất quyết định nào trong mục này
                </p>
                <p className="mt-1 max-w-sm text-xs text-text-secondary">
                  Bạn có thể tạo đề xuất trực tiếp từ cảnh báo ở tab đầu tiên hoặc bấm &ldquo;Lập đề xuất duyệt&rdquo;.
                </p>
              </CardContent>
            </Card>
          ) : (
            <div className="space-y-2.5" data-testid="decision-proposals-list">
              {filteredProposals.map((item) => {
                const stMeta = getProposalStatusMeta(item.status);
                const tierMeta = getPriorityTierMeta(item.priority_tier);
                const isSelected = selectedProposalId === item.proposal_id;
                return (
                  <button
                    key={item.proposal_id}
                    type="button"
                    data-testid={`proposal-list-item-${item.proposal_id}`}
                    onClick={() => handlePickProposal(item.proposal_id)}
                    className={cn(
                      "w-full cursor-pointer rounded-xl border p-3.5 text-left transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary",
                      isSelected
                        ? "border-primary bg-primary-soft/45"
                        : "border-border bg-surface hover:bg-neutral/70",
                    )}
                  >
                    <div className="flex flex-wrap items-start justify-between gap-2">
                      <div>
                        <span className="text-[11px] font-medium text-text-muted">
                          {item.proposal_code} · v{item.current_version}
                        </span>
                        <h3 className="text-sm font-semibold text-on-surface">
                          {item.title}
                        </h3>
                      </div>
                      <Badge variant={stMeta.variant}>{stMeta.label}</Badge>
                    </div>

                    <div className="mt-2 flex flex-wrap items-center gap-1.5">
                      <Badge variant={tierMeta.variant}>
                        {tierMeta.label} ({item.priority_score.toFixed(1)})
                      </Badge>
                      {item.is_evidence_stale ? (
                        <Badge variant="warning">Số liệu nền cần đồng bộ</Badge>
                      ) : null}
                      {item.execution_mode === "DRAFT_ONLY_UNSUPPORTED_DOMAIN" ? (
                        <Badge variant="neutral">Chỉ tham khảo</Badge>
                      ) : null}
                    </div>

                    <div className="mt-2 flex flex-wrap items-center justify-between gap-2 text-[11px] text-text-secondary">
                      <span>{item.scope_summary_vi}</span>
                      <span>
                        Phụ trách:{" "}
                        <strong className="text-on-surface">
                          {item.assignee_display_name ?? "Chưa phân công"}
                        </strong>
                      </span>
                    </div>
                  </button>
                );
              })}
            </div>
          )}
        </div>

        <div className="lg:col-span-7">
          {!selectedProposalId ? (
            <Card className="border-dashed bg-neutral">
              <CardContent className="flex min-h-[280px] flex-col items-center justify-center text-center">
                <Info className="h-8 w-8 text-text-muted" aria-hidden="true" />
                <p className="mt-2 text-sm font-medium text-on-surface">
                  Chọn một đề xuất bên trái để xem chi tiết &amp; phê duyệt
                </p>
              </CardContent>
            </Card>
          ) : detailLoading ? (
            <div className="space-y-3">
              <Skeleton className="h-44 w-full rounded-xl" />
              <Skeleton className="h-48 w-full rounded-xl" />
            </div>
          ) : detailError ? (
            <Card className="border-danger-border bg-danger-bg/50">
              <CardContent className="p-4 text-xs text-danger-text">
                {detailError}
              </CardContent>
            </Card>
          ) : detail ? (
            <ProposalDetailPanel
              key={`${detail.proposal.proposal_id}-v${detail.proposal.current_version}-${detail.proposal.status}-${detail.proposal.assignee_user_id ?? "none"}-${detail.proposal.is_evidence_stale}`}
              workspace={workspace}
              detail={detail}
              actionError={actionError}
              actionFeedback={actionFeedback}
              onSetActionError={setActionError}
              onSetActionFeedback={setActionFeedback}
              onProposalMutated={onProposalMutated}
              onRefreshWorkspace={onRefreshWorkspace}
            />
          ) : null}
        </div>
      </div>

      <Card className="bg-neutral">
        <CardContent className="flex items-start gap-2.5 p-4 text-xs text-text-secondary">
          <ShieldAlert className="mt-0.5 h-4 w-4 shrink-0 text-text-muted" aria-hidden="true" />
          <p>
            Công thức xếp hạng điều hành dùng để sắp thứ tự ưu tiên hành động nội bộ dựa trên tác động doanh thu, mức độ gấp, độ đầy đủ căn cứ và rủi ro thiếu tham số (chưa có giá vốn, biên lợi nhuận, thời gian giao hàng nhà cung cấp hay mức đặt tối thiểu), không biểu thị xác suất thành công của quyết định.
          </p>
        </CardContent>
      </Card>
    </div>
  );
}
