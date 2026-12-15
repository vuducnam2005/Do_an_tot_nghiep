"use client";

import { useEffect, useState, type FormEvent } from "react";
import {
  AlertTriangle,
  ChevronLeft,
  ChevronRight,
  Download,
  FilePlus2,
  FileSpreadsheet,
  Forward,
  Loader2,
  Megaphone,
  MessageSquarePlus,
  Package,
  Search,
  Send,
  Users,
  X,
  ZoomIn,
  ZoomOut,
} from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  fetchBranchClosings,
  fetchBranchRequests,
  fetchProducts,
  fetchReportsWorkspace,
} from "@/lib/api/client";
import {
  createGroupConversation,
  createWorkFromChatMessage,
  forwardChatMessage,
  openDirectConversation,
  shareReportToConversation,
} from "@/lib/api/messaging-client";
import { formatDateVi } from "@/lib/formatters/retail";
import { formatUserFacingError } from "@/lib/plain-language";
import { cn } from "@/lib/utils";
import type { AuthUserPublic } from "@/types/auth";
import type {
  AttachmentItem,
  BusinessCardType,
  ConversationSummaryItem,
  DirectoryUserItem,
  MessageItem,
} from "@/types/messaging";

function ModalFrame({
  title,
  onClose,
  children,
  maxWidth = "max-w-lg",
}: {
  title: string;
  onClose: () => void;
  children: React.ReactNode;
  maxWidth?: string;
}) {
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        onClose();
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onClose]);

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-label={title}
      className="fixed inset-0 z-50 flex items-center justify-center bg-navy-900/60 p-4 backdrop-blur-[1px]"
      onClick={onClose}
    >
      <div
        className={cn(
          "flex max-h-[88vh] w-full flex-col overflow-hidden rounded-2xl border border-border bg-surface shadow-2xl",
          maxWidth,
        )}
        onClick={(e) => e.stopPropagation()}
      >
        <div className="flex items-center justify-between border-b border-border px-4 py-3">
          <h2 className="text-sm font-semibold text-on-surface">{title}</h2>
          <button
            type="button"
            onClick={onClose}
            aria-label="Đóng hộp thoại"
            className="inline-flex h-8 w-8 cursor-pointer items-center justify-center rounded-lg text-text-muted hover:bg-neutral hover:text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
          >
            <X className="h-4 w-4" aria-hidden="true" />
          </button>
        </div>
        <div className="overflow-y-auto p-4">{children}</div>
      </div>
    </div>
  );
}

// ---------------------------------------------------------------------------
// 1. New Conversation Modal (1:1 Direct | Store Group | Exec Group | Announcement)
// ---------------------------------------------------------------------------

