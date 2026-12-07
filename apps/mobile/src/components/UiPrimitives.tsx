import React from "react";
import {
  ActivityIndicator,
  Pressable,
  StyleSheet,
  Text,
  View,
  type ViewStyle,
} from "react-native";
import { COLORS, RADIUS, SPACING } from "../theme/tokens";

export type BadgeTone = "primary" | "secondary" | "success" | "warning" | "danger" | "neutral";

const BADGE_PALETTE: Record<BadgeTone, { bg: string; fg: string; border: string }> = {
  primary: { bg: COLORS.primarySoft, fg: COLORS.primary, border: "#C7DBFF" },
  secondary: { bg: COLORS.secondarySoft, fg: COLORS.secondary, border: "#99F6E4" },
  success: { bg: COLORS.successBg, fg: COLORS.successText, border: COLORS.successBorder },
  warning: { bg: COLORS.warningBg, fg: COLORS.warningText, border: COLORS.warningBorder },
  danger: { bg: COLORS.dangerBg, fg: COLORS.dangerText, border: COLORS.dangerBorder },
  neutral: { bg: COLORS.surfaceSubtle, fg: COLORS.textSecondary, border: COLORS.border },
};

export function MobileBadge({
  label,
  tone = "neutral",
}: {
  label: string;
  tone?: BadgeTone;
}): React.JSX.Element {
  const pal = BADGE_PALETTE[tone];
  return (
    <View style={[styles.badge, { backgroundColor: pal.bg, borderColor: pal.border }]}>
      <Text style={[styles.badgeText, { color: pal.fg }]}>{label}</Text>
    </View>
  );
}

export function MobileCard({
  children,
  style,
  testID,
}: {
  children: React.ReactNode;
  style?: ViewStyle;
  testID?: string;
}): React.JSX.Element {
  return (
    <View testID={testID} style={[styles.card, style]}>
      {children}
    </View>
  );
}

export function MobileSectionHeader({
  title,
  subtitle,
  right,
}: {
  title: string;
  subtitle?: string;
  right?: React.ReactNode;
}): React.JSX.Element {
  return (
    <View style={styles.sectionHeader}>
      <View style={styles.sectionHeaderLeft}>
        <Text style={styles.sectionTitle}>{title}</Text>
        {subtitle ? <Text style={styles.sectionSubtitle}>{subtitle}</Text> : null}
      </View>
      {right ? <View>{right}</View> : null}
    </View>
  );
}

export function MobileButton({
  label,
  onPress,
  variant = "primary",
  disabled = false,
  loading = false,
  testID,
}: {
  label: string;
  onPress: () => void;
  variant?: "primary" | "outline" | "danger" | "secondary";
  disabled?: boolean;
  loading?: boolean;
  testID?: string;
}): React.JSX.Element {
  const isDisabled = disabled || loading;
  const bg =
    variant === "primary"
      ? COLORS.primary
      : variant === "secondary"
        ? COLORS.secondary
        : variant === "danger"
          ? COLORS.dangerText
          : COLORS.surface;
  const fg = variant === "outline" ? COLORS.onSurface : COLORS.onPrimary;
  const border = variant === "outline" ? COLORS.borderStrong : bg;

  return (
    <Pressable
      testID={testID}
      accessibilityRole="button"
      accessibilityState={{ disabled: isDisabled }}
      onPress={isDisabled ? undefined : onPress}
      style={({ pressed }) => [
        styles.button,
        {
          backgroundColor: bg,
          borderColor: border,
          opacity: isDisabled ? 0.55 : pressed ? 0.85 : 1,
        },
      ]}
    >
      {loading ? (
        <ActivityIndicator size="small" color={fg} />
      ) : (
        <Text style={[styles.buttonText, { color: fg }]}>{label}</Text>
      )}
    </Pressable>
  );
}

