import { NextResponse, type NextRequest } from "next/server";
import {
  buildUpstreamUrl,
  getInternalApiBaseUrl,
  readSessionTokenFromCookies,
  sanitizeAttachmentContentDisposition,
} from "@/lib/auth/bff";

const ATTACHMENT_ID_RE = /^matt_[0-9a-f]{16,24}$/;
const IMAGE_THUMBNAIL_MIMES = new Set(["image/jpeg", "image/png", "image/webp"]);
const SAFE_BINARY_MIMES = new Set([
  "image/jpeg",
  "image/png",
  "image/webp",
  "application/pdf",
  "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
  "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
  "text/csv",
]);

export async function GET(
  request: NextRequest,
  context: { params: Promise<{ attachmentId: string; action: string }> },
): Promise<NextResponse> {
  const { attachmentId, action } = await context.params;
  if (
    !ATTACHMENT_ID_RE.test(attachmentId) ||
    (action !== "download" && action !== "thumbnail")
  ) {
    return NextResponse.json(
      {
        error_code: "NOT_FOUND",
        message: "Đường dẫn tệp không hợp lệ.",
        details: null,
      },
      { status: 404, headers: { "Cache-Control": "no-store" } },
    );
  }

  const sessionToken = readSessionTokenFromCookies(request.cookies);
  if (!sessionToken) {
    return NextResponse.json(
      {
        error_code: "AUTH_REQUIRED",
        message: "Cần đăng nhập để truy cập tệp đính kèm.",
        details: null,
      },
      { status: 401, headers: { "Cache-Control": "no-store" } },
    );
  }

  let upstreamUrl: string;
  try {
    upstreamUrl = buildUpstreamUrl(
      getInternalApiBaseUrl(),
      `/api/v1/messages/attachments/${attachmentId}/${action}`,
      "",
    );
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

  let upstreamRes: Response;
  try {
    upstreamRes = await fetch(upstreamUrl, {
      method: "GET",
      headers: {
        Authorization: `Bearer ${sessionToken}`,
      },
      cache: "no-store",
      signal: AbortSignal.timeout(45_000),
    });
  } catch {
    return NextResponse.json(
      {
        error_code: "BACKEND_UNREACHABLE",
        message: "Không thể tải tệp đính kèm.",
        details: null,
      },
      { status: 503, headers: { "Cache-Control": "no-store" } },
    );
  }

  if (!upstreamRes.ok) {
    let payload: unknown = null;
    try {
      payload = await upstreamRes.json();
    } catch {
      payload = {
        error_code: "ATTACHMENT_UNAVAILABLE",
        message: "Bạn không có quyền xem hoặc tệp không tồn tại.",
        details: null,
      };
    }
    return NextResponse.json(payload, {
      status: upstreamRes.status,
      headers: { "Cache-Control": "no-store" },
    });
  }

  const rawContentType = upstreamRes.headers.get("content-type") ?? "";
  const mediaType = rawContentType.split(";")[0]?.trim().toLowerCase() ?? "";
  const allowedMimes = action === "thumbnail" ? IMAGE_THUMBNAIL_MIMES : SAFE_BINARY_MIMES;
  if (!allowedMimes.has(mediaType)) {
    return NextResponse.json(
      {
        error_code: "UNSAFE_UPSTREAM_MEDIA_TYPE",
        message: "Định dạng tệp phản hồi không nằm trong danh sách an toàn.",
        details: null,
      },
      { status: 502, headers: { "Cache-Control": "no-store" } },
    );
  }

  const buffer = await upstreamRes.arrayBuffer();
  const resHeaders = new Headers({
    "Content-Type": rawContentType || mediaType,
    "Cache-Control": "private, no-store",
    "X-Content-Type-Options": "nosniff",
    "Content-Security-Policy": "default-src 'none'; sandbox",
  });
  if (action === "download") {
    const disp = upstreamRes.headers.get("content-disposition");
    resHeaders.set(
      "Content-Disposition",
      sanitizeAttachmentContentDisposition(disp, `${attachmentId}.bin`),
    );
  }
  return new NextResponse(buffer, {
    status: 200,
    headers: resHeaders,
  });
}