export function NewConversationModal({
  user,
  directory,
  canManageGroups,
  canBroadcast,
  onClose,
  onCreated,
}: {
  user: AuthUserPublic;
  directory: DirectoryUserItem[];
  canManageGroups: boolean;
  canBroadcast: boolean;
  onClose: () => void;
  onCreated: (conv: ConversationSummaryItem) => void;
}) {
  const [mode, setMode] = useState<"DIRECT" | "STORE_GROUP" | "EXEC_GROUP" | "ANNOUNCEMENT">(
    "DIRECT",
  );
  const [search, setSearch] = useState("");
  const [title, setTitle] = useState("");
  const [description, setDescription] = useState("");
  const [selectedLocId, setSelectedLocId] = useState(
    user.assigned_locations?.[0]?.location_id ?? "",
  );
  const [selectedUserIds, setSelectedUserIds] = useState<number[]>([]);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");

  const isAllLoc = user.location_access_mode === "ALL_LOCATIONS";

  // Extract unique locations from user + directory for STORE_GROUP selector
  const storeOptions = (() => {
    const map = new Map<string, string>();
    for (const loc of user.assigned_locations ?? []) {
      map.set(loc.location_id, loc.location_name);
    }
    if (isAllLoc) {
      for (const u of directory) {
        u.location_ids.forEach((lid, idx) => {
          if (lid && !map.has(lid)) {
            map.set(lid, u.location_names[idx] || lid);
          }
        });
      }
    }
    return Array.from(map.entries()).map(([id, name]) => ({ id, name }));
  })();

  const effectiveLocId = selectedLocId || storeOptions[0]?.id || "";

  const filteredDirectory = directory.filter((u) => {
    if (mode === "STORE_GROUP" && effectiveLocId) {
      const isCoord = u.role === "admin" || (u.role === "manager" && u.location_access_mode === "ALL_LOCATIONS");
      if (!isCoord && !u.location_ids.includes(effectiveLocId)) {
        return false;
      }
    }
    if (!search.trim()) {
      return true;
    }
    const q = search.trim().toLowerCase();
    return (
      u.display_name.toLowerCase().includes(q) ||
      u.username.toLowerCase().includes(q) ||
      u.location_names.some((n) => n.toLowerCase().includes(q))
    );
  });

  const handleDirectSelect = async (targetUserId: number) => {
    setBusy(true);
    setErr("");
    try {
      const conv = await openDirectConversation(targetUserId);
      onCreated(conv);
    } catch (e) {
      setErr(formatUserFacingError(e, "Không thể mở hội thoại trực tiếp."));
    } finally {
      setBusy(false);
    }
  };

  const handleCreateGroup = async (e: FormEvent) => {
    e.preventDefault();
    if (mode === "DIRECT") {
      return;
    }
    if (title.trim().length < 2) {
      setErr("Vui lòng nhập tên hội thoại tối thiểu 2 ký tự.");
      return;
    }
    if (mode === "STORE_GROUP" && !effectiveLocId) {
      setErr("Nhóm cửa hàng cần chọn cửa hàng áp dụng.");
      return;
    }
    setBusy(true);
    setErr("");
    try {
      const conv = await createGroupConversation({
        conversation_type: mode,
        title: title.trim(),
        description: description.trim() || null,
        location_id: mode === "STORE_GROUP" ? effectiveLocId : null,
        member_user_ids: selectedUserIds,
      });
      onCreated(conv);
    } catch (error) {
      setErr(formatUserFacingError(error, "Không thể tạo hội thoại mới."));
    } finally {
      setBusy(false);
    }
  };

  const toggleMember = (uid: number) => {
    setSelectedUserIds((prev) =>
      prev.includes(uid) ? prev.filter((id) => id !== uid) : [...prev, uid],
    );
  };

  return (
    <ModalFrame title="Bắt đầu trao đổi nội bộ mới" onClose={onClose}>
      <div className="space-y-4">
        <div className="flex flex-wrap gap-1.5">
          <button
            type="button"
            onClick={() => setMode("DIRECT")}
            className={cn(
              "inline-flex cursor-pointer items-center gap-1.5 rounded-lg border px-2.5 py-1.5 text-xs font-semibold",
              mode === "DIRECT"
                ? "border-primary bg-primary text-white"
                : "border-border bg-surface text-text-secondary hover:bg-neutral",
            )}
          >
            <MessageSquarePlus className="h-3.5 w-3.5" aria-hidden="true" />
            <span>Nhắn trực tiếp</span>
          </button>
          {canManageGroups ? (
            <button
              type="button"
              onClick={() => setMode("STORE_GROUP")}
              className={cn(
                "inline-flex cursor-pointer items-center gap-1.5 rounded-lg border px-2.5 py-1.5 text-xs font-semibold",
                mode === "STORE_GROUP"
                  ? "border-primary bg-primary text-white"
                  : "border-border bg-surface text-text-secondary hover:bg-neutral",
              )}
            >
              <Users className="h-3.5 w-3.5" aria-hidden="true" />
              <span>Nhóm cửa hàng</span>
            </button>
          ) : null}
          {canManageGroups && isAllLoc ? (
            <button
              type="button"
              onClick={() => setMode("EXEC_GROUP")}
              className={cn(
                "inline-flex cursor-pointer items-center gap-1.5 rounded-lg border px-2.5 py-1.5 text-xs font-semibold",
                mode === "EXEC_GROUP"
                  ? "border-primary bg-primary text-white"
                  : "border-border bg-surface text-text-secondary hover:bg-neutral",
              )}
            >
              <Users className="h-3.5 w-3.5" aria-hidden="true" />
              <span>Nhóm điều hành</span>
            </button>
          ) : null}
          {canBroadcast ? (
            <button
              type="button"
              onClick={() => setMode("ANNOUNCEMENT")}
              className={cn(
                "inline-flex cursor-pointer items-center gap-1.5 rounded-lg border px-2.5 py-1.5 text-xs font-semibold",
                mode === "ANNOUNCEMENT"
                  ? "border-primary bg-primary text-white"
                  : "border-border bg-surface text-text-secondary hover:bg-neutral",
              )}
            >
              <Megaphone className="h-3.5 w-3.5" aria-hidden="true" />
              <span>Kênh thông báo</span>
            </button>
          ) : null}
        </div>

        {err ? (
          <div className="flex items-start gap-2 rounded-lg border border-danger-border bg-danger-bg px-3 py-2 text-xs text-danger-text">
            <AlertTriangle className="mt-0.5 h-3.5 w-3.5 shrink-0" aria-hidden="true" />
            <span>{err}</span>
          </div>
        ) : null}

        {mode === "DIRECT" ? (
          <div className="space-y-3">
            <div className="relative">
              <Search className="pointer-events-none absolute top-2.5 left-3 h-4 w-4 text-text-muted" aria-hidden="true" />
              <input
                type="text"
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                placeholder="Tìm theo tên, tài khoản hoặc cửa hàng..."
                className="h-9 w-full rounded-lg border border-border-strong bg-surface pr-3 pl-9 text-xs text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
              />
            </div>
            <div className="max-h-72 space-y-1.5 overflow-y-auto">
              {filteredDirectory.length === 0 ? (
                <p className="rounded-lg border border-dashed border-border p-4 text-center text-xs text-text-secondary">
                  Không tìm thấy thành viên phù hợp trong phạm vi được phép trao đổi.
                </p>
              ) : (
                filteredDirectory.map((u) => (
                  <button
                    key={u.user_id}
                    type="button"
                    disabled={busy}
                    onClick={() => void handleDirectSelect(u.user_id)}
                    className="flex w-full cursor-pointer items-center justify-between gap-2 rounded-xl border border-border bg-surface px-3 py-2.5 text-left text-xs transition-colors hover:border-primary/40 hover:bg-neutral/60 disabled:opacity-60"
                  >
                    <div className="min-w-0">
                      <div className="flex items-center gap-1.5">
                        <span
                          className={cn(
                            "h-2 w-2 rounded-full",
                            u.is_online ? "bg-[#10B981]" : "bg-[#94A3B8]",
                          )}
                          title={u.is_online ? "Đang trực tuyến" : "Ngoại tuyến"}
                        />
                        <span className="truncate font-semibold text-on-surface">
                          {u.display_name}
                        </span>
                        <span className="font-mono text-[11px] text-text-muted">
                          @{u.username}
                        </span>
                      </div>
                      <p className="mt-0.5 truncate text-[11px] text-text-secondary">
                        {u.role_label_vi}
                        {u.location_names.length > 0
                          ? ` · ${u.location_names.join(", ")}`
                          : ""}
                      </p>
                    </div>
                    <Badge variant="neutral">Nhắn tin</Badge>
                  </button>
                ))
              )}
            </div>
          </div>
        ) : (
          <form onSubmit={(e) => void handleCreateGroup(e)} className="space-y-3">
            <div className="space-y-1">
              <label htmlFor="new-conv-title" className="block text-xs font-semibold text-on-surface">
                Tên hội thoại / kênh
              </label>
              <input
                id="new-conv-title"
                type="text"
                required
                maxLength={160}
                value={title}
                onChange={(e) => setTitle(e.target.value)}
                placeholder={
                  mode === "ANNOUNCEMENT"
                    ? "Ví dụ: Thông báo điều hành tháng 12"
                    : mode === "STORE_GROUP"
                      ? "Ví dụ: Nhóm vận hành Cửa hàng An Bình"
                      : "Ví dụ: Nhóm điều hành toàn chuỗi"
                }
                className="h-9 w-full rounded-lg border border-border-strong bg-surface px-3 text-xs text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
              />
            </div>

            {mode === "STORE_GROUP" ? (
              <div className="space-y-1">
                <label htmlFor="new-conv-loc" className="block text-xs font-semibold text-on-surface">
                  Cửa hàng áp dụng
                </label>
                <select
                  id="new-conv-loc"
                  value={effectiveLocId}
                  onChange={(e) => {
                    setSelectedLocId(e.target.value);
                    setSelectedUserIds([]);
                  }}
                  className="h-9 w-full rounded-lg border border-border-strong bg-surface px-3 text-xs text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                >
                  {storeOptions.map((st) => (
                    <option key={st.id} value={st.id}>
                      {st.name}
                    </option>
                  ))}
                </select>
              </div>
            ) : null}

            <div className="space-y-1">
              <label htmlFor="new-conv-desc" className="block text-xs font-semibold text-on-surface">
                Mô tả ngắn (tùy chọn)
              </label>
              <input
                id="new-conv-desc"
                type="text"
                maxLength={500}
                value={description}
                onChange={(e) => setDescription(e.target.value)}
                placeholder="Mục đích nhóm hoặc lưu ý trao đổi..."
                className="h-9 w-full rounded-lg border border-border-strong bg-surface px-3 text-xs text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
              />
            </div>

            <div className="space-y-1.5">
              <div className="flex items-center justify-between">
                <span className="text-xs font-semibold text-on-surface">
                  Chọn thành viên tham gia ({selectedUserIds.length} đã chọn)
                </span>
                {mode === "ANNOUNCEMENT" ? (
                  <span className="text-[11px] text-text-muted">
                    Người nhận sẽ xem &amp; xác nhận đã đọc
                  </span>
                ) : null}
              </div>
              <div className="max-h-48 space-y-1 overflow-y-auto rounded-xl border border-border p-2">
                {filteredDirectory.map((u) => {
                  const checked = selectedUserIds.includes(u.user_id);
                  return (
                    <label
                      key={u.user_id}
                      className="flex cursor-pointer items-center justify-between gap-2 rounded-lg px-2 py-1.5 text-xs hover:bg-neutral/70"
                    >
                      <span className="flex min-w-0 items-center gap-2">
                        <input
                          type="checkbox"
                          checked={checked}
                          onChange={() => toggleMember(u.user_id)}
                          className="h-4 w-4 rounded border-border-strong text-primary"
                        />
                        <span className="truncate font-medium text-on-surface">
                          {u.display_name}
                        </span>
                      </span>
                      <span className="shrink-0 text-[11px] text-text-muted">
                        {u.location_names[0] || u.role_label_vi}
                      </span>
                    </label>
                  );
                })}
              </div>
            </div>

            <div className="flex justify-end gap-2 pt-1">
              <Button type="button" variant="outline" size="sm" onClick={onClose}>
                Hủy
              </Button>
              <Button type="submit" variant="primary" size="sm" disabled={busy}>
                {busy ? <Loader2 className="h-3.5 w-3.5 animate-spin" aria-hidden="true" /> : null}
                <span>Tạo hội thoại</span>
              </Button>
            </div>
          </form>
        )}
      </div>
    </ModalFrame>
  );
}

