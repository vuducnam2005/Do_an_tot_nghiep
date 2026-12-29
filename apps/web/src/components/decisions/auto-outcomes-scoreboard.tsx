"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import {
  Award,
  CheckCircle2,
  ExternalLink,
  PiggyBank,
  ShieldCheck,
  TrendingUp,
} from "lucide-react";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { fetchAutoOutcomes } from "@/lib/api/policy-client";
import {
  formatCompactVnd,
  formatCurrencyVnd,
  formatDateTimeVi,
  formatNumberVi,
} from "@/lib/formatters/retail";
import { formatUserFacingError } from "@/lib/plain-language";
import { cn } from "@/lib/utils";
import type { AutoOutcomeItem, AutoOutcomeScoreboardResponse } from "@/types/policy-board";

const CATEGORY_TONE: Record<AutoOutcomeItem["category"], string> = {
  TRANSFER: "border-blue-200 bg-blue-50 text-blue-700",
  PURCHASE: "border-amber-200 bg-amber-50 text-amber-800",
  PRICE_UPDATE: "border-violet-200 bg-violet-50 text-violet-700",
  CLEARANCE: "border-orange-200 bg-orange-50 text-orange-800",
  REORDER_LEVEL: "border-teal-200 bg-teal-50 text-teal-700",
};

