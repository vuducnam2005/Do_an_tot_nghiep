"use client";

import { useId, useState } from "react";
import { InventoryProductCombobox } from "@/components/inventory/inventory-product-combobox";
import { LoadError } from "@/components/shared/load-state";
import { Button } from "@/components/ui/button";
import { Dialog } from "@/components/ui/dialog";
import { FILTER_CONTROL } from "@/components/ui/segmented";
import { postCreateInventoryLot } from "@/lib/api/advisor-client";
import { formatNumberVi } from "@/lib/formatters/retail";
import { formatUserFacingError } from "@/lib/plain-language";
import type { AdvisorBranchOption } from "@/types/advisor";

const FIELD = `${FILTER_CONTROL} mt-1 w-full`;
const LABEL = "block text-sm font-medium text-on-surface";

/** Attaches a lot and its expiry date to stock that is already on the books; it never adds stock. */
export function LotForm({
  places,
  defaultPlaceId,
  onClose,
  onSaved,
}: {
  places: readonly AdvisorBranchOption[];
  defaultPlaceId: string | null;
  onClose: () => void;
  onSaved: (message: string) => void;
}) {
  const formId = useId();
  const [requestKey] = useState(() => `ui-lot-${crypto.randomUUID()}`);
  const [placeId, setPlaceId] = useState(defaultPlaceId ?? places[0]?.location_id ?? "");
  const [productId, setProductId] = useState("");
  const [lotCode, setLotCode] = useState("");
  const [quantity, setQuantity] = useState("");
  const [madeOn, setMadeOn] = useState("");
  const [expiresOn, setExpiresOn] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function save(event: React.FormEvent) {
    event.preventDefault();
    if (!productId) {
      setError("Hãy chọn mặt hàng của lô này.");
      return;
    }
    if (madeOn && madeOn > expiresOn) {
      setError("Ngày sản xuất phải trước hạn sử dụng.");
      return;
    }
    setBusy(true);
    setError(null);
    try {
      const lot = await postCreateInventoryLot({
        location_id: placeId,
        product_id: productId,
        lot_code: lotCode.trim(),
        quantity: Number(quantity),
        manufactured_date: madeOn || null,
        expiry_date: expiresOn,
        expiry_date_type: "EXPIRY",
        source_type: "OPENING_ASSIGNMENT",
        idempotency_key: requestKey,
      });
      onSaved(
        `Đã ghi lô ${lot.lot_code}: ${formatNumberVi(lot.remaining_quantity)} ${lot.unit ?? "đơn vị"} ${lot.product_name} tại ${lot.location_name}.`,
      );
    } catch (caught) {
      setError(formatUserFacingError(caught));
      setBusy(false);
    }
  }

  return (
    <Dialog
      title="Ghi nhận lô mới"
      subtitle="Gắn hạn dùng cho hàng đang có trong kho, không làm tăng tồn"
      onClose={onClose}
      testId="lot-form"
      footer={
        <div className="flex justify-end gap-2">
          <Button type="button" variant="outline" onClick={onClose}>
            Hủy
          </Button>
          <Button type="submit" form={formId} disabled={busy}>
            {busy ? "Đang lưu…" : "Lưu lô hàng"}
          </Button>
        </div>
      }
    >
      <form
        id={formId}
        onSubmit={(event) => void save(event)}
        className="grid gap-4 sm:grid-cols-2"
      >
        {error ? <LoadError className="sm:col-span-2" message={error} /> : null}
        <div className="sm:col-span-2">
          <span className={LABEL}>Mặt hàng</span>
          <InventoryProductCombobox
            value={productId}
            onChange={setProductId}
            testId="lot-product"
          />
        </div>
        <label className={LABEL}>
          Nơi giữ hàng
          <select
            className={FIELD}
            value={placeId}
            onChange={(event) => setPlaceId(event.target.value)}
          >
            {places.map((place) => (
              <option key={place.location_id} value={place.location_id}>
                {place.location_name}
              </option>
            ))}
          </select>
        </label>
        <label className={LABEL}>
          Mã lô trên bao bì
          <input
            required
            maxLength={64}
            className={FIELD}
            value={lotCode}
            onChange={(event) => setLotCode(event.target.value)}
          />
        </label>
        <label className={LABEL}>
          Số lượng
          <input
            required
            type="number"
            min={1}
            step={1}
            inputMode="numeric"
            className={`${FIELD} tabular-nums`}
            value={quantity}
            onChange={(event) => setQuantity(event.target.value)}
          />
        </label>
        <label className={LABEL}>
          Hạn sử dụng
          <input
            required
            type="date"
            className={`${FIELD} tabular-nums`}
            value={expiresOn}
            onChange={(event) => setExpiresOn(event.target.value)}
          />
        </label>
        <label className={LABEL}>
          Ngày sản xuất (nếu có)
          <input
            type="date"
            className={`${FIELD} tabular-nums`}
            value={madeOn}
            onChange={(event) => setMadeOn(event.target.value)}
          />
        </label>
      </form>
    </Dialog>
  );
}
