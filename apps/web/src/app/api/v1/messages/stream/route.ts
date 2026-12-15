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
        message: "Cần đăng nhập để kết nối luồng tin nhắn nội bộ.",
        details: null,
      },
      { status: 401, headers: { "Cache-Control": "no-store" } },
    );
  }

  let upstreamUrl: string;
  try {
    upstreamUrl = buildUpstreamUrl(
      getInternalApiBaseUrl(),
      "/api/v1/messages/stream",
      request.nextUrl.search,
    );
  } catch {
    return NextResponse.json(
      {
        error_code: "BFF_CONFIG_ERROR",
        message: "Hệ thống tạm thời chưa sẵn sàng.",
        details: null,
      },
      { status: 503, headers: { "Cache-Control": "no-store" } },
    );
  }

  const upstreamHeaders = new Headers({
    Accept: "text/event-stream",
    Authorization: `Bearer ${sessionToken}`,
  });
  const lastEventId = request.headers.get("last-event-id");
  if (lastEventId && /^\d{1,18}$/.test(lastEventId.trim())) {
    upstreamHeaders.set("Last-Event-ID", lastEventId.trim());
  }

  let upstreamRes: Response;
  try {
    upstreamRes = await fetch(upstreamUrl, {
      method: "GET",
      headers: upstreamHeaders,
      cache: "no-store",
      signal: request.signal,
    });
  } catch {
    return NextResponse.json(
      {
        error_code: "BACKEND_UNREACHABLE",
        message: "Không thể kết nối luồng tin nhắn nội bộ.",
        details: null,
      },
      { status: 503, headers: { "Cache-Control": "no-store" } },
    );
  }

  if (!upstreamRes.ok || !upstreamRes.body) {
    let payload: unknown = null;
    try {
      payload = await upstreamRes.json();
    } catch {
      payload = {
        error_code: "STREAM_UNAVAILABLE",
        message: "Không thể khởi tạo luồng sự kiện tin nhắn.",
        details: null,
      };
    }
    return NextResponse.json(payload, {
      status: upstreamRes.status || 502,
      headers: { "Cache-Control": "no-store" },
    });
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
