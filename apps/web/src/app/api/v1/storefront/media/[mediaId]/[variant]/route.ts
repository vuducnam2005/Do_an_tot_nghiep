import { NextResponse, type NextRequest } from "next/server";
import { getInternalApiBaseUrl } from "@/lib/auth/bff";

const MEDIA_ID_RE = /^cmed_[0-9a-f]{16,24}$/;

export async function GET(
  _req: NextRequest,
  context: { params: Promise<{ mediaId: string; variant: string }> },
): Promise<NextResponse> {
  const { mediaId, variant } = await context.params;
  if (!MEDIA_ID_RE.test(mediaId) || (variant !== "main" && variant !== "thumb")) {
    return new NextResponse(null, { status: 404, headers: { "Cache-Control": "no-store" } });
  }
  try {
    const res = await fetch(
      `${getInternalApiBaseUrl()}/api/v1/storefront/media/${mediaId}/${variant}`,
      { signal: AbortSignal.timeout(15_000) },
    );
    if (!res.ok) {
      return new NextResponse(null, { status: res.status, headers: { "Cache-Control": "no-store" } });
    }
    const buf = await res.arrayBuffer();
    return new NextResponse(buf, {
      status: 200,
      headers: {
        "Content-Type": "image/webp",
        "Cache-Control": "public, max-age=3600",
        "X-Content-Type-Options": "nosniff",
        "Content-Security-Policy": "default-src 'none'",
      },
    });
  } catch {
    return new NextResponse(null, { status: 503, headers: { "Cache-Control": "no-store" } });
  }
}
