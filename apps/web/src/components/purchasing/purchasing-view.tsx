"use client";

import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import {
  ChevronDown,
  Info,
  Plus,
  RefreshCw,
  Warehouse,
} from "lucide-react";
import { PurchasingOrderDrawer } from "@/components/purchasing/purchasing-order-drawer";
import { PurchasingOrdersTab } from "@/components/purchasing/purchasing-orders-tab";
import { PurchasingReceiptsReturnsTab } from "@/components/purchasing/purchasing-receipts-returns-tab";
import { PurchasingSuppliersTermsTab } from "@/components/purchasing/purchasing-suppliers-terms-tab";
import {
  normalizePurchasingTab,
  PURCHASING_TABS,
  type PurchasingTab,
} from "@/components/purchasing/purchasing-helpers";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import {
  ApiClientError,
  fetchGoodsReceipts,
  fetchPurchaseCostSnapshots,
  fetchPurchaseOrders,
  fetchPurchasingWorkspace,
  fetchSuppliers,
  fetchSupplierTerms,
  fetchVendorReturns,
} from "@/lib/api/client";
import { formatNumberVi } from "@/lib/formatters/retail";
import { formatUserFacingError } from "@/lib/plain-language";
import { cn } from "@/lib/utils";
import type {
  GoodsReceiptItem,
  PurchaseCostSnapshotItem,
  PurchaseOrderItem,
  PurchasingWorkspaceResponse,
  SupplierItem,
  SupplierProductTermItem,
  VendorReturnItem,
} from "@/types/purchasing";

interface PurchasingViewProps {
  canWrite: boolean;
  isSystemScope: boolean;
}

