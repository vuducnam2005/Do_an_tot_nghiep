"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import {
  AlertTriangle,
  ArrowRight,
  MapPin,
  Minus,
  Package,
  Plus,
  ShoppingBag,
  Trash2,
  X,
} from "lucide-react";
import { formatVnd, sfFetch, storefrontMediaUrl, type CartLine, type CartView } from "@/lib/api";
import { buildCheckoutUrlWithItems } from "@/lib/checkout-selection";
import { AnimatedVndCounter } from "./animated-vnd-counter";
import { ThresholdProgressBar } from "./threshold-progress-bar";
import { VoucherWallet } from "./voucher-wallet";
import { useStorefront } from "./storefront-provider";

export function MiniCartDrawer() {
  const router = useRouter();
  const {
    customer,
    cartView,
    selectedStore,
    selectedLocationId,
    unselectedCartItemIds,
    setUnselectedCartItemIds,
    toggleCartItemSelection,
    selectAllCartItems,
    setCartItemQuantity,
    removeCartLine,
    syncServerCart,
    miniCartOpen,
    closeMiniCart,
  } = useStorefront();

  const [busyItemId, setBusyItemId] = useState<number | null>(null);
  const [autoFixingStock, setAutoFixingStock] = useState(false);
  const [removingIds, setRemovingIds] = useState<number[]>([]);
  const closeBtnRef = useRef<HTMLButtonElement | null>(null);
  const previousFocusRef = useRef<HTMLElement | null>(null);
  const selectAllRef = useRef<HTMLInputElement | null>(null);

  const items = cartView.items;
  const unselectedSet = useMemo(() => new Set(unselectedCartItemIds), [unselectedCartItemIds]);
  const selectedLines = useMemo(
    () => items.filter((line) => !unselectedSet.has(line.item_id)),
    [items, unselectedSet],
  );
  const selectedItemIds = useMemo(() => selectedLines.map((l) => l.item_id), [selectedLines]);
  const selectedSubtotalVnd = useMemo(
    () => selectedLines.reduce((sum, l) => sum + l.line_subtotal_vnd, 0),
    [selectedLines],
  );
  const stockIssues = useMemo(() => {
    let blockedCount = 0;
    let shortCount = 0;
    for (const line of selectedLines) {
      const avail = line.available_qty_at_selected_store;
      const factor = Math.max(1, line.unit_conversion_factor || 1);
      const maxUnits = typeof avail === "number" ? Math.floor(avail / factor) : null;
      const isShort = line.is_available && maxUnits !== null && maxUnits < line.quantity;
      const canFallback = Boolean(line.can_transfer_from_branch || line.allow_preorder);
      if (!line.is_available || (isShort && !canFallback)) {
        blockedCount += 1;
      }
      if (isShort) {
        shortCount += 1;
      }
    }
    return { blockedCount, shortCount };
  }, [selectedLines]);
  const allSelected = items.length > 0 && selectedLines.length === items.length;
  const someSelected = selectedLines.length > 0 && selectedLines.length < items.length;

  useEffect(() => {
    if (selectAllRef.current) {
      selectAllRef.current.indeterminate = someSelected;
    }
  }, [someSelected]);

  useEffect(() => {
    if (!miniCartOpen) return;
    previousFocusRef.current = document.activeElement instanceof HTMLElement ? document.activeElement : null;
    const prevOverflow = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    const focusTimer = window.setTimeout(() => {
      closeBtnRef.current?.focus();
    }, 30);
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        e.preventDefault();
        closeMiniCart();
      }
    };
    document.addEventListener("keydown", onKeyDown);
    return () => {
      window.clearTimeout(focusTimer);
      document.body.style.overflow = prevOverflow;
      document.removeEventListener("keydown", onKeyDown);
      previousFocusRef.current?.focus?.();
    };
  }, [miniCartOpen, closeMiniCart]);

  if (!miniCartOpen) return null;

  const handleStep = async (line: CartLine, delta: number) => {
    if (busyItemId !== null) return;
    const minQ = Math.max(1, line.min_order_qty || 1);
    const maxQ = Math.max(minQ, line.max_order_qty || 50);
    const stepQ = Math.max(1, line.qty_step || 1);
    const nextQty = line.quantity + delta * stepQ;

    if (nextQty < minQ) {
      handleRemove(line);
      return;
    }
    const clamped = Math.min(maxQ, nextQty);
    if (clamped === line.quantity) return;
    setBusyItemId(line.item_id);
    await setCartItemQuantity(line.product_sku, clamped, line.variant_id, { silentToast: true });
    setBusyItemId(null);
  };

  const handleRemove = (line: CartLine) => {
    if (removingIds.includes(line.item_id) || busyItemId === line.item_id) return;
    setRemovingIds((prev) => [...prev, line.item_id]);
    window.setTimeout(async () => {
      setBusyItemId(line.item_id);
      await removeCartLine(line.item_id, {
        sku: line.product_sku,
        variantId: line.variant_id,
      });
      setBusyItemId(null);
      setRemovingIds((prev) => prev.filter((id) => id !== line.item_id));
    }, 200);
  };

  const handleAutoFixStock = async () => {
    if (autoFixingStock) return;
    setAutoFixingStock(true);
    try {
      const toUnselect = new Set(unselectedCartItemIds);
      for (const line of selectedLines) {
        const avail = line.available_qty_at_selected_store;
        const factor = Math.max(1, line.unit_conversion_factor || 1);
        const maxUnits = typeof avail === "number" ? Math.floor(avail / factor) : null;
        const minQ = Math.max(1, line.min_order_qty || 1);
        const stepQ = Math.max(1, line.qty_step || 1);
        if (!line.is_available) {
          toUnselect.add(line.item_id);
          continue;
        }
        if (maxUnits !== null && maxUnits < line.quantity && !line.can_transfer_from_branch && !line.allow_preorder) {
          if (maxUnits < minQ) {
            toUnselect.add(line.item_id);
          } else {
            let safeQty = maxUnits;
            if (stepQ > 1) {
              const rem = (safeQty - minQ) % stepQ;
              if (rem !== 0) safeQty = Math.max(minQ, safeQty - rem);
            }
            await setCartItemQuantity(line.product_sku, safeQty, line.variant_id, { silentToast: true });
          }
        }
      }
      setUnselectedCartItemIds(Array.from(toUnselect));
    } finally {
      setAutoFixingStock(false);
    }
  };

  const handleProceedCheckout = () => {
    if (selectedLines.length === 0 || stockIssues.blockedCount > 0) return;
    closeMiniCart();
    if (!customer) {
      router.push(`/login?next=${encodeURIComponent("/checkout")}`);
      return;
    }
    const href = buildCheckoutUrlWithItems(
      selectedItemIds,
      selectedStore?.location_id ?? selectedLocationId,
    );
    router.push(href);
  };

  return (
    <div
      data-testid="sf-mini-cart-drawer"
      role="dialog"
      aria-modal="true"
      aria-label="Giỏ hàng của bạn"
      className="fixed inset-0 z-50 flex justify-end"
    >
      {/* Frosted dark-forest backdrop */}
      <div
        data-testid="sf-mini-cart-backdrop"
        aria-hidden="true"
        onClick={closeMiniCart}
        className="sf-backdrop-fade-in fixed inset-0 bg-[#0E2419]/35"
      />

      {/* Slide-over panel */}
      <aside className="sf-drawer-slide-in relative z-10 flex h-full w-full max-w-md flex-col bg-white shadow-[-12px_0_40px_rgba(14,36,25,0.16)] md:w-[420px]">
        {/* Header */}
        <div className="border-b border-[#E3EDE7] bg-[#F7FAF8] px-4 py-3.5 sm:px-5">
          <div className="flex items-start justify-between gap-3">
            <div className="min-w-0">
              <div className="flex items-center gap-2">
                <ShoppingBag className="h-4.5 w-4.5 shrink-0 text-[#15803D]" aria-hidden="true" />
                <h2 className="text-base font-extrabold tracking-tight text-[#0E2419]">
                  Giỏ hàng của bạn ({cartView.total_items_count})
                </h2>
              </div>
              <div className="mt-1 flex flex-wrap items-center gap-x-2.5 gap-y-0.5 text-xs">
                {selectedStore ? (
                  <span className="inline-flex items-center gap-1 font-medium text-[#3E5649]">
                    <MapPin className="h-3 w-3 shrink-0 text-[#15803D]" aria-hidden="true" />
                    <span className="max-w-[190px] truncate">{selectedStore.location_name}</span>
                  </span>
                ) : null}
                <Link
                  href="/cart"
                  onClick={closeMiniCart}
                  data-testid="sf-mini-cart-full-link"
                  className="font-bold text-[#15803D] hover:underline"
                >
                  Xem trang giỏ đầy đủ →
                </Link>
              </div>
            </div>
            <button
              ref={closeBtnRef}
              type="button"
              data-testid="sf-mini-cart-close"
              aria-label="Đóng ngăn kéo giỏ hàng"
              onClick={closeMiniCart}
              className="flex h-10 w-10 shrink-0 items-center justify-center rounded-full border border-[#DCECE2] bg-white text-[#3E5649] transition hover:border-[#15803D] hover:text-[#15803D] active:scale-[0.96] md:h-9 md:w-9"
            >
              <X className="h-4 w-4" aria-hidden="true" />
            </button>
          </div>

          {items.length > 0 ? (
            <div className="mt-3 flex items-center justify-between border-t border-[#E3EDE7] pt-2.5 text-xs">
              <label className="inline-flex cursor-pointer items-center gap-2 font-semibold text-[#0E2419]">
                <input
                  ref={selectAllRef}
                  type="checkbox"
                  checked={allSelected}
                  onChange={() => selectAllCartItems(!allSelected)}
                  className="h-4 w-4 cursor-pointer rounded border-[#9FC5AE] accent-[#15803D]"
                />
                <span>
                  Chọn tất cả ({selectedLines.length}/{items.length})
                </span>
              </label>
              {!customer ? (
                <span className="rounded-full bg-[#E9F7EE] px-2 py-0.5 text-[11px] font-semibold text-[#0B5329]">
                  Tự đồng bộ khi đăng nhập
                </span>
              ) : null}
            </div>
          ) : null}
        </div>

        {/* Body */}
        <div className="flex-1 overflow-y-auto px-4 py-3.5 sm:px-5">
          {items.length === 0 ? (
            <div className="flex h-full flex-col items-center justify-center py-12 text-center">
              <div className="flex h-16 w-16 items-center justify-center rounded-full bg-[#EFF8F2] text-[#15803D]">
                <ShoppingBag className="h-8 w-8" aria-hidden="true" />
              </div>
              <p className="mt-4 text-sm font-bold text-[#0E2419]">Giỏ hàng hiện đang trống</p>
              <p className="mt-1 max-w-[260px] text-xs leading-relaxed text-[#5D7367]">
                Thêm nhanh thực phẩm tươi, sữa, gia vị và nhu yếu phẩm hằng ngày để đặt hàng trong vài giây.
              </p>
              <Link
                href="/products"
                onClick={closeMiniCart}
                className="mt-5 inline-flex min-h-[40px] items-center gap-1.5 rounded-full bg-[#15803D] px-5 text-xs font-bold text-white transition hover:bg-[#126B32] active:scale-[0.96]"
              >
                Khám phá sản phẩm
                <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
              </Link>
            </div>
          ) : (
            <div className="space-y-3">
              {stockIssues.blockedCount > 0 ? (
                <div
                  role="alert"
                  data-testid="mini-cart-stock-alert"
                  className="rounded-2xl border border-[#FECACA] bg-[#FEF2F2] p-3 text-xs text-[#991B1B]"
                >
                  <div className="flex items-start gap-2">
                    <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-[#DC2626]" aria-hidden="true" />
                    <div className="min-w-0 flex-1 space-y-1.5">
                      <p className="font-bold text-[#B91C1C]">
                        Có {stockIssues.blockedCount} sản phẩm vừa hết hoặc vượt tồn tại cơ sở này.
                      </p>
                      <button
                        type="button"
                        disabled={autoFixingStock}
                        onClick={() => void handleAutoFixStock()}
                        className="inline-flex min-h-[32px] items-center rounded-lg border border-[#FCA5A5] bg-white px-2.5 py-1 text-[11px] font-bold text-[#B91C1C] transition hover:bg-[#FEE2E2] disabled:opacity-50"
                      >
                        {autoFixingStock ? "Đang điều chỉnh…" : "Tự động điều chỉnh / bỏ chọn món hết hàng"}
                      </button>
                    </div>
                  </div>
                </div>
              ) : null}
              <ThresholdProgressBar
                compact
                testId="mini-cart-threshold-bar"
                subtotalVnd={selectedSubtotalVnd}
                cartSkus={selectedLines.map((l) => l.product_sku)}
                locationId={selectedStore?.location_id ?? selectedLocationId}
              />
              <ul className="space-y-2.5" data-testid="sf-mini-cart-items">
              {items.map((line) => {
                const isSelected = !unselectedSet.has(line.item_id);
                const isRemoving = removingIds.includes(line.item_id);
                const isBusy = busyItemId === line.item_id;
                const imgUrl = storefrontMediaUrl(line.image_url);
                const maxQ = Math.max(1, line.max_order_qty || 50);
                const stepQ = Math.max(1, line.qty_step || 1);
                const factor = Math.max(1, line.unit_conversion_factor || 1);
                const maxSellableUnits =
                  typeof line.available_qty_at_selected_store === "number"
                    ? Math.floor(line.available_qty_at_selected_store / factor)
                    : null;
                const isShortHere =
                  line.is_available && maxSellableUnits !== null && maxSellableUnits < line.quantity;
                const canFallbackBranch = Boolean(line.can_transfer_from_branch || line.allow_preorder);
                const isHardBlocked = !line.is_available || (isShortHere && !canFallbackBranch);
                const effectiveMaxQ =
                  maxSellableUnits !== null && !canFallbackBranch
                    ? Math.min(maxQ, Math.max(0, maxSellableUnits))
                    : maxQ;
                const hasPromo =
                  typeof line.original_unit_price_vnd === "number" &&
                  line.original_unit_price_vnd > line.unit_price_vnd;

                return (
                  <li
                    key={line.item_id}
                    data-testid={`mini-cart-item-${line.product_sku}`}
                    className={`rounded-2xl border p-2.5 transition-all duration-200 ${
                      isRemoving ? "sf-row-exit" : ""
                    } ${
                      isHardBlocked && isSelected
                        ? "border-[#FCA5A5] bg-[#FEF2F2]/60"
                        : isSelected
                          ? "border-[#CBEBD6] bg-white"
                          : "border-[#E6EEE9] bg-[#F7FAF8]/70 opacity-75"
                    }`}
                  >
                    <div className="flex items-start gap-2.5">
                      <label className="mt-1 flex h-6 w-6 shrink-0 cursor-pointer items-center justify-center">
                        <input
                          type="checkbox"
                          aria-label={`Chọn thanh toán ${line.product_name}`}
                          checked={isSelected}
                          onChange={() => toggleCartItemSelection(line.item_id)}
                          className="h-4 w-4 cursor-pointer rounded border-[#9FC5AE] accent-[#15803D]"
                        />
                      </label>

                      <Link
                        href={`/products/${encodeURIComponent(line.slug)}`}
                        onClick={closeMiniCart}
                        className="product-media-stage flex h-16 w-16 shrink-0 items-center justify-center overflow-hidden rounded-xl border border-[#EDF4EF] bg-white p-1.5"
                      >
                        {imgUrl ? (
                          <img
                            src={imgUrl}
                            alt={line.product_name}
                            width={64}
                            height={64}
                            className="h-full w-full object-contain"
                          />
                        ) : (
                          <Package className="h-6 w-6 text-[#C7DDD0]" aria-hidden="true" />
                        )}
                      </Link>

                      <div className="min-w-0 flex-1">
                        <div className="flex items-start justify-between gap-2">
                          <Link
                            href={`/products/${encodeURIComponent(line.slug)}`}
                            onClick={closeMiniCart}
                            className="line-clamp-2 text-xs font-bold leading-snug text-[#0E2419] hover:text-[#15803D]"
                          >
                            {line.product_name}
                          </Link>
                          <button
                            type="button"
                            disabled={isBusy || isRemoving}
                            aria-label={`Xóa ${line.product_name}`}
                            onClick={() => handleRemove(line)}
                            className="shrink-0 rounded-lg p-1 text-[#5D7367] transition hover:bg-[#FEF2F2] hover:text-[#B91C1C] active:scale-[0.96] disabled:opacity-40"
                          >
                            <Trash2 className="h-3.5 w-3.5" aria-hidden="true" />
                          </button>
                        </div>

                        {line.variant_name ? (
                          <p className="mt-0.5 truncate text-[11px] font-medium text-[#5D7367]">
                            {line.variant_name}
                          </p>
                        ) : null}

                        {!line.is_available ? (
                          <p className="mt-1 text-[11px] font-semibold text-[#B91C1C]">
                            {line.unavailable_reason_vi || "Sản phẩm tạm ngừng bán"}
                          </p>
                        ) : isShortHere ? (
                          <div className="mt-1 flex flex-wrap items-center gap-1.5 text-[11px]">
                            <span className="font-semibold text-[#B91C1C]">
                              {maxSellableUnits === 0
                                ? "Tạm hết hàng tại cơ sở này"
                                : `Chỉ còn ${maxSellableUnits} tại cơ sở này`}
                            </span>
                            {maxSellableUnits !== null && maxSellableUnits > 0 ? (
                              <button
                                type="button"
                                disabled={isBusy}
                                onClick={() =>
                                  void setCartItemQuantity(line.product_sku, maxSellableUnits, line.variant_id, {
                                    silentToast: true,
                                  })
                                }
                                className="rounded bg-white px-1.5 py-0.5 text-[10.5px] font-bold text-[#15803D] ring-1 ring-[#B7E4C7] hover:bg-[#E9F7EE]"
                              >
                                Giảm về {maxSellableUnits}
                              </button>
                            ) : null}
                            {line.can_transfer_from_branch ? (
                              <span className="text-[10.5px] text-[#92400E]">
                                · Còn tại {line.can_transfer_from_branch}
                              </span>
                            ) : null}
                          </div>
                        ) : null}

                        <div className="mt-2 flex items-center justify-between gap-2">
                          <div className="min-w-0">
                            <p className="text-xs font-extrabold tabular-nums text-[#0B5329]">
                              {formatVnd(line.line_subtotal_vnd)}
                            </p>
                            {hasPromo && line.original_unit_price_vnd ? (
                              <p className="text-[10.5px] text-[#8BA396] line-through tabular-nums">
                                {formatVnd(line.original_unit_price_vnd * line.quantity)}
                              </p>
                            ) : null}
                          </div>

                          <div className="inline-flex h-9 items-center rounded-xl border border-[#B7E4C7] bg-[#F4FBF6] md:h-8">
                            <button
                              type="button"
                              disabled={isBusy}
                              aria-label={`Giảm số lượng ${line.product_name}`}
                              onClick={() => void handleStep(line, -1)}
                              className="flex h-full w-9 items-center justify-center rounded-l-xl text-[#0B5329] transition hover:bg-[#DCFCE7] active:scale-[0.96] disabled:opacity-40 md:w-8"
                            >
                              <Minus className="h-3.5 w-3.5" aria-hidden="true" />
                            </button>
                            <span className="min-w-[26px] text-center text-xs font-extrabold tabular-nums text-[#0E2419]">
                              {line.quantity}
                            </span>
                            <button
                              type="button"
                              disabled={isBusy || line.quantity + stepQ > effectiveMaxQ}
                              aria-label={`Tăng số lượng ${line.product_name}`}
                              onClick={() => void handleStep(line, 1)}
                              className="flex h-full w-9 items-center justify-center rounded-r-xl text-[#0B5329] transition hover:bg-[#DCFCE7] active:scale-[0.96] disabled:opacity-40 md:w-8"
                            >
                              <Plus className="h-3.5 w-3.5" aria-hidden="true" />
                            </button>
                          </div>
                        </div>
                      </div>
                    </div>
                  </li>
                );
              })}
            </ul>
              {selectedSubtotalVnd > 0 ? (
                <div className="border-t border-[#E3EDE7] pt-3">
                  <VoucherWallet
                    testId="mini-cart-voucher-wallet"
                    layout="stack"
                    title="Voucher của bạn"
                    subtotalVnd={selectedSubtotalVnd}
                    locationId={selectedStore?.location_id ?? selectedLocationId}
                    appliedCode={cartView.applied_coupon_code}
                    onApplyCode={(code) => {
                      if (customer) {
                        void sfFetch<CartView>("cart/meta", {
                          method: "PATCH",
                          body: JSON.stringify({ applied_coupon_code: code }),
                        })
                          .then((updated) => syncServerCart(updated))
                          .catch(() => {});
                      }
                    }}
                    onRemoveCode={() => {
                      if (customer) {
                        void sfFetch<CartView>("cart/meta", {
                          method: "PATCH",
                          body: JSON.stringify({ applied_coupon_code: "" }),
                        })
                          .then((updated) => syncServerCart(updated))
                          .catch(() => {});
                      }
                    }}
                  />
                </div>
              ) : null}
            </div>
          )}
        </div>

        {/* Sticky Footer */}
        {items.length > 0 ? (
          <div className="border-t border-[#E3EDE7] bg-white px-4 pb-[calc(1rem+env(safe-area-inset-bottom))] pt-4 shadow-[0_-8px_24px_rgba(14,36,25,0.06)] sm:px-5 md:py-4">
            <div className="flex items-baseline justify-between gap-2">
              <span className="text-xs font-semibold text-[#3E5649]">
                Tạm tính đã chọn ({selectedLines.length} mặt hàng)
              </span>
              <AnimatedVndCounter
                value={selectedSubtotalVnd}
                testId="sf-mini-cart-subtotal"
                className="text-lg font-extrabold text-[#0B5329]"
              />
            </div>
            {!customer ? (
              <p className="mt-1.5 text-[11px] leading-relaxed text-[#5D7367]">
                Đăng nhập ở bước tiếp theo — toàn bộ giỏ hàng và lựa chọn của bạn sẽ tự động gộp vào tài khoản.
              </p>
            ) : null}
            <button
              type="button"
              data-testid="sf-mini-cart-checkout-btn"
              disabled={selectedLines.length === 0 || stockIssues.blockedCount > 0}
              onClick={handleProceedCheckout}
              className="mt-3 inline-flex min-h-[44px] w-full items-center justify-center gap-2 rounded-full bg-[#15803D] px-5 text-sm font-bold text-white shadow-xs transition hover:bg-[#126B32] active:scale-[0.98] disabled:cursor-not-allowed disabled:bg-[#8BA396]"
            >
              <span>
                {stockIssues.blockedCount > 0
                  ? "Vui lòng điều chỉnh món hết hàng trước"
                  : customer
                    ? `Tiến hành đặt hàng (${selectedLines.length})`
                    : `Đăng nhập & đặt hàng (${selectedLines.length})`}
              </span>
              <ArrowRight className="h-4 w-4" aria-hidden="true" />
            </button>
          </div>
        ) : null}
      </aside>
    </div>
  );
}
