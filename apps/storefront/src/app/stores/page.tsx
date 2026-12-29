"use client";

import dynamic from "next/dynamic";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
  AlertCircle,
  CheckCircle2,
  Clock,
  List,
  Map as MapIcon,
  MapPin,
  Navigation,
  Route,
  Store,
  Truck,
} from "lucide-react";
import {
  formatVnd,
  sfFetch,
  type CartView,
  type MapPlaceDetail,
  type MapRouteResponse,
  type MapsConfigResponse,
  type NearestStoreItem,
  type NearestStoresResponse,
} from "@/lib/api";
import { useStorefront } from "@/components/storefront-provider";
import { buildShortAddressLabel } from "@/lib/delivery-location";
import { useMinuteClock } from "@/components/use-minute-clock";
import { estimatePickupReady } from "@/lib/pickup-time";
import {
  AddressPicker,
  loadMapsConfig,
  type VerifiedAddressSelection,
} from "@/components/address-picker";
import { Breadcrumbs } from "@/components/breadcrumbs";

const StoreMapCanvas = dynamic(() => import("@/components/store-map-canvas"), {
  ssr: false,
  loading: () => (
    <div className="flex h-[360px] w-full items-center justify-center rounded-2xl border border-[#E3EDE7] bg-[#F7FAF8] text-xs text-[#5D7367]">
      Đang tải bản đồ…
    </div>
  ),
});

const ROUTE_CACHE_TTL_MS = 60_000;
const routeClientCache = new Map<string, { expiresAt: number; route: MapRouteResponse }>();

