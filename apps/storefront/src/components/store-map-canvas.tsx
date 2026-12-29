"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import {
  LngLatBounds,
  Map as MapLibreMap,
  Marker,
  NavigationControl,
  Popup,
  setWorkerUrl,
  type GeoJSONSource,
} from "maplibre-gl";
import "maplibre-gl/dist/maplibre-gl.css";
import { AlertCircle, MapPin } from "lucide-react";
import type { MapsConfigResponse } from "@/lib/api";

export interface StoreMapPin {
  location_id: string;
  location_code: string;
  location_name: string;
  address_line?: string | null;
  latitude?: number | null;
  longitude?: number | null;
  geo_verification_status?: string;
  accepting_new_orders?: boolean;
}

interface StoreMapCanvasProps {
  mapConfig: MapsConfigResponse | null;
  stores: StoreMapPin[];
  selectedStoreId?: string | null;
  onSelectStore?: (locationId: string) => void;
  userLocation?: { latitude: number; longitude: number; label?: string } | null;
  /** When provided, clicking the map or dragging the customer pin lets the user pick/adjust a location. */
  onPickLocation?: (lat: number, lng: number) => void;
  routeCoordinatesLngLat?: [number, number][] | null;
  className?: string;
}

const ROUTE_SOURCE_ID = "sf-map-route-src";
const ROUTE_CASING_LAYER_ID = "sf-map-route-casing";
const ROUTE_LAYER_ID = "sf-map-route-line";

/** The map tiles and the map library speak English unless told otherwise. */
const MAP_TEXTS_VI = {
  "AttributionControl.ToggleAttribution": "Nguồn bản đồ",
  "Map.Title": "Bản đồ",
  "Marker.Title": "Điểm trên bản đồ",
  "NavigationControl.ZoomIn": "Phóng to",
  "NavigationControl.ZoomOut": "Thu nhỏ",
  "Popup.Close": "Đóng",
};

function showVietnamesePlaceNames(map: MapLibreMap) {
  for (const layer of map.getStyle().layers) {
    if (layer.type !== "symbol") continue;
    if (!JSON.stringify(layer.layout?.["text-field"] ?? "").includes("name_en")) continue;
    map.setLayoutProperty(layer.id, "text-field", ["coalesce", ["get", "name:vi"], ["get", "name"]]);
  }
}

