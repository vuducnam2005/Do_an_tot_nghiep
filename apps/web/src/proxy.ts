import { NextResponse, type NextRequest } from "next/server";

/**
 * Retail HTML documents are sent with `Cache-Control: no-transform` so edge proxies (Cloudflare)
 * do not rewrite the page body (e.g. injecting Web Analytics beacons blocked by our strict CSP).
 */
export function proxy(request: NextRequest): NextResponse {
  const response = NextResponse.next();
  const accept = request.headers.get("accept") ?? "";
  if (request.method === "GET" && accept.includes("text/html")) {
    response.headers.set("Cache-Control", "private, no-cache, no-transform");
  }
  return response;
}

export const config = {
  matcher: ["/((?!api/|_next/|images/|favicon|icon\\.svg|robots\\.txt|sitemap\\.xml).*)"],
};