/** Pillar 5: Automatic ROI Outcome Scoreboard comparing live Before vs After metrics with zero manual entry. */
export function AutoOutcomesScoreboard({ locationId }: { locationId: string | null }) {
  const [windowDays, setWindowDays] = useState<7 | 30>(30);
  const [data, setData] = useState<AutoOutcomeScoreboardResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [reloadTick, setReloadTick] = useState(0);

  useEffect(() => {
    const ctrl = new AbortController();
    setLoading(true);
    setError("");
    fetchAutoOutcomes({ windowDays, locationId }, ctrl.signal)
      .then((res) => setData(res))
      .catch((failure) => {
        if (failure instanceof DOMException && failure.name === "AbortError") return;
        setError(
          formatUserFacingError(
            failure,
            "Chưa tải được bảng điểm hiệu quả tự động. Vui lòng thử lại.",
          ),
        );
      })
      .finally(() => setLoading(false));
    return () => ctrl.abort();
  }, [windowDays, locationId, reloadTick]);

  return (
    <section
      aria-label="Bảng điểm hiệu quả ra quyết định tự động"
      data-testid="auto-outcomes-scoreboard"
      className="space-y-4 rounded-xl border border-emerald-200 bg-surface p-4 shadow-[0_1px_3px_rgba(16,42,67,0.06)]"
    >
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <h2 className="flex items-center gap-2 text-base font-bold text-on-surface">
            <Award className="h-5 w-5 text-emerald-600" aria-hidden="true" />
            Bảng Điểm Hiệu Quả Ra Quyết Định Tự Động (Auto-ROI)
          </h2>
          <p className="mt-0.5 text-xs text-text-secondary">
            Tự động đối chiếu phiếu điều chuyển, phiếu nhập hàng, lịch sử đổi giá và xả cận hạn với doanh thu &amp; tồn kho thực tế mà không cần nhập tay.
          </p>
        </div>
        <div className="flex items-center gap-1.5">
          {([7, 30] as const).map((days) => (
            <button
              key={days}
              type="button"
              onClick={() => setWindowDays(days)}
              className={cn(
                "h-8 cursor-pointer rounded-full border px-3 text-xs font-semibold transition-colors",
                windowDays === days
                  ? "border-emerald-600 bg-emerald-50 text-emerald-800"
                  : "border-border bg-surface text-text-secondary hover:border-emerald-400",
              )}
            >
              {days} ngày qua
            </button>
          ))}
        </div>
      </div>

      {error ? (
        <div role="alert" className="flex items-center justify-between gap-3 rounded-lg border border-danger-border bg-danger-bg px-3.5 py-2.5 text-xs text-danger-text">
          <span>{error}</span>
          <Button size="sm" variant="outline" onClick={() => setReloadTick((v) => v + 1)}>
            Thử lại
          </Button>
        </div>
      ) : loading && !data ? (
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 xl:grid-cols-4">
          {[0, 1, 2, 3].map((idx) => (
            <Skeleton key={idx} className="h-24 w-full rounded-xl" />
          ))}
        </div>
      ) : data ? (
        <>
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 xl:grid-cols-4">
            <div className="rounded-xl border border-border bg-surface-subtle/60 p-3.5">
              <div className="flex items-center justify-between">
                <span className="text-xs font-medium text-text-secondary">
                  Quyết định đã thực thi
                </span>
                <CheckCircle2 className="h-4 w-4 text-emerald-600" aria-hidden="true" />
              </div>
              <p className="mt-1.5 text-2xl font-bold text-on-surface tabular-nums">
                {formatNumberVi(data.total_executed_count)}
              </p>
              <p className="mt-1 text-[11px] text-text-secondary tabular-nums">
                {data.transfer_count} điều chuyển · {data.purchase_count} nhập hàng ·{" "}
                {data.price_update_count} đổi giá · {data.clearance_count} xả tồn
              </p>
            </div>

            <div className="rounded-xl border border-blue-200 bg-blue-50/50 p-3.5">
              <div className="flex items-center justify-between">
                <span className="text-xs font-medium text-blue-800">
                  Vốn tiết kiệm nhờ điều chuyển
                </span>
                <PiggyBank className="h-4 w-4 text-blue-600" aria-hidden="true" />
              </div>
              <p className="mt-1.5 text-2xl font-bold text-blue-900 tabular-nums">
                {data.cost_visible && data.total_capital_saved_vnd !== null
                  ? `+${formatCompactVnd(data.total_capital_saved_vnd)}`
                  : "Theo phân quyền"}
              </p>
              <p className="mt-1 text-[11px] text-blue-800">
                Không phải chi tiền mặt mua ngoài
              </p>
            </div>

            <div className="rounded-xl border border-emerald-200 bg-emerald-50/50 p-3.5">
              <div className="flex items-center justify-between">
                <span className="text-xs font-medium text-emerald-800">
                  Doanh thu sau quyết định
                </span>
                <TrendingUp className="h-4 w-4 text-emerald-600" aria-hidden="true" />
              </div>
              <p className="mt-1.5 text-2xl font-bold text-emerald-900 tabular-nums">
                +{formatCompactVnd(data.post_decision_revenue_vnd)}
              </p>
              <p className="mt-1 text-[11px] text-emerald-800">
                Phát sinh thực tế trên các mặt hàng đã xử lý
              </p>
            </div>

            <div className="rounded-xl border border-teal-200 bg-teal-50/50 p-3.5">
              <div className="flex items-center justify-between">
                <span className="text-xs font-medium text-teal-800">
                  Thoát đứt hàng / bán lỗ
                </span>
                <ShieldCheck className="h-4 w-4 text-teal-600" aria-hidden="true" />
              </div>
              <p className="mt-1.5 text-2xl font-bold text-teal-900 tabular-nums">
                {formatNumberVi(data.rescued_items_count)}
              </p>
              <p className="mt-1 text-[11px] text-teal-800">
                Mặt hàng đã về ngưỡng tồn &amp; biên an toàn
              </p>
            </div>
          </div>

          {data.items.length === 0 ? (
            <p className="rounded-lg border border-border bg-surface-subtle px-4 py-3 text-xs text-text-secondary">
              Chưa có quyết định thực thi tự động nào trong {windowDays} ngày qua tại phạm vi đã chọn.
            </p>
          ) : (
            <div className="overflow-x-auto rounded-xl border border-border">
              <table className="w-full min-w-[680px] text-left text-xs">
                <thead className="border-b border-border bg-surface-subtle text-[11px] font-semibold uppercase tracking-wide text-text-secondary">
                  <tr>
                    <th className="px-3.5 py-2.5">Hành động &amp; Thời gian</th>
                    <th className="px-3.5 py-2.5">Mặt hàng &amp; Cơ sở</th>
                    <th className="px-3.5 py-2.5">Đối chiếu Trước → Sau</th>
                    <th className="px-3.5 py-2.5 text-right">Hiệu quả thực tế</th>
                    <th className="px-3.5 py-2.5 text-right">Chứng từ</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-border bg-surface">
                  {data.items.slice(0, 15).map((item) => (
                    <tr key={item.item_id} className="hover:bg-surface-subtle/50">
                      <td className="px-3.5 py-2.5 align-top">
                        <span
                          className={cn(
                            "inline-block rounded-full border px-2 py-0.5 text-[11px] font-semibold",
                            CATEGORY_TONE[item.category],
                          )}
                        >
                          {item.category_label_vi}
                        </span>
                        <span className="mt-1 block text-[11px] text-text-secondary tabular-nums">
                          {formatDateTimeVi(item.executed_at)}
                        </span>
                      </td>
                      <td className="px-3.5 py-2.5 align-top">
                        <p className="font-semibold text-on-surface">{item.product_name}</p>
                        <p className="text-[11px] text-text-secondary">{item.location_name}</p>
                      </td>
                      <td className="px-3.5 py-2.5 align-top">
                        <p className="text-text-secondary">{item.before_summary_vi}</p>
                        <p className="mt-0.5 font-semibold text-on-surface">
                          → {item.after_summary_vi}
                        </p>
                      </td>
                      <td className="px-3.5 py-2.5 text-right align-top tabular-nums">
                        {item.capital_saved_vnd !== null && item.capital_saved_vnd > 0 ? (
                          <p className="font-bold text-blue-700">
                            Tiết kiệm +{formatCurrencyVnd(item.capital_saved_vnd)}
                          </p>
                        ) : null}
                        {item.post_revenue_vnd > 0 ? (
                          <p className="font-bold text-emerald-700">
                            Thu sau quyết định +{formatCurrencyVnd(item.post_revenue_vnd)}
                          </p>
                        ) : null}
                        <span className="text-[11px] text-text-secondary">
                          {item.status_label_vi}
                        </span>
                      </td>
                      <td className="px-3.5 py-2.5 text-right align-top">
                        <Link
                          href={item.href}
                          className="inline-flex items-center gap-1 font-semibold text-primary hover:underline"
                        >
                          {item.code}
                          <ExternalLink className="h-3 w-3" aria-hidden="true" />
                        </Link>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </>
      ) : null}
    </section>
  );
}
