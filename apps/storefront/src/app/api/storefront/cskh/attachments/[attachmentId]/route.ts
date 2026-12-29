import { NextResponse, type NextRequest } from "next/server";
import {
  getInternalApiBaseUrl,
  readCustomerTokenFromCookies,
  validateStorefrontOrigin,
} from "@/lib/bff";

const ATT_RE = /^catt_[0-9a-f]{16,24}$/;

export async function DELETE(
  request: NextRequest,
  context: { params: Promise<{ attachmentId: string }> },
): Promise<NextResponse> {
  const { attachmentId } = await context.params;
  if (!ATT_RE.test(attachmentId)) {
    return NextResponse.json(
      { error_code: "NOT_FOUND", message: "Tệp đính kèm không hợp lệ.", details: null },
      { status: 404, headers: { "Cache-Control": "no-store" } },
    );
  }
  if (!validateStorefrontOrigin(request.headers.get("origin"))) {
    return NextResponse.json(
      { error_code: "REQUEST_ORIGIN_REJECTED", message: "Nguồn gốc yêu cầu không hợp lệ.", details: null },
      { status: 403, headers: { "Cache-Control": "no-store" } },
    );
  }
  const token = readCustomerTokenFromCookies(request.cookies);
  if (!token) {
    return NextResponse.json(
      { error_code: "AUTH_REQUIRED", message: "Vui lòng đăng nhập để gỡ tệp đính kèm.", details: null },
      { status: 401, headers: { "Cache-Control": "no-store" } },
    );
  }
  try {
    const res = await fetch(
      `${getInternalApiBaseUrl()}/api/v1/storefront/cskh/attachments/${attachmentId}`,
      {
        method: "DELETE",
        headers: { Authorization: `Bearer ${token}`, Accept: "application/json" },
        cache: "no-store",
        signal: AbortSignal.timeout(20_000),
      },
    );
    const body = await res.json().catch(() => ({ message: "Không thể gỡ tệp đính kèm." }));
    return NextResponse.json(body, {
      status: res.status,
      headers: { "Cache-Control": "private, no-store" },
    });
  } catch {
    return NextResponse.json(
      { error_code: "BACKEND_UNREACHABLE", message: "Không thể kết nối máy chủ.", details: null },
      { status: 503, headers: { "Cache-Control": "no-store" } },
    );
  }
}
