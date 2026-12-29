import { NextResponse, type NextRequest } from "next/server";
import {
  buildUpstreamUrl,
  getInternalApiBaseUrl,
  readSessionTokenFromCookies,
} from "@/lib/auth/bff";

export async function GET(request: NextRequest): Promise<Response> {
  const sessionToken = readSessionTokenFromCookies(request.cookies);
  if (!sessionToken) {
    return NextResponse.json(
      {
        error_code: "AUTH_REQUIRED",
        message: "Cần đăng nhập để nhận cập nhật thời gian thực.",
        details: null,
      },
      { status: 401, headers: { "Cache-Control": "no-store" } },
    );
  }

  const upstreamUrl = buildUpstreamUrl(
    getInternalApiBaseUrl(),
    "/api/v1/realtime/pulse/stream",
    request.nextUrl.search,
  );

  const headers = new Headers({
    Accept: "text/event-stream",
    Authorization: `Bearer ${sessionToken}`,
  });
  const lastEventId = request.headers.get("last-event-id");
  if (lastEventId && /^\d{1,18}$/.test(lastEventId.trim())) {
    headers.set("Last-Event-ID", lastEventId.trim());
  }

  let upstreamRes: Response;
  try {
    upstreamRes = await fetch(upstreamUrl, {
      method: "GET",
      headers,
      cache: "no-store",
      signal: request.signal,
    });
  } catch {
    if (request.signal.aborted) {
      return new Response(null, { status: 499, headers: { "Cache-Control": "no-store" } });
    }
    return NextResponse.json(
      {
        error_code: "BACKEND_UNREACHABLE",
        message: "Không thể kết nối luồng đồng bộ thời gian thực.",
        details: null,
      },
      { status: 503, headers: { "Cache-Control": "no-store", "Retry-After": "5" } },
    );
  }

  if (!upstreamRes.ok || !upstreamRes.body) {
    const status =
      upstreamRes.status === 401 || upstreamRes.status === 403
        ? 401
        : upstreamRes.status >= 500
          ? 503
          : upstreamRes.status || 502;
    return NextResponse.json(
      {
        error_code: status === 401 ? "AUTH_REQUIRED" : "STREAM_UNAVAILABLE",
        message:
          status === 401
            ? "Phiên đăng nhập đã hết hạn."
            : "Luồng đồng bộ thời gian thực tạm thời không khả dụng.",
        details: null,
      },
      { status, headers: { "Cache-Control": "no-store", "Retry-After": "5" } },
    );
  }

  return new Response(upstreamRes.body, {
    status: 200,
    headers: {
      "Content-Type": "text/event-stream; charset=utf-8",
      "Cache-Control": "no-cache, no-transform",
      Connection: "keep-alive",
      "X-Accel-Buffering": "no",
    },
  });
}
