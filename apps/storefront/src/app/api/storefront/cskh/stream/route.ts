import { NextResponse, type NextRequest } from "next/server";
import { getInternalApiBaseUrl, readCustomerTokenFromCookies } from "@/lib/bff";

export async function GET(request: NextRequest): Promise<Response> {
  const token = readCustomerTokenFromCookies(request.cookies);
  if (!token) {
    return NextResponse.json(
      { error_code: "AUTH_REQUIRED", message: "Vui lòng đăng nhập để nhận cập nhật hỗ trợ.", details: null },
      { status: 401, headers: { "Cache-Control": "no-store" } },
    );
  }
  try {
    const res = await fetch(
      `${getInternalApiBaseUrl()}/api/v1/storefront/cskh/stream${request.nextUrl.search}`,
      {
        headers: { Accept: "text/event-stream", Authorization: `Bearer ${token}` },
        cache: "no-store",
        signal: request.signal,
      },
    );
    if (!res.ok || !res.body) {
      return NextResponse.json(
        { error_code: "STREAM_UNAVAILABLE", message: "Luồng hỗ trợ tạm thời không khả dụng.", details: null },
        { status: res.status || 502, headers: { "Cache-Control": "no-store" } },
      );
    }
    return new Response(res.body, {
      status: 200,
      headers: {
        "Content-Type": "text/event-stream; charset=utf-8",
        "Cache-Control": "private, no-store, no-transform",
        Connection: "keep-alive",
        "X-Accel-Buffering": "no",
      },
    });
  } catch {
    return NextResponse.json(
      { error_code: "BACKEND_UNREACHABLE", message: "Không thể kết nối luồng hỗ trợ.", details: null },
      { status: 503, headers: { "Cache-Control": "no-store" } },
    );
  }
}
