"use client";

import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import {
  AlertTriangle,
  ArrowRight,
  Bell,
  Boxes,
  Building2,
  CalendarClock,
  CheckCircle2,
  ClipboardCheck,
  FilePlus2,
  FileSpreadsheet,
  Loader2,
  MessageSquare,
  Package,
  RefreshCw,
  ShoppingBag,
  Store,
} from "lucide-react";
import {
  BRANCH_REQUEST_EXECUTION_LABELS,
  BRANCH_REQUEST_STATUS_LABELS,
  CLOSING_STATUS_LABELS,
  getBranchRequestStatusVariant,
  getClosingStatusBadgeVariant,
} from "@/components/branch-ops/branch-ops-helpers";
import { useMessagingRealtime } from "@/components/messaging/messaging-realtime-provider";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import {
  fetchBranchManagerWorkspace,
  fetchConversations,
  openDirectConversation,
} from "@/lib/api/messaging-client";
import {
  formatDateTimeVi,
  formatDateVi,
  formatNumberVi,
} from "@/lib/formatters/retail";
import { formatUserFacingError } from "@/lib/plain-language";
import { cn } from "@/lib/utils";
import type { AuthUserPublic } from "@/types/auth";
import type { BranchManagerWorkspaceResponse } from "@/types/branch-ops";
import type { ConversationSummaryItem } from "@/types/messaging";

function severityBadgeVariant(
  sev: "CRITICAL" | "HIGH" | "MEDIUM" | "INFO",
): "danger" | "warning" | "teal" | "neutral" {
  switch (sev) {
    case "CRITICAL":
      return "danger";
    case "HIGH":
      return "warning";
    case "MEDIUM":
      return "teal";
    default:
      return "neutral";
  }
}

export interface StoreManagerOpsBarProps {
  user: AuthUserPublic;
  selectedLocationId: string;
  onSelectLocation?: (locationId: string) => void;
  onExportClick?: () => void;
  periodLabelVi?: string;
}

/**
 * Role-adapted Store Manager Command Header + Action Queue + Inventory/Expiry + Recent Proposals & Conversations.
 * Also renders the Owner/Coordinator Store Attention strip when viewed by ALL_LOCATIONS roles.
 */
