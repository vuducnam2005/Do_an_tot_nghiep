"use client";

import Link from "next/link";
import { ArrowRight, CircleCheck, Flag, ShieldAlert, Sprout } from "lucide-react";
import type { AdvisorAccess } from "@/components/advisor/advisor-view";
import { LOAD_FAILED, type AdvisorScope } from "@/components/advisor/advisor-scope";
import { ChartLegend, Panel } from "@/components/charts/chart-parts";
import { PairedBars } from "@/components/charts/paired-bars";
import { ScoreDial } from "@/components/charts/score-dial";
import { ShareDonut } from "@/components/charts/share-donut";
import { describeCard } from "@/components/decisions/decision-list";
import { buildDecisionsHref, describeWork } from "@/components/decisions/policy-helpers";
import type { Tone } from "@/components/shared/figure-card";
import { LoadError } from "@/components/shared/load-state";
import { Skeleton } from "@/components/ui/skeleton";
import { fetchAdvisorOverview } from "@/lib/api/advisor-client";
import { fetchBusinessHealthOverview } from "@/lib/api/client";
import { fetchPolicyBoard } from "@/lib/api/policy-client";
import {
  formatCompactVnd,
  formatCurrencyVnd,
  formatNumberVi,
  formatPercentVi,
} from "@/lib/formatters/retail";
import { useRealtimeDomains } from "@/lib/realtime/system-pulse-client";
import { useRequest } from "@/lib/use-request";
import { cn } from "@/lib/utils";
import type { AdvisorOverviewResponse } from "@/types/advisor";
import type { HealthGrade, HealthPillarKey } from "@/types/health";
import type { ProfitOverview } from "@/types/profit";

const GRADES: Record<HealthGrade, { tone: Tone; word: string }> = {
  EXCELLENT: { tone: "green", word: "Rất khỏe" },
  GOOD: { tone: "blue", word: "Ổn định" },
  WATCH: { tone: "amber", word: "Cần chú ý" },
  CRITICAL: { tone: "red", word: "Đáng lo" },
};

const PARTS: readonly { key: HealthPillarKey; label: string; needsCost?: boolean }[] = [
  { key: "revenue_growth", label: "Sức bán" },
  { key: "inventory_supply", label: "An toàn tồn kho" },
  { key: "profitability_margin", label: "Hiệu quả biên lãi", needsCost: true },
];

const TOP_CATEGORIES = 8;

function HealthPanel({ scope, canViewCost }: { scope: AdvisorScope; canViewCost: boolean }) {
  const { data, error, reload } = useRequest(
    JSON.stringify([scope.periodDays, scope.startDate, scope.endDate, scope.locationId]),
    (signal) =>
      fetchBusinessHealthOverview(
        {
          window_days: scope.periodDays === 7 || scope.periodDays === 90 ? scope.periodDays : 30,
          start_date: scope.startDate,
          end_date: scope.endDate,
          location_id: scope.locationId,
        },
        signal,
      ),
    "Chưa chấm được điểm sức khỏe. Vui lòng thử lại.",
    "advisor-health",
  );
  useRealtimeDomains(
    ["sales", "commerce_orders", "inventory", "products_pricing", "purchasing_finance", "decisions_alerts", "org_ops"],
    () => reload({ silent: true }),
    { debounceMs: 300 },
  );
  return (
    <Panel testId="advisor-health" title="Sức khỏe kinh doanh">
      {error && !data ? (
        <LoadError message={error} onRetry={reload} />
      ) : !data ? (
        <Skeleton className="h-72 rounded-lg" />
      ) : (
        <>
          <ScoreDial
            score={data.overall_score}
            word={GRADES[data.health_grade].word}
            tone={GRADES[data.health_grade].tone}
          />
          <ul className="mt-4 space-y-3">
            {PARTS.map((part) => {
              const pillar = data.pillars.find((item) => item.pillar_key === part.key);
              const hidden = !pillar || (part.needsCost && !canViewCost);
              const grade = hidden ? null : GRADES[pillar.status];
              return (
                <li key={part.key} className={`tone-${grade?.tone ?? "slate"}`}>
                  <span className="flex items-baseline justify-between gap-3 text-sm">
                    <span className="font-medium text-on-surface">{part.label}</span>
                    <span className="tabular-nums">
                      {hidden ? (
                        <span className="text-xs text-text-secondary">Không có quyền xem</span>
                      ) : (
                        <>
                          <span className="mr-2 text-xs font-semibold text-[var(--tone-text)]">
                            {grade?.word}
                          </span>
                          <span className="font-bold text-on-surface">
                            {formatNumberVi(Math.round(pillar.score))}
                          </span>
                        </>
                      )}
                    </span>
                  </span>
                  <span
                    aria-hidden="true"
                    className="mt-1 block h-2 overflow-hidden rounded-full bg-surface-subtle"
                  >
                    <span
                      className="block h-full rounded-full bg-[var(--tone)]"
                      style={{ width: hidden ? 0 : `${Math.max(pillar.score, 1)}%` }}
                    />
                  </span>
                </li>
              );
            })}
          </ul>
          <p className="mt-3 text-xs leading-5 text-text-secondary">
            Điểm chung còn tính cơ cấu hàng, vận hành và độ đầy đủ của số liệu.
          </p>
        </>
      )}
    </Panel>
  );
}

