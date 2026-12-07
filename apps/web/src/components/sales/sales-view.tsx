"use client";

import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import {
  ArrowRight,
  Banknote,
  CheckCircle2,
  ChevronDown,
  History,
  Info,
  PackageCheck,
  Plus,
  Printer,
  ShoppingBag,
  ShoppingCart,
  Sparkles,
  Upload,
} from "lucide-react";
import { KpiCard } from "@/components/dashboard/kpi-card";
import { OperationalSaleDrawer } from "@/components/sales/operational-sale-drawer";
import { OperationalSaleReceiptModal } from "@/components/sales/operational-sale-receipt-modal";
import { OrderDetailDrawer } from "@/components/sales/order-detail-drawer";
import { formatDecimalVnd } from "@/components/sales/sales-helpers";
import { SalesImportHistoryPanel } from "@/components/sales/sales-import-history-panel";
import { SalesImportWizard } from "@/components/sales/sales-import-wizard";
import { SalesOperationalPanel } from "@/components/sales/sales-operational-panel";
import { SalesOrdersPanel } from "@/components/sales/sales-orders-panel";
import { Button } from "@/components/ui/button";
import { formatNumberVi } from "@/lib/formatters/retail";
import { cn } from "@/lib/utils";
import type {
  OperationalSaleOrderDetail,
  SalesImportBatchSummary,
  SalesOrderListResponse,
  SalesOrderListSummary,
} from "@/types/sales";

interface SalesViewProps {
  isAdmin: boolean;
  canOperate?: boolean;
}

type ActiveTab = "orders" | "operational" | "history";

function resolveTabParam(raw: string | null): ActiveTab {
  if (raw === "operational" || raw === "history" || raw === "orders") {
    return raw;
  }
  return "orders";
}

