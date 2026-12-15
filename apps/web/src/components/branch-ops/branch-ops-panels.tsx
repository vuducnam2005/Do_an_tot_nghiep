"use client";

import { useCallback, useEffect, useMemo, useState, type FormEvent } from "react";
import { useRouter } from "next/navigation";
import {
  AlertTriangle,
  Calculator,
  CheckCircle2,
  ClipboardCheck,
  Eye,
  EyeOff,
  FilePlus2,
  Flag,
  History,
  Info,
  Loader2,
  Lock,
  LogOut,
  MessageSquare,
  Plus,
  RefreshCw,
  Send,
  Unlock,
  Users,
  Wand2,
  X,
  XCircle,
} from "lucide-react";
import {
  BRANCH_REQUEST_EXECUTION_LABELS,
  BRANCH_REQUEST_PRIORITY_LABELS,
  BRANCH_REQUEST_STATUS_LABELS,
  BRANCH_REQUEST_TYPE_OPTIONS,
  CLOSING_STATUS_LABELS,
  computeProjectedMargin,
  getBranchRequestStatusVariant,
  getBranchRequestTypeLabel,
  getClosingStatusBadgeVariant,
  parseVndAmount,
} from "@/components/branch-ops/branch-ops-helpers";
import {
  openWorkThread,
  updateBranchRequestExecution,
} from "@/lib/api/messaging-client";
import { generateTemporaryPassword } from "@/components/settings/user-role-helpers";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import {
  createBranchRequest,
  createBranchStaff,
  decideBranchRequest,
  fetchBranchClosings,
  fetchBranchRequests,
  fetchBranchStaff,
  fetchProducts,
  previewBranchClosing,
  reviewBranchClosing,
  updateBranchStaff,
  upsertBranchClosing,
} from "@/lib/api/client";
import {
  formatCurrencyVnd,
  formatDateTimeVi,
  formatDateVi,
  formatNumberVi,
} from "@/lib/formatters/retail";
import { formatUserFacingError } from "@/lib/plain-language";
import { cn } from "@/lib/utils";
import type { AssignedLocationSummary, AuthUserPublic, AuthUserSummary } from "@/types/auth";
import type {
  BranchDailyClosingItem,
  BranchDailyClosingListResponse,
  BranchDailyClosingPreviewResponse,
  BranchOperationalRequestItem,
  BranchOperationalRequestListResponse,
  BranchRequestPriority,
  BranchRequestType,
} from "@/types/branch-ops";
import type { ProductSummaryItem } from "@/types/products";

function todayIsoLocal(): string {
  const now = new Date();
  const y = now.getFullYear();
  const m = String(now.getMonth() + 1).padStart(2, "0");
  const d = String(now.getDate()).padStart(2, "0");
  return `${y}-${m}-${d}`;
}

function formatVndStr(raw: string | null | undefined): string {
  const num = parseVndAmount(raw);
  if (num === null) {
    return "Chưa có dữ liệu";
  }
  return formatCurrencyVnd(num);
}

function formatPercentVi(value: number): string {
  return `${value.toLocaleString("vi-VN", {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  })}%`;
}

// ---------------------------------------------------------------------------
// 1. Daily Closings Panel (Branch Submit + Admin Reconciliation)
// ---------------------------------------------------------------------------

export interface BranchClosingsPanelProps {
  user: AuthUserPublic;
  canSubmit: boolean;
  canReview: boolean;
  availableBranches?: readonly AssignedLocationSummary[];
}

