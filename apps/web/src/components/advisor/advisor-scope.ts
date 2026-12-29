import type { AdvisorBaseQueryParams } from "@/lib/api/advisor-client";

/** What every tab is asked about: a stretch of days, one store or all, one category or all. */
export type AdvisorScope = Pick<
  AdvisorBaseQueryParams,
  "periodDays" | "startDate" | "endDate" | "locationId" | "category"
>;

export const LOAD_FAILED = "Chưa tải được số liệu cố vấn. Vui lòng thử lại.";
