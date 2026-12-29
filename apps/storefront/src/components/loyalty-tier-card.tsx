"use client";

import { useEffect, useMemo, useState } from "react";
import Link from "next/link";
import {
  ArrowRight,
  Award,
  Check,
  Coins,
  Crown,
  Gem,
  History,
  ShoppingBag,
  Sparkles,
  TrendingDown,
  TrendingUp,
} from "lucide-react";
import {
  formatDateTimeVi,
  formatVnd,
  sfFetch,
  type CustomerLoyaltyAccount,
  type LoyaltyTierCode,
} from "@/lib/api";

const TIER_MILESTONES: readonly {
  code: LoyaltyTierCode;
  label: string;
  minPoints: number;
  spendHint: string;
}[] = [
  { code: "MEMBER", label: "Thành viên", minPoints: 0, spendHint: "Mở tài khoản" },
  { code: "SILVER", label: "Bạc", minPoints: 2000, spendHint: "Từ 2.000 điểm" },
  { code: "GOLD", label: "Vàng", minPoints: 10000, spendHint: "Từ 10.000 điểm" },
  { code: "DIAMOND", label: "Kim cương", minPoints: 30000, spendHint: "Từ 30.000 điểm" },
];

export interface MembershipMetalSpec {
  surfaceClass: string;
  textureClass: string;
  rimClass: string;
  badgeClass: string;
  accentTextClass: string;
  progressFillClass: string;
  materialLabelVi: string;
  hasFoilSweep: boolean;
}

/**
 * Tactile precious-metal material specs keyed to the customer's real LoyaltyTierCode.
 * MEMBER: Deep Velvet Emerald Silk
 * SILVER: Brushed Platinum Shimmer
 * GOLD: Royal 24K Gold Foil Sweep
 * DIAMOND: Prismatic Diamond Hologram
 */
export function getMembershipMetalTheme(tierCode: LoyaltyTierCode | string | undefined): MembershipMetalSpec {
  switch (tierCode) {
    case "DIAMOND":
      return {
        surfaceClass:
          "bg-gradient-to-br from-[#0B1120] via-[#1E3A8A] to-[#0F766E] shadow-[0_20px_48px_-20px_rgba(30,58,138,0.82)]",
        textureClass: "sf-diamond-prism",
        rimClass: "ring-1 ring-inset ring-[#93C5FD]/45",
        badgeClass: "border-[#93C5FD]/50 bg-white/15 text-[#E0F2FE]",
        accentTextClass: "text-[#BAE6FD]",
        progressFillClass: "bg-gradient-to-r from-[#38BDF8] via-[#A78BFA] to-[#FDE68A]",
        materialLabelVi: "Pha lê đa sắc lăng kính",
        hasFoilSweep: true,
      };
    case "GOLD":
      return {
        surfaceClass:
          "bg-gradient-to-br from-[#612B06] via-[#B45309] to-[#D97706] shadow-[0_20px_48px_-20px_rgba(180,83,9,0.78)]",
        textureClass: "sf-metal-brushed",
        rimClass: "ring-1 ring-inset ring-[#FDE68A]/55",
        badgeClass: "border-[#FDE68A]/55 bg-white/15 text-[#FEF9C3]",
        accentTextClass: "text-[#FEF08A]",
        progressFillClass: "bg-gradient-to-r from-[#FEF08A] via-[#FDE047] to-[#FFFFFF]",
        materialLabelVi: "Vàng hoàng gia 24K ánh kim",
        hasFoilSweep: true,
      };
    case "SILVER":
      return {
        surfaceClass:
          "bg-gradient-to-br from-[#273449] via-[#526580] to-[#7B8FA8] shadow-[0_20px_46px_-20px_rgba(51,65,85,0.78)]",
        textureClass: "sf-metal-brushed",
        rimClass: "ring-1 ring-inset ring-white/40",
        badgeClass: "border-white/40 bg-white/15 text-[#F8FAFC]",
        accentTextClass: "text-[#E2E8F0]",
        progressFillClass: "bg-gradient-to-r from-[#E2E8F0] via-[#FFFFFF] to-[#CBD5E1]",
        materialLabelVi: "Bạch kim phay xước ánh bạc",
        hasFoilSweep: true,
      };
    default:
      return {
        surfaceClass:
          "bg-gradient-to-br from-[#07361C] via-[#0F5D30] to-[#15803D] shadow-[0_18px_40px_-24px_rgba(11,83,41,0.78)]",
        textureClass: "sf-metal-brushed",
        rimClass: "ring-1 ring-inset ring-[#86EFAC]/30",
        badgeClass: "border-[#86EFAC]/35 bg-white/15 text-[#DCFCE7]",
        accentTextClass: "text-[#BBF7D0]",
        progressFillClass: "bg-gradient-to-r from-[#86EFAC] via-[#4ADE80] to-[#FDE68A]",
        materialLabelVi: "Lụa ngọc lục bảo",
        hasFoilSweep: false,
      };
  }
}

