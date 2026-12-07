import React, { useCallback, useEffect, useState } from "react";
import {
  ActivityIndicator,
  Pressable,
  ScrollView,
  StyleSheet,
  Text,
  View,
} from "react-native";
import type { SharedMobileApiClient } from "../api/client";
import type { AlertInboxItem, AlertsWorkspaceResponse } from "../api/types";
import {
  MobileBadge,
  MobileButton,
  MobileCard,
  MobileEmptyState,
  MobileSectionHeader,
  MobileStateBanner,
} from "../components/UiPrimitives";
import { assertOnlineForWriteAction } from "../offline/cacheStore";
import { COLORS, formatDateTimeVi, RADIUS, SPACING } from "../theme/tokens";
import {
  ALERT_LIFECYCLE_LABELS_VI,
  sanitizeMobileErrorMessage,
  SEVERITY_LABELS_VI,
} from "../utils/plainLanguage";

interface AlertsScreenProps {
  client: SharedMobileApiClient;
  permissions: readonly string[];
  fallbackItems: AlertInboxItem[];
  highlightedAlertId: string | null;
  isOffline: boolean;
  onMutated: () => void;
}

export function AlertsScreen({
  client,
  permissions,
  fallbackItems,
  highlightedAlertId,
  isOffline,
  onMutated,
}: AlertsScreenProps): React.JSX.Element {
  const [workspace, setWorkspace] = useState<AlertsWorkspaceResponse | null>(null);
  const [severityFilter, setSeverityFilter] = useState<"ALL" | "CRITICAL" | "WARNING">("ALL");
  const [loading, setLoading] = useState(false);
  const [busyId, setBusyId] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [feedback, setFeedback] = useState<string | null>(null);

  const canTriage = permissions.includes("alerts:triage");

  const loadWorkspace = useCallback(async () => {
    if (isOffline) return;
    setLoading(true);
    setError(null);
    try {
      const res = await client.getAlertsWorkspace(severityFilter);
      setWorkspace(res);
    } catch (err) {
      setError(sanitizeMobileErrorMessage(err, "Không tải được danh sách cảnh báo."));
    } finally {
      setLoading(false);
    }
  }, [client, isOffline, severityFilter]);

  useEffect(() => {
    void loadWorkspace();
  }, [loadWorkspace]);

  const items = workspace?.alerts ?? fallbackItems;

  const handleMarkRead = async (alertId: string) => {
    try {
      assertOnlineForWriteAction(isOffline, "đánh dấu đã đọc cảnh báo");
      setBusyId(alertId);
      setError(null);
      await client.markAlertRead(alertId, true);
      setFeedback("Đã đánh dấu cảnh báo là đã đọc.");
      await loadWorkspace();
      onMutated();
    } catch (err) {
      setError(sanitizeMobileErrorMessage(err, "Không thể cập nhật trạng thái đọc."));
    } finally {
      setBusyId(null);
    }
  };

  const handleTriage = async (alertId: string, action: "ACKNOWLEDGE" | "RESOLVE") => {
    try {
      assertOnlineForWriteAction(isOffline, "cập nhật xử lý cảnh báo");
      setBusyId(alertId);
      setError(null);
      await client.triageAlert(
        alertId,
        action,
        action === "ACKNOWLEDGE"
          ? "Tiếp nhận kiểm tra trên ứng dụng di động."
          : "Xác nhận hoàn tất xử lý trên ứng dụng di động.",
      );
      setFeedback(
        action === "ACKNOWLEDGE"
          ? "Đã tiếp nhận cảnh báo vào luồng theo dõi."
          : "Đã đánh dấu xử lý xong cảnh báo.",
      );
      await loadWorkspace();
      onMutated();
    } catch (err) {
      setError(sanitizeMobileErrorMessage(err, "Không thể cập nhật trạng thái xử lý cảnh báo."));
    } finally {
      setBusyId(null);
    }
  };

  return (
    <ScrollView testID="mobile-alerts-screen" contentContainerStyle={styles.content}>
      <MobileCard>
        <MobileSectionHeader
          title="Hộp thư cảnh báo vận hành"
          subtitle="Phân biệt rõ trạng thái Đã đọc với trạng thái Tiếp nhận / Xử lý"
          right={
            <MobileButton
              label="Làm mới"
              variant="outline"
              disabled={loading || isOffline}
              onPress={() => void loadWorkspace()}
            />
          }
        />
        <View style={styles.filterRow}>
          {(
            [
              ["ALL", "Tất cả"],
              ["CRITICAL", "Khẩn cấp"],
              ["WARNING", "Cần chú ý"],
            ] as const
          ).map(([val, label]) => (
            <Pressable
              key={val}
              onPress={() => setSeverityFilter(val)}
              style={[styles.chip, severityFilter === val ? styles.chipActive : undefined]}
            >
              <Text
                style={[styles.chipText, severityFilter === val ? styles.chipTextActive : undefined]}
              >
                {label}
              </Text>
            </Pressable>
          ))}
        </View>
      </MobileCard>

      {feedback ? (
        <MobileStateBanner tone="success" title="Cập nhật thành công" message={feedback} />
      ) : null}
      {error ? (
        <MobileStateBanner tone="danger" title="Không thể thực hiện" message={error} />
      ) : null}

      {loading && items.length === 0 ? (
        <View style={styles.loadingWrap}>
          <ActivityIndicator size="large" color={COLORS.primary} />
        </View>
      ) : items.length === 0 ? (
        <MobileEmptyState
          title="Chưa có cảnh báo nào cần xử lý"
          description="Các chỉ số theo dõi trong phạm vi hiện đang ở trạng thái ổn định."
        />
      ) : (
        items.map((alert) => {
          const isHighlighted = highlightedAlertId === alert.alert_id;
          return (
            <MobileCard
              key={alert.alert_id}
              testID={`mobile-alert-card-${alert.alert_id}`}
              style={isHighlighted ? styles.highlightedCard : undefined}
            >
              <View style={styles.badgeRow}>
                <MobileBadge
                  label={SEVERITY_LABELS_VI[alert.severity]}
                  tone={
                    alert.severity === "CRITICAL"
                      ? "danger"
                      : alert.severity === "WARNING"
                        ? "warning"
                        : "primary"
                  }
                />
                <MobileBadge
                  label={ALERT_LIFECYCLE_LABELS_VI[alert.lifecycle_status] ?? alert.lifecycle_status}
                  tone={alert.lifecycle_status === "RESOLVED" ? "success" : "neutral"}
                />
                {!alert.is_read ? <MobileBadge label="Chưa đọc" tone="primary" /> : null}
              </View>
              <Text style={styles.alertHeadline}>{alert.headline_vi}</Text>
              <Text style={styles.alertSummary}>{alert.summary_vi}</Text>
              <Text style={styles.alertMeta}>
                Ghi nhận: {formatDateTimeVi(alert.last_seen_at)}
                {alert.location_name ? ` · ${alert.location_name}` : ""}
              </Text>
              <View style={styles.actionRow}>
                {!alert.is_read ? (
                  <MobileButton
                    label="Đánh dấu đã đọc"
                    variant="outline"
                    disabled={isOffline || busyId === alert.alert_id}
                    onPress={() => void handleMarkRead(alert.alert_id)}
                  />
                ) : null}
                {canTriage && alert.lifecycle_status === "OPEN" ? (
                  <MobileButton
                    label="Tiếp nhận"
                    variant="primary"
                    disabled={isOffline || busyId === alert.alert_id}
                    loading={busyId === alert.alert_id}
                    onPress={() => void handleTriage(alert.alert_id, "ACKNOWLEDGE")}
                  />
                ) : null}
                {canTriage && alert.lifecycle_status !== "RESOLVED" ? (
                  <MobileButton
                    label="Đánh dấu xong"
                    variant="secondary"
                    disabled={isOffline || busyId === alert.alert_id}
                    onPress={() => void handleTriage(alert.alert_id, "RESOLVE")}
                  />
                ) : null}
              </View>
            </MobileCard>
          );
        })
      )}
    </ScrollView>
  );
}

