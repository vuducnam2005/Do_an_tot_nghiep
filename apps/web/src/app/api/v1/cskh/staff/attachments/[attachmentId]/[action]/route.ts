import { NextResponse, type NextRequest } from "next/server";
import {
  buildUpstreamUrl,
  getInternalApiBaseUrl,
  readSessionTokenFromCookies,
  sanitizeAttachmentContentDisposition,
} from "@/lib/auth/bff";

const ATT_ID_RE = /^catt_[0-9a-f]{16,24}$/;
const THUMB_MIMES = new Set(["image/jpeg", "image/png", "image/webp"]);
const SAFE_MIMES = new Set(["image/jpeg", "image/png", "image/webp", "application/pdf"]);
const INLINE_IMG_CSP = "default-src 'none'; img-src 'self' data: blob:; style-src 'unsafe-inline'; sandbox";

export async function GET(
  request: NextRequest,
  context: { params: Promise<{ attachmentId: string; action: string }> },
): Promise<NextResponse> {
  const { attachmentId, action } = await context.params;
  if (!ATT_ID_RE.test(attachmentId) || (action !== "download" && action !== "thumbnail")) {
    return NextResponse.json(
      { error_code: "NOT_FOUND", message: "Đường dẫn tệp không hợp lệ.", details: null },
      { status: 404, headers: { "Cache-Control": "no-store" } },
    );
  }
  const sessionToken = readSessionTokenFromCookies(request.cookies);
  if (!sessionToken) {
    return NextResponse.json(
      { error_code: "AUTH_REQUIRED", message: "Cần đăng nhập.", details: null },
      { status: 401, headers: { "Cache-Control": "no-store" } },
    );
  }
  const wantInline = action === "download" && request.nextUrl.searchParams.get("inline") === "1";
  const upstreamUrl = buildUpstreamUrl(
    getInternalApiBaseUrl(),
    `/api/v1/cskh/staff/attachments/${attachmentId}/${action}`,
    wantInline ? "?inline=1" : "",
  );
  let upstreamRes: Response;
  try {
    upstreamRes = await fetch(upstreamUrl, {
      method: "GET",
      headers: { Authorization: `Bearer ${sessionToken}` },
      cache: "no-store",
      signal: AbortSignal.timeout(45_000),
    });
  } catch {
    return NextResponse.json(
      { error_code: "BACKEND_UNREACHABLE", message: "Không thể tải tệp.", details: null },
      { status: 503, headers: { "Cache-Control": "no-store" } },
    );
  }
  if (!upstreamRes.ok) {
    const payload = await upstreamRes.json().catch(() => ({
      error_code: "ATTACHMENT_UNAVAILABLE",
      message: "Bạn không có quyền truy cập tệp này.",
      details: null,
    }));
    return NextResponse.json(payload, {
      status: upstreamRes.status,
      headers: { "Cache-Control": "no-store" },
    });
  }
  const rawType = upstreamRes.headers.get("content-type") ?? "";
  const mediaType = rawType.split(";")[0]?.trim().toLowerCase() ?? "";
  if (!(action === "thumbnail" ? THUMB_MIMES : SAFE_MIMES).has(mediaType)) {
    return NextResponse.json(
      { error_code: "UNSAFE_UPSTREAM_MEDIA_TYPE", message: "Định dạng tệp không được hỗ trợ.", details: null },
      { status: 502, headers: { "Cache-Control": "no-store" } },
    );
  }
  const buf = await upstreamRes.arrayBuffer();
  const isInlineImage = action === "thumbnail" || (wantInline && THUMB_MIMES.has(mediaType));
  const headers = new Headers({
    "Content-Type": mediaType,
    "Cache-Control": "private, no-store",
    "X-Content-Type-Options": "nosniff",
    "Content-Security-Policy": isInlineImage ? INLINE_IMG_CSP : "default-src 'none'; sandbox",
  });
  if (isInlineImage) {
    headers.set("Content-Disposition", "inline");
  } else if (action === "download") {
    headers.set(
      "Content-Disposition",
      sanitizeAttachmentContentDisposition(upstreamRes.headers.get("content-disposition"), `${attachmentId}.bin`),
    );
  }
  return new NextResponse(buf, { status: 200, headers });
}
