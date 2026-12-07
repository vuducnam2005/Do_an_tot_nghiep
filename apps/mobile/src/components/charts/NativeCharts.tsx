import React, { useMemo, useState } from "react";
import { Pressable, StyleSheet, Text, useWindowDimensions, View } from "react-native";
import Svg, {
  Circle,
  Defs,
  Line,
  LinearGradient,
  Path,
  Polygon,
  Rect,
  Stop,
  Text as SvgText,
} from "react-native-svg";
import {
  COLORS,
  formatCompactVnd,
  formatDateVi,
  formatVnd,
  RADIUS,
  SPACING,
} from "../../theme/tokens";

export interface TrendChartPoint {
  date: string;
  value: number;
}

export function ResponsiveRevenueLineChart({
  points,
  testID,
}: {
  points: TrendChartPoint[];
  testID?: string;
}): React.JSX.Element {
  const { width: windowWidth } = useWindowDimensions();
  const [selectedIdx, setSelectedIdx] = useState<number | null>(null);

  const visiblePoints = useMemo(() => {
    if (points.length <= 30) return points;
    return points.slice(-30);
  }, [points]);

  const chartWidth = Math.max(260, Math.min(windowWidth - 64, 680));
  const chartHeight = 190;
  const padLeft = 52;
  const padRight = 14;
  const padTop = 16;
  const padBottom = 28;
  const plotW = chartWidth - padLeft - padRight;
  const plotH = chartHeight - padTop - padBottom;

  if (visiblePoints.length === 0) {
    return (
      <View style={styles.emptyChart}>
        <Text style={styles.emptyChartText}>Chưa có chuỗi ngày doanh thu trong phạm vi lọc.</Text>
      </View>
    );
  }

  const values = visiblePoints.map((p) => p.value);
  const maxVal = Math.max(...values, 1);
  const minVal = Math.min(...values, 0);
  const span = Math.max(maxVal - minVal, 1);

  const coords = visiblePoints.map((p, idx) => {
    const x =
      visiblePoints.length === 1
        ? padLeft + plotW / 2
        : padLeft + (idx / (visiblePoints.length - 1)) * plotW;
    const y = padTop + plotH - ((p.value - minVal) / span) * plotH;
    return { x, y, point: p };
  });

  const linePath = coords
    .map((c, idx) => `${idx === 0 ? "M" : "L"}${c.x.toFixed(1)},${c.y.toFixed(1)}`)
    .join(" ");
  const areaPath = `${linePath} L${coords[coords.length - 1].x.toFixed(1)},${(padTop + plotH).toFixed(1)} L${coords[0].x.toFixed(1)},${(padTop + plotH).toFixed(1)} Z`;

  const activeIdx =
    selectedIdx !== null && selectedIdx < coords.length ? selectedIdx : coords.length - 1;
  const activeItem = coords[activeIdx];

  const yTicks = [maxVal, minVal + span * 0.5, minVal];

  return (
    <View testID={testID}>
      <View style={styles.tooltipStrip}>
        <Text style={styles.tooltipDate}>Ngày {formatDateVi(activeItem.point.date)}</Text>
        <Text style={styles.tooltipValue}>{formatVnd(activeItem.point.value)}</Text>
      </View>
      <Svg width={chartWidth} height={chartHeight}>
        <Defs>
          <LinearGradient id="revGrad" x1="0" y1="0" x2="0" y2="1">
            <Stop offset="0%" stopColor={COLORS.chartPrimary} stopOpacity="0.24" />
            <Stop offset="100%" stopColor={COLORS.chartPrimary} stopOpacity="0.02" />
          </LinearGradient>
        </Defs>

        {yTicks.map((tv, idx) => {
          const y = padTop + (idx / 2) * plotH;
          return (
            <React.Fragment key={idx}>
              <Line
                x1={padLeft}
                y1={y}
                x2={padLeft + plotW}
                y2={y}
                stroke={COLORS.border}
                strokeWidth="1"
                strokeDasharray="3,3"
              />
              <SvgText
                x={padLeft - 6}
                y={y + 4}
                fontSize="10"
                fill={COLORS.textMuted}
                textAnchor="end"
              >
                {formatCompactVnd(tv)}
              </SvgText>
            </React.Fragment>
          );
        })}

        <Path d={areaPath} fill="url(#revGrad)" />
        <Path d={linePath} stroke={COLORS.chartPrimary} strokeWidth="2.5" fill="none" />

        <Circle
          cx={activeItem.x}
          cy={activeItem.y}
          r={4.5}
          fill={COLORS.surface}
          stroke={COLORS.chartPrimary}
          strokeWidth="2.5"
        />

        <SvgText
          x={padLeft}
          y={chartHeight - 8}
          fontSize="10"
          fill={COLORS.textMuted}
          textAnchor="start"
        >
          {formatDateVi(visiblePoints[0].date)}
        </SvgText>
        <SvgText
          x={padLeft + plotW}
          y={chartHeight - 8}
          fontSize="10"
          fill={COLORS.textMuted}
          textAnchor="end"
        >
          {formatDateVi(visiblePoints[visiblePoints.length - 1].date)}
        </SvgText>
      </Svg>

      <View style={styles.pointSelectorRow}>
        {[0, Math.floor(coords.length / 2), coords.length - 1]
          .filter((v, i, arr) => arr.indexOf(v) === i)
          .map((idx) => (
            <Pressable
              key={idx}
              onPress={() => setSelectedIdx(idx)}
              style={[
                styles.pointChip,
                activeIdx === idx ? styles.pointChipActive : undefined,
              ]}
            >
              <Text
                style={[
                  styles.pointChipText,
                  activeIdx === idx ? styles.pointChipTextActive : undefined,
                ]}
              >
                {formatDateVi(coords[idx].point.date)}
              </Text>
            </Pressable>
          ))}
      </View>
    </View>
  );
}

