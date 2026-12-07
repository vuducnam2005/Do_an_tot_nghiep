import { Suspense, type ReactNode } from "react";
import { redirect } from "next/navigation";

interface LegacySourcesPageProps {
  searchParams: Promise<Record<string, string | string[] | undefined>>;
}

async function SourcesRedirect({
  searchParams,
}: LegacySourcesPageProps): Promise<ReactNode> {
  const raw = await searchParams;
  const params = new URLSearchParams();
  params.set("section", "sources");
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

export default function SourcesPage({ searchParams }: LegacySourcesPageProps) {
  return (
    <Suspense fallback={null}>
      <SourcesRedirect searchParams={searchParams} />
    </Suspense>
  );
}
