"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import {
  Check,
  ChevronDown,
  Home,
  Loader2,
  LocateFixed,
  MapPin,
  Navigation,
  PencilLine,
  RefreshCw,
} from "lucide-react";
import {
  StorefrontApiError,
  sfFetch,
  type MapPlaceDetail,
  type NearestStoresResponse,
} from "@/lib/api";
import {
  addressRowToDeliveryLocation,
  buildShortAddressLabel,
  decideNearestAction,
  describeScanSourceVi,
  formatCoordsFallbackVi,
  formatDistanceVi,
  haversineKm,
  sortStoresByDistance,
  type ActiveScanLocation,
  type CustomerAddressSummary,
  type DeliveryLocationContext,
  type ScanLocationSourceKind,
} from "@/lib/delivery-location";
import type { VerifiedAddressSelection } from "./address-picker";
import {
  BranchLocationModal,
  type BranchLocationModalStep,
} from "./branch-location-modal";
import { useStorefront } from "./storefront-provider";

export function BranchSelector({
  variant = "desktop",
  className = "",
}: {
  variant?: "desktop" | "tablet" | "mobile";
  className?: string;
}) {
  const {
    stores,
    selectedLocationId,
    selectedStore,
    setSelectedLocationId,
    savedAddresses,
    deliveryAddress,
    setManualDeliveryAddress,
    scanLocation,
    distanceKmByStoreId,
    setScanResult,
    showToast,
  } = useStorefront();

  const [open, setOpen] = useState(false);
  const [locating, setLocating] = useState(false);
  const [locatingMode, setLocatingMode] = useState<ScanLocationSourceKind | null>(null);
  const [modalOpen, setModalOpen] = useState(false);
  const [modalStep, setModalStep] = useState<BranchLocationModalStep>("ask-gps");
  const [canGoBackToAsk, setCanGoBackToAsk] = useState(false);
  const [gpsError, setGpsError] = useState<string | null>(null);
  const rootRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    if (!open) return;
    function onOutside(e: MouseEvent) {
      if (modalOpen) return;
      if (rootRef.current && !rootRef.current.contains(e.target as Node)) {
        setOpen(false);
      }
    }
    function onEsc(e: KeyboardEvent) {
      if (modalOpen) return;
      if (e.key === "Escape") setOpen(false);
    }
    document.addEventListener("mousedown", onOutside);
    document.addEventListener("keydown", onEsc);
    return () => {
      document.removeEventListener("mousedown", onOutside);
      document.removeEventListener("keydown", onEsc);
    };
  }, [open, modalOpen]);

  const orderedStores = useMemo(
    () => sortStoresByDistance(stores, distanceKmByStoreId),
    [stores, distanceKmByStoreId],
  );

  if (stores.length === 0) return null;

  const pickNearestFallback = (
    lat: number,
    lng: number,
  ): { store: (typeof stores)[number]; km: number } | null => {
    let best: { store: (typeof stores)[number]; km: number } | null = null;
    for (const s of stores) {
      if (typeof s.latitude !== "number" || typeof s.longitude !== "number") continue;
      const km = haversineKm(lat, lng, s.latitude, s.longitude);
      if (!best || km < best.km) best = { store: s, km };
    }
    return best;
  };

  const scanNearestFromCoords = async (params: {
    lat: number;
    lng: number;
    kind: ScanLocationSourceKind;
    display: string;
    shortLabel: string;
    label?: string | null;
  }): Promise<{ ok: boolean; errorMessage?: string }> => {
    const { lat, lng, kind, display, shortLabel, label } = params;
    let chosenId: string | null = null;
    let chosenName: string | null = null;
    let chosenKm: number | null = null;
    const nextDistMap: Record<string, number> = {};

    try {
      const res = await sfFetch<NearestStoresResponse>("stores/nearest", {
        method: "POST",
        body: JSON.stringify({
          latitude: lat,
          longitude: lng,
          cart_items: [],
        }),
      });
      for (const st of res.stores ?? []) {
        if (typeof st.distance_km === "number") {
          nextDistMap[st.location_id] = st.distance_km;
        }
      }
      const bestId = res.nearest_store_id ?? res.stores?.[0]?.location_id ?? null;
      if (bestId) {
        const matched =
          res.stores.find((s) => s.location_id === bestId) ??
          stores.find((s) => s.location_id === bestId);
        chosenId = bestId;
        chosenName = matched?.location_name ?? null;
        chosenKm = nextDistMap[bestId] ?? null;
      }
    } catch (err) {
      if (err instanceof StorefrontApiError && err.code === "MAP_INVALID_COORDINATES") {
        return {
          ok: false,
          errorMessage:
            err.message ||
            "Vị trí hiện tại nằm ngoài khu vực hỗ trợ. Bạn vui lòng nhập địa chỉ nhận hàng tại Hà Nội.",
        };
      }
      // Graceful local Haversine fallback when server geo call is temporarily unavailable
      for (const s of stores) {
        if (typeof s.latitude === "number" && typeof s.longitude === "number") {
          nextDistMap[s.location_id] = haversineKm(lat, lng, s.latitude, s.longitude);
        }
      }
      const fb = pickNearestFallback(lat, lng);
      if (fb) {
        chosenId = fb.store.location_id;
        chosenName = fb.store.location_name;
        chosenKm = fb.km;
      }
    }

    if (!chosenId) {
      return {
        ok: false,
        errorMessage: "Chưa xác định được cơ sở gần nhất. Bạn chọn cơ sở trong danh sách nhé.",
      };
    }

    const nextScan: ActiveScanLocation = {
      kind,
      display,
      shortLabel,
      label: label ?? null,
      latitude: lat,
      longitude: lng,
      nearestStoreId: chosenId,
      scannedAt: new Date().toISOString(),
    };

    setScanResult(nextScan, nextDistMap);
    setSelectedLocationId(chosenId);

    const distLabel = formatDistanceVi(chosenKm);
    const displayName =
      chosenName ?? stores.find((s) => s.location_id === chosenId)?.location_name ?? "gần nhất";
    const originCopy = describeScanSourceVi(nextScan).toastOriginLabel;
    showToast(
      distLabel
        ? `Đã chọn ${displayName} (${distLabel}) — quét theo ${originCopy}.`
        : `Đã chọn ${displayName} — quét theo ${originCopy}.`,
      "success",
    );
    return { ok: true };
  };

  const scanByDeliveryAddress = async (target: DeliveryLocationContext) => {
    if (locating) return;
    setLocating(true);
    setLocatingMode("DELIVERY_ADDRESS");
    try {
      const result = await scanNearestFromCoords({
        lat: target.latitude,
        lng: target.longitude,
        kind: "DELIVERY_ADDRESS",
        display: target.display,
        shortLabel: target.shortLabel,
        label: target.label ?? null,
      });
      if (!result.ok && result.errorMessage) {
        showToast(result.errorMessage, "error");
      }
    } finally {
      setLocating(false);
      setLocatingMode(null);
    }
  };

  const handleFindNearestClick = () => {
    if (locating) return;
    const decision = decideNearestAction(deliveryAddress);
    if (decision.action === "SCAN_DELIVERY_ADDRESS") {
      void scanByDeliveryAddress(decision.target);
      return;
    }
    // No delivery address entered yet -> explicitly ask user before accessing current GPS!
    setGpsError(null);
    setCanGoBackToAsk(false);
    setModalStep("ask-gps");
    setOpen(false);
    setModalOpen(true);
  };

  const openAskGpsModal = () => {
    if (locating) return;
    setGpsError(null);
    setCanGoBackToAsk(false);
    setModalStep("ask-gps");
    setOpen(false);
    setModalOpen(true);
  };

  const openEnterAddressModal = () => {
    if (locating) return;
    setGpsError(null);
    setCanGoBackToAsk(false);
    setModalStep("enter-address");
    setOpen(false);
    setModalOpen(true);
  };

  const handleAcceptGps = () => {
    if (locating) return;
    if (typeof navigator === "undefined" || !("geolocation" in navigator)) {
      setGpsError(
        "Trình duyệt hiện tại không hỗ trợ định vị GPS. Bạn hãy chọn nhập địa chỉ nhận hàng bên dưới nhé.",
      );
      return;
    }

    setGpsError(null);
    setLocating(true);
    setLocatingMode("CURRENT_GPS");

    navigator.geolocation.getCurrentPosition(
      async (pos) => {
        const lat = pos.coords.latitude;
        const lng = pos.coords.longitude;

        // Reverse-geocode GPS point so customer always sees the exact area being scanned!
        let resolvedDisplay = formatCoordsFallbackVi(lat, lng);
        let resolvedShort = formatCoordsFallbackVi(lat, lng);
        try {
          const place = await sfFetch<MapPlaceDetail>(
            `maps/reverse?lat=${encodeURIComponent(String(lat))}&lng=${encodeURIComponent(String(lng))}`,
          );
          if (place?.display?.trim()) {
            resolvedDisplay = place.display.trim();
            resolvedShort = buildShortAddressLabel({
              street_address:
                [place.hs_num, place.street].filter(Boolean).join(" ").trim() ||
                place.street_address ||
                place.name,
              ward_name: place.ward,
              district_name: place.district,
              display: place.display,
            });
          }
        } catch {
          // Keep honest coordinate fallback label if reverse geocode fails
        }

        const result = await scanNearestFromCoords({
          lat,
          lng,
          kind: "CURRENT_GPS",
          display: resolvedDisplay,
          shortLabel: resolvedShort,
        });

        setLocating(false);
        setLocatingMode(null);

        if (result.ok) {
          setModalOpen(false);
          setOpen(true);
        } else {
          setGpsError(
            result.errorMessage ??
              "Không thể quét cơ sở từ vị trí hiện tại. Bạn có thể nhập địa chỉ nhận hàng bên dưới.",
          );
        }
      },
      (err) => {
        setLocating(false);
        setLocatingMode(null);
        if (err.code === err.PERMISSION_DENIED) {
          setGpsError(
            "Bạn chưa cấp quyền vị trí cho trình duyệt. Hãy bật quyền vị trí hoặc bấm \"Không đồng ý, nhập địa chỉ nhận hàng\" bên dưới.",
          );
        } else if (err.code === err.TIMEOUT) {
          setGpsError(
            "Quá thời gian xác định vị trí hiện tại. Bạn có thể thử lại hoặc nhập địa chỉ nhận hàng.",
          );
        } else {
          setGpsError(
            "Không thể lấy vị trí hiện tại từ thiết bị. Bạn hãy nhập địa chỉ nhận hàng để quét chính xác nhé.",
          );
        }
      },
      {
        enableHighAccuracy: false,
        timeout: 9000,
        maximumAge: 60_000,
      },
    );
  };

  const handleConfirmDeliveryAddress = async (sel: VerifiedAddressSelection) => {
    if (locating) return;
    const nextDelivery: DeliveryLocationContext = {
      display: sel.display,
      shortLabel: buildShortAddressLabel({
        street_address: sel.street_address,
        ward_name: sel.ward_name,
        district_name: sel.district_name,
        display: sel.display,
      }),
      street_address: sel.street_address,
      ward_name: sel.ward_name,
      district_name: sel.district_name,
      city_name: sel.city_name || "Thành phố Hà Nội",
      latitude: sel.latitude,
      longitude: sel.longitude,
      source: "MANUAL_INPUT",
      address_id: null,
      label: null,
      ref_id: sel.ref_id,
    };
    setManualDeliveryAddress(nextDelivery, { keepScan: true });
    setLocating(true);
    setLocatingMode("DELIVERY_ADDRESS");
    try {
      const result = await scanNearestFromCoords({
        lat: nextDelivery.latitude,
        lng: nextDelivery.longitude,
        kind: "DELIVERY_ADDRESS",
        display: nextDelivery.display,
        shortLabel: nextDelivery.shortLabel,
      });
      if (result.ok) {
        setModalOpen(false);
        setOpen(true);
      } else if (result.errorMessage) {
        showToast(result.errorMessage, "error");
      }
    } finally {
      setLocating(false);
      setLocatingMode(null);
    }
  };

  const handleSelectSavedAddress = async (addr: CustomerAddressSummary) => {
    const loc = addressRowToDeliveryLocation(addr);
    if (!loc || locating) return;
    setManualDeliveryAddress(loc, { keepScan: true });
    setLocating(true);
    setLocatingMode("DELIVERY_ADDRESS");
    try {
      const result = await scanNearestFromCoords({
        lat: loc.latitude,
        lng: loc.longitude,
        kind: "DELIVERY_ADDRESS",
        display: loc.display,
        shortLabel: loc.shortLabel,
        label: loc.label ?? null,
      });
      if (result.ok) {
        setModalOpen(false);
        setOpen(true);
      } else if (result.errorMessage) {
        showToast(result.errorMessage, "error");
      }
    } finally {
      setLocating(false);
      setLocatingMode(null);
    }
  };

  const activeLabel = selectedStore?.location_name ?? stores[0]?.location_name ?? "Chọn cơ sở";
  const activeDist = selectedLocationId ? formatDistanceVi(distanceKmByStoreId[selectedLocationId]) : null;
  const scanCopy = scanLocation ? describeScanSourceVi(scanLocation) : null;
  const hasDistances = Object.keys(distanceKmByStoreId).length > 0;
  const isGpsScanActive = scanLocation?.kind === "CURRENT_GPS";

  const triggerTitle = scanCopy
    ? `${activeLabel}${activeDist ? ` (${activeDist})` : ""} · ${scanCopy.badgeLabel}: ${scanCopy.detailText}`
    : deliveryAddress
      ? `${activeLabel} · Địa chỉ nhận hàng: ${deliveryAddress.display}`
      : `Chọn cơ sở bán hàng (${activeLabel})`;

  const triggerCls =
    variant === "mobile"
      ? "flex min-w-0 w-full items-center justify-between gap-1.5 rounded-full border border-[#E3EDE7] bg-[#F7FAF8] px-2.5 py-1.5 text-xs font-semibold text-[#0E2419] transition hover:border-[#A7DCBA] focus:outline-none focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#15803D]/35"
      : variant === "tablet"
        ? "inline-flex h-8 max-w-[195px] items-center gap-1.5 rounded-full border border-transparent bg-transparent px-2 text-xs font-semibold text-[#0E2419] transition hover:border-[#D5E8DC] hover:bg-[#F2F8F4] focus:outline-none focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#15803D]/35"
        : "inline-flex h-9 max-w-[248px] items-center gap-1.5 rounded-full border border-[#D5E8DC] bg-[#F2F8F4] px-3 text-xs font-semibold text-[#0E2419] transition hover:border-[#86EFAC] hover:bg-[#EAF6EE] focus:outline-none focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#15803D]/35";

  const dropdownAlignCls =
    variant === "mobile"
      ? "left-0 mt-1.5 w-[calc(100vw-2rem)] max-w-[380px]"
      : "right-0 mt-2 w-[348px]";

  const nearestSubtitle = locating
    ? locatingMode === "DELIVERY_ADDRESS" && deliveryAddress
      ? `Đang quét gần ${deliveryAddress.shortLabel}…`
      : "Đang định vị vị trí hiện tại (GPS)…"
    : deliveryAddress
      ? "Quét theo địa chỉ nhận hàng đã nhập"
      : "Dùng vị trí hiện tại hoặc nhập địa chỉ giao";

  return (
    <div ref={rootRef} className={`relative ${className}`}>
      <button
        type="button"
        title={triggerTitle}
        data-testid={`sf-branch-selector-${variant}`}
        aria-haspopup="listbox"
        aria-expanded={open}
        aria-label={`Chọn chi nhánh nhận hàng, đang chọn ${activeLabel}${scanCopy ? `, ${scanCopy.badgeLabel}` : ""}`}
        onClick={() => setOpen((v) => !v)}
        className={triggerCls}
      >
        <span className="flex min-w-0 items-center gap-1.5">
          {locating ? (
            <Loader2 className="h-3.5 w-3.5 shrink-0 animate-spin text-[#15803D]" aria-hidden="true" />
          ) : isGpsScanActive ? (
            <LocateFixed className="h-3.5 w-3.5 shrink-0 text-[#0F766E] dark:text-teal-300" aria-hidden="true" />
          ) : (
            <MapPin className="h-3.5 w-3.5 shrink-0 text-[#15803D]" aria-hidden="true" />
          )}
          <span className="truncate">{locating ? "Đang quét gần nhất…" : activeLabel}</span>
          {activeDist && !locating ? (
            <span
              className={`shrink-0 text-[10.5px] font-semibold tabular-nums ${
                isGpsScanActive
                  ? "text-[#0F766E] dark:text-teal-300"
                  : "text-[#15803D] dark:text-[#4ADE80]"
              }`}
            >
              ({activeDist})
            </span>
          ) : null}
        </span>
        <ChevronDown
          className={`h-3.5 w-3.5 shrink-0 text-[#4D6357] transition-transform duration-150 ${
            open ? "rotate-180" : ""
          }`}
          aria-hidden="true"
        />
      </button>

      {open ? (
        <div
          role="listbox"
          aria-label="Danh sách cơ sở bán hàng"
          data-testid="sf-branch-dropdown"
          className={`absolute z-50 overflow-hidden rounded-2xl border border-[#D4E7DC] bg-white p-2 shadow-[0_20px_48px_-14px_rgba(11,83,41,0.28)] dark:border-[#24382D] dark:bg-[#121B16] ${dropdownAlignCls}`}
        >
          {/* 1. Featured Nearest-Me Action */}
          <button
            type="button"
            disabled={locating}
            data-testid="sf-branch-nearest-btn"
            onClick={handleFindNearestClick}
            className="flex w-full items-center gap-2.5 rounded-xl border border-[#CBEBD6] bg-[#ECFDF5] px-3 py-2.5 text-left text-xs font-bold text-[#0B5329] transition hover:border-[#86EFAC] hover:bg-[#DCFCE7] active:scale-[0.99] focus:outline-none focus-visible:ring-2 focus-visible:ring-[#15803D] disabled:opacity-65 dark:border-emerald-800/60 dark:bg-emerald-950/45 dark:text-emerald-200 dark:hover:bg-emerald-950/70"
          >
            <span className="flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-[#15803D] text-white shadow-2xs">
              {locating ? (
                <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
              ) : (
                <LocateFixed className="h-4 w-4" aria-hidden="true" />
              )}
            </span>
            <span className="min-w-0 flex-1">
              <span className="flex items-center justify-between gap-2 leading-tight">
                <span className="text-[13px] font-extrabold">
                  {locating ? "Đang quét cơ sở gần nhất…" : "Gần tôi nhất"}
                </span>
                {deliveryAddress && !locating ? (
                  <span className="shrink-0 rounded-full bg-[#15803D] px-2 py-0.5 text-[10px] font-bold text-white">
                    Quét ngay
                  </span>
                ) : null}
              </span>
              <span className="mt-0.5 block text-[11px] font-medium leading-snug text-[#3E5649] dark:text-[#BDD0C5]">
                {nearestSubtitle}
              </span>
            </span>
          </button>

          {/* 2. Transparent Location Source Card — Always makes crystal clear WHICH location is used */}
          <div data-testid="sf-branch-scan-source" className="mt-2">
            {scanLocation && scanCopy ? (
              <div
                className={`rounded-xl border px-3 py-2.5 text-xs ${
                  scanLocation.kind === "DELIVERY_ADDRESS"
                    ? "border-[#B7E4C7] bg-[#F3FBF6] dark:border-emerald-800/60 dark:bg-emerald-950/30"
                    : "border-[#99F6E4] bg-[#F0FDFA] dark:border-teal-800/60 dark:bg-teal-950/35"
                }`}
              >
                <div className="flex items-center justify-between gap-2">
                  <span
                    data-testid="sf-branch-scan-source-badge"
                    className={`inline-flex items-center gap-1.5 text-[11px] font-bold ${
                      scanLocation.kind === "DELIVERY_ADDRESS"
                        ? "text-[#0B5329] dark:text-emerald-300"
                        : "text-[#0F766E] dark:text-teal-300"
                    }`}
                  >
                    <span
                      aria-hidden="true"
                      className={`h-2 w-2 shrink-0 rounded-full ${
                        scanLocation.kind === "DELIVERY_ADDRESS" ? "bg-[#15803D]" : "bg-[#0D9488]"
                      }`}
                    />
                    {scanCopy.badgeLabel}
                  </span>
                  <button
                    type="button"
                    data-testid="sf-branch-change-address-btn"
                    onClick={openEnterAddressModal}
                    className="inline-flex shrink-0 items-center gap-1 rounded-md px-1.5 py-0.5 text-[11px] font-bold text-[#15803D] transition hover:bg-white/80 hover:underline dark:text-[#4ADE80] dark:hover:bg-white/10"
                  >
                    <PencilLine className="h-3 w-3" aria-hidden="true" />
                    {deliveryAddress ? "Đổi địa chỉ" : "Nhập địa chỉ"}
                  </button>
                </div>

                <p
                  data-testid="sf-branch-scan-source-address"
                  title={scanCopy.detailText}
                  className="mt-1 line-clamp-2 text-[11.5px] font-semibold leading-snug text-[#0E2419] dark:text-[#F1F7F4]"
                >
                  {scanCopy.detailText}
                </p>

                <div className="mt-2 flex flex-wrap items-center gap-2 border-t border-black/5 pt-1.5 text-[10.5px] dark:border-white/10">
                  {scanLocation.kind === "DELIVERY_ADDRESS" ? (
                    <button
                      type="button"
                      data-testid="sf-branch-switch-to-gps-btn"
                      onClick={openAskGpsModal}
                      className="inline-flex items-center gap-1 font-semibold text-[#0F766E] hover:underline dark:text-teal-300"
                    >
                      <Navigation className="h-3 w-3" aria-hidden="true" />
                      Chuyển sang vị trí hiện tại (GPS)
                    </button>
                  ) : (
                    <>
                      <button
                        type="button"
                        disabled={locating}
                        onClick={() => {
                          if (deliveryAddress) {
                            void scanByDeliveryAddress(deliveryAddress);
                          } else {
                            openEnterAddressModal();
                          }
                        }}
                        className="inline-flex items-center gap-1 font-semibold text-[#15803D] hover:underline disabled:opacity-50 dark:text-[#4ADE80]"
                      >
                        <Home className="h-3 w-3" aria-hidden="true" />
                        {deliveryAddress ? "Quét theo địa chỉ nhận hàng" : "Nhập địa chỉ nhận hàng"}
                      </button>
                      <span className="text-[#94A89C]" aria-hidden="true">·</span>
                      <button
                        type="button"
                        disabled={locating}
                        onClick={openAskGpsModal}
                        className="inline-flex items-center gap-1 font-semibold text-[#0F766E] hover:underline disabled:opacity-50 dark:text-teal-300"
                      >
                        <RefreshCw className="h-3 w-3" aria-hidden="true" />
                        Quét lại GPS
                      </button>
                    </>
                  )}
                </div>
              </div>
            ) : deliveryAddress ? (
              <div className="rounded-xl border border-[#DCECE2] bg-[#F7FAF8] px-3 py-2.5 text-xs dark:border-[#24382D] dark:bg-[#17231D]">
                <div className="flex items-center justify-between gap-2">
                  <span
                    data-testid="sf-branch-scan-source-badge"
                    className="inline-flex items-center gap-1.5 text-[11px] font-bold text-[#0B5329] dark:text-emerald-300"
                  >
                    <Home className="h-3.5 w-3.5 text-[#15803D] dark:text-[#4ADE80]" aria-hidden="true" />
                    Địa chỉ nhận hàng đã nhập
                  </span>
                  <button
                    type="button"
                    data-testid="sf-branch-change-address-btn"
                    onClick={openEnterAddressModal}
                    className="inline-flex shrink-0 items-center gap-1 rounded-md px-1.5 py-0.5 text-[11px] font-bold text-[#15803D] transition hover:bg-white hover:underline dark:text-[#4ADE80]"
                  >
                    <PencilLine className="h-3 w-3" aria-hidden="true" />
                    Đổi địa chỉ
                  </button>
                </div>
                <p
                  data-testid="sf-branch-scan-source-address"
                  title={deliveryAddress.display}
                  className="mt-1 line-clamp-2 text-[11.5px] font-semibold leading-snug text-[#0E2419] dark:text-[#F1F7F4]"
                >
                  {deliveryAddress.label ? `${deliveryAddress.label} · ` : ""}
                  {deliveryAddress.display}
                </p>
                <p className="mt-1 text-[10.5px] text-[#5D7367] dark:text-[#9BB4A6]">
                  Bấm <strong>Gần tôi nhất</strong> ở trên để quét cơ sở gần địa chỉ này.
                </p>
              </div>
            ) : (
              <div className="flex items-center justify-between gap-2.5 rounded-xl border border-dashed border-[#CBE0D3] bg-[#F7FAF8] px-3 py-2 text-xs dark:border-[#2A4035] dark:bg-[#17231D]">
                <div className="min-w-0">
                  <p
                    data-testid="sf-branch-scan-source-badge"
                    className="text-[11px] font-bold text-[#3E5649] dark:text-[#C5D8CD]"
                  >
                    Chưa nhập địa chỉ nhận hàng
                  </p>
                  <p className="mt-0.5 text-[10.5px] text-[#5D7367] dark:text-[#9BB4A6]">
                    Chưa có vị trí quét khoảng cách
                  </p>
                </div>
                <button
                  type="button"
                  data-testid="sf-branch-enter-address-btn"
                  onClick={openEnterAddressModal}
                  className="inline-flex shrink-0 items-center gap-1 rounded-lg border border-[#B7E4C7] bg-white px-2.5 py-1.5 text-[11px] font-bold text-[#15803D] transition hover:border-[#15803D] hover:bg-[#E9F7EE] dark:border-emerald-800/60 dark:bg-[#121B16] dark:text-[#4ADE80]"
                >
                  <MapPin className="h-3 w-3" aria-hidden="true" />
                  Nhập địa chỉ
                </button>
              </div>
            )}
          </div>

          {/* 3. Branch list header with explicit distance reference */}
          <div className="mt-2.5 flex items-center justify-between gap-2 border-t border-[#EDF4EF] px-1.5 pt-2 text-[10.5px] dark:border-[#1E3127]">
            <span className="font-bold text-[#5D7367] dark:text-[#9BB4A6]">
              Danh sách cơ sở ({orderedStores.length})
            </span>
            {hasDistances && scanCopy ? (
              <span
                data-testid="sf-branch-distance-basis"
                className={`font-semibold ${
                  isGpsScanActive
                    ? "text-[#0F766E] dark:text-teal-300"
                    : "text-[#15803D] dark:text-[#4ADE80]"
                }`}
              >
                {scanCopy.distanceCaption}
              </span>
            ) : null}
          </div>

          {/* 4. Branch options */}
          <div className="mt-1 max-h-[252px] space-y-0.5 overflow-y-auto pr-0.5">
            {orderedStores.map((s) => {
              const isSelected = s.location_id === selectedLocationId;
              const isNearest = hasDistances && scanLocation?.nearestStoreId === s.location_id;
              const distLabel = formatDistanceVi(distanceKmByStoreId[s.location_id]);
              const subAddress = s.ward_name || s.district_name || s.address_line || "";
              return (
                <button
                  key={s.location_id}
                  type="button"
                  role="option"
                  aria-selected={isSelected}
                  data-testid={`sf-branch-option-${s.location_code}`}
                  onClick={() => {
                    setSelectedLocationId(s.location_id);
                    setOpen(false);
                  }}
                  className={`flex w-full items-center justify-between gap-2 rounded-xl px-3 py-2 text-left text-xs transition focus:outline-none focus-visible:ring-2 focus-visible:ring-[#15803D] ${
                    isSelected
                      ? "bg-[#EFF8F2] font-bold text-[#0B5329] dark:bg-emerald-950/45 dark:text-emerald-200"
                      : "font-medium text-[#0E2419] hover:bg-[#F7FAF8] dark:text-[#F1F7F4] dark:hover:bg-[#192620]"
                  }`}
                >
                  <span className="min-w-0 flex-1">
                    <span className="flex items-center gap-1.5">
                      <span className="truncate">{s.location_name}</span>
                      {isNearest ? (
                        <span className="shrink-0 rounded-full bg-[#15803D] px-1.5 py-0.5 text-[9.5px] font-bold leading-none text-white">
                          Gần nhất
                        </span>
                      ) : null}
                    </span>
                    {subAddress ? (
                      <span className="mt-0.5 block truncate text-[10.5px] font-normal text-[#5D7367] dark:text-[#9BB4A6]">
                        {subAddress}
                      </span>
                    ) : null}
                  </span>
                  <span className="flex shrink-0 items-center gap-1.5">
                    {distLabel ? (
                      <span
                        className={`text-[11px] font-bold tabular-nums ${
                          isGpsScanActive
                            ? "text-[#0F766E] dark:text-teal-300"
                            : "text-[#15803D] dark:text-[#4ADE80]"
                        }`}
                      >
                        {distLabel}
                      </span>
                    ) : null}
                    {isSelected ? (
                      <Check className="h-3.5 w-3.5 text-[#15803D] dark:text-[#4ADE80]" aria-hidden="true" />
                    ) : null}
                  </span>
                </button>
              );
            })}
          </div>
        </div>
      ) : null}

      {modalOpen ? (
        <BranchLocationModal
          open={modalOpen}
          step={modalStep}
          canGoBackToAsk={canGoBackToAsk}
          locatingGps={locating && locatingMode === "CURRENT_GPS"}
          scanningAddress={locating && locatingMode === "DELIVERY_ADDRESS"}
          gpsError={gpsError}
          savedAddresses={savedAddresses}
          currentDeliveryAddress={deliveryAddress}
          currentScanLocation={scanLocation}
          onClose={() => {
            if (!locating) {
              setModalOpen(false);
              setGpsError(null);
            }
          }}
          onAcceptGps={handleAcceptGps}
          onDeclineGpsToAddress={() => {
            setGpsError(null);
            setCanGoBackToAsk(true);
            setModalStep("enter-address");
          }}
          onBackToAsk={() => {
            setGpsError(null);
            setCanGoBackToAsk(false);
            setModalStep("ask-gps");
          }}
          onSwitchToAskGps={() => {
            setGpsError(null);
            setCanGoBackToAsk(false);
            setModalStep("ask-gps");
          }}
          onSelectSavedAddress={(addr) => void handleSelectSavedAddress(addr)}
          onConfirmDeliveryAddress={(sel) => void handleConfirmDeliveryAddress(sel)}
        />
      ) : null}
    </div>
  );
}