export function BranchClosingsPanel({
  user,
  canSubmit,
  canReview,
  availableBranches,
}: BranchClosingsPanelProps) {
  const router = useRouter();
  const [openingThreadId, setOpeningThreadId] = useState<string | null>(null);
  const canUseMessages = user.permissions.includes("messages:use");

  const handleOpenClosingThread = async (item: BranchDailyClosingItem) => {
    setOpeningThreadId(item.closing_id);
    try {
      const conv = await openWorkThread({
        work_entity_type: "DAILY_CLOSING",
        work_entity_id: item.closing_id,
        title: `Chốt sổ ${item.location_name} (${formatDateVi(item.closing_date)})`,
      });
      router.push(`/messages?conversation=${encodeURIComponent(conv.conversation_id)}`);
    } catch (err) {
      setErrorMsg(formatUserFacingError(err, "Không thể mở hội thoại chốt sổ."));
    } finally {
      setOpeningThreadId(null);
    }
  };
  const branches = useMemo(
    () =>
      availableBranches && availableBranches.length > 0
        ? availableBranches
        : user.assigned_locations ?? [],
    [availableBranches, user.assigned_locations],
  );

  const [status, setStatus] = useState<"loading" | "success" | "error">("loading");
  const [data, setData] = useState<BranchDailyClosingListResponse | null>(null);
  const [errorMsg, setErrorMsg] = useState("");
  const [noticeMsg, setNoticeMsg] = useState("");
  const [boardDate, setBoardDate] = useState(todayIsoLocal);

  // Branch manager closing form
  const [selectedLocId, setSelectedLocId] = useState<string>(
    branches[0]?.location_id ?? "",
  );
  const [closingDate, setClosingDate] = useState(todayIsoLocal);
  const [preview, setPreview] = useState<BranchDailyClosingPreviewResponse | null>(null);
  const [isPreviewing, setIsPreviewing] = useState(false);
  const [declaredCash, setDeclaredCash] = useState("");
  const [declaredTransfer, setDeclaredTransfer] = useState("");
  const [varianceNote, setVarianceNote] = useState("");
  const [opsNotes, setOpsNotes] = useState("");
  const [isSubmitting, setIsSubmitting] = useState(false);

  // Admin review inline state
  const [reviewingId, setReviewingId] = useState<string | null>(null);
  const [reviewNoteMap, setReviewNoteMap] = useState<Record<string, string>>({});

  const activeLocId = selectedLocId || branches[0]?.location_id || "";

  const loadClosings = useCallback(
    async (signal?: AbortSignal) => {
      setStatus("loading");
      setErrorMsg("");
      try {
        const res = await fetchBranchClosings({ closingDate: boardDate }, signal);
        setData(res);
        setStatus("success");
      } catch (err) {
        if (err instanceof DOMException && err.name === "AbortError") {
          return;
        }
        setErrorMsg(
          formatUserFacingError(
            err,
            "Không thể tải danh sách phiếu chốt sổ cuối ngày. Vui lòng thử lại.",
          ),
        );
        setStatus("error");
      }
    },
    [boardDate],
  );

  useEffect(() => {
    const controller = new AbortController();
    const timer = window.setTimeout(() => {
      void loadClosings(controller.signal);
    }, 0);
    return () => {
      window.clearTimeout(timer);
      controller.abort();
    };
  }, [loadClosings]);

  const handlePreview = useCallback(async () => {
    if (!activeLocId) {
      setErrorMsg("Vui lòng chọn chi nhánh trước khi tính số liệu cuối ngày.");
      return;
    }
    setIsPreviewing(true);
    setErrorMsg("");
    setNoticeMsg("");
    try {
      const res = await previewBranchClosing({
        location_id: activeLocId,
        closing_date: closingDate,
      });
      setPreview(res);
      if (!declaredCash && !declaredTransfer) {
        setDeclaredCash(res.system_net_revenue_vnd);
        setDeclaredTransfer("0");
      }
    } catch (err) {
      setErrorMsg(
        formatUserFacingError(
          err,
          "Không thể tính số liệu hệ thống cho ngày chốt sổ đã chọn.",
        ),
      );
    } finally {
      setIsPreviewing(false);
    }
  }, [activeLocId, closingDate, declaredCash, declaredTransfer]);

  const liveVariance = useMemo(() => {
    if (!preview) {
      return null;
    }
    const sysNet = parseVndAmount(preview.system_net_revenue_vnd) ?? 0;
    const cashVal = parseVndAmount(declaredCash) ?? 0;
    const trfVal = parseVndAmount(declaredTransfer) ?? 0;
    return cashVal + trfVal - sysNet;
  }, [declaredCash, declaredTransfer, preview]);

  const handleSubmitClosing = async (submitNow: boolean) => {
    if (!activeLocId) {
      setErrorMsg("Vui lòng chọn chi nhánh để lập phiếu chốt sổ.");
      return;
    }
    const cashNum = parseVndAmount(declaredCash);
    const trfNum = parseVndAmount(declaredTransfer);
    if (cashNum === null || cashNum < 0 || trfNum === null || trfNum < 0) {
      setErrorMsg("Tiền mặt và chuyển khoản kê khai phải là số không âm hợp lệ.");
      return;
    }
    setIsSubmitting(true);
    setErrorMsg("");
    setNoticeMsg("");
    try {
      const saved = await upsertBranchClosing({
        location_id: activeLocId,
        closing_date: closingDate,
        declared_cash_vnd: String(Math.round(cashNum)),
        declared_transfer_vnd: String(Math.round(trfNum)),
        variance_note: varianceNote.trim() || null,
        operational_notes: opsNotes.trim() || null,
        submit_now: submitNow,
      });
      setNoticeMsg(
        submitNow
          ? `Đã gửi phiếu chốt sổ ngày ${formatDateVi(saved.closing_date)} của ${saved.location_name} lên Tổng công ty.`
          : `Đã lưu bản nháp chốt sổ ngày ${formatDateVi(saved.closing_date)}.`,
      );
      setBoardDate(saved.closing_date);
      await loadClosings();
    } catch (err) {
      setErrorMsg(
        formatUserFacingError(err, "Không thể lưu phiếu chốt sổ cuối ngày."),
      );
    } finally {
      setIsSubmitting(false);
    }
  };

  const handleAdminReview = async (
    item: BranchDailyClosingItem,
    decision: "VERIFIED" | "DISCREPANCY_FLAGGED",
  ) => {
    const note = (reviewNoteMap[item.closing_id] ?? "").trim();
    if (decision === "DISCREPANCY_FLAGGED" && note.length < 3) {
      setErrorMsg("Vui lòng nhập lý do đối soát (tối thiểu 3 ký tự) khi gắn cờ chênh lệch.");
      return;
    }
    setReviewingId(item.closing_id);
    setErrorMsg("");
    setNoticeMsg("");
    try {
      await reviewBranchClosing(item.closing_id, {
        decision,
        review_note: note || null,
      });
      setNoticeMsg(
        decision === "VERIFIED"
          ? `Đã xác nhận đối soát khớp chốt sổ cho ${item.location_name}.`
          : `Đã gắn cờ chênh lệch và yêu cầu giải trình cho ${item.location_name}.`,
      );
      await loadClosings();
    } catch (err) {
      setErrorMsg(
        formatUserFacingError(err, "Không thể cập nhật kết quả đối soát chốt sổ."),
      );
    } finally {
      setReviewingId(null);
    }
  };

  return (
    <div className="space-y-5">
      {errorMsg ? (
        <div
          role="alert"
          className="flex items-start gap-2 rounded-xl border border-danger-border bg-danger-bg px-4 py-3 text-xs text-danger-text"
        >
          <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
          <span>{errorMsg}</span>
        </div>
      ) : null}

      {noticeMsg ? (
        <div
          role="status"
          className="flex items-center gap-2 rounded-xl border border-success-border bg-success-bg px-4 py-3 text-xs text-success-text"
        >
          <CheckCircle2 className="h-4 w-4 shrink-0" aria-hidden="true" />
          <span>{noticeMsg}</span>
        </div>
      ) : null}

      {/* Today's Status Board */}
      <Card>
        <CardHeader className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
          <div>
            <CardTitle className="text-base">
              Trạng thái chốt sổ theo chi nhánh
            </CardTitle>
            <p className="mt-1 text-xs text-text-secondary">
              Theo dõi nhanh chi nhánh nào đã hoàn tất chốt sổ doanh thu và đối soát tiền quỹ trong ngày.
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <label htmlFor="closing-board-date" className="sr-only">
              Ngày xem trạng thái chốt sổ
            </label>
            <input
              id="closing-board-date"
              type="date"
              value={boardDate}
              onChange={(e) => setBoardDate(e.target.value)}
              className="h-9 rounded-lg border border-border-strong bg-surface px-2.5 text-xs text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
            />
            <Button
              type="button"
              variant="outline"
              size="sm"
              onClick={() => void loadClosings()}
            >
              <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />
              <span>Làm mới</span>
            </Button>
          </div>
        </CardHeader>
        <CardContent>
          {status === "loading" ? (
            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-3">
              <Skeleton className="h-24 rounded-xl" />
              <Skeleton className="h-24 rounded-xl" />
            </div>
          ) : status === "error" ? (
            <div className="rounded-xl border border-dashed border-danger-border bg-danger-bg/40 p-5 text-center text-xs text-danger-text">
              Không thể tải bảng trạng thái chốt sổ. Vui lòng thử làm mới.
            </div>
          ) : !data || data.today_board.length === 0 ? (
            <div className="rounded-xl border border-dashed border-border bg-neutral p-6 text-center text-xs text-text-secondary">
              Chưa có chi nhánh hoạt động nào trong phạm vi hiển thị.
            </div>
          ) : (
            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 xl:grid-cols-3">
              {data.today_board.map((row) => {
                const varNum = parseVndAmount(row.variance_vnd);
                return (
                  <div
                    key={row.location_id}
                    className="flex flex-col justify-between gap-2 rounded-xl border border-border bg-neutral/60 p-4 text-xs"
                  >
                    <div className="flex items-start justify-between gap-2">
                      <div className="min-w-0">
                        <p className="truncate text-sm font-semibold text-on-surface">
                          {row.location_name}
                        </p>
                        <p className="text-[11px] text-text-muted">
                          Ngày {formatDateVi(row.closing_date)}
                        </p>
                      </div>
                      <Badge variant={getClosingStatusBadgeVariant(row.status)}>
                        {CLOSING_STATUS_LABELS[row.status]}
                      </Badge>
                    </div>
                    <div className="flex items-center justify-between border-t border-border/70 pt-2">
                      <span className="text-text-secondary">Doanh thu thuần:</span>
                      <span className="font-semibold tabular-nums text-on-surface">
                        {formatVndStr(row.system_net_revenue_vnd)}
                      </span>
                    </div>
                    {varNum !== null ? (
                      <div className="flex items-center justify-between">
                        <span className="text-text-secondary">Chênh lệch quỹ:</span>
                        <span
                          className={cn(
                            "font-semibold tabular-nums",
                            varNum === 0
                              ? "text-success-text"
                              : "text-danger-text",
                          )}
                        >
                          {varNum > 0 ? "+" : ""}
                          {formatCurrencyVnd(varNum)}
                        </span>
                      </div>
                    ) : null}
                  </div>
                );
              })}
            </div>
          )}
        </CardContent>
      </Card>

      {/* Branch Manager Daily Closing Form */}
      {canSubmit ? (
        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2 text-base">
              <ClipboardCheck className="h-4 w-4 text-primary" aria-hidden="true" />
              <span>Lập phiếu chốt sổ cuối ngày</span>
            </CardTitle>
            <p className="mt-1 text-xs text-text-secondary">
              Phạm vi: <strong>Chốt doanh thu &amp; khai báo thực thu cuối ngày</strong>. Hệ thống tổng hợp doanh thu thuần từ dữ liệu bán hàng và trả hàng (chưa bao gồm số dư quỹ đầu ca, thu chi lẻ hay nộp quỹ ngân hàng nên không thay thế sổ quỹ tiền mặt đầy đủ).
            </p>
          </CardHeader>
          <CardContent className="space-y-4">
            <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
              <div className="space-y-1">
                <label
                  htmlFor="closing-loc-select"
                  className="block text-xs font-semibold text-on-surface"
                >
                  Chi nhánh chốt sổ
                </label>
                <select
                  id="closing-loc-select"
                  value={activeLocId}
                  onChange={(e) => {
                    setSelectedLocId(e.target.value);
                    setPreview(null);
                  }}
                  className="h-10 w-full rounded-lg border border-border-strong bg-surface px-3 text-sm text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                >
                  {branches.map((b) => (
                    <option key={b.location_id} value={b.location_id}>
                      {b.location_name}
                    </option>
                  ))}
                </select>
              </div>
              <div className="space-y-1">
                <label
                  htmlFor="closing-date-input"
                  className="block text-xs font-semibold text-on-surface"
                >
                  Ngày chốt sổ
                </label>
                <input
                  id="closing-date-input"
                  type="date"
                  value={closingDate}
                  onChange={(e) => {
                    setClosingDate(e.target.value);
                    setPreview(null);
                  }}
                  className="h-10 w-full rounded-lg border border-border-strong bg-surface px-3 text-sm text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                />
              </div>
              <div className="flex items-end">
                <Button
                  type="button"
                  variant="outline"
                  size="md"
                  className="h-10 w-full"
                  disabled={isPreviewing || !activeLocId}
                  onClick={() => void handlePreview()}
                >
                  {isPreviewing ? (
                    <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
                  ) : (
                    <Calculator className="h-4 w-4" aria-hidden="true" />
                  )}
                  <span>Tính số liệu hệ thống</span>
                </Button>
              </div>
            </div>

            {preview ? (
              <div className="space-y-2.5">
                <div className="flex items-start gap-2 rounded-lg border border-border bg-neutral/80 px-3 py-2 text-[11px] text-text-secondary">
                  <Info className="mt-0.5 h-3.5 w-3.5 shrink-0 text-primary" aria-hidden="true" />
                  <span>
                    {preview.reconciliation_scope_note_vi ||
                      "Phạm vi chốt doanh thu và khai báo thực thu cuối ngày."}
                    {preview.pos_orders_count && preview.pos_orders_count > 0
                      ? ` Tham chiếu đơn tại quầy: Tiền mặt ${formatVndStr(preview.pos_cash_revenue_vnd)} · Phi tiền mặt ${formatVndStr(preview.pos_non_cash_revenue_vnd)}.`
                      : ""}
                  </span>
                </div>
                <div className="grid grid-cols-2 gap-3 rounded-xl border border-primary/25 bg-primary-soft/40 p-4 text-xs sm:grid-cols-3 lg:grid-cols-6">
                <div>
                  <p className="text-text-muted">Số đơn hàng</p>
                  <p className="mt-1 text-sm font-bold tabular-nums text-on-surface">
                    {formatNumberVi(preview.system_orders_count)}
                  </p>
                </div>
                <div>
                  <p className="text-text-muted">Doanh thu gộp</p>
                  <p className="mt-1 text-sm font-bold tabular-nums text-on-surface">
                    {formatVndStr(preview.system_gross_revenue_vnd)}
                  </p>
                </div>
                <div>
                  <p className="text-text-muted">Khách trả hàng</p>
                  <p className="mt-1 text-sm font-bold tabular-nums text-warning-text">
                    {formatVndStr(preview.system_returns_amount_vnd)}
                  </p>
                </div>
                <div>
                  <p className="text-text-muted">Doanh thu thuần</p>
                  <p className="mt-1 text-sm font-bold tabular-nums text-primary">
                    {formatVndStr(preview.system_net_revenue_vnd)}
                  </p>
                </div>
                <div>
                  <p className="text-text-muted">Giá vốn ghi nhận</p>
                  <p className="mt-1 text-sm font-bold tabular-nums text-on-surface">
                    {formatVndStr(preview.system_cogs_vnd)}
                  </p>
                </div>
                <div>
                  <p className="text-text-muted">Lợi nhuận gộp</p>
                  <p className="mt-1 text-sm font-bold tabular-nums text-success-text">
                    {formatVndStr(preview.system_gross_profit_vnd)}
                  </p>
                </div>
              </div>
              </div>
            ) : null}

            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
              <div className="space-y-1">
                <label
                  htmlFor="closing-cash-input"
                  className="block text-xs font-semibold text-on-surface"
                >
                  Tiền mặt thực thu tại quầy (VND)
                </label>
                <input
                  id="closing-cash-input"
                  type="number"
                  min={0}
                  step={1000}
                  value={declaredCash}
                  onChange={(e) => setDeclaredCash(e.target.value)}
                  placeholder="Ví dụ: 12500000"
                  className="h-10 w-full rounded-lg border border-border-strong bg-surface px-3 text-sm tabular-nums text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                />
              </div>
              <div className="space-y-1">
                <label
                  htmlFor="closing-transfer-input"
                  className="block text-xs font-semibold text-on-surface"
                >
                  Chuyển khoản / Thẻ thực nhận (VND)
                </label>
                <input
                  id="closing-transfer-input"
                  type="number"
                  min={0}
                  step={1000}
                  value={declaredTransfer}
                  onChange={(e) => setDeclaredTransfer(e.target.value)}
                  placeholder="Ví dụ: 8400000"
                  className="h-10 w-full rounded-lg border border-border-strong bg-surface px-3 text-sm tabular-nums text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                />
              </div>
            </div>

            {liveVariance !== null ? (
              <div
                className={cn(
                  "flex items-center justify-between rounded-lg border px-3.5 py-2.5 text-xs",
                  liveVariance === 0
                    ? "border-success-border bg-success-bg/70 text-success-text"
                    : "border-warning-border bg-warning-bg text-warning-text",
                )}
              >
                <span>Chênh lệch dự kiến (Thực thu − Doanh thu thuần hệ thống):</span>
                <strong className="tabular-nums">
                  {liveVariance > 0 ? "+" : ""}
                  {formatCurrencyVnd(liveVariance)}
                </strong>
              </div>
            ) : null}

            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
              <div className="space-y-1">
                <label
                  htmlFor="closing-variance-note"
                  className="block text-xs font-semibold text-on-surface"
                >
                  Giải trình chênh lệch (nếu có)
                </label>
                <input
                  id="closing-variance-note"
                  type="text"
                  maxLength={500}
                  value={varianceNote}
                  onChange={(e) => setVarianceNote(e.target.value)}
                  placeholder="Ví dụ: Chi tiền mặt mua đá lạnh/túi đựng..."
                  className="h-10 w-full rounded-lg border border-border-strong bg-surface px-3 text-sm text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                />
              </div>
              <div className="space-y-1">
                <label
                  htmlFor="closing-ops-note"
                  className="block text-xs font-semibold text-on-surface"
                >
                  Ghi chú vận hành cuối ngày
                </label>
                <input
                  id="closing-ops-note"
                  type="text"
                  maxLength={2000}
                  value={opsNotes}
                  onChange={(e) => setOpsNotes(e.target.value)}
                  placeholder="Tình hình khách hàng, hàng hóa tồn quầy..."
                  className="h-10 w-full rounded-lg border border-border-strong bg-surface px-3 text-sm text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                />
              </div>
            </div>

            <div className="flex flex-wrap justify-end gap-2">
              <Button
                type="button"
                variant="outline"
                size="md"
                disabled={isSubmitting}
                onClick={() => void handleSubmitClosing(false)}
              >
                Lưu nháp
              </Button>
              <Button
                type="button"
                variant="primary"
                size="md"
                disabled={isSubmitting}
                onClick={() => void handleSubmitClosing(true)}
              >
                {isSubmitting ? (
                  <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
                ) : (
                  <Send className="h-4 w-4" aria-hidden="true" />
                )}
                <span>Gửi chốt sổ lên Tổng công ty</span>
              </Button>
            </div>
          </CardContent>
        </Card>
      ) : null}

      {/* Closing History & Admin Reconciliation Queue */}
      <Card>
        <CardHeader>
          <CardTitle className="text-base">
            {canReview
              ? "Danh sách phiếu chốt sổ cần đối soát toàn chuỗi"
              : "Lịch sử phiếu chốt sổ của chi nhánh"}
          </CardTitle>
        </CardHeader>
        <CardContent>
          {status === "loading" ? (
            <div className="space-y-2.5">
              <Skeleton className="h-16 rounded-xl" />
              <Skeleton className="h-16 rounded-xl" />
            </div>
          ) : !data || data.items.length === 0 ? (
            <div className="rounded-xl border border-dashed border-border bg-neutral p-6 text-center text-xs text-text-secondary">
              Chưa có phiếu chốt sổ nào được gửi trong phạm vi này.
            </div>
          ) : (
            <div className="space-y-3">
              {data.items.map((item) => {
                const varVal = parseVndAmount(item.variance_vnd) ?? 0;
                const isBusy = reviewingId === item.closing_id;
                return (
                  <div
                    key={item.closing_id}
                    className="space-y-3 rounded-xl border border-border bg-surface p-4 text-xs"
                  >
                    <div className="flex flex-wrap items-start justify-between gap-2">
                      <div>
                        <div className="flex flex-wrap items-center gap-2">
                          <span className="text-sm font-semibold text-on-surface">
                            {item.location_name}
                          </span>
                          <span className="text-text-muted">
                            · Ngày {formatDateVi(item.closing_date)}
                          </span>
                          <Badge variant={getClosingStatusBadgeVariant(item.status)}>
                            {CLOSING_STATUS_LABELS[item.status]}
                          </Badge>
                          {item.revision_number && item.revision_number > 1 ? (
                            <Badge variant="neutral">Lần #{item.revision_number}</Badge>
                          ) : null}
                          {canUseMessages ? (
                            <Button
                              type="button"
                              size="sm"
                              variant="outline"
                              className="h-7 px-2 text-[11px]"
                              disabled={openingThreadId === item.closing_id}
                              onClick={() => void handleOpenClosingThread(item)}
                            >
                              {openingThreadId === item.closing_id ? (
                                <Loader2 className="h-3 w-3 animate-spin" aria-hidden="true" />
                              ) : (
                                <MessageSquare className="h-3 w-3 text-primary" aria-hidden="true" />
                              )}
                              <span>Trao đổi</span>
                            </Button>
                          ) : null}
                        </div>
                        <p className="mt-1 text-[11px] text-text-muted">
                          {item.submitted_by_display_name
                            ? `Người gửi: ${item.submitted_by_display_name}`
                            : "Bản nháp chưa gửi"}
                          {item.submitted_at
                            ? ` · ${formatDateTimeVi(item.submitted_at)}`
                            : ""}
                          {item.reviewed_by_display_name
                            ? ` · Đối soát bởi: ${item.reviewed_by_display_name}`
                            : ""}
                        </p>
                      </div>
                      <div className="flex flex-wrap gap-4 tabular-nums">
                        <div>
                          <span className="block text-[11px] text-text-muted">
                            Doanh thu thuần
                          </span>
                          <strong className="text-on-surface">
                            {formatVndStr(item.system_net_revenue_vnd)}
                          </strong>
                        </div>
                        {item.cost_visibility === "VISIBLE" ? (
                          <div>
                            <span className="block text-[11px] text-text-muted">
                              Lợi nhuận gộp
                            </span>
                            <strong className="text-success-text">
                              {formatVndStr(item.system_gross_profit_vnd)}
                            </strong>
                          </div>
                        ) : null}
                        <div>
                          <span className="block text-[11px] text-text-muted">
                            Tiền mặt + Chuyển khoản
                          </span>
                          <strong className="text-on-surface">
                            {formatVndStr(item.declared_cash_vnd)} +{" "}
                            {formatVndStr(item.declared_transfer_vnd)}
                          </strong>
                        </div>
                        <div>
                          <span className="block text-[11px] text-text-muted">
                            Chênh lệch
                          </span>
                          <strong
                            className={
                              varVal === 0 ? "text-success-text" : "text-danger-text"
                            }
                          >
                            {varVal > 0 ? "+" : ""}
                            {formatCurrencyVnd(varVal)}
                          </strong>
                        </div>
                      </div>
                    </div>

                    {item.variance_note || item.operational_notes || item.review_note ? (
                      <div className="space-y-1 rounded-lg bg-neutral/80 p-2.5 text-[11px] text-text-secondary">
                        {item.variance_note ? (
                          <p>
                            <strong>Giải trình chênh lệch:</strong> {item.variance_note}
                          </p>
                        ) : null}
                        {item.operational_notes ? (
                          <p>
                            <strong>Ghi chú vận hành:</strong> {item.operational_notes}
                          </p>
                        ) : null}
                        {item.review_note ? (
                          <p className="text-on-surface">
                            <strong>Phản hồi Tổng công ty:</strong> {item.review_note}
                          </p>
                        ) : null}
                      </div>
                    ) : null}

                    {item.events && item.events.length > 0 ? (
                      <div className="space-y-1 rounded-lg border border-border/70 bg-surface-subtle/40 px-3 py-2 text-[11px] text-text-secondary">
                        <p className="flex items-center gap-1.5 font-semibold text-on-surface">
                          <History className="h-3 w-3 text-primary" aria-hidden="true" />
                          <span>Lịch sử thao tác &amp; giải trình ({item.events.length})</span>
                        </p>
                        <ul className="space-y-1">
                          {item.events.slice(0, 5).map((ev) => (
                            <li key={ev.event_id} className="flex flex-wrap items-center gap-x-2">
                              <span className="font-medium text-on-surface">
                                {ev.actor_display_name ?? "Hệ thống"}
                              </span>
                              <span>· {ev.to_status} (lần #{ev.revision_number})</span>
                              <span className="text-text-muted">
                                · {formatDateTimeVi(ev.created_at)}
                              </span>
                              {ev.note ? <span className="italic">— {ev.note}</span> : null}
                            </li>
                          ))}
                        </ul>
                      </div>
                    ) : null}

                    {canReview &&
                    (item.status === "SUBMITTED" ||
                      item.status === "DISCREPANCY_FLAGGED") ? (
                      <div className="flex flex-col gap-2 border-t border-border pt-3 sm:flex-row sm:items-center">
                        <input
                          type="text"
                          value={reviewNoteMap[item.closing_id] ?? ""}
                          onChange={(e) =>
                            setReviewNoteMap((prev) => ({
                              ...prev,
                              [item.closing_id]: e.target.value,
                            }))
                          }
                          placeholder="Ghi chú đối soát (bắt buộc nếu gắn cờ chênh lệch)..."
                          className="h-9 flex-1 rounded-lg border border-border-strong bg-surface px-3 text-xs text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                        />
                        <div className="flex items-center gap-2">
                          <Button
                            type="button"
                            size="sm"
                            variant="primary"
                            disabled={isBusy}
                            onClick={() => void handleAdminReview(item, "VERIFIED")}
                          >
                            <CheckCircle2 className="h-3.5 w-3.5" aria-hidden="true" />
                            <span>Xác nhận khớp</span>
                          </Button>
                          <Button
                            type="button"
                            size="sm"
                            variant="outline"
                            disabled={isBusy}
                            className="border-danger-border text-danger-text hover:bg-danger-bg"
                            onClick={() =>
                              void handleAdminReview(item, "DISCREPANCY_FLAGGED")
                            }
                          >
                            <Flag className="h-3.5 w-3.5" aria-hidden="true" />
                            <span>Gắn cờ chênh lệch</span>
                          </Button>
                        </div>
                      </div>
                    ) : null}
                  </div>
                );
              })}
            </div>
          )}
        </CardContent>
      </Card>
    </div>
  );
}

// ---------------------------------------------------------------------------
// 2. Two-Level Operational Requests Panel (Branch Propose + Admin Approve)
// ---------------------------------------------------------------------------

export interface BranchRequestsPanelProps {
  user: AuthUserPublic;
  canCreate: boolean;
  canApprove: boolean;
  availableBranches?: readonly AssignedLocationSummary[];
}

export function BranchRequestsPanel({
  user,
  canCreate,
  canApprove,
  availableBranches,
}: BranchRequestsPanelProps) {
  const router = useRouter();
  const canUseMessages = user.permissions.includes("messages:use");
  const [priorityLevel, setPriorityLevel] = useState<BranchRequestPriority>("MEDIUM");
  const [openingReqThreadId, setOpeningReqThreadId] = useState<string | null>(null);
  const [execBusyId, setExecBusyId] = useState<string | null>(null);
  const [execDocRefMap, setExecDocRefMap] = useState<Record<string, string>>({});
  const [execNoteMap, setExecNoteMap] = useState<Record<string, string>>({});

  const handleOpenRequestThread = async (item: BranchOperationalRequestItem) => {
    setOpeningReqThreadId(item.request_id);
    try {
      const conv = await openWorkThread({
        work_entity_type: "BRANCH_REQUEST",
        work_entity_id: item.request_id,
        title: item.title,
      });
      router.push(`/messages?conversation=${encodeURIComponent(conv.conversation_id)}`);
    } catch (err) {
      setErrorMsg(formatUserFacingError(err, "Không thể mở hội thoại cho đề xuất."));
    } finally {
      setOpeningReqThreadId(null);
    }
  };

  const handleUpdateExecution = async (
    item: BranchOperationalRequestItem,
    nextStatus: "IN_PROGRESS" | "COMPLETED" | "VERIFIED_OUTCOME",
  ) => {
    setExecBusyId(item.request_id);
    setErrorMsg("");
    setNoticeMsg("");
    try {
      await updateBranchRequestExecution(item.request_id, {
        execution_status: nextStatus,
        execution_doc_ref: (execDocRefMap[item.request_id] ?? "").trim() || null,
        execution_note: (execNoteMap[item.request_id] ?? "").trim() || null,
      });
      setNoticeMsg(
        `Đã cập nhật tiến độ thực hiện đề xuất "${item.title}": ${BRANCH_REQUEST_EXECUTION_LABELS[nextStatus]}.`,
      );
      await loadRequests();
    } catch (err) {
      setErrorMsg(formatUserFacingError(err, "Không thể cập nhật tiến độ thực hiện."));
    } finally {
      setExecBusyId(null);
    }
  };
  const branches = useMemo(
    () =>
      availableBranches && availableBranches.length > 0
        ? availableBranches
        : user.assigned_locations ?? [],
    [availableBranches, user.assigned_locations],
  );

  const [status, setStatus] = useState<"loading" | "success" | "error">("loading");
  const [data, setData] = useState<BranchOperationalRequestListResponse | null>(null);
  const [errorMsg, setErrorMsg] = useState("");
  const [noticeMsg, setNoticeMsg] = useState("");

  // Create form state
  const [selectedLocId, setSelectedLocId] = useState<string>(
    branches[0]?.location_id ?? "",
  );
  const [requestType, setRequestType] = useState<BranchRequestType>(
    "LOCAL_PRICE_CHANGE",
  );
  const [title, setTitle] = useState("");
  const [reasonVi, setReasonVi] = useState("");
  const [requestedQty, setRequestedQty] = useState("20");
  const [products, setProducts] = useState<ProductSummaryItem[]>([]);
  const [selectedProductId, setSelectedProductId] = useState("");
  const [proposedPrice, setProposedPrice] = useState("");
  const [effectiveFrom, setEffectiveFrom] = useState(todayIsoLocal);
  const [isCreating, setIsCreating] = useState(false);

  // Admin decision state
  const [decidingId, setDecidingId] = useState<string | null>(null);
  const [decisionNoteMap, setDecisionNoteMap] = useState<Record<string, string>>({});

  const activeReqLocId = selectedLocId || branches[0]?.location_id || "";

  const loadRequests = useCallback(async (signal?: AbortSignal) => {
    setStatus("loading");
    setErrorMsg("");
    try {
      const res = await fetchBranchRequests({}, signal);
      setData(res);
      setStatus("success");
    } catch (err) {
      if (err instanceof DOMException && err.name === "AbortError") {
        return;
      }
      setErrorMsg(
        formatUserFacingError(err, "Không thể tải danh sách đề xuất vận hành."),
      );
      setStatus("error");
    }
  }, []);

  useEffect(() => {
    const controller = new AbortController();
    const timer = window.setTimeout(() => {
      void loadRequests(controller.signal);
    }, 0);
    return () => {
      window.clearTimeout(timer);
      controller.abort();
    };
  }, [loadRequests]);

  useEffect(() => {
    if (!canCreate) {
      return;
    }
    const controller = new AbortController();
    fetchProducts({ pageSize: 100 }, controller.signal)
      .then((res) => {
        setProducts(res.items);
        if (res.items[0] && !selectedProductId) {
          setSelectedProductId(res.items[0].external_product_id);
        }
      })
      .catch(() => {
        // Non-blocking catalog lookup
      });
    return () => controller.abort();
  }, [canCreate, selectedProductId]);

  const selectedProduct = useMemo(
    () =>
      products.find((p) => p.external_product_id === selectedProductId) ?? null,
    [products, selectedProductId],
  );

  const livePricePreview = useMemo(() => {
    if (requestType !== "LOCAL_PRICE_CHANGE" || !selectedProduct) {
      return null;
    }
    const propNum = parseVndAmount(proposedPrice);
    const costNum = parseVndAmount(selectedProduct.cost_price);
    return computeProjectedMargin(propNum, costNum);
  }, [proposedPrice, requestType, selectedProduct]);

  const handleCreateRequest = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (!activeReqLocId) {
      setErrorMsg("Vui lòng chọn chi nhánh gửi đề xuất.");
      return;
    }
    if (title.trim().length < 3 || reasonVi.trim().length < 5) {
      setErrorMsg("Vui lòng nhập tiêu đề (tối thiểu 3 ký tự) và lý do rõ ràng (tối thiểu 5 ký tự).");
      return;
    }

    const payload: Record<string, unknown> = {};
    if (requestType === "LOCAL_PRICE_CHANGE") {
      const priceNum = parseVndAmount(proposedPrice);
      if (!selectedProductId || priceNum === null || priceNum < 0) {
        setErrorMsg("Vui lòng chọn sản phẩm và nhập mức giá bán cục bộ hợp lệ.");
        return;
      }
      payload.product_id = selectedProductId;
      payload.proposed_selling_price = String(Math.round(priceNum));
      payload.effective_from = effectiveFrom;
    } else if (
      requestType === "REPLENISHMENT_REQUEST" ||
      requestType === "STOCK_TRANSFER_REQUEST" ||
      requestType === "EXPIRY_DAMAGE_HANDLING"
    ) {
      const qtyNum = Number(requestedQty);
      if (!Number.isInteger(qtyNum) || qtyNum <= 0) {
        setErrorMsg("Số lượng đề xuất phải là số nguyên dương.");
        return;
      }
      payload.requested_quantity = qtyNum;
      if (selectedProductId) {
        payload.product_id = selectedProductId;
      }
    }

    setIsCreating(true);
    setErrorMsg("");
    setNoticeMsg("");
    try {
      await createBranchRequest({
        location_id: activeReqLocId,
        request_type: requestType,
        title: title.trim(),
        reason_vi: reasonVi.trim(),
        priority_level: priorityLevel,
        product_id: selectedProductId || null,
        payload,
      });
      setTitle("");
      setReasonVi("");
      setProposedPrice("");
      setNoticeMsg("Đã gửi đề xuất lên Tổng công ty chờ phê duyệt.");
      await loadRequests();
    } catch (err) {
      setErrorMsg(formatUserFacingError(err, "Không thể gửi đề xuất vận hành."));
    } finally {
      setIsCreating(false);
    }
  };

  const handleDecide = async (
    item: BranchOperationalRequestItem,
    decision: "APPROVED" | "REJECTED",
  ) => {
    const note = (decisionNoteMap[item.request_id] ?? "").trim();
    if (decision === "REJECTED" && note.length < 3) {
      setErrorMsg("Vui lòng nhập lý do từ chối (tối thiểu 3 ký tự).");
      return;
    }
    setDecidingId(item.request_id);
    setErrorMsg("");
    setNoticeMsg("");
    try {
      await decideBranchRequest(item.request_id, {
        decision,
        decision_note: note || null,
      });
      setNoticeMsg(
        decision === "APPROVED"
          ? `Đã phê duyệt đề xuất "${item.title}" của ${item.location_name}.`
          : `Đã từ chối đề xuất "${item.title}" của ${item.location_name}.`,
      );
      await loadRequests();
    } catch (err) {
      setErrorMsg(formatUserFacingError(err, "Không thể xử lý phê duyệt đề xuất."));
    } finally {
      setDecidingId(null);
    }
  };

  return (
    <div className="space-y-5">
      {errorMsg ? (
        <div
          role="alert"
          className="flex items-start gap-2 rounded-xl border border-danger-border bg-danger-bg px-4 py-3 text-xs text-danger-text"
        >
          <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
          <span>{errorMsg}</span>
        </div>
      ) : null}

      {noticeMsg ? (
        <div
          role="status"
          className="flex items-center gap-2 rounded-xl border border-success-border bg-success-bg px-4 py-3 text-xs text-success-text"
        >
          <CheckCircle2 className="h-4 w-4 shrink-0" aria-hidden="true" />
          <span>{noticeMsg}</span>
        </div>
      ) : null}

      {/* Summary counters */}
      {data ? (
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
          <Card>
            <CardContent className="p-4">
              <p className="text-xs text-text-muted">Đang chờ Tổng công ty duyệt</p>
              <p className="mt-1 text-2xl font-bold tabular-nums text-warning-text">
                {formatNumberVi(data.pending_count)}
              </p>
            </CardContent>
          </Card>
          <Card>
            <CardContent className="p-4">
              <p className="text-xs text-text-muted">Đã phê duyệt</p>
              <p className="mt-1 text-2xl font-bold tabular-nums text-success-text">
                {formatNumberVi(data.approved_count)}
              </p>
            </CardContent>
          </Card>
          <Card>
            <CardContent className="p-4">
              <p className="text-xs text-text-muted">Đã từ chối</p>
              <p className="mt-1 text-2xl font-bold tabular-nums text-text-secondary">
                {formatNumberVi(data.rejected_count)}
              </p>
            </CardContent>
          </Card>
        </div>
      ) : null}

      {/* Branch Manager Create Proposal Form */}
      {canCreate ? (
        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2 text-base">
              <FilePlus2 className="h-4 w-4 text-primary" aria-hidden="true" />
              <span>Lập đề xuất gửi Tổng công ty</span>
            </CardTitle>
            <p className="mt-1 text-xs text-text-secondary">
              Mọi thay đổi giá bán cục bộ, yêu cầu nhập hàng hoặc điều chuyển kho từ chi nhánh đều đi qua quy trình 2 cấp minh bạch.
            </p>
          </CardHeader>
          <CardContent>
            <form onSubmit={(e) => void handleCreateRequest(e)} className="space-y-4">
              <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                <div className="space-y-1">
                  <label
                    htmlFor="req-loc-select"
                    className="block text-xs font-semibold text-on-surface"
                  >
                    Chi nhánh gửi đề xuất
                  </label>
                  <select
                    id="req-loc-select"
                    value={activeReqLocId}
                    onChange={(e) => setSelectedLocId(e.target.value)}
                    className="h-10 w-full rounded-lg border border-border-strong bg-surface px-3 text-sm text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                  >
                    {branches.map((b) => (
                      <option key={b.location_id} value={b.location_id}>
                        {b.location_name}
                      </option>
                    ))}
                  </select>
                </div>
                <div className="space-y-1">
                  <label
                    htmlFor="req-type-select"
                    className="block text-xs font-semibold text-on-surface"
                  >
                    Loại đề xuất
                  </label>
                  <select
                    id="req-type-select"
                    value={requestType}
                    onChange={(e) =>
                      setRequestType(e.target.value as BranchRequestType)
                    }
                    className="h-10 w-full rounded-lg border border-border-strong bg-surface px-3 text-sm text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                  >
                    {BRANCH_REQUEST_TYPE_OPTIONS.map((opt) => (
                      <option key={opt.value} value={opt.value}>
                        {opt.label}
                      </option>
                    ))}
                  </select>
                </div>
              </div>

              <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                <div className="space-y-1">
                  <label
                    htmlFor="req-title-input"
                    className="block text-xs font-semibold text-on-surface"
                  >
                    Tiêu đề đề xuất
                  </label>
                  <input
                    id="req-title-input"
                    type="text"
                    required
                    maxLength={160}
                    value={title}
                    onChange={(e) => setTitle(e.target.value)}
                    placeholder="Ví dụ: Đề xuất điều chỉnh giá bán cuối tuần cho nhóm đồ uống"
                    className="h-10 w-full rounded-lg border border-border-strong bg-surface px-3 text-sm text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                  />
                </div>
                <div className="space-y-1">
                  <label
                    htmlFor="req-reason-input"
                    className="block text-xs font-semibold text-on-surface"
                  >
                    Lý do và căn cứ thực tế
                  </label>
                  <input
                    id="req-reason-input"
                    type="text"
                    required
                    maxLength={1500}
                    value={reasonVi}
                    onChange={(e) => setReasonVi(e.target.value)}
                    placeholder="Nêu rõ tình hình bán hàng hoặc tồn kho tại cửa hàng..."
                    className="h-10 w-full rounded-lg border border-border-strong bg-surface px-3 text-sm text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                  />
                </div>
              </div>

              {requestType === "LOCAL_PRICE_CHANGE" ? (
                <div className="space-y-3 rounded-xl border border-border bg-neutral/60 p-4">
                  <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
                    <div className="space-y-1">
                      <label
                        htmlFor="req-price-product"
                        className="block text-xs font-semibold text-on-surface"
                      >
                        Sản phẩm áp dụng
                      </label>
                      <select
                        id="req-price-product"
                        value={selectedProductId}
                        onChange={(e) => setSelectedProductId(e.target.value)}
                        className="h-10 w-full rounded-lg border border-border-strong bg-surface px-3 text-xs text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                      >
                        {products.map((p) => (
                          <option
                            key={p.external_product_id}
                            value={p.external_product_id}
                          >
                            {p.product_name} ({p.external_product_id})
                          </option>
                        ))}
                      </select>
                    </div>
                    <div className="space-y-1">
                      <label
                        htmlFor="req-proposed-price"
                        className="block text-xs font-semibold text-on-surface"
                      >
                        Giá bán cục bộ đề xuất (VND)
                      </label>
                      <input
                        id="req-proposed-price"
                        type="number"
                        min={0}
                        step={500}
                        value={proposedPrice}
                        onChange={(e) => setProposedPrice(e.target.value)}
                        placeholder="Nhập mức giá mới"
                        className="h-10 w-full rounded-lg border border-border-strong bg-surface px-3 text-sm tabular-nums text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                      />
                    </div>
                    <div className="space-y-1">
                      <label
                        htmlFor="req-effective-from"
                        className="block text-xs font-semibold text-on-surface"
                      >
                        Ngày bắt đầu hiệu lực
                      </label>
                      <input
                        id="req-effective-from"
                        type="date"
                        value={effectiveFrom}
                        onChange={(e) => setEffectiveFrom(e.target.value)}
                        className="h-10 w-full rounded-lg border border-border-strong bg-surface px-3 text-sm text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                      />
                    </div>
                  </div>

                  {selectedProduct ? (
                    <div className="flex flex-wrap items-center gap-4 rounded-lg border border-border bg-surface px-3.5 py-2.5 text-xs">
                      <span>
                        Giá bán hiện tại:{" "}
                        <strong className="tabular-nums">
                          {formatVndStr(selectedProduct.selling_price)}
                        </strong>
                      </span>
                      <span>
                        Giá vốn tham chiếu:{" "}
                        <strong className="tabular-nums">
                          {formatVndStr(selectedProduct.cost_price)}
                        </strong>
                      </span>
                      {livePricePreview ? (
                        <span
                          className={cn(
                            "font-semibold tabular-nums",
                            livePricePreview.isLoss
                              ? "text-danger-text"
                              : "text-success-text",
                          )}
                        >
                          Biên lợi nhuận dự kiến:{" "}
                          {livePricePreview.marginPct !== null
                            ? formatPercentVi(livePricePreview.marginPct)
                            : "Chưa xác định"}{" "}
                          ({livePricePreview.unitProfit >= 0 ? "+" : ""}
                          {formatCurrencyVnd(livePricePreview.unitProfit)}/đơn vị)
                          {livePricePreview.isLoss ? " · Cảnh báo bán dưới giá vốn" : ""}
                        </span>
                      ) : null}
                    </div>
                  ) : null}
                </div>
              ) : requestType === "REPLENISHMENT_REQUEST" ||
                requestType === "STOCK_TRANSFER_REQUEST" ||
                requestType === "EXPIRY_DAMAGE_HANDLING" ? (
                <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
                  <div className="space-y-1">
                    <label
                      htmlFor="req-priority-select"
                      className="block text-xs font-semibold text-on-surface"
                    >
                      Mức ưu tiên
                    </label>
                    <select
                      id="req-priority-select"
                      value={priorityLevel}
                      onChange={(e) =>
                        setPriorityLevel(e.target.value as BranchRequestPriority)
                      }
                      className="h-10 w-full rounded-lg border border-border-strong bg-surface px-3 text-xs text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                    >
                      {(["LOW", "MEDIUM", "HIGH", "URGENT"] as const).map((p) => (
                        <option key={p} value={p}>
                          {BRANCH_REQUEST_PRIORITY_LABELS[p]}
                        </option>
                      ))}
                    </select>
                  </div>
                  <div className="space-y-1">
                    <label
                      htmlFor="req-stock-product"
                      className="block text-xs font-semibold text-on-surface"
                    >
                      Mặt hàng cần bổ sung / điều chuyển
                    </label>
                    <select
                      id="req-stock-product"
                      value={selectedProductId}
                      onChange={(e) => setSelectedProductId(e.target.value)}
                      className="h-10 w-full rounded-lg border border-border-strong bg-surface px-3 text-xs text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                    >
                      <option value="">Không chọn mặt hàng cụ thể</option>
                      {products.map((p) => (
                        <option
                          key={p.external_product_id}
                          value={p.external_product_id}
                        >
                          {p.product_name} ({p.external_product_id})
                        </option>
                      ))}
                    </select>
                  </div>
                  <div className="space-y-1">
                    <label
                      htmlFor="req-qty-input"
                      className="block text-xs font-semibold text-on-surface"
                    >
                      Số lượng đề xuất
                    </label>
                    <input
                      id="req-qty-input"
                      type="number"
                      min={1}
                      max={1000000}
                      value={requestedQty}
                      onChange={(e) => setRequestedQty(e.target.value)}
                      className="h-10 w-full rounded-lg border border-border-strong bg-surface px-3 text-sm tabular-nums text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                    />
                  </div>
                </div>
              ) : null}

              <div className="flex justify-end">
                <Button type="submit" variant="primary" size="md" disabled={isCreating}>
                  {isCreating ? (
                    <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
                  ) : (
                    <Send className="h-4 w-4" aria-hidden="true" />
                  )}
                  <span>Gửi đề xuất phê duyệt</span>
                </Button>
              </div>
            </form>
          </CardContent>
        </Card>
      ) : null}

      {/* Requests Queue / History */}
      <Card>
        <CardHeader className="flex flex-row items-center justify-between gap-2">
          <CardTitle className="text-base">
            {canApprove
              ? "Hàng đợi phê duyệt đề xuất từ các chi nhánh"
              : "Danh sách đề xuất đã gửi Tổng công ty"}
          </CardTitle>
          <Button
            type="button"
            variant="outline"
            size="sm"
            onClick={() => void loadRequests()}
          >
            <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />
            <span>Làm mới</span>
          </Button>
        </CardHeader>
        <CardContent>
          {status === "loading" ? (
            <div className="space-y-2.5">
              <Skeleton className="h-20 rounded-xl" />
              <Skeleton className="h-20 rounded-xl" />
            </div>
          ) : !data || data.items.length === 0 ? (
            <div className="rounded-xl border border-dashed border-border bg-neutral p-6 text-center text-xs text-text-secondary">
              Chưa có đề xuất vận hành nào trong danh sách.
            </div>
          ) : (
            <div className="space-y-3">
              {data.items.map((item) => {
                const isBusy = decidingId === item.request_id;
                const p = item.payload;
                const prodName =
                  typeof p.product_name === "string" ? p.product_name : null;
                const propPrice =
                  typeof p.proposed_selling_price === "string"
                    ? p.proposed_selling_price
                    : null;
                const propMargin =
                  typeof p.proposed_margin_pct === "number"
                    ? p.proposed_margin_pct
                    : null;
                const reqQty =
                  typeof p.requested_quantity === "number"
                    ? p.requested_quantity
                    : null;

                return (
                  <div
                    key={item.request_id}
                    className="space-y-3 rounded-xl border border-border bg-surface p-4 text-xs"
                  >
                    <div className="flex flex-wrap items-start justify-between gap-2">
                      <div className="space-y-1">
                        <div className="flex flex-wrap items-center gap-2">
                          <span className="text-sm font-semibold text-on-surface">
                            {item.title}
                          </span>
                          <Badge variant="neutral">
                            {getBranchRequestTypeLabel(item.request_type)}
                          </Badge>
                          <Badge
                            variant={getBranchRequestStatusVariant(item.status)}
                          >
                            {BRANCH_REQUEST_STATUS_LABELS[item.status]}
                          </Badge>
                          {item.priority_level && item.priority_level !== "MEDIUM" ? (
                            <Badge
                              variant={
                                item.priority_level === "URGENT"
                                  ? "danger"
                                  : item.priority_level === "HIGH"
                                    ? "warning"
                                    : "neutral"
                              }
                            >
                              Ưu tiên: {BRANCH_REQUEST_PRIORITY_LABELS[item.priority_level]}
                            </Badge>
                          ) : null}
                          {item.status === "APPROVED" &&
                          item.execution_status &&
                          item.execution_status !== "NOT_APPLICABLE" ? (
                            <Badge variant="teal">
                              Thực hiện: {BRANCH_REQUEST_EXECUTION_LABELS[item.execution_status]}
                            </Badge>
                          ) : null}
                          {canUseMessages ? (
                            <Button
                              type="button"
                              size="sm"
                              variant="outline"
                              className="h-7 px-2 text-[11px]"
                              disabled={openingReqThreadId === item.request_id}
                              onClick={() => void handleOpenRequestThread(item)}
                            >
                              {openingReqThreadId === item.request_id ? (
                                <Loader2 className="h-3 w-3 animate-spin" aria-hidden="true" />
                              ) : (
                                <MessageSquare className="h-3 w-3 text-primary" aria-hidden="true" />
                              )}
                              <span>Trao đổi</span>
                            </Button>
                          ) : null}
                        </div>
                        <p className="text-text-secondary">{item.reason_vi}</p>
                        <p className="text-[11px] text-text-muted">
                          Chi nhánh: <strong>{item.location_name}</strong>
                          {item.requested_by_display_name
                            ? ` · Người gửi: ${item.requested_by_display_name}`
                            : ""}
                          {` · ${formatDateTimeVi(item.created_at)}`}
                        </p>
                      </div>
                    </div>

                    {prodName || propPrice || reqQty !== null ? (
                      <div className="flex flex-wrap gap-4 rounded-lg bg-neutral/80 px-3 py-2 text-[11px] text-on-surface">
                        {prodName ? (
                          <span>
                            Sản phẩm: <strong>{prodName}</strong>
                          </span>
                        ) : null}
                        {propPrice ? (
                          <span className="tabular-nums">
                            Giá bán cục bộ đề xuất:{" "}
                            <strong>{formatVndStr(propPrice)}</strong>
                          </span>
                        ) : null}
                        {propMargin !== null ? (
                          <span className="tabular-nums">
                            Biên lợi nhuận dự kiến:{" "}
                            <strong
                              className={
                                propMargin < 0
                                  ? "text-danger-text"
                                  : "text-success-text"
                              }
                            >
                              {formatPercentVi(propMargin)}
                            </strong>
                          </span>
                        ) : null}
                        {reqQty !== null ? (
                          <span className="tabular-nums">
                            Số lượng đề xuất:{" "}
                            <strong>{formatNumberVi(reqQty)}</strong>
                          </span>
                        ) : null}
                      </div>
                    ) : null}

                    {item.decision_note ? (
                      <p className="rounded-lg bg-neutral/60 px-3 py-2 text-[11px] text-text-secondary">
                        <strong>Phản hồi phê duyệt ({item.decided_by_display_name ?? "Quản trị"}):</strong>{" "}
                        {item.decision_note}
                      </p>
                    ) : null}

                    {item.status === "APPROVED" &&
                    item.execution_status &&
                    item.execution_status !== "NOT_APPLICABLE" ? (
                      <div className="space-y-2 rounded-lg border border-border bg-neutral/40 p-3 text-[11px]">
                        <div className="flex flex-wrap items-center justify-between gap-2">
                          <span className="font-semibold text-on-surface">
                            Theo dõi thực hiện chứng từ (tách riêng với bước phê duyệt):{" "}
                            <span className="text-primary">
                              {BRANCH_REQUEST_EXECUTION_LABELS[item.execution_status]}
                            </span>
                          </span>
                          {item.execution_doc_ref ? (
                            <span className="font-mono text-text-secondary">
                              Chứng từ: {item.execution_doc_ref}
                            </span>
                          ) : null}
                        </div>
                        {item.execution_note ? (
                          <p className="text-text-secondary">
                            Ghi chú thực hiện: {item.execution_note}
                          </p>
                        ) : null}
                        {(item.execution_status === "PENDING_EXECUTION" ||
                          item.execution_status === "IN_PROGRESS" ||
                          (item.execution_status === "COMPLETED" && canApprove)) ? (
                          <div className="flex flex-col gap-2 sm:flex-row sm:items-center">
                            <input
                              type="text"
                              value={execDocRefMap[item.request_id] ?? item.execution_doc_ref ?? ""}
                              onChange={(e) =>
                                setExecDocRefMap((prev) => ({
                                  ...prev,
                                  [item.request_id]: e.target.value,
                                }))
                              }
                              placeholder="Mã phiếu kho / PO / chuyển kho (nếu có)"
                              className="h-8 rounded-lg border border-border-strong bg-surface px-2.5 text-xs text-on-surface sm:w-52"
                            />
                            <input
                              type="text"
                              value={execNoteMap[item.request_id] ?? ""}
                              onChange={(e) =>
                                setExecNoteMap((prev) => ({
                                  ...prev,
                                  [item.request_id]: e.target.value,
                                }))
                              }
                              placeholder="Ghi chú kết quả thực hiện..."
                              className="h-8 flex-1 rounded-lg border border-border-strong bg-surface px-2.5 text-xs text-on-surface"
                            />
                            <div className="flex flex-wrap gap-1.5">
                              {item.execution_status === "PENDING_EXECUTION" ? (
                                <Button
                                  type="button"
                                  size="sm"
                                  variant="outline"
                                  disabled={execBusyId === item.request_id}
                                  onClick={() =>
                                    void handleUpdateExecution(item, "IN_PROGRESS")
                                  }
                                >
                                  Bắt đầu thực hiện
                                </Button>
                              ) : null}
                              {(item.execution_status === "PENDING_EXECUTION" ||
                                item.execution_status === "IN_PROGRESS") ? (
                                <Button
                                  type="button"
                                  size="sm"
                                  variant="primary"
                                  disabled={execBusyId === item.request_id}
                                  onClick={() =>
                                    void handleUpdateExecution(item, "COMPLETED")
                                  }
                                >
                                  Đánh dấu hoàn tất
                                </Button>
                              ) : null}
                              {item.execution_status === "COMPLETED" && canApprove ? (
                                <Button
                                  type="button"
                                  size="sm"
                                  variant="primary"
                                  disabled={execBusyId === item.request_id}
                                  onClick={() =>
                                    void handleUpdateExecution(item, "VERIFIED_OUTCOME")
                                  }
                                >
                                  Đối chiếu hoàn tất
                                </Button>
                              ) : null}
                            </div>
                          </div>
                        ) : null}
                      </div>
                    ) : null}

                    {canApprove && item.status === "PENDING_APPROVAL" ? (
                      <div className="flex flex-col gap-2 border-t border-border pt-3 sm:flex-row sm:items-center">
                        <input
                          type="text"
                          value={decisionNoteMap[item.request_id] ?? ""}
                          onChange={(e) =>
                            setDecisionNoteMap((prev) => ({
                              ...prev,
                              [item.request_id]: e.target.value,
                            }))
                          }
                          placeholder="Ghi chú phê duyệt (bắt buộc nhập lý do nếu từ chối)..."
                          className="h-9 flex-1 rounded-lg border border-border-strong bg-surface px-3 text-xs text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                        />
                        <div className="flex items-center gap-2">
                          <Button
                            type="button"
                            size="sm"
                            variant="primary"
                            disabled={isBusy}
                            onClick={() => void handleDecide(item, "APPROVED")}
                          >
                            <CheckCircle2 className="h-3.5 w-3.5" aria-hidden="true" />
                            <span>Phê duyệt</span>
                          </Button>
                          <Button
                            type="button"
                            size="sm"
                            variant="outline"
                            disabled={isBusy}
                            className="border-danger-border text-danger-text hover:bg-danger-bg"
                            onClick={() => void handleDecide(item, "REJECTED")}
                          >
                            <XCircle className="h-3.5 w-3.5" aria-hidden="true" />
                            <span>Từ chối</span>
                          </Button>
                        </div>
                      </div>
                    ) : null}
                  </div>
                );
              })}
            </div>
          )}
        </CardContent>
      </Card>
    </div>
  );
}