export function SalesView({ isAdmin, canOperate = isAdmin }: SalesViewProps) {
  const searchParams = useSearchParams();
  const urlTab = searchParams.get("tab");
  const urlSaleId = searchParams.get("sale_id");
  const urlCampaignCode = searchParams.get("campaign_code")?.trim() ?? "";
  const urlLocationId = searchParams.get("location_id")?.trim() ?? "";

  const [activeTab, setActiveTab] = useState<ActiveTab>(() =>
    resolveTabParam(urlTab),
  );
  const [wizardOpen, setWizardOpen] = useState(false);
  const [rulesOpen, setRulesOpen] = useState(false);
  const [openComposerNonce, setOpenComposerNonce] = useState(0);
  const [selectedOrderId, setSelectedOrderId] = useState<string | null>(null);
  const [selectedOperationalSaleId, setSelectedOperationalSaleId] = useState<
    string | null
  >(() =>
    urlSaleId && /^opso_[0-9a-f]{16,24}$/.test(urlSaleId.trim())
      ? urlSaleId.trim()
      : null,
  );
  const [receiptSaleId, setReceiptSaleId] = useState<string | null>(null);
  const [editingDraft, setEditingDraft] =
    useState<OperationalSaleOrderDetail | null>(null);

  const [ordersRefreshNonce, setOrdersRefreshNonce] = useState(0);
  const [historyRefreshNonce, setHistoryRefreshNonce] = useState(0);
  const [operationalRefreshNonce, setOperationalRefreshNonce] = useState(0);

  const [orderSummary, setOrderSummary] = useState<SalesOrderListSummary | null>(
    null,
  );
  const [lastPublishedBatch, setLastPublishedBatch] =
    useState<SalesImportBatchSummary | null>(null);
  const [lastPublishedOpSale, setLastPublishedOpSale] =
    useState<OperationalSaleOrderDetail | null>(null);

  useEffect(() => {
    if (!urlTab && !urlSaleId) {
      return;
    }
    const timer = window.setTimeout(() => {
      if (urlTab) {
        setActiveTab(resolveTabParam(urlTab));
      }
      if (urlSaleId && /^opso_[0-9a-f]{16,24}$/.test(urlSaleId.trim())) {
        setActiveTab("operational");
        setSelectedOperationalSaleId(urlSaleId.trim());
      }
    }, 0);
    return () => window.clearTimeout(timer);
  }, [urlTab, urlSaleId]);

  const handleSummaryLoaded = useCallback((res: SalesOrderListResponse) => {
    setOrderSummary(res.summary);
  }, []);

  const handleImportPublished = useCallback((batch: SalesImportBatchSummary) => {
    setLastPublishedBatch(batch);
    setOrdersRefreshNonce((n) => n + 1);
    setHistoryRefreshNonce((n) => n + 1);
  }, []);

  const handleHistoryChanged = useCallback(() => {
    setHistoryRefreshNonce((n) => n + 1);
  }, []);

  const handleOperationalOrderChanged = useCallback(
    (detail: OperationalSaleOrderDetail) => {
      setOperationalRefreshNonce((n) => n + 1);
      if (detail.status === "CONFIRMED") {
        setOrdersRefreshNonce((n) => n + 1);
      }
    },
    [],
  );

  const handleOperationalOrderPublished = useCallback(
    (detail: OperationalSaleOrderDetail) => {
      setLastPublishedOpSale(detail);
      setOrdersRefreshNonce((n) => n + 1);
      setOperationalRefreshNonce((n) => n + 1);
    },
    [],
  );

  return (
    <div className="@container min-w-0 space-y-4">
      {/* Unified 1-line Workflow Tab & Primary Action Toolbar */}
      <div className="rounded-xl border border-border bg-surface p-2 shadow-[0_1px_3px_rgba(16,42,67,0.05)]">
        <div className="flex flex-col gap-2.5 lg:flex-row lg:items-center lg:justify-between">
          <div
            role="tablist"
            aria-label="Phân khu quản lý bán hàng"
            className="flex min-w-0 items-center gap-1 overflow-x-auto pb-0.5 lg:pb-0"
          >
            <button
              type="button"
              role="tab"
              id="sales-tab-orders"
              aria-selected={activeTab === "orders"}
              aria-controls="sales-panel-orders"
              onClick={() => setActiveTab("orders")}
              data-testid="sales-tab-orders"
              className={cn(
                "inline-flex h-9 shrink-0 cursor-pointer items-center gap-1.5 rounded-lg px-3.5 text-xs font-semibold whitespace-nowrap transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary",
                activeTab === "orders"
                  ? "bg-primary text-white shadow-xs"
                  : "text-text-secondary hover:bg-neutral hover:text-on-surface",
              )}
            >
              <ShoppingBag className="h-4 w-4 shrink-0" aria-hidden="true" />
              <span>Danh sách đơn hàng</span>
            </button>

            <button
              type="button"
              role="tab"
              id="sales-tab-operational"
              aria-selected={activeTab === "operational"}
              aria-controls="sales-panel-operational"
              onClick={() => setActiveTab("operational")}
              data-testid="sales-tab-operational"
              className={cn(
                "inline-flex h-9 shrink-0 cursor-pointer items-center gap-1.5 rounded-lg px-3.5 text-xs font-semibold whitespace-nowrap transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary",
                activeTab === "operational"
                  ? "bg-primary text-white shadow-xs"
                  : "text-text-secondary hover:bg-neutral hover:text-on-surface",
              )}
            >
              <ShoppingCart className="h-4 w-4 shrink-0" aria-hidden="true" />
              <span>Đơn bán mới &amp; xuất kho</span>
            </button>

            <button
              type="button"
              role="tab"
              id="sales-tab-history"
              aria-selected={activeTab === "history"}
              aria-controls="sales-panel-history"
              onClick={() => setActiveTab("history")}
              data-testid="sales-tab-history"
              className={cn(
                "inline-flex h-9 shrink-0 cursor-pointer items-center gap-1.5 rounded-lg px-3.5 text-xs font-semibold whitespace-nowrap transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary",
                activeTab === "history"
                  ? "bg-primary text-white shadow-xs"
                  : "text-text-secondary hover:bg-neutral hover:text-on-surface",
              )}
            >
              <History className="h-4 w-4 shrink-0" aria-hidden="true" />
              <span>Lịch sử nhập dữ liệu</span>
            </button>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <Button
              type="button"
              variant="ghost"
              size="sm"
              aria-expanded={rulesOpen}
              aria-controls="sales-business-rules-panel"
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

            <Button
              variant="outline"
              size="md"
              disabled={!isAdmin}
              title={
                isAdmin
                  ? "Mở trình nhập dữ liệu bán hàng từ tệp CSV hoặc Excel"
                  : "Thao tác nhập dữ liệu yêu cầu quyền quản lý hoặc quản trị viên"
              }
              onClick={() => setWizardOpen((prev) => !prev)}
            >
              <Upload className="h-4 w-4" aria-hidden="true" />
              <span>{wizardOpen ? "Đóng trình nhập tệp" : "Nhập tệp bán hàng"}</span>
            </Button>

            <Button
              variant="primary"
              size="md"
              onClick={() => {
                setActiveTab("operational");
                if (canOperate) {
                  setOpenComposerNonce((n) => n + 1);
                }
              }}
              data-testid="quick-open-operational-sales-btn"
            >
              <Plus className="h-4 w-4" aria-hidden="true" />
              <span>Tạo đơn bán</span>
            </Button>
          </div>
        </div>

        {rulesOpen ? (
          <div
            id="sales-business-rules-panel"
            className="mt-2.5 grid grid-cols-1 gap-2.5 border-t border-border pt-2.5 text-xs text-text-secondary md:grid-cols-2"
          >
            <div className="rounded-lg border border-border bg-neutral/70 px-3 py-2">
              <p className="font-semibold text-on-surface">
                1. Đơn bán mới tại quầy (VND đồng nguyên)
              </p>
              <p className="mt-0.5 leading-relaxed">
                Đơn nháp chưa trừ tồn kho; chỉ khi xác nhận mới ghi sổ xuất kho nguyên tử và xếp hàng cập nhật Tổng quan. Thu tiền ghi nhận thủ công tại quầy, không gọi cổng thanh toán trực tuyến.
              </p>
            </div>
            <div className="rounded-lg border border-border bg-neutral/70 px-3 py-2">
              <p className="font-semibold text-on-surface">
                2. Nhập tệp lịch sử tách biệt tồn kho hiện hành
              </p>
              <p className="mt-0.5 leading-relaxed">
                Tệp CSV / Excel lịch sử phục vụ phân tích xu hướng và đối chiếu doanh thu quá khứ, tách biệt hoàn toàn với đơn quầy mới và không tự động trừ lại số dư tồn kho vật lý hiện tại.
              </p>
            </div>
          </div>
        ) : null}
      </div>

      {/* Operational Sale Published Banner */}
      {lastPublishedOpSale ? (
        <div
          role="status"
          className="flex flex-col gap-3 rounded-xl border border-success-border bg-success-bg p-3.5 text-xs text-success-text sm:flex-row sm:items-center sm:justify-between"
          data-testid="operational-sale-published-banner"
        >
          <div className="flex items-start gap-2.5">
            <CheckCircle2 className="mt-0.5 h-5 w-5 shrink-0" aria-hidden="true" />
            <div>
              <p className="font-semibold">
                Đã xuất kho và đồng bộ Tổng quan cho hóa đơn {lastPublishedOpSale.sale_code}
              </p>
              <p className="mt-0.5 tabular-nums">
                Cửa hàng {lastPublishedOpSale.location_name} · Xuất{" "}
                {formatNumberVi(lastPublishedOpSale.total_issued_base_qty)} đơn vị · Doanh thu thuần{" "}
                {formatDecimalVnd(lastPublishedOpSale.net_revenue_amount, lastPublishedOpSale.currency)}.
              </p>
            </div>
          </div>
          <div className="flex shrink-0 flex-wrap items-center gap-2">
            <Button
              type="button"
              variant="outline"
              size="sm"
              onClick={() => setReceiptSaleId(lastPublishedOpSale.sale_id)}
            >
              <Printer className="h-3.5 w-3.5" aria-hidden="true" />
              <span>In hóa đơn</span>
            </Button>
            <Link
              href="/dashboard"
              className="inline-flex h-8 shrink-0 items-center justify-center gap-1.5 rounded-lg bg-primary px-3 text-xs font-semibold text-white transition-colors hover:bg-primary-hover focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
            >
              <span>Mở Tổng quan</span>
              <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
            </Link>
          </div>
        </div>
      ) : null}

      {/* Published Completion Banner for Historical CSV/Excel */}
      {lastPublishedBatch ? (
        <div
          role="status"
          className="flex flex-col gap-3 rounded-xl border border-success-border bg-success-bg p-3.5 text-xs text-success-text sm:flex-row sm:items-center sm:justify-between"
        >
          <div className="flex items-start gap-2.5">
            <CheckCircle2 className="mt-0.5 h-5 w-5 shrink-0" aria-hidden="true" />
            <div>
              <p className="font-semibold">
                Đã cập nhật báo cáo phân tích từ tệp lịch sử {lastPublishedBatch.filename}
              </p>
              <p className="mt-0.5 tabular-nums">
                Đã lưu {formatNumberVi(lastPublishedBatch.inserted_orders_count)} đơn mới, bỏ qua{" "}
                {formatNumberVi(lastPublishedBatch.skipped_duplicate_orders_count)} đơn trùng (không trừ lại tồn kho hiện hành).
              </p>
            </div>
          </div>
          <div className="flex shrink-0 flex-wrap items-center gap-2">
            <Link
              href="/dashboard"
              className="inline-flex h-9 shrink-0 items-center justify-center gap-1.5 rounded-lg bg-primary px-3.5 text-xs font-semibold text-white transition-colors hover:bg-primary-hover focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
            >
              <span>Mở Tổng quan</span>
              <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
            </Link>
            <Link
              href="/assistant"
              className="inline-flex h-9 shrink-0 items-center justify-center gap-1.5 rounded-lg border border-border-strong bg-surface px-3.5 text-xs font-semibold text-on-surface transition-colors hover:bg-neutral focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
            >
              <Sparkles className="h-4 w-4 text-primary" aria-hidden="true" />
              <span>Hỏi Trợ lý phân tích</span>
            </Link>
          </div>
        </div>
      ) : null}

      {/* Import Wizard */}
      {wizardOpen ? (
        <SalesImportWizard
          isAdmin={isAdmin}
          isOpen
          onClose={() => setWizardOpen(false)}
          onImportPublished={handleImportPublished}
          onHistoryChanged={handleHistoryChanged}
        />
      ) : null}

      {/* 3 Filtered Summary Cards when viewing Orders / History */}
      {activeTab !== "operational" ? (
        <section aria-label="Tổng hợp đơn hàng đang hiển thị">
          <div className="grid grid-cols-1 gap-3.5 sm:grid-cols-2 lg:grid-cols-3">
            <KpiCard
              title="Tổng doanh thu"
              value={
                orderSummary
                  ? formatDecimalVnd(orderSummary.total_revenue, orderSummary.currency)
                  : "—"
              }
              subtitle="Tổng giá trị các đơn hàng đang lọc"
              icon={Banknote}
              emphasis="hero"
              accent="primary"
            />
            <KpiCard
              title="Số đơn hàng"
              value={orderSummary ? formatNumberVi(orderSummary.total_orders) : "—"}
              subtitle="Tổng số đơn hàng trong danh sách"
              icon={ShoppingBag}
              accent="secondary"
            />
            <div className="sm:col-span-2 lg:col-span-1">
              <KpiCard
                title="Số lượng đã bán"
                value={orderSummary ? formatNumberVi(orderSummary.total_quantity) : "—"}
                subtitle="Tổng đơn vị sản phẩm trên các đơn"
                icon={PackageCheck}
                accent="primary"
              />
            </div>
          </div>
        </section>
      ) : null}

      {/* Tab Panels */}
      <div
        role="tabpanel"
        id="sales-panel-orders"
        aria-labelledby="sales-tab-orders"
        className="min-w-0"
        hidden={activeTab !== "orders"}
      >
        {activeTab === "orders" ? (
          <SalesOrdersPanel
            refreshNonce={ordersRefreshNonce}
            onSelectOrder={setSelectedOrderId}
            onOpenOperationalSale={(saleId) => {
              setSelectedOperationalSaleId(saleId);
            }}
            onSummaryLoaded={handleSummaryLoaded}
          />
        ) : null}
      </div>

      <div
        role="tabpanel"
        id="sales-panel-operational"
        aria-labelledby="sales-tab-operational"
        className="min-w-0"
        hidden={activeTab !== "operational"}
      >
        {activeTab === "operational" ? (
          <SalesOperationalPanel
            canOperate={canOperate}
            refreshNonce={operationalRefreshNonce}
            openComposerNonce={openComposerNonce}
            editingDraft={editingDraft}
            initialCampaignCode={urlCampaignCode}
            initialLocationId={urlLocationId}
            onClearEditingDraft={() => setEditingDraft(null)}
            onSelectSale={setSelectedOperationalSaleId}
            onOpenReceipt={setReceiptSaleId}
            onOrderCommittedOrChanged={handleOperationalOrderChanged}
            onOrderPublished={handleOperationalOrderPublished}
          />
        ) : null}
      </div>

      <div
        role="tabpanel"
        id="sales-panel-history"
        aria-labelledby="sales-tab-history"
        className="min-w-0"
        hidden={activeTab !== "history"}
      >
        {activeTab === "history" ? (
          <SalesImportHistoryPanel
            isAdmin={isAdmin}
            refreshNonce={historyRefreshNonce}
            onRetryTriggered={() => {
              setOrdersRefreshNonce((n) => n + 1);
              setHistoryRefreshNonce((n) => n + 1);
            }}
          />
        ) : null}
      </div>

      {/* Drawers & Printable Receipt Modal */}
      <OrderDetailDrawer
        orderId={selectedOrderId}
        onClose={() => setSelectedOrderId(null)}
        onOpenOperationalSale={(saleId) => {
          setSelectedOrderId(null);
          setSelectedOperationalSaleId(saleId);
        }}
      />

      <OperationalSaleDrawer
        saleId={selectedOperationalSaleId}
        canOperate={canOperate}
        onClose={() => setSelectedOperationalSaleId(null)}
        onEditDraft={(detail) => {
          setSelectedOperationalSaleId(null);
          setActiveTab("operational");
          setEditingDraft(detail);
        }}
        onOpenReceipt={(saleId) => setReceiptSaleId(saleId)}
        onOrderChanged={handleOperationalOrderChanged}
        onOrderPublished={handleOperationalOrderPublished}
      />

      <OperationalSaleReceiptModal
        saleId={receiptSaleId}
        onClose={() => setReceiptSaleId(null)}
      />
    </div>
  );
}
