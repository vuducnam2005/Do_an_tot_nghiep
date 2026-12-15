import { NextResponse } from "next/server";
import { getInternalApiBaseUrl } from "@/lib/bff";

export async function GET(): Promise<NextResponse> {
  try {
    const res = await fetch(`${getInternalApiBaseUrl()}/health`, {
      cache: "no-store",
      signal: AbortSignal.timeout(5_000),
    });
    return NextResponse.json(
      { status: res.ok ? "ok" : "degraded", service: "storefront" },
      { status: res.ok ? 200 : 503, headers: { "Cache-Control": "no-store" } },
    );
  } catch {
    return NextResponse.json(
      { status: "degraded", service: "storefront" },
      { status: 503, headers: { "Cache-Control": "no-store" } },
    );
  }
}
