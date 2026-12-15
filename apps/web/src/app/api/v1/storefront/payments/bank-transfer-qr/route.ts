import { NextResponse } from "next/server";
import { getInternalApiBaseUrl } from "@/lib/auth/bff";

export async function GET(): Promise<NextResponse> {
  try {
    const res = await fetch(
      `${getInternalApiBaseUrl()}/api/v1/storefront/payments/bank-transfer-qr`,
      {
        cache: "no-store",
        signal: AbortSignal.timeout(10_000),
      },
    );
    if (!res.ok) {
      return new NextResponse(null, { status: res.status });
    }
    const contentType = res.headers.get("content-type") ?? "";
    if (!contentType.toLowerCase().startsWith("image/png")) {
      return new NextResponse(null, { status: 502 });
    }
    const buf = await res.arrayBuffer();
    const etag = res.headers.get("etag");
    const headers: Record<string, string> = {
      "Content-Type": "image/png",
      "Cache-Control": "public, max-age=300",
      "X-Content-Type-Options": "nosniff",
      "Content-Security-Policy": "default-src 'none'",
    };
    if (etag) headers.ETag = etag;
    return new NextResponse(buf, { status: 200, headers });
  } catch {
    return new NextResponse(null, { status: 503 });
  }
}
