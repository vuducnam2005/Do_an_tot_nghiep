import React, { useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
  Platform,
  Pressable,
  ScrollView,
  StyleSheet,
  Text,
  View,
} from "react-native";
import { SafeAreaProvider, SafeAreaView } from "react-native-safe-area-context";
import { StatusBar } from "expo-status-bar";
import Constants from "expo-constants";
import * as Linking from "expo-linking";
import * as LocalAuthentication from "expo-local-authentication";
import * as SecureStore from "expo-secure-store";
import { SharedMobileApiClient } from "./src/api/client";
import {
  isMfaChallengeResponse,
  type AuthUserPublic,
  type MobileBootstrapResponse,
  type MobileCompatibilityResponse,
  type MobilePlatform,
  type MobileReadSyncBundleResponse,
} from "./src/api/types";
import {
  probeBiometricCapabilities,
  unlockWithBiometricsAndVerifyServerSession,
  type BiometricCapabilities,
} from "./src/auth/biometrics";
import {
  createExpoSecureVault,
  createMemorySecureVault,
  type SecureVaultAdapter,
} from "./src/auth/secureStorage";
import { SignalRLogo } from "./src/components/SignalRLogo";
import { MobileBadge } from "./src/components/UiPrimitives";
import {
  parseMobileDeepLink,
  userCanAccessTab,
  type MobileTabKey,
} from "./src/navigation/deepLinks";
import { ReadFirstOfflineCache } from "./src/offline/cacheStore";
import { AlertsScreen } from "./src/screens/AlertsScreen";
import { AssistantScreen } from "./src/screens/AssistantScreen";
import { DashboardScreen } from "./src/screens/DashboardScreen";
import { DecisionsScreen } from "./src/screens/DecisionsScreen";
import { DeviceSecurityScreen } from "./src/screens/DeviceSecurityScreen";
import { ForecastScreen } from "./src/screens/ForecastScreen";
import { LoginScreen } from "./src/screens/LoginScreen";
import { OrdersFulfillmentScreen } from "./src/screens/OrdersFulfillmentScreen";
import { ReportsScreen } from "./src/screens/ReportsScreen";
import { SupportInboxScreen } from "./src/screens/SupportInboxScreen";
import { COLORS, RADIUS, SPACING } from "./src/theme/tokens";
import { getRoleLabelVi, sanitizeMobileErrorMessage } from "./src/utils/plainLanguage";

function resolveDefaultServerUrl(): string {
  if (Platform.OS === "web" && typeof window !== "undefined") {
    const params = new URLSearchParams(window.location.search);
    const override = params.get("api");
    if (override && /^https?:\/\/(127\.0\.0\.1|localhost)(:\d+)?$/.test(override.trim())) {
      return override.trim();
    }
  }
  const extraUrl = (Constants.expoConfig?.extra as { defaultApiBaseUrl?: string } | undefined)
    ?.defaultApiBaseUrl;
  return extraUrl ?? "http://127.0.0.1:8000";
}

function detectPlatformEnum(): MobilePlatform {
  if (Platform.OS === "ios") return "IOS";
  if (Platform.OS === "android") return "ANDROID";
  return "EXPO_WEB_PREVIEW";
}

const TAB_ITEMS: Array<{ key: MobileTabKey; label: string }> = [
  { key: "dashboard", label: "Tổng quan" },
  { key: "reports", label: "Báo cáo" },
  { key: "forecast", label: "Dự báo" },
  { key: "alerts", label: "Cảnh báo" },
  { key: "decisions", label: "Quyết định" },
  { key: "orders", label: "Đơn online" },
  { key: "support", label: "CSKH" },
  { key: "assistant", label: "Trợ lý" },
  { key: "security", label: "Thiết bị" },
];

