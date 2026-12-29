"use client";

import dynamic from "next/dynamic";
import { useCallback, useEffect, useMemo, useState } from "react";
import {
  CheckCircle2,
  ChevronLeft,
  ChevronRight,
  Compass,
  MapPin,
  Navigation,
  RefreshCw,
  Save,
  Search,
  ShieldCheck,
  Store,
} from "lucide-react";
import type { AdminMapConfig } from "@/components/store-map-preview";
import { useRealtimeDomains } from "@/lib/realtime/system-pulse-client";
import { adminFetch, type AdminOverviewData } from "./api";
import { formatVnd } from "./labels";

const AdminStoreMapPreview = dynamic(() => import("@/components/store-map-preview"), {
  ssr: false,
  loading: () => (
    <div className="flex h-[300px] w-full items-center justify-center rounded-xl border border-[#E2E8F0] bg-[#F8FAFC] text-xs text-[#64748B]">
      Đang tải bản đồ…
    </div>
  ),
});

interface StoreConfigRow {
  location_id: string;
  location_code: string;
  location_name: string;
  city_name: string | null;
  district_name: string | null;
  ward_name: string | null;
  address_line: string | null;
  normalized_address: string | null;
  latitude: number | null;
  longitude: number | null;
  vietmap_ref_id: string | null;
  geo_verification_status: string;
  geo_verification_source: string | null;
  geo_match_note: string | null;
  is_project_configured_proposal: boolean;
  status: string;
  is_online_enabled: boolean;
  accepting_new_orders: boolean;
  pickup_enabled: boolean;
  delivery_enabled: boolean;
  contact_phone: string | null;
  open_time_hhmm: string;
  close_time_hhmm: string;
  order_cutoff_hhmm: string;
  prep_time_minutes: number;
  pickup_hold_hours: number;
  max_daily_online_orders: number;
  service_radius_km: number;
  base_shipping_fee_vnd: number;
  free_shipping_threshold_vnd: number | null;
  delivery_districts: string[];
  local_notice_text: string | null;
}

interface BranchListingRow {
  location_id: string;
  product_id: string;
  sku: string;
  product_name: string;
  selling_price_vnd: number;
  sellable_quantity: number;
  is_listed: boolean;
  allow_preorder_local: boolean;
  prep_time_minutes_override: number | null;
  max_qty_per_order: number;
}

interface MapsStatusResponse {
  admin: {
    provider: string;
    map_ready: boolean;
    geocoding_ready: boolean;
    routing_ready: boolean;
    tile_style_url: string;
    daily_quota_soft_limit: number;
    requests_today: number;
    last_error_code: string | null;
    last_error_at: string | null;
  };
  public_map: AdminMapConfig;
}

interface ShippingPolicyRow {
  policy_id: string;
  version_number: number;
  policy_name: string;
  distance_basis: string;
  free_radius_m: number;
  step_distance_m: number;
  fee_per_step_vnd: number;
  max_delivery_distance_m: number;
  pickup_fee_vnd: number;
  quote_ttl_seconds: number;
  is_active: boolean;
  notes_vi: string | null;
  summary_vi: string;
  created_at: string | null;
}

interface PolicySimulatorResult {
  policy: ShippingPolicyRow;
  destination: { latitude: number; longitude: number };
  nearest_store_id: string | null;
  nearest_deliverable_store_id: string | null;
  stores: {
    location_id: string;
    location_code: string;
    location_name: string;
    distance_m: number | null;
    distance_km: number | null;
    can_deliver: boolean;
    estimated_shipping_fee_vnd: number | null;
    unavailable_reason_vi: string | null;
  }[];
}

function geoBadge(status: string): { label: string; cls: string } {
  if (status === "VERIFIED" || status === "VERIFIED_VIETMAP") {
    return { label: "Đã xác minh tọa độ", cls: "bg-emerald-50 text-emerald-700 border-emerald-200" };
  }
  if (status === "MANUAL_REVIEW_REQUIRED") {
    return { label: "Cần rà soát vị trí", cls: "bg-red-50 text-red-700 border-red-200" };
  }
  if (status === "PENDING_VERIFICATION" || status === "PENDING_VIETMAP_VERIFICATION") {
    return { label: "Chờ xác minh vị trí", cls: "bg-amber-50 text-amber-800 border-amber-200" };
  }
  return { label: "Chưa định vị", cls: "bg-stone-100 text-stone-700 border-stone-200" };
}

