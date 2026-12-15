import type { NextRequest } from "next/server";
import { forwardVnpayCallback } from "@/lib/auth/vnpay-callback";

export async function GET(request: NextRequest): Promise<Response> {
  return forwardVnpayCallback(request, "return");
}
