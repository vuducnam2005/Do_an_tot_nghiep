"use client";

import { useState } from "react";
import Link from "next/link";
import {
  AlertTriangle,
  CalendarClock,
  CheckCircle2,
  ChevronLeft,
  ChevronRight,
  Download,
  Info,
  Package,
  Plus,
  ShieldAlert,
  Warehouse,
} from "lucide-react";
import { getExpiryBucketTone } from "@/components/advisor/advisor-helpers";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { postUpdateInventoryLotStatus } from "@/lib/api/advisor-client";
import {
  formatCurrency,
  formatDateVi,
  formatNumberVi,
} from "@/lib/formatters/retail";
import { formatUserFacingError } from "@/lib/plain-language";
import { cn } from "@/lib/utils";
import type {
  AdvisorInventoryExpiryResponse,
  AdvisorStockFilter,
  InventoryLotItem,
} from "@/types/advisor";

interface AdvisorInventoryExpiryTabProps {
  data: AdvisorInventoryExpiryResponse;
  stockFilter: AdvisorStockFilter;
  page: number;
  canAdjustInventory: boolean;
  exporting: boolean;
  onChangeStockFilter: (next: AdvisorStockFilter) => void;
  onChangePage: (page: number) => void;
  onInspectProduct: (productId: string) => void;
  onOpenLotModal: (productId?: string) => void;
  onLotMutated: (message: string) => void;
  onExportCsv: () => void;
}

const STOCK_FILTERS: readonly { key: AdvisorStockFilter; label: string }[] = [
  { key: "all", label: "Toàn bộ tồn kho" },
  { key: "out_of_stock", label: "Hết hàng" },
  { key: "low_stock", label: "Sắp thiếu" },
  { key: "overstock", label: "Tồn cao / quay vòng chậm" },
  { key: "expiry_risk", label: "Cận hạn / quá hạn" },
  { key: "untracked_expiry", label: "Chưa có hạn dùng" },
] as const;

type ExpiryWindowFilter = "ALL" | "EXPIRED" | "7D" | "14D" | "30D" | "NO_EXPIRY" | "HEALTHY";