export default function StoreMapCanvas({
  mapConfig,
  stores,
  selectedStoreId,
  onSelectStore,
  userLocation,
  onPickLocation,
  routeCoordinatesLngLat,
  className = "h-[420px] w-full rounded-2xl",
}: StoreMapCanvasProps) {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const mapRef = useRef<MapLibreMap | null>(null);
  const markersRef = useRef<Marker[]>([]);
  const styleLoadedRef = useRef(false);
  const lastFitSigRef = useRef("");
  const [tileError, setTileError] = useState<string | null>(null);

  const onSelectRef = useRef(onSelectStore);
  const onPickRef = useRef(onPickLocation);
  useEffect(() => {
    onSelectRef.current = onSelectStore;
  }, [onSelectStore]);
  useEffect(() => {
    onPickRef.current = onPickLocation;
  }, [onPickLocation]);

  const styleUrl = mapConfig?.map_enabled && mapConfig.style_url ? mapConfig.style_url : null;
  const shouldRenderMap = Boolean(styleUrl && !tileError);
  const centerLngLat = useMemo<[number, number]>(
    () => mapConfig?.default_center_lng_lat ?? [105.819454, 21.028511],
    [mapConfig?.default_center_lng_lat],
  );
  const defaultZoom = mapConfig?.default_zoom ?? 12;

  // Initialize MapLibre once per styleUrl; clean teardown on unmount or fatal style error
  useEffect(() => {
    if (!shouldRenderMap || !styleUrl || !containerRef.current) {
      return;
    }
    styleLoadedRef.current = false;
    lastFitSigRef.current = "";

    const containerEl = containerRef.current;
    if (typeof window !== "undefined") {
      setWorkerUrl(new URL("/vendor/maplibre-gl-worker.mjs", window.location.origin).href);
    }
    const map = new MapLibreMap({
      container: containerEl,
      style: styleUrl,
      center: centerLngLat,
      zoom: defaultZoom,
      attributionControl: { compact: true },
      locale: MAP_TEXTS_VI,
    });
    map.on("style.load", () => showVietnamesePlaceNames(map));
    map.addControl(new NavigationControl({ showCompass: false }), "top-right");

    const ro =
      typeof ResizeObserver !== "undefined"
        ? new ResizeObserver(() => {
            if (mapRef.current) mapRef.current.resize();
          })
        : null;
    ro?.observe(containerEl);

    map.on("load", () => {
      styleLoadedRef.current = true;
      setTileError(null);
    });
    map.on("click", (ev) => {
      if (!onPickRef.current) return;
      const { lat, lng } = ev.lngLat;
      if (Number.isFinite(lat) && Number.isFinite(lng)) {
        onPickRef.current(Number(lat.toFixed(7)), Number(lng.toFixed(7)));
      }
    });
    map.on("error", (ev: { error?: { message?: string } }) => {
      const msg = typeof ev?.error?.message === "string" ? ev.error.message : "";
      if (!styleLoadedRef.current || msg.toLowerCase().includes("style") || msg.includes("401") || msg.includes("403")) {
        setTileError("Không tải được nền bản đồ lúc này. Vui lòng thử lại sau.");
      }
    });

    mapRef.current = map;
    return () => {
      ro?.disconnect();
      markersRef.current.forEach((m) => m.remove());
      markersRef.current = [];
      styleLoadedRef.current = false;
      map.remove();
      mapRef.current = null;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [styleUrl, shouldRenderMap]);

  // Sync store markers, interactive user pin, and smart viewport bounds
  useEffect(() => {
    const map = mapRef.current;
    if (!map) return;

    markersRef.current.forEach((m) => m.remove());
    markersRef.current = [];

    const verifiedStores = stores.filter(
      (s) =>
        typeof s.latitude === "number" &&
        typeof s.longitude === "number" &&
        Number.isFinite(s.latitude) &&
        Number.isFinite(s.longitude),
    );

    const bounds = new LngLatBounds();
    let pointsCount = 0;

    for (const s of verifiedStores) {
      const lng = Number(s.longitude);
      const lat = Number(s.latitude);
      const isSelected = s.location_id === selectedStoreId;

      const el = document.createElement("button");
      el.type = "button";
      el.setAttribute("aria-label", s.location_name);
      el.className = `flex items-center gap-1 rounded-full border px-2.5 py-1 text-xs font-bold shadow-md transition ${
        isSelected
          ? "scale-105 border-white bg-[#0B5329] text-white ring-2 ring-[#15803D]"
          : "border-[#15803D] bg-white text-[#0E2419] hover:bg-[#E9F7EE]"
      }`;
      el.textContent = s.location_code;
      el.addEventListener("click", (e) => {
        e.stopPropagation();
        onSelectRef.current?.(s.location_id);
      });

      const popup = new Popup({ offset: 18, closeButton: false }).setText(
        `${s.location_name}${s.address_line ? ` — ${s.address_line}` : ""}`,
      );

      const marker = new Marker({ element: el, anchor: "bottom" })
        .setLngLat([lng, lat])
        .setPopup(popup)
        .addTo(map);
      markersRef.current.push(marker);
      bounds.extend([lng, lat]);
      pointsCount += 1;
    }

    if (userLocation && Number.isFinite(userLocation.latitude) && Number.isFinite(userLocation.longitude)) {
      const uEl = document.createElement("div");
      uEl.setAttribute("aria-label", userLocation.label || "Vị trí của bạn");
      uEl.className =
        "flex h-7 w-7 cursor-grab items-center justify-center rounded-full border-2 border-white bg-[#2563EB] shadow-lg ring-4 ring-[#2563EB]/25 active:cursor-grabbing";
      const dot = document.createElement("span");
      dot.className = "h-2.5 w-2.5 rounded-full bg-white";
      uEl.appendChild(dot);

      const draggable = Boolean(onPickRef.current);
      const uMarker = new Marker({ element: uEl, anchor: "center", draggable })
        .setLngLat([userLocation.longitude, userLocation.latitude])
        .addTo(map);
      if (draggable) {
        uMarker.on("dragend", () => {
          const ll = uMarker.getLngLat();
          if (Number.isFinite(ll.lat) && Number.isFinite(ll.lng)) {
            onPickRef.current?.(Number(ll.lat.toFixed(7)), Number(ll.lng.toFixed(7)));
          }
        });
      }
      markersRef.current.push(uMarker);
      bounds.extend([userLocation.longitude, userLocation.latitude]);
      pointsCount += 1;
    }

    if (routeCoordinatesLngLat && routeCoordinatesLngLat.length >= 2) {
      for (const pt of routeCoordinatesLngLat) {
        bounds.extend(pt);
      }
      pointsCount += routeCoordinatesLngLat.length;
    }

    const sig = [
      verifiedStores.map((s) => `${s.location_id}:${s.latitude}:${s.longitude}`).join(","),
      userLocation ? `${userLocation.latitude.toFixed(5)},${userLocation.longitude.toFixed(5)}` : "",
      routeCoordinatesLngLat ? String(routeCoordinatesLngLat.length) : "",
    ].join("|");

    if (pointsCount >= 2 && sig !== lastFitSigRef.current) {
      lastFitSigRef.current = sig;
      map.fitBounds(bounds, { padding: { top: 76, right: 54, bottom: 52, left: 54 }, maxZoom: 15, duration: 450 });
    } else if (pointsCount === 1 && sig !== lastFitSigRef.current) {
      lastFitSigRef.current = sig;
      const single = verifiedStores[0];
      const lng = userLocation?.longitude ?? Number(single?.longitude ?? centerLngLat[0]);
      const lat = userLocation?.latitude ?? Number(single?.latitude ?? centerLngLat[1]);
      map.flyTo({ center: [lng, lat], zoom: 14, duration: 400 });
    }
  }, [stores, selectedStoreId, userLocation, routeCoordinatesLngLat, centerLngLat]);

  // Render OSRM road route GeoJSON layer cleanly
  useEffect(() => {
    const map = mapRef.current;
    if (!map) return;

    const applyRoute = () => {
      const geojson: GeoJSON.FeatureCollection = {
        type: "FeatureCollection",
        features:
          routeCoordinatesLngLat && routeCoordinatesLngLat.length >= 2
            ? [
                {
                  type: "Feature",
                  properties: {},
                  geometry: {
                    type: "LineString",
                    coordinates: routeCoordinatesLngLat,
                  },
                },
              ]
            : [],
      };
      const existingSrc = map.getSource(ROUTE_SOURCE_ID) as GeoJSONSource | undefined;
      if (existingSrc) {
        existingSrc.setData(geojson);
      } else {
        map.addSource(ROUTE_SOURCE_ID, { type: "geojson", data: geojson });
        map.addLayer({
          id: ROUTE_CASING_LAYER_ID,
          type: "line",
          source: ROUTE_SOURCE_ID,
          layout: { "line-join": "round", "line-cap": "round" },
          paint: {
            "line-color": "#FFFFFF",
            "line-width": 7,
            "line-opacity": 0.9,
          },
        });
        map.addLayer({
          id: ROUTE_LAYER_ID,
          type: "line",
          source: ROUTE_SOURCE_ID,
          layout: { "line-join": "round", "line-cap": "round" },
          paint: {
            "line-color": "#15803D",
            "line-width": 4.5,
            "line-opacity": 0.95,
          },
        });
      }
    };

    if (map.isStyleLoaded()) {
      applyRoute();
    } else {
      map.once("load", applyRoute);
    }
  }, [routeCoordinatesLngLat]);

  if (!shouldRenderMap) {
    return (
      <div
        key="store-map-fallback"
        className={`flex flex-col items-center justify-center rounded-2xl border border-dashed border-[#C7DDD0] bg-[#F7FAF8] p-6 text-center ${className}`}
      >
        <div className="flex h-11 w-11 items-center justify-center rounded-full bg-[#E9F7EE] text-[#15803D]">
          {tileError ? <AlertCircle className="h-5 w-5" /> : <MapPin className="h-5 w-5" />}
        </div>
        <p className="mt-3 text-sm font-bold text-[#0E2419]">
          {tileError ? "Không tải được nền bản đồ lúc này" : "Bản đồ đang khởi tạo"}
        </p>
        <p className="mt-1 max-w-md text-xs leading-relaxed text-[#3E5649]">
          {tileError ||
            mapConfig?.unavailable_reason_vi ||
            "Bạn vẫn có thể xem danh sách cơ sở và tìm địa chỉ bằng ô tìm kiếm."}
        </p>
      </div>
    );
  }

  return (
    <div
      key="store-map-live"
      className={`relative overflow-hidden rounded-2xl border border-[#E3EDE7] bg-[#F1F6F3] ${className}`}
    >
      <div ref={containerRef} className="h-full w-full" data-testid="store-map-canvas-container" />
      {onPickLocation ? (
        <div className="pointer-events-none absolute left-3 top-3 z-10 rounded-full border border-[#DCECE2] bg-white/95 px-3 py-1 text-[11px] font-medium text-[#0E2419] shadow-xs">
          Chạm vào bản đồ hoặc kéo ghim xanh để chọn đúng vị trí
        </div>
      ) : null}
    </div>
  );
}
