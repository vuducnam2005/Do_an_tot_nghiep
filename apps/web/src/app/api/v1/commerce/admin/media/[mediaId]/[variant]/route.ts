import { NextResponse, type NextRequest } from "next/server";
import {
  buildUpstreamUrl,
  getInternalApiBaseUrl,
  readSessionTokenFromCookies,
} from "@/lib/auth/bff";

const MEDIA_ID_RE = /^cmed_[0-9a-f]{16,24}$/;

export async function GET(
  request: NextRequest,
  context: { params: Promise<{ mediaId: string; variant: string }> },
): Promise<NextResponse> {
  const { mediaId, variant } = await context.params;
  if (!MEDIA_ID_RE.test(mediaId) || (variant !== "main" && variant !== "thumb")) {
    return new NextResponse(null, { status: 404 });
  }
  const sessionToken = readSessionTokenFromCookies(request.cookies);
  if (!sessionToken) {
    return new NextResponse(null, { status: 401 });
  }
  const upstreamUrl = buildUpstreamUrl(
    getInternalApiBaseUrl(),
    `/api/v1/commerce/admin/media/${encodeURIComponent(mediaId)}/${variant}`,
    "",
  );
  try {
    const reqHeaders: Record<string, string> = {
      Authorization: `Bearer ${sessionToken}`,
      Accept: "image/webp",
    };
    const ifNoneMatch = request.headers.get("if-none-match");
    if (ifNoneMatch) {
      reqHeaders["If-None-Match"] = ifNoneMatch;
    }
    const res = await fetch(upstreamUrl, {
      method: "GET",
      headers: reqHeaders,
      cache: "no-store",
      signal: AbortSignal.timeout(25_000),
    });
    const etag = res.headers.get("etag");
    const outHeaders: Record<string, string> = {
      "Cache-Control": "private, max-age=3600, stale-while-revalidate=86400",
      "X-Content-Type-Options": "nosniff",
      "Content-Security-Policy": "default-src 'none'",
    };
    if (etag) {
      outHeaders["ETag"] = etag;
    }
    if (res.status === 304) {
      return new NextResponse(null, { status: 304, headers: outHeaders });
    }
    if (!res.ok) return new NextResponse(null, { status: res.status });
    const buf = await res.arrayBuffer();
    outHeaders["Content-Type"] = res.headers.get("content-type") || "image/webp";
    return new NextResponse(buf, {
      status: 200,
      headers: outHeaders,
    });
  } catch {
    return new NextResponse(null, { status: 503 });
  }
}
