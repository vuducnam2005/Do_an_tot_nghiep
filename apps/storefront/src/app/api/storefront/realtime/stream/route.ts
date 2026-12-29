import { NextResponse, type NextRequest } from "next/server";
import { getInternalApiBaseUrl, readCustomerTokenFromCookies } from "@/lib/bff";

export async function GET(request: NextRequest): Promise<Response> {
  const token = readCustomerTokenFromCookies(request.cookies);
  const requestId = crypto.randomUUID();
  const headers: Record<string, string> = {
    Accept: "text/event-stream",
    "X-Request-ID": requestId,
  };
  if (token) {
    headers.Authorization = `Bearer ${token}`;
  }
  const lastEventId = request.headers.get("last-event-id");
  if (lastEventId && /^\d{1,18}$/.test(lastEventId.trim())) {
    headers["Last-Event-ID"] = lastEventId.trim();
  }

  try {
    const res = await fetch(
      `${getInternalApiBaseUrl()}/api/v1/storefront/realtime/stream${request.nextUrl.search}`,
      {
        method: "GET",
        headers,
        cache: "no-store",
        signal: request.signal,
      },
    );
    if (!res.ok || !res.body) {
      const status = res.status >= 500 ? 503 : res.status || 502;
      return NextResponse.json(
        {
          error_code: "STREAM_UNAVAILABLE",
          message: "Luồng cập nhật cửa hàng tạm thời không khả dụng.",
          details: null,
        },
        {
          status,
          headers: {
            "Cache-Control": "no-store",
            "Retry-After": "5",
            "X-Request-ID": requestId,
          },
        },
      );
    }

    return new Response(res.body, {
      status: 200,
      headers: {
        "Content-Type": "text/event-stream; charset=utf-8",
        "Cache-Control": "private, no-cache, no-store, no-transform",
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
        message: "Không thể kết nối luồng cập nhật cửa hàng.",
        details: null,
      },
      {
        status: 503,
        headers: {
          "Cache-Control": "no-store",
          "Retry-After": "5",
          "X-Request-ID": requestId,
        },
      },
    );
  }
}