export function AdvisorInventoryExpiryTab({
  data,
  stockFilter,
  page,
  canAdjustInventory,
  exporting,
  onChangeStockFilter,
  onChangePage,
  onInspectProduct,
  onOpenLotModal,
  onLotMutated,
  onExportCsv,
}: AdvisorInventoryExpiryTabProps) {
  const [windowFilter, setWindowFilter] = useState<ExpiryWindowFilter>("ALL");
  const [busyLotId, setBusyLotId] = useState<string | null>(null);
  const [lotActionErr, setLotActionErr] = useState("");
  const canSeeCost = data.scope.cost_visibility === "VISIBLE";

  const expiredLotsCount = data.urgent_lots.filter(
    (lt) => lt.expiry_bucket === "EXPIRED",
  ).length;
  const near7dLotsCount = data.urgent_lots.filter(
    (lt) => lt.days_until_expiry !== null && lt.days_until_expiry >= 0 && lt.days_until_expiry <= 7,
  ).length;
  const near14dLotsCount =
    data.near_14d_lots_count ??
    data.urgent_lots.filter(
      (lt) =>
        lt.days_until_expiry !== null &&
        lt.days_until_expiry >= 0 &&
        lt.days_until_expiry <= 14,
    ).length;
  const near30dLotsCount = data.urgent_lots.filter(
    (lt) => lt.days_until_expiry !== null && lt.days_until_expiry >= 0 && lt.days_until_expiry <= 30,
  ).length;

  const filteredLots = data.urgent_lots.filter((lt) => {
    if (windowFilter === "ALL") return true;
    if (windowFilter === "EXPIRED") return lt.expiry_bucket === "EXPIRED";
    if (windowFilter === "7D") {
      return lt.days_until_expiry !== null && lt.days_until_expiry >= 0 && lt.days_until_expiry <= 7;
    }
    if (windowFilter === "14D") {
      return lt.days_until_expiry !== null && lt.days_until_expiry >= 0 && lt.days_until_expiry <= 14;
    }
    if (windowFilter === "30D") {
      return lt.days_until_expiry !== null && lt.days_until_expiry >= 0 && lt.days_until_expiry <= 30;
    }
    if (windowFilter === "NO_EXPIRY") return lt.expiry_bucket === "NO_EXPIRY";
    return lt.expiry_bucket === "HEALTHY";
  });

  async function handleLotAction(
    lot: InventoryLotItem,
    action: "QUARANTINE" | "INSPECT" | "RELEASE",
  ) {
    setLotActionErr("");
    setBusyLotId(lot.public_id);
    try {
      const note =
        action === "QUARANTINE"
          ? `Cách ly lô ${lot.lot_code} để kiểm tra hạn dùng theo quy trình kho`
          : action === "RELEASE"
            ? `Mở lại lô ${lot.lot_code} sau khi xác nhận còn hạn đạt chuẩn`
            : `Đã kiểm tra thực tế lô ${lot.lot_code} tại ${lot.location_name}`;
      await postUpdateInventoryLotStatus(lot.public_id, {
        action,
        note,
      });
      onLotMutated(
        action === "QUARANTINE"
          ? `Đã chuyển lô ${lot.lot_code} sang trạng thái cách ly.`
          : action === "RELEASE"
            ? `Đã mở lại lô ${lot.lot_code}.`
            : `Đã ghi nhận kiểm tra lô ${lot.lot_code}.`,
      );
    } catch (err) {
      setLotActionErr(formatUserFacingError(err));
    } finally {
      setBusyLotId(null);
    }
  }

  return (
    <div className="space-y-5" data-testid="advisor-panel-inventory">
      {/* Honest As-Of Date Banner separating Inventory/Expiry Today vs Historical Sales Period */}
      <div className="flex flex-col gap-3 rounded-xl border border-primary/20 bg-primary/5 p-3.5 sm:flex-row sm:items-center sm:justify-between">
        <div className="flex items-start gap-2.5 text-xs text-on-surface">
          <CalendarClock
            className="mt-0.5 h-4 w-4 shrink-0 text-primary"
            aria-hidden="true"
          />
          <p className="leading-relaxed">{data.inventory_as_of_note_vi}</p>
        </div>
        <div className="flex shrink-0 flex-wrap items-center gap-2">
          {canAdjustInventory ? (
            <Button
              size="sm"
              onClick={() => onOpenLotModal()}
              data-testid="advisor-open-lot-modal-btn"
            >
              <Plus className="h-3.5 w-3.5" aria-hidden="true" />
              <span>Nhập lô / hạn dùng</span>
            </Button>
          ) : null}
          <Button
            size="sm"
            variant="outline"
            onClick={onExportCsv}
            disabled={exporting}
          >
            <Download className="h-3.5 w-3.5" aria-hidden="true" />
            <span>{exporting ? "Đang xuất…" : "Xuất tồn kho"}</span>
          </Button>
          <Link
            href="/inventory"
            prefetch={false}
            className="inline-flex h-8 items-center gap-1.5 rounded-lg border border-border bg-surface px-2.5 text-xs font-medium text-on-surface hover:bg-neutral"
          >
            <Warehouse className="h-3.5 w-3.5 text-primary" aria-hidden="true" />
            <span>Mở sổ kho</span>
          </Link>
        </div>
      </div>

      {/* Stock Position Summary Cards (Interactive quick filters) */}
      <div className="grid grid-cols-1 gap-3.5 sm:grid-cols-2 xl:grid-cols-4">
        <button
          type="button"
          onClick={() => onChangeStockFilter("all")}
          className="cursor-pointer rounded-xl border border-border bg-surface p-4 text-left shadow-xs transition-colors hover:border-primary/40 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
        >
          <span className="text-xs text-text-secondary">
            Tồn khả dụng hiện tại
          </span>
          <p className="mt-1.5 text-2xl font-bold tabular-nums text-on-surface">
            {formatNumberVi(data.total_sellable_units)}
          </p>
          <p className="mt-1 text-xs text-text-muted">
            Tổng tồn {formatNumberVi(data.total_on_hand_units)} • Giữ chỗ{" "}
            {formatNumberVi(data.total_reserved_units)} • Đang về{" "}
            {formatNumberVi(data.total_inbound_units)}
          </p>
        </button>

        <button
          type="button"
          onClick={() =>
            onChangeStockFilter(
              data.out_of_stock_count > 0 ? "out_of_stock" : "low_stock",
            )
          }
          className="cursor-pointer rounded-xl border border-border bg-surface p-4 text-left shadow-xs transition-colors hover:border-primary/40 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
        >
          <span className="text-xs text-text-secondary">
            Nguy cơ thiếu hàng
          </span>
          <p className="mt-1.5 text-2xl font-bold tabular-nums text-danger-text">
            {formatNumberVi(data.out_of_stock_count)} hết ·{" "}
            {formatNumberVi(data.low_stock_count)} sắp thiếu
          </p>
          <p className="mt-1 text-xs text-text-muted">
            {data.supplier_terms_configured_count > 0
              ? `${formatNumberVi(data.supplier_terms_configured_count)} mặt hàng đã có điều khoản nhà cung cấp`
              : "Chưa có điều khoản giao hàng nhà cung cấp — chưa tự sinh lượng đặt"}
          </p>
        </button>

        <button
          type="button"
          onClick={() => onChangeStockFilter("overstock")}
          className="cursor-pointer rounded-xl border border-border bg-surface p-4 text-left shadow-xs transition-colors hover:border-primary/40 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
        >
          <span className="text-xs text-text-secondary">
            Tồn cao / quay vòng chậm
          </span>
          <p className="mt-1.5 text-2xl font-bold tabular-nums text-warning-text">
            {formatNumberVi(data.overstock_count)} mặt hàng
          </p>
          <p className="mt-1 text-xs text-text-muted">
            Ước lượng đủ bán ≥ 60 ngày hoặc vượt 3 lần ngưỡng định mức
          </p>
        </button>

        <button
          type="button"
          onClick={() => onChangeStockFilter("untracked_expiry")}
          className="cursor-pointer rounded-xl border border-border bg-surface p-4 text-left shadow-xs transition-colors hover:border-primary/40 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
        >
          <span className="text-xs text-text-secondary">
            Độ phủ theo dõi lô &amp; hạn dùng
          </span>
          <p className="mt-1.5 text-2xl font-bold tabular-nums text-on-surface">
            {data.lot_coverage_pct !== null
              ? `${data.lot_coverage_pct.toFixed(1).replace(".", ",")}%`
              : "0%"}
          </p>
          <p className="mt-1 text-xs text-text-muted">
            Đã gắn lô {formatNumberVi(data.total_tracked_lot_units)} • Chưa có hạn dùng{" "}
            {formatNumberVi(data.untracked_stock_units)} (
            {formatNumberVi(data.untracked_products_count)} mặt hàng)
          </p>
        </button>
      </div>

      {/* Expiry Buckets (Mutually Exclusive) + Honest Empty Lot State */}
      <Card>
        <CardHeader className="pb-2">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <CardTitle className="text-sm">
                Theo dõi lô hàng & hạn sử dụng (mốc{" "}
                {formatDateVi(data.scope.expiry_evaluation_date)})
              </CardTitle>
              <CardDescription className="text-xs">
                Các khoảng thời gian loại trừ nhau hoàn toàn; đếm tách biệt số lô, số mặt hàng và số lượng đơn vị
              </CardDescription>
            </div>
            {data.has_lot_data ? (
              <div className="flex flex-wrap items-center gap-1" role="group" aria-label="Lọc mốc hạn sử dụng 7/14/30 ngày">
                {(
                  [
                    { key: "ALL", label: `Tất cả lô (${data.urgent_lots.length})` },
                    { key: "EXPIRED", label: `Quá hạn (${expiredLotsCount})` },
                    { key: "7D", label: `≤ 7 ngày (${near7dLotsCount})` },
                    { key: "14D", label: `≤ 14 ngày (${near14dLotsCount})` },
                    { key: "30D", label: `≤ 30 ngày (${near30dLotsCount})` },
                    { key: "NO_EXPIRY", label: "Không gắn hạn" },
                  ] as const
                ).map((opt) => (
                  <button
                    key={opt.key}
                    type="button"
                    onClick={() => setWindowFilter(opt.key)}
                    data-testid={`advisor-expiry-window-${opt.key.toLowerCase()}`}
                    className={cn(
                      "cursor-pointer rounded-md px-2 py-1 text-[11px] font-medium transition-colors",
                      windowFilter === opt.key
                        ? "bg-primary text-white"
                        : "border border-border text-text-secondary hover:bg-neutral",
                    )}
                  >
                    {opt.label}
                  </button>
                ))}
              </div>
            ) : null}
          </div>
        </CardHeader>
        <CardContent className="space-y-4 pt-1">
          <div className="grid grid-cols-2 gap-2.5 sm:grid-cols-3 lg:grid-cols-6">
            {data.expiry_buckets.map((bk) => {
              const tone = getExpiryBucketTone(bk.bucket);
              return (
                <div
                  key={bk.bucket}
                  className={cn(
                    "rounded-xl border p-3 text-xs",
                    tone === "danger" && bk.units_quantity > 0
                      ? "border-red-200 bg-red-50/50"
                      : tone === "warning" && bk.units_quantity > 0
                        ? "border-amber-200 bg-amber-50/50"
                        : "border-border bg-surface-subtle/40",
                  )}
                >
                  <p className="font-medium text-text-secondary">
                    {bk.label_vi}
                  </p>
                  <p className="mt-1 text-lg font-bold tabular-nums text-on-surface">
                    {formatNumberVi(bk.units_quantity)}{" "}
                    <span className="text-[11px] font-normal text-text-muted">
                      đv
                    </span>
                  </p>
                  <p className="mt-0.5 text-[11px] text-text-muted">
                    {formatNumberVi(bk.lots_count)} lô ·{" "}
                    {formatNumberVi(bk.distinct_products_count)} mặt hàng
                  </p>
                  {canSeeCost && bk.estimated_value_vnd !== null && bk.lots_count > 0 ? (
                    <p className="mt-0.5 text-[11px] font-medium tabular-nums text-on-surface">
                      {formatCurrency(bk.estimated_value_vnd)}
                    </p>
                  ) : null}
                </div>
              );
            })}
          </div>

          {lotActionErr ? (
            <div className="flex items-start gap-2 rounded-lg border border-red-200 bg-red-50 p-3 text-xs text-red-800">
              <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
              <span>{lotActionErr}</span>
            </div>
          ) : null}

          {!data.has_lot_data ? (
            <div
              className="flex flex-col items-start justify-between gap-3 rounded-xl border border-dashed border-amber-300 bg-amber-50/40 p-4 sm:flex-row sm:items-center"
              data-testid="advisor-no-lot-data-banner"
            >
              <div className="flex items-start gap-2.5 text-xs">
                <Info
                  className="mt-0.5 h-4 w-4 shrink-0 text-amber-700"
                  aria-hidden="true"
                />
                <div className="space-y-1">
                  <p className="font-semibold text-on-surface">
                    Chưa có thông tin hạn dùng được ghi nhận trong phạm vi này
                  </p>
                  <p className="leading-relaxed text-text-secondary">
                    Hiện toàn bộ {formatNumberVi(data.untracked_stock_units)} đơn vị tồn
                    ({formatNumberVi(data.untracked_products_count)} mặt hàng) đang ở nhóm
                    chưa gắn lô. <strong>Chưa có dữ liệu hạn dùng không có nghĩa là không có hàng cận hạn.</strong>{" "}
                    Quản lý kho có thể gắn lô lẻ hoặc nhập hàng loạt từ CSV để kích hoạt cảnh báo hạn sử dụng.
                  </p>
                </div>
              </div>
              {canAdjustInventory ? (
                <Button
                  size="sm"
                  onClick={() => onOpenLotModal()}
                  className="shrink-0"
                >
                  <Plus className="h-3.5 w-3.5" aria-hidden="true" />
                  <span>Bổ sung thông tin lô</span>
                </Button>
              ) : null}
            </div>
          ) : filteredLots.length === 0 ? (
            <p className="py-4 text-center text-xs text-text-secondary">
              Không có lô hàng nào thuộc nhóm hạn dùng đang lọc.
            </p>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead>
                  <tr className="border-b border-border text-text-secondary">
                    <th className="py-2 pr-2 font-medium">Lô / Mặt hàng</th>
                    <th className="px-2 py-2 font-medium">Chi nhánh</th>
                    <th className="px-2 py-2 font-medium">Hạn sử dụng</th>
                    <th className="px-2 py-2 text-right font-medium">
                      Còn lại / Cách ly
                    </th>
                    {canSeeCost ? (
                      <th className="px-2 py-2 text-right font-medium">
                        Giá trị tồn lô
                      </th>
                    ) : null}
                    <th className="py-2 pl-2 text-right font-medium">
                      Xử lý kiểm kho
                    </th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-border">
                  {filteredLots.map((lot) => {
                    const tone = getExpiryBucketTone(lot.expiry_bucket);
                    const isExpired = lot.expiry_bucket === "EXPIRED";
                    return (
                      <tr key={lot.public_id}>
                        <td className="py-2.5 pr-2">
                          <div className="flex flex-wrap items-center gap-1.5">
                            <span className="font-mono text-[11px] font-semibold text-on-surface">
                              {lot.lot_code}
                            </span>
                            <Badge
                              variant={
                                tone === "danger"
                                  ? "danger"
                                  : tone === "warning"
                                    ? "warning"
                                    : tone === "success"
                                      ? "success"
                                      : "neutral"
                              }
                            >
                              {lot.expiry_bucket_label_vi}
                            </Badge>
                            {lot.status === "QUARANTINED" ||
                            lot.status === "EXPIRED_BLOCKED" ? (
                              <Badge variant="danger">Đã cách ly</Badge>
                            ) : null}
                          </div>
                          <button
                            type="button"
                            onClick={() => onInspectProduct(lot.product_id)}
                            className="mt-0.5 text-left font-medium text-on-surface hover:text-primary hover:underline"
                          >
                            {lot.product_name}
                          </button>
                        </td>
                        <td className="px-2 py-2.5 text-text-secondary">
                          {lot.location_name}
                        </td>
                        <td className="px-2 py-2.5 tabular-nums">
                          {lot.expiry_date ? (
                            <div>
                              <span className="font-medium text-on-surface">
                                {formatDateVi(lot.expiry_date)}
                              </span>
                              <div className="text-[11px] text-text-muted">
                                {lot.days_until_expiry !== null
                                  ? lot.days_until_expiry < 0
                                    ? `Quá hạn ${Math.abs(lot.days_until_expiry)} ngày`
                                    : lot.days_until_expiry === 0
                                      ? "Hết hạn hôm nay"
                                      : `Còn ${lot.days_until_expiry} ngày`
                                  : ""}
                              </div>
                            </div>
                          ) : (
                            <span className="text-text-muted">Không gắn hạn</span>
                          )}
                        </td>
                        <td className="px-2 py-2.5 text-right tabular-nums">
                          <span className="font-semibold text-on-surface">
                            {formatNumberVi(lot.remaining_quantity)}{" "}
                            {lot.unit ?? ""}
                          </span>
                          {lot.quarantined_quantity > 0 ? (
                            <div className="text-[11px] text-red-700">
                              Cách ly: {formatNumberVi(lot.quarantined_quantity)}
                            </div>
                          ) : null}
                        </td>
                        {canSeeCost ? (
                          <td className="px-2 py-2.5 text-right tabular-nums">
                            {lot.estimated_stock_value_vnd !== null ? (
                              <div>
                                <div className="font-medium">
                                  {formatCurrency(lot.estimated_stock_value_vnd)}
                                </div>
                                <div className="text-[10px] text-text-muted">
                                  {lot.cost_basis_label_vi}
                                </div>
                              </div>
                            ) : (
                              <span className="text-text-muted">Chưa rõ</span>
                            )}
                          </td>
                        ) : null}
                        <td className="py-2.5 pl-2 text-right">
                          {canAdjustInventory ? (
                            <div className="inline-flex items-center gap-1">
                              {lot.status === "ACTIVE" ? (
                                <Button
                                  size="sm"
                                  variant="outline"
                                  disabled={busyLotId === lot.public_id}
                                  onClick={() =>
                                    void handleLotAction(lot, "QUARANTINE")
                                  }
                                >
                                  <ShieldAlert
                                    className="h-3.5 w-3.5 text-red-600"
                                    aria-hidden="true"
                                  />
                                  <span>Cách ly</span>
                                </Button>
                              ) : !isExpired ? (
                                <Button
                                  size="sm"
                                  variant="outline"
                                  disabled={busyLotId === lot.public_id}
                                  onClick={() =>
                                    void handleLotAction(lot, "RELEASE")
                                  }
                                >
                                  <CheckCircle2
                                    className="h-3.5 w-3.5 text-emerald-600"
                                    aria-hidden="true"
                                  />
                                  <span>Mở lại</span>
                                </Button>
                              ) : (
                                <Button
                                  size="sm"
                                  variant="outline"
                                  disabled={busyLotId === lot.public_id}
                                  onClick={() =>
                                    void handleLotAction(lot, "INSPECT")
                                  }
                                >
                                  <span>Ghi kiểm tra</span>
                                </Button>
                              )}
                            </div>
                          ) : (
                            <span className="text-[11px] text-text-muted">
                              Chỉ xem
                            </span>
                          )}
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          )}
        </CardContent>
      </Card>

      {/* Stock Risk Table */}
      <Card>
        <CardHeader className="pb-2">
          <div className="flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
            <div>
              <CardTitle className="text-sm">
                Tồn kho & độ phủ theo mặt hàng ({formatNumberVi(data.total_stock_items)})
              </CardTitle>
              <CardDescription className="text-xs">
                Ngày đủ bán là ước lượng theo nhịp bán lịch sử (không chia cho 0, không phải dự báo AI)
              </CardDescription>
            </div>
            <div className="flex flex-wrap gap-1">
              {STOCK_FILTERS.map((f) => (
                <button
                  key={f.key}
                  type="button"
                  onClick={() => onChangeStockFilter(f.key)}
                  className={cn(
                    "cursor-pointer rounded-lg px-2.5 py-1 text-xs font-medium transition-colors",
                    stockFilter === f.key
                      ? "bg-primary text-white"
                      : "border border-border text-text-secondary hover:bg-neutral",
                  )}
                >
                  {f.label}
                </button>
              ))}
            </div>
          </div>
        </CardHeader>
        <CardContent className="pt-1">
          {data.stock_items.length === 0 ? (
            <p className="py-8 text-center text-xs text-text-secondary">
              Không có mặt hàng nào thuộc trạng thái tồn kho đang lọc.
            </p>
          ) : (
            <>
              <div className="overflow-x-auto">
                <table className="w-full text-left text-xs">
                  <thead>
                    <tr className="border-b border-border text-text-secondary">
                      <th className="py-2 pr-2 font-medium">Mặt hàng</th>
                      <th className="px-2 py-2 font-medium">Trạng thái tồn</th>
                      <th className="px-2 py-2 text-right font-medium">
                        Khả dụng / Ngưỡng
                      </th>
                      <th className="px-2 py-2 text-right font-medium">
                        Nhịp bán & đủ bán
                      </th>
                      <th className="px-2 py-2 text-right font-medium">
                        Gắn lô / Rủi ro hạn
                      </th>
                      <th className="py-2 pl-2 text-right font-medium">
                        Thao tác
                      </th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-border">
                    {data.stock_items.map((item) => (
                      <tr
                        key={item.product_id}
                        className="hover:bg-surface-subtle/60"
                      >
                        <td className="py-2.5 pr-2">
                          <button
                            type="button"
                            onClick={() => onInspectProduct(item.product_id)}
                            className="text-left font-semibold text-on-surface hover:text-primary hover:underline"
                          >
                            {item.product_name}
                          </button>
                          <div className="text-[11px] text-text-muted">
                            {item.category}
                          </div>
                        </td>
                        <td className="px-2 py-2.5">
                          <Badge
                            variant={
                              item.stock_risk_status === "OUT_OF_STOCK"
                                ? "danger"
                                : item.stock_risk_status === "LOW_STOCK" ||
                                    item.stock_risk_status === "OVERSTOCK"
                                  ? "warning"
                                  : item.stock_risk_status === "HEALTHY"
                                    ? "success"
                                    : "neutral"
                            }
                          >
                            {item.stock_risk_label_vi}
                          </Badge>
                        </td>
                        <td className="px-2 py-2.5 text-right tabular-nums">
                          <div className="font-semibold text-on-surface">
                            {formatNumberVi(item.sellable_quantity)}{" "}
                            {item.unit ?? ""}
                          </div>
                          <div className="text-[11px] text-text-muted">
                            Ngưỡng:{" "}
                            {item.reorder_level !== null
                              ? formatNumberVi(item.reorder_level)
                              : "Chưa đặt"}
                            {item.inbound_in_transit_quantity +
                              item.pending_po_inbound_quantity >
                            0
                              ? ` • Đang về ${formatNumberVi(item.inbound_in_transit_quantity + item.pending_po_inbound_quantity)}`
                              : ""}
                          </div>
                        </td>
                        <td className="px-2 py-2.5 text-right tabular-nums">
                          <div>
                            {item.estimated_days_of_cover !== null
                              ? `${item.estimated_days_of_cover.toFixed(1).replace(".", ",")} ngày`
                              : "Chưa tính được"}
                          </div>
                          <div className="text-[11px] text-text-muted">
                            {item.historical_daily_velocity > 0
                              ? `${item.historical_daily_velocity.toFixed(2).replace(".", ",")}/ngày`
                              : "Nhịp bán = 0"}
                          </div>
                        </td>
                        <td className="px-2 py-2.5 text-right tabular-nums">
                          {item.expired_units > 0 ? (
                            <span className="font-semibold text-red-700">
                              Quá hạn: {formatNumberVi(item.expired_units)}
                            </span>
                          ) : item.near_expiry_7d_units > 0 ? (
                            <span className="font-semibold text-amber-700">
                              ≤7 ngày: {formatNumberVi(item.near_expiry_7d_units)}
                            </span>
                          ) : item.tracked_lot_units > 0 ? (
                            <span className="text-emerald-700">
                              Đã gắn {formatNumberVi(item.tracked_lot_units)}
                            </span>
                          ) : (
                            <span className="text-text-muted">
                              Chưa gắn ({formatNumberVi(item.untracked_stock_units)})
                            </span>
                          )}
                        </td>
                        <td className="py-2.5 pl-2 text-right">
                          <div className="inline-flex items-center gap-1">
                            {canAdjustInventory && item.on_hand_quantity > 0 ? (
                              <Button
                                size="sm"
                                variant="outline"
                                onClick={() => onOpenLotModal(item.product_id)}
                              >
                                <Plus className="h-3 w-3" aria-hidden="true" />
                                <span>Lô</span>
                              </Button>
                            ) : null}
                            <Button
                              size="sm"
                              variant="outline"
                              onClick={() => onInspectProduct(item.product_id)}
                            >
                              <Package className="h-3.5 w-3.5" aria-hidden="true" />
                            </Button>
                          </div>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>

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
            </>
          )}
        </CardContent>
      </Card>
    </div>
  );
}
