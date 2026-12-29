"use client";

import dynamic from "next/dynamic";
import { useEffect, useId, useRef, useState } from "react";
import { AlertCircle, CheckCircle2, Info, LocateFixed, Map as MapIcon, MapPin, RefreshCw, Search } from "lucide-react";
import {
  StorefrontApiError,
  sfFetch,
  type MapPlaceDetail,
  type MapSuggestion,
  type MapsConfigResponse,
} from "@/lib/api";
import { describeAddressLookupError, type AddressLookupStep } from "@/lib/map-errors";
import { useStorefront } from "@/components/storefront-provider";

const StoreMapCanvas = dynamic(() => import("@/components/store-map-canvas"), {
  ssr: false,
  loading: () => (
    <div className="flex h-[240px] w-full items-center justify-center rounded-xl border border-[#E3EDE7] bg-[#F7FAF8] text-xs text-[#5D7367]">
      Đang tải bản đồ…
    </div>
  ),
});

type LookupServiceState = "checking" | "ready" | "unavailable" | "config_error";

let mapsConfigPromise: Promise<MapsConfigResponse> | null = null;
const MAP_AUTOCOMPLETE_CACHE_TTL_MS = 60_000;
const MAP_AUTOCOMPLETE_CACHE_MAX = 64;
const mapAutocompleteCache = new Map<string, { expiresAt: number; value: MapSuggestion[] }>();
const mapPlaceCache = new Map<string, { expiresAt: number; value: MapPlaceDetail }>();

function readBoundedMapCache<T>(map: Map<string, { expiresAt: number; value: T }>, key: string): T | null {
  const hit = map.get(key);
  if (!hit) return null;
  if (Date.now() > hit.expiresAt) {
    map.delete(key);
    return null;
  }
  map.delete(key);
  map.set(key, hit);
  return hit.value;
}

function writeBoundedMapCache<T>(
  map: Map<string, { expiresAt: number; value: T }>,
  key: string,
  value: T,
) {
  map.delete(key);
  map.set(key, { expiresAt: Date.now() + MAP_AUTOCOMPLETE_CACHE_TTL_MS, value });
  while (map.size > MAP_AUTOCOMPLETE_CACHE_MAX) {
    const first = map.keys().next().value;
    if (first === undefined) break;
    map.delete(first);
  }
}

export function loadMapsConfig(force = false): Promise<MapsConfigResponse> {
  if (force || !mapsConfigPromise) {
    mapsConfigPromise = sfFetch<MapsConfigResponse>("maps/config").catch((e: unknown) => {
      mapsConfigPromise = null;
      throw e;
    });
  }
  return mapsConfigPromise;
}

function errorCodeOf(e: unknown): string {
  return e instanceof StorefrontApiError ? e.code : "REQUEST_FAILED";
}

export interface VerifiedAddressSelection {
  ref_id: string | null;
  display: string;
  street_address: string;
  ward_name: string;
  district_name: string;
  city_name: string;
  latitude: number;
  longitude: number;
  geo_verification_status: "VERIFIED" | "GPS_PINNED" | "PIN_ADJUSTED";
  delivery_note: string;
}

interface AddressPickerProps {
  initialText?: string;
  initialDeliveryNote?: string;
  onSelectVerified: (selection: VerifiedAddressSelection) => void;
  onClearVerified?: () => void;
  onSwitchToPickup?: () => void;
  hideDeliveryNote?: boolean;
  /** Hide the built-in GPS button when the parent dialog manages GPS consent explicitly. */
  hideCurrentLocationButton?: boolean;
  /** Focus the address search box automatically when mounted inside a modal. */
  autoFocusInput?: boolean;
  /** Shows an inline expandable map pin picker (useful in checkout/account where there is no full map alongside). */
  allowInlineMapPin?: boolean;
  /** Controlled external verified location (e.g., when parent /stores page picks a pin on the big map). */
  externalSelection?: VerifiedAddressSelection | null;
  label?: string;
  placeholder?: string;
}

function haversineKm(lat1: number, lng1: number, lat2: number, lng2: number): number {
  const toRad = (deg: number) => (deg * Math.PI) / 180;
  const dLat = toRad(lat2 - lat1);
  const dLng = toRad(lng2 - lng1);
  const a =
    Math.sin(dLat / 2) ** 2 +
    Math.cos(toRad(lat1)) * Math.cos(toRad(lat2)) * Math.sin(dLng / 2) ** 2;
  return 6371 * 2 * Math.atan2(Math.sqrt(a), Math.sqrt(1 - a));
}

