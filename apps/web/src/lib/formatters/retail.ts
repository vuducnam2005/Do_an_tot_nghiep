const vndCurrencyFormatter = new Intl.NumberFormat("vi-VN", {
  style: "currency",
  currency: "VND",
  maximumFractionDigits: 0,
});

const integerFormatter = new Intl.NumberFormat("vi-VN", {
  maximumFractionDigits: 0,
});

export function formatCurrencyVnd(amount: number): string {
  return vndCurrencyFormatter.format(amount);
}

export function formatCurrency(amount: number, currency = "VND"): string {
  if (currency.toUpperCase() === "VND") {
    return vndCurrencyFormatter.format(amount);
  }
  return new Intl.NumberFormat("vi-VN", {
    style: "currency",
    currency: currency.toUpperCase(),
    currencyDisplay: "code",
  }).format(amount);
}

export function formatCompactVnd(amount: number): string {
  const abs = Math.abs(amount);
  const sign = amount < 0 ? "-" : "";
  if (abs >= 1_000_000_000) {
    return `${sign}${(abs / 1_000_000_000).toFixed(1).replace(".", ",")} tỷ`;
  }
  if (abs >= 1_000_000) {
    const millions = abs / 1_000_000;
    const formatted = Number.isInteger(millions)
      ? String(millions)
      : millions.toFixed(1).replace(".", ",");
    return `${sign}${formatted} tr`;
  }
  if (abs >= 1_000) {
    return `${sign}${Math.round(abs / 1_000)}K`;
  }
  return integerFormatter.format(amount === 0 ? 0 : amount);
}

export function formatNumberVi(value: number): string {
  return integerFormatter.format(value);
}

export function formatDateVi(isoDate: string): string {
  const parts = isoDate.split("-");
  if (parts.length !== 3) {
    return isoDate;
  }
  const [year, month, day] = parts;
  return `${day}/${month}/${year}`;
}

export function formatShortDateVi(isoDate: string): string {
  const parts = isoDate.split("-");
  if (parts.length !== 3) {
    return isoDate;
  }
  const [, month, day] = parts;
  return `${day}/${month}`;
}

export function formatForecastDateRangeVi(
  startIso: string | null | undefined,
  endIso: string | null | undefined,
): string {
  if (!startIso || !endIso) {
    return "";
  }
  const s = startIso.trim().match(/^(\d{4})-(\d{2})-(\d{2})/);
  const e = endIso.trim().match(/^(\d{4})-(\d{2})-(\d{2})/);
  if (!s || !e) {
    return `${formatDateVi(startIso)} – ${formatDateVi(endIso)}`;
  }
  const [, sYear, sMonth, sDay] = s;
  const [, eYear, eMonth, eDay] = e;
  if (sYear === eYear && sMonth === eMonth) {
    return `${sDay}–${eDay}/${sMonth}/${sYear}`;
  }
  if (sYear === eYear) {
    return `${sDay}/${sMonth}–${eDay}/${eMonth}/${sYear}`;
  }
  return `${sDay}/${sMonth}/${sYear}–${eDay}/${eMonth}/${eYear}`;
}

export function formatReportSnapshotLabelVi(
  snapshotLabel: string | null | undefined,
): string {
  if (!snapshotLabel) {
    return "Phiên bản dữ liệu hiện hành";
  }
  const cleaned = snapshotLabel
    .replace(/\b(?:snap|dck)_[A-Za-z0-9_-]{3,}\b/g, "")
    .replace(/\s{2,}/g, " ")
    .trim();
  if (!cleaned || /^phiên(?:\s+bản)?\s+dữ\s+liệu$/i.test(cleaned)) {
    return "Phiên bản dữ liệu hiện hành";
  }
  return cleaned;
}

const dateTimeFormatter = new Intl.DateTimeFormat("vi-VN", {
  day: "2-digit",
  month: "2-digit",
  year: "numeric",
  hour: "2-digit",
  minute: "2-digit",
});

export function formatDateTimeVi(isoTimestamp: string): string {
  const parsed = new Date(isoTimestamp);
  if (Number.isNaN(parsed.getTime())) {
    return isoTimestamp;
  }
  return dateTimeFormatter.format(parsed);
}

export function formatFileSizeVi(bytes: number | null | undefined): string {
  if (bytes === null || bytes === undefined || !Number.isFinite(bytes) || bytes < 0) {
    return "—";
  }
  if (bytes < 1024) {
    return `${bytes} B`;
  }
  if (bytes < 1024 * 1024) {
    return `${(bytes / 1024).toFixed(1).replace(".", ",")} KB`;
  }
  return `${(bytes / (1024 * 1024)).toFixed(2).replace(".", ",")} MB`;
}
