"use client";

import { useState } from "react";
import Link from "next/link";
import {
  AlertTriangle,
  ArrowRight,
  CalendarClock,
  CheckCircle2,
  ChevronLeft,
  ChevronRight,
  ClipboardPlus,
  Download,
  ExternalLink,
  Info,
  MapPin,
  Package,
  PlusCircle,
  X,
} from "lucide-react";
import {
  getActionBadgeVariant,
  getPriorityBadgeLabelVi,
} from "@/components/advisor/advisor-helpers";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { postAdvisorActionHandoff } from "@/lib/api/advisor-client";
import { formatNumberVi } from "@/lib/formatters/retail";
import { formatUserFacingError } from "@/lib/plain-language";
import { cn } from "@/lib/utils";
import type {
  AdvisorActionCode,
  AdvisorActionHandoffResponse,
  AdvisorActionItem,
  AdvisorActionsResponse,
} from "@/types/advisor";

interface AdvisorActionsTabProps {
  data: AdvisorActionsResponse;
  actionFilter: string;
  priorityFilter: string;
  page: number;
  periodDays: number;
  startDate: string;
  endDate: string;
  exporting: boolean;
  canAdjustInventory?: boolean;
  onChangeActionFilter: (code: string) => void;
  onChangePriorityFilter: (prio: string) => void;
  onChangePage: (page: number) => void;
  onInspectProduct: (productId: string) => void;
  onOpenLotModal?: (productId: string) => void;
  onActionCreated?: () => void;
  onExportCsv: () => void;
}

const ACTION_FILTERS: readonly { code: string; label: string }[] = [
  { code: "ALL", label: "Tất cả đề xuất" },
  { code: "CHECK_EXPIRY_OR_DATA", label: "Xử lý lô / hạn dùng" },
  { code: "CONSIDER_RESTOCK", label: "Cân nhắc nhập thêm" },
  { code: "ADJUST_SELLING_OR_PRICE", label: "Kiểm tra biên / giá" },
  { code: "PAUSE_RESTOCK", label: "Giảm / tạm dừng nhập" },
  { code: "REVIEW_DISCONTINUE", label: "Xem xét ngừng bán" },
  { code: "CONTINUE_SELL", label: "Giữ nhịp bán" },
  { code: "INSUFFICIENT_EVIDENCE", label: "Cần bổ sung dữ liệu" },
] as const;

