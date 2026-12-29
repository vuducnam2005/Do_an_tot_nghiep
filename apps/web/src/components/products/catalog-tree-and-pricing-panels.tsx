"use client";

import { useCallback, useEffect, useState, type FormEvent } from "react";
import { FolderTree, Plus, RefreshCw, Tag } from "lucide-react";
import {
  formatCatalogActionError,
  formatCatalogPriceVi,
  getPriceListScopeLabel,
  getPricePeriodState,
} from "@/components/products/product-helpers";
import { PriceRowChangeForm, type PriceRowAction } from "@/components/products/price-row-change-form";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import {
  createCategoryItem,
  createPriceList,
  fetchCategoryTree,
  fetchOrgLocations,
  fetchPriceLists,
  updateCategoryItem,
  upsertPriceListItem,
} from "@/lib/api/client";
import { formatDateVi, formatNumberVi } from "@/lib/formatters/retail";
import { useRealtimeDomains } from "@/lib/realtime/system-pulse-client";
import type { OrgLocationItem } from "@/types/organization";
import type {
  CategoryTreeItem,
  PriceListScopeType,
  PriceListSummary,
  ProductSummaryItem,
} from "@/types/products";

interface CategoryTreePanelProps {
  canWrite: boolean;
  onSelectCategoryForFilter: (categoryName: string) => void;
  onCatalogMutated: () => void;
}

