import { NextResponse, type NextRequest } from "next/server";
import {
  buildUpstreamUrl,
  getAllowedOrigins,
  getInternalApiBaseUrl,
  readBoundedRequestBytes,
  readSessionTokenFromCookies,
  validateMutationOrigin,
} from "@/lib/auth/bff";

const MAX_MULTIPART_IMAGE_BYTES = 9 * 1024 * 1024;

function noStoreJson(payload: unknown, status: number): NextResponse {
  return NextResponse.json(payload, {
    status,
    headers: { "Cache-Control": "no-store" },
  });
}

export async function POST(request: NextRequest): Promise<NextResponse> {
  if (!validateMutationOrigin(request.headers.get("origin"), getAllowedOrigins())) {
    return noStoreJson(
      { error_code: "REQUEST_ORIGIN_REJECTED", message: "Nguồn gốc yêu cầu không hợp lệ.", details: null },
      403,
    );
  }
  const sessionToken = readSessionTokenFromCookies(request.cookies);
  if (!sessionToken) {
    return noStoreJson(
      { error_code: "AUTH_REQUIRED", message: "Cần đăng nhập để tải ảnh bìa.", details: null },
      401,
    );
  }
  const contentType = request.headers.get("content-type") ?? "";
  if (!contentType.toLowerCase().startsWith("multipart/form-data")) {
    return noStoreJson(
      { error_code: "UNSUPPORTED_MEDIA_TYPE", message: "Tệp gửi lên không đúng định dạng.", details: null },
      415,
    );
  }
  const bounded = await readBoundedRequestBytes(request, MAX_MULTIPART_IMAGE_BYTES);
  if (!bounded.ok) {
    return noStoreJson(
      { error_code: "IMAGE_TOO_LARGE", message: "Ảnh bìa vượt quá giới hạn tối đa 8 MB.", details: null },
      bounded.status,
    );
  }
  const upstreamUrl = buildUpstreamUrl(
    getInternalApiBaseUrl(),
    "/api/v1/commerce/admin/cms/banners/upload",
    request.nextUrl.search,
  );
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
      signal: AbortSignal.timeout(45_000),
    });
  } catch {
    return noStoreJson(
      { error_code: "BACKEND_UNREACHABLE", message: "Không thể tải ảnh bìa lên máy chủ.", details: null },
      503,
    );
  }
  const payload = await upstreamRes.json().catch(() => ({
    error_code: "INVALID_UPSTREAM_RESPONSE",
    message: "Không thể đọc phản hồi tải ảnh.",
    details: null,
  }));
  return noStoreJson(payload, upstreamRes.status);
}
