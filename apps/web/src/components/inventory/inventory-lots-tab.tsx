"use client";

import { useCallback, useEffect, useState, type FormEvent } from "react";
import {
  AlertTriangle,
  CalendarClock,
  CheckCircle2,
  ChevronLeft,
  ChevronRight,
  Plus,
  ShieldAlert,
  ShieldCheck,
} from "lucide-react";
import {
  InventoryProductCombobox,
  type InventoryProductOption,
} from "@/components/inventory/inventory-product-combobox";
import { Badge } from "@/components/ui/badge";
import { FilterBar } from "@/components/ui/filter-bar";
import { HelpPopover } from "@/components/ui/popover";
import { FILTER_CONTROL } from "@/components/ui/segmented";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import {
  createInventoryLotRecord,
  fetchInventoryLots,
  updateInventoryLotRecordStatus,
} from "@/lib/api/client";
import {
  formatCurrency,
  formatDateVi,
  formatNumberVi,
} from "@/lib/formatters/retail";
import { formatUserFacingError } from "@/lib/plain-language";
import { useRealtimeDomains } from "@/lib/realtime/system-pulse-client";
import { cn, createClientActionKey } from "@/lib/utils";
import type {
  InventoryLotExpiryBucket,
  InventoryLotExpiryDateType,
  InventoryLotRecord,
  InventoryLotsListResponse,
  StockBalanceRow,
  StockLocationOption,
} from "@/types/inventory";

interface InventoryLotsTabProps {
  canAdjust: boolean;
  canViewCost: boolean;
  locations: StockLocationOption[];
  balances: StockBalanceRow[];
  initialLocationId?: string;
  initialQuery?: string;
  onRefreshAll: () => Promise<void>;
}

function getBucketVariant(
  bucket: InventoryLotExpiryBucket,
): "danger" | "warning" | "success" | "neutral" | "default" {
  switch (bucket) {
    case "EXPIRED":
    case "EXPIRING_TODAY":
      return "danger";
    case "EXPIRING_7D":
    case "EXPIRING_30D":
      return "warning";
    case "HEALTHY":
      return "success";
    default:
      return "neutral";
  }
}

function getLotStatusMeta(status: InventoryLotRecord["status"]): {
  label: string;
  variant: "danger" | "warning" | "success" | "neutral";
} {
  switch (status) {
    case "EXPIRED_BLOCKED":
      return { label: "Hết hạn — chặn bán", variant: "danger" };
    case "QUARANTINED":
      return { label: "Đang cách ly", variant: "warning" };
    case "DEPLETED":
      return { label: "Đã xuất hết", variant: "neutral" };
    default:
      return { label: "Đang lưu kho", variant: "success" };
  }
}

