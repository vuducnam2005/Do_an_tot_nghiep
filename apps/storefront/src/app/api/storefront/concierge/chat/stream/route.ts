import { NextResponse, type NextRequest } from "next/server";
import {
  getInternalApiBaseUrl,
  MAX_STOREFRONT_JSON_BYTES,
  readBoundedBytes,
  readCustomerTokenFromCookies,
  validateStorefrontOrigin,
} from "@/lib/bff";

export async function POST(request: NextRequest): Promise<Response> {
  if (!validateStorefrontOrigin(request.headers.get("origin"))) {
    return NextResponse.json(
      { error_code: "CSRF_ORIGIN_DENIED", message: "Yêu cầu không hợp lệ.", details: null },
      { status: 403, headers: { "Cache-Control": "no-store" } },
    );
  }

  const bounded = await readBoundedBytes(request, MAX_STOREFRONT_JSON_BYTES);
  if (!bounded.ok) {
    return NextResponse.json(
      { error_code: "PAYLOAD_TOO_LARGE", message: "Nội dung câu hỏi quá dài.", details: null },
      { status: bounded.status, headers: { "Cache-Control": "no-store" } },
    );
  }

  const token = readCustomerTokenFromCookies(request.cookies);
  const requestId = crypto.randomUUID();
  const headers: Record<string, string> = {
    Accept: "text/event-stream",
    "Content-Type": "application/json",
    "X-Request-ID": requestId,
  };
  if (token) {
    headers.Authorization = `Bearer ${token}`;
  }
  const cfIp = request.headers.get("cf-connecting-ip")?.trim();
  const realIp = request.headers.get("x-real-ip")?.trim();
  if (cfIp) headers["CF-Connecting-IP"] = cfIp;
  else if (realIp) headers["X-Real-IP"] = realIp;

  try {
    const res = await fetch(`${getInternalApiBaseUrl()}/api/v1/storefront/concierge/chat/stream`, {
      method: "POST",
      headers,
      body: bounded.bytes,
      cache: "no-store",
      signal: request.signal,
    });

    if (!res.ok || !res.body) {
      let msg = "Trợ lý đi chợ tạm bận. Bạn vui lòng thử lại sau ít giây nhé.";
      let code = "CONCIERGE_UNAVAILABLE";
      try {
        const parsed = (await res.json()) as { message?: string; error_code?: string };
        if (parsed?.message) msg = parsed.message;
        if (parsed?.error_code) code = parsed.error_code;
      } catch {
        // Ignore non-JSON body
      }
      const status = res.status >= 500 ? 503 : res.status || 502;
      return NextResponse.json(
        { error_code: code, message: msg, details: null },
        { status, headers: { "Cache-Control": "no-store", "X-Request-ID": requestId } },
      );
    }

    return new Response(res.body, {
      status: 200,
      headers: {
        "Content-Type": "text/event-stream; charset=utf-8",
        "Cache-Control": "private, no-store, no-transform",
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
        message: "Không thể kết nối trợ lý chọn hàng lúc này. Bạn thử lại sau nhé.",
        details: null,
      },
      { status: 503, headers: { "Cache-Control": "no-store", "X-Request-ID": requestId } },
    );
  }
}
