"use client";

import Link from "next/link";
import { usePathname, useSearchParams } from "next/navigation";
import {
  Suspense,
  useEffect,
  useMemo,
  useRef,
  useState,
  type MouseEvent as ReactMouseEvent,
  type ReactNode,
} from "react";
import {
  AlertCircle,
  CheckCircle2,
  ChevronDown,
  ClipboardList,
  Clock,
  Flame,
  Headphones,
  Heart,
  Home,
  LayoutGrid,
  Menu,
  PackagePlus,
  ShieldCheck,
  Store,
  Ticket,
  Truck,
  User,
  X,
} from "lucide-react";
import { buildCategoryUrl, formatVnd } from "@/lib/api";
import { prefersReducedMotion } from "@/lib/glow-sprites";
import { SPLASH_LAYER_ID } from "@/lib/liquid-splash";
import { setLixiStageOpen } from "@/lib/tet-lixi";
import { estimatePickupReady } from "@/lib/pickup-time";
import { CATEGORY_GROUPS, getCategoryVisual } from "./category-illustrations";
import { AmbientPageBackdrop } from "./ambient-page-backdrop";
import { BranchSelector } from "./branch-selector";
import { BottomNavCartButton, HeaderCartButton } from "./cart-target-button";
import { ConciergeWidget } from "./concierge-widget";
import { CountBadge } from "./count-badge";
import { InstantSearchBar } from "./instant-search-bar";
import { Festive3DControlBar, FestiveControlPanel, FestiveMobileMenu } from "./festive-atmosphere-control";
import { FestiveAtmosphereLayers } from "./festive-atmosphere-layers";
import { LivePromoTicker, isShoppingPath } from "./live-promo-ticker";
import { MiniCartDrawer } from "./mini-cart-drawer";
import { RouteTransitionBar } from "./route-progress-bar";
import { SmartPromoNudge } from "./smart-promo-nudge";
import { SiteTet3DGarland } from "./site-tet-3d-garland";
import { StorefrontBrandMark } from "./storefront-brand-mark";
import { useStorefront } from "./storefront-provider";
import { useMinuteClock } from "./use-minute-clock";

function ActiveCategoryBridge({
  onCategoryChange,
}: {
  onCategoryChange: (cat: string) => void;
}) {
  const searchParams = useSearchParams();
  const cat = searchParams.get("category") ?? "";
  useEffect(() => {
    onCategoryChange(cat);
  }, [cat, onCategoryChange]);
  return null;
}