function estimateNearestStorePreview(
  lat: number | undefined,
  lng: number | undefined,
  stores: {
    location_name: string;
    latitude?: number | null;
    longitude?: number | null;
    shipping_free_radius_m?: number;
    shipping_fee_per_km_vnd?: number;
  }[],
): { storeName: string; distanceKm: number; estFeeVnd: number; freeRadiusKm: number } | null {
  if (typeof lat !== "number" || typeof lng !== "number") return null;
  let best: {
    storeName: string;
    distanceKm: number;
    freeRadiusM: number;
    feePerKmVnd: number;
  } | null = null;
  for (const st of stores) {
    if (typeof st.latitude !== "number" || typeof st.longitude !== "number") continue;
    const d = haversineKm(lat, lng, st.latitude, st.longitude);
    if (!best || d < best.distanceKm) {
      best = {
        storeName: st.location_name,
        distanceKm: d,
        freeRadiusM: st.shipping_free_radius_m ?? 3000,
        feePerKmVnd: st.shipping_fee_per_km_vnd ?? 5000,
      };
    }
  }
  if (!best) return null;
  const distM = Math.round(best.distanceKm * 1000);
  const extraKm = distM > best.freeRadiusM ? Math.ceil((distM - best.freeRadiusM) / 1000) : 0;
  return {
    storeName: best.storeName,
    distanceKm: best.distanceKm,
    estFeeVnd: extraKm * best.feePerKmVnd,
    freeRadiusKm: Number((best.freeRadiusM / 1000).toFixed(2)),
  };
}

function buildStreetPart(place: MapPlaceDetail): string {
  if (place.street_address?.trim()) return place.street_address.trim();
  const combined = [place.hs_num, place.street].filter((x) => Boolean(x && x.trim())).join(" ").trim();
  if (combined) return combined;
  if (place.name?.trim()) return place.name.trim();
  return place.display.split(",")[0]?.trim() || place.display;
}

