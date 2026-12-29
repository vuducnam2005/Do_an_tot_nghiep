import { NextResponse, type NextRequest } from "next/server";

/**
 * Storefront HTML documents are sent with `Cache-Control: no-transform` so edge proxies (Cloudflare)
 * do not rewrite the page body, e.g. auto-injecting the Cloudflare Web Analytics beacon that the
 * storefront does not use and that its Content-Security-Policy intentionally blocks.
 * The CSP itself is unchanged; API, media and Next static assets are excluded by the matcher.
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
