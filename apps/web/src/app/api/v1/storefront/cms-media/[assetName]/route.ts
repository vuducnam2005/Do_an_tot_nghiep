import { NextResponse, type NextRequest } from "next/server";
import { getInternalApiBaseUrl } from "@/lib/auth/bff";

const ASSET_NAME_RE = /^[0-9a-f]{24}\.webp$/;

export async function GET(
  _req: NextRequest,
  context: { params: Promise<{ assetName: string }> },
): Promise<NextResponse> {
  const { assetName } = await context.params;
  if (!ASSET_NAME_RE.test(assetName)) {
    return new NextResponse(null, { status: 404 });
  }
  try {
    const res = await fetch(`${getInternalApiBaseUrl()}/api/v1/storefront/cms-media/${assetName}`, {
      signal: AbortSignal.timeout(15_000),
    });
    if (!res.ok) return new NextResponse(null, { status: res.status });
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
    return new NextResponse(null, { status: 503 });
  }
}