// ---------------------------------------------------------------------------
// 2. Share Business Card / Report Modal
// ---------------------------------------------------------------------------

export function ShareBusinessCardModal({
  conversationId,
  user,
  onClose,
  onSelectCard,
  onSharedMessage,
}: {
  conversationId: string;
  user: AuthUserPublic;
  onClose: () => void;
  onSelectCard: (ref: {
    card_type: BusinessCardType;
    entity_id: string;
    label: string;
  }) => void;
  onSharedMessage: (msg: MessageItem) => void;
}) {
  const [tab, setTab] = useState<"PRODUCT" | "BRANCH_REQUEST" | "DAILY_CLOSING" | "REPORT_EXPORT">(
    "PRODUCT",
  );
  const [loading, setLoading] = useState(true);
  const [items, setItems] = useState<
    { id: string; title: string; subtitle: string; badge?: string }[]
  >([]);
  const [sharingId, setSharingId] = useState<string | null>(null);
  const [err, setErr] = useState("");

  const handleTabChange = (
    nextTab: "PRODUCT" | "BRANCH_REQUEST" | "DAILY_CLOSING" | "REPORT_EXPORT",
  ) => {
    setTab(nextTab);
    setLoading(true);
    setErr("");
    setItems([]);
  };

  useEffect(() => {
    let active = true;

    const run = async () => {
      try {
        if (tab === "PRODUCT") {
          const res = await fetchProducts({ pageSize: 30 });
          if (active) {
            setItems(
              res.items.map((p) => ({
                id: p.external_product_id,
                title: p.product_name,
                subtitle: `Mã: ${p.external_product_id} · ${p.category}`,
              })),
            );
          }
        } else if (tab === "BRANCH_REQUEST") {
          const res = await fetchBranchRequests({ limit: 20 });
          if (active) {
            setItems(
              res.items.map((r) => ({
                id: r.request_id,
                title: r.title,
                subtitle: `${r.location_name} · ${r.reason_vi.slice(0, 80)}`,
                badge: r.status,
              })),
            );
          }
        } else if (tab === "DAILY_CLOSING") {
          const res = await fetchBranchClosings({ limit: 20 });
          if (active) {
            setItems(
              res.items.map((c) => ({
                id: c.closing_id,
                title: `Chốt sổ ${c.location_name} — ${formatDateVi(c.closing_date)}`,
                subtitle: `${c.system_orders_count} đơn · Trạng thái ${c.status}`,
                badge: c.status,
              })),
            );
          }
        } else if (tab === "REPORT_EXPORT") {
          const ws = await fetchReportsWorkspace();
          if (active) {
            setItems(
              (ws.export_runs ?? [])
                .filter((ex) => ex.status === "SUCCEEDED")
                .slice(0, 15)
                .map((ex) => ({
                  id: ex.export_id,
                  title: ex.report_title || ex.artifact_filename || ex.report_type,
                  subtitle: `${ex.export_format.toUpperCase()} · ${ex.row_count ?? 0} dòng`,
                  badge: ex.export_format.toUpperCase(),
                })),
            );
          }
        }
      } catch (e) {
        if (active) {
          setErr(formatUserFacingError(e, "Không thể tải danh sách đối tượng."));
        }
      } finally {
        if (active) {
          setLoading(false);
        }
      }
    };
    void run();
    return () => {
      active = false;
    };
  }, [tab]);

  const canReq =
    user.permissions.includes("branch_requests:create") ||
    user.permissions.includes("branch_requests:approve");
  const canCls = user.permissions.includes("branch_closing:view");
  const canRep = user.permissions.includes("analytics:view");

  const handlePick = async (item: { id: string; title: string }) => {
    if (tab === "REPORT_EXPORT") {
      setSharingId(item.id);
      setErr("");
      try {
        const msg = await shareReportToConversation(conversationId, item.id);
        onSharedMessage(msg);
      } catch (e) {
        setErr(formatUserFacingError(e, "Không thể gửi tệp báo cáo vào hội thoại."));
      } finally {
        setSharingId(null);
      }
      return;
    }
    onSelectCard({
      card_type: tab,
      entity_id: item.id,
      label: item.title,
    });
  };

  return (
    <ModalFrame title="Chia sẻ thẻ nghiệp vụ hoặc báo cáo" onClose={onClose}>
      <div className="space-y-3">
        <p className="text-[11px] text-text-secondary">
          Mỗi người nhận sẽ thấy thông tin theo đúng quyền truy cập hiện tại của họ; dữ liệu giá vốn hoặc chi nhánh ngoài quyền sẽ tự động được bảo vệ.
        </p>
        <div className="flex flex-wrap gap-1.5">
          <button
            type="button"
            onClick={() => handleTabChange("PRODUCT")}
            className={cn(
              "inline-flex cursor-pointer items-center gap-1 rounded-lg border px-2.5 py-1.5 text-xs font-semibold",
              tab === "PRODUCT"
                ? "border-primary bg-primary text-white"
                : "border-border bg-surface text-text-secondary hover:bg-neutral",
            )}
          >
            <Package className="h-3.5 w-3.5" aria-hidden="true" />
            <span>Sản phẩm</span>
          </button>
          {canReq ? (
            <button
              type="button"
              onClick={() => handleTabChange("BRANCH_REQUEST")}
              className={cn(
                "inline-flex cursor-pointer items-center gap-1 rounded-lg border px-2.5 py-1.5 text-xs font-semibold",
                tab === "BRANCH_REQUEST"
                  ? "border-primary bg-primary text-white"
                  : "border-border bg-surface text-text-secondary hover:bg-neutral",
              )}
            >
              <FilePlus2 className="h-3.5 w-3.5" aria-hidden="true" />
              <span>Đề xuất</span>
            </button>
          ) : null}
          {canCls ? (
            <button
              type="button"
              onClick={() => handleTabChange("DAILY_CLOSING")}
              className={cn(
                "inline-flex cursor-pointer items-center gap-1 rounded-lg border px-2.5 py-1.5 text-xs font-semibold",
                tab === "DAILY_CLOSING"
                  ? "border-primary bg-primary text-white"
                  : "border-border bg-surface text-text-secondary hover:bg-neutral",
              )}
            >
              <span>Chốt sổ</span>
            </button>
          ) : null}
          {canRep ? (
            <button
              type="button"
              onClick={() => handleTabChange("REPORT_EXPORT")}
              className={cn(
                "inline-flex cursor-pointer items-center gap-1 rounded-lg border px-2.5 py-1.5 text-xs font-semibold",
                tab === "REPORT_EXPORT"
                  ? "border-primary bg-primary text-white"
                  : "border-border bg-surface text-text-secondary hover:bg-neutral",
              )}
            >
              <FileSpreadsheet className="h-3.5 w-3.5" aria-hidden="true" />
              <span>Báo cáo Excel/CSV</span>
            </button>
          ) : null}
        </div>

        {err ? (
          <div className="rounded-lg border border-danger-border bg-danger-bg px-3 py-2 text-xs text-danger-text">
            {err}
          </div>
        ) : null}

        {loading ? (
          <div className="flex items-center justify-center py-8 text-xs text-text-muted">
            <Loader2 className="mr-2 h-4 w-4 animate-spin" aria-hidden="true" />
            <span>Đang tải danh sách...</span>
          </div>
        ) : items.length === 0 ? (
          <p className="rounded-lg border border-dashed border-border p-5 text-center text-xs text-text-secondary">
            Chưa có mục nào khả dụng trong phân nhóm này.
          </p>
        ) : (
          <div className="max-h-72 space-y-1.5 overflow-y-auto">
            {items.map((it) => (
              <button
                key={it.id}
                type="button"
                disabled={sharingId === it.id}
                onClick={() => void handlePick(it)}
                className="flex w-full cursor-pointer items-center justify-between gap-2 rounded-xl border border-border bg-surface px-3 py-2.5 text-left text-xs hover:border-primary/40 hover:bg-neutral/60 disabled:opacity-60"
              >
                <div className="min-w-0">
                  <p className="truncate font-semibold text-on-surface">{it.title}</p>
                  <p className="truncate text-[11px] text-text-muted">{it.subtitle}</p>
                </div>
                {sharingId === it.id ? (
                  <Loader2 className="h-3.5 w-3.5 animate-spin text-primary" aria-hidden="true" />
                ) : (
                  <Badge variant="neutral">
                    {tab === "REPORT_EXPORT" ? "Gửi ngay" : "Đính thẻ"}
                  </Badge>
                )}
              </button>
            ))}
          </div>
        )}
      </div>
    </ModalFrame>
  );
}

