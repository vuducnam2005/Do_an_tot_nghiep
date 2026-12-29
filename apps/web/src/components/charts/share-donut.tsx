"use client";

import Link from "next/link";
import { Cell, Pie, PieChart } from "recharts";
import { ChartFrame } from "@/components/charts/chart-parts";
import type { Tone } from "@/components/shared/figure-card";
import { formatNumberVi, formatPercentVi } from "@/lib/formatters/retail";
import { cn } from "@/lib/utils";

export interface DonutPart {
  id: string;
  label: string;
  value: number;
  tone: Tone;
  href?: string;
}

/** How a whole divides into a few parts; the list beside it names and counts every part. */
export function ShareDonut({
  parts,
  label,
  unit,
  className,
}: {
  parts: readonly DonutPart[];
  label: string;
  /** Under the total in the middle: "mặt hàng". */
  unit: string;
  className?: string;
}) {
  const total = parts.reduce((sum, part) => sum + part.value, 0);
  return (
    <div
      className={cn(
        "grid items-center gap-4 sm:grid-cols-[minmax(0,13rem)_minmax(0,1fr)]",
        className,
      )}
    >
      <div className="relative mx-auto w-52">
        <ChartFrame height={208} label={label}>
          <PieChart>
            <Pie
              data={parts.filter((part) => part.value > 0)}
              dataKey="value"
              nameKey="label"
              innerRadius={66}
              outerRadius={98}
              paddingAngle={2}
              startAngle={90}
              endAngle={-270}
              stroke="none"
              isAnimationActive={false}
            >
              {parts
                .filter((part) => part.value > 0)
                .map((part) => (
                  <Cell key={part.id} className={`tone-${part.tone}`} fill="var(--tone)" />
                ))}
            </Pie>
          </PieChart>
        </ChartFrame>
        <p className="pointer-events-none absolute inset-0 flex flex-col items-center justify-center text-center">
          <span className="text-2xl font-bold text-on-surface tabular-nums">
            {formatNumberVi(total)}
          </span>
          <span className="text-xs text-text-secondary">{unit}</span>
        </p>
      </div>
      <ul className="space-y-1">
        {parts.map((part) => {
          const row = (
            <>
              <span aria-hidden="true" className="h-3 w-3 shrink-0 rounded-sm bg-[var(--tone)]" />
              <span className="min-w-0 flex-1 text-sm font-medium text-on-surface">
                {part.label}
              </span>
              <span className="text-sm font-bold text-on-surface tabular-nums">
                {formatNumberVi(part.value)}
              </span>
              <span className="w-12 text-right text-xs text-text-secondary tabular-nums">
                {total > 0 ? formatPercentVi((part.value / total) * 100) : "—"}
              </span>
            </>
          );
          const look = "flex min-h-10 items-center gap-2.5 rounded-lg px-2";
          return (
            <li key={part.id} className={`tone-${part.tone}`}>
              {part.href ? (
                <Link
                  href={part.href}
                  className={cn(
                    look,
                    "hover:bg-surface-subtle focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary",
                  )}
                >
                  {row}
                </Link>
              ) : (
                <span className={look}>{row}</span>
              )}
            </li>
          );
        })}
      </ul>
    </div>
  );
}
