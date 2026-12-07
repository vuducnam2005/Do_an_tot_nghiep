"use client";

import { useRef, useState } from "react";
import { useDialogA11y } from "@/lib/a11y/use-dialog-a11y";
import { Camera, Lock, Share2, X } from "lucide-react";
import {
  SHARE_MODE_LABELS_VI,
  stripRawSnapshotIdsVi,
  WIDGET_TITLES_FALLBACK_VI,
} from "@/components/dashboard/dashboard-helpers";
import { USER_ROLE_OPTIONS } from "@/components/settings/user-role-helpers";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import {
  formatCurrency,
  formatDateTimeVi,
  formatDateVi,
  formatNumberVi,
} from "@/lib/formatters/retail";
import type { UserRole } from "@/types/auth";
import type {
  DashboardShareMode,
  DashboardShareRecipientOption,
  DashboardSnapshotDetailResponse,
} from "@/types/dashboard-builder";

export interface DashboardSnapshotModalProps {
  snapshot: DashboardSnapshotDetailResponse | null;
  shareableUsers: readonly DashboardShareRecipientOption[];
  isUpdatingAcl?: boolean;
  onClose: () => void;
  onUpdateAcl?: (
    snapshotId: string,
    input: {
      shareMode: DashboardShareMode;
      sharedRoles: UserRole[];
      sharedUserIds: number[];
      note: string;
    },
  ) => Promise<void>;
}

