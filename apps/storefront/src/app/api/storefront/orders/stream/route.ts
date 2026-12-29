import { NextResponse, type NextRequest } from "next/server";
import { getInternalApiBaseUrl, readCustomerTokenFromCookies } from "@/lib/bff";

export async function GET(request: NextRequest): Promise<Response> {
  const token = readCustomerTokenFromCookies(request.cookies);
  if (!token) {
    return NextResponse.json(
      {
        error_code: "AUTH_REQUIRED",
        message: "Vui lòng đăng nhập để theo dõi cập nhật đơn hàng trực tiếp.",
        details: null,
      },
      { status: 401, headers: { "Cache-Control": "no-store" } },
    );
  }
  const requestId = crypto.randomUUID();
  try {
    const res = await fetch(
      `${getInternalApiBaseUrl()}/api/v1/storefront/orders/stream${request.nextUrl.search}`,
      {
        headers: {
          Accept: "text/event-stream",
          Authorization: `Bearer ${token}`,
          "X-Request-ID": requestId,
        },
        cache: "no-store",
        signal: request.signal,
      },
    );
    if (!res.ok || !res.body) {
      const status =
        res.status === 401 || res.status === 403
          ? 401
          : res.status >= 500
            ? 503
            : res.status || 502;
      return NextResponse.json(
        {
          error_code: status === 401 ? "AUTH_REQUIRED" : "STREAM_UNAVAILABLE",
          message:
            status === 401
              ? "Phiên đăng nhập đã hết hạn."
              : "Luồng theo dõi đơn hàng tạm thời không khả dụng.",
          details: null,
        },
        {
          status,
          headers: {
            "Cache-Control": "no-store",
            "Retry-After": "10",
            "X-Request-ID": requestId,
          },
        },
      );
    }
    return new Response(res.body, {
      status: 200,
      headers: {
        "Content-Type": "text/event-stream; charset=utf-8",
        "Cache-Control": "no-cache, no-transform",
        Connection: "keep-alive",
        "X-Accel-Buffering": "no",
        "X-Request-ID": requestId,
      },
    });
  } catch {
    if (request.signal.aborted) {
      return new Response(null, { status: 499, headers: { "Cache-Control": "no-store" } });
    }
    return NextResponse.json(
      {
        error_code: "BACKEND_UNREACHABLE",
        message: "Không thể kết nối luồng theo dõi đơn hàng.",
        details: null,
      },
      {
        status: 503,
        headers: {
          "Cache-Control": "no-store",
          "Retry-After": "10",
          "X-Request-ID": requestId,
        },
      },
    );
  }
}
