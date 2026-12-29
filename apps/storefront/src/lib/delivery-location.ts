export interface CustomerAddressSummary {
  address_id: string;
  label: string;
  recipient_name: string;
  recipient_phone: string;
  city_name: string;
  district_name: string;
  ward_name: string | null;
  street_address: string;
  normalized_address?: string | null;
  delivery_note?: string | null;
  latitude?: number | null;
  longitude?: number | null;
  geo_verification_status?: string;
  is_default: boolean;
}

export interface DeliveryLocationContext {
  display: string;
  shortLabel: string;
  street_address: string;
  ward_name: string;
  district_name: string;
  city_name: string;
  latitude: number;
  longitude: number;
  source: "ACCOUNT_ADDRESS" | "MANUAL_INPUT";
  address_id?: string | null;
  label?: string | null;
  ref_id?: string | null;
}

export type ScanLocationSourceKind = "DELIVERY_ADDRESS" | "CURRENT_GPS";

export interface ActiveScanLocation {
  kind: ScanLocationSourceKind;
  display: string;
  shortLabel: string;
  label?: string | null;
  latitude: number;
  longitude: number;
  nearestStoreId: string | null;
  scannedAt: string;
}

export type NearestScanDecision =
  | { action: "SCAN_DELIVERY_ADDRESS"; target: DeliveryLocationContext }
  | { action: "ASK_GPS_CONFIRMATION" };

export interface ScanSourceCopy {
  badgeLabel: string;
  distanceCaption: string;
  detailText: string;
  toastOriginLabel: string;
}

const DELIVERY_LOCATION_STORAGE_KEY = "sf.delivery_location.v1";

interface StoredDeliveryLocationEnvelope {
  ownerScope: string;
  location: DeliveryLocationContext;
}

export function isValidCoordinates(
  lat: number | null | undefined,
  lng: number | null | undefined,
): lat is number {
  return (
    typeof lat === "number" &&
    typeof lng === "number" &&
    Number.isFinite(lat) &&
    Number.isFinite(lng) &&
    lat >= -90 &&
    lat <= 90 &&
    lng >= -180 &&
    lng <= 180
  );
}

export function buildShortAddressLabel(parts: {
  street_address?: string | null;
  ward_name?: string | null;
  district_name?: string | null;
  display?: string | null;
}): string {
  const clean = [parts.street_address, parts.ward_name, parts.district_name]
    .map((x) => (x ?? "").trim())
    .filter(Boolean);
  if (clean.length > 0) {
    return clean.slice(0, 2).join(", ");
  }
  const fallback = (parts.display ?? "").trim();
  if (!fallback) return "Địa chỉ đã chọn";
  const segments = fallback
    .split(",")
    .map((s) => s.trim())
    .filter(Boolean);
  return segments.slice(0, 2).join(", ") || fallback;
}

export function addressRowToDeliveryLocation(
  addr: CustomerAddressSummary | null | undefined,
): DeliveryLocationContext | null {
  if (!addr) return null;
  if (!isValidCoordinates(addr.latitude, addr.longitude)) return null;
  const lat = addr.latitude;
  const lng = addr.longitude as number;
  const fallbackDisplay = [
    addr.street_address,
    addr.ward_name,
    addr.district_name,
    addr.city_name,
  ]
    .map((s) => (s ?? "").trim())
    .filter(Boolean)
    .join(", ");
  const display = (addr.normalized_address ?? "").trim() || fallbackDisplay;
  if (!display) return null;

  return {
    display,
    shortLabel: buildShortAddressLabel({
      street_address: addr.street_address,
      ward_name: addr.ward_name,
      district_name: addr.district_name,
      display,
    }),
    street_address: (addr.street_address ?? "").trim(),
    ward_name: (addr.ward_name ?? "").trim(),
    district_name: (addr.district_name ?? "").trim(),
    city_name: (addr.city_name ?? "").trim() || "Thành phố Hà Nội",
    latitude: lat,
    longitude: lng,
    source: "ACCOUNT_ADDRESS",
    address_id: addr.address_id,
    label: (addr.label ?? "").trim() || null,
    ref_id: null,
  };
}

