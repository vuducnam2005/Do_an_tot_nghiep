"use client";

import { useEffect, useRef, useState } from "react";
import {
  LngLatBounds,
  Map as MapLibreMap,
  Marker,
  NavigationControl,
  Popup,
  setWorkerUrl,
} from "maplibre-gl";
import "maplibre-gl/dist/maplibre-gl.css";
import { AlertCircle, MapPin } from "lucide-react";

export interface AdminMapConfig {
  map_enabled: boolean;
  autocomplete_enabled?: boolean;
  provider: string;
  style_url: string | null;
  default_center_lng_lat: [number, number];
  default_zoom: number;
  attribution_vi?: string | null;
  unavailable_reason_vi: string | null;
}

export interface AdminMapStorePin {
  location_id: string;
  location_code: string;
  location_name: string;
  latitude?: number | null;
  longitude?: number | null;
  geo_verification_status: string;
}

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

export default function AdminStoreMapPreview({
  mapConfig,
  stores,
  selectedLocationId,
  onPickCoords,
  className = "h-[300px] w-full rounded-xl",
}: {
  mapConfig: AdminMapConfig | null;
  stores: AdminMapStorePin[];
  selectedLocationId?: string | null;
  onPickCoords?: (lat: number, lng: number) => void;
  className?: string;
}) {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const mapRef = useRef<MapLibreMap | null>(null);
  const markersRef = useRef<Marker[]>([]);
  const styleLoadedRef = useRef(false);
  const onPickRef = useRef(onPickCoords);
  const [tileError, setTileError] = useState<string | null>(null);

  useEffect(() => {
    onPickRef.current = onPickCoords;
  }, [onPickCoords]);

  const styleUrl = mapConfig?.map_enabled && mapConfig.style_url ? mapConfig.style_url : null;
  const shouldRenderMap = Boolean(styleUrl && !tileError);

  useEffect(() => {
    if (!shouldRenderMap || !styleUrl || !containerRef.current) return;
    const containerEl = containerRef.current;
    styleLoadedRef.current = false;
    if (typeof window !== "undefined") {
      setWorkerUrl(new URL("/vendor/maplibre-gl-worker.mjs", window.location.origin).href);
    }
    const map = new MapLibreMap({
      container: containerEl,
      style: styleUrl,
      center: mapConfig?.default_center_lng_lat ?? [105.819454, 21.028511],
      zoom: mapConfig?.default_zoom ?? 12,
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
        setTileError("Không tải được nền bản đồ lúc này.");
      }
    });
    mapRef.current = map;

    return () => {
      ro?.disconnect();
      markersRef.current.forEach((m) => m.remove());
      markersRef.current = [];
      map.remove();
      mapRef.current = null;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [styleUrl, shouldRenderMap]);

  useEffect(() => {
    const map = mapRef.current;
    if (!map) return;

    markersRef.current.forEach((m) => m.remove());
    markersRef.current = [];

    const valid = stores.filter(
      (s) =>
        typeof s.latitude === "number" &&
        typeof s.longitude === "number" &&
        Number.isFinite(s.latitude) &&
        Number.isFinite(s.longitude),
    );

    const bounds = new LngLatBounds();
    for (const s of valid) {
      const lng = Number(s.longitude);
      const lat = Number(s.latitude);
      const isSelected = s.location_id === selectedLocationId;
      const el = document.createElement("div");
      el.className = `rounded-full border px-2 py-0.5 text-[11px] font-bold shadow ${
        isSelected
          ? "border-white bg-[#1D4ED8] text-white ring-2 ring-[#1D4ED8]/40"
          : "border-[#1D4ED8] bg-white text-[#0F172A]"
      }`;
      el.textContent = s.location_code;
      const marker = new Marker({ element: el, anchor: "bottom" })
        .setLngLat([lng, lat])
        .setPopup(new Popup({ offset: 14, closeButton: false }).setText(s.location_name))
        .addTo(map);
      markersRef.current.push(marker);
      bounds.extend([lng, lat]);
    }

    if (valid.length >= 2) {
      map.fitBounds(bounds, { padding: 40, maxZoom: 15, duration: 400 });
    } else if (valid.length === 1) {
      map.flyTo({ center: [Number(valid[0].longitude), Number(valid[0].latitude)], zoom: 14 });
    }
  }, [stores, selectedLocationId]);

  if (!shouldRenderMap) {
    return (
      <div
        key="admin-map-fallback"
        className={`flex flex-col items-center justify-center rounded-xl border border-dashed border-[#CBD5E1] bg-[#F8FAFC] p-5 text-center ${className}`}
      >
        {tileError ? <AlertCircle className="h-5 w-5 text-amber-600" /> : <MapPin className="h-5 w-5 text-[#1D4ED8]" />}
        <p className="mt-2 text-xs font-semibold text-[#0F172A]">
          {tileError || "Đang chuẩn bị bản đồ"}
        </p>
        <p className="mt-1 text-[11px] text-[#475569]">
          {tileError || mapConfig?.unavailable_reason_vi || "Bản đồ sẽ hiển thị ngay khi tải xong cấu hình."}
        </p>
      </div>
    );
  }

  return (
    <div key="admin-map-live" className={`relative overflow-hidden rounded-xl border border-[#E2E8F0] ${className}`}>
      <div ref={containerRef} className="h-full w-full" />
    </div>
  );
}
