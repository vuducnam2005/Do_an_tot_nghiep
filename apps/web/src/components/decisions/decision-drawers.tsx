"use client";

import { useEffect, useMemo, useRef, useState, type FormEvent } from "react";
import Link from "next/link";
import {
  AlertTriangle,
  ArrowRight,
  Calendar,
  CheckCircle2,
  ChevronDown,
  ChevronUp,
  ClipboardCheck,
  Clock,
  History,
  Info,
  LineChart,
  RefreshCw,
  Search,
  Send,
  Sparkles,
  UserCheck,
  X,
  XCircle,
} from "lucide-react";
import {
  classifyDecisionGovernanceError,
  DECISION_PROPOSAL_TYPE_OPTIONS,
  formatDecisionSnapshotLabelVi,
  formatTaskStatusVi,
  getAuditEventLabel,
  getExecutionModeMeta,
  getExecutionStatusLabel,
  getOutcomeVerdictMeta,
  getPriorityTierMeta,
  getProposalStatusMeta,
  getProposalTypeLabel,
  getRiskLevelMeta,
  sanitizeDecisionTextVi,
} from "@/components/decisions/decision-helpers";
import { buildForecastingHrefFromAdvisor } from "@/components/advisor/advisor-helpers";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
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
  DecisionProposalSummaryItem,
  DecisionProposalType,
  DecisionWorkspaceResponse,
} from "@/types/decisions-governance";
import type { WindowDays } from "@/types/recommendations";

// =============================================================================
// Shared Accessible Slide-Over Drawer Shell (Desktop right drawer / Mobile full)
// =============================================================================

