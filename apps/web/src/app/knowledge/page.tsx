import { Suspense, type ReactNode } from "react";
import { redirect } from "next/navigation";

interface LegacyKnowledgePageProps {
  searchParams: Promise<Record<string, string | string[] | undefined>>;
}

async function KnowledgeRedirect({
  searchParams,
}: LegacyKnowledgePageProps): Promise<ReactNode> {
  const raw = await searchParams;
  const params = new URLSearchParams();
  params.set("view", "knowledge");
  for (const [key, value] of Object.entries(raw)) {
    if (key === "view" || value === undefined) continue;
    if (Array.isArray(value)) {
      for (const v of value) params.append(key, v);
    } else {
      params.set(key, value);
    }
  }
  redirect(`/assistant?${params.toString()}`);
}

export default function KnowledgePage({ searchParams }: LegacyKnowledgePageProps) {
  return (
    <Suspense fallback={null}>
      <KnowledgeRedirect searchParams={searchParams} />
    </Suspense>
  );
}
