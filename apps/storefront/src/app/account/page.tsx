"use client";

import { Suspense, useCallback, useEffect, useMemo, useState } from "react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import {
  Award,
  CheckCircle2,
  Coins,
  Heart,
  LogOut,
  MapPin,
  Package,
  Plus,
  ShieldCheck,
  ShoppingBag,
  Sparkles,
  Ticket,
  Trash2,
  User,
} from "lucide-react";
import {
  formatVnd,
  sfFetch,
  type CustomerLoyaltyAccount,
  type CustomerVoucherWalletResponse,
} from "@/lib/api";
import { useStorefront } from "@/components/storefront-provider";
import { PasswordInput } from "@/components/password-input";
import {
  AddressPicker,
  type VerifiedAddressSelection,
} from "@/components/address-picker";
import { Breadcrumbs } from "@/components/breadcrumbs";
import { getMembershipMetalTheme, LoyaltyTierCard } from "@/components/loyalty-tier-card";
import {
  AccountOrdersSection,
  type AccountOrderSummary,
} from "@/components/account-orders-section";
import { isPaidOrder } from "@/lib/order-money";
import { useOrderRealtime } from "@/lib/use-order-realtime";

interface AddressRow {
  address_id: string;
  label: string;
  recipient_name: string;
  recipient_phone: string;
  city_name: string;
  district_name: string;
  ward_name: string | null;
  street_address: string;
  normalized_address?: string | null;
  delivery_note?: string | null;
  latitude?: number | null;
  longitude?: number | null;
  geo_verification_status?: string;
  is_default: boolean;
}

type AccountTabKey = "orders" | "vouchers" | "loyalty" | "addresses" | "security";

function normalizeTab(raw: string | null): AccountTabKey {
  if (raw === "vouchers" || raw === "loyalty" || raw === "addresses" || raw === "security") return raw;
  return "orders";
}

function getInitials(fullName: string): string {
  const parts = fullName.trim().split(/\s+/).filter(Boolean);
  if (parts.length === 0) return "KH";
  if (parts.length === 1) return parts[0].slice(0, 2).toUpperCase();
  return `${parts[0][0] ?? ""}${parts[parts.length - 1][0] ?? ""}`.toUpperCase();
}

