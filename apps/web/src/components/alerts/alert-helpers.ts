import type {
  AlertDeliveryStatus,
  AlertLifecycleStatus,
  AlertSeverity,
  OperationalTaskItem,
  OperationalTaskPriority,
  OperationalTaskStatus,
} from "@/types/alerts";

export type AlertUiBadgeVariant =
  | "default"
  | "teal"
  | "success"
  | "warning"
  | "danger"
  | "neutral";

export const SNOOZE_PRESETS_VI: readonly {
  minutes: number;
  label: string;
}[] = [
  { minutes: 60, label: "Tạm ẩn 1 giờ" },
  { minutes: 240, label: "Tạm ẩn 4 giờ" },
  { minutes: 1440, label: "Tạm ẩn 24 giờ" },
] as const;

export function formatUnreadBadgeCount(count: number | null | undefined): string | null {
  if (count === null || count === undefined || !Number.isFinite(count) || count <= 0) {
    return null;
  }
  const safe = Math.floor(count);
  return safe > 99 ? "99+" : String(safe);
}

export function getBellAriaLabel(unreadCount: number): string {
  if (!Number.isFinite(unreadCount) || unreadCount <= 0) {
    return "Hộp thư thông báo (không có thông báo mới chưa đọc)";
  }
  return `Hộp thư thông báo (${Math.floor(unreadCount)} thông báo chưa đọc)`;
}

export function mapAlertSeverityBadgeVariant(
  severity: AlertSeverity,
): AlertUiBadgeVariant {
  switch (severity) {
    case "CRITICAL":
      return "danger";
    case "WARNING":
      return "warning";
    case "INFO":
    default:
      return "default";
  }
}

export function mapAlertLifecycleBadgeVariant(
  status: AlertLifecycleStatus,
): AlertUiBadgeVariant {
  switch (status) {
    case "OPEN":
      return "danger";
    case "ACKNOWLEDGED":
      return "warning";
    case "RESOLVED":
    default:
      return "success";
  }
}

export function mapTaskPriorityBadgeVariant(
  priority: OperationalTaskPriority,
): AlertUiBadgeVariant {
  switch (priority) {
    case "CRITICAL":
      return "danger";
    case "HIGH":
      return "warning";
    case "MEDIUM":
      return "default";
    case "LOW":
    default:
      return "neutral";
  }
}

export function mapTaskStatusBadgeVariant(
  status: OperationalTaskStatus,
): AlertUiBadgeVariant {
  switch (status) {
    case "OPEN":
      return "warning";
    case "IN_PROGRESS":
      return "default";
    case "RESOLVED":
    default:
      return "success";
  }
}

export function mapDeliveryStatusBadgeVariant(
  status: AlertDeliveryStatus,
): AlertUiBadgeVariant {
  switch (status) {
    case "DELIVERED_IN_APP":
    case "SENT_SMTP":
      return "success";
    case "SKIPPED_NOT_OPTED_IN":
      return "neutral";
    case "BLOCKED_PROVIDER_DISABLED":
    case "BLOCKED_NO_DEVICE_TOKEN":
      return "warning";
    case "FAILED_TRANSPORT":
    default:
      return "danger";
  }
}

export function buildCreateTaskHref(options: {
  alertId?: string | null;
  title?: string | null;
  sourcePath?: string | null;
  sourceModule?: string | null;
  locationId?: string | null;
}): string {
  const params = new URLSearchParams();
  params.set("tab", "inbox");
  params.set("subtab", "tasks");
  params.set("create", "1");
  if (options.alertId?.trim()) {
    params.set("alert_id", options.alertId.trim());
  }
  if (options.title?.trim()) {
    params.set("title", options.title.trim().slice(0, 180));
  }
  if (options.sourcePath?.trim() && options.sourcePath.trim().startsWith("/")) {
    params.set("source_path", options.sourcePath.trim());
  }
  if (options.sourceModule?.trim()) {
    params.set("source_module", options.sourceModule.trim());
  }
  if (options.locationId?.trim()) {
    params.set("location_id", options.locationId.trim());
  }
  return `/decisions?${params.toString()}`;
}

export function selectActiveDashboardTasks(
  tasks: readonly OperationalTaskItem[],
  maxItems = 3,
): OperationalTaskItem[] {
  return tasks
    .filter((t) => t.status !== "RESOLVED")
    .slice(0, Math.max(0, maxItems));
}

export function cleanAlertVisibleTextVi(
  raw: string | null | undefined,
): string {
  if (!raw) {
    return "";
  }
  return raw
    .replace(
      /\(\s*(?:mã(?:\s+[a-zà-ỹ]+)*\s*:?\s*)?(?:aevt|alrt|otask|arun|snap|dprop)_[a-z0-9_]+\s*\)/gi,
      "",
    )
    .replace(
      /\[\s*(?:mã(?:\s+[a-zà-ỹ]+)*\s*:?\s*)?(?:aevt|alrt|otask|arun|snap|dprop)_[a-z0-9_]+\s*\]/gi,
      "",
    )
    .replace(
      /(?:[·•—–-]\s*)?(?:mã\s*(?:sự kiện|cảnh báo|phiên|công việc)?\s*:?\s*)?\b(?:aevt|alrt|otask|arun|snap|dprop)_[a-z0-9_]+\b/gi,
      "",
    )
    .replace(/\s+([,.;:!?])/g, "$1")
    .replace(/\s{2,}/g, " ")
    .trim();
}
