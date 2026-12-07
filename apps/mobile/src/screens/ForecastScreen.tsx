import React from "react";
import { ScrollView, StyleSheet, Text, View } from "react-native";
import type { MobileForecastHighlight } from "../api/types";
import { ResponsiveForecastBandChart } from "../components/charts/NativeCharts";
import {
  MobileBadge,
  MobileCard,
  MobileEmptyState,
  MobileSectionHeader,
} from "../components/UiPrimitives";
import {
  COLORS,
  formatCompactVnd,
  formatDateVi,
  formatPercentVi,
  formatVnd,
  RADIUS,
  SPACING,
} from "../theme/tokens";

interface ForecastScreenProps {
  forecast: MobileForecastHighlight | null;
}

export function ForecastScreen({ forecast }: ForecastScreenProps): React.JSX.Element {
  return (
    <ScrollView testID="mobile-forecast-screen" contentContainerStyle={styles.content}>
      {!forecast || forecast.status !== "READY" ? (
        <MobileCard>
          <MobileSectionHeader
            title="Dự báo doanh thu"
            subtitle="Đối chiếu cùng phiên dữ liệu và phạm vi phân quyền chi nhánh"
          />
          <MobileEmptyState
            title="Chưa có bản dự báo sẵn sàng cho phạm vi hiện tại"
            description={
              forecast?.note_vi ??
              "Hệ thống cần đủ chuỗi lịch sử bán hàng và quyền xem dự báo để hiển thị chuỗi dự báo."
            }
          />
        </MobileCard>
      ) : (
        <>
          <MobileCard>
            <MobileSectionHeader
              title={
                forecast.horizon_days
                  ? `Dự báo doanh thu ${forecast.horizon_days} ngày tới`
                  : "Dự báo doanh thu ngắn hạn"
              }
              subtitle={
                forecast.forecast_start_date && forecast.forecast_end_date
                  ? `Từ ${formatDateVi(forecast.forecast_start_date)} đến ${formatDateVi(forecast.forecast_end_date)}`
                  : undefined
              }
              right={<MobileBadge label="Sẵn sàng" tone="success" />}
            />

            <View style={styles.summaryRow}>
              <View style={styles.summaryBox}>
                <Text style={styles.summaryLabel}>Tổng doanh thu dự kiến</Text>
                <Text style={styles.summaryValue}>
                  {formatVnd(forecast.total_forecast_revenue)}
                </Text>
              </View>
              <View style={styles.summaryBox}>
                <Text style={styles.summaryLabel}>Tỷ lệ sai số kiểm chứng</Text>
                <Text style={styles.summaryValue}>
                  {forecast.validation_wape_pct !== null
                    ? formatPercentVi(forecast.validation_wape_pct)
                    : "Chưa đủ kỳ đánh giá"}
                </Text>
              </View>
            </View>

            {forecast.confidence_level !== null ? (
              <Text style={styles.intervalNote}>
                Khoảng dự báo phản ánh dải biến động {Math.round(forecast.confidence_level * 100)}% theo dữ liệu kiểm chứng lịch sử; không phải cam kết doanh thu tuyệt đối.
              </Text>
            ) : null}
          </MobileCard>

          <MobileCard testID="mobile-forecast-chart-card">
            <MobileSectionHeader
              title="Biểu đồ dự báo & dải biến động"
              subtitle="Đường xanh ngọc là giá trị dự kiến; vùng tô mờ là biên dưới – biên trên"
            />
            <ResponsiveForecastBandChart
              testID="mobile-forecast-svg-chart"
              points={forecast.points}
            />
          </MobileCard>

          <MobileCard>
            <MobileSectionHeader
              title="Chi tiết từng ngày dự báo"
              subtitle="Đơn vị: VND"
            />
            {forecast.points.map((pt) => (
              <View key={pt.date} style={styles.dayRow}>
                <Text style={styles.dayDate}>{formatDateVi(pt.date)}</Text>
                <View style={styles.dayValues}>
                  <Text style={styles.dayPred}>{formatVnd(pt.predicted_revenue)}</Text>
                  {pt.lower_bound !== null && pt.upper_bound !== null ? (
                    <Text style={styles.dayBand}>
                      Biên: {formatCompactVnd(pt.lower_bound)} – {formatCompactVnd(pt.upper_bound)}
                    </Text>
                  ) : null}
                </View>
              </View>
            ))}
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
  summaryRow: {
    flexDirection: "row",
    flexWrap: "wrap",
    gap: SPACING.sm,
  },
  summaryBox: {
    flex: 1,
    minWidth: 140,
    backgroundColor: COLORS.neutral,
    borderRadius: RADIUS.md,
    borderWidth: 1,
    borderColor: COLORS.border,
    padding: SPACING.md,
  },
  summaryLabel: {
    fontSize: 11,
    color: COLORS.textMuted,
    fontWeight: "600",
  },
  summaryValue: {
    fontSize: 17,
    fontWeight: "700",
    color: COLORS.onSurface,
    marginTop: 4,
    fontVariant: ["tabular-nums"],
  },
  intervalNote: {
    fontSize: 11,
    color: COLORS.textMuted,
    marginTop: SPACING.md,
    lineHeight: 17,
  },
  dayRow: {
    flexDirection: "row",
    justifyContent: "space-between",
    alignItems: "center",
    paddingVertical: 10,
    borderTopWidth: 1,
    borderTopColor: COLORS.border,
  },
  dayDate: {
    fontSize: 13,
    fontWeight: "600",
    color: COLORS.onSurface,
    fontVariant: ["tabular-nums"],
  },
  dayValues: {
    alignItems: "flex-end",
  },
  dayPred: {
    fontSize: 13,
    fontWeight: "700",
    color: COLORS.secondary,
    fontVariant: ["tabular-nums"],
  },
  dayBand: {
    fontSize: 11,
    color: COLORS.textMuted,
    marginTop: 2,
    fontVariant: ["tabular-nums"],
  },
});