export function PurchasingView({
  canWrite,
  isSystemScope,
}: PurchasingViewProps) {
  const searchParams = useSearchParams();
  const [activeTab, setActiveTab] = useState<PurchasingTab>(() =>
    normalizePurchasingTab(searchParams.get("tab")),
  );
  const [selectedPoId, setSelectedPoId] = useState<string | null>(() =>
    searchParams.get("poId"),
  );
  const [statusFilter, setStatusFilter] = useState<string>(
    () => searchParams.get("status") ?? "ALL",
  );
  const [locationFilter, setLocationFilter] = useState<string>(
    () => searchParams.get("locationId") ?? "",
  );
  const [supplierFilter, setSupplierFilter] = useState<string>(
    () => searchParams.get("supplierId") ?? "",
  );

  const [workspace, setWorkspace] =
    useState<PurchasingWorkspaceResponse | null>(null);
  const [orders, setOrders] = useState<PurchaseOrderItem[]>([]);
  const [suppliers, setSuppliers] = useState<SupplierItem[]>([]);
  const [terms, setTerms] = useState<SupplierProductTermItem[]>([]);
  const [receipts, setReceipts] = useState<GoodsReceiptItem[]>([]);
  const [vendorReturns, setVendorReturns] = useState<VendorReturnItem[]>([]);
  const [costSnapshots, setCostSnapshots] = useState<
    PurchaseCostSnapshotItem[]
  >([]);

  const [loading, setLoading] = useState(true);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);
  const [feedbackBanner, setFeedbackBanner] = useState<string | null>(null);
  const [rulesOpen, setRulesOpen] = useState(false);
  const [openCreatePoNonce, setOpenCreatePoNonce] = useState(0);

  const applyLoadedPayload = useCallback(
    (payload: {
      ws: PurchasingWorkspaceResponse;
      supRes: { items: SupplierItem[] };
      termRes: { items: SupplierProductTermItem[] };
      poRes: { items: PurchaseOrderItem[] };
      recRes: { items: GoodsReceiptItem[] };
      retRes: { items: VendorReturnItem[] };
      costRes: { items: PurchaseCostSnapshotItem[] };
    }) => {
      setWorkspace(payload.ws);
      setSuppliers(payload.supRes.items);
      setTerms(payload.termRes.items);
      setOrders(payload.poRes.items);
      setReceipts(payload.recRes.items);
      setVendorReturns(payload.retRes.items);
      setCostSnapshots(payload.costRes.items);
      setErrorMessage(null);
    },
    [],
  );

  const loadAll = useCallback(async () => {
    setLoading(true);
    setErrorMessage(null);
    try {
      const [ws, supRes, termRes, poRes, recRes, retRes, costRes] =
        await Promise.all([
          fetchPurchasingWorkspace(),
          fetchSuppliers(),
          fetchSupplierTerms(),
          fetchPurchaseOrders(),
          fetchGoodsReceipts(),
          fetchVendorReturns(),
          fetchPurchaseCostSnapshots(),
        ]);
      applyLoadedPayload({
        ws,
        supRes,
        termRes,
        poRes,
        recRes,
        retRes,
        costRes,
      });
    } catch (err) {
      setErrorMessage(
        err instanceof ApiClientError
          ? formatUserFacingError(err.message)
          : "Không thể tải dữ liệu mua hàng lúc này. Vui lòng thử lại.",
      );
    } finally {
      setLoading(false);
    }
  }, [applyLoadedPayload]);

  useEffect(() => {
    let active = true;
    Promise.all([
      fetchPurchasingWorkspace(),
      fetchSuppliers(),
      fetchSupplierTerms(),
      fetchPurchaseOrders(),
      fetchGoodsReceipts(),
      fetchVendorReturns(),
      fetchPurchaseCostSnapshots(),
    ])
      .then(([ws, supRes, termRes, poRes, recRes, retRes, costRes]) => {
        if (!active) {
          return;
        }
        applyLoadedPayload({
          ws,
          supRes,
          termRes,
          poRes,
          recRes,
          retRes,
          costRes,
        });
        setLoading(false);
      })
      .catch((err) => {
        if (!active) {
          return;
        }
        setErrorMessage(
          err instanceof ApiClientError
            ? formatUserFacingError(err.message)
            : "Không thể tải dữ liệu mua hàng lúc này. Vui lòng thử lại.",
        );
        setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [applyLoadedPayload]);

  async function handleMutationSuccess(
    messageVi: string,
    openPo?: PurchaseOrderItem,
  ) {
    setFeedbackBanner(messageVi);
    if (openPo) {
      setSelectedPoId(openPo.purchase_order_id);
    }
    await loadAll();
  }

  return (
    <div className="min-w-0 space-y-4" data-testid="purchasing-view">
      {/* Unified 1-line Workflow Tab & Action Toolbar */}
      <div className="rounded-xl border border-border bg-surface p-2 shadow-[0_1px_3px_rgba(16,42,67,0.05)]">
        <div className="flex flex-col gap-2.5 xl:flex-row xl:items-center xl:justify-between">
          <div
            className="flex min-w-0 items-center gap-1 overflow-x-auto pb-0.5 xl:pb-0"
            role="tablist"
            aria-label="Phân hệ nghiệp vụ mua hàng"
          >
            {PURCHASING_TABS.map((tab) => (
              <button
                key={tab.id}
                type="button"
                role="tab"
                aria-selected={activeTab === tab.id}
                onClick={() => setActiveTab(tab.id)}
                data-testid={`pur-tab-${tab.id}`}
                className={cn(
                  "inline-flex h-9 shrink-0 cursor-pointer items-center gap-1.5 rounded-lg px-3 text-xs font-semibold whitespace-nowrap transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary",
                  activeTab === tab.id
                    ? "bg-primary text-white shadow-xs"
                    : "text-text-secondary hover:bg-neutral hover:text-on-surface",
                )}
              >
                <span>{tab.label}</span>
              </button>
            ))}
          </div>

          <div className="flex flex-wrap items-center gap-2">
            {workspace ? (
              <Badge
                variant={workspace.ledger_active ? "success" : "warning"}
                className="whitespace-nowrap"
              >
                {workspace.ledger_active
                  ? "Sổ kho sẵn sàng nhận hàng"
                  : "Chờ mở sổ kho đầu kỳ"}
              </Badge>
            ) : null}
            {!isSystemScope ? (
              <Badge variant="neutral" className="whitespace-nowrap">
                Phạm vi chi nhánh được cấp
              </Badge>
            ) : null}

            <Button
              type="button"
              variant="ghost"
              size="sm"
              aria-expanded={rulesOpen}
              aria-controls="purchasing-business-rules-panel"
              onClick={() => setRulesOpen((prev) => !prev)}
            >
              <Info className="h-3.5 w-3.5 text-primary" aria-hidden="true" />
              <span>Quy tắc nghiệp vụ</span>
              <ChevronDown
                className={cn(
                  "h-3.5 w-3.5 transition-transform duration-150",
                  rulesOpen ? "rotate-180" : "rotate-0",
                )}
                aria-hidden="true"
              />
            </Button>

            <Link
              href="/inventory"
              className="inline-flex h-8 items-center gap-1.5 rounded-lg border border-border-strong bg-surface px-2.5 text-xs font-medium whitespace-nowrap text-on-surface hover:bg-neutral focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
            >
              <Warehouse className="h-3.5 w-3.5" aria-hidden="true" />
              <span>Sổ kho</span>
            </Link>

            <Button
              type="button"
              size="sm"
              variant="outline"
              onClick={() => void loadAll()}
              disabled={loading}
              data-testid="purchasing-refresh-btn"
            >
              <RefreshCw
                className={cn("h-3.5 w-3.5", loading ? "animate-spin" : "")}
                aria-hidden="true"
              />
              <span>Làm mới</span>
            </Button>

            {canWrite ? (
              <Button
                type="button"
                size="md"
                variant="primary"
                onClick={() => {
                  setActiveTab("orders");
                  setOpenCreatePoNonce((n) => n + 1);
                }}
              >
                <Plus className="h-4 w-4" aria-hidden="true" />
                <span>Tạo đơn mua</span>
              </Button>
            ) : null}
          </div>
        </div>

        {rulesOpen ? (
          <div
            id="purchasing-business-rules-panel"
            className="mt-2.5 space-y-1 border-t border-border pt-2.5 text-xs text-text-secondary"
          >
            {workspace ? (
              <p className="font-medium text-on-surface">
                {workspace.payment_scope_note_vi}
              </p>
            ) : null}
            <p className="text-text-muted">
              Đơn mua chỉ tăng tồn khả dụng sau khi ghi sổ phiếu nhận hàng thực tế; hệ thống chặn nhận vượt phần đặt còn lại và ghi nhận giá vốn xác thực theo từng lô nhận.
            </p>
          </div>
        ) : null}
      </div>

      {feedbackBanner ? (
        <div
          role="status"
          className="flex items-center justify-between gap-2 rounded-xl border border-secondary/30 bg-secondary/10 px-4 py-2.5 text-xs font-medium text-on-surface"
          data-testid="purchasing-feedback-banner"
        >
          <span>{feedbackBanner}</span>
          <button
            type="button"
            onClick={() => setFeedbackBanner(null)}
            className="cursor-pointer text-text-muted hover:text-on-surface"
          >
            Đóng
          </button>
        </div>
      ) : null}

      {/* Summary Strip & Active Tab Content */}
      {loading && !workspace ? (
        <>
          <div
            className="grid grid-cols-1 gap-3.5 sm:grid-cols-2 lg:grid-cols-4"
            aria-label="Đang tải tổng quan mua hàng"
          >
            <Skeleton className="h-24 rounded-xl" />
            <Skeleton className="h-24 rounded-xl" />
            <Skeleton className="h-24 rounded-xl" />
            <Skeleton className="h-24 rounded-xl" />
          </div>
          <Skeleton className="h-80 w-full rounded-xl" />
        </>
      ) : errorMessage && !workspace ? (
        <Card>
          <CardContent className="p-5">
            <div
              role="alert"
              className="rounded-lg border border-danger-border bg-danger-bg/60 p-4 text-sm text-danger-text"
            >
              <p className="font-medium">{errorMessage}</p>
              <Button
                type="button"
                size="sm"
                variant="outline"
                className="mt-3"
                onClick={() => void loadAll()}
              >
                <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />
                <span>Thử lại</span>
              </Button>
            </div>
          </CardContent>
        </Card>
      ) : workspace ? (
        <>
          <div className="grid grid-cols-1 gap-3.5 sm:grid-cols-2 lg:grid-cols-4">
            <Card className="bg-navy-900 text-on-navy" data-testid="pur-kpi-open">
              <CardContent className="p-4">
                <p className="text-xs text-on-navy-muted">Đơn mua đang mở</p>
                <p className="mt-1 text-2xl font-bold tabular-nums whitespace-nowrap">
                  {formatNumberVi(workspace.approved_or_partial_pos_count)}
                </p>
                <p className="mt-1 text-xs text-on-navy-muted tabular-nums">
                  Nháp / chờ duyệt:{" "}
                  {formatNumberVi(workspace.draft_or_submitted_pos_count)} đơn
                </p>
              </CardContent>
            </Card>

            <Card data-testid="pur-kpi-pending-units">
              <CardContent className="p-4">
                <p className="text-xs text-text-muted">Hàng chờ nhập mua</p>
                <p className="mt-1 text-2xl font-bold text-primary tabular-nums whitespace-nowrap">
                  {formatNumberVi(workspace.pending_po_inbound_units)}
                </p>
                <p className="mt-1 text-xs text-text-secondary">
                  Chỉ cộng vào khả dụng khi ghi sổ nhận hàng
                </p>
              </CardContent>
            </Card>

            <Card data-testid="pur-kpi-overdue">
              <CardContent className="p-4">
                <p className="text-xs text-text-muted">Đơn mua quá hạn giao</p>
                <p
                  className={cn(
                    "mt-1 text-2xl font-bold tabular-nums whitespace-nowrap",
                    workspace.overdue_pos_count > 0
                      ? "text-danger-text"
                      : "text-on-surface",
                  )}
                >
                  {formatNumberVi(workspace.overdue_pos_count)}
                </p>
                <p className="mt-1 text-xs text-text-secondary tabular-nums">
                  Nhà cung cấp:{" "}
                  {formatNumberVi(workspace.active_suppliers_count)} · Điều
                  khoản: {formatNumberVi(workspace.active_terms_count)}
                </p>
              </CardContent>
            </Card>

            <Card data-testid="pur-kpi-cost-verified">
              <CardContent className="p-4">
                <p className="text-xs text-text-muted">
                  Mặt hàng có giá nhập xác thực
                </p>
                <p className="mt-1 text-2xl font-bold text-on-surface tabular-nums whitespace-nowrap">
                  {formatNumberVi(workspace.verified_cost_pairs_count)}
                </p>
                <p className="mt-1 text-xs text-text-secondary tabular-nums">
                  Phiếu nhận: {formatNumberVi(workspace.total_receipts_count)} ·
                  Trả NCC: {formatNumberVi(workspace.total_vendor_returns_count)}
                </p>
              </CardContent>
            </Card>
          </div>

          <Card>
            <CardContent className="p-4 sm:p-5">
              {activeTab === "orders" ? (
                <PurchasingOrdersTab
                  orders={orders}
                  suppliers={suppliers}
                  terms={terms}
                  locations={workspace.locations}
                  products={workspace.products}
                  canWrite={canWrite}
                  openCreateNonce={openCreatePoNonce}
                  statusFilter={statusFilter}
                  locationFilter={locationFilter}
                  supplierFilter={supplierFilter}
                  onStatusFilterChange={setStatusFilter}
                  onLocationFilterChange={setLocationFilter}
                  onSupplierFilterChange={setSupplierFilter}
                  onOpenOrder={(poId) => setSelectedPoId(poId)}
                  onCreatedOrder={handleMutationSuccess}
                />
              ) : activeTab === "suppliers" ? (
                <PurchasingSuppliersTermsTab
                  suppliers={suppliers}
                  terms={terms}
                  products={workspace.products}
                  canWrite={canWrite}
                  onMutated={handleMutationSuccess}
                />
              ) : (
                <PurchasingReceiptsReturnsTab
                  mode={activeTab === "costs" ? "costs" : "receipts"}
                  receipts={receipts}
                  vendorReturns={vendorReturns}
                  costSnapshots={costSnapshots}
                  onOpenOrder={(poId) => setSelectedPoId(poId)}
                />
              )}
            </CardContent>
          </Card>
        </>
      ) : null}

      {selectedPoId ? (
        <PurchasingOrderDrawer
          key={selectedPoId}
          poId={selectedPoId}
          canWrite={canWrite}
          onClose={() => setSelectedPoId(null)}
          onMutated={handleMutationSuccess}
        />
      ) : null}
    </div>
  );
}