function BriefCard({
  tone,
  title,
  icon: Icon,
  children,
  link,
  testId,
}: {
  tone: Tone;
  title: string;
  icon: typeof Flag;
  children: React.ReactNode;
  link?: { href: string; label: string };
  testId: string;
}) {
  return (
    <section
      data-testid={testId}
      className={cn(
        `tone-${tone}`,
        "flex min-w-0 flex-1 flex-col rounded-xl border border-[var(--tone)]/35 bg-[var(--tone-soft)] p-4",
      )}
    >
      <h3 className="flex items-center gap-2 text-sm font-bold text-[var(--tone-text)]">
        <Icon className="h-4 w-4 shrink-0" aria-hidden="true" />
        {title}
      </h3>
      <div className="mt-2 flex-1 text-sm leading-5 text-on-surface">{children}</div>
      {link ? (
        <Link
          href={link.href}
          className="mt-2 inline-flex items-center gap-1 self-start rounded text-sm font-semibold text-[var(--tone-text)] hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
        >
          {link.label}
          <ArrowRight className="h-4 w-4" aria-hidden="true" />
        </Link>
      ) : null}
    </section>
  );
}

function GrowthCard({ data, salesHref }: { data: AdvisorOverviewResponse; salesHref: string }) {
  const gain = data.largest_gain;
  return (
    <BriefCard
      tone="green"
      title="Điểm sáng tăng trưởng"
      icon={Sprout}
      testId="advisor-growth"
      link={gain ? { href: salesHref, label: "Xem sức bán" } : undefined}
    >
      {gain ? (
        <>
          <p className="line-clamp-2 font-semibold">{gain.product_name}</p>
          <p className="mt-1 tabular-nums">
            Thêm{" "}
            <strong>
              {formatCurrencyVnd(gain.revenue_vnd - (gain.previous_revenue_vnd ?? 0))}
            </strong>{" "}
            so với kỳ trước
          </p>
        </>
      ) : (
        <p>Chưa có mặt hàng nào tăng so với kỳ trước.</p>
      )}
    </BriefCard>
  );
}

function RiskCard({
  data,
  canViewDecisions,
}: {
  data: AdvisorOverviewResponse;
  canViewDecisions: boolean;
}) {
  const risks = [
    { count: data.expired_or_near_7d_lots_count, text: "lô hết hạn trong 7 ngày tới" },
    { count: data.short_products_count, text: "mặt hàng sắp hết tại cơ sở" },
    { count: data.loss_making_products_count ?? 0, text: "mặt hàng bán dưới giá vốn" },
  ].filter((risk) => risk.count > 0);
  return (
    <BriefCard
      tone={risks.length > 0 ? "red" : "green"}
      title="Rủi ro cần chặn"
      icon={risks.length > 0 ? ShieldAlert : CircleCheck}
      testId="advisor-risk"
      link={
        risks.length > 0 && canViewDecisions
          ? {
              href: buildDecisionsHref({ locationId: data.scope.location_id }),
              label: "Mở việc cần quyết định",
            }
          : undefined
      }
    >
      {risks.length === 0 ? (
        <p>Không có lô cận hạn, hàng sắp hết hay hàng bán lỗ.</p>
      ) : (
        <ul className="space-y-1">
          {risks.map((risk) => (
            <li key={risk.text}>
              <strong className="tabular-nums">{formatNumberVi(risk.count)}</strong> {risk.text}
            </li>
          ))}
        </ul>
      )}
    </BriefCard>
  );
}

function FirstActionCard({ locationId }: { locationId: string | null }) {
  const { data, error, reload } = useRequest(
    locationId ?? "",
    (signal) => fetchPolicyBoard({ locationId, pageSize: 1 }, signal),
    "Chưa tải được việc cần quyết định.",
    "advisor-decision-counts",
  );
  useRealtimeDomains(
    ["decisions_alerts", "inventory", "sales", "commerce_orders", "purchasing_finance"],
    () => reload({ silent: true }),
    { debounceMs: 300 },
  );
  const card = data?.cards[0];
  return (
    <BriefCard
      tone="blue"
      title="Hành động ưu tiên số 1"
      icon={Flag}
      testId="advisor-first-action"
      link={
        card
          ? {
              href: buildDecisionsHref({
                locationId: card.location_id,
                productId: card.product_id,
              }),
              label: "Mở để quyết định",
            }
          : undefined
      }
    >
      {card ? (
        <>
          <p className="line-clamp-2 font-semibold">
            {describeWork(card)}: {card.product_name}
          </p>
          <p className="mt-1 tabular-nums">
            {card.location_name} · {describeCard(card)}
          </p>
        </>
      ) : data ? (
        <p>Không còn việc nào cần quyết định.</p>
      ) : (
        <p>{error ?? "Đang xem việc gấp nhất…"}</p>
      )}
    </BriefCard>
  );
}

