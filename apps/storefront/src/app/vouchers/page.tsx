"use client";

import { useCallback, useEffect, useMemo, useRef, useState, type FormEvent } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import {
  AlertCircle,
  Bookmark,
  ChevronRight,
  Gift,
  Home,
  Loader2,
  RefreshCw,
  ShoppingBag,
  Sparkles,
  Ticket,
  Zap,
} from "lucide-react";
import {
  StorefrontApiError,
  sfFetch,
  type PublicVoucherClaimResponse,
  type PublicVoucherItem,
  type PublicVoucherWalletResponse,
} from "@/lib/api";
import { primeSoundEngine } from "@/lib/sound-effects";
import { emitTapRippleFrom } from "@/lib/tap-ripple";
import { setLixiStageOpen } from "@/lib/tet-lixi";
import { RevealGrid, type ShelfMemory } from "@/components/reveal-grid";
import { useCelebration } from "@/components/celebration-fireworks-provider";
import { FlowingSilkRibbonCanvas } from "@/components/flowing-silk-ribbon-canvas";
import { PENDING_VOUCHER_CLAIM_KEY, useStorefront } from "@/components/storefront-provider";
import { VoucherDetailModal } from "@/components/voucher-detail-modal";
import {
  HolographicVoucherTicket,
  VOUCHER_COUNTDOWN_WINDOW_MS,
} from "@/components/voucher-wallet";

type HubTabKey = "all" | "active" | "flash" | "saved" | "exhausted";

