import test from "node:test";
import assert from "node:assert/strict";
import {
  probeBiometricCapabilities,
  unlockWithBiometricsAndVerifyServerSession,
} from "../src/auth/biometrics.ts";
import {
  createExpoSecureVault,
  createMemorySecureVault,
} from "../src/auth/secureStorage.ts";
import {
  assertOnlineForWriteAction,
  ReadFirstOfflineCache,
} from "../src/offline/cacheStore.ts";

test("Expo SecureStore vault applies AFTER_FIRST_UNLOCK_THIS_DEVICE_ONLY and blocks invalid tokens", async () => {
  const backing = new Map();
  let capturedAccessible = null;
  const fakeSecureStore = {
    AFTER_FIRST_UNLOCK_THIS_DEVICE_ONLY: 6,
    async getItemAsync(k) {
      return backing.get(k) ?? null;
    },
    async setItemAsync(k, v, opts) {
      capturedAccessible = opts?.keychainAccessible ?? null;
      backing.set(k, v);
    },
    async deleteItemAsync(k) {
      backing.delete(k);
    },
  };

  const vault = createExpoSecureVault(fakeSecureStore);
  assert.equal(vault.backendName, "EXPO_SECURE_STORE");
  await vault.setToken("secure_opaque_token_abcdefghijklmnopqrstuvwxyz");
  assert.equal(capturedAccessible, 6);
  assert.equal(await vault.getToken(), "secure_opaque_token_abcdefghijklmnopqrstuvwxyz");
  await assert.rejects(() => vault.setToken("bad short"), /không hợp lệ/i);
  await vault.clearToken();
  assert.equal(await vault.getToken(), null);
});

test("biometric unlock NEVER bypasses server session revocation and wipes vault + cache on 401", async () => {
  const vault = createMemorySecureVault();
  await vault.setToken("revoked_token_12345678901234567890");
  let cacheWiped = false;

  const fakeFaceId = {
    async hasHardwareAsync() {
      return true;
    },
    async isEnrolledAsync() {
      return true;
    },
    async supportedAuthenticationTypesAsync() {
      return [2]; // FACIAL_RECOGNITION
    },
    async authenticateAsync() {
      return { success: true }; // Local device Face ID succeeds!
    },
  };

  const caps = await probeBiometricCapabilities(fakeFaceId);
  assert.equal(caps.biometricType, "FACE_ID");

  // Server rejects token with 401 because admin revoked session/device
  const outcome = await unlockWithBiometricsAndVerifyServerSession({
    vault,
    biometrics: fakeFaceId,
    verifyWithServer: async () => {
      const err = new Error("Session revoked");
      err.status = 401;
      throw err;
    },
    onWipeSensitiveState: () => {
      cacheWiped = true;
    },
  });

  assert.equal(outcome.status, "REVOKED_ON_SERVER");
  assert.equal(cacheWiped, true);
  assert.equal(await vault.getToken(), null);
});

test("biometric unlock requires live network verification and never grants access offline", async () => {
  const vault = createMemorySecureVault();
  await vault.setToken("valid_token_12345678901234567890123");
  const fakeTouchId = {
    async hasHardwareAsync() {
      return true;
    },
    async isEnrolledAsync() {
      return true;
    },
    async supportedAuthenticationTypesAsync() {
      return [1];
    },
    async authenticateAsync() {
      return { success: true };
    },
  };

  const outcome = await unlockWithBiometricsAndVerifyServerSession({
    vault,
    biometrics: fakeTouchId,
    verifyWithServer: async () => {
      const err = new Error("Network down");
      err.status = 0;
      throw err;
    },
    onWipeSensitiveState: () => {},
  });
  assert.equal(outcome.status, "NETWORK_ERROR_REQUIRES_ONLINE_VERIFY");
});

test("ReadFirstOfflineCache rejects secrets, tracks staleness, isolates scopes, and blocks offline writes", () => {
  const cache = new ReadFirstOfflineCache(60);
  const sampleBundle = {
    not_modified: false,
    snapshot_token: "snap_token_abcdef123456",
    synced_at: "2026-11-28T02:00:00Z",
    cache_ttl_seconds: 3600,
    read_only_offline_scope: true,
    tenant_context_key: "ten_1:wsp_1",
    source_namespace: "student_retail_v2_1",
    data_mode: "DEMO_SYNTHETIC_DATA",
    metric_registry_version: "1.0.0",
    active_snapshot_id: "snap_01",
    metrics_overview: null,
    analytics_overview: null,
    forecast_highlight: null,
    alerts_summary: null,
    decisions_summary: null,
    available_reports: [],
  };

  const t0 = new Date("2026-11-28T02:00:00Z");
  cache.save(1, "ten_1:wsp_1", sampleBundle, t0);
  assert.equal(cache.read(1, "ten_2:wsp_2"), null);
  assert.equal(cache.getStatus(1, "ten_1:wsp_1", new Date("2026-11-28T02:30:00Z")).isStale, false);
  assert.equal(cache.getStatus(1, "ten_1:wsp_1", new Date("2026-11-28T03:30:00Z")).isStale, true);

  // Rejects storing any secret key inside offline cache
  assert.throws(
    () => cache.save(1, "ten_1:wsp_1", { ...sampleBundle, access_token: "leak" }),
    /nhạy cảm/i,
  );

  // Offline writes blocked
  assert.throws(
    () => assertOnlineForWriteAction(true, "phê duyệt đề xuất"),
    /ngoại tuyến/i,
  );
  assert.doesNotThrow(() => assertOnlineForWriteAction(false, "phê duyệt đề xuất"));

  cache.clearAll();
  assert.equal(cache.size(), 0);
});
