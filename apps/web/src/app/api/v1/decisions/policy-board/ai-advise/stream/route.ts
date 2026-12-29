import { NextResponse, type NextRequest } from "next/server";
import {
  buildUpstreamUrl,
  getAllowedOrigins,
  getInternalApiBaseUrl,
  isJsonContentType,
  MAX_BFF_JSON_BODY_BYTES,
  readBoundedRequestBody,
  readSessionTokenFromCookies,
  validateMutationOrigin,
} from "@/lib/auth/bff";

function refuse(status: number, errorCode: string, message: string): NextResponse {
  return NextResponse.json(
    { error_code: errorCode, message, details: null },
    { status, headers: { "Cache-Control": "no-store" } },
  );
}

/** Unbuffered SSE proxy for the /decisions card AI advisor stream. */
export async function POST(request: NextRequest): Promise<Response> {
  if (!validateMutationOrigin(request.headers.get("origin"), getAllowedOrigins())) {
    return refuse(
      403,
      "REQUEST_ORIGIN_REJECTED",
      "Yêu cầu bị từ chối do nguồn gốc không hợp lệ.",
    );
  }
  if (!isJsonContentType(request.headers.get("content-type"))) {
    return refuse(
      415,
      "UNSUPPORTED_MEDIA_TYPE",
      "Yêu cầu phải sử dụng Content-Type: application/json.",
    );
  }
  const sessionToken = readSessionTokenFromCookies(request.cookies);
  if (!sessionToken) {
    return refuse(401, "AUTH_REQUIRED", "Phiên đăng nhập đã hết hạn. Vui lòng đăng nhập lại.");
  }
  const body = await readBoundedRequestBody(request, MAX_BFF_JSON_BODY_BYTES);
  if (!body.ok) {
    return refuse(body.status, body.errorCode, body.message);
  }

  let upstream: Response;
  try {
    upstream = await fetch(
      buildUpstreamUrl(
        getInternalApiBaseUrl(),
        "/api/v1/decisions/policy-board/ai-advise/stream",
        "",
      ),
      {
        method: "POST",
        headers: {
          Accept: "text/event-stream",
          "Content-Type": "application/json",
          Authorization: `Bearer ${sessionToken}`,
        },
        body: body.bodyText,
        cache: "no-store",
        signal: request.signal,
      },
    );
  } catch {
    return refuse(
      503,
      "BACKEND_UNREACHABLE",
      "Cố vấn AI tạm thời chưa kết nối được. Vui lòng thử lại.",
    );
  }

  if (!upstream.ok || !upstream.body) {
    const payload: unknown = await upstream.json().catch(() => ({
      error_code: "STREAM_UNAVAILABLE",
      message: "Cố vấn AI tạm thời chưa phân tích được. Vui lòng thử lại.",
      details: null,
    }));
    return NextResponse.json(payload, {
      status: upstream.status || 502,
      headers: { "Cache-Control": "no-store" },
    });
  }

  return new Response(upstream.body, {
    status: 200,
    headers: {
      "Content-Type": "text/event-stream; charset=utf-8",
      "Cache-Control": "no-cache, no-transform",
      Connection: "keep-alive",
      "X-Accel-Buffering": "no",
    },
  });
}
