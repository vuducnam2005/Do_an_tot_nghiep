import { NextResponse, type NextRequest } from "next/server";
import {
  buildUpstreamUrl,
  getAllowedOrigins,
  getInternalApiBaseUrl,
  readBoundedRequestBytes,
  readSessionTokenFromCookies,
  validateMutationOrigin,
} from "@/lib/auth/bff";

// 2 MB avatar file limit + multipart framing overhead
const MAX_AVATAR_MULTIPART_BYTES = 2_500_000;
const ALLOWED_AVATAR_RESPONSE_MIMES = new Set([
  "image/webp",
  "image/jpeg",
  "image/png",
]);

function noStoreJson(payload: unknown, status: number): NextResponse {
  return NextResponse.json(payload, {
    status,
    headers: { "Cache-Control": "no-store" },
  });
}

export async function GET(request: NextRequest): Promise<NextResponse> {
  const sessionToken = readSessionTokenFromCookies(request.cookies);
  if (!sessionToken) {
    return noStoreJson(
      {
        error_code: "AUTH_REQUIRED",
        message: "Cần đăng nhập để xem ảnh đại diện.",
        details: null,
      },
      401,
    );
  }

  let upstreamUrl: string;
  try {
    upstreamUrl = buildUpstreamUrl(
      getInternalApiBaseUrl(),
      "/api/v1/identity/me/avatar",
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
      method: "GET",
      headers: {
        Authorization: `Bearer ${sessionToken}`,
      },
      cache: "no-store",
      signal: AbortSignal.timeout(15_000),
    });
  } catch {
    return noStoreJson(
      {
        error_code: "BACKEND_UNREACHABLE",
        message: "Không thể tải ảnh đại diện.",
        details: null,
      },
      503,
    );
  }

  if (!upstreamRes.ok) {
    let payload: unknown = null;
    try {
      payload = await upstreamRes.json();
    } catch {
      payload = {
        error_code: "AVATAR_NOT_FOUND",
        message: "Tài khoản chưa có ảnh đại diện.",
        details: null,
      };
    }
    return noStoreJson(payload, upstreamRes.status || 404);
  }

  const rawContentType = upstreamRes.headers.get("content-type") ?? "";
  const mediaType = rawContentType.split(";")[0]?.trim().toLowerCase() ?? "";
  if (!ALLOWED_AVATAR_RESPONSE_MIMES.has(mediaType)) {
    return noStoreJson(
      {
        error_code: "UNSAFE_UPSTREAM_MEDIA_TYPE",
        message: "Định dạng ảnh phản hồi không hợp lệ.",
        details: null,
      },
      502,
    );
  }

  const buffer = await upstreamRes.arrayBuffer();
  return new NextResponse(buffer, {
    status: 200,
    headers: {
      "Content-Type": mediaType,
      "Cache-Control": "private, no-store",
      "X-Content-Type-Options": "nosniff",
      "Content-Security-Policy": "default-src 'none'; sandbox",
    },
  });
}

export async function POST(request: NextRequest): Promise<NextResponse> {
  const allowedOrigins = getAllowedOrigins();
  if (!validateMutationOrigin(request.headers.get("origin"), allowedOrigins)) {
    return noStoreJson(
      {
        error_code: "REQUEST_ORIGIN_REJECTED",
        message: "Yêu cầu bị từ chối do nguồn gốc không hợp lệ.",
        details: null,
      },
      403,
    );
  }

  const sessionToken = readSessionTokenFromCookies(request.cookies);
  if (!sessionToken) {
    return noStoreJson(
      {
        error_code: "AUTH_REQUIRED",
        message: "Cần đăng nhập để cập nhật ảnh đại diện.",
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
        message: "Yêu cầu tải ảnh phải sử dụng multipart/form-data.",
        details: null,
      },
      415,
    );
  }

  const bounded = await readBoundedRequestBytes(
    request,
    MAX_AVATAR_MULTIPART_BYTES,
  );
  if (!bounded.ok) {
    return noStoreJson(
      {
        error_code: "AVATAR_TOO_LARGE",
        message: "Dung lượng ảnh đại diện không được vượt quá 2 MB.",
        details: null,
      },
      bounded.status,
    );
  }

  let upstreamUrl: string;
  try {
    upstreamUrl = buildUpstreamUrl(
      getInternalApiBaseUrl(),
      "/api/v1/identity/me/avatar",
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
      body: bounded.bytes,
      cache: "no-store",
      signal: AbortSignal.timeout(30_000),
    });
  } catch {
    return noStoreJson(
      {
        error_code: "BACKEND_UNREACHABLE",
        message: "Không thể tải ảnh đại diện lúc này. Vui lòng thử lại.",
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
      message: "Không thể đọc phản hồi cập nhật ảnh đại diện.",
      details: null,
    };
  }
  return noStoreJson(payload, upstreamRes.status || 502);
}

export async function DELETE(request: NextRequest): Promise<NextResponse> {
  const allowedOrigins = getAllowedOrigins();
  if (!validateMutationOrigin(request.headers.get("origin"), allowedOrigins)) {
    return noStoreJson(
      {
        error_code: "REQUEST_ORIGIN_REJECTED",
        message: "Yêu cầu bị từ chối do nguồn gốc không hợp lệ.",
        details: null,
      },
      403,
    );
  }

  const sessionToken = readSessionTokenFromCookies(request.cookies);
  if (!sessionToken) {
    return noStoreJson(
      {
        error_code: "AUTH_REQUIRED",
        message: "Cần đăng nhập để gỡ ảnh đại diện.",
        details: null,
      },
      401,
    );
  }

  let upstreamUrl: string;
  try {
    upstreamUrl = buildUpstreamUrl(
      getInternalApiBaseUrl(),
      "/api/v1/identity/me/avatar",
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
      method: "DELETE",
      headers: {
        Authorization: `Bearer ${sessionToken}`,
        Accept: "application/json",
      },
      cache: "no-store",
      signal: AbortSignal.timeout(15_000),
    });
  } catch {
    return noStoreJson(
      {
        error_code: "BACKEND_UNREACHABLE",
        message: "Không thể gỡ ảnh đại diện lúc này. Vui lòng thử lại.",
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
      message: "Không thể đọc phản hồi gỡ ảnh đại diện.",
      details: null,
    };
  }
  return noStoreJson(payload, upstreamRes.status || 502);
}