// ---------------------------------------------------------------------------
// 3. Forward Message Modal
// ---------------------------------------------------------------------------

export function ForwardMessageModal({
  message,
  conversations,
  onClose,
  onForwarded,
}: {
  message: MessageItem;
  conversations: ConversationSummaryItem[];
  onClose: () => void;
  onForwarded: (targetConvId: string) => void;
}) {
  const [note, setNote] = useState("");
  const [busyId, setBusyId] = useState<string | null>(null);
  const [err, setErr] = useState("");

  const targets = conversations.filter(
    (c) => c.can_send && c.conversation_id !== message.conversation_id,
  );

  const handleForward = async (targetConvId: string) => {
    setBusyId(targetConvId);
    setErr("");
    try {
      await forwardChatMessage(message.message_id, targetConvId, note.trim() || null);
      onForwarded(targetConvId);
    } catch (e) {
      setErr(formatUserFacingError(e, "Không thể chuyển tiếp tin nhắn."));
    } finally {
      setBusyId(null);
    }
  };

  return (
    <ModalFrame title="Chuyển tiếp tin nhắn" onClose={onClose}>
      <div className="space-y-3 text-xs">
        <div className="rounded-lg bg-neutral/70 p-2.5 text-text-secondary">
          <p className="font-semibold text-on-surface">
            Nội dung chuyển tiếp từ {message.sender_display_name}:
          </p>
          <p className="mt-0.5 line-clamp-3">
            {message.body_text ||
              (message.attachments.length > 0
                ? `[${message.attachments.length} tệp/ảnh đính kèm]`
                : "[Thẻ nghiệp vụ]")}
          </p>
        </div>

        <input
          type="text"
          value={note}
          onChange={(e) => setNote(e.target.value)}
          maxLength={500}
          placeholder="Thêm lời nhắn kèm theo (tùy chọn)..."
          className="h-9 w-full rounded-lg border border-border-strong bg-surface px-3 text-xs text-on-surface"
        />

        {err ? (
          <div className="rounded-lg border border-danger-border bg-danger-bg px-3 py-2 text-danger-text">
            {err}
          </div>
        ) : null}

        <div className="max-h-64 space-y-1.5 overflow-y-auto">
          {targets.length === 0 ? (
            <p className="rounded-lg border border-dashed border-border p-4 text-center text-text-secondary">
              Chưa có hội thoại đích nào khả dụng.
            </p>
          ) : (
            targets.map((c) => (
              <button
                key={c.conversation_id}
                type="button"
                disabled={busyId !== null}
                onClick={() => void handleForward(c.conversation_id)}
                className="flex w-full cursor-pointer items-center justify-between gap-2 rounded-xl border border-border px-3 py-2.5 text-left hover:border-primary/40 hover:bg-neutral/60"
              >
                <div className="min-w-0">
                  <p className="truncate font-semibold text-on-surface">{c.title}</p>
                  <p className="truncate text-[11px] text-text-muted">{c.subtitle}</p>
                </div>
                {busyId === c.conversation_id ? (
                  <Loader2 className="h-3.5 w-3.5 animate-spin text-primary" aria-hidden="true" />
                ) : (
                  <span className="inline-flex items-center gap-1 font-semibold text-primary">
                    <Forward className="h-3.5 w-3.5" aria-hidden="true" />
                    Gửi
                  </span>
                )}
              </button>
            ))
          )}
        </div>
      </div>
    </ModalFrame>
  );
}