export function AdvisorActionsTab({
  data,
  actionFilter,
  priorityFilter,
  page,
  periodDays,
  startDate,
  endDate,
  exporting,
  canAdjustInventory = false,
  onChangeActionFilter,
  onChangePriorityFilter,
  onChangePage,
  onInspectProduct,
  onOpenLotModal,
  onActionCreated,
  onExportCsv,
}: AdvisorActionsTabProps) {
  const [confirmAction, setConfirmAction] = useState<AdvisorActionItem | null>(
    null,
  );
  const [managerNote, setManagerNote] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [handoffErr, setHandoffErr] = useState("");
  const [createdMap, setCreatedMap] = useState<
    Record<string, AdvisorActionHandoffResponse>
  >({});

  async function handleConfirmHandoff() {
    if (!confirmAction) return;
    setHandoffErr("");
    setSubmitting(true);
    try {
      const idemKey = `adv-${confirmAction.action_code.toLowerCase()}-${confirmAction.product_id}-${confirmAction.location_id || "all"}-${data.scope.snapshot_id.slice(0, 12)}`;
      const res = await postAdvisorActionHandoff({
        product_id: confirmAction.product_id,
        action_code: confirmAction.action_code as AdvisorActionCode,
        location_id: confirmAction.location_id,
        start_date: startDate || null,
        end_date: endDate || null,
        period_days: periodDays,
        note: managerNote.trim() || null,
        idempotency_key: idemKey,
      });
      setCreatedMap((prev) => ({ ...prev, [confirmAction.action_key]: res }));
      setConfirmAction(null);
      setManagerNote("");
      onActionCreated?.();
    } catch (err) {
      setHandoffErr(formatUserFacingError(err));
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <div className="space-y-5" data-testid="advisor-panel-actions">
      {/* Control Strip */}
      <div className="flex flex-col gap-3 rounded-xl border border-border bg-surface p-3.5">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex flex-wrap items-center gap-1.5">
            {ACTION_FILTERS.map((f) => {
              const count =
                f.code === "ALL"
                  ? Object.values(data.counts_by_code).reduce((a, b) => a + b, 0)
                  : (data.counts_by_code[f.code as AdvisorActionCode] ?? 0);
              return (
                <button
                  key={f.code}
                  type="button"
                  onClick={() => onChangeActionFilter(f.code)}
                  className={cn(
                    "cursor-pointer rounded-lg px-2.5 py-1.5 text-xs font-medium transition-colors",
                    actionFilter === f.code
                      ? "bg-primary text-white"
                      : "border border-border bg-surface-subtle/70 text-text-secondary hover:bg-neutral",
                  )}
                >
                  {f.label} ({formatNumberVi(count)})
                </button>
              );
            })}
          </div>

          <div className="flex items-center gap-2">
            <select
              aria-label="Lọc mức ưu tiên"
              value={priorityFilter}
              onChange={(e) => onChangePriorityFilter(e.target.value)}
              className="h-8 rounded-lg border border-border bg-surface px-2.5 text-xs text-on-surface"
            >
              <option value="ALL">Mọi mức ưu tiên</option>
              <option value="HIGH">
                Ưu tiên cao ({data.counts_by_priority.HIGH ?? 0})
              </option>
              <option value="MEDIUM">
                Ưu tiên vừa ({data.counts_by_priority.MEDIUM ?? 0})
              </option>
              <option value="LOW">
                Theo dõi ({data.counts_by_priority.LOW ?? 0})
              </option>
            </select>

            <Button
              size="sm"
              variant="outline"
              onClick={onExportCsv}
              disabled={exporting}
            >
              <Download className="h-3.5 w-3.5" aria-hidden="true" />
              <span>{exporting ? "Đang xuất…" : "Xuất đề xuất"}</span>
            </Button>
          </div>
        </div>

        <div className="flex items-start gap-2 text-[11px] text-text-secondary">
          <Info
            className="mt-0.5 h-3.5 w-3.5 shrink-0 text-primary"
            aria-hidden="true"
          />
          <span>
            Mức ưu tiên phản ánh việc nên rà soát trước dựa trên sức bán, tồn kho, hạn dùng và lãi gộp.
            Hệ thống không tự động đặt mua hàng, sửa giá, xóa sản phẩm hay ngừng bán thay quản lý.
          </span>
        </div>
      </div>

      {/* Actions List */}
      <Card>
        <CardHeader className="pb-2">
          <CardTitle className="text-sm">
            Danh sách việc nên làm có căn cứ ({formatNumberVi(data.total_actions)} mặt hàng)
          </CardTitle>
          <CardDescription className="text-xs">
            Mỗi đề xuất kèm phạm vi chi nhánh, kỳ dữ liệu, số liệu căn cứ và điểm cần kiểm tra trước khi thực hiện
          </CardDescription>
        </CardHeader>
        <CardContent className="pt-1">
          {data.items.length === 0 ? (
            <p className="py-8 text-center text-xs text-text-secondary">
              Không có đề xuất nào khớp bộ lọc đang chọn.
            </p>
          ) : (
            <div className="divide-y divide-border">
              {data.items.map((act) => {
                const prio = getPriorityBadgeLabelVi(act.priority_level);
                const created = createdMap[act.action_key];
                return (
                  <div
                    key={act.action_key}
                    className="space-y-2.5 py-4 first:pt-2 last:pb-1"
                  >
                    <div className="flex flex-col gap-2 sm:flex-row sm:items-start sm:justify-between">
                      <div className="space-y-1">
                        <div className="flex flex-wrap items-center gap-1.5">
                          <Badge variant={prio.variant}>{prio.label}</Badge>
                          <Badge variant={getActionBadgeVariant(act.action_code)}>
                            {act.action_label_vi}
                          </Badge>
                          <button
                            type="button"
                            onClick={() => onInspectProduct(act.product_id)}
                            className="cursor-pointer text-left text-sm font-semibold text-on-surface hover:text-primary hover:underline"
                          >
                            {act.product_name}
                          </button>
                          <span className="text-xs text-text-muted">
                            ({act.category})
                          </span>
                        </div>
                        <div className="flex flex-wrap items-center gap-x-3 gap-y-0.5 text-[11px] text-text-muted">
                          <span className="inline-flex items-center gap-1">
                            <MapPin className="h-3 w-3" aria-hidden="true" />
                            <span>{act.location_name}</span>
                          </span>
                          <span className="inline-flex items-center gap-1">
                            <CalendarClock className="h-3 w-3" aria-hidden="true" />
                            <span>{data.scope.period_label_vi}</span>
                          </span>
                        </div>
                        <p className="text-xs leading-relaxed text-on-surface">
                          {act.summary_reason_vi}
                        </p>
                      </div>

                      <div className="flex shrink-0 flex-wrap items-center gap-1.5">
                        <Button
                          size="sm"
                          variant="outline"
                          onClick={() => onInspectProduct(act.product_id)}
                        >
                          <Package className="h-3.5 w-3.5" aria-hidden="true" />
                          <span>Xem căn cứ</span>
                        </Button>
                        {act.action_code === "CHECK_EXPIRY_OR_DATA" &&
                        canAdjustInventory &&
                        onOpenLotModal ? (
                          <Button
                            size="sm"
                            variant="outline"
                            onClick={() => onOpenLotModal(act.product_id)}
                          >
                            <PlusCircle
                              className="h-3.5 w-3.5"
                              aria-hidden="true"
                            />
                            <span>Ghi nhận lô</span>
                          </Button>
                        ) : null}
                        {act.action_code === "ADJUST_SELLING_OR_PRICE" ? (
                          <Link
                            href={`/products?q=${encodeURIComponent(act.product_id)}`}
                            prefetch={false}
                            className="inline-flex h-8 items-center gap-1 rounded-lg border border-border bg-surface px-2.5 text-xs font-medium text-on-surface hover:bg-neutral"
                          >
                            <ExternalLink
                              className="h-3.5 w-3.5"
                              aria-hidden="true"
                            />
                            <span>Kiểm tra giá</span>
                          </Link>
                        ) : null}
                        {created ? (
                          <Link
                            href={created.decisions_href}
                            prefetch={false}
                            className="inline-flex h-8 items-center gap-1.5 rounded-lg border border-emerald-200 bg-emerald-50 px-2.5 text-xs font-medium text-emerald-800 hover:bg-emerald-100"
                          >
                            <CheckCircle2
                              className="h-3.5 w-3.5"
                              aria-hidden="true"
                            />
                            <span>Đã tạo {created.proposal_code}</span>
                            <ArrowRight
                              className="h-3 w-3"
                              aria-hidden="true"
                            />
                          </Link>
                        ) : act.can_handoff_proposal ? (
                          <Button
                            size="sm"
                            onClick={() => {
                              setHandoffErr("");
                              setConfirmAction(act);
                            }}
                            data-testid={`advisor-handoff-btn-${act.product_id}`}
                          >
                            <ClipboardPlus
                              className="h-3.5 w-3.5"
                              aria-hidden="true"
                            />
                            <span>Tạo đề xuất chờ duyệt</span>
                          </Button>
                        ) : null}
                      </div>
                    </div>

                    {/* Evidence Chips */}
                    <div className="flex flex-wrap gap-1.5">
                      {act.evidence_metrics.map((chip, i) => (
                        <span
                          key={i}
                          className={cn(
                            "inline-flex items-center gap-1 rounded-md border px-2 py-0.5 text-[11px]",
                            chip.tone === "danger"
                              ? "border-red-200 bg-red-50 text-red-800"
                              : chip.tone === "warning"
                                ? "border-amber-200 bg-amber-50 text-amber-800"
                                : chip.tone === "positive"
                                  ? "border-emerald-200 bg-emerald-50 text-emerald-800"
                                  : "border-border bg-surface-subtle text-text-secondary",
                          )}
                        >
                          <span>{chip.label_vi}:</span>
                          <strong className="tabular-nums text-on-surface">
                            {chip.value_vi}
                          </strong>
                        </span>
                      ))}
                    </div>

                    {/* Conflict Warnings */}
                    {act.conflict_notes_vi.length > 0 ? (
                      <div className="flex items-start gap-2 rounded-lg border border-amber-200 bg-amber-50/60 px-3 py-2 text-xs text-amber-900">
                        <AlertTriangle
                          className="mt-0.5 h-3.5 w-3.5 shrink-0"
                          aria-hidden="true"
                        />
                        <div className="space-y-0.5">
                          {act.conflict_notes_vi.map((c, idx) => (
                            <p key={idx}>{c}</p>
                          ))}
                        </div>
                      </div>
                    ) : null}

                    {/* Next Step & All Missing Inputs / Limitations */}
                    <div className="space-y-1 text-[11px] text-text-secondary">
                      <p>
                        <strong className="text-on-surface">
                          Bước tiếp theo:
                        </strong>{" "}
                        {act.next_step_vi}
                      </p>
                      {act.missing_inputs_vi.length > 0 ? (
                        <p className="text-text-muted">
                          <strong className="text-text-secondary">
                            Cần kiểm tra / bổ sung:
                          </strong>{" "}
                          {act.missing_inputs_vi.join(" • ")}
                        </p>
                      ) : null}
                    </div>
                  </div>
                );
              })}
            </div>
          )}

          {data.total_pages > 1 ? (
            <div className="mt-3 flex items-center justify-between border-t border-border pt-3 text-xs text-text-secondary">
              <span>
                Trang {page} / {data.total_pages}
              </span>
              <div className="flex items-center gap-1.5">
                <Button
                  size="sm"
                  variant="outline"
                  disabled={page <= 1}
                  onClick={() => onChangePage(page - 1)}
                >
                  <ChevronLeft className="h-3.5 w-3.5" aria-hidden="true" />
                  <span>Trước</span>
                </Button>
                <Button
                  size="sm"
                  variant="outline"
                  disabled={page >= data.total_pages}
                  onClick={() => onChangePage(page + 1)}
                >
                  <span>Sau</span>
                  <ChevronRight className="h-3.5 w-3.5" aria-hidden="true" />
                </Button>
              </div>
            </div>
          ) : null}
        </CardContent>
      </Card>

      {/* Confirmation Modal for Creating Draft Proposal (Zero Auto-Execution!) */}
      {confirmAction ? (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/45 p-4"
          role="dialog"
          aria-modal="true"
          aria-labelledby="handoff-confirm-title"
          data-testid="advisor-handoff-modal"
        >
          <div className="w-full max-w-lg rounded-2xl border border-border bg-surface shadow-xl">
            <div className="flex items-center justify-between border-b border-border px-5 py-3.5">
              <h3
                id="handoff-confirm-title"
                className="text-sm font-semibold text-on-surface"
              >
                Xác nhận tạo bản nháp đề xuất chờ duyệt
              </h3>
              <button
                type="button"
                onClick={() => setConfirmAction(null)}
                aria-label="Đóng"
                className="rounded-lg p-1 text-text-secondary hover:bg-neutral"
              >
                <X className="h-4 w-4" aria-hidden="true" />
              </button>
            </div>
            <div className="space-y-3 p-5 text-xs">
              <div className="space-y-1 rounded-lg border border-border bg-surface-subtle/60 p-3">
                <p className="font-semibold text-on-surface">
                  {confirmAction.action_label_vi}: {confirmAction.product_name}
                </p>
                <p className="text-text-secondary">
                  Phạm vi: {confirmAction.location_name} •{" "}
                  {data.scope.period_label_vi}
                </p>
                <p className="text-text-secondary">
                  {confirmAction.summary_reason_vi}
                </p>
              </div>
              <p className="text-text-secondary">
                Thao tác này chỉ tạo <strong>bản nháp đề xuất</strong> trong mục Hỗ trợ quyết định
                để người có thẩm quyền rà soát và phê duyệt — không tự động đặt mua hàng, thay giá hay ngừng bán.
              </p>
              <label className="block space-y-1">
                <span className="font-medium text-on-surface">
                  Ghi chú thêm cho người duyệt (tùy chọn)
                </span>
                <textarea
                  rows={3}
                  value={managerNote}
                  onChange={(e) => setManagerNote(e.target.value)}
                  placeholder="Nhập ghi chú bối cảnh cửa hàng hoặc lưu ý cần kiểm tra..."
                  className="w-full rounded-lg border border-border bg-surface p-2 text-xs text-on-surface"
                />
              </label>
              {handoffErr ? (
                <div className="rounded-lg border border-red-200 bg-red-50 p-2.5 text-red-800">
                  {handoffErr}
                </div>
              ) : null}
              <div className="flex items-center justify-end gap-2 border-t border-border pt-3">
                <Button
                  size="sm"
                  variant="outline"
                  onClick={() => setConfirmAction(null)}
                  disabled={submitting}
                >
                  Hủy
                </Button>
                <Button
                  size="sm"
                  onClick={() => void handleConfirmHandoff()}
                  disabled={submitting}
                  data-testid="advisor-handoff-confirm-btn"
                >
                  {submitting ? "Đang tạo bản nháp…" : "Xác nhận tạo bản nháp"}
                </Button>
              </div>
            </div>
          </div>
        </div>
      ) : null}
    </div>
  );
}
