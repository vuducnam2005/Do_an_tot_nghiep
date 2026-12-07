/**
 * Secure token vault for Retail Decision AI Mobile.
 *
 * Security invariants:
 * - On native iOS/Android: stores Bearer token strictly inside Keychain / Android Keystore via expo-secure-store
 *   with AFTER_FIRST_UNLOCK_THIS_DEVICE_ONLY (never backed up to cloud, never placed in AsyncStorage).
 * - On web preview fallback: strictly volatile in-memory Map ONLY (NEVER localStorage/sessionStorage).
 * - Never prints or includes tokens in errors or telemetry logs.
 */

export interface SecureVaultAdapter {
  readonly backendName: "EXPO_SECURE_STORE" | "VOLATILE_MEMORY_ONLY";
  getToken(): Promise<string | null>;
  setToken(token: string): Promise<void>;
  clearToken(): Promise<void>;
  getDeviceInstallId(): Promise<string>;
  getBiometricPreference(): Promise<boolean>;
  setBiometricPreference(enabled: boolean): Promise<void>;
}

const TOKEN_KEY = "rdai_mobile_session_token_v1";
const DEVICE_ID_KEY = "rdai_mobile_device_install_id_v1";
const BIOMETRIC_PREF_KEY = "rdai_mobile_biometric_pref_v1";

function generateSafeDeviceInstallId(): string {
  const bytes = new Uint8Array(12);
  if (typeof globalThis.crypto?.getRandomValues === "function") {
    globalThis.crypto.getRandomValues(bytes);
  } else {
    for (let i = 0; i < bytes.length; i += 1) {
      bytes[i] = Math.floor(Math.random() * 256);
    }
  }
  const hex = Array.from(bytes, (b) => b.toString(16).padStart(2, "0")).join("");
  return `mdev_inst_${hex}`;
}

export function createMemorySecureVault(): SecureVaultAdapter {
  const store = new Map<string, string>();
  let installId = generateSafeDeviceInstallId();

  return {
    backendName: "VOLATILE_MEMORY_ONLY",
    async getToken(): Promise<string | null> {
      return store.get(TOKEN_KEY) ?? null;
    },
    async setToken(token: string): Promise<void> {
      if (!token || token.length < 16 || /\s/.test(token)) {
        throw new Error("Phiên truy cập không hợp lệ.");
      }
      store.set(TOKEN_KEY, token);
    },
    async clearToken(): Promise<void> {
      store.delete(TOKEN_KEY);
    },
    async getDeviceInstallId(): Promise<string> {
      return installId;
    },
    async getBiometricPreference(): Promise<boolean> {
      return store.get(BIOMETRIC_PREF_KEY) === "1";
    },
    async setBiometricPreference(enabled: boolean): Promise<void> {
      store.set(BIOMETRIC_PREF_KEY, enabled ? "1" : "0");
    },
  };
}

export interface ExpoSecureStoreLike {
  AFTER_FIRST_UNLOCK_THIS_DEVICE_ONLY?: number;
  getItemAsync(key: string): Promise<string | null>;
  setItemAsync(key: string, value: string, options?: { keychainAccessible?: number }): Promise<void>;
  deleteItemAsync(key: string): Promise<void>;
}

export function createExpoSecureVault(secureStore: ExpoSecureStoreLike): SecureVaultAdapter {
  const opts =
    typeof secureStore.AFTER_FIRST_UNLOCK_THIS_DEVICE_ONLY === "number"
      ? { keychainAccessible: secureStore.AFTER_FIRST_UNLOCK_THIS_DEVICE_ONLY }
      : undefined;

  return {
    backendName: "EXPO_SECURE_STORE",
    async getToken(): Promise<string | null> {
      return secureStore.getItemAsync(TOKEN_KEY);
    },
    async setToken(token: string): Promise<void> {
      if (!token || token.length < 16 || /\s/.test(token)) {
        throw new Error("Phiên truy cập không hợp lệ.");
      }
      await secureStore.setItemAsync(TOKEN_KEY, token, opts);
    },
    async clearToken(): Promise<void> {
      await secureStore.deleteItemAsync(TOKEN_KEY);
    },
    async getDeviceInstallId(): Promise<string> {
      const existing = await secureStore.getItemAsync(DEVICE_ID_KEY);
      if (existing && /^[A-Za-z0-9._-]{8,80}$/.test(existing)) {
        return existing;
      }
      const fresh = generateSafeDeviceInstallId();
      await secureStore.setItemAsync(DEVICE_ID_KEY, fresh, opts);
      return fresh;
    },
    async getBiometricPreference(): Promise<boolean> {
      return (await secureStore.getItemAsync(BIOMETRIC_PREF_KEY)) === "1";
    },
    async setBiometricPreference(enabled: boolean): Promise<void> {
      await secureStore.setItemAsync(BIOMETRIC_PREF_KEY, enabled ? "1" : "0", opts);
    },
  };
}
