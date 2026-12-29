"use client";

import { useState } from "react";
import dynamic from "next/dynamic";
import Link from "next/link";
import { ArrowLeft, Boxes, Loader2, MoreHorizontal, Package, Plus, Store, TriangleAlert, Warehouse, X } from "lucide-react";
import type { ProductPrefillValues } from "@/components/products/product-form-modal";
import { formatCatalogActionError } from "@/components/products/product-helpers";
import { ProductsTable } from "@/components/products/products-table";
import { FigureCard, FigureRow } from "@/components/shared/figure-card";
import { EmptyNote, LoadError } from "@/components/shared/load-state";
import { saveFile } from "@/components/shared/save-file";
import { SearchBox } from "@/components/shared/search-box";
import { Button } from "@/components/ui/button";
import { Pager } from "@/components/ui/pager";
import { Popover } from "@/components/ui/popover";
import { FILTER_CONTROL, Segmented } from "@/components/ui/segmented";
import { Skeleton } from "@/components/ui/skeleton";
import { downloadProductsCsv, downloadProductsXlsx, fetchProducts } from "@/lib/api/client";
import { formatNumberVi, shortStoreName } from "@/lib/formatters/retail";
import { useRealtimeDomains } from "@/lib/realtime/system-pulse-client";
import { useRequest } from "@/lib/use-request";
import { useUrlParams } from "@/lib/use-url-params";
import { cn } from "@/lib/utils";
import type {
  IncompleteProductFilter,
  MarginBandFilter,
  ProductSummaryItem,
  StockLevelFilter,
} from "@/types/products";

const panelFallback = () => <Skeleton className="h-72 rounded-xl" />;
const CategoryTreePanel = dynamic(
  () =>
    import("@/components/products/catalog-tree-and-pricing-panels").then(
      (module) => module.CategoryTreePanel,
    ),
  { loading: panelFallback },
);
const PriceListsPanel = dynamic(
  () =>
    import("@/components/products/catalog-tree-and-pricing-panels").then(
      (module) => module.PriceListsPanel,
    ),
  { loading: panelFallback },
);
const ProductDetailDrawer = dynamic(
  () =>
    import("@/components/products/product-detail-drawer").then(
      (module) => module.ProductDetailDrawer,
    ),
  { ssr: false },
);
const ProductFormModal = dynamic(
  () =>
    import("@/components/products/product-form-modal").then((module) => module.ProductFormModal),
  { ssr: false },
);
const ProductImportWizard = dynamic(
  () =>
    import("@/components/products/product-import-wizard").then(
      (module) => module.ProductImportWizard,
    ),
  { ssr: false },
);

export interface ProductsAccess {
  canWrite: boolean;
  canViewCost: boolean;
  canTransfer: boolean;
  canPurchase: boolean;
  canViewDecisions: boolean;
}

type StockFilter = Extract<StockLevelFilter, "ALL" | "NEEDS_STOCK" | "HIGH_STOCK">;

const PAGE_SIZE = 20;
const STOCK_FILTERS: readonly { value: StockFilter; label: string; testId: string }[] = [
  { value: "ALL", label: "Tất cả", testId: "stock-all" },
  { value: "NEEDS_STOCK", label: "Sắp hết / Hết hàng", testId: "stock-short" },
  { value: "HIGH_STOCK", label: "Tồn cao", testId: "stock-high" },
];
/** Filters that only links from other screens set; each shows as a chip that can be taken off. */
const MARGIN_LINKS: Partial<Record<MarginBandFilter, string>> = {
  LOSS: "Đang bán lỗ",
  LOW_MARGIN: "Biên lãi mỏng",
  MISSING_COST: "Chưa có giá vốn",
};
const INCOMPLETE_LINKS: Partial<Record<IncompleteProductFilter, string>> = {
  missing_cost: "Chưa có giá vốn",
  missing_image: "Chưa có ảnh",
  missing_price: "Chưa có giá bán",
};
const MENU_ITEM =
  "flex w-full cursor-pointer rounded-lg px-2.5 py-2 text-left text-sm text-on-surface hover:bg-surface-subtle focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary";

function readStockFilter(raw: string | null): StockFilter {
  if (raw === "HIGH_STOCK") return raw;
  return raw === "NEEDS_STOCK" || raw === "LOW_STOCK" || raw === "OUT_OF_STOCK"
    ? "NEEDS_STOCK"
    : "ALL";
}

