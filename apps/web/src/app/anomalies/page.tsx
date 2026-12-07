import { Suspense, type ReactNode } from "react";
import { redirect } from "next/navigation";

interface LegacyAnomaliesPageProps {
  searchParams: Promise<Record<string, string | string[] | undefined>>;
}

async function AnomaliesRedirect({
  searchParams,
}: LegacyAnomaliesPageProps): Promise<ReactNode> {
  const raw = await searchParams;
  const params = new URLSearchParams();
  params.set("tab", "anomalies");
  for (const [key, value] of Object.entries(raw)) {
    if (key === "tab" || value === undefined) continue;
    if (Array.isArray(value)) {
      for (const v of value) params.append(key, v);
    } else {
      params.set(key, value);
    }
  }
  redirect(`/decisions?${params.toString()}`);
}

export default function AnomaliesPage({ searchParams }: LegacyAnomaliesPageProps) {
  return (
    <Suspense fallback={null}>
      <AnomaliesRedirect searchParams={searchParams} />
    </Suspense>
  );
}
