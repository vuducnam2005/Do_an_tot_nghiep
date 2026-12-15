import { NextResponse } from "next/server";
import { getInternalApiBaseUrl } from "@/lib/auth/bff";

export async function GET(): Promise<NextResponse> {
  let upstreamUrl: string;
  try {
    upstreamUrl = `${getInternalApiBaseUrl()}/health`;
  } catch {
    return NextResponse.json(
      {
        error_code: "BFF_CONFIG_ERROR",
        message: "Hệ thống tạm thời chưa sẵn sàng.",
        details: null,
      },
      { status: 503, headers: { "Cache-Control": "no-store" } },
    );
  }

  try {
    const response = await fetch(upstreamUrl, {
      method: "GET",
      headers: { Accept: "application/json" },
      cache: "no-store",
      signal: AbortSignal.timeout(5_000),
    });
    const payload = await response.json();
    return NextResponse.json(payload, {
      status: response.status,
      headers: { "Cache-Control": "no-store" },
    });
  } catch {
    return NextResponse.json(
      {
        error_code: "BACKEND_UNREACHABLE",
        message: "Không thể kết nối tới hệ thống.",
        details: null,
      },
      { status: 503, headers: { "Cache-Control": "no-store" } },
    );
  }
}