export default function App(): React.JSX.Element {
  const vaultRef = useRef<SecureVaultAdapter>(
    Platform.OS === "web" ? createMemorySecureVault() : createExpoSecureVault(SecureStore),
  );
  const cacheRef = useRef<ReadFirstOfflineCache>(new ReadFirstOfflineCache(60));
  const tokenMemRef = useRef<string | null>(null);
  const deviceInstallIdRef = useRef<string>("mdev_inst_pending01");

  const [serverUrl, setServerUrl] = useState<string>(resolveDefaultServerUrl);
  const [compatibility, setCompatibility] = useState<MobileCompatibilityResponse | null>(null);
  const [biometricCaps, setBiometricCaps] = useState<BiometricCapabilities>({
    available: false,
    enrolled: false,
    biometricType: "NONE",
    labelVi: "Đang kiểm tra sinh trắc học thiết bị...",
  });
  const [biometricEnabled, setBiometricEnabled] = useState(false);
  const [hasStoredSession, setHasStoredSession] = useState(false);

  const [user, setUser] = useState<AuthUserPublic | null>(null);
  const [bootstrap, setBootstrap] = useState<MobileBootstrapResponse | null>(null);
  const [syncBundle, setSyncBundle] = useState<MobileReadSyncBundleResponse | null>(null);

  const [mfaChallengeToken, setMfaChallengeToken] = useState<string | null>(null);
  const [mfaChallengeMessage, setMfaChallengeMessage] = useState<string | null>(null);
  const [mustChangePasswordMode, setMustChangePasswordMode] = useState(false);

  const [activeTab, setActiveTab] = useState<MobileTabKey>("dashboard");
  const [highlightedId, setHighlightedId] = useState<string | null>(null);
  const [isOffline, setIsOffline] = useState(false);
  const [authBusy, setAuthBusy] = useState(false);
  const [syncLoading, setSyncLoading] = useState(false);
  const [refreshing, setRefreshing] = useState(false);
  const [authError, setAuthError] = useState<string | null>(null);
  const [authInfo, setAuthInfo] = useState<string | null>(null);
  const [syncError, setSyncError] = useState<string | null>(null);
  const [deepLinkNotice, setDeepLinkNotice] = useState<string | null>(null);

  const wipeSensitiveState = useCallback(async (infoMsg?: string) => {
    tokenMemRef.current = null;
    await vaultRef.current.clearToken();
    cacheRef.current.clearAll();
    setUser(null);
    setBootstrap(null);
    setSyncBundle(null);
    setHasStoredSession(false);
    setMustChangePasswordMode(false);
    setMfaChallengeToken(null);
    setMfaChallengeMessage(null);
    setActiveTab("dashboard");
    setIsOffline(false);
    if (infoMsg) {
      setAuthInfo(infoMsg);
    }
  }, []);

  const client = useMemo(
    () =>
      new SharedMobileApiClient({
        baseUrl: serverUrl,
        getToken: () => tokenMemRef.current,
        getDeviceInstallId: () => deviceInstallIdRef.current,
        onSessionInvalidated: (reason) => {
          void wipeSensitiveState(reason);
        },
      }),
    [serverUrl, wipeSensitiveState],
  );

  const checkCompatibility = useCallback(async () => {
    try {
      const res = await client.getCompatibility();
      setCompatibility(res);
    } catch {
      setCompatibility(null);
    }
  }, [client]);

  useEffect(() => {
    let active = true;
    const init = async () => {
      deviceInstallIdRef.current = await vaultRef.current.getDeviceInstallId();
      const [storedTok, bioPref, bioCaps] = await Promise.all([
        vaultRef.current.getToken(),
        vaultRef.current.getBiometricPreference(),
        probeBiometricCapabilities(Platform.OS === "web" ? null : LocalAuthentication),
      ]);
      if (!active) return;
      setBiometricCaps(bioCaps);
      setBiometricEnabled(bioPref);
      setHasStoredSession(Boolean(storedTok));
      await checkCompatibility();
    };
    void init();
    return () => {
      active = false;
    };
  }, [checkCompatibility]);

  const tenantScopeKey = bootstrap?.tenant?.cache_scope_key ?? "ten_default_retail:wsp_default_main";

  const syncReadBundle = useCallback(
    async (targetUser: AuthUserPublic, scopeKey: string, isPullRefresh = false) => {
      if (isOffline) {
        const cached = cacheRef.current.read(targetUser.id, scopeKey);
        if (cached) {
          setSyncBundle(cached.bundle);
        }
        return;
      }
      if (isPullRefresh) {
        setRefreshing(true);
      } else {
        setSyncLoading(true);
      }
      setSyncError(null);
      try {
        const prevSnap = cacheRef.current.read(targetUser.id, scopeKey)?.bundle.snapshot_token;
        const res = await client.getReadSyncBundle({ clientSnapshotToken: prevSnap });
        if (res.not_modified) {
          const existing = cacheRef.current.read(targetUser.id, scopeKey);
          if (existing) {
            setSyncBundle(existing.bundle);
          }
        } else {
          cacheRef.current.save(targetUser.id, scopeKey, res);
          setSyncBundle(res);
        }
      } catch (err) {
        const status =
          typeof err === "object" && err !== null && "status" in err
            ? Number((err as { status: unknown }).status)
            : 0;
        if (status === 0) {
          setIsOffline(true);
          const cached = cacheRef.current.read(targetUser.id, scopeKey);
          if (cached) {
            setSyncBundle(cached.bundle);
          }
        } else {
          setSyncError(sanitizeMobileErrorMessage(err, "Không thể đồng bộ dữ liệu tổng quan."));
        }
      } finally {
        setSyncLoading(false);
        setRefreshing(false);
      }
    },
    [client, isOffline],
  );

  const completeAuthenticatedSession = useCallback(
    async (accessToken: string, authUser: AuthUserPublic) => {
      tokenMemRef.current = accessToken;
      await vaultRef.current.setToken(accessToken);
      setHasStoredSession(true);
      setAuthError(null);
      setAuthInfo(null);

      if (authUser.must_change_password) {
        setUser(authUser);
        setMustChangePasswordMode(true);
        return;
      }

      setMustChangePasswordMode(false);
      setUser(authUser);

      try {
        await client.registerMobileDevice({
          device_install_id: deviceInstallIdRef.current,
          platform: detectPlatformEnum(),
          device_name:
            Platform.OS === "ios"
              ? "Thiết bị iOS Retail Decision"
              : Platform.OS === "android"
                ? "Thiết bị Android Retail Decision"
                : "Trình xem di động Retail Decision",
          os_version: String(Platform.Version ?? "web"),
          app_version: "1.0.0",
          biometric_unlock_enabled: biometricEnabled && biometricCaps.enrolled,
          biometric_type: biometricCaps.biometricType,
        });
      } catch {
        // Non-blocking device registration warning; session bootstrap still verifies strictly.
      }

      const boot = await client.getBootstrap();
      setBootstrap(boot);
      setCompatibility(boot.compatibility);
      const scopeKey = boot.tenant?.cache_scope_key ?? "ten_default_retail:wsp_default_main";
      await syncReadBundle(boot.user, scopeKey, false);
    },
    [biometricCaps.biometricType, biometricCaps.enrolled, biometricEnabled, client, syncReadBundle],
  );

  const handleLoginSubmit = async (username: string, password: string) => {
    setAuthBusy(true);
    setAuthError(null);
    setAuthInfo(null);
    try {
      const res = await client.login(username, password);
      if (isMfaChallengeResponse(res)) {
        setMfaChallengeToken(res.challenge_token);
        setMfaChallengeMessage(
          res.message?.trim() ||
            "Tài khoản yêu cầu xác thực hai bước. Vui lòng nhập mã 6 chữ số hoặc mã dự phòng để tiếp tục.",
        );
      } else {
        await completeAuthenticatedSession(res.access_token, res.user);
      }
    } catch (err) {
      setAuthError(sanitizeMobileErrorMessage(err, "Tên đăng nhập hoặc mật khẩu chưa chính xác."));
    } finally {
      setAuthBusy(false);
    }
  };

  const handleMfaSubmit = async (code: string) => {
    if (!mfaChallengeToken) return;
    setAuthBusy(true);
    setAuthError(null);
    try {
      const res = await client.verifyMfaLogin(mfaChallengeToken, code);
      setMfaChallengeToken(null);
      setMfaChallengeMessage(null);
      await completeAuthenticatedSession(res.access_token, res.user);
    } catch (err) {
      setAuthError(sanitizeMobileErrorMessage(err, "Mã xác thực hai bước không hợp lệ."));
    } finally {
      setAuthBusy(false);
    }
  };

  const handleChangePassword = async (currentPw: string, newPw: string) => {
    setAuthBusy(true);
    setAuthError(null);
    try {
      const rotated = await client.changePassword(currentPw, newPw);
      await completeAuthenticatedSession(rotated.access_token, rotated.user);
    } catch (err) {
      setAuthError(sanitizeMobileErrorMessage(err, "Không thể đổi mật khẩu."));
    } finally {
      setAuthBusy(false);
    }
  };

  const handleBiometricUnlock = async () => {
    setAuthBusy(true);
    setAuthError(null);
    setAuthInfo(null);
    try {
      const outcome = await unlockWithBiometricsAndVerifyServerSession({
        vault: vaultRef.current,
        biometrics: Platform.OS === "web" ? null : LocalAuthentication,
        verifyWithServer: async (storedToken) => {
          tokenMemRef.current = storedToken;
          return client.getBootstrap();
        },
        onWipeSensitiveState: () => wipeSensitiveState(),
      });
      if (outcome.status === "UNLOCKED_AND_SERVER_VERIFIED") {
        setUser(outcome.bootstrap.user);
        setBootstrap(outcome.bootstrap);
        const scopeKey =
          outcome.bootstrap.tenant?.cache_scope_key ?? "ten_default_retail:wsp_default_main";
        await syncReadBundle(outcome.bootstrap.user, scopeKey, false);
      } else {
        setAuthError(outcome.messageVi);
      }
    } finally {
      setAuthBusy(false);
    }
  };

  const handleDeepLinkUrl = useCallback(
    (url: string) => {
      if (!user) return;
      const parsed = parseMobileDeepLink(url, user.permissions);
      if (!parsed.valid) {
        setDeepLinkNotice(parsed.reasonVi ?? "Liên kết không hợp lệ.");
        return;
      }
      setDeepLinkNotice(null);
      setActiveTab(parsed.tab);
      setHighlightedId(parsed.targetId);
    },
    [user],
  );

  useEffect(() => {
    if (user) {
      void Linking.getInitialURL().then((initialUrl) => {
        if (initialUrl) handleDeepLinkUrl(initialUrl);
      });
    }
    const sub = Linking.addEventListener("url", (event) => {
      handleDeepLinkUrl(event.url);
    });
    return () => sub.remove();
  }, [user, handleDeepLinkUrl]);

  const handleLogout = async () => {
    try {
      if (tokenMemRef.current && !isOffline) {
        await client.logout();
      }
    } catch {
      // Always wipe local secure vault and cache even if offline.
    } finally {
      await wipeSensitiveState("Đã đăng xuất an toàn và xóa toàn bộ bộ nhớ đệm thiết bị.");
    }
  };

  const handleToggleBiometric = async (nextEnabled: boolean) => {
    await vaultRef.current.setBiometricPreference(nextEnabled);
    setBiometricEnabled(nextEnabled);
    if (user && !isOffline) {
      await client.registerMobileDevice({
        device_install_id: deviceInstallIdRef.current,
        platform: detectPlatformEnum(),
        device_name:
          Platform.OS === "ios"
            ? "Thiết bị iOS Retail Decision"
            : Platform.OS === "android"
              ? "Thiết bị Android Retail Decision"
              : "Trình xem di động Retail Decision",
        os_version: String(Platform.Version ?? "web"),
        app_version: "1.0.0",
        biometric_unlock_enabled: nextEnabled,
        biometric_type: biometricCaps.biometricType,
      });
    }
  };

  const permittedTabs = useMemo(() => {
    if (!user) return [];
    return TAB_ITEMS.filter((item) => userCanAccessTab(user.permissions, item.key));
  }, [user]);

  const cacheStatus = user
    ? cacheRef.current.getStatus(user.id, tenantScopeKey)
    : {
        hasCachedData: false,
        savedAtIso: null,
        snapshotToken: null,
        isStale: false,
        ageMinutes: null,
      };

  return (
    <SafeAreaProvider>
      <SafeAreaView style={styles.safeRoot}>
        <StatusBar style="light" />
        {!user || mustChangePasswordMode ? (
          <LoginScreen
            serverUrl={serverUrl}
            onServerUrlChange={setServerUrl}
            compatibility={compatibility}
            onCheckCompatibility={() => void checkCompatibility()}
            mfaChallengeActive={Boolean(mfaChallengeToken)}
            mfaChallengeMessage={mfaChallengeMessage}
            mustChangePasswordMode={mustChangePasswordMode}
            biometricCaps={biometricCaps}
            hasStoredSessionForBiometric={hasStoredSession && biometricEnabled && biometricCaps.enrolled}
            busy={authBusy}
            errorMessage={authError}
            infoMessage={authInfo}
            onSubmitCredentials={(u, p) => void handleLoginSubmit(u, p)}
            onSubmitMfaCode={(c) => void handleMfaSubmit(c)}
            onCancelMfa={() => {
              setMfaChallengeToken(null);
              setMfaChallengeMessage(null);
            }}
            onSubmitPasswordChange={(cur, next) => void handleChangePassword(cur, next)}
            onBiometricUnlock={() => void handleBiometricUnlock()}
          />
        ) : (
          <View style={styles.shell}>
            {/* Top Enterprise Header */}
            <View style={styles.topHeader}>
              <View style={styles.headerBrand}>
                <SignalRLogo size={26} variant="dark" />
                <View style={styles.headerTitleWrap}>
                  <Text style={styles.headerTitle} numberOfLines={1}>
                    Retail Decision AI
                  </Text>
                  <Text style={styles.headerSub} numberOfLines={1}>
                    {bootstrap?.tenant?.tenant_name ?? "Hệ thống Bán lẻ"} · {getRoleLabelVi(user.role)}
                  </Text>
                </View>
              </View>
              <MobileBadge
                label={isOffline ? "Ngoại tuyến" : "Trực tuyến"}
                tone={isOffline ? "warning" : "success"}
              />
            </View>

            {deepLinkNotice ? (
              <View style={styles.deepLinkNotice}>
                <Text style={styles.deepLinkNoticeText}>{deepLinkNotice}</Text>
              </View>
            ) : null}

            {/* Active Screen Content */}
            <View style={styles.body}>
              {activeTab === "dashboard" ? (
                <DashboardScreen
                  bundle={syncBundle}
                  loading={syncLoading}
                  refreshing={refreshing}
                  isOffline={isOffline}
                  cacheStatus={cacheStatus}
                  errorMessage={syncError}
                  onRefresh={() => {
                    if (isOffline) setIsOffline(false);
                    void syncReadBundle(user, tenantScopeKey, true);
                  }}
                  onNavigateTab={(tab) => {
                    if (userCanAccessTab(user.permissions, tab)) {
                      setActiveTab(tab);
                    }
                  }}
                />
              ) : activeTab === "reports" ? (
                <ReportsScreen
                  client={client}
                  catalog={syncBundle?.available_reports ?? []}
                  isOffline={isOffline}
                />
              ) : activeTab === "forecast" ? (
                <ForecastScreen forecast={syncBundle?.forecast_highlight ?? null} />
              ) : activeTab === "alerts" ? (
                <AlertsScreen
                  client={client}
                  permissions={user.permissions}
                  fallbackItems={syncBundle?.alerts_summary?.items ?? []}
                  highlightedAlertId={highlightedId}
                  isOffline={isOffline}
                  onMutated={() => void syncReadBundle(user, tenantScopeKey, false)}
                />
              ) : activeTab === "decisions" ? (
                <DecisionsScreen
                  client={client}
                  permissions={user.permissions}
                  fallbackProposals={syncBundle?.decisions_summary?.top_proposals ?? []}
                  highlightedProposalId={highlightedId}
                  isOffline={isOffline}
                  onMutated={() => void syncReadBundle(user, tenantScopeKey, false)}
                />
              ) : activeTab === "orders" ? (
                <OrdersFulfillmentScreen
                  client={client}
                  permissions={user.permissions}
                  isOffline={isOffline}
                  onMutated={() => void syncReadBundle(user, tenantScopeKey, false)}
                />
              ) : activeTab === "support" ? (
                <SupportInboxScreen
                  client={client}
                  isOffline={isOffline}
                  onMutated={() => void syncReadBundle(user, tenantScopeKey, false)}
                />
              ) : activeTab === "assistant" ? (
                <AssistantScreen
                  client={client}
                  permissions={user.permissions}
                  isOffline={isOffline}
                />
              ) : (
                <DeviceSecurityScreen
                  client={client}
                  user={user}
                  compatibility={compatibility}
                  biometricCaps={biometricCaps}
                  biometricEnabled={biometricEnabled}
                  onToggleBiometric={handleToggleBiometric}
                  vaultBackendName={vaultRef.current.backendName}
                  isOffline={isOffline}
                  onToggleSimulatedOffline={() => {
                    setIsOffline((prev) => !prev);
                  }}
                  cacheStatus={cacheStatus}
                  onClearOfflineCache={() => {
                    cacheRef.current.clearScope(user.id, tenantScopeKey);
                    setSyncBundle(null);
                  }}
                  onLogout={() => void handleLogout()}
                  onNavigateDeepLinkSample={handleDeepLinkUrl}
                />
              )}
            </View>

            {/* Bottom Scrollable Native Tab Bar */}
            <View style={styles.tabBarWrap}>
              <ScrollView
                horizontal
                showsHorizontalScrollIndicator={false}
                contentContainerStyle={styles.tabBarContent}
              >
                {permittedTabs.map((item) => {
                  const active = activeTab === item.key;
                  return (
                    <Pressable
                      key={item.key}
                      testID={`mobile-tab-${item.key}`}
                      accessibilityRole="tab"
                      accessibilityState={{ selected: active }}
                      onPress={() => {
                        setHighlightedId(null);
                        setActiveTab(item.key);
                      }}
                      style={[styles.tabBtn, active ? styles.tabBtnActive : undefined]}
                    >
                      <Text style={[styles.tabLabel, active ? styles.tabLabelActive : undefined]}>
                        {item.label}
                      </Text>
                    </Pressable>
                  );
                })}
              </ScrollView>
            </View>
          </View>
        )}
      </SafeAreaView>
    </SafeAreaProvider>
  );
}