export function pickDefaultVerifiedAddress(
  addresses: readonly CustomerAddressSummary[],
): DeliveryLocationContext | null {
  if (!Array.isArray(addresses) || addresses.length === 0) return null;
  const defaultVerified = addresses.find(
    (a) => a.is_default && isValidCoordinates(a.latitude, a.longitude),
  );
  if (defaultVerified) {
    return addressRowToDeliveryLocation(defaultVerified);
  }
  const firstVerified = addresses.find((a) => isValidCoordinates(a.latitude, a.longitude));
  return addressRowToDeliveryLocation(firstVerified);
}

export function resolveActiveDeliveryAddress(args: {
  manualDeliveryAddress: DeliveryLocationContext | null;
  savedAddresses: readonly CustomerAddressSummary[];
}): DeliveryLocationContext | null {
  const { manualDeliveryAddress, savedAddresses } = args;
  if (
    manualDeliveryAddress &&
    isValidCoordinates(manualDeliveryAddress.latitude, manualDeliveryAddress.longitude) &&
    manualDeliveryAddress.display.trim().length > 0
  ) {
    // If manual selection points to an account address that was deleted, fall back to saved addresses
    if (
      manualDeliveryAddress.source === "ACCOUNT_ADDRESS" &&
      manualDeliveryAddress.address_id &&
      savedAddresses.length > 0
    ) {
      const stillExists = savedAddresses.find(
        (a) => a.address_id === manualDeliveryAddress.address_id,
      );
      if (stillExists) {
        return addressRowToDeliveryLocation(stillExists) ?? manualDeliveryAddress;
      }
      return pickDefaultVerifiedAddress(savedAddresses);
    }
    return manualDeliveryAddress;
  }
  return pickDefaultVerifiedAddress(savedAddresses);
}

/**
 * Core business rule for clicking "Gần tôi nhất":
 * - If the customer already entered/has a verified delivery address -> scan nearest store by that address.
 * - Otherwise -> ask the customer whether they want to use their current GPS location or enter a delivery address.
 */
export function decideNearestAction(
  activeDeliveryAddress: DeliveryLocationContext | null,
): NearestScanDecision {
  if (
    activeDeliveryAddress &&
    isValidCoordinates(activeDeliveryAddress.latitude, activeDeliveryAddress.longitude)
  ) {
    return { action: "SCAN_DELIVERY_ADDRESS", target: activeDeliveryAddress };
  }
  return { action: "ASK_GPS_CONFIRMATION" };
}

export function haversineKm(lat1: number, lng1: number, lat2: number, lng2: number): number {
  const toRad = (deg: number) => (deg * Math.PI) / 180;
  const R = 6371;
  const dLat = toRad(lat2 - lat1);
  const dLng = toRad(lng2 - lng1);
  const a =
    Math.sin(dLat / 2) ** 2 +
    Math.cos(toRad(lat1)) * Math.cos(toRad(lat2)) * Math.sin(dLng / 2) ** 2;
  return R * 2 * Math.atan2(Math.sqrt(a), Math.sqrt(1 - a));
}

export function formatDistanceVi(km: number | null | undefined): string | null {
  if (typeof km !== "number" || !Number.isFinite(km) || km < 0) return null;
  if (km < 1) return `~${Math.max(50, Math.round(km * 1000))} m`;
  return `~${km.toFixed(1).replace(".", ",")} km`;
}

export function formatCoordsFallbackVi(lat: number, lng: number): string {
  return `Tọa độ GPS (${lat.toFixed(4)}, ${lng.toFixed(4)})`;
}

export function sortStoresByDistance<T extends { location_id: string }>(
  stores: readonly T[],
  distanceKmByStoreId: Readonly<Record<string, number>>,
): T[] {
  const keys = Object.keys(distanceKmByStoreId);
  if (keys.length === 0) return [...stores];
  return [...stores].sort((a, b) => {
    const da = distanceKmByStoreId[a.location_id];
    const db = distanceKmByStoreId[b.location_id];
    const aHas = typeof da === "number" && Number.isFinite(da);
    const bHas = typeof db === "number" && Number.isFinite(db);
    if (aHas && bHas) return da - db;
    if (aHas) return -1;
    if (bHas) return 1;
    return 0;
  });
}

