import { redirect } from "next/navigation";
import { parseAdvisorTabParam } from "@/components/advisor/advisor-helpers";

/** Older links wrote the tab as part of the path. */
export default async function AdvisorTabRedirect({
  params,
  searchParams,
}: {
  params: Promise<{ tab: string }>;
  searchParams: Promise<Record<string, string | string[] | undefined>>;
}) {
  const [{ tab }, query] = await Promise.all([params, searchParams]);
  const search = new URLSearchParams();
  for (const [key, value] of Object.entries(query)) {
    const first = Array.isArray(value) ? value[0] : value;
    if (first) search.set(key, first);
  }
  const wanted = parseAdvisorTabParam(tab);
  if (wanted === "overview") search.delete("advisor_tab");
  else search.set("advisor_tab", wanted);
  const text = search.toString();
  redirect(text ? `/advisor?${text}` : "/advisor");
}
