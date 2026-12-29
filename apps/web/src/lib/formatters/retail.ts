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

/** Tiền vốn/giá nhập: máy chủ trả về null khi người xem không có quyền, không được hiện thành 0 ₫. */
export function formatCostVnd(raw: string | null | undefined): string {
  return raw === null || raw === undefined ? "—" : formatCurrency(Number(raw));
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

const percentFormatter = new Intl.NumberFormat("vi-VN", {
  minimumFractionDigits: 1,
  maximumFractionDigits: 1,
});

/** 20.812 becomes "20,8%"; an unknown share stays "—", never 0%. */
export function formatPercentVi(value: number | null | undefined): string {
  return value === null || value === undefined ? "—" : `${percentFormatter.format(value)}%`;
}

/** "Cơ sở Phố Xốm" becomes "Phố Xốm" where every name in the row is a store. */
export function shortStoreName(name: string): string {
  return name.replace(/^Cơ sở\s+/i, "");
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

const dateTimeFormatter = new Intl.DateTimeFormat("vi-VN", {
  timeZone: "Asia/Ho_Chi_Minh",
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

const momentFormatter = new Intl.DateTimeFormat("vi-VN", {
  timeZone: "Asia/Ho_Chi_Minh",
  day: "2-digit",
  month: "2-digit",
  hour: "2-digit",
  minute: "2-digit",
});

/** Short time stamp without the year: "14:05 21/12". */
export function formatMomentVi(isoTimestamp: string): string {
  const parsed = new Date(isoTimestamp);
  if (Number.isNaN(parsed.getTime())) return isoTimestamp;
  const part = Object.fromEntries(
    momentFormatter.formatToParts(parsed).map(({ type, value }) => [type, value]),
  );
  return `${part.hour}:${part.minute} ${part.day}/${part.month}`;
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
