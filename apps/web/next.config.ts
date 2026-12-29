import type { NextConfig } from "next";

const customDistDir = process.env.NEXT_DIST_DIR?.trim();
const isDev = process.env.NODE_ENV !== "production";
const hasHttpsOrigin = (process.env.APP_ORIGIN ?? "")
  .split(",")
  .some((o) => o.trim().toLowerCase().startsWith("https://"));

const cspHeader = [
  "default-src 'self'",
  `script-src 'self' 'unsafe-inline'${isDev ? " 'unsafe-eval'" : ""}`,
  "style-src 'self' 'unsafe-inline'",
  "img-src 'self' blob: data: https://tiles.openfreemap.org",
  "font-src 'self' data: https://tiles.openfreemap.org",
  "connect-src 'self' https://tiles.openfreemap.org",
  "worker-src 'self' blob:",
  "child-src 'self' blob:",
  "object-src 'none'",
  "base-uri 'self'",
  "form-action 'self'",
  "frame-ancestors 'none'",
].join("; ");

const securityHeaders = [
  { key: "X-Content-Type-Options", value: "nosniff" },
  { key: "X-Frame-Options", value: "DENY" },
  { key: "Referrer-Policy", value: "strict-origin-when-cross-origin" },
  {
    key: "Permissions-Policy",
    value: "camera=(), microphone=(), geolocation=(), payment=()",
  },
  { key: "Content-Security-Policy", value: cspHeader },
  ...(hasHttpsOrigin && !isDev
    ? [{ key: "Strict-Transport-Security", value: "max-age=31536000" }]
    : []),
];

const nextConfig: NextConfig = {
  ...(customDistDir ? { distDir: customDistDir } : {}),
  devIndicators: false,
  cacheComponents: true,
  partialPrefetching: true,
  async redirects() {
    // These screens became one centre; links in older messages keep working.
    return [
      {
        source: "/branch-ops",
        has: [{ type: "query", key: "tab", value: "staff" }],
        destination: "/settings?tab=users",
        permanent: false,
      },
      { source: "/branch-ops", destination: "/ops", permanent: false },
      ...["/audit", "/jobs", "/sources", "/lakehouse"].map((source) => ({
        source,
        destination: "/ops",
        permanent: false,
      })),
    ];
  },
  async headers() {
    return [
      {
        source: "/(.*)",
        headers: securityHeaders,
      },
    ];
  },
  turbopack: {
    rules: {
      "*.css": {
        loaders: ["@tailwindcss/turbopack"],
        as: "*.css",
      },
    },
  },
};

export default nextConfig;
