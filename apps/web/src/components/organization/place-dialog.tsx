"use client";

import { useId, useState } from "react";
import { Loader2 } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Dialog } from "@/components/ui/dialog";
import { FormError, FormField, INPUT } from "@/components/ui/form-field";
import { Segmented } from "@/components/ui/segmented";
import { createPlace, updatePlace } from "@/lib/api/network-client";
import { formatUserFacingError } from "@/lib/plain-language";
import type { NetworkPlace } from "@/types/network";

const KINDS = [
  { value: "STORE", label: "Cửa hàng" },
  { value: "WAREHOUSE", label: "Kho" },
  { value: "ONLINE", label: "Bán trực tuyến" },
] as const;

/** Opens a new store, or changes the name, address and state of one that exists. */
export function PlaceDialog({
  place,
  onClose,
  onSaved,
}: {
  place: NetworkPlace | null;
  onClose: () => void;
  onSaved: (message: string) => void;
}) {
  const id = useId();
  const [code, setCode] = useState(place?.location_code ?? "");
  const [name, setName] = useState(place?.location_name ?? "");
  const [kind, setKind] = useState<(typeof KINDS)[number]["value"]>(
    place && place.location_type !== "UNKNOWN" ? place.location_type : "STORE",
  );
  const [region, setRegion] = useState(place?.region_name ?? "Hà Nội");
  const [address, setAddress] = useState(place?.address ?? "");
  const [open, setOpen] = useState(place ? place.status === "ACTIVE" : true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const cleanCode = code.trim().toUpperCase();
  const codeProblem = code && !/^\S{2,64}$/.test(cleanCode) ? "Mã từ 2 ký tự, không có khoảng trắng" : null;
  const ready = name.trim().length >= 2 && (place !== null || (cleanCode.length >= 2 && !codeProblem));

  const save = async () => {
    if (!ready || busy) return;
    setBusy(true);
    setError(null);
    try {
      if (place) {
        await updatePlace(place.location_id, {
          location_name: name.trim(),
          region_name: region.trim(),
          address: address.trim(),
          status: open ? "ACTIVE" : "INACTIVE",
        });
        onSaved(`Đã lưu ${name.trim()}.`);
      } else {
        await createPlace({
          location_code: cleanCode,
          location_name: name.trim(),
          location_type: kind,
          region_name: region.trim() || null,
          address: address.trim() || null,
        });
        onSaved(`Đã thêm ${name.trim()}.`);
      }
    } catch (reason) {
      setError(formatUserFacingError(reason, "Chưa lưu được. Vui lòng thử lại."));
      setBusy(false);
    }
  };

  return (
    <Dialog
      title={place ? `Sửa ${place.location_name}` : "Thêm cơ sở"}
      onClose={onClose}
      testId="place-dialog"
      footer={
        <div className="flex justify-end gap-2">
          <Button variant="outline" onClick={onClose}>
            Hủy
          </Button>
          <Button disabled={!ready || busy} onClick={() => void save()} data-testid="place-save">
            {busy ? <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" /> : null}
            Lưu
          </Button>
        </div>
      }
    >
      <form
        className="space-y-4"
        onSubmit={(event) => {
          event.preventDefault();
          void save();
        }}
      >
        {place ? null : (
          <FormField label="Loại">
            <Segmented label="Loại cơ sở" options={KINDS} value={kind} onChange={setKind} />
          </FormField>
        )}
        <div className="grid gap-4 sm:grid-cols-[9rem_1fr]">
          <FormField label="Mã" htmlFor={`${id}-code`} problem={codeProblem}>
            <input
              id={`${id}-code`}
              className={INPUT}
              value={code}
              maxLength={64}
              disabled={place !== null}
              placeholder="HN06"
              onChange={(event) => setCode(event.target.value)}
            />
          </FormField>
          <FormField label="Tên" htmlFor={`${id}-name`}>
            <input
              id={`${id}-name`}
              className={INPUT}
              value={name}
              maxLength={120}
              placeholder="Cơ sở Long Biên"
              onChange={(event) => setName(event.target.value)}
            />
          </FormField>
        </div>
        <FormField label="Địa chỉ" htmlFor={`${id}-address`}>
          <input
            id={`${id}-address`}
            className={INPUT}
            value={address}
            maxLength={255}
            placeholder="Số nhà, đường, phường"
            onChange={(event) => setAddress(event.target.value)}
          />
        </FormField>
        <FormField label="Khu vực" htmlFor={`${id}-region`}>
          <input
            id={`${id}-region`}
            className={INPUT}
            value={region}
            maxLength={120}
            onChange={(event) => setRegion(event.target.value)}
          />
        </FormField>
        {place ? (
          <FormField
            label="Tình trạng"
            help={open ? undefined : "Cơ sở ngừng hoạt động không còn trong các danh sách chọn."}
          >
            <Segmented
              label="Tình trạng"
              className="w-fit"
              options={[
                { value: "open", label: "Đang hoạt động" },
                { value: "closed", label: "Ngừng hoạt động" },
              ]}
              value={open ? "open" : "closed"}
              onChange={(value) => setOpen(value === "open")}
            />
          </FormField>
        ) : null}
        <FormError>{error}</FormError>
      </form>
    </Dialog>
  );
}