export interface ForecastBandPoint {
  date: string;
  predicted_revenue: number;
  lower_bound: number | null;
  upper_bound: number | null;
}

export function ResponsiveForecastBandChart({
  points,
  testID,
}: {
  points: ForecastBandPoint[];
  testID?: string;
}): React.JSX.Element {
  const { width: windowWidth } = useWindowDimensions();
  const chartWidth = Math.max(260, Math.min(windowWidth - 64, 680));
  const chartHeight = 190;
  const padLeft = 52;
  const padRight = 14;
  const padTop = 16;
  const padBottom = 28;
  const plotW = chartWidth - padLeft - padRight;
  const plotH = chartHeight - padTop - padBottom;

  if (points.length === 0) {
    return (
      <View style={styles.emptyChart}>
        <Text style={styles.emptyChartText}>Chưa có chuỗi ngày dự báo trong kỳ hiện hành.</Text>
      </View>
    );
  }

  const allVals: number[] = [];
  for (const p of points) {
    allVals.push(p.predicted_revenue);
    if (p.lower_bound !== null) allVals.push(p.lower_bound);
    if (p.upper_bound !== null) allVals.push(p.upper_bound);
  }
  const maxVal = Math.max(...allVals, 1);
  const minVal = Math.max(0, Math.min(...allVals, 0));
  const span = Math.max(maxVal - minVal, 1);

  const toX = (idx: number) =>
    points.length === 1 ? padLeft + plotW / 2 : padLeft + (idx / (points.length - 1)) * plotW;
  const toY = (v: number) => padTop + plotH - ((v - minVal) / span) * plotH;

  const linePath = points
    .map((p, idx) => `${idx === 0 ? "M" : "L"}${toX(idx).toFixed(1)},${toY(p.predicted_revenue).toFixed(1)}`)
    .join(" ");

  const hasBand = points.every((p) => p.lower_bound !== null && p.upper_bound !== null);
  const bandPolygon = hasBand
    ? [
        ...points.map((p, idx) => `${toX(idx).toFixed(1)},${toY(p.upper_bound ?? p.predicted_revenue).toFixed(1)}`),
        ...points
          .slice()
          .reverse()
          .map((p, rIdx) => {
            const idx = points.length - 1 - rIdx;
            return `${toX(idx).toFixed(1)},${toY(p.lower_bound ?? p.predicted_revenue).toFixed(1)}`;
          }),
      ].join(" ")
    : "";

  return (
    <View testID={testID}>
      <Svg width={chartWidth} height={chartHeight}>
        {[maxVal, minVal + span * 0.5, minVal].map((tv, idx) => {
          const y = padTop + (idx / 2) * plotH;
          return (
            <React.Fragment key={idx}>
              <Line
                x1={padLeft}
                y1={y}
                x2={padLeft + plotW}
                y2={y}
                stroke={COLORS.border}
                strokeWidth="1"
                strokeDasharray="3,3"
              />
              <SvgText
                x={padLeft - 6}
                y={y + 4}
                fontSize="10"
                fill={COLORS.textMuted}
                textAnchor="end"
              >
                {formatCompactVnd(tv)}
              </SvgText>
            </React.Fragment>
          );
        })}

        {hasBand ? (
          <Polygon points={bandPolygon} fill={COLORS.secondary} fillOpacity="0.18" />
        ) : null}

        <Path d={linePath} stroke={COLORS.secondary} strokeWidth="2.5" fill="none" />

        {points.map((p, idx) => (
          <Circle
            key={p.date}
            cx={toX(idx)}
            cy={toY(p.predicted_revenue)}
            r={3.5}
            fill={COLORS.surface}
            stroke={COLORS.secondary}
            strokeWidth="2"
          />
        ))}

        <SvgText
          x={padLeft}
          y={chartHeight - 8}
          fontSize="10"
          fill={COLORS.textMuted}
          textAnchor="start"
        >
          {formatDateVi(points[0].date)}
        </SvgText>
        <SvgText
          x={padLeft + plotW}
          y={chartHeight - 8}
          fontSize="10"
          fill={COLORS.textMuted}
          textAnchor="end"
        >
          {formatDateVi(points[points.length - 1].date)}
        </SvgText>
      </Svg>
    </View>
  );
}

