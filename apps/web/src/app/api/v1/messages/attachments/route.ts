import { NextResponse, type NextRequest } from "next/server";
import {
  buildUpstreamUrl,
  getAllowedOrigins,
  getInternalApiBaseUrl,
  SESSION_COOKIE_NAME,
  validateMutationOrigin,
} from "@/lib/auth/bff";

// 10 MB file cap + multipart framing overhead
const MAX_MULTIPART_UPLOAD_BYTES = 11 * 1024 * 1024;

function noStoreJson(payload: unknown, status: number): NextResponse {
  return NextResponse.json(payload, {
    status,
    headers: { "Cache-Control": "no-store" },
  });
}

export async function POST(request: NextRequest): Promise<NextResponse> {
  const allowedOrigins = getAllowedOrigins();
  if (!validateMutationOrigin(request.headers.get("origin"), allowedOrigins)) {
    return noStoreJson(
      {
        error_code: "REQUEST_ORIGIN_REJECTED",
        message: "Yêu cầu bị từ chối do nguồn gốc (Origin) không hợp lệ.",
        details: null,
      },
      403,
    );
  }

  const sessionToken = request.cookies.get(SESSION_COOKIE_NAME)?.value;
  if (!sessionToken) {
    return noStoreJson(
      {
        error_code: "AUTH_REQUIRED",
        message: "Cần đăng nhập để tải tệp đính kèm.",
        details: null,
      },
      401,
    );
  }

  const contentType = request.headers.get("content-type") ?? "";
  if (!contentType.toLowerCase().startsWith("multipart/form-data")) {
    return noStoreJson(
      {
        error_code: "UNSUPPORTED_MEDIA_TYPE",
        message: "Yêu cầu tải tệp phải sử dụng multipart/form-data.",
        details: null,
      },
      415,
    );
  }

  const rawLen = request.headers.get("content-length");
  if (rawLen !== null) {
    const parsedLen = Number(rawLen);
    if (!Number.isFinite(parsedLen) || parsedLen < 0 || parsedLen > MAX_MULTIPART_UPLOAD_BYTES) {
      return noStoreJson(
        {
          error_code: "ATTACHMENT_TOO_LARGE",
          message: "Dung lượng tệp tải lên vượt quá giới hạn tối đa 10 MB.",
          details: null,
        },
        413,
      );
    }
  }

  const bodyBuf = await request.arrayBuffer();
  if (bodyBuf.byteLength > MAX_MULTIPART_UPLOAD_BYTES) {
    return noStoreJson(
      {
        error_code: "ATTACHMENT_TOO_LARGE",
        message: "Dung lượng tệp tải lên vượt quá giới hạn tối đa 10 MB.",
        details: null,
      },
      413,
    );
  }

  let upstreamUrl: string;
  try {
    upstreamUrl = buildUpstreamUrl(
      getInternalApiBaseUrl(),
      "/api/v1/messages/attachments",
      "",
    );
  } catch {
    return noStoreJson(
      {
        error_code: "BFF_CONFIG_ERROR",
        message: "Hệ thống tạm thời chưa sẵn sàng.",
        details: null,
      },
      503,
    );
  }

  let upstreamRes: Response;
  try {
    upstreamRes = await fetch(upstreamUrl, {
      method: "POST",
      headers: {
        Authorization: `Bearer ${sessionToken}`,
        "Content-Type": contentType,
        Accept: "application/json",
      },
      body: bodyBuf,
      cache: "no-store",
      signal: AbortSignal.timeout(60_000),
    });
  } catch {
    return noStoreJson(
      {
        error_code: "BACKEND_UNREACHABLE",
        message: "Không thể tải tệp lên máy chủ. Vui lòng thử lại.",
        details: null,
      },
      503,
    );
  }

  let payload: unknown = null;
  try {
    payload = await upstreamRes.json();
  } catch {
    payload = {
      error_code: "INVALID_UPSTREAM_RESPONSE",
      message: "Không thể đọc phản hồi tải tệp.",
      details: null,
    };
  }
  return noStoreJson(payload, upstreamRes.status || 502);
}
