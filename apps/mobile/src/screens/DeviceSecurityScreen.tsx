import React, { useCallback, useEffect, useState } from "react";
import {
  ActivityIndicator,
  ScrollView,
  StyleSheet,
  Text,
  View,
} from "react-native";
import type { SharedMobileApiClient } from "../api/client";
import type {
  AuthUserPublic,
  MobileCompatibilityResponse,
  MobileDevicesWorkspaceResponse,
} from "../api/types";
import type { BiometricCapabilities } from "../auth/biometrics";
import {
  MobileBadge,
  MobileButton,
  MobileCard,
  MobileSectionHeader,
  MobileStateBanner,
} from "../components/UiPrimitives";
import { assertOnlineForWriteAction, type OfflineCacheStatus } from "../offline/cacheStore";
import { COLORS, formatDateTimeVi, SPACING } from "../theme/tokens";
import {
  getRoleLabelVi,
  PLATFORM_LABELS_VI,
  PUSH_DELIVERY_LABELS_VI,
  sanitizeMobileErrorMessage,
} from "../utils/plainLanguage";

interface DeviceSecurityScreenProps {
  client: SharedMobileApiClient;
  user: AuthUserPublic;
  compatibility: MobileCompatibilityResponse | null;
  biometricCaps: BiometricCapabilities;
  biometricEnabled: boolean;
  onToggleBiometric: (nextEnabled: boolean) => Promise<void>;
  vaultBackendName: string;
  isOffline: boolean;
  onToggleSimulatedOffline: () => void;
  cacheStatus: OfflineCacheStatus;
  onClearOfflineCache: () => void;
  onLogout: () => void;
  onNavigateDeepLinkSample: (url: string) => void;
}