export function StoresPanel({ overview }: { overview: AdminOverviewData }) {
  const canEditBranch = overview.capabilities.can_manage_branch;
  const canManageChain = overview.capabilities.can_manage_chain;

  const [stores, setStores] = useState<StoreConfigRow[]>([]);
  const [includeArchived, setIncludeArchived] = useState(false);
  const [selectedLocId, setSelectedLocId] = useState<string>("");
  const [draft, setDraft] = useState<StoreConfigRow | null>(null);
  const [geoLatInput, setGeoLatInput] = useState("");
  const [geoLngInput, setGeoLngInput] = useState("");
  const [geoQueryInput, setGeoQueryInput] = useState("");
  const [listings, setListings] = useState<BranchListingRow[]>([]);
  const [listingSearch, setListingSearch] = useState("");
  const [listingStatusFilter, setListingStatusFilter] = useState<"all" | "listed" | "unlisted">("all");
  const [listingPage, setListingPage] = useState(1);
  const [mapsStatus, setMapsStatus] = useState<MapsStatusResponse | null>(null);
  const [activePolicy, setActivePolicy] = useState<ShippingPolicyRow | null>(null);
  const [policyDraft, setPolicyDraft] = useState({
    policy_name: "",
    free_radius_m: 3000,
    step_distance_m: 1000,
    fee_per_step_vnd: 5000,
    max_delivery_distance_m: 25000,
    quote_ttl_seconds: 900,
    notes_vi: "",
  });
  const [simAddress, setSimAddress] = useState("");
  const [simLat, setSimLat] = useState("");
  const [simLng, setSimLng] = useState("");
  const [simResult, setSimResult] = useState<PolicySimulatorResult | null>(null);
  const [simBusy, setSimBusy] = useState(false);
  const [verifyBusy, setVerifyBusy] = useState(false);

  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const syncDraftGeoInputs = useCallback((row: StoreConfigRow | null) => {
    setGeoLatInput(row?.latitude != null ? String(row.latitude) : "");
    setGeoLngInput(row?.longitude != null ? String(row.longitude) : "");
    setGeoQueryInput(row?.address_line ?? "");
  }, []);

  const loadStores = useCallback(
    async (archivedFlag = includeArchived, options?: { silent?: boolean }) => {
      if (!options?.silent) {
        setLoading(true);
        setError(null);
      }
      try {
        const rows = await adminFetch<StoreConfigRow[]>(
          `/api/v1/commerce/admin/stores?include_archived=${archivedFlag ? "true" : "false"}`,
        );
        setStores(rows);
        if (rows.length > 0 && !selectedLocId) {
          setSelectedLocId(rows[0].location_id);
          setDraft({ ...rows[0] });
          syncDraftGeoInputs(rows[0]);
        } else if (selectedLocId && !options?.silent) {
          const hit = rows.find((r) => r.location_id === selectedLocId) ?? rows[0] ?? null;
          setDraft(hit ? { ...hit } : null);
          syncDraftGeoInputs(hit);
          if (hit && hit.location_id !== selectedLocId) {
            setSelectedLocId(hit.location_id);
          }
        }
      } catch (e) {
        if (!options?.silent) {
          setError(e instanceof Error ? e.message : "Không thể tải danh sách cơ sở.");
        }
      } finally {
        if (!options?.silent) {
          setLoading(false);
        }
      }
    },
    [includeArchived, selectedLocId, syncDraftGeoInputs],
  );

  const loadListings = useCallback(
    async (locId: string, options?: { silent?: boolean }) => {
      if (!locId) return;
      try {
        const rows = await adminFetch<BranchListingRow[]>(
          `/api/v1/commerce/admin/stores/${encodeURIComponent(locId)}/listings`,
        );
        setListings(rows);
      } catch (e) {
        if (!options?.silent) {
          setError(e instanceof Error ? e.message : "Không thể tải niêm yết sản phẩm cơ sở.");
        }
      }
    },
    [],
  );

  const loadMapsAndPolicy = useCallback(async (options?: { silent?: boolean }) => {
    try {
      const [mRes, pRes] = await Promise.all([
        adminFetch<MapsStatusResponse>("/api/v1/commerce/admin/maps/status"),
        adminFetch<{ active: ShippingPolicyRow; versions: ShippingPolicyRow[] }>(
          "/api/v1/commerce/admin/shipping-policy",
        ),
      ]);
      setMapsStatus(mRes);
      setActivePolicy(pRes.active);
      if (!options?.silent) {
        setPolicyDraft({
          policy_name: pRes.active.policy_name,
          free_radius_m: pRes.active.free_radius_m,
          step_distance_m: pRes.active.step_distance_m,
          fee_per_step_vnd: pRes.active.fee_per_step_vnd,
          max_delivery_distance_m: pRes.active.max_delivery_distance_m,
          quote_ttl_seconds: pRes.active.quote_ttl_seconds,
          notes_vi: pRes.active.notes_vi ?? "",
        });
      }
    } catch {
      // Non-fatal if subordinate read fails
    }
  }, []);

  useRealtimeDomains(
    [
      "org_ops",
      "cms_storefront",
      "inventory",
      "products_pricing",
      "sales",
      "commerce_orders",
    ],
    useCallback(() => {
      if (verifyBusy || simBusy) return;
      void loadStores(includeArchived, { silent: true });
      void loadMapsAndPolicy({ silent: true });
      if (selectedLocId) {
        void loadListings(selectedLocId, { silent: true });
      }
    }, [
      includeArchived,
      loadListings,
      loadMapsAndPolicy,
      loadStores,
      selectedLocId,
      simBusy,
      verifyBusy,
    ]),
  );

  useEffect(() => {
    let active = true;
    adminFetch<StoreConfigRow[]>(
      `/api/v1/commerce/admin/stores?include_archived=${includeArchived ? "true" : "false"}`,
    )
      .then((rows) => {
        if (!active) return;
        setStores(rows);
        setError(null);
        setSelectedLocId((prev) => {
          const hit = rows.find((r) => r.location_id === prev) ?? rows[0] ?? null;
          setDraft(hit ? { ...hit } : null);
          syncDraftGeoInputs(hit);
          return hit ? hit.location_id : "";
        });
      })
      .catch((e) => {
        if (active) setError(e instanceof Error ? e.message : "Không thể tải danh sách cơ sở.");
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [includeArchived, syncDraftGeoInputs]);

  useEffect(() => {
    let active = true;
    void Promise.all([
      adminFetch<MapsStatusResponse>("/api/v1/commerce/admin/maps/status"),
      adminFetch<{ active: ShippingPolicyRow; versions: ShippingPolicyRow[] }>("/api/v1/commerce/admin/shipping-policy"),
    ])
      .then(([mRes, pRes]) => {
        if (!active) return;
        setMapsStatus(mRes);
        setActivePolicy(pRes.active);
        setPolicyDraft({
          policy_name: pRes.active.policy_name,
          free_radius_m: pRes.active.free_radius_m,
          step_distance_m: pRes.active.step_distance_m,
          fee_per_step_vnd: pRes.active.fee_per_step_vnd,
          max_delivery_distance_m: pRes.active.max_delivery_distance_m,
          quote_ttl_seconds: pRes.active.quote_ttl_seconds,
          notes_vi: pRes.active.notes_vi ?? "",
        });
      })
      .catch(() => {});
    return () => {
      active = false;
    };
  }, []);

  useEffect(() => {
    if (!selectedLocId) return;
    let active = true;
    adminFetch<BranchListingRow[]>(
      `/api/v1/commerce/admin/stores/${encodeURIComponent(selectedLocId)}/listings`,
    )
      .then((rows) => {
        if (active) setListings(rows);
      })
      .catch((e) => {
        if (active) setError(e instanceof Error ? e.message : "Không thể tải niêm yết sản phẩm cơ sở.");
      });
    return () => {
      active = false;
    };
  }, [selectedLocId]);

  async function saveStoreConfig() {
    if (!draft) return;
    setError(null);
    setNotice(null);
    try {
      await adminFetch(`/api/v1/commerce/admin/stores/${encodeURIComponent(draft.location_id)}/config`, {
        method: "PUT",
        body: JSON.stringify({
          is_online_enabled: draft.is_online_enabled,
          accepting_new_orders: draft.accepting_new_orders,
          pickup_enabled: draft.pickup_enabled,
          delivery_enabled: draft.delivery_enabled,
          contact_phone: draft.contact_phone || null,
          open_time_hhmm: draft.open_time_hhmm,
          close_time_hhmm: draft.close_time_hhmm,
          order_cutoff_hhmm: draft.order_cutoff_hhmm,
          prep_time_minutes: draft.prep_time_minutes,
          pickup_hold_hours: draft.pickup_hold_hours,
          max_daily_online_orders: draft.max_daily_online_orders,
          service_radius_km: draft.service_radius_km,
          base_shipping_fee_vnd: 0,
          free_shipping_threshold_vnd: null,
          delivery_districts: draft.delivery_districts,
          local_notice_text: draft.local_notice_text || null,
        }),
      });
      setNotice(`Đã cập nhật cấu hình bán trực tuyến cho ${draft.location_name}.`);
      await loadStores(includeArchived);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Không thể lưu cấu hình cơ sở.");
    }
  }

  async function saveStoreGeo() {
    if (!draft || !canManageChain) return;
    setError(null);
    setNotice(null);
    const hasCoords = geoLatInput.trim() !== "" && geoLngInput.trim() !== "";
    const latNum = hasCoords ? Number(geoLatInput.trim()) : null;
    const lngNum = hasCoords ? Number(geoLngInput.trim()) : null;
    if (hasCoords && (!Number.isFinite(latNum) || !Number.isFinite(lngNum))) {
      setError("Tọa độ vĩ độ/kinh độ không hợp lệ.");
      return;
    }
    try {
      await adminFetch(`/api/v1/commerce/admin/stores/${encodeURIComponent(draft.location_id)}/location-geo`, {
        method: "PUT",
        body: JSON.stringify({
          address: geoQueryInput.trim() || null,
          latitude: latNum,
          longitude: lngNum,
          geo_verification_status: hasCoords ? "VERIFIED" : "PENDING_VERIFICATION",
        }),
      });
      setNotice(`Đã cập nhật địa chỉ & tọa độ cho ${draft.location_name}.`);
      await loadStores(includeArchived);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Không thể lưu vị trí cơ sở.");
    }
  }

  async function verifyStoreViaOsm() {
    if (!draft || !canManageChain) return;
    setVerifyBusy(true);
    setError(null);
    setNotice(null);
    try {
      const res = await adminFetch<{ verified: boolean; normalized_address?: string; message_vi?: string }>(
        `/api/v1/commerce/admin/stores/${encodeURIComponent(draft.location_id)}/verify-geo`,
        {
          method: "POST",
          body: JSON.stringify({
            query_text: geoQueryInput.trim() || draft.address_line || draft.location_name,
          }),
        },
      );
      if (res.verified) {
        setNotice(`Đã xác minh tọa độ cho ${draft.location_name}: ${res.normalized_address ?? ""}`);
      } else {
        setError(res.message_vi ?? "Chưa xác minh được địa chỉ qua bản đồ.");
      }
      await loadStores(includeArchived);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Không thể gọi dịch vụ bản đồ để xác minh cơ sở.");
    } finally {
      setVerifyBusy(false);
    }
  }

  async function saveNewShippingPolicyVersion(e: React.FormEvent) {
    e.preventDefault();
    if (!canManageChain) return;
    setError(null);
    setNotice(null);
    try {
      const created = await adminFetch<ShippingPolicyRow>("/api/v1/commerce/admin/shipping-policy", {
        method: "PUT",
        body: JSON.stringify({
          policy_name: policyDraft.policy_name.trim(),
          free_radius_m: Number(policyDraft.free_radius_m),
          step_distance_m: Number(policyDraft.step_distance_m),
          fee_per_step_vnd: Number(policyDraft.fee_per_step_vnd),
          max_delivery_distance_m: Number(policyDraft.max_delivery_distance_m),
          quote_ttl_seconds: Number(policyDraft.quote_ttl_seconds),
          notes_vi: policyDraft.notes_vi.trim() || null,
        }),
      });
      setActivePolicy(created);
      setNotice(`Đã phát hành chính sách phí giao hàng phiên bản v${created.version_number} (đơn cũ giữ nguyên phí đã chốt).`);
      await loadMapsAndPolicy();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Không thể cập nhật chính sách phí giao hàng.");
    }
  }

  async function runSimulator(e: React.FormEvent) {
    e.preventDefault();
    setSimBusy(true);
    setError(null);
    try {
      const lat = simLat.trim() ? Number(simLat.trim()) : null;
      const lng = simLng.trim() ? Number(simLng.trim()) : null;
      const res = await adminFetch<PolicySimulatorResult>("/api/v1/commerce/admin/shipping-policy/simulate", {
        method: "POST",
        body: JSON.stringify({
          address_text: simAddress.trim() || null,
          latitude: lat,
          longitude: lng,
        }),
      });
      setSimResult(res);
    } catch (err) {
      setSimResult(null);
      setError(err instanceof Error ? err.message : "Không thể chạy mô phỏng khoảng cách.");
    } finally {
      setSimBusy(false);
    }
  }

  async function toggleListing(row: BranchListingRow, patch: Partial<BranchListingRow>) {
    setError(null);
    setNotice(null);
    try {
      await adminFetch(
        `/api/v1/commerce/admin/stores/${encodeURIComponent(row.location_id)}/listings/${encodeURIComponent(row.product_id)}`,
        {
          method: "PUT",
          body: JSON.stringify({
            is_listed: patch.is_listed ?? row.is_listed,
            allow_preorder_local: patch.allow_preorder_local ?? row.allow_preorder_local,
            prep_time_minutes_override: patch.prep_time_minutes_override ?? row.prep_time_minutes_override,
            max_qty_per_order: patch.max_qty_per_order ?? row.max_qty_per_order,
          }),
        },
      );
      setNotice(`Đã cập nhật niêm yết "${row.product_name}".`);
      await loadListings(row.location_id);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Không thể cập nhật niêm yết.");
    }
  }

  const filteredListings = useMemo(() => {
    const kw = listingSearch.trim().toLowerCase();
    return listings.filter((item) => {
      if (listingStatusFilter === "listed" && !item.is_listed) return false;
      if (listingStatusFilter === "unlisted" && item.is_listed) return false;
      if (!kw) return true;
      return (
        item.product_name.toLowerCase().includes(kw) ||
        item.sku.toLowerCase().includes(kw) ||
        item.product_id.toLowerCase().includes(kw)
      );
    });
  }, [listings, listingSearch, listingStatusFilter]);

  const LISTING_PAGE_SIZE = 25;
  const totalListingPages = Math.max(1, Math.ceil(filteredListings.length / LISTING_PAGE_SIZE));
  const safeListingPage = Math.min(listingPage, totalListingPages);
  const pagedListings = filteredListings.slice(
    (safeListingPage - 1) * LISTING_PAGE_SIZE,
    safeListingPage * LISTING_PAGE_SIZE,
  );

  if (loading && stores.length === 0) {
    return <div className="py-12 text-center text-sm text-[#475569]">Đang tải cấu hình cơ sở…</div>;
  }

  return (
    <div className="space-y-6">
      {error ? <div className="rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-800">{error}</div> : null}
      {notice ? <div className="rounded-xl border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm text-emerald-800">{notice}</div> : null}

      {/* Maps & Policy Status Row */}
      <div className="grid gap-6 lg:grid-cols-12">
        <div className="rounded-2xl border border-[#E2E8F0] bg-white p-4 lg:col-span-5 space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h2 className="flex items-center gap-2 text-sm font-semibold text-[#0F172A]">
              <MapPin className="h-4 w-4 text-[#1D4ED8]" />
              Bản đồ cơ sở
            </h2>
            {mapsStatus ? (
              <div className="flex gap-1.5 text-[11px]">
                <span className="rounded-full bg-emerald-50 px-2 py-0.5 font-medium text-emerald-700">
                  Bản đồ: Sẵn sàng
                </span>
                <span className="rounded-full bg-emerald-50 px-2 py-0.5 font-medium text-emerald-700">
                  Tính đường đi: Sẵn sàng
                </span>
              </div>
            ) : null}
          </div>
          <AdminStoreMapPreview
            mapConfig={mapsStatus?.public_map ?? null}
            stores={stores}
            selectedLocationId={selectedLocId}
            onPickCoords={
              canManageChain
                ? (lat, lng) => {
                    setGeoLatInput(String(lat));
                    setGeoLngInput(String(lng));
                  }
                : undefined
            }
            className="h-[260px] w-full"
          />
          {mapsStatus ? (
            <p className="text-[11px] text-[#64748B]">
              Nguồn: OpenFreeMap / OpenStreetMap / OSRM (miễn phí, không cần khóa truy cập) · Truy vấn hôm nay: {mapsStatus.admin.requests_today} / {mapsStatus.admin.daily_quota_soft_limit}
            </p>
          ) : null}
        </div>

        {/* Shipping Policy & Address Simulator */}
        <div className="rounded-2xl border border-[#E2E8F0] bg-white p-5 lg:col-span-7 space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <h2 className="flex items-center gap-2 text-sm font-semibold text-[#0F172A]">
                <ShieldCheck className="h-4 w-4 text-[#1D4ED8]" />
                Chính sách phí giao hàng {activePolicy ? `(v${activePolicy.version_number})` : ""}
              </h2>
              {activePolicy ? (
                <p className="mt-0.5 text-xs text-[#475569]">{activePolicy.summary_vi}</p>
              ) : null}
            </div>
            {!canManageChain ? (
              <span className="rounded-full bg-slate-100 px-2.5 py-1 text-[11px] font-medium text-slate-600">
                Chỉ quản trị viên toàn chuỗi được sửa chính sách chung
              </span>
            ) : null}
          </div>

          <form onSubmit={(e) => void saveNewShippingPolicyVersion(e)} className="grid gap-3 sm:grid-cols-3 text-xs font-medium">
            <label>
              Tên chính sách
              <input
                disabled={!canManageChain}
                value={policyDraft.policy_name}
                onChange={(e) => setPolicyDraft({ ...policyDraft, policy_name: e.target.value })}
                className="mt-1 w-full rounded-lg border border-[#CBD5E1] px-2.5 py-1.5 text-xs disabled:bg-slate-50"
              />
            </label>
            <label>
              Bán kính miễn phí (mét)
              <input
                type="number"
                disabled={!canManageChain}
                value={policyDraft.free_radius_m}
                onChange={(e) => setPolicyDraft({ ...policyDraft, free_radius_m: Number(e.target.value) })}
                className="mt-1 w-full rounded-lg border border-[#CBD5E1] px-2.5 py-1.5 text-xs disabled:bg-slate-50"
              />
            </label>
            <label>
              Cước mỗi km vượt (₫)
              <input
                type="number"
                disabled={!canManageChain}
                value={policyDraft.fee_per_step_vnd}
                onChange={(e) => setPolicyDraft({ ...policyDraft, fee_per_step_vnd: Number(e.target.value) })}
                className="mt-1 w-full rounded-lg border border-[#CBD5E1] px-2.5 py-1.5 text-xs disabled:bg-slate-50"
              />
            </label>
            <label>
              Bán kính giao tối đa (mét)
              <input
                type="number"
                disabled={!canManageChain}
                value={policyDraft.max_delivery_distance_m}
                onChange={(e) => setPolicyDraft({ ...policyDraft, max_delivery_distance_m: Number(e.target.value) })}
                className="mt-1 w-full rounded-lg border border-[#CBD5E1] px-2.5 py-1.5 text-xs disabled:bg-slate-50"
              />
            </label>
            <label>
              Hiệu lực báo giá (giây)
              <input
                type="number"
                disabled={!canManageChain}
                value={policyDraft.quote_ttl_seconds}
                onChange={(e) => setPolicyDraft({ ...policyDraft, quote_ttl_seconds: Number(e.target.value) })}
                className="mt-1 w-full rounded-lg border border-[#CBD5E1] px-2.5 py-1.5 text-xs disabled:bg-slate-50"
              />
            </label>
            <div className="flex items-end">
              {canManageChain ? (
                <button
                  type="submit"
                  className="inline-flex w-full items-center justify-center gap-1.5 rounded-lg bg-[#1D4ED8] px-3 py-2 text-xs font-semibold text-white hover:bg-[#1E40AF]"
                >
                  <Save className="h-3.5 w-3.5" />
                  Lưu phiên bản mới
                </button>
              ) : null}
            </div>
          </form>

          <form onSubmit={(e) => void runSimulator(e)} className="border-t border-[#E2E8F0] pt-3 space-y-2 text-xs">
            <p className="flex items-center gap-1.5 font-semibold text-[#0F172A]">
              <Compass className="h-4 w-4 text-[#1D4ED8]" />
              Kiểm tra thử địa chỉ / tọa độ tính phí
            </p>
            <div className="grid gap-2 sm:grid-cols-4">
              <input
                value={simAddress}
                onChange={(e) => setSimAddress(e.target.value)}
                placeholder="Địa chỉ Hà Nội (vd: Hồ Hoàn Kiếm)"
                className="sm:col-span-2 rounded-lg border border-[#CBD5E1] px-2.5 py-1.5 text-xs"
              />
              <input
                value={simLat}
                onChange={(e) => setSimLat(e.target.value)}
                placeholder="Vĩ độ (vd: 21.0285)"
                className="rounded-lg border border-[#CBD5E1] px-2.5 py-1.5 text-xs"
              />
              <div className="flex gap-1.5">
                <input
                  value={simLng}
                  onChange={(e) => setSimLng(e.target.value)}
                  placeholder="Kinh độ (105.8542)"
                  className="w-full rounded-lg border border-[#CBD5E1] px-2.5 py-1.5 text-xs"
                />
                <button
                  type="submit"
                  disabled={simBusy}
                  className="shrink-0 rounded-lg border border-[#1D4ED8] bg-[#EFF6FF] px-3 py-1.5 font-semibold text-[#1D4ED8] hover:bg-[#DBEAFE]"
                >
                  {simBusy ? "…" : "Thử"}
                </button>
              </div>
            </div>
            {simResult ? (
              <div className="rounded-xl bg-[#F8FAFC] p-3 text-[11px] space-y-1">
                {simResult.stores.map((row) => (
                  <div key={row.location_id} className="flex flex-wrap items-center justify-between gap-2">
                    <span className="font-medium text-[#0F172A]">
                      {row.location_code} — {row.location_name}
                    </span>
                    <span className="tabular-nums text-[#334155]">
                      {row.distance_km != null ? `${row.distance_km.toFixed(2)} km` : "Chưa định vị"} ·{" "}
                      {row.can_deliver && row.estimated_shipping_fee_vnd != null
                        ? formatVnd(row.estimated_shipping_fee_vnd)
                        : (row.unavailable_reason_vi ?? "Chưa hỗ trợ")}
                    </span>
                  </div>
                ))}
              </div>
            ) : null}
          </form>
        </div>
      </div>

      {stores.length === 0 ? (
        <div className="rounded-2xl border border-[#E2E8F0] bg-white p-8 text-center text-sm text-[#475569]">
          Bạn chưa được phân công cơ sở nào để cấu hình.
        </div>
      ) : (
        <div className="grid gap-6 lg:grid-cols-3">
          <div className="space-y-2.5 rounded-2xl border border-[#E2E8F0] bg-white p-4">
            <div className="flex items-center justify-between px-1">
              <h2 className="flex items-center gap-2 text-sm font-semibold">
                <Store className="h-4 w-4 text-[#1D4ED8]" />
                Cơ sở ({stores.length})
              </h2>
              <label className="flex items-center gap-1.5 text-[11px] text-[#475569]">
                <input
                  type="checkbox"
                  checked={includeArchived}
                  onChange={(e) => setIncludeArchived(e.target.checked)}
                />
                Hiện đã lưu trữ
              </label>
            </div>
            {stores.map((s) => {
              const badge = geoBadge(s.geo_verification_status);
              return (
                <button
                  key={s.location_id}
                  type="button"
                  onClick={() => {
                    setSelectedLocId(s.location_id);
                    setListingPage(1);
                    setDraft({ ...s });
                    syncDraftGeoInputs(s);
                  }}
                  className={`w-full rounded-xl border px-3 py-2.5 text-left text-sm transition ${
                    selectedLocId === s.location_id
                      ? "border-[#1D4ED8] bg-[#EFF6FF] text-[#1E3A8A]"
                      : "border-[#E2E8F0] hover:bg-[#F8FAFC]"
                  }`}
                >
                  <div className="flex items-center justify-between gap-2">
                    <p className="font-semibold">
                      {s.location_code} · {s.location_name}
                    </p>
                    {s.status !== "ACTIVE" ? (
                      <span className="rounded bg-stone-200 px-1.5 py-0.5 text-[10px] font-bold text-stone-700">
                        {s.status}
                      </span>
                    ) : null}
                  </div>
                  <p className="mt-0.5 truncate text-[11px] text-[#475569]">
                    {s.address_line || "Chưa có địa chỉ"}
                  </p>
                  <div className="mt-1.5 flex flex-wrap gap-1.5">
                    <span className={`rounded-full border px-2 py-0.5 text-[10px] font-semibold ${badge.cls}`}>
                      {badge.label}
                    </span>
                    <span className="rounded-full bg-slate-100 px-2 py-0.5 text-[10px] text-slate-600">
                      {s.accepting_new_orders ? "Đang nhận đơn" : "Tạm ngưng đơn mới"}
                    </span>
                  </div>
                </button>
              );
            })}
          </div>

          {draft ? (
            <div className="space-y-6 lg:col-span-2">
              {/* Geo Verification Card */}
              <div className="rounded-2xl border border-[#E2E8F0] bg-white p-5 space-y-3">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <h3 className="text-base font-semibold text-[#0F172A]">
                    Vị trí &amp; tọa độ bản đồ: {draft.location_name}
                  </h3>
                  {draft.is_project_configured_proposal ? (
                    <span className="rounded-full bg-slate-100 px-2.5 py-0.5 text-[11px] text-slate-600">
                      Địa điểm đề xuất cấu hình dự án
                    </span>
                  ) : null}
                </div>
                {draft.normalized_address ? (
                  <p className="flex items-center gap-1.5 text-xs text-emerald-700">
                    <CheckCircle2 className="h-3.5 w-3.5 shrink-0" />
                    Địa chỉ chuẩn hóa: {draft.normalized_address}
                  </p>
                ) : null}
                {draft.geo_match_note ? (
                  <p className="text-[11px] text-[#64748B]">{draft.geo_match_note}</p>
                ) : null}
                <div className="grid gap-3 sm:grid-cols-4 text-xs font-medium">
                  <label className="sm:col-span-2">
                    Địa chỉ cơ sở
                    <input
                      disabled={!canManageChain}
                      value={geoQueryInput}
                      onChange={(e) => setGeoQueryInput(e.target.value)}
                      className="mt-1 w-full rounded-lg border border-[#CBD5E1] px-2.5 py-1.5 text-xs disabled:bg-slate-50"
                    />
                  </label>
                  <label>
                    Vĩ độ
                    <input
                      disabled={!canManageChain}
                      value={geoLatInput}
                      onChange={(e) => setGeoLatInput(e.target.value)}
                      placeholder="Chưa xác minh"
                      className="mt-1 w-full rounded-lg border border-[#CBD5E1] px-2.5 py-1.5 text-xs disabled:bg-slate-50"
                    />
                  </label>
                  <label>
                    Kinh độ
                    <input
                      disabled={!canManageChain}
                      value={geoLngInput}
                      onChange={(e) => setGeoLngInput(e.target.value)}
                      placeholder="Chưa xác minh"
                      className="mt-1 w-full rounded-lg border border-[#CBD5E1] px-2.5 py-1.5 text-xs disabled:bg-slate-50"
                    />
                  </label>
                </div>
                {canManageChain ? (
                  <div className="flex flex-wrap gap-2">
                    <button
                      type="button"
                      disabled={verifyBusy}
                      onClick={() => void verifyStoreViaOsm()}
                      className="inline-flex items-center gap-1.5 rounded-lg bg-[#1D4ED8] px-3.5 py-2 text-xs font-semibold text-white hover:bg-[#1E40AF] disabled:opacity-50"
                    >
                      {verifyBusy ? <RefreshCw className="h-3.5 w-3.5 animate-spin" /> : <Navigation className="h-3.5 w-3.5" />}
                      {verifyBusy ? "Đang xác minh…" : "Xác minh qua bản đồ"}
                    </button>
                    <button
                      type="button"
                      onClick={() => void saveStoreGeo()}
                      className="inline-flex items-center gap-1.5 rounded-lg border border-[#CBD5E1] bg-white px-3.5 py-2 text-xs font-semibold text-[#0F172A] hover:bg-[#F8FAFC]"
                    >
                      <Save className="h-3.5 w-3.5" />
                      Lưu địa chỉ / tọa độ
                    </button>
                  </div>
                ) : null}
              </div>

              <div className="rounded-2xl border border-[#E2E8F0] bg-white p-5">
                <h3 className="text-base font-semibold">Cam kết phục vụ: {draft.location_name}</h3>
                <div className="mt-4 flex flex-wrap gap-5 text-xs font-medium">
                  <label className="flex items-center gap-2">
                    <input
                      type="checkbox"
                      disabled={!canEditBranch}
                      checked={draft.is_online_enabled}
                      onChange={(e) => setDraft({ ...draft, is_online_enabled: e.target.checked })}
                    />
                    Hiển thị trên trang bán hàng
                  </label>
                  <label className="flex items-center gap-2">
                    <input
                      type="checkbox"
                      disabled={!canEditBranch}
                      checked={draft.accepting_new_orders}
                      onChange={(e) => setDraft({ ...draft, accepting_new_orders: e.target.checked })}
                    />
                    Nhận đơn mới
                  </label>
                  <label className="flex items-center gap-2">
                    <input
                      type="checkbox"
                      disabled={!canEditBranch}
                      checked={draft.pickup_enabled}
                      onChange={(e) => setDraft({ ...draft, pickup_enabled: e.target.checked })}
                    />
                    Nhận tại quầy
                  </label>
                  <label className="flex items-center gap-2">
                    <input
                      type="checkbox"
                      disabled={!canEditBranch}
                      checked={draft.delivery_enabled}
                      onChange={(e) => setDraft({ ...draft, delivery_enabled: e.target.checked })}
                    />
                    Giao hàng tận nơi
                  </label>
                </div>

                <div className="mt-4 grid gap-3 sm:grid-cols-3 text-xs font-medium">
                  <label>
                    Giờ mở cửa (HH:MM)
                    <input
                      disabled={!canEditBranch}
                      value={draft.open_time_hhmm}
                      onChange={(e) => setDraft({ ...draft, open_time_hhmm: e.target.value })}
                      className="mt-1 w-full rounded-lg border border-[#CBD5E1] px-3 py-2 text-sm"
                    />
                  </label>
                  <label>
                    Giờ đóng cửa (HH:MM)
                    <input
                      disabled={!canEditBranch}
                      value={draft.close_time_hhmm}
                      onChange={(e) => setDraft({ ...draft, close_time_hhmm: e.target.value })}
                      className="mt-1 w-full rounded-lg border border-[#CBD5E1] px-3 py-2 text-sm"
                    />
                  </label>
                  <label>
                    Giờ chốt đơn trong ngày
                    <input
                      disabled={!canEditBranch}
                      value={draft.order_cutoff_hhmm}
                      onChange={(e) => setDraft({ ...draft, order_cutoff_hhmm: e.target.value })}
                      className="mt-1 w-full rounded-lg border border-[#CBD5E1] px-3 py-2 text-sm"
                    />
                  </label>
                  <label>
                    Thời gian chuẩn bị (phút)
                    <input
                      type="number"
                      disabled={!canEditBranch}
                      value={draft.prep_time_minutes}
                      onChange={(e) => setDraft({ ...draft, prep_time_minutes: Number(e.target.value) })}
                      className="mt-1 w-full rounded-lg border border-[#CBD5E1] px-3 py-2 text-sm"
                    />
                  </label>
                  <label>
                    Giữ hàng tại quầy (giờ)
                    <input
                      type="number"
                      disabled={!canEditBranch}
                      value={draft.pickup_hold_hours}
                      onChange={(e) => setDraft({ ...draft, pickup_hold_hours: Number(e.target.value) })}
                      className="mt-1 w-full rounded-lg border border-[#CBD5E1] px-3 py-2 text-sm"
                    />
                  </label>
                  <label>
                    Bán kính giao phục vụ (km)
                    <input
                      type="number"
                      step="0.5"
                      min="1"
                      max="200"
                      disabled={!canEditBranch}
                      value={draft.service_radius_km}
                      onChange={(e) => setDraft({ ...draft, service_radius_km: Number(e.target.value) })}
                      className="mt-1 w-full rounded-lg border border-[#CBD5E1] px-3 py-2 text-sm"
                    />
                  </label>
                </div>

                <label className="mt-3 block text-xs font-medium">
                  Thông báo địa phương (hiển thị công khai tại cơ sở này)
                  <input
                    disabled={!canEditBranch}
                    value={draft.local_notice_text ?? ""}
                    onChange={(e) => setDraft({ ...draft, local_notice_text: e.target.value })}
                    placeholder="Ví dụ: Miễn phí giao trong bán kính 3 km từ cơ sở"
                    className="mt-1 w-full rounded-lg border border-[#CBD5E1] px-3 py-2 text-sm"
                  />
                </label>

                {canEditBranch ? (
                  <button
                    type="button"
                    onClick={() => void saveStoreConfig()}
                    className="mt-4 inline-flex items-center gap-1.5 rounded-lg bg-[#15803D] px-4 py-2 text-sm font-medium text-white hover:bg-[#0B5329]"
                  >
                    <Save className="h-4 w-4" />
                    Lưu cấu hình cơ sở
                  </button>
                ) : null}
              </div>

              <div className="overflow-hidden rounded-2xl border border-[#E2E8F0] bg-white">
                <div className="flex flex-col gap-2.5 border-b border-[#E2E8F0] px-5 py-3 sm:flex-row sm:items-center sm:justify-between">
                  <div>
                    <h3 className="text-sm font-semibold">
                      Niêm yết sản phẩm tại cơ sở ({listings.length})
                    </h3>
                    <p className="text-xs text-[#475569]">
                      Tắt bán không ảnh hưởng đơn đã thanh toán.
                    </p>
                  </div>
                  <div className="flex flex-wrap items-center gap-2">
                    <div className="relative min-w-[200px]">
                      <Search
                        className="pointer-events-none absolute left-2.5 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-[#64748B]"
                        aria-hidden="true"
                      />
                      <input
                        type="search"
                        value={listingSearch}
                        onChange={(e) => {
                          setListingSearch(e.target.value);
                          setListingPage(1);
                        }}
                        placeholder="Tìm tên hoặc mã sản phẩm..."
                        className="h-8 w-full rounded-lg border border-[#CBD5E1] bg-white pl-8 pr-2.5 text-xs focus:border-[#15803D] focus:outline-none"
                      />
                    </div>
                    <select
                      aria-label="Lọc trạng thái mở bán tại cơ sở"
                      value={listingStatusFilter}
                      onChange={(e) => {
                        setListingStatusFilter(e.target.value as "all" | "listed" | "unlisted");
                        setListingPage(1);
                      }}
                      className="h-8 rounded-lg border border-[#CBD5E1] bg-white px-2.5 text-xs focus:border-[#15803D] focus:outline-none"
                    >
                      <option value="all">Tất cả ({listings.length})</option>
                      <option value="listed">Đang bật</option>
                      <option value="unlisted">Đang tắt</option>
                    </select>
                  </div>
                </div>
                {listings.length === 0 ? (
                  <div className="py-8 text-center text-sm text-[#475569]">Chưa có sản phẩm nào được xuất bản toàn chuỗi.</div>
                ) : filteredListings.length === 0 ? (
                  <div className="py-8 text-center text-xs text-[#64748B]">
                    Không tìm thấy sản phẩm khớp bộ lọc tại cơ sở này.
                  </div>
                ) : (
                  <>
                    <div className="overflow-x-auto">
                      <table className="w-full text-left text-sm">
                        <thead className="bg-[#F8FAFC] text-xs font-semibold text-[#475569]">
                          <tr>
                            <th className="px-4 py-2.5">Sản phẩm</th>
                            <th className="px-4 py-2.5 text-right">Giá bán</th>
                            <th className="px-4 py-2.5 text-right">Tồn có thể bán</th>
                            <th className="px-4 py-2.5">Mở bán</th>
                            <th className="px-4 py-2.5">Đặt trước</th>
                          </tr>
                        </thead>
                        <tbody className="divide-y divide-[#F1F5F9]">
                          {pagedListings.map((item) => (
                            <tr key={item.product_id}>
                              <td className="px-4 py-2.5">
                                <p className="font-medium">{item.product_name}</p>
                                <p className="text-xs text-[#64748B]">{item.sku}</p>
                              </td>
                              <td className="px-4 py-2.5 text-right whitespace-nowrap tabular-nums">
                                {formatVnd(item.selling_price_vnd)}
                              </td>
                              <td className="px-4 py-2.5 text-right font-medium whitespace-nowrap tabular-nums">
                                {item.sellable_quantity}
                              </td>
                              <td className="px-4 py-2.5 whitespace-nowrap">
                                <button
                                  type="button"
                                  disabled={!canEditBranch}
                                  onClick={() => void toggleListing(item, { is_listed: !item.is_listed })}
                                  className={`whitespace-nowrap rounded-full px-2.5 py-0.5 text-xs font-medium ${
                                    item.is_listed ? "bg-emerald-50 text-emerald-700" : "bg-stone-100 text-stone-600"
                                  }`}
                                >
                                  {item.is_listed ? "Đang bật" : "Đang tắt"}
                                </button>
                              </td>
                              <td className="px-4 py-2.5 whitespace-nowrap">
                                <button
                                  type="button"
                                  disabled={!canEditBranch}
                                  onClick={() => void toggleListing(item, { allow_preorder_local: !item.allow_preorder_local })}
                                  className={`whitespace-nowrap rounded-full px-2.5 py-0.5 text-xs font-medium ${
                                    item.allow_preorder_local ? "bg-teal-50 text-teal-700" : "bg-stone-100 text-stone-600"
                                  }`}
                                >
                                  {item.allow_preorder_local ? "Cho phép" : "Không"}
                                </button>
                              </td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>

                    <div className="flex flex-wrap items-center justify-between gap-2 border-t border-[#E2E8F0] bg-[#F8FAFC] px-4 py-2.5 text-xs text-[#475569]">
                      <span className="tabular-nums">
                        Hiển thị <strong>{pagedListings.length}</strong> / <strong>{filteredListings.length}</strong> sản phẩm · Trang {safeListingPage}/{totalListingPages}
                      </span>
                      <div className="flex items-center gap-1.5">
                        <button
                          type="button"
                          disabled={safeListingPage <= 1}
                          title={safeListingPage <= 1 ? "Đang ở trang đầu" : "Trang trước"}
                          onClick={() => setListingPage((p) => Math.max(1, p - 1))}
                          className="inline-flex h-8 items-center gap-1 rounded-lg border border-[#CBD5E1] bg-white px-2.5 font-semibold disabled:opacity-45"
                        >
                          <ChevronLeft className="h-3.5 w-3.5" aria-hidden="true" />
                          Trước
                        </button>
                        <button
                          type="button"
                          disabled={safeListingPage >= totalListingPages}
                          title={safeListingPage >= totalListingPages ? "Đang ở trang cuối" : "Trang sau"}
                          onClick={() => setListingPage((p) => Math.min(totalListingPages, p + 1))}
                          className="inline-flex h-8 items-center gap-1 rounded-lg border border-[#CBD5E1] bg-white px-2.5 font-semibold disabled:opacity-45"
                        >
                          Sau
                          <ChevronRight className="h-3.5 w-3.5" aria-hidden="true" />
                        </button>
                      </div>
                    </div>
                  </>
                )}
              </div>
            </div>
          ) : null}
        </div>
      )}
    </div>
  );
}
