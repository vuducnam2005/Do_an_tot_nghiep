import { NextResponse, type NextRequest } from "next/server";
import { getInternalApiBaseUrl } from "@/lib/auth/bff";

const MAX_WEBHOOK_BYTES = 65_536;

/**
 * Public server-to-server webhook relay for SePay bank credit notifications.
 * Strictly forwards ONLY POST + Authorization header + bounded JSON body to FastAPI.
 * Never forwards browser/staff cookies. FastAPI enforces fail-closed SEPAY_ENABLED & constant-time API key check.
 */
export async function POST(request: NextRequest): Promise<Response> {
  const responseHeaders = {
    "Cache-Control": "no-store",
    "Referrer-Policy": "no-referrer",
  };

  try {
    const contentLength = Number(request.headers.get("content-length") ?? "0");
    if (Number.isFinite(contentLength) && contentLength > MAX_WEBHOOK_BYTES) {
      return NextResponse.json(
        { success: false, error_code: "PAYLOAD_TOO_LARGE" },
        { status: 413, headers: responseHeaders },
      );
    }

    const rawBody = await request.text();
    if (new TextEncoder().encode(rawBody).byteLength > MAX_WEBHOOK_BYTES) {
      return NextResponse.json(
        { success: false, error_code: "PAYLOAD_TOO_LARGE" },
        { status: 413, headers: responseHeaders },
      );
    }

    const upstreamHeaders: Record<string, string> = {
      Accept: "application/json",
      "Content-Type": "application/json",
    };
    const authHeader = request.headers.get("authorization");
    if (authHeader) {
      upstreamHeaders.Authorization = authHeader;
    }

    const upstream = await fetch(
      `${getInternalApiBaseUrl()}/api/v1/commerce/payments/sepay/webhook`,
      {
        method: "POST",
        headers: upstreamHeaders,
        body: rawBody,
        cache: "no-store",
        signal: AbortSignal.any([request.signal, AbortSignal.timeout(15_000)]),
        redirect: "error",
      },
    );

    const text = await upstream.text();
    return new NextResponse(text, {
      status: upstream.status,
      headers: {
        ...responseHeaders,
        "Content-Type": upstream.headers.get("content-type") ?? "application/json",
      },
    });
  } catch {
    return NextResponse.json(
      { success: false, error_code: "WEBHOOK_UPSTREAM_UNAVAILABLE" },
      { status: 503, headers: responseHeaders },
    );
  }
}
