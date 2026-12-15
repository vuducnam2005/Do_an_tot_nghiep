"use client";

import { MapPin, Clock, Truck, Store, CheckCircle2 } from "lucide-react";
import { formatVnd } from "@/lib/api";
import { useStorefront } from "@/components/storefront-provider";

export default function StoresPage() {
  const { stores, selectedLocationId, setSelectedLocationId } = useStorefront();

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight">Hệ thống chi nhánh</h1>
        <p className="mt-1 text-sm text-[#57534E]">
          Xem giờ phục vụ, giờ chốt đơn trong ngày và chọn cửa hàng thuận tiện nhất để nhận hoặc giao hàng.
        </p>
      </div>

      {stores.length === 0 ? (
        <div className="rounded-2xl border border-[#E7E5E4] bg-white p-12 text-center text-sm text-[#57534E]">
          Hiện chưa có chi nhánh nào đang mở đặt hàng trực tuyến.
        </div>
      ) : (
        <div className="grid gap-5 md:grid-cols-2">
          {stores.map((s) => {
            const active = selectedLocationId === s.location_id;
            return (
              <div
                key={s.location_id}
                className={`flex flex-col rounded-2xl border bg-white p-5 ${active ? "border-[#0F766E] ring-1 ring-[#0F766E]/20" : "border-[#E7E5E4]"}`}
              >
                <div className="flex items-start justify-between gap-2">
                  <div>
                    <h2 className="text-base font-semibold text-[#1C1917]">{s.location_name}</h2>
                    <p className="mt-1 flex items-center gap-1 text-xs text-[#57534E]">
                      <MapPin className="h-3.5 w-3.5 shrink-0 text-[#0F766E]" />
                      {s.address_line ?? `${s.district_name ?? ""} ${s.city_name ?? ""}`}
                    </p>
                  </div>
                  <span
                    className={`rounded-full px-2.5 py-0.5 text-[11px] font-medium ${
                      s.accepting_new_orders ? "bg-emerald-50 text-emerald-700" : "bg-stone-100 text-stone-600"
                    }`}
                  >
                    {s.accepting_new_orders ? "Đang nhận đơn" : "Tạm ngưng đơn mới"}
                  </span>
                </div>

                <dl className="mt-4 space-y-1.5 text-xs text-[#44403C]">
                  <div className="flex items-center gap-2">
                    <Clock className="h-3.5 w-3.5 text-[#78716C]" />
                    <span>
                      Giờ mở cửa: {s.open_time_hhmm} – {s.close_time_hhmm} · Chốt đơn ngày: {s.order_cutoff_hhmm}
                    </span>
                  </div>
                  <div className="flex items-center gap-2">
                    <Store className="h-3.5 w-3.5 text-[#78716C]" />
                    <span>
                      {s.pickup_enabled
                        ? `Nhận tại quầy (chuẩn bị ~${s.prep_time_minutes} phút, giữ hàng ${s.pickup_hold_hours} giờ)`
                        : "Không hỗ trợ nhận tại quầy"}
                    </span>
                  </div>
                  <div className="flex items-center gap-2">
                    <Truck className="h-3.5 w-3.5 text-[#78716C]" />
                    <span>
                      {s.delivery_enabled
                        ? `Giao tận nơi (phí cơ bản ${formatVnd(s.base_shipping_fee_vnd)})`
                        : "Hiện chỉ hỗ trợ nhận tại cửa hàng"}
                    </span>
                  </div>
                </dl>

                {s.local_notice_text ? (
                  <p className="mt-3 rounded-xl bg-amber-50 px-3 py-2 text-xs text-amber-900">
                    {s.local_notice_text}
                  </p>
                ) : null}

                <div className="mt-auto pt-4">
                  <button
                    type="button"
                    onClick={() => setSelectedLocationId(s.location_id)}
                    className={`inline-flex items-center gap-1.5 rounded-xl px-4 py-2 text-xs font-medium transition ${
                      active
                        ? "bg-[#F0FDFA] text-[#115E59]"
                        : "border border-[#D6D3D1] text-[#1C1917] hover:bg-[#F5F5F4]"
                    }`}
                  >
                    {active ? <CheckCircle2 className="h-3.5 w-3.5" /> : null}
                    {active ? "Đang chọn làm chi nhánh mặc định" : "Chọn chi nhánh này"}
                  </button>
                </div>
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}
