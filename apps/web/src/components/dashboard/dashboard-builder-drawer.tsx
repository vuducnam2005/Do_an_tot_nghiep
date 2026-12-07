"use client";

import { useRef, useState } from "react";
import { useDialogA11y } from "@/lib/a11y/use-dialog-a11y";
import {
  ArrowDown,
  ArrowUp,
  BookmarkPlus,
  Camera,
  Check,
  Eye,
  EyeOff,
  GripVertical,
  History,
  LayoutGrid,
  RotateCcw,
  Save,
  Share2,
  Trash2,
  X,
} from "lucide-react";
import {
  SHARE_MODE_LABELS_VI,
  WIDGET_SIZE_LABELS_VI,
  WIDGET_TITLES_FALLBACK_VI,
} from "@/components/dashboard/dashboard-helpers";
import { USER_ROLE_OPTIONS } from "@/components/settings/user-role-helpers";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import type { UserRole } from "@/types/auth";
import type {
  DashboardLayoutItem,
  DashboardLayoutVersionItem,
  DashboardRolePresetItem,
  DashboardShareMode,
  DashboardShareRecipientOption,
  DashboardSnapshotSummaryItem,
  DashboardWidgetCatalogItem,
  DashboardWidgetId,
  DashboardWidgetPlacement,
  DashboardWidgetSize,
} from "@/types/dashboard-builder";
import { formatDateTimeVi, formatNumberVi } from "@/lib/formatters/retail";
import { cn } from "@/lib/utils";

export type BuilderDrawerTab = "widgets" | "layouts" | "snapshots";

export interface DashboardBuilderDrawerProps {
  open: boolean;
  activeTab: BuilderDrawerTab;
  onTabChange: (tab: BuilderDrawerTab) => void;
  onClose: () => void;
  canShare: boolean;
  activeLayoutCode: string;
  widgets: readonly DashboardWidgetPlacement[];
  widgetCatalog: readonly DashboardWidgetCatalogItem[];
  rolePresets: readonly DashboardRolePresetItem[];
  savedLayouts: readonly DashboardLayoutItem[];
  snapshots: readonly DashboardSnapshotSummaryItem[];
  shareableUsers: readonly DashboardShareRecipientOption[];
  isBusy: boolean;
  feedback: { kind: "success" | "error"; text: string } | null;
  onMoveWidget: (widgetId: DashboardWidgetId, direction: "up" | "down") => void;
  onReorderWidget: (
    draggedId: DashboardWidgetId,
    targetId: DashboardWidgetId,
  ) => void;
  onToggleWidgetVisible: (widgetId: DashboardWidgetId, visible: boolean) => void;
  onChangeWidgetSize: (
    widgetId: DashboardWidgetId,
    size: DashboardWidgetSize,
  ) => void;
  onSelectLayoutCode: (code: string) => Promise<void>;
  onResetDefault: () => Promise<void>;
  onSaveNewLayout: (input: {
    layoutName: string;
    description: string;
    shareMode: DashboardShareMode;
    sharedRoles: UserRole[];
    sharedUserIds: number[];
    changeNote: string;
  }) => Promise<void>;
  onUpdateLayout: (
    layoutId: string,
    input: {
      layoutName: string;
      description: string;
      shareMode: DashboardShareMode;
      sharedRoles: UserRole[];
      sharedUserIds: number[];
      changeNote: string;
      overrideWidgets?: DashboardWidgetPlacement[];
    },
  ) => Promise<void>;
  onDeleteLayout: (layoutId: string) => Promise<void>;
  onCreateSnapshot: (input: {
    snapshotTitle: string;
    note: string;
    shareMode: DashboardShareMode;
    sharedRoles: UserRole[];
    sharedUserIds: number[];
  }) => Promise<void>;
  onOpenSnapshot: (snapshotId: string) => Promise<void>;
  onDeleteSnapshot: (snapshotId: string) => Promise<void>;
}