export function MobileStateBanner({
  tone,
  title,
  message,
  actionLabel,
  onAction,
  testID,
}: {
  tone: "info" | "warning" | "danger" | "success";
  title: string;
  message: string;
  actionLabel?: string;
  onAction?: () => void;
  testID?: string;
}): React.JSX.Element {
  const pal =
    tone === "danger"
      ? BADGE_PALETTE.danger
      : tone === "warning"
        ? BADGE_PALETTE.warning
        : tone === "success"
          ? BADGE_PALETTE.success
          : BADGE_PALETTE.primary;
  return (
    <View
      testID={testID}
      style={[
        styles.banner,
        { backgroundColor: pal.bg, borderColor: pal.border },
      ]}
    >
      <Text style={[styles.bannerTitle, { color: pal.fg }]}>{title}</Text>
      <Text style={[styles.bannerMsg, { color: pal.fg }]}>{message}</Text>
      {actionLabel && onAction ? (
        <View style={styles.bannerActionWrap}>
          <MobileButton label={actionLabel} onPress={onAction} variant="outline" />
        </View>
      ) : null}
    </View>
  );
}

export function MobileEmptyState({
  title,
  description,
}: {
  title: string;
  description: string;
}): React.JSX.Element {
  return (
    <View style={styles.emptyBox}>
      <Text style={styles.emptyTitle}>{title}</Text>
      <Text style={styles.emptyDesc}>{description}</Text>
    </View>
  );
}

const styles = StyleSheet.create({
  card: {
    backgroundColor: COLORS.surface,
    borderRadius: RADIUS.lg,
    borderWidth: 1,
    borderColor: COLORS.border,
    padding: SPACING.lg,
    marginBottom: SPACING.md,
  },
  sectionHeader: {
    flexDirection: "row",
    justifyContent: "space-between",
    alignItems: "flex-start",
    gap: SPACING.sm,
    marginBottom: SPACING.md,
  },
  sectionHeaderLeft: {
    flex: 1,
  },
  sectionTitle: {
    fontSize: 16,
    fontWeight: "600",
    color: COLORS.onSurface,
  },
  sectionSubtitle: {
    fontSize: 12,
    color: COLORS.textMuted,
    marginTop: 2,
    lineHeight: 18,
  },
  badge: {
    borderRadius: RADIUS.full,
    borderWidth: 1,
    paddingHorizontal: 10,
    paddingVertical: 3,
    alignSelf: "flex-start",
  },
  badgeText: {
    fontSize: 11,
    fontWeight: "600",
  },
  button: {
    minHeight: 40,
    paddingHorizontal: 14,
    paddingVertical: 9,
    borderRadius: RADIUS.md,
    borderWidth: 1,
    alignItems: "center",
    justifyContent: "center",
  },
  buttonText: {
    fontSize: 13,
    fontWeight: "600",
  },
  banner: {
    borderRadius: RADIUS.md,
    borderWidth: 1,
    padding: SPACING.md,
    marginBottom: SPACING.md,
  },
  bannerTitle: {
    fontSize: 13,
    fontWeight: "700",
    marginBottom: 3,
  },
  bannerMsg: {
    fontSize: 12,
    lineHeight: 18,
  },
  bannerActionWrap: {
    marginTop: SPACING.sm,
    alignSelf: "flex-start",
  },
  emptyBox: {
    paddingVertical: SPACING.xl,
    paddingHorizontal: SPACING.md,
    alignItems: "center",
    borderRadius: RADIUS.md,
    backgroundColor: COLORS.neutral,
    borderWidth: 1,
    borderColor: COLORS.border,
  },
  emptyTitle: {
    fontSize: 14,
    fontWeight: "600",
    color: COLORS.onSurface,
    marginBottom: 4,
    textAlign: "center",
  },
  emptyDesc: {
    fontSize: 12,
    color: COLORS.textMuted,
    textAlign: "center",
    lineHeight: 18,
  },
});
