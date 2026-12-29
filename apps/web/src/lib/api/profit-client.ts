import { requestJson } from "@/lib/api/client";
import { toQuery } from "@/lib/api/query";
import type { ProfitGrain, ProfitOverview } from "@/types/profit";

export interface ProfitQuery {
  startDate?: string | null;
  endDate?: string | null;
  /** Counts back from the last day with recorded sales. */
  lastDays?: number | null;
  monthToDate?: boolean;
  /** Reads today's live PostgreSQL ledger in Vietnam time (UTC+7). */
  today?: boolean;
  locationId?: string | null;
  category?: string | null;
  grain?: ProfitGrain;
}

export function fetchProfitOverview(
  query: ProfitQuery,
  signal?: AbortSignal,
): Promise<ProfitOverview> {
  return requestJson<ProfitOverview>(
    `/api/v1/dashboard/profit-overview${toQuery({
      start_date: query.startDate,
      end_date: query.endDate,
      last_days: query.lastDays,
      month_to_date: query.monthToDate,
      today: query.today ? true : undefined,
      location_id: query.locationId,
      category: query.category,
      grain: query.grain,
    })}`,
    { signal },
  );
}

export function fetchDashboardLiveToday(
  query: Pick<ProfitQuery, "locationId" | "category">,
  signal?: AbortSignal,
): Promise<ProfitOverview> {
  return requestJson<ProfitOverview>(
    `/api/v1/dashboard/live-today${toQuery({
      location_id: query.locationId,
      category: query.category,
    })}`,
    { signal },
  );
}

export function buildDashboardLiveTodayStreamUrl(
  query: Pick<ProfitQuery, "locationId" | "category">,
): string {
  return `/api/v1/dashboard/live-today/stream${toQuery({
    location_id: query.locationId,
    category: query.category,
  })}`;
}