export default function VouchersHubPage() {
  const router = useRouter();
  const {
    customer,
    selectedLocationId,
    selectedStore,
    locationReady,
    showToast,
    voucherRefreshTick,
    bumpVoucherRefresh,
  } = useStorefront();
  const { fireConfettiBurst, fireTetFireworks } = useCelebration();

  const [data, setData] = useState<PublicVoucherWalletResponse | null>(null);
  const [loadedKey, setLoadedKey] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [retryTick, setRetryTick] = useState(0);
  const [serverOffsetMs, setServerOffsetMs] = useState(0);
  const [nowMs, setNowMs] = useState(() => Date.now());
  const [activeTab, setActiveTab] = useState<HubTabKey>("all");
  const [busyCode, setBusyCode] = useState<string | null>(null);
  const [stampedCode, setStampedCode] = useState<string | null>(null);
  const [burstByCode, setBurstByCode] = useState<Record<string, number>>({});
  const [detailCode, setDetailCode] = useState<string | null>(null);
  const [quickCode, setQuickCode] = useState("");
  const [quickBusy, setQuickBusy] = useState(false);
  const quickBtnRef = useRef<HTMLButtonElement | null>(null);
  /** The grid is taken down while a new list loads, so the page remembers what it last showed. */
  const shelfMemoryRef = useRef<ShelfMemory | null>(null);

  const customerKey = customer?.customer_id ?? "guest";
  const reqKey = locationReady
    ? `${selectedLocationId || "__default__"}:${customerKey}:${retryTick}`
    : "__waiting__";
  const loading = !locationReady || loadedKey !== reqKey;

  useEffect(() => {
    if (!locationReady) return;
    let active = true;
    const ctrl = new AbortController();
    const qs = new URLSearchParams({ subtotal_vnd: "0" });
    if (selectedLocationId) qs.set("location_id", selectedLocationId);

    sfFetch<PublicVoucherWalletResponse>(`vouchers?${qs.toString()}`, { signal: ctrl.signal })
      .then((res) => {
        if (!active || ctrl.signal.aborted) return;
        setError(null);
        setData(res);
        const srvMs = Date.parse(res.server_now);
        if (Number.isFinite(srvMs)) {
          setServerOffsetMs(srvMs - Date.now());
          setNowMs(srvMs);
        } else {
          setNowMs(Date.now());
        }
      })
      .catch((e) => {
        if (!active || ctrl.signal.aborted) return;
        if (loadedKey !== reqKey) {
          setError(e instanceof Error ? e.message : "Không thể tải Kho Voucher lúc này.");
        }
      })
      .finally(() => {
        if (active && !ctrl.signal.aborted) setLoadedKey(reqKey);
      });

    return () => {
      active = false;
      ctrl.abort();
    };
  }, [locationReady, selectedLocationId, reqKey, loadedKey, voucherRefreshTick]);

  const rawVouchers = useMemo(() => data?.vouchers ?? [], [data]);
  const hasAny = rawVouchers.length > 0;

  useEffect(() => {
    if (!hasAny) return;
    const timer = window.setInterval(() => {
      setNowMs(Date.now() + serverOffsetMs);
    }, 1000);
    return () => window.clearInterval(timer);
  }, [hasAny, serverOffsetMs]);

  const liveVouchers = useMemo(() => {
    return rawVouchers.filter((v) => {
      const endMs = Date.parse(v.ends_at);
      if (Number.isFinite(endMs) && nowMs >= endMs) return false;
      return true;
    });
  }, [rawVouchers, nowMs]);

  const activeList = useMemo(
    () => liveVouchers.filter((v) => !v.is_exhausted && v.claim_state !== "EXHAUSTED" && v.claim_state !== "USED"),
    [liveVouchers],
  );
  const flashList = useMemo(
    () => activeList.filter((v) => v.is_flash),
    [activeList],
  );
  const savedList = useMemo(
    () => liveVouchers.filter((v) => v.claim_state === "SAVED"),
    [liveVouchers],
  );
  const exhaustedList = useMemo(
    () => liveVouchers.filter((v) => v.is_exhausted || v.claim_state === "EXHAUSTED"),
    [liveVouchers],
  );
  const usedList = useMemo(
    () => liveVouchers.filter((v) => v.claim_state === "USED"),
    [liveVouchers],
  );

  const detailVoucher = useMemo(
    () => (detailCode ? liveVouchers.find((v) => v.coupon_code === detailCode) ?? null : null),
    [detailCode, liveVouchers],
  );

  const updateLocalVoucher = useCallback(
    (code: string, updater: (prev: PublicVoucherItem) => PublicVoucherItem | null) => {
      setData((prev) => {
        if (!prev) return prev;
        const nextList: PublicVoucherItem[] = [];
        for (const item of prev.vouchers) {
          if (item.coupon_code !== code) {
            nextList.push(item);
            continue;
          }
          const updated = updater(item);
          if (updated !== null) nextList.push(updated);
        }
        return { ...prev, vouchers: nextList };
      });
    },
    [],
  );

  const triggerCelebration = useCallback(
    (code: string, originEl?: HTMLElement | null) => {
      setStampedCode(code);
      setBurstByCode((prev) => ({ ...prev, [code]: (prev[code] ?? 0) + 1 }));
      fireConfettiBurst(originEl ?? null);
      fireTetFireworks("lucky", originEl);
    },
    [fireConfettiBurst, fireTetFireworks],
  );

  const claimVoucherByCode = useCallback(
    async (codeRaw: string, originEl?: HTMLElement | null) => {
      const code = codeRaw.trim().toUpperCase();
      if (!code || busyCode) return;
      emitTapRippleFrom(originEl);
      if (!customer) {
        try {
          window.sessionStorage.setItem(PENDING_VOUCHER_CLAIM_KEY, code);
        } catch {
          // Ignore storage unavailability
        }
        showToast("Đăng nhập để lưu voucher vào ví ưu đãi của bạn.", "success");
        router.push(`/login?next=${encodeURIComponent("/vouchers")}`);
        return;
      }

      primeSoundEngine();
      setBusyCode(code);
      try {
        const res = await sfFetch<PublicVoucherClaimResponse>(
          `vouchers/${encodeURIComponent(code)}/claim`,
          { method: "POST" },
        );
        triggerCelebration(code, originEl);
        setData((prev) => {
          if (!prev) return prev;
          const exists = prev.vouchers.some((it) => it.coupon_code === code);
          if (!exists && res.voucher) {
            return { ...prev, vouchers: [res.voucher, ...prev.vouchers] };
          }
          return {
            ...prev,
            vouchers: prev.vouchers.map((it) =>
              it.coupon_code === code
                ? {
                    ...it,
                    claim_state: res.claim_state,
                    is_exhausted: false,
                    claimed_at: res.claimed_at,
                  }
                : it,
            ),
          };
        });
        bumpVoucherRefresh();
        showToast(res.message_vi || `Đã lưu voucher ${code} vào ví ưu đãi.`, "success");
      } catch (err) {
        if (err instanceof StorefrontApiError) {
          if (err.code === "VOUCHER_EXHAUSTED" || err.status === 409) {
            updateLocalVoucher(code, (prev) => ({
              ...prev,
              claim_state: "EXHAUSTED",
              is_exhausted: true,
              is_eligible: false,
              is_best_choice: false,
            }));
            showToast("Mã voucher này vừa hết số lượng phát hành.", "error");
            return;
          }
          if (err.code === "VOUCHER_EXPIRED" || err.status === 410) {
            updateLocalVoucher(code, () => null);
            showToast("Voucher này vừa hết thời gian hiệu lực.", "error");
            return;
          }
          showToast(err.message, "error");
        } else {
          showToast("Không thể lưu voucher lúc này. Vui lòng thử lại.", "error");
        }
      } finally {
        setBusyCode(null);
      }
    },
    [busyCode, customer, showToast, router, triggerCelebration, bumpVoucherRefresh, updateLocalVoucher],
  );

  const handleQuickClaimSubmit = async (e: FormEvent) => {
    e.preventDefault();
    const cleaned = quickCode.trim().toUpperCase();
    if (!cleaned || quickBusy) return;
    setQuickBusy(true);
    try {
      await claimVoucherByCode(cleaned, quickBtnRef.current);
      setQuickCode("");
    } finally {
      setQuickBusy(false);
    }
  };

  const handleOpenCart = useCallback(() => {
    router.push("/cart");
  }, [router]);

  const tabs: Array<{ key: HubTabKey; label: string; count: number }> = [
    { key: "all", label: "Tất cả mã của Shop", count: liveVouchers.length },
    { key: "active", label: "Đang còn lượt", count: activeList.length },
    { key: "flash", label: "Khung giờ vàng", count: flashList.length },
    { key: "saved", label: "Ví đã lưu của tôi", count: savedList.length },
    { key: "exhausted", label: "Đã hết lượt", count: exhaustedList.length },
  ];

  const renderTicket = (v: PublicVoucherItem) => {
    const isExhausted = v.claim_state === "EXHAUSTED" || v.is_exhausted;
    const isSaved = v.claim_state === "SAVED";
    const isUsed = v.claim_state === "USED";
    const isJustStamped = stampedCode === v.coupon_code && isSaved;
    const isBusy = busyCode === v.coupon_code;
    const endMs = Date.parse(v.ends_at);
    const remainingMs = Number.isFinite(endMs) ? Math.max(0, endMs - nowMs) : 0;
    const showCountdown =
      !isExhausted && remainingMs > 0 && (v.is_flash || remainingMs <= VOUCHER_COUNTDOWN_WINDOW_MS);

    return (
      <HolographicVoucherTicket
        key={v.coupon_code}
        v={v}
        isApplied={false}
        isExhausted={isExhausted}
        isSaved={isSaved}
        isUsed={isUsed}
        isJustStamped={isJustStamped}
        isBusy={isBusy}
        burstKey={burstByCode[v.coupon_code] ?? 0}
        remainingMs={remainingMs}
        showCountdown={showCountdown}
        subtotalVnd={0}
        onStage={false}
        hasApplyHandler={false}
        onApplyOrRemove={() => {}}
        onClaim={(item, _apply, el) => void claimVoucherByCode(item.coupon_code, el)}
        onOpenCart={handleOpenCart}
        onOpenDetail={(item) => setDetailCode(item.coupon_code)}
      />
    );
  };

  const tabItems =
    activeTab === "active"
      ? activeList
      : activeTab === "flash"
        ? flashList
        : activeTab === "saved"
          ? savedList
          : activeTab === "exhausted"
            ? exhaustedList
            : liveVouchers;

  return (
    <div data-testid="sf-voucher-hub-page" className="space-y-6">
      {/* Breadcrumb */}
      <nav aria-label="Đường dẫn" className="flex items-center gap-1.5 text-xs text-[#5D7367] dark:text-[#9BB5A6]">
        <Link href="/" className="inline-flex items-center gap-1 hover:text-[#15803D]">
          <Home className="h-3.5 w-3.5" aria-hidden="true" />
          Trang chủ
        </Link>
        <ChevronRight className="h-3.5 w-3.5" aria-hidden="true" />
        <span className="font-semibold text-[#0E2419] dark:text-[#ECFDF5]">Kho Voucher Của Shop</span>
      </nav>

      {/* Flagship Festival Hero Banner with Flowing Gold-Emerald Silk Ribbons (Compact on Mobile so tickets show above the fold) */}
      <section className="relative overflow-hidden rounded-2xl border border-[#22643E]/45 bg-[#072115] p-4 shadow-[0_22px_52px_-16px_rgba(7,33,21,0.52)] sm:rounded-3xl sm:p-7">
        {/* eslint-disable-next-line @next/next/no-img-element */}
        <img
          src="/images/banners/voucher-aurora-backdrop.webp"
          alt=""
          aria-hidden="true"
          width={1280}
          height={720}
          className="pointer-events-none absolute inset-0 z-0 h-full w-full object-cover opacity-85"
        />
        <div
          aria-hidden="true"
          className="pointer-events-none absolute inset-0 z-[1]"
          style={{
            background:
              "linear-gradient(135deg, rgba(6, 26, 17, 0.88) 0%, rgba(10, 42, 26, 0.62) 52%, rgba(7, 29, 19, 0.86) 100%)",
          }}
        />
        <FlowingSilkRibbonCanvas
          variant="emerald-dark"
          className="z-[2]"
          testId="sf-voucher-hub-silk-canvas"
        />
        <div
          aria-hidden="true"
          className="pointer-events-none absolute inset-0 z-[3] rounded-3xl ring-1 ring-inset ring-[#FDE68A]/22"
        />

        <div className="relative z-10 flex flex-col gap-3.5 sm:gap-5 lg:flex-row lg:items-end lg:justify-between">
          <div className="max-w-2xl space-y-2 sm:space-y-2.5">
            <span className="inline-flex max-w-full items-center gap-1.5 truncate rounded-full border border-[#FDE68A]/50 bg-white/12 px-2.5 py-0.5 text-[10.5px] font-bold tracking-[0.04em] text-[#FEF08A] sm:px-3 sm:py-1 sm:text-[11px]">
              <Sparkles className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
              <span className="truncate">
                ĐẶC QUYỀN ƯU ĐÃI CHÍNH THỨC
                {selectedStore ? ` · ${selectedStore.location_name}` : ""}
              </span>
            </span>
            <h1 className="text-xl font-extrabold tracking-tight text-balance text-white drop-shadow-[0_2px_12px_rgba(0,0,0,0.4)] sm:text-3xl">
              Kho Voucher Ưu Đãi Của Shop
            </h1>
            <p className="hidden text-xs leading-relaxed text-[#DCFCE7]/90 sm:block sm:text-sm">
              Tổng hợp toàn bộ ưu đãi đang phát hành và các chương trình khung giờ vàng của cửa hàng. Bấm lưu 1 chạm vào ví — hệ thống tự động gợi ý mã giảm sâu nhất khi thanh toán.
            </p>

            {/* 3 Frosted Glass Stat Pills (Single horizontal row on Mobile, ZERO remaining-quantity leakage!) */}
            <div className="no-scrollbar flex items-center gap-1.5 overflow-x-auto pt-0.5 sm:flex-wrap sm:gap-2 sm:pt-1">
              <span
                data-testid="sf-voucher-hub-stat-open"
                className="inline-flex shrink-0 items-center gap-1 whitespace-nowrap rounded-full border border-[#86EFAC]/45 bg-[#15803D]/40 px-2.5 py-1 text-[11px] font-bold text-[#ECFDF5] tabular-nums sm:gap-1.5 sm:px-3 sm:text-xs"
              >
                <Ticket className="h-3.5 w-3.5 text-[#86EFAC]" aria-hidden="true" />
                Đang mở: {activeList.length}
              </span>
              <span
                data-testid="sf-voucher-hub-stat-saved"
                className="inline-flex shrink-0 items-center gap-1 whitespace-nowrap rounded-full border border-[#FDE68A]/50 bg-[#F59E0B]/20 px-2.5 py-1 text-[11px] font-bold text-[#FEF9C3] tabular-nums sm:gap-1.5 sm:px-3 sm:text-xs"
              >
                <Bookmark className="h-3.5 w-3.5 fill-[#FDE68A] text-[#FDE68A]" aria-hidden="true" />
                Trong ví: {savedList.length}
              </span>
              <span
                data-testid="sf-voucher-hub-stat-total"
                className="inline-flex shrink-0 items-center gap-1 whitespace-nowrap rounded-full border border-white/25 bg-white/10 px-2.5 py-1 text-[11px] font-bold text-white/95 tabular-nums sm:gap-1.5 sm:px-3 sm:text-xs"
              >
                <Gift className="h-3.5 w-3.5 text-[#FDE68A]" aria-hidden="true" />
                Tổng: {liveVouchers.length}
              </span>
            </div>
          </div>

          <button
            type="button"
            data-testid="sf-open-lixi-vouchers"
            onClick={() => setLixiStageOpen(true)}
            className="tet-gold-button sf-btn-sheen shrink-0 self-start lg:mb-2.5 lg:self-end"
          >
            <span aria-hidden="true" className="tet-lixi-badge">
              Lộc
            </span>
            Hái Lộc 3D
          </button>

          {/* Quick Code Claim Form */}
          <form
            onSubmit={(e) => void handleQuickClaimSubmit(e)}
            data-testid="sf-voucher-quick-claim"
            className="w-full max-w-md rounded-2xl border border-white/20 bg-white/10 p-2.5 sm:p-3"
          >
            <label
              htmlFor="sf-quick-voucher-input"
              className="mb-1 hidden items-center gap-1.5 text-[11px] font-bold text-[#FEF9C3] sm:mb-1.5 sm:flex"
            >
              <Zap className="h-3.5 w-3.5 text-[#FDE68A]" aria-hidden="true" />
              Nhập mã ưu đãi nhanh vào ví
            </label>
            <div className="flex items-center gap-2">
              <input
                id="sf-quick-voucher-input"
                type="text"
                value={quickCode}
                onChange={(e) => setQuickCode(e.target.value.toUpperCase())}
                placeholder="Nhập mã voucher…"
                maxLength={40}
                className="h-10 min-w-0 flex-1 rounded-xl border border-white/25 bg-white/95 px-3 font-mono text-base font-bold uppercase tracking-wider text-[#0E2419] placeholder:font-sans placeholder:text-xs placeholder:font-medium placeholder:normal-case placeholder:tracking-normal placeholder:text-[#6B7F74] focus:border-[#FDE68A] focus:outline-none focus:ring-2 focus:ring-[#FDE68A]/50 sm:text-xs"
              />
              <button
                ref={quickBtnRef}
                type="submit"
                disabled={!quickCode.trim() || quickBusy || Boolean(busyCode)}
                data-testid="sf-voucher-quick-claim-submit"
                className="sf-btn-sheen inline-flex h-10 shrink-0 items-center justify-center gap-1.5 rounded-xl bg-gradient-to-r from-[#F59E0B] via-[#EAB308] to-[#D97706] px-4 text-xs font-black text-[#0E2419] shadow-md transition hover:brightness-105 active:scale-[0.96] disabled:opacity-50"
              >
                {quickBusy ? <Loader2 className="h-3.5 w-3.5 animate-spin" aria-hidden="true" /> : null}
                <span>Lưu mã</span>
              </button>
            </div>
          </form>
        </div>
      </section>

      {/* Filter Tab Bar */}
      <div
        role="tablist"
        aria-label="Lọc danh sách voucher"
        data-testid="sf-voucher-hub-tabs"
        className="no-scrollbar flex items-center gap-2 overflow-x-auto pb-1"
      >
        {tabs.map((tab) => {
          const selected = activeTab === tab.key;
          return (
            <button
              key={tab.key}
              type="button"
              role="tab"
              aria-selected={selected}
              data-testid={`sf-voucher-tab-${tab.key}`}
              onClick={() => setActiveTab(tab.key)}
              className={`inline-flex min-h-[40px] shrink-0 items-center gap-1.5 whitespace-nowrap rounded-full border px-4 text-xs font-bold transition focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#15803D] ${
                selected
                  ? "border-[#15803D] bg-[#15803D] text-white shadow-[0_8px_20px_-10px_rgba(21,128,61,0.75)]"
                  : "border-[#DCECE2] bg-white text-[#2E4638] hover:border-[#86EFAC] hover:bg-[#F2FBF5] hover:text-[#15803D] dark:border-[#243B2E] dark:bg-[#132019] dark:text-[#C5DACD] dark:hover:border-[#34D399]/50"
              }`}
            >
              <span>{tab.label}</span>
              <span
                className={`inline-flex min-w-[20px] items-center justify-center rounded-full px-1.5 py-0.5 text-[10.5px] font-extrabold tabular-nums ${
                  selected
                    ? "bg-white/20 text-white"
                    : "bg-[#EDF5F0] text-[#3E5649] dark:bg-[#1C3025] dark:text-[#A3C2B0]"
                }`}
              >
                {tab.count}
              </span>
            </button>
          );
        })}
      </div>

      {/* Main Content States: Error -> Loading -> Empty -> Grid */}
      {error ? (
        <div className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-[#FECACA] bg-[#FEF2F2] p-5 text-sm text-[#B91C1C]">
          <div className="flex items-start gap-2.5">
            <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
            <div>
              <p className="font-bold">Không thể tải danh sách Kho Voucher</p>
              <p className="mt-0.5 text-xs">{error}</p>
            </div>
          </div>
          <button
            type="button"
            onClick={() => setRetryTick((t) => t + 1)}
            className="inline-flex h-9 items-center gap-1.5 rounded-xl border border-[#FCA5A5] bg-white px-3 text-xs font-semibold text-[#B91C1C] hover:bg-red-50"
          >
            <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />
            Thử lại
          </button>
        </div>
      ) : loading ? (
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {[0, 1, 2].map((idx) => (
            <div
              key={idx}
              className="h-[214px] animate-pulse rounded-2xl border border-[#E3EDE7] bg-white p-4 dark:border-[#243B2E] dark:bg-[#132019]"
            />
          ))}
        </div>
      ) : tabItems.length === 0 ? (
        <div
          data-testid="sf-voucher-hub-empty"
          className="flex flex-col items-center justify-center rounded-3xl border border-dashed border-[#CBEAD6] bg-white px-6 py-12 text-center dark:border-[#243B2E] dark:bg-[#121E17]"
        >
          <span className="flex h-14 w-14 items-center justify-center rounded-2xl bg-[#EEF8F1] text-[#15803D] dark:bg-[#163022] dark:text-[#6EE7B7]">
            <Ticket className="h-7 w-7" aria-hidden="true" />
          </span>
          <p className="mt-3 text-sm font-extrabold text-[#0E2419] dark:text-[#ECFDF5]">
            {activeTab === "saved"
              ? customer
                ? "Ví của bạn chưa có mã voucher nào được lưu"
                : "Đăng nhập để xem ví voucher đã lưu của bạn"
              : activeTab === "exhausted"
                ? "Hiện chưa có mã voucher nào hết lượt phát hành"
                : activeTab === "flash"
                  ? "Hiện chưa có chương trình khung giờ vàng đang mở"
                  : "Hiện chưa có mã voucher phù hợp mục này"}
          </p>
          <p className="mt-1 max-w-sm text-xs text-[#5D7367] dark:text-[#9BB5A6]">
            {activeTab === "saved" && !customer
              ? "Hãy đăng nhập tài khoản để lưu mã giảm giá 1 chạm và dùng nhanh tại bước thanh toán."
              : "Khám phá tất cả các chương trình ưu đãi đang mở của cửa hàng hoặc tiếp tục chọn sản phẩm."}
          </p>
          <div className="mt-4 flex flex-wrap items-center justify-center gap-2">
            {activeTab === "saved" && !customer ? (
              <Link
                href={`/login?next=${encodeURIComponent("/vouchers")}`}
                className="sf-btn-sheen inline-flex min-h-[40px] items-center gap-1.5 rounded-full bg-[#15803D] px-5 text-xs font-bold text-white shadow-xs transition hover:bg-[#126B32]"
              >
                Đăng nhập ngay
              </Link>
            ) : activeTab !== "all" && liveVouchers.length > 0 ? (
              <button
                type="button"
                onClick={() => setActiveTab("all")}
                className="inline-flex min-h-[40px] items-center gap-1.5 rounded-full bg-[#15803D] px-5 text-xs font-bold text-white shadow-xs transition hover:bg-[#126B32]"
              >
                Xem tất cả mã của Shop
              </button>
            ) : null}
            <Link
              href="/products"
              className="inline-flex min-h-[40px] items-center gap-1.5 rounded-full border border-[#CBEAD6] bg-white px-5 text-xs font-bold text-[#0B5329] transition hover:bg-[#E9F7EE] dark:border-[#2E4D3B] dark:bg-[#15251D] dark:text-[#A7F3D0]"
            >
              <ShoppingBag className="h-3.5 w-3.5" aria-hidden="true" />
              Mua sắm ngay
            </Link>
          </div>
        </div>
      ) : activeTab === "all" ? (
        <div className="space-y-8">
          {/* Group 1: Active / Claimable / Saved Vouchers */}
          {activeList.length > 0 ? (
            <section aria-label="Voucher đang còn lượt sử dụng" className="space-y-3.5">
              <div className="flex items-center gap-2">
                <span className="h-5 w-1.5 rounded-full bg-[#15803D]" aria-hidden="true" />
                <h2 className="text-base font-extrabold text-[#0E2419] dark:text-[#ECFDF5] sm:text-lg">
                  Ưu đãi đang mở lưu ({activeList.length})
                </h2>
              </div>
              <RevealGrid
                revealKey={`all|${selectedLocationId}`}
                memoryRef={shelfMemoryRef}
                data-testid="sf-voucher-hub-active-grid"
                className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3"
              >
                {activeList.map(renderTicket)}
              </RevealGrid>
            </section>
          ) : null}

          {/* Group 2: Exhausted Vouchers (Explicitly shown with editorial stamp!) */}
          {exhaustedList.length > 0 ? (
            <section aria-label="Voucher đã hết lượt phát hành" className="space-y-3.5">
              <div className="flex items-center gap-2 border-t border-[#E3EDE7] pt-5 dark:border-[#243B2E]">
                <span className="h-5 w-1.5 rounded-full bg-slate-400" aria-hidden="true" />
                <h2 className="text-base font-extrabold text-[#475569] dark:text-slate-300 sm:text-lg">
                  Đã hết lượt phát hành ({exhaustedList.length})
                </h2>
              </div>
              <RevealGrid
                revealKey={`all|${selectedLocationId}`}
                memoryRef={shelfMemoryRef}
                data-testid="sf-voucher-hub-exhausted-grid"
                className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3"
              >
                {exhaustedList.map(renderTicket)}
              </RevealGrid>
            </section>
          ) : null}

          {/* Group 3: Used Vouchers */}
          {usedList.length > 0 ? (
            <section aria-label="Voucher bạn đã sử dụng" className="space-y-3.5">
              <div className="flex items-center gap-2 border-t border-[#E3EDE7] pt-5 dark:border-[#243B2E]">
                <span className="h-5 w-1.5 rounded-full bg-[#94A3B8]" aria-hidden="true" />
                <h2 className="text-base font-extrabold text-[#475569] dark:text-slate-300 sm:text-lg">
                  Bạn đã sử dụng ({usedList.length})
                </h2>
              </div>
              <RevealGrid
                revealKey={`all|${selectedLocationId}`}
                memoryRef={shelfMemoryRef}
                className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3"
              >
                {usedList.map(renderTicket)}
              </RevealGrid>
            </section>
          ) : null}
        </div>
      ) : (
        <RevealGrid
          revealKey={`${activeTab}|${selectedLocationId}`}
          memoryRef={shelfMemoryRef}
          data-testid={`sf-voucher-hub-grid-${activeTab}`}
          className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3"
        >
          {tabItems.map(renderTicket)}
        </RevealGrid>
      )}

      {/* Detail Modal */}
      <VoucherDetailModal
        voucher={detailVoucher}
        subtotalVnd={0}
        isBusy={Boolean(detailVoucher && busyCode === detailVoucher.coupon_code)}
        hideHubLink
        onClose={() => setDetailCode(null)}
        onClaim={(item, el) => void claimVoucherByCode(item.coupon_code, el)}
        onOpenCart={handleOpenCart}
      />
    </div>
  );
}
