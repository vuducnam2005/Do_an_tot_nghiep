import React from "react";
import {
  ActivityIndicator,
  Pressable,
  RefreshControl,
  ScrollView,
  StyleSheet,
  Text,
  View,
} from "react-native";
import type { MobileReadSyncBundleResponse } from "../api/types";
import {
  ResponsiveHorizontalBars,
  ResponsiveRevenueLineChart,
} from "../components/charts/NativeCharts";
import {
  MobileBadge,
  MobileCard,
  MobileEmptyState,
  MobileSectionHeader,
  MobileStateBanner,
} from "../components/UiPrimitives";
import type { MobileTabKey } from "../navigation/deepLinks";
import type { OfflineCacheStatus } from "../offline/cacheStore";
import {
  COLORS,
  formatCompactVnd,
  formatDateTimeVi,
  formatDateVi,
  formatNumberVi,
  formatPercentVi,
  formatVnd,
  RADIUS,
  SPACING,
} from "../theme/tokens";

interface DashboardScreenProps {
  bundle: MobileReadSyncBundleResponse | null;
  loading: boolean;
  refreshing: boolean;
  isOffline: boolean;
  cacheStatus: OfflineCacheStatus;
  errorMessage: string | null;
  onRefresh: () => void;
  onNavigateTab: (tab: MobileTabKey) => void;
}