export function DeviceSecurityScreen(props: DeviceSecurityScreenProps): React.JSX.Element {
  const [workspace, setWorkspace] = useState<MobileDevicesWorkspaceResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [busyAction, setBusyAction] = useState<string | null>(null);
  const [feedback, setFeedback] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const loadDevices = useCallback(async () => {
    if (props.isOffline) return;
    setLoading(true);
    setError(null);
    try {
      const res = await props.client.getMobileDevices();
      setWorkspace(res);
    } catch (err) {
      setError(sanitizeMobileErrorMessage(err, "Không thể tải danh sách thiết bị."));
    } finally {
      setLoading(false);
    }
  }, [props.client, props.isOffline]);

  useEffect(() => {
    void loadDevices();
  }, [loadDevices]);

  const handleCheckPush = async () => {
    try {
      assertOnlineForWriteAction(props.isOffline, "kiểm tra kênh thông báo đẩy");
      setBusyAction("push");
      setError(null);
      const res = await props.client.testPushDispatch({
        title_vi: "Kiểm tra kết nối thông báo đẩy bán lẻ",
        deep_link_url: "retaildecision://alerts",
      });
      setFeedback(res.reason_vi);
      await loadDevices();
    } catch (err) {
      setError(sanitizeMobileErrorMessage(err, "Không thể kiểm tra kênh thông báo đẩy."));
    } finally {
      setBusyAction(null);
    }
  };

  const handleRevokeDevice = async (deviceId: string) => {
    try {
      assertOnlineForWriteAction(props.isOffline, "thu hồi thiết bị");
      setBusyAction(deviceId);
      setError(null);
      await props.client.revokeMobileDevice(
        deviceId,
        "Người dùng chủ động thu hồi từ màn hình Bảo mật di động.",
      );
      setFeedback("Đã thu hồi thiết bị và hủy phiên đăng nhập gắn liền trên máy chủ.");
      await loadDevices();
    } catch (err) {
      setError(sanitizeMobileErrorMessage(err, "Không thể thu hồi thiết bị."));
    } finally {
      setBusyAction(null);
    }
  };

  return (
    <ScrollView testID="mobile-security-screen" contentContainerStyle={styles.content}>
      {feedback ? (
        <MobileStateBanner
          testID="mobile-security-feedback"
          tone="info"
          title="Kết quả thao tác"
          message={feedback}
        />
      ) : null}
      {error ? (
        <MobileStateBanner tone="danger" title="Không thể thực hiện" message={error} />
      ) : null}

      {/* Account & Vault Card */}
      <MobileCard>
        <MobileSectionHeader
          title={props.user.display_name}
          subtitle={`@${props.user.username} · ${getRoleLabelVi(props.user.role)}`}
          right={
            <MobileBadge
              label={
                props.vaultBackendName === "EXPO_SECURE_STORE"
                  ? "Kho bảo mật thiết bị"
                  : "Bộ nhớ tiến trình an toàn"
              }
              tone="success"
            />
          }
        />
        <Text style={styles.policyText}>
          Phiên đăng nhập tuyệt đối không lưu ở bộ nhớ thường không mã hóa và không ghi vào nhật ký hệ thống.
        </Text>
        <View style={styles.btnRow}>
          <MobileButton
            testID="mobile-btn-logout"
            label="Đăng xuất & xóa bộ nhớ đệm"
            variant="danger"
            onPress={props.onLogout}
          />
        </View>
      </MobileCard>

      {/* Biometric Policy Card */}
      <MobileCard>
        <MobileSectionHeader
          title="Mở khóa sinh trắc học"
          subtitle={props.biometricCaps.labelVi}
          right={
            <MobileBadge
              label={props.biometricEnabled ? "Đang bật" : "Đang tắt"}
              tone={props.biometricEnabled ? "success" : "neutral"}
            />
          }
        />
        <Text style={styles.policyText}>
          {props.compatibility?.biometric_policy.policy_note_vi ??
            "Sinh trắc học chỉ mở khóa cục bộ và bắt buộc xác thực phiên sống với máy chủ; không thể vượt qua lệnh thu hồi phiên."}
        </Text>
        <View style={styles.btnRow}>
          <MobileButton
            testID="mobile-btn-toggle-biometric"
            label={props.biometricEnabled ? "Tắt mở khóa sinh trắc học" : "Bật mở khóa sinh trắc học"}
            variant="outline"
            disabled={props.isOffline || !props.biometricCaps.enrolled}
            onPress={() => void props.onToggleBiometric(!props.biometricEnabled)}
          />
        </View>
      </MobileCard>

      {/* Honest Push Provider & Deep Link Card */}
      <MobileCard testID="mobile-push-card">
        <MobileSectionHeader
          title="Thông báo đẩy & liên kết sâu"
          subtitle="Trạng thái cổng dịch vụ thông báo đẩy thực tế từ máy chủ"
          right={
            <MobileBadge
              label={
                workspace?.push_provider.live_push_delivery_enabled
                  ? "Đã cấu hình"
                  : "Chưa cấu hình cổng gửi"
              }
              tone={workspace?.push_provider.live_push_delivery_enabled ? "success" : "warning"}
            />
          }
        />
        <Text style={styles.policyText}>
          {workspace?.push_provider.honest_note_vi ??
            props.compatibility?.push_provider.honest_note_vi ??
            "Chưa cấu hình cổng thông báo đẩy ngoài; hệ thống tạm chặn gửi trực tuyến."}
        </Text>
        <View style={styles.btnRow}>
          <MobileButton
            testID="mobile-btn-test-push"
            label="Kiểm tra tiền điều kiện thông báo đẩy"
            variant="outline"
            loading={busyAction === "push"}
            disabled={props.isOffline}
            onPress={() => void handleCheckPush()}
          />
          <MobileButton
            testID="mobile-btn-test-deeplink"
            label="Mở liên kết sâu Cảnh báo"
            variant="outline"
            onPress={() => props.onNavigateDeepLinkSample("retaildecision://alerts")}
          />
        </View>

        {(workspace?.recent_dispatch_logs ?? []).slice(0, 3).map((log) => (
          <View key={log.public_id} style={styles.logItem}>
            <Text style={styles.logTitle}>
              {PUSH_DELIVERY_LABELS_VI[log.delivery_status] ?? log.delivery_status}
            </Text>
            <Text style={styles.logSub}>
              {log.reason_vi} · {formatDateTimeVi(log.created_at)}
            </Text>
          </View>
        ))}
      </MobileCard>

      {/* Offline Read-First Cache Card */}
      <MobileCard testID="mobile-offline-cache-card">
        <MobileSectionHeader
          title="Bộ nhớ đệm ngoại tuyến (chỉ đọc)"
          subtitle="Cho phép xem nhanh số liệu Tổng quan đã đồng bộ khi mất mạng; không lưu thông tin mật"
          right={
            <MobileBadge
              label={props.cacheStatus.hasCachedData ? "Đã có bản lưu" : "Đang trống"}
              tone={props.cacheStatus.hasCachedData ? "primary" : "neutral"}
            />
          }
        />
        <Text style={styles.policyText}>
          {props.cacheStatus.savedAtIso
            ? `Đồng bộ gần nhất lúc ${formatDateTimeVi(props.cacheStatus.savedAtIso)} · Mã phiên ${props.cacheStatus.snapshotToken?.slice(0, 12)}`
            : "Chưa có bản đồng bộ nào lưu trong bộ nhớ đệm."}
        </Text>
        <View style={styles.btnRow}>
          <MobileButton
            testID="mobile-btn-toggle-offline"
            label={props.isOffline ? "Chuyển lại chế độ trực tuyến" : "Kiểm thử chế độ ngoại tuyến"}
            variant="outline"
            onPress={props.onToggleSimulatedOffline}
          />
          <MobileButton
            testID="mobile-btn-clear-cache"
            label="Xóa bộ nhớ đệm"
            variant="outline"
            onPress={props.onClearOfflineCache}
          />
        </View>
      </MobileCard>

      {/* Registered Devices List */}
      <MobileCard testID="mobile-devices-list-card">
        <MobileSectionHeader
          title="Thiết bị di động đã đăng ký"
          subtitle="Thu hồi thiết bị sẽ hủy ngay phiên làm việc tương ứng trên máy chủ"
          right={
            <MobileButton
              label="Tải lại"
              variant="outline"
              disabled={loading || props.isOffline}
              onPress={() => void loadDevices()}
            />
          }
        />
        {loading && !workspace ? (
          <ActivityIndicator size="small" color={COLORS.primary} />
        ) : (workspace?.devices ?? []).length === 0 ? (
          <Text style={styles.policyText}>Chưa có thiết bị nào được ghi nhận.</Text>
        ) : (
          (workspace?.devices ?? []).map((dev) => (
            <View key={dev.public_id} style={styles.deviceRow}>
              <View style={styles.deviceInfo}>
                <Text style={styles.deviceName}>
                  {dev.device_name}
                  {dev.is_current_session_device ? " (Thiết bị này)" : ""}
                </Text>
                <Text style={styles.deviceSub}>
                  {PLATFORM_LABELS_VI[dev.platform]} · {dev.os_version} · Phiên bản {dev.app_version}
                </Text>
                <Text style={styles.deviceSub}>
                  Hoạt động gần nhất: {formatDateTimeVi(dev.last_seen_at)}
                </Text>
              </View>
              <View style={styles.deviceRight}>
                <MobileBadge
                  label={dev.status === "ACTIVE" ? "Đang hoạt động" : "Đã thu hồi"}
                  tone={dev.status === "ACTIVE" ? "success" : "danger"}
                />
                {dev.status === "ACTIVE" ? (
                  <MobileButton
                    testID={`mobile-btn-revoke-${dev.public_id}`}
                    label="Thu hồi"
                    variant="outline"
                    disabled={props.isOffline || busyAction === dev.public_id}
                    onPress={() => void handleRevokeDevice(dev.public_id)}
                  />
                ) : null}
              </View>
            </View>
          ))
        )}
      </MobileCard>
    </ScrollView>
  );
}

