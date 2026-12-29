/**
 * Resolve a single safe HTTP(S) storefront origin from a raw value that may
 * contain a comma-separated allowlist (e.g. "https://shop.example.com,http://127.0.0.1:13200").
 */
export function resolveSafeStorefrontOrigin(
  raw: string | null | undefined,
): string | null {
  if (!raw) {
    return null;
  }
  const parts = raw.split(",");
  for (const part of parts) {
    const candidate = part.trim().replace(/^['"]|['"]$/g, "").trim();
    if (!candidate) {
      continue;
    }
    try {
      const parsed = new URL(candidate);
      if (parsed.protocol === "http:" || parsed.protocol === "https:") {
        return parsed.origin;
      }
    } catch {
      // Skip malformed entry and try the next candidate.
    }
  }
  return null;
}
