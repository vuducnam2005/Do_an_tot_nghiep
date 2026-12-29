import { cookies } from "next/headers";
import { NextResponse, type NextRequest } from "next/server";
import { getInternalApiBaseUrl, readCustomerTokenFromCookies } from "@/lib/bff";

const ORDER_ID_RE = /^[A-Za-z0-9._:-]{4,64}$/;

export async function GET(
  _request: NextRequest,
  context: { params: Promise<{ orderId: string }> },
): Promise<NextResponse> {
  const { orderId } = await context.params;
  if (!orderId || !ORDER_ID_RE.test(orderId)) {
    return new NextResponse(null, { status: 400 });
  }

  const cookieStore = await cookies();
  const token = readCustomerTokenFromCookies(cookieStore);
  if (!token) {
    return new NextResponse(null, { status: 401 });
  }

  try {
    const res = await fetch(
      `${getInternalApiBaseUrl()}/api/v1/storefront/orders/${encodeURIComponent(orderId)}/bank-transfer/qr`,
      {
        headers: {
          Authorization: `Bearer ${token}`,
        },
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
      "Cache-Control": "private, no-store",
      "X-Content-Type-Options": "nosniff",
      "Content-Security-Policy": "default-src 'none'",
    };
    if (etag) headers.ETag = etag;
    return new NextResponse(buf, { status: 200, headers });
  } catch {
    return new NextResponse(null, { status: 503 });
  }
}