export function StoreManagerHeaderAndQueue({
  user,
  selectedLocationId,
  onSelectLocation,
  onExportClick,
  periodLabelVi,
}: StoreManagerOpsBarProps) {
  const router = useRouter();
  const { unreadMessagesCount, unackedAnnouncementsCount, subscribe } =
    useMessagingRealtime();

  const [status, setStatus] = useState<"loading" | "success" | "error">("loading");
  const [workspace, setWorkspace] =
    useState<BranchManagerWorkspaceResponse | null>(null);
  const [recentConvs, setRecentConvs] = useState<ConversationSummaryItem[]>([]);
  const [errorMsg, setErrorMsg] = useState("");
  const [openingChatFor, setOpeningChatFor] = useState<number | null>(null);

  const isScopedManager =
    user.role === "branch_manager" ||
    (user.role === "manager" && user.location_access_mode === "SCOPED");
  const isStaff = user.role === "branch_staff";
  const canUseMessages = user.permissions.includes("messages:use");

  const loadWorkspace = useCallback(
    async (signal?: AbortSignal) => {
      setStatus("loading");
      setErrorMsg("");
      try {
        const [ws, convs] = await Promise.all([
          fetchBranchManagerWorkspace(selectedLocationId || null, signal),
          canUseMessages
            ? fetchConversations({ limit: 4 }, signal).catch(() => null)
            : Promise.resolve(null),
        ]);
        setWorkspace(ws);
        if (convs) {
          setRecentConvs(convs.items);
        }
        setStatus("success");
      } catch (err) {
        if (err instanceof DOMException && err.name === "AbortError") {
          return;
        }
        setErrorMsg(
          formatUserFacingError(
            err,
            "Không thể tải bảng vận hành cửa hàng. Vui lòng thử lại.",
          ),
        );
        setStatus("error");
      }
    },
    [canUseMessages, selectedLocationId],
  );

  useEffect(() => {
    const controller = new AbortController();
    const timer = window.setTimeout(() => {
      void loadWorkspace(controller.signal);
    }, 0);
    return () => {
      window.clearTimeout(timer);
      controller.abort();
    };
  }, [loadWorkspace]);

  // Refresh recent conversation preview cleanly when realtime message arrives
  useEffect(() => {
    if (!canUseMessages) {
      return;
    }
    return subscribe((ev) => {
      if (
        ev.eventType === "MESSAGE_CREATED" ||
        ev.eventType === "CONVERSATION_UPDATED"
      ) {
        void fetchConversations({ limit: 4 })
          .then((res) => setRecentConvs(res.items))
          .catch(() => {});
      }
    });
  }, [canUseMessages, subscribe]);

  const handleOpenDirectChat = async (targetUserId: number | null) => {
    if (!targetUserId) {
      router.push("/messages");
      return;
    }
    setOpeningChatFor(targetUserId);
    try {
      const conv = await openDirectConversation(targetUserId);
      router.push(`/messages?conversation=${encodeURIComponent(conv.conversation_id)}`);
    } catch {
      router.push("/messages");
    } finally {
      setOpeningChatFor(null);
    }
  };

  if (status === "loading" && !workspace) {
    return (
      <div className="space-y-3" aria-label="Đang tải không gian vận hành cửa hàng">
        <Skeleton className="h-24 w-full rounded-xl" />
        {(isScopedManager || isStaff) ? (
          <div className="grid grid-cols-1 gap-3 lg:grid-cols-2">
            <Skeleton className="h-44 rounded-xl" />
            <Skeleton className="h-44 rounded-xl" />
          </div>
        ) : null}
      </div>
    );
  }

  if (status === "error" && !workspace) {
    return (
      <Card className="border-danger-border bg-danger-bg/40">
        <CardContent className="flex flex-wrap items-center justify-between gap-3 p-4 text-xs text-danger-text">
          <div className="flex items-center gap-2">
            <AlertTriangle className="h-4 w-4 shrink-0" aria-hidden="true" />
            <span>{errorMsg}</span>
          </div>
          <Button
            type="button"
            variant="outline"
            size="sm"
            onClick={() => void loadWorkspace()}
          >
            <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />
            <span>Thử lại</span>
          </Button>
        </CardContent>
      </Card>
    );
  }

  if (!workspace) {
    return null;
  }

  // Strict zero-store guard for scoped users — NEVER fallback to chain-wide data!
  if (workspace.is_scoped_mode && !workspace.has_assigned_locations) {
    return (
      <Card className="border-warning-border bg-warning-bg/50">
        <CardContent className="space-y-3 p-6">
          <div className="flex items-start gap-3">
            <Store className="mt-0.5 h-5 w-5 shrink-0 text-warning-text" aria-hidden="true" />
            <div className="space-y-1.5">
              <h2 className="text-base font-semibold text-on-surface">
                Tài khoản chưa được phân công cửa hàng
              </h2>
              <p className="text-sm text-text-secondary">
                Để bảo đảm phân tách số liệu giữa các cửa hàng, hệ thống không hiển thị dữ liệu toàn chuỗi khi tài khoản chưa được gán chi nhánh phụ trách. Vui lòng liên hệ chủ doanh nghiệp hoặc người điều phối để được cấp quyền cửa hàng.
              </p>
              {canUseMessages ? (
                <div className="pt-1">
                  <Button
                    type="button"
                    size="sm"
                    variant="primary"
                    disabled={openingChatFor !== null}
                    onClick={() =>
                      void handleOpenDirectChat(workspace.coordinator_user_id)
                    }
                  >
                    <MessageSquare className="h-3.5 w-3.5" aria-hidden="true" />
                    <span>Nhắn chủ doanh nghiệp yêu cầu cấp quyền</span>
                  </Button>
                </div>
              ) : null}
            </div>
          </div>
        </CardContent>
      </Card>
    );
  }

  const effectiveUnread = Math.max(
    unreadMessagesCount,
    workspace.unread_messages_count,
  );
  const effectiveUnacked = Math.max(
    unackedAnnouncementsCount,
    workspace.unacked_announcements_count,
  );

  // -------------------------------------------------------------------------
  // 1) Store Staff Focused Operational View (strictly within branch_staff permissions)
  // -------------------------------------------------------------------------
  if (isStaff) {
    const storeName =
      workspace.active_location?.location_name ??
      workspace.assigned_locations[0]?.location_name ??
      "Cửa hàng phụ trách";
    return (
      <div className="space-y-4">
        <Card className="border-primary/20 bg-surface">
          <CardContent className="flex flex-col gap-4 p-5 sm:flex-row sm:items-center sm:justify-between">
            <div className="space-y-1">
              <div className="flex flex-wrap items-center gap-2">
                <Badge variant="teal">Nhân viên cửa hàng</Badge>
                <span className="text-xs text-text-muted">
                  Ngày kinh doanh: {formatDateVi(workspace.as_of_date)}
                </span>
              </div>
              <h1 className="text-xl font-bold tracking-tight text-on-surface">
                {storeName}
              </h1>
              <p className="text-xs text-text-secondary">
                Không gian tác nghiệp bán hàng, tra cứu tồn kho và trao đổi nội bộ đúng phạm vi cửa hàng của bạn.
              </p>
            </div>
            <div className="flex flex-wrap items-center gap-2">
              <Link
                href="/sales"
                className="inline-flex h-9 items-center gap-1.5 rounded-lg bg-primary px-3.5 text-xs font-semibold text-white transition-colors hover:bg-primary/90 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
              >
                <ShoppingBag className="h-3.5 w-3.5" aria-hidden="true" />
                <span>Ghi nhận đơn bán</span>
              </Link>
              <Link
                href="/products"
                className="inline-flex h-9 items-center gap-1.5 rounded-lg border border-border-strong bg-surface px-3 text-xs font-semibold text-on-surface hover:bg-neutral focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
              >
                <Package className="h-3.5 w-3.5" aria-hidden="true" />
                <span>Sản phẩm & Tồn kho</span>
              </Link>
              {canUseMessages ? (
                <Link
                  href="/messages"
                  className="inline-flex h-9 items-center gap-1.5 rounded-lg border border-border-strong bg-surface px-3 text-xs font-semibold text-on-surface hover:bg-neutral focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                >
                  <MessageSquare className="h-3.5 w-3.5 text-primary" aria-hidden="true" />
                  <span>Trao đổi nội bộ</span>
                  {effectiveUnread > 0 ? (
                    <Badge variant="danger">{effectiveUnread}</Badge>
                  ) : null}
                </Link>
              ) : null}
            </div>
          </CardContent>
        </Card>

        <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
          <Card>
            <CardHeader className="pb-2">
              <CardTitle className="flex items-center gap-2 text-sm">
                <Boxes className="h-4 w-4 text-primary" aria-hidden="true" />
                <span>Trạng thái cửa hàng hôm nay</span>
              </CardTitle>
            </CardHeader>
            <CardContent className="space-y-3 text-xs">
              {workspace.today_closing ? (
                <div className="flex items-center justify-between rounded-lg border border-border bg-neutral/60 px-3 py-2.5">
                  <span className="text-text-secondary">Chốt sổ ngày {formatDateVi(workspace.today_closing.closing_date)}</span>
                  <Badge variant={getClosingStatusBadgeVariant(workspace.today_closing.status)}>
                    {CLOSING_STATUS_LABELS[workspace.today_closing.status]}
                  </Badge>
                </div>
              ) : null}
              <div className="grid grid-cols-2 gap-2.5">
                <div className="rounded-lg border border-border p-3">
                  <p className="text-[11px] text-text-muted">Mặt hàng sắp thiếu</p>
                  <p className="mt-1 text-lg font-bold tabular-nums text-on-surface">
                    {formatNumberVi(workspace.low_stock_count)}
                  </p>
                </div>
                <div className="rounded-lg border border-border p-3">
                  <p className="text-[11px] text-text-muted">Lô cận/quá hạn (≤14 ngày)</p>
                  <p className="mt-1 text-lg font-bold tabular-nums text-warning-text">
                    {formatNumberVi(
                      workspace.expired_lots_count + workspace.near_expiry_14d_lots_count,
                    )}
                  </p>
                </div>
              </div>
              <p className="text-[11px] text-text-muted">
                Số liệu tồn kho và hạn dùng ghi nhận tại ngày {formatDateVi(workspace.as_of_date)}.
              </p>
            </CardContent>
          </Card>

          <Card>
            <CardHeader className="flex flex-row items-center justify-between pb-2">
              <CardTitle className="flex items-center gap-2 text-sm">
                <MessageSquare className="h-4 w-4 text-primary" aria-hidden="true" />
                <span>Trao đổi & Thông báo cửa hàng</span>
              </CardTitle>
              <Link
                href="/messages"
                className="text-xs font-semibold text-primary hover:underline"
              >
                Mở hộp thư
              </Link>
            </CardHeader>
            <CardContent className="space-y-2 text-xs">
              {effectiveUnacked > 0 ? (
                <Link
                  href="/messages?type=ANNOUNCEMENT"
                  className="flex items-center justify-between rounded-lg border border-warning-border bg-warning-bg/60 px-3 py-2 text-warning-text"
                >
                  <span className="font-medium">
                    Có {effectiveUnacked} thông báo mới cần xác nhận đã đọc
                  </span>
                  <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
                </Link>
              ) : null}
              {recentConvs.length === 0 ? (
                <p className="rounded-lg border border-dashed border-border p-4 text-center text-text-secondary">
                  Chưa có hội thoại nào. Bạn có thể mở Trao đổi nội bộ để nhắn tin với quản lý cửa hàng.
                </p>
              ) : (
                recentConvs.map((c) => (
                  <Link
                    key={c.conversation_id}
                    href={`/messages?conversation=${encodeURIComponent(c.conversation_id)}`}
                    className="flex items-center justify-between gap-2 rounded-lg border border-border bg-surface px-3 py-2 transition-colors hover:bg-neutral/70"
                  >
                    <div className="min-w-0">
                      <p className="truncate font-semibold text-on-surface">{c.title}</p>
                      <p className="truncate text-[11px] text-text-muted">
                        {c.last_message_preview || c.subtitle || "Chưa có tin nhắn"}
                      </p>
                    </div>
                    {c.unread_count > 0 ? (
                      <Badge variant="danger">{c.unread_count}</Badge>
                    ) : null}
                  </Link>
                ))
              )}
            </CardContent>
          </Card>
        </div>
      </div>
    );
  }

  // -------------------------------------------------------------------------
  // 2) Store Manager Command Header + Action Queue + Inventory/Expiry + Proposals/Chat
  // -------------------------------------------------------------------------
  if (isScopedManager) {
    const activeLoc = workspace.active_location ?? workspace.assigned_locations[0];
    return (
      <div className="space-y-4">
        {/* Store Manager Command Header */}
        <Card className="border-primary/20 bg-surface shadow-xs">
          <CardContent className="flex flex-col gap-3.5 p-4 sm:p-5">
            <div className="flex flex-col gap-3 lg:flex-row lg:items-center lg:justify-between">
              <div className="min-w-0 space-y-1">
                <div className="flex flex-wrap items-center gap-2">
                  <Badge variant="teal">Không gian Quản lý cửa hàng</Badge>
                  {workspace.today_closing ? (
                    <Badge
                      variant={getClosingStatusBadgeVariant(
                        workspace.today_closing.status,
                      )}
                    >
                      Chốt sổ hôm nay: {CLOSING_STATUS_LABELS[workspace.today_closing.status]}
                    </Badge>
                  ) : null}
                </div>
                <div className="flex flex-wrap items-center gap-2.5">
                  <h2 className="text-lg font-bold tracking-tight text-on-surface">
                    {activeLoc?.location_name ?? "Cửa hàng phụ trách"}
                  </h2>
                  {workspace.assigned_locations.length > 1 && onSelectLocation ? (
                    <select
                      aria-label="Chọn cửa hàng phụ trách"
                      value={activeLoc?.location_id ?? ""}
                      onChange={(e) => onSelectLocation(e.target.value)}
                      className="h-8 rounded-lg border border-border-strong bg-surface px-2.5 text-xs font-medium text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                    >
                      {workspace.assigned_locations.map((loc) => (
                        <option key={loc.location_id} value={loc.location_id}>
                          {loc.location_name}
                        </option>
                      ))}
                    </select>
                  ) : null}
                </div>
                <p className="flex flex-wrap items-center gap-x-3 gap-y-1 text-xs text-text-secondary">
                  <span>
                    Ngày kinh doanh:{" "}
                    <strong className="text-on-surface">
                      {formatDateVi(workspace.as_of_date)}
                    </strong>
                  </span>
                  {periodLabelVi ? (
                    <span>
                      Kỳ doanh số:{" "}
                      <strong className="text-on-surface">{periodLabelVi}</strong>
                    </span>
                  ) : null}
                  <span className="text-text-muted">
                    Cập nhật lúc {formatDateTimeVi(workspace.generated_at)}
                  </span>
                </p>
              </div>

              {/* 4 High-Frequency Store Manager Actions */}
              <div className="flex flex-wrap items-center gap-2">
                <Link
                  href={`/branch-ops?tab=closings&closing_date=${workspace.as_of_date}`}
                  data-testid="manager-quick-closing"
                  className="inline-flex h-9 items-center gap-1.5 rounded-lg bg-primary px-3.5 text-xs font-semibold text-white transition-colors hover:bg-primary/90 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                >
                  <ClipboardCheck className="h-3.5 w-3.5" aria-hidden="true" />
                  <span>Chốt sổ</span>
                </Link>
                <Link
                  href="/branch-ops?tab=requests"
                  data-testid="manager-quick-request"
                  className="inline-flex h-9 items-center gap-1.5 rounded-lg border border-border-strong bg-surface px-3 text-xs font-semibold text-on-surface transition-colors hover:bg-neutral focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                >
                  <FilePlus2 className="h-3.5 w-3.5 text-primary" aria-hidden="true" />
                  <span>Tạo đề xuất</span>
                </Link>
                {canUseMessages ? (
                  <Button
                    type="button"
                    size="sm"
                    variant="outline"
                    className="h-9"
                    data-testid="manager-quick-chat-owner"
                    disabled={openingChatFor !== null}
                    onClick={() =>
                      void handleOpenDirectChat(workspace.coordinator_user_id)
                    }
                  >
                    {openingChatFor !== null ? (
                      <Loader2 className="h-3.5 w-3.5 animate-spin" aria-hidden="true" />
                    ) : (
                      <MessageSquare className="h-3.5 w-3.5 text-teal-700" aria-hidden="true" />
                    )}
                    <span>Nhắn chủ doanh nghiệp</span>
                    {effectiveUnread > 0 ? (
                      <Badge variant="danger">{effectiveUnread}</Badge>
                    ) : null}
                  </Button>
                ) : null}
                {onExportClick ? (
                  <Button
                    type="button"
                    size="sm"
                    variant="outline"
                    className="h-9"
                    onClick={onExportClick}
                  >
                    <FileSpreadsheet className="h-3.5 w-3.5 text-primary" aria-hidden="true" />
                    <span>Xuất báo cáo</span>
                  </Button>
                ) : null}
              </div>
            </div>
          </CardContent>
        </Card>

        {/* Unified Actionable Daily Queue + Inventory/Expiry + Proposals & Chat */}
        <div className="grid grid-cols-1 gap-4 xl:grid-cols-12">
          {/* Việc cần làm hôm nay */}
          <Card className="xl:col-span-5">
            <CardHeader className="flex flex-row items-center justify-between pb-2.5">
              <div>
                <CardTitle className="flex items-center gap-2 text-sm">
                  <CalendarClock className="h-4 w-4 text-primary" aria-hidden="true" />
                  <span>Việc cần làm hôm nay</span>
                </CardTitle>
                <p className="mt-0.5 text-[11px] text-text-muted">
                  Danh sách gom theo ưu tiên, bấm từng mục để xử lý trực tiếp.
                </p>
              </div>
              <Badge variant={workspace.today_actions.length > 0 ? "warning" : "success"}>
                {workspace.today_actions.length} mục
              </Badge>
            </CardHeader>
            <CardContent>
              {workspace.today_actions.length === 0 ? (
                <div className="flex items-center gap-2 rounded-xl border border-success-border bg-success-bg/50 p-4 text-xs text-success-text">
                  <CheckCircle2 className="h-4 w-4 shrink-0" aria-hidden="true" />
                  <span>Hiện chưa có đầu việc khẩn nào tồn đọng tại cửa hàng.</span>
                </div>
              ) : (
                <div className="space-y-2">
                  {workspace.today_actions.slice(0, 7).map((act) => (
                    <Link
                      key={act.item_id}
                      href={act.target_href}
                      className="group flex items-start justify-between gap-2.5 rounded-xl border border-border bg-surface p-3 text-xs transition-colors hover:border-primary/40 hover:bg-neutral/50 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                    >
                      <div className="min-w-0 space-y-0.5">
                        <div className="flex flex-wrap items-center gap-1.5">
                          <Badge variant={severityBadgeVariant(act.severity)}>
                            {act.status_label_vi}
                          </Badge>
                          {act.due_label_vi ? (
                            <span className="text-[10.5px] text-text-muted">
                              Hạn: {act.due_label_vi}
                            </span>
                          ) : null}
                        </div>
                        <p className="font-semibold text-on-surface group-hover:text-primary">
                          {act.title}
                        </p>
                        <p className="line-clamp-2 text-[11px] text-text-secondary">
                          {act.detail_vi}
                        </p>
                      </div>
                      <ArrowRight
                        className="mt-1 h-3.5 w-3.5 shrink-0 text-text-muted transition-transform group-hover:translate-x-0.5 group-hover:text-primary"
                        aria-hidden="true"
                      />
                    </Link>
                  ))}
                </div>
              )}
            </CardContent>
          </Card>

          {/* Tồn kho & Hạn dùng tại mốc hiện tại */}
          <Card className="xl:col-span-3">
            <CardHeader className="pb-2.5">
              <CardTitle className="flex items-center gap-2 text-sm">
                <Boxes className="h-4 w-4 text-teal-700" aria-hidden="true" />
                <span>Tồn kho & Hạn dùng</span>
              </CardTitle>
              <p className="mt-0.5 text-[11px] text-text-muted">
                Đánh giá tại mốc tồn hiện tại ({formatDateVi(workspace.as_of_date)}), tách biệt với kỳ doanh thu.
              </p>
            </CardHeader>
            <CardContent className="space-y-3 text-xs">
              <div className="grid grid-cols-2 gap-2.5">
                <div className="rounded-xl border border-border bg-neutral/50 p-3">
                  <p className="text-[11px] text-text-muted">Sắp thiếu / hết tồn</p>
                  <p className="mt-1 text-lg font-bold tabular-nums text-warning-text">
                    {formatNumberVi(workspace.low_stock_count)}
                  </p>
                </div>
                <div className="rounded-xl border border-border bg-neutral/50 p-3">
                  <p className="text-[11px] text-text-muted">Lô quá hạn</p>
                  <p
                    className={cn(
                      "mt-1 text-lg font-bold tabular-nums",
                      workspace.expired_lots_count > 0
                        ? "text-danger-text"
                        : "text-on-surface",
                    )}
                  >
                    {formatNumberVi(workspace.expired_lots_count)}
                  </p>
                </div>
                <div className="rounded-xl border border-border bg-neutral/50 p-3">
                  <p className="text-[11px] text-text-muted">Cận hạn ≤14 ngày</p>
                  <p className="mt-1 text-lg font-bold tabular-nums text-warning-text">
                    {formatNumberVi(workspace.near_expiry_14d_lots_count)}
                  </p>
                </div>
                <div className="rounded-xl border border-border bg-neutral/50 p-3">
                  <p className="text-[11px] text-text-muted">Tồn chưa gắn lô</p>
                  <p className="mt-1 text-lg font-bold tabular-nums text-text-secondary">
                    {formatNumberVi(workspace.untracked_stock_units)}
                  </p>
                </div>
              </div>
              {workspace.untracked_stock_units > 0 ? (
                <p className="rounded-lg bg-neutral/80 px-2.5 py-2 text-[11px] text-text-secondary">
                  Một phần tồn kho chưa có thông tin lô/hạn dùng — không suy diễn là không có hàng cận hạn.
                </p>
              ) : null}
              <div className="flex flex-col gap-1.5 pt-1">
                <Link
                  href={`/advisor?advisor_tab=inventory${activeLoc ? `&location_id=${encodeURIComponent(activeLoc.location_id)}` : ""}`}
                  className="inline-flex items-center justify-between rounded-lg border border-border-strong px-3 py-2 font-semibold text-on-surface hover:bg-neutral"
                >
                  <span>Xem chi tiết lô & tồn kho</span>
                  <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
                </Link>
                <Link
                  href="/branch-ops?tab=requests"
                  className="inline-flex items-center justify-between rounded-lg border border-border px-3 py-2 font-medium text-primary hover:bg-primary-soft/40"
                >
                  <span>Lập đề xuất nhập / xử lý cận hạn</span>
                  <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
                </Link>
              </div>
            </CardContent>
          </Card>

          {/* Đề xuất & Trao đổi gần đây */}
          <Card className="xl:col-span-4">
            <CardHeader className="flex flex-row items-center justify-between pb-2.5">
              <CardTitle className="flex items-center gap-2 text-sm">
                <MessageSquare className="h-4 w-4 text-primary" aria-hidden="true" />
                <span>Đề xuất & Trao đổi gần đây</span>
              </CardTitle>
              <Link
                href="/messages"
                className="text-xs font-semibold text-primary hover:underline"
              >
                Mở Trao đổi
              </Link>
            </CardHeader>
            <CardContent className="space-y-3 text-xs">
              {effectiveUnacked > 0 ? (
                <Link
                  href="/messages?type=ANNOUNCEMENT"
                  className="flex items-center justify-between rounded-lg border border-warning-border bg-warning-bg/70 px-3 py-2 text-warning-text"
                >
                  <span className="flex items-center gap-1.5 font-semibold">
                    <Bell className="h-3.5 w-3.5" aria-hidden="true" />
                    {effectiveUnacked} thông báo chưa xác nhận đọc
                  </span>
                  <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
                </Link>
              ) : null}

              {/* Pending & Recent Decided Proposals */}
              <div className="space-y-1.5">
                <div className="flex items-center justify-between">
                  <span className="text-[11px] font-semibold uppercase tracking-wide text-text-muted">
                    Đề xuất cửa hàng ({workspace.pending_requests.length} chờ duyệt)
                  </span>
                  <Link
                    href="/branch-ops?tab=requests"
                    className="text-[11px] font-medium text-primary hover:underline"
                  >
                    Xem tất cả
                  </Link>
                </div>
                {[...workspace.pending_requests.slice(0, 2), ...workspace.recent_decided_requests.slice(0, 2)].length === 0 ? (
                  <p className="rounded-lg border border-dashed border-border px-3 py-2.5 text-[11px] text-text-secondary">
                    Chưa có đề xuất nào gửi gần đây.
                  </p>
                ) : (
                  [
                    ...workspace.pending_requests.slice(0, 2),
                    ...workspace.recent_decided_requests.slice(0, 2),
                  ].map((req) => (
                    <Link
                      key={req.request_id}
                      href={`/branch-ops?tab=requests&request_id=${encodeURIComponent(req.request_id)}`}
                      className="flex items-center justify-between gap-2 rounded-lg border border-border px-2.5 py-2 hover:bg-neutral/60"
                    >
                      <div className="min-w-0">
                        <p className="truncate font-medium text-on-surface">
                          {req.title}
                        </p>
                        {req.status === "APPROVED" &&
                        req.execution_status &&
                        req.execution_status !== "NOT_APPLICABLE" ? (
                          <p className="text-[10.5px] text-text-muted">
                            {BRANCH_REQUEST_EXECUTION_LABELS[req.execution_status]}
                          </p>
                        ) : null}
                      </div>
                      <Badge variant={getBranchRequestStatusVariant(req.status)}>
                        {BRANCH_REQUEST_STATUS_LABELS[req.status]}
                      </Badge>
                    </Link>
                  ))
                )}
              </div>

              {/* Recent Conversations */}
              <div className="space-y-1.5 border-t border-border pt-2.5">
                <span className="text-[11px] font-semibold uppercase tracking-wide text-text-muted">
                  Hội thoại gần đây
                </span>
                {recentConvs.length === 0 ? (
                  <p className="rounded-lg border border-dashed border-border px-3 py-2.5 text-[11px] text-text-secondary">
                    Chưa có cuộc trao đổi nào.
                  </p>
                ) : (
                  recentConvs.slice(0, 3).map((c) => (
                    <Link
                      key={c.conversation_id}
                      href={`/messages?conversation=${encodeURIComponent(c.conversation_id)}`}
                      className="flex items-center justify-between gap-2 rounded-lg border border-border px-2.5 py-2 hover:bg-neutral/60"
                    >
                      <div className="min-w-0">
                        <p className="truncate font-medium text-on-surface">
                          {c.title}
                        </p>
                        <p className="truncate text-[11px] text-text-muted">
                          {c.last_message_preview || c.subtitle || "Mở để trao đổi"}
                        </p>
                      </div>
                      {c.unread_count > 0 ? (
                        <Badge variant="danger">{c.unread_count}</Badge>
                      ) : null}
                    </Link>
                  ))
                )}
              </div>
            </CardContent>
          </Card>
        </div>
      </div>
    );
  }

  // -------------------------------------------------------------------------
  // 3) Owner / Coordinator Compact Store-Attention Strip (adds store-level ops visibility + 1-click chat)
  // -------------------------------------------------------------------------
  if (workspace.store_attention_board.length === 0) {
    return null;
  }

  return (
    <Card className="border-border bg-surface">
      <CardHeader className="flex flex-col gap-2 pb-2.5 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <CardTitle className="flex items-center gap-2 text-sm">
            <Building2 className="h-4 w-4 text-primary" aria-hidden="true" />
            <span>Tình hình vận hành từng cửa hàng hôm nay</span>
          </CardTitle>
          <p className="mt-0.5 text-xs text-text-secondary">
            Nhận diện nhanh cửa hàng cần hỗ trợ, chốt sổ hoặc phê duyệt và trao đổi trực tiếp với quản lý.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <Link
            href="/branch-ops"
            className="inline-flex h-8 items-center gap-1.5 rounded-lg border border-border-strong bg-surface px-3 text-xs font-semibold text-on-surface hover:bg-neutral"
          >
            <ClipboardCheck className="h-3.5 w-3.5 text-primary" aria-hidden="true" />
            <span>Vận hành chi nhánh</span>
          </Link>
          {canUseMessages ? (
            <Link
              href="/messages"
              className="inline-flex h-8 items-center gap-1.5 rounded-lg bg-primary px-3 text-xs font-semibold text-white hover:bg-primary/90"
            >
              <MessageSquare className="h-3.5 w-3.5" aria-hidden="true" />
              <span>Trao đổi nội bộ</span>
              {effectiveUnread > 0 ? (
                <span className="rounded-full bg-white/20 px-1.5 py-0.5 text-[10px] font-bold">
                  {effectiveUnread}
                </span>
              ) : null}
            </Link>
          ) : null}
        </div>
      </CardHeader>
      <CardContent>
        <div className="grid grid-cols-1 gap-3 md:grid-cols-2 xl:grid-cols-3">
          {workspace.store_attention_board.map((st) => {
            const needsHelp =
              st.flagged_closings_count > 0 ||
              st.pending_requests_count > 0 ||
              st.near_expiry_lots_count > 0 ||
              st.low_stock_count > 0;
            return (
              <div
                key={st.location_id}
                className={cn(
                  "flex flex-col justify-between gap-2.5 rounded-xl border p-3.5 text-xs",
                  needsHelp
                    ? "border-warning-border/80 bg-warning-bg/20"
                    : "border-border bg-neutral/40",
                )}
              >
                <div className="flex items-start justify-between gap-2">
                  <div className="min-w-0">
                    <p className="truncate text-sm font-semibold text-on-surface">
                      {st.location_name}
                    </p>
                    <p className="text-[11px] text-text-muted">
                      {st.manager_display_name
                        ? `Quản lý: ${st.manager_display_name}`
                        : "Chưa gán tài khoản quản lý"}
                    </p>
                  </div>
                  <Badge variant={getClosingStatusBadgeVariant(st.today_closing_status)}>
                    {CLOSING_STATUS_LABELS[st.today_closing_status]}
                  </Badge>
                </div>

                <div className="flex flex-wrap gap-1.5 text-[11px]">
                  {st.pending_requests_count > 0 ? (
                    <Badge variant="warning">
                      {st.pending_requests_count} đề xuất chờ duyệt
                    </Badge>
                  ) : null}
                  {st.flagged_closings_count > 0 ? (
                    <Badge variant="danger">
                      {st.flagged_closings_count} chốt sổ cần giải trình
                    </Badge>
                  ) : null}
                  {st.low_stock_count > 0 ? (
                    <Badge variant="neutral">
                      {st.low_stock_count} hàng sắp thiếu
                    </Badge>
                  ) : null}
                  {st.near_expiry_lots_count > 0 ? (
                    <Badge variant="warning">
                      {st.near_expiry_lots_count} lô cận/quá hạn
                    </Badge>
                  ) : null}
                  {!needsHelp ? (
                    <span className="text-text-secondary">
                      Chưa phát sinh cảnh báo tồn kho hay đề xuất tồn đọng.
                    </span>
                  ) : null}
                </div>

                <div className="flex items-center justify-between gap-2 border-t border-border/70 pt-2">
                  <Link
                    href={`/branch-ops?tab=requests`}
                    className="font-medium text-primary hover:underline"
                  >
                    Xem vận hành
                  </Link>
                  {canUseMessages && st.manager_user_id ? (
                    <Button
                      type="button"
                      size="sm"
                      variant="outline"
                      className="h-7 px-2.5 text-[11px]"
                      disabled={openingChatFor === st.manager_user_id}
                      onClick={() => void handleOpenDirectChat(st.manager_user_id)}
                    >
                      {openingChatFor === st.manager_user_id ? (
                        <Loader2 className="h-3 w-3 animate-spin" aria-hidden="true" />
                      ) : (
                        <MessageSquare className="h-3 w-3 text-primary" aria-hidden="true" />
                      )}
                      <span>Nhắn quản lý</span>
                    </Button>
                  ) : null}
                </div>
              </div>
            );
          })}
        </div>
      </CardContent>
    </Card>
  );
}
