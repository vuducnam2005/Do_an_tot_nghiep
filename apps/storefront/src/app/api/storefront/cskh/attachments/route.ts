import { NextResponse, type NextRequest } from "next/server";
import {
  MAX_STOREFRONT_UPLOAD_BYTES,
  getInternalApiBaseUrl,
  readBoundedBytes,
  readCustomerTokenFromCookies,
  validateStorefrontOrigin,
} from "@/lib/bff";

export async function POST(request: NextRequest): Promise<NextResponse> {
  if (!validateStorefrontOrigin(request.headers.get("origin"))) {
    return NextResponse.json(
      { error_code: "REQUEST_ORIGIN_REJECTED", message: "Nguồn gốc yêu cầu không hợp lệ.", details: null },
      { status: 403, headers: { "Cache-Control": "no-store" } },
    );
  }
  const token = readCustomerTokenFromCookies(request.cookies);
  if (!token) {
    return NextResponse.json(
      { error_code: "AUTH_REQUIRED", message: "Vui lòng đăng nhập để đính kèm tệp.", details: null },
      { status: 401, headers: { "Cache-Control": "no-store" } },
    );
  }
  const contentType = request.headers.get("content-type") ?? "";
  if (!contentType.toLowerCase().startsWith("multipart/form-data")) {
    return NextResponse.json(
      { error_code: "UNSUPPORTED_MEDIA_TYPE", message: "Vui lòng gửi dữ liệu multipart/form-data.", details: null },
      { status: 415, headers: { "Cache-Control": "no-store" } },
    );
  }
  const bounded = await readBoundedBytes(request, MAX_STOREFRONT_UPLOAD_BYTES);
  if (!bounded.ok) {
    return NextResponse.json(
      { error_code: "ATTACHMENT_TOO_LARGE", message: "Tệp đính kèm vượt quá 5 MB.", details: null },
      { status: bounded.status, headers: { "Cache-Control": "no-store" } },
    );
  }
  try {
    const res = await fetch(`${getInternalApiBaseUrl()}/api/v1/storefront/cskh/attachments`, {
      method: "POST",
      headers: { Authorization: `Bearer ${token}`, "Content-Type": contentType, Accept: "application/json" },
      body: bounded.bytes,
      cache: "no-store",
      signal: AbortSignal.timeout(45_000),
    });
    const body = await res.json().catch(() => ({ message: "Không thể tải tệp lên." }));
    return NextResponse.json(body, { status: res.status, headers: { "Cache-Control": "private, no-store" } });
  } catch {
    return NextResponse.json(
      { error_code: "BACKEND_UNREACHABLE", message: "Không thể kết nối máy chủ.", details: null },
      { status: 503, headers: { "Cache-Control": "no-store" } },
    );
  }
}