const styles = StyleSheet.create({
  content: {
    padding: SPACING.lg,
    paddingBottom: 36,
  },
  policyText: {
    fontSize: 12,
    color: COLORS.textSecondary,
    lineHeight: 19,
  },
  btnRow: {
    flexDirection: "row",
    flexWrap: "wrap",
    gap: SPACING.sm,
    marginTop: SPACING.md,
  },
  logItem: {
    marginTop: SPACING.md,
    paddingTop: SPACING.sm,
    borderTopWidth: 1,
    borderTopColor: COLORS.border,
  },
  logTitle: {
    fontSize: 12,
    fontWeight: "700",
    color: COLORS.onSurface,
  },
  logSub: {
    fontSize: 11,
    color: COLORS.textMuted,
    marginTop: 2,
    lineHeight: 16,
  },
  deviceRow: {
    flexDirection: "row",
    justifyContent: "space-between",
    alignItems: "flex-start",
    gap: SPACING.sm,
    paddingVertical: SPACING.md,
    borderTopWidth: 1,
    borderTopColor: COLORS.border,
  },
  deviceInfo: {
    flex: 1,
  },
  deviceName: {
    fontSize: 13,
    fontWeight: "700",
    color: COLORS.onSurface,
  },
  deviceSub: {
    fontSize: 11,
    color: COLORS.textMuted,
    marginTop: 2,
  },
  deviceRight: {
    alignItems: "flex-end",
    gap: SPACING.sm,
  },
});