function AccountWorkspace() {
  const router = useRouter();
  const searchParams = useSearchParams();
  const activeTab = normalizeTab(searchParams.get("tab"));

  const {
    customer,
    authReady,
    wishlistSkus,
    logout,
    refreshSavedAddresses,
    voucherRefreshTick,
    loyaltyLiveTick,
    ordersLiveTick,
  } = useStorefront();

  const [orders, setOrders] = useState<AccountOrderSummary[]>([]);
  const [ordersLoading, setOrdersLoading] = useState(true);
  const [ordersError, setOrdersError] = useState<string | null>(null);

  const [loyalty, setLoyalty] = useState<CustomerLoyaltyAccount | null>(null);
  const [loyaltyLoading, setLoyaltyLoading] = useState(true);
  const [voucherWallet, setVoucherWallet] = useState<CustomerVoucherWalletResponse | null>(null);
  const [voucherWalletLoading, setVoucherWalletLoading] = useState(true);

  const [addresses, setAddresses] = useState<AddressRow[]>([]);
  const [showAddAddress, setShowAddAddress] = useState(false);
  const [label, setLabel] = useState("Nhà riêng");
  const [recipientName, setRecipientName] = useState("");
  const [recipientPhone, setRecipientPhone] = useState("");
  const [cityName, setCityName] = useState("Thành phố Hà Nội");
  const [districtName, setDistrictName] = useState("");
  const [wardName, setWardName] = useState("");
  const [streetAddress, setStreetAddress] = useState("");
  const [verifiedGeo, setVerifiedGeo] = useState<VerifiedAddressSelection | null>(null);

  const [curPw, setCurPw] = useState("");
  const [newPw, setNewPw] = useState("");
  const [notice, setNotice] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const reloadAccountOrders = useCallback(async () => {
    if (!customer) return;
    try {
      const rows = await sfFetch<AccountOrderSummary[]>("orders");
      setOrders(rows);
      setOrdersError(null);
    } catch (e) {
      setOrdersError(e instanceof Error ? e.message : "Không thể tải danh sách đơn hàng.");
    } finally {
      setOrdersLoading(false);
    }
  }, [customer]);

  useOrderRealtime({
    enabled: Boolean(authReady && customer),
    onOrderListChanged: () => {
      void reloadAccountOrders();
    },
    onFallbackPoll: () => {
      void reloadAccountOrders();
    },
  });

  useEffect(() => {
    if (!customer) return;
    let active = true;

    sfFetch<AccountOrderSummary[]>("orders")
      .then((rows) => {
        if (active) {
          setOrders(rows);
          setOrdersError(null);
        }
      })
      .catch((e) => {
        if (active) {
          setOrdersError(e instanceof Error ? e.message : "Không thể tải danh sách đơn hàng.");
        }
      })
      .finally(() => {
        if (active) setOrdersLoading(false);
      });

    sfFetch<CustomerLoyaltyAccount>("account/loyalty")
      .then((res) => {
        if (active) setLoyalty(res);
      })
      .catch(() => {
        if (active) setLoyalty(null);
      })
      .finally(() => {
        if (active) setLoyaltyLoading(false);
      });

    sfFetch<CustomerVoucherWalletResponse>("account/vouchers")
      .then((res) => {
        if (active) setVoucherWallet(res);
      })
      .catch(() => {
        if (active) setVoucherWallet(null);
      })
      .finally(() => {
        if (active) setVoucherWalletLoading(false);
      });

    sfFetch<AddressRow[]>("addresses")
      .then((rows) => {
        if (active) setAddresses(rows);
      })
      .catch(() => {});

    return () => {
      active = false;
    };
  }, [customer]);

  useEffect(() => {
    if (!customer || (voucherRefreshTick === 0 && loyaltyLiveTick === 0 && ordersLiveTick === 0)) {
      return;
    }
    let active = true;
    sfFetch<CustomerVoucherWalletResponse>("account/vouchers")
      .then((res) => {
        if (active) setVoucherWallet(res);
      })
      .catch(() => {});
    sfFetch<CustomerLoyaltyAccount>("account/loyalty")
      .then((res) => {
        if (active) setLoyalty(res);
      })
      .catch(() => {});
    return () => {
      active = false;
    };
  }, [customer, voucherRefreshTick, loyaltyLiveTick, ordersLiveTick]);

  const orderStats = useMemo(() => {
    let inProgress = 0;
    let awaitingPay = 0;
    let completed = 0;
    let totalPaidVnd = 0;
    for (const o of orders) {
      if (o.order_status === "AWAITING_PAYMENT" && !isPaidOrder(o)) {
        awaitingPay += 1;
        inProgress += 1;
      } else if (o.order_status === "COMPLETED") {
        completed += 1;
      } else if (o.order_status !== "CANCELLED" && o.order_status !== "EXPIRED") {
        inProgress += 1;
      }
      if (o.paid_amount_vnd > 0) {
        totalPaidVnd += Math.max(0, o.paid_amount_vnd - (o.refunded_amount_vnd ?? 0));
      }
    }
    return {
      total: orders.length,
      inProgress,
      awaitingPay,
      completed,
      totalPaidVnd,
    };
  }, [orders]);

  function selectTab(nextTab: AccountTabKey) {
    setError(null);
    setNotice(null);
    const qs = nextTab === "orders" ? "/account" : `/account?tab=${nextTab}`;
    router.replace(qs, { scroll: false });
  }

  function handleVerifiedPick(sel: VerifiedAddressSelection) {
    setVerifiedGeo(sel);
    setStreetAddress(sel.street_address);
    setWardName(sel.ward_name);
    setDistrictName(sel.district_name || "Hà Nội");
    setCityName(sel.city_name || "Thành phố Hà Nội");
  }

  async function addAddress(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    setNotice(null);
    try {
      const created = await sfFetch<AddressRow>("addresses", {
        method: "POST",
        body: JSON.stringify({
          label,
          recipient_name: recipientName.trim(),
          recipient_phone: recipientPhone.trim(),
          city_name: cityName.trim(),
          district_name: districtName.trim(),
          ward_name: wardName.trim() || null,
          street_address: streetAddress.trim(),
          normalized_address: verifiedGeo?.display || null,
          delivery_note: verifiedGeo?.delivery_note || null,
          latitude: verifiedGeo?.latitude ?? null,
          longitude: verifiedGeo?.longitude ?? null,
          vietmap_ref_id: verifiedGeo?.ref_id ?? null,
          geo_verification_status: verifiedGeo?.geo_verification_status ?? "UNVERIFIED",
          is_default: addresses.length === 0,
        }),
      });
      setAddresses((prev) => [created, ...prev]);
      void refreshSavedAddresses();
      setRecipientName("");
      setRecipientPhone("");
      setDistrictName("");
      setWardName("");
      setStreetAddress("");
      setVerifiedGeo(null);
      setShowAddAddress(false);
      setNotice("Đã lưu địa chỉ nhận hàng mới.");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Không thể thêm địa chỉ.");
    }
  }

  async function deleteAddress(id: string) {
    setError(null);
    try {
      await sfFetch(`addresses/${encodeURIComponent(id)}`, { method: "DELETE" });
      setAddresses((prev) => prev.filter((a) => a.address_id !== id));
      void refreshSavedAddresses();
      setNotice("Đã xóa địa chỉ khỏi sổ nhận hàng.");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Không thể xóa địa chỉ.");
    }
  }

  async function changePw(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    setNotice(null);
    try {
      await sfFetch("auth/change-password", {
        method: "POST",
        body: JSON.stringify({ current_password: curPw, new_password: newPw }),
      });
      setCurPw("");
      setNewPw("");
      await logout();
      router.push("/login");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Không thể đổi mật khẩu.");
    }
  }

  if (!authReady) {
    return (
      <div className="space-y-5">
        <div className="h-48 animate-pulse rounded-3xl bg-[#E9F7EE]" />
        <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
          {[1, 2, 3, 4].map((n) => (
            <div key={n} className="h-24 animate-pulse rounded-2xl border border-[#E3EDE7] bg-white" />
          ))}
        </div>
      </div>
    );
  }

  if (!customer) {
    return (
      <div className="mx-auto max-w-md rounded-3xl border border-[#E3EDE7] bg-white p-8 text-center shadow-xs">
        <div className="mx-auto flex h-14 w-14 items-center justify-center rounded-2xl bg-[#ECFDF5] text-[#15803D]">
          <User className="h-7 w-7" aria-hidden="true" />
        </div>
        <h1 className="mt-4 text-lg font-extrabold text-[#0E2419]">Đăng nhập tài khoản hội viên</h1>
        <p className="mt-1.5 text-sm text-[#3E5649]">
          Theo dõi đơn hàng, xem điểm thưởng tích lũy (1.000 ₫ = 1 điểm · 1 điểm = 1 ₫) và quản lý sổ địa chỉ giao nhanh.
        </p>
        <Link
          href="/login?next=/account"
          className="mt-5 inline-flex min-h-[44px] items-center rounded-full bg-[#15803D] px-7 text-sm font-bold text-white shadow-xs hover:bg-[#126B32]"
        >
          Đăng nhập ngay
        </Link>
      </div>
    );
  }

  const pointsBalance = loyalty?.points_balance ?? 0;
  const pointsValueVnd = loyalty?.points_balance_vnd ?? 0;
  const tierLabel = loyalty?.tier_label_vi ?? "Thành viên";
  const progressPct = Math.min(100, Math.max(0, loyalty?.tier_progress_pct ?? 0));
  const metalTheme = getMembershipMetalTheme(loyalty?.tier_code);

  const mainTabs: {
    key: AccountTabKey;
    label: string;
    badge?: string;
    icon: React.ComponentType<{ className?: string }>;
  }[] = [
    {
      key: "orders",
      label: "Đơn hàng của tôi",
      badge: ordersLoading ? undefined : String(orderStats.total),
      icon: Package,
    },
    {
      key: "vouchers",
      label: "Ví Voucher",
      badge: voucherWalletLoading ? undefined : String(voucherWallet?.saved_count ?? 0),
      icon: Ticket,
    },
    {
      key: "loyalty",
      label: "Điểm thưởng & Hội viên",
      badge: loyaltyLoading ? undefined : `${pointsBalance.toLocaleString("vi-VN")} đ`,
      icon: Award,
    },
    {
      key: "addresses",
      label: "Sổ địa chỉ",
      badge: addresses.length > 0 ? String(addresses.length) : undefined,
      icon: MapPin,
    },
    {
      key: "security",
      label: "Hồ sơ & Bảo mật",
      icon: ShieldCheck,
    },
  ];

  return (
    <div className="space-y-6">
      <Breadcrumbs items={[{ label: "Trang cá nhân" }]} />

      {/* Centerpiece Precious-Metal Membership Hero */}
      <section
        aria-label="Thông tin hội viên"
        data-tier-material={loyalty?.tier_code ?? "MEMBER"}
        className={`relative overflow-hidden rounded-3xl p-4 text-white sm:p-7 ${metalTheme.surfaceClass} ${metalTheme.rimClass}`}
      >
        <div
          aria-hidden="true"
          className={`pointer-events-none absolute inset-0 ${metalTheme.textureClass}`}
        />
        {metalTheme.hasFoilSweep ? (
          <span
            aria-hidden="true"
            className="sf-holo-foil pointer-events-none absolute inset-y-0 left-0 w-[44%] opacity-70"
          />
        ) : null}
        <div
          aria-hidden="true"
          className="pointer-events-none absolute -right-20 -top-24 h-64 w-64 rounded-full bg-white/15 blur-3xl"
        />
        <div
          aria-hidden="true"
          className="pointer-events-none absolute -bottom-24 left-1/3 h-56 w-56 rounded-full bg-white/10 blur-3xl"
        />

        <div className="relative grid gap-6 lg:grid-cols-[1.25fr_1fr] lg:items-center">
          {/* Identity + Tier progress */}
          <div className="space-y-4">
            <div className="flex items-start gap-4">
              <div className="flex h-15 w-15 shrink-0 items-center justify-center rounded-2xl border border-white/25 bg-white/15 text-lg font-black tracking-tight text-white shadow-inner">
                {getInitials(customer.full_name)}
              </div>
              <div className="min-w-0 flex-1">
                <div className="flex flex-wrap items-center gap-2">
                  <span className="inline-flex items-center gap-1 rounded-full border border-[#86EFAC]/35 bg-white/15 px-2.5 py-0.5 text-xs font-bold text-[#DCFCE7]">
                    <Sparkles className="h-3 w-3" aria-hidden="true" />
                    Hạng {tierLabel}
                  </span>
                  {orderStats.awaitingPay > 0 ? (
                    <button
                      type="button"
                      onClick={() => selectTab("orders")}
                      className="inline-flex items-center gap-1 rounded-full bg-[#FEF3C7] px-2.5 py-0.5 text-[11px] font-bold text-[#92400E]"
                    >
                      {orderStats.awaitingPay} đơn chờ thanh toán
                    </button>
                  ) : null}
                </div>
                <h1 className="mt-1.5 truncate text-xl font-extrabold tracking-tight text-white sm:text-2xl">
                  {customer.full_name}
                </h1>
                <div className="mt-0.5 flex flex-wrap items-center gap-x-1.5 gap-y-0.5 text-xs text-white/80 sm:text-sm">
                  <span className="break-all sm:break-normal">{customer.email}</span>
                  {customer.phone ? (
                    <span className="shrink-0 tabular-nums">· {customer.phone}</span>
                  ) : null}
                </div>
              </div>
            </div>

            {/* Subtle Tier Progress Bar */}
            <div className="max-w-lg space-y-1.5">
              <div className="flex items-center justify-between gap-2 text-xs text-white/85">
                <span>
                  {loyalty?.next_tier_label_vi
                    ? `Còn ${loyalty.points_to_next_tier.toLocaleString("vi-VN")} điểm nữa để lên hạng ${loyalty.next_tier_label_vi}`
                    : "Bạn đang ở hạng hội viên cao nhất"}
                </span>
                <span className="font-bold tabular-nums text-[#BBF7D0]">
                  {Math.round(progressPct)}%
                </span>
              </div>
              <div className="h-2 w-full overflow-hidden rounded-full bg-white/15">
                <div
                  className="h-full origin-left rounded-full bg-gradient-to-r from-[#86EFAC] to-[#4ADE80] transition-transform duration-500 ease-out"
                  style={{ transform: `scaleX(${Math.max(0.02, progressPct / 100)})` }}
                />
              </div>
            </div>
          </div>

          {/* Elevated Points Wallet Panel */}
          <div className="min-w-0 rounded-2xl border border-white/20 bg-white/12 p-3.5 sm:p-5">
            <div className="flex flex-wrap items-start justify-between gap-2.5">
              <div className="min-w-0">
                <p className="flex items-center gap-1.5 text-xs font-semibold text-[#DCFCE7]">
                  <Coins className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
                  Điểm thưởng khả dụng
                </p>
                <p
                  data-testid="sf-account-points-balance"
                  className="mt-1 text-2xl font-black tracking-tight tabular-nums text-white sm:text-3xl"
                >
                  {pointsBalance.toLocaleString("vi-VN")}
                  <span className="ml-1.5 text-base font-bold text-[#BBF7D0]">điểm</span>
                </p>
                <p className="mt-0.5 text-xs font-semibold tabular-nums text-white/90">
                  Quy đổi giảm trực tiếp: {formatVnd(pointsValueVnd)}
                </p>
              </div>
              <button
                type="button"
                onClick={() => void logout().then(() => router.push("/"))}
                className="inline-flex min-h-[34px] shrink-0 items-center gap-1.5 rounded-full border border-white/25 bg-white/10 px-3 text-xs font-semibold text-white transition hover:bg-white/20"
              >
                <LogOut className="h-3.5 w-3.5" aria-hidden="true" />
                Đăng xuất
              </button>
            </div>

            <p className="mt-3 rounded-xl bg-black/15 px-3 py-2 text-[11px] leading-relaxed text-white/90 tabular-nums">
              <strong>Tích 1 điểm / 1.000 ₫</strong> (2.000 ₫ → +2 điểm · 100.000 ₫ → +100 điểm) ·{" "}
              <strong>1 điểm = 1 ₫</strong> (1.000 điểm = 1.000 ₫)
            </p>

            <div className="mt-3.5 grid grid-cols-1 gap-2 min-[380px]:grid-cols-2 sm:flex sm:flex-wrap">
              <Link
                href="/products"
                className="inline-flex min-h-[40px] items-center justify-center gap-1.5 rounded-full bg-white px-4 text-xs font-extrabold text-[#0B5329] shadow-xs transition hover:bg-[#ECFDF5] sm:flex-1"
              >
                <ShoppingBag className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
                Mua sắm &amp; Dùng điểm
              </Link>
              <button
                type="button"
                onClick={() => selectTab("loyalty")}
                className="inline-flex min-h-[40px] items-center justify-center gap-1.5 rounded-full border border-white/30 bg-white/10 px-4 text-xs font-bold text-white transition hover:bg-white/20"
              >
                Lịch sử điểm
              </button>
            </div>
          </div>
        </div>
      </section>

      {/* Quiet 4-tile Member Stats Strip */}
      <section aria-label="Tóm tắt hoạt động mua sắm" className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        <button
          type="button"
          onClick={() => selectTab("orders")}
          className="rounded-2xl border border-[#E3EDE7] bg-white p-4 text-left transition hover:border-[#15803D]/50"
        >
          <p className="text-xs font-medium text-[#5D7367]">Đơn hàng của tôi</p>
          <p className="mt-1.5 text-2xl font-black tabular-nums text-[#0E2419]">
            {ordersLoading ? "—" : orderStats.total}
          </p>
          <p className="mt-1 text-[11px] text-[#3E5649] tabular-nums">
            {orderStats.inProgress > 0
              ? `${orderStats.inProgress} đơn đang xử lý`
              : `${orderStats.completed} đơn đã hoàn tất`}
          </p>
        </button>

        <button
          type="button"
          onClick={() => selectTab("orders")}
          className="rounded-2xl border border-[#E3EDE7] bg-white p-4 text-left transition hover:border-[#15803D]/50"
        >
          <p className="text-xs font-medium text-[#5D7367]">Tổng đã thanh toán</p>
          <p className="mt-1.5 text-xl font-black tabular-nums text-[#0B5329] sm:text-2xl">
            {ordersLoading ? "—" : formatVnd(orderStats.totalPaidVnd)}
          </p>
          <p className="mt-1 text-[11px] text-[#3E5649]">
            Đã xác nhận trên các đơn hàng
          </p>
        </button>

        <button
          type="button"
          onClick={() => selectTab("loyalty")}
          className="rounded-2xl border border-[#E3EDE7] bg-white p-4 text-left transition hover:border-[#15803D]/50"
        >
          <p className="text-xs font-medium text-[#5D7367]">Điểm thưởng tích lũy</p>
          <p className="mt-1.5 text-2xl font-black tabular-nums text-[#15803D]">
            {loyaltyLoading ? "—" : `${pointsBalance.toLocaleString("vi-VN")} đ`}
          </p>
          <p className="mt-1 text-[11px] text-[#3E5649] tabular-nums">
            Trừ ngay {formatVnd(pointsValueVnd)} khi mua
          </p>
        </button>

        <Link
          href="/wishlist"
          className="block rounded-2xl border border-[#E3EDE7] bg-white p-4 text-left transition hover:border-[#15803D]/50"
        >
          <p className="flex items-center gap-1.5 text-xs font-medium text-[#5D7367]">
            <Heart className="h-3.5 w-3.5 text-[#E11D48]" aria-hidden="true" />
            Sản phẩm yêu thích
          </p>
          <p className="mt-1.5 text-2xl font-black tabular-nums text-[#0E2419]">
            {wishlistSkus.length}
          </p>
          <p className="mt-1 text-[11px] text-[#15803D] font-semibold">
            Mở danh sách đã lưu
          </p>
        </Link>
      </section>

      {error ? (
        <div className="rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-800">
          {error}
        </div>
      ) : null}
      {notice ? (
        <div className="rounded-xl border border-[#B7E4C7] bg-[#E9F7EE] px-4 py-3 text-sm text-[#0B5329]">
          {notice}
        </div>
      ) : null}

      {/* Main Navigation Tab Bar */}
      <nav
        aria-label="Danh mục trang cá nhân"
        className="no-scrollbar flex items-center gap-2 overflow-x-auto border-b border-[#DCECE2] pb-2"
      >
        {mainTabs.map((tab) => {
          const Icon = tab.icon;
          const active = activeTab === tab.key;
          return (
            <button
              key={tab.key}
              type="button"
              data-testid={`account-tab-${tab.key}`}
              onClick={() => selectTab(tab.key)}
              className={`inline-flex min-h-[42px] shrink-0 items-center gap-2 rounded-full px-4 text-xs font-bold transition sm:text-sm ${
                active
                  ? "bg-[#15803D] text-white shadow-xs"
                  : "border border-[#E3EDE7] bg-white text-[#3E5649] hover:border-[#15803D] hover:text-[#15803D]"
              }`}
            >
              <Icon className="h-4 w-4" aria-hidden="true" />
              <span>{tab.label}</span>
              {tab.badge ? (
                <span
                  className={`rounded-full px-2 py-0.5 text-[11px] font-bold tabular-nums ${
                    active
                      ? "bg-white/20 text-white"
                      : "bg-[#F4FAF6] text-[#0B5329]"
                  }`}
                >
                  {tab.badge}
                </span>
              ) : null}
            </button>
          );
        })}
      </nav>

      {/* TAB 1: ĐƠN HÀNG CỦA TÔI */}
      {activeTab === "orders" ? (
        <AccountOrdersSection
          orders={orders}
          loading={ordersLoading}
          error={ordersError}
        />
      ) : null}

      {/* TAB 1B: VÍ VOUCHER ĐÃ LƯU */}
      {activeTab === "vouchers" ? (
        <section className="space-y-4 rounded-2xl border border-[#E3EDE7] bg-white p-5" data-testid="account-vouchers-panel">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <h2 className="text-base font-extrabold text-[#0E2419]">Ví Voucher của tôi</h2>
              <p className="text-xs text-[#5D7367]">
                Chọn dùng ngay các voucher đã lưu khi thanh toán giỏ hàng.
              </p>
            </div>
            <Link
              href="/cart"
              className="inline-flex min-h-[36px] items-center gap-1.5 whitespace-nowrap rounded-full bg-[#15803D] px-4 text-xs font-bold text-white hover:bg-[#126B32]"
            >
              Mở giỏ hàng dùng ngay
            </Link>
          </div>
          {voucherWalletLoading ? (
            <div className="grid gap-3 sm:grid-cols-2">
              <div className="h-24 animate-pulse rounded-xl bg-[#F4FAF6]" />
              <div className="h-24 animate-pulse rounded-xl bg-[#F4FAF6]" />
            </div>
          ) : !voucherWallet ||
            (voucherWallet.saved.length === 0 && voucherWallet.used.length === 0 && voucherWallet.expired.length === 0) ? (
            <div className="rounded-xl border border-dashed border-[#CBEAD6] bg-[#F7FAF8] p-6 text-center text-xs text-[#5D7367]">
              <p className="font-semibold text-[#0E2419]">Bạn chưa lưu voucher nào.</p>
              <Link href="/" className="mt-2 inline-block font-bold text-[#15803D] hover:underline">
                Về trang chủ săn mã ưu đãi →
              </Link>
            </div>
          ) : (
            <div className="space-y-4">
              {voucherWallet.saved.length > 0 ? (
                <div className="space-y-2">
                  <h3 className="text-xs font-extrabold uppercase tracking-wide text-[#0B5329]">
                    Sẵn sàng sử dụng ({voucherWallet.saved.length})
                  </h3>
                  <div className="grid gap-3 sm:grid-cols-2">
                    {voucherWallet.saved.map((v) => (
                      <div
                        key={v.coupon_code}
                        className="flex overflow-hidden rounded-xl border border-[#A7DCBA] bg-white"
                      >
                        <div className="w-1.5 shrink-0 bg-[#15803D]" />
                        <div className="flex w-[80px] shrink-0 flex-col items-center justify-center border-r border-dashed border-[#CBEAD6] bg-[#F7FAF8] p-2">
                          <div className="product-media-stage flex h-11 w-11 items-center justify-center overflow-hidden rounded-lg p-1">
                            {/* eslint-disable-next-line @next/next/no-img-element */}
                            <img src={v.icon_url} alt={v.title} className="h-full w-full object-contain" />
                          </div>
                          <span className="mt-1 whitespace-nowrap text-xs font-black text-[#0B5329] tabular-nums">
                            {v.discount_badge_vi}
                          </span>
                        </div>
                        <div className="flex min-w-0 flex-1 flex-col justify-between p-3">
                          <div>
                            <p className="line-clamp-1 text-xs font-extrabold text-[#0E2419]">{v.title}</p>
                            <p className="mt-0.5 text-[11px] text-[#5D7367]">{v.condition_summary_vi}</p>
                          </div>
                          <div className="mt-2 flex items-center justify-between gap-2">
                            <span className="font-mono text-[11px] font-bold text-[#3E5649]">{v.coupon_code}</span>
                            <Link
                              href="/cart"
                              className="inline-flex min-h-[30px] items-center whitespace-nowrap rounded-full bg-[#15803D] px-3 text-[11px] font-bold text-white hover:bg-[#126B32]"
                            >
                              Dùng ngay
                            </Link>
                          </div>
                        </div>
                      </div>
                    ))}
                  </div>
                </div>
              ) : null}

              {voucherWallet.used.length > 0 ? (
                <div className="space-y-2">
                  <h3 className="text-xs font-extrabold uppercase tracking-wide text-[#5D7367]">
                    Đã sử dụng ({voucherWallet.used.length})
                  </h3>
                  <div className="grid gap-2.5 sm:grid-cols-2">
                    {voucherWallet.used.map((v) => (
                      <div
                        key={v.coupon_code}
                        className="flex items-center gap-3 rounded-xl border border-[#E3EDE7] bg-[#F7FAF8] p-3 opacity-80"
                      >
                        <div className="product-media-stage flex h-10 w-10 shrink-0 items-center justify-center overflow-hidden rounded-lg p-1 grayscale">
                          {/* eslint-disable-next-line @next/next/no-img-element */}
                          <img src={v.icon_url} alt={v.title} className="h-full w-full object-contain" />
                        </div>
                        <div className="min-w-0 flex-1">
                          <p className="truncate text-xs font-bold text-[#3E5649]">{v.title}</p>
                          <p className="font-mono text-[10.5px] text-[#5D7367]">{v.coupon_code}</p>
                        </div>
                        <span className="whitespace-nowrap rounded-full bg-slate-200 px-2.5 py-0.5 text-[10.5px] font-bold text-slate-600">
                          Đã sử dụng
                        </span>
                      </div>
                    ))}
                  </div>
                </div>
              ) : null}

              {voucherWallet.expired.length > 0 ? (
                <div className="space-y-2">
                  <h3 className="text-xs font-extrabold uppercase tracking-wide text-[#5D7367]">
                    Đã hết hạn ({voucherWallet.expired.length})
                  </h3>
                  <div className="grid gap-2.5 sm:grid-cols-2">
                    {voucherWallet.expired.map((v) => (
                      <div
                        key={v.coupon_code}
                        className="flex items-center gap-3 rounded-xl border border-[#E3EDE7] bg-[#F7FAF8] p-3 opacity-75"
                      >
                        <div className="product-media-stage flex h-10 w-10 shrink-0 items-center justify-center overflow-hidden rounded-lg p-1 grayscale">
                          {/* eslint-disable-next-line @next/next/no-img-element */}
                          <img src={v.icon_url} alt={v.title} className="h-full w-full object-contain" />
                        </div>
                        <div className="min-w-0 flex-1">
                          <p className="truncate text-xs font-bold text-[#3E5649]">{v.title}</p>
                          <p className="font-mono text-[10.5px] text-[#5D7367]">{v.coupon_code}</p>
                        </div>
                        <span className="whitespace-nowrap rounded-full bg-slate-200 px-2.5 py-0.5 text-[10.5px] font-bold text-slate-600">
                          {v.is_exhausted ? "Mã đã hết" : "Đã hết hạn"}
                        </span>
                      </div>
                    ))}
                  </div>
                </div>
              ) : null}
            </div>
          )}
        </section>
      ) : null}

      {/* TAB 2: ĐIỂM THƯỞNG & HỘI VIÊN */}
      {activeTab === "loyalty" ? (
        <LoyaltyTierCard initialLoyalty={loyalty} externalLoading={loyaltyLoading} />
      ) : null}

      {/* TAB 3: SỔ ĐỊA CHỈ */}
      {activeTab === "addresses" ? (
        <section className="space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-[#E3EDE7] bg-white p-5">
            <div>
              <h2 className="flex items-center gap-2 text-base font-extrabold text-[#0E2419]">
                <MapPin className="h-4.5 w-4.5 text-[#15803D]" aria-hidden="true" />
                Sổ địa chỉ nhận hàng ({addresses.length})
              </h2>
              <p className="mt-0.5 text-xs text-[#5D7367]">
                Định vị chính xác giúp hệ thống tự chọn cơ sở gần bạn nhất và tính phí giao hàng chuẩn xác.
              </p>
            </div>
            <button
              type="button"
              onClick={() => setShowAddAddress((v) => !v)}
              className="inline-flex min-h-[40px] items-center gap-1.5 rounded-full bg-[#15803D] px-4 text-xs font-bold text-white transition hover:bg-[#126B32]"
            >
              <Plus className="h-4 w-4" aria-hidden="true" />
              {showAddAddress ? "Đóng biểu mẫu" : "Thêm địa chỉ mới"}
            </button>
          </div>

          {showAddAddress ? (
            <form
              onSubmit={(e) => void addAddress(e)}
              className="space-y-3.5 rounded-2xl border border-[#CBEAD6] bg-white p-5 text-xs shadow-xs"
            >
              <p className="text-sm font-extrabold text-[#0E2419]">
                Thêm địa chỉ giao hàng mới
              </p>
              <AddressPicker
                allowInlineMapPin
                label="Tìm địa chỉ hoặc chạm chọn vị trí trên bản đồ"
                onSelectVerified={handleVerifiedPick}
                onClearVerified={() => setVerifiedGeo(null)}
              />
              <div className="grid gap-2.5 sm:grid-cols-2">
                <input
                  value={label}
                  onChange={(e) => setLabel(e.target.value)}
                  placeholder="Nhãn địa chỉ (Nhà riêng, Văn phòng…)"
                  className="min-h-[42px] rounded-xl border border-[#C7DDD0] px-3 py-2 text-base focus:border-[#15803D] focus:outline-none sm:text-sm"
                  required
                />
                <input
                  value={recipientName}
                  onChange={(e) => setRecipientName(e.target.value)}
                  placeholder="Họ tên người nhận"
                  className="min-h-[42px] rounded-xl border border-[#C7DDD0] px-3 py-2 text-base focus:border-[#15803D] focus:outline-none sm:text-sm"
                  required
                />
                <input
                  value={recipientPhone}
                  onChange={(e) => setRecipientPhone(e.target.value)}
                  placeholder="Số điện thoại người nhận"
                  className="min-h-[42px] rounded-xl border border-[#C7DDD0] px-3 py-2 text-base focus:border-[#15803D] focus:outline-none sm:text-sm"
                  required
                />
                <input
                  value={districtName}
                  onChange={(e) => {
                    setDistrictName(e.target.value);
                    setVerifiedGeo(null);
                  }}
                  placeholder="Quận / Huyện"
                  className="min-h-[42px] rounded-xl border border-[#C7DDD0] px-3 py-2 text-base focus:border-[#15803D] focus:outline-none sm:text-sm"
                  required
                />
              </div>
              <div className="grid gap-2.5 sm:grid-cols-2">
                <input
                  value={cityName}
                  onChange={(e) => {
                    setCityName(e.target.value);
                    setVerifiedGeo(null);
                  }}
                  placeholder="Tỉnh / Thành phố"
                  className="min-h-[42px] rounded-xl border border-[#C7DDD0] px-3 py-2 text-base focus:border-[#15803D] focus:outline-none sm:text-sm"
                  required
                />
                <input
                  value={streetAddress}
                  onChange={(e) => {
                    setStreetAddress(e.target.value);
                    setVerifiedGeo(null);
                  }}
                  placeholder="Số nhà, tên đường"
                  className="min-h-[42px] rounded-xl border border-[#C7DDD0] px-3 py-2 text-base focus:border-[#15803D] focus:outline-none sm:text-sm"
                  required
                />
              </div>
              <div className="flex flex-wrap gap-2 pt-1">
                <button
                  type="submit"
                  className="inline-flex min-h-[42px] items-center rounded-full bg-[#15803D] px-6 text-sm font-bold text-white hover:bg-[#126B32]"
                >
                  Lưu địa chỉ
                </button>
                <button
                  type="button"
                  onClick={() => setShowAddAddress(false)}
                  className="inline-flex min-h-[42px] items-center rounded-full border border-[#C7DDD0] bg-white px-5 text-sm font-semibold text-[#3E5649] hover:bg-[#F7FAF8]"
                >
                  Hủy
                </button>
              </div>
            </form>
          ) : null}

          {addresses.length === 0 ? (
            <div className="rounded-2xl border border-[#E3EDE7] bg-white p-10 text-center">
              <MapPin className="mx-auto h-9 w-9 text-[#8BA396]" aria-hidden="true" />
              <p className="mt-3 text-sm font-bold text-[#0E2419]">Chưa có địa chỉ giao hàng nào</p>
              <p className="mt-1 text-xs text-[#5D7367]">
                Thêm địa chỉ ngay để đặt hàng nhanh trong 1 chạm và tính đúng phí giao theo khoảng cách.
              </p>
              {!showAddAddress ? (
                <button
                  type="button"
                  onClick={() => setShowAddAddress(true)}
                  className="mt-4 inline-flex min-h-[40px] items-center gap-1.5 rounded-full bg-[#15803D] px-5 text-xs font-bold text-white hover:bg-[#126B32]"
                >
                  <Plus className="h-4 w-4" aria-hidden="true" />
                  Thêm địa chỉ đầu tiên
                </button>
              ) : null}
            </div>
          ) : (
            <div className="grid gap-4 md:grid-cols-2">
              {addresses.map((a) => {
                const isGeoVerified =
                  a.geo_verification_status &&
                  a.geo_verification_status !== "UNVERIFIED" &&
                  a.latitude != null;
                return (
                  <div
                    key={a.address_id}
                    className="flex flex-col justify-between gap-3 rounded-2xl border border-[#E3EDE7] bg-white p-5"
                  >
                    <div className="space-y-2">
                      <div className="flex items-start justify-between gap-2">
                        <div className="flex flex-wrap items-center gap-1.5">
                          <span className="text-sm font-extrabold text-[#0E2419]">{a.label}</span>
                          {a.is_default ? (
                            <span className="rounded-full bg-[#15803D] px-2 py-0.5 text-[10px] font-bold text-white">
                              Mặc định
                            </span>
                          ) : null}
                          {isGeoVerified ? (
                            <span className="inline-flex items-center gap-1 rounded-full bg-[#E9F7EE] px-2 py-0.5 text-[10px] font-bold text-[#15803D]">
                              <CheckCircle2 className="h-3 w-3" aria-hidden="true" />
                              Đã định vị
                            </span>
                          ) : (
                            <span className="rounded-full bg-[#FFFBEB] px-2 py-0.5 text-[10px] font-semibold text-[#92400E]">
                              Chưa xác minh tọa độ
                            </span>
                          )}
                        </div>
                        <button
                          type="button"
                          aria-label="Xóa địa chỉ"
                          onClick={() => void deleteAddress(a.address_id)}
                          className="rounded-lg p-1.5 text-[#5D7367] transition hover:bg-red-50 hover:text-red-700"
                        >
                          <Trash2 className="h-4 w-4" aria-hidden="true" />
                        </button>
                      </div>

                      <p className="text-xs font-semibold text-[#0E2419]">
                        {a.recipient_name} · <span className="tabular-nums">{a.recipient_phone}</span>
                      </p>
                      <p className="text-xs leading-relaxed text-[#3E5649]">
                        {a.normalized_address || `${a.street_address}, ${a.district_name}, ${a.city_name}`}
                      </p>
                      {a.delivery_note ? (
                        <p className="text-[11px] text-[#5D7367]">Ghi chú giao: {a.delivery_note}</p>
                      ) : null}
                    </div>
                  </div>
                );
              })}
            </div>
          )}
        </section>
      ) : null}

      {/* TAB 4: HỒ SƠ & BẢO MẬT */}
      {activeTab === "security" ? (
        <div className="grid gap-6 lg:grid-cols-2">
          <section className="space-y-4 rounded-2xl border border-[#E3EDE7] bg-white p-6">
            <h2 className="flex items-center gap-2 text-base font-extrabold text-[#0E2419]">
              <User className="h-4.5 w-4.5 text-[#15803D]" aria-hidden="true" />
              Thông tin tài khoản
            </h2>
            <dl className="divide-y divide-[#EEF5F0] text-sm">
              <div className="flex items-center justify-between gap-3 py-3">
                <dt className="text-xs text-[#5D7367]">Họ và tên</dt>
                <dd className="font-bold text-[#0E2419]">{customer.full_name}</dd>
              </div>
              <div className="flex items-center justify-between gap-3 py-3">
                <dt className="text-xs text-[#5D7367]">Email đăng nhập</dt>
                <dd className="font-semibold text-[#0E2419]">{customer.email}</dd>
              </div>
              <div className="flex items-center justify-between gap-3 py-3">
                <dt className="text-xs text-[#5D7367]">Số điện thoại</dt>
                <dd className="font-semibold tabular-nums text-[#0E2419]">
                  {customer.phone || "Chưa cập nhật"}
                </dd>
              </div>
              <div className="flex items-center justify-between gap-3 py-3">
                <dt className="text-xs text-[#5D7367]">Hạng hội viên</dt>
                <dd className="font-bold text-[#15803D]">Hạng {tierLabel}</dd>
              </div>
            </dl>
            <div className="pt-2">
              <button
                type="button"
                onClick={() => void logout().then(() => router.push("/"))}
                className="inline-flex min-h-[40px] items-center gap-2 rounded-full border border-[#FECACA] bg-[#FEF2F2] px-5 text-xs font-bold text-[#B91C1C] transition hover:bg-red-100"
              >
                <LogOut className="h-4 w-4" aria-hidden="true" />
                Đăng xuất khỏi thiết bị này
              </button>
            </div>
          </section>

          <section className="rounded-2xl border border-[#E3EDE7] bg-white p-6">
            <h2 className="flex items-center gap-2 text-base font-extrabold text-[#0E2419]">
              <ShieldCheck className="h-4.5 w-4.5 text-[#15803D]" aria-hidden="true" />
              Đổi mật khẩu đăng nhập
            </h2>
            <p className="mt-1 text-xs text-[#3E5649]">
              Sau khi đổi mật khẩu, hệ thống sẽ đăng xuất phiên hiện tại để bạn đăng nhập lại an toàn.
            </p>
            <form onSubmit={(e) => void changePw(e)} className="mt-4 space-y-3.5 text-xs">
              <label className="block font-semibold text-[#0E2419]">
                Mật khẩu hiện tại
                <PasswordInput
                  required
                  autoComplete="current-password"
                  value={curPw}
                  onChange={(e) => setCurPw(e.target.value)}
                  toggleTestId="sf-account-curpw-toggle"
                  wrapperClassName="mt-1"
                  className="w-full rounded-xl border border-[#C7DDD0] px-3 py-2.5 text-base focus:border-[#15803D] focus:outline-none sm:text-sm"
                />
              </label>
              <label className="block font-semibold text-[#0E2419]">
                Mật khẩu mới (tối thiểu 8 ký tự)
                <PasswordInput
                  required
                  minLength={8}
                  autoComplete="new-password"
                  value={newPw}
                  onChange={(e) => setNewPw(e.target.value)}
                  toggleTestId="sf-account-newpw-toggle"
                  wrapperClassName="mt-1"
                  className="w-full rounded-xl border border-[#C7DDD0] px-3 py-2.5 text-base focus:border-[#15803D] focus:outline-none sm:text-sm"
                />
              </label>
              <button
                type="submit"
                className="inline-flex min-h-[44px] items-center rounded-full bg-[#15803D] px-6 text-sm font-bold text-white hover:bg-[#126B32]"
              >
                Cập nhật mật khẩu
              </button>
            </form>
          </section>
        </div>
      ) : null}
    </div>
  );
}

export default function AccountPage() {
  return (
    <Suspense
      fallback={
        <div className="space-y-5">
          <div className="h-48 animate-pulse rounded-3xl bg-[#E9F7EE]" />
          <div className="h-40 animate-pulse rounded-2xl border border-[#E3EDE7] bg-white" />
        </div>
      }
    >
      <AccountWorkspace />
    </Suspense>
  );
}
