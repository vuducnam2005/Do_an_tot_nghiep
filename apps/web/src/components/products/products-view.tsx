"use client";

import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import {
  AlertTriangle,
  Boxes,
  CheckCircle2,
  ChevronDown,
  ChevronLeft,
  ChevronRight,
  Download,
  FolderTree,
  Info,
  Package,
  Plus,
  RefreshCw,
  Search,
  Tag,
  Upload,
  Warehouse,
} from "lucide-react";
import {
  CategoryTreePanel,
  PriceListsPanel,
} from "@/components/products/catalog-tree-and-pricing-panels";
import {
  ProductDetailDrawer,
} from "@/components/products/product-detail-drawer";
import {
  ProductFormModal,
  type ProductPrefillValues,
} from "@/components/products/product-form-modal";
import {
  formatCatalogActionError,
  formatCatalogPriceVi,
  formatMarginPctVi,
  formatSignedVndVi,
  getAttentionReasonMeta,
  getMarginBandMeta,
  getProductStatusMeta,
} from "@/components/products/product-helpers";
import { ProductImportWizard } from "@/components/products/product-import-wizard";
import { InventoryImportWizard } from "@/components/products/inventory-import-wizard";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import {
  downloadProductsCsv,
  fetchInventory,
  fetchOrgLocations,
  fetchProducts,
} from "@/lib/api/client";
import { formatNumberVi } from "@/lib/formatters/retail";
import { cn } from "@/lib/utils";
import type { OrgLocationItem } from "@/types/organization";
import type {
  InventoryListResponse,
  MarginBandFilter,
  ProductListResponse,
  ProductSortOption,
  ProductStatus,
  ProductSummaryItem,
  StockLevelFilter,
} from "@/types/products";

interface ProductsViewProps {
  canWrite: boolean;
  canViewCost?: boolean;
}

type ActiveTab = "catalog" | "inventory" | "categories" | "pricing";

