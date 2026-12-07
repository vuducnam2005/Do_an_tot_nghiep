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
import type { MobileReportCatalogItem, ReportPreviewResponse } from "../api/types";
import {
  MobileBadge,
  MobileButton,
  MobileCard,
  MobileEmptyState,
  MobileSectionHeader,
  MobileStateBanner,
} from "../components/UiPrimitives";
import { COLORS, formatNumberVi, RADIUS, SPACING } from "../theme/tokens";
import { sanitizeMobileErrorMessage } from "../utils/plainLanguage";

interface ReportsScreenProps {
  client: SharedMobileApiClient;
  catalog: MobileReportCatalogItem[];
  isOffline: boolean;
}

export function ReportsScreen({
  client,
  catalog,
  isOffline,
}: ReportsScreenProps): React.JSX.Element {
  const [selectedType, setSelectedType] = useState<string>(
    catalog[0]?.report_type ?? "daily_revenue",
  );
  const [preview, setPreview] = useState<ReportPreviewResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const loadPreview = useCallback(
    async (reportType: string) => {
      if (isOffline) {
        setError("Xem chi tiết từng bảng báo cáo cần kết nối trực tuyến tới máy chủ.");
        return;
      }
      setLoading(true);
      setError(null);
      try {
        const res = await client.getReportPreview(reportType, 1, 12);
        setPreview(res);
      } catch (err) {
        setError(sanitizeMobileErrorMessage(err, "Không thể tải bản xem trước báo cáo."));
      } finally {
        setLoading(false);
      }
    },
    [client, isOffline],
  );

  useEffect(() => {
    void loadPreview(selectedType);
  }, [loadPreview, selectedType]);

  return (
    <ScrollView testID="mobile-reports-screen" contentContainerStyle={styles.content}>
      <MobileCard>
        <MobileSectionHeader
          title="Báo cáo kinh doanh"
          subtitle="Số liệu đồng bộ cùng phiên dữ liệu Tổng quan trên hệ thống trung tâm"
          right={
            <MobileButton
              label="Tải lại"
              variant="outline"
              disabled={loading || isOffline}
              onPress={() => void loadPreview(selectedType)}
            />
          }
        />

        <View style={styles.chipRow}>
          {catalog.map((item) => {
            const active = item.report_type === selectedType;
            return (
              <Pressable
                key={item.report_type}
                testID={`mobile-report-tab-${item.report_type}`}
                onPress={() => setSelectedType(item.report_type)}
                style={[styles.chip, active ? styles.chipActive : undefined]}
              >
                <Text style={[styles.chipText, active ? styles.chipTextActive : undefined]}>
                  {item.title_vi}
                </Text>
              </Pressable>
            );
          })}
        </View>
      </MobileCard>

      {error ? (
        <MobileStateBanner
          tone={isOffline ? "warning" : "danger"}
          title={isOffline ? "Chế độ ngoại tuyến" : "Lỗi tải báo cáo"}
          message={error}
          actionLabel={isOffline ? undefined : "Thử lại"}
          onAction={isOffline ? undefined : () => void loadPreview(selectedType)}
        />
      ) : null}

      {loading ? (
        <View style={styles.loadingWrap}>
          <ActivityIndicator size="large" color={COLORS.primary} />
          <Text style={styles.loadingText}>Đang tải bảng số liệu báo cáo...</Text>
        </View>
      ) : !preview || preview.rows.length === 0 ? (
        <MobileEmptyState
          title="Chưa có dòng số liệu báo cáo"
          description="Thử chọn loại báo cáo khác hoặc kiểm tra kết nối máy chủ."
        />
      ) : (
        <MobileCard testID="mobile-report-preview-card">
          <MobileSectionHeader
            title={preview.report_title}
            subtitle={`Hiển thị ${preview.rows.length} / ${formatNumberVi(preview.pagination?.total ?? preview.pagination?.total_rows ?? preview.summary?.total_rows ?? preview.rows.length)} dòng`}
            right={
              <MobileBadge
                label={`Mã phiên ${preview.snapshot_token.slice(0, 10)}`}
                tone="secondary"
              />
            }
          />
          {preview.rows.map((row, idx) => (
            <View key={idx} style={styles.rowCard}>
              {preview.columns.slice(0, 4).map((col) => {
                const rawVal = row[col.key];
                const display =
                  rawVal === null || rawVal === undefined
                    ? "—"
                    : typeof rawVal === "number"
                      ? formatNumberVi(rawVal)
                      : String(rawVal);
                return (
                  <View key={col.key} style={styles.kvLine}>
                    <Text style={styles.kvKey}>{col.label}</Text>
                    <Text style={styles.kvVal} numberOfLines={1}>
                      {display}
                    </Text>
                  </View>
                );
              })}
            </View>
          ))}
          <Text style={styles.exportNote}>
            Để xuất tệp bảng tính đầy đủ hoặc in bản có thương hiệu tổ chức, vui lòng mở mục Báo cáo trên trình duyệt máy tính.
          </Text>
        </MobileCard>
      )}
    </ScrollView>
  );
}

const styles = StyleSheet.create({
  content: {
    padding: SPACING.lg,
    paddingBottom: 32,
  },
  chipRow: {
    flexDirection: "row",
    flexWrap: "wrap",
    gap: SPACING.sm,
  },
  chip: {
    paddingHorizontal: 12,
    paddingVertical: 8,
    borderRadius: RADIUS.md,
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
    paddingVertical: 48,
    alignItems: "center",
    gap: SPACING.sm,
  },
  loadingText: {
    fontSize: 13,
    color: COLORS.textSecondary,
  },
  rowCard: {
    paddingVertical: SPACING.sm,
    borderTopWidth: 1,
    borderTopColor: COLORS.border,
    gap: 4,
  },
  kvLine: {
    flexDirection: "row",
    justifyContent: "space-between",
    gap: SPACING.sm,
  },
  kvKey: {
    fontSize: 12,
    color: COLORS.textMuted,
    flex: 1,
  },
  kvVal: {
    fontSize: 12,
    fontWeight: "600",
    color: COLORS.onSurface,
    fontVariant: ["tabular-nums"],
  },
  exportNote: {
    marginTop: SPACING.md,
    fontSize: 11,
    color: COLORS.textMuted,
    lineHeight: 17,
  },
});
