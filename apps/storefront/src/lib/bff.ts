export const CUSTOMER_SESSION_COOKIE = "storefront_customer_session";
export const HOST_CUSTOMER_SESSION_COOKIE = "__Host-storefront_customer_session";
export const MAX_STOREFRONT_JSON_BYTES = 65_536;
export const MAX_STOREFRONT_UPLOAD_BYTES = 6 * 1024 * 1024;

const DEFAULT_API_BASE = "http://127.0.0.1:8000";
const DEFAULT_ORIGINS = ["http://127.0.0.1:3100", "http://localhost:3100"];

export function getInternalApiBaseUrl(): string {
  const raw = (process.env.API_INTERNAL_BASE_URL ?? DEFAULT_API_BASE).trim().replace(/\/+$/, "");
  const u = new URL(raw);
  if (u.protocol !== "http:" && u.protocol !== "https:") {
    throw new Error("INVALID_API_BASE_URL");
  }
  return u.origin;
}

export function getAllowedStorefrontOrigins(): string[] {
  const raw = (process.env.STOREFRONT_APP_ORIGIN ?? "").trim();
  if (!raw) return DEFAULT_ORIGINS;
  return raw
    .split(",")
    .map((s) => s.trim().replace(/\/+$/, ""))
    .filter(Boolean);
}

export function shouldUseSecureCustomerCookie(request?: Pick<Request, "headers" | "url">): boolean {
  const origins = getAllowedStorefrontOrigins();
  if (origins.length > 0 && origins.every((o) => o.startsWith("https://"))) {
    return true;
  }
  if (request) {
    const fwdProto = request.headers.get("x-forwarded-proto")?.split(",")[0]?.trim().toLowerCase();
    if (fwdProto === "https") return true;
    if (fwdProto === "http") return false;
    try {
      return new URL(request.url).protocol === "https:";
    } catch {
      // Fallback to configured origins
    }
  }
  return origins.some((o) => o.startsWith("https://"));
}

export function resolveCustomerCookieName(request?: Pick<Request, "headers" | "url">): string {
  return shouldUseSecureCustomerCookie(request) ? HOST_CUSTOMER_SESSION_COOKIE : CUSTOMER_SESSION_COOKIE;
}

export function readCustomerTokenFromCookies(cookieStore: {
  get(name: string): { value: string } | undefined;
}): string | undefined {
  // Strictly NEVER reads retail_decision_session (staff cookie)!
  return (
    cookieStore.get(HOST_CUSTOMER_SESSION_COOKIE)?.value ??
    cookieStore.get(CUSTOMER_SESSION_COOKIE)?.value
  );
}

export function validateStorefrontOrigin(
  originHeader: string | null,
  allowedOrigins: readonly string[] = getAllowedStorefrontOrigins(),
): boolean {
  if (!originHeader) return false;
  const norm = originHeader.trim().replace(/\/+$/, "");
  return allowedOrigins.includes(norm);
}

const STATIC_STOREFRONT_ROUTES: Readonly<Record<string, readonly string[]>> = {
  stores: ["GET"],
  "stores/nearest": ["POST"],
  "maps/config": ["GET"],
  "maps/autocomplete": ["GET"],
  "maps/place": ["GET"],
  "maps/reverse": ["GET"],
  "maps/route": ["GET"],
  "homepage-feed": ["GET"],
  sale: ["GET"],
  "expiry-deals": ["GET"],
  "alerts/back-in-stock": ["POST"],
  vouchers: ["GET"],
  "vouchers/claim-batch": ["POST"],
  bundles: ["GET"],
  catalog: ["GET"],
  "catalog/suggest": ["GET"],
  "recommendations/cart": ["POST"],
  "payment-methods": ["GET"],
  "funnel-events": ["POST"],
  "auth/register": ["POST"],
  "auth/login": ["POST"],
  "auth/me": ["GET"],
  "auth/logout": ["POST"],
  "auth/change-password": ["POST"],
  addresses: ["GET", "POST"],
  cart: ["GET"],
  "cart/items": ["PUT"],
  "cart/meta": ["PATCH"],
  "cart/merge": ["POST"],
  "account/frequent-items": ["GET"],
  "account/loyalty": ["GET"],
  "account/vouchers": ["GET"],
  "checkout/shipping-quote": ["POST"],
  "checkout/preview": ["POST"],
  "checkout/orders": ["POST"],
  orders: ["GET"],
  "notifications/summary": ["GET"],
  "payments/vnpay/return-status": ["GET"],
  "cskh/prefill": ["GET"],
  "cskh/tickets": ["GET", "POST"],
};