const styles = StyleSheet.create({
  content: {
    padding: SPACING.lg,
    paddingBottom: 32,
  },
  filterRow: {
    flexDirection: "row",
    gap: SPACING.sm,
    flexWrap: "wrap",
  },
  chip: {
    paddingHorizontal: 12,
    paddingVertical: 7,
    borderRadius: RADIUS.full,
    borderWidth: 1,
    borderColor: COLORS.border,
    backgroundColor: COLORS.surfaceSubtle,
  },
  chipActive: {
    backgroundColor: COLORS.primarySoft,
    borderColor: COLORS.primary,
  },
  chipText: {
    fontSize: 12,
    fontWeight: "600",
    color: COLORS.textSecondary,
  },
  chipTextActive: {
    color: COLORS.primary,
  },
  loadingWrap: {
    paddingVertical: 40,
    alignItems: "center",
  },
  highlightedCard: {
    borderColor: COLORS.primary,
    borderWidth: 2,
  },
  badgeRow: {
    flexDirection: "row",
    flexWrap: "wrap",
    gap: 6,
    marginBottom: SPACING.sm,
  },
  alertHeadline: {
    fontSize: 14,
    fontWeight: "700",
    color: COLORS.onSurface,
  },
  alertSummary: {
    fontSize: 13,
    color: COLORS.textSecondary,
    lineHeight: 19,
    marginTop: 4,
  },
  alertMeta: {
    fontSize: 11,
    color: COLORS.textMuted,
    marginTop: SPACING.sm,
  },
  actionRow: {
    flexDirection: "row",
    flexWrap: "wrap",
    gap: SPACING.sm,
    marginTop: SPACING.md,
  },
});