/** The state of the business in one score, two pictures and three short messages. */
export function OverviewTab({
  scope,
  overview,
  access,
  salesHref,
}: {
  scope: AdvisorScope;
  overview: ProfitOverview;
  access: AdvisorAccess;
  /** The selling tab with the same period, store and category. */
  salesHref: string;
}) {
  const { data, error, loading, reload } = useRequest(
    JSON.stringify(scope),
    (signal) => fetchAdvisorOverview(scope, signal),
    LOAD_FAILED,
    "advisor-overview",
  );
  useRealtimeDomains(
    ["sales", "commerce_orders", "inventory", "products_pricing", "purchasing_finance", "decisions_alerts", "org_ops"],
    () => reload({ silent: true }),
    { debounceMs: 300 },
  );
  const showProfit = overview.can_view_cost;
  const categories = overview.categories.slice(0, TOP_CATEGORIES);
  const mix = Object.fromEntries(
    (data?.operating_mix ?? []).map((item) => [item.key, item.products_count]),
  );
  return (
    <div className="space-y-4">
      <div className="grid gap-4 xl:grid-cols-[minmax(0,21rem)_minmax(0,1fr)]">
        <HealthPanel scope={scope} canViewCost={access.canViewCost} />
        {error && !data ? (
          <LoadError message={error} onRetry={reload} />
        ) : (
          <Panel
            testId="advisor-mix"
            title="Mặt hàng đang ở trạng thái nào"
            note="Mỗi mặt hàng có bán trong hai kỳ gần nhất, hoặc đang cần xử lý tồn"
            className={cn("flex flex-col transition-opacity", loading && data && "opacity-60")}
          >
            {data ? (
              <ShareDonut
                className="my-auto"
                label="Số mặt hàng theo trạng thái"
                unit="mặt hàng"
                parts={[
                  { id: "best", label: "Bán tốt", tone: "green", value: mix.BEST_SELLER ?? 0 },
                  { id: "steady", label: "Ổn định", tone: "blue", value: mix.STEADY ?? 0 },
                  { id: "slow", label: "Bán chậm", tone: "amber", value: mix.SLOW ?? 0 },
                  {
                    id: "stock",
                    label: "Cần xử lý tồn: sắp hết hoặc cận hạn",
                    tone: "red",
                    value: mix.STOCK_ACTION ?? 0,
                  },
                ]}
              />
            ) : (
              <Skeleton className="h-64 rounded-lg" />
            )}
          </Panel>
        )}
      </div>

      <div className="flex flex-col gap-3 lg:flex-row">
        {data ? (
          <>
            <GrowthCard data={data} salesHref={salesHref} />
            <RiskCard data={data} canViewDecisions={access.canViewDecisions} />
          </>
        ) : error ? null : (
          <>
            <Skeleton className="h-36 flex-1 rounded-xl" />
            <Skeleton className="h-36 flex-1 rounded-xl" />
          </>
        )}
        {access.canViewDecisions ? <FirstActionCard locationId={scope.locationId ?? null} /> : null}
      </div>

      {categories.length > 0 ? (
        <Panel
          testId="advisor-categories"
          title={
            showProfit
              ? "Doanh thu & Lãi gộp theo nhóm hàng chủ lực"
              : "Doanh thu theo nhóm hàng chủ lực"
          }
          note={
            overview.categories.length > TOP_CATEGORIES
              ? `${TOP_CATEGORIES} nhóm doanh thu cao nhất trong ${overview.categories.length} nhóm`
              : undefined
          }
          actions={
            showProfit ? (
              <ChartLegend
                entries={[
                  { label: "Doanh thu thuần", color: "var(--chart-revenue)" },
                  { label: "Lãi gộp", color: "var(--chart-profit)" },
                ]}
              />
            ) : undefined
          }
        >
          <PairedBars
            label="Doanh thu và lãi gộp theo nhóm hàng"
            firstColor="var(--chart-revenue)"
            secondColor="var(--chart-profit)"
            bars={categories.map((row) => ({
              id: row.category,
              label: row.category,
              first: row.net_revenue,
              second: row.gross_profit,
              firstText: formatCompactVnd(row.net_revenue),
              secondText:
                row.gross_profit === null
                  ? null
                  : `${row.gross_profit < 0 ? "Lỗ" : "Lãi"} ${formatCompactVnd(Math.abs(row.gross_profit))} · ${formatPercentVi(row.gross_margin_pct)}`,
            }))}
          />
        </Panel>
      ) : null}
    </div>
  );
}
