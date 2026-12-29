"use client";

import { type FormEvent, useCallback, useEffect, useMemo, useState } from "react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import {
  AlertTriangle,
  ArrowUpRight,
  Bell,
  CalendarClock,
  CheckCheck,
  CheckCircle2,
  Clock,
  ExternalLink,
  ListTodo,
  Mail,
  MessageSquarePlus,
  Plus,
  RefreshCw,
  RotateCcw,
  Send,
  ShieldAlert,
  SlidersHorizontal,
  Smartphone,
  UserCheck,
} from "lucide-react";
import {
  cleanAlertVisibleTextVi,
  mapAlertLifecycleBadgeVariant,
  mapAlertSeverityBadgeVariant,
  mapDeliveryStatusBadgeVariant,
  mapTaskPriorityBadgeVariant,
  mapTaskStatusBadgeVariant,
  SNOOZE_PRESETS_VI,
} from "@/components/alerts/alert-helpers";
import { useNotificationCenter } from "@/components/layout/notification-center-provider";
import { useRealtimeDomains } from "@/lib/realtime/system-pulse-client";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { CountBadge } from "@/components/ui/count-badge";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import {
  addOperationalTaskNote,
  createOperationalTask,
  dispatchAlertsRefreshEvent,
  fetchAlertsWorkspace,
  fetchOrgLocations,
  markAlertReadState,
  markAllAlertsRead,
  snoozeAlertEvent,
  testAlertChannelDispatch,
  triageAlertEvent,
  triggerAlertEvaluation,
  updateAlertChannelPreferences,
  updateAlertRuleConfig,
  updateOperationalTask,
} from "@/lib/api/client";
import {
  formatDateTimeVi,
  formatDateVi,
  formatNumberVi,
} from "@/lib/formatters/retail";
import { formatUserFacingError } from "@/lib/plain-language";
import { cn } from "@/lib/utils";
import type {
  AlertChannelType,
  AlertInboxItem,
  AlertRuleConfigItem,
  AlertSeverity,
  AlertsWorkspaceResponse,
  AlertTriageAction,
  OperationalTaskItem,
  OperationalTaskPriority,
  OperationalTaskStatus,
} from "@/types/alerts";
import type { OrgLocationItem } from "@/types/organization";

export interface AlertsViewProps {
  currentUserId: number | null;
  canViewAlerts: boolean;
  canTriageAlerts: boolean;
  canCreateTasks: boolean;
  canManageRules: boolean;
  canViewOrg: boolean;
  isScopedUser: boolean;
  embedded?: boolean;
  defaultSubtab?: "inbox" | "tasks" | "settings";
  externalLocationId?: string;
}

type AlertsTabKey = "inbox" | "tasks" | "settings";

interface RuleDraftValues {
  is_enabled: boolean;
  severity: AlertSeverity;
  threshold_value: string;
  dedupe_window_hours: string;
  cooldown_minutes: string;
}

function parseTabFromQuery(raw: string | null): AlertsTabKey {
  if (raw === "tasks" || raw === "settings") {
    return raw;
  }
  return "inbox";
}

