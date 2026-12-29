import { NextResponse, type NextRequest } from "next/server";
import {
  CUSTOMER_SESSION_COOKIE,
  HOST_CUSTOMER_SESSION_COOKIE,
  MAX_STOREFRONT_JSON_BYTES,
  getInternalApiBaseUrl,
  readBoundedBytes,
  readCustomerTokenFromCookies,
  resolveAllowedStorefrontRoute,
  resolveCustomerCookieName,
  shouldUseSecureCustomerCookie,
  validateStorefrontOrigin,
} from "@/lib/bff";

const MUTATION_METHODS = new Set(["POST", "PUT", "PATCH", "DELETE"]);
const PRIVATE_PREFIXES = ["auth/", "account/", "addresses", "cart", "checkout", "orders", "cskh", "notifications", "payments/", "maps/", "stores/nearest", "vouchers"];

function isPrivatePath(joined: string): boolean {
  return PRIVATE_PREFIXES.some((p) => joined === p || joined.startsWith(p));
}

function clearCustomerCookies(res: NextResponse, request?: NextRequest): void {
  const secure = shouldUseSecureCustomerCookie(request);
  res.cookies.set(CUSTOMER_SESSION_COOKIE, "", { httpOnly: true, sameSite: "lax", path: "/", maxAge: 0, secure: false });
  res.cookies.set(HOST_CUSTOMER_SESSION_COOKIE, "", { httpOnly: true, sameSite: "lax", path: "/", maxAge: 0, secure });
}

async function handle(
  request: NextRequest,
  context: { params: Promise<{ path: string[] }> },
): Promise<NextResponse> {
  const { path } = await context.params;
  const method = request.method.toUpperCase();
  const resolved = resolveAllowedStorefrontRoute(method, path ?? []);
  if (!resolved.ok) {
    return NextResponse.json(
      { error_code: "ROUTE_NOT_ALLOWED", message: "Đường dẫn không được hỗ trợ.", details: null },
      { status: 404, headers: { "Cache-Control": "no-store" } },
    );
  }

  if (MUTATION_METHODS.has(method) && !validateStorefrontOrigin(request.headers.get("origin"))) {
    return NextResponse.json(
      { error_code: "REQUEST_ORIGIN_REJECTED", message: "Nguồn gốc yêu cầu không hợp lệ.", details: null },
      { status: 403, headers: { "Cache-Control": "no-store" } },
    );
  }

  const joined = (path ?? []).join("/");
  const token = readCustomerTokenFromCookies(request.cookies);
  const requestId = crypto.randomUUID();
  const headers = new Headers({ Accept: "application/json", "X-Request-ID": requestId });
  if (token) headers.set("Authorization", `Bearer ${token}`);

  let body: BodyInit | undefined;
  if (MUTATION_METHODS.has(method)) {
    const bounded = await readBoundedBytes(request, MAX_STOREFRONT_JSON_BYTES);
    if (!bounded.ok) {
      return NextResponse.json(
        { error_code: "PAYLOAD_TOO_LARGE", message: "Dữ liệu gửi lên vượt giới hạn cho phép.", details: null },
        { status: bounded.status, headers: { "Cache-Control": "no-store" } },
      );
    }
    if (bounded.bytes.byteLength > 0) {
      headers.set("Content-Type", "application/json");
      body = bounded.bytes;
    }
  }

  const upstreamUrl = `${getInternalApiBaseUrl()}${resolved.upstreamPath}${request.nextUrl.search}`;
  let upstreamRes: Response;
  try {
    upstreamRes = await fetch(upstreamUrl, {
      method,
      headers,
      body,
      cache: "no-store",
      signal: AbortSignal.timeout(30_000),
    });
  } catch (err) {
    // Distinguish an upstream timeout from an unreachable Backend (e.g. API container restarting).
    const timedOut = err instanceof Error && (err.name === "TimeoutError" || err.name === "AbortError");
    const errRes = NextResponse.json(
      timedOut
        ? { error_code: "UPSTREAM_TIMEOUT", message: "Máy chủ phản hồi chậm. Vui lòng thử lại.", details: null }
        : { error_code: "BACKEND_UNREACHABLE", message: "Hệ thống đang tạm gián đoạn. Vui lòng thử lại.", details: null },
      {
        status: timedOut ? 504 : 503,
        headers: { "Cache-Control": "no-store", "Retry-After": "5", "X-Request-ID": requestId },
      },
    );
    if (joined === "auth/logout") clearCustomerCookies(errRes, request);
    return errRes;
  }

  if (joined === "auth/login" || joined === "auth/register") {
    const data = (await upstreamRes.json().catch(() => null)) as Record<string, unknown> | null;
    if (upstreamRes.ok && data && typeof data.access_token === "string") {
      const res = NextResponse.json(
        { customer: data.customer, expires_at: data.expires_at },
        { status: upstreamRes.status, headers: { "Cache-Control": "private, no-store" } },
      );
      const cookieName = resolveCustomerCookieName(request);
      res.cookies.set(cookieName, data.access_token, {
        httpOnly: true,
        sameSite: "lax",
        path: "/",
        secure: shouldUseSecureCustomerCookie(request),
        maxAge: 60 * 60 * 24 * 7,
      });
      return res;
    }
    return NextResponse.json(data, {
      status: upstreamRes.status,
      headers: { "Cache-Control": "private, no-store", "X-Request-ID": requestId },
    });
  }

  const cacheHdr = isPrivatePath(joined)
    ? "private, no-store"
    : upstreamRes.headers.get("cache-control") ?? "no-cache, no-store, must-revalidate";
  const outHeaders = new Headers({
    "Content-Type": "application/json; charset=utf-8",
    "Cache-Control": cacheHdr,
    "X-Request-ID": requestId,
  });
  const upstreamTiming = upstreamRes.headers.get("x-response-time-ms");
  if (upstreamTiming) {
    outHeaders.set("X-Upstream-Response-Time-Ms", upstreamTiming);
  }
  const rawBytes = await upstreamRes.arrayBuffer().catch(() => null);
  const bodyPayload =
    rawBytes && rawBytes.byteLength > 0 ? rawBytes : new TextEncoder().encode("null");
  const res = new NextResponse(bodyPayload, {
    status: upstreamRes.status,
    headers: outHeaders,
  });
  if (joined === "auth/logout" || (joined === "auth/change-password" && upstreamRes.ok)) {
    clearCustomerCookies(res, request);
  }
  return res;
}

export const GET = handle;
export const POST = handle;
export const PUT = handle;
export const PATCH = handle;
export const DELETE = handle;