const styles = StyleSheet.create({
  safeRoot: {
    flex: 1,
    backgroundColor: COLORS.navy900,
  },
  shell: {
    flex: 1,
    backgroundColor: COLORS.neutral,
  },
  topHeader: {
    backgroundColor: COLORS.navy900,
    paddingHorizontal: SPACING.lg,
    paddingVertical: SPACING.md,
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "space-between",
    gap: SPACING.sm,
  },
  headerBrand: {
    flexDirection: "row",
    alignItems: "center",
    gap: SPACING.sm,
    flex: 1,
  },
  headerTitleWrap: {
    flex: 1,
  },
  headerTitle: {
    fontSize: 15,
    fontWeight: "700",
    color: COLORS.onNavy,
  },
  headerSub: {
    fontSize: 11,
    color: COLORS.onNavyMuted,
    marginTop: 1,
  },
  deepLinkNotice: {
    backgroundColor: COLORS.warningBg,
    borderBottomWidth: 1,
    borderBottomColor: COLORS.warningBorder,
    paddingHorizontal: SPACING.lg,
    paddingVertical: SPACING.sm,
  },
  deepLinkNoticeText: {
    fontSize: 12,
    color: COLORS.warningText,
    fontWeight: "600",
  },
  body: {
    flex: 1,
  },
  tabBarWrap: {
    backgroundColor: COLORS.surface,
    borderTopWidth: 1,
    borderTopColor: COLORS.border,
  },
  tabBarContent: {
    paddingHorizontal: SPACING.sm,
    paddingVertical: SPACING.sm,
    gap: 6,
  },
  tabBtn: {
    paddingHorizontal: 13,
    paddingVertical: 8,
    borderRadius: RADIUS.md,
    backgroundColor: COLORS.surfaceSubtle,
  },
  tabBtnActive: {
    backgroundColor: COLORS.navy900,
  },
  tabLabel: {
    fontSize: 12,
    fontWeight: "600",
    color: COLORS.textSecondary,
  },
  tabLabelActive: {
    color: COLORS.onNavy,
  },
});