// ---------------------------------------------------------------------------
// 4. Create Work / Proposal From Message Modal
// ---------------------------------------------------------------------------

export function CreateWorkFromMessageModal({
  message,
  conversation,
  user,
  onClose,
  onCreated,
}: {
  message: MessageItem;
  conversation: ConversationSummaryItem;
  user: AuthUserPublic;
  onClose: () => void;
  onCreated: (systemMsg: MessageItem) => void;
}) {
  const canTask =
    user.permissions.includes("alerts:triage") ||
    user.permissions.includes("alerts:manage");
  const canReq = user.permissions.includes("branch_requests:create");

  const [actionType, setActionType] = useState<"CREATE_TASK" | "CREATE_BRANCH_REQUEST">(
    canTask ? "CREATE_TASK" : "CREATE_BRANCH_REQUEST",
  );
  const [title, setTitle] = useState(
    (message.body_text || "Xử lý công việc từ trao đổi nội bộ").slice(0, 120),
  );
  const [desc, setDesc] = useState(message.body_text || "");
  const [priority, setPriority] = useState<"LOW" | "MEDIUM" | "HIGH" | "URGENT">("HIGH");
  const [dueDate, setDueDate] = useState("");
  const [assigneeId, setAssigneeId] = useState<string>("");
  const [reqType, setReqType] = useState<
    "REPLENISHMENT_REQUEST" | "STOCK_TRANSFER_REQUEST" | "EXPIRY_DAMAGE_HANDLING"
  >("REPLENISHMENT_REQUEST");
  const [locationId, setLocationId] = useState(
    conversation.location_id || user.assigned_locations?.[0]?.location_id || "",
  );
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setErr("");
    try {
      const res = await createWorkFromChatMessage(message.message_id, {
        action_type: actionType,
        title: title.trim(),
        description_vi: desc.trim() || null,
        location_id: locationId || null,
        priority,
        due_date: dueDate || null,
        assignee_user_id: assigneeId ? Number(assigneeId) : null,
        request_type: reqType,
      });
      onCreated(res.system_message);
    } catch (error) {
      setErr(formatUserFacingError(error, "Không thể tạo việc từ tin nhắn này."));
    } finally {
      setBusy(false);
    }
  };

  return (
    <ModalFrame title="Tạo việc vận hành hoặc đề xuất từ tin nhắn" onClose={onClose}>
      <form onSubmit={(e) => void handleSubmit(e)} className="space-y-3 text-xs">
        <div className="flex flex-wrap gap-1.5">
          {canTask ? (
            <button
              type="button"
              onClick={() => setActionType("CREATE_TASK")}
              className={cn(
                "cursor-pointer rounded-lg border px-3 py-1.5 font-semibold",
                actionType === "CREATE_TASK"
                  ? "border-primary bg-primary text-white"
                  : "border-border bg-surface text-text-secondary hover:bg-neutral",
              )}
            >
              Giao việc vận hành
            </button>
          ) : null}
          {canReq ? (
            <button
              type="button"
              onClick={() => setActionType("CREATE_BRANCH_REQUEST")}
              className={cn(
                "cursor-pointer rounded-lg border px-3 py-1.5 font-semibold",
                actionType === "CREATE_BRANCH_REQUEST"
                  ? "border-primary bg-primary text-white"
                  : "border-border bg-surface text-text-secondary hover:bg-neutral",
              )}
            >
              Lập đề xuất gửi duyệt
            </button>
          ) : null}
        </div>

        {err ? (
          <div className="rounded-lg border border-danger-border bg-danger-bg px-3 py-2 text-danger-text">
            {err}
          </div>
        ) : null}

        <div className="space-y-1">
          <label htmlFor="cw-title" className="block font-semibold text-on-surface">
            Tiêu đề
          </label>
          <input
            id="cw-title"
            type="text"
            required
            maxLength={180}
            value={title}
            onChange={(e) => setTitle(e.target.value)}
            className="h-9 w-full rounded-lg border border-border-strong bg-surface px-3 text-on-surface"
          />
        </div>

        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
          <div className="space-y-1">
            <label htmlFor="cw-prio" className="block font-semibold text-on-surface">
              Mức ưu tiên
            </label>
            <select
              id="cw-prio"
              value={priority}
              onChange={(e) =>
                setPriority(e.target.value as "LOW" | "MEDIUM" | "HIGH" | "URGENT")
              }
              className="h-9 w-full rounded-lg border border-border-strong bg-surface px-2.5 text-on-surface"
            >
              <option value="LOW">Thấp</option>
              <option value="MEDIUM">Trung bình</option>
              <option value="HIGH">Cao</option>
              <option value="URGENT">Khẩn cấp</option>
            </select>
          </div>

          {actionType === "CREATE_TASK" ? (
            <div className="space-y-1">
              <label htmlFor="cw-due" className="block font-semibold text-on-surface">
                Hạn xử lý (tùy chọn)
              </label>
              <input
                id="cw-due"
                type="date"
                value={dueDate}
                onChange={(e) => setDueDate(e.target.value)}
                className="h-9 w-full rounded-lg border border-border-strong bg-surface px-2.5 text-on-surface"
              />
            </div>
          ) : (
            <div className="space-y-1">
              <label htmlFor="cw-rtype" className="block font-semibold text-on-surface">
                Loại đề xuất
              </label>
              <select
                id="cw-rtype"
                value={reqType}
                onChange={(e) =>
                  setReqType(
                    e.target.value as
                      | "REPLENISHMENT_REQUEST"
                      | "STOCK_TRANSFER_REQUEST"
                      | "EXPIRY_DAMAGE_HANDLING",
                  )
                }
                className="h-9 w-full rounded-lg border border-border-strong bg-surface px-2.5 text-on-surface"
              >
                <option value="REPLENISHMENT_REQUEST">Nhập thêm hàng</option>
                <option value="STOCK_TRANSFER_REQUEST">Điều chuyển kho</option>
                <option value="EXPIRY_DAMAGE_HANDLING">Xử lý hàng cận hạn / hư hỏng</option>
              </select>
            </div>
          )}
        </div>

        {actionType === "CREATE_TASK" ? (
          <div className="space-y-1">
            <label htmlFor="cw-assignee" className="block font-semibold text-on-surface">
              Người phụ trách
            </label>
            <select
              id="cw-assignee"
              value={assigneeId}
              onChange={(e) => setAssigneeId(e.target.value)}
              className="h-9 w-full rounded-lg border border-border-strong bg-surface px-2.5 text-on-surface"
            >
              <option value="">Chưa gán người phụ trách cụ thể</option>
              {conversation.participants.map((p) => (
                <option key={p.user_id} value={String(p.user_id)}>
                  {p.display_name} (@{p.username})
                </option>
              ))}
            </select>
          </div>
        ) : user.assigned_locations && user.assigned_locations.length > 0 ? (
          <div className="space-y-1">
            <label htmlFor="cw-loc" className="block font-semibold text-on-surface">
              Cửa hàng áp dụng
            </label>
            <select
              id="cw-loc"
              value={locationId}
              onChange={(e) => setLocationId(e.target.value)}
              className="h-9 w-full rounded-lg border border-border-strong bg-surface px-2.5 text-on-surface"
            >
              {user.assigned_locations.map((loc) => (
                <option key={loc.location_id} value={loc.location_id}>
                  {loc.location_name}
                </option>
              ))}
            </select>
          </div>
        ) : null}

        <div className="space-y-1">
          <label htmlFor="cw-desc" className="block font-semibold text-on-surface">
            Chi tiết &amp; căn cứ
          </label>
          <textarea
            id="cw-desc"
            rows={3}
            value={desc}
            onChange={(e) => setDesc(e.target.value)}
            className="w-full rounded-lg border border-border-strong bg-surface p-2.5 text-on-surface"
          />
        </div>

        <div className="flex justify-end gap-2">
          <Button type="button" variant="outline" size="sm" onClick={onClose}>
            Hủy
          </Button>
          <Button type="submit" variant="primary" size="sm" disabled={busy}>
            {busy ? <Loader2 className="h-3.5 w-3.5 animate-spin" aria-hidden="true" /> : <Send className="h-3.5 w-3.5" aria-hidden="true" />}
            <span>Xác nhận tạo</span>
          </Button>
        </div>
      </form>
    </ModalFrame>
  );
}