export function SiteShell({ children }: { children: ReactNode }) {
  const pathname = usePathname();
  const {
    customer,
    cskhUnreadCount,
    ordersAwaitingActionCount,
    wishlistSkus,
    stores,
    categories,
    selectedStore,
    toast,
    clearToast,
  } = useStorefront();

  const [menuOpen, setMenuOpen] = useState(false);
  const [megaOpen, setMegaOpen] = useState(false);
  const [mobileHeaderCompact, setMobileHeaderCompact] = useState(false);
  const [activeCategory, setActiveCategory] = useState("");
  const megaRef = useRef<HTMLDivElement | null>(null);
  const lastScrollYRef = useRef(0);

  const wishlistCount = wishlistSkus.length;
  const now = useMinuteClock();
  const isHome = pathname === "/";

  function handleHomeNavClick(e: ReactMouseEvent<HTMLAnchorElement>) {
    setMenuOpen(false);
    setMegaOpen(false);
    if (e.button !== 0 || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return;
    if (!isHome) return;
    e.preventDefault();
    window.scrollTo({ top: 0, left: 0, behavior: prefersReducedMotion() ? "instant" : "smooth" });
  }

  const groupedCategories = useMemo(() => {
    const map = new Map<string, typeof categories>();
    for (const grp of CATEGORY_GROUPS) map.set(grp, []);
    for (const cat of categories) {
      const vis = getCategoryVisual(cat.name);
      const list = map.get(vis.group) ?? [];
      list.push(cat);
      map.set(vis.group, list);
    }
    return CATEGORY_GROUPS.map((grp) => ({
      group: grp,
      items: map.get(grp) ?? [],
    })).filter((g) => g.items.length > 0);
  }, [categories]);

  useEffect(() => {
    if (!megaOpen) return;
    function onOutside(e: MouseEvent) {
      if (megaRef.current && !megaRef.current.contains(e.target as Node)) {
        setMegaOpen(false);
      }
    }
    function onEsc(e: KeyboardEvent) {
      if (e.key === "Escape") setMegaOpen(false);
    }
    document.addEventListener("mousedown", onOutside);
    document.addEventListener("keydown", onEsc);
    return () => {
      document.removeEventListener("mousedown", onOutside);
      document.removeEventListener("keydown", onEsc);
    };
  }, [megaOpen]);

  useEffect(() => {
    if (!menuOpen) return;
    const prevOverflow = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    function onEsc(e: KeyboardEvent) {
      if (e.key === "Escape") setMenuOpen(false);
    }
    document.addEventListener("keydown", onEsc);
    return () => {
      document.body.style.overflow = prevOverflow;
      document.removeEventListener("keydown", onEsc);
    };
  }, [menuOpen]);

  // Smart Compact-on-Scroll on Mobile (< 768px): collapse secondary branch row smoothly past 120px
  useEffect(() => {
    let ticking = false;
    lastScrollYRef.current = typeof window !== "undefined" ? window.scrollY : 0;
    const onScroll = () => {
      if (ticking) return;
      ticking = true;
      window.requestAnimationFrame(() => {
        ticking = false;
        const y = window.scrollY;
        const delta = y - lastScrollYRef.current;
        lastScrollYRef.current = y;
        if (window.innerWidth >= 768) {
          setMobileHeaderCompact(false);
          return;
        }
        if (y <= 48) {
          setMobileHeaderCompact(false);
        } else if (y > 120 && delta > 6) {
          setMobileHeaderCompact(true);
        } else if (delta < -24) {
          setMobileHeaderCompact(false);
        }
      });
    };
    window.addEventListener("scroll", onScroll, { passive: true });
    return () => window.removeEventListener("scroll", onScroll);
  }, []);

  const freeRadiusKm = useMemo(() => {
    const meters = selectedStore?.shipping_free_radius_m ?? stores[0]?.shipping_free_radius_m ?? 3000;
    return Number((meters / 1000).toFixed(2));
  }, [selectedStore, stores]);

  const topInfoText = useMemo(() => {
    if (!selectedStore) {
      return `Giao miễn phí ≤ ${freeRadiusKm} km · Tồn kho theo chi nhánh`;
    }
    if (selectedStore.delivery_enabled && selectedStore.free_shipping_threshold_vnd != null) {
      return `Miễn phí giao từ ${formatVnd(selectedStore.free_shipping_threshold_vnd)} · ${selectedStore.location_name}`;
    }
    if (selectedStore.pickup_enabled) {
      if (!now) {
        return `Nhận quầy sau ${selectedStore.prep_time_minutes} phút · Giao miễn phí ≤ ${freeRadiusKm} km`;
      }
      const est = estimatePickupReady(selectedStore, now);
      return est.kind === "PAUSED"
        ? `${selectedStore.location_name} tạm ngưng nhận đơn`
        : `${est.label} · Giao miễn phí ≤ ${freeRadiusKm} km`;
    }
    return `Phục vụ tại ${selectedStore.location_name}`;
  }, [selectedStore, now, freeRadiusKm]);

  const hideBottomNav =
    pathname === "/cart" ||
    pathname === "/checkout" ||
    (pathname.startsWith("/products/") && pathname !== "/products");

  const showMobileQuickPills: boolean =
    pathname === "/" ||
    pathname === "/products" ||
    pathname === "/sale" ||
    pathname === "/vouchers" ||
    pathname === "/combos" ||
    pathname === "/wishlist" ||
    pathname === "/stores";

  const desktopQuickCategories = categories.slice(0, 5);

  return (
    <>
    <AmbientPageBackdrop />
    <div className="sf-page relative z-10 flex min-h-screen flex-col text-[#0E2419]">
      <Suspense fallback={null}>
        <ActiveCategoryBridge onCategoryChange={setActiveCategory} />
      </Suspense>

      <header className="sticky top-0 z-40 border-b border-[#E3EDE7] bg-white shadow-[0_2px_10px_rgba(14,36,25,0.03)]">
        <Suspense fallback={null}>
          <RouteTransitionBar />
        </Suspense>
        {/* Tier A: Thin Top Info Strip (Desktop only) */}
        <div className="hidden bg-[#0E6B38] text-[12px] text-white md:block">
          <div className="mx-auto flex h-8 max-w-[1440px] items-center justify-between gap-4 px-4 sm:px-6">
            <p className="flex min-w-0 items-center gap-1.5 truncate font-medium">
              <Truck className="h-3.5 w-3.5 shrink-0 text-[#BBF7D0]" aria-hidden="true" />
              <span className="truncate">{topInfoText}</span>
            </p>
            <div className="flex shrink-0 items-center gap-3 text-[11.5px] text-[#ECFDF5]">
              {selectedStore ? (
                <span className="inline-flex items-center gap-1 border-r border-white/25 pr-3 tabular-nums">
                  <Clock className="h-3 w-3 text-[#BBF7D0]" aria-hidden="true" />
                  Mở cửa {selectedStore.open_time_hhmm} – {selectedStore.close_time_hhmm}
                </span>
              ) : null}
              <span className="inline-flex items-center gap-1 border-r border-white/25 pr-3">
                <ShieldCheck className="h-3 w-3 text-[#BBF7D0]" aria-hidden="true" />
                Chuyển khoản QR
              </span>
              <Link
                href="/support"
                data-testid="sf-header-support-link"
                aria-label={
                  cskhUnreadCount > 0
                    ? `Hỗ trợ khách hàng (${cskhUnreadCount} tin nhắn chưa đọc)`
                    : "Hỗ trợ khách hàng"
                }
                className="inline-flex items-center gap-1.5 transition hover:text-white"
              >
                <Headphones className="h-3 w-3 text-[#BBF7D0]" aria-hidden="true" />
                <span>Hỗ trợ khách hàng</span>
                {cskhUnreadCount > 0 ? (
                  <CountBadge
                    count={cskhUnreadCount}
                    label="tin nhắn hỗ trợ chưa đọc"
                    size="xs"
                    decorative
                    testId="sf-header-support-unread-badge"
                  />
                ) : null}
              </Link>
              <Festive3DControlBar />
            </div>
          </div>
        </div>

        {/* Tier B: Main Header Row */}
        <div className="mx-auto flex max-w-[1440px] items-center gap-1.5 px-3 py-2 sm:gap-2.5 sm:px-6 md:py-2.5 lg:gap-5">
          <Link
            href="/"
            aria-label="Cửa Hàng Trực Tuyến — về trang chủ"
            data-testid="sf-logo-home-link"
            onClick={handleHomeNavClick}
            className="flex min-w-0 shrink items-center gap-2 rounded-xl tracking-tight text-[#0E2419] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#15803D] focus-visible:ring-offset-2 sm:gap-2.5 md:shrink-0"
          >
            <StorefrontBrandMark className="h-7 w-7 shrink-0 sm:h-9 sm:w-9" />
            <div className="min-w-0 leading-tight">
              <span className="block truncate text-[13.5px] font-extrabold text-[#0B5329] min-[390px]:text-sm sm:text-[16px]">
                Cửa Hàng Trực Tuyến
              </span>
              <span className="hidden text-[11px] font-medium text-[#5D7367] lg:block">
                Hàng thiết yếu mỗi ngày
              </span>
            </div>
          </Link>

          {/* Desktop Instant Search */}
          <div className="hidden min-w-0 flex-1 md:block md:max-w-[540px] lg:max-w-[600px]">
            <InstantSearchBar />
          </div>

          <div className="ml-auto flex shrink-0 items-center gap-1.5 sm:gap-2">
            {/* Desktop Branch Selector (xl+) */}
            {stores.length > 0 ? (
              <BranchSelector variant="desktop" className="hidden xl:block" />
            ) : null}

            {/* Desktop Wishlist Button */}
            <Link
              href="/wishlist"
              aria-label={`Sản phẩm yêu thích (${wishlistCount} sản phẩm)`}
              className={`relative hidden h-9 items-center justify-center rounded-full border px-2.5 transition md:inline-flex ${
                pathname === "/wishlist"
                  ? "border-[#15803D] bg-[#E9F7EE] text-[#15803D]"
                  : "border-[#E3EDE7] bg-white text-[#2E4638] hover:border-[#B7E4C7] hover:bg-[#F2F8F4] hover:text-[#15803D]"
              }`}
            >
              <Heart
                className={`h-4 w-4 ${wishlistCount > 0 ? "fill-[#DC2626] text-[#DC2626]" : ""}`}
                aria-hidden="true"
              />
              {wishlistCount > 0 ? (
                <span className="ml-1 inline-flex min-w-[18px] items-center justify-center rounded-full bg-[#DC2626] px-1 py-0.5 text-[10px] font-bold leading-none text-white tabular-nums">
                  {wishlistCount}
                </span>
              ) : null}
            </Link>

            {/* Cart button: opens the mini cart and catches the items that fly in */}
            <HeaderCartButton />

            {/* Account Pill */}
            <Link
              href={customer ? "/account" : "/login"}
              className="hidden h-9 items-center gap-1.5 rounded-full border border-[#B7E4C7] bg-[#E9F7EE] px-3.5 text-xs font-semibold text-[#0E6B38] transition hover:border-[#15803D] hover:bg-[#15803D] hover:text-white md:inline-flex"
            >
              <User className="h-3.5 w-3.5" aria-hidden="true" />
              <span className="max-w-[115px] truncate">
                {customer ? customer.full_name : "Đăng nhập"}
              </span>
            </Link>

            {/* Mobile Home shortcut on pages without the bottom navigation (cart, checkout, product detail) */}
            {hideBottomNav ? (
              <Link
                href="/"
                aria-label="Về trang chủ"
                title="Trang chủ"
                data-testid="sf-mobile-header-home-link"
                onClick={handleHomeNavClick}
                className="inline-flex h-9 w-9 shrink-0 items-center justify-center rounded-full border border-[#D5E8DC] bg-[#F7FAF8] text-[#0B5329] transition hover:bg-[#E9F7EE] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#15803D] min-[390px]:h-10 min-[390px]:w-10 md:hidden"
              >
                <Home className="h-4.5 w-4.5" aria-hidden="true" />
              </Link>
            ) : null}

            {/* Mobile Menu / Category Drawer Button */}
            <button
              type="button"
              data-testid="mobile-menu-trigger"
              aria-label="Mở danh mục"
              aria-expanded={menuOpen}
              onClick={() => setMenuOpen((v) => !v)}
              className="relative inline-flex h-9 w-9 shrink-0 items-center justify-center rounded-full border border-[#D5E8DC] bg-[#F7FAF8] text-[#0B5329] transition hover:bg-[#E9F7EE] min-[390px]:h-10 min-[390px]:w-10 md:hidden"
            >
              <Menu className="h-5 w-5" aria-hidden="true" />
              {cskhUnreadCount > 0 || ordersAwaitingActionCount > 0 ? (
                <CountBadge
                  count={cskhUnreadCount > 0 ? cskhUnreadCount : ordersAwaitingActionCount}
                  label={
                    cskhUnreadCount > 0
                      ? "tin nhắn hỗ trợ chưa đọc"
                      : "đơn hàng cần xác nhận hoặc thanh toán"
                  }
                  size="xs"
                  decorative
                  testId="sf-mobile-menu-badge"
                  className="absolute -right-0.5 -top-0.5 ring-2 ring-white"
                />
              ) : null}
            </button>
          </div>
        </div>

        {/* Mobile Search + Smart Collapsible Branch Bar */}
        <div className="border-t border-[#EDF4EF] bg-white px-3 pb-2 pt-1.5 sm:px-4 md:hidden">
          <InstantSearchBar placeholder="Tìm gạo thơm, sữa tươi, đồ dùng…" />
          <div
            data-testid="sf-mobile-collapsible-branch-bar"
            data-compact={mobileHeaderCompact ? "true" : "false"}
            className={`grid transition-[grid-template-rows,opacity,margin] duration-200 ease-out ${
              mobileHeaderCompact
                ? "mt-0 grid-rows-[0fr] opacity-0 pointer-events-none"
                : "mt-1.5 grid-rows-[1fr] opacity-100"
            }`}
          >
            <div className="overflow-hidden">
              <div className="flex h-8 items-center justify-between gap-1.5 text-xs">
                {stores.length > 0 ? (
                  <BranchSelector variant="mobile" className="min-w-0 flex-1" />
                ) : (
                  <span aria-hidden="true" className="h-8 min-w-0 flex-1 rounded-full bg-[#F1F6F3]" />
                )}
                {selectedStore ? (
                  <span
                    className={`inline-flex shrink-0 items-center gap-1 rounded-full px-2 py-1 text-[10.5px] font-semibold ${
                      selectedStore.accepting_new_orders
                        ? "bg-[#E9F7EE] text-[#15803D]"
                        : "bg-[#F1F6F3] text-[#5D7367]"
                    }`}
                  >
                    <span
                      aria-hidden="true"
                      className={`h-1.5 w-1.5 rounded-full ${
                        selectedStore.accepting_new_orders ? "bg-[#16A34A]" : "bg-[#64748B]"
                      }`}
                    />
                    {selectedStore.accepting_new_orders ? "Nhận đơn" : "Tạm ngưng"}
                  </span>
                ) : null}
                <FestiveMobileMenu />
              </div>
            </div>
          </div>
        </div>

        {/* Tier C: Desktop Category Bar + Mega-Dropdown */}
        <div ref={megaRef} className="relative hidden border-t border-[#EDF4EF] bg-white md:block">
          <div className="mx-auto flex h-11 max-w-[1440px] items-center justify-between gap-2.5 px-4 sm:px-6 lg:gap-3">
            <div className="flex min-w-0 flex-1 items-center gap-1.5 overflow-x-auto [scrollbar-width:none] [&::-webkit-scrollbar]:hidden lg:gap-2 lg:overflow-visible">
              <button
                type="button"
                aria-expanded={megaOpen}
                aria-haspopup="true"
                onClick={() => setMegaOpen((v) => !v)}
                className="inline-flex h-8 shrink-0 items-center gap-1.5 rounded-full bg-[#15803D] px-3 text-xs font-semibold text-white transition hover:bg-[#126B32] lg:px-3.5"
              >
                <LayoutGrid className="h-3.5 w-3.5" aria-hidden="true" />
                <span>Danh mục</span>
                <ChevronDown
                  className={`h-3.5 w-3.5 transition-transform ${megaOpen ? "rotate-180" : ""}`}
                  aria-hidden="true"
                />
              </button>

              <Link
                href="/"
                data-testid="sf-header-home-link"
                aria-current={pathname === "/" ? "page" : undefined}
                onClick={handleHomeNavClick}
                className={`hidden h-8 shrink-0 items-center gap-1.5 whitespace-nowrap rounded-full border px-3 text-[12.5px] transition focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#15803D] focus-visible:ring-offset-1 lg:inline-flex ${
                  pathname === "/"
                    ? "border-[#B7E4C7] bg-[#E9F7EE] font-semibold text-[#15803D]"
                    : "border-transparent font-medium text-[#2E4638] hover:border-[#E3EDE7] hover:bg-[#F2F8F4] hover:text-[#15803D]"
                }`}
              >
                <Home className="h-3.5 w-3.5" aria-hidden="true" />
                <span>Trang chủ</span>
              </Link>

              <Link
                href="/sale"
                data-testid="sf-header-sale-link"
                aria-current={pathname === "/sale" ? "page" : undefined}
                onClick={() => setMegaOpen(false)}
                className={`inline-flex h-8 shrink-0 items-center gap-1 whitespace-nowrap rounded-full px-3 text-[12.5px] font-bold transition focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#C88A1E] focus-visible:ring-offset-1 ${
                  pathname === "/sale"
                    ? "bg-[#0F5D32] text-[#FEF08A] shadow-xs ring-1 ring-[#F5D076]/50"
                    : "border border-[#EBD59E] bg-[#FCF9F0] text-[#9A4E0B] hover:border-[#C88A1E] hover:bg-[#FAF1D6] dark:border-[#92400E]/55 dark:bg-[#231B0E] dark:text-[#FDE68A]"
                }`}
              >
                <Flame className="h-3.5 w-3.5 text-[#D97706]" aria-hidden="true" />
                <span>Khuyến mãi</span>
              </Link>

              <Link
                href="/vouchers"
                data-testid="sf-header-vouchers-link"
                aria-current={pathname === "/vouchers" ? "page" : undefined}
                onClick={() => setMegaOpen(false)}
                className={`inline-flex h-8 shrink-0 items-center gap-1 whitespace-nowrap rounded-full px-3 text-[12.5px] font-bold transition focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#15803D] focus-visible:ring-offset-1 ${
                  pathname === "/vouchers"
                    ? "bg-[#15803D] text-white shadow-xs"
                    : "border border-[#EBD59E] bg-[#FFFDF4] text-[#92580A] hover:border-[#15803D] hover:bg-[#E9F7EE] hover:text-[#0B5329] dark:border-[#92400E]/60 dark:bg-[#241B0B] dark:text-[#FDE68A]"
                }`}
              >
                <Ticket className="h-3.5 w-3.5" aria-hidden="true" />
                <span>Kho Voucher</span>
              </Link>

              <Link
                href="/combos"
                data-testid="sf-header-combos-link"
                aria-current={pathname === "/combos" || pathname.startsWith("/combos/") ? "page" : undefined}
                onClick={() => setMegaOpen(false)}
                className={`inline-flex h-8 shrink-0 items-center gap-1 whitespace-nowrap rounded-full px-3 text-[12.5px] font-bold transition focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#15803D] focus-visible:ring-offset-1 ${
                  pathname === "/combos" || pathname.startsWith("/combos/")
                    ? "bg-[#15803D] text-white shadow-xs"
                    : "border border-[#B7E4C7] bg-[#F2FAF5] text-[#0E6B38] hover:border-[#15803D] hover:bg-[#15803D] hover:text-white dark:border-[#2A4D38] dark:bg-[#13241B] dark:text-[#86EFAC] dark:hover:border-[#34D399] dark:hover:bg-[#15803D] dark:hover:text-white"
                }`}
              >
                <PackagePlus className="h-3.5 w-3.5" aria-hidden="true" />
                <span>Combo</span>
              </Link>

              <nav
                aria-label="Nhóm sản phẩm chính"
                className="hidden min-w-0 flex-1 items-center gap-1 overflow-hidden lg:flex"
              >
                {desktopQuickCategories.map((cat, idx) => {
                  const vis = getCategoryVisual(cat.name);
                  const isActive = pathname === "/products" && activeCategory === cat.name;
                  return (
                    <Link
                      key={cat.name}
                      href={buildCategoryUrl(cat.name)}
                      prefetch={false}
                      title={cat.name}
                      className={`shrink-0 whitespace-nowrap rounded-full px-2.5 py-1 text-[12.5px] font-medium transition ${
                        idx >= 3 ? "hidden xl:inline-flex" : "inline-flex"
                      } ${
                        isActive
                          ? "bg-[#E9F7EE] font-semibold text-[#15803D]"
                          : "text-[#2E4638] hover:bg-[#F2F8F4] hover:text-[#15803D]"
                      }`}
                    >
                      {vis.shortLabel}
                    </Link>
                  );
                })}
              </nav>
            </div>

            <div className="flex shrink-0 items-center gap-2.5 border-l border-[#E3EDE7] pl-2.5 text-xs font-medium text-[#3E5649] lg:gap-3.5 lg:pl-3.5">
              {stores.length > 0 ? (
                <BranchSelector variant="tablet" className="max-w-[165px] lg:max-w-[195px] xl:hidden" />
              ) : null}
              <Link
                href="/orders"
                data-testid="sf-header-orders-link"
                aria-label={
                  ordersAwaitingActionCount > 0
                    ? `Đơn hàng (${ordersAwaitingActionCount} đơn cần thanh toán hoặc xác nhận)`
                    : "Đơn hàng"
                }
                className="inline-flex items-center gap-1 whitespace-nowrap transition hover:text-[#15803D]"
              >
                <ClipboardList className="h-3.5 w-3.5" aria-hidden="true" />
                <span>Đơn hàng</span>
                {ordersAwaitingActionCount > 0 ? (
                  <CountBadge
                    count={ordersAwaitingActionCount}
                    label="đơn hàng cần thanh toán hoặc xác nhận"
                    size="xs"
                    decorative
                    testId="sf-header-orders-action-badge"
                  />
                ) : null}
              </Link>
              <Link
                href="/stores"
                className="hidden items-center gap-1 whitespace-nowrap transition hover:text-[#15803D] lg:inline-flex"
              >
                <Store className="h-3.5 w-3.5" aria-hidden="true" />
                Chi nhánh
              </Link>
            </div>
          </div>

          {/* Structured 3-column Category Mega-Dropdown */}
          {megaOpen ? (
            <div
              role="region"
              aria-label="Tất cả danh mục sản phẩm"
              className="absolute inset-x-0 top-full z-50 border-b border-[#E3EDE7] bg-white shadow-[0_18px_38px_rgba(11,83,41,0.12)]"
            >
              <div className="mx-auto max-w-[1440px] px-4 py-5 sm:px-6">
                <div className="mb-3 flex items-center justify-between border-b border-[#EDF4EF] pb-2.5">
                  <p className="text-sm font-bold text-[#0B5329]">Khám phá theo nhóm hàng</p>
                  <Link
                    href="/products"
                    onClick={() => setMegaOpen(false)}
                    className="text-xs font-semibold text-[#15803D] hover:underline"
                  >
                    Xem toàn bộ sản phẩm →
                  </Link>
                </div>
                <div className="grid gap-5 md:grid-cols-3">
                  {groupedCategories.map((grp) => (
                    <div key={grp.group} className="space-y-2">
                      <p className="text-xs font-bold text-[#3E5649]">{grp.group}</p>
                      <div className="space-y-1.5">
                        {grp.items.map((cat) => {
                          const vis = getCategoryVisual(cat.name);
                          return (
                            <Link
                              key={cat.name}
                              href={buildCategoryUrl(cat.name)}
                              prefetch={false}
                              onClick={() => setMegaOpen(false)}
                              className="flex items-center justify-between gap-2.5 rounded-xl border border-[#EDF4EF] bg-[#FBFDFC] p-2 transition hover:border-[#B7E4C7] hover:bg-[#E9F7EE]/60 dark:border-[#23342B] dark:bg-[#17231D] dark:hover:border-[#3A5A48] dark:hover:bg-[#1E3127]"
                            >
                              <span className="flex min-w-0 items-center gap-2.5">
                                <span
                                  className={`flex h-9 w-9 shrink-0 items-center justify-center rounded-lg border p-0.5 ${vis.tileBg} ${vis.tileBorder}`}
                                >
                                  {vis.renderIcon("h-full w-full")}
                                </span>
                                <span className="truncate text-xs font-semibold text-[#0E2419]">
                                  {cat.name}
                                </span>
                              </span>
                              {cat.count > 0 ? (
                                <span className="shrink-0 whitespace-nowrap rounded-full bg-white px-2 py-0.5 text-[11px] font-medium text-[#5D7367] tabular-nums">
                                  {cat.count} sản phẩm
                                </span>
                              ) : null}
                            </Link>
                          );
                        })}
                      </div>
                    </div>
                  ))}
                </div>
              </div>
            </div>
          ) : null}
        </div>
        <SiteTet3DGarland roomy={isHome} hangsOverStrip={isShoppingPath(pathname)} />
      </header>

      {/* Mobile Slide-Over Category & Menu Drawer */}
      {menuOpen ? (
        <div
          className="fixed inset-0 z-50 flex md:hidden"
          role="dialog"
          aria-modal="true"
          aria-label="Danh mục và điều hướng"
        >
          <div
            className="fixed inset-0 bg-[#0E2419]/50"
            onClick={() => setMenuOpen(false)}
          />
          <div className="relative flex h-full w-[86vw] max-w-[340px] flex-col bg-white shadow-2xl">
            <div className="flex items-center justify-between border-b border-[#E3EDE7] bg-[#F7FAF8] px-4 py-3">
              <div className="flex items-center gap-2">
                <StorefrontBrandMark className="h-8 w-8" />
                <div>
                  <p className="text-sm font-extrabold text-[#0B5329]">Cửa Hàng Trực Tuyến</p>
                  <p className="text-[11px] text-[#5D7367]">
                    {selectedStore ? selectedStore.location_name : "Hàng thiết yếu mỗi ngày"}
                  </p>
                </div>
              </div>
              <button
                type="button"
                aria-label="Đóng danh mục"
                onClick={() => setMenuOpen(false)}
                className="flex h-10 w-10 items-center justify-center rounded-full border border-[#E3EDE7] bg-white text-[#3E5649] transition hover:border-[#15803D] hover:text-[#15803D]"
              >
                <X className="h-4.5 w-4.5" aria-hidden="true" />
              </button>
            </div>

            <div className="flex-1 space-y-5 overflow-y-auto px-4 py-4">
              <nav aria-label="Điều hướng chính" className="space-y-1 text-sm font-semibold">
                {[
                  { href: "/", label: "Trang chủ", icon: Home, badgeCount: 0, badgeLabel: "", linkTestId: "sf-mobile-menu-home-link", badgeTestId: "" },
                  { href: "/sale", label: "Ưu đãi & khuyến mãi", icon: Flame, badgeCount: 0, badgeLabel: "", linkTestId: "sf-mobile-sale-link", badgeTestId: "" },
                  { href: "/vouchers", label: "Kho Voucher của Shop", icon: Ticket, badgeCount: 0, badgeLabel: "", linkTestId: "sf-mobile-vouchers-link", badgeTestId: "" },
                  { href: "/combos", label: "Combo mua theo bộ", icon: PackagePlus, badgeCount: 0, badgeLabel: "", linkTestId: "sf-mobile-combos-link", badgeTestId: "" },
                  { href: "/products", label: "Tất cả sản phẩm", icon: LayoutGrid, badgeCount: 0, badgeLabel: "", linkTestId: "", badgeTestId: "" },
                  { href: "/wishlist", label: `Yêu thích (${wishlistCount})`, icon: Heart, badgeCount: 0, badgeLabel: "", linkTestId: "", badgeTestId: "" },
                  {
                    href: "/orders",
                    label: "Đơn hàng của tôi",
                    icon: ClipboardList,
                    badgeCount: ordersAwaitingActionCount,
                    badgeLabel: "đơn hàng cần thanh toán hoặc xác nhận",
                    linkTestId: "",
                    badgeTestId: "sf-mobile-orders-action-badge",
                  },
                  { href: "/stores", label: "Chi nhánh & giờ mở cửa", icon: Store, badgeCount: 0, badgeLabel: "", linkTestId: "", badgeTestId: "" },
                  {
                    href: "/support",
                    label: "Hỗ trợ khách hàng",
                    icon: Headphones,
                    badgeCount: cskhUnreadCount,
                    badgeLabel: "tin nhắn hỗ trợ chưa đọc",
                    linkTestId: "",
                    badgeTestId: "sf-mobile-support-unread-badge",
                  },
                  {
                    href: customer ? "/account" : "/login",
                    label: customer ? `Tài khoản · ${customer.full_name}` : "Đăng nhập / Đăng ký",
                    icon: User,
                    badgeCount: 0,
                    badgeLabel: "",
                    linkTestId: "",
                    badgeTestId: "",
                  },
                ].map((link) => {
                  const Icon = link.icon;
                  const isActive =
                    link.href === "/"
                      ? isHome
                      : pathname === link.href || pathname.startsWith(`${link.href}/`);
                  return (
                    <Link
                      key={link.href}
                      href={link.href}
                      data-testid={link.linkTestId || undefined}
                      aria-current={isActive ? "page" : undefined}
                      onClick={link.href === "/" ? handleHomeNavClick : () => setMenuOpen(false)}
                      className={`flex min-h-[44px] items-center justify-between gap-2 rounded-xl px-3 py-2 hover:bg-[#E9F7EE] hover:text-[#15803D] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#15803D] ${
                        isActive ? "bg-[#E9F7EE] text-[#15803D]" : "text-[#0E2419]"
                      }`}
                    >
                      <span className="flex min-w-0 items-center gap-3">
                        <Icon className="h-4 w-4 shrink-0 text-[#15803D]" aria-hidden="true" />
                        <span className="truncate">{link.label}</span>
                      </span>
                      {link.badgeCount > 0 ? (
                        <CountBadge
                          count={link.badgeCount}
                          label={link.badgeLabel}
                          size="sm"
                          testId={link.badgeTestId}
                        />
                      ) : null}
                    </Link>
                  );
                })}
              </nav>

              {groupedCategories.length > 0 ? (
                <div className="space-y-3 border-t border-[#E3EDE7] pt-4">
                  <p className="text-xs font-bold uppercase tracking-wide text-[#5D7367]">
                    Danh mục sản phẩm
                  </p>
                  {groupedCategories.map((grp) => (
                    <div key={grp.group} className="space-y-1.5">
                      <p className="text-xs font-semibold text-[#3E5649]">{grp.group}</p>
                      <div className="grid grid-cols-1 gap-1.5">
                        {grp.items.map((cat) => {
                          const vis = getCategoryVisual(cat.name);
                          return (
                            <Link
                              key={cat.name}
                              href={buildCategoryUrl(cat.name)}
                              onClick={() => setMenuOpen(false)}
                              className="flex min-h-[44px] items-center justify-between gap-2 rounded-xl border border-[#EDF4EF] bg-[#FBFDFC] px-2.5 py-2 hover:border-[#B7E4C7] hover:bg-[#E9F7EE]/60 dark:border-[#23342B] dark:bg-[#17231D] dark:hover:border-[#3A5A48] dark:hover:bg-[#1E3127]"
                            >
                              <span className="flex min-w-0 items-center gap-2.5">
                                <span
                                  className={`flex h-8 w-8 shrink-0 items-center justify-center rounded-lg border p-0.5 ${vis.tileBg} ${vis.tileBorder}`}
                                >
                                  {vis.renderIcon("h-full w-full")}
                                </span>
                                <span className="truncate text-xs font-semibold text-[#0E2419]">
                                  {cat.name}
                                </span>
                              </span>
                              {cat.count > 0 ? (
                                <span className="shrink-0 text-[11px] font-medium text-[#5D7367] tabular-nums">
                                  {cat.count}
                                </span>
                              ) : null}
                            </Link>
                          );
                        })}
                      </div>
                    </div>
                  ))}
                </div>
              ) : null}

              <div className="space-y-2 rounded-2xl border border-[#F3DCC0] bg-white p-3">
                <p className="text-xs font-bold text-[#7F1D1D]">Không khí lễ hội &amp; âm thanh</p>
                <FestiveControlPanel onAction={() => setMenuOpen(false)} />
              </div>
            </div>
          </div>
        </div>
      ) : null}

      <LivePromoTicker />

      {/* Mobile Quick-Access Pill Rail: 1-tap shortcuts right above the fold without bloating sticky scroll height */}
      {showMobileQuickPills ? (
        <nav
          aria-label="Lối tắt mua sắm nhanh"
          data-testid="sf-mobile-quick-pill-rail"
          className="border-b border-[#E6EFE9] bg-white/95 md:hidden"
        >
          <div className="no-scrollbar flex items-center gap-1.5 overflow-x-auto px-3 py-2 sm:px-4">
            <button
              type="button"
              data-testid="sf-open-lixi-pill"
              onClick={() => setLixiStageOpen(true)}
              className="inline-flex min-h-[34px] shrink-0 items-center gap-1.5 whitespace-nowrap rounded-full border border-[#F3C766] bg-gradient-to-r from-[#C8102E] to-[#991B1B] px-3 text-xs font-bold text-[#FFEEB0] transition active:scale-[0.97] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#B91C1C] focus-visible:ring-offset-1"
            >
              <span aria-hidden="true">🧧</span>
              <span>Hái Lộc 3D</span>
            </button>
            <Link
              href="/sale"
              aria-current={pathname === "/sale" ? "page" : undefined}
              className={`inline-flex min-h-[34px] shrink-0 items-center gap-1.5 whitespace-nowrap rounded-full border px-3 text-xs font-bold transition active:scale-[0.97] ${
                pathname === "/sale"
                  ? "border-[#0F5D32] bg-[#0F5D32] text-[#FEF08A]"
                  : "border-[#EBD59E] bg-[#FFFBEB] text-[#9A4E0B]"
              }`}
            >
              <Flame className="h-3.5 w-3.5 text-[#D97706]" aria-hidden="true" />
              <span>Khuyến mãi</span>
            </Link>
            <Link
              href="/vouchers"
              aria-current={pathname === "/vouchers" ? "page" : undefined}
              className={`inline-flex min-h-[34px] shrink-0 items-center gap-1.5 whitespace-nowrap rounded-full border px-3 text-xs font-bold transition active:scale-[0.97] ${
                pathname === "/vouchers"
                  ? "border-[#15803D] bg-[#15803D] text-white"
                  : "border-[#EBD59E] bg-[#FFFDF4] text-[#92580A]"
              }`}
            >
              <Ticket className="h-3.5 w-3.5 text-[#D97706]" aria-hidden="true" />
              <span>Kho Voucher</span>
            </Link>
            <Link
              href="/combos"
              aria-current={pathname === "/combos" ? "page" : undefined}
              className={`inline-flex min-h-[34px] shrink-0 items-center gap-1.5 whitespace-nowrap rounded-full border px-3 text-xs font-bold transition active:scale-[0.97] ${
                pathname === "/combos"
                  ? "border-[#15803D] bg-[#15803D] text-white"
                  : "border-[#B7E4C7] bg-[#EFF8F2] text-[#0E6B38]"
              }`}
            >
              <PackagePlus className="h-3.5 w-3.5 text-[#15803D]" aria-hidden="true" />
              <span>Bộ Combo</span>
            </Link>
            <Link
              href="/orders"
              aria-current={pathname === "/orders" ? "page" : undefined}
              className={`inline-flex min-h-[34px] shrink-0 items-center gap-1.5 whitespace-nowrap rounded-full border px-3 text-xs font-semibold transition active:scale-[0.97] ${
                pathname === "/orders"
                  ? "border-[#15803D] bg-[#15803D] text-white"
                  : "border-[#DCECE2] bg-[#F7FAF8] text-[#1E3A2B]"
              }`}
            >
              <ClipboardList className="h-3.5 w-3.5 text-[#15803D]" aria-hidden="true" />
              <span>Đơn hàng</span>
              {ordersAwaitingActionCount > 0 ? (
                <CountBadge
                  count={ordersAwaitingActionCount}
                  label="đơn cần xử lý"
                  size="xs"
                  decorative
                />
              ) : null}
            </Link>
            <Link
              href="/support"
              aria-current={pathname === "/support" ? "page" : undefined}
              className={`inline-flex min-h-[34px] shrink-0 items-center gap-1.5 whitespace-nowrap rounded-full border px-3 text-xs font-semibold transition active:scale-[0.97] ${
                pathname === "/support"
                  ? "border-[#15803D] bg-[#15803D] text-white"
                  : "border-[#DCECE2] bg-[#F7FAF8] text-[#1E3A2B]"
              }`}
            >
              <Headphones className="h-3.5 w-3.5 text-[#15803D]" aria-hidden="true" />
              <span>Hỗ trợ</span>
              {cskhUnreadCount > 0 ? (
                <CountBadge
                  count={cskhUnreadCount}
                  label="tin nhắn chưa đọc"
                  size="xs"
                  decorative
                />
              ) : null}
            </Link>
          </div>
        </nav>
      ) : null}

      <main
        className={`mx-auto w-full max-w-[1440px] flex-1 px-3.5 pt-3.5 sm:px-6 sm:pt-6 ${
          hideBottomNav ? "pb-28 md:pb-10" : "pb-24 md:pb-10"
        }`}
      >
        {children}
      </main>

      {/* Clean 4-column White Footer (zero fake app download / newsletter blocks) */}
      <footer className="sf-below-list border-t border-[#E3EDE7] bg-white">
        <div className="mx-auto grid max-w-[1440px] gap-8 px-4 py-10 text-sm text-[#3E5649] sm:grid-cols-2 lg:grid-cols-4 sm:px-6">
          <div>
            <div className="flex items-center gap-2.5">
              <StorefrontBrandMark className="h-8 w-8" />
              <div>
                <p className="font-extrabold text-[#0B5329]">Cửa Hàng Trực Tuyến</p>
                <p className="text-[11px] font-medium text-[#5D7367]">Hàng thiết yếu mỗi ngày</p>
              </div>
            </div>
            <p className="mt-3 text-xs leading-relaxed text-[#5D7367]">
              Thực phẩm, đồ uống và nhu yếu phẩm gia đình · Giá bán và tồn kho đồng bộ theo từng cơ sở.
            </p>
          </div>

          <div>
            <p className="text-xs font-bold uppercase tracking-wide text-[#0B5329]">Danh mục nổi bật</p>
            <ul className="mt-3 space-y-2 text-xs text-[#3E5649]">
              <li>
                <Link href="/products" className="hover:text-[#15803D] hover:underline">
                  Tất cả sản phẩm
                </Link>
              </li>
              {categories.slice(0, 5).map((cat) => (
                <li key={cat.name}>
                  <Link href={buildCategoryUrl(cat.name)} className="hover:text-[#15803D] hover:underline">
                    {cat.name}
                  </Link>
                </li>
              ))}
            </ul>
          </div>

          <div>
            <p className="text-xs font-bold uppercase tracking-wide text-[#0B5329]">Hỗ trợ khách hàng</p>
            <ul className="mt-3 space-y-2 text-xs text-[#3E5649]">
              <li>
                <Link href="/vouchers" className="hover:text-[#15803D] hover:underline">
                  Kho Voucher ưu đãi của Shop
                </Link>
              </li>
              <li>
                <Link href="/combos" className="hover:text-[#15803D] hover:underline">
                  Combo sản phẩm mua theo bộ
                </Link>
              </li>
              <li>
                <Link href="/stores" className="hover:text-[#15803D] hover:underline">
                  Địa chỉ &amp; giờ mở cửa chi nhánh
                </Link>
              </li>
              <li>
                <Link href="/orders" className="hover:text-[#15803D] hover:underline">
                  Tra cứu &amp; theo dõi đơn hàng
                </Link>
              </li>
              <li>
                <Link href="/wishlist" className="hover:text-[#15803D] hover:underline">
                  Danh sách sản phẩm yêu thích
                </Link>
              </li>
              <li>
                <Link href="/support" className="hover:text-[#15803D] hover:underline">
                  Gửi yêu cầu hỗ trợ &amp; đổi trả
                </Link>
              </li>
            </ul>
          </div>

          <div>
            <p className="text-xs font-bold uppercase tracking-wide text-[#0B5329]">Thanh toán &amp; giao nhận</p>
            <p className="mt-3 text-xs leading-relaxed text-[#5D7367]">
              Nhận tại quầy hoặc giao tận nơi (miễn phí ≤ {freeRadiusKm} km). Thanh toán chuyển khoản QR xác nhận theo đối soát.
            </p>
          </div>
        </div>
        <div className="border-t border-[#EDF4EF] bg-[#F7FAF8]">
          <div className="mx-auto flex max-w-[1440px] flex-wrap items-center justify-between gap-2 px-4 py-3 text-[11.5px] text-[#5D7367] sm:px-6">
            <p>© 2026 Cửa Hàng Trực Tuyến · Đồng bộ tồn kho &amp; giá bán theo chi nhánh</p>
            <div className="flex items-center gap-4">
              <Link href="/stores" className="hover:text-[#15803D]">
                Chi nhánh
              </Link>
              <Link href="/support" className="hover:text-[#15803D]">
                Chính sách &amp; Hỗ trợ
              </Link>
            </div>
          </div>
        </div>
      </footer>

      {/* Mobile Bottom Navigation Bar (hidden on PDP / Cart / Checkout so CTAs are never obscured) */}
      {!hideBottomNav ? (
        <nav
          aria-label="Thanh điều hướng di động"
          className="pb-safe fixed inset-x-0 bottom-0 z-30 border-t border-[#E3EDE7] bg-white md:hidden"
        >
          <div className="grid grid-cols-4">
            <Link
              href="/"
              aria-current={isHome ? "page" : undefined}
              data-testid="sf-bottom-nav-home-link"
              onClick={handleHomeNavClick}
              className={`flex min-h-[54px] flex-col items-center justify-center gap-0.5 text-[11px] font-medium focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-inset focus-visible:ring-[#15803D] ${
                isHome ? "font-bold text-[#15803D]" : "text-[#4D6357]"
              }`}
            >
              <Home className="h-5 w-5" aria-hidden="true" />
              <span>Trang chủ</span>
            </Link>
            <button
              type="button"
              onClick={() => setMenuOpen(true)}
              className={`flex min-h-[54px] flex-col items-center justify-center gap-0.5 text-[11px] font-medium ${
                pathname.startsWith("/products") ? "font-bold text-[#15803D]" : "text-[#4D6357]"
              }`}
            >
              <LayoutGrid className="h-5 w-5" aria-hidden="true" />
              <span>Danh mục</span>
            </button>
            <BottomNavCartButton />
            <Link
              href={customer ? "/account" : "/login"}
              className={`flex min-h-[54px] flex-col items-center justify-center gap-0.5 text-[11px] font-medium ${
                pathname === "/account" || pathname === "/login"
                  ? "font-bold text-[#15803D]"
                  : "text-[#4D6357]"
              }`}
            >
              <User className="h-5 w-5" aria-hidden="true" />
              <span>Tài khoản</span>
            </Link>
          </div>
        </nav>
      ) : null}

      <FestiveAtmosphereLayers isHome={isHome} />
      {isHome ? <div id={SPLASH_LAYER_ID} className="sf-splash-layer" aria-hidden="true" /> : null}

      <MiniCartDrawer />
      <ConciergeWidget />
      <SmartPromoNudge />

      {toast ? (
        <div
          role="status"
          aria-live="polite"
          className={`fixed left-1/2 z-50 flex max-w-[92vw] -translate-x-1/2 items-center gap-2 rounded-xl border px-4 py-2.5 text-xs font-medium shadow-lg sm:left-auto sm:right-5 sm:translate-x-0 ${
            hideBottomNav ? "bottom-4" : "bottom-[68px] md:bottom-5"
          } ${
            toast.tone === "success"
              ? "border-[#B7E4C7] bg-white text-[#15803D]"
              : "border-[#FECACA] bg-[#FEF2F2] text-[#B91C1C]"
          }`}
        >
          {toast.tone === "success" ? (
            <CheckCircle2 className="h-4 w-4 shrink-0 text-[#15803D]" aria-hidden="true" />
          ) : (
            <AlertCircle className="h-4 w-4 shrink-0 text-[#B91C1C]" aria-hidden="true" />
          )}
          <span>{toast.text}</span>
          <button
            type="button"
            aria-label="Đóng thông báo"
            onClick={clearToast}
            className="ml-1 rounded p-0.5 text-[#5D7367] hover:bg-black/5"
          >
            <X className="h-3.5 w-3.5" aria-hidden="true" />
          </button>
        </div>
      ) : null}
    </div>
    </>
  );
}
