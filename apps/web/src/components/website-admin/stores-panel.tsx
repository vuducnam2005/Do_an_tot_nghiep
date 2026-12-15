"use client";

import { useCallback, useEffect, useState } from "react";
import { Save, Store } from "lucide-react";
import { adminFetch, type AdminOverviewData } from "./api";
import { formatVnd } from "./labels";

interface StoreConfigRow {
  location_id: string;
  location_code: string;
  location_name: string;
  city_name: string | null;
  district_name: string | null;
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

export function StoresPanel({ overview }: { overview: AdminOverviewData }) {
  const canEdit = overview.capabilities.can_manage_branch;
  const [stores, setStores] = useState<StoreConfigRow[]>([]);
  const [selectedLocId, setSelectedLocId] = useState<string>("");
  const [draft, setDraft] = useState<StoreConfigRow | null>(null);
  const [listings, setListings] = useState<BranchListingRow[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const loadStores = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const rows = await adminFetch<StoreConfigRow[]>("/api/v1/commerce/admin/stores");
      setStores(rows);
      if (rows.length > 0 && !selectedLocId) {
        setSelectedLocId(rows[0].location_id);
        setDraft({ ...rows[0] });
      } else if (selectedLocId) {
        const hit = rows.find((r) => r.location_id === selectedLocId);
        if (hit) setDraft({ ...hit });
      }
    } catch (e) {
      setError(e instanceof Error ? e.message : "Không thể tải danh sách chi nhánh.");
    } finally {
      setLoading(false);
    }
  }, [selectedLocId]);

  const loadListings = useCallback(async (locId: string) => {
    if (!locId) return;
    try {
      const rows = await adminFetch<BranchListingRow[]>(
        `/api/v1/commerce/admin/stores/${encodeURIComponent(locId)}/listings`,
      );
      setListings(rows);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Không thể tải niêm yết sản phẩm chi nhánh.");
    }
  }, []);

  useEffect(() => {
    let active = true;
    adminFetch<StoreConfigRow[]>("/api/v1/commerce/admin/stores")
      .then((rows) => {
        if (!active) return;
        setStores(rows);
        setError(null);
        if (rows.length > 0) {
          setSelectedLocId((prev) => prev || rows[0].location_id);
          setDraft((prev) => prev ?? { ...rows[0] });
        }
      })
      .catch((e) => {
        if (!active) return;
        setError(e instanceof Error ? e.message : "Không thể tải danh sách chi nhánh.");
      })
      .finally(() => {
        if (active) setLoading(false);
      });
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
        if (!active) return;
        setListings(rows);
      })
      .catch((e) => {
        if (!active) return;
        setError(e instanceof Error ? e.message : "Không thể tải niêm yết sản phẩm chi nhánh.");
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
          base_shipping_fee_vnd: draft.base_shipping_fee_vnd,
          free_shipping_threshold_vnd: draft.free_shipping_threshold_vnd,
          delivery_districts: draft.delivery_districts,
          local_notice_text: draft.local_notice_text || null,
        }),
      });
      setNotice(`Đã cập nhật cấu hình bán trực tuyến cho ${draft.location_name}.`);
      await loadStores();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Không thể lưu cấu hình chi nhánh.");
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

  if (loading && stores.length === 0) {
    return <div className="py-12 text-center text-sm text-[#57534E]">Đang tải cấu hình chi nhánh…</div>;
  }

  return (
    <div className="space-y-6">
      {error ? <div className="rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-800">{error}</div> : null}
      {notice ? <div className="rounded-xl border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm text-emerald-800">{notice}</div> : null}

      {stores.length === 0 ? (
        <div className="rounded-2xl border border-[#E7E5E4] bg-white p-8 text-center text-sm text-[#57534E]">
          Bạn chưa được phân công chi nhánh nào để cấu hình.
        </div>
      ) : (
        <div className="grid gap-6 lg:grid-cols-3">
          <div className="space-y-2 rounded-2xl border border-[#E7E5E4] bg-white p-4">
            <h2 className="flex items-center gap-2 px-1 text-sm font-semibold">
              <Store className="h-4 w-4 text-[#0F766E]" />
              Chi nhánh trong phạm vi
            </h2>
            {stores.map((s) => (
              <button
                key={s.location_id}
                type="button"
                onClick={() => {
                  setSelectedLocId(s.location_id);
                  setDraft({ ...s });
                }}
                className={`w-full rounded-xl border px-3 py-2.5 text-left text-sm transition ${
                  selectedLocId === s.location_id
                    ? "border-[#0F766E] bg-[#F0FDFA] text-[#115E59]"
                    : "border-[#E7E5E4] hover:bg-[#FAFAF9]"
                }`}
              >
                <p className="font-medium">{s.location_name}</p>
                <p className="text-xs text-[#57534E]">
                  {s.location_code} · {s.accepting_new_orders ? "Đang nhận đơn" : "Tạm ngưng đơn mới"}
                </p>
              </button>
            ))}
          </div>

          {draft ? (
            <div className="space-y-6 lg:col-span-2">
              <div className="rounded-2xl border border-[#E7E5E4] bg-white p-5">
                <h3 className="text-base font-semibold">Cam kết phục vụ: {draft.location_name}</h3>
                <div className="mt-4 flex flex-wrap gap-5 text-xs font-medium">
                  <label className="flex items-center gap-2">
                    <input
                      type="checkbox"
                      disabled={!canEdit}
                      checked={draft.is_online_enabled}
                      onChange={(e) => setDraft({ ...draft, is_online_enabled: e.target.checked })}
                    />
                    Hiển thị trên website
                  </label>
                  <label className="flex items-center gap-2">
                    <input
                      type="checkbox"
                      disabled={!canEdit}
                      checked={draft.accepting_new_orders}
                      onChange={(e) => setDraft({ ...draft, accepting_new_orders: e.target.checked })}
                    />
                    Nhận đơn mới
                  </label>
                  <label className="flex items-center gap-2">
                    <input
                      type="checkbox"
                      disabled={!canEdit}
                      checked={draft.pickup_enabled}
                      onChange={(e) => setDraft({ ...draft, pickup_enabled: e.target.checked })}
                    />
                    Nhận tại quầy
                  </label>
                  <label className="flex items-center gap-2">
                    <input
                      type="checkbox"
                      disabled={!canEdit}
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
                      disabled={!canEdit}
                      value={draft.open_time_hhmm}
                      onChange={(e) => setDraft({ ...draft, open_time_hhmm: e.target.value })}
                      className="mt-1 w-full rounded-lg border border-[#D6D3D1] px-3 py-2 text-sm"
                    />
                  </label>
                  <label>
                    Giờ đóng cửa (HH:MM)
                    <input
                      disabled={!canEdit}
                      value={draft.close_time_hhmm}
                      onChange={(e) => setDraft({ ...draft, close_time_hhmm: e.target.value })}
                      className="mt-1 w-full rounded-lg border border-[#D6D3D1] px-3 py-2 text-sm"
                    />
                  </label>
                  <label>
                    Giờ chốt đơn trong ngày
                    <input
                      disabled={!canEdit}
                      value={draft.order_cutoff_hhmm}
                      onChange={(e) => setDraft({ ...draft, order_cutoff_hhmm: e.target.value })}
                      className="mt-1 w-full rounded-lg border border-[#D6D3D1] px-3 py-2 text-sm"
                    />
                  </label>
                  <label>
                    Thời gian chuẩn bị (phút)
                    <input
                      type="number"
                      disabled={!canEdit}
                      value={draft.prep_time_minutes}
                      onChange={(e) => setDraft({ ...draft, prep_time_minutes: Number(e.target.value) })}
                      className="mt-1 w-full rounded-lg border border-[#D6D3D1] px-3 py-2 text-sm"
                    />
                  </label>
                  <label>
                    Giữ hàng tại quầy (giờ)
                    <input
                      type="number"
                      disabled={!canEdit}
                      value={draft.pickup_hold_hours}
                      onChange={(e) => setDraft({ ...draft, pickup_hold_hours: Number(e.target.value) })}
                      className="mt-1 w-full rounded-lg border border-[#D6D3D1] px-3 py-2 text-sm"
                    />
                  </label>
                  <label>
                    Phí giao hàng cơ bản (₫)
                    <input
                      type="number"
                      disabled={!canEdit}
                      value={draft.base_shipping_fee_vnd}
                      onChange={(e) => setDraft({ ...draft, base_shipping_fee_vnd: Number(e.target.value) })}
                      className="mt-1 w-full rounded-lg border border-[#D6D3D1] px-3 py-2 text-sm"
                    />
                  </label>
                </div>

                <label className="mt-3 block text-xs font-medium">
                  Thông báo địa phương (hiển thị công khai tại cửa hàng này)
                  <input
                    disabled={!canEdit}
                    value={draft.local_notice_text ?? ""}
                    onChange={(e) => setDraft({ ...draft, local_notice_text: e.target.value })}
                    placeholder="Ví dụ: Tạm ngưng giao hàng khu vực ngoài quận sau 18:00"
                    className="mt-1 w-full rounded-lg border border-[#D6D3D1] px-3 py-2 text-sm"
                  />
                </label>

                {canEdit ? (
                  <button
                    type="button"
                    onClick={() => void saveStoreConfig()}
                    className="mt-4 inline-flex items-center gap-1.5 rounded-lg bg-[#0F766E] px-4 py-2 text-sm font-medium text-white hover:bg-[#115E59]"
                  >
                    <Save className="h-4 w-4" />
                    Lưu cấu hình chi nhánh
                  </button>
                ) : null}
              </div>

              <div className="overflow-x-auto rounded-2xl border border-[#E7E5E4] bg-white">
                <div className="border-b border-[#E7E5E4] px-5 py-3">
                  <h3 className="text-sm font-semibold">Niêm yết sản phẩm đã xuất bản tại chi nhánh</h3>
                  <p className="text-xs text-[#57534E]">Tắt bán sản phẩm mới không hủy đơn đã thanh toán trước đó.</p>
                </div>
                {listings.length === 0 ? (
                  <div className="py-8 text-center text-sm text-[#57534E]">Chưa có sản phẩm nào được xuất bản toàn chuỗi.</div>
                ) : (
                  <table className="w-full text-left text-sm">
                    <thead className="bg-[#FAFAF9] text-xs font-semibold text-[#57534E]">
                      <tr>
                        <th className="px-4 py-2.5">Sản phẩm</th>
                        <th className="px-4 py-2.5">Giá bán</th>
                        <th className="px-4 py-2.5">Tồn có thể bán</th>
                        <th className="px-4 py-2.5">Mở bán</th>
                        <th className="px-4 py-2.5">Đặt trước</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-[#F5F5F4]">
                      {listings.map((item) => (
                        <tr key={item.product_id}>
                          <td className="px-4 py-2.5">
                            <p className="font-medium">{item.product_name}</p>
                            <p className="text-xs text-[#78716C]">{item.sku}</p>
                          </td>
                          <td className="px-4 py-2.5 tabular-nums">{formatVnd(item.selling_price_vnd)}</td>
                          <td className="px-4 py-2.5 tabular-nums font-medium">{item.sellable_quantity}</td>
                          <td className="px-4 py-2.5">
                            <button
                              type="button"
                              disabled={!canEdit}
                              onClick={() => void toggleListing(item, { is_listed: !item.is_listed })}
                              className={`rounded-full px-2.5 py-0.5 text-xs font-medium ${
                                item.is_listed ? "bg-emerald-50 text-emerald-700" : "bg-stone-100 text-stone-600"
                              }`}
                            >
                              {item.is_listed ? "Đang bật" : "Đang tắt"}
                            </button>
                          </td>
                          <td className="px-4 py-2.5">
                            <button
                              type="button"
                              disabled={!canEdit}
                              onClick={() => void toggleListing(item, { allow_preorder_local: !item.allow_preorder_local })}
                              className={`rounded-full px-2.5 py-0.5 text-xs font-medium ${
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
                )}
              </div>
            </div>
          ) : null}
        </div>
      )}
    </div>
  );
}
