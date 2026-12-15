import { redirect } from "next/navigation";
import {
  buildAdvisorHref,
  parseAdvisorFiltersFromSearchParams,
  parseAdvisorTabParam,
} from "@/components/advisor/advisor-helpers";

type SearchParamsRecord = Record<string, string | string[] | undefined>;

export default async function AdvisorSubTabRedirectPage({
  params,
  searchParams,
}: {
  params: Promise<{ tab: string }>;
  searchParams: Promise<SearchParamsRecord>;
}) {
  const { tab } = await params;
  const rawSp = await searchParams;
  const sp = new URLSearchParams();
  for (const [k, v] of Object.entries(rawSp)) {
    if (typeof v === "string") sp.set(k, v);
    else if (Array.isArray(v) && v.length > 0 && typeof v[0] === "string") {
      sp.set(k, v[0]);
    }
  }
  const parsed = parseAdvisorFiltersFromSearchParams(sp);
  const targetTab = parseAdvisorTabParam(tab);
  redirect(buildAdvisorHref({ ...parsed, advisorTab: targetTab }));
}