export function ProductsView({ canWrite, canViewCost = true }: ProductsViewProps) {
  const searchParams = useSearchParams();
  const initialQuery = searchParams.get("q")?.trim() ?? "";
  const rawTab = searchParams.get("tab")?.trim();
  const initialTab: ActiveTab =
    rawTab === "inventory" || rawTab === "categories" || rawTab === "pricing"
      ? rawTab
      : "catalog";

  const [activeTab, setActiveTab] = useState<ActiveTab>(initialTab);

  const [searchInput, setSearchInput] = useState(initialQuery);
  const [debouncedQuery, setDebouncedQuery] = useState(initialQuery);
  const [selectedCategory, setSelectedCategory] = useState("");
  const [selectedStatus, setSelectedStatus] = useState<ProductStatus | "ALL">("ALL");
  const [selectedMarginBand, setSelectedMarginBand] = useState<MarginBandFilter>("ALL");
  const [selectedLocationId, setSelectedLocationId] = useState("");
  const [locations, setLocations] = useState<OrgLocationItem[]>([]);
  const [attentionOnly, setAttentionOnly] = useState(false);
  const [sortOption, setSortOption] = useState<ProductSortOption>("name_asc");
  const [stockLevel, setStockLevel] = useState<StockLevelFilter>("ALL");
  const [page, setPage] = useState(1);

  const [catalogData, setCatalogData] = useState<ProductListResponse | null>(null);
  const [inventoryData, setInventoryData] = useState<InventoryListResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [exportingCsv, setExportingCsv] = useState(false);
  const [errorMessage, setErrorMessage] = useState("");
  const [feedbackMessage, setFeedbackMessage] = useState("");

  const [selectedProductId, setSelectedProductId] = useState<string | null>(null);
  const [formOpen, setFormOpen] = useState(false);
  const [formMode, setFormMode] = useState<"create" | "edit">("create");
  const [editingProduct, setEditingProduct] = useState<ProductSummaryItem | null>(null);
  const [prefillValues, setPrefillValues] = useState<ProductPrefillValues | null>(null);
  const [importOpen, setImportOpen] = useState(false);
  const [inventoryImportOpen, setInventoryImportOpen] = useState(false);
  const [rulesOpen, setRulesOpen] = useState(false);
  const [reloadNonce, setReloadNonce] = useState(0);

  useEffect(() => {
    const controller = new AbortController();
    fetchOrgLocations(false, controller.signal)
      .then((resp) => {
        if (!controller.signal.aborted) {
          const activeBranches = resp.items.filter(
            (loc) => !loc.is_system_unknown && loc.status === "ACTIVE",
          );
          setLocations(activeBranches);
        }
      })
      .catch(() => {
        // Non-blocking: branch dropdown simply stays hidden if user lacks org view or no branches exist
      });
    return () => controller.abort();
  }, []);

  useEffect(() => {
    const timer = setTimeout(() => {
      setDebouncedQuery(searchInput.trim());
      setPage(1);
    }, 250);
    return () => clearTimeout(timer);
  }, [searchInput]);

  const loadCurrentTab = useCallback(
    async (signal?: AbortSignal) => {
      setLoading(true);
      setErrorMessage("");
      try {
        if (activeTab === "inventory") {
          const [invResp, summaryResp] = await Promise.all([
            fetchInventory(
              {
                q: debouncedQuery,
                category: selectedCategory,
                stockLevel,
                status: selectedStatus,
                page,
                pageSize: 20,
              },
              signal,
            ),
            fetchProducts(
              {
                locationId: selectedLocationId || undefined,
                page: 1,
                pageSize: 1,
              },
              signal,
            ),
          ]);
          if (!signal?.aborted) {
            setInventoryData(invResp);
            setCatalogData(summaryResp);
          }
        } else {
          const resp = await fetchProducts(
            {
              q: debouncedQuery,
              category: selectedCategory,
              status: selectedStatus,
              attentionOnly,
              marginBand: canViewCost ? selectedMarginBand : "ALL",
              locationId: selectedLocationId || undefined,
              sort: sortOption,
              page,
              pageSize: 20,
            },
            signal,
          );
          if (!signal?.aborted) {
            setCatalogData(resp);
          }
        }
      } catch (error) {
        if (!signal?.aborted) {
          setErrorMessage(
            formatCatalogActionError(error, "Không thể tải danh mục sản phẩm và tồn kho."),
          );
        }
      } finally {
        if (!signal?.aborted) {
          setLoading(false);
        }
      }
    },
    [
      activeTab,
      debouncedQuery,
      selectedCategory,
      selectedStatus,
      attentionOnly,
      canViewCost,
      selectedMarginBand,
      selectedLocationId,
      sortOption,
      stockLevel,
      page,
    ],
  );

  useEffect(() => {
    const controller = new AbortController();
    const timer = window.setTimeout(() => {
      void loadCurrentTab(controller.signal);
    }, 0);
    return () => {
      window.clearTimeout(timer);
      controller.abort();
    };
  }, [loadCurrentTab, reloadNonce]);

  const triggerReload = () => {
    setReloadNonce((prev) => prev + 1);
  };

  const openCreateModal = (prefill: ProductPrefillValues | null = null) => {
    setFormMode("create");
    setEditingProduct(null);
    setPrefillValues(prefill);
    setFormOpen(true);
  };

  const openEditModal = (product: ProductSummaryItem) => {
    setFormMode("edit");
    setEditingProduct(product);
    setPrefillValues(null);
    setFormOpen(true);
  };

  const handleExportCatalogCsv = async () => {
    if (exportingCsv) {
      return;
    }
    setExportingCsv(true);
    setErrorMessage("");
    try {
      const { blob, filename } = await downloadProductsCsv({
        q: debouncedQuery,
        category: selectedCategory,
        status: selectedStatus,
        attentionOnly,
        marginBand: canViewCost ? selectedMarginBand : "ALL",
        locationId: selectedLocationId || undefined,
      });
      const blobUrl = window.URL.createObjectURL(blob);
      const anchor = document.createElement("a");
      anchor.href = blobUrl;
      anchor.download = filename;
      document.body.appendChild(anchor);
      anchor.click();
      anchor.remove();
      window.URL.revokeObjectURL(blobUrl);
      setFeedbackMessage(`Đã xuất tệp danh mục "${filename}".`);
    } catch (error) {
      setErrorMessage(
        formatCatalogActionError(error, "Không thể xuất danh mục sản phẩm ra tệp bảng tính."),
      );
    } finally {
      setExportingCsv(false);
    }
  };

  const summary = catalogData?.summary;
  const showCost = canViewCost && summary?.cost_visibility !== "RESTRICTED";
  const categories = catalogData?.categories ?? inventoryData?.categories ?? [];
  const totalPages =
    activeTab === "catalog"
      ? (catalogData?.total_pages ?? 0)
      : activeTab === "inventory"
        ? (inventoryData?.total_pages ?? 0)
        : 0;

  const toggleQuickMarginBand = (band: MarginBandFilter) => {
    setActiveTab("catalog");
    setSelectedMarginBand((prev) => (prev === band ? "ALL" : band));
    setPage(1);
  };

  return (
    <div className="min-w-0 space-y-4">
      {/* Unified 1-line Workflow Tab & Action Toolbar */}
      <div className="rounded-xl border border-border bg-surface p-2 shadow-[0_1px_3px_rgba(16,42,67,0.05)]">
        <div className="flex flex-col gap-2.5 xl:flex-row xl:items-center xl:justify-between">
          <div
            className="flex min-w-0 items-center gap-1 overflow-x-auto pb-0.5 xl:pb-0"
            role="tablist"
            aria-label="Chế độ xem sản phẩm và tồn kho"
          >
            <button
              type="button"
              role="tab"
              aria-selected={activeTab === "catalog"}
              onClick={() => {
                setActiveTab("catalog");
                setPage(1);
              }}
              className={cn(
                "inline-flex h-9 shrink-0 cursor-pointer items-center gap-1.5 rounded-lg px-3 text-xs font-semibold whitespace-nowrap transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary",
                activeTab === "catalog"
                  ? "bg-primary text-white shadow-xs"
                  : "text-text-secondary hover:bg-neutral hover:text-on-surface",
              )}
            >
              <Package className="h-4 w-4 shrink-0" aria-hidden="true" />
              <span>Danh mục sản phẩm</span>
            </button>
            <button
              type="button"
              role="tab"
              aria-selected={activeTab === "inventory"}
              onClick={() => {
                setActiveTab("inventory");
                setPage(1);
              }}
              className={cn(
                "inline-flex h-9 shrink-0 cursor-pointer items-center gap-1.5 rounded-lg px-3 text-xs font-semibold whitespace-nowrap transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary",
                activeTab === "inventory"
                  ? "bg-primary text-white shadow-xs"
                  : "text-text-secondary hover:bg-neutral hover:text-on-surface",
              )}
            >
              <Boxes className="h-4 w-4 shrink-0" aria-hidden="true" />
              <span>Tồn kho hiện tại</span>
            </button>
            <button
              type="button"
              role="tab"
              aria-selected={activeTab === "categories"}
              onClick={() => setActiveTab("categories")}
              className={cn(
                "inline-flex h-9 shrink-0 cursor-pointer items-center gap-1.5 rounded-lg px-3 text-xs font-semibold whitespace-nowrap transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary",
                activeTab === "categories"
                  ? "bg-primary text-white shadow-xs"
                  : "text-text-secondary hover:bg-neutral hover:text-on-surface",
              )}
            >
              <FolderTree className="h-4 w-4 shrink-0" aria-hidden="true" />
              <span>Cây danh mục</span>
            </button>
            <button
              type="button"
              role="tab"
              aria-selected={activeTab === "pricing"}
              onClick={() => setActiveTab("pricing")}
              className={cn(
                "inline-flex h-9 shrink-0 cursor-pointer items-center gap-1.5 rounded-lg px-3 text-xs font-semibold whitespace-nowrap transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary",
                activeTab === "pricing"
                  ? "bg-primary text-white shadow-xs"
                  : "text-text-secondary hover:bg-neutral hover:text-on-surface",
              )}
            >
              <Tag className="h-4 w-4 shrink-0" aria-hidden="true" />
              <span>Bảng giá theo kỳ</span>
            </button>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <Button
              type="button"
              variant="ghost"
              size="sm"
              aria-expanded={rulesOpen}
              aria-controls="products-business-rules-panel"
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
              type="button"
              variant="outline"
              size="sm"
              onClick={() => void handleExportCatalogCsv()}
              disabled={exportingCsv}
            >
              <Download className="h-3.5 w-3.5" aria-hidden="true" />
              <span>{exportingCsv ? "Đang xuất..." : "Xuất bảng tính"}</span>
            </Button>

            {canWrite ? (
              <>
                {activeTab === "inventory" ? (
                  <Button
                    type="button"
                    variant="outline"
                    size="sm"
                    onClick={() => setInventoryImportOpen(true)}
                  >
                    <Upload className="h-3.5 w-3.5" aria-hidden="true" />
                    <span>Nhập tồn kho từ tệp</span>
                  </Button>
                ) : null}
                <Button
                  type="button"
                  variant="outline"
                  size="sm"
                  onClick={() => setImportOpen(true)}
                >
                  <Upload className="h-3.5 w-3.5" aria-hidden="true" />
                  <span>Nhập từ tệp danh mục</span>
                </Button>
                <Button
                  type="button"
                  variant="primary"
                  size="md"
                  onClick={() => openCreateModal(null)}
                >
                  <Plus className="h-4 w-4" aria-hidden="true" />
                  <span>Thêm sản phẩm</span>
                </Button>
              </>
            ) : (
              <Badge variant="neutral" className="whitespace-nowrap">
                Chế độ chỉ xem
              </Badge>
            )}
          </div>
        </div>

        {rulesOpen ? (
          <div
            id="products-business-rules-panel"
            className="mt-2.5 grid grid-cols-1 gap-2.5 border-t border-border pt-2.5 text-xs text-text-secondary md:grid-cols-2"
          >
            <div className="rounded-lg border border-border bg-neutral/70 px-3 py-2">
              <p className="font-semibold text-on-surface">
                1. Giá bán, bảng giá theo kỳ &amp; giá vốn danh mục
              </p>
              <p className="mt-0.5 leading-relaxed">
                Thay đổi giá hoặc tên sản phẩm chỉ áp dụng cho giao dịch mới, tuyệt đối không sửa ngược đơn hàng đã bán. Giá vốn trên danh mục chỉ mang tính tham chiếu trước khi có phiếu nhập mua xác thực.
              </p>
            </div>
            <div className="rounded-lg border border-border bg-neutral/70 px-3 py-2">
              <p className="font-semibold text-on-surface">
                2. Đồng bộ tồn kho từ Sổ kho đa địa điểm
              </p>
              <p className="mt-0.5 leading-relaxed">
                Số lượng tồn hiện tại tổng hợp trực tiếp từ số dư khả dụng tại các cửa hàng và kho lưu trữ (tách riêng lượng hàng đang luân chuyển trên đường đi).
              </p>
            </div>
          </div>
        ) : null}
      </div>

      {/* 4 Executive Profitability & Inventory KPI Cards (V5-P2) */}
      <div
        data-testid="products-kpi-grid"
        className="grid grid-cols-1 gap-3.5 sm:grid-cols-2 lg:grid-cols-4"
      >
        <div className="rounded-xl border border-border bg-surface p-4 shadow-[0_1px_3px_rgba(16,42,67,0.05)]">
          <p className="text-xs font-medium text-text-muted">
            Tổng sản phẩm &amp; Tồn khả dụng
          </p>
          {summary ? (
            <>
              <p className="mt-1.5 text-2xl font-bold text-on-surface tabular-nums whitespace-nowrap">
                {formatNumberVi(summary.total_products)} SP
              </p>
              <p className="mt-1 text-xs text-text-secondary tabular-nums">
                {formatNumberVi(summary.active_count)} đang bán · Tồn{" "}
                <strong className="font-semibold text-on-surface">
                  {formatNumberVi(summary.total_on_hand_units)}
                </strong>{" "}
                đv ({formatNumberVi(summary.out_of_stock_count)} hết hàng)
              </p>
            </>
          ) : (
            <Skeleton className="mt-2 h-9 w-28" />
          )}
        </div>

        {showCost ? (
          <div className="rounded-xl border border-border bg-surface p-4 shadow-[0_1px_3px_rgba(16,42,67,0.05)]">
            <p className="text-xs font-medium text-text-muted">
              Giá trị tồn theo Giá gốc
            </p>
            {summary ? (
              <>
                <p className="mt-1.5 text-2xl font-bold text-on-surface tabular-nums whitespace-nowrap">
                  {summary.total_inventory_cost_value
                    ? formatCatalogPriceVi(summary.total_inventory_cost_value)
                    : "Chưa đủ giá gốc"}
                </p>
                <p className="mt-1 text-xs text-text-secondary tabular-nums">
                  Đủ giá trên {formatNumberVi(summary.products_with_full_pricing_count ?? 0)}/
                  {formatNumberVi(summary.total_products)} sản phẩm
                </p>
              </>
            ) : (
              <Skeleton className="mt-2 h-9 w-36" />
            )}
          </div>
        ) : (
          <div className="rounded-xl border border-border bg-surface p-4 shadow-[0_1px_3px_rgba(16,42,67,0.05)]">
            <p className="text-xs font-medium text-text-muted">Tình trạng tồn kho</p>
            {summary ? (
              <>
                <p className="mt-1.5 text-2xl font-bold text-on-surface tabular-nums whitespace-nowrap">
                  {formatNumberVi(summary.total_on_hand_units)} đv
                </p>
                <p className="mt-1 text-xs text-text-secondary tabular-nums">
                  {formatNumberVi(summary.out_of_stock_count)} hết hàng ·{" "}
                  {formatNumberVi(summary.low_stock_count)} sắp hết hàng
                </p>
              </>
            ) : (
              <Skeleton className="mt-2 h-9 w-28" />
            )}
          </div>
        )}

        <div className="rounded-xl border border-border bg-surface p-4 shadow-[0_1px_3px_rgba(16,42,67,0.05)]">
          <p className="text-xs font-medium text-text-muted">
            Giá trị tồn theo Giá bán
          </p>
          {summary ? (
            <>
              <p className="mt-1.5 text-2xl font-bold text-on-surface tabular-nums whitespace-nowrap">
                {formatCatalogPriceVi(summary.total_inventory_retail_value ?? "0")}
              </p>
              {showCost ? (
                <p className="mt-1 text-xs text-text-secondary tabular-nums">
                  Lãi gộp tiềm năng:{" "}
                  <strong
                    className={cn(
                      "font-semibold",
                      summary.potential_inventory_gross_profit &&
                        Number(summary.potential_inventory_gross_profit) < 0
                        ? "text-danger-text"
                        : "text-secondary",
                    )}
                  >
                    {formatSignedVndVi(summary.potential_inventory_gross_profit, "Chưa đủ dữ liệu")}
                  </strong>
                </p>
              ) : (
                <p className="mt-1 text-xs text-text-secondary">
                  Tính theo giá bán niêm yết hiện hành
                </p>
              )}
            </>
          ) : (
            <Skeleton className="mt-2 h-9 w-36" />
          )}
        </div>

        {showCost ? (
          <div className="rounded-xl border border-border bg-surface p-4 shadow-[0_1px_3px_rgba(16,42,67,0.05)]">
            <p className="text-xs font-medium text-text-muted">
              Biên lợi nhuận gộp TB &amp; Cảnh báo
            </p>
            {summary ? (
              <>
                <p className="mt-1.5 text-2xl font-bold text-secondary tabular-nums whitespace-nowrap">
                  {formatMarginPctVi(summary.average_gross_margin_pct, "Chưa đủ dữ liệu")}
                </p>
                <div className="mt-1.5 flex flex-wrap gap-1.5">
                  <button
                    type="button"
                    data-testid="quick-filter-loss"
                    onClick={() => toggleQuickMarginBand("LOSS")}
                    className={cn(
                      "inline-flex cursor-pointer items-center rounded-full border px-2 py-0.5 text-[11px] font-semibold transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary",
                      selectedMarginBand === "LOSS"
                        ? "border-danger-text bg-danger-text text-white"
                        : (summary.loss_making_products_count ?? 0) > 0
                          ? "border-danger-border bg-danger-bg text-danger-text hover:bg-danger-border/40"
                          : "border-border bg-neutral text-text-secondary hover:bg-surface-subtle",
                    )}
                  >
                    Bán lỗ ({formatNumberVi(summary.loss_making_products_count ?? 0)})
                  </button>
                  <button
                    type="button"
                    data-testid="quick-filter-low-margin"
                    onClick={() => toggleQuickMarginBand("LOW_MARGIN")}
                    className={cn(
                      "inline-flex cursor-pointer items-center rounded-full border px-2 py-0.5 text-[11px] font-semibold transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary",
                      selectedMarginBand === "LOW_MARGIN"
                        ? "border-warning-text bg-warning-text text-white"
                        : (summary.low_margin_products_count ?? 0) > 0
                          ? "border-warning-border bg-warning-bg text-warning-text hover:bg-warning-border/40"
                          : "border-border bg-neutral text-text-secondary hover:bg-surface-subtle",
                    )}
                  >
                    Biên mỏng &lt;15% ({formatNumberVi(summary.low_margin_products_count ?? 0)})
                  </button>
                </div>
              </>
            ) : (
              <Skeleton className="mt-2 h-9 w-32" />
            )}
          </div>
        ) : (
          <div className="rounded-xl border border-border bg-surface p-4 shadow-[0_1px_3px_rgba(16,42,67,0.05)]">
            <p className="text-xs font-medium text-text-muted">Cần xem xét</p>
            {summary ? (
              <>
                <p className="mt-1.5 text-2xl font-bold text-warning-text tabular-nums whitespace-nowrap">
                  {formatNumberVi(summary.attention_count)}
                </p>
                <p className="mt-1 text-xs text-text-secondary">
                  Hết hàng, sắp hết hoặc chưa có giá bán
                </p>
              </>
            ) : (
              <Skeleton className="mt-2 h-9 w-24" />
            )}
          </div>
        )}
      </div>

      {feedbackMessage ? (
        <div className="flex items-center justify-between gap-3 rounded-xl border border-success-border bg-success-bg px-4 py-2.5 text-xs text-success-text">
          <span className="flex items-center gap-2 font-medium">
            <CheckCircle2 className="h-4 w-4 shrink-0" aria-hidden="true" />
            {feedbackMessage}
          </span>
          <button
            type="button"
            onClick={() => setFeedbackMessage("")}
            className="cursor-pointer font-semibold underline"
          >
            Đóng
          </button>
        </div>
      ) : null}

      {catalogData && catalogData.unmatched_sales_count > 0 ? (
        <div className="rounded-xl border border-warning-border bg-warning-bg p-3.5">
          <div className="flex items-start gap-2.5 text-xs text-warning-text">
            <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
            <div>
              <p className="font-semibold">
                Có {formatNumberVi(catalogData.unmatched_sales_count)} mã sản phẩm đã xuất hiện trong đơn hàng nhưng chưa có trong danh mục
              </p>
              <p className="mt-0.5">
                Đơn hàng bán lẻ cũ vẫn giữ nguyên giá trị. Bạn có thể bổ sung sản phẩm vào danh mục để theo dõi tồn kho.
              </p>
            </div>
          </div>
          <div className="mt-2.5 flex flex-wrap gap-2">
            {catalogData.unmatched_sales_products.slice(0, 6).map((item) => (
              <div
                key={item.external_product_id}
                className="flex items-center gap-2 rounded-lg border border-warning-border bg-surface px-2.5 py-1 text-xs text-on-surface"
              >
                <span className="font-mono font-semibold">{item.external_product_id}</span>
                <span className="text-text-secondary">{item.latest_product_name}</span>
                {canWrite ? (
                  <button
                    type="button"
                    onClick={() =>
                      openCreateModal({
                        externalProductId: item.external_product_id,
                        productName: item.latest_product_name,
                        category: item.latest_category,
                        sellingPrice: item.latest_unit_price,
                      })
                    }
                    className="cursor-pointer font-semibold text-primary hover:underline"
                  >
                    + Thêm
                  </button>
                ) : null}
              </div>
            ))}
          </div>
        </div>
      ) : null}

      <div className="overflow-hidden rounded-xl border border-border bg-surface shadow-[0_1px_3px_rgba(16,42,67,0.05)]">
        {(activeTab === "catalog" || activeTab === "inventory") ? (
          <div className="flex flex-col gap-2.5 border-b border-border bg-neutral/80 px-4 py-3 lg:flex-row lg:flex-wrap lg:items-center">
            <div className="relative min-w-[220px] flex-1">
              <Search
                className="pointer-events-none absolute top-1/2 left-3 h-4 w-4 -translate-y-1/2 text-text-muted"
                aria-hidden="true"
              />
              <input
                type="search"
                value={searchInput}
                onChange={(event) => setSearchInput(event.target.value)}
                placeholder="Tìm theo mã sản phẩm, tên hoặc danh mục..."
                aria-label="Tìm sản phẩm"
                className="h-9 w-full rounded-lg border border-border-strong bg-surface pr-3 pl-9 text-sm text-on-surface placeholder:text-text-muted focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
              />
            </div>

            <select
              value={selectedCategory}
              onChange={(event) => {
                setSelectedCategory(event.target.value);
                setPage(1);
              }}
              aria-label="Lọc theo danh mục"
              className="h-9 w-full rounded-lg border border-border-strong bg-surface px-3 text-sm text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary sm:w-auto sm:min-w-[170px]"
            >
              <option value="">Tất cả danh mục</option>
              {categories.map((cat) => (
                <option key={cat} value={cat}>
                  {cat}
                </option>
              ))}
            </select>

            <select
              value={selectedStatus}
              onChange={(event) => {
                setSelectedStatus(event.target.value as ProductStatus | "ALL");
                setPage(1);
              }}
              aria-label="Lọc theo trạng thái"
              className="h-9 w-full rounded-lg border border-border-strong bg-surface px-3 text-sm text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary sm:w-auto sm:min-w-[155px]"
            >
              <option value="ALL">Tất cả trạng thái</option>
              <option value="ACTIVE">Đang bán</option>
              <option value="INACTIVE">Ngừng bán</option>
            </select>

            {activeTab === "catalog" ? (
              <>
                {showCost ? (
                  <select
                    value={selectedMarginBand}
                    onChange={(event) => {
                      setSelectedMarginBand(event.target.value as MarginBandFilter);
                      setPage(1);
                    }}
                    aria-label="Lọc theo nhóm biên lợi nhuận"
                    className="h-9 w-full rounded-lg border border-border-strong bg-surface px-3 text-sm text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary sm:w-auto sm:min-w-[175px]"
                  >
                    <option value="ALL">Tất cả nhóm biên lãi</option>
                    <option value="LOSS">Bán dưới giá gốc (lỗ)</option>
                    <option value="LOW_MARGIN">Biên mỏng (&lt; 15%)</option>
                    <option value="HEALTHY_MARGIN">Biên ổn định (15%–30%)</option>
                    <option value="HIGH_MARGIN">Biên lãi cao (≥ 30%)</option>
                    <option value="MISSING_COST">Thiếu giá gốc</option>
                  </select>
                ) : null}

                {locations.length > 1 ? (
                  <select
                    value={selectedLocationId}
                    onChange={(event) => {
                      setSelectedLocationId(event.target.value);
                      setPage(1);
                    }}
                    aria-label="Lọc theo chi nhánh"
                    className="h-9 w-full rounded-lg border border-border-strong bg-surface px-3 text-sm text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary sm:w-auto sm:min-w-[175px]"
                  >
                    <option value="">Tất cả chi nhánh</option>
                    {locations.map((loc) => (
                      <option key={loc.location_id} value={loc.location_id}>
                        {loc.location_name}
                      </option>
                    ))}
                  </select>
                ) : null}

                <select
                  value={sortOption}
                  onChange={(event) => {
                    setSortOption(event.target.value as ProductSortOption);
                    setPage(1);
                  }}
                  aria-label="Sắp xếp sản phẩm"
                  className="h-9 w-full rounded-lg border border-border-strong bg-surface px-3 text-sm text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary sm:w-auto sm:min-w-[180px]"
                >
                  <option value="name_asc">Tên A → Z</option>
                  <option value="name_desc">Tên Z → A</option>
                  {showCost ? (
                    <>
                      <option value="margin_desc">Biên lãi cao nhất</option>
                      <option value="margin_asc">Biên lãi thấp nhất</option>
                      <option value="unit_profit_desc">Lãi gộp/SP cao nhất</option>
                      <option value="period_profit_desc">Lợi nhuận gộp kỳ cao nhất</option>
                    </>
                  ) : null}
                  <option value="stock_asc">Tồn kho tăng dần</option>
                  <option value="stock_desc">Tồn kho giảm dần</option>
                  <option value="selling_price_desc">Giá bán giảm dần</option>
                  <option value="updated_at_desc">Cập nhật gần nhất</option>
                </select>
                <label className="inline-flex h-9 shrink-0 cursor-pointer items-center gap-2 rounded-lg border border-border-strong bg-surface px-3 text-xs font-medium whitespace-nowrap text-on-surface transition-colors hover:bg-neutral">
                  <input
                    type="checkbox"
                    checked={attentionOnly}
                    onChange={(event) => {
                      setAttentionOnly(event.target.checked);
                      setPage(1);
                    }}
                    className="h-4 w-4 rounded border-border-strong text-primary focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                  />
                  <span>Cần xem xét</span>
                </label>
              </>
            ) : (
              <select
                value={stockLevel}
                onChange={(event) => {
                  setStockLevel(event.target.value as StockLevelFilter);
                  setPage(1);
                }}
                aria-label="Lọc theo mức tồn kho"
                className="h-9 w-full rounded-lg border border-border-strong bg-surface px-3 text-sm text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary sm:w-auto sm:min-w-[165px]"
              >
                <option value="ALL">Tất cả mức tồn</option>
                <option value="IN_STOCK">Còn hàng (&gt; 0)</option>
                <option value="LOW_STOCK">Sắp hết hàng</option>
                <option value="OUT_OF_STOCK">Hết hàng (= 0)</option>
              </select>
            )}
          </div>
        ) : null}

        <div className="p-4">
          {activeTab === "categories" ? (
            <CategoryTreePanel
              canWrite={canWrite}
              onSelectCategoryForFilter={(catName) => {
                setSelectedCategory(catName);
                setActiveTab("catalog");
                setPage(1);
              }}
              onCatalogMutated={triggerReload}
            />
          ) : activeTab === "pricing" ? (
            <PriceListsPanel
              canWrite={canWrite}
              products={catalogData?.items ?? []}
            />
          ) : loading ? (
            <div className="space-y-3" aria-label="Đang tải danh sách sản phẩm">
              <Skeleton className="h-12 w-full rounded-lg" />
              <Skeleton className="h-12 w-full rounded-lg" />
              <Skeleton className="h-12 w-full rounded-lg" />
            </div>
          ) : errorMessage ? (
            <div
              role="alert"
              className="flex flex-col items-center justify-center rounded-xl border border-[#fecaca] bg-[#fef2f2] px-6 py-10 text-center"
            >
              <AlertTriangle className="h-8 w-8 text-[#b91c1c]" />
              <p className="mt-3 text-sm font-medium text-[#991b1b]">{errorMessage}</p>
              <Button
                type="button"
                variant="outline"
                size="sm"
                className="mt-4"
                onClick={triggerReload}
              >
                <RefreshCw className="mr-2 h-3.5 w-3.5" />
                Thử lại
              </Button>
            </div>
          ) : activeTab === "catalog" && catalogData ? (
            catalogData.items.length === 0 ? (
              <div className="flex flex-col items-center justify-center rounded-xl border border-dashed border-[#cbd5e1] px-6 py-12 text-center">
                <Package className="h-10 w-10 text-text-muted" />
                <p className="mt-3 text-base font-semibold text-[#0f172a]">
                  Chưa có sản phẩm
                </p>
                <p className="mt-1 max-w-md text-sm text-text-muted">
                  {debouncedQuery ||
                  selectedCategory ||
                  selectedStatus !== "ALL" ||
                  selectedMarginBand !== "ALL" ||
                  selectedLocationId ||
                  attentionOnly
                    ? "Không tìm thấy sản phẩm phù hợp với bộ lọc hiện tại."
                    : "Bắt đầu bằng cách thêm từng sản phẩm hoặc nhập danh mục từ tệp bảng tính."}
                </p>
                {canWrite &&
                !debouncedQuery &&
                !selectedCategory &&
                selectedStatus === "ALL" &&
                selectedMarginBand === "ALL" &&
                !selectedLocationId &&
                !attentionOnly ? (
                  <div className="mt-4 flex flex-wrap justify-center gap-2">
                    <Button type="button" variant="outline" onClick={() => setImportOpen(true)}>
                      <Upload className="mr-2 h-4 w-4" />
                      Nhập danh mục từ tệp CSV
                    </Button>
                    <Button type="button" onClick={() => openCreateModal(null)}>
                      <Plus className="mr-2 h-4 w-4" />
                      Thêm sản phẩm mới
                    </Button>
                  </div>
                ) : null}
              </div>
            ) : (
              <>
                <div className="hidden overflow-x-auto md:block">
                  <table className="min-w-full divide-y divide-[#e2e8f0] text-left text-sm">
                    <thead className="bg-[#f8fafc] text-xs font-medium text-[#475569]">
                      <tr>
                        <th className="px-3 py-3">Sản phẩm &amp; Danh mục</th>
                        {showCost ? (
                          <>
                            <th className="border-l border-[#e2e8f0] bg-[#f1f5f9]/70 px-3 py-3 text-right whitespace-nowrap">
                              Giá gốc
                            </th>
                            <th className="bg-[#f1f5f9]/70 px-3 py-3 text-right whitespace-nowrap">
                              Giá bán
                            </th>
                            <th className="bg-[#f0fdfa]/80 px-3 py-3 text-right whitespace-nowrap text-[#0f766e]">
                              Lãi gộp/SP
                            </th>
                            <th className="border-r border-[#e2e8f0] bg-[#f0fdfa]/80 px-3 py-3 text-right whitespace-nowrap text-[#0f766e]">
                              Biên lãi %
                            </th>
                          </>
                        ) : (
                          <th className="px-3 py-3 text-right whitespace-nowrap">Giá bán</th>
                        )}
                        <th className="px-3 py-3 text-right whitespace-nowrap">Tồn kho</th>
                        <th className="px-3 py-3 text-right whitespace-nowrap">
                          {showCost ? "Doanh thu & Lãi gộp kỳ" : "Doanh thu kỳ"}
                        </th>
                        <th className="px-3 py-3 whitespace-nowrap">Trạng thái</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-[#e2e8f0]">
                      {catalogData.items.map((item) => {
                        const statusMeta = getProductStatusMeta(item.status);
                        const itemShowsCost = showCost && item.cost_visibility !== "RESTRICTED";
                        const bandMeta = getMarginBandMeta(item.margin_band);
                        const unitProfitNum = item.unit_profit ? Number(item.unit_profit) : NaN;
                        const periodProfitNum = item.period_gross_profit
                          ? Number(item.period_gross_profit)
                          : NaN;
                        return (
                          <tr
                            key={item.product_id}
                            tabIndex={0}
                            onClick={() => setSelectedProductId(item.product_id)}
                            onKeyDown={(event) => {
                              if (event.key === "Enter" || event.key === " ") {
                                event.preventDefault();
                                setSelectedProductId(item.product_id);
                              }
                            }}
                            className="cursor-pointer transition-colors hover:bg-[#f8fafc] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-inset focus-visible:ring-primary"
                          >
                            <td className="px-3 py-3">
                              <p className="font-medium text-[#0f172a]">{item.product_name}</p>
                              <p className="mt-0.5 text-xs text-text-muted">
                                <span className="font-mono">{item.external_product_id}</span> ·{" "}
                                {item.category_path || item.category}
                                {item.variants_count && item.variants_count > 0
                                  ? ` · ${formatNumberVi(item.variants_count)} biến thể`
                                  : ""}
                              </p>
                            </td>

                            {itemShowsCost ? (
                              <>
                                <td className="border-l border-[#e2e8f0]/80 bg-[#f8fafc]/60 px-3 py-3 text-right text-text-secondary tabular-nums whitespace-nowrap">
                                  {formatCatalogPriceVi(item.cost_price)}
                                </td>
                                <td className="bg-[#f8fafc]/60 px-3 py-3 text-right font-semibold text-on-surface tabular-nums whitespace-nowrap">
                                  {formatCatalogPriceVi(item.selling_price)}
                                </td>
                                <td
                                  className={cn(
                                    "bg-[#f0fdfa]/35 px-3 py-3 text-right font-semibold tabular-nums whitespace-nowrap",
                                    Number.isFinite(unitProfitNum) && unitProfitNum < 0
                                      ? "text-danger-text"
                                      : Number.isFinite(unitProfitNum) && unitProfitNum > 0
                                        ? "text-secondary"
                                        : "text-text-secondary",
                                  )}
                                >
                                  {formatSignedVndVi(item.unit_profit)}
                                </td>
                                <td className="border-r border-[#e2e8f0]/80 bg-[#f0fdfa]/35 px-3 py-3 text-right whitespace-nowrap">
                                  <Badge variant={bandMeta.variant} className="tabular-nums whitespace-nowrap">
                                    {item.gross_margin_pct !== null &&
                                    item.gross_margin_pct !== undefined
                                      ? `${formatMarginPctVi(item.gross_margin_pct)} · ${bandMeta.shortLabel}`
                                      : bandMeta.shortLabel}
                                  </Badge>
                                </td>
                              </>
                            ) : (
                              <td className="px-3 py-3 text-right font-semibold text-on-surface tabular-nums whitespace-nowrap">
                                {formatCatalogPriceVi(item.selling_price)}
                              </td>
                            )}

                            <td className="px-3 py-3 text-right font-semibold text-on-surface tabular-nums whitespace-nowrap">
                              {formatNumberVi(item.on_hand_quantity)}
                            </td>

                            <td className="px-3 py-3 text-right tabular-nums whitespace-nowrap">
                              {itemShowsCost ? (
                                <>
                                  <p
                                    className={cn(
                                      "font-semibold",
                                      Number.isFinite(periodProfitNum) && periodProfitNum < 0
                                        ? "text-danger-text"
                                        : Number.isFinite(periodProfitNum) && periodProfitNum > 0
                                          ? "text-secondary"
                                          : "text-text-secondary",
                                    )}
                                  >
                                    {item.period_gross_profit
                                      ? formatSignedVndVi(item.period_gross_profit)
                                      : "—"}
                                  </p>
                                  <p className="text-[11px] text-text-muted">
                                    DT: {formatCatalogPriceVi(item.period_revenue ?? "0")} ·{" "}
                                    {formatNumberVi(item.period_units_sold ?? 0)} đv
                                  </p>
                                </>
                              ) : (
                                <>
                                  <p className="font-medium text-on-surface">
                                    {formatCatalogPriceVi(item.period_revenue ?? "0")}
                                  </p>
                                  <p className="text-[11px] text-text-muted">
                                    {formatNumberVi(item.period_units_sold ?? 0)} đv bán
                                  </p>
                                </>
                              )}
                            </td>

                            <td className="px-3 py-3">
                              <div className="flex flex-wrap items-center gap-1">
                                <Badge variant={statusMeta.variant} className="whitespace-nowrap">
                                  {statusMeta.label}
                                </Badge>
                                {item.attention_reasons
                                  .filter(
                                    (r) =>
                                      r !== "SELLING_BELOW_COST" && r !== "LOW_MARGIN_ALERT",
                                  )
                                  .map((reason) => {
                                    const meta = getAttentionReasonMeta(reason);
                                    return (
                                      <Badge
                                        key={reason}
                                        variant={meta.variant}
                                        className="whitespace-nowrap"
                                      >
                                        {meta.label}
                                      </Badge>
                                    );
                                  })}
                              </div>
                            </td>
                          </tr>
                        );
                      })}
                    </tbody>
                  </table>
                </div>

                <div className="space-y-3 md:hidden">
                  {catalogData.items.map((item) => {
                    const statusMeta = getProductStatusMeta(item.status);
                    const itemShowsCost = showCost && item.cost_visibility !== "RESTRICTED";
                    const bandMeta = getMarginBandMeta(item.margin_band);
                    const unitProfitNum = item.unit_profit ? Number(item.unit_profit) : NaN;
                    const periodProfitNum = item.period_gross_profit
                      ? Number(item.period_gross_profit)
                      : NaN;
                    return (
                      <button
                        key={item.product_id}
                        type="button"
                        onClick={() => setSelectedProductId(item.product_id)}
                        className="w-full cursor-pointer rounded-xl border border-[#e2e8f0] bg-white p-3.5 text-left transition-colors hover:bg-[#f8fafc] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                      >
                        <div className="flex items-start justify-between gap-2">
                          <div className="min-w-0">
                            <p className="font-semibold text-[#0f172a]">{item.product_name}</p>
                            <p className="mt-0.5 truncate text-xs text-text-muted">
                              <span className="font-mono">{item.external_product_id}</span> · {item.category}
                            </p>
                          </div>
                          <Badge variant={statusMeta.variant} className="shrink-0 whitespace-nowrap">
                            {statusMeta.label}
                          </Badge>
                        </div>

                        {itemShowsCost ? (
                          <div className="mt-3 rounded-lg border border-border bg-neutral/60 p-2.5">
                            <div className="grid grid-cols-2 gap-2 text-xs">
                              <div>
                                <p className="text-[11px] text-text-muted">Giá gốc</p>
                                <p className="mt-0.5 font-medium text-[#475569] tabular-nums">
                                  {formatCatalogPriceVi(item.cost_price)}
                                </p>
                              </div>
                              <div className="text-right">
                                <p className="text-[11px] text-text-muted">Giá bán</p>
                                <p className="mt-0.5 font-semibold text-[#0f172a] tabular-nums">
                                  {formatCatalogPriceVi(item.selling_price)}
                                </p>
                              </div>
                            </div>
                            <div className="mt-2 grid grid-cols-2 items-center gap-2 border-t border-border/80 pt-2 text-xs">
                              <div>
                                <p className="text-[11px] text-text-muted">Lãi gộp/SP</p>
                                <p
                                  className={cn(
                                    "mt-0.5 font-bold tabular-nums",
                                    Number.isFinite(unitProfitNum) && unitProfitNum < 0
                                      ? "text-danger-text"
                                      : "text-secondary",
                                  )}
                                >
                                  {formatSignedVndVi(item.unit_profit)}
                                </p>
                              </div>
                              <div className="text-right">
                                <Badge variant={bandMeta.variant} className="tabular-nums whitespace-nowrap">
                                  {item.gross_margin_pct !== null &&
                                  item.gross_margin_pct !== undefined
                                    ? `${formatMarginPctVi(item.gross_margin_pct)} · ${bandMeta.shortLabel}`
                                    : bandMeta.shortLabel}
                                </Badge>
                              </div>
                            </div>
                          </div>
                        ) : (
                          <div className="mt-3 grid grid-cols-2 gap-2 text-xs">
                            <div>
                              <p className="text-text-muted">Giá bán</p>
                              <p className="mt-0.5 font-semibold text-[#0f172a] tabular-nums">
                                {formatCatalogPriceVi(item.selling_price)}
                              </p>
                            </div>
                            <div className="text-right">
                              <p className="text-text-muted">Doanh thu kỳ</p>
                              <p className="mt-0.5 font-medium text-[#0f172a] tabular-nums">
                                {formatCatalogPriceVi(item.period_revenue ?? "0")}
                              </p>
                            </div>
                          </div>
                        )}

                        <div className="mt-2.5 flex flex-wrap items-center justify-between gap-2 text-xs text-text-secondary tabular-nums">
                          <span>
                            Tồn kho:{" "}
                            <strong className="font-semibold text-on-surface">
                              {formatNumberVi(item.on_hand_quantity)}
                            </strong>
                          </span>
                          {itemShowsCost ? (
                            <span>
                              Lãi gộp kỳ:{" "}
                              <strong
                                className={cn(
                                  "font-semibold",
                                  Number.isFinite(periodProfitNum) && periodProfitNum < 0
                                    ? "text-danger-text"
                                    : "text-secondary",
                                )}
                              >
                                {item.period_gross_profit
                                  ? formatSignedVndVi(item.period_gross_profit)
                                  : "—"}
                              </strong>
                            </span>
                          ) : null}
                        </div>

                        {item.attention_reasons.length > 0 ? (
                          <div className="mt-2.5 flex flex-wrap gap-1">
                            {item.attention_reasons.map((reason) => {
                              const meta = getAttentionReasonMeta(reason);
                              return (
                                <Badge key={reason} variant={meta.variant}>
                                  {meta.label}
                                </Badge>
                              );
                            })}
                          </div>
                        ) : null}
                      </button>
                    );
                  })}
                </div>
              </>
            )
          ) : activeTab === "inventory" && inventoryData ? (
            <div className="space-y-4">
              <div className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-[#bfdbfe] bg-[#eff6ff] px-4 py-3 text-xs text-[#1e3a8a]">
                <div className="flex items-center gap-2">
                  <Warehouse className="h-4 w-4 shrink-0" aria-hidden="true" />
                  <span>
                    Tổng tồn kho bên dưới được đồng bộ trực tiếp từ{" "}
                    <strong>Sổ kho theo từng địa điểm</strong> (tách riêng hàng
                    đang luân chuyển nội bộ).
                  </span>
                </div>
                <Link
                  href="/inventory"
                  data-testid="products-open-inventory-link"
                  className="inline-flex items-center gap-1 rounded-md border border-[#93c5fd] bg-white px-2.5 py-1.5 font-semibold text-[#1e40af] hover:bg-[#dbeafe]"
                >
                  <span>Mở sổ kho &amp; điều chuyển →</span>
                </Link>
              </div>
              {inventoryData.items.length === 0 ? (
              <div className="flex flex-col items-center justify-center rounded-xl border border-dashed border-[#cbd5e1] px-6 py-12 text-center">
                <Boxes className="h-10 w-10 text-text-muted" />
                <p className="mt-3 text-base font-semibold text-[#0f172a]">
                  Chưa có dữ liệu tồn kho
                </p>
                <p className="mt-1 max-w-md text-sm text-text-muted">
                  Hãy thêm sản phẩm vào danh mục hoặc thay đổi bộ lọc mức tồn để theo dõi.
                </p>
              </div>
            ) : (
              <>
                <div className="hidden overflow-x-auto md:block">
                  <table className="min-w-full divide-y divide-[#e2e8f0] text-left text-sm">
                    <thead className="bg-[#f8fafc] text-xs font-medium text-[#475569]">
                      <tr>
                        <th className="px-3 py-3">Sản phẩm</th>
                        <th className="px-3 py-3">Danh mục</th>
                        <th className="px-3 py-3 text-right">Tồn kho hiện tại</th>
                        <th className="px-3 py-3 text-right">Mức cảnh báo</th>
                        <th className="px-3 py-3 text-right">Đã bán (đơn)</th>
                        <th className="px-3 py-3">Cảnh báo</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-[#e2e8f0]">
                      {inventoryData.items.map((item) => (
                        <tr
                          key={item.product_id}
                          tabIndex={0}
                          onClick={() => setSelectedProductId(item.product_id)}
                          onKeyDown={(event) => {
                            if (event.key === "Enter" || event.key === " ") {
                              event.preventDefault();
                              setSelectedProductId(item.product_id);
                            }
                          }}
                          className="cursor-pointer transition-colors hover:bg-[#f8fafc] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-inset focus-visible:ring-primary"
                        >
                          <td className="px-3 py-3">
                            <p className="font-medium text-[#0f172a]">{item.product_name}</p>
                            <p className="font-mono text-xs text-text-muted">
                              {item.external_product_id}
                            </p>
                          </td>
                          <td className="px-3 py-3 text-[#334155]">{item.category}</td>
                          <td className="px-3 py-3 text-right text-base font-semibold text-[#0f172a] tabular-nums">
                            {formatNumberVi(item.on_hand_quantity)}
                          </td>
                          <td className="px-3 py-3 text-right text-[#475569] tabular-nums">
                            {item.reorder_point !== null
                              ? formatNumberVi(item.reorder_point)
                              : "—"}
                          </td>
                          <td className="px-3 py-3 text-right text-[#334155] tabular-nums">
                            {formatNumberVi(item.linked_quantity_sold)} ({formatNumberVi(item.linked_orders_count)})
                          </td>
                          <td className="px-3 py-3">
                            <div className="flex flex-wrap gap-1">
                              {item.attention_reasons.length === 0 ? (
                                <span className="text-xs whitespace-nowrap text-success-text">
                                  Ổn định
                                </span>
                              ) : (
                                item.attention_reasons.map((reason) => {
                                  const meta = getAttentionReasonMeta(reason);
                                  return (
                                    <Badge
                                      key={reason}
                                      variant={meta.variant}
                                      className="whitespace-nowrap"
                                    >
                                      {meta.label}
                                    </Badge>
                                  );
                                })
                              )}
                            </div>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>

                <div className="space-y-3 md:hidden">
                  {inventoryData.items.map((item) => (
                    <button
                      key={item.product_id}
                      type="button"
                      onClick={() => setSelectedProductId(item.product_id)}
                      className="w-full cursor-pointer rounded-xl border border-[#e2e8f0] bg-white p-4 text-left transition-colors hover:bg-[#f8fafc] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                    >
                      <div className="flex items-start justify-between gap-2">
                        <div>
                          <p className="font-semibold text-[#0f172a]">{item.product_name}</p>
                          <p className="mt-0.5 text-xs text-text-muted">
                            <span className="font-mono">{item.external_product_id}</span> · {item.category}
                          </p>
                        </div>
                        <span className="text-base font-bold text-[#0f172a] tabular-nums">
                          {formatNumberVi(item.on_hand_quantity)}
                        </span>
                      </div>
                      <p className="mt-2 text-xs text-text-muted tabular-nums">
                        Đã bán: {formatNumberVi(item.linked_quantity_sold)} sản phẩm trong{" "}
                        {formatNumberVi(item.linked_orders_count)} đơn
                      </p>
                    </button>
                  ))}
                </div>
              </>
            )}
            </div>
          ) : null}

          {totalPages > 1 ? (
            <div className="mt-4 flex items-center justify-between border-t border-[#e2e8f0] pt-4 text-xs text-[#64748b]">
              <span>
                Trang {page} / {totalPages}
              </span>
              <div className="flex gap-1.5">
                <Button
                  type="button"
                  size="sm"
                  variant="outline"
                  disabled={page <= 1}
                  onClick={() => setPage((prev) => Math.max(1, prev - 1))}
                >
                  <ChevronLeft className="h-3.5 w-3.5" />
                  Trước
                </Button>
                <Button
                  type="button"
                  size="sm"
                  variant="outline"
                  disabled={page >= totalPages}
                  onClick={() => setPage((prev) => prev + 1)}
                >
                  Sau
                  <ChevronRight className="h-3.5 w-3.5" />
                </Button>
              </div>
            </div>
          ) : null}
        </div>
      </div>

      {selectedProductId ? (
        <ProductDetailDrawer
          key={`${selectedProductId}:${selectedLocationId}`}
          productId={selectedProductId}
          refreshNonce={reloadNonce}
          canWrite={canWrite}
          canViewCost={showCost}
          locationId={selectedLocationId || undefined}
          onClose={() => setSelectedProductId(null)}
          onEditRequested={(prod) => openEditModal(prod)}
          onStockOrStatusUpdated={() => {
            triggerReload();
          }}
        />
      ) : null}

      {formOpen ? (
        <ProductFormModal
          key={
            formMode === "edit" && editingProduct
              ? `edit:${editingProduct.product_id}`
              : `create:${prefillValues?.externalProductId ?? "blank"}`
          }
          mode={formMode}
          product={editingProduct}
          prefill={prefillValues}
          categories={categories}
          onClose={() => setFormOpen(false)}
          onSaved={(saved, message) => {
            setFeedbackMessage(message);
            setSelectedProductId(saved.product_id);
            triggerReload();
          }}
        />
      ) : null}

      <ProductImportWizard
        isOpen={importOpen}
        canWrite={canWrite}
        onClose={() => setImportOpen(false)}
        onCommitted={(batch) => {
          const summaryParts: string[] = [];
          if (batch.inserted_products_count > 0) {
            summaryParts.push(`thêm ${formatNumberVi(batch.inserted_products_count)} sản phẩm`);
          }
          if (batch.repaired_products_count > 0) {
            summaryParts.push(`bổ sung ${formatNumberVi(batch.repaired_products_count)} sản phẩm`);
          }
          setFeedbackMessage(
            summaryParts.length > 0
              ? `Đã ${summaryParts.join(" và ")} từ tệp ${batch.original_filename}.`
              : `Đã lưu tệp ${batch.original_filename}.`,
          );
          triggerReload();
        }}
      />

      <InventoryImportWizard
        isOpen={inventoryImportOpen}
        canWrite={canWrite}
        onClose={() => setInventoryImportOpen(false)}
        onCommitted={(batch) => {
          setFeedbackMessage(
            `Đã cập nhật tồn kho cho ${formatNumberVi(batch.updated_products_count)} sản phẩm từ tệp ${batch.original_filename}.`,
          );
          triggerReload();
        }}
      />
    </div>
  );
}