const DYNAMIC_STOREFRONT_ROUTES: readonly { pattern: RegExp; methods: readonly string[] }[] = [
  { pattern: /^vouchers\/[A-Za-z0-9._:-]{2,64}\/claim$/, methods: ["POST"] },
  { pattern: /^stores\/[A-Za-z0-9._:-]{2,64}\/time-slots$/, methods: ["GET"] },
  { pattern: /^catalog\/[A-Za-z0-9._:-]{1,140}$/, methods: ["GET"] },
  { pattern: /^recommendations\/product\/[A-Za-z0-9._:-]{1,140}$/, methods: ["GET"] },
  { pattern: /^content\/[a-z0-9_-]{2,80}$/, methods: ["GET"] },
  { pattern: /^addresses\/[A-Za-z0-9._:-]{4,64}$/, methods: ["PATCH", "DELETE"] },
  { pattern: /^cart\/items\/[1-9]\d{0,17}$/, methods: ["DELETE"] },
  { pattern: /^orders\/[A-Za-z0-9._:-]{4,64}$/, methods: ["GET"] },
  {
    pattern: /^orders\/[A-Za-z0-9._:-]{4,64}\/(?:cancel|return-to-cart|returns|reviews|payment-attempts|bank-transfer|confirm-received|service-review)$/,
    methods: ["POST"],
  },
  {
    pattern: /^orders\/[A-Za-z0-9._:-]{4,64}\/bank-transfer\/report$/,
    methods: ["POST"],
  },
  {
    pattern: /^orders\/[A-Za-z0-9._:-]{4,64}\/schedule\/[A-Za-z0-9._:-]{4,64}\/decision$/,
    methods: ["POST"],
  },
  { pattern: /^cskh\/tickets\/[A-Za-z0-9._:-]{4,64}$/, methods: ["GET"] },
  { pattern: /^cskh\/tickets\/[A-Za-z0-9._:-]{4,64}\/messages$/, methods: ["POST"] },
];

export function resolveAllowedStorefrontRoute(
  method: string,
  segments: readonly string[],
): { ok: true; upstreamPath: string } | { ok: false } {
  if (!segments.length) return { ok: false };
  for (const seg of segments) {
    if (!seg || seg === "." || seg === ".." || seg.includes("/") || seg.includes("\\") || seg.includes("%")) {
      return { ok: false };
    }
  }
  const joined = segments.join("/");
  const upper = method.toUpperCase();
  const staticMethods = STATIC_STOREFRONT_ROUTES[joined];
  if (staticMethods && staticMethods.includes(upper)) {
    return { ok: true, upstreamPath: `/api/v1/storefront/${joined}` };
  }
  for (const entry of DYNAMIC_STOREFRONT_ROUTES) {
    if (entry.pattern.test(joined) && entry.methods.includes(upper)) {
      return { ok: true, upstreamPath: `/api/v1/storefront/${joined}` };
    }
  }
  return { ok: false };
}

export async function readBoundedBytes(
  request: Request,
  maxBytes: number,
): Promise<{ ok: true; bytes: ArrayBuffer } | { ok: false; status: number }> {
  const lenHdr = request.headers.get("content-length");
  if (lenHdr) {
    const parsed = Number(lenHdr);
    if (!Number.isFinite(parsed) || parsed < 0) return { ok: false, status: 400 };
    if (parsed > maxBytes) return { ok: false, status: 413 };
  }
  if (!request.body) return { ok: true, bytes: new ArrayBuffer(0) };
  const reader = request.body.getReader();
  const chunks: Uint8Array[] = [];
  let total = 0;
  try {
    while (true) {
      const { done, value } = await reader.read();
      if (done) break;
      if (value) {
        total += value.byteLength;
        if (total > maxBytes) {
          await reader.cancel();
          return { ok: false, status: 413 };
        }
        chunks.push(value);
      }
    }
  } catch {
    return { ok: false, status: 400 };
  }
  const out = new Uint8Array(total);
  let offset = 0;
  for (const c of chunks) {
    out.set(c, offset);
    offset += c.byteLength;
  }
  return { ok: true, bytes: out.buffer };
}

export function sanitizeDisposition(raw: string | null, fallbackName: string): string {
  const match = raw?.match(/filename="([^"]+)"/i);
  const candidate = (match?.[1] ?? fallbackName).replace(/[^\w.\- ()]/g, "_").slice(0, 120);
  return `attachment; filename="${candidate || fallbackName}"`;
}