export function DashboardScreen({
  bundle,
  loading,
  refreshing,
  isOffline,
  cacheStatus,
  errorMessage,
  onRefresh,
  onNavigateTab,
}: DashboardScreenProps): React.JSX.Element {
  const metricsMap = bundle?.metrics_overview?.metrics ?? {};
  const grossRev = metricsMap.gross_revenue;
  const orders = metricsMap.distinct_orders;
  const units = metricsMap.units_sold;
  const avgOrder = metricsMap.average_order_value;

  const analytics = bundle?.analytics_overview;
  const trendPoints = (analytics?.daily_trend ?? []).map((pt) => ({
    date: pt.date,
    value: pt.revenue,
  }));

  return (
    <ScrollView
      testID="mobile-dashboard-screen"
      contentContainerStyle={styles.content}
      refreshControl={<RefreshControl refreshing={refreshing} onRefresh={onRefresh} />}
    >
      {isOffline ? (
        <MobileStateBanner
          testID="mobile-offline-banner"
          tone="warning"
          title="Đang ở chế độ ngoại tuyến (chỉ đọc)"
          message={
            cacheStatus.savedAtIso
              ? `Hiển thị số liệu đã đồng bộ lúc ${formatDateTimeVi(cacheStatus.savedAtIso)}. Các thao tác phê duyệt hoặc gửi câu hỏi tạm khóa khi mất kết nối.`
              : "Chưa có bản đồng bộ ngoại tuyến trên thiết bị."
          }
          actionLabel="Thử kết nối lại"
          onAction={onRefresh}
        />
      ) : null}

      {errorMessage && !isOffline ? (
        <MobileStateBanner
          tone="danger"
          title="Không tải được dữ liệu tổng quan"
          message={errorMessage}
          actionLabel="Tải lại"
          onAction={onRefresh}
        />
      ) : null}

      {loading && !bundle ? (
        <View style={styles.loadingWrap}>
          <ActivityIndicator size="large" color={COLORS.primary} />
          <Text style={styles.loadingText}>Đang đồng bộ số liệu kinh doanh chuẩn hóa...</Text>
        </View>
      ) : !bundle || !analytics ? (
        <MobileEmptyState
          title="Chưa có dữ liệu doanh số trong phạm vi"
          description="Kéo xuống để đồng bộ lại với máy chủ hoặc kiểm tra phạm vi chi nhánh được cấp quyền."
        />
      ) : (
        <>
          <View style={styles.metaStrip}>
            <MobileBadge
              label={
                analytics.available_date_range
                  ? `Kỳ ${formatDateVi(analytics.available_date_range.start_date)} – ${formatDateVi(analytics.available_date_range.end_date)}`
                  : "Toàn kỳ hiện hành"
              }
              tone="primary"
            />
            <MobileBadge
              label={`Bộ chỉ số ${bundle.metric_registry_version}`}
              tone="secondary"
            />
            {bundle.active_snapshot_id ? (
              <MobileBadge
                label={`Phiên ${bundle.active_snapshot_id.slice(0, 12)}`}
                tone="neutral"
              />
            ) : null}
          </View>

          {/* Navy Hero KPI Card matching DESIGN.md */}
          <View testID="mobile-kpi-hero" style={styles.heroCard}>
            <Text style={styles.heroLabel}>Tổng doanh thu</Text>
            <Text style={styles.heroValue}>
              {formatVnd(grossRev?.value ?? analytics.total_revenue)}
            </Text>
            <View style={styles.heroFooterRow}>
              <Text style={styles.heroSub}>
                Đơn vị tiền tệ: VND · Đồng bộ {formatDateTimeVi(bundle.synced_at)}
              </Text>
              {grossRev?.comparison?.pct_change !== null &&
              grossRev?.comparison?.pct_change !== undefined ? (
                <MobileBadge
                  label={`${grossRev.comparison.pct_change >= 0 ? "+" : ""}${formatPercentVi(grossRev.comparison.pct_change)} so kỳ trước`}
                  tone={grossRev.comparison.pct_change >= 0 ? "success" : "warning"}
                />
              ) : null}
            </View>
          </View>

          {/* 3-card Metric Grid */}
          <View style={styles.kpiGrid}>
            <View style={styles.kpiTile}>
              <Text style={styles.kpiTileLabel}>Số đơn hàng</Text>
              <Text style={styles.kpiTileValue}>
                {formatNumberVi(orders?.value ?? analytics.total_orders)}
              </Text>
              <Text style={styles.kpiTileHint}>Đơn phát sinh hợp lệ</Text>
            </View>
            <View style={styles.kpiTile}>
              <Text style={styles.kpiTileLabel}>Số lượng đã bán</Text>
              <Text style={styles.kpiTileValue}>
                {formatNumberVi(units?.value ?? analytics.total_units_sold)}
              </Text>
              <Text style={styles.kpiTileHint}>Tổng sản phẩm bán ra</Text>
            </View>
            <View style={styles.kpiTile}>
              <Text style={styles.kpiTileLabel}>Giá trị đơn bình quân</Text>
              <Text style={styles.kpiTileValue}>
                {formatCompactVnd(avgOrder?.value ?? analytics.average_order_value)}
              </Text>
              <Text style={styles.kpiTileHint}>Doanh thu chia số đơn</Text>
            </View>
          </View>

          {/* Quick Action Counters linking to native flows */}
          <View style={styles.quickRow}>
            <Pressable
              testID="mobile-quick-alerts"
              style={styles.quickCard}
              onPress={() => onNavigateTab("alerts")}
            >
              <Text style={styles.quickTitle}>Cảnh báo chưa đọc</Text>
              <Text style={styles.quickNum}>
                {formatNumberVi(bundle.alerts_summary?.unread_count ?? 0)}
              </Text>
              <Text style={styles.quickLink}>Mở hộp thư →</Text>
            </Pressable>
            <Pressable
              testID="mobile-quick-decisions"
              style={styles.quickCard}
              onPress={() => onNavigateTab("decisions")}
            >
              <Text style={styles.quickTitle}>Đề xuất chờ duyệt</Text>
              <Text style={styles.quickNum}>
                {formatNumberVi(bundle.decisions_summary?.pending_approval_count ?? 0)}
              </Text>
              <Text style={styles.quickLink}>Xem xét ngay →</Text>
            </Pressable>
          </View>

          {bundle.commerce_ops_summary || bundle.cskh_summary ? (
            <View style={styles.quickRow}>
              {bundle.commerce_ops_summary ? (
                <Pressable
                  testID="mobile-quick-orders"
                  style={styles.quickCard}
                  onPress={() => onNavigateTab("orders")}
                >
                  <Text style={styles.quickTitle}>Đơn online chờ xử lý</Text>
                  <Text style={styles.quickNum}>
                    {formatNumberVi(
                      bundle.commerce_ops_summary.awaiting_prep_count +
                        bundle.commerce_ops_summary.ready_for_pickup_count,
                    )}
                  </Text>
                  <Text style={styles.quickLink}>Mở đơn hàng →</Text>
                </Pressable>
              ) : null}
              {bundle.cskh_summary ? (
                <Pressable
                  testID="mobile-quick-support"
                  style={styles.quickCard}
                  onPress={() => onNavigateTab("support")}
                >
                  <Text style={styles.quickTitle}>Hỗ trợ khách hàng</Text>
                  <Text style={styles.quickNum}>
                    {formatNumberVi(bundle.cskh_summary.open_tickets_count)}
                  </Text>
                  <Text style={styles.quickLink}>Mở hộp thư →</Text>
                </Pressable>
              ) : null}
            </View>
          ) : null}

          {/* Revenue Trend Chart */}
          <MobileCard testID="mobile-revenue-trend-card">
            <MobileSectionHeader
              title="Xu hướng doanh thu theo ngày"
              subtitle="Chuỗi thực tế gần nhất (tối đa 30 ngày) khớp phiên dữ liệu Tổng quan"
            />
            <ResponsiveRevenueLineChart
              testID="mobile-revenue-svg-chart"
              points={trendPoints}
            />
          </MobileCard>

          {/* Forecast Snapshot Banner */}
          {bundle.forecast_highlight ? (
            <MobileCard>
              <MobileSectionHeader
                title={
                  bundle.forecast_highlight.horizon_days
                    ? `Dự báo ${bundle.forecast_highlight.horizon_days} ngày tới`
                    : "Dự báo doanh thu"
                }
                subtitle={
                  bundle.forecast_highlight.status === "READY"
                    ? `Tổng doanh thu ước tính: ${formatVnd(bundle.forecast_highlight.total_forecast_revenue)}`
                    : (bundle.forecast_highlight.note_vi ?? "Chưa có bản dự báo hoạt động.")
                }
                right={
                  <Pressable onPress={() => onNavigateTab("forecast")}>
                    <Text style={styles.linkText}>Chi tiết →</Text>
                  </Pressable>
                }
              />
              {bundle.forecast_highlight.status === "READY" &&
              bundle.forecast_highlight.validation_wape_pct !== null ? (
                <Text style={styles.inlineMeta}>
                  Tỷ lệ sai số kiểm chứng: {formatPercentVi(bundle.forecast_highlight.validation_wape_pct)}
                  {bundle.forecast_highlight.confidence_level !== null
                    ? ` · Dải dự báo ${Math.round(bundle.forecast_highlight.confidence_level * 100)}%`
                    : ""}
                </Text>
              ) : null}
            </MobileCard>
          ) : null}

          {/* Category Breakdown */}
          {(analytics.category_breakdown ?? []).length > 0 ? (
            <MobileCard>
              <MobileSectionHeader
                title="Phân bổ theo danh mục"
                subtitle="Tỷ trọng doanh thu từng ngành hàng"
              />
              <ResponsiveHorizontalBars
                items={(analytics.category_breakdown ?? []).slice(0, 6).map((c) => ({
                  label: c.category,
                  value: c.revenue,
                  sharePct: c.share_percent,
                }))}
              />
            </MobileCard>
          ) : null}

          {/* Top 5 Products */}
          <MobileCard>
            <MobileSectionHeader
              title="Mặt hàng bán chạy"
              subtitle="Top 5 sản phẩm đóng góp doanh thu cao nhất"
              right={
                <Pressable onPress={() => onNavigateTab("reports")}>
                  <Text style={styles.linkText}>Báo cáo →</Text>
                </Pressable>
              }
            />
            {(analytics.product_breakdown ?? []).length === 0 ? (
              <MobileEmptyState
                title="Chưa có dữ liệu sản phẩm"
                description="Không có mặt hàng phát sinh giao dịch trong kỳ lọc hiện tại."
              />
            ) : (
              (analytics.product_breakdown ?? []).slice(0, 5).map((item, idx) => (
                <View key={item.product_id} style={styles.topRow}>
                  <View style={styles.rankBadge}>
                    <Text style={styles.rankText}>{idx + 1}</Text>
                  </View>
                  <View style={styles.topInfo}>
                    <Text style={styles.topName} numberOfLines={1}>
                      {item.product_name}
                    </Text>
                    <Text style={styles.topMeta}>
                      {item.category} · {formatNumberVi(item.units_sold)} sản phẩm
                    </Text>
                  </View>
                  <Text style={styles.topRev}>{formatCompactVnd(item.revenue)}</Text>
                </View>
              ))
            )}
          </MobileCard>
        </>
      )}
    </ScrollView>
  );
}