export function DecisionSlideDrawer({
  open,
  title,
  subtitle,
  onClose,
  children,
  footer,
  testId,
}: {
  open: boolean;
  title: string;
  subtitle?: string;
  onClose: () => void;
  children: React.ReactNode;
  footer?: React.ReactNode;
  testId?: string;
}) {
  useEffect(() => {
    if (!open) return;
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        onClose();
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [open, onClose]);

  if (!open) return null;

  return (
    <div
      className="fixed inset-0 z-50 flex justify-end bg-on-surface/40"
      role="dialog"
      aria-modal="true"
      aria-label={title}
      data-testid={testId}
      onMouseDown={(event) => {
        if (event.target === event.currentTarget) {
          onClose();
        }
      }}
    >
      <div className="flex h-full w-full max-w-2xl flex-col bg-surface shadow-2xl">
        <div className="flex shrink-0 items-start justify-between gap-3 border-b border-border bg-surface px-4 py-3.5 sm:px-6">
          <div className="min-w-0">
            <h2 className="text-base font-semibold text-on-surface sm:text-lg">
              {title}
            </h2>
            {subtitle ? (
              <p className="mt-0.5 text-xs text-text-secondary">{subtitle}</p>
            ) : null}
          </div>
          <Button
            type="button"
            variant="outline"
            size="sm"
            onClick={onClose}
            aria-label="Đóng bảng chi tiết"
            data-testid={testId ? `${testId}-close` : undefined}
            className="h-9 w-9 shrink-0 p-0"
          >
            <X className="h-4 w-4" aria-hidden="true" />
          </Button>
        </div>

        <div className="min-h-0 flex-1 overflow-y-auto px-4 py-4 sm:px-6">
          {children}
        </div>

        {footer ? (
          <div className="shrink-0 border-t border-border bg-surface px-4 py-3 sm:px-6">
            {footer}
          </div>
        ) : null}
      </div>
    </div>
  );
}

// =============================================================================
// 1. Alert Evidence Drawer (Căn cứ chi tiết + Trạng thái đọc vs Đề xuất)
// =============================================================================

// =============================================================================
// 2. Smart Create Proposal Drawer (Tự điền ngữ cảnh + Tìm người theo tên)
// =============================================================================

export function ProposalCreateDrawer({
  open,
  workspace,
  canApproveDecisions = false,
  initialPrefill,
  existingProposal,
  onClose,
  onCreated,
  onOpenExistingProposal,
  onRefreshWorkspace,
}: {
  open: boolean;
  workspace: DecisionWorkspaceResponse | null;
  canApproveDecisions?: boolean;
  initialPrefill: CreateDecisionProposalPayload | null;
  existingProposal?: DecisionProposalSummaryItem | null;
  onClose: () => void;
  onCreated: (detail: DecisionProposalDetailResponse) => void;
  onOpenExistingProposal?: (proposalId: string) => void;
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
  const [assigneeId, setAssigneeId] = useState(
    initialPrefill?.assignee_user_id ? String(initialPrefill.assignee_user_id) : "",
  );
  const [assigneeSearch, setAssigneeSearch] = useState("");
  const [dueDate, setDueDate] = useState(initialPrefill?.due_date ?? "");
  const [actionSummaryVi, setActionSummaryVi] = useState(
    initialPrefill?.action_summary_vi ?? "",
  );
  const [actionStepsRaw, setActionStepsRaw] = useState(
    (initialPrefill?.action_steps_vi ?? []).join("\n"),
  );
  const canApproveDirectly = Boolean(
    workspace ? workspace.can_approve : canApproveDecisions,
  );
  const [approveImmediately, setApproveImmediately] = useState(
    canApproveDirectly ? (initialPrefill?.approve_immediately ?? true) : false,
  );
  const [createTaskImmediately, setCreateTaskImmediately] = useState(
    canApproveDirectly
      ? (initialPrefill?.create_operational_task ?? true)
      : false,
  );
  const [submitImmediately, setSubmitImmediately] = useState(
    initialPrefill?.submit_immediately ?? true,
  );
  const [showAdvanced, setShowAdvanced] = useState(
    Boolean(initialPrefill?.linked_scenario_id || initialPrefill?.linked_target_id),
  );
  const [fieldErrors, setFieldErrors] = useState<Record<string, string>>({});
  const [submitError, setSubmitError] = useState("");
  const [busy, setBusy] = useState(false);

  const selectedTypeMeta = DECISION_PROPOSAL_TYPE_OPTIONS.find(
    (opt) => opt.value === proposalType,
  );

  const filteredAssignees = useMemo(() => {
    const list = workspace?.assignee_options ?? [];
    const needle = assigneeSearch.trim().toLowerCase();
    if (!needle) return list;
    return list.filter(
      (u) =>
        u.display_name.toLowerCase().includes(needle) ||
        u.username.toLowerCase().includes(needle),
    );
  }, [workspace?.assignee_options, assigneeSearch]);

  const handleSubmit = async (event: FormEvent) => {
    event.preventDefault();
    if (!workspace?.can_propose || busy) return;

    const errs: Record<string, string> = {};
    if (title.trim().length < 3) {
      errs.title = "Vui lòng nhập tiêu đề ngắn gọn (tối thiểu 3 ký tự).";
    }
    if (actionSummaryVi.trim().length < 3) {
      errs.actionSummaryVi = "Vui lòng mô tả hành động đề nghị (tối thiểu 3 ký tự).";
    }
    setFieldErrors(errs);
    if (Object.keys(errs).length > 0) {
      return;
    }

    setBusy(true);
    setSubmitError("");
    try {
      const steps = actionStepsRaw
        .split("\n")
        .map((line) => line.trim())
        .filter(Boolean);
      const shouldApproveNow = canApproveDirectly && approveImmediately;
      const shouldCreateTaskNow =
        shouldApproveNow &&
        createTaskImmediately &&
        Boolean(selectedTypeMeta?.supportsTaskExecution);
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
        submit_immediately: canApproveDirectly ? false : submitImmediately,
        approve_immediately: shouldApproveNow,
        create_operational_task: shouldCreateTaskNow,
      });
      onCreated(res);
      await onRefreshWorkspace();
    } catch (error) {
      setSubmitError(classifyDecisionGovernanceError(error));
    } finally {
      setBusy(false);
    }
  };

  return (
    <DecisionSlideDrawer
      open={open}
      title={canApproveDirectly ? "Ban hành quyết định xử lý" : "Lập đề xuất xử lý"}
      subtitle={
        canApproveDirectly
          ? "Tài khoản có quyền phê duyệt sẽ áp dụng quyết định ngay mà không cần gửi chờ duyệt trung gian."
          : "Thông tin từ cảnh báo đã được điền sẵn; bạn chỉ cần kiểm tra hành động, người phụ trách và xác nhận."
      }
      onClose={onClose}
      testId="decision-create-drawer"
      footer={
        <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
          {canApproveDirectly ? (
            <div className="flex flex-col gap-1.5">
              <label className="inline-flex cursor-pointer items-center gap-2 text-xs font-medium text-on-surface">
                <input
                  type="checkbox"
                  data-testid="decision-approve-immediately-checkbox"
                  checked={approveImmediately}
                  onChange={(e) => setApproveImmediately(e.target.checked)}
                  className="h-4 w-4 rounded border-border-strong text-primary focus:ring-primary"
                />
                <span>Ban hành &amp; phê duyệt ngay (không qua bước chờ duyệt)</span>
              </label>
              {approveImmediately && selectedTypeMeta?.supportsTaskExecution ? (
                <label className="inline-flex cursor-pointer items-center gap-2 pl-6 text-xs text-text-secondary">
                  <input
                    type="checkbox"
                    data-testid="decision-create-task-immediately-checkbox"
                    checked={createTaskImmediately}
                    onChange={(e) => setCreateTaskImmediately(e.target.checked)}
                    className="h-3.5 w-3.5 rounded border-border-strong text-secondary focus:ring-primary"
                  />
                  <span>Tạo luôn công việc vận hành cho chi nhánh / người phụ trách</span>
                </label>
              ) : null}
            </div>
          ) : (
            <label className="inline-flex cursor-pointer items-center gap-2 text-xs text-on-surface">
              <input
                type="checkbox"
                checked={submitImmediately}
                onChange={(e) => setSubmitImmediately(e.target.checked)}
                className="h-4 w-4 rounded border-border-strong text-primary focus:ring-primary"
              />
              <span>Gửi sang Chờ phê duyệt ngay</span>
            </label>
          )}
          <div className="flex shrink-0 items-center justify-end gap-2">
            <Button
              type="button"
              variant="outline"
              size="sm"
              disabled={busy}
              onClick={onClose}
            >
              Hủy
            </Button>
            <Button
              type="submit"
              form="decision-create-proposal-form"
              size="sm"
              disabled={busy || !workspace?.can_propose}
              data-testid="decision-create-submit-btn"
            >
              <CheckCircle2 className="h-4 w-4" aria-hidden="true" />
              <span>
                {busy
                  ? "Đang lưu..."
                  : canApproveDirectly
                    ? approveImmediately
                      ? "Ban hành & áp dụng ngay"
                      : "Lưu bản nháp"
                    : submitImmediately
                      ? "Gửi chờ phê duyệt"
                      : "Lưu bản nháp"}
              </span>
            </Button>
          </div>
        </div>
      }
    >
      <form
        id="decision-create-proposal-form"
        onSubmit={handleSubmit}
        noValidate
        className="space-y-4"
      >
        {existingProposal ? (
          <div
            data-testid="create-duplicate-proposal-warning"
            className="flex flex-col gap-2 rounded-xl border border-warning-border bg-warning-bg p-3 text-xs text-warning-text sm:flex-row sm:items-center sm:justify-between"
          >
            <div>
              <p className="font-semibold">
                Đã có đề xuất đang mở cho mặt hàng này ({existingProposal.proposal_code})
              </p>
              <p className="mt-0.5">
                {existingProposal.title} ·{" "}
                {getProposalStatusMeta(existingProposal.status).label}
              </p>
            </div>
            {onOpenExistingProposal ? (
              <Button
                type="button"
                size="sm"
                variant="outline"
                onClick={() => {
                  onClose();
                  onOpenExistingProposal(existingProposal.proposal_id);
                }}
              >
                Mở đề xuất đã có
              </Button>
            ) : null}
          </div>
        ) : null}

        {submitError ? (
          <div
            role="alert"
            className="rounded-lg border border-danger-border bg-danger-bg px-3 py-2.5 text-xs text-danger-text"
          >
            {submitError}
          </div>
        ) : null}

        {/* Essential Fields First */}
        <div className="space-y-3.5">
          <div>
            <label
              htmlFor="prop-title"
              className="mb-1 block text-xs font-semibold text-on-surface"
            >
              Tiêu đề đề xuất <span className="text-danger-text">*</span>
            </label>
            <input
              id="prop-title"
              type="text"
              maxLength={160}
              value={title}
              onChange={(e) => {
                setTitle(e.target.value);
                if (fieldErrors.title) {
                  setFieldErrors((prev) => ({ ...prev, title: "" }));
                }
              }}
              aria-invalid={Boolean(fieldErrors.title)}
              placeholder="Ví dụ: Bổ sung hàng nhóm Sữa tươi tại Cơ sở Cầu Giấy"
              className={cn(
                "h-10 w-full rounded-lg border bg-surface px-3 text-sm text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary",
                fieldErrors.title ? "border-danger-text" : "border-border-strong",
              )}
            />
            {fieldErrors.title ? (
              <p role="alert" className="mt-1 text-xs text-danger-text">
                {fieldErrors.title}
              </p>
            ) : null}
          </div>

          <div>
            <label
              htmlFor="prop-action-summary"
              className="mb-1 block text-xs font-semibold text-on-surface"
            >
              Hành động đề nghị <span className="text-danger-text">*</span>
            </label>
            <textarea
              id="prop-action-summary"
              rows={2}
              maxLength={500}
              value={actionSummaryVi}
              onChange={(e) => {
                setActionSummaryVi(e.target.value);
                if (fieldErrors.actionSummaryVi) {
                  setFieldErrors((prev) => ({ ...prev, actionSummaryVi: "" }));
                }
              }}
              aria-invalid={Boolean(fieldErrors.actionSummaryVi)}
              placeholder="Mô tả rõ việc cần thực hiện tại chi nhánh..."
              className={cn(
                "w-full rounded-lg border bg-surface px-3 py-2 text-sm text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary",
                fieldErrors.actionSummaryVi
                  ? "border-danger-text"
                  : "border-border-strong",
              )}
            />
            {fieldErrors.actionSummaryVi ? (
              <p role="alert" className="mt-1 text-xs text-danger-text">
                {fieldErrors.actionSummaryVi}
              </p>
            ) : null}
          </div>

          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
            <div>
              <label
                htmlFor="prop-type"
                className="mb-1 block text-xs font-semibold text-on-surface"
              >
                Loại đề xuất
              </label>
              <select
                id="prop-type"
                value={proposalType}
                onChange={(e) =>
                  setProposalType(e.target.value as DecisionProposalType)
                }
                className="h-10 w-full rounded-lg border border-border-strong bg-surface px-3 text-sm text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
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
                className="mb-1 block text-xs font-semibold text-on-surface"
              >
                Chi nhánh áp dụng
              </label>
              <select
                id="prop-location"
                value={locationId}
                onChange={(e) => setLocationId(e.target.value)}
                className="h-10 w-full rounded-lg border border-border-strong bg-surface px-3 text-sm text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
              >
                <option value="">Toàn hệ thống</option>
                {(workspace?.location_options ?? []).map((loc) => (
                  <option key={loc.location_id} value={loc.location_id}>
                    {loc.location_name}
                  </option>
                ))}
              </select>
            </div>
          </div>

          {selectedTypeMeta && !selectedTypeMeta.supportsTaskExecution ? (
            <div className="flex items-start gap-2 rounded-xl border border-warning-border bg-warning-bg/80 p-3 text-xs text-warning-text">
              <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
              <div className="space-y-1">
                <p>
                  Loại đề xuất này lưu làm căn cứ phê duyệt tham khảo và không tự phát đơn nhập hàng hoặc chiến dịch tự động.
                </p>
                <Link
                  href="/replenishment"
                  className="inline-flex items-center gap-1 font-semibold underline"
                >
                  <span>Mở kế hoạch bổ sung hàng nếu cần lập phiếu nhập</span>
                  <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
                </Link>
              </div>
            </div>
          ) : null}

          {/* Assignee (searchable by display name) & Due date */}
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
            <div className="space-y-1.5">
              <label
                htmlFor="prop-assignee"
                className="block text-xs font-semibold text-on-surface"
              >
                Người phụ trách
              </label>
              {(workspace?.assignee_options.length ?? 0) > 5 ? (
                <div className="relative">
                  <Search
                    className="pointer-events-none absolute top-2.5 left-2.5 h-3.5 w-3.5 text-text-muted"
                    aria-hidden="true"
                  />
                  <input
                    type="search"
                    value={assigneeSearch}
                    onChange={(e) => setAssigneeSearch(e.target.value)}
                    placeholder="Tìm nhanh theo tên..."
                    aria-label="Tìm người phụ trách theo tên"
                    className="h-8.5 w-full rounded-lg border border-border bg-neutral/50 pr-2.5 pl-8 text-xs text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                  />
                </div>
              ) : null}
              <select
                id="prop-assignee"
                value={assigneeId}
                onChange={(e) => setAssigneeId(e.target.value)}
                className="h-10 w-full rounded-lg border border-border-strong bg-surface px-3 text-sm text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
              >
                <option value="">Chưa phân công</option>
                {filteredAssignees.map((u) => (
                  <option key={u.user_id} value={String(u.user_id)}>
                    {u.display_name}
                  </option>
                ))}
              </select>
            </div>

            <div>
              <label
                htmlFor="prop-due"
                className="mb-1 block text-xs font-semibold text-on-surface"
              >
                Hạn xử lý dự kiến
              </label>
              <input
                id="prop-due"
                type="date"
                value={dueDate}
                onChange={(e) => setDueDate(e.target.value)}
                className="h-10 w-full rounded-lg border border-border-strong bg-surface px-3 text-sm text-on-surface tabular-nums focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
              />
            </div>
          </div>
        </div>

        {/* Collapsible Advanced Options */}
        <div className="rounded-xl border border-border bg-neutral/40">
          <button
            type="button"
            aria-expanded={showAdvanced}
            onClick={() => setShowAdvanced((prev) => !prev)}
            className="flex w-full cursor-pointer items-center justify-between gap-2 px-3.5 py-2.5 text-left text-xs font-semibold text-text-secondary hover:text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
          >
            <span>Tùy chọn nâng cao (thời gian đánh giá, phương án, mục tiêu, ghi chú)</span>
            {showAdvanced ? (
              <ChevronUp className="h-4 w-4 shrink-0" aria-hidden="true" />
            ) : (
              <ChevronDown className="h-4 w-4 shrink-0" aria-hidden="true" />
            )}
          </button>

          {showAdvanced ? (
            <div className="space-y-3 border-t border-border p-3.5">
              <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                <div>
                  <label
                    htmlFor="prop-window"
                    className="mb-1 block text-xs font-medium text-text-secondary"
                  >
                    Thời gian dùng để đánh giá
                  </label>
                  <select
                    id="prop-window"
                    value={windowDays}
                    onChange={(e) =>
                      setWindowDays(Number(e.target.value) as WindowDays)
                    }
                    className="h-9 w-full rounded-lg border border-border-strong bg-surface px-2.5 text-sm text-on-surface"
                  >
                    <option value={7}>7 ngày gần nhất</option>
                    <option value={14}>14 ngày gần nhất</option>
                    <option value={30}>30 ngày gần nhất</option>
                  </select>
                </div>

                <div>
                  <label
                    htmlFor="prop-category"
                    className="mb-1 block text-xs font-medium text-text-secondary"
                  >
                    Danh mục hàng hóa
                  </label>
                  <select
                    id="prop-category"
                    value={category}
                    onChange={(e) => setCategory(e.target.value)}
                    className="h-9 w-full rounded-lg border border-border-strong bg-surface px-2.5 text-sm text-on-surface"
                  >
                    <option value="">Tất cả danh mục</option>
                    {(workspace?.category_options ?? []).map((cat) => (
                      <option key={cat} value={cat}>
                        {cat}
                      </option>
                    ))}
                  </select>
                </div>

                <div>
                  <label
                    htmlFor="prop-scenario"
                    className="mb-1 block text-xs font-medium text-text-secondary"
                  >
                    Liên kết phương án đã mô phỏng
                  </label>
                  <select
                    id="prop-scenario"
                    value={linkedScenarioId}
                    onChange={(e) => setLinkedScenarioId(e.target.value)}
                    className="h-9 w-full rounded-lg border border-border-strong bg-surface px-2.5 text-sm text-on-surface"
                  >
                    <option value="">Không gắn phương án</option>
                    {(workspace?.scenario_options ?? []).map((scen) => (
                      <option key={scen.scenario_id} value={scen.scenario_id}>
                        {scen.scenario_name}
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
                    className="h-9 w-full rounded-lg border border-border-strong bg-surface px-2.5 text-sm text-on-surface"
                  >
                    <option value="">Không gắn mục tiêu</option>
                    {(workspace?.target_options ?? []).map((tgt) => (
                      <option key={tgt.target_id} value={tgt.target_id}>
                        {tgt.title} ({formatCurrency(tgt.target_revenue_vnd, "VND")})
                      </option>
                    ))}
                  </select>
                </div>
              </div>

              <div>
                <label
                  htmlFor="prop-summary"
                  className="mb-1 block text-xs font-medium text-text-secondary"
                >
                  Tóm tắt tình huống (tùy chọn)
                </label>
                <textarea
                  id="prop-summary"
                  rows={2}
                  maxLength={1000}
                  value={summary}
                  onChange={(e) => setSummary(e.target.value)}
                  className="w-full rounded-lg border border-border-strong bg-surface px-3 py-2 text-xs text-on-surface"
                />
              </div>

              <div>
                <label
                  htmlFor="prop-steps"
                  className="mb-1 block text-xs font-medium text-text-secondary"
                >
                  Các bước thực hiện (mỗi dòng 1 bước)
                </label>
                <textarea
                  id="prop-steps"
                  rows={3}
                  value={actionStepsRaw}
                  onChange={(e) => setActionStepsRaw(e.target.value)}
                  placeholder={"Bước 1: Kiểm tra hàng tại kho\nBước 2: Triển khai điều chỉnh"}
                  className="w-full rounded-lg border border-border-strong bg-surface px-3 py-2 text-xs text-on-surface"
                />
              </div>
            </div>
          ) : null}
        </div>
      </form>
    </DecisionSlideDrawer>
  );
}

// =============================================================================
// 3. 6-Section Proposal Detail & Timeline (Exact Section 9 Order)
// =============================================================================

export function ProposalDetailContent({
  workspace,
  detail,
  actionError,
  actionFeedback,
  onSetActionError,
  onSetActionFeedback,
  onProposalMutated,
  onRefreshWorkspace,
  onOpenLinkedTask,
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
  onOpenLinkedTask?: (taskId: string) => void;
}) {
  const [showScoringDetails, setShowScoringDetails] = useState(false);
  const [showVersionForm, setShowVersionForm] = useState(false);
  const [showVersionsList, setShowVersionsList] = useState(false);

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

  const statusMeta = getProposalStatusMeta(detail.proposal.status);
  const tierMeta = getPriorityTierMeta(
    detail.active_version.ranking_score.priority_tier,
  );
  const riskMeta = getRiskLevelMeta(
    detail.active_version.ranking_score.risk_level,
  );
  const execModeMeta = getExecutionModeMeta(detail.proposal.execution_mode);
  const evidence = detail.active_version.evidence_bundle;

  // Timeline sorted chronologically (oldest -> newest) showing ONLY actual occurred events
  const chronologicalTimeline = useMemo(
    () => [...detail.audit_events].reverse(),
    [detail.audit_events],
  );

  const handleRefreshEvidenceSnapshot = async () => {
    if (actionBusy) return;
    setActionBusy(true);
    onSetActionError("");
    onSetActionFeedback("");
    try {
      const updated = await createDecisionProposalVersion(
        detail.proposal.proposal_id,
        {
          rebind_to_active_snapshot: true,
          change_note: "Cập nhật số liệu nền mới nhất trước khi phê duyệt.",
        },
      );
      onSetActionFeedback(
        `Đã cập nhật số liệu mới nhất (lần chỉnh sửa ${updated.proposal.current_version}).`,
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
    if (actionBusy) return;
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
        `Đã lưu bản cập nhật v${updated.proposal.current_version}.`,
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
    if (actionBusy) return;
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
    if (actionBusy) return;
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
      onSetActionFeedback("Đã phê duyệt đề xuất quyết định.");
      onProposalMutated(updated);
      await onRefreshWorkspace();
    } catch (error) {
      onSetActionError(classifyDecisionGovernanceError(error));
    } finally {
      setActionBusy(false);
    }
  };

  const handleReject = async () => {
    if (actionBusy) return;
    if (rejectReason.trim().length < 5) {
      onSetActionError("Vui lòng nhập lý do từ chối (tối thiểu 5 ký tự).");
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
      onSetActionFeedback("Đã ghi nhận từ chối đề xuất.");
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
    if (actionBusy) return;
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
    if (actionBusy) return;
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
        "Đã tạo công việc vận hành cho người phụ trách theo đề xuất đã duyệt.",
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
      {actionError ? (
        <div
          role="alert"
          data-testid="proposal-action-error"
          className="rounded-lg border border-danger-border bg-danger-bg px-3.5 py-2.5 text-xs text-danger-text"
        >
          {actionError}
        </div>
      ) : null}
      {actionFeedback ? (
        <div
          role="status"
          data-testid="proposal-action-feedback"
          className="rounded-lg border border-success-border bg-success-bg px-3.5 py-2.5 text-xs text-success-text"
        >
          {actionFeedback}
        </div>
      ) : null}

      {detail.proposal.is_evidence_stale ? (
        <div
          data-testid="proposal-stale-evidence-banner"
          className="flex flex-col gap-2 rounded-xl border border-warning-border bg-warning-bg p-3.5 text-xs text-warning-text sm:flex-row sm:items-center sm:justify-between"
        >
          <p>
            Số liệu bán hàng đã có cập nhật mới hơn thời điểm lập đề xuất này. Vui lòng cập nhật lại căn cứ trước khi phê duyệt.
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
              <span>Cập nhật số liệu mới nhất</span>
            </Button>
          ) : null}
        </div>
      ) : null}

      {/* SECTION 1: Tình huống cần giải quyết */}
      <section className="space-y-2 rounded-xl border border-border bg-surface p-4">
        <div className="flex flex-wrap items-center gap-1.5">
          <Badge
            variant={statusMeta.variant}
            data-testid="proposal-detail-status-badge"
          >
            {statusMeta.label}
          </Badge>
          <Badge variant={tierMeta.variant}>{tierMeta.label}</Badge>
          <Badge variant={execModeMeta.variant}>{execModeMeta.label}</Badge>
          <span className="ml-auto text-xs text-text-muted tabular-nums">
            {detail.proposal.proposal_code} · Bản {detail.proposal.current_version}
          </span>
        </div>
        <h3 className="text-base font-semibold text-on-surface sm:text-lg">
          {detail.proposal.title}
        </h3>
        <p className="text-xs text-text-secondary">
          {getProposalTypeLabel(detail.proposal.proposal_type)} ·{" "}
          {detail.proposal.scope_summary_vi}
        </p>
        {detail.proposal.summary ? (
          <p className="pt-1 text-sm leading-relaxed text-on-surface">
            {sanitizeDecisionTextVi(sanitizeBusinessNote(detail.proposal.summary))}
          </p>
        ) : null}
      </section>

      {/* SECTION 2: Hành động đề nghị */}
      <section className="space-y-2 rounded-xl border border-primary/25 bg-primary-soft/20 p-4">
        <h4 className="text-xs font-semibold uppercase tracking-wide text-primary">
          Hành động đề nghị
        </h4>
        <p className="text-sm font-medium text-on-surface">
          {detail.active_version.action_plan.summary_vi}
        </p>
        {detail.active_version.action_plan.steps_vi.length > 0 ? (
          <ul className="list-disc space-y-1 pl-4 text-xs leading-relaxed text-text-secondary">
            {detail.active_version.action_plan.steps_vi.map((st) => (
              <li key={st}>{st}</li>
            ))}
          </ul>
        ) : null}
        {detail.active_version.action_plan.blocking_reason_vi ? (
          <p className="rounded-lg border border-warning-border bg-warning-bg/70 px-3 py-2 text-xs text-warning-text">
            {sanitizeDecisionTextVi(detail.active_version.action_plan.blocking_reason_vi)}
          </p>
        ) : null}
      </section>

      {/* SECTION 3: Căn cứ bằng số liệu */}
      <section className="space-y-2.5 rounded-xl border border-border bg-surface p-4">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h4 className="text-xs font-semibold uppercase tracking-wide text-text-secondary">
            Căn cứ bằng số liệu ({evidence.window_days} ngày đánh giá)
          </h4>
          <span className="text-xs text-text-muted">
            {formatDecisionSnapshotLabelVi(detail.proposal.pinned_snapshot_id)}
          </span>
        </div>

        {/* Seamless return links back to Business Advisor & Demand Forecasting */}
        <div className="flex flex-wrap items-center gap-2">
          <Link
            href={(() => {
              const sp = new URLSearchParams();
              if (detail.proposal.external_product_id) {
                sp.set("product_id", detail.proposal.external_product_id);
              }
              if (detail.proposal.location_id) {
                sp.set("location_id", detail.proposal.location_id);
              }
              if (detail.proposal.category) {
                sp.set("category", detail.proposal.category);
              }
              const qs = sp.toString();
              return qs ? `/advisor?${qs}` : "/advisor";
            })()}
            data-testid="proposal-return-advisor-link"
            className="inline-flex items-center gap-1.5 rounded-lg border border-border bg-surface-subtle/60 px-2.5 py-1 text-xs font-medium text-on-surface hover:bg-surface-subtle"
          >
            <Sparkles className="h-3.5 w-3.5 text-primary" aria-hidden="true" />
            <span>Quay lại căn cứ Cố vấn</span>
          </Link>
          <Link
            href={buildForecastingHrefFromAdvisor({
              productId: detail.proposal.external_product_id,
              category: detail.proposal.category,
              locationId: detail.proposal.location_id,
            })}
            data-testid="proposal-return-forecasting-link"
            className="inline-flex items-center gap-1.5 rounded-lg border border-success-border bg-success-bg px-2.5 py-1 text-xs font-medium text-success-text hover:bg-surface-subtle"
          >
            <LineChart className="h-3.5 w-3.5" aria-hidden="true" />
            <span>Mở dự báo liên quan</span>
          </Link>
        </div>

        <div className="grid grid-cols-2 gap-2.5 text-xs tabular-nums sm:grid-cols-4">
          <div className="rounded-lg border border-border bg-neutral/50 p-2.5">
            <span className="text-text-muted">Doanh thu kỳ đánh giá</span>
            <p className="mt-1 font-semibold text-on-surface">
              {formatCurrency(evidence.baseline_revenue_vnd, "VND")}
            </p>
          </div>
          <div className="rounded-lg border border-border bg-neutral/50 p-2.5">
            <span className="text-text-muted">Số đơn hàng</span>
            <p className="mt-1 font-semibold text-on-surface">
              {formatNumberVi(evidence.baseline_orders)}
            </p>
          </div>
          <div className="rounded-lg border border-border bg-neutral/50 p-2.5">
            <span className="text-text-muted">Số lượng đã bán</span>
            <p className="mt-1 font-semibold text-on-surface">
              {formatNumberVi(evidence.baseline_units)}
            </p>
          </div>
          <div className="rounded-lg border border-border bg-neutral/50 p-2.5">
            <span className="text-text-muted">Ngày có giao dịch</span>
            <p className="mt-1 font-semibold text-on-surface">
              {evidence.observed_days}/{evidence.window_days} ngày
            </p>
          </div>
        </div>

        {(evidence.on_hand_quantity !== null ||
          evidence.linked_scenario_name ||
          evidence.linked_target_title) ? (
          <div className="flex flex-wrap gap-2 text-xs">
            {evidence.on_hand_quantity !== null ? (
              <Badge variant="neutral" className="tabular-nums">
                Tồn khi lập: {formatNumberVi(evidence.on_hand_quantity)}
                {evidence.reorder_point !== null
                  ? ` / Ngưỡng ${formatNumberVi(evidence.reorder_point)}`
                  : ""}
              </Badge>
            ) : null}
            {evidence.estimated_days_of_cover !== null ? (
              <Badge variant="warning" className="tabular-nums">
                Ước đủ bán: {evidence.estimated_days_of_cover.toFixed(1).replace(".", ",")} ngày
              </Badge>
            ) : null}
            {evidence.linked_scenario_name ? (
              <Badge variant="default">
                Phương án: {evidence.linked_scenario_name}
              </Badge>
            ) : null}
            {evidence.linked_target_title ? (
              <Badge variant="teal">
                Mục tiêu: {evidence.linked_target_title}
              </Badge>
            ) : null}
          </div>
        ) : null}
      </section>

      {/* SECTION 4: Tác động dự kiến & Giới hạn đánh giá */}
      <section
        data-testid="decision-ranking-breakdown"
        className="space-y-2.5 rounded-xl border border-border bg-neutral/50 p-4 text-xs"
      >
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex flex-wrap items-center gap-2">
            <h4 className="font-semibold text-on-surface">
              Tác động dự kiến &amp; Giới hạn đánh giá
            </h4>
            <Badge variant={riskMeta.variant}>{riskMeta.label}</Badge>
          </div>
          <button
            type="button"
            aria-expanded={showScoringDetails}
            onClick={() => setShowScoringDetails((prev) => !prev)}
            className="inline-flex cursor-pointer items-center gap-1 font-medium text-primary hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
          >
            <span>
              {showScoringDetails
                ? "Ẩn chi tiết cách xếp hạng"
                : `Xem cách xếp hạng (${detail.active_version.ranking_score.priority_score.toFixed(1)}/100)`}
            </span>
            {showScoringDetails ? (
              <ChevronUp className="h-3.5 w-3.5" aria-hidden="true" />
            ) : (
              <ChevronDown className="h-3.5 w-3.5" aria-hidden="true" />
            )}
          </button>
        </div>

        {evidence.linked_scenario_projected_revenue_vnd !== null ? (
          <p className="text-on-surface tabular-nums">
            Doanh thu dự kiến theo phương án mô phỏng gắn kèm:{" "}
            <strong>
              {formatCurrency(evidence.linked_scenario_projected_revenue_vnd, "VND")}
            </strong>
            {evidence.linked_scenario_delta_pct !== null
              ? ` (${evidence.linked_scenario_delta_pct >= 0 ? "+" : ""}${evidence.linked_scenario_delta_pct.toFixed(1).replace(".", ",")}%)`
              : ""}
            .
          </p>
        ) : null}

        {showScoringDetails ? (
          <div className="grid grid-cols-2 gap-2 pt-1 tabular-nums sm:grid-cols-4">
            <div className="rounded-lg border border-border bg-surface p-2">
              <span className="text-text-muted">Tác động (45%)</span>
              <p className="font-semibold text-on-surface">
                {detail.active_version.ranking_score.impact_score.toFixed(1)}
              </p>
            </div>
            <div className="rounded-lg border border-border bg-surface p-2">
              <span className="text-text-muted">Mức gấp (35%)</span>
              <p className="font-semibold text-on-surface">
                {detail.active_version.ranking_score.urgency_score.toFixed(1)}
              </p>
            </div>
            <div className="rounded-lg border border-border bg-surface p-2">
              <span className="text-text-muted">Độ đủ căn cứ (20%)</span>
              <p className="font-semibold text-on-surface">
                {detail.active_version.ranking_score.evidence_completeness_score.toFixed(1)}
              </p>
            </div>
            <div className="rounded-lg border border-border bg-surface p-2">
              <span className="text-text-muted">Giảm trừ rủi ro</span>
              <p className="font-semibold text-danger-text">
                -{detail.active_version.ranking_score.risk_penalty.toFixed(1)}
              </p>
            </div>
          </div>
        ) : null}

        <ul className="list-disc space-y-1 pl-4 text-text-secondary">
          {detail.active_version.ranking_score.constraints.map((c) => (
            <li key={c}>{sanitizeDecisionTextVi(sanitizeBusinessNote(c))}</li>
          ))}
        </ul>
      </section>

      {/* SECTION 5: Người phụ trách, thời hạn, trạng thái & Thao tác */}
      <section className="space-y-3 rounded-xl border border-border bg-surface p-4 text-xs">
        <h4 className="font-semibold uppercase tracking-wide text-text-secondary">
          Người phụ trách, thời hạn &amp; Trạng thái xử lý
        </h4>

        {/* Explicit Separation of Approval vs Execution vs Outcome Status */}
        <div className="grid grid-cols-1 gap-2 sm:grid-cols-3">
          <div className="rounded-lg border border-border bg-neutral/50 p-2.5">
            <span className="text-text-muted">Phê duyệt đề xuất</span>
            <div className="mt-1">
              <Badge variant={statusMeta.variant}>{statusMeta.label}</Badge>
            </div>
          </div>
          <div className="rounded-lg border border-border bg-neutral/50 p-2.5">
            <span className="text-text-muted">Thực hiện công việc</span>
            <p className="mt-1 font-semibold text-on-surface">
              {detail.outcome
                ? getExecutionStatusLabel(detail.outcome.execution_status)
                : detail.proposal.linked_task_status
                  ? formatTaskStatusVi(detail.proposal.linked_task_status)
                  : detail.proposal.status === "APPROVED"
                    ? "Chưa giao việc thực hiện"
                    : "Chờ sau khi phê duyệt"}
            </p>
          </div>
          <div className="rounded-lg border border-border bg-neutral/50 p-2.5">
            <span className="text-text-muted">Ghi nhận kết quả</span>
            <p className="mt-1 font-semibold text-on-surface">
              {detail.outcome
                ? getOutcomeVerdictMeta(detail.outcome.outcome_verdict).label
                : "Chưa ghi nhận"}
            </p>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-x-4 gap-y-1 text-text-secondary">
          <span className="inline-flex items-center gap-1">
            <UserCheck className="h-3.5 w-3.5 text-text-muted" aria-hidden="true" />
            Phụ trách:{" "}
            <strong className="text-on-surface">
              {detail.proposal.assignee_display_name ?? "Chưa phân công"}
            </strong>
          </span>
          <span className="inline-flex items-center gap-1 tabular-nums">
            <Calendar className="h-3.5 w-3.5 text-text-muted" aria-hidden="true" />
            Hạn xử lý:{" "}
            <strong className="text-on-surface">
              {detail.proposal.due_date
                ? formatDateVi(detail.proposal.due_date)
                : "Chưa đặt hạn"}
            </strong>
          </span>
        </div>

        {/* Proposer draft / revision controls */}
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
              <span>{showVersionForm ? "Đóng chỉnh sửa" : "Chỉnh sửa nội dung"}</span>
            </Button>
          </div>
        ) : null}

        {showVersionForm ? (
          <form
            onSubmit={handleCreateNewVersion}
            className="space-y-2.5 rounded-lg border border-border bg-neutral/60 p-3"
          >
            <p className="font-semibold text-on-surface">
              Cập nhật nội dung đề xuất (lưu bản v{detail.proposal.current_version + 1})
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
              placeholder="Hành động đề nghị cập nhật"
              className="h-9 w-full rounded-lg border border-border-strong bg-surface px-3 text-sm"
            />
            <input
              type="text"
              required
              minLength={2}
              value={revChangeNote}
              onChange={(e) => setRevChangeNote(e.target.value)}
              placeholder="Lý do chỉnh sửa *"
              className="h-9 w-full rounded-lg border border-border-strong bg-surface px-3 text-sm"
            />
            <div className="flex flex-wrap items-center justify-between gap-2">
              <label className="inline-flex items-center gap-2 text-on-surface">
                <input
                  type="checkbox"
                  checked={revRebindSnapshot}
                  onChange={(e) => setRevRebindSnapshot(e.target.checked)}
                  className="h-4 w-4 rounded"
                />
                <span>Đồng bộ số liệu mới nhất</span>
              </label>
              <Button type="submit" size="sm" disabled={actionBusy}>
                Lưu bản mới
              </Button>
            </div>
          </form>
        ) : null}

        {/* Assignment controls (Approver) */}
        {workspace?.can_approve ? (
          <form
            onSubmit={handleAssign}
            className="space-y-2 rounded-lg border border-border bg-neutral/30 p-3"
          >
            <p className="font-semibold text-on-surface">
              Phân công phụ trách &amp; Thời hạn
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
                    {u.display_name}
                  </option>
                ))}
              </select>
              <input
                type="date"
                aria-label="Hạn xử lý"
                value={assignDueDate}
                onChange={(e) => setAssignDueDate(e.target.value)}
                className="h-9 rounded-lg border border-border-strong bg-surface px-2.5 text-xs tabular-nums"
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
              className="h-8.5 w-full rounded-lg border border-border bg-surface px-2.5 text-xs"
            />
          </form>
        ) : null}

        {/* Approval / Rejection Gate */}
        {workspace?.can_approve &&
        (detail.proposal.status === "DRAFT" ||
          detail.proposal.status === "PENDING_APPROVAL") ? (
          <div
            data-testid="proposal-approval-gate"
            className="space-y-3 rounded-xl border border-primary/30 bg-primary-soft/25 p-3.5"
          >
            <p className="font-semibold text-on-surface">
              Phê duyệt đề xuất
            </p>
            <input
              type="text"
              value={approveReason}
              onChange={(e) => setApproveReason(e.target.value)}
              placeholder="Ghi chú phê duyệt hoặc lưu ý khi triển khai (tùy chọn)"
              className="h-9 w-full rounded-lg border border-border-strong bg-surface px-3 text-xs"
            />
            <label className="flex items-start gap-2 text-on-surface">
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
                Đồng thời tạo công việc thực hiện cho người phụ trách
                {detail.proposal.execution_mode ===
                "DRAFT_ONLY_UNSUPPORTED_DOMAIN"
                  ? " (Loại đề xuất tham khảo không tự tạo lệnh thực hiện)"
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
                <CheckCircle2 className="h-4 w-4" aria-hidden="true" />
                <span>Phê duyệt đề xuất</span>
              </Button>
            </div>

            <div className="flex flex-col gap-2 border-t border-border/70 pt-2.5 sm:flex-row">
              <input
                type="text"
                value={rejectReason}
                onChange={(e) => setRejectReason(e.target.value)}
                placeholder="Nhập lý do nếu từ chối (tối thiểu 5 ký tự)..."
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
        ) : null}

        {/* Post-approval execution & outcome actions */}
        {detail.proposal.status === "APPROVED" ? (
          <div className="space-y-3 rounded-xl border border-success-border bg-success-bg/40 p-3.5">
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
                <span>
                  {detail.outcome ? "Xem kết quả đối chiếu" : "Ghi nhận kết quả"}
                </span>
              </Button>
            </div>

            {detail.proposal.linked_task_id ? (
              <div className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-border bg-surface p-2.5">
                <div className="min-w-0">
                  <p className="font-semibold text-on-surface">
                    {detail.proposal.linked_task_title ?? "Công việc vận hành đã tạo"}
                  </p>
                  <p className="text-text-muted">
                    Trạng thái:{" "}
                    {formatTaskStatusVi(detail.proposal.linked_task_status)}
                  </p>
                </div>
                {onOpenLinkedTask ? (
                  <Button
                    type="button"
                    size="sm"
                    variant="outline"
                    data-testid="proposal-linked-task-link"
                    onClick={() =>
                      onOpenLinkedTask(detail.proposal.linked_task_id!)
                    }
                  >
                    Mở công việc →
                  </Button>
                ) : (
                  <Link
                    href={`/decisions?tab=inbox&subtab=tasks&task_id=${encodeURIComponent(
                      detail.proposal.linked_task_id,
                    )}`}
                    data-testid="proposal-linked-task-link"
                    className="font-semibold text-primary hover:underline"
                  >
                    Mở công việc →
                  </Link>
                )}
              </div>
            ) : detail.proposal.execution_mode ===
              "DRAFT_ONLY_UNSUPPORTED_DOMAIN" ? (
              <div
                data-testid="decision-unsupported-execution-notice"
                className="flex flex-col gap-2 rounded-lg border border-warning-border bg-warning-bg p-2.5 text-warning-text sm:flex-row sm:items-center sm:justify-between"
              >
                <p>
                  Đề xuất tham khảo chưa tự tạo phiếu đặt hàng; vui lòng lập phiếu tại phân hệ Bổ sung hàng.
                </p>
                <Link
                  href="/replenishment"
                  className="shrink-0 font-semibold underline"
                >
                  Mở Bổ sung hàng →
                </Link>
              </div>
            ) : workspace?.can_approve ? (
              <Button
                type="button"
                size="sm"
                data-testid="proposal-execute-task-btn"
                disabled={actionBusy}
                onClick={() => void handleExecuteTask()}
              >
                <ClipboardCheck className="h-4 w-4" aria-hidden="true" />
                <span>Chuyển thành công việc thực hiện</span>
              </Button>
            ) : null}
          </div>
        ) : null}
      </section>

      {/* SECTION 6: Lịch sử xử lý (Timeline chỉ hiển thị sự kiện thực tế đã xảy ra) */}
      <section className="space-y-3 rounded-xl border border-border bg-surface p-4 text-xs">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h4 className="font-semibold uppercase tracking-wide text-text-secondary">
            Lịch sử xử lý ({chronologicalTimeline.length} sự kiện)
          </h4>
          {detail.versions.length > 1 ? (
            <button
              type="button"
              onClick={() => setShowVersionsList((prev) => !prev)}
              className="cursor-pointer font-medium text-primary hover:underline"
            >
              {showVersionsList
                ? "Ẩn các bản chỉnh sửa"
                : `Xem ${detail.versions.length} bản lưu`}
            </button>
          ) : null}
        </div>

        <ol
          className="relative space-y-3 border-l-2 border-border pl-4"
          data-testid="proposal-timeline"
        >
          {chronologicalTimeline.map((ev) => {
            const isPositive =
              ev.event_type === "APPROVED" ||
              ev.event_type === "OUTCOME_EVALUATED" ||
              ev.event_type === "ACTION_EXECUTED";
            const isNegative = ev.event_type === "REJECTED";
            return (
              <li key={ev.event_id} className="relative">
                <span
                  aria-hidden="true"
                  className={cn(
                    "absolute top-1 -left-[21px] h-2.5 w-2.5 rounded-full border-2 border-surface",
                    isNegative
                      ? "bg-danger-text"
                      : isPositive
                        ? "bg-success-text"
                        : "bg-primary",
                  )}
                />
                <div className="flex flex-wrap items-baseline justify-between gap-2">
                  <p className="font-semibold text-on-surface">
                    {getAuditEventLabel(ev.event_type)}
                  </p>
                  <time className="text-[11px] text-text-muted tabular-nums">
                    {formatDateTimeVi(ev.created_at)}
                  </time>
                </div>
                {ev.note ? (
                  <p className="mt-0.5 text-text-secondary">
                    {sanitizeDecisionTextVi(sanitizeBusinessNote(ev.note))}
                  </p>
                ) : null}
                <p className="mt-0.5 text-[11px] text-text-muted">
                  Thực hiện bởi:{" "}
                  {ev.actor_display_name ?? ev.actor_username ?? "Hệ thống"}
                </p>
              </li>
            );
          })}
        </ol>

        {showVersionsList ? (
          <div className="space-y-2 border-t border-border pt-3">
            <p className="font-semibold text-on-surface">Các bản đã lưu</p>
            {detail.versions.map((ver) => (
              <div
                key={ver.version_id}
                className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-border bg-neutral/50 px-3 py-2"
              >
                <div>
                  <span className="font-semibold text-on-surface">
                    Bản {ver.version_number}
                  </span>
                  <span className="mx-1.5 text-text-muted">·</span>
                  <span className="text-text-secondary">
                    {ver.change_note ?? "Lưu phiên bản"}
                  </span>
                </div>
                <span className="text-[11px] text-text-muted tabular-nums">
                  {formatDecisionSnapshotLabelVi(ver.pinned_snapshot_id)} ·{" "}
                  {formatDateTimeVi(ver.created_at)}
                </span>
              </div>
            ))}
          </div>
        ) : null}
      </section>

      <div className="flex items-start gap-2 rounded-xl border border-border bg-neutral/60 p-3 text-xs text-text-muted">
        <Info className="mt-0.5 h-3.5 w-3.5 shrink-0" aria-hidden="true" />
        <p>
          Đánh dấu Đã xem trên cảnh báo chỉ ghi nhận đã kiểm tra thông tin. Đề xuất chỉ có hiệu lực thực hiện sau khi được người có thẩm quyền phê duyệt.
        </p>
      </div>
    </div>
  );
}
