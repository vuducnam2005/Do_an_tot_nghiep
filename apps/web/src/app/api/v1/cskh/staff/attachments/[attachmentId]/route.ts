import { NextResponse, type NextRequest } from "next/server";
import {
  buildUpstreamUrl,
  getAllowedOrigins,
  getInternalApiBaseUrl,
  readSessionTokenFromCookies,
  validateMutationOrigin,
} from "@/lib/auth/bff";

const ATT_ID_RE = /^catt_[0-9a-f]{16,24}$/;

function noStoreJson(payload: unknown, status: number): NextResponse {
  return NextResponse.json(payload, { status, headers: { "Cache-Control": "no-store" } });
}

export async function DELETE(
  request: NextRequest,
  context: { params: Promise<{ attachmentId: string }> },
): Promise<NextResponse> {
  const { attachmentId } = await context.params;
  if (!ATT_ID_RE.test(attachmentId)) {
    return noStoreJson(
      { error_code: "NOT_FOUND", message: "Đường dẫn tệp không hợp lệ.", details: null },
      404,
    );
  }
  if (!validateMutationOrigin(request.headers.get("origin"), getAllowedOrigins())) {
    return noStoreJson(
      { error_code: "REQUEST_ORIGIN_REJECTED", message: "Nguồn gốc yêu cầu không hợp lệ.", details: null },
      403,
    );
  }
  const sessionToken = readSessionTokenFromCookies(request.cookies);
  if (!sessionToken) {
    return noStoreJson(
      { error_code: "AUTH_REQUIRED", message: "Cần đăng nhập để gỡ tệp CSKH.", details: null },
      401,
    );
  }
  const upstreamUrl = buildUpstreamUrl(
    getInternalApiBaseUrl(),
    `/api/v1/cskh/staff/attachments/${attachmentId}`,
    "",
  );
  try {
    const upstreamRes = await fetch(upstreamUrl, {
      method: "DELETE",
      headers: {
        Authorization: `Bearer ${sessionToken}`,
        Accept: "application/json",
      },
      cache: "no-store",
      signal: AbortSignal.timeout(20_000),
    });
    const payload = await upstreamRes.json().catch(() => ({
      error_code: "INVALID_UPSTREAM_RESPONSE",
      message: "Không thể đọc phản hồi gỡ tệp.",
      details: null,
    }));
    return noStoreJson(payload, upstreamRes.status);
  } catch {
    return noStoreJson(
      { error_code: "BACKEND_UNREACHABLE", message: "Không thể kết nối máy chủ.", details: null },
      503,
    );
  }
}
