import { NextResponse, type NextRequest } from "next/server";
import {
  buildClearSessionCookieOptions,
  buildMfaChallengeCookieOptions,
  buildSessionCookieOptions,
  buildUpstreamUrl,
  getAllowedOrigins,
  getInternalApiBaseUrl,
  getMaxBodyBytesForPath,
  getUpstreamTimeoutMsForPath,
  HOST_MFA_CHALLENGE_COOKIE_NAME,
  HOST_SESSION_COOKIE_NAME,
  isBinaryDownloadRoute,
  isJsonContentType,
  MFA_CHALLENGE_COOKIE_NAME,
  readBoundedRequestBody,
  readMfaChallengeFromCookies,
  readSessionTokenFromCookies,
  resolveAllowedBffRoute,
  resolveEffectiveRequestOrigin,
  resolveMfaChallengeCookieName,
  resolveSessionCookieName,
  sanitizeAttachmentContentDisposition,
  SESSION_COOKIE_NAME,
  stripAccessTokenForBrowser,
  stripMfaChallengeForBrowser,
  validateMutationOrigin,
  XLSX_MIME_TYPE,
} from "@/lib/auth/bff";

function noStoreJson(payload: unknown, status: number): NextResponse {
  return NextResponse.json(payload, {
    status,
    headers: {
      "Cache-Control": "no-store",
    },
  });
}