export function describeScanSourceVi(scan: ActiveScanLocation): ScanSourceCopy {
  if (scan.kind === "DELIVERY_ADDRESS") {
    const labelPrefix = scan.label ? `${scan.label} · ` : "";
    return {
      badgeLabel: "Đang quét từ địa chỉ nhận hàng",
      distanceCaption: "Từ địa chỉ nhận hàng",
      detailText: `${labelPrefix}${scan.display}`,
      toastOriginLabel: `địa chỉ nhận hàng (${scan.shortLabel})`,
    };
  }
  return {
    badgeLabel: "Đang quét từ vị trí hiện tại (GPS)",
    distanceCaption: "Từ vị trí hiện tại (GPS)",
    detailText: scan.display,
    toastOriginLabel: `vị trí hiện tại GPS (${scan.shortLabel})`,
  };
}

export function readStoredDeliveryLocation(
  ownerScope: string,
  options?: { allowGuestFallback?: boolean },
): DeliveryLocationContext | null {
  if (typeof window === "undefined") return null;
  try {
    const raw = window.localStorage.getItem(DELIVERY_LOCATION_STORAGE_KEY);
    if (!raw) return null;
    const parsed = JSON.parse(raw) as Partial<StoredDeliveryLocationEnvelope> | null;
    if (!parsed || typeof parsed.ownerScope !== "string" || !parsed.location) {
      return null;
    }
    const matchesOwner =
      parsed.ownerScope === ownerScope ||
      (Boolean(options?.allowGuestFallback) && parsed.ownerScope === "guest");
    if (!matchesOwner) return null;
    const loc = parsed.location;
    if (
      typeof loc.display !== "string" ||
      !loc.display.trim() ||
      !isValidCoordinates(loc.latitude, loc.longitude)
    ) {
      return null;
    }
    return {
      display: loc.display.trim(),
      shortLabel:
        typeof loc.shortLabel === "string" && loc.shortLabel.trim()
          ? loc.shortLabel.trim()
          : buildShortAddressLabel({
              street_address: loc.street_address,
              ward_name: loc.ward_name,
              district_name: loc.district_name,
              display: loc.display,
            }),
      street_address: typeof loc.street_address === "string" ? loc.street_address : "",
      ward_name: typeof loc.ward_name === "string" ? loc.ward_name : "",
      district_name: typeof loc.district_name === "string" ? loc.district_name : "",
      city_name: typeof loc.city_name === "string" ? loc.city_name : "Thành phố Hà Nội",
      latitude: loc.latitude,
      longitude: loc.longitude as number,
      source: loc.source === "ACCOUNT_ADDRESS" ? "ACCOUNT_ADDRESS" : "MANUAL_INPUT",
      address_id: typeof loc.address_id === "string" ? loc.address_id : null,
      label: typeof loc.label === "string" ? loc.label : null,
      ref_id: typeof loc.ref_id === "string" ? loc.ref_id : null,
    };
  } catch {
    return null;
  }
}

export function writeStoredDeliveryLocation(
  ownerScope: string,
  location: DeliveryLocationContext | null,
): void {
  if (typeof window === "undefined") return;
  try {
    if (!location) {
      window.localStorage.removeItem(DELIVERY_LOCATION_STORAGE_KEY);
      return;
    }
    const envelope: StoredDeliveryLocationEnvelope = {
      ownerScope: ownerScope || "guest",
      location,
    };
    window.localStorage.setItem(DELIVERY_LOCATION_STORAGE_KEY, JSON.stringify(envelope));
  } catch {
    // Ignore storage quota/private mode errors
  }
}

export function clearStoredDeliveryLocation(onlyIfAccountOwned = false): void {
  if (typeof window === "undefined") return;
  try {
    if (onlyIfAccountOwned) {
      const raw = window.localStorage.getItem(DELIVERY_LOCATION_STORAGE_KEY);
      if (!raw) return;
      const parsed = JSON.parse(raw) as Partial<StoredDeliveryLocationEnvelope> | null;
      if (parsed?.ownerScope === "guest") return;
    }
    window.localStorage.removeItem(DELIVERY_LOCATION_STORAGE_KEY);
  } catch {
    // Ignore storage errors
  }
}
