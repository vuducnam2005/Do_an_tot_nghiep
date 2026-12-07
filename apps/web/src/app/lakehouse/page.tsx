import { Suspense, type ReactNode } from "react";
import { redirect } from "next/navigation";

interface LegacyLakehousePageProps {
  searchParams: Promise<Record<string, string | string[] | undefined>>;
}

async function LakehouseRedirect({
  searchParams,
}: LegacyLakehousePageProps): Promise<ReactNode> {
  const raw = await searchParams;
  const params = new URLSearchParams();
  params.set("section", "lakehouse");
  for (const [key, value] of Object.entries(raw)) {
    if (key === "section" || value === undefined) continue;
    if (Array.isArray(value)) {
      for (const v of value) params.append(key, v);
    } else {
      params.set(key, value);
    }
  }
  redirect(`/ops?${params.toString()}`);
}

export default function LakehousePage({ searchParams }: LegacyLakehousePageProps) {
  return (
    <Suspense fallback={null}>
      <LakehouseRedirect searchParams={searchParams} />
    </Suspense>
  );
}
