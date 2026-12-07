import type { NextConfig } from "next";

const customDistDir = process.env.NEXT_DIST_DIR?.trim();

const nextConfig: NextConfig = {
  ...(customDistDir ? { distDir: customDistDir } : {}),
  devIndicators: false,
  cacheComponents: true,
  partialPrefetching: true,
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
