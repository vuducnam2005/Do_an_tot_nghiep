import type { MobileReadSyncBundleResponse } from "../api/types";

/**
 * Read-first offline cache scoped strictly by (userId, tenantScopeKey).
 *
 * Security invariants:
 * - Stores ONLY non-secret read-only summary bundles (never tokens, passwords, MFA or raw push tokens).
 * - Cleared immediately on logout, 401 session revocation, or tenant/workspace switch.
 * - Explicitly forbids offline write actions (approve/reject decisions, alert triage, AI chat).
 */

const FORBIDDEN_SECRET_KEYS = new Set([
  "access_token",
  "token",
  "password",
  "password_hash",
  "challenge_token",
  "push_token",
  "secret",
  "token_ciphertext",
  "pickup_code",
  "vnp_securehash",
  "csts_token",
]);

export interface OfflineCacheEnvelope {
  scopeKey: string;
  userId: number;
  tenantScopeKey: string;
  savedAtIso: string;
  bundle: MobileReadSyncBundleResponse;
}

export interface OfflineCacheStatus {
  hasCachedData: boolean;
  savedAtIso: string | null;
  snapshotToken: string | null;
  isStale: boolean;
  ageMinutes: number | null;
}

function assertNoSecretFields(value: unknown, depth = 0): void {
  if (depth > 8 || value === null || typeof value !== "object") return;
  if (Array.isArray(value)) {
    for (const item of value) {
      assertNoSecretFields(item, depth + 1);
    }
    return;
  }
  for (const [k, v] of Object.entries(value as Record<string, unknown>)) {
    if (FORBIDDEN_SECRET_KEYS.has(k.toLowerCase())) {
      throw new Error(`Từ chối lưu trường nhạy cảm (${k}) vào bộ nhớ đệm ngoại tuyến.`);
    }
    assertNoSecretFields(v, depth + 1);
  }
}

export class ReadFirstOfflineCache {
  private readonly entries = new Map<string, OfflineCacheEnvelope>();
  private readonly maxStaleMinutes: number;

  constructor(maxStaleMinutes = 60) {
    this.maxStaleMinutes = maxStaleMinutes;
  }

  static buildScopeKey(userId: number, tenantScopeKey: string, branchScopeKey = "default"): string {
    return `u:${userId}|t:${tenantScopeKey}|loc:${branchScopeKey}`;
  }

  save(
    userId: number,
    tenantScopeKey: string,
    bundle: MobileReadSyncBundleResponse,
    now = new Date(),
    branchScopeKey = "default",
  ): OfflineCacheEnvelope {
    assertNoSecretFields(bundle);
    const scopeKey = ReadFirstOfflineCache.buildScopeKey(userId, tenantScopeKey, branchScopeKey);
    const envelope: OfflineCacheEnvelope = {
      scopeKey,
      userId,
      tenantScopeKey,
      savedAtIso: now.toISOString(),
      bundle,
    };
    this.entries.set(scopeKey, envelope);
    return envelope;
  }

  read(userId: number, tenantScopeKey: string, branchScopeKey = "default"): OfflineCacheEnvelope | null {
    const scopeKey = ReadFirstOfflineCache.buildScopeKey(userId, tenantScopeKey, branchScopeKey);
    return this.entries.get(scopeKey) ?? null;
  }

  getStatus(
    userId: number,
    tenantScopeKey: string,
    now = new Date(),
    branchScopeKey = "default",
  ): OfflineCacheStatus {
    const env = this.read(userId, tenantScopeKey, branchScopeKey);
    if (!env) {
      return {
        hasCachedData: false,
        savedAtIso: null,
        snapshotToken: null,
        isStale: false,
        ageMinutes: null,
      };
    }
    const savedMs = new Date(env.savedAtIso).getTime();
    const ageMinutes = Math.max(0, Math.round((now.getTime() - savedMs) / 60000));
    return {
      hasCachedData: true,
      savedAtIso: env.savedAtIso,
      snapshotToken: env.bundle.snapshot_token,
      isStale: ageMinutes > this.maxStaleMinutes,
      ageMinutes,
    };
  }

  clearScope(userId: number, tenantScopeKey: string, branchScopeKey = "default"): void {
    this.entries.delete(ReadFirstOfflineCache.buildScopeKey(userId, tenantScopeKey, branchScopeKey));
  }

  clearAll(): void {
    this.entries.clear();
  }

  size(): number {
    return this.entries.size;
  }
}

export function assertOnlineForWriteAction(isOffline: boolean, actionLabelVi: string): void {
  if (isOffline) {
    throw new Error(
      `Không thể ${actionLabelVi} khi đang ở chế độ ngoại tuyến. Vui lòng kết nối mạng để xác thực với máy chủ.`,
    );
  }
}
