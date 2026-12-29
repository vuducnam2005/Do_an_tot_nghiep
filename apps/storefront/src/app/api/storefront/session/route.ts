import { NextResponse, type NextRequest } from "next/server";
import { getInternalApiBaseUrl, readCustomerTokenFromCookies } from "@/lib/bff";

export async function GET(request: NextRequest): Promise<NextResponse> {
  const token = readCustomerTokenFromCookies(request.cookies);
  if (!token) {
    return NextResponse.json(
      { authenticated: false, customer: null },
      { status: 200, headers: { "Cache-Control": "no-store" } },
    );
  }

  let upstreamRes: Response;
  try {
    upstreamRes = await fetch(`${getInternalApiBaseUrl()}/api/v1/storefront/auth/me`, {
      method: "GET",
      headers: {
        Accept: "application/json",
        Authorization: `Bearer ${token}`,
      },
      cache: "no-store",
      signal: AbortSignal.timeout(15_000),
    });
  } catch {
    return NextResponse.json(
      { error_code: "BACKEND_UNREACHABLE", message: "Hệ thống đang tạm gián đoạn. Vui lòng thử lại.", details: null },
      { status: 503, headers: { "Cache-Control": "no-store" } },
    );
  }

  if (upstreamRes.status === 401 || upstreamRes.status === 403) {
    return NextResponse.json(
      { authenticated: false, customer: null },
      { status: 200, headers: { "Cache-Control": "no-store" } },
    );
  }

  const data = await upstreamRes.json().catch(() => null);
  if (!upstreamRes.ok || !data) {
    return NextResponse.json(
      { authenticated: false, customer: null },
      { status: 200, headers: { "Cache-Control": "no-store" } },
    );
  }

  return NextResponse.json(
    { authenticated: true, customer: data },
    { status: 200, headers: { "Cache-Control": "no-store" } },
  );
}