export function AddressPicker({
  initialText = "",
  initialDeliveryNote = "",
  onSelectVerified,
  onClearVerified,
  onSwitchToPickup,
  hideDeliveryNote = false,
  hideCurrentLocationButton = false,
  autoFocusInput = false,
  allowInlineMapPin = false,
  externalSelection = null,
  label = "Tìm địa chỉ của bạn để xác định cơ sở gần nhất",
  placeholder = "Nhập số nhà, tên đường, phường tại Hà Nội…",
}: AddressPickerProps) {
  const { stores } = useStorefront();
  const inputId = useId();
  const listboxId = useId();
  const [query, setQuery] = useState(initialText);
  const [deliveryNote, setDeliveryNote] = useState(initialDeliveryNote);
  const [suggestions, setSuggestions] = useState<MapSuggestion[]>([]);
  const [openDropdown, setOpenDropdown] = useState(false);
  const [highlightIdx, setHighlightIdx] = useState(-1);
  const [searching, setSearching] = useState(false);
  const [resolving, setResolving] = useState(false);
  const [locating, setLocating] = useState(false);
  const [verified, setVerified] = useState<VerifiedAddressSelection | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [errorStep, setErrorStep] = useState<AddressLookupStep | null>(null);
  const [errorRetryable, setErrorRetryable] = useState(false);
  const [retryNonce, setRetryNonce] = useState(0);
  const [serviceState, setServiceState] = useState<LookupServiceState>("checking");
  const [serviceMessage, setServiceMessage] = useState<string | null>(null);
  const [mapConfig, setMapConfig] = useState<MapsConfigResponse | null>(null);
  const [showInlineMap, setShowInlineMap] = useState(false);

  const suggestAbortRef = useRef<AbortController | null>(null);
  const suggestSeqRef = useRef(0);
  const skipNextSuggestRef = useRef(false);
  const wrapRef = useRef<HTMLDivElement | null>(null);
  const lastFailedSuggestionRef = useRef<MapSuggestion | null>(null);
  const lastCoordsRef = useRef<{ lat: number; lng: number; mode: "GPS_PINNED" | "PIN_ADJUSTED" } | null>(null);
  const resolveSeqRef = useRef(0);

  const activeVerified = verified ?? externalSelection;

  function clearError() {
    setError(null);
    setErrorStep(null);
    setErrorRetryable(false);
  }

  function failWith(e: unknown, step: AddressLookupStep) {
    const failure = describeAddressLookupError(errorCodeOf(e), step);
    setError(failure.message);
    setErrorStep(step);
    setErrorRetryable(failure.retryable);
    if (failure.serviceUnavailable) {
      setServiceState("unavailable");
      setServiceMessage(failure.message);
    }
  }

  async function checkService(force: boolean) {
    setServiceState("checking");
    try {
      const cfg = await loadMapsConfig(force);
      setMapConfig(cfg);
      if (cfg.autocomplete_enabled) {
        setServiceState("ready");
        setServiceMessage(null);
      } else {
        setServiceState("unavailable");
        setServiceMessage(cfg.unavailable_reason_vi || "Dịch vụ tra cứu địa chỉ tạm thời chưa sẵn sàng.");
      }
    } catch (e) {
      setServiceState("config_error");
      setServiceMessage(describeAddressLookupError(errorCodeOf(e), "SUGGEST").message);
    }
  }

  useEffect(() => {
    let active = true;
    loadMapsConfig()
      .then((cfg) => {
        if (!active) return;
        setMapConfig(cfg);
        setServiceState(cfg.autocomplete_enabled ? "ready" : "unavailable");
        setServiceMessage(
          cfg.autocomplete_enabled
            ? null
            : cfg.unavailable_reason_vi || "Dịch vụ tra cứu địa chỉ tạm thời chưa sẵn sàng.",
        );
      })
      .catch((e: unknown) => {
        if (!active) return;
        setServiceState("config_error");
        setServiceMessage(describeAddressLookupError(errorCodeOf(e), "SUGGEST").message);
      });
    return () => {
      active = false;
    };
  }, []);

  useEffect(() => {
    const onDocClick = (ev: MouseEvent) => {
      if (wrapRef.current && !wrapRef.current.contains(ev.target as Node)) {
        setOpenDropdown(false);
      }
    };
    document.addEventListener("mousedown", onDocClick);
    return () => document.removeEventListener("mousedown", onDocClick);
  }, []);

  useEffect(() => {
    if (skipNextSuggestRef.current) {
      skipNextSuggestRef.current = false;
      return;
    }
    const trimmed = query.trim();
    if (trimmed.length < 2 || serviceState !== "ready") {
      return;
    }

    const normCacheKey = trimmed.toLowerCase().replace(/\s+/g, " ");
    if (retryNonce === 0) {
      const cachedItems = readBoundedMapCache(mapAutocompleteCache, normCacheKey);
      if (cachedItems) {
        if (suggestAbortRef.current) suggestAbortRef.current.abort();
        const seq = ++suggestSeqRef.current;
        const hitTimer = window.setTimeout(() => {
          if (suggestSeqRef.current !== seq) return;
          setSuggestions(cachedItems);
          setOpenDropdown(true);
          setHighlightIdx(-1);
          setSearching(false);
          clearError();
        }, 0);
        return () => window.clearTimeout(hitTimer);
      }
    }

    const timer = window.setTimeout(async () => {
      const seq = ++suggestSeqRef.current;
      if (suggestAbortRef.current) suggestAbortRef.current.abort();
      const ctrl = new AbortController();
      suggestAbortRef.current = ctrl;
      setSearching(true);
      clearError();
      try {
        const res = await sfFetch<{ items: MapSuggestion[] }>(
          `maps/autocomplete?text=${encodeURIComponent(trimmed)}&limit=8`,
          { signal: ctrl.signal },
        );
        if (suggestSeqRef.current !== seq || ctrl.signal.aborted) return;
        const seenDisp = new Set<string>();
        const uniqueItems = (res.items ?? []).filter((it) => {
          const key = (it.display || "").trim().toLowerCase().replace(/\s+/g, " ");
          if (!key || seenDisp.has(key)) return false;
          seenDisp.add(key);
          return true;
        });
        writeBoundedMapCache(mapAutocompleteCache, normCacheKey, uniqueItems);
        setSuggestions(uniqueItems);
        setOpenDropdown(true);
        setHighlightIdx(-1);
      } catch (e) {
        if (ctrl.signal.aborted || suggestSeqRef.current !== seq) return;
        setSuggestions([]);
        setOpenDropdown(false);
        failWith(e, "SUGGEST");
      } finally {
        if (suggestSeqRef.current === seq && !ctrl.signal.aborted) {
          setSearching(false);
        }
      }
    }, 180);

    return () => {
      window.clearTimeout(timer);
      if (suggestAbortRef.current) suggestAbortRef.current.abort();
    };
  }, [query, retryNonce, serviceState]);

  async function pickSuggestion(item: MapSuggestion) {
    setOpenDropdown(false);
    setResolving(true);
    clearError();
    const seq = ++resolveSeqRef.current;
    try {
      const cachedPlace = readBoundedMapCache(mapPlaceCache, item.ref_id);
      const place =
        cachedPlace ??
        (await sfFetch<MapPlaceDetail>(
          `maps/place?ref_id=${encodeURIComponent(item.ref_id)}`,
        ));
      if (!cachedPlace) {
        writeBoundedMapCache(mapPlaceCache, item.ref_id, place);
      }
      if (resolveSeqRef.current !== seq) return;
      lastFailedSuggestionRef.current = null;
      const sel: VerifiedAddressSelection = {
        ref_id: place.ref_id ?? item.ref_id,
        display: place.display || item.display,
        street_address: buildStreetPart(place),
        ward_name: place.ward || "",
        district_name: place.district || "",
        city_name: place.city || "Thành phố Hà Nội",
        latitude: place.lat,
        longitude: place.lng,
        geo_verification_status: "VERIFIED",
        delivery_note: deliveryNote.trim(),
      };
      skipNextSuggestRef.current = true;
      setQuery(sel.display);
      setVerified(sel);
      onSelectVerified(sel);
    } catch (e) {
      if (resolveSeqRef.current !== seq) return;
      lastFailedSuggestionRef.current = item;
      failWith(e, "PLACE");
    } finally {
      if (resolveSeqRef.current === seq) setResolving(false);
    }
  }

  async function resolveCoordinates(lat: number, lng: number, statusMode: "GPS_PINNED" | "PIN_ADJUSTED" = "GPS_PINNED") {
    setLocating(true);
    clearError();
    lastCoordsRef.current = { lat, lng, mode: statusMode };
    const seq = ++resolveSeqRef.current;
    try {
      const place = await sfFetch<MapPlaceDetail>(
        `maps/reverse?lat=${encodeURIComponent(String(lat))}&lng=${encodeURIComponent(String(lng))}`,
      );
      if (resolveSeqRef.current !== seq) return;
      const sel: VerifiedAddressSelection = {
        ref_id: place.ref_id ?? null,
        display: place.display || `${lat.toFixed(5)}, ${lng.toFixed(5)}`,
        street_address: buildStreetPart(place),
        ward_name: place.ward || "",
        district_name: place.district || "",
        city_name: place.city || "Thành phố Hà Nội",
        latitude: lat,
        longitude: lng,
        geo_verification_status: statusMode,
        delivery_note: deliveryNote.trim(),
      };
      skipNextSuggestRef.current = true;
      setQuery(sel.display);
      setVerified(sel);
      setOpenDropdown(false);
      onSelectVerified(sel);
    } catch (e) {
      if (resolveSeqRef.current !== seq) return;
      failWith(e, "REVERSE");
    } finally {
      if (resolveSeqRef.current === seq) setLocating(false);
    }
  }

  function retryLastStep() {
    if (errorStep === "PLACE" && lastFailedSuggestionRef.current) {
      void pickSuggestion(lastFailedSuggestionRef.current);
      return;
    }
    if (errorStep === "REVERSE" && lastCoordsRef.current) {
      void resolveCoordinates(
        lastCoordsRef.current.lat,
        lastCoordsRef.current.lng,
        lastCoordsRef.current.mode,
      );
      return;
    }
    clearError();
    if (query.trim().length >= 3) {
      skipNextSuggestRef.current = false;
      setRetryNonce((n) => n + 1);
    }
  }

  function handleUseCurrentLocation() {
    if (serviceState !== "ready") return;
    if (typeof navigator === "undefined" || !navigator.geolocation) {
      setError("Trình duyệt không hỗ trợ lấy vị trí hiện tại. Bạn có thể nhập địa chỉ hoặc chọn trên bản đồ.");
      setErrorStep(null);
      setErrorRetryable(false);
      return;
    }
    setLocating(true);
    clearError();
    navigator.geolocation.getCurrentPosition(
      (pos) => {
        void resolveCoordinates(pos.coords.latitude, pos.coords.longitude, "GPS_PINNED");
      },
      (geoErr) => {
        setLocating(false);
        setErrorStep(null);
        setErrorRetryable(false);
        if (geoErr.code === geoErr.PERMISSION_DENIED) {
          setError("Bạn đã từ chối quyền vị trí. Vui lòng nhập địa chỉ hoặc chọn ghim trên bản đồ.");
        } else if (geoErr.code === geoErr.TIMEOUT) {
          setError("Hết thời gian chờ tín hiệu vị trí. Bạn có thể bấm lại hoặc nhập địa chỉ.");
        } else {
          setError("Không thể xác định vị trí thiết bị. Vui lòng nhập địa chỉ hoặc chọn trên bản đồ.");
        }
      },
      { enableHighAccuracy: true, timeout: 10000, maximumAge: 60000 },
    );
  }

  function handleKeyDown(e: React.KeyboardEvent<HTMLInputElement>) {
    if (!openDropdown || suggestions.length === 0) {
      if (e.key === "Escape") setOpenDropdown(false);
      return;
    }
    if (e.key === "ArrowDown") {
      e.preventDefault();
      setHighlightIdx((i) => (i + 1) % suggestions.length);
    } else if (e.key === "ArrowUp") {
      e.preventDefault();
      setHighlightIdx((i) => (i <= 0 ? suggestions.length - 1 : i - 1));
    } else if (e.key === "Enter") {
      e.preventDefault();
      const target = highlightIdx >= 0 ? suggestions[highlightIdx] : suggestions[0];
      if (target) void pickSuggestion(target);
    } else if (e.key === "Escape") {
      setOpenDropdown(false);
    }
  }

  return (
    <div ref={wrapRef} className="space-y-3">
      <div className="flex flex-col gap-2 sm:flex-row sm:items-end">
        <div className="relative flex-1">
          <label htmlFor={inputId} className="block text-xs font-semibold text-[#0E2419]">
            {label}
          </label>
          <div className="relative mt-1.5">
            <Search
              className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-[#5D7367]"
              aria-hidden="true"
            />
            <input
              id={inputId}
              type="text"
              autoFocus={autoFocusInput}
              role="combobox"
              aria-expanded={openDropdown}
              aria-controls={listboxId}
              aria-autocomplete="list"
              value={query}
              onChange={(e) => {
                const nextVal = e.target.value;
                setQuery(nextVal);
                if (nextVal.trim().length < 2) {
                  setSuggestions([]);
                  setOpenDropdown(false);
                  setSearching(false);
                }
                if (verified) {
                  setVerified(null);
                  onClearVerified?.();
                }
              }}
              onFocus={() => {
                if (suggestions.length > 0 && !verified) setOpenDropdown(true);
              }}
              onKeyDown={handleKeyDown}
              placeholder={placeholder}
              className="min-h-[44px] w-full rounded-xl border border-[#C7DDD0] bg-white pl-9 pr-10 text-base text-[#0E2419] placeholder:text-[#8BA396] focus:border-[#15803D] focus:outline-none sm:text-sm"
            />
            {(searching || resolving) ? (
              <RefreshCw
                className="absolute right-3 top-1/2 h-4 w-4 -translate-y-1/2 animate-spin text-[#15803D]"
                aria-hidden="true"
              />
            ) : null}
          </div>

          {openDropdown && suggestions.length > 0 ? (
            <ul
              id={listboxId}
              role="listbox"
              className="absolute left-0 right-0 z-30 mt-1 max-h-64 overflow-y-auto rounded-xl border border-[#C7DDD0] bg-white py-1 shadow-lg"
            >
              {suggestions.map((s, idx) => {
                const est = estimateNearestStorePreview(s.lat, s.lng, stores);
                return (
                  <li key={s.ref_id} role="option" aria-selected={idx === highlightIdx}>
                    <button
                      type="button"
                      onClick={() => void pickSuggestion(s)}
                      className={`flex w-full items-start justify-between gap-2.5 px-3.5 py-2.5 text-left text-xs transition ${
                        idx === highlightIdx ? "bg-[#E9F7EE] text-[#0B5329]" : "text-[#0E2419] hover:bg-[#F7FAF8]"
                      }`}
                    >
                      <div className="flex min-w-0 items-start gap-2">
                        <MapPin className="mt-0.5 h-3.5 w-3.5 shrink-0 text-[#15803D]" aria-hidden="true" />
                        <span className="min-w-0">
                          <span className="block font-semibold">{s.name || s.display}</span>
                          {s.address ? (
                            <span className="block truncate text-[11px] text-[#5D7367]">{s.address}</span>
                          ) : null}
                        </span>
                      </div>
                      {est ? (
                        <span className="shrink-0 rounded-full bg-[#E9F7EE] px-2 py-0.5 text-[10px] font-bold text-[#15803D] tabular-nums">
                          {est.distanceKm.toFixed(1)} km · {est.estFeeVnd === 0 ? "Miễn phí" : `+${est.estFeeVnd.toLocaleString("vi-VN")} ₫`}
                        </span>
                      ) : null}
                    </button>
                  </li>
                );
              })}
            </ul>
          ) : null}
        </div>

        {!hideCurrentLocationButton || (allowInlineMapPin && mapConfig?.map_enabled) ? (
          <div className="flex flex-wrap gap-2">
            {!hideCurrentLocationButton ? (
              <button
                type="button"
                data-testid="btn-use-current-location"
                disabled={locating || serviceState !== "ready"}
                onClick={handleUseCurrentLocation}
                className="inline-flex min-h-[44px] flex-1 shrink-0 items-center justify-center gap-2 rounded-xl border border-[#15803D] bg-[#E9F7EE] px-4 text-xs font-bold text-[#0B5329] transition hover:bg-[#DCFCE7] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#15803D] focus-visible:ring-offset-1 disabled:cursor-not-allowed disabled:opacity-50 sm:flex-none"
              >
                <LocateFixed className={`h-4 w-4 ${locating ? "animate-pulse" : ""}`} aria-hidden="true" />
                {locating ? "Đang xác định…" : "Dùng vị trí hiện tại"}
              </button>
            ) : null}

            {allowInlineMapPin && mapConfig?.map_enabled ? (
              <button
                type="button"
                data-testid="btn-toggle-inline-map-pin"
                aria-expanded={showInlineMap}
                onClick={() => setShowInlineMap((v) => !v)}
                className={`inline-flex min-h-[44px] shrink-0 items-center justify-center gap-1.5 rounded-xl border px-3.5 text-xs font-semibold transition focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#15803D] ${
                  showInlineMap
                    ? "border-[#15803D] bg-[#15803D] text-white"
                    : "border-[#C7DDD0] bg-white text-[#0E2419] hover:border-[#15803D] hover:bg-[#F7FAF8]"
                }`}
              >
                <MapIcon className="h-4 w-4" aria-hidden="true" />
                {showInlineMap ? "Ẩn bản đồ" : "Chọn trên bản đồ"}
              </button>
            ) : null}
          </div>
        ) : null}
      </div>

      {allowInlineMapPin && showInlineMap && mapConfig?.map_enabled ? (
        <div className="space-y-1.5">
          <StoreMapCanvas
            mapConfig={mapConfig}
            stores={stores}
            userLocation={
              activeVerified
                ? {
                    latitude: activeVerified.latitude,
                    longitude: activeVerified.longitude,
                    label: activeVerified.display,
                  }
                : null
            }
            onPickLocation={(lat, lng) => void resolveCoordinates(lat, lng, "PIN_ADJUSTED")}
            className="h-[260px] w-full"
          />
          <p className="text-[11px] text-[#5D7367]">
            Chạm vào vị trí nhà trên bản đồ hoặc kéo ghim xanh để chỉnh chính xác vị trí nhận hàng.
          </p>
        </div>
      ) : null}

      {serviceState === "unavailable" || serviceState === "config_error" ? (
        <div
          role="status"
          data-testid="address-lookup-unavailable"
          className="space-y-2 rounded-xl border border-[#FDE68A] bg-[#FFFBEB] px-3.5 py-2.5 text-xs text-[#92400E]"
        >
          <p className="flex items-start gap-1.5 font-medium">
            <Info className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
            <span>{serviceMessage}</span>
          </p>
          <div className="flex flex-wrap gap-2">
            <button
              type="button"
              onClick={() => void checkService(true)}
              className="inline-flex min-h-[36px] items-center gap-1.5 rounded-lg bg-white px-3 text-[11px] font-semibold text-[#92400E] shadow-xs focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#B45309]"
            >
              <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />
              Kiểm tra lại
            </button>
            {onSwitchToPickup ? (
              <button
                type="button"
                onClick={onSwitchToPickup}
                className="inline-flex min-h-[36px] items-center rounded-lg border border-[#B7E4C7] bg-white px-3 text-[11px] font-semibold text-[#15803D] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#15803D]"
              >
                Chọn nhận tại cửa hàng (0 ₫)
              </button>
            ) : null}
          </div>
        </div>
      ) : serviceState === "checking" ? (
        <p className="text-[11px] text-[#5D7367]">Đang kết nối dịch vụ bản đồ…</p>
      ) : null}

      {!hideDeliveryNote ? (
        <label className="block text-xs font-medium text-[#3E5649]">
          Ghi chú địa chỉ (tầng, tòa nhà, cổng...)
          <input
            type="text"
            value={deliveryNote}
            onChange={(e) => {
              const nextNote = e.target.value;
              setDeliveryNote(nextNote);
              if (verified) {
                const updated = { ...verified, delivery_note: nextNote.trim() };
                setVerified(updated);
                onSelectVerified(updated);
              }
            }}
            placeholder="Ví dụ: Tầng 4, căn 402 hoặc gọi khi tới cổng"
            className="mt-1 min-h-[40px] w-full rounded-xl border border-[#C7DDD0] bg-white px-3 text-base text-[#0E2419] focus:border-[#15803D] focus:outline-none sm:text-xs"
          />
        </label>
      ) : null}

      {activeVerified ? (
        <div
          data-testid="verified-address-banner"
          className="flex items-start gap-2 rounded-xl border border-[#B7E4C7] bg-[#E9F7EE] px-3.5 py-2.5 text-xs text-[#0B5329]"
        >
          <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-[#15803D]" aria-hidden="true" />
          <div className="min-w-0 flex-1">
            <p className="font-bold">
              {activeVerified.geo_verification_status === "GPS_PINNED"
                ? "Đã lấy vị trí hiện tại"
                : activeVerified.geo_verification_status === "PIN_ADJUSTED"
                  ? "Đã chọn vị trí trên bản đồ"
                  : "Đã xác minh địa chỉ trên bản đồ"}
            </p>
            <p className="mt-0.5 text-[#3E5649]">{activeVerified.display}</p>
            {(() => {
              const est = estimateNearestStorePreview(activeVerified.latitude, activeVerified.longitude, stores);
              if (!est) return null;
              return (
                <p className="mt-1 inline-flex flex-wrap items-center gap-1.5 rounded-lg bg-white/80 px-2.5 py-1 text-[11px] font-semibold text-[#0B5329] tabular-nums">
                  <span>Cách {est.storeName} khoảng {est.distanceKm.toFixed(2)} km</span>
                  <span>·</span>
                  <span>Phí giao dự kiến: {est.estFeeVnd === 0 ? `Miễn phí (≤ ${est.freeRadiusKm} km)` : `${est.estFeeVnd.toLocaleString("vi-VN")} ₫`}</span>
                </p>
              );
            })()}
          </div>
        </div>
      ) : serviceState === "ready" && query.trim().length >= 2 && !searching && !resolving && !error ? (
        <p className="text-[11px] text-[#5D7367]">
          Chọn một gợi ý{allowInlineMapPin ? " hoặc chạm trên bản đồ" : ""} để tính phí giao hàng.
        </p>
      ) : null}

      {error && serviceState === "ready" ? (
        <div
          role="alert"
          className="space-y-2 rounded-xl border border-[#FECACA] bg-[#FEF2F2] px-3.5 py-2.5 text-xs text-[#B91C1C]"
        >
          <p className="flex items-start gap-1.5 font-medium">
            <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
            <span>{error}</span>
          </p>
          <div className="flex flex-wrap gap-2">
            {errorRetryable ? (
              <button
                type="button"
                onClick={retryLastStep}
                className="inline-flex min-h-[36px] items-center gap-1.5 rounded-lg bg-white px-3 text-[11px] font-semibold text-[#B91C1C] shadow-xs focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#B91C1C]"
              >
                <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />
                Thử lại
              </button>
            ) : null}
            {onSwitchToPickup ? (
              <button
                type="button"
                onClick={onSwitchToPickup}
                className="inline-flex min-h-[36px] items-center rounded-lg border border-[#B7E4C7] bg-white px-3 text-[11px] font-semibold text-[#15803D] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#15803D]"
              >
                Chọn nhận tại cửa hàng (0 ₫)
              </button>
            ) : null}
          </div>
        </div>
      ) : null}
    </div>
  );
}