type LedgerFilter = "ALL" | "EARN" | "REDEEM" | "OTHER";

export interface LoyaltyTierCardProps {
  /** Optional pre-fetched loyalty account from /account so we avoid duplicate fetches. */
  initialLoyalty?: CustomerLoyaltyAccount | null;
  /** True while parent is loading initialLoyalty. */
  externalLoading?: boolean;
}

export function LoyaltyTierCard({
  initialLoyalty,
  externalLoading = false,
}: LoyaltyTierCardProps = {}) {
  const isControlled = initialLoyalty !== undefined;
  const [fetchedLoyalty, setFetchedLoyalty] = useState<CustomerLoyaltyAccount | null>(null);
  const [internalLoading, setInternalLoading] = useState(!isControlled);
  const [ledgerFilter, setLedgerFilter] = useState<LedgerFilter>("ALL");

  useEffect(() => {
    if (isControlled) return;
    let active = true;
    sfFetch<CustomerLoyaltyAccount>("account/loyalty")
      .then((res) => {
        if (active) setFetchedLoyalty(res);
      })
      .catch(() => {
        if (active) setFetchedLoyalty(null);
      })
      .finally(() => {
        if (active) setInternalLoading(false);
      });
    return () => {
      active = false;
    };
  }, [isControlled]);

  const loyalty = isControlled ? initialLoyalty : fetchedLoyalty;
  const loading = isControlled ? externalLoading : internalLoading;

  const filteredLedger = useMemo(() => {
    const rows = loyalty?.recent_ledger ?? [];
    if (ledgerFilter === "ALL") return rows;
    if (ledgerFilter === "EARN") return rows.filter((r) => r.entry_type === "EARN_ORDER");
    if (ledgerFilter === "REDEEM") return rows.filter((r) => r.entry_type === "REDEEM_CHECKOUT");
    return rows.filter(
      (r) => r.entry_type !== "EARN_ORDER" && r.entry_type !== "REDEEM_CHECKOUT",
    );
  }, [loyalty, ledgerFilter]);

  if (loading) {
    return (
      <div className="space-y-4">
        <div className="h-48 animate-pulse rounded-2xl border border-[#E3EDE7] bg-white p-5" />
        <div className="h-56 animate-pulse rounded-2xl border border-[#E3EDE7] bg-white p-5" />
      </div>
    );
  }
  if (!loyalty) return null;

  const currentTierIndex = Math.max(
    0,
    TIER_MILESTONES.findIndex((t) => t.code === loyalty.tier_code),
  );
  const metal = getMembershipMetalTheme(loyalty.tier_code);
  const progressPct = Math.min(100, Math.max(0, loyalty.tier_progress_pct));

  return (
    <section
      data-testid="sf-loyalty-tier-card"
      data-loyalty-tier={loyalty.tier_code}
      aria-label="Hạng hội viên và điểm thưởng"
      className="space-y-5"
    >
      {/* Tactile Precious-Metal Physical Membership Card */}
      <div
        data-testid="sf-loyalty-metal-card"
        className={`relative overflow-hidden rounded-3xl p-5 text-white sm:p-6 ${metal.surfaceClass} ${metal.rimClass}`}
      >
        <div
          aria-hidden="true"
          className={`pointer-events-none absolute inset-0 ${metal.textureClass}`}
        />
        {metal.hasFoilSweep ? (
          <span
            aria-hidden="true"
            className="sf-holo-foil pointer-events-none absolute inset-y-0 left-0 w-[44%] opacity-70"
          />
        ) : null}
        <div
          aria-hidden="true"
          className="pointer-events-none absolute -right-14 -top-16 h-48 w-48 rounded-full bg-white/15 blur-3xl"
        />

        <div className="relative z-10 flex flex-col justify-between gap-4 sm:flex-row sm:items-center">
          <div className="space-y-2">
            <div className="flex flex-wrap items-center gap-2">
              <span
                className={`inline-flex items-center gap-1.5 rounded-full border px-3 py-0.5 text-xs font-extrabold ${metal.badgeClass}`}
              >
                {loyalty.tier_code === "DIAMOND" ? (
                  <Gem className="h-3.5 w-3.5" aria-hidden="true" />
                ) : loyalty.tier_code === "GOLD" ? (
                  <Crown className="h-3.5 w-3.5" aria-hidden="true" />
                ) : (
                  <Award className="h-3.5 w-3.5" aria-hidden="true" />
                )}
                Hạng {loyalty.tier_label_vi}
              </span>
              <span className="text-[11px] font-semibold text-white/75">
                {metal.materialLabelVi}
              </span>
            </div>

            <div className="flex flex-wrap items-baseline gap-2.5 tabular-nums">
              <span className="text-3xl font-black tracking-tight text-white">
                {loyalty.points_balance.toLocaleString("vi-VN")}
              </span>
              <span className={`text-sm font-bold ${metal.accentTextClass}`}>
                điểm khả dụng (= {formatVnd(loyalty.points_balance_vnd)})
              </span>
            </div>

            <div className="max-w-md space-y-1">
              <div className="flex items-center justify-between gap-2 text-[11.5px] text-white/85">
                <span>
                  {loyalty.next_tier_label_vi
                    ? `Tích thêm ${loyalty.points_to_next_tier.toLocaleString("vi-VN")} điểm để lên hạng ${loyalty.next_tier_label_vi}`
                    : "Bạn đã chinh phục hạng hội viên cao nhất"}
                </span>
                <span className={`font-extrabold tabular-nums ${metal.accentTextClass}`}>
                  {Math.round(progressPct)}%
                </span>
              </div>
              <div className="h-2 w-full overflow-hidden rounded-full bg-black/25">
                <div
                  style={{ transform: `scaleX(${Math.max(0.03, progressPct / 100)})` }}
                  className={`h-full origin-left rounded-full transition-transform duration-500 ease-out ${metal.progressFillClass}`}
                />
              </div>
            </div>
          </div>

          <div className="flex shrink-0 flex-col items-start gap-2 sm:items-end">
            <span className="rounded-xl border border-white/20 bg-black/20 px-3 py-1.5 text-[11px] font-bold tracking-wider text-white/95">
              HỘI VIÊN · {loyalty.tier_label_vi.toUpperCase()}
            </span>
            <Link
              href="/cart"
              className="sf-btn-sheen inline-flex min-h-[38px] items-center gap-1.5 rounded-full bg-white px-4 text-xs font-extrabold text-[#0E2419] shadow-sm transition hover:bg-[#ECFDF5]"
            >
              <ShoppingBag className="h-3.5 w-3.5 text-[#15803D]" aria-hidden="true" />
              Dùng điểm khi mua
            </Link>
          </div>
        </div>
      </div>

      {/* Top 2-column Conversion & Tier Progress Grid */}
      <div className="grid gap-5 lg:grid-cols-12">
        {/* Left: Transparent Point Rules & Real-World Examples */}
        <div className="space-y-4 rounded-2xl border border-[#E3EDE7] bg-white p-5 lg:col-span-7">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <h2 className="flex items-center gap-2 text-base font-extrabold text-[#0E2419]">
                <Coins className="h-4.5 w-4.5 text-[#15803D]" aria-hidden="true" />
                Cơ chế tích &amp; đổi điểm thưởng
              </h2>
              <p className="mt-0.5 text-xs text-[#5D7367]">
                Đơn giản, minh bạch, tự động cộng ngay sau khi thanh toán thành công.
              </p>
            </div>
          </div>

          <div className="grid gap-3 sm:grid-cols-2">
            <div className="rounded-xl border border-[#DCECE2] bg-[#F4FAF6] p-3.5">
              <p className="text-xs font-bold text-[#0B5329]">1. Cách tích điểm</p>
              <p className="mt-1 text-lg font-black tabular-nums text-[#15803D]">
                {formatVnd(loyalty.earn_step_vnd)} = 1 điểm
              </p>
              <ul className="mt-2 space-y-1 text-xs text-[#3E5649] tabular-nums">
                <li>• Mua 2.000 ₫ (vd: kẹo mút) → nhận ngay <strong>+2 điểm</strong></li>
                <li>• Mua 100.000 ₫ → nhận ngay <strong>+100 điểm</strong></li>
              </ul>
            </div>

            <div className="rounded-xl border border-[#DCECE2] bg-[#F4FAF6] p-3.5">
              <p className="text-xs font-bold text-[#0B5329]">2. Cách dùng điểm giảm giá</p>
              <p className="mt-1 text-lg font-black tabular-nums text-[#15803D]">
                1 điểm = {formatVnd(loyalty.point_value_vnd)}
              </p>
              <ul className="mt-2 space-y-1 text-xs text-[#3E5649] tabular-nums">
                <li>• <strong>1.000 điểm = giảm {formatVnd(1000 * loyalty.point_value_vnd)}</strong> trực tiếp tại bước Thanh toán</li>
                <li>• Áp dụng tối đa <strong>{loyalty.max_redeem_pct}%</strong> giá trị hàng hóa mỗi đơn</li>
              </ul>
            </div>
          </div>

          {/* Current Wallet Summary Bar */}
          <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-[#B7E4C7] bg-[#ECFDF5] px-4 py-3 text-xs">
            <div className="flex flex-wrap items-center gap-x-5 gap-y-1 tabular-nums">
              <div>
                <span className="text-[#3E5649]">Điểm khả dụng: </span>
                <strong className="text-sm font-black text-[#0B5329]">
                  {loyalty.points_balance.toLocaleString("vi-VN")} điểm (= {formatVnd(loyalty.points_balance_vnd)})
                </strong>
              </div>
              <div>
                <span className="text-[#3E5649]">Tổng đã tích: </span>
                <strong className="font-bold text-[#0E2419]">
                  {loyalty.lifetime_earned_points.toLocaleString("vi-VN")} điểm
                </strong>
              </div>
              <div>
                <span className="text-[#3E5649]">Đã đổi giảm giá: </span>
                <strong className="font-bold text-[#0E2419]">
                  {loyalty.lifetime_redeemed_points.toLocaleString("vi-VN")} điểm
                </strong>
              </div>
            </div>
          </div>
        </div>

        {/* Right: 4-Tier Membership Roadmap */}
        <div className="space-y-4 rounded-2xl border border-[#E3EDE7] bg-white p-5 lg:col-span-5">
          <div className="flex items-center justify-between gap-2">
            <h2 className="flex items-center gap-2 text-base font-extrabold text-[#0E2419]">
              <Award className="h-4.5 w-4.5 text-[#15803D]" aria-hidden="true" />
              Lộ trình hạng hội viên
            </h2>
            <span className="inline-flex items-center gap-1 rounded-full bg-[#E9F7EE] px-2.5 py-0.5 text-xs font-bold text-[#0B5329]">
              <Sparkles className="h-3 w-3" aria-hidden="true" />
              {loyalty.tier_label_vi}
            </span>
          </div>

          <div className="space-y-2.5">
            {TIER_MILESTONES.map((tier, idx) => {
              const reached = idx <= currentTierIndex;
              const isCurrent = idx === currentTierIndex;
              return (
                <div
                  key={tier.code}
                  className={`flex items-center justify-between gap-3 rounded-xl border px-3.5 py-2.5 text-xs ${
                    isCurrent
                      ? "border-[#15803D] bg-[#ECFDF5]"
                      : reached
                        ? "border-[#DCECE2] bg-[#FAFDFB]"
                        : "border-[#EEF5F0] bg-white"
                  }`}
                >
                  <div className="flex items-center gap-2.5">
                    <span
                      className={`flex h-6 w-6 shrink-0 items-center justify-center rounded-full text-[11px] font-bold ${
                        reached
                          ? "bg-[#15803D] text-white"
                          : "border border-[#C7DDD0] bg-[#F7FAF8] text-[#6B7F74]"
                      }`}
                    >
                      {reached ? <Check className="h-3.5 w-3.5" aria-hidden="true" /> : idx + 1}
                    </span>
                    <div>
                      <p className="font-bold text-[#0E2419]">
                        Hạng {tier.label}
                        {isCurrent ? (
                          <span className="ml-1.5 rounded-full bg-[#15803D] px-2 py-0.5 text-[10px] font-semibold text-white">
                            Hiện tại
                          </span>
                        ) : null}
                      </p>
                      <p className="text-[11px] text-[#5D7367]">{tier.spendHint}</p>
                    </div>
                  </div>
                  <span className="shrink-0 font-bold tabular-nums text-[#3E5649]">
                    {tier.minPoints.toLocaleString("vi-VN")} đ
                  </span>
                </div>
              );
            })}
          </div>

          <p className="rounded-xl bg-[#F7FAF8] px-3.5 py-2.5 text-xs text-[#3E5649]">
            {loyalty.next_tier_label_vi ? (
              <>
                Tích thêm{" "}
                <strong className="text-[#0B5329] tabular-nums">
                  {loyalty.points_to_next_tier.toLocaleString("vi-VN")} điểm
                </strong>{" "}
                để thăng hạng <strong>{loyalty.next_tier_label_vi}</strong> (tiến độ hiện tại{" "}
                <strong className="tabular-nums">{Math.round(loyalty.tier_progress_pct)}%</strong>).
              </>
            ) : (
              "Bạn đang đạt hạng hội viên cao nhất của hệ thống."
            )}
          </p>
        </div>
      </div>

      {/* Points Ledger History */}
      <div className="rounded-2xl border border-[#E3EDE7] bg-white p-5">
        <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
          <div>
            <h2 className="flex items-center gap-2 text-base font-extrabold text-[#0E2419]">
              <History className="h-4 w-4 text-[#15803D]" aria-hidden="true" />
              Sao kê lịch sử điểm thưởng
            </h2>
            <p className="mt-0.5 text-xs text-[#5D7367]">
              Ghi nhận từng lượt cộng điểm từ đơn đã thanh toán, đổi điểm giảm giá hoặc hoàn điểm khi hủy đơn.
            </p>
          </div>

          <div className="flex flex-wrap items-center gap-1.5 text-xs">
            {(
              [
                { key: "ALL", label: "Tất cả" },
                { key: "EARN", label: "Cộng điểm (+)" },
                { key: "REDEEM", label: "Đã đổi (-)" },
                { key: "OTHER", label: "Hoàn / Khác" },
              ] as const
            ).map((opt) => (
              <button
                key={opt.key}
                type="button"
                onClick={() => setLedgerFilter(opt.key)}
                className={`rounded-full px-3 py-1 font-semibold transition ${
                  ledgerFilter === opt.key
                    ? "bg-[#15803D] text-white"
                    : "bg-[#F4FAF6] text-[#3E5649] hover:bg-[#E7F4EC]"
                }`}
              >
                {opt.label}
              </button>
            ))}
          </div>
        </div>

        {filteredLedger.length === 0 ? (
          <div className="mt-4 rounded-xl border border-dashed border-[#DCECE2] bg-[#FAFDFB] px-4 py-7 text-center">
            <p className="text-sm font-semibold text-[#0E2419]">
              {loyalty.recent_ledger.length === 0
                ? "Chưa có giao dịch điểm nào."
                : "Không có giao dịch nào trong nhóm lọc này."}
            </p>
            <p className="mt-1 text-xs text-[#5D7367]">
              Điểm sẽ tự động cộng ngay sau khi đơn hàng thanh toán thành công (1.000 ₫ = 1 điểm).
            </p>
            <Link
              href="/products"
              className="mt-3 inline-flex min-h-[36px] items-center gap-1.5 rounded-full bg-[#15803D] px-4 text-xs font-bold text-white hover:bg-[#126B32]"
            >
              Mua sắm tích điểm ngay
              <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
            </Link>
          </div>
        ) : (
          <ul className="mt-4 divide-y divide-[#EEF5F0] text-xs">
            {filteredLedger.map((row) => {
              const positive = row.points_delta > 0;
              return (
                <li
                  key={row.entry_id}
                  className="flex items-center justify-between gap-3 py-3"
                >
                  <div className="flex min-w-0 items-start gap-3">
                    <span
                      className={`mt-0.5 flex h-8 w-8 shrink-0 items-center justify-center rounded-full ${
                        positive
                          ? "bg-[#E9F7EE] text-[#15803D]"
                          : "bg-[#FEF2F2] text-[#DC2626]"
                      }`}
                    >
                      {positive ? (
                        <TrendingUp className="h-4 w-4" aria-hidden="true" />
                      ) : (
                        <TrendingDown className="h-4 w-4" aria-hidden="true" />
                      )}
                    </span>
                    <div className="min-w-0">
                      <p className="text-sm font-bold text-[#0E2419]">{row.entry_label_vi}</p>
                      <p className="mt-0.5 text-xs text-[#4D6357]">{row.summary_vi}</p>
                      <p className="mt-1 text-[11px] text-[#6B7F74] tabular-nums">
                        {formatDateTimeVi(row.created_at)}
                        {row.order_code ? ` · Mã đơn ${row.order_code}` : ""}
                      </p>
                    </div>
                  </div>
                  <div className="shrink-0 text-right tabular-nums">
                    <p
                      className={`text-sm font-black ${
                        positive ? "text-[#15803D]" : "text-[#DC2626]"
                      }`}
                    >
                      {positive
                        ? `+${row.points_delta.toLocaleString("vi-VN")}`
                        : row.points_delta.toLocaleString("vi-VN")}{" "}
                      điểm
                    </p>
                    <p className="text-[11px] font-medium text-[#5D7367]">
                      ({positive ? "+" : "-"}
                      {formatVnd(Math.abs(row.vnd_value))})
                    </p>
                    <p className="mt-0.5 text-[11px] text-[#6B7F74]">
                      Số dư: {row.balance_after.toLocaleString("vi-VN")} điểm
                    </p>
                  </div>
                </li>
              );
            })}
          </ul>
        )}
      </div>
    </section>
  );
}