// ---------------------------------------------------------------------------
// 3. Own-Branch Staff Management Panel (branch_manager -> branch_staff only)
// ---------------------------------------------------------------------------

export interface BranchOwnStaffPanelProps {
  user: AuthUserPublic;
}

export function BranchOwnStaffPanel({ user }: BranchOwnStaffPanelProps) {
  const managedBranches = useMemo(
    () => user.assigned_locations ?? [],
    [user.assigned_locations],
  );

  const [status, setStatus] = useState<"loading" | "success" | "error">("loading");
  const [staffList, setStaffList] = useState<AuthUserSummary[]>([]);
  const [errorMsg, setErrorMsg] = useState("");
  const [noticeMsg, setNoticeMsg] = useState("");
  const [busyId, setBusyId] = useState<number | null>(null);

  const [createOpen, setCreateOpen] = useState(false);
  const [username, setUsername] = useState("");
  const [displayName, setDisplayName] = useState("");
  const [locationId, setLocationId] = useState(
    managedBranches[0]?.location_id ?? "",
  );
  const [tempPassword, setTempPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [isCreating, setIsCreating] = useState(false);
  const [createdOnce, setCreatedOnce] = useState<{
    username: string;
    temporaryPassword: string;
  } | null>(null);

  const activeStaffLocId = locationId || managedBranches[0]?.location_id || "";

  const loadStaff = useCallback(async (signal?: AbortSignal) => {
    setStatus("loading");
    setErrorMsg("");
    try {
      const res = await fetchBranchStaff(signal);
      setStaffList(res.items);
      setStatus("success");
    } catch (err) {
      if (err instanceof DOMException && err.name === "AbortError") {
        return;
      }
      setErrorMsg(
        formatUserFacingError(
          err,
          "Không thể tải danh sách nhân viên chi nhánh. Vui lòng thử lại.",
        ),
      );
      setStatus("error");
    }
  }, []);

  useEffect(() => {
    const controller = new AbortController();
    const timer = window.setTimeout(() => {
      void loadStaff(controller.signal);
    }, 0);
    return () => {
      window.clearTimeout(timer);
      controller.abort();
    };
  }, [loadStaff]);

  const handleCreateStaff = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (!username.trim() || !displayName.trim() || tempPassword.length < 12) {
      setErrorMsg(
        "Vui lòng nhập đầy đủ tên đăng nhập, họ tên và mật khẩu tạm tối thiểu 12 ký tự.",
      );
      return;
    }
    if (!activeStaffLocId) {
      setErrorMsg("Chưa xác định chi nhánh gán cho nhân viên.");
      return;
    }
    setIsCreating(true);
    setErrorMsg("");
    setNoticeMsg("");
    try {
      const created = await createBranchStaff({
        username: username.trim().toLowerCase(),
        display_name: displayName.trim(),
        temporary_password: tempPassword,
        location_id: activeStaffLocId,
        role: "branch_staff",
      });
      setCreatedOnce({
        username: created.username,
        temporaryPassword: tempPassword,
      });
      setUsername("");
      setDisplayName("");
      setTempPassword("");
      setCreateOpen(false);
      await loadStaff();
    } catch (err) {
      setErrorMsg(formatUserFacingError(err, "Không thể tạo tài khoản nhân viên."));
    } finally {
      setIsCreating(false);
    }
  };

  const handleToggleActive = async (member: AuthUserSummary) => {
    setBusyId(member.id);
    setErrorMsg("");
    setNoticeMsg("");
    try {
      await updateBranchStaff(member.id, { is_active: !member.is_active });
      setNoticeMsg(
        member.is_active
          ? `Đã tạm khóa tài khoản nhân viên @${member.username}.`
          : `Đã mở khóa tài khoản nhân viên @${member.username}.`,
      );
      await loadStaff();
    } catch (err) {
      setErrorMsg(formatUserFacingError(err, "Không thể cập nhật trạng thái nhân viên."));
    } finally {
      setBusyId(null);
    }
  };

  const handleRevokeSessions = async (member: AuthUserSummary) => {
    setBusyId(member.id);
    setErrorMsg("");
    setNoticeMsg("");
    try {
      await updateBranchStaff(member.id, { revoke_sessions: true });
      setNoticeMsg(`Đã thu hồi toàn bộ phiên đăng nhập của @${member.username}.`);
      await loadStaff();
    } catch (err) {
      setErrorMsg(formatUserFacingError(err, "Không thể thu hồi phiên nhân viên."));
    } finally {
      setBusyId(null);
    }
  };

  return (
    <div className="space-y-4">
      {createdOnce ? (
        <div
          role="status"
          className="space-y-2 rounded-xl border border-warning-border bg-warning-bg p-4 text-xs text-warning-text"
        >
          <div className="flex items-start justify-between gap-2">
            <div>
              <p className="text-sm font-semibold">
                Đã tạo tài khoản Nhân viên chi nhánh @{createdOnce.username}
              </p>
              <p>
                Mật khẩu tạm chỉ hiển thị một lần. Nhân viên sẽ bắt buộc đổi mật khẩu ở lần đăng nhập đầu tiên.
              </p>
            </div>
            <Button
              type="button"
              variant="ghost"
              size="icon"
              aria-label="Đóng thông báo mật khẩu tạm"
              onClick={() => setCreatedOnce(null)}
            >
              <X className="h-4 w-4" aria-hidden="true" />
            </Button>
          </div>
          <div className="rounded-lg border border-warning-border bg-surface px-3 py-2 text-on-surface">
            <span className="text-text-muted">Mật khẩu tạm: </span>
            <code className="font-mono font-semibold select-all">
              {createdOnce.temporaryPassword}
            </code>
          </div>
        </div>
      ) : null}

      {errorMsg ? (
        <div
          role="alert"
          className="flex items-start gap-2 rounded-xl border border-danger-border bg-danger-bg px-4 py-3 text-xs text-danger-text"
        >
          <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
          <span>{errorMsg}</span>
        </div>
      ) : null}

      {noticeMsg ? (
        <div
          role="status"
          className="flex items-center gap-2 rounded-xl border border-success-border bg-success-bg px-4 py-3 text-xs text-success-text"
        >
          <CheckCircle2 className="h-4 w-4 shrink-0" aria-hidden="true" />
          <span>{noticeMsg}</span>
        </div>
      ) : null}

      <Card>
        <CardHeader className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
          <div>
            <CardTitle className="flex items-center gap-2 text-base">
              <Users className="h-4 w-4 text-primary" aria-hidden="true" />
              <span>Nhân viên chi nhánh tôi</span>
            </CardTitle>
            <p className="mt-1 text-xs text-text-secondary">
              Quản lý tài khoản nhân viên bán hàng thuộc đúng chi nhánh do bạn phụ trách. Nhân viên chỉ xem được bán hàng & tồn kho của chi nhánh, không xem giá vốn hay cấu hình hệ thống.
            </p>
          </div>
          <div className="flex items-center gap-2">
            <Button
              type="button"
              variant="outline"
              size="sm"
              onClick={() => void loadStaff()}
            >
              <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />
              <span>Làm mới</span>
            </Button>
            <Button
              type="button"
              variant="primary"
              size="sm"
              onClick={() => setCreateOpen((prev) => !prev)}
            >
              <Plus className="h-4 w-4" aria-hidden="true" />
              <span>{createOpen ? "Đóng biểu mẫu" : "Thêm nhân viên chi nhánh"}</span>
            </Button>
          </div>
        </CardHeader>
        <CardContent className="space-y-4">
          {createOpen ? (
            <form
              onSubmit={(e) => void handleCreateStaff(e)}
              className="space-y-4 rounded-xl border border-[#C7D7FE] bg-neutral p-4"
              noValidate
            >
              <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                <div className="space-y-1">
                  <label
                    htmlFor="branch-staff-username"
                    className="block text-xs font-semibold text-on-surface"
                  >
                    Tên đăng nhập
                  </label>
                  <input
                    id="branch-staff-username"
                    type="text"
                    value={username}
                    onChange={(e) => setUsername(e.target.value)}
                    placeholder="Ví dụ: nv.anbinh.ca1"
                    className="h-10 w-full rounded-lg border border-border-strong bg-surface px-3 text-sm text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                  />
                </div>
                <div className="space-y-1">
                  <label
                    htmlFor="branch-staff-display"
                    className="block text-xs font-semibold text-on-surface"
                  >
                    Họ và tên nhân viên
                  </label>
                  <input
                    id="branch-staff-display"
                    type="text"
                    value={displayName}
                    onChange={(e) => setDisplayName(e.target.value)}
                    placeholder="Ví dụ: Trần Thị B"
                    className="h-10 w-full rounded-lg border border-border-strong bg-surface px-3 text-sm text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                  />
                </div>
                <div className="space-y-1">
                  <label
                    htmlFor="branch-staff-loc"
                    className="block text-xs font-semibold text-on-surface"
                  >
                    Chi nhánh trực thuộc (cố định theo phạm vi của bạn)
                  </label>
                  <select
                    id="branch-staff-loc"
                    value={activeStaffLocId}
                    onChange={(e) => setLocationId(e.target.value)}
                    className="h-10 w-full rounded-lg border border-border-strong bg-surface px-3 text-sm text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                  >
                    {managedBranches.map((b) => (
                      <option key={b.location_id} value={b.location_id}>
                        {b.location_name}
                      </option>
                    ))}
                  </select>
                </div>
                <div className="space-y-1">
                  <label
                    htmlFor="branch-staff-pw"
                    className="block text-xs font-semibold text-on-surface"
                  >
                    Mật khẩu tạm (tối thiểu 12 ký tự)
                  </label>
                  <div className="flex gap-2">
                    <div className="relative flex-1">
                      <input
                        id="branch-staff-pw"
                        type={showPassword ? "text" : "password"}
                        value={tempPassword}
                        onChange={(e) => setTempPassword(e.target.value)}
                        placeholder="Nhập hoặc tạo ngẫu nhiên"
                        className="h-10 w-full rounded-lg border border-border-strong bg-surface pr-9 pl-3 text-sm text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                      />
                      <button
                        type="button"
                        aria-label={showPassword ? "Ẩn mật khẩu" : "Hiện mật khẩu"}
                        onClick={() => setShowPassword((prev) => !prev)}
                        className="absolute inset-y-0 right-0 flex w-9 items-center justify-center text-text-muted hover:text-on-surface"
                      >
                        {showPassword ? (
                          <EyeOff className="h-4 w-4" aria-hidden="true" />
                        ) : (
                          <Eye className="h-4 w-4" aria-hidden="true" />
                        )}
                      </button>
                    </div>
                    <Button
                      type="button"
                      variant="outline"
                      size="md"
                      onClick={() => setTempPassword(generateTemporaryPassword(14))}
                    >
                      <Wand2 className="h-4 w-4" aria-hidden="true" />
                      <span>Tạo ngẫu nhiên</span>
                    </Button>
                  </div>
                </div>
              </div>
              <div className="flex justify-end gap-2">
                <Button
                  type="button"
                  variant="ghost"
                  size="md"
                  onClick={() => setCreateOpen(false)}
                >
                  Hủy
                </Button>
                <Button type="submit" variant="primary" size="md" disabled={isCreating}>
                  {isCreating ? (
                    <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
                  ) : (
                    <Plus className="h-4 w-4" aria-hidden="true" />
                  )}
                  <span>Tạo tài khoản nhân viên</span>
                </Button>
              </div>
            </form>
          ) : null}

          {status === "loading" ? (
            <div className="space-y-2.5">
              <Skeleton className="h-14 rounded-xl" />
              <Skeleton className="h-14 rounded-xl" />
            </div>
          ) : staffList.length === 0 ? (
            <div className="rounded-xl border border-dashed border-border bg-neutral p-6 text-center text-xs text-text-secondary">
              Chưa có tài khoản nhân viên nào thuộc chi nhánh của bạn.
            </div>
          ) : (
            <div className="divide-y divide-border rounded-xl border border-border bg-surface">
              {staffList.map((member) => {
                const isBusy = busyId === member.id;
                return (
                  <div
                    key={member.id}
                    className="flex flex-col gap-3 p-4 text-xs sm:flex-row sm:items-center sm:justify-between"
                  >
                    <div className="space-y-1">
                      <div className="flex flex-wrap items-center gap-2">
                        <span className="text-sm font-semibold text-on-surface">
                          {member.display_name}
                        </span>
                        <Badge variant={member.is_active ? "success" : "danger"}>
                          {member.is_active ? "Đang hoạt động" : "Đã khóa"}
                        </Badge>
                        {member.must_change_password ? (
                          <Badge variant="warning">Chờ đổi mật khẩu</Badge>
                        ) : null}
                      </div>
                      <p className="text-text-muted">
                        @{member.username} ·{" "}
                        {member.assigned_locations
                          .map((loc) => loc.location_name)
                          .join(", ") || "Chưa gán chi nhánh"}{" "}
                        · Phiên mở: {formatNumberVi(member.active_sessions_count)}
                      </p>
                    </div>
                    <div className="flex flex-wrap items-center gap-2">
                      <Button
                        type="button"
                        variant={member.is_active ? "outline" : "primary"}
                        size="sm"
                        disabled={isBusy}
                        onClick={() => void handleToggleActive(member)}
                      >
                        {member.is_active ? (
                          <>
                            <Lock className="h-3.5 w-3.5" aria-hidden="true" />
                            <span>Khóa</span>
                          </>
                        ) : (
                          <>
                            <Unlock className="h-3.5 w-3.5" aria-hidden="true" />
                            <span>Mở khóa</span>
                          </>
                        )}
                      </Button>
                      <Button
                        type="button"
                        variant="ghost"
                        size="sm"
                        disabled={isBusy || member.active_sessions_count === 0}
                        onClick={() => void handleRevokeSessions(member)}
                      >
                        <LogOut className="h-3.5 w-3.5" aria-hidden="true" />
                        <span>Thu hồi phiên</span>
                      </Button>
                    </div>
                  </div>
                );
              })}
            </div>
          )}
        </CardContent>
      </Card>
    </div>
  );
}
