import { NextResponse, type NextRequest } from "next/server";
import {
  buildUpstreamUrl,
  getAllowedOrigins,
  getInternalApiBaseUrl,
  readBoundedRequestBytes,
  readSessionTokenFromCookies,
  validateMutationOrigin,
} from "@/lib/auth/bff";

const MAX_VOUCHER_ICON_UPLOAD_BYTES = 2_500_000;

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
      { error_code: "AUTH_REQUIRED", message: "Cần đăng nhập để tải ảnh biểu tượng voucher.", details: null },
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
  const bounded = await readBoundedRequestBytes(request, MAX_VOUCHER_ICON_UPLOAD_BYTES);
  if (!bounded.ok) {
    return noStoreJson(
      { error_code: "IMAGE_TOO_LARGE", message: "Ảnh biểu tượng voucher vượt quá giới hạn tối đa 2 MB.", details: null },
      bounded.status,
    );
  }
  const upstreamUrl = buildUpstreamUrl(
    getInternalApiBaseUrl(),
    "/api/v1/commerce/admin/vouchers/icon-upload",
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
      { error_code: "BACKEND_UNREACHABLE", message: "Không thể tải ảnh biểu tượng voucher lên máy chủ.", details: null },
      503,
    );
  }
  const payload = await upstreamRes.json().catch(() => ({
    error_code: "INVALID_UPSTREAM_RESPONSE",
    message: "Không thể đọc phản hồi tải ảnh biểu tượng.",
    details: null,
  }));
  return noStoreJson(payload, upstreamRes.status);
}
