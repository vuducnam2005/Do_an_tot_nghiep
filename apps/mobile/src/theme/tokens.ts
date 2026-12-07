/**
 * Retail Signal design tokens synced strictly with DESIGN.md.
 */
export const COLORS = {
  primary: "#2457D6",
  primaryHover: "#1D44B8",
  primarySoft: "#EBF2FF",
  onPrimary: "#FFFFFF",
  secondary: "#0F766E",
  secondarySoft: "#E6F7F5",
  onSecondary: "#FFFFFF",
  tertiary: "#F59E0B",
  navy900: "#102A43",
  navy800: "#1B3A5C",
  navy700: "#244B73",
  onNavy: "#FFFFFF",
  onNavyMuted: "#CBD5E1",
  neutral: "#F4F7FB",
  surface: "#FFFFFF",
  surfaceSubtle: "#EDF2F7",
  onSurface: "#132238",
  textSecondary: "#43556B",
  textMuted: "#526177",
  border: "#DCE5EF",
  borderStrong: "#C5D2E0",
  successBg: "#ECFDF5",
  successText: "#065F46",
  successBorder: "#A7F3D0",
  warningBg: "#FFFBEB",
  warningText: "#92400E",
  warningBorder: "#FDE68A",
  dangerBg: "#FEF2F2",
  dangerText: "#B91C1C",
  dangerBorder: "#FECACA",
  chartPrimary: "#2457D6",
  chartSecondary: "#0F766E",
  chartAccent: "#B45309",
} as const;

export const SPACING = {
  xs: 4,
  sm: 8,
  md: 12,
  lg: 16,
  xl: 20,
  xxl: 24,
} as const;

export const RADIUS = {
  sm: 6,
  md: 8,
  lg: 12,
  xl: 16,
  full: 9999,
} as const;

export function formatVnd(value: number | null | undefined): string {
  if (value === null || value === undefined || !Number.isFinite(value)) {
    return "Chưa có số liệu";
  }
  const rounded = Math.round(value);
  return `${new Intl.NumberFormat("vi-VN").format(rounded)} ₫`;
}

export function formatCompactVnd(value: number | null | undefined): string {
  if (value === null || value === undefined || !Number.isFinite(value)) {
    return "—";
  }
  const abs = Math.abs(value);
  const sign = value < 0 ? "-" : "";
  if (abs >= 1_000_000_000) {
    return `${sign}${(abs / 1_000_000_000).toFixed(2).replace(".", ",")} tỷ`;
  }
  if (abs >= 1_000_000) {
    return `${sign}${(abs / 1_000_000).toFixed(1).replace(".", ",")} tr`;
  }
  if (abs >= 1_000) {
    return `${sign}${Math.round(abs / 1_000)} nghìn`;
  }
  return `${sign}${Math.round(abs)} ₫`;
}

export function formatNumberVi(value: number | null | undefined): string {
  if (value === null || value === undefined || !Number.isFinite(value)) {
    return "—";
  }
  return new Intl.NumberFormat("vi-VN").format(Math.round(value));
}

export function formatPercentVi(value: number | null | undefined, digits = 1): string {
  if (value === null || value === undefined || !Number.isFinite(value)) {
    return "—";
  }
  return `${value.toFixed(digits).replace(".", ",")}%`;
}

export function formatDateVi(isoDate: string | null | undefined): string {
  if (!isoDate) return "—";
  const parts = isoDate.slice(0, 10).split("-");
  if (parts.length !== 3) return isoDate;
  return `${parts[2]}/${parts[1]}/${parts[0]}`;
}

export function formatDateTimeVi(isoTimestamp: string | null | undefined): string {
  if (!isoTimestamp) return "—";
  const dt = new Date(isoTimestamp);
  if (Number.isNaN(dt.getTime())) return isoTimestamp;
  const hh = String(dt.getHours()).padStart(2, "0");
  const mm = String(dt.getMinutes()).padStart(2, "0");
  const dd = String(dt.getDate()).padStart(2, "0");
  const mo = String(dt.getMonth() + 1).padStart(2, "0");
  const yyyy = dt.getFullYear();
  return `${hh}:${mm} ${dd}/${mo}/${yyyy}`;
}
