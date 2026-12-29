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

const CONVERSATION_ID = /^(?:new|aconv_[0-9a-zA-Z]{8,40})$/;

function refuse(status: number, errorCode: string, message: string): NextResponse {
  return NextResponse.json(
    { error_code: errorCode, message, details: null },
    { status, headers: { "Cache-Control": "no-store" } },
  );
}

/** Hands the answer to the browser as it is written: the body is passed on without buffering. */
export async function POST(
  request: NextRequest,
  context: { params: Promise<{ conversationId: string }> },
): Promise<Response> {
  const { conversationId } = await context.params;
  if (!CONVERSATION_ID.test(conversationId)) {
    return refuse(404, "NOT_FOUND", "Không tìm thấy cuộc trò chuyện này.");
  }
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
        `/api/v1/ai/conversations/${conversationId}/messages/stream`,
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
    return refuse(503, "BACKEND_UNREACHABLE", "Trợ lý AI tạm thời chưa kết nối được. Vui lòng thử lại.");
  }

  if (!upstream.ok || !upstream.body) {
    const payload: unknown = await upstream.json().catch(() => ({
      error_code: "STREAM_UNAVAILABLE",
      message: "Trợ lý AI tạm thời chưa trả lời được. Vui lòng thử lại.",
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
