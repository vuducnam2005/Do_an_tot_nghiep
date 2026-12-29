import { Suspense, type ReactNode } from "react";
import { redirect } from "next/navigation";

interface LegacyAlertsPageProps {
  searchParams: Promise<Record<string, string | string[] | undefined>>;
}

async function AlertsRedirect({
  searchParams,
}: LegacyAlertsPageProps): Promise<ReactNode> {
  const raw = await searchParams;
  const params = new URLSearchParams();
  params.set("tab", "inbox");
  for (const [key, value] of Object.entries(raw)) {
    if (value === undefined) continue;
    if (key === "tab") {
      const legacyTab = Array.isArray(value) ? value[0] : value;
      if (legacyTab === "tasks" || legacyTab === "settings") {
        params.set("subtab", legacyTab);
      }
      continue;
    }
    if (Array.isArray(value)) {
      for (const v of value) params.append(key, v);
    } else {
      params.set(key, value);
    }
  }
  redirect(`/decisions?${params.toString()}`);
}

export default function AlertsPage({ searchParams }: LegacyAlertsPageProps) {
  return (
    <Suspense fallback={null}>
      <AlertsRedirect searchParams={searchParams} />
    </Suspense>
  );
}
