"use client";

import { useEffect, useState } from "react";
import { createPortal } from "react-dom";
import {
  AlertCircle,
  ArrowLeft,
  CheckCircle2,
  Home,
  Loader2,
  LocateFixed,
  MapPin,
  Navigation,
  X,
} from "lucide-react";
import {
  AddressPicker,
  type VerifiedAddressSelection,
} from "./address-picker";
import {
  isValidCoordinates,
  type ActiveScanLocation,
  type CustomerAddressSummary,
  type DeliveryLocationContext,
} from "@/lib/delivery-location";

export type BranchLocationModalStep = "ask-gps" | "enter-address";

interface BranchLocationModalProps {
  open: boolean;
  step: BranchLocationModalStep;
  canGoBackToAsk: boolean;
  locatingGps: boolean;
  scanningAddress: boolean;
  gpsError: string | null;
  savedAddresses: readonly CustomerAddressSummary[];
  currentDeliveryAddress: DeliveryLocationContext | null;
  currentScanLocation: ActiveScanLocation | null;
  onClose: () => void;
  onAcceptGps: () => void;
  onDeclineGpsToAddress: () => void;
  onBackToAsk: () => void;
  onSwitchToAskGps: () => void;
  onSelectSavedAddress: (addr: CustomerAddressSummary) => void;
  onConfirmDeliveryAddress: (sel: VerifiedAddressSelection) => void;
}

