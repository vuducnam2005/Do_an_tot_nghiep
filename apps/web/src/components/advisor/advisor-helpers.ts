import type { Tone } from "@/components/shared/figure-card";
import type { AdvisorTabKey } from "@/types/advisor";

const TABS: readonly AdvisorTabKey[] = ["overview", "sales", "inventory", "profit", "actions"];

export function parseAdvisorTabParam(raw: string | null): AdvisorTabKey {
  return TABS.find((tab) => tab === raw) ?? "overview";
}

/** How long a lot still has, and the colour that goes with it. */
export function describeExpiry(days: number | null): { text: string; tone: Tone } {
  if (days === null) return { text: "Chưa có hạn dùng", tone: "slate" };
  if (days < 0) return { text: `Quá hạn ${-days} ngày`, tone: "red" };
  if (days === 0) return { text: "Hết hạn hôm nay", tone: "red" };
  return { text: `Còn ${days} ngày`, tone: days <= 7 ? "red" : days <= 30 ? "orange" : "green" };
}

/** The forecast of one product, one store, one category or everything, in that order. */
export function buildForecastingHrefFromAdvisor(target: {
  productId?: string | null;
  category?: string | null;
  locationId?: string | null;
}): string {
  const search = new URLSearchParams();
  const productId = target.productId?.trim();
  const category = target.category?.trim();
  const locationId = target.locationId?.trim();
  if (productId) {
    search.set("scope_type", "product");
    search.set("product_id", productId);
    search.set("target_metric", "quantity");
  } else if (locationId) {
    search.set("scope_type", "location");
    search.set("location_id", locationId);
  } else if (category) {
    search.set("scope_type", "category");
    search.set("category", category);
  }
  const text = search.toString();
  return text ? `/forecasting?${text}` : "/forecasting";
}
