import { NextResponse, type NextRequest } from "next/server";
import { buildUpstreamUrl, getInternalApiBaseUrl } from "@/lib/auth/bff";

// Only these server-verified callbacks are public. No cookie/Bearer/tenant forwarding.
export async function forwardVnpayCallback(
  request: NextRequest,
  callback: "ipn" | "return",
): Promise<Response> {
  const headers = { "Cache-Control": "no-store", "Referrer-Policy": "no-referrer" };
  if (callback !== "ipn" && callback !== "return") {
    return NextResponse.json({ error_code: "NOT_FOUND" }, { status: 404, headers });
  }
  const fallback = callback === "ipn"
    ? { RspCode: "99", Message: "Payment unavailable" }
    : { signature_valid: false, payment_confirmed: false, message: "Chưa thể xác thực kết quả thanh toán." };
  if (request.nextUrl.search.length > 8192) {
    return NextResponse.json(fallback, { headers });
  }
  try {
    const url = buildUpstreamUrl(
      getInternalApiBaseUrl(), `/api/v1/payments/vnpay/${callback}`, request.nextUrl.search,
    );
    const upstream = await fetch(url, {
      method: "GET", headers: { Accept: "application/json" }, cache: "no-store",
      signal: AbortSignal.any([request.signal, AbortSignal.timeout(10_000)]),
      redirect: "error",
    });
    if (!upstream.ok) return NextResponse.json(fallback, { headers });
    const data: unknown = await upstream.json();
    if (!data || typeof data !== "object") return NextResponse.json(fallback, { headers });
    const value = data as Record<string, unknown>;
    if (callback === "ipn") {
      const code = value.RspCode;
      if (typeof code !== "string" || !["00", "01", "02", "04", "97", "99"].includes(code)) {
        return NextResponse.json(fallback, { headers });
      }
      return NextResponse.json({ RspCode: code, Message: "Payment notification processed" }, { headers });
    }
    // A browser redirect is never an assertion that payment has been confirmed.
    return NextResponse.json({
      signature_valid: value.signature_valid === true, payment_confirmed: false,
      message: value.signature_valid === true
        ? "Đã nhận kết quả chuyển hướng. Cần kiểm tra trạng thái thanh toán từ máy chủ."
        : "Chưa thể xác thực kết quả thanh toán.",
    }, { headers });
  } catch {
    return NextResponse.json(fallback, { headers });
  }
}