export function AlertsView({
  currentUserId,
  canViewAlerts,
  canTriageAlerts,
  canCreateTasks,
  canManageRules,
  canViewOrg,
  isScopedUser,
  embedded = false,
  defaultSubtab,
  externalLocationId,
}: AlertsViewProps) {
  const {
    summary: navSummary,
    alertPulseLevel,
    alertPulseKey,
  } = useNotificationCenter();
  const router = useRouter();
  const searchParams = useSearchParams();

  const urlSubtab = searchParams.get("subtab");
  const initialTab = urlSubtab
    ? parseTabFromQuery(urlSubtab)
    : defaultSubtab ?? parseTabFromQuery(embedded ? null : searchParams.get("tab"));
  const initialAlertId = searchParams.get("alert_id") ?? "";
  const initialTaskId = searchParams.get("task_id") ?? "";
  const initialDomain = searchParams.get("source_domain") ?? "ALL";
  const initialLocation =
    externalLocationId ?? searchParams.get("location_id") ?? "";
  const initialCreateOpen = searchParams.get("create") === "1";
  const initialCreateTitle = searchParams.get("title") ?? "";
  const initialCreateSourcePath = searchParams.get("source_path") ?? "";
  const initialCreateSourceModule = searchParams.get("source_module") ?? "";

  const [activeTab, setActiveTab] = useState<AlertsTabKey>(initialTab);
  const [locationId, setLocationId] = useState<string>(initialLocation);
  const [locations, setLocations] = useState<OrgLocationItem[]>([]);

  // Inbox filters
  const [inboxFilter, setInboxFilter] = useState<string>("ACTIVE");
  const [severityFilter, setSeverityFilter] = useState<string>("ALL");
  const [domainFilter, setDomainFilter] = useState<string>(initialDomain);
  const [selectedAlertId, setSelectedAlertId] = useState<string>(initialAlertId);
  const [triageNote, setTriageNote] = useState<string>("");

  // Task filters & creation state
  const [taskStatusFilter, setTaskStatusFilter] = useState<string>("ALL");
  const [assigneeFilter, setAssigneeFilter] = useState<string>("ALL");
  const [selectedTaskId, setSelectedTaskId] = useState<string>(initialTaskId);
  const [createFormOpen, setCreateFormOpen] = useState<boolean>(
    initialCreateOpen && canCreateTasks,
  );
  const [newTaskTitle, setNewTaskTitle] = useState<string>(initialCreateTitle);
  const [newTaskDesc, setNewTaskDesc] = useState<string>("");
  const [newTaskPriority, setNewTaskPriority] =
    useState<OperationalTaskPriority>("HIGH");
  const [newTaskAssigneeId, setNewTaskAssigneeId] = useState<string>("");
  const [newTaskDueDate, setNewTaskDueDate] = useState<string>("");
  const [newTaskLocationId, setNewTaskLocationId] =
    useState<string>(initialLocation);
  const [newTaskAlertId, setNewTaskAlertId] = useState<string>(
    initialCreateOpen ? initialAlertId : "",
  );
  const [newTaskSourcePath, setNewTaskSourcePath] = useState<string>(
    initialCreateSourcePath,
  );
  const [newTaskSourceModule, setNewTaskSourceModule] = useState<string>(
    initialCreateSourceModule,
  );

  // Task detail update / note state
  const [taskProgressNote, setTaskProgressNote] = useState<string>("");
  const [reassignUserId, setReassignUserId] = useState<string>("");
  const [editDueDate, setEditDueDate] = useState<string>("");

  // Rule & channel editing drafts
  const [ruleDrafts, setRuleDrafts] = useState<Record<string, RuleDraftValues>>(
    {},
  );
  const [emailAddressDraft, setEmailAddressDraft] = useState<string>("");
  const [emailEnabledDraft, setEmailEnabledDraft] = useState<boolean>(false);
  const [emailMinSeverityDraft, setEmailMinSeverityDraft] =
    useState<AlertSeverity>("CRITICAL");

  // Workspace loading & feedback
  const [workspace, setWorkspace] = useState<AlertsWorkspaceResponse | null>(
    null,
  );
  const [loadStatus, setLoadStatus] = useState<"loading" | "ready" | "error">(
    "loading",
  );
  const [errorMessage, setErrorMessage] = useState<string>("");
  const [feedback, setFeedback] = useState<{
    kind: "success" | "error";
    text: string;
  } | null>(null);
  const [busyKey, setBusyKey] = useState<string | null>(null);

  const syncDraftsFromWorkspace = useCallback((ws: AlertsWorkspaceResponse) => {
    const nextDrafts: Record<string, RuleDraftValues> = {};
    for (const r of ws.rules) {
      nextDrafts[r.rule_code] = {
        is_enabled: r.is_enabled,
        severity: r.severity,
        threshold_value:
          r.threshold_value !== null ? String(r.threshold_value) : "",
        dedupe_window_hours: String(r.dedupe_window_hours),
        cooldown_minutes: String(r.cooldown_minutes),
      };
    }
    setRuleDrafts(nextDrafts);
    setEmailAddressDraft(ws.channel_preferences.email_address ?? "");
    setEmailEnabledDraft(ws.channel_preferences.email_enabled);
    setEmailMinSeverityDraft(ws.channel_preferences.email_min_severity);
  }, []);

  const loadWorkspace = useCallback(
    async (signal?: AbortSignal, silent = false) => {
      if (!canViewAlerts) {
        return;
      }
      if (!silent) {
        setLoadStatus("loading");
      }
      try {
        const res = await fetchAlertsWorkspace(
          {
            locationId: locationId || undefined,
            severity:
              severityFilter !== "ALL"
                ? (severityFilter as AlertSeverity)
                : undefined,
            sourceDomain: domainFilter !== "ALL" ? domainFilter : undefined,
            inboxFilter: inboxFilter !== "ALL" ? inboxFilter : undefined,
            taskStatus:
              taskStatusFilter !== "ALL"
                ? (taskStatusFilter as OperationalTaskStatus)
                : undefined,
            assigneeFilter:
              assigneeFilter !== "ALL" ? assigneeFilter : undefined,
          },
          signal,
        );
        setWorkspace(res);
        if (!silent || activeTab !== "settings") {
          syncDraftsFromWorkspace(res);
        }
        setErrorMessage("");
        setLoadStatus("ready");
      } catch (err) {
        if (err instanceof DOMException && err.name === "AbortError") {
          return;
        }
        setErrorMessage(
          formatUserFacingError(
            err,
            "Không thể tải hộp thư cảnh báo và giao việc lúc này.",
          ),
        );
        setLoadStatus("error");
      }
    },
    [
      activeTab,
      assigneeFilter,
      canViewAlerts,
      domainFilter,
      inboxFilter,
      locationId,
      severityFilter,
      syncDraftsFromWorkspace,
      taskStatusFilter,
    ],
  );

  useEffect(() => {
    if (!canViewOrg) {
      return;
    }
    const controller = new AbortController();
    const timer = window.setTimeout(() => {
      void fetchOrgLocations(false, controller.signal)
        .then((res) => {
          setLocations(res.items);
          if (isScopedUser && !locationId && res.items.length === 1) {
            setNewTaskLocationId(res.items[0].location_id);
          }
        })
        .catch(() => {
          // Non-blocking if location list fails
        });
    }, 0);
    return () => {
      window.clearTimeout(timer);
      controller.abort();
    };
  }, [canViewOrg, isScopedUser, locationId]);

  useEffect(() => {
    const controller = new AbortController();
    const timer = window.setTimeout(() => {
      void loadWorkspace(controller.signal, false);
    }, 0);
    return () => {
      window.clearTimeout(timer);
      controller.abort();
    };
  }, [loadWorkspace]);

  useRealtimeDomains(
    ["decisions_alerts", "inventory", "sales", "commerce_orders", "org_ops"],
    () => {
      void loadWorkspace(undefined, true);
    },
    { enabled: canViewAlerts, debounceMs: 350 },
  );

  const alertsList = useMemo(() => workspace?.alerts ?? [], [workspace]);
  const tasksList = useMemo(() => workspace?.tasks ?? [], [workspace]);

  const selectedAlert: AlertInboxItem | null = useMemo(() => {
    if (alertsList.length === 0) {
      return null;
    }
    return (
      alertsList.find((item) => item.alert_id === selectedAlertId) ??
      alertsList[0]
    );
  }, [alertsList, selectedAlertId]);

  const selectedTask: OperationalTaskItem | null = useMemo(() => {
    if (tasksList.length === 0) {
      return null;
    }
    return (
      tasksList.find((item) => item.task_id === selectedTaskId) ?? tasksList[0]
    );
  }, [selectedTaskId, tasksList]);

  useEffect(() => {
    if (!selectedTask) {
      return;
    }
    const timer = window.setTimeout(() => {
      setReassignUserId(
        selectedTask.assignee_user_id
          ? String(selectedTask.assignee_user_id)
          : "0",
      );
      setEditDueDate(selectedTask.due_date ?? "");
    }, 0);
    return () => window.clearTimeout(timer);
  }, [selectedTask]);

  const handleSelectTab = (tab: AlertsTabKey) => {
    setActiveTab(tab);
    const params = new URLSearchParams(searchParams.toString());
    params.delete("create");
    if (embedded) {
      params.set("tab", "inbox");
      if (tab === "inbox") {
        params.delete("subtab");
      } else {
        params.set("subtab", tab);
      }
      router.replace(`/decisions?${params.toString()}`, { scroll: false });
      return;
    }
    if (tab === "inbox") {
      params.delete("tab");
    } else {
      params.set("tab", tab);
    }
    const qs = params.toString();
    router.replace(qs ? `/alerts?${qs}` : "/alerts", { scroll: false });
  };

  const handleRunEvaluationScan = async () => {
    if (!canManageRules || busyKey) {
      return;
    }
    setBusyKey("evaluate");
    setFeedback(null);
    try {
      const res = await triggerAlertEvaluation();
      await loadWorkspace(undefined, true);
      dispatchAlertsRefreshEvent();
      setFeedback({
        kind: "success",
        text: `Đã quét ${res.evaluated_rules_count} quy tắc: ghi nhận ${res.created_events_count} cảnh báo mới, gộp chống lặp ${res.deduplicated_existing_count} sự kiện đang mở.`,
      });
    } catch (err) {
      setFeedback({
        kind: "error",
        text: formatUserFacingError(
          err,
          "Không thể chạy quét quy tắc cảnh báo lúc này.",
        ),
      });
    } finally {
      setBusyKey(null);
    }
  };

  const handleMarkAllRead = async () => {
    if (busyKey) {
      return;
    }
    setBusyKey("read-all");
    setFeedback(null);
    try {
      const res = await markAllAlertsRead(locationId || undefined);
      await loadWorkspace(undefined, true);
      dispatchAlertsRefreshEvent();
      setFeedback({
        kind: "success",
        text: `Đã đánh dấu ${res.marked_count} thông báo là đã đọc.`,
      });
    } catch (err) {
      setFeedback({
        kind: "error",
        text: formatUserFacingError(
          err,
          "Không thể đánh dấu tất cả thông báo là đã đọc.",
        ),
      });
    } finally {
      setBusyKey(null);
    }
  };

  const handleToggleRead = async (item: AlertInboxItem) => {
    if (busyKey) {
      return;
    }
    setBusyKey(`read:${item.alert_id}`);
    setFeedback(null);
    try {
      await markAlertReadState(item.alert_id, !item.is_read);
      await loadWorkspace(undefined, true);
      dispatchAlertsRefreshEvent();
    } catch (err) {
      setFeedback({
        kind: "error",
        text: formatUserFacingError(
          err,
          "Không thể đổi trạng thái đọc của thông báo.",
        ),
      });
    } finally {
      setBusyKey(null);
    }
  };

  const handleSnooze = async (alertId: string, minutes: number) => {
    if (busyKey) {
      return;
    }
    setBusyKey(`snooze:${alertId}`);
    setFeedback(null);
    try {
      await snoozeAlertEvent(
        alertId,
        minutes,
        minutes > 0 ? `Tạm ẩn ${minutes} phút từ hộp thư` : undefined,
      );
      await loadWorkspace(undefined, true);
      dispatchAlertsRefreshEvent();
      setFeedback({
        kind: "success",
        text:
          minutes > 0
            ? "Đã tạm ẩn thông báo trong hộp thư cá nhân."
            : "Đã khôi phục thông báo về danh sách đang mở.",
      });
    } catch (err) {
      setFeedback({
        kind: "error",
        text: formatUserFacingError(err, "Không thể cập nhật tạm ẩn thông báo."),
      });
    } finally {
      setBusyKey(null);
    }
  };

  const handleTriage = async (alertId: string, action: AlertTriageAction) => {
    if (busyKey) {
      return;
    }
    setBusyKey(`triage:${alertId}:${action}`);
    setFeedback(null);
    try {
      await triageAlertEvent(
        alertId,
        action,
        triageNote.trim() || undefined,
      );
      setTriageNote("");
      await loadWorkspace(undefined, true);
      dispatchAlertsRefreshEvent();
      setFeedback({
        kind: "success",
        text:
          action === "ACKNOWLEDGE"
            ? "Đã ghi nhận tiếp nhận cảnh báo (cảnh báo vẫn mở cho đến khi đóng xử lý xong)."
            : action === "RESOLVE"
              ? "Đã đóng hoàn tất cảnh báo vận hành."
              : "Đã mở lại cảnh báo để tiếp tục theo dõi.",
      });
    } catch (err) {
      setFeedback({
        kind: "error",
        text: formatUserFacingError(
          err,
          "Không thể cập nhật trạng thái xử lý cảnh báo.",
        ),
      });
    } finally {
      setBusyKey(null);
    }
  };

  const handlePrefillTaskFromAlert = (alert: AlertInboxItem) => {
    setNewTaskAlertId(alert.alert_id);
    setNewTaskTitle(
      `Xử lý: ${cleanAlertVisibleTextVi(alert.headline_vi)}`.slice(0, 190),
    );
    setNewTaskDesc(cleanAlertVisibleTextVi(alert.summary_vi));
    setNewTaskPriority(alert.severity === "CRITICAL" ? "CRITICAL" : "HIGH");
    setNewTaskLocationId(alert.location_public_id ?? locationId ?? "");
    setNewTaskSourcePath(alert.source_link_path);
    setNewTaskSourceModule(alert.source_domain);
    setCreateFormOpen(true);
    setActiveTab("tasks");
  };

  const handleCreateTask = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (!canCreateTasks || busyKey || newTaskTitle.trim().length < 3) {
      return;
    }
    setBusyKey("create-task");
    setFeedback(null);
    try {
      const created = await createOperationalTask({
        title: newTaskTitle.trim(),
        description: newTaskDesc.trim() || null,
        priority: newTaskPriority,
        assignee_user_id: newTaskAssigneeId ? Number(newTaskAssigneeId) : null,
        due_date: newTaskDueDate || null,
        location_public_id: newTaskLocationId || null,
        alert_id: newTaskAlertId || null,
        source_link_path: newTaskSourcePath || null,
        source_module: newTaskSourceModule || null,
      });
      setCreateFormOpen(false);
      setNewTaskTitle("");
      setNewTaskDesc("");
      setNewTaskAlertId("");
      setNewTaskSourcePath("");
      setNewTaskSourceModule("");
      setSelectedTaskId(created.task_id);
      await loadWorkspace(undefined, true);
      dispatchAlertsRefreshEvent();
      setFeedback({
        kind: "success",
        text: `Đã tạo công việc "${created.title}" và ghi vào dòng thời gian xử lý.`,
      });
    } catch (err) {
      setFeedback({
        kind: "error",
        text: formatUserFacingError(
          err,
          "Không thể tạo công việc mới. Vui lòng kiểm tra thông tin phân công.",
        ),
      });
    } finally {
      setBusyKey(null);
    }
  };

  const handleTaskStatusTransition = async (
    task: OperationalTaskItem,
    nextStatus: OperationalTaskStatus,
  ) => {
    if (busyKey) {
      return;
    }
    setBusyKey(`task-status:${task.task_id}`);
    setFeedback(null);
    try {
      await updateOperationalTask(task.task_id, {
        status: nextStatus,
        note: taskProgressNote.trim() || undefined,
      });
      setTaskProgressNote("");
      await loadWorkspace(undefined, true);
      dispatchAlertsRefreshEvent();
      setFeedback({
        kind: "success",
        text: `Đã chuyển trạng thái công việc sang "${
          nextStatus === "IN_PROGRESS"
            ? "Đang xử lý"
            : nextStatus === "RESOLVED"
              ? "Đã hoàn tất"
              : "Mới mở"
        }".`,
      });
    } catch (err) {
      setFeedback({
        kind: "error",
        text: formatUserFacingError(
          err,
          "Không thể cập nhật trạng thái công việc.",
        ),
      });
    } finally {
      setBusyKey(null);
    }
  };

  const handleSaveTaskAssignmentAndDue = async (task: OperationalTaskItem) => {
    if (!canCreateTasks || busyKey) {
      return;
    }
    setBusyKey(`task-meta:${task.task_id}`);
    setFeedback(null);
    try {
      const parsedAssignee = reassignUserId ? Number(reassignUserId) : 0;
      await updateOperationalTask(task.task_id, {
        assignee_user_id: parsedAssignee,
        due_date: editDueDate || null,
        clear_due_date: !editDueDate && Boolean(task.due_date),
      });
      await loadWorkspace(undefined, true);
      dispatchAlertsRefreshEvent();
      setFeedback({
        kind: "success",
        text: "Đã cập nhật người phụ trách và hạn xử lý công việc.",
      });
    } catch (err) {
      setFeedback({
        kind: "error",
        text: formatUserFacingError(
          err,
          "Không thể lưu thay đổi phân công cho công việc này.",
        ),
      });
    } finally {
      setBusyKey(null);
    }
  };

  const handleAddTaskNote = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (!selectedTask || busyKey || taskProgressNote.trim().length < 2) {
      return;
    }
    setBusyKey(`task-note:${selectedTask.task_id}`);
    setFeedback(null);
    try {
      await addOperationalTaskNote(
        selectedTask.task_id,
        taskProgressNote.trim(),
      );
      setTaskProgressNote("");
      await loadWorkspace(undefined, true);
      setFeedback({
        kind: "success",
        text: "Đã lưu ghi chú tiến độ vào lịch sử công việc.",
      });
    } catch (err) {
      setFeedback({
        kind: "error",
        text: formatUserFacingError(err, "Không thể thêm ghi chú công việc."),
      });
    } finally {
      setBusyKey(null);
    }
  };

  const handleSaveRuleConfig = async (rule: AlertRuleConfigItem) => {
    const draft = ruleDrafts[rule.rule_code];
    if (!canManageRules || !draft || busyKey) {
      return;
    }
    setBusyKey(`rule:${rule.rule_code}`);
    setFeedback(null);
    try {
      const parsedThreshold =
        draft.threshold_value.trim() !== ""
          ? Number(draft.threshold_value)
          : null;
      await updateAlertRuleConfig(rule.rule_code, {
        is_enabled: draft.is_enabled,
        severity: draft.severity,
        threshold_value:
          parsedThreshold !== null && Number.isFinite(parsedThreshold)
            ? parsedThreshold
            : undefined,
        dedupe_window_hours: Math.max(
          1,
          Math.min(720, Number(draft.dedupe_window_hours) || 24),
        ),
        cooldown_minutes: Math.max(
          0,
          Math.min(10080, Number(draft.cooldown_minutes) || 60),
        ),
      });
      await loadWorkspace(undefined, true);
      setFeedback({
        kind: "success",
        text: `Đã lưu cấu hình quy tắc "${rule.name_vi}".`,
      });
    } catch (err) {
      setFeedback({
        kind: "error",
        text: formatUserFacingError(
          err,
          "Không thể cập nhật quy tắc cảnh báo.",
        ),
      });
    } finally {
      setBusyKey(null);
    }
  };

  const handleSaveEmailChannelPrefs = async (
    event: FormEvent<HTMLFormElement>,
  ) => {
    event.preventDefault();
    if (busyKey) {
      return;
    }
    setBusyKey("save-channel-prefs");
    setFeedback(null);
    try {
      await updateAlertChannelPreferences({
        email_address: emailAddressDraft.trim() || null,
        email_enabled: emailEnabledDraft,
        email_min_severity: emailMinSeverityDraft,
      });
      await loadWorkspace(undefined, true);
      setFeedback({
        kind: "success",
        text: "Đã lưu tùy chọn kênh nhận cảnh báo cá nhân.",
      });
    } catch (err) {
      setFeedback({
        kind: "error",
        text: formatUserFacingError(
          err,
          "Không thể lưu tùy chọn kênh nhận cảnh báo.",
        ),
      });
    } finally {
      setBusyKey(null);
    }
  };

  const handleTestChannel = async (channel: AlertChannelType) => {
    if (busyKey) {
      return;
    }
    setBusyKey(`test-channel:${channel}`);
    setFeedback(null);
    try {
      const logItem = await testAlertChannelDispatch(
        channel,
        selectedAlert?.alert_id,
      );
      await loadWorkspace(undefined, true);
      setFeedback({
        kind:
          logItem.delivery_status === "FAILED_TRANSPORT" ? "error" : "success",
        text: `${logItem.channel_label_vi}: ${logItem.delivery_status_label_vi} — ${logItem.reason_vi}`,
      });
    } catch (err) {
      setFeedback({
        kind: "error",
        text: formatUserFacingError(
          err,
          "Không thể kiểm tra trạng thái kênh thông báo.",
        ),
      });
    } finally {
      setBusyKey(null);
    }
  };

  if (!canViewAlerts) {
    return (
      <Card>
        <CardContent className="py-10 text-center text-sm text-text-secondary">
          Tài khoản hiện tại không có quyền xem hộp thư cảnh báo và giao việc.
        </CardContent>
      </Card>
    );
  }

  const counts = workspace?.counts;
  const canUpdateSelectedTask = Boolean(
    selectedTask &&
      (canCreateTasks ||
        (canTriageAlerts &&
          currentUserId !== null &&
          selectedTask.assignee_user_id === currentUserId)),
  );

  return (
    <div className="space-y-4" data-testid="alerts-workspace-root">
      {/* Unified Tab + Scope & Filter Toolbar (wraps cleanly without clipping) */}
      <div className="space-y-2.5 rounded-xl border border-border bg-surface p-3.5">
        <div className="flex flex-col gap-2.5">
          <div className="flex flex-wrap items-center justify-between gap-2.5">
            <div
              role="tablist"
              aria-label="Phân khu cảnh báo và giao việc"
              className="flex flex-wrap items-center gap-1.5"
            >
            <button
              type="button"
              role="tab"
              data-testid="alerts-tab-inbox"
              aria-selected={activeTab === "inbox"}
              onClick={() => handleSelectTab("inbox")}
              className={cn(
                "inline-flex shrink-0 cursor-pointer items-center gap-1.5 whitespace-nowrap rounded-lg px-3 py-1.5 text-xs font-semibold transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary",
                activeTab === "inbox"
                  ? "bg-primary text-white shadow-xs"
                  : "bg-neutral text-text-secondary hover:bg-surface-subtle hover:text-on-surface",
              )}
            >
              <Bell className="h-4 w-4" aria-hidden="true" />
              <span>Hộp thư cảnh báo</span>
              {counts && counts.unread_count > 0 ? (
                <CountBadge
                  count={counts.unread_count}
                  label="cảnh báo chưa đọc"
                  tone={
                    (navSummary?.alerts.unread_critical_count ?? 0) > 0
                      ? "critical"
                      : "danger"
                  }
                  size="xs"
                  pulse={alertPulseLevel}
                  pulseKey={alertPulseKey}
                  testId="alerts-tab-inbox-unread-badge"
                />
              ) : null}
            </button>

            <button
              type="button"
              role="tab"
              data-testid="alerts-tab-tasks"
              aria-selected={activeTab === "tasks"}
              onClick={() => handleSelectTab("tasks")}
              className={cn(
                "inline-flex shrink-0 cursor-pointer items-center gap-1.5 whitespace-nowrap rounded-lg px-3 py-1.5 text-xs font-semibold transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary",
                activeTab === "tasks"
                  ? "bg-primary text-white shadow-xs"
                  : "bg-neutral text-text-secondary hover:bg-surface-subtle hover:text-on-surface",
              )}
            >
              <ListTodo className="h-4 w-4" aria-hidden="true" />
              <span>Giao việc &amp; theo dõi</span>
              {counts && counts.overdue_tasks_count > 0 ? (
                <CountBadge
                  count={counts.overdue_tasks_count}
                  label="công việc quá hạn"
                  tone="critical"
                  size="xs"
                  testId="alerts-tab-tasks-overdue-badge"
                />
              ) : counts &&
                counts.open_tasks_count + counts.in_progress_tasks_count > 0 ? (
                <CountBadge
                  count={counts.open_tasks_count + counts.in_progress_tasks_count}
                  label="công việc đang mở"
                  tone="neutral"
                  size="xs"
                  testId="alerts-tab-tasks-open-badge"
                />
              ) : null}
            </button>

            <button
              type="button"
              role="tab"
              data-testid="alerts-tab-settings"
              aria-selected={activeTab === "settings"}
              onClick={() => handleSelectTab("settings")}
              className={cn(
                "inline-flex shrink-0 cursor-pointer items-center gap-1.5 whitespace-nowrap rounded-lg px-3 py-1.5 text-xs font-semibold transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary",
                activeTab === "settings"
                  ? "bg-primary text-white shadow-xs"
                  : "bg-neutral text-text-secondary hover:bg-surface-subtle hover:text-on-surface",
              )}
            >
              <SlidersHorizontal className="h-4 w-4" aria-hidden="true" />
              <span>Quy tắc &amp; kênh nhận</span>
            </button>
          </div>
          </div>

          <div className="flex flex-wrap items-center gap-2 border-t border-border pt-2.5">
            {canViewOrg && locations.length > 0 ? (
              <div className="flex items-center gap-1.5">
                <label
                  htmlFor="alerts-location-filter"
                  className="text-xs font-medium text-text-secondary whitespace-nowrap"
                >
                  Chi nhánh:
                </label>
                <select
                  id="alerts-location-filter"
                  data-testid="alerts-location-select"
                  value={locationId}
                  onChange={(e) => setLocationId(e.target.value)}
                  className="h-8 max-w-[220px] truncate rounded-lg border border-border bg-surface px-2.5 text-xs font-medium text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                >
                  {!isScopedUser ? (
                    <option value="">Toàn bộ phạm vi được phép</option>
                  ) : null}
                  {locations.map((loc) => (
                    <option key={loc.location_id} value={loc.location_id}>
                      {loc.location_name}
                      {loc.location_code &&
                      loc.location_code.replace(/_/g, " ").toLowerCase() !==
                        loc.location_name.trim().toLowerCase()
                        ? ` (${loc.location_code})`
                        : ""}
                    </option>
                  ))}
                </select>
              </div>
            ) : null}

            <Button
              type="button"
              variant="outline"
              size="sm"
              className="whitespace-nowrap"
              onClick={() => void loadWorkspace(undefined, false)}
            >
              <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />
              <span>Làm mới</span>
            </Button>

            {(counts?.unread_count ?? 0) > 0 ? (
              <Button
                type="button"
                variant="outline"
                size="sm"
                className="whitespace-nowrap"
                data-testid="alerts-mark-all-read-btn"
                disabled={busyKey !== null}
                onClick={() => void handleMarkAllRead()}
              >
                <CheckCheck className="h-3.5 w-3.5" aria-hidden="true" />
                <span>Đánh dấu tất cả đã đọc</span>
              </Button>
            ) : null}

            {activeTab === "tasks" && workspace && canCreateTasks ? (
              <Button
                type="button"
                variant="primary"
                size="sm"
                className="whitespace-nowrap"
                data-testid="tasks-open-create-form-btn"
                onClick={() => setCreateFormOpen((prev) => !prev)}
              >
                <Plus className="h-3.5 w-3.5" aria-hidden="true" />
                <span>
                  {createFormOpen ? "Ẩn biểu mẫu tạo việc" : "Giao việc mới"}
                </span>
              </Button>
            ) : null}

            {canManageRules ? (
              <Button
                type="button"
                variant="primary"
                size="sm"
                className="whitespace-nowrap"
                data-testid="alerts-evaluate-scan-btn"
                disabled={busyKey !== null}
                onClick={() => void handleRunEvaluationScan()}
              >
                <ShieldAlert className="h-3.5 w-3.5" aria-hidden="true" />
                <span>
                  {busyKey === "evaluate"
                    ? "Đang quét quy tắc..."
                    : "Quét quy tắc cảnh báo"}
                </span>
              </Button>
            ) : null}
          </div>
        </div>

        {/* Contextual Filter Row */}
        {activeTab === "inbox" && workspace ? (
          <div className="flex flex-wrap items-center gap-2 border-t border-border pt-2.5">
            <select
              aria-label="Chế độ xem hộp thư"
              data-testid="alerts-inbox-mode-select"
              value={inboxFilter}
              onChange={(e) => setInboxFilter(e.target.value)}
              className="h-8 rounded-lg border border-border bg-surface px-2.5 text-xs font-medium text-on-surface"
            >
              <option value="ACTIVE">Đang mở &amp; chưa tạm ẩn</option>
              <option value="UNREAD">Chỉ thông báo chưa đọc</option>
              <option value="SNOOZED">Đang tạm ẩn</option>
              <option value="ALL">Tất cả (kể cả đã đóng)</option>
            </select>

            <select
              aria-label="Mức độ nghiêm trọng"
              value={severityFilter}
              onChange={(e) => setSeverityFilter(e.target.value)}
              className="h-8 rounded-lg border border-border bg-surface px-2.5 text-xs font-medium text-on-surface"
            >
              <option value="ALL">Mọi mức độ nghiêm trọng</option>
              <option value="CRITICAL">Khẩn cấp</option>
              <option value="WARNING">Cần chú ý</option>
              <option value="INFO">Thông tin</option>
            </select>

            <select
              aria-label="Nguồn phát sinh cảnh báo"
              value={domainFilter}
              onChange={(e) => setDomainFilter(e.target.value)}
              className="h-8 rounded-lg border border-border bg-surface px-2.5 text-xs font-medium text-on-surface"
            >
              <option value="ALL">Mọi miền nghiệp vụ</option>
              <option value="ANOMALY">Biến động bất thường</option>
              <option value="DECISION_REVENUE">Biến động doanh thu</option>
              <option value="INVENTORY_DECISION">Tồn kho &amp; mặt hàng</option>
              <option value="DATA_QUALITY">Chất lượng &amp; đồng bộ</option>
              <option value="FORECAST_MONITORING">Giám sát dự báo</option>
            </select>
          </div>
        ) : activeTab === "tasks" && workspace ? (
          <div className="flex flex-wrap items-center gap-2 border-t border-border pt-2.5">
            <select
              aria-label="Trạng thái công việc"
              data-testid="tasks-status-filter"
              value={taskStatusFilter}
              onChange={(e) => setTaskStatusFilter(e.target.value)}
              className="h-8 rounded-lg border border-border bg-surface px-2.5 text-xs font-medium text-on-surface"
            >
              <option value="ALL">Mọi trạng thái công việc</option>
              <option value="OPEN">Mới mở</option>
              <option value="IN_PROGRESS">Đang xử lý</option>
              <option value="RESOLVED">Đã hoàn tất</option>
            </select>

            <select
              aria-label="Phân công phụ trách"
              value={assigneeFilter}
              onChange={(e) => setAssigneeFilter(e.target.value)}
              className="h-8 rounded-lg border border-border bg-surface px-2.5 text-xs font-medium text-on-surface"
            >
              <option value="ALL">Mọi người phụ trách</option>
              <option value="MINE">Việc giao cho tôi</option>
              <option value="UNASSIGNED">Chưa có người nhận</option>
            </select>
          </div>
        ) : null}
      </div>

      {/* Feedback Banner */}
      {feedback ? (
        <div
          role="status"
          aria-live="polite"
          data-testid="alerts-feedback-banner"
          className={cn(
            "flex items-start justify-between gap-3 rounded-xl border px-4 py-3 text-xs font-medium",
            feedback.kind === "error"
              ? "border-danger-border bg-danger-bg/65 text-danger-text"
              : "border-success-border bg-success-bg text-success-text",
          )}
        >
          <span>{cleanAlertVisibleTextVi(feedback.text)}</span>
          <button
            type="button"
            onClick={() => setFeedback(null)}
            className="shrink-0 cursor-pointer underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary rounded"
          >
            Đóng
          </button>
        </div>
      ) : null}

      {/* Summary Cards */}
      {loadStatus === "loading" && !workspace ? (
        <div className="grid grid-cols-2 gap-3 lg:grid-cols-5">
          {Array.from({ length: 5 }).map((_, idx) => (
            <Skeleton key={idx} className="h-24 rounded-xl" />
          ))}
        </div>
      ) : loadStatus === "error" ? (
        <Card className="border-danger-border bg-danger-bg/40">
          <CardContent className="flex flex-col items-start gap-3 py-6 sm:flex-row sm:items-center sm:justify-between">
            <div className="flex items-start gap-2.5 text-sm text-danger-text">
              <AlertTriangle
                className="mt-0.5 h-5 w-5 shrink-0"
                aria-hidden="true"
              />
              <div>
                <p className="font-semibold">
                  Không thể tải hộp thư cảnh báo
                </p>
                <p className="mt-0.5 text-xs">{errorMessage}</p>
              </div>
            </div>
            <Button
              type="button"
              variant="outline"
              size="sm"
              className="whitespace-nowrap"
              onClick={() => void loadWorkspace(undefined, false)}
            >
              <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />
              <span>Thử lại</span>
            </Button>
          </CardContent>
        </Card>
      ) : counts ? (
        <div className="grid grid-cols-2 gap-3 lg:grid-cols-5">
          <Card className="bg-navy-900 text-white border-navy-800">
            <CardContent className="p-3.5">
              <p className="text-xs font-medium text-[#CBD5E1]">
                Thông báo chưa đọc
              </p>
              <p
                className="mt-1 text-xl font-bold tabular-nums whitespace-nowrap xl:text-2xl"
                data-testid="alerts-kpi-unread"
              >
                {formatNumberVi(counts.unread_count)}
              </p>
              <p className="mt-1 text-[11px] text-[#94A3B8] tabular-nums">
                Đang tạm ẩn: {formatNumberVi(counts.snoozed_alerts_count)}
              </p>
            </CardContent>
          </Card>

          <Card>
            <CardContent className="p-3.5">
              <p className="text-xs font-medium text-text-muted">
                Cảnh báo mới phát sinh
              </p>
              <p
                className="mt-1 text-xl font-bold text-danger-text tabular-nums whitespace-nowrap xl:text-2xl"
                data-testid="alerts-kpi-open"
              >
                {formatNumberVi(counts.open_alerts_count)}
              </p>
              <p className="mt-1 text-[11px] text-text-secondary">
                Chưa có người tiếp nhận
              </p>
            </CardContent>
          </Card>

          <Card>
            <CardContent className="p-3.5">
              <p className="text-xs font-medium text-text-muted">
                Đã tiếp nhận (chờ đóng)
              </p>
              <p
                className="mt-1 text-xl font-bold text-warning-text tabular-nums whitespace-nowrap xl:text-2xl"
                data-testid="alerts-kpi-ack"
              >
                {formatNumberVi(counts.acknowledged_alerts_count)}
              </p>
              <p className="mt-1 text-[11px] text-text-secondary tabular-nums">
                Đã xử lý xong: {formatNumberVi(counts.resolved_alerts_count)}
              </p>
            </CardContent>
          </Card>

          <Card>
            <CardContent className="p-3.5">
              <p className="text-xs font-medium text-text-muted">
                Công việc đang mở / xử lý
              </p>
              <p
                className="mt-1 text-xl font-bold text-on-surface tabular-nums whitespace-nowrap xl:text-2xl"
                data-testid="alerts-kpi-tasks"
              >
                {formatNumberVi(
                  counts.open_tasks_count + counts.in_progress_tasks_count,
                )}
              </p>
              <p className="mt-1 text-[11px] text-text-secondary tabular-nums">
                Mới mở: {formatNumberVi(counts.open_tasks_count)} · Đang làm:{" "}
                {formatNumberVi(counts.in_progress_tasks_count)}
              </p>
            </CardContent>
          </Card>

          <Card className="col-span-2 lg:col-span-1">
            <CardContent className="p-3.5">
              <p className="text-xs font-medium text-text-muted">
                Giao cho tôi / Quá hạn
              </p>
              <p className="mt-1 text-xl font-bold text-primary tabular-nums whitespace-nowrap xl:text-2xl">
                {formatNumberVi(counts.assigned_to_me_open_count)}
              </p>
              <p
                className={cn(
                  "mt-1 text-[11px] tabular-nums",
                  counts.overdue_tasks_count > 0
                    ? "font-semibold text-danger-text"
                    : "text-text-secondary",
                )}
              >
                Quá hạn xử lý: {formatNumberVi(counts.overdue_tasks_count)}
              </p>
            </CardContent>
          </Card>
        </div>
      ) : null}

      {/* TAB 1: INBOX */}
      {activeTab === "inbox" && workspace ? (
        <div className="space-y-4">
          {alertsList.length === 0 ? (
            <Card>
              <CardContent className="flex flex-col items-center justify-center py-12 text-center">
                <CheckCircle2
                  className="h-9 w-9 text-success-text"
                  strokeWidth={1.75}
                  aria-hidden="true"
                />
                <p className="mt-3 text-sm font-semibold text-on-surface">
                  Không có cảnh báo phù hợp với bộ lọc hiện tại
                </p>
                <p className="mt-1 max-w-md text-xs text-text-muted">
                  Bạn có thể chuyển sang chế độ &ldquo;Tất cả (kể cả đã
                  đóng)&rdquo; hoặc &ldquo;Đang tạm ẩn&rdquo; để tra cứu lịch sử
                  sự kiện trước đó.
                </p>
              </CardContent>
            </Card>
          ) : (
            <div className="grid grid-cols-1 gap-4 lg:grid-cols-12">
              <div className="space-y-2.5 lg:col-span-6">
                {alertsList.map((item) => {
                  const isSelected = selectedAlert?.alert_id === item.alert_id;
                  const isNewlyPulsingAlert =
                    !item.is_read &&
                    item.lifecycle_status === "OPEN" &&
                    alertPulseLevel !== "none" &&
                    navSummary?.alerts.latest_unread_alert_id === item.alert_id;
                  const isReadButUnresolved =
                    item.is_read && item.lifecycle_status !== "RESOLVED";
                  return (
                    <button
                      key={item.alert_id}
                      type="button"
                      data-testid={`alert-list-item-${item.alert_id}`}
                      data-alert-pulse={isNewlyPulsingAlert ? alertPulseLevel : "none"}
                      onClick={() => setSelectedAlertId(item.alert_id)}
                      className={cn(
                        "w-full cursor-pointer rounded-xl border p-3.5 text-left transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary",
                        isSelected
                          ? "border-primary bg-primary-soft/45 shadow-xs"
                          : !item.is_read &&
                              item.lifecycle_status === "OPEN" &&
                              item.severity === "CRITICAL"
                            ? "border-danger-border bg-danger-bg/35 hover:bg-danger-bg/55"
                            : item.is_read
                              ? "border-border bg-surface hover:bg-surface-subtle"
                              : "border-primary/30 bg-surface hover:bg-primary-soft/25",
                        isNewlyPulsingAlert && alertPulseLevel === "critical"
                          ? "rda-alert-surface-pulse-critical"
                          : isNewlyPulsingAlert && alertPulseLevel === "warning"
                            ? "rda-alert-surface-pulse-warning"
                            : "",
                      )}
                    >
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <div className="flex flex-wrap items-center gap-1.5">
                          {!item.is_read && item.lifecycle_status !== "RESOLVED" ? (
                            <span
                              aria-label="Chưa đọc"
                              className="inline-block h-2 w-2 rounded-full bg-[var(--badge-count-bg)]"
                            />
                          ) : null}
                          <Badge
                            variant={mapAlertSeverityBadgeVariant(item.severity)}
                          >
                            {item.severity_label_vi}
                          </Badge>
                          <Badge
                            variant={mapAlertLifecycleBadgeVariant(
                              item.lifecycle_status,
                            )}
                          >
                            {item.lifecycle_label_vi}
                          </Badge>
                          {isReadButUnresolved ? (
                            <Badge
                              variant="neutral"
                              data-testid={`alert-read-unresolved-${item.alert_id}`}
                            >
                              Đã đọc · Chưa xử lý
                            </Badge>
                          ) : null}
                          {item.is_snoozed ? (
                            <Badge variant="neutral">Đang tạm ẩn</Badge>
                          ) : null}
                        </div>
                        <span className="text-[11px] text-text-muted tabular-nums">
                          {formatDateTimeVi(item.last_seen_at)}
                        </span>
                      </div>

                      <p className="mt-2 text-sm font-semibold text-on-surface">
                        {cleanAlertVisibleTextVi(item.headline_vi)}
                      </p>
                      <p className="mt-1 line-clamp-2 text-xs leading-relaxed text-text-secondary">
                        {cleanAlertVisibleTextVi(item.summary_vi)}
                      </p>

                      <div className="mt-2.5 flex flex-wrap items-center justify-between gap-2 text-[11px] text-text-muted">
                        <span>
                          {item.source_domain_label_vi}
                          {item.location_name ? ` · ${item.location_name}` : ""}
                        </span>
                        <span className="tabular-nums">
                          Ghi nhận {formatNumberVi(item.occurrence_count)} lần
                          {item.linked_tasks_count > 0
                            ? ` · ${formatNumberVi(item.linked_tasks_count)} việc liên kết`
                            : ""}
                        </span>
                      </div>
                    </button>
                  );
                })}
              </div>

              {selectedAlert ? (
                <Card
                  className="h-fit lg:sticky lg:top-20 lg:col-span-6 lg:max-h-[calc(100vh-6rem)] lg:overflow-y-auto"
                  data-testid="alert-detail-panel"
                >
                  <CardHeader className="space-y-2 border-b border-border pb-4">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div className="flex flex-wrap items-center gap-1.5">
                        <Badge
                          variant={mapAlertSeverityBadgeVariant(
                            selectedAlert.severity,
                          )}
                        >
                          {selectedAlert.severity_label_vi}
                        </Badge>
                        <Badge
                          variant={mapAlertLifecycleBadgeVariant(
                            selectedAlert.lifecycle_status,
                          )}
                        >
                          {selectedAlert.lifecycle_label_vi}
                        </Badge>
                        <Badge variant={selectedAlert.is_read ? "neutral" : "default"}>
                          {selectedAlert.is_read ? "Đã đọc" : "Chưa đọc"}
                        </Badge>
                      </div>
                      <Link
                        href={selectedAlert.source_link_path}
                        className="inline-flex items-center gap-1 text-xs font-semibold text-primary hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary rounded"
                      >
                        <span>{selectedAlert.source_link_label_vi}</span>
                        <ExternalLink className="h-3.5 w-3.5" aria-hidden="true" />
                      </Link>
                    </div>
                    <CardTitle
                      className="text-base leading-snug"
                      title={`Mã nội bộ: ${selectedAlert.alert_id}`}
                    >
                      {cleanAlertVisibleTextVi(selectedAlert.headline_vi)}
                    </CardTitle>
                    <CardDescription className="text-xs leading-relaxed">
                      Quy tắc: {selectedAlert.rule_name_vi}
                      {selectedAlert.location_name
                        ? ` · Chi nhánh: ${selectedAlert.location_name}`
                        : " · Phạm vi toàn hệ thống"}
                    </CardDescription>
                  </CardHeader>

                  <CardContent className="space-y-4 pt-4">
                    <div className="rounded-lg border border-border bg-neutral/60 p-3 text-xs leading-relaxed text-on-surface">
                      {cleanAlertVisibleTextVi(selectedAlert.summary_vi)}
                    </div>

                    <div className="grid grid-cols-2 gap-2.5 text-xs">
                      <div className="rounded-lg border border-border p-2.5">
                        <p className="text-[11px] text-text-muted">
                          Phát hiện lần đầu
                        </p>
                        <p className="mt-0.5 font-semibold text-on-surface tabular-nums">
                          {formatDateTimeVi(selectedAlert.first_seen_at)}
                        </p>
                      </div>
                      <div className="rounded-lg border border-border p-2.5">
                        <p className="text-[11px] text-text-muted">
                          Số lần lặp đã gộp
                        </p>
                        <p className="mt-0.5 font-semibold text-on-surface tabular-nums">
                          {formatNumberVi(selectedAlert.occurrence_count)} lần
                        </p>
                      </div>
                    </div>

                    {selectedAlert.acknowledged_at ? (
                      <div className="rounded-lg border border-warning-border bg-warning-bg/50 px-3 py-2 text-xs text-warning-text">
                        <strong>Đã tiếp nhận:</strong> @
                        {selectedAlert.acknowledged_by_username ?? "vận hành"} lúc{" "}
                        {formatDateTimeVi(selectedAlert.acknowledged_at)}
                        {selectedAlert.acknowledge_note
                          ? ` — "${selectedAlert.acknowledge_note}"`
                          : ""}
                      </div>
                    ) : null}

                    {selectedAlert.resolved_at ? (
                      <div className="rounded-lg border border-success-border bg-success-bg px-3 py-2 text-xs text-success-text">
                        <strong>Đã xử lý xong:</strong> @
                        {selectedAlert.resolved_by_username ?? "quản lý"} lúc{" "}
                        {formatDateTimeVi(selectedAlert.resolved_at)}
                        {selectedAlert.resolution_note
                          ? ` — "${selectedAlert.resolution_note}"`
                          : ""}
                      </div>
                    ) : null}

                    {/* Personal Inbox Controls (Read / Snooze) */}
                    <div className="space-y-2 border-t border-border pt-3">
                      <p className="text-xs font-semibold text-on-surface">
                        Trạng thái hộp thư cá nhân (không ảnh hưởng thành viên khác)
                      </p>
                      <div className="flex flex-wrap gap-2">
                        <Button
                          type="button"
                          variant="outline"
                          size="sm"
                          disabled={busyKey !== null}
                          onClick={() => void handleToggleRead(selectedAlert)}
                        >
                          <CheckCheck className="h-3.5 w-3.5" aria-hidden="true" />
                          <span>
                            {selectedAlert.is_read
                              ? "Đánh dấu chưa đọc"
                              : "Đánh dấu đã đọc"}
                          </span>
                        </Button>

                        {selectedAlert.is_snoozed ? (
                          <Button
                            type="button"
                            variant="outline"
                            size="sm"
                            disabled={busyKey !== null}
                            onClick={() =>
                              void handleSnooze(selectedAlert.alert_id, 0)
                            }
                          >
                            <RotateCcw className="h-3.5 w-3.5" aria-hidden="true" />
                            <span>Bỏ tạm ẩn ngay</span>
                          </Button>
                        ) : (
                          SNOOZE_PRESETS_VI.map((preset) => (
                            <Button
                              key={preset.minutes}
                              type="button"
                              variant="ghost"
                              size="sm"
                              disabled={busyKey !== null}
                              onClick={() =>
                                void handleSnooze(
                                  selectedAlert.alert_id,
                                  preset.minutes,
                                )
                              }
                            >
                              <Clock className="h-3.5 w-3.5" aria-hidden="true" />
                              <span>{preset.label}</span>
                            </Button>
                          ))
                        )}
                      </div>
                    </div>

                    {/* Shared Operational Triage & Task Handoff */}
                    <div className="space-y-2.5 border-t border-border pt-3">
                      <p className="text-xs font-semibold text-on-surface">
                        Điều phối vận hành chung (tiếp nhận khác với đóng hoàn tất)
                      </p>
                      {canTriageAlerts ? (
                        <>
                          <input
                            type="text"
                            value={triageNote}
                            onChange={(e) => setTriageNote(e.target.value)}
                            placeholder="Ghi chú tiếp nhận hoặc kết quả xử lý (tùy chọn)..."
                            maxLength={400}
                            className="h-9 w-full rounded-lg border border-border bg-surface px-3 text-xs text-on-surface"
                          />
                          <div className="flex flex-wrap gap-2">
                            {selectedAlert.lifecycle_status === "OPEN" ? (
                              <Button
                                type="button"
                                variant="outline"
                                size="sm"
                                data-testid="alert-acknowledge-btn"
                                disabled={busyKey !== null}
                                onClick={() =>
                                  void handleTriage(
                                    selectedAlert.alert_id,
                                    "ACKNOWLEDGE",
                                  )
                                }
                              >
                                <UserCheck
                                  className="h-3.5 w-3.5"
                                  aria-hidden="true"
                                />
                                <span>Tiếp nhận cảnh báo</span>
                              </Button>
                            ) : null}

                            {canCreateTasks &&
                            selectedAlert.lifecycle_status !== "RESOLVED" ? (
                              <Button
                                type="button"
                                variant="outline"
                                size="sm"
                                data-testid="alert-resolve-btn"
                                disabled={busyKey !== null}
                                onClick={() =>
                                  void handleTriage(
                                    selectedAlert.alert_id,
                                    "RESOLVE",
                                  )
                                }
                              >
                                <CheckCircle2
                                  className="h-3.5 w-3.5"
                                  aria-hidden="true"
                                />
                                <span>Đóng hoàn tất</span>
                              </Button>
                            ) : null}

                            {canCreateTasks &&
                            selectedAlert.lifecycle_status === "RESOLVED" ? (
                              <Button
                                type="button"
                                variant="outline"
                                size="sm"
                                disabled={busyKey !== null}
                                onClick={() =>
                                  void handleTriage(
                                    selectedAlert.alert_id,
                                    "REOPEN",
                                  )
                                }
                              >
                                <RotateCcw
                                  className="h-3.5 w-3.5"
                                  aria-hidden="true"
                                />
                                <span>Mở lại cảnh báo</span>
                              </Button>
                            ) : null}

                            {canCreateTasks ? (
                              <Button
                                type="button"
                                variant="primary"
                                size="sm"
                                data-testid="alert-create-task-btn"
                                onClick={() =>
                                  handlePrefillTaskFromAlert(selectedAlert)
                                }
                              >
                                <Plus className="h-3.5 w-3.5" aria-hidden="true" />
                                <span>Giao việc xử lý</span>
                              </Button>
                            ) : null}
                          </div>
                        </>
                      ) : (
                        <p className="text-xs text-text-muted">
                          Tài khoản hiện tại ở chế độ chỉ xem đối với thao tác
                          điều phối chung và giao việc.
                        </p>
                      )}
                    </div>
                  </CardContent>
                </Card>
              ) : null}
            </div>
          )}
        </div>
      ) : null}

      {/* TAB 2: OPERATIONAL TASKS */}
      {activeTab === "tasks" && workspace ? (
        <div className="space-y-4">
          {canCreateTasks && createFormOpen ? (
            <Card data-testid="tasks-create-form-card">
              <CardHeader className="pb-3">
                <CardTitle className="text-base">
                  Tạo và phân công công việc vận hành
                </CardTitle>
                <CardDescription>
                  Gắn người phụ trách, hạn hoàn thành và đường dẫn đối chiếu về
                  nguồn cảnh báo gốc.
                </CardDescription>
              </CardHeader>
              <CardContent>
                <form
                  onSubmit={(e) => void handleCreateTask(e)}
                  className="space-y-3"
                >
                  <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
                    <div>
                      <label
                        htmlFor="new-task-title"
                        className="mb-1 block text-xs font-medium text-on-surface"
                      >
                        Tiêu đề công việc *
                      </label>
                      <input
                        id="new-task-title"
                        data-testid="new-task-title-input"
                        type="text"
                        required
                        minLength={3}
                        maxLength={200}
                        value={newTaskTitle}
                        onChange={(e) => setNewTaskTitle(e.target.value)}
                        placeholder="Ví dụ: Kiểm kê tồn kho gạo thơm tại Chi nhánh Quận 1"
                        className="h-9 w-full rounded-lg border border-border bg-surface px-3 text-xs text-on-surface"
                      />
                    </div>

                    <div className="grid grid-cols-2 gap-2.5">
                      <div>
                        <label
                          htmlFor="new-task-priority"
                          className="mb-1 block text-xs font-medium text-on-surface"
                        >
                          Mức ưu tiên
                        </label>
                        <select
                          id="new-task-priority"
                          value={newTaskPriority}
                          onChange={(e) =>
                            setNewTaskPriority(
                              e.target.value as OperationalTaskPriority,
                            )
                          }
                          className="h-9 w-full rounded-lg border border-border bg-surface px-2.5 text-xs text-on-surface"
                        >
                          <option value="CRITICAL">Khẩn cấp</option>
                          <option value="HIGH">Ưu tiên cao</option>
                          <option value="MEDIUM">Trung bình</option>
                          <option value="LOW">Theo dõi thường</option>
                        </select>
                      </div>

                      <div>
                        <label
                          htmlFor="new-task-due"
                          className="mb-1 block text-xs font-medium text-on-surface"
                        >
                          Hạn hoàn thành
                        </label>
                        <input
                          id="new-task-due"
                          type="date"
                          value={newTaskDueDate}
                          onChange={(e) => setNewTaskDueDate(e.target.value)}
                          className="h-9 w-full rounded-lg border border-border bg-surface px-2.5 text-xs text-on-surface"
                        />
                      </div>
                    </div>
                  </div>

                  <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
                    <div>
                      <label
                        htmlFor="new-task-assignee"
                        className="mb-1 block text-xs font-medium text-on-surface"
                      >
                        Người phụ trách xử lý
                      </label>
                      <select
                        id="new-task-assignee"
                        data-testid="new-task-assignee-select"
                        value={newTaskAssigneeId}
                        onChange={(e) => setNewTaskAssigneeId(e.target.value)}
                        className="h-9 w-full rounded-lg border border-border bg-surface px-2.5 text-xs text-on-surface"
                      >
                        <option value="">Chưa chỉ định người nhận</option>
                        {workspace.assignable_users.map((u) => (
                          <option key={u.user_id} value={String(u.user_id)}>
                            {u.display_name} (@{u.username})
                          </option>
                        ))}
                      </select>
                    </div>

                    {locations.length > 0 ? (
                      <div>
                        <label
                          htmlFor="new-task-location"
                          className="mb-1 block text-xs font-medium text-on-surface"
                        >
                          Chi nhánh áp dụng
                        </label>
                        <select
                          id="new-task-location"
                          value={newTaskLocationId}
                          onChange={(e) => setNewTaskLocationId(e.target.value)}
                          className="h-9 w-full rounded-lg border border-border bg-surface px-2.5 text-xs text-on-surface"
                        >
                          {!isScopedUser ? (
                            <option value="">Toàn hệ thống</option>
                          ) : null}
                          {locations.map((loc) => (
                            <option key={loc.location_id} value={loc.location_id}>
                              {loc.location_name}
                            </option>
                          ))}
                        </select>
                      </div>
                    ) : null}
                  </div>

                  <div>
                    <label
                      htmlFor="new-task-desc"
                      className="mb-1 block text-xs font-medium text-on-surface"
                    >
                      Hướng dẫn kiểm tra &amp; ghi chú giao việc
                    </label>
                    <textarea
                      id="new-task-desc"
                      rows={2}
                      maxLength={1500}
                      value={newTaskDesc}
                      onChange={(e) => setNewTaskDesc(e.target.value)}
                      placeholder="Mô tả bước kiểm tra thực tế tại cửa hàng hoặc kho..."
                      className="w-full rounded-lg border border-border bg-surface p-2.5 text-xs text-on-surface"
                    />
                  </div>

                  <div className="flex flex-wrap items-center justify-end gap-2">
                    <Button
                      type="button"
                      variant="outline"
                      size="sm"
                      onClick={() => setCreateFormOpen(false)}
                    >
                      Hủy
                    </Button>
                    <Button
                      type="submit"
                      variant="primary"
                      size="sm"
                      data-testid="new-task-submit-btn"
                      disabled={busyKey !== null || newTaskTitle.trim().length < 3}
                    >
                      <Plus className="h-3.5 w-3.5" aria-hidden="true" />
                      <span>Tạo &amp; lưu công việc</span>
                    </Button>
                  </div>
                </form>
              </CardContent>
            </Card>
          ) : null}

          {tasksList.length === 0 ? (
            <Card>
              <CardContent className="flex flex-col items-center justify-center py-12 text-center">
                <ListTodo
                  className="h-9 w-9 text-text-muted"
                  strokeWidth={1.75}
                  aria-hidden="true"
                />
                <p className="mt-3 text-sm font-semibold text-on-surface">
                  Chưa có công việc xử lý nào trong danh sách lọc
                </p>
                <p className="mt-1 max-w-md text-xs text-text-muted">
                  Chọn một cảnh báo trong Hộp thư và nhấn &ldquo;Giao việc xử
                  lý&rdquo; để khởi tạo phân công có theo dõi hạn hoàn thành.
                </p>
              </CardContent>
            </Card>
          ) : (
            <div className="grid grid-cols-1 gap-4 lg:grid-cols-12">
              <div className="space-y-2.5 lg:col-span-6">
                {tasksList.map((task) => {
                  const isSelected = selectedTask?.task_id === task.task_id;
                  return (
                    <button
                      key={task.task_id}
                      type="button"
                      data-testid={`task-list-item-${task.task_id}`}
                      onClick={() => setSelectedTaskId(task.task_id)}
                      className={cn(
                        "w-full cursor-pointer rounded-xl border p-3.5 text-left transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary",
                        isSelected
                          ? "border-primary bg-primary-soft/45 shadow-xs"
                          : "border-border bg-surface hover:bg-surface-subtle",
                      )}
                    >
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <div className="flex flex-wrap items-center gap-1.5">
                          <Badge
                            variant={mapTaskPriorityBadgeVariant(task.priority)}
                          >
                            {task.priority_label_vi}
                          </Badge>
                          <Badge
                            variant={mapTaskStatusBadgeVariant(task.status)}
                          >
                            {task.status_label_vi}
                          </Badge>
                          {task.is_overdue ? (
                            <Badge variant="danger">Quá hạn</Badge>
                          ) : null}
                        </div>
                        {task.due_date ? (
                          <span className="inline-flex items-center gap-1 text-[11px] text-text-muted tabular-nums">
                            <CalendarClock
                              className="h-3 w-3"
                              aria-hidden="true"
                            />
                            <span>Hạn: {formatDateVi(task.due_date)}</span>
                          </span>
                        ) : null}
                      </div>

                      <p className="mt-2 text-sm font-semibold text-on-surface">
                        {cleanAlertVisibleTextVi(task.title)}
                      </p>

                      <div className="mt-2 flex flex-wrap items-center justify-between gap-2 text-[11px] text-text-secondary">
                        <span>
                          Phụ trách:{" "}
                          <strong>
                            {task.assignee_display_name ?? "Chưa phân công"}
                          </strong>
                        </span>
                        {task.location_name ? (
                          <span>{task.location_name}</span>
                        ) : null}
                      </div>
                    </button>
                  );
                })}
              </div>

              {selectedTask ? (
                <Card
                  className="h-fit lg:sticky lg:top-20 lg:col-span-6 lg:max-h-[calc(100vh-6rem)] lg:overflow-y-auto"
                  data-testid="task-detail-panel"
                >
                  <CardHeader className="space-y-2 border-b border-border pb-4">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div className="flex flex-wrap items-center gap-1.5">
                        <Badge
                          variant={mapTaskPriorityBadgeVariant(
                            selectedTask.priority,
                          )}
                        >
                          {selectedTask.priority_label_vi}
                        </Badge>
                        <Badge
                          variant={mapTaskStatusBadgeVariant(
                            selectedTask.status,
                          )}
                        >
                          {selectedTask.status_label_vi}
                        </Badge>
                        {selectedTask.is_overdue ? (
                          <Badge variant="danger">Quá hạn xử lý</Badge>
                        ) : null}
                      </div>
                      <Link
                        href={selectedTask.source_link_path}
                        className="inline-flex items-center gap-1 text-xs font-semibold text-primary hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary rounded"
                      >
                        <span>{selectedTask.source_link_label_vi}</span>
                        <ArrowUpRight className="h-3.5 w-3.5" aria-hidden="true" />
                      </Link>
                    </div>
                    <CardTitle
                      className="text-base leading-snug"
                      title={`Mã công việc: ${selectedTask.task_id}`}
                    >
                      {cleanAlertVisibleTextVi(selectedTask.title)}
                    </CardTitle>
                    <CardDescription className="text-xs">
                      Người tạo: @{selectedTask.created_by_username ?? "hệ thống"}
                      {selectedTask.location_name
                        ? ` · Chi nhánh: ${selectedTask.location_name}`
                        : ""}
                    </CardDescription>
                  </CardHeader>

                  <CardContent className="space-y-4 pt-4">
                    {selectedTask.description ? (
                      <div className="rounded-lg border border-border bg-neutral/60 p-3 text-xs leading-relaxed text-on-surface">
                        {cleanAlertVisibleTextVi(selectedTask.description)}
                      </div>
                    ) : null}

                    {selectedTask.alert_headline_vi ? (
                      <div className="rounded-lg border border-primary/25 bg-primary-soft/30 px-3 py-2 text-xs">
                        <span className="font-semibold text-on-surface">
                          Cảnh báo liên kết:{" "}
                        </span>
                        <span className="text-text-secondary">
                          {cleanAlertVisibleTextVi(
                            selectedTask.alert_headline_vi,
                          )}
                        </span>
                      </div>
                    ) : null}

                    {/* Status Transitions */}
                    {canUpdateSelectedTask ? (
                      <div className="space-y-2 border-t border-border pt-3">
                        <p className="text-xs font-semibold text-on-surface">
                          Chuyển bước xử lý công việc
                        </p>
                        <div className="flex flex-wrap gap-2">
                          {selectedTask.status === "OPEN" ? (
                            <Button
                              type="button"
                              variant="outline"
                              size="sm"
                              data-testid="task-start-progress-btn"
                              disabled={busyKey !== null}
                              onClick={() =>
                                void handleTaskStatusTransition(
                                  selectedTask,
                                  "IN_PROGRESS",
                                )
                              }
                            >
                              Bắt đầu xử lý
                            </Button>
                          ) : null}

                          {selectedTask.status !== "RESOLVED" ? (
                            <Button
                              type="button"
                              variant="primary"
                              size="sm"
                              data-testid="task-resolve-btn"
                              disabled={busyKey !== null}
                              onClick={() =>
                                void handleTaskStatusTransition(
                                  selectedTask,
                                  "RESOLVED",
                                )
                              }
                            >
                              <CheckCircle2
                                className="h-3.5 w-3.5"
                                aria-hidden="true"
                              />
                              <span>Đánh dấu hoàn tất</span>
                            </Button>
                          ) : (
                            <Button
                              type="button"
                              variant="outline"
                              size="sm"
                              disabled={busyKey !== null}
                              onClick={() =>
                                void handleTaskStatusTransition(
                                  selectedTask,
                                  "IN_PROGRESS",
                                )
                              }
                            >
                              <RotateCcw
                                className="h-3.5 w-3.5"
                                aria-hidden="true"
                              />
                              <span>Mở lại công việc</span>
                            </Button>
                          )}
                        </div>
                      </div>
                    ) : null}

                    {/* Reassign & Due Date (Managers / Admins) */}
                    {canCreateTasks ? (
                      <div className="space-y-2 border-t border-border pt-3">
                        <p className="text-xs font-semibold text-on-surface">
                          Điều chỉnh người phụ trách &amp; hạn hoàn thành
                        </p>
                        <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
                          <select
                            aria-label="Đổi người phụ trách"
                            value={reassignUserId}
                            onChange={(e) => setReassignUserId(e.target.value)}
                            className="h-9 rounded-lg border border-border bg-surface px-2.5 text-xs text-on-surface"
                          >
                            <option value="0">Chưa chỉ định</option>
                            {workspace.assignable_users.map((u) => (
                              <option key={u.user_id} value={String(u.user_id)}>
                                {u.display_name} (@{u.username})
                              </option>
                            ))}
                          </select>
                          <input
                            type="date"
                            aria-label="Đổi hạn hoàn thành"
                            value={editDueDate}
                            onChange={(e) => setEditDueDate(e.target.value)}
                            className="h-9 rounded-lg border border-border bg-surface px-2.5 text-xs text-on-surface"
                          />
                        </div>
                        <Button
                          type="button"
                          variant="outline"
                          size="sm"
                          disabled={busyKey !== null}
                          onClick={() =>
                            void handleSaveTaskAssignmentAndDue(selectedTask)
                          }
                        >
                          Lưu phân công &amp; hạn xử lý
                        </Button>
                      </div>
                    ) : null}

                    {/* Progress Note Form */}
                    {canTriageAlerts ? (
                      <form
                        onSubmit={(e) => void handleAddTaskNote(e)}
                        className="space-y-2 border-t border-border pt-3"
                      >
                        <label
                          htmlFor="task-progress-note"
                          className="block text-xs font-semibold text-on-surface"
                        >
                          Thêm ghi chú tiến độ kiểm tra
                        </label>
                        <div className="flex gap-2">
                          <input
                            id="task-progress-note"
                            data-testid="task-note-input"
                            type="text"
                            maxLength={600}
                            value={taskProgressNote}
                            onChange={(e) =>
                              setTaskProgressNote(e.target.value)
                            }
                            placeholder="Nhập kết quả kiểm tra thực tế..."
                            className="h-9 flex-1 rounded-lg border border-border bg-surface px-3 text-xs text-on-surface"
                          />
                          <Button
                            type="submit"
                            variant="outline"
                            size="sm"
                            data-testid="task-note-submit-btn"
                            disabled={
                              busyKey !== null ||
                              taskProgressNote.trim().length < 2
                            }
                          >
                            <MessageSquarePlus
                              className="h-3.5 w-3.5"
                              aria-hidden="true"
                            />
                            <span>Lưu</span>
                          </Button>
                        </div>
                      </form>
                    ) : null}

                    {/* Audit History Timeline */}
                    <div className="space-y-2 border-t border-border pt-3">
                      <p className="text-xs font-semibold text-on-surface">
                        Lịch sử cập nhật &amp; ghi chú ({selectedTask.events.length})
                      </p>
                      <ol className="max-h-56 space-y-2 overflow-y-auto pr-1">
                        {selectedTask.events.map((ev) => (
                          <li
                            key={ev.event_id}
                            className="rounded-lg border border-border bg-surface-subtle/60 px-3 py-2 text-xs"
                          >
                            <div className="flex items-center justify-between gap-2">
                              <span className="font-semibold text-on-surface">
                                {ev.event_label_vi}
                              </span>
                              <span className="text-[10px] text-text-muted tabular-nums">
                                {formatDateTimeVi(ev.created_at)}
                              </span>
                            </div>
                            {ev.note ? (
                              <p className="mt-1 text-text-secondary">
                                {ev.note}
                              </p>
                            ) : null}
                            {ev.actor_username ? (
                              <p className="mt-0.5 text-[10px] text-text-muted">
                                Thực hiện bởi: @{ev.actor_username}
                              </p>
                            ) : null}
                          </li>
                        ))}
                      </ol>
                    </div>
                  </CardContent>
                </Card>
              ) : null}
            </div>
          )}
        </div>
      ) : null}

      {/* TAB 3: RULES & CHANNELS */}
      {activeTab === "settings" && workspace ? (
        <div className="grid grid-cols-1 gap-5 xl:grid-cols-12">
          {/* Left: Rule Configurations */}
          <Card className="xl:col-span-7">
            <CardHeader>
              <CardTitle className="text-base">
                Cấu hình quy tắc cảnh báo &amp; chống lặp thông báo
              </CardTitle>
              <CardDescription>
                Quy tắc thuộc phân hệ chưa có sự kiện nguồn sẽ giữ trạng thái
                chờ nguồn sự kiện và không phát cảnh báo giả.
              </CardDescription>
            </CardHeader>
            <CardContent className="space-y-3">
              {workspace.rules.map((rule) => {
                const draft = ruleDrafts[rule.rule_code];
                const isAvailable = rule.capability_status === "AVAILABLE";
                const editable = canManageRules && isAvailable;
                return (
                  <div
                    key={rule.rule_code}
                    data-testid={`alert-rule-card-${rule.rule_code}`}
                    className="rounded-xl border border-border bg-surface-subtle/40 p-3.5 space-y-2.5"
                  >
                    <div className="flex flex-wrap items-start justify-between gap-2">
                      <div className="space-y-0.5">
                        <div className="flex flex-wrap items-center gap-2">
                          <h3 className="text-sm font-semibold text-on-surface">
                            {rule.name_vi}
                          </h3>
                          {isAvailable ? (
                            <Badge
                              variant={rule.is_enabled ? "success" : "neutral"}
                            >
                              {rule.is_enabled ? "Đang bật" : "Đang tắt"}
                            </Badge>
                          ) : (
                            <Badge variant="warning">Chờ nguồn sự kiện</Badge>
                          )}
                        </div>
                        <p className="text-xs text-text-secondary">
                          {rule.description_vi}
                        </p>
                      </div>
                    </div>

                    {!isAvailable && rule.unavailable_reason_vi ? (
                      <div className="rounded-lg border border-warning-border bg-warning-bg/50 px-3 py-2 text-xs text-warning-text">
                        {rule.unavailable_reason_vi}
                      </div>
                    ) : null}

                    {draft ? (
                      <div className="grid grid-cols-2 gap-2.5 pt-1 sm:grid-cols-4">
                        <label className="flex items-center gap-2 text-xs font-medium text-on-surface">
                          <input
                            type="checkbox"
                            disabled={!editable}
                            checked={draft.is_enabled}
                            onChange={(e) =>
                              setRuleDrafts((prev) => ({
                                ...prev,
                                [rule.rule_code]: {
                                  ...draft,
                                  is_enabled: e.target.checked,
                                },
                              }))
                            }
                            className="h-4 w-4 rounded border-border"
                          />
                          <span>Kích hoạt</span>
                        </label>

                        <div>
                          <label className="mb-1 block text-[11px] text-text-muted">
                            Mức độ
                          </label>
                          <select
                            disabled={!editable}
                            aria-label={`Mức độ cho ${rule.name_vi}`}
                            value={draft.severity}
                            onChange={(e) =>
                              setRuleDrafts((prev) => ({
                                ...prev,
                                [rule.rule_code]: {
                                  ...draft,
                                  severity: e.target.value as AlertSeverity,
                                },
                              }))
                            }
                            className="h-8 w-full rounded-lg border border-border bg-surface px-2 text-xs text-on-surface disabled:opacity-60"
                          >
                            <option value="CRITICAL">Khẩn cấp</option>
                            <option value="WARNING">Cần chú ý</option>
                            <option value="INFO">Thông tin</option>
                          </select>
                        </div>

                        <div>
                          <label className="mb-1 block text-[11px] text-text-muted">
                            Ngưỡng ({rule.threshold_unit_label_vi ?? "giá trị"})
                          </label>
                          <input
                            type="number"
                            step="0.5"
                            disabled={!editable}
                            aria-label={`Ngưỡng kích hoạt ${rule.name_vi}`}
                            value={draft.threshold_value}
                            onChange={(e) =>
                              setRuleDrafts((prev) => ({
                                ...prev,
                                [rule.rule_code]: {
                                  ...draft,
                                  threshold_value: e.target.value,
                                },
                              }))
                            }
                            className="h-8 w-full rounded-lg border border-border bg-surface px-2 text-xs text-on-surface tabular-nums disabled:opacity-60"
                          />
                        </div>

                        <div>
                          <label className="mb-1 block text-[11px] text-text-muted">
                            Chờ mở lại (phút)
                          </label>
                          <input
                            type="number"
                            min={0}
                            max={10080}
                            disabled={!editable}
                            aria-label={`Thời gian chờ mở lại ${rule.name_vi}`}
                            value={draft.cooldown_minutes}
                            onChange={(e) =>
                              setRuleDrafts((prev) => ({
                                ...prev,
                                [rule.rule_code]: {
                                  ...draft,
                                  cooldown_minutes: e.target.value,
                                },
                              }))
                            }
                            className="h-8 w-full rounded-lg border border-border bg-surface px-2 text-xs text-on-surface tabular-nums disabled:opacity-60"
                          />
                        </div>
                      </div>
                    ) : null}

                    {editable ? (
                      <div className="flex justify-end">
                        <Button
                          type="button"
                          variant="outline"
                          size="sm"
                          disabled={busyKey !== null}
                          onClick={() => void handleSaveRuleConfig(rule)}
                        >
                          Lưu quy tắc
                        </Button>
                      </div>
                    ) : null}
                  </div>
                );
              })}
            </CardContent>
          </Card>

          {/* Right: Channel Preferences & Fail-Closed Delivery Logs */}
          <div className="space-y-4 xl:col-span-5">
            <Card>
              <CardHeader>
                <CardTitle className="text-base">
                  Kênh nhận thông báo &amp; bảo vệ an toàn
                </CardTitle>
                <CardDescription>
                  Hộp thư trên trình duyệt là kênh chính. Thư điện tử và thông
                  báo di động chỉ gửi khi có xác nhận người dùng và hạ tầng sẵn
                  sàng.
                </CardDescription>
              </CardHeader>
              <CardContent className="space-y-4">
                <div className="rounded-lg border border-border bg-neutral/60 p-3 space-y-2 text-xs">
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-semibold text-on-surface">
                      Hộp thư trình duyệt
                    </span>
                    <Badge variant="success">Đang hoạt động</Badge>
                  </div>
                  <p className="text-text-secondary">
                    {workspace.channel_readiness.web_inbox_status_vi}
                  </p>
                </div>

                <form
                  onSubmit={(e) => void handleSaveEmailChannelPrefs(e)}
                  className="space-y-2.5 rounded-lg border border-border p-3"
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="inline-flex items-center gap-1.5 text-xs font-semibold text-on-surface">
                      <Mail className="h-3.5 w-3.5" aria-hidden="true" />
                      <span>Thư điện tử vận hành</span>
                    </span>
                    <Badge
                      variant={
                        workspace.channel_readiness.email_delivery_enabled
                          ? "success"
                          : "warning"
                      }
                    >
                      {workspace.channel_readiness.email_delivery_enabled
                        ? "Sẵn sàng gửi"
                        : "Chặn an toàn"}
                    </Badge>
                  </div>
                  <p className="text-[11px] text-text-secondary">
                    {workspace.channel_readiness.email_status_vi}
                  </p>

                  <input
                    type="email"
                    aria-label="Địa chỉ thư điện tử nhận cảnh báo"
                    placeholder="vanhanh@cuahang.vn"
                    value={emailAddressDraft}
                    onChange={(e) => setEmailAddressDraft(e.target.value)}
                    className="h-9 w-full rounded-lg border border-border bg-surface px-3 text-xs text-on-surface"
                  />

                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <label className="flex items-center gap-2 text-xs text-on-surface">
                      <input
                        type="checkbox"
                        checked={emailEnabledDraft}
                        onChange={(e) => setEmailEnabledDraft(e.target.checked)}
                        className="h-4 w-4 rounded border-border"
                      />
                      <span>Xác nhận nhận cảnh báo qua thư</span>
                    </label>

                    <select
                      aria-label="Mức cảnh báo tối thiểu nhận thư"
                      value={emailMinSeverityDraft}
                      onChange={(e) =>
                        setEmailMinSeverityDraft(
                          e.target.value as AlertSeverity,
                        )
                      }
                      className="h-8 rounded-lg border border-border bg-surface px-2 text-xs text-on-surface"
                    >
                      <option value="CRITICAL">Chỉ Khẩn cấp</option>
                      <option value="WARNING">Từ Cần chú ý</option>
                      <option value="INFO">Mọi mức độ</option>
                    </select>
                  </div>

                  <div className="flex flex-wrap gap-2 pt-1">
                    <Button
                      type="submit"
                      variant="outline"
                      size="sm"
                      disabled={busyKey !== null}
                    >
                      Lưu tùy chọn thư
                    </Button>
                    <Button
                      type="button"
                      variant="ghost"
                      size="sm"
                      data-testid="alerts-test-email-channel-btn"
                      disabled={busyKey !== null}
                      onClick={() => void handleTestChannel("EMAIL_SMTP")}
                    >
                      <Send className="h-3.5 w-3.5" aria-hidden="true" />
                      <span>Kiểm tra kênh thư</span>
                    </Button>
                  </div>
                </form>

                <div className="space-y-2 rounded-lg border border-border p-3 text-xs">
                  <div className="flex items-center justify-between gap-2">
                    <span className="inline-flex items-center gap-1.5 font-semibold text-on-surface">
                      <Smartphone className="h-3.5 w-3.5" aria-hidden="true" />
                      <span>Thông báo đẩy trên di động</span>
                    </span>
                    <Badge variant="neutral">Chưa có thiết bị</Badge>
                  </div>
                  <p className="text-[11px] text-text-secondary">
                    {workspace.channel_readiness.mobile_status_vi}
                  </p>
                  <Button
                    type="button"
                    variant="ghost"
                    size="sm"
                    data-testid="alerts-test-mobile-channel-btn"
                    disabled={busyKey !== null}
                    onClick={() => void handleTestChannel("MOBILE_PUSH")}
                  >
                    Kiểm tra trạng thái di động
                  </Button>
                </div>
              </CardContent>
            </Card>

            <Card>
              <CardHeader className="pb-2">
                <CardTitle className="text-sm">
                  Nhật ký kiểm tra gửi thông báo gần đây
                </CardTitle>
              </CardHeader>
              <CardContent>
                {workspace.delivery_logs.length === 0 ? (
                  <p className="text-xs text-text-muted">
                    Chưa có lượt kiểm tra chuyển tiếp kênh ngoài nào.
                  </p>
                ) : (
                  <div className="space-y-2">
                    {workspace.delivery_logs.slice(0, 6).map((log) => (
                      <div
                        key={log.delivery_id}
                        className="rounded-lg border border-border bg-surface-subtle/50 p-2.5 text-xs"
                      >
                        <div className="flex flex-wrap items-center justify-between gap-1.5">
                          <span className="font-semibold text-on-surface">
                            {log.channel_label_vi}
                          </span>
                          <Badge
                            variant={mapDeliveryStatusBadgeVariant(
                              log.delivery_status,
                            )}
                          >
                            {log.delivery_status_label_vi}
                          </Badge>
                        </div>
                        <p className="mt-1 text-[11px] text-text-secondary">
                          {cleanAlertVisibleTextVi(log.reason_vi)}
                        </p>
                      </div>
                    ))}
                  </div>
                )}
              </CardContent>
            </Card>
          </div>
        </div>
      ) : null}
    </div>
  );
}