// ---------------------------------------------------------------------------
// 5. Image Lightbox Modal (Zoom + Next/Prev + Download)
// ---------------------------------------------------------------------------

export function ImageLightboxModal({
  images,
  initialIndex,
  onClose,
}: {
  images: AttachmentItem[];
  initialIndex: number;
  onClose: () => void;
}) {
  const [index, setIndex] = useState(initialIndex);
  const [zoom, setZoom] = useState(1);

  const current = images[index];

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        onClose();
      } else if (e.key === "ArrowLeft") {
        setIndex((prev) => (prev > 0 ? prev - 1 : images.length - 1));
        setZoom(1);
      } else if (e.key === "ArrowRight") {
        setIndex((prev) => (prev < images.length - 1 ? prev + 1 : 0));
        setZoom(1);
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [images.length, onClose]);

  if (!current) {
    return null;
  }

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-label="Xem ảnh lớn"
      className="fixed inset-0 z-50 flex flex-col bg-black/90 text-white"
      onClick={onClose}
    >
      <div
        className="flex items-center justify-between border-b border-white/15 px-4 py-3 text-xs"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="min-w-0">
          <p className="truncate font-semibold">{current.original_filename}</p>
          <p className="text-[11px] text-white/70">
            Ảnh {index + 1} / {images.length}
            {current.image_width && current.image_height
              ? ` · ${current.image_width}×${current.image_height}`
              : ""}
          </p>
        </div>
        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={() => setZoom((z) => Math.max(0.5, Number((z - 0.25).toFixed(2))))}
            aria-label="Thu nhỏ"
            className="inline-flex h-8 w-8 cursor-pointer items-center justify-center rounded-lg bg-white/10 hover:bg-white/20"
          >
            <ZoomOut className="h-4 w-4" aria-hidden="true" />
          </button>
          <span className="w-11 text-center tabular-nums">
            {Math.round(zoom * 100)}%
          </span>
          <button
            type="button"
            onClick={() => setZoom((z) => Math.min(3, Number((z + 0.25).toFixed(2))))}
            aria-label="Phóng to"
            className="inline-flex h-8 w-8 cursor-pointer items-center justify-center rounded-lg bg-white/10 hover:bg-white/20"
          >
            <ZoomIn className="h-4 w-4" aria-hidden="true" />
          </button>
          <a
            href={current.download_url}
            download={current.original_filename}
            className="inline-flex h-8 items-center gap-1.5 rounded-lg bg-white/15 px-3 font-semibold hover:bg-white/25"
          >
            <Download className="h-3.5 w-3.5" aria-hidden="true" />
            <span>Tải xuống</span>
          </a>
          <button
            type="button"
            onClick={onClose}
            aria-label="Đóng xem ảnh"
            className="inline-flex h-8 w-8 cursor-pointer items-center justify-center rounded-lg bg-white/10 hover:bg-white/20"
          >
            <X className="h-4 w-4" aria-hidden="true" />
          </button>
        </div>
      </div>

      <div
        className="relative flex flex-1 items-center justify-center overflow-auto p-6"
        onClick={(e) => e.stopPropagation()}
      >
        {images.length > 1 ? (
          <button
            type="button"
            onClick={() => {
              setIndex((prev) => (prev > 0 ? prev - 1 : images.length - 1));
              setZoom(1);
            }}
            aria-label="Ảnh trước"
            className="fixed left-4 inline-flex h-10 w-10 cursor-pointer items-center justify-center rounded-full bg-white/15 hover:bg-white/30"
          >
            <ChevronLeft className="h-5 w-5" aria-hidden="true" />
          </button>
        ) : null}

        {/* eslint-disable-next-line @next/next/no-img-element */}
        <img
          src={current.download_url}
          alt={current.original_filename}
          style={{ transform: `scale(${zoom})` }}
          className="max-h-[78vh] max-w-[88vw] rounded-lg object-contain transition-transform duration-150"
        />

        {images.length > 1 ? (
          <button
            type="button"
            onClick={() => {
              setIndex((prev) => (prev < images.length - 1 ? prev + 1 : 0));
              setZoom(1);
            }}
            aria-label="Ảnh tiếp theo"
            className="fixed right-4 inline-flex h-10 w-10 cursor-pointer items-center justify-center rounded-full bg-white/15 hover:bg-white/30"
          >
            <ChevronRight className="h-5 w-5" aria-hidden="true" />
          </button>
        ) : null}
      </div>
    </div>
  );
}