export function InventoryLotsTab({
  canAdjust,
  canViewCost,
  locations,
  balances,
  initialLocationId = "",
  initialQuery = "",
  onRefreshAll,
}: InventoryLotsTabProps) {
  const activeLocations = locations.filter((l) => !l.is_system_unknown);
  const distinctProducts: InventoryProductOption[] = Array.from(
    new Map(
      balances.map((b) => [
        b.external_product_id,
        {
          external_product_id: b.external_product_id,
          product_code: b.product_code,
          product_name: b.product_name,
        },
      ]),
    ).values(),
  ).sort((a, b) => a.product_name.localeCompare(b.product_name, "vi"));

  const [locationFilter, setLocationFilter] = useState(initialLocationId);
  const [bucketFilter, setBucketFilter] = useState<InventoryLotExpiryBucket | "">("");
  const [queryInput, setQueryInput] = useState(initialQuery);
  const [debouncedQuery, setDebouncedQuery] = useState(initialQuery);
  const [includeDepleted, setIncludeDepleted] = useState(false);
  const [page, setPage] = useState(1);

  const [data, setData] = useState<InventoryLotsListResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [errorMsg, setErrorMsg] = useState("");
  const [feedback, setFeedback] = useState<{
    kind: "success" | "error";
    text: string;
  } | null>(null);

  // Create lot form state
  const [formOpen, setFormOpen] = useState(false);
  const [lotLocId, setLotLocId] = useState(activeLocations[0]?.location_id ?? "");
  const [lotProdRef, setLotProdRef] = useState(
    distinctProducts[0]?.external_product_id ?? "",
  );
  const [lotCode, setLotCode] = useState("");
  const [lotQty, setLotQty] = useState("1");
  const [mfgDate, setMfgDate] = useState("");
  const [expDate, setExpDate] = useState("");
  const [expType, setExpType] = useState<InventoryLotExpiryDateType>("EXPIRY");
  const [lotNote, setLotNote] = useState("");
  const [savingLot, setSavingLot] = useState(false);

  // Inline action modal/panel state
  const [actionTarget, setActionTarget] = useState<{
    lot: InventoryLotRecord;
    action: "QUARANTINE" | "RELEASE" | "INSPECT";
  } | null>(null);
  const [actionNote, setActionNote] = useState("");
  const [actionQuarQty, setActionQuarQty] = useState("");
  const [acting, setActing] = useState(false);

  useEffect(() => {
    const t = window.setTimeout(() => {
      setDebouncedQuery(queryInput.trim());
      setPage(1);
    }, 180);
    return () => window.clearTimeout(t);
  }, [queryInput]);

  const loadLots = useCallback(
    async (signal?: AbortSignal, options?: { silent?: boolean }) => {
      const silent = Boolean(options?.silent);
      if (!silent) {
        setLoading(true);
        setErrorMsg("");
      }
      try {
        const res = await fetchInventoryLots(
          {
            locationId: locationFilter || undefined,
            bucket: bucketFilter || undefined,
            q: debouncedQuery || undefined,
            includeDepleted,
            page,
            pageSize: 20,
          },
          signal,
        );
        if (!signal?.aborted) {
          setData(res);
          setErrorMsg("");
        }
      } catch (err) {
        if (
          silent ||
          signal?.aborted ||
          (err instanceof DOMException && err.name === "AbortError")
        ) {
          return;
        }
        setErrorMsg(
          formatUserFacingError(
            err,
            "Không thể tải danh sách lô hàng và hạn sử dụng lúc này.",
          ),
        );
      } finally {
        if (!silent && !signal?.aborted) {
          setLoading(false);
        }
      }
    },
    [locationFilter, bucketFilter, debouncedQuery, includeDepleted, page],
  );

  useEffect(() => {
    const controller = new AbortController();
    const timer = window.setTimeout(() => {
      void loadLots(controller.signal);
    }, 0);
    return () => {
      window.clearTimeout(timer);
      controller.abort();
    };
  }, [loadLots]);

  useRealtimeDomains(
    ["inventory", "products_pricing", "sales", "commerce_orders", "purchasing_finance", "promotions_vouchers"],
    () => {
      void loadLots(undefined, { silent: true });
    },
    { debounceMs: 300 },
  );

  const effectiveLocId = lotLocId || activeLocations[0]?.location_id || "";
  const effectiveProdRef =
    lotProdRef || distinctProducts[0]?.external_product_id || "";

  const handleCreateLot = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (!canAdjust || savingLot) return;
    const qtyNum = Number(lotQty);
    if (!effectiveLocId) {
      setFeedback({ kind: "error", text: "Vui lòng chọn chi nhánh / kho lưu trữ." });
      return;
    }
    if (!effectiveProdRef) {
      setFeedback({ kind: "error", text: "Vui lòng chọn sản phẩm cần gắn lô." });
      return;
    }
    if (!lotCode.trim()) {
      setFeedback({ kind: "error", text: "Vui lòng nhập mã lô hàng." });
      return;
    }
    if (!Number.isInteger(qtyNum) || qtyNum <= 0) {
      setFeedback({ kind: "error", text: "Số lượng gắn lô phải là số nguyên lớn hơn 0." });
      return;
    }
    setSavingLot(true);
    setFeedback(null);
    try {
      const created = await createInventoryLotRecord({
        location_id: effectiveLocId,
        product_id: effectiveProdRef,
        lot_code: lotCode.trim(),
        quantity: qtyNum,
        manufactured_date: mfgDate || null,
        expiry_date: expDate || null,
        expiry_date_type: expDate ? expType : "NONE",
        note: lotNote.trim() || null,
        idempotency_key: createClientActionKey("lot"),
      });
      setFormOpen(false);
      setLotCode("");
      setLotQty("1");
      setMfgDate("");
      setExpDate("");
      setLotNote("");
      setFeedback({
        kind: "success",
        text: `Đã gắn lô ${created.lot_code} (${formatNumberVi(created.remaining_quantity)} ${created.unit || "đv"}) cho ${created.product_name}.`,
      });
      await Promise.all([loadLots(), onRefreshAll()]);
    } catch (err) {
      setFeedback({
        kind: "error",
        text: formatUserFacingError(
          err,
          "Không thể ghi nhận thông tin lô hàng lúc này.",
        ),
      });
    } finally {
      setSavingLot(false);
    }
  };

  const handleLotActionSubmit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (!actionTarget || !canAdjust || acting) return;
    if (actionNote.trim().length < 3) {
      setFeedback({
        kind: "error",
        text: "Vui lòng nhập ghi chú tối thiểu 3 ký tự để lưu lịch sử kiểm soát.",
      });
      return;
    }
    const quarNum =
      actionTarget.action === "QUARANTINE" && actionQuarQty.trim()
        ? Number(actionQuarQty.trim())
        : null;
    if (
      quarNum !== null &&
      (!Number.isInteger(quarNum) ||
        quarNum <= 0 ||
        quarNum > actionTarget.lot.remaining_quantity)
    ) {
      setFeedback({
        kind: "error",
        text: `Số lượng cách ly phải từ 1 đến ${formatNumberVi(actionTarget.lot.remaining_quantity)}.`,
      });
      return;
    }

    setActing(true);
    setFeedback(null);
    try {
      const updated = await updateInventoryLotRecordStatus(actionTarget.lot.public_id, {
        action: actionTarget.action,
        quarantined_quantity: quarNum,
        note: actionNote.trim(),
      });
      setActionTarget(null);
      setActionNote("");
      setActionQuarQty("");
      setFeedback({
        kind: "success",
        text: `Đã cập nhật trạng thái lô ${updated.lot_code}.`,
      });
      await Promise.all([loadLots(), onRefreshAll()]);
    } catch (err) {
      setFeedback({
        kind: "error",
        text: formatUserFacingError(err, "Không thể cập nhật trạng thái lô hàng."),
      });
    } finally {
      setActing(false);
    }
  };

  return (
    <div className="space-y-4" data-testid="inventory-lots-tab">
      {canAdjust || (data?.untracked_stock_units ?? 0) > 0 ? (
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-1 text-sm text-text-secondary tabular-nums">
            {data
              ? `Đã gắn lô ${formatNumberVi(data.total_tracked_lot_units)}/${formatNumberVi(data.total_on_hand_units)}`
              : ""}
            <HelpPopover label="Cách tính lô và hạn dùng" align="start">
              <p>Hàng hết hạn hoặc cách ly không tính vào số bán được.</p>
              <p>Hủy hàng hỏng lập chứng từ ở mục Kiểm kê.</p>
              {data ? <p>Tính đến ngày {formatDateVi(data.expiry_evaluation_date)}.</p> : null}
            </HelpPopover>
          </div>
          {canAdjust ? (
            <Button
              size="sm"
              data-testid="inv-lots-add-btn"
              onClick={() => setFormOpen((prev) => !prev)}
            >
              <Plus className="h-4 w-4" aria-hidden="true" />
              {formOpen ? "Đóng" : "Gắn lô"}
            </Button>
          ) : null}
        </div>
      ) : null}

      {feedback ? (
        <div
          role={feedback.kind === "error" ? "alert" : "status"}
          className={cn(
            "flex items-center justify-between gap-2 rounded-xl border px-4 py-2.5 text-xs font-medium",
            feedback.kind === "error"
              ? "border-danger-border bg-danger-bg text-danger-text"
              : "border-success-border bg-success-bg text-success-text",
          )}
        >
          <span className="flex items-center gap-2">
            {feedback.kind === "error" ? (
              <AlertTriangle className="h-4 w-4 shrink-0" aria-hidden="true" />
            ) : (
              <CheckCircle2 className="h-4 w-4 shrink-0" aria-hidden="true" />
            )}
            <span>{feedback.text}</span>
          </span>
          <button
            type="button"
            onClick={() => setFeedback(null)}
            className="cursor-pointer underline"
          >
            Đóng
          </button>
        </div>
      ) : null}

      {/* Create/assign lot form */}
      {formOpen && canAdjust ? (
        <form
          onSubmit={handleCreateLot}
          className="space-y-3 rounded-xl border border-primary/25 bg-primary-soft/20 p-4"
        >
          <p className="text-sm font-semibold text-on-surface">
            Ghi nhận lô &amp; hạn sử dụng đối soát với tồn tại chỗ
          </p>
          <div className="grid grid-cols-1 gap-3 md:grid-cols-3">
            <div>
              <label className="block text-xs font-medium text-text-secondary">
                Chi nhánh / kho *
              </label>
              <select
                value={effectiveLocId}
                onChange={(e) => setLotLocId(e.target.value)}
                className="mt-1 h-9 w-full rounded-lg border border-border-strong bg-surface px-3 text-sm text-on-surface"
              >
                {activeLocations.map((loc) => (
                  <option key={loc.location_id} value={loc.location_id}>
                    {loc.location_name}
                  </option>
                ))}
              </select>
            </div>

            <div className="md:col-span-2">
              <label className="block text-xs font-medium text-text-secondary">
                Sản phẩm *
              </label>
              <InventoryProductCombobox
                value={effectiveProdRef}
                onChange={setLotProdRef}
                initialOptions={distinctProducts}
                testId="inv-lot-product-combobox"
              />
            </div>

            <div>
              <label className="block text-xs font-medium text-text-secondary">
                Mã lô *
              </label>
              <input
                type="text"
                value={lotCode}
                onChange={(e) => setLotCode(e.target.value)}
                placeholder="VD: LOT-2026-12A"
                className="mt-1 h-9 w-full rounded-lg border border-border-strong bg-surface px-3 font-mono text-sm text-on-surface"
              />
            </div>

            <div>
              <label className="block text-xs font-medium text-text-secondary">
                Số lượng thuộc lô *
              </label>
              <input
                type="number"
                min={1}
                step={1}
                value={lotQty}
                onChange={(e) => setLotQty(e.target.value)}
                className="mt-1 h-9 w-full rounded-lg border border-border-strong bg-surface px-3 font-mono text-sm text-on-surface"
              />
            </div>

            <div>
              <label className="block text-xs font-medium text-text-secondary">
                Loại hạn sử dụng
              </label>
              <select
                value={expType}
                onChange={(e) => setExpType(e.target.value as InventoryLotExpiryDateType)}
                className="mt-1 h-9 w-full rounded-lg border border-border-strong bg-surface px-3 text-sm text-on-surface"
              >
                <option value="EXPIRY">Hạn sử dụng (HSD)</option>
                <option value="BEST_BEFORE">Dùng tốt nhất trước</option>
                <option value="NONE">Không có hạn sử dụng</option>
              </select>
            </div>

            <div>
              <label className="block text-xs font-medium text-text-secondary">
                Ngày sản xuất (tùy chọn)
              </label>
              <input
                type="date"
                value={mfgDate}
                onChange={(e) => setMfgDate(e.target.value)}
                className="mt-1 h-9 w-full rounded-lg border border-border-strong bg-surface px-3 text-sm text-on-surface"
              />
            </div>

            <div>
              <label className="block text-xs font-medium text-text-secondary">
                Ngày hết hạn
              </label>
              <input
                type="date"
                value={expDate}
                onChange={(e) => setExpDate(e.target.value)}
                disabled={expType === "NONE"}
                className="mt-1 h-9 w-full rounded-lg border border-border-strong bg-surface px-3 text-sm text-on-surface disabled:opacity-50"
              />
            </div>

            <div>
              <label className="block text-xs font-medium text-text-secondary">
                Ghi chú lô
              </label>
              <input
                type="text"
                value={lotNote}
                onChange={(e) => setLotNote(e.target.value)}
                placeholder="VD: Nhập lô mới từ kho tổng"
                className="mt-1 h-9 w-full rounded-lg border border-border-strong bg-surface px-3 text-sm text-on-surface"
              />
            </div>
          </div>

          <div className="flex justify-end gap-2 pt-1">
            <Button
              type="button"
              variant="outline"
              size="sm"
              onClick={() => setFormOpen(false)}
              disabled={savingLot}
            >
              Hủy
            </Button>
            <Button type="submit" variant="primary" size="sm" disabled={savingLot}>
              {savingLot ? "Đang lưu..." : "Lưu thông tin lô"}
            </Button>
          </div>
        </form>
      ) : null}

      <FilterBar
        testId="inv-lots-filters"
        lead={
          <input
            type="search"
            value={queryInput}
            onChange={(event) => setQueryInput(event.target.value)}
            placeholder="Tìm mã lô hoặc sản phẩm"
            aria-label="Tìm lô hàng"
            className={cn(FILTER_CONTROL, "w-full placeholder:text-text-muted")}
          />
        }
        main={(stacked) => {
          const select = cn(FILTER_CONTROL, stacked ? "w-full" : "min-w-0 flex-1");
          return (
            <>
              <select
                value={bucketFilter}
                onChange={(event) => {
                  setBucketFilter(event.target.value as typeof bucketFilter);
                  setPage(1);
                }}
                aria-label="Hạn dùng"
                data-testid="inv-lots-bucket"
                className={select}
              >
                <option value="">Mọi hạn dùng</option>
                {(data?.bucket_summary ?? []).map((bucket) => (
                  <option key={bucket.bucket} value={bucket.bucket}>
                    {bucket.label_vi} ({formatNumberVi(bucket.lots_count)})
                  </option>
                ))}
              </select>
              <select
                value={locationFilter}
                onChange={(event) => {
                  setLocationFilter(event.target.value);
                  setPage(1);
                }}
                aria-label="Chi nhánh"
                className={select}
              >
                <option value="">Tất cả chi nhánh</option>
                {locations.map((item) => (
                  <option key={item.location_id} value={item.location_id}>
                    {item.location_name}
                  </option>
                ))}
              </select>
              <label className="inline-flex h-10 shrink-0 cursor-pointer items-center gap-2 text-sm whitespace-nowrap text-on-surface">
                <input
                  type="checkbox"
                  checked={includeDepleted}
                  onChange={(event) => {
                    setIncludeDepleted(event.target.checked);
                    setPage(1);
                  }}
                  className="h-4 w-4 accent-primary"
                />
                Cả lô đã hết
              </label>
            </>
          );
        }}
        activeCount={Number(Boolean(bucketFilter)) + Number(Boolean(locationFilter))}
      />

      {/* Inline status-action dialog strip */}
      {actionTarget ? (
        <form
          onSubmit={handleLotActionSubmit}
          className="space-y-3 rounded-xl border border-warning-border bg-warning-bg/50 p-4"
        >
          <p className="text-xs font-semibold text-on-surface">
            {actionTarget.action === "QUARANTINE"
              ? `Cách ly lô ${actionTarget.lot.lot_code} (${actionTarget.lot.product_name})`
              : actionTarget.action === "RELEASE"
                ? `Mở lại lô ${actionTarget.lot.lot_code} sau kiểm tra`
                : `Ghi nhận kiểm tra hạn sử dụng cho lô ${actionTarget.lot.lot_code}`}
          </p>
          <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-3">
            {actionTarget.action === "QUARANTINE" ? (
              <div>
                <label className="block text-[11px] font-medium text-text-secondary">
                  Số lượng cách ly (tối đa {formatNumberVi(actionTarget.lot.remaining_quantity)})
                </label>
                <input
                  type="number"
                  min={1}
                  max={actionTarget.lot.remaining_quantity}
                  value={actionQuarQty}
                  onChange={(e) => setActionQuarQty(e.target.value)}
                  placeholder={String(actionTarget.lot.remaining_quantity)}
                  className="mt-1 h-9 w-full rounded-lg border border-border-strong bg-surface px-3 font-mono text-sm text-on-surface"
                />
              </div>
            ) : null}
            <div className={actionTarget.action === "QUARANTINE" ? "sm:col-span-2" : "sm:col-span-3"}>
              <label className="block text-[11px] font-medium text-text-secondary">
                Ghi chú kiểm tra / lý do *
              </label>
              <input
                type="text"
                value={actionNote}
                onChange={(e) => setActionNote(e.target.value)}
                placeholder="Nhập lý do tối thiểu 3 ký tự..."
                className="mt-1 h-9 w-full rounded-lg border border-border-strong bg-surface px-3 text-sm text-on-surface"
              />
            </div>
          </div>
          <div className="flex justify-end gap-2">
            <Button
              type="button"
              size="sm"
              variant="outline"
              onClick={() => {
                setActionTarget(null);
                setActionNote("");
                setActionQuarQty("");
              }}
              disabled={acting}
            >
              Hủy
            </Button>
            <Button type="submit" size="sm" variant="primary" disabled={acting}>
              {acting ? "Đang lưu..." : "Xác nhận"}
            </Button>
          </div>
        </form>
      ) : null}

      {/* Lots list */}
      {errorMsg ? (
        <div
          role="alert"
          className="rounded-xl border border-danger-border bg-danger-bg/60 p-5 text-center text-sm text-danger-text"
        >
          <p className="font-semibold">{errorMsg}</p>
          <Button
            type="button"
            variant="outline"
            size="sm"
            className="mt-3"
            onClick={() => void loadLots()}
          >
            Thử lại
          </Button>
        </div>
      ) : loading && !data ? (
        <div className="space-y-2.5">
          <Skeleton className="h-12 w-full rounded-lg" />
          <Skeleton className="h-12 w-full rounded-lg" />
          <Skeleton className="h-12 w-full rounded-lg" />
        </div>
      ) : !data || data.items.length === 0 ? (
        <div className="flex flex-col items-center justify-center rounded-xl border border-dashed border-border px-6 py-12 text-center">
          <CalendarClock className="h-9 w-9 text-text-muted" aria-hidden="true" />
          <p className="mt-3 text-sm font-semibold text-on-surface">
            {data && !data.has_any_lot_data
              ? "Chưa có thông tin lô hàng nào được gắn"
              : "Không tìm thấy lô hàng phù hợp với bộ lọc"}
          </p>
          <p className="mt-1 max-w-md text-xs text-text-secondary">
            {data && !data.has_any_lot_data
              ? "Các sản phẩm hiện đang có tồn kho nhưng chưa gắn mã lô/hạn sử dụng. Bấm \"Gắn lô & hạn dùng\" để bắt đầu theo dõi hạn dùng chính xác."
              : "Thử bỏ lọc nhóm hạn dùng, đổi chi nhánh hoặc xóa từ khóa tìm kiếm."}
          </p>
        </div>
      ) : (
        <>
          <div className="hidden overflow-x-auto md:block">
            <table className="min-w-full divide-y divide-border text-left text-xs">
              <thead className="bg-surface-subtle font-semibold text-text-secondary">
                <tr>
                  <th className="px-3 py-2.5">Sản phẩm</th>
                  <th className="px-3 py-2.5 whitespace-nowrap">Mã lô</th>
                  <th className="px-3 py-2.5 whitespace-nowrap">Hạn sử dụng</th>
                  <th className="px-3 py-2.5 text-right whitespace-nowrap">Còn lại</th>
                  <th className="px-3 py-2.5 text-right whitespace-nowrap">Bán được</th>
                  <th className="px-3 py-2.5 whitespace-nowrap">Tình trạng</th>
                  {canViewCost && data.cost_visibility === "VISIBLE" ? (
                    <th className="px-3 py-2.5 text-right whitespace-nowrap">Giá trị ước tính</th>
                  ) : null}
                  {canAdjust ? (
                    <th className="px-3 py-2.5 text-right whitespace-nowrap">Thao tác</th>
                  ) : null}
                </tr>
              </thead>
              <tbody className="divide-y divide-border">
                {data.items.map((lot) => {
                  const stMeta = getLotStatusMeta(lot.status);
                  return (
                    <tr key={lot.public_id} className="hover:bg-neutral/50">
                      <td className="px-3 py-2.5">
                        <p className="font-medium text-on-surface">{lot.product_name}</p>
                        <p className="text-[11px] text-text-muted">
                          <span className="font-mono font-semibold text-primary">
                            {lot.product_code || lot.product_id}
                          </span>{" "}
                          · {lot.location_name}
                        </p>
                      </td>
                      <td className="px-3 py-2.5 font-mono font-semibold text-on-surface whitespace-nowrap">
                        {lot.lot_code}
                      </td>
                      <td className="px-3 py-2.5 whitespace-nowrap">
                        <p className="font-medium text-on-surface tabular-nums">
                          {lot.expiry_date ? formatDateVi(lot.expiry_date) : "Chưa khai báo"}
                        </p>
                        <Badge
                          variant={getBucketVariant(lot.expiry_bucket)}
                          className="mt-1 whitespace-nowrap"
                        >
                          {lot.expiry_bucket_label_vi}
                        </Badge>
                      </td>
                      <td className="px-3 py-2.5 text-right font-mono tabular-nums whitespace-nowrap">
                        <p className="font-semibold text-on-surface">
                          {formatNumberVi(lot.remaining_quantity)} {lot.unit || ""}
                        </p>
                        {lot.quarantined_quantity > 0 ? (
                          <p className="text-[11px] text-warning-text">
                            Cách ly: {formatNumberVi(lot.quarantined_quantity)}
                          </p>
                        ) : null}
                      </td>
                      <td className="px-3 py-2.5 text-right font-mono font-bold text-on-surface tabular-nums whitespace-nowrap">
                        {formatNumberVi(lot.sellable_lot_quantity)}
                      </td>
                      <td className="px-3 py-2.5 whitespace-nowrap">
                        <Badge variant={stMeta.variant}>{stMeta.label}</Badge>
                      </td>
                      {canViewCost && data.cost_visibility === "VISIBLE" ? (
                        <td className="px-3 py-2.5 text-right font-mono tabular-nums whitespace-nowrap text-text-secondary">
                          {lot.estimated_stock_value_vnd !== null
                            ? formatCurrency(lot.estimated_stock_value_vnd, "VND")
                            : "—"}
                        </td>
                      ) : null}
                      {canAdjust ? (
                        <td className="px-3 py-2.5 text-right whitespace-nowrap">
                          <div className="inline-flex items-center gap-1">
                            {lot.status !== "QUARANTINED" && lot.remaining_quantity > 0 ? (
                              <Button
                                type="button"
                                size="sm"
                                variant="outline"
                                onClick={() => {
                                  setActionTarget({ lot, action: "QUARANTINE" });
                                  setActionQuarQty(String(lot.remaining_quantity));
                                  setActionNote("");
                                }}
                              >
                                <ShieldAlert className="h-3.5 w-3.5 text-warning-text" aria-hidden="true" />
                                <span>Cách ly</span>
                              </Button>
                            ) : null}
                            {lot.status === "QUARANTINED" ? (
                              <Button
                                type="button"
                                size="sm"
                                variant="outline"
                                onClick={() => {
                                  setActionTarget({ lot, action: "RELEASE" });
                                  setActionNote("");
                                }}
                              >
                                <ShieldCheck className="h-3.5 w-3.5 text-secondary" aria-hidden="true" />
                                <span>Mở lại</span>
                              </Button>
                            ) : null}
                            <Button
                              type="button"
                              size="sm"
                              variant="ghost"
                              onClick={() => {
                                setActionTarget({ lot, action: "INSPECT" });
                                setActionNote("");
                              }}
                            >
                              Kiểm tra
                            </Button>
                          </div>
                        </td>
                      ) : null}
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>

          {/* Mobile lot cards */}
          <div className="space-y-2.5 md:hidden">
            {data.items.map((lot) => {
              const stMeta = getLotStatusMeta(lot.status);
              return (
                <div
                  key={lot.public_id}
                  className="rounded-xl border border-border bg-surface p-3.5 text-xs"
                >
                  <div className="flex items-start justify-between gap-2">
                    <div className="min-w-0">
                      <p className="font-semibold text-on-surface">{lot.product_name}</p>
                      <p className="mt-0.5 text-text-muted">
                        <span className="font-mono font-semibold text-primary">
                          {lot.product_code || lot.product_id}
                        </span>{" "}
                        · Lô <span className="font-mono font-semibold">{lot.lot_code}</span>
                      </p>
                      <p className="text-text-muted">{lot.location_name}</p>
                    </div>
                    <Badge variant={stMeta.variant} className="shrink-0">
                      {stMeta.label}
                    </Badge>
                  </div>
                  <div className="mt-2.5 flex flex-wrap items-center justify-between gap-2 border-t border-border/70 pt-2">
                    <Badge variant={getBucketVariant(lot.expiry_bucket)}>
                      {lot.expiry_date ? `${formatDateVi(lot.expiry_date)} · ` : ""}
                      {lot.expiry_bucket_label_vi}
                    </Badge>
                    <span className="font-mono font-bold text-on-surface tabular-nums">
                      Khả dụng: {formatNumberVi(lot.sellable_lot_quantity)} /{" "}
                      {formatNumberVi(lot.remaining_quantity)}
                    </span>
                  </div>
                </div>
              );
            })}
          </div>

          {data.total_pages > 1 ? (
            <div className="flex flex-wrap items-center justify-between gap-2 border-t border-border pt-3 text-xs text-text-secondary">
              <span className="tabular-nums">
                Trang {formatNumberVi(data.page)} / {formatNumberVi(data.total_pages)} · Tổng{" "}
                {formatNumberVi(data.total)} lô
              </span>
              <div className="flex items-center gap-2">
                <Button
                  type="button"
                  size="sm"
                  variant="outline"
                  disabled={page <= 1}
                  onClick={() => setPage((p) => Math.max(1, p - 1))}
                >
                  <ChevronLeft className="h-4 w-4" aria-hidden="true" />
                  <span>Trước</span>
                </Button>
                <Button
                  type="button"
                  size="sm"
                  variant="outline"
                  disabled={page >= data.total_pages}
                  onClick={() => setPage((p) => p + 1)}
                >
                  <span>Sau</span>
                  <ChevronRight className="h-4 w-4" aria-hidden="true" />
                </Button>
              </div>
            </div>
          ) : null}
        </>
      )}
    </div>
  );
}