export function CategoryTreePanel({
  canWrite,
  onSelectCategoryForFilter,
  onCatalogMutated,
}: CategoryTreePanelProps) {
  const [items, setItems] = useState<CategoryTreeItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [errorMessage, setErrorMessage] = useState("");
  const [newName, setNewName] = useState("");
  const [newParentId, setNewParentId] = useState("");
  const [newDescription, setNewDescription] = useState("");
  const [saving, setSaving] = useState(false);
  const [formFeedback, setFormFeedback] = useState("");
  const [formError, setFormError] = useState("");

  const [reparentTargetId, setReparentTargetId] = useState("");
  const [reparentParentId, setReparentParentId] = useState("");

  const loadTree = useCallback(async (signal?: AbortSignal) => {
    setLoading(true);
    setErrorMessage("");
    try {
      const res = await fetchCategoryTree(signal);
      if (!signal?.aborted) {
        setItems(res.items);
      }
    } catch (error) {
      if (!signal?.aborted) {
        setErrorMessage(
          formatCatalogActionError(error, "Không thể tải cây danh mục sản phẩm."),
        );
      }
    } finally {
      if (!signal?.aborted) {
        setLoading(false);
      }
    }
  }, []);

  useEffect(() => {
    const controller = new AbortController();
    const timer = window.setTimeout(() => {
      void loadTree(controller.signal);
    }, 0);
    return () => {
      window.clearTimeout(timer);
      controller.abort();
    };
  }, [loadTree]);

  useRealtimeDomains(
    ["products_pricing", "inventory", "cms_storefront"],
    () => {
      void loadTree();
    },
    { debounceMs: 300 },
  );

  const handleCreateCategory = async (event: FormEvent) => {
    event.preventDefault();
    if (!canWrite || saving) {
      return;
    }
    const trimmed = newName.trim();
    if (!trimmed) {
      setFormError("Vui lòng nhập tên danh mục.");
      return;
    }
    setSaving(true);
    setFormError("");
    setFormFeedback("");
    try {
      const created = await createCategoryItem({
        name: trimmed,
        parent_category_id: newParentId || null,
        description: newDescription.trim() || null,
      });
      setNewName("");
      setNewParentId("");
      setNewDescription("");
      setFormFeedback(`Đã tạo danh mục "${created.path_label}".`);
      await loadTree();
      onCatalogMutated();
    } catch (error) {
      setFormError(
        formatCatalogActionError(error, "Không thể tạo danh mục mới."),
      );
    } finally {
      setSaving(false);
    }
  };

  const handleReparent = async (event: FormEvent) => {
    event.preventDefault();
    if (!canWrite || saving || !reparentTargetId) {
      return;
    }
    setSaving(true);
    setFormError("");
    setFormFeedback("");
    try {
      const updated = await updateCategoryItem(reparentTargetId, {
        parent_category_id: reparentParentId || null,
      });
      setFormFeedback(`Đã cập nhật nhóm cha cho "${updated.name}".`);
      setReparentTargetId("");
      setReparentParentId("");
      await loadTree();
      onCatalogMutated();
    } catch (error) {
      setFormError(
        formatCatalogActionError(
          error,
          "Không thể cập nhật quan hệ danh mục cha-con.",
        ),
      );
    } finally {
      setSaving(false);
    }
  };

  if (loading && items.length === 0) {
    return (
      <div className="space-y-2">
        <Skeleton className="h-12 w-full" />
        <Skeleton className="h-12 w-full" />
        <Skeleton className="h-12 w-full" />
      </div>
    );
  }

  if (errorMessage) {
    return (
      <div className="rounded-xl border border-[#fecaca] bg-[#fef2f2] p-5 text-sm text-[#b91c1c]">
        <p>{errorMessage}</p>
        <Button
          type="button"
          size="sm"
          variant="outline"
          className="mt-3"
          onClick={() => void loadTree()}
        >
          <RefreshCw className="mr-1.5 h-3.5 w-3.5" />
          Thử lại
        </Button>
      </div>
    );
  }

  return (
    <div className="space-y-5">
      {canWrite ? (
        <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
          <form
            onSubmit={handleCreateCategory}
            className="space-y-3 rounded-xl border border-[#e2e8f0] bg-[#f8fafc] p-4"
          >
            <h3 className="text-sm font-semibold text-[#0f172a]">
              Tạo danh mục sản phẩm mới
            </h3>
            <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
              <input
                type="text"
                aria-label="Tên danh mục sản phẩm mới"
                value={newName}
                onChange={(e) => setNewName(e.target.value)}
                placeholder="Tên danh mục (VD: Trà giải khát)"
                className="h-10 rounded-lg border border-[#e2e8f0] bg-white px-3 text-sm text-[#0f172a]"
              />
              <select
                value={newParentId}
                onChange={(e) => setNewParentId(e.target.value)}
                aria-label="Chọn danh mục cha"
                className="h-10 rounded-lg border border-[#e2e8f0] bg-white px-3 text-sm text-[#0f172a]"
              >
                <option value="">Nhóm gốc (không có cha)</option>
                {items.map((cat) => (
                  <option key={cat.category_id} value={cat.category_id}>
                    {cat.path_label}
                  </option>
                ))}
              </select>
            </div>
            <div className="flex flex-wrap items-center gap-2">
              <input
                type="text"
                aria-label="Mô tả ngắn danh mục"
                value={newDescription}
                onChange={(e) => setNewDescription(e.target.value)}
                placeholder="Mô tả ngắn (tuỳ chọn)"
                className="h-10 min-w-0 w-full flex-1 rounded-lg border border-[#e2e8f0] bg-white px-3 text-sm text-[#0f172a] sm:w-auto"
              />
              <Button type="submit" size="sm" disabled={saving}>
                <Plus className="mr-1.5 h-3.5 w-3.5" />
                Tạo danh mục
              </Button>
            </div>
          </form>

          <form
            onSubmit={handleReparent}
            className="space-y-3 rounded-xl border border-[#e2e8f0] bg-[#f8fafc] p-4"
          >
            <h3 className="text-sm font-semibold text-[#0f172a]">
              Gắn hoặc thay đổi danh mục cha
            </h3>
            <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
              <select
                value={reparentTargetId}
                onChange={(e) => setReparentTargetId(e.target.value)}
                aria-label="Danh mục cần sắp xếp"
                className="h-10 rounded-lg border border-[#e2e8f0] bg-white px-3 text-sm text-[#0f172a]"
              >
                <option value="">Chọn danh mục cần chỉnh</option>
                {items.map((cat) => (
                  <option key={cat.category_id} value={cat.category_id}>
                    {cat.path_label}
                  </option>
                ))}
              </select>
              <select
                value={reparentParentId}
                onChange={(e) => setReparentParentId(e.target.value)}
                aria-label="Danh mục cha mới"
                className="h-10 rounded-lg border border-[#e2e8f0] bg-white px-3 text-sm text-[#0f172a]"
              >
                <option value="">Đưa về cấp gốc</option>
                {items.map((cat) => (
                  <option key={cat.category_id} value={cat.category_id}>
                    {cat.path_label}
                  </option>
                ))}
              </select>
            </div>
            <div className="flex justify-end">
              <Button type="submit" size="sm" variant="outline" disabled={saving || !reparentTargetId}>
                Cập nhật cấp danh mục
              </Button>
            </div>
          </form>
        </div>
      ) : null}

      {formError ? (
        <div role="alert" className="rounded-xl border border-[#fecaca] bg-[#fef2f2] px-4 py-2.5 text-sm text-[#b91c1c]">
          {formError}
        </div>
      ) : null}
      {formFeedback ? (
        <div className="rounded-xl border border-[#bbf7d0] bg-[#f0fdf4] px-4 py-2.5 text-sm text-[#166534]">
          {formFeedback}
        </div>
      ) : null}

      {items.length === 0 ? (
        <div className="rounded-xl border border-dashed border-[#cbd5e1] p-10 text-center">
          <FolderTree className="mx-auto h-8 w-8 text-text-muted" />
          <p className="mt-3 text-sm font-medium text-[#0f172a]">Chưa có danh mục nào</p>
        </div>
      ) : (
        <div className="divide-y divide-[#e2e8f0] rounded-xl border border-[#e2e8f0]">
          {items.map((cat) => (
            <div
              key={cat.category_id}
              className="flex flex-wrap items-center justify-between gap-2 px-4 py-3 text-sm hover:bg-[#f8fafc]"
            >
              <div style={{ paddingLeft: `${cat.depth * 20}px` }} className="min-w-0">
                <div className="flex flex-wrap items-center gap-2">
                  <span className="font-medium text-[#0f172a]">{cat.name}</span>
                  {cat.parent_name ? (
                    <Badge variant="neutral">Thuộc: {cat.parent_name}</Badge>
                  ) : (
                    <Badge variant="teal">Nhóm gốc</Badge>
                  )}
                </div>
                {cat.description ? (
                  <p className="mt-0.5 text-xs text-text-muted">{cat.description}</p>
                ) : null}
              </div>
              <div className="flex items-center gap-3">
                <span className="text-xs text-[#475569] tabular-nums">
                  {formatNumberVi(cat.product_count)} sản phẩm
                </span>
                <Button
                  type="button"
                  size="sm"
                  variant="ghost"
                  onClick={() => onSelectCategoryForFilter(cat.name)}
                >
                  Lọc sản phẩm
                </Button>
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}

const PERIOD_BADGES = {
  past: { label: "Đã kết thúc", variant: "neutral", changeable: false },
  current: { label: "Đang áp dụng", variant: "success", changeable: true },
  upcoming: { label: "Sắp áp dụng", variant: "default", changeable: true },
} as const;

interface PriceListsPanelProps {
  onPricesChanged: () => void;
  canWrite: boolean;
  products: readonly ProductSummaryItem[];
}

export function PriceListsPanel({ canWrite, products, onPricesChanged }: PriceListsPanelProps) {
  const [lists, setLists] = useState<PriceListSummary[]>([]);
  const [locations, setLocations] = useState<OrgLocationItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [errorMessage, setErrorMessage] = useState("");
  const [actionError, setActionError] = useState("");
  const [actionFeedback, setActionFeedback] = useState("");
  const [saving, setSaving] = useState(false);

  const [plCode, setPlCode] = useState("");
  const [plName, setPlName] = useState("");
  const [scopeType, setScopeType] = useState<PriceListScopeType>("GLOBAL");
  const [channel, setChannel] = useState("");
  const [locationId, setLocationId] = useState("");

  const [selectedListId, setSelectedListId] = useState("");
  const [itemProductId, setItemProductId] = useState("");
  const [itemUnitPrice, setItemUnitPrice] = useState("");
  const [businessDate, setBusinessDate] = useState("");
  const [pickedFrom, setPickedFrom] = useState<string | null>(null);
  const effectiveFrom = pickedFrom ?? businessDate;
  const [effectiveTo, setEffectiveTo] = useState("");
  const [itemNote, setItemNote] = useState("");
  const [change, setChange] = useState<{ itemId: string; action: PriceRowAction } | null>(null);

  const loadPriceLists = useCallback(async (signal?: AbortSignal) => {
    setLoading(true);
    setErrorMessage("");
    try {
      const [plResp, locResp] = await Promise.all([
        fetchPriceLists(signal),
        fetchOrgLocations(false, signal).catch(() => ({
          items: [] as OrgLocationItem[],
          total: 0,
        })),
      ]);
      if (!signal?.aborted) {
        setLists(plResp.items);
        setBusinessDate(plResp.business_date);
        setLocations(locResp.items.filter((loc) => !loc.is_system_unknown));
        setSelectedListId((prev) =>
          prev && plResp.items.some((l) => l.price_list_id === prev)
            ? prev
            : (plResp.items[0]?.price_list_id ?? ""),
        );
      }
    } catch (error) {
      if (!signal?.aborted) {
        setErrorMessage(
          formatCatalogActionError(error, "Không thể tải danh sách bảng giá."),
        );
      }
    } finally {
      if (!signal?.aborted) {
        setLoading(false);
      }
    }
  }, []);

  useEffect(() => {
    const controller = new AbortController();
    const timer = window.setTimeout(() => {
      void loadPriceLists(controller.signal);
    }, 0);
    return () => {
      window.clearTimeout(timer);
      controller.abort();
    };
  }, [loadPriceLists]);

  useRealtimeDomains(
    ["products_pricing", "org_ops"],
    () => {
      void loadPriceLists();
    },
    { debounceMs: 300 },
  );

  const handleCreatePriceList = async (event: FormEvent) => {
    event.preventDefault();
    if (!canWrite || saving) {
      return;
    }
    setSaving(true);
    setActionError("");
    setActionFeedback("");
    try {
      const created = await createPriceList({
        price_list_code: plCode.trim(),
        price_list_name: plName.trim(),
        scope_type: scopeType,
        channel: scopeType === "CHANNEL" ? channel.trim() : null,
        location_id: scopeType === "LOCATION" ? locationId : null,
      });
      setPlCode("");
      setPlName("");
      setChannel("");
      setLocationId("");
      setActionFeedback(`Đã tạo bảng giá "${created.price_list_name}".`);
      await loadPriceLists();
      setSelectedListId(created.price_list_id);
    } catch (error) {
      setActionError(
        formatCatalogActionError(error, "Không thể tạo bảng giá mới."),
      );
    } finally {
      setSaving(false);
    }
  };

  const handleAddPriceItem = async (event: FormEvent) => {
    event.preventDefault();
    if (!canWrite || saving || !selectedListId) {
      return;
    }
    setSaving(true);
    setActionError("");
    setActionFeedback("");
    try {
      const createdItem = await upsertPriceListItem(selectedListId, {
        product_id: itemProductId.trim(),
        unit_price: itemUnitPrice.trim(),
        effective_from: effectiveFrom,
        effective_to: effectiveTo.trim() || null,
        note: itemNote.trim() || null,
      });
      setItemUnitPrice("");
      setItemNote("");
      setActionFeedback(
        `Đã áp dụng giá ${formatCatalogPriceVi(createdItem.unit_price)} cho "${createdItem.product_name}".`,
      );
      onPricesChanged();
      await loadPriceLists();
    } catch (error) {
      setActionError(
        formatCatalogActionError(
          error,
          "Không thể lưu mức giá hiệu lực. Kiểm tra khoảng ngày có bị chồng lấn hay không.",
        ),
      );
    } finally {
      setSaving(false);
    }
  };

  if (loading && lists.length === 0) {
    return (
      <div className="space-y-2">
        <Skeleton className="h-24 w-full" />
        <Skeleton className="h-24 w-full" />
      </div>
    );
  }

  if (errorMessage) {
    return (
      <div className="rounded-xl border border-[#fecaca] bg-[#fef2f2] p-5 text-sm text-[#b91c1c]">
        <p>{errorMessage}</p>
        <Button type="button" size="sm" variant="outline" className="mt-3" onClick={() => void loadPriceLists()}>
          <RefreshCw className="mr-1.5 h-3.5 w-3.5" />
          Thử lại
        </Button>
      </div>
    );
  }

  return (
    <div className="space-y-5">
      {canWrite ? (
        <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
          <form
            onSubmit={handleCreatePriceList}
            className="space-y-3 rounded-xl border border-[#e2e8f0] bg-[#f8fafc] p-4"
          >
            <h3 className="text-sm font-semibold text-[#0f172a]">
              Tạo bảng giá mới
            </h3>
            <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
              <input
                type="text"
                aria-label="Mã bảng giá"
                value={plCode}
                onChange={(e) => setPlCode(e.target.value)}
                placeholder="Mã bảng giá (VD: BG_T12)"
                className="h-10 rounded-lg border border-[#e2e8f0] bg-white px-3 font-mono text-xs text-[#0f172a]"
              />
              <input
                type="text"
                aria-label="Tên bảng giá"
                value={plName}
                onChange={(e) => setPlName(e.target.value)}
                placeholder="Tên bảng giá"
                className="h-10 rounded-lg border border-[#e2e8f0] bg-white px-3 text-sm text-[#0f172a]"
              />
              <select
                value={scopeType}
                onChange={(e) => setScopeType(e.target.value as PriceListScopeType)}
                aria-label="Phạm vi bảng giá"
                className="h-10 rounded-lg border border-[#e2e8f0] bg-white px-3 text-sm text-[#0f172a]"
              >
                <option value="GLOBAL">Toàn hệ thống</option>
                <option value="CHANNEL">Theo kênh bán hàng</option>
                <option value="LOCATION">Theo cửa hàng / đơn vị</option>
              </select>
              {scopeType === "CHANNEL" ? (
                <input
                  type="text"
                  aria-label="Tên kênh bán hàng áp dụng"
                  value={channel}
                  onChange={(e) => setChannel(e.target.value)}
                  placeholder="Tên kênh bán hàng"
                  className="h-10 rounded-lg border border-[#e2e8f0] bg-white px-3 text-sm text-[#0f172a]"
                />
              ) : scopeType === "LOCATION" ? (
                <select
                  value={locationId}
                  onChange={(e) => setLocationId(e.target.value)}
                  aria-label="Chọn đơn vị áp dụng"
                  className="h-10 rounded-lg border border-[#e2e8f0] bg-white px-3 text-sm text-[#0f172a]"
                >
                  <option value="">Chọn đơn vị áp dụng</option>
                  {locations.map((loc) => (
                    <option key={loc.location_id} value={loc.location_id}>
                      {loc.location_name}
                    </option>
                  ))}
                </select>
              ) : null}
            </div>
            <div className="flex justify-end">
              <Button type="submit" size="sm" disabled={saving}>
                <Plus className="mr-1.5 h-3.5 w-3.5" />
                Tạo bảng giá
              </Button>
            </div>
          </form>

          <form
            onSubmit={handleAddPriceItem}
            className="space-y-3 rounded-xl border border-[#e2e8f0] bg-[#f8fafc] p-4"
          >
            <h3 className="text-sm font-semibold text-[#0f172a]">
              Thêm mức giá theo ngày hiệu lực
            </h3>
            <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
              <select
                value={selectedListId}
                onChange={(e) => setSelectedListId(e.target.value)}
                aria-label="Chọn bảng giá"
                className="h-10 rounded-lg border border-[#e2e8f0] bg-white px-3 text-sm text-[#0f172a]"
              >
                <option value="">Chọn bảng giá</option>
                {lists.map((pl) => (
                  <option key={pl.price_list_id} value={pl.price_list_id}>
                    {pl.price_list_code} · {pl.price_list_name}
                  </option>
                ))}
              </select>
              <input
                type="text"
                aria-label="Mã sản phẩm áp dụng mức giá"
                list="price-item-product-suggestions"
                value={itemProductId}
                onChange={(e) => setItemProductId(e.target.value)}
                placeholder="Mã sản phẩm (VD: SP-001)"
                className="h-10 rounded-lg border border-[#e2e8f0] bg-white px-3 font-mono text-xs text-[#0f172a]"
              />
              <datalist id="price-item-product-suggestions">
                {products.map((prod) => (
                  <option key={prod.product_id} value={prod.external_product_id}>
                    {prod.product_name}
                  </option>
                ))}
              </datalist>
              <input
                type="text"
                inputMode="decimal"
                aria-label="Đơn giá áp dụng"
                value={itemUnitPrice}
                onChange={(e) => setItemUnitPrice(e.target.value)}
                placeholder="Đơn giá áp dụng (VND)"
                className="h-10 rounded-lg border border-[#e2e8f0] bg-white px-3 text-sm text-[#0f172a] tabular-nums"
              />
              <input
                type="text"
                aria-label="Ghi chú điều chỉnh giá"
                value={itemNote}
                onChange={(e) => setItemNote(e.target.value)}
                placeholder="Ghi chú điều chỉnh giá"
                className="h-10 rounded-lg border border-[#e2e8f0] bg-white px-3 text-sm text-[#0f172a]"
              />
              <input
                type="date"
                aria-label="Hiệu lực từ ngày"
                value={effectiveFrom}
                onChange={(e) => setPickedFrom(e.target.value)}
                className="h-10 rounded-lg border border-[#e2e8f0] bg-white px-3 text-xs text-[#0f172a] tabular-nums"
              />
              <input
                type="date"
                aria-label="Hiệu lực đến ngày"
                value={effectiveTo}
                onChange={(e) => setEffectiveTo(e.target.value)}
                className="h-10 rounded-lg border border-[#e2e8f0] bg-white px-3 text-xs text-[#0f172a] tabular-nums"
              />
            </div>
            <div className="flex justify-end">
              <Button type="submit" size="sm" disabled={saving || !selectedListId}>
                Lưu mức giá
              </Button>
            </div>
          </form>
        </div>
      ) : null}

      <div id="price-list-message" className="empty:hidden">
        {actionError ? (
          <div role="alert" className="rounded-xl border border-[#fecaca] bg-[#fef2f2] px-4 py-2.5 text-sm text-[#b91c1c]">
            {actionError}
          </div>
        ) : null}
        {actionFeedback ? (
          <div role="status" className="rounded-xl border border-[#bbf7d0] bg-[#f0fdf4] px-4 py-2.5 text-sm text-[#166534]">
            {actionFeedback}
          </div>
        ) : null}
      </div>

      {lists.length === 0 ? (
        <div className="rounded-xl border border-dashed border-[#cbd5e1] p-10 text-center">
          <Tag className="mx-auto h-8 w-8 text-text-muted" />
          <p className="mt-3 text-sm font-medium text-[#0f172a]">
            Chưa có bảng giá nào được thiết lập
          </p>
          <p className="mt-1 text-xs text-text-muted">
            Bảng giá giúp thiết lập giá bán theo thời gian, kênh bán hàng hoặc cửa hàng mà không làm sai lệch đơn hàng cũ.
          </p>
        </div>
      ) : (
        <div className="space-y-3">
          {lists.map((pl) => (
            <div key={pl.price_list_id} className="rounded-xl border border-[#e2e8f0] bg-white p-4">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div>
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="font-mono text-xs font-semibold text-[#1e40af]">
                      {pl.price_list_code}
                    </span>
                    <span className="text-sm font-semibold text-[#0f172a]">
                      {pl.price_list_name}
                    </span>
                    <Badge variant="teal">
                      {getPriceListScopeLabel(pl.scope_type, pl.channel, pl.location_name)}
                    </Badge>
                  </div>
                </div>
                <span className="text-xs text-text-muted tabular-nums">
                  {formatNumberVi(pl.items_count)} mức giá
                </span>
              </div>
              {pl.items.length > 0 ? (
                <div className="mt-3 divide-y divide-[#e2e8f0] rounded-lg border border-[#e2e8f0] bg-[#f8fafc]">
                  {pl.items.map((item) => {
                    const period = PERIOD_BADGES[getPricePeriodState(item, businessDate)];
                    const openAction = change?.itemId === item.price_item_id ? change.action : null;
                    return (
                      <div
                        key={item.price_item_id}
                        className="flex flex-wrap items-center justify-between gap-2 px-3 py-2 text-xs"
                        data-testid="price-row"
                      >
                        <div>
                          <span className="font-medium text-[#0f172a]">{item.product_name}</span>{" "}
                          <span className="font-mono text-text-muted">
                            ({item.variant_product_code || item.product_code || item.external_product_id})
                          </span>{" "}
                          <Badge variant={period.variant}>{period.label}</Badge>
                          <p className="text-[11px] text-text-muted tabular-nums">
                            {formatDateVi(item.effective_from)}
                            {item.effective_to ? ` → ${formatDateVi(item.effective_to)}` : " trở đi"}
                            {item.note ? ` · ${item.note}` : ""}
                          </p>
                        </div>
                        <div className="flex flex-wrap items-center gap-2">
                          <span className="text-sm font-semibold text-[#0f172a] tabular-nums">
                            {formatCatalogPriceVi(item.unit_price)}
                          </span>
                          {canWrite && pl.can_change_prices && period.changeable
                            ? (["replace", "end"] as const).map((action) => (
                                <Button
                                  key={action}
                                  type="button"
                                  size="sm"
                                  variant="outline"
                                  aria-expanded={openAction === action}
                                  onClick={() => {
                                    setActionError("");
                                    setActionFeedback("");
                                    setChange(openAction === action ? null : { itemId: item.price_item_id, action });
                                  }}
                                  data-testid={`price-row-${action}`}
                                >
                                  {action === "replace" ? "Thay giá" : "Ngừng áp dụng"}
                                </Button>
                              ))
                            : null}
                        </div>
                        {openAction ? (
                          <PriceRowChangeForm
                            key={openAction}
                            item={item}
                            action={openAction}
                            today={businessDate}
                            onCancel={() => setChange(null)}
                            onDone={(message, unsellable) => {
                              setChange(null);
                              if (unsellable) setActionError(message);
                              else setActionFeedback(message);
                              onPricesChanged();
                              void loadPriceLists().then(() =>
                                document.getElementById("price-list-message")?.scrollIntoView({ block: "center" }),
                              );
                            }}
                          />
                        ) : null}
                      </div>
                    );
                  })}
                </div>
              ) : (
                <p className="mt-2 text-xs text-text-muted">Chưa có sản phẩm trong bảng giá này.</p>
              )}
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
