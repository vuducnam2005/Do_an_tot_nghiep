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
      { error_code: "AUTH_REQUIRED", message: "Cần đăng nhập để nhận cập nhật CSKH.", details: null },
      { status: 401, headers: { "Cache-Control": "no-store" } },
    );
  }
  const upstreamUrl = buildUpstreamUrl(
    getInternalApiBaseUrl(),
    "/api/v1/cskh/staff/stream",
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
    return NextResponse.json(
      { error_code: "BACKEND_UNREACHABLE", message: "Không thể kết nối luồng CSKH.", details: null },
      { status: 503, headers: { "Cache-Control": "no-store" } },
    );
  }
  if (!upstreamRes.ok || !upstreamRes.body) {
    return NextResponse.json(
      { error_code: "STREAM_UNAVAILABLE", message: "Luồng CSKH tạm thời không khả dụng.", details: null },
      { status: upstreamRes.status || 502, headers: { "Cache-Control": "no-store" } },
    );
  }
  return new Response(upstreamRes.body, {
    status: 200,
    headers: {
      "Content-Type": "text/event-stream; charset=utf-8",
      "Cache-Control": "private, no-store, no-transform",
      Connection: "keep-alive",
      "X-Accel-Buffering": "no",
    },
  });
}