/** Products and stock on one screen: what a store has left, and what the central warehouse can send. */
export function ProductsView({ access }: { access: ProductsAccess }) {
  const [params, update] = useUrlParams();
  const q = params.get("q");
  const category = params.get("category");
  const storeId = params.get("location_id");
  const stock = readStockFilter(params.get("stock_level"));
  const margin = (access.canViewCost ? params.get("margin_band") : null) as MarginBandFilter | null;
  const incomplete = params.get("incomplete") as IncompleteProductFilter | null;
  const page = Math.max(1, Number(params.get("page")) || 1);
  const productId = params.get("product_id");
  const tool = params.get("tab");

  const [saved, setSaved] = useState(0);
  const [form, setForm] = useState<{
    product: ProductSummaryItem | null;
    prefill: ProductPrefillValues | null;
  } | null>(null);
  const [importing, setImporting] = useState(false);
  const [exporting, setExporting] = useState(false);
  const [notice, setNotice] = useState<string | null>(null);
  const [failure, setFailure] = useState<string | null>(null);

  const filters = {
    q: q ?? undefined,
    category: category ?? undefined,
    locationId: storeId ?? undefined,
    marginBand: margin && MARGIN_LINKS[margin] ? margin : undefined,
    incomplete: incomplete && INCOMPLETE_LINKS[incomplete] ? incomplete : undefined,
  };
  const { data, error, loading, reload } = useRequest(
    JSON.stringify({ ...filters, stock, page }),
    (signal) =>
      fetchProducts(
        {
          ...filters,
          stockLevel: stock,
          sort: stock === "NEEDS_STOCK" ? "stock_asc" : stock === "HIGH_STOCK" ? "stock_desc" : "code_asc",
          page,
          pageSize: PAGE_SIZE,
        },
        signal,
      ),
    "Chưa tải được sản phẩm và tồn kho. Vui lòng thử lại.",
    "products",
  );

  const summary = data?.summary;
  const stores = data?.stores ?? [];
  const chosen = stores.find((store) => store.location_id === storeId) ?? (stores.length === 1 ? stores[0] : undefined);
  const showCost = access.canViewCost && summary?.cost_visibility !== "RESTRICTED";
  const count = (value: number | null | undefined) => (value == null ? "—" : formatNumberVi(value));
  const filter = (changes: Record<string, string | null>) => update({ page: null, ...changes });
  const changed = () => {
    setSaved((value) => value + 1);
    reload();
  };

  useRealtimeDomains(
    [
      "inventory",
      "products_pricing",
      "sales",
      "commerce_orders",
      "purchasing_finance",
      "promotions_vouchers",
      "cms_storefront",
      "org_ops",
    ],
    () => {
      setSaved((value) => value + 1);
      reload({ silent: true });
    },
    { debounceMs: 300 },
  );
  const linkFilter =
    (filters.marginBand && { key: "margin_band", label: MARGIN_LINKS[filters.marginBand] }) ||
    (filters.incomplete && { key: "incomplete", label: INCOMPLETE_LINKS[filters.incomplete] });

  const exportFile = async (format: "xlsx" | "csv") => {
    setExporting(true);
    setFailure(null);
    try {
      saveFile(await (format === "xlsx" ? downloadProductsXlsx : downloadProductsCsv)(filters));
    } catch (reason) {
      setFailure(formatCatalogActionError(reason, "Chưa xuất được tệp. Vui lòng thử lại."));
    } finally {
      setExporting(false);
    }
  };

  if (tool === "categories" || tool === "pricing") {
    return (
      <div className="space-y-4">
        <Button variant="outline" onClick={() => update({ tab: null })}>
          <ArrowLeft className="h-4 w-4" aria-hidden="true" />
          Về sản phẩm & tồn kho
        </Button>
        {tool === "categories" ? (
          <CategoryTreePanel
            canWrite={access.canWrite}
            onSelectCategoryForFilter={(name) => filter({ tab: null, category: name })}
            onCatalogMutated={reload}
          />
        ) : (
          <PriceListsPanel
            canWrite={access.canWrite}
            products={data?.items ?? []}
            onPricesChanged={reload}
          />
        )}
      </div>
    );
  }

  return (
    <div className="space-y-4" data-testid="products-view">
      <FigureRow label="Tổng quan tồn kho">
        <FigureCard
          testId="kpi-active-products"
          label="Mặt hàng đang kinh doanh"
          value={count(summary?.active_count)}
          tone="blue"
          icon={Package}
          loading={!data && !error}
        />
        <FigureCard
          testId="kpi-central-stock"
          label="Tồn tại Kho tổng"
          value={count(summary?.central_sellable_units)}
          note="Đơn vị có thể chuyển đi"
          tone="violet"
          icon={Warehouse}
          loading={!data && !error}
        />
        <FigureCard
          testId="kpi-store-stock"
          label={chosen ? `Tồn tại ${chosen.location_name}` : "Tồn tại các Cơ sở"}
          value={count(summary?.store_sellable_units)}
          note="Đơn vị đang bán được"
          tone="teal"
          icon={Boxes}
          loading={!data && !error}
        />
        <FigureCard
          testId="kpi-short-products"
          label={chosen ? "Sắp hết / hết hàng tại cơ sở" : "Mặt hàng sắp hết / hết tại cơ sở"}
          value={count(summary?.short_at_stores_count)}
          note={stock === "NEEDS_STOCK" ? "Đang xem danh sách này" : "Bấm để xem danh sách"}
          tone="red"
          strong
          icon={TriangleAlert}
          href={`/products?stock_level=NEEDS_STOCK${storeId ? `&location_id=${encodeURIComponent(storeId)}` : ""}`}
          loading={!data && !error}
        />
      </FigureRow>

      <div className="flex flex-wrap items-center gap-2">
        <SearchBox
          testId="products-search"
          value={q}
          onCommit={(next) => filter({ q: next })}
          placeholder="Tìm tên hoặc mã hàng"
          className="w-full sm:w-64"
        />
        {stores.length > 1 ? (
          <select
            aria-label="Cơ sở đang xem"
            data-testid="products-store"
            className={cn(FILTER_CONTROL, "min-w-0 grow basis-32 font-semibold sm:max-w-56")}
            value={storeId ?? ""}
            onChange={(event) => filter({ location_id: event.target.value || null })}
          >
            <option value="">Tất cả cơ sở</option>
            {stores.map((store) => (
              <option key={store.location_id} value={store.location_id}>
                {store.location_code} {shortStoreName(store.location_name)}
              </option>
            ))}
          </select>
        ) : chosen ? (
          <span className="tone-blue inline-flex h-10 items-center gap-2 rounded-lg border border-[var(--tone)] bg-[var(--tone-soft)] px-3 text-sm font-semibold text-[var(--tone-text)]">
            <Store className="h-4 w-4" aria-hidden="true" />
            {chosen.location_name}
          </span>
        ) : null}
        <select
          aria-label="Nhóm hàng"
          data-testid="products-category"
          className={cn(FILTER_CONTROL, "min-w-0 grow basis-32 sm:max-w-52")}
          value={category ?? ""}
          onChange={(event) => filter({ category: event.target.value || null })}
        >
          <option value="">Mọi nhóm hàng</option>
          {(data?.categories ?? (category ? [category] : [])).map((name) => (
            <option key={name} value={name}>
              {name}
            </option>
          ))}
        </select>
        <Segmented
          label="Tình trạng tồn"
          options={STOCK_FILTERS}
          value={stock}
          onChange={(next) => filter({ stock_level: next === "ALL" ? null : next })}
          className="max-sm:w-full"
        />
        {linkFilter ? (
          <button
            type="button"
            onClick={() => filter({ [linkFilter.key]: null })}
            className="tone-amber inline-flex h-10 cursor-pointer items-center gap-1.5 rounded-lg border border-[var(--tone)] bg-[var(--tone-soft)] px-3 text-sm font-semibold text-[var(--tone-text)] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
          >
            {linkFilter.label}
            <X className="h-4 w-4" aria-label="Bỏ lọc" />
          </button>
        ) : null}
        <div className="ml-auto flex items-center gap-2 max-sm:-order-1">
          <Popover
            label="Thao tác khác"
            testId="products-more"
            trigger={
              exporting ? (
                <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
              ) : (
                <MoreHorizontal className="h-4 w-4" aria-hidden="true" />
              )
            }
            triggerClassName="h-10 w-10 border border-border-strong bg-surface text-on-surface hover:border-primary"
            panelClassName="w-56 p-1.5"
          >
            {(close) => {
              const run = (action: () => void) => () => {
                close();
                action();
              };
              return (
                <>
                  <button type="button" className={MENU_ITEM} onClick={run(() => void exportFile("xlsx"))}>
                    Xuất Excel
                  </button>
                  {access.canWrite ? (
                    <>
                      <button type="button" className={MENU_ITEM} onClick={run(() => void exportFile("csv"))}>
                        Xuất tệp để nhập lại
                      </button>
                      <button type="button" className={MENU_ITEM} onClick={run(() => setImporting(true))}>
                        Nhập tệp danh mục
                      </button>
                    </>
                  ) : null}
                  <div className="my-1 border-t border-border" />
                  <button type="button" className={MENU_ITEM} onClick={run(() => update({ tab: "categories" }))}>
                    Cây nhóm hàng
                  </button>
                  <button type="button" className={MENU_ITEM} onClick={run(() => update({ tab: "pricing" }))}>
                    Bảng giá
                  </button>
                  <Link href="/inventory" className={MENU_ITEM}>
                    Sổ kho & Điều chuyển
                  </Link>
                </>
              );
            }}
          </Popover>
          {access.canWrite ? (
            <Button
              className="h-10"
              data-testid="products-add"
              onClick={() => setForm({ product: null, prefill: null })}
            >
              <Plus className="h-4 w-4" aria-hidden="true" />
              Thêm
            </Button>
          ) : null}
        </div>
      </div>

      {notice ? (
        <p role="status" className="rounded-xl border border-success-border bg-success-bg px-4 py-2.5 text-sm text-success-text">
          {notice}
        </p>
      ) : null}
      {failure ? <LoadError message={failure} /> : null}
      {error ? <LoadError message={error} onRetry={reload} /> : null}

      {!data ? (
        error ? null : (
          <Skeleton className="h-[32rem] w-full rounded-xl" />
        )
      ) : data.items.length === 0 ? (
        <EmptyNote title="Không có mặt hàng phù hợp">
          <Button
            variant="outline"
            size="sm"
            className="mt-2"
            onClick={() =>
              filter({ q: null, category: null, stock_level: null, margin_band: null, incomplete: null })
            }
          >
            Xóa bộ lọc
          </Button>
        </EmptyNote>
      ) : (
        <section
          aria-label="Danh sách sản phẩm và tồn kho"
          aria-busy={loading}
          className={cn(
            "rounded-xl border border-border bg-surface px-3 py-1 transition-opacity lg:px-1",
            loading && "opacity-60",
          )}
        >
          <ProductsTable
            items={data.items}
            stores={stores}
            storeId={storeId}
            showCost={showCost}
            canPurchase={access.canPurchase}
            onOpen={(id) => update({ product_id: id })}
          />
          <Pager
            page={data.page}
            pages={data.total_pages}
            onPage={(next) => update({ page: String(next) })}
          />
        </section>
      )}

      {access.canWrite && data && data.unmatched_sales_count > 0 ? (
        <details className="rounded-xl border border-warning-border bg-warning-bg px-4 py-2.5 text-sm text-warning-text">
          <summary className="cursor-pointer font-medium">
            {formatNumberVi(data.unmatched_sales_count)} mã đã bán nhưng chưa có trong danh mục
          </summary>
          <ul className="mt-2 flex flex-wrap gap-2">
            {data.unmatched_sales_products.slice(0, 6).map((row) => (
              <li key={row.external_product_id}>
                <Button
                  size="sm"
                  variant="outline"
                  onClick={() =>
                    setForm({
                      product: null,
                      prefill: {
                        externalProductId: row.external_product_id,
                        productName: row.latest_product_name,
                        category: row.latest_category,
                        sellingPrice: row.latest_unit_price,
                      },
                    })
                  }
                >
                  <Plus className="h-3.5 w-3.5" aria-hidden="true" />
                  {row.latest_product_name}
                </Button>
              </li>
            ))}
          </ul>
        </details>
      ) : null}

      {productId ? (
        <ProductDetailDrawer
          key={productId}
          productId={productId}
          storeId={chosen?.location_id ?? null}
          showCost={showCost}
          canWrite={access.canWrite}
          canTransfer={access.canTransfer}
          canPurchase={access.canPurchase}
          canViewDecisions={access.canViewDecisions}
          refresh={saved}
          onClose={() => update({ product_id: null })}
          onEdit={(product) => setForm({ product, prefill: null })}
        />
      ) : null}
      {form ? (
        <ProductFormModal
          key={form.product?.product_id ?? form.prefill?.externalProductId ?? "new"}
          mode={form.product ? "edit" : "create"}
          product={form.product}
          prefill={form.prefill}
          categories={data?.categories ?? []}
          canViewCost={showCost}
          onClose={() => setForm(null)}
          onSaved={(product, message) => {
            setNotice(message);
            update({ product_id: product.product_id });
            changed();
          }}
        />
      ) : null}
      {importing ? (
        <ProductImportWizard
          isOpen
          canWrite={access.canWrite}
          onClose={() => setImporting(false)}
          onCommitted={(batch) => {
            setNotice(
              `Đã nhập tệp ${batch.original_filename}: thêm ${formatNumberVi(batch.inserted_products_count)}, bổ sung ${formatNumberVi(batch.repaired_products_count)} sản phẩm.`,
            );
            changed();
          }}
        />
      ) : null}
    </div>
  );
}
