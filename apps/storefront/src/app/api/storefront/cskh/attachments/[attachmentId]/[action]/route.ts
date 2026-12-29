import { NextResponse, type NextRequest } from "next/server";
import { getInternalApiBaseUrl, readCustomerTokenFromCookies, sanitizeDisposition } from "@/lib/bff";

const ATT_RE = /^catt_[0-9a-f]{16,24}$/;
const SAFE_MIMES = new Set(["image/jpeg", "image/png", "image/webp", "application/pdf"]);
const THUMB_MIMES = new Set(["image/jpeg", "image/png", "image/webp"]);
const INLINE_IMG_CSP = "default-src 'none'; img-src 'self' data: blob:; style-src 'unsafe-inline'; sandbox";

export async function GET(
  request: NextRequest,
  context: { params: Promise<{ attachmentId: string; action: string }> },
): Promise<NextResponse> {
  const { attachmentId, action } = await context.params;
  if (!ATT_RE.test(attachmentId) || (action !== "download" && action !== "thumbnail")) {
    return new NextResponse(null, { status: 404, headers: { "Cache-Control": "no-store" } });
  }
  const token = readCustomerTokenFromCookies(request.cookies);
  if (!token) {
    return NextResponse.json(
      { error_code: "AUTH_REQUIRED", message: "Vui lòng đăng nhập.", details: null },
      { status: 401, headers: { "Cache-Control": "no-store" } },
    );
  }
  const wantInline = action === "download" && request.nextUrl.searchParams.get("inline") === "1";
  const qs = wantInline ? "?inline=1" : "";
  try {
    const res = await fetch(
      `${getInternalApiBaseUrl()}/api/v1/storefront/cskh/attachments/${attachmentId}/${action}${qs}`,
      { headers: { Authorization: `Bearer ${token}` }, cache: "no-store", signal: AbortSignal.timeout(30_000) },
    );
    if (!res.ok) return new NextResponse(null, { status: res.status, headers: { "Cache-Control": "no-store" } });
    const mime = (res.headers.get("content-type") ?? "").split(";")[0]?.trim().toLowerCase() ?? "";
    if (!(action === "thumbnail" ? THUMB_MIMES : SAFE_MIMES).has(mime)) {
      return new NextResponse(null, { status: 502 });
    }
    const isInlineImage = action === "thumbnail" || (wantInline && THUMB_MIMES.has(mime));
    const headers = new Headers({
      "Content-Type": mime,
      "Cache-Control": "private, no-store",
      "X-Content-Type-Options": "nosniff",
      "Content-Security-Policy": isInlineImage ? INLINE_IMG_CSP : "default-src 'none'; sandbox",
    });
    if (isInlineImage) {
      headers.set("Content-Disposition", "inline");
    } else if (action === "download") {
      headers.set(
        "Content-Disposition",
        sanitizeDisposition(res.headers.get("content-disposition"), `${attachmentId}.bin`),
      );
    }
    return new NextResponse(await res.arrayBuffer(), { status: 200, headers });
  } catch {
    return new NextResponse(null, { status: 503 });
  }
}