export function ResponsiveHorizontalBars({
  items,
}: {
  items: Array<{ label: string; value: number; sharePct?: number }>;
}): React.JSX.Element {
  const { width: windowWidth } = useWindowDimensions();
  const barTrackWidth = Math.max(160, Math.min(windowWidth - 88, 560));
  const maxVal = Math.max(...items.map((i) => i.value), 1);

  return (
    <View style={styles.barsWrap}>
      {items.map((item, idx) => {
        const fillW = Math.max(4, Math.round((item.value / maxVal) * barTrackWidth));
        return (
          <View key={`${item.label}-${idx}`} style={styles.barRow}>
            <View style={styles.barLabelLine}>
              <Text style={styles.barLabel} numberOfLines={1}>
                {item.label}
              </Text>
              <Text style={styles.barValue}>
                {formatCompactVnd(item.value)}
                {item.sharePct !== undefined ? ` (${item.sharePct.toFixed(1).replace(".", ",")}%)` : ""}
              </Text>
            </View>
            <Svg width={barTrackWidth} height={8}>
              <Rect x="0" y="0" width={barTrackWidth} height="8" rx="4" fill={COLORS.surfaceSubtle} />
              <Rect
                x="0"
                y="0"
                width={fillW}
                height="8"
                rx="4"
                fill={idx === 0 ? COLORS.chartPrimary : COLORS.chartSecondary}
              />
            </Svg>
          </View>
        );
      })}
    </View>
  );
}

const styles = StyleSheet.create({
  emptyChart: {
    paddingVertical: 24,
    alignItems: "center",
    backgroundColor: COLORS.neutral,
    borderRadius: RADIUS.md,
  },
  emptyChartText: {
    fontSize: 12,
    color: COLORS.textMuted,
  },
  tooltipStrip: {
    flexDirection: "row",
    justifyContent: "space-between",
    alignItems: "center",
    backgroundColor: COLORS.primarySoft,
    borderRadius: RADIUS.sm,
    paddingHorizontal: SPACING.md,
    paddingVertical: 6,
    marginBottom: SPACING.sm,
  },
  tooltipDate: {
    fontSize: 12,
    fontWeight: "600",
    color: COLORS.navy900,
  },
  tooltipValue: {
    fontSize: 13,
    fontWeight: "700",
    color: COLORS.primary,
    fontVariant: ["tabular-nums"],
  },
  pointSelectorRow: {
    flexDirection: "row",
    gap: SPACING.sm,
    marginTop: SPACING.xs,
    flexWrap: "wrap",
  },
  pointChip: {
    paddingHorizontal: 10,
    paddingVertical: 4,
    borderRadius: RADIUS.full,
    backgroundColor: COLORS.surfaceSubtle,
    borderWidth: 1,
    borderColor: COLORS.border,
  },
  pointChipActive: {
    backgroundColor: COLORS.primarySoft,
    borderColor: COLORS.primary,
  },
  pointChipText: {
    fontSize: 11,
    color: COLORS.textSecondary,
    fontWeight: "500",
  },
  pointChipTextActive: {
    color: COLORS.primary,
    fontWeight: "700",
  },
  barsWrap: {
    gap: SPACING.md,
  },
  barRow: {
    gap: 4,
  },
  barLabelLine: {
    flexDirection: "row",
    justifyContent: "space-between",
    alignItems: "center",
    gap: SPACING.sm,
  },
  barLabel: {
    flex: 1,
    fontSize: 13,
    fontWeight: "500",
    color: COLORS.onSurface,
  },
  barValue: {
    fontSize: 12,
    fontWeight: "600",
    color: COLORS.textSecondary,
    fontVariant: ["tabular-nums"],
  },
});