export function DashboardBuilderDrawer({
  open,
  activeTab,
  onTabChange,
  onClose,
  canShare,
  activeLayoutCode,
  widgets,
  widgetCatalog,
  rolePresets,
  savedLayouts,
  snapshots,
  shareableUsers,
  isBusy,
  feedback,
  onMoveWidget,
  onReorderWidget,
  onToggleWidgetVisible,
  onChangeWidgetSize,
  onSelectLayoutCode,
  onResetDefault,
  onSaveNewLayout,
  onUpdateLayout,
  onDeleteLayout,
  onCreateSnapshot,
  onOpenSnapshot,
  onDeleteSnapshot,
}: DashboardBuilderDrawerProps) {
  const tab = activeTab;
  const setTab = onTabChange;
  const [draggedId, setDraggedId] = useState<DashboardWidgetId | null>(null);
  const [dragOverId, setDragOverId] = useState<DashboardWidgetId | null>(null);

  // Layout form state
  const [editingLayout, setEditingLayout] = useState<DashboardLayoutItem | null>(
    null,
  );
  const [layoutName, setLayoutName] = useState("");
  const [layoutDesc, setLayoutDesc] = useState("");
  const [changeNote, setChangeNote] = useState("");
  const [shareMode, setShareMode] = useState<DashboardShareMode>("PRIVATE");
  const [sharedRoles, setSharedRoles] = useState<UserRole[]>([]);
  const [sharedUserIds, setSharedUserIds] = useState<number[]>([]);
  const [expandedLayoutId, setExpandedLayoutId] = useState<string>("");

  // Snapshot form state
  const [snapTitle, setSnapTitle] = useState("");
  const [snapNote, setSnapNote] = useState("");
  const [snapShareMode, setSnapShareMode] =
    useState<DashboardShareMode>("PRIVATE");
  const [snapSharedRoles, setSnapSharedRoles] = useState<UserRole[]>([]);
  const [snapSharedUsers, setSnapSharedUsers] = useState<number[]>([]);

  const drawerRef = useRef<HTMLDivElement | null>(null);
  useDialogA11y(open, onClose, drawerRef);

  if (!open) {
    return null;
  }

  const catalogMap = new Map(widgetCatalog.map((c) => [c.widget_id, c]));
  const visibleCount = widgets.filter((w) => w.visible).length;

  const toggleRoleInList = (
    list: UserRole[],
    role: UserRole,
    setter: (next: UserRole[]) => void,
  ) => {
    setter(
      list.includes(role) ? list.filter((r) => r !== role) : [...list, role],
    );
  };

  const toggleUserInList = (
    list: number[],
    uid: number,
    setter: (next: number[]) => void,
  ) => {
    setter(list.includes(uid) ? list.filter((u) => u !== uid) : [...list, uid]);
  };

  const handleStartEditLayout = (item: DashboardLayoutItem) => {
    setEditingLayout(item);
    setLayoutName(item.layout_name);
    setLayoutDesc(item.description ?? "");
    setChangeNote("");
    setShareMode(item.share_mode);
    setSharedRoles([...item.shared_roles]);
    setSharedUserIds([...item.shared_user_ids]);
    setTab("widgets");
  };

  const handleCancelEdit = () => {
    setEditingLayout(null);
    setLayoutName("");
    setLayoutDesc("");
    setChangeNote("");
    setShareMode("PRIVATE");
    setSharedRoles([]);
    setSharedUserIds([]);
  };

  const handleSubmitLayout = async (e: React.FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    if (!layoutName.trim()) {
      return;
    }
    if (editingLayout) {
      await onUpdateLayout(editingLayout.layout_id, {
        layoutName: layoutName.trim(),
        description: layoutDesc.trim(),
        shareMode: canShare ? shareMode : "PRIVATE",
        sharedRoles: canShare ? sharedRoles : [],
        sharedUserIds: canShare ? sharedUserIds : [],
        changeNote: changeNote.trim(),
      });
    } else {
      await onSaveNewLayout({
        layoutName: layoutName.trim(),
        description: layoutDesc.trim(),
        shareMode: canShare ? shareMode : "PRIVATE",
        sharedRoles: canShare ? sharedRoles : [],
        sharedUserIds: canShare ? sharedUserIds : [],
        changeNote: changeNote.trim(),
      });
      setLayoutName("");
      setLayoutDesc("");
      setChangeNote("");
    }
  };

  const handleRestoreVersion = async (
    layout: DashboardLayoutItem,
    ver: DashboardLayoutVersionItem,
  ) => {
    await onUpdateLayout(layout.layout_id, {
      layoutName: layout.layout_name,
      description: layout.description ?? "",
      shareMode: layout.share_mode,
      sharedRoles: layout.shared_roles,
      sharedUserIds: layout.shared_user_ids,
      changeNote: `Khôi phục cấu hình từ phiên bản v${ver.version_number}`,
      overrideWidgets: ver.widgets,
    });
  };

  const handleSubmitSnapshot = async (e: React.FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    if (!snapTitle.trim()) {
      return;
    }
    await onCreateSnapshot({
      snapshotTitle: snapTitle.trim(),
      note: snapNote.trim(),
      shareMode: canShare ? snapShareMode : "PRIVATE",
      sharedRoles: canShare ? snapSharedRoles : [],
      sharedUserIds: canShare ? snapSharedUsers : [],
    });
    setSnapTitle("");
    setSnapNote("");
  };

  return (
    <div
      className="fixed inset-0 z-50 flex justify-end bg-navy-900/45 backdrop-blur-[1px]"
      role="dialog"
      aria-modal="true"
      aria-labelledby="dashboard-builder-drawer-title"
      data-testid="dashboard-builder-drawer"
      onClick={(event) => {
        if (event.target === event.currentTarget) {
          onClose();
        }
      }}
    >
      <div
        ref={drawerRef}
        tabIndex={-1}
        className="flex h-full w-full max-w-2xl flex-col bg-surface shadow-2xl focus:outline-none"
      >
        {/* Header */}
        <div className="flex items-start justify-between gap-3 border-b border-border px-4 py-4 sm:px-6">
          <div>
            <h2
              id="dashboard-builder-drawer-title"
              className="flex items-center gap-2 text-base font-semibold text-on-surface"
            >
              <LayoutGrid className="h-4 w-4 text-primary" aria-hidden="true" />
              <span>Cá nhân hóa bàn điều hành & Chia sẻ</span>
            </h2>
            <p className="mt-0.5 text-xs text-text-secondary">
              Chọn thành phần, kéo thả hoặc dùng bàn phím để sắp xếp, đổi kích cỡ,
              lưu phiên bản và tạo bản chụp nội bộ có phân quyền.
            </p>
          </div>
          <Button
            type="button"
            variant="ghost"
            size="sm"
            onClick={onClose}
            aria-label="Đóng ngăn tùy chỉnh tổng quan"
            data-testid="close-builder-drawer-btn"
          >
            <X className="h-4 w-4" aria-hidden="true" />
          </Button>
        </div>

        {/* Tabs */}
        <div
          role="tablist"
          aria-label="Các mục cá nhân hóa tổng quan"
          className="flex flex-wrap gap-1.5 border-b border-border bg-surface-subtle/60 px-4 py-2 sm:px-6"
        >
          <button
            type="button"
            role="tab"
            aria-selected={tab === "widgets"}
            data-testid="builder-tab-widgets"
            onClick={() => setTab("widgets")}
            className={cn(
              "inline-flex cursor-pointer items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-semibold transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary",
              tab === "widgets"
                ? "bg-primary text-on-primary"
                : "text-text-secondary hover:bg-surface hover:text-on-surface",
            )}
          >
            <LayoutGrid className="h-3.5 w-3.5" aria-hidden="true" />
            <span>Khối hiển thị & Lưu ({formatNumberVi(visibleCount)})</span>
          </button>

          <button
            type="button"
            role="tab"
            aria-selected={tab === "layouts"}
            data-testid="builder-tab-layouts"
            onClick={() => setTab("layouts")}
            className={cn(
              "inline-flex cursor-pointer items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-semibold transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary",
              tab === "layouts"
                ? "bg-primary text-on-primary"
                : "text-text-secondary hover:bg-surface hover:text-on-surface",
            )}
          >
            <History className="h-3.5 w-3.5" aria-hidden="true" />
            <span>
              Mẫu vai trò & Đã lưu ({formatNumberVi(savedLayouts.length)})
            </span>
          </button>

          <button
            type="button"
            role="tab"
            aria-selected={tab === "snapshots"}
            data-testid="builder-tab-snapshots"
            onClick={() => setTab("snapshots")}
            className={cn(
              "inline-flex cursor-pointer items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-semibold transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary",
              tab === "snapshots"
                ? "bg-primary text-on-primary"
                : "text-text-secondary hover:bg-surface hover:text-on-surface",
            )}
          >
            <Camera className="h-3.5 w-3.5" aria-hidden="true" />
            <span>Bản chụp chia sẻ ({formatNumberVi(snapshots.length)})</span>
          </button>
        </div>

        {/* Feedback Banner */}
        {feedback ? (
          <div
            role={feedback.kind === "error" ? "alert" : "status"}
            className={cn(
              "mx-4 mt-3 rounded-lg border px-3 py-2 text-xs font-medium sm:mx-6",
              feedback.kind === "error"
                ? "border-danger-border bg-danger-bg text-danger-text"
                : "border-success-border bg-success-bg text-success-text",
            )}
          >
            {feedback.text}
          </div>
        ) : null}

        {/* Body */}
        <div className="flex-1 space-y-5 overflow-y-auto px-4 py-4 sm:px-6">
          {tab === "widgets" ? (
            <>
              <div className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-border bg-surface-subtle/50 px-3.5 py-2.5 text-xs text-text-secondary">
                <span>
                  Kéo thả thẻ hoặc nhấn nút <strong>Lên / Xuống</strong> (phím tắt{" "}
                  <strong>Alt + ↑/↓</strong>) để đổi vị trí. Ẩn khối hiển thị không
                  làm mất bất kỳ số liệu kinh doanh nào.
                </span>
                <Button
                  type="button"
                  variant="outline"
                  size="sm"
                  data-testid="drawer-reset-default-btn"
                  onClick={() => void onResetDefault()}
                  disabled={isBusy}
                >
                  <RotateCcw className="h-3.5 w-3.5" aria-hidden="true" />
                  <span>Khôi phục mặc định</span>
                </Button>
              </div>

              {/* Widget List */}
              <div className="space-y-2.5" role="list" aria-label="Danh mục khối hiển thị">
                {widgets.map((placement, index) => {
                  const meta = catalogMap.get(placement.widget_id);
                  const title =
                    meta?.title ??
                    WIDGET_TITLES_FALLBACK_VI[placement.widget_id];
                  const allowedSizes = meta?.allowed_sizes ?? [placement.size];
                  const isDragTarget = dragOverId === placement.widget_id;

                  return (
                    <div
                      key={placement.widget_id}
                      role="listitem"
                      data-testid={`builder-widget-row-${placement.widget_id}`}
                      draggable
                      onDragStart={() => setDraggedId(placement.widget_id)}
                      onDragOver={(e) => {
                        e.preventDefault();
                        if (dragOverId !== placement.widget_id) {
                          setDragOverId(placement.widget_id);
                        }
                      }}
                      onDragLeave={() => {
                        if (dragOverId === placement.widget_id) {
                          setDragOverId(null);
                        }
                      }}
                      onDrop={(e) => {
                        e.preventDefault();
                        if (draggedId && draggedId !== placement.widget_id) {
                          onReorderWidget(draggedId, placement.widget_id);
                        }
                        setDraggedId(null);
                        setDragOverId(null);
                      }}
                      onDragEnd={() => {
                        setDraggedId(null);
                        setDragOverId(null);
                      }}
                      onKeyDown={(e) => {
                        if (e.altKey && e.key === "ArrowUp") {
                          e.preventDefault();
                          onMoveWidget(placement.widget_id, "up");
                        } else if (e.altKey && e.key === "ArrowDown") {
                          e.preventDefault();
                          onMoveWidget(placement.widget_id, "down");
                        }
                      }}
                      tabIndex={0}
                      className={cn(
                        "rounded-xl border p-3 transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary",
                        isDragTarget
                          ? "border-primary bg-primary-soft/50"
                          : placement.visible
                            ? "border-border bg-surface"
                            : "border-dashed border-border bg-neutral/60 opacity-80",
                      )}
                    >
                      <div className="flex flex-wrap items-start justify-between gap-2">
                        <div className="flex items-start gap-2">
                          <GripVertical
                            className="mt-0.5 h-4 w-4 shrink-0 cursor-grab text-text-muted"
                            aria-hidden="true"
                          />
                          <div>
                            <div className="flex flex-wrap items-center gap-2">
                              <span className="text-sm font-semibold text-on-surface">
                                {index + 1}. {title}
                              </span>
                              {meta ? (
                                <Badge variant="neutral">
                                  {meta.category_label}
                                </Badge>
                              ) : null}
                            </div>
                            {meta ? (
                              <p className="mt-0.5 text-xs text-text-secondary">
                                {meta.description}
                              </p>
                            ) : null}
                          </div>
                        </div>

                        <div className="flex flex-wrap items-center gap-1">
                          <Button
                            type="button"
                            size="sm"
                            variant="outline"
                            data-testid={`move-up-${placement.widget_id}`}
                            disabled={index === 0}
                            onClick={() =>
                              onMoveWidget(placement.widget_id, "up")
                            }
                            aria-label={`Đưa khối ${title} lên trên`}
                          >
                            <ArrowUp className="h-3.5 w-3.5" aria-hidden="true" />
                          </Button>
                          <Button
                            type="button"
                            size="sm"
                            variant="outline"
                            data-testid={`move-down-${placement.widget_id}`}
                            disabled={index === widgets.length - 1}
                            onClick={() =>
                              onMoveWidget(placement.widget_id, "down")
                            }
                            aria-label={`Đưa khối ${title} xuống dưới`}
                          >
                            <ArrowDown
                              className="h-3.5 w-3.5"
                              aria-hidden="true"
                            />
                          </Button>
                          <Button
                            type="button"
                            size="sm"
                            variant={placement.visible ? "outline" : "primary"}
                            data-testid={`toggle-vis-${placement.widget_id}`}
                            disabled={
                              placement.visible && visibleCount <= 1
                            }
                            onClick={() =>
                              onToggleWidgetVisible(
                                placement.widget_id,
                                !placement.visible,
                              )
                            }
                          >
                            {placement.visible ? (
                              <>
                                <EyeOff
                                  className="h-3.5 w-3.5"
                                  aria-hidden="true"
                                />
                                <span>Ẩn</span>
                              </>
                            ) : (
                              <>
                                <Eye
                                  className="h-3.5 w-3.5"
                                  aria-hidden="true"
                                />
                                <span>Hiện</span>
                              </>
                            )}
                          </Button>
                        </div>
                      </div>

                      {allowedSizes.length > 1 ? (
                        <div className="mt-2.5 flex flex-wrap items-center gap-1.5 border-t border-border/60 pt-2">
                          <span className="text-[11px] font-medium text-text-muted">
                            Độ rộng khung:
                          </span>
                          {allowedSizes.map((sz) => (
                            <button
                              key={sz}
                              type="button"
                              data-testid={`size-${placement.widget_id}-${sz}`}
                              onClick={() =>
                                onChangeWidgetSize(placement.widget_id, sz)
                              }
                              className={cn(
                                "cursor-pointer rounded-md border px-2 py-0.5 text-[11px] font-medium transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary",
                                placement.size === sz
                                  ? "border-primary bg-primary-soft text-primary"
                                  : "border-border bg-surface text-text-secondary hover:bg-surface-subtle",
                              )}
                            >
                              {WIDGET_SIZE_LABELS_VI[sz]}
                            </button>
                          ))}
                        </div>
                      ) : null}
                    </div>
                  );
                })}
              </div>

              {/* Save / Version Layout Form */}
              <form
                noValidate
                onSubmit={(e) => void handleSubmitLayout(e)}
                className="space-y-3 rounded-xl border border-border bg-surface-subtle/40 p-4"
              >
                <div className="flex items-center justify-between gap-2">
                  <p className="flex items-center gap-1.5 text-sm font-semibold text-on-surface">
                    <BookmarkPlus
                      className="h-4 w-4 text-primary"
                      aria-hidden="true"
                    />
                    <span>
                      {editingLayout
                        ? `Cập nhật bố cục "${editingLayout.layout_name}" (tạo v${editingLayout.current_version + 1})`
                        : "Lưu thành bố cục cá nhân hoặc chia sẻ"}
                    </span>
                  </p>
                  {editingLayout ? (
                    <Button
                      type="button"
                      size="sm"
                      variant="ghost"
                      onClick={handleCancelEdit}
                    >
                      Tạo mới thay vì sửa
                    </Button>
                  ) : null}
                </div>

                <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                  <div>
                    <label
                      htmlFor="dash-layout-name"
                      className="mb-1 block text-xs font-medium text-text-secondary"
                    >
                      Tên bố cục *
                    </label>
                    <input
                      id="dash-layout-name"
                      type="text"
                      value={layoutName}
                      maxLength={140}
                      placeholder="Ví dụ: Giao ban đầu tuần Quận 1"
                      onChange={(e) => setLayoutName(e.target.value)}
                      className="h-9 w-full rounded-lg border border-border bg-surface px-3 text-xs text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                    />
                  </div>
                  <div>
                    <label
                      htmlFor="dash-layout-note"
                      className="mb-1 block text-xs font-medium text-text-secondary"
                    >
                      Ghi chú phiên bản
                    </label>
                    <input
                      id="dash-layout-note"
                      type="text"
                      value={changeNote}
                      maxLength={300}
                      placeholder="Ví dụ: Đưa chi nhánh lên đầu và mở rộng biểu đồ"
                      onChange={(e) => setChangeNote(e.target.value)}
                      className="h-9 w-full rounded-lg border border-border bg-surface px-3 text-xs text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                    />
                  </div>
                </div>

                <div>
                  <label
                    htmlFor="dash-layout-desc"
                    className="mb-1 block text-xs font-medium text-text-secondary"
                  >
                    Mô tả ngắn
                  </label>
                  <input
                    id="dash-layout-desc"
                    type="text"
                    value={layoutDesc}
                    maxLength={400}
                    placeholder="Ghi chú mục đích theo dõi cho bố cục này..."
                    onChange={(e) => setLayoutDesc(e.target.value)}
                    className="h-9 w-full rounded-lg border border-border bg-surface px-3 text-xs text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                  />
                </div>

                {canShare ? (
                  <div className="space-y-2 border-t border-border/70 pt-2.5">
                    <label
                      htmlFor="dash-layout-share-mode"
                      className="block text-xs font-medium text-text-secondary"
                    >
                      Phạm vi người xem bố cục
                    </label>
                    <select
                      id="dash-layout-share-mode"
                      value={shareMode}
                      onChange={(e) =>
                        setShareMode(e.target.value as DashboardShareMode)
                      }
                      className="h-9 w-full rounded-lg border border-border bg-surface px-2.5 text-xs text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                    >
                      <option value="PRIVATE">
                        {SHARE_MODE_LABELS_VI.PRIVATE}
                      </option>
                      <option value="ROLES">{SHARE_MODE_LABELS_VI.ROLES}</option>
                      <option value="USERS">{SHARE_MODE_LABELS_VI.USERS}</option>
                    </select>

                    {shareMode === "ROLES" ? (
                      <div className="flex flex-wrap gap-2 pt-1">
                        {USER_ROLE_OPTIONS.map((opt) => (
                          <label
                            key={opt.value}
                            className="inline-flex cursor-pointer items-center gap-1.5 rounded-lg border border-border bg-surface px-2.5 py-1 text-xs text-on-surface"
                          >
                            <input
                              type="checkbox"
                              checked={sharedRoles.includes(opt.value)}
                              onChange={() =>
                                toggleRoleInList(
                                  sharedRoles,
                                  opt.value,
                                  setSharedRoles,
                                )
                              }
                              className="h-3.5 w-3.5 rounded border-border text-primary"
                            />
                            <span>{opt.label}</span>
                          </label>
                        ))}
                      </div>
                    ) : null}

                    {shareMode === "USERS" && shareableUsers.length > 0 ? (
                      <div className="flex max-h-28 flex-wrap gap-2 overflow-y-auto pt-1">
                        {shareableUsers.map((u) => (
                          <label
                            key={u.user_id}
                            className="inline-flex cursor-pointer items-center gap-1.5 rounded-lg border border-border bg-surface px-2.5 py-1 text-xs text-on-surface"
                          >
                            <input
                              type="checkbox"
                              checked={sharedUserIds.includes(u.user_id)}
                              onChange={() =>
                                toggleUserInList(
                                  sharedUserIds,
                                  u.user_id,
                                  setSharedUserIds,
                                )
                              }
                              className="h-3.5 w-3.5 rounded border-border text-primary"
                            />
                            <span>
                              {u.display_name} (@{u.username})
                            </span>
                          </label>
                        ))}
                      </div>
                    ) : null}
                  </div>
                ) : null}

                <Button
                  type="submit"
                  size="sm"
                  data-testid="save-dashboard-layout-btn"
                  disabled={isBusy || layoutName.trim().length < 2}
                >
                  <Save className="h-3.5 w-3.5" aria-hidden="true" />
                  <span>
                    {editingLayout
                      ? `Lưu phiên bản v${editingLayout.current_version + 1}`
                      : "Lưu bố cục (v1)"}
                  </span>
                </Button>
              </form>
            </>
          ) : null}

          {tab === "layouts" ? (
            <div className="space-y-5">
              {/* Role Presets */}
              <div className="space-y-2.5">
                <h3 className="text-xs font-semibold uppercase tracking-wide text-text-muted">
                  Mẫu chuẩn theo vai trò vận hành
                </h3>
                {rolePresets.map((preset) => {
                  const isActive = activeLayoutCode === preset.preset_code;
                  return (
                    <div
                      key={preset.preset_code}
                      data-testid={`preset-card-${preset.preset_code}`}
                      className={cn(
                        "flex flex-wrap items-center justify-between gap-3 rounded-xl border p-3.5",
                        isActive
                          ? "border-primary bg-primary-soft/40"
                          : "border-border bg-surface",
                      )}
                    >
                      <div className="space-y-0.5">
                        <div className="flex flex-wrap items-center gap-2">
                          <span className="text-sm font-semibold text-on-surface">
                            {preset.preset_name}
                          </span>
                          {isActive ? (
                            <Badge variant="teal">Đang áp dụng</Badge>
                          ) : null}
                        </div>
                        <p className="text-xs text-text-secondary">
                          {preset.description}
                        </p>
                      </div>
                      <Button
                        type="button"
                        size="sm"
                        variant={isActive ? "primary" : "outline"}
                        data-testid={`apply-preset-${preset.preset_code}`}
                        disabled={isBusy}
                        onClick={() =>
                          void onSelectLayoutCode(preset.preset_code)
                        }
                      >
                        <Check className="h-3.5 w-3.5" aria-hidden="true" />
                        <span>{isActive ? "Đang chọn" : "Áp dụng"}</span>
                      </Button>
                    </div>
                  );
                })}
              </div>

              {/* Saved Layouts & Version History */}
              <div className="space-y-2.5">
                <h3 className="text-xs font-semibold uppercase tracking-wide text-text-muted">
                  Bố cục cá nhân & Được chia sẻ
                </h3>
                {savedLayouts.length === 0 ? (
                  <div className="rounded-xl border border-dashed border-border bg-neutral px-4 py-8 text-center text-xs text-text-secondary">
                    Chưa có bố cục nào được lưu. Bạn có thể sắp xếp khối hiển thị
                    và lưu bố cục đầu tiên ở thẻ bên trái.
                  </div>
                ) : (
                  savedLayouts.map((item) => {
                    const isActive = activeLayoutCode === item.layout_id;
                    const isExpanded = expandedLayoutId === item.layout_id;
                    return (
                      <div
                        key={item.layout_id}
                        data-testid={`saved-layout-card-${item.layout_id}`}
                        className={cn(
                          "space-y-2.5 rounded-xl border p-3.5",
                          isActive
                            ? "border-primary bg-primary-soft/30"
                            : "border-border bg-surface",
                        )}
                      >
                        <div className="flex flex-wrap items-start justify-between gap-2">
                          <div>
                            <div className="flex flex-wrap items-center gap-2">
                              <span className="text-sm font-semibold text-on-surface">
                                {item.layout_name}
                              </span>
                              <Badge variant="teal">
                                v{item.current_version}
                              </Badge>
                              <Badge variant="neutral">
                                {SHARE_MODE_LABELS_VI[item.share_mode]}
                              </Badge>
                            </div>
                            {item.description ? (
                              <p className="mt-0.5 text-xs text-text-secondary">
                                {item.description}
                              </p>
                            ) : null}
                            <p className="mt-1 text-[11px] text-text-muted">
                              Tạo bởi {item.owner_username ?? "hệ thống"} • Cập
                              nhật {formatDateTimeVi(item.updated_at)}
                            </p>
                          </div>

                          <div className="flex flex-wrap items-center gap-1.5">
                            <Button
                              type="button"
                              size="sm"
                              variant={isActive ? "primary" : "outline"}
                              onClick={() =>
                                void onSelectLayoutCode(item.layout_id)
                              }
                              disabled={isBusy}
                            >
                              {isActive ? "Đang dùng" : "Áp dụng"}
                            </Button>
                            {item.can_edit ? (
                              <>
                                <Button
                                  type="button"
                                  size="sm"
                                  variant="outline"
                                  data-testid={`edit-layout-${item.layout_id}`}
                                  onClick={() => handleStartEditLayout(item)}
                                >
                                  Sửa (v{item.current_version + 1})
                                </Button>
                                <Button
                                  type="button"
                                  size="sm"
                                  variant="ghost"
                                  data-testid={`delete-layout-${item.layout_id}`}
                                  aria-label={`Xóa bố cục ${item.layout_name}`}
                                  onClick={() =>
                                    void onDeleteLayout(item.layout_id)
                                  }
                                >
                                  <Trash2 className="h-3.5 w-3.5 text-danger-text" />
                                </Button>
                              </>
                            ) : null}
                          </div>
                        </div>

                        <div className="flex items-center justify-between border-t border-border/60 pt-2 text-xs">
                          <span className="text-text-muted">
                            {
                              item.widgets.filter((w) => w.visible).length
                            }{" "}
                            khối đang bật
                          </span>
                          <button
                            type="button"
                            data-testid={`toggle-versions-${item.layout_id}`}
                            onClick={() =>
                              setExpandedLayoutId(
                                isExpanded ? "" : item.layout_id,
                              )
                            }
                            className="cursor-pointer font-medium text-primary hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary rounded"
                          >
                            {isExpanded
                              ? "Ẩn lịch sử phiên bản"
                              : `Xem ${item.versions.length} phiên bản`}
                          </button>
                        </div>

                        {isExpanded ? (
                          <div className="space-y-1.5 rounded-lg border border-border/70 bg-surface-subtle/60 p-2.5 text-xs">
                            {item.versions.map((ver) => (
                              <div
                                key={ver.version_id}
                                className="flex flex-wrap items-center justify-between gap-2 border-b border-border/50 pb-1.5 last:border-b-0 last:pb-0"
                              >
                                <div>
                                  <span className="font-semibold text-on-surface">
                                    Phiên bản v{ver.version_number}
                                  </span>{" "}
                                  <span className="text-text-muted">
                                    ({formatDateTimeVi(ver.created_at)})
                                  </span>
                                  {ver.change_note ? (
                                    <p className="text-text-secondary">
                                      {ver.change_note}
                                    </p>
                                  ) : null}
                                </div>
                                {item.can_edit ? (
                                  <Button
                                    type="button"
                                    size="sm"
                                    variant="ghost"
                                    onClick={() =>
                                      void handleRestoreVersion(item, ver)
                                    }
                                    disabled={isBusy}
                                  >
                                    Khôi phục v{ver.version_number}
                                  </Button>
                                ) : null}
                              </div>
                            ))}
                          </div>
                        ) : null}
                      </div>
                    );
                  })
                )}
              </div>
            </div>
          ) : null}

          {tab === "snapshots" ? (
            <div className="space-y-5">
              {/* Create Snapshot Form */}
              <form
                noValidate
                onSubmit={(e) => void handleSubmitSnapshot(e)}
                className="space-y-3 rounded-xl border border-border bg-surface-subtle/40 p-4"
              >
                <p className="flex items-center gap-1.5 text-sm font-semibold text-on-surface">
                  <Camera className="h-4 w-4 text-primary" aria-hidden="true" />
                  <span>Tạo bản chụp tổng quan có kiểm soát người xem</span>
                </p>
                <p className="text-xs text-text-secondary">
                  Bản chụp ghi nhận số liệu tổng hợp tại thời điểm hiện tại, chỉ
                  hiển thị cho tài khoản nội bộ được cấp quyền và đúng phạm vi
                  chi nhánh, không tạo liên kết công khai tự do.
                </p>

                <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                  <div>
                    <label
                      htmlFor="dash-snap-title"
                      className="mb-1 block text-xs font-medium text-text-secondary"
                    >
                      Tiêu đề bản chụp *
                    </label>
                    <input
                      id="dash-snap-title"
                      type="text"
                      value={snapTitle}
                      maxLength={160}
                      placeholder="Ví dụ: Chốt số liệu họp tuần tháng 10"
                      onChange={(e) => setSnapTitle(e.target.value)}
                      className="h-9 w-full rounded-lg border border-border bg-surface px-3 text-xs text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                    />
                  </div>
                  <div>
                    <label
                      htmlFor="dash-snap-note"
                      className="mb-1 block text-xs font-medium text-text-secondary"
                    >
                      Ghi chú trao đổi
                    </label>
                    <input
                      id="dash-snap-note"
                      type="text"
                      value={snapNote}
                      maxLength={500}
                      placeholder="Điểm nhấn cần rà soát cùng chi nhánh..."
                      onChange={(e) => setSnapNote(e.target.value)}
                      className="h-9 w-full rounded-lg border border-border bg-surface px-3 text-xs text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                    />
                  </div>
                </div>

                {canShare ? (
                  <div className="space-y-2 border-t border-border/70 pt-2.5">
                    <label
                      htmlFor="dash-snap-share-mode"
                      className="flex items-center gap-1.5 text-xs font-medium text-text-secondary"
                    >
                      <Share2 className="h-3.5 w-3.5" aria-hidden="true" />
                      <span>Cấp quyền xem bản chụp</span>
                    </label>
                    <select
                      id="dash-snap-share-mode"
                      value={snapShareMode}
                      onChange={(e) =>
                        setSnapShareMode(e.target.value as DashboardShareMode)
                      }
                      className="h-9 w-full rounded-lg border border-border bg-surface px-2.5 text-xs text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                    >
                      <option value="PRIVATE">
                        {SHARE_MODE_LABELS_VI.PRIVATE}
                      </option>
                      <option value="ROLES">{SHARE_MODE_LABELS_VI.ROLES}</option>
                      <option value="USERS">{SHARE_MODE_LABELS_VI.USERS}</option>
                    </select>

                    {snapShareMode === "ROLES" ? (
                      <div className="flex flex-wrap gap-2 pt-1">
                        {USER_ROLE_OPTIONS.map((opt) => (
                          <label
                            key={opt.value}
                            className="inline-flex cursor-pointer items-center gap-1.5 rounded-lg border border-border bg-surface px-2.5 py-1 text-xs text-on-surface"
                          >
                            <input
                              type="checkbox"
                              checked={snapSharedRoles.includes(opt.value)}
                              onChange={() =>
                                toggleRoleInList(
                                  snapSharedRoles,
                                  opt.value,
                                  setSnapSharedRoles,
                                )
                              }
                              className="h-3.5 w-3.5 rounded border-border text-primary"
                            />
                            <span>{opt.label}</span>
                          </label>
                        ))}
                      </div>
                    ) : null}

                    {snapShareMode === "USERS" && shareableUsers.length > 0 ? (
                      <div className="flex max-h-28 flex-wrap gap-2 overflow-y-auto pt-1">
                        {shareableUsers.map((u) => (
                          <label
                            key={u.user_id}
                            className="inline-flex cursor-pointer items-center gap-1.5 rounded-lg border border-border bg-surface px-2.5 py-1 text-xs text-on-surface"
                          >
                            <input
                              type="checkbox"
                              checked={snapSharedUsers.includes(u.user_id)}
                              onChange={() =>
                                toggleUserInList(
                                  snapSharedUsers,
                                  u.user_id,
                                  setSnapSharedUsers,
                                )
                              }
                              className="h-3.5 w-3.5 rounded border-border text-primary"
                            />
                            <span>
                              {u.display_name} (@{u.username})
                            </span>
                          </label>
                        ))}
                      </div>
                    ) : null}
                  </div>
                ) : null}

                <Button
                  type="submit"
                  size="sm"
                  data-testid="create-dashboard-snapshot-btn"
                  disabled={isBusy || snapTitle.trim().length < 2}
                >
                  <Camera className="h-3.5 w-3.5" aria-hidden="true" />
                  <span>Lưu bản chụp tổng quan</span>
                </Button>
              </form>

              {/* Snapshots List */}
              <div className="space-y-2.5">
                <h3 className="text-xs font-semibold uppercase tracking-wide text-text-muted">
                  Danh sách bản chụp được phép truy cập
                </h3>
                {snapshots.length === 0 ? (
                  <div className="rounded-xl border border-dashed border-border bg-neutral px-4 py-8 text-center text-xs text-text-secondary">
                    Chưa có bản chụp tổng quan nào trong phạm vi tài khoản của
                    bạn.
                  </div>
                ) : (
                  snapshots.map((snap) => (
                    <div
                      key={snap.snapshot_id}
                      data-testid={`snapshot-card-${snap.snapshot_id}`}
                      className="flex flex-wrap items-start justify-between gap-3 rounded-xl border border-border bg-surface p-3.5"
                    >
                      <div className="space-y-1">
                        <div className="flex flex-wrap items-center gap-2">
                          <span className="text-sm font-semibold text-on-surface">
                            {snap.snapshot_title}
                          </span>
                          <Badge variant="neutral">
                            {SHARE_MODE_LABELS_VI[snap.share_mode]}
                          </Badge>
                          <Badge variant="default">
                            {snap.widget_count} khối được phép xem
                          </Badge>
                        </div>
                        {snap.note ? (
                          <p className="text-xs text-text-secondary">
                            {snap.note}
                          </p>
                        ) : null}
                        <p className="text-[11px] text-text-muted">
                          Chụp bởi {snap.owner_username ?? "hệ thống"} •{" "}
                          {formatDateTimeVi(snap.created_at)} • Bộ chỉ số v
                          {snap.metric_registry_version}
                        </p>
                      </div>

                      <div className="flex items-center gap-1.5">
                        <Button
                          type="button"
                          size="sm"
                          variant="outline"
                          data-testid={`open-snapshot-${snap.snapshot_id}`}
                          onClick={() => void onOpenSnapshot(snap.snapshot_id)}
                          disabled={isBusy}
                        >
                          <Eye className="h-3.5 w-3.5" aria-hidden="true" />
                          <span>Mở xem</span>
                        </Button>
                        {snap.is_owner ? (
                          <Button
                            type="button"
                            size="sm"
                            variant="ghost"
                            aria-label={`Xóa bản chụp ${snap.snapshot_title}`}
                            onClick={() =>
                              void onDeleteSnapshot(snap.snapshot_id)
                            }
                            disabled={isBusy}
                          >
                            <Trash2 className="h-3.5 w-3.5 text-danger-text" />
                          </Button>
                        ) : null}
                      </div>
                    </div>
                  ))
                )}
              </div>
            </div>
          ) : null}
        </div>
      </div>
    </div>
  );
}
