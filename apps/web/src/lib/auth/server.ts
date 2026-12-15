import "server-only";

import { cookies } from "next/headers";
import { getInternalApiBaseUrl, readSessionTokenFromCookies } from "@/lib/auth/bff";
import type { AuthUserPublic } from "@/types/auth";

export type ServerAuthState =
  | { status: "authenticated"; user: AuthUserPublic }
  | { status: "unauthenticated"; user: null }
  | {
      status: "unavailable";
      user: null;
      errorCode: string;
      message: string;
    };

export async function getServerAuthState(): Promise<ServerAuthState> {
  const cookieStore = await cookies();
  const sessionToken = readSessionTokenFromCookies(cookieStore);

  if (!sessionToken || sessionToken.trim().length === 0) {
    return { status: "unauthenticated", user: null };
  }

  let upstreamUrl: string;
  try {
    upstreamUrl = `${getInternalApiBaseUrl()}/api/v1/auth/me`;
  } catch {
    return {
      status: "unavailable",
      user: null,
      errorCode: "BFF_CONFIG_ERROR",
      message: "Hệ thống tạm thời chưa sẵn sàng. Vui lòng thử lại sau.",
    };
  }

  let response: Response;
  try {
    response = await fetch(upstreamUrl, {
      method: "GET",
      headers: {
        Accept: "application/json",
        Authorization: `Bearer ${sessionToken}`,
      },
      cache: "no-store",
      signal: AbortSignal.timeout(8_000),
    });
  } catch {
    return {
      status: "unavailable",
      user: null,
      errorCode: "BACKEND_UNREACHABLE",
      message: "Không thể tải dữ liệu. Vui lòng thử lại.",
    };
  }

  if (response.status === 200) {
    try {
      const user = (await response.json()) as AuthUserPublic;
      return { status: "authenticated", user };
    } catch {
      return {
        status: "unavailable",
        user: null,
        errorCode: "INVALID_UPSTREAM_RESPONSE",
        message: "Không thể tải dữ liệu. Vui lòng thử lại.",
      };
    }
  }

  if (response.status === 401) {
    return { status: "unauthenticated", user: null };
  }

  let errorCode = "AUTH_SERVICE_UNAVAILABLE";
  let message = "Không thể kiểm tra phiên đăng nhập lúc này. Vui lòng thử lại.";
  try {
    const body = (await response.json()) as {
      error_code?: string;
      message?: string;
    };
    if (body.error_code) {
      errorCode = body.error_code;
    }
    if (body.message) {
      message = body.message;
    }
  } catch {
    // Keep safe generic unavailable message.
  }

  return {
    status: "unavailable",
    user: null,
    errorCode,
    message,
  };
}
