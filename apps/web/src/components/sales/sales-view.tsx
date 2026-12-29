"use client";

import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import {
  ArrowRight,
  CheckCircle2,
  ChevronDown,
  FileSpreadsheet,
  Info,
  Plus,
  Printer,
  ShoppingBag,
  ShoppingCart,
  Sparkles,
  Upload,
} from "lucide-react";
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
} from "@/types/sales";

interface SalesViewProps {
  isAdmin: boolean;
  canOperate?: boolean;
  canBackdate?: boolean;
}

type ActiveTab = "orders" | "create" | "import";

function resolveTabParam(raw: string | null): ActiveTab {
  if (raw === "create" || raw === "operational") {
    return "create";
  }
  if (raw === "import" || raw === "history") {
    return "import";
  }
  return "orders";
}

export function SalesView({ isAdmin, canOperate = isAdmin, canBackdate = false }: SalesViewProps) {
  const router = useRouter();
  const pathname = usePathname();
  const searchParams = useSearchParams();

  const urlTab = searchParams.get("tab");
  const urlSaleId = searchParams.get("sale_id");
  const urlOrderId = searchParams.get("order_id");
  const urlImportId = searchParams.get("import_id");
  const urlCampaignCode = searchParams.get("campaign_code")?.trim() ?? "";
  const urlLocationId = searchParams.get("location_id")?.trim() ?? "";

  const [activeTab, setActiveTab] = useState<ActiveTab>(() => {
    if (urlImportId && /^imp_[0-9a-f]{16,24}$/.test(urlImportId.trim())) {
      return "import";
    }
    if (urlSaleId && /^opso_[0-9a-f]{16,24}$/.test(urlSaleId.trim())) {
      return "create";
    }
    return resolveTabParam(urlTab);
  });

  const [wizardOpen, setWizardOpen] = useState(false);
  const [rulesOpen, setRulesOpen] = useState(false);
  const [openComposerNonce, setOpenComposerNonce] = useState(0);
  const [operationalStatusPreset, setOperationalStatusPreset] = useState<string>("");
  const [selectedOrderId, setSelectedOrderId] = useState<string | null>(() =>
    urlOrderId && /^ord_[0-9a-f]{16,24}$/.test(urlOrderId.trim())
      ? urlOrderId.trim()
      : null,
  );
  const [selectedOperationalSaleId, setSelectedOperationalSaleId] = useState<
    string | null
  >(() =>
    urlSaleId && /^opso_[0-9a-f]{16,24}$/.test(urlSaleId.trim())
      ? urlSaleId.trim()
      : null,
  );
  const [focusedImportId, setFocusedImportId] = useState<string | null>(() =>
    urlImportId && /^imp_[0-9a-f]{16,24}$/.test(urlImportId.trim())
      ? urlImportId.trim()
      : null,
  );
  const [receiptSaleId, setReceiptSaleId] = useState<string | null>(null);
  const [editingDraft, setEditingDraft] =
    useState<OperationalSaleOrderDetail | null>(null);

  const [ordersRefreshNonce, setOrdersRefreshNonce] = useState(0);
  const [historyRefreshNonce, setHistoryRefreshNonce] = useState(0);
  const [operationalRefreshNonce, setOperationalRefreshNonce] = useState(0);

  const [lastPublishedBatch, setLastPublishedBatch] =
    useState<SalesImportBatchSummary | null>(null);
  const [lastPublishedOpSale, setLastPublishedOpSale] =
    useState<OperationalSaleOrderDetail | null>(null);

  const syncTabToUrl = useCallback(
    (nextTab: ActiveTab, extra?: Record<string, string | null>) => {
      setActiveTab(nextTab);
      const params = new URLSearchParams(searchParams.toString());
      params.set("tab", nextTab);
      if (nextTab !== "import") {
        params.delete("import_id");
      }
      if (nextTab !== "create") {
        params.delete("sale_id");
      }
      if (extra) {
        for (const [k, v] of Object.entries(extra)) {
          if (v) {
            params.set(k, v);
          } else {
            params.delete(k);
          }
        }
      }
      const qs = params.toString();
      router.replace(qs ? `${pathname}?${qs}` : pathname, { scroll: false });
    },
    [pathname, router, searchParams],
  );

  useEffect(() => {
    if (!urlTab && !urlSaleId && !urlOrderId && !urlImportId) {
      return;
    }
    const timer = window.setTimeout(() => {
      if (urlImportId && /^imp_[0-9a-f]{16,24}$/.test(urlImportId.trim())) {
        setActiveTab("import");
        setFocusedImportId(urlImportId.trim());
        return;
      }
      if (urlSaleId && /^opso_[0-9a-f]{16,24}$/.test(urlSaleId.trim())) {
        setActiveTab("create");
        setSelectedOperationalSaleId(urlSaleId.trim());
        return;
      }
      if (urlOrderId && /^ord_[0-9a-f]{16,24}$/.test(urlOrderId.trim())) {
        setSelectedOrderId(urlOrderId.trim());
      }
      if (urlTab) {
        setActiveTab(resolveTabParam(urlTab));
      }
    }, 0);
    return () => window.clearTimeout(timer);
  }, [urlTab, urlSaleId, urlOrderId, urlImportId]);

  const handleImportPublished = useCallback((batch: SalesImportBatchSummary) => {
    setLastPublishedBatch(batch);
    setOrdersRefreshNonce((n) => n + 1);
    setHistoryRefreshNonce((n) => n + 1);
  }, []);

  const handleHistoryChanged = useCallback(() => {
    setHistoryRefreshNonce((n) => n + 1);
  }, []);

  // Stable on purpose: the drawer reloads, and drops what was typed in it, when this changes.
  const closeOperationalSale = useCallback(() => setSelectedOperationalSaleId(null), []);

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

  const handleOpenOperationalFiltered = useCallback(
    (statusFilter: string) => {
      setOperationalStatusPreset(statusFilter);
      syncTabToUrl("create");
    },
    [syncTabToUrl],
  );

  return (
    <div className="@container min-w-0 space-y-4">
      {/* Executive Page Header + Navigation Bar */}
      <section className="rounded-xl border border-border bg-surface p-4 shadow-[0_1px_3px_rgba(16,42,67,0.05)]">
        <div className="flex flex-col gap-3 lg:flex-row lg:items-center lg:justify-between">
          <div className="min-w-0">
            <h1 className="text-lg font-bold tracking-tight text-on-surface sm:text-xl">
              Đơn bán &amp; Nhập liệu
            </h1>
            <p className="mt-0.5 text-xs text-text-secondary">
              Tra cứu đơn bán tại quầy, đơn trực tuyến và nhập tệp dữ liệu lịch sử vào hệ thống.
            </p>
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
              <Info className="h-4 w-4 text-primary" aria-hidden="true" />
              <span>Quy tắc nghiệp vụ</span>
              <ChevronDown
                className={cn(
                  "h-3.5 w-3.5 transition-transform duration-150",
                  rulesOpen ? "rotate-180" : "rotate-0",
                )}
                aria-hidden="true"
              />
            </Button>

            {activeTab === "import" ? (
              <Button
                type="button"
                variant="primary"
                size="md"
                disabled={!isAdmin}
                title={
                  isAdmin
                    ? "Mở trình nhập tệp dữ liệu bán hàng CSV / Excel"
                    : "Thao tác nhập tệp dữ liệu yêu cầu quyền quản lý hoặc quản trị viên"
                }
                onClick={() => setWizardOpen((prev) => !prev)}
                data-testid="sales-open-import-wizard-btn"
              >
                <Upload className="h-4 w-4" aria-hidden="true" />
                <span>
                  {wizardOpen ? "Thu gọn trình nhập tệp" : "Nhập tệp dữ liệu"}
                </span>
              </Button>
            ) : (
              <>
                <Button
                  type="button"
                  variant="outline"
                  size="sm"
                  disabled={!isAdmin}
                  title={
                    isAdmin
                      ? "Chuyển sang khu vực nhập tệp dữ liệu bán hàng lịch sử"
                      : "Thao tác nhập tệp dữ liệu yêu cầu quyền quản lý hoặc quản trị viên"
                  }
                  onClick={() => {
                    syncTabToUrl("import");
                    setWizardOpen(true);
                  }}
                >
                  <Upload className="h-4 w-4" aria-hidden="true" />
                  <span>Nhập tệp dữ liệu</span>
                </Button>

                <Button
                  type="button"
                  variant="primary"
                  size="md"
                  disabled={!canOperate}
                  title={
                    canOperate
                      ? "Lập đơn bán mới và xuất kho tại quầy"
                      : "Tài khoản hiện tại chỉ có quyền xem, chưa được cấp quyền lập đơn bán"
                  }
                  onClick={() => {
                    syncTabToUrl("create");
                    setOpenComposerNonce((n) => n + 1);
                  }}
                  data-testid="quick-open-operational-sales-btn"
                >
                  <Plus className="h-4 w-4" aria-hidden="true" />
                  <span>Tạo đơn bán</span>
                </Button>
              </>
            )}
          </div>
        </div>

        {/* 3-Tab Segmented Navigation */}
        <div
          role="tablist"
          aria-label="Phân khu Đơn bán và Nhập liệu"
          className="mt-3.5 flex min-w-0 flex-wrap items-center gap-1 border-t border-border/80 pt-3"
        >
          <button
            type="button"
            role="tab"
            id="sales-tab-orders"
            aria-selected={activeTab === "orders"}
            aria-controls="sales-panel-orders"
            onClick={() => syncTabToUrl("orders")}
            data-testid="sales-tab-orders"
            className={cn(
              "inline-flex h-9 shrink-0 cursor-pointer items-center gap-1.5 rounded-lg px-3.5 text-xs font-semibold whitespace-nowrap transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary",
              activeTab === "orders"
                ? "bg-primary text-white shadow-xs"
                : "text-text-secondary hover:bg-neutral hover:text-on-surface",
            )}
          >
            <ShoppingBag className="h-4 w-4 shrink-0" aria-hidden="true" />
            <span>Đơn hàng</span>
          </button>

          <button
            type="button"
            role="tab"
            id="sales-tab-operational"
            aria-selected={activeTab === "create"}
            aria-controls="sales-panel-operational"
            onClick={() => syncTabToUrl("create")}
            data-testid="sales-tab-operational"
            className={cn(
              "inline-flex h-9 shrink-0 cursor-pointer items-center gap-1.5 rounded-lg px-3.5 text-xs font-semibold whitespace-nowrap transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary",
              activeTab === "create"
                ? "bg-primary text-white shadow-xs"
                : "text-text-secondary hover:bg-neutral hover:text-on-surface",
            )}
          >
            <ShoppingCart className="h-4 w-4 shrink-0" aria-hidden="true" />
            <span>Tạo đơn bán</span>
          </button>

          <button
            type="button"
            role="tab"
            id="sales-tab-history"
            aria-selected={activeTab === "import"}
            aria-controls="sales-panel-history"
            onClick={() => syncTabToUrl("import")}
            data-testid="sales-tab-history"
            className={cn(
              "inline-flex h-9 shrink-0 cursor-pointer items-center gap-1.5 rounded-lg px-3.5 text-xs font-semibold whitespace-nowrap transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary",
              activeTab === "import"
                ? "bg-primary text-white shadow-xs"
                : "text-text-secondary hover:bg-neutral hover:text-on-surface",
            )}
          >
            <FileSpreadsheet className="h-4 w-4 shrink-0" aria-hidden="true" />
            <span>Nhập tệp &amp; Lịch sử</span>
          </button>
        </div>

        {rulesOpen ? (
          <div
            id="sales-business-rules-panel"
            className="mt-3 grid grid-cols-1 gap-2.5 border-t border-border pt-3 text-xs text-text-secondary md:grid-cols-2"
          >
            <div className="rounded-lg border border-border bg-neutral/70 px-3.5 py-2.5">
              <p className="font-semibold text-on-surface">
                1. Đơn bán tại quầy &amp; cửa hàng trực tuyến
              </p>
              <p className="mt-1 leading-relaxed">
                Đơn nháp chưa ghi nhận doanh thu và chưa trừ tồn kho. Khi xác nhận đơn tại quầy, hệ thống khóa tồn kho chi nhánh, xuất kho ngay và cập nhật báo cáo Tổng quan. Trạng thái thu tiền tại quầy được nhân viên ghi nhận thủ công, phân biệt với thanh toán trực tuyến đã xác nhận.
              </p>
            </div>
            <div className="rounded-lg border border-border bg-neutral/70 px-3.5 py-2.5">
              <p className="font-semibold text-on-surface">
                2. “Nhập tệp dữ liệu” khác với “Nhập hàng”
              </p>
              <p className="mt-1 leading-relaxed">
                Nhập tệp CSV / Excel chỉ đưa dữ liệu bán hàng lịch sử vào hệ thống để phân tích và dự báo — <strong>không phải phiếu nhập hàng</strong> và <strong>không tự động trừ hoặc cộng tồn kho hiện tại</strong>. Để nhận hàng thực tế, dùng phân hệ Mua hàng / Tồn kho.
              </p>
            </div>
          </div>
        ) : null}
      </section>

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
                Đã xuất kho và cập nhật phân tích cho hóa đơn {lastPublishedOpSale.sale_code}
              </p>
              <p className="mt-0.5 tabular-nums">
                Chi nhánh {lastPublishedOpSale.location_name} · Xuất{" "}
                {formatNumberVi(lastPublishedOpSale.total_items_count)} mặt hàng · Doanh thu thuần{" "}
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
                Đã cập nhật báo cáo phân tích từ tệp dữ liệu {lastPublishedBatch.filename}
              </p>
              <p className="mt-0.5 tabular-nums">
                Đã lưu {formatNumberVi(lastPublishedBatch.inserted_orders_count)} đơn mới, bỏ qua{" "}
                {formatNumberVi(lastPublishedBatch.skipped_duplicate_orders_count)} đơn trùng (không ảnh hưởng tồn kho hiện tại).
              </p>
            </div>
          </div>
          <div className="flex shrink-0 flex-wrap items-center gap-2">
            <Link
              href="/dashboard"
              className="inline-flex h-8 shrink-0 items-center justify-center gap-1.5 rounded-lg bg-primary px-3 text-xs font-semibold text-white transition-colors hover:bg-primary-hover focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
            >
              <span>Mở Tổng quan</span>
              <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
            </Link>
            <Link
              href="/assistant"
              className="inline-flex h-8 shrink-0 items-center justify-center gap-1.5 rounded-lg border border-border-strong bg-surface px-3 text-xs font-semibold text-on-surface transition-colors hover:bg-neutral focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
            >
              <Sparkles className="h-3.5 w-3.5 text-primary" aria-hidden="true" />
              <span>Hỏi Trợ lý</span>
            </Link>
          </div>
        </div>
      ) : null}

      {/* Tab 1: Unified Orders List */}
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
            onJumpToOperationalStatus={handleOpenOperationalFiltered}
          />
        ) : null}
      </div>

      {/* Tab 2: Create Operational Sale & Manage POS Orders */}
      <div
        role="tabpanel"
        id="sales-panel-operational"
        aria-labelledby="sales-tab-operational"
        className="min-w-0"
        hidden={activeTab !== "create"}
      >
        {activeTab === "create" ? (
          <SalesOperationalPanel
            canOperate={canOperate}
            canBackdate={canBackdate}
            refreshNonce={operationalRefreshNonce}
            openComposerNonce={openComposerNonce}
            presetStatusFilter={operationalStatusPreset}
            onClearPresetStatusFilter={() => setOperationalStatusPreset("")}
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

      {/* Tab 3: File Import Wizard + Import History Unified */}
      <div
        role="tabpanel"
        id="sales-panel-history"
        aria-labelledby="sales-tab-history"
        className="min-w-0 space-y-4"
        hidden={activeTab !== "import"}
      >
        {activeTab === "import" ? (
          <>
            {wizardOpen || (isAdmin && !focusedImportId) ? (
              <SalesImportWizard
                isAdmin={isAdmin}
                isOpen
                showCloseButton={wizardOpen && Boolean(focusedImportId)}
                onClose={() => setWizardOpen(false)}
                onImportPublished={handleImportPublished}
                onHistoryChanged={handleHistoryChanged}
              />
            ) : null}
            <SalesImportHistoryPanel
              isAdmin={isAdmin}
              refreshNonce={historyRefreshNonce}
              initialInspectImportId={focusedImportId}
              onClearInitialInspect={() => setFocusedImportId(null)}
              onRetryTriggered={() => {
                setOrdersRefreshNonce((n) => n + 1);
                setHistoryRefreshNonce((n) => n + 1);
              }}
            />
          </>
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
        canBackdate={canBackdate}
        onClose={closeOperationalSale}
        onEditDraft={(detail) => {
          setSelectedOperationalSaleId(null);
          syncTabToUrl("create");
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