export function BranchLocationModal({
  open,
  step,
  canGoBackToAsk,
  locatingGps,
  scanningAddress,
  gpsError,
  savedAddresses,
  currentDeliveryAddress,
  currentScanLocation,
  onClose,
  onAcceptGps,
  onDeclineGpsToAddress,
  onBackToAsk,
  onSwitchToAskGps,
  onSelectSavedAddress,
  onConfirmDeliveryAddress,
}: BranchLocationModalProps) {
  const [draftPlace, setDraftPlace] = useState<VerifiedAddressSelection | null>(null);
  const [pickerSeed, setPickerSeed] = useState(0);
  const [pickerInitialText, setPickerInitialText] = useState("");
  const [unverifiedHint, setUnverifiedHint] = useState<string | null>(null);

  const busy = locatingGps || scanningAddress;

  useEffect(() => {
    if (!open) return;
    const prevOverflow = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape" && !busy) {
        onClose();
      }
    };
    document.addEventListener("keydown", onKeyDown);
    return () => {
      document.body.style.overflow = prevOverflow;
      document.removeEventListener("keydown", onKeyDown);
    };
  }, [open, busy, onClose]);

  if (!open || typeof document === "undefined") return null;

  const modalTitleId = "sf-branch-location-modal-title";

  const handleSavedAddressClick = (addr: CustomerAddressSummary) => {
    if (busy) return;
    if (isValidCoordinates(addr.latitude, addr.longitude)) {
      setUnverifiedHint(null);
      onSelectSavedAddress(addr);
      return;
    }
    const rawText = [
      addr.street_address,
      addr.ward_name,
      addr.district_name,
      addr.city_name,
    ]
      .filter(Boolean)
      .join(", ");
    setDraftPlace(null);
    setPickerInitialText(rawText);
    setPickerSeed((s) => s + 1);
    setUnverifiedHint(
      "Địa chỉ này chưa có tọa độ bản đồ — hãy chọn một gợi ý bên dưới để xác định khoảng cách chính xác.",
    );
  };

  return createPortal(
    <div
      role="dialog"
      aria-modal="true"
      aria-labelledby={modalTitleId}
      data-testid="sf-branch-location-modal"
      className="fixed inset-0 z-[70] flex items-end justify-center p-0 sm:items-center sm:p-4"
    >
      {/* Backdrop */}
      <div
        aria-hidden="true"
        onClick={() => {
          if (!busy) onClose();
        }}
        className="sf-backdrop-fade-in fixed inset-0 bg-[#0E2419]/50"
      />

      {step === "ask-gps" ? (
        <div
          data-testid="sf-gps-confirm-dialog"
          className="sf-concierge-pop relative z-10 w-full max-w-[448px] overflow-hidden rounded-t-3xl border border-[#D4E7DC] bg-white shadow-[0_24px_64px_-16px_rgba(11,83,41,0.35)] sm:rounded-3xl dark:border-[#24382D] dark:bg-[#121B16]"
        >
          {/* Decorative soft radar header wash */}
          <div className="relative border-b border-[#E7F2EC] bg-gradient-to-b from-[#ECFDF5] via-[#F6FCF8] to-white px-6 pb-5 pt-6 dark:border-[#1E3127] dark:from-[#14281E] dark:via-[#122019] dark:to-[#121B16]">
            <button
              type="button"
              disabled={busy}
              aria-label="Đóng hộp thoại"
              onClick={onClose}
              className="absolute right-4 top-4 inline-flex h-8 w-8 items-center justify-center rounded-full border border-[#D7E9DD] bg-white/90 text-[#3E5649] transition hover:border-[#15803D] hover:text-[#15803D] disabled:opacity-45 dark:border-[#2A4035] dark:bg-[#17251E] dark:text-[#BDD0C5]"
            >
              <X className="h-4 w-4" aria-hidden="true" />
            </button>

            <div className="flex flex-col items-center text-center">
              <div className="relative flex h-16 w-16 items-center justify-center">
                <span
                  aria-hidden="true"
                  className="absolute inset-0 rounded-full bg-[#15803D]/12 ring-1 ring-[#15803D]/20 dark:bg-[#22C55E]/15"
                />
                <span
                  aria-hidden="true"
                  className="absolute inset-2 rounded-full bg-[#15803D]/18 dark:bg-[#22C55E]/22"
                />
                <span className="relative flex h-10 w-10 items-center justify-center rounded-full bg-[#15803D] text-white shadow-sm">
                  {locatingGps ? (
                    <Loader2 className="h-5 w-5 animate-spin" aria-hidden="true" />
                  ) : (
                    <LocateFixed className="h-5 w-5" aria-hidden="true" />
                  )}
                </span>
              </div>

              <h2
                id={modalTitleId}
                className="mt-4 text-lg font-extrabold tracking-tight text-[#0E2419] dark:text-[#F1F7F4]"
              >
                Bạn muốn sử dụng vị trí hiện tại chứ?
              </h2>
              <p className="mt-1.5 max-w-[360px] text-xs leading-relaxed text-[#3E5649] dark:text-[#B8CCC1]">
                {currentDeliveryAddress
                  ? "Bạn đang muốn chuyển sang quét theo vị trí thiết bị hiện tại (GPS) thay cho địa chỉ nhận hàng đã nhập."
                  : "Bạn chưa nhập địa chỉ nhận hàng. Cho phép hệ thống sử dụng vị trí hiện tại (GPS) để tìm cơ sở gần bạn nhất, hoặc nhập địa chỉ nơi nhận hàng."}
              </p>
            </div>
          </div>

          <div className="space-y-4 px-6 py-5">
            {currentScanLocation?.kind === "CURRENT_GPS" ? (
              <div className="flex items-start gap-2.5 rounded-2xl border border-[#99F6E4] bg-[#F0FDFA] px-3.5 py-2.5 text-xs text-[#115E59] dark:border-teal-800/60 dark:bg-teal-950/40 dark:text-teal-200">
                <Navigation className="mt-0.5 h-3.5 w-3.5 shrink-0 text-[#0F766E] dark:text-teal-300" aria-hidden="true" />
                <div className="min-w-0">
                  <p className="font-bold">Vị trí GPS đã quét gần nhất</p>
                  <p className="mt-0.5 break-words text-[11.5px] opacity-90">
                    {currentScanLocation.display}
                  </p>
                </div>
              </div>
            ) : null}

            {/* Clear comparison of the 2 scan sources */}
            <div className="space-y-2.5 rounded-2xl border border-[#E3EDE7] bg-[#F7FAF8] p-3.5 text-xs dark:border-[#23342B] dark:bg-[#17231D]">
              <div className="flex items-start gap-2.5">
                <span className="mt-0.5 flex h-6 w-6 shrink-0 items-center justify-center rounded-lg bg-[#CCFBF1] text-[#0F766E] dark:bg-teal-900/50 dark:text-teal-300">
                  <Navigation className="h-3.5 w-3.5" aria-hidden="true" />
                </span>
                <div className="min-w-0">
                  <p className="font-bold text-[#0E2419] dark:text-[#F1F7F4]">
                    Đồng ý — Quét theo vị trí hiện tại (GPS)
                  </p>
                  <p className="mt-0.5 text-[11px] leading-snug text-[#5D7367] dark:text-[#9BB4A6]">
                    Định vị nhanh theo thiết bị và hiển thị rõ khu vực GPS đang quét.
                  </p>
                </div>
              </div>
              <div className="border-t border-[#E3EDE7] dark:border-[#23342B]" />
              <div className="flex items-start gap-2.5">
                <span className="mt-0.5 flex h-6 w-6 shrink-0 items-center justify-center rounded-lg bg-[#DCFCE7] text-[#15803D] dark:bg-emerald-900/50 dark:text-emerald-300">
                  <Home className="h-3.5 w-3.5" aria-hidden="true" />
                </span>
                <div className="min-w-0">
                  <p className="font-bold text-[#0E2419] dark:text-[#F1F7F4]">
                    Không đồng ý — Nhập địa chỉ nhận hàng
                  </p>
                  <p className="mt-0.5 text-[11px] leading-snug text-[#5D7367] dark:text-[#9BB4A6]">
                    Quét chính xác theo nơi nhận hàng của bạn hoặc chọn ghim trên bản đồ.
                  </p>
                </div>
              </div>
            </div>

            {gpsError ? (
              <div
                role="alert"
                data-testid="sf-gps-confirm-error"
                className="flex items-start gap-2 rounded-xl border border-[#FECACA] bg-[#FEF2F2] px-3.5 py-2.5 text-xs text-[#B91C1C] dark:border-red-800/50 dark:bg-red-950/40 dark:text-red-200"
              >
                <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
                <span>{gpsError}</span>
              </div>
            ) : null}

            <div className="flex flex-col gap-2.5 pt-1">
              <button
                type="button"
                disabled={busy}
                data-testid="sf-gps-confirm-accept"
                onClick={onAcceptGps}
                className="inline-flex min-h-[44px] w-full items-center justify-center gap-2 rounded-xl bg-[#15803D] px-4 py-2.5 text-sm font-bold text-white shadow-xs transition hover:bg-[#126B32] active:scale-[0.99] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#15803D] focus-visible:ring-offset-2 disabled:cursor-not-allowed disabled:opacity-65"
              >
                {locatingGps ? (
                  <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
                ) : (
                  <LocateFixed className="h-4 w-4" aria-hidden="true" />
                )}
                <span>
                  {locatingGps ? "Đang xác định vị trí hiện tại…" : "Đồng ý, dùng vị trí hiện tại"}
                </span>
              </button>

              <button
                type="button"
                disabled={busy}
                data-testid="sf-gps-confirm-decline"
                onClick={onDeclineGpsToAddress}
                className="inline-flex min-h-[44px] w-full items-center justify-center gap-2 rounded-xl border border-[#C7DDD0] bg-white px-4 py-2.5 text-sm font-semibold text-[#0E2419] transition hover:border-[#15803D] hover:bg-[#F2FBF5] hover:text-[#0B5329] active:scale-[0.99] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#15803D] focus-visible:ring-offset-2 disabled:opacity-50 dark:border-[#2E4639] dark:bg-[#17231D] dark:text-[#F1F7F4] dark:hover:border-[#4ADE80] dark:hover:bg-[#1E3127]"
              >
                <MapPin className="h-4 w-4 text-[#15803D] dark:text-[#4ADE80]" aria-hidden="true" />
                <span>Không đồng ý, nhập địa chỉ nhận hàng</span>
              </button>
            </div>
          </div>
        </div>
      ) : (
        <div
          data-testid="sf-address-input-dialog"
          className="sf-concierge-pop relative z-10 flex max-h-[90vh] w-full max-w-[560px] flex-col overflow-hidden rounded-t-3xl border border-[#D4E7DC] bg-white shadow-[0_24px_64px_-16px_rgba(11,83,41,0.35)] sm:rounded-3xl dark:border-[#24382D] dark:bg-[#121B16]"
        >
          {/* Header */}
          <div className="flex items-start justify-between gap-3 border-b border-[#E7F2EC] bg-[#F7FAF8] px-5 py-4 dark:border-[#1E3127] dark:bg-[#16221C]">
            <div className="flex min-w-0 items-start gap-2.5">
              {canGoBackToAsk ? (
                <button
                  type="button"
                  disabled={busy}
                  aria-label="Quay lại chọn vị trí"
                  onClick={onBackToAsk}
                  className="mt-0.5 inline-flex h-8 w-8 shrink-0 items-center justify-center rounded-full border border-[#D7E9DD] bg-white text-[#3E5649] transition hover:border-[#15803D] hover:text-[#15803D] dark:border-[#2A4035] dark:bg-[#17251E] dark:text-[#BDD0C5]"
                >
                  <ArrowLeft className="h-4 w-4" aria-hidden="true" />
                </button>
              ) : (
                <span className="mt-0.5 flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-[#E9F7EE] text-[#15803D] dark:bg-emerald-900/45 dark:text-[#4ADE80]">
                  <MapPin className="h-4 w-4" aria-hidden="true" />
                </span>
              )}
              <div className="min-w-0">
                <h2
                  id={modalTitleId}
                  className="text-base font-extrabold tracking-tight text-[#0E2419] dark:text-[#F1F7F4]"
                >
                  Nhập địa chỉ nhận hàng
                </h2>
                <p className="mt-0.5 text-xs text-[#3E5649] dark:text-[#A9C2B4]">
                  Hệ thống sẽ quét cơ sở gần nhất và tính khoảng cách dựa trên địa chỉ này.
                </p>
              </div>
            </div>
            <button
              type="button"
              disabled={busy}
              aria-label="Đóng hộp thoại nhập địa chỉ"
              onClick={onClose}
              className="inline-flex h-8 w-8 shrink-0 items-center justify-center rounded-full border border-[#D7E9DD] bg-white text-[#3E5649] transition hover:border-[#15803D] hover:text-[#15803D] disabled:opacity-45 dark:border-[#2A4035] dark:bg-[#17251E] dark:text-[#BDD0C5]"
            >
              <X className="h-4 w-4" aria-hidden="true" />
            </button>
          </div>

          {/* Body */}
          <div className="min-h-[300px] flex-1 space-y-4 overflow-y-auto px-5 py-4">
            {currentDeliveryAddress ? (
              <div className="flex items-start gap-2 rounded-xl border border-[#B7E4C7] bg-[#F2FBF5] px-3.5 py-2.5 text-xs text-[#0B5329] dark:border-emerald-800/60 dark:bg-emerald-950/35 dark:text-emerald-200">
                <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-[#15803D] dark:text-[#4ADE80]" aria-hidden="true" />
                <div className="min-w-0">
                  <p className="font-bold">Địa chỉ nhận hàng đang dùng</p>
                  <p className="mt-0.5 text-[11.5px] text-[#3E5649] dark:text-emerald-100/85">
                    {currentDeliveryAddress.label ? `${currentDeliveryAddress.label} · ` : ""}
                    {currentDeliveryAddress.display}
                  </p>
                </div>
              </div>
            ) : null}

            {savedAddresses.length > 0 ? (
              <div className="space-y-2">
                <p className="text-xs font-bold text-[#0E2419] dark:text-[#F1F7F4]">
                  Chọn nhanh từ sổ địa chỉ đã lưu
                </p>
                <div className="space-y-1.5">
                  {savedAddresses.map((addr) => {
                    const hasCoords = isValidCoordinates(addr.latitude, addr.longitude);
                    const isActive =
                      currentDeliveryAddress?.address_id != null &&
                      currentDeliveryAddress.address_id === addr.address_id;
                    const displayAddr =
                      addr.normalized_address ||
                      [addr.street_address, addr.ward_name, addr.district_name, addr.city_name]
                        .filter(Boolean)
                        .join(", ");
                    return (
                      <button
                        key={addr.address_id}
                        type="button"
                        disabled={busy}
                        data-testid={`sf-saved-address-option-${addr.address_id}`}
                        onClick={() => handleSavedAddressClick(addr)}
                        className={`flex w-full items-start justify-between gap-2.5 rounded-xl border px-3.5 py-2.5 text-left text-xs transition focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#15803D] ${
                          isActive
                            ? "border-[#15803D] bg-[#E9F7EE] dark:border-[#4ADE80] dark:bg-emerald-950/45"
                            : "border-[#E3EDE7] bg-[#FBFDFC] hover:border-[#86EFAC] hover:bg-[#F2FBF5] dark:border-[#23342B] dark:bg-[#17231D] dark:hover:border-[#3A5A48]"
                        }`}
                      >
                        <div className="min-w-0 flex-1">
                          <div className="flex flex-wrap items-center gap-1.5">
                            <span className="font-bold text-[#0E2419] dark:text-[#F1F7F4]">
                              {addr.label}
                            </span>
                            {addr.is_default ? (
                              <span className="rounded-full bg-[#DCFCE7] px-2 py-0.5 text-[10px] font-bold text-[#0B5329] dark:bg-emerald-900/60 dark:text-emerald-200">
                                Mặc định
                              </span>
                            ) : null}
                            {!hasCoords ? (
                              <span className="rounded-full bg-[#FFFBEB] px-2 py-0.5 text-[10px] font-semibold text-[#92400E] dark:bg-amber-950/60 dark:text-amber-200">
                                Chưa định vị
                              </span>
                            ) : null}
                          </div>
                          <p className="mt-0.5 line-clamp-2 text-[11.5px] text-[#3E5649] dark:text-[#BDD0C5]">
                            {displayAddr}
                          </p>
                        </div>
                        <span className="mt-0.5 shrink-0 text-[11px] font-bold text-[#15803D] dark:text-[#4ADE80]">
                          {hasCoords ? (isActive ? "Đang dùng" : "Chọn & quét") : "Định vị"}
                        </span>
                      </button>
                    );
                  })}
                </div>
              </div>
            ) : null}

            {unverifiedHint ? (
              <div className="flex items-start gap-2 rounded-xl border border-[#FDE68A] bg-[#FFFBEB] px-3 py-2 text-xs text-[#92400E] dark:border-amber-800/50 dark:bg-amber-950/40 dark:text-amber-200">
                <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
                <span>{unverifiedHint}</span>
              </div>
            ) : null}

            <div className="pb-6">
              <AddressPicker
                key={pickerSeed}
                initialText={pickerInitialText}
                hideDeliveryNote
                hideCurrentLocationButton
                allowInlineMapPin
                autoFocusInput
                label={
                  savedAddresses.length > 0
                    ? "Hoặc nhập địa chỉ nhận hàng khác"
                    : "Tìm địa chỉ nhận hàng của bạn"
                }
                placeholder="Nhập số nhà, tên đường, phường (VD: 13 Phố Xốm, Trần Duy Hưng…)"
                onSelectVerified={(sel) => {
                  setUnverifiedHint(null);
                  setDraftPlace(sel);
                }}
                onClearVerified={() => setDraftPlace(null)}
              />
            </div>
          </div>

          {/* Footer */}
          <div className="flex flex-wrap items-center justify-between gap-2.5 border-t border-[#E7F2EC] bg-[#F7FAF8] px-5 py-3.5 dark:border-[#1E3127] dark:bg-[#16221C]">
            <button
              type="button"
              disabled={busy}
              data-testid="sf-address-switch-gps"
              onClick={onSwitchToAskGps}
              className="inline-flex min-h-[40px] items-center gap-1.5 rounded-xl px-2.5 text-xs font-semibold text-[#0F766E] transition hover:bg-[#CCFBF1]/50 dark:text-teal-300 dark:hover:bg-teal-950/50"
            >
              <LocateFixed className="h-3.5 w-3.5" aria-hidden="true" />
              <span>Dùng vị trí hiện tại</span>
            </button>

            <button
              type="button"
              disabled={busy || !draftPlace}
              data-testid="sf-address-modal-confirm"
              onClick={() => {
                if (draftPlace) onConfirmDeliveryAddress(draftPlace);
              }}
              className="inline-flex min-h-[42px] items-center justify-center gap-2 rounded-xl bg-[#15803D] px-5 text-xs font-bold text-white shadow-xs transition hover:bg-[#126B32] active:scale-[0.99] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#15803D] focus-visible:ring-offset-2 disabled:cursor-not-allowed disabled:opacity-45"
            >
              {scanningAddress ? (
                <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
              ) : (
                <MapPin className="h-4 w-4" aria-hidden="true" />
              )}
              <span>
                {scanningAddress ? "Đang quét cơ sở gần nhất…" : "Quét cơ sở gần địa chỉ này"}
              </span>
            </button>
          </div>
        </div>
      )}
    </div>,
    document.body,
  );
}