async function handleBffRequest(
  request: NextRequest,
  context: { params: Promise<{ path: string[] }> },
): Promise<NextResponse> {
  const { path } = await context.params;
  const routeCheck = resolveAllowedBffRoute(request.method, path);
  if (!routeCheck.ok) {
    return noStoreJson(
      {
        error_code: routeCheck.errorCode,
        message: routeCheck.message,
        details: null,
      },
      routeCheck.status,
    );
  }

  const allowedOrigins = getAllowedOrigins();
  const methodUpper = request.method.toUpperCase();
  const isMutation = methodUpper !== "GET";
  const requiresJsonBody = isMutation && methodUpper !== "DELETE";
  if (isMutation) {
    const requestOriginHeader = request.headers.get("origin");
    if (!validateMutationOrigin(requestOriginHeader, allowedOrigins)) {
      return noStoreJson(
        {
          error_code: "REQUEST_ORIGIN_REJECTED",
          message: "Yêu cầu bị từ chối do nguồn gốc không hợp lệ.",
          details: null,
        },
        403,
      );
    }

    if (requiresJsonBody && !isJsonContentType(request.headers.get("content-type"))) {
      return noStoreJson(
        {
          error_code: "UNSUPPORTED_MEDIA_TYPE",
          message: "Yêu cầu phải sử dụng Content-Type: application/json.",
          details: null,
        },
        415,
      );
    }
  }

  let upstreamUrl: string;
  try {
    upstreamUrl = buildUpstreamUrl(
      getInternalApiBaseUrl(),
      routeCheck.upstreamPath,
      request.nextUrl.search,
    );
  } catch {
    return noStoreJson(
      {
        error_code: "BFF_CONFIG_ERROR",
        message: "Hệ thống tạm thời chưa sẵn sàng. Vui lòng thử lại.",
        details: null,
      },
      503,
    );
  }

  const isFileDownloadRoute = isBinaryDownloadRoute(routeCheck.upstreamPath);

  // Never forward browser Authorization or Cookie headers; inject Bearer only from HttpOnly session cookie.
  const upstreamHeaders = new Headers({
    Accept: isFileDownloadRoute
      ? `${XLSX_MIME_TYPE}, text/csv, application/json`
      : "application/json",
  });
  const rawUserAgent = request.headers.get("user-agent") ?? "";
  const safeUserAgent = rawUserAgent
    .replace(/[\x00-\x1f\x7f]+/g, " ")
    .trim()
    .slice(0, 200);
  if (safeUserAgent) {
    upstreamHeaders.set("User-Agent", safeUserAgent);
  }

  const isLoginRoute = routeCheck.upstreamPath === "/api/v1/auth/login";
  const isMfaVerifyLoginRoute =
    routeCheck.upstreamPath === "/api/v1/identity/mfa/verify-login";
  const isTokenIssuingRoute =
    isLoginRoute ||
    isMfaVerifyLoginRoute ||
    routeCheck.upstreamPath === "/api/v1/auth/change-password";
  const isPublicAuthRoute =
    isLoginRoute ||
    isMfaVerifyLoginRoute ||
    routeCheck.upstreamPath === "/api/v1/auth/public-options" ||
    routeCheck.upstreamPath === "/api/v1/auth/register" ||
    routeCheck.upstreamPath.startsWith("/api/v1/auth/recovery/");
  const isLogoutRoute = routeCheck.upstreamPath === "/api/v1/auth/logout";

  const sessionToken = readSessionTokenFromCookies(request.cookies);
  if (!isPublicAuthRoute && sessionToken) {
    upstreamHeaders.set("Authorization", `Bearer ${sessionToken}`);
  }

  let bodyText: string | undefined;
  if (requiresJsonBody) {
    const bodyResult = await readBoundedRequestBody(
      request,
      getMaxBodyBytesForPath(routeCheck.upstreamPath),
    );
    if (!bodyResult.ok) {
      return noStoreJson(
        {
          error_code: bodyResult.errorCode,
          message: bodyResult.message,
          details: null,
        },
        bodyResult.status,
      );
    }
    upstreamHeaders.set("Content-Type", "application/json");
    bodyText = bodyResult.bodyText;

    if (isMfaVerifyLoginRoute) {
      const mfaCookie = readMfaChallengeFromCookies(request.cookies);
      if (mfaCookie) {
        try {
          const parsedBody = JSON.parse(bodyText || "{}") as Record<string, unknown>;
          if (!parsedBody.challenge_token) {
            bodyText = JSON.stringify({
              ...parsedBody,
              challenge_token: mfaCookie,
            });
          }
        } catch {
          // Preserve raw body so FastAPI returns crisp 422 JSON validation error.
        }
      }
    }
  }

  let upstreamResponse: Response;
  const timeoutMs = getUpstreamTimeoutMsForPath(routeCheck.upstreamPath);
  const executeUpstreamFetch = (): Promise<Response> => {
    const timeoutSignal = AbortSignal.timeout(timeoutMs);
    const combinedSignal =
      typeof AbortSignal.any === "function" && request.signal
        ? AbortSignal.any([request.signal, timeoutSignal])
        : timeoutSignal;
    return fetch(upstreamUrl, {
      method: methodUpper,
      headers: upstreamHeaders,
      body: requiresJsonBody ? bodyText : undefined,
      cache: "no-store",
      signal: combinedSignal,
    });
  };
  try {
    upstreamResponse = await executeUpstreamFetch();
  } catch (error) {
    const isClientAborted = Boolean(request.signal?.aborted);
    const isTimeoutOrAbort =
      error instanceof DOMException &&
      (error.name === "TimeoutError" || error.name === "AbortError");
    // Retry once immediately for idempotent GET on stale keep-alive socket reset (not timeout/abort).
    if (
      methodUpper === "GET" &&
      !isFileDownloadRoute &&
      !isClientAborted &&
      !isTimeoutOrAbort
    ) {
      try {
        await new Promise((r) => setTimeout(r, 120));
        upstreamResponse = await executeUpstreamFetch();
      } catch (retryError) {
        if (
          retryError instanceof DOMException &&
          (retryError.name === "TimeoutError" || retryError.name === "AbortError")
        ) {
          return noStoreJson(
            {
              error_code: "GATEWAY_TIMEOUT",
              message: "Yêu cầu xử lý quá lâu. Vui lòng thử lại.",
              details: null,
            },
            504,
          );
        }
        return noStoreJson(
          {
            error_code: "BACKEND_UNREACHABLE",
            message: "Không thể tải dữ liệu. Vui lòng thử lại.",
            details: null,
          },
          503,
        );
      }
    } else if (isTimeoutOrAbort) {
      return noStoreJson(
        {
          error_code: "GATEWAY_TIMEOUT",
          message: "Yêu cầu xử lý quá lâu. Vui lòng thử lại.",
          details: null,
        },
        504,
      );
    } else {
      return noStoreJson(
        {
          error_code: "BACKEND_UNREACHABLE",
          message: "Không thể tải dữ liệu. Vui lòng thử lại.",
          details: null,
        },
        503,
      );
    }
  }

  if (isFileDownloadRoute && upstreamResponse.ok) {
    const upstreamType =
      upstreamResponse.headers.get("content-type")?.toLowerCase() ?? "";
    const isXlsx = upstreamType.includes(XLSX_MIME_TYPE);
    const isCsv = upstreamType.includes("text/csv");
    if (!isXlsx && !isCsv) {
      return noStoreJson(
        {
          error_code: "INVALID_UPSTREAM_RESPONSE",
          message: "Không thể tải tệp báo cáo. Vui lòng thử lại.",
          details: null,
        },
        502,
      );
    }

    const fileBuffer = await upstreamResponse.arrayBuffer();
    const safeDisposition = sanitizeAttachmentContentDisposition(
      upstreamResponse.headers.get("content-disposition"),
      isXlsx ? "bao-cao.xlsx" : "bao-cao.csv",
    );
    const snapshotToken = upstreamResponse.headers.get("x-report-snapshot-token");
    const contentSha256 = upstreamResponse.headers.get("x-content-sha256");
    const fileHeaders = new Headers({
      "Content-Type": isXlsx ? XLSX_MIME_TYPE : "text/csv; charset=utf-8",
      "Content-Disposition": safeDisposition,
      "Cache-Control": "no-store",
      "X-Content-Type-Options": "nosniff",
    });
    if (snapshotToken && /^[a-f0-9]{16,128}$/i.test(snapshotToken)) {
      fileHeaders.set("X-Report-Snapshot-Token", snapshotToken);
    }
    if (contentSha256 && /^[a-f0-9]{64}$/i.test(contentSha256)) {
      fileHeaders.set("X-Content-SHA256", contentSha256);
    }
    return new NextResponse(fileBuffer, {
      status: 200,
      headers: fileHeaders,
    });
  }

  if (upstreamResponse.status === 204) {
    return new NextResponse(null, {
      status: 204,
      headers: {
        "Cache-Control": "no-store",
      },
    });
  }

  if (
    !isTokenIssuingRoute &&
    !isLogoutRoute &&
    isJsonContentType(upstreamResponse.headers.get("content-type"))
  ) {
    const rawBytes = await upstreamResponse.arrayBuffer().catch(() => null);
    if (rawBytes && rawBytes.byteLength > 0) {
      const outHeaders = new Headers({
        "Content-Type": "application/json; charset=utf-8",
        "Cache-Control": "no-store",
      });
      const upstreamTiming = upstreamResponse.headers.get("x-response-time-ms");
      if (upstreamTiming) {
        outHeaders.set("X-Upstream-Response-Time-Ms", upstreamTiming);
      }
      return new NextResponse(rawBytes, {
        status: upstreamResponse.status,
        headers: outHeaders,
      });
    }
  }

  let parsedPayload: unknown = null;
  try {
    parsedPayload = await upstreamResponse.json();
  } catch {
    parsedPayload = null;
  }

  const requestOrigin = resolveEffectiveRequestOrigin({
    originHeader: request.headers.get("origin"),
    forwardedProtoHeader: request.headers.get("x-forwarded-proto"),
    forwardedHostHeader: request.headers.get("x-forwarded-host"),
    hostHeader: request.headers.get("host"),
    nextUrlOrigin: request.nextUrl.origin,
    allowedOrigins,
  });

  if (isTokenIssuingRoute && upstreamResponse.status === 200) {
    const rawRecord =
      parsedPayload && typeof parsedPayload === "object"
        ? (parsedPayload as Record<string, unknown>)
        : null;
    const rawChallengeToken =
      rawRecord &&
      rawRecord.mfa_required === true &&
      typeof rawRecord.challenge_token === "string"
        ? rawRecord.challenge_token
        : "";
    if (rawChallengeToken) {
      const safeChallenge = stripMfaChallengeForBrowser(parsedPayload);
      if (!safeChallenge) {
        return noStoreJson(
          {
            error_code: "INVALID_UPSTREAM_RESPONSE",
            message: "Không thể khởi tạo phiên xác thực hai bước. Vui lòng thử lại.",
            details: null,
          },
          502,
        );
      }
      const res = noStoreJson(safeChallenge, 200);
      res.cookies.set(
        resolveMfaChallengeCookieName({ requestOrigin }),
        rawChallengeToken,
        buildMfaChallengeCookieOptions(safeChallenge.challenge_expires_at, {
          requestOrigin,
        }),
      );
      return res;
    }

    const rawAccessToken =
      rawRecord && typeof rawRecord.access_token === "string"
        ? rawRecord.access_token
        : "";
    const publicSession = stripAccessTokenForBrowser(parsedPayload);

    if (!rawAccessToken || !publicSession) {
      return noStoreJson(
        {
          error_code: "INVALID_UPSTREAM_RESPONSE",
          message: "Không thể xác nhận thông tin đăng nhập. Vui lòng thử lại.",
          details: null,
        },
        502,
      );
    }

    const res = noStoreJson(publicSession, 200);
    const clearOpts = buildClearSessionCookieOptions({ requestOrigin });
    const secureOpts = buildClearSessionCookieOptions({
      requestOrigin: "https://retail.local",
    });
    res.cookies.set(
      resolveSessionCookieName({ requestOrigin }),
      rawAccessToken,
      buildSessionCookieOptions(publicSession.expires_at, { requestOrigin }),
    );
    res.cookies.set(MFA_CHALLENGE_COOKIE_NAME, "", clearOpts);
    if (clearOpts.secure) {
      res.cookies.set(HOST_MFA_CHALLENGE_COOKIE_NAME, "", secureOpts);
    }
    return res;
  }

  if (isLogoutRoute) {
    const clearOpts = buildClearSessionCookieOptions({ requestOrigin });
    const clearHostOpts = { ...clearOpts, secure: true };
    if (upstreamResponse.status === 200 || upstreamResponse.status === 401) {
      const res = noStoreJson(
        parsedPayload ?? { success: true },
        upstreamResponse.status,
      );
      res.cookies.set(SESSION_COOKIE_NAME, "", clearOpts);
      res.cookies.set(MFA_CHALLENGE_COOKIE_NAME, "", clearOpts);
      if (clearOpts.secure) {
        res.cookies.set(HOST_SESSION_COOKIE_NAME, "", clearHostOpts);
        res.cookies.set(HOST_MFA_CHALLENGE_COOKIE_NAME, "", clearHostOpts);
      }
      return res;
    }

    // Return upstream error status accurately, while still clearing any stale MFA challenge cookie.
    const errRes = noStoreJson(
      parsedPayload ?? {
        error_code: "DATABASE_UNAVAILABLE",
        message: "Không thể thu hồi phiên tại cơ sở dữ liệu.",
        details: null,
      },
      upstreamResponse.status,
    );
    errRes.cookies.set(MFA_CHALLENGE_COOKIE_NAME, "", clearOpts);
    if (clearOpts.secure) {
      errRes.cookies.set(HOST_MFA_CHALLENGE_COOKIE_NAME, "", clearHostOpts);
    }
    return errRes;
  }

  if (parsedPayload === null) {
    return noStoreJson(
      {
        error_code: "INVALID_UPSTREAM_RESPONSE",
        message: "Không thể tải dữ liệu. Vui lòng thử lại.",
        details: null,
      },
      upstreamResponse.status >= 400 ? upstreamResponse.status : 502,
    );
  }

  return noStoreJson(parsedPayload, upstreamResponse.status);
}

export async function GET(
  request: NextRequest,
  context: { params: Promise<{ path: string[] }> },
): Promise<NextResponse> {
  return handleBffRequest(request, context);
}

export async function POST(
  request: NextRequest,
  context: { params: Promise<{ path: string[] }> },
): Promise<NextResponse> {
  return handleBffRequest(request, context);
}

export async function PATCH(
  request: NextRequest,
  context: { params: Promise<{ path: string[] }> },
): Promise<NextResponse> {
  return handleBffRequest(request, context);
}

export async function PUT(
  request: NextRequest,
  context: { params: Promise<{ path: string[] }> },
): Promise<NextResponse> {
  return handleBffRequest(request, context);
}

export async function DELETE(
  request: NextRequest,
  context: { params: Promise<{ path: string[] }> },
): Promise<NextResponse> {
  return handleBffRequest(request, context);
}