export function DashboardSnapshotModal({
  snapshot,
  shareableUsers,
  isUpdatingAcl = false,
  onClose,
  onUpdateAcl,
}: DashboardSnapshotModalProps) {
  const [aclOpen, setAclOpen] = useState(false);
  const [shareMode, setShareMode] = useState<DashboardShareMode>(
    snapshot?.share_mode ?? "PRIVATE",
  );
  const [sharedRoles, setSharedRoles] = useState<UserRole[]>(
    snapshot?.shared_roles ?? [],
  );
  const [sharedUsers, setSharedUsers] = useState<number[]>(
    snapshot?.shared_user_ids ?? [],
  );
  const [note, setNote] = useState(snapshot?.note ?? "");

  const modalRef = useRef<HTMLDivElement | null>(null);
  useDialogA11y(Boolean(snapshot), onClose, modalRef);

  if (!snapshot) {
    return null;
  }

  const currency = snapshot.currency || "VND";
  const cw = snapshot.captured_widgets;
  const kpi = cw.kpi_summary_strip as
    | {
        gross_revenue?: number;
        distinct_orders?: number;
        units_sold?: number;
        average_order_value?: number | null;
      }
    | undefined;
  const topProd = cw.top_products_table as
    | {
        items?: Array<{
          product_name: string;
          category: string;
          units_sold: number;
          revenue: number;
        }>;
      }
    | undefined;
  const branch = cw.branch_performance as
    | {
        coverage_pct?: number;
        mapped_revenue?: number;
        unmapped_revenue?: number;
        total_revenue?: number;
      }
    | undefined;
  const quality = cw.data_quality_summary as
    | {
        overall_score_pct?: number | null;
        valid_row_count?: number;
        rejected_row_count?: number;
      }
    | undefined;
  const forecast = cw.forecast_summary as
    | {
        available?: boolean;
        horizon_days?: number;
        total_predicted_revenue?: number;
        reason?: string;
      }
    | undefined;
  const anomalySnap = cw.anomaly_summary as
    | {
        total_events?: number;
        high_severity_count?: number;
        top_events?: Array<{
          event_id: string;
          headline_vi: string;
          peak_date: string;
        }>;
      }
    | undefined;
  const assistantSnap = cw.assistant_workspace as
    | {
        can_generate?: boolean;
        available_tools_count?: number;
      }
    | undefined;
  const inventoryOpsSnap = cw.inventory_operations as
    | {
        ledger_active?: boolean;
        total_sellable_units?: number;
        total_on_hand_units?: number;
        total_in_transit_units?: number;
        total_owned_units?: number;
        out_of_stock_count?: number;
        open_purchase_orders_count?: number;
        pending_po_inbound_units?: number;
        overdue_purchase_orders_count?: number;
        net_revenue_after_returns_vnd?: string;
        customer_returns_count?: number;
        verified_gross_profit_vnd?: string | null;
      }
    | undefined;
  const trendSnap = cw.revenue_trend_chart as
    | { grain?: string; points_count?: number }
    | undefined;
  const categorySnap = cw.category_breakdown as
    | {
        total_revenue?: number;
        items?: Array<{ category: string; revenue: number; revenue_share_pct: number }>;
      }
    | undefined;
  const varianceSnap = cw.variance_drivers as
    | { status?: string; delta_revenue_vnd?: number | null }
    | undefined;
  const sourceSyncSnap = cw.source_sync_status as
    | { queued_jobs?: number; running_jobs?: number; active_15m_sync?: boolean }
    | undefined;
  const priorityRecSnap = cw.priority_recommendations as
    | { note?: string }
    | undefined;
  const customerSnap = cw.customer_analytics as
    | {
        coverage_status?: string;
        window_days?: number;
        identified_orders_in_window?: number;
        anonymous_orders_in_window?: number;
        active_identified_customers_in_window?: number;
        returning_customer_rate_pct?: number | null;
      }
    | undefined;
  const marketingSnap = cw.marketing_campaigns as
    | {
        total_campaigns_count?: number;
        active_campaigns_count?: number;
        attributed_orders_in_window?: number;
        total_discount_given_vnd?: string;
        attributed_net_revenue_after_returns_vnd?: string;
      }
    | undefined;
  const recommenderSnap = cw.product_recommendations as
    | {
        multi_item_baskets_count?: number;
        active_association_rules_count?: number;
        basket_hit_rate_at_5_pct?: string | null;
      }
    | undefined;
  const targetProgressSnap = cw.target_progress as
    | {
        causal_measured_summary?: {
          total_studies_count?: number;
          evaluated_studies_count?: number;
          latest_measured_title?: string | null;
          latest_point_estimate?: string | null;
          latest_ci_lower?: string | null;
          latest_ci_upper?: string | null;
        } | null;
      }
    | undefined;

  const handleOpenAclEdit = () => {
    setShareMode(snapshot.share_mode);
    setSharedRoles([...snapshot.shared_roles]);
    setSharedUsers([...snapshot.shared_user_ids]);
    setNote(snapshot.note ?? "");
    setAclOpen((prev) => !prev);
  };

  const handleSaveAcl = async (e: React.FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    if (!onUpdateAcl) return;
    await onUpdateAcl(snapshot.snapshot_id, {
      shareMode,
      sharedRoles,
      sharedUserIds: sharedUsers,
      note,
    });
    setAclOpen(false);
  };

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-navy-900/50 p-4 backdrop-blur-[1px]"
      role="dialog"
      aria-modal="true"
      aria-labelledby="dashboard-snapshot-modal-title"
      data-testid="dashboard-snapshot-modal"
      onClick={(event) => {
        if (event.target === event.currentTarget) {
          onClose();
        }
      }}
    >
      <div
        ref={modalRef}
        tabIndex={-1}
        className="flex max-h-[90vh] w-full max-w-4xl flex-col overflow-hidden rounded-2xl border border-border bg-surface shadow-2xl focus:outline-none"
      >
        {/* Header */}
        <div className="flex flex-wrap items-start justify-between gap-3 border-b border-border bg-surface-subtle/50 px-5 py-4">
          <div className="space-y-1">
            <div className="flex flex-wrap items-center gap-2">
              <Camera className="h-4 w-4 text-primary" aria-hidden="true" />
              <h2
                id="dashboard-snapshot-modal-title"
                className="text-base font-semibold text-on-surface"
              >
                {snapshot.snapshot_title}
              </h2>
              <Badge variant="teal">Bản chụp tĩnh có phân quyền</Badge>
              <Badge variant="neutral">
                {SHARE_MODE_LABELS_VI[snapshot.share_mode]}
              </Badge>
            </div>
            <p className="text-xs text-text-secondary">
              Chụp bởi <strong>{snapshot.owner_username ?? "hệ thống"}</strong>{" "}
              lúc {formatDateTimeVi(snapshot.created_at)} • Bộ chỉ số v
              {snapshot.metric_registry_version}
              {snapshot.filters.start_date || snapshot.filters.end_date
                ? ` • Kỳ lọc: ${snapshot.filters.start_date ? formatDateVi(snapshot.filters.start_date) : "..."} – ${snapshot.filters.end_date ? formatDateVi(snapshot.filters.end_date) : "..."}`
                : ""}
            </p>
            {snapshot.note ? (
              <p className="text-xs italic text-text-muted">
                {stripRawSnapshotIdsVi(snapshot.note)}
              </p>
            ) : null}
          </div>

          <div className="flex items-center gap-2">
            {snapshot.can_manage_acl && onUpdateAcl ? (
              <Button
                type="button"
                size="sm"
                variant="outline"
                onClick={handleOpenAclEdit}
              >
                <Share2 className="h-3.5 w-3.5" aria-hidden="true" />
                <span>Phân quyền xem</span>
              </Button>
            ) : null}
            <Button
              type="button"
              size="sm"
              variant="ghost"
              data-testid="close-snapshot-modal-btn"
              onClick={onClose}
              aria-label="Đóng trình xem bản chụp"
            >
              <X className="h-4 w-4" aria-hidden="true" />
            </Button>
          </div>
        </div>

        {/* Body */}
        <div className="flex-1 space-y-4 overflow-y-auto p-5">
          <div className="flex items-center gap-2 rounded-lg border border-border bg-neutral px-3 py-2 text-xs text-text-secondary">
            <Lock className="h-3.5 w-3.5 shrink-0 text-secondary" />
            <span>
              Chỉ hiển thị các thành phần dữ liệu mà vai trò và phạm vi chi nhánh
              hiện tại của bạn được phép truy cập ({snapshot.widgets.length} khối).
            </span>
          </div>

          {aclOpen && snapshot.can_manage_acl && onUpdateAcl ? (
            <form
              noValidate
              onSubmit={(e) => void handleSaveAcl(e)}
              className="space-y-3 rounded-xl border border-primary/40 bg-primary-soft/25 p-4 text-xs"
            >
              <p className="font-semibold text-on-surface">
                Cập nhật quyền truy cập nội bộ cho bản chụp này
              </p>
              <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                <div>
                  <label
                    htmlFor="modal-snap-share-mode"
                    className="mb-1 block font-medium text-text-secondary"
                  >
                    Chế độ chia sẻ
                  </label>
                  <select
                    id="modal-snap-share-mode"
                    value={shareMode}
                    onChange={(e) =>
                      setShareMode(e.target.value as DashboardShareMode)
                    }
                    className="h-9 w-full rounded-lg border border-border bg-surface px-2.5 text-xs text-on-surface"
                  >
                    <option value="PRIVATE">
                      {SHARE_MODE_LABELS_VI.PRIVATE}
                    </option>
                    <option value="ROLES">{SHARE_MODE_LABELS_VI.ROLES}</option>
                    <option value="USERS">{SHARE_MODE_LABELS_VI.USERS}</option>
                  </select>
                </div>
                <div>
                  <label
                    htmlFor="modal-snap-note"
                    className="mb-1 block font-medium text-text-secondary"
                  >
                    Ghi chú
                  </label>
                  <input
                    id="modal-snap-note"
                    type="text"
                    value={note}
                    onChange={(e) => setNote(e.target.value)}
                    className="h-9 w-full rounded-lg border border-border bg-surface px-3 text-xs text-on-surface"
                  />
                </div>
              </div>

              {shareMode === "ROLES" ? (
                <div className="flex flex-wrap gap-2">
                  {USER_ROLE_OPTIONS.map((opt) => (
                    <label
                      key={opt.value}
                      className="inline-flex cursor-pointer items-center gap-1.5 rounded-lg border border-border bg-surface px-2.5 py-1"
                    >
                      <input
                        type="checkbox"
                        checked={sharedRoles.includes(opt.value)}
                        onChange={() =>
                          setSharedRoles((prev) =>
                            prev.includes(opt.value)
                              ? prev.filter((r) => r !== opt.value)
                              : [...prev, opt.value],
                          )
                        }
                        className="h-3.5 w-3.5 rounded"
                      />
                      <span>{opt.label}</span>
                    </label>
                  ))}
                </div>
              ) : null}

              {shareMode === "USERS" && shareableUsers.length > 0 ? (
                <div className="flex flex-wrap gap-2">
                  {shareableUsers.map((u) => (
                    <label
                      key={u.user_id}
                      className="inline-flex cursor-pointer items-center gap-1.5 rounded-lg border border-border bg-surface px-2.5 py-1"
                    >
                      <input
                        type="checkbox"
                        checked={sharedUsers.includes(u.user_id)}
                        onChange={() =>
                          setSharedUsers((prev) =>
                            prev.includes(u.user_id)
                              ? prev.filter((id) => id !== u.user_id)
                              : [...prev, u.user_id],
                          )
                        }
                        className="h-3.5 w-3.5 rounded"
                      />
                      <span>
                        {u.display_name} (@{u.username})
                      </span>
                    </label>
                  ))}
                </div>
              ) : null}

              <Button type="submit" size="sm" disabled={isUpdatingAcl}>
                Lưu quyền người xem
              </Button>
            </form>
          ) : null}

          {kpi ? (
            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
              <Card className="bg-navy-900 text-on-navy">
                <CardContent className="p-4">
                  <p className="text-xs text-on-navy-muted">Tổng doanh thu</p>
                  <p className="mt-1 text-xl font-bold tabular-nums">
                    {formatCurrency(kpi.gross_revenue ?? 0, currency)}
                  </p>
                </CardContent>
              </Card>
              <Card>
                <CardContent className="p-4">
                  <p className="text-xs text-text-muted">Số đơn hàng</p>
                  <p className="mt-1 text-xl font-bold text-on-surface tabular-nums">
                    {formatNumberVi(kpi.distinct_orders ?? 0)}
                  </p>
                </CardContent>
              </Card>
              <Card>
                <CardContent className="p-4">
                  <p className="text-xs text-text-muted">Số lượng đã bán</p>
                  <p className="mt-1 text-xl font-bold text-on-surface tabular-nums">
                    {formatNumberVi(kpi.units_sold ?? 0)}
                  </p>
                </CardContent>
              </Card>
              <Card>
                <CardContent className="p-4">
                  <p className="text-xs text-text-muted">
                    Giá trị đơn bình quân
                  </p>
                  <p className="mt-1 text-xl font-bold text-on-surface tabular-nums">
                    {kpi.average_order_value !== null &&
                    kpi.average_order_value !== undefined
                      ? formatCurrency(kpi.average_order_value, currency)
                      : "Không xác định"}
                  </p>
                </CardContent>
              </Card>
            </div>
          ) : null}

          <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
            {topProd?.items ? (
              <Card>
                <CardContent className="space-y-2 p-4">
                  <p className="text-sm font-semibold text-on-surface">
                    Sản phẩm bán chạy tại thời điểm chụp
                  </p>
                  {topProd.items.length === 0 ? (
                    <p className="text-xs text-text-muted">
                      Không có giao dịch trong kỳ lọc.
                    </p>
                  ) : (
                    <div className="divide-y divide-border/70 text-xs">
                      {topProd.items.map((item, idx) => (
                        <div
                          key={`${item.product_name}-${idx}`}
                          className="flex items-center justify-between gap-2 py-1.5"
                        >
                          <span className="font-medium text-on-surface">
                            {idx + 1}. {item.product_name}
                          </span>
                          <span className="font-semibold text-on-surface tabular-nums">
                            {formatCurrency(item.revenue, currency)}
                          </span>
                        </div>
                      ))}
                    </div>
                  )}
                </CardContent>
              </Card>
            ) : null}

            {branch ? (
              <Card>
                <CardContent className="space-y-1.5 p-4 text-xs">
                  <p className="text-sm font-semibold text-on-surface">
                    Hiệu suất chi nhánh tại thời điểm chụp
                  </p>
                  <p className="text-text-secondary">
                    Đã gắn chi nhánh:{" "}
                    <strong className="text-on-surface tabular-nums">
                      {formatCurrency(branch.mapped_revenue ?? 0, currency)}
                    </strong>{" "}
                    ({(branch.coverage_pct ?? 0).toFixed(1).replace(".", ",")}%)
                  </p>
                  <p className="text-text-secondary">
                    Chưa phân bổ:{" "}
                    <strong className="text-on-surface tabular-nums">
                      {formatCurrency(branch.unmapped_revenue ?? 0, currency)}
                    </strong>
                  </p>
                </CardContent>
              </Card>
            ) : null}

            {quality ? (
              <Card data-testid="snapshot-modal-quality-block">
                <CardContent className="space-y-1.5 p-4 text-xs">
                  <p className="text-sm font-semibold text-on-surface">
                    Chất lượng dữ liệu tại thời điểm chụp
                  </p>
                  <p className="text-text-secondary">
                    Điểm tổng hợp:{" "}
                    <strong className="text-on-surface tabular-nums">
                      {quality.overall_score_pct !== null &&
                      quality.overall_score_pct !== undefined
                        ? `${quality.overall_score_pct.toFixed(2).replace(".", ",")}%`
                        : "Chưa xác định"}
                    </strong>
                  </p>
                  <p className="text-text-secondary">
                    Bản ghi hợp lệ:{" "}
                    <strong className="text-on-surface tabular-nums">
                      {formatNumberVi(quality.valid_row_count ?? 0)}
                    </strong>
                  </p>
                </CardContent>
              </Card>
            ) : null}

            {forecast ? (
              <Card>
                <CardContent className="space-y-1.5 p-4 text-xs">
                  <p className="text-sm font-semibold text-on-surface">
                    Dự báo doanh thu ngắn hạn
                  </p>
                  {forecast.available ? (
                    <p className="text-text-secondary">
                      Dự kiến {forecast.horizon_days ?? 7} ngày sau mốc chốt:{" "}
                      <strong className="text-on-surface tabular-nums">
                        {formatCurrency(
                          forecast.total_predicted_revenue ?? 0,
                          currency,
                        )}
                      </strong>
                    </p>
                  ) : (
                    <p className="text-text-muted">
                      {stripRawSnapshotIdsVi(forecast.reason)}
                    </p>
                  )}
                </CardContent>
              </Card>
            ) : null}

            {anomalySnap ? (
              <Card>
                <CardContent className="space-y-1.5 p-4 text-xs">
                  <p className="text-sm font-semibold text-on-surface">
                    Bất thường & sự kiện nổi bật
                  </p>
                  <p className="text-text-secondary tabular-nums">
                    Tổng sự kiện:{" "}
                    <strong className="text-on-surface">
                      {formatNumberVi(anomalySnap.total_events ?? 0)}
                    </strong>{" "}
                    · Mức cao:{" "}
                    <strong className="text-danger-text">
                      {formatNumberVi(anomalySnap.high_severity_count ?? 0)}
                    </strong>
                  </p>
                </CardContent>
              </Card>
            ) : null}

            {assistantSnap ? (
              <Card>
                <CardContent className="space-y-1.5 p-4 text-xs">
                  <p className="text-sm font-semibold text-on-surface">
                    Trợ lý phân tích & dẫn chứng
                  </p>
                  <p className="text-text-secondary tabular-nums">
                    Trạng thái:{" "}
                    <strong className="text-on-surface">
                      {assistantSnap.can_generate
                        ? "Sẵn sàng"
                        : "Tạm thời chưa sẵn sàng"}
                    </strong>{" "}
                    · Công cụ đọc:{" "}
                    <strong className="text-on-surface">
                      {formatNumberVi(assistantSnap.available_tools_count ?? 0)}
                    </strong>
                  </p>
                </CardContent>
              </Card>
            ) : null}

            {inventoryOpsSnap ? (
              <Card>
                <CardContent className="space-y-1.5 p-4 text-xs">
                  <p className="text-sm font-semibold text-on-surface">
                    Tồn kho, điều chuyển &amp; lợi nhuận gộp tại thời điểm chụp
                  </p>
                  <p className="text-text-secondary tabular-nums">
                    Khả dụng:{" "}
                    <strong className="text-on-surface">
                      {formatNumberVi(
                        inventoryOpsSnap.total_sellable_units ??
                          inventoryOpsSnap.total_on_hand_units ??
                          0,
                      )}
                    </strong>{" "}
                    · Đang vận chuyển:{" "}
                    <strong className="text-warning-text">
                      {formatNumberVi(
                        inventoryOpsSnap.total_in_transit_units ?? 0,
                      )}
                    </strong>{" "}
                    · Tổng sở hữu:{" "}
                    <strong className="text-on-surface">
                      {formatNumberVi(inventoryOpsSnap.total_owned_units ?? 0)}
                    </strong>
                    {(inventoryOpsSnap.pending_po_inbound_units ?? 0) > 0 ? (
                      <>
                        {" "}
                        · Chờ nhập mua:{" "}
                        <strong className="text-primary">
                          {formatNumberVi(
                            inventoryOpsSnap.pending_po_inbound_units ?? 0,
                          )}
                        </strong>
                      </>
                    ) : null}
                  </p>
                  {inventoryOpsSnap.net_revenue_after_returns_vnd !==
                  undefined ? (
                    <p className="text-text-secondary tabular-nums">
                      Doanh thu sau trả:{" "}
                      <strong className="text-on-surface">
                        {formatCurrency(
                          Number(
                            inventoryOpsSnap.net_revenue_after_returns_vnd || 0,
                          ),
                          currency,
                        )}
                      </strong>{" "}
                      · Lợi nhuận gộp xác thực:{" "}
                      <strong className="text-on-surface">
                        {inventoryOpsSnap.verified_gross_profit_vnd !== null &&
                        inventoryOpsSnap.verified_gross_profit_vnd !== undefined
                          ? formatCurrency(
                              Number(
                                inventoryOpsSnap.verified_gross_profit_vnd,
                              ),
                              currency,
                            )
                          : "Chưa xác định"}
                      </strong>
                    </p>
                  ) : null}
                </CardContent>
              </Card>
            ) : null}

            {customerSnap ? (
              <Card>
                <CardContent className="space-y-1.5 p-4 text-xs">
                  <p className="text-sm font-semibold text-on-surface">
                    Khách hàng &amp; tỷ lệ quay lại tại thời điểm chụp
                  </p>
                  <p className="text-text-secondary tabular-nums">
                    Đơn có mã khách:{" "}
                    <strong className="text-on-surface">
                      {formatNumberVi(
                        customerSnap.identified_orders_in_window ?? 0,
                      )}
                    </strong>{" "}
                    · Đơn khách lẻ:{" "}
                    <strong className="text-on-surface">
                      {formatNumberVi(
                        customerSnap.anonymous_orders_in_window ?? 0,
                      )}
                    </strong>{" "}
                    · Khách định danh:{" "}
                    <strong className="text-on-surface">
                      {formatNumberVi(
                        customerSnap.active_identified_customers_in_window ?? 0,
                      )}
                    </strong>
                  </p>
                  {customerSnap.returning_customer_rate_pct !== null &&
                  customerSnap.returning_customer_rate_pct !== undefined ? (
                    <p className="text-text-secondary tabular-nums">
                      Tỷ lệ quay lại:{" "}
                      <strong className="text-on-surface">
                        {customerSnap.returning_customer_rate_pct
                          .toFixed(2)
                          .replace(".", ",")}
                        %
                      </strong>
                    </p>
                  ) : null}
                </CardContent>
              </Card>
            ) : null}

            {marketingSnap ? (
              <Card>
                <CardContent className="space-y-1.5 p-4 text-xs">
                  <p className="text-sm font-semibold text-on-surface">
                    Chiến dịch khuyến mãi &amp; mã ưu đãi tại thời điểm chụp
                  </p>
                  <p className="text-text-secondary tabular-nums">
                    Đang chạy:{" "}
                    <strong className="text-on-surface">
                      {formatNumberVi(
                        marketingSnap.active_campaigns_count ?? 0,
                      )}
                    </strong>{" "}
                    · Đơn gắn mã:{" "}
                    <strong className="text-on-surface">
                      {formatNumberVi(
                        marketingSnap.attributed_orders_in_window ?? 0,
                      )}
                    </strong>{" "}
                    · Chiết khấu đã cấp:{" "}
                    <strong className="text-on-surface">
                      {formatCurrency(
                        Number(marketingSnap.total_discount_given_vnd || 0),
                        currency,
                      )}
                    </strong>
                  </p>
                </CardContent>
              </Card>
            ) : null}

            {trendSnap ? (
              <Card>
                <CardContent className="space-y-1 p-4 text-xs">
                  <p className="text-sm font-semibold text-on-surface">
                    Xu hướng doanh thu tại thời điểm chụp
                  </p>
                  <p className="text-text-secondary tabular-nums">
                    Độ mịn tổng hợp:{" "}
                    <strong className="text-on-surface">
                      {trendSnap.grain === "week"
                        ? "Theo tuần"
                        : trendSnap.grain === "month"
                          ? "Theo tháng"
                          : "Theo ngày"}
                    </strong>{" "}
                    · Số mốc quan sát:{" "}
                    <strong className="text-on-surface">
                      {formatNumberVi(trendSnap.points_count ?? 0)}
                    </strong>
                  </p>
                </CardContent>
              </Card>
            ) : null}

            {categorySnap ? (
              <Card>
                <CardContent className="space-y-1 p-4 text-xs">
                  <p className="text-sm font-semibold text-on-surface">
                    Cơ cấu danh mục tại thời điểm chụp
                  </p>
                  <p className="text-text-secondary tabular-nums">
                    Tổng doanh thu phân bổ:{" "}
                    <strong className="text-on-surface">
                      {formatCurrency(categorySnap.total_revenue ?? 0, currency)}
                    </strong>{" "}
                    · Danh mục phát sinh:{" "}
                    <strong className="text-on-surface">
                      {formatNumberVi(categorySnap.items?.length ?? 0)}
                    </strong>
                  </p>
                </CardContent>
              </Card>
            ) : null}

            {varianceSnap ? (
              <Card>
                <CardContent className="space-y-1 p-4 text-xs">
                  <p className="text-sm font-semibold text-on-surface">
                    Động lực chênh lệch doanh thu tại thời điểm chụp
                  </p>
                  <p className="text-text-secondary tabular-nums">
                    Trạng thái:{" "}
                    <strong className="text-on-surface">
                      {varianceSnap.status === "READY"
                        ? "Đã đối chiếu kỳ trước"
                        : "Không bật so sánh kỳ"}
                    </strong>
                    {typeof varianceSnap.delta_revenue_vnd === "number" ? (
                      <>
                        {" "}
                        · Chênh lệch:{" "}
                        <strong className="text-on-surface">
                          {formatCurrency(varianceSnap.delta_revenue_vnd, currency)}
                        </strong>
                      </>
                    ) : null}
                  </p>
                </CardContent>
              </Card>
            ) : null}

            {sourceSyncSnap ? (
              <Card>
                <CardContent className="space-y-1 p-4 text-xs">
                  <p className="text-sm font-semibold text-on-surface">
                    Đồng bộ nguồn dữ liệu &amp; hàng đợi tại thời điểm chụp
                  </p>
                  <p className="text-text-secondary tabular-nums">
                    Đang chờ:{" "}
                    <strong className="text-on-surface">
                      {formatNumberVi(sourceSyncSnap.queued_jobs ?? 0)}
                    </strong>{" "}
                    · Đang chạy:{" "}
                    <strong className="text-on-surface">
                      {formatNumberVi(sourceSyncSnap.running_jobs ?? 0)}
                    </strong>
                  </p>
                </CardContent>
              </Card>
            ) : null}

            {priorityRecSnap?.note ? (
              <Card>
                <CardContent className="space-y-1 p-4 text-xs">
                  <p className="text-sm font-semibold text-on-surface">
                    Khuyến nghị vận hành ưu tiên tại thời điểm chụp
                  </p>
                  <p className="text-text-secondary">
                    {stripRawSnapshotIdsVi(priorityRecSnap.note)}
                  </p>
                </CardContent>
              </Card>
            ) : null}

            {recommenderSnap ? (
              <Card>
                <CardContent className="space-y-1.5 p-4 text-xs">
                  <p className="text-sm font-semibold text-on-surface">
                    Mua kèm &amp; gợi ý sản phẩm tại thời điểm chụp
                  </p>
                  <p className="text-text-secondary tabular-nums">
                    Luật mua kèm:{" "}
                    <strong className="text-on-surface">
                      {formatNumberVi(
                        recommenderSnap.active_association_rules_count ?? 0,
                      )}
                    </strong>{" "}
                    · Giỏ từ 2 món:{" "}
                    <strong className="text-on-surface">
                      {formatNumberVi(
                        recommenderSnap.multi_item_baskets_count ?? 0,
                      )}
                    </strong>
                    {recommenderSnap.basket_hit_rate_at_5_pct ? (
                      <>
                        {" "}
                        · Đoán trúng 5 gợi ý đầu:{" "}
                        <strong className="text-on-surface">
                          {String(
                            recommenderSnap.basket_hit_rate_at_5_pct,
                          ).replace(".", ",")}
                          %
                        </strong>
                      </>
                    ) : null}
                  </p>
                </CardContent>
              </Card>
            ) : null}

            {targetProgressSnap?.causal_measured_summary ? (
              <Card>
                <CardContent className="space-y-1.5 p-4 text-xs">
                  <p className="text-sm font-semibold text-on-surface">
                    Đo lường tác động có đối chứng tại thời điểm chụp
                  </p>
                  <p className="text-text-secondary tabular-nums">
                    Nghiên cứu:{" "}
                    <strong className="text-on-surface">
                      {formatNumberVi(
                        targetProgressSnap.causal_measured_summary
                          .total_studies_count ?? 0,
                      )}
                    </strong>{" "}
                    · Đã đo lường:{" "}
                    <strong className="text-on-surface">
                      {formatNumberVi(
                        targetProgressSnap.causal_measured_summary
                          .evaluated_studies_count ?? 0,
                      )}
                    </strong>
                  </p>
                </CardContent>
              </Card>
            ) : null}
          </div>

          <div className="flex flex-wrap gap-1.5 pt-1">
            {snapshot.widgets.map((w) => (
              <Badge key={w.widget_id} variant="neutral">
                {WIDGET_TITLES_FALLBACK_VI[w.widget_id]}
              </Badge>
            ))}
          </div>
        </div>
      </div>
    </div>
  );
}