export default function StoresPage() {
  const {
    customer,
    stores,
    storesLoading,
    storesError,
    refreshStores,
    selectedLocationId,
    setSelectedLocationId,
    setManualDeliveryAddress,
    setScanResult,
  } = useStorefront();
  const now = useMinuteClock();
  const [mapConfig, setMapConfig] = useState<MapsConfigResponse | null>(null);
  const [verifiedPlace, setVerifiedPlace] = useState<VerifiedAddressSelection | null>(null);
  const [nearestResp, setNearestResp] = useState<NearestStoresResponse | null>(null);
  const [nearestLoading, setNearestLoading] = useState(false);
  const [nearestError, setNearestError] = useState<string | null>(null);
  const [focusedStoreId, setFocusedStoreId] = useState<string>("");
  const [routeResp, setRouteResp] = useState<MapRouteResponse | null>(null);
  const [routeLoading, setRouteLoading] = useState(false);
  const [routeError, setRouteError] = useState<string | null>(null);
  const [mobileView, setMobileView] = useState<"list" | "map">("list");
  const [isDesktopViewport, setIsDesktopViewport] = useState(true);
  const routeAbortRef = useRef<AbortController | null>(null);

  useEffect(() => {
    if (typeof window === "undefined" || typeof window.matchMedia !== "function") return;
    const mq = window.matchMedia("(min-width: 1024px)");
    const sync = () => setIsDesktopViewport(mq.matches);
    sync();
    mq.addEventListener("change", sync);
    return () => mq.removeEventListener("change", sync);
  }, []);

  useEffect(() => {
    let active = true;
    loadMapsConfig()
      .then((cfg) => {
        if (active) setMapConfig(cfg);
      })
      .catch(() => {
        if (active) {
          setMapConfig({
            map_enabled: false,
            autocomplete_enabled: false,
            provider: "OPENFREEMAP_OSM",
            style_url: null,
            default_center_lng_lat: [105.819454, 21.028511],
            default_zoom: 12,
            unavailable_reason_vi: "Không thể tải cấu hình bản đồ lúc này.",
          });
        }
      });
    return () => {
      active = false;
      if (routeAbortRef.current) routeAbortRef.current.abort();
    };
  }, []);

  const effectiveFocusedId = focusedStoreId || selectedLocationId || stores[0]?.location_id || "";

  const handleVerifiedAddress = useCallback(
    async (sel: VerifiedAddressSelection) => {
      setVerifiedPlace(sel);
      setRouteResp(null);
      setRouteError(null);
      setNearestLoading(true);
      setNearestError(null);
      try {
        let cartItems: { sku: string; variant_id?: string | null; quantity: number }[] = [];
        if (customer) {
          try {
            const cart = await sfFetch<CartView>("cart");
            cartItems = cart.items.map((it) => ({
              sku: it.product_sku,
              variant_id: it.variant_id,
              quantity: it.quantity,
            }));
          } catch {
            cartItems = [];
          }
        }
        const res = await sfFetch<NearestStoresResponse>("stores/nearest", {
          method: "POST",
          body: JSON.stringify({
            latitude: sel.latitude,
            longitude: sel.longitude,
            cart_items: cartItems,
          }),
        });
        setNearestResp(res);
        const preferred =
          res.nearest_fulfillable_store_id ||
          res.nearest_deliverable_store_id ||
          res.nearest_store_id;
        if (preferred) {
          setFocusedStoreId(preferred);
        }
        const shortLabel = buildShortAddressLabel({
          street_address: sel.street_address,
          ward_name: sel.ward_name,
          district_name: sel.district_name,
          display: sel.display,
        });
        const distMap: Record<string, number> = {};
        for (const st of res.stores ?? []) {
          if (typeof st.distance_km === "number") {
            distMap[st.location_id] = st.distance_km;
          }
        }
        const scanKind =
          sel.geo_verification_status === "GPS_PINNED" ? "CURRENT_GPS" : "DELIVERY_ADDRESS";
        if (scanKind === "DELIVERY_ADDRESS") {
          setManualDeliveryAddress(
            {
              display: sel.display,
              shortLabel,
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
            },
            { keepScan: true },
          );
        }
        setScanResult(
          {
            kind: scanKind,
            display: sel.display,
            shortLabel,
            label: null,
            latitude: sel.latitude,
            longitude: sel.longitude,
            nearestStoreId: res.nearest_store_id ?? preferred ?? null,
            scannedAt: new Date().toISOString(),
          },
          distMap,
        );
      } catch (e) {
        setNearestResp(null);
        setNearestError(e instanceof Error ? e.message : "Không thể tính khoảng cách cơ sở.");
      } finally {
        setNearestLoading(false);
      }
    },
    [customer, setManualDeliveryAddress, setScanResult],
  );

  async function loadRouteToStore(storeId: string) {
    if (!verifiedPlace) return;
    setFocusedStoreId(storeId);
    setRouteError(null);
    // Exact full-precision coordinates so free-delivery radius boundary is never coarsened.
    const cacheKey = `${storeId}:${verifiedPlace.latitude}:${verifiedPlace.longitude}:motorcycle`;
    const hit = routeClientCache.get(cacheKey);
    if (hit && Date.now() <= hit.expiresAt) {
      if (routeAbortRef.current) routeAbortRef.current.abort();
      setRouteResp(hit.route);
      setRouteLoading(false);
      setMobileView("map");
      return;
    }
    if (routeAbortRef.current) routeAbortRef.current.abort();
    const ctrl = new AbortController();
    routeAbortRef.current = ctrl;
    setRouteLoading(true);
    try {
      const r = await sfFetch<MapRouteResponse>(
        `maps/route?store_id=${encodeURIComponent(storeId)}&dest_lat=${encodeURIComponent(String(verifiedPlace.latitude))}&dest_lng=${encodeURIComponent(String(verifiedPlace.longitude))}&vehicle=motorcycle`,
        { signal: ctrl.signal },
      );
      if (ctrl.signal.aborted) return;
      routeClientCache.set(cacheKey, { expiresAt: Date.now() + ROUTE_CACHE_TTL_MS, route: r });
      if (routeClientCache.size > 32) {
        const oldest = routeClientCache.keys().next().value;
        if (oldest !== undefined) routeClientCache.delete(oldest);
      }
      setRouteResp(r);
      setMobileView("map");
    } catch (e) {
      if (ctrl.signal.aborted) return;
      setRouteResp(null);
      setRouteError(e instanceof Error ? e.message : "Không tải được tuyến đường di chuyển lúc này.");
    } finally {
      if (!ctrl.signal.aborted) setRouteLoading(false);
    }
  }

  const handlePickMapPin = useCallback(
    async (lat: number, lng: number) => {
      setNearestLoading(true);
      setNearestError(null);
      setRouteResp(null);
      setRouteError(null);
      try {
        const place = await sfFetch<MapPlaceDetail>(
          `maps/reverse?lat=${encodeURIComponent(String(lat))}&lng=${encodeURIComponent(String(lng))}`,
        );
        const sel: VerifiedAddressSelection = {
          ref_id: place.ref_id ?? null,
          display: place.display || `${lat.toFixed(5)}, ${lng.toFixed(5)}`,
          street_address:
            [place.hs_num, place.street].filter(Boolean).join(" ").trim() ||
            place.name ||
            place.display.split(",")[0]?.trim() ||
            `${lat.toFixed(5)}, ${lng.toFixed(5)}`,
          ward_name: place.ward || "",
          district_name: place.district || "",
          city_name: place.city || "Thành phố Hà Nội",
          latitude: lat,
          longitude: lng,
          geo_verification_status: "PIN_ADJUSTED",
          delivery_note: "",
        };
        await handleVerifiedAddress(sel);
      } catch (e) {
        setNearestLoading(false);
        setNearestError(
          e instanceof Error
            ? e.message
            : "Không xác định được vị trí đã chạm trên bản đồ. Hãy chọn một điểm trong khu vực Hà Nội.",
        );
      }
    },
    [handleVerifiedAddress],
  );

  const orderedStores = useMemo(() => {
    const byId = new Map(stores.map((s) => [s.location_id, s]));
    if (!nearestResp) {
      return stores.map((s) => ({ store: s, rank: null as NearestStoreItem | null }));
    }
    const ranked: { store: (typeof stores)[number]; rank: NearestStoreItem | null }[] = [];
    const seen = new Set<string>();
    for (const r of nearestResp.stores) {
      const st = byId.get(r.location_id);
      if (st) {
        ranked.push({ store: st, rank: r });
        seen.add(st.location_id);
      }
    }
    for (const st of stores) {
      if (!seen.has(st.location_id)) {
        ranked.push({ store: st, rank: null });
      }
    }
    return ranked;
  }, [stores, nearestResp]);

  const focusedEntry = orderedStores.find((x) => x.store.location_id === effectiveFocusedId) ?? orderedStores[0] ?? null;

  return (
    <div className="space-y-5 overflow-x-hidden">
      <Breadcrumbs items={[{ label: "Hệ thống cửa hàng" }]} />
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h1 className="text-2xl font-extrabold tracking-tight text-[#0E2419]">Hệ thống cửa hàng tại Hà Nội</h1>
          <p className="mt-1 text-sm text-[#3E5649]" data-testid="stores-policy-subtitle">
            {nearestResp?.policy?.summary_vi ||
              stores[0]?.shipping_policy_summary_vi ||
              "Miễn phí giao ≤ 3 km; phần vượt tính 5.000 ₫/km, làm tròn lên."}
          </p>
        </div>
      </div>

      <section className="rounded-2xl border border-[#E3EDE7] bg-white p-4 sm:p-5">
        <AddressPicker
          hideDeliveryNote
          externalSelection={verifiedPlace}
          label="Nhập địa chỉ để tìm cơ sở gần nhất"
          onSelectVerified={(sel) => void handleVerifiedAddress(sel)}
          onClearVerified={() => {
            setVerifiedPlace(null);
            setNearestResp(null);
            setRouteResp(null);
          }}
        />
        {nearestLoading ? (
          <p className="mt-3 text-xs font-medium text-[#15803D]">Đang xếp hạng các cơ sở gần bạn nhất…</p>
        ) : null}
        {nearestError ? (
          <p className="mt-3 flex items-center gap-1.5 text-xs font-medium text-[#B91C1C]">
            <AlertCircle className="h-4 w-4 shrink-0" aria-hidden="true" />
            {nearestError}
          </p>
        ) : null}
        {nearestResp ? (
          <div className="mt-3 rounded-xl bg-[#F7FAF8] px-3.5 py-2.5 text-xs text-[#3E5649]">
            <span className="font-semibold text-[#0E2419]">Chính sách phí đang áp dụng: </span>
            {nearestResp.policy.summary_vi}
          </div>
        ) : null}
      </section>

      {storesLoading && stores.length === 0 ? (
        <div className="grid gap-5 lg:grid-cols-12" aria-label="Đang tải danh sách cơ sở">
          <div className="space-y-3.5 lg:col-span-5">
            {Array.from({ length: 3 }).map((_, idx) => (
              <div key={idx} className="rounded-2xl border border-[#E3EDE7] bg-white p-4">
                <div className="h-4 w-44 animate-pulse rounded bg-[#DCECE2]" />
                <div className="mt-2 h-3 w-4/5 animate-pulse rounded bg-[#EEF5F0]" />
                <div className="mt-3 h-3 w-3/5 animate-pulse rounded bg-[#EEF5F0]" />
              </div>
            ))}
          </div>
          <div className="hidden h-[380px] animate-pulse rounded-2xl border border-[#E3EDE7] bg-[#EEF5F0] lg:col-span-7 lg:block" />
        </div>
      ) : storesError && stores.length === 0 ? (
        <div className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-[#FECACA] bg-[#FEF2F2] p-5 text-sm text-[#B91C1C]">
          <div className="flex items-start gap-2.5">
            <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
            <div>
              <p className="font-semibold">Không thể tải danh sách cơ sở</p>
              <p className="mt-0.5 text-xs">{storesError}</p>
            </div>
          </div>
          <button
            type="button"
            onClick={() => void refreshStores()}
            className="inline-flex min-h-[40px] items-center gap-1.5 rounded-xl border border-[#FCA5A5] bg-white px-3.5 text-xs font-semibold text-[#B91C1C] hover:bg-red-50"
          >
            Thử lại
          </button>
        </div>
      ) : stores.length === 0 ? (
        <div className="rounded-2xl border border-[#E3EDE7] bg-white p-12 text-center text-sm text-[#3E5649]">
          Hiện chưa có cơ sở nào đang mở đặt hàng trực tuyến.
        </div>
      ) : (
        <>
          {/* Mobile View Toggle */}
          <div className="flex rounded-xl border border-[#C7DDD0] bg-[#F7FAF8] p-1 lg:hidden">
            <button
              type="button"
              onClick={() => setMobileView("list")}
              className={`flex min-h-[44px] flex-1 items-center justify-center gap-2 rounded-lg text-xs font-bold transition ${
                mobileView === "list" ? "bg-white text-[#15803D] shadow-xs" : "text-[#3E5649]"
              }`}
            >
              <List className="h-4 w-4" aria-hidden="true" />
              Danh sách ({orderedStores.length})
            </button>
            <button
              type="button"
              onClick={() => setMobileView("map")}
              className={`flex min-h-[44px] flex-1 items-center justify-center gap-2 rounded-lg text-xs font-bold transition ${
                mobileView === "map" ? "bg-white text-[#15803D] shadow-xs" : "text-[#3E5649]"
              }`}
            >
              <MapIcon className="h-4 w-4" aria-hidden="true" />
              Bản đồ cửa hàng
            </button>
          </div>

          <div className="grid gap-5 lg:grid-cols-12">
            {/* Store Cards Column */}
            <div className={`min-w-0 space-y-3.5 lg:col-span-5 ${mobileView === "list" ? "block" : "hidden lg:block"}`}>
              {orderedStores.map(({ store: s, rank }) => {
                const isSelectedDefault = selectedLocationId === s.location_id;
                const isFocused = effectiveFocusedId === s.location_id;
                const canShowRoute = Boolean(
                  verifiedPlace && s.latitude !== null && s.latitude !== undefined && s.longitude !== null && s.longitude !== undefined,
                );
                return (
                  <div
                    key={s.location_id}
                    onClick={() => setFocusedStoreId(s.location_id)}
                    className={`cursor-pointer rounded-2xl border bg-white p-4 transition ${
                      isFocused
                        ? "border-[#15803D] ring-1 ring-[#15803D]/30"
                        : "border-[#E3EDE7] hover:border-[#A7DCBA]"
                    }`}
                  >
                    <div className="flex flex-wrap items-start justify-between gap-2">
                      <div>
                        <div className="flex flex-wrap items-center gap-1.5">
                          <span className="rounded bg-[#E9F7EE] px-1.5 py-0.5 font-mono text-[11px] font-bold text-[#0B5329]">
                            {s.location_code}
                          </span>
                          <h2 className="text-base font-bold text-[#0E2419]">{s.location_name}</h2>
                        </div>
                        <p className="mt-1 flex items-start gap-1 text-xs text-[#3E5649]">
                          <MapPin className="mt-0.5 h-3.5 w-3.5 shrink-0 text-[#15803D]" aria-hidden="true" />
                          <span>{s.normalized_address || s.address_line || "Hà Nội"}</span>
                        </p>
                      </div>

                      <div className="flex flex-wrap justify-end gap-1">
                        {rank?.is_nearest_verified_store ? (
                          <span className="rounded-full bg-[#15803D] px-2.5 py-0.5 text-[11px] font-bold text-white">
                            Cơ sở gần bạn nhất
                          </span>
                        ) : null}
                        {rank?.is_nearest_fulfillable_store && !rank.is_nearest_verified_store ? (
                          <span className="rounded-full bg-[#DCFCE7] px-2.5 py-0.5 text-[11px] font-bold text-[#0B5329]">
                            Gần nhất có đủ hàng
                          </span>
                        ) : null}
                      </div>
                    </div>

                    {rank ? (
                      <div className="mt-3 flex flex-wrap items-center gap-x-4 gap-y-1.5 rounded-xl bg-[#F7FAF8] px-3 py-2 text-xs">
                        {rank.distance_km !== null ? (
                          <span className="font-semibold text-[#0E2419]">
                            Cách bạn khoảng {rank.distance_km.toFixed(1)} km
                          </span>
                        ) : (
                          <span className="text-[#5D7367]">Chưa có tọa độ xác minh</span>
                        )}
                        {rank.can_deliver && rank.estimated_shipping_fee_vnd !== null ? (
                          <span className="font-bold text-[#15803D]">
                            Phí giao dự kiến:{" "}
                            {rank.estimated_shipping_fee_vnd === 0
                              ? "0 ₫ (Miễn phí)"
                              : formatVnd(rank.estimated_shipping_fee_vnd)}
                          </span>
                        ) : rank.unavailable_reason_vi ? (
                          <span className="text-[#B45309]">{rank.unavailable_reason_vi}</span>
                        ) : null}
                      </div>
                    ) : null}

                    {rank && !rank.cart_fulfillable && rank.missing_items.length > 0 ? (
                      <p className="mt-2 rounded-xl border border-[#FDE68A] bg-[#FFFBEB] px-3 py-1.5 text-[11px] text-[#92400E]">
                        Thiếu hàng trong giỏ: {rank.missing_items.map((m) => `${m.product_name} (cần ${m.required_qty}, còn ${m.sellable_qty})`).join(", ")}.
                      </p>
                    ) : null}

                    <dl className="mt-3 space-y-1 text-xs text-[#3E5649]">
                      <div className="flex items-center gap-2">
                        <Clock className="h-3.5 w-3.5 text-[#5D7367]" aria-hidden="true" />
                        <span>
                          Giờ mở cửa: {s.open_time_hhmm} – {s.close_time_hhmm} · Chốt đơn ngày: {s.order_cutoff_hhmm}
                        </span>
                      </div>
                      <div className="flex items-center gap-2">
                        <Store className="h-3.5 w-3.5 text-[#5D7367]" aria-hidden="true" />
                        <span>
                          {s.pickup_enabled
                            ? `Nhận tại quầy (0 ₫) · ${now ? `${estimatePickupReady(s, now).label} · ` : ""}chuẩn bị ${s.prep_time_minutes} phút`
                            : "Không hỗ trợ nhận tại quầy"}
                        </span>
                      </div>
                      <div className="flex items-center gap-2">
                        <Truck className="h-3.5 w-3.5 text-[#5D7367]" aria-hidden="true" />
                        <span>
                          {s.delivery_enabled
                            ? `Giao hàng (bán kính tối đa ${s.service_radius_km ?? 25} km)`
                            : "Chỉ hỗ trợ nhận tại cửa hàng"}
                        </span>
                      </div>
                    </dl>

                    {s.local_notice_text ? (
                      <p className="mt-2 rounded-xl bg-amber-50 px-3 py-1.5 text-xs text-amber-900">
                        {s.local_notice_text}
                      </p>
                    ) : null}

                    <div className="mt-3.5 flex flex-wrap gap-2">
                      <button
                        type="button"
                        onClick={(e) => {
                          e.stopPropagation();
                          setSelectedLocationId(s.location_id);
                          setFocusedStoreId(s.location_id);
                        }}
                        className={`inline-flex min-h-[44px] items-center gap-1.5 rounded-full px-4 text-xs font-semibold transition ${
                          isSelectedDefault
                            ? "bg-[#E9F7EE] text-[#0B5329]"
                            : "bg-[#15803D] text-white hover:bg-[#126B32]"
                        }`}
                      >
                        {isSelectedDefault ? <CheckCircle2 className="h-3.5 w-3.5" aria-hidden="true" /> : null}
                        {isSelectedDefault ? "Đang chọn mua sắm" : "Chọn cơ sở này"}
                      </button>

                      {canShowRoute ? (
                        <button
                          type="button"
                          disabled={routeLoading}
                          onClick={(e) => {
                            e.stopPropagation();
                            void loadRouteToStore(s.location_id);
                          }}
                          className="inline-flex min-h-[44px] items-center gap-1.5 rounded-full border border-[#C7DDD0] bg-white px-4 text-xs font-semibold text-[#0E2419] hover:border-[#15803D] hover:bg-[#EFF8F2] disabled:opacity-50"
                        >
                          <Navigation className="h-3.5 w-3.5 text-[#15803D]" aria-hidden="true" />
                          {routeLoading && focusedStoreId === s.location_id ? "Đang tìm đường…" : "Xem chỉ đường"}
                        </button>
                      ) : null}
                    </div>
                  </div>
                );
              })}
            </div>

            {/* Map & Route Panel */}
            <div className={`min-w-0 space-y-3 lg:col-span-7 ${mobileView === "map" ? "block" : "hidden lg:block"}`}>
              <div className="lg:sticky lg:top-24 space-y-3">
                {isDesktopViewport || mobileView === "map" ? (
                  <StoreMapCanvas
                    mapConfig={mapConfig}
                    stores={stores}
                    selectedStoreId={effectiveFocusedId}
                    onSelectStore={(locId) => setFocusedStoreId(locId)}
                    onPickLocation={(lat, lng) => void handlePickMapPin(lat, lng)}
                    userLocation={
                      verifiedPlace
                        ? {
                            latitude: verifiedPlace.latitude,
                            longitude: verifiedPlace.longitude,
                            label: verifiedPlace.display,
                          }
                        : null
                    }
                    routeCoordinatesLngLat={routeResp?.coordinates_lng_lat ?? null}
                    className="h-[380px] sm:h-[460px] w-full"
                  />
                ) : null}

                {routeError ? (
                  <div className="rounded-xl border border-[#FECACA] bg-[#FEF2F2] px-4 py-2.5 text-xs text-[#B91C1C]">
                    {routeError}
                  </div>
                ) : null}

                {routeResp ? (
                  <div
                    data-testid="map-route-summary"
                    className="rounded-2xl border border-[#B7E4C7] bg-[#E9F7EE] p-4 text-xs text-[#0B5329]"
                  >
                    <p className="flex items-center gap-1.5 font-bold">
                      <Route className="h-4 w-4 text-[#15803D]" aria-hidden="true" />
                      Quãng đường di chuyển đến {routeResp.store_name}
                    </p>
                    <p className="mt-1 text-sm font-extrabold text-[#0E2419]">
                      Quãng đường di chuyển: {routeResp.road_distance_km.toFixed(1)} km (~
                      {Math.max(1, Math.round(routeResp.duration_seconds / 60))} phút)
                    </p>
                    <p className="mt-1 text-[11px] text-[#3E5649]">
                      Lưu ý: Quãng đường di chuyển trên đường bộ dùng để tham khảo lộ trình; phí giao hàng được tính theo khoảng cách địa lý từ tọa độ cơ sở tới địa chỉ nhận.
                    </p>
                  </div>
                ) : null}

                {/* Mobile selected store bottom card */}
                {focusedEntry ? (
                  <div className="rounded-2xl border border-[#E3EDE7] bg-white p-4 shadow-sm lg:hidden">
                    <div className="flex items-center justify-between gap-2">
                      <div>
                        <p className="text-xs font-bold text-[#15803D]">{focusedEntry.store.location_code}</p>
                        <p className="text-sm font-bold text-[#0E2419]">{focusedEntry.store.location_name}</p>
                        <p className="text-xs text-[#3E5649]">{focusedEntry.store.address_line}</p>
                      </div>
                      <button
                        type="button"
                        onClick={() => setSelectedLocationId(focusedEntry.store.location_id)}
                        className="min-h-[44px] shrink-0 rounded-full bg-[#15803D] px-4 text-xs font-bold text-white"
                      >
                        {selectedLocationId === focusedEntry.store.location_id ? "Đang chọn" : "Chọn cơ sở"}
                      </button>
                    </div>
                  </div>
                ) : null}
              </div>
            </div>
          </div>
        </>
      )}
    </div>
  );
}