const styles = StyleSheet.create({
  content: {
    padding: SPACING.lg,
    paddingBottom: 32,
  },
  loadingWrap: {
    paddingVertical: 56,
    alignItems: "center",
    gap: SPACING.md,
  },
  loadingText: {
    fontSize: 13,
    color: COLORS.textSecondary,
  },
  metaStrip: {
    flexDirection: "row",
    flexWrap: "wrap",
    gap: SPACING.sm,
    marginBottom: SPACING.md,
  },
  heroCard: {
    backgroundColor: COLORS.navy900,
    borderRadius: RADIUS.lg,
    padding: SPACING.xl,
    marginBottom: SPACING.md,
  },
  heroLabel: {
    fontSize: 13,
    color: COLORS.onNavyMuted,
    fontWeight: "500",
  },
  heroValue: {
    fontSize: 28,
    fontWeight: "700",
    color: COLORS.onNavy,
    marginTop: 6,
    fontVariant: ["tabular-nums"],
  },
  heroFooterRow: {
    marginTop: SPACING.md,
    gap: SPACING.sm,
  },
  heroSub: {
    fontSize: 11,
    color: COLORS.onNavyMuted,
  },
  kpiGrid: {
    flexDirection: "row",
    flexWrap: "wrap",
    gap: SPACING.sm,
    marginBottom: SPACING.md,
  },
  kpiTile: {
    flexGrow: 1,
    minWidth: 105,
    backgroundColor: COLORS.surface,
    borderRadius: RADIUS.lg,
    borderWidth: 1,
    borderColor: COLORS.border,
    padding: SPACING.md,
  },
  kpiTileLabel: {
    fontSize: 11,
    color: COLORS.textSecondary,
    fontWeight: "600",
  },
  kpiTileValue: {
    fontSize: 18,
    fontWeight: "700",
    color: COLORS.onSurface,
    marginTop: 4,
    fontVariant: ["tabular-nums"],
  },
  kpiTileHint: {
    fontSize: 10,
    color: COLORS.textMuted,
    marginTop: 3,
  },
  quickRow: {
    flexDirection: "row",
    gap: SPACING.sm,
    marginBottom: SPACING.md,
  },
  quickCard: {
    flex: 1,
    backgroundColor: COLORS.surface,
    borderRadius: RADIUS.lg,
    borderWidth: 1,
    borderColor: COLORS.border,
    padding: SPACING.md,
  },
  quickTitle: {
    fontSize: 12,
    color: COLORS.textSecondary,
    fontWeight: "600",
  },
  quickNum: {
    fontSize: 22,
    fontWeight: "700",
    color: COLORS.primary,
    marginVertical: 4,
    fontVariant: ["tabular-nums"],
  },
  quickLink: {
    fontSize: 12,
    color: COLORS.primary,
    fontWeight: "600",
  },
  linkText: {
    fontSize: 12,
    color: COLORS.primary,
    fontWeight: "600",
  },
  inlineMeta: {
    fontSize: 12,
    color: COLORS.textSecondary,
    fontVariant: ["tabular-nums"],
  },
  topRow: {
    flexDirection: "row",
    alignItems: "center",
    gap: SPACING.sm,
    paddingVertical: 9,
    borderTopWidth: 1,
    borderTopColor: COLORS.border,
  },
  rankBadge: {
    width: 24,
    height: 24,
    borderRadius: RADIUS.full,
    backgroundColor: COLORS.primarySoft,
    alignItems: "center",
    justifyContent: "center",
  },
  rankText: {
    fontSize: 12,
    fontWeight: "700",
    color: COLORS.primary,
  },
  topInfo: {
    flex: 1,
  },
  topName: {
    fontSize: 13,
    fontWeight: "600",
    color: COLORS.onSurface,
  },
  topMeta: {
    fontSize: 11,
    color: COLORS.textMuted,
    marginTop: 2,
  },
  topRev: {
    fontSize: 13,
    fontWeight: "700",
    color: COLORS.onSurface,
    fontVariant: ["tabular-nums"],
  },
});
