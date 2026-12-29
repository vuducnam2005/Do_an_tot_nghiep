"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import Link from "next/link";
import {
  AlertTriangle,
  ArrowRight,
  CheckCircle2,
  MapPin,
  Minus,
  Plus,
  RefreshCw,
  ShoppingBag,
  Ticket,
  Trash2,
} from "lucide-react";
import {
  formatVnd,
  sfFetch,
  type CartLine,
  type CartRecommendationsResponse,
  type CartView,
  type CatalogListResponse,
  type ProductCardItem,
  type RecommendedProductCardItem,
} from "@/lib/api";
import { buildCheckoutUrlWithItems } from "@/lib/checkout-selection";
import { projectGuestCartToCartView } from "@/lib/guest-cart";
import { AnimatedVndCounter } from "@/components/animated-vnd-counter";
import { Breadcrumbs } from "@/components/breadcrumbs";
import { OrderProductLineCard } from "@/components/order-product-line-card";
import { RecommendationShelf } from "@/components/recommendation-shelf";
import { ThresholdProgressBar } from "@/components/threshold-progress-bar";
import { VoucherWallet } from "@/components/voucher-wallet";
import { useStorefront } from "@/components/storefront-provider";

export default function CartPage() {
  const {
    customer,
    authReady,
    stores,
    selectedLocationId,
    setSelectedLocationId,
    cartView: providerCart,
    guestCartItems,
    unselectedCartItemIds,
    setUnselectedCartItemIds,
    toggleCartItemSelection,
    selectAllCartItems,
    setCartItemQuantity,
    removeCartLine,
    syncServerCart,
    refreshAuthAndCart,
    catalogLiveTick,
    voucherRefreshTick,
    cartLiveTick,
  } = useStorefront();

  const [serverCartLocal, setServerCartLocal] = useState<CartView | null>(null);
  const [guestLiveBySku, setGuestLiveBySku] = useState<Record<string, ProductCardItem>>({});
  const [cartRecs, setCartRecs] = useState<RecommendedProductCardItem[]>([]);
  const [loadedRecSig, setLoadedRecSig] = useState<string>("");
  const [loadedKey, setLoadedKey] = useState<string | null>(null);
  const [busyItemId, setBusyItemId] = useState<number | null>(null);
  const [removingIds, setRemovingIds] = useState<number[]>([]);
  const [refreshingStock, setRefreshingStock] = useState(false);
  const [autoFixingStock, setAutoFixingStock] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [companionNotice, setCompanionNotice] = useState<string | null>(null);
  const [pickedVoucherCode, setPickedVoucherCode] = useState<string>("");
  const selectAllRef = useRef<HTMLInputElement | null>(null);

  const reqKey = customer ? `${customer.customer_id}:${selectedLocationId}` : "";
  const loading = Boolean(authReady && customer && !serverCartLocal && loadedKey !== reqKey);

  // Logged-in customer: fetch & sync cart with selected branch
  useEffect(() => {
    if (!authReady || !customer) return;
    let active = true;
    const isInitialOrLocChange = loadedKey !== reqKey;
    const req =
      isInitialOrLocChange && selectedLocationId
        ? sfFetch<CartView>("cart/meta", {
            method: "PATCH",
            body: JSON.stringify({ selected_location_id: selectedLocationId }),
          })
        : sfFetch<CartView>("cart");
    req
      .then((res) => {
        if (!active) return;
        setServerCartLocal(res);
        syncServerCart(res);
      })
      .catch((e) => {
        if (active && isInitialOrLocChange) {
          setError(e instanceof Error ? e.message : "Không thể tải giỏ hàng.");
        }
      })
      .finally(() => {
        if (active) setLoadedKey(reqKey);
      });
    return () => {
      active = false;
    };
  }, [
    customer,
    authReady,
    selectedLocationId,
    reqKey,
    loadedKey,
    catalogLiveTick,
    voucherRefreshTick,
    cartLiveTick,
    syncServerCart,
  ]);

  // Guest shopper: enrich guest cart items with live branch pricing & stock from public catalog API
  const guestSkusSig = useMemo(
    () =>
      Array.from(new Set(guestCartItems.map((it) => it.sku)))
        .sort()
        .join(","),
    [guestCartItems],
  );

  useEffect(() => {
    if (!authReady || customer || !guestSkusSig) return;
    let active = true;
    const ctrl = new AbortController();
    const qs = new URLSearchParams({
      skus: guestSkusSig,
      page_size: "50",
    });
    if (selectedLocationId) qs.set("location_id", selectedLocationId);

    sfFetch<CatalogListResponse>(`catalog?${qs.toString()}`, { signal: ctrl.signal })
      .then((res) => {
        if (!active || ctrl.signal.aborted) return;
        const map: Record<string, ProductCardItem> = {};
        for (const it of res.items) {
          map[it.sku] = it;
        }
        setGuestLiveBySku(map);
      })
      .catch(() => {
        // Keep local snapshot prices cleanly on transient network issues
      });

    return () => {
      active = false;
      ctrl.abort();
    };
  }, [authReady, customer, guestSkusSig, selectedLocationId, catalogLiveTick, voucherRefreshTick]);

  const cart: CartView = useMemo(() => {
    if (customer) {
      return serverCartLocal ?? providerCart;
    }
    return projectGuestCartToCartView(guestCartItems, selectedLocationId || null, guestLiveBySku);
  }, [customer, serverCartLocal, providerCart, guestCartItems, selectedLocationId, guestLiveBySku]);

  const unselectedSet = useMemo(() => new Set(unselectedCartItemIds), [unselectedCartItemIds]);
  const selectedLines = useMemo(
    () => cart.items.filter((line) => !unselectedSet.has(line.item_id)),
    [cart.items, unselectedSet],
  );
  const selectedItemIds = useMemo(() => selectedLines.map((l) => l.item_id), [selectedLines]);
  const allItemIds = useMemo(() => cart.items.map((l) => l.item_id), [cart.items]);
  const allSelected = allItemIds.length > 0 && selectedLines.length === allItemIds.length;
  const someSelected = selectedLines.length > 0 && selectedLines.length < allItemIds.length;

  useEffect(() => {
    if (selectAllRef.current) {
      selectAllRef.current.indeterminate = someSelected;
    }
  }, [someSelected]);

  const recAnchorLines = selectedLines.length > 0 ? selectedLines : cart.items;
  const cartSkuSignature = recAnchorLines.map((it) => it.product_sku).sort().join(",");
  const effectiveRecLocation = selectedLocationId || cart.selected_location_id || null;
  const currentRecSig = cartSkuSignature ? `${cartSkuSignature}@${effectiveRecLocation ?? ""}` : "";
  const cartRecsLoading = Boolean(
    currentRecSig && loadedRecSig !== currentRecSig && cartRecs.length === 0,
  );

  useEffect(() => {
    if (!currentRecSig || !cartSkuSignature) return;
    let active = true;
    const skus = cartSkuSignature.split(",").filter(Boolean);
    sfFetch<CartRecommendationsResponse>("recommendations/cart", {
      method: "POST",
      body: JSON.stringify({
        product_skus: skus,
        location_id: effectiveRecLocation,
        limit: 8,
      }),
    })
      .then((res) => {
        if (active) setCartRecs(res.items);
      })
      .catch(() => {
        if (active) setCartRecs((prev) => (prev.length > 0 ? prev : []));
      })
      .finally(() => {
        if (active) setLoadedRecSig(currentRecSig);
      });
    return () => {
      active = false;
    };
  }, [cartSkuSignature, effectiveRecLocation, currentRecSig, catalogLiveTick]);

  async function updateQty(line: CartLine, nextQty: number) {
    const minQ = Math.max(1, line.min_order_qty || 1);
    const maxQ = Math.max(minQ, line.max_order_qty || 200);
    const clamped = Math.min(maxQ, Math.max(minQ, nextQty));
    if (clamped === line.quantity) return;
    setBusyItemId(line.item_id);
    setError(null);
    const res = await setCartItemQuantity(line.product_sku, clamped, line.variant_id, {
      silentToast: true,
    });
    if (res.ok && res.cart && customer) {
      setServerCartLocal(res.cart);
    } else if (!res.ok && res.message) {
      setError(res.message);
    }
    setBusyItemId(null);
  }

  function removeItem(line: CartLine) {
    if (removingIds.includes(line.item_id) || busyItemId === line.item_id) return;
    setRemovingIds((prev) => [...prev, line.item_id]);
    window.setTimeout(async () => {
      setBusyItemId(line.item_id);
      setError(null);
      const res = await removeCartLine(line.item_id, {
        sku: line.product_sku,
        variantId: line.variant_id,
      });
      if (res.ok && res.cart && customer) {
        setServerCartLocal(res.cart);
      } else if (!res.ok && res.message) {
        setError(res.message);
      }
      setBusyItemId(null);
      setRemovingIds((prev) => prev.filter((id) => id !== line.item_id));
    }, 200);
  }

  async function refreshCartStock() {
    setRefreshingStock(true);
    setError(null);
    try {
      if (customer) {
        const latest = await sfFetch<CartView>("cart");
        setServerCartLocal(latest);
        syncServerCart(latest);
        await refreshAuthAndCart();
      } else if (guestSkusSig) {
        const qs = new URLSearchParams({ skus: guestSkusSig, page_size: "50" });
        if (selectedLocationId) qs.set("location_id", selectedLocationId);
        const res = await sfFetch<CatalogListResponse>(`catalog?${qs.toString()}`);
        const map: Record<string, ProductCardItem> = {};
        for (const it of res.items) map[it.sku] = it;
        setGuestLiveBySku(map);
      }
    } catch (e) {
      setError(e instanceof Error ? e.message : "Không thể làm mới tồn kho lúc này.");
    } finally {
      setRefreshingStock(false);
    }
  }

  if (!authReady) {
    return <div className="min-h-screen py-12 text-center text-sm text-[#5D7367]">Đang tải…</div>;
  }

  const activeBranch = stores.find(
    (s) => s.location_id === (selectedLocationId || cart.selected_location_id),
  );
  const selectedSubtotalVnd = selectedLines.reduce((sum, line) => sum + line.line_subtotal_vnd, 0);
  const selectedTotalQty = selectedLines.reduce((sum, line) => sum + line.quantity, 0);
  const hasPriceChange = Boolean(selectedLines.some((i) => i.price_changed));
  const hasUnavailable = Boolean(selectedLines.some((i) => !i.is_available));
  const hasStockShortage = Boolean(
    selectedLines.some(
      (i) =>
        i.is_available &&
        typeof i.available_qty_at_selected_store === "number" &&
        i.available_qty_at_selected_store < i.base_quantity,
    ),
  );
  const hasHardOutOfStock = Boolean(
    selectedLines.some(
      (i) =>
        i.is_available &&
        typeof i.available_qty_at_selected_store === "number" &&
        i.available_qty_at_selected_store < i.base_quantity &&
        !i.can_transfer_from_branch &&
        !i.allow_preorder,
    ),
  );

  const effectiveCouponCode = pickedVoucherCode || cart.applied_coupon_code || "";
  const baseCheckoutHref = !customer
    ? `/login?next=${encodeURIComponent(effectiveCouponCode ? `/checkout?coupon=${encodeURIComponent(effectiveCouponCode)}` : "/checkout")}`
    : selectedItemIds.length > 0
      ? buildCheckoutUrlWithItems(selectedItemIds, activeBranch?.location_id ?? selectedLocationId, effectiveCouponCode)
      : effectiveCouponCode
        ? `/checkout?coupon=${encodeURIComponent(effectiveCouponCode)}`
        : "/checkout";
  const checkoutHref = baseCheckoutHref;

  return (
    <div className="min-h-screen space-y-5">
      <Breadcrumbs items={[{ label: "Giỏ hàng" }]} />
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h1 className="text-xl font-extrabold tracking-tight text-[#0E2419] sm:text-2xl">
          Giỏ hàng của bạn
        </h1>
        <div className="flex flex-wrap items-center gap-2">
          {stores.length > 0 ? (
            <label className="inline-flex min-h-[34px] items-center gap-1.5 rounded-full border border-[#B7E4C7] bg-[#E9F7EE] px-3 py-1 text-xs font-semibold text-[#15803D]">
              <MapPin className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
              <span className="sr-only">Đổi chi nhánh xử lý giỏ hàng</span>
              <select
                aria-label="Đổi chi nhánh xử lý giỏ hàng"
                data-testid="cart-branch-select"
                value={activeBranch?.location_id ?? selectedLocationId ?? ""}
                onChange={(e) => {
                  if (e.target.value) setSelectedLocationId(e.target.value);
                }}
                className="max-w-[180px] cursor-pointer truncate bg-transparent text-base font-semibold text-[#15803D] focus:outline-none sm:max-w-none sm:text-xs"
              >
                {stores.map((s) => (
                  <option key={s.location_id} value={s.location_id} className="text-[#0E2419]">
                    {s.location_name}
                  </option>
                ))}
              </select>
            </label>
          ) : (
            // Holds the row while branches load, so the cart below does not jump.
            <span aria-hidden="true" className="h-[34px] w-[232px] rounded-full bg-[#E9F7EE]" />
          )}
          <button
            type="button"
            data-testid="btn-refresh-cart-stock"
            disabled={refreshingStock}
            onClick={() => void refreshCartStock()}
            className="inline-flex min-h-[34px] items-center gap-1.5 rounded-full border border-[#C7DDD0] bg-white px-3 py-1 text-xs font-semibold text-[#0E2419] hover:bg-[#EFF8F2] active:scale-[0.96] disabled:opacity-50"
          >
            <RefreshCw className={`h-3.5 w-3.5 text-[#15803D] ${refreshingStock ? "animate-spin" : ""}`} aria-hidden="true" />
            {refreshingStock ? "Đang kiểm tra tồn…" : "Làm mới tồn kho"}
          </button>
        </div>
      </div>

      {!customer && cart.items.length > 0 ? (
        <div
          data-testid="cart-guest-banner"
          className="flex flex-wrap items-center justify-between gap-2 rounded-2xl border border-[#B7E4C7] bg-[#F2FBF5] px-4 py-3 text-xs text-[#0B5329]"
        >
          <span>
            Giỏ hàng đang được lưu tạm trên trình duyệt này. Khi bạn đăng nhập để đặt hàng, toàn bộ sản phẩm và lựa chọn sẽ tự động gộp vào tài khoản.
          </span>
          <Link
            href="/login?next=/cart"
            className="shrink-0 font-bold text-[#15803D] hover:underline"
          >
            Đăng nhập ngay →
          </Link>
        </div>
      ) : null}

      {error ? (
        <div className="rounded-xl border border-[#FECACA] bg-[#FEF2F2] px-4 py-3 text-sm text-[#B91C1C]">
          {error}
        </div>
      ) : null}

      {hasPriceChange ? (
        <div className="flex items-start gap-2 rounded-xl border border-[#FDE68A] bg-[#FFFBEB] px-4 py-3 text-xs text-[#92400E]">
          <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
          <span>
            Giá của một số sản phẩm đã thay đổi kể từ lần bạn xem trước. Tạm tính bên dưới dùng giá mới, vui lòng kiểm tra lại trước khi đặt hàng.
          </span>
        </div>
      ) : null}

      {cart.selected_location_inactive ? (
        <div
          role="alert"
          className="space-y-3 rounded-xl border border-[#FDE68A] bg-[#FFFBEB] p-4 text-xs text-[#92400E]"
        >
          <p className="font-bold">
            Cơ sở trước đó ({cart.selected_location_name || "đã lưu trữ"}) không còn hoạt động bán trực tuyến.
          </p>
          <p>Vui lòng chọn một cơ sở tại Hà Nội để kiểm tra tồn khả dụng và tiếp tục đặt hàng.</p>
          <div className="flex flex-wrap items-center gap-2">
            <select
              aria-label="Chọn cơ sở đang hoạt động"
              defaultValue=""
              onChange={(e) => {
                if (e.target.value) setSelectedLocationId(e.target.value);
              }}
              className="min-h-[40px] rounded-xl border border-[#F59E0B] bg-white px-3 text-xs font-semibold text-[#0E2419]"
            >
              <option value="">-- Chọn cơ sở Hà Nội --</option>
              {stores.map((s) => (
                <option key={s.location_id} value={s.location_id}>
                  {s.location_name}
                </option>
              ))}
            </select>
            <Link
              href="/stores"
              className="inline-flex min-h-[40px] items-center rounded-xl border border-[#F59E0B] bg-white px-3 font-semibold text-[#0E2419]"
            >
              Tìm cơ sở gần nhất
            </Link>
          </div>
        </div>
      ) : null}

      {hasUnavailable ? (
        <div className="flex items-start gap-2 rounded-xl border border-[#FECACA] bg-[#FEF2F2] px-4 py-3 text-xs text-[#B91C1C]">
          <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
          <span>
            Có sản phẩm chưa thể đặt mua, lý do ghi ở từng sản phẩm. Vui lòng xóa khỏi giỏ trước khi đặt hàng.
          </span>
        </div>
      ) : null}

      {hasStockShortage ? (
        <div
          role="alert"
          data-testid="cart-stock-shortage-alert"
          className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-[#FECACA] bg-[#FEF2F2] px-4 py-3 text-xs text-[#B91C1C]"
        >
          <div className="flex items-start gap-2">
            <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
            <div className="space-y-0.5">
              <p className="font-bold">
                Sản phẩm vừa hết hàng. Vui lòng giảm số lượng hoặc chọn sản phẩm khác.
              </p>
              <p className="text-[#991B1B]">
                Giỏ hàng của bạn vẫn được giữ nguyên để điều chỉnh số lượng, xóa dòng hết tồn hoặc chọn cơ sở khác còn hàng.
              </p>
            </div>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <button
              type="button"
              data-testid="btn-auto-fix-cart-stock"
              disabled={autoFixingStock || refreshingStock}
              onClick={async () => {
                setAutoFixingStock(true);
                try {
                  const nextUnselected = new Set(unselectedCartItemIds);
                  let adjusted = 0;
                  let unchecked = 0;
                  for (const line of selectedLines) {
                    const factor = Math.max(1, line.unit_conversion_factor || 1);
                    const maxUnits =
                      typeof line.available_qty_at_selected_store === "number"
                        ? Math.floor(line.available_qty_at_selected_store / factor)
                        : null;
                    const minQ = Math.max(1, line.min_order_qty || 1);
                    const stepQ = Math.max(1, line.qty_step || 1);
                    if (!line.is_available) {
                      nextUnselected.add(line.item_id);
                      unchecked += 1;
                      continue;
                    }
                    if (
                      maxUnits !== null &&
                      maxUnits < line.quantity &&
                      !line.can_transfer_from_branch &&
                      !line.allow_preorder
                    ) {
                      if (maxUnits < minQ) {
                        nextUnselected.add(line.item_id);
                        unchecked += 1;
                      } else {
                        let safeQty = maxUnits;
                        if (stepQ > 1) {
                          const rem = (safeQty - minQ) % stepQ;
                          if (rem !== 0) safeQty = Math.max(minQ, safeQty - rem);
                        }
                        await setCartItemQuantity(line.product_sku, safeQty, line.variant_id, {
                          silentToast: true,
                        });
                        adjusted += 1;
                      }
                    }
                  }
                  setUnselectedCartItemIds(Array.from(nextUnselected));
                  await refreshAuthAndCart();
                  const notes: string[] = [];
                  if (adjusted > 0) notes.push(`đã giảm số lượng ${adjusted} sản phẩm về mức tồn khả dụng`);
                  if (unchecked > 0) notes.push(`đã bỏ chọn ${unchecked} sản phẩm đang hết hàng`);
                  if (notes.length > 0) {
                    setCompanionNotice(`Giỏ hàng đã cập nhật: ${notes.join(" và ")}.`);
                  }
                } finally {
                  setAutoFixingStock(false);
                }
              }}
              className="inline-flex min-h-[34px] items-center gap-1.5 rounded-lg bg-[#B91C1C] px-3 py-1 font-bold text-white hover:bg-[#991B1B] disabled:opacity-50"
            >
              {autoFixingStock ? "Đang điều chỉnh…" : "Tự động điều chỉnh giỏ"}
            </button>
            <button
              type="button"
              disabled={refreshingStock}
              onClick={() => void refreshCartStock()}
              className="inline-flex min-h-[34px] items-center gap-1.5 rounded-lg border border-[#FCA5A5] bg-white px-3 py-1 font-semibold text-[#B91C1C] hover:bg-[#FEE2E2] disabled:opacity-50"
            >
              <RefreshCw className={`h-3.5 w-3.5 ${refreshingStock ? "animate-spin" : ""}`} aria-hidden="true" />
              Làm mới tồn
            </button>
          </div>
        </div>
      ) : null}

      {loading ? (
        <div className="min-h-[70vh] rounded-2xl border border-[#E3EDE7] bg-white p-12 text-center text-sm text-[#5D7367]">
          Đang tải giỏ hàng…
        </div>
      ) : cart.items.length === 0 ? (
        <div className="rounded-2xl border border-[#E3EDE7] bg-white p-12 text-center">
          <ShoppingBag className="mx-auto h-9 w-9 text-[#8BA396]" aria-hidden="true" />
          <p className="mt-3 text-sm font-semibold text-[#0E2419]">Giỏ hàng hiện đang trống.</p>
          <p className="mt-1 text-xs text-[#5D7367]">Khám phá danh mục hàng thiết yếu và thêm sản phẩm yêu thích.</p>
          <div className="mt-4 flex flex-wrap items-center justify-center gap-2.5">
            <Link
              href="/products"
              className="inline-flex min-h-[42px] items-center rounded-full bg-[#15803D] px-6 text-sm font-bold text-white hover:bg-[#126B32]"
            >
              Tiếp tục mua sắm
            </Link>
            {!customer ? (
              <Link
                href="/login?next=/cart"
                className="inline-flex min-h-[42px] items-center rounded-full border border-[#15803D] bg-white px-5 text-sm font-bold text-[#15803D] hover:bg-[#E9F7EE]"
              >
                Đăng nhập xem giỏ đã lưu
              </Link>
            ) : null}
          </div>
        </div>
      ) : (
        <div className="grid items-start gap-6 lg:grid-cols-3">
          <div className="space-y-3.5 lg:col-span-2">
            {/* Select-all toolbar */}
            <div
              data-testid="cart-select-all-bar"
              className="flex flex-wrap items-center justify-between gap-2 rounded-2xl border border-[#DCECE2] bg-white px-4 py-3"
            >
              <label className="inline-flex cursor-pointer items-center gap-2.5 text-sm font-bold text-[#0E2419]">
                <input
                  ref={selectAllRef}
                  type="checkbox"
                  data-testid="cart-select-all-checkbox"
                  checked={allSelected}
                  onChange={() => selectAllCartItems(!allSelected)}
                  className="h-5 w-5 cursor-pointer rounded border-[#9FC5AE] accent-[#15803D] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#15803D]"
                />
                <span>
                  Chọn tất cả ({selectedLines.length}/{cart.items.length} sản phẩm)
                </span>
              </label>
              <div className="flex items-center gap-2 text-xs">
                {selectedLines.length > 0 ? (
                  <span className="rounded-full bg-[#E9F7EE] px-2.5 py-0.5 font-semibold text-[#15803D] tabular-nums">
                    Sẽ thanh toán {selectedLines.length} mặt hàng
                  </span>
                ) : (
                  <span className="rounded-full bg-[#FEF2F2] px-2.5 py-0.5 font-semibold text-[#B91C1C]">
                    Chưa chọn sản phẩm nào
                  </span>
                )}
              </div>
            </div>

            {companionNotice ? (
              <div className="flex items-center justify-between gap-2 rounded-xl border border-[#B7E4C7] bg-[#E9F7EE] px-4 py-2.5 text-xs font-semibold text-[#0B5329]">
                <span className="inline-flex items-center gap-1.5">
                  <CheckCircle2 className="h-4 w-4 shrink-0 text-[#15803D]" aria-hidden="true" />
                  {companionNotice}
                </span>
                <button
                  type="button"
                  onClick={() => setCompanionNotice(null)}
                  className="text-[11px] font-bold underline"
                >
                  Ẩn
                </button>
              </div>
            ) : null}

            {cart.items.map((line) => {
              const isSelected = !unselectedSet.has(line.item_id);
              const isRemoving = removingIds.includes(line.item_id);
              const minQ = Math.max(1, line.min_order_qty || 1);
              const maxQ = Math.max(minQ, line.max_order_qty || 200);
              const stepQ = Math.max(1, line.qty_step || 1);
              const isBusy = busyItemId === line.item_id;
              const isShortAtStore =
                line.is_available &&
                typeof line.available_qty_at_selected_store === "number" &&
                line.available_qty_at_selected_store < line.base_quantity;
              const maxSellableUnits =
                typeof line.available_qty_at_selected_store === "number"
                  ? Math.floor(line.available_qty_at_selected_store / Math.max(1, line.unit_conversion_factor || 1))
                  : null;
              const sellingUnit = line.unit_label?.toLowerCase() || "sản phẩm";
              const transferStore = line.can_transfer_from_branch
                ? stores.find((s) => s.location_name === line.can_transfer_from_branch)
                : undefined;
              const cardTone =
                !line.is_available || (isShortAtStore && !line.can_transfer_from_branch && !line.allow_preorder)
                  ? "danger"
                  : isShortAtStore || line.price_changed
                    ? "warning"
                    : "default";
              return (
                <div key={line.item_id} className={isRemoving ? "sf-row-exit" : ""}>
                  <OrderProductLineCard
                    testId={`cart-line-${line.product_sku}`}
                    productName={line.product_name}
                    sku={line.product_sku}
                    productCode={line.product_code}
                    slug={line.slug}
                    imageUrl={line.image_url}
                    photoStatus={line.photo_status}
                    category={line.category}
                    brandName={line.brand_name}
                    packSpec={line.pack_spec}
                    variantName={line.variant_name}
                    unitLabel={line.unit_label}
                    specifications={line.specifications}
                    quantity={line.quantity}
                    quantityLabel={line.quantity_label_vi}
                    baseQuantityLabel={line.base_quantity_label_vi}
                    priceMissing={line.price_status === "MISSING"}
                    unitPriceVnd={line.unit_price_vnd}
                    originalUnitPriceVnd={line.original_unit_price_vnd}
                    promoDiscountPct={line.promo_discount_pct}
                    lineTotalVnd={line.line_subtotal_vnd}
                    tone={cardTone}
                    selected={isSelected}
                    showQuantityOverlay={false}
                    leadingSlot={
                      <label
                        className="flex h-8 w-8 cursor-pointer items-center justify-center rounded-lg hover:bg-[#E9F7EE]"
                        title={isSelected ? "Bỏ chọn thanh toán sản phẩm này" : "Chọn thanh toán sản phẩm này"}
                      >
                        <input
                          type="checkbox"
                          data-testid={`cart-select-${line.product_sku}`}
                          aria-label={`Chọn thanh toán ${line.product_name}`}
                          checked={isSelected}
                          onChange={() => toggleCartItemSelection(line.item_id)}
                          className="h-5 w-5 cursor-pointer rounded border-[#9FC5AE] accent-[#15803D] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#15803D]"
                        />
                      </label>
                    }
                    badgeSlot={
                      line.price_changed && line.previous_unit_price_vnd !== null ? (
                        <span className="inline-flex items-center gap-1 rounded-full bg-[#FFFBEB] px-2 py-0.5 text-[11px] font-medium text-[#B45309]">
                          Giá đổi từ <span className="line-through tabular-nums">{formatVnd(line.previous_unit_price_vnd)}</span>
                        </span>
                      ) : null
                    }
                    footerSlot={
                      <div className="flex flex-wrap items-center justify-between gap-3">
                        <div className="min-w-0 flex-1 space-y-1">
                          {!line.is_available ? (
                            <p className="text-xs font-semibold text-[#B91C1C]">
                              {line.unavailable_reason_vi ?? "Sản phẩm hiện không thể đặt mua."}
                            </p>
                          ) : typeof line.available_qty_at_selected_store === "number" ? (
                            <>
                              <p
                                className={`text-xs font-semibold ${
                                  line.can_fulfill_in_stock
                                    ? "text-[#15803D]"
                                    : line.available_qty_at_selected_store === 0
                                      ? "text-[#B91C1C]"
                                      : "text-[#B45309]"
                                }`}
                              >
                                {line.can_fulfill_in_stock
                                  ? `Sẵn ${maxSellableUnits} ${sellingUnit} tại chi nhánh đã chọn`
                                  : maxSellableUnits
                                    ? `Chi nhánh đã chọn chỉ còn ${maxSellableUnits} ${sellingUnit}`
                                    : "Đã hết hàng tại chi nhánh đang chọn"}
                              </p>
                              {isShortAtStore ? (
                                <div className="flex flex-wrap items-center gap-2 pt-0.5 text-[11px]">
                                  {maxSellableUnits !== null && maxSellableUnits >= minQ && maxSellableUnits < line.quantity ? (
                                    <button
                                      type="button"
                                      disabled={isBusy}
                                      onClick={() => void updateQty(line, maxSellableUnits)}
                                      className="rounded-lg border border-[#F59E0B] bg-[#FFFBEB] px-2.5 py-0.5 font-semibold text-[#92400E] hover:bg-[#FEF3C7]"
                                    >
                                      Giảm về {maxSellableUnits} {sellingUnit}
                                    </button>
                                  ) : null}
                                  {transferStore ? (
                                    <button
                                      type="button"
                                      onClick={() => setSelectedLocationId(transferStore.location_id)}
                                      className="rounded-lg border border-[#B7E4C7] bg-[#E9F7EE] px-2.5 py-0.5 font-semibold text-[#15803D] hover:bg-[#DCFCE7]"
                                    >
                                      Đổi sang {transferStore.location_name} (còn hàng)
                                    </button>
                                  ) : line.can_transfer_from_branch ? (
                                    <span className="font-medium text-[#1D4ED8]">
                                      Gợi ý: Còn hàng tại {line.can_transfer_from_branch}
                                    </span>
                                  ) : line.allow_preorder ? (
                                    <span className="font-medium text-[#B45309]">
                                      Có thể đặt trước theo lịch hẹn ở bước tiếp theo
                                    </span>
                                  ) : null}
                                </div>
                              ) : null}
                            </>
                          ) : null}
                        </div>

                        <div className="flex items-center gap-2">
                          <div className="inline-flex h-9 items-center rounded-xl border border-[#C7DDD0] bg-white">
                            <button
                              type="button"
                              aria-label="Giảm số lượng"
                              disabled={isBusy || line.quantity <= minQ}
                              onClick={() => void updateQty(line, line.quantity - stepQ)}
                              className="flex h-full w-9 items-center justify-center rounded-l-xl text-[#0E2419] hover:bg-[#EFF8F2] active:scale-[0.96] disabled:opacity-40"
                            >
                              <Minus className="h-3.5 w-3.5" aria-hidden="true" />
                            </button>
                            <input
                              type="number"
                              aria-label={`Số lượng ${line.product_name}`}
                              min={minQ}
                              max={maxQ}
                              step={stepQ}
                              value={line.quantity}
                              disabled={isBusy}
                              onChange={(e) => {
                                const raw = Number(e.target.value);
                                if (Number.isFinite(raw)) void updateQty(line, Math.round(raw));
                              }}
                              className="h-full w-12 border-x border-[#E3EDE7] text-center text-base font-semibold tabular-nums text-[#0E2419] focus:outline-none sm:text-xs"
                            />
                            <button
                              type="button"
                              aria-label="Tăng số lượng"
                              disabled={isBusy || line.quantity + stepQ > maxQ}
                              onClick={() => void updateQty(line, line.quantity + stepQ)}
                              className="flex h-full w-9 items-center justify-center rounded-r-xl text-[#0E2419] hover:bg-[#EFF8F2] active:scale-[0.96] disabled:opacity-40"
                            >
                              <Plus className="h-3.5 w-3.5" aria-hidden="true" />
                            </button>
                          </div>
                          <button
                            type="button"
                            disabled={isBusy || isRemoving}
                            aria-label={`Xóa ${line.product_name}`}
                            onClick={() => removeItem(line)}
                            className="rounded-lg p-2 text-[#5D7367] hover:bg-[#FEF2F2] hover:text-[#B91C1C] active:scale-[0.96] disabled:opacity-40"
                          >
                            <Trash2 className="h-4 w-4" aria-hidden="true" />
                          </button>
                        </div>
                      </div>
                    }
                  />
                </div>
              );
            })}
          </div>

          <aside className="h-fit space-y-4 rounded-2xl border border-[#E3EDE7] bg-white p-5 lg:sticky lg:top-24">
            <ThresholdProgressBar
              compact
              testId="cart-threshold-bar"
              subtotalVnd={selectedSubtotalVnd}
              cartSkus={selectedLines.map((l) => l.product_sku)}
              locationId={effectiveRecLocation}
              onApplyVoucherCode={(code) => {
                setPickedVoucherCode(code);
                if (customer) {
                  void sfFetch<CartView>("cart/meta", {
                    method: "PATCH",
                    body: JSON.stringify({ applied_coupon_code: code }),
                  }).then((updated) => {
                    setServerCartLocal(updated);
                    syncServerCart(updated);
                  }).catch(() => {});
                }
              }}
            />

            <h2 className="text-base font-extrabold text-[#0E2419]">Tóm tắt thanh toán</h2>
            <dl className="mt-3 space-y-2 text-sm">
              <div className="flex justify-between">
                <dt className="text-[#3E5649]">Sản phẩm đã chọn</dt>
                <dd data-testid="cart-selected-count" className="font-semibold tabular-nums text-[#0E2419]">
                  {selectedLines.length} / {cart.items.length} mặt hàng ({selectedTotalQty} đơn vị)
                </dd>
              </div>
              <div className="flex justify-between border-t border-[#E3EDE7] pt-2.5 text-base font-extrabold">
                <dt className="text-[#0E2419]">Tạm tính đã chọn</dt>
                <dd className="text-[#0B5329]">
                  <AnimatedVndCounter value={selectedSubtotalVnd} testId="cart-selected-subtotal" />
                </dd>
              </div>
            </dl>
            <p className="mt-2.5 text-xs leading-relaxed text-[#5D7367]">
              Chỉ những sản phẩm bạn tích chọn mới được đưa sang bước thanh toán; các sản phẩm chưa chọn vẫn được giữ lại trong giỏ hàng.
            </p>
            {selectedLines.length === 0 ? (
              <p className="mt-2 rounded-xl border border-[#FDE68A] bg-[#FFFBEB] px-3 py-2 text-xs font-semibold text-[#92400E]">
                Vui lòng tích chọn ít nhất 1 sản phẩm trong giỏ để tiến hành đặt hàng.
              </p>
            ) : null}
            {hasHardOutOfStock ? (
              <p className="mt-2 rounded-xl border border-[#FECACA] bg-[#FEF2F2] px-3 py-2 text-xs font-semibold text-[#B91C1C]">
                Vui lòng giảm số lượng, bỏ chọn sản phẩm đã hết hàng hoặc chọn cơ sở khác trước khi thanh toán.
              </p>
            ) : null}
            <Link
              href={checkoutHref}
              data-testid="cart-proceed-checkout"
              aria-disabled={
                selectedLines.length === 0 ||
                hasUnavailable ||
                hasHardOutOfStock ||
                Boolean(cart.selected_location_inactive)
              }
              className={`mt-4 inline-flex min-h-[44px] w-full items-center justify-center gap-2 rounded-full text-sm font-bold text-white transition active:scale-[0.98] ${
                selectedLines.length === 0 ||
                hasUnavailable ||
                hasHardOutOfStock ||
                cart.selected_location_inactive
                  ? "pointer-events-none bg-[#8BA396]"
                  : "bg-[#15803D] hover:bg-[#126B32]"
              }`}
            >
              {customer
                ? `Tiến hành đặt hàng (${selectedLines.length})`
                : `Đăng nhập để đặt hàng (${selectedLines.length})`}
              <ArrowRight className="h-4 w-4" aria-hidden="true" />
            </Link>

            <div id="cart-voucher-section" className="scroll-mt-24 border-t border-[#E3EDE7] pt-3">
              <VoucherWallet
                testId="cart-voucher-wallet"
                layout="stack"
                subtotalVnd={selectedSubtotalVnd}
                locationId={effectiveRecLocation}
                appliedCode={effectiveCouponCode}
                onApplyCode={(code) => {
                  setPickedVoucherCode(code);
                  if (customer) {
                    void sfFetch<CartView>("cart/meta", {
                      method: "PATCH",
                      body: JSON.stringify({ applied_coupon_code: code }),
                    }).then((updated) => {
                      setServerCartLocal(updated);
                      syncServerCart(updated);
                    }).catch(() => {});
                  }
                }}
                onRemoveCode={() => {
                  setPickedVoucherCode("");
                  if (customer) {
                    void sfFetch<CartView>("cart/meta", {
                      method: "PATCH",
                      body: JSON.stringify({ applied_coupon_code: "" }),
                    }).then((updated) => {
                      setServerCartLocal(updated);
                      syncServerCart(updated);
                    }).catch(() => {});
                  }
                }}
              />
            </div>
          </aside>
        </div>
      )}

      {cart.items.length > 0 ? (
        <RecommendationShelf
          mode="cart"
          testId="cart-recommendations-section"
          title="Gợi ý mua thêm cho giỏ hàng của bạn"
          subtitle="Sản phẩm thêm kèm sẽ được tự động tích chọn sẵn để thanh toán cùng đơn hàng này"
          items={currentRecSig ? cartRecs : []}
          loading={cartRecsLoading}
          onItemAdded={async ({ itemId, cart: updatedCart }) => {
            if (typeof itemId === "number" && itemId > 0) {
              setUnselectedCartItemIds(unselectedCartItemIds.filter((id) => id !== itemId));
            }
            if (customer && updatedCart) {
              setServerCartLocal(updatedCart);
              syncServerCart(updatedCart);
            }
            setCompanionNotice("Đã thêm sản phẩm mua kèm và tích chọn sẵn để thanh toán cùng đơn.");
          }}
        />
      ) : null}

      {/* Mobile Sticky Cart Checkout Bar (Shopee/GrabMart style) */}
      {!loading && cart.items.length > 0 ? (
        <div
          data-testid="cart-mobile-sticky-bar"
          className="fixed inset-x-0 bottom-0 z-30 border-t border-[#DCECE2] bg-white/98 shadow-[0_-10px_28px_rgba(14,36,25,0.09)] backdrop-blur-md md:hidden"
        >
          <div className="flex items-center justify-between gap-2 border-b border-[#EDF4EF] px-3.5 py-1.5 text-xs">
            <span className="inline-flex min-w-0 items-center gap-1.5 truncate font-semibold text-[#0B5329]">
              <Ticket className="h-3.5 w-3.5 shrink-0 text-[#15803D]" aria-hidden="true" />
              <span className="truncate">
                {effectiveCouponCode ? `Đã chọn mã: ${effectiveCouponCode}` : "Mã ưu đãi cửa hàng"}
              </span>
            </span>
            <button
              type="button"
              onClick={() => {
                document
                  .getElementById("cart-voucher-section")
                  ?.scrollIntoView({ behavior: "smooth", block: "center" });
              }}
              className="shrink-0 font-bold text-[#15803D]"
            >
              {effectiveCouponCode ? "Đổi mã ▸" : "Chọn / Nhập mã ▸"}
            </button>
          </div>
          <div className="flex items-center justify-between gap-2 px-3.5 pt-2 pb-[calc(0.625rem+env(safe-area-inset-bottom))]">
            <label className="inline-flex min-h-[40px] shrink-0 cursor-pointer items-center gap-1.5 text-xs font-bold text-[#0E2419]">
              <input
                type="checkbox"
                checked={allSelected}
                onChange={() => selectAllCartItems(!allSelected)}
                className="h-4.5 w-4.5 cursor-pointer rounded border-[#9FC5AE] accent-[#15803D]"
              />
              <span>Tất cả</span>
            </label>
            <div className="min-w-0 flex-1 text-right">
              <p className="text-[10.5px] font-medium text-[#5D7367]">Tạm tính đã chọn</p>
              <p className="truncate text-sm font-extrabold tabular-nums text-[#0B5329]">
                {formatVnd(selectedSubtotalVnd)}
              </p>
            </div>
            <Link
              href={checkoutHref}
              aria-disabled={
                selectedLines.length === 0 ||
                hasUnavailable ||
                hasHardOutOfStock ||
                Boolean(cart.selected_location_inactive)
              }
              className={`inline-flex min-h-[42px] shrink-0 items-center justify-center gap-1 rounded-full px-4 text-xs font-extrabold text-white transition active:scale-[0.97] ${
                selectedLines.length === 0 ||
                hasUnavailable ||
                hasHardOutOfStock ||
                cart.selected_location_inactive
                  ? "pointer-events-none bg-[#8BA396]"
                  : "bg-[#15803D] hover:bg-[#126B32]"
              }`}
            >
              <span>
                {customer
                  ? `Mua hàng (${selectedLines.length})`
                  : `Đăng nhập (${selectedLines.length})`}
              </span>
              <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
            </Link>
          </div>
        </div>
      ) : null}
    </div>
  );
}
