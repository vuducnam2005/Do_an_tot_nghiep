"use client";

import { useEffect, useState } from "react";
import { AlertTriangle, CheckCircle2, FileUp, Plus, X } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  postCommitInventoryLotsCsv,
  postCreateInventoryLot,
  postPreviewInventoryLotsCsv,
} from "@/lib/api/advisor-client";
import { formatUserFacingError } from "@/lib/plain-language";
import type {
  AdvisorBranchOption,
  ExpiryDateType,
  LotCsvImportPreviewResponse,
} from "@/types/advisor";

interface LotEntryModalProps {
  open: boolean;
  branches: AdvisorBranchOption[];
  defaultLocationId: string;
  defaultProductId?: string;
  onClose: () => void;
  onSuccess: (message: string) => void;
}

const SAMPLE_CSV = `location_code,product_id,lot_code,quantity,manufactured_date,expiry_date,expiry_date_type,note
CỬA_HÀNG_AN_BÌNH,PRD-001,LO-2026-01,10,2026-10-01,2026-12-28,EXPIRY,Gắn hạn lô nhập đầu kỳ`;

export function LotEntryModal({
  open,
  branches,
  defaultLocationId,
  defaultProductId,
  onClose,
  onSuccess,
}: LotEntryModalProps) {
  const [mode, setMode] = useState<"single" | "csv">("single");
  const [locationId, setLocationId] = useState(
    defaultLocationId || branches[0]?.location_id || "",
  );
  const [productId, setProductId] = useState(defaultProductId ?? "");
  const [lotCode, setLotCode] = useState("");
  const [quantity, setQuantity] = useState("1");
  const [mfgDate, setMfgDate] = useState("");
  const [expiryDate, setExpiryDate] = useState("");
  const [expiryType, setExpiryType] = useState<ExpiryDateType>("EXPIRY");
  const [note, setNote] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [errorMsg, setErrorMsg] = useState("");

  // CSV state
  const [csvText, setCsvText] = useState("");
  const [csvPreview, setCsvPreview] =
    useState<LotCsvImportPreviewResponse | null>(null);

  useEffect(() => {
    if (!open) return;
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape") onClose();
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [open, onClose]);

  if (!open) return null;

  const effectiveLocId = locationId || branches[0]?.location_id || "";

  async function handleSingleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setErrorMsg("");
    const qtyNum = Number(quantity);
    if (!effectiveLocId) {
      setErrorMsg("Vui lòng chọn chi nhánh hoặc kho.");
      return;
    }
    if (!productId.trim() || !lotCode.trim() || !Number.isInteger(qtyNum) || qtyNum <= 0) {
      setErrorMsg("Vui lòng nhập đầy đủ mã mặt hàng, mã lô và số lượng nguyên dương.");
      return;
    }
    setSubmitting(true);
    try {
      const idemKey = `ui-lot-${Date.now()}-${Math.random().toString(16).slice(2, 8)}`;
      const created = await postCreateInventoryLot({
        location_id: effectiveLocId,
        product_id: productId.trim(),
        lot_code: lotCode.trim(),
        quantity: qtyNum,
        manufactured_date: mfgDate || null,
        expiry_date: expiryDate || null,
        expiry_date_type: expiryDate ? expiryType : "NONE",
        source_type: "OPENING_ASSIGNMENT",
        note: note.trim() || null,
        idempotency_key: idemKey,
      });
      onSuccess(
        `Đã gắn lô ${created.lot_code} (${created.remaining_quantity} đơn vị) cho ${created.product_name} tại ${created.location_name}.`,
      );
      onClose();
    } catch (err) {
      setErrorMsg(formatUserFacingError(err));
    } finally {
      setSubmitting(false);
    }
  }

  async function handlePreviewCsv() {
    setErrorMsg("");
    if (!csvText.trim()) {
      setErrorMsg("Vui lòng dán hoặc tải nội dung tệp CSV danh sách lô.");
      return;
    }
    setSubmitting(true);
    try {
      const res = await postPreviewInventoryLotsCsv({
        csv_content: csvText,
        default_location_id: effectiveLocId || null,
      });
      setCsvPreview(res);
    } catch (err) {
      setErrorMsg(formatUserFacingError(err));
      setCsvPreview(null);
    } finally {
      setSubmitting(false);
    }
  }

  async function handleCommitCsv() {
    if (!csvPreview?.can_commit) return;
    setErrorMsg("");
    setSubmitting(true);
    try {
      const idemKey = `ui-csv-${Date.now()}-${Math.random().toString(16).slice(2, 8)}`;
      const res = await postCommitInventoryLotsCsv({
        csv_content: csvText,
        default_location_id: effectiveLocId || null,
        idempotency_key: idemKey,
      });
      onSuccess(
        `Đã nhập ${res.created_lots_count} lô hàng (${res.total_assigned_units} đơn vị đối soát theo tồn kho hiện có).`,
      );
      onClose();
    } catch (err) {
      setErrorMsg(formatUserFacingError(err));
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/45 p-4"
      role="dialog"
      aria-modal="true"
      aria-labelledby="lot-entry-modal-title"
      data-testid="lot-entry-modal"
    >
      <div className="max-h-[90vh] w-full max-w-2xl overflow-y-auto rounded-2xl border border-border bg-surface shadow-xl">
        <div className="flex items-center justify-between border-b border-border px-5 py-3.5">
          <div>
            <h2
              id="lot-entry-modal-title"
              className="text-base font-semibold text-on-surface"
            >
              Gắn lô & hạn sử dụng theo tồn kho hiện có
            </h2>
            <p className="text-xs text-text-secondary">
              Tổng số lượng các lô luôn được đối soát không vượt tồn hiện tại, không làm nhân đôi sổ tồn
            </p>
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label="Đóng hộp thoại nhập lô"
            className="rounded-lg p-1.5 text-text-secondary hover:bg-neutral hover:text-on-surface"
          >
            <X className="h-4 w-4" aria-hidden="true" />
          </button>
        </div>

        <div className="space-y-4 p-5">
          <div className="flex items-center gap-2">
            <Button
              size="sm"
              variant={mode === "single" ? "primary" : "outline"}
              onClick={() => {
                setMode("single");
                setErrorMsg("");
              }}
            >
              <Plus className="h-3.5 w-3.5" aria-hidden="true" />
              <span>Nhập từng lô</span>
            </Button>
            <Button
              size="sm"
              variant={mode === "csv" ? "primary" : "outline"}
              onClick={() => {
                setMode("csv");
                setErrorMsg("");
              }}
            >
              <FileUp className="h-3.5 w-3.5" aria-hidden="true" />
              <span>Nhập hàng loạt bằng CSV</span>
            </Button>
          </div>

          {errorMsg ? (
            <div className="flex items-start gap-2 rounded-lg border border-red-200 bg-red-50 p-3 text-xs text-red-800">
              <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
              <span>{errorMsg}</span>
            </div>
          ) : null}

          {mode === "single" ? (
            <form onSubmit={handleSingleSubmit} className="space-y-3.5">
              <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                <label className="space-y-1 text-xs">
                  <span className="font-medium text-on-surface">
                    Chi nhánh / Kho *
                  </span>
                  <select
                    value={effectiveLocId}
                    onChange={(e) => setLocationId(e.target.value)}
                    className="h-9 w-full rounded-lg border border-border bg-surface px-2.5 text-xs text-on-surface"
                    data-testid="lot-modal-location"
                  >
                    {branches.map((b) => (
                      <option key={b.location_id} value={b.location_id}>
                        {b.location_name}
                      </option>
                    ))}
                  </select>
                </label>

                <label className="space-y-1 text-xs">
                  <span className="font-medium text-on-surface">
                    Mã mặt hàng *
                  </span>
                  <input
                    type="text"
                    value={productId}
                    onChange={(e) => setProductId(e.target.value)}
                    placeholder="Ví dụ: PRD-001"
                    className="h-9 w-full rounded-lg border border-border bg-surface px-2.5 text-xs text-on-surface"
                    data-testid="lot-modal-product-id"
                    required
                  />
                </label>

                <label className="space-y-1 text-xs">
                  <span className="font-medium text-on-surface">Mã lô *</span>
                  <input
                    type="text"
                    value={lotCode}
                    onChange={(e) => setLotCode(e.target.value)}
                    placeholder="Ví dụ: LO-2026-12A"
                    className="h-9 w-full rounded-lg border border-border bg-surface px-2.5 text-xs text-on-surface"
                    data-testid="lot-modal-lot-code"
                    required
                  />
                </label>

                <label className="space-y-1 text-xs">
                  <span className="font-medium text-on-surface">
                    Số lượng gắn lô *
                  </span>
                  <input
                    type="number"
                    min={1}
                    step={1}
                    value={quantity}
                    onChange={(e) => setQuantity(e.target.value)}
                    className="h-9 w-full rounded-lg border border-border bg-surface px-2.5 text-xs tabular-nums text-on-surface"
                    data-testid="lot-modal-quantity"
                    required
                  />
                </label>

                <label className="space-y-1 text-xs">
                  <span className="font-medium text-on-surface">
                    Ngày sản xuất (tùy chọn)
                  </span>
                  <input
                    type="date"
                    value={mfgDate}
                    onChange={(e) => setMfgDate(e.target.value)}
                    className="h-9 w-full rounded-lg border border-border bg-surface px-2.5 text-xs text-on-surface"
                  />
                </label>

                <label className="space-y-1 text-xs">
                  <span className="font-medium text-on-surface">
                    Ngày hết hạn / Tốt nhất trước
                  </span>
                  <input
                    type="date"
                    value={expiryDate}
                    onChange={(e) => setExpiryDate(e.target.value)}
                    className="h-9 w-full rounded-lg border border-border bg-surface px-2.5 text-xs text-on-surface"
                    data-testid="lot-modal-expiry-date"
                  />
                </label>

                <label className="space-y-1 text-xs sm:col-span-2">
                  <span className="font-medium text-on-surface">
                    Loại mốc hạn dùng
                  </span>
                  <select
                    value={expiryType}
                    onChange={(e) =>
                      setExpiryType(e.target.value as ExpiryDateType)
                    }
                    className="h-9 w-full rounded-lg border border-border bg-surface px-2.5 text-xs text-on-surface"
                  >
                    <option value="EXPIRY">Hạn sử dụng bắt buộc (HSD)</option>
                    <option value="BEST_BEFORE">Sử dụng tốt nhất trước ngày</option>
                    <option value="NONE">Mặt hàng không áp dụng hạn dùng</option>
                  </select>
                </label>

                <label className="space-y-1 text-xs sm:col-span-2">
                  <span className="font-medium text-on-surface">
                    Ghi chú kiểm kho (tùy chọn)
                  </span>
                  <input
                    type="text"
                    value={note}
                    onChange={(e) => setNote(e.target.value)}
                    placeholder="Ví dụ: Kiểm đếm kệ quầy thực phẩm khô"
                    className="h-9 w-full rounded-lg border border-border bg-surface px-2.5 text-xs text-on-surface"
                  />
                </label>
              </div>

              <div className="flex items-center justify-end gap-2 border-t border-border pt-3">
                <Button type="button" variant="outline" size="sm" onClick={onClose}>
                  Hủy
                </Button>
                <Button
                  type="submit"
                  size="sm"
                  disabled={submitting}
                  data-testid="lot-modal-submit-btn"
                >
                  {submitting ? "Đang lưu…" : "Lưu thông tin lô"}
                </Button>
              </div>
            </form>
          ) : (
            <div className="space-y-3">
              <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
                <span className="text-text-secondary">
                  Cột hỗ trợ: <code>location_code</code>, <code>product_id</code>,{" "}
                  <code>lot_code</code>, <code>quantity</code>,{" "}
                  <code>manufactured_date</code>, <code>expiry_date</code>
                </span>
                <button
                  type="button"
                  onClick={() => setCsvText(SAMPLE_CSV)}
                  className="font-medium text-primary hover:underline"
                >
                  Điền mẫu tham khảo
                </button>
              </div>

              <textarea
                rows={6}
                value={csvText}
                onChange={(e) => {
                  setCsvText(e.target.value);
                  setCsvPreview(null);
                }}
                placeholder="Dán nội dung CSV danh sách lô hàng tại đây..."
                className="w-full rounded-lg border border-border bg-surface p-2.5 font-mono text-xs text-on-surface"
              />

              {csvPreview ? (
                <div className="space-y-2 rounded-lg border border-border bg-surface-subtle/50 p-3 text-xs">
                  <div className="flex flex-wrap items-center gap-2">
                    <Badge variant="success">
                      Hợp lệ: {csvPreview.valid_rows}
                    </Badge>
                    <Badge
                      variant={csvPreview.error_rows > 0 ? "danger" : "neutral"}
                    >
                      Lỗi: {csvPreview.error_rows}
                    </Badge>
                    {csvPreview.can_commit ? (
                      <span className="inline-flex items-center gap-1 font-medium text-emerald-700">
                        <CheckCircle2 className="h-3.5 w-3.5" aria-hidden="true" />
                        Sẵn sàng ghi nhận
                      </span>
                    ) : null}
                  </div>
                  <div className="max-h-40 overflow-auto">
                    <table className="w-full text-left text-[11px]">
                      <thead>
                        <tr className="border-b border-border text-text-secondary">
                          <th className="py-1 pr-2">Dòng</th>
                          <th className="px-2 py-1">Mã hàng / Lô</th>
                          <th className="px-2 py-1 text-right">SL</th>
                          <th className="py-1 pl-2">Kết quả</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-border">
                        {csvPreview.rows.map((r) => (
                          <tr key={r.row_number}>
                            <td className="py-1 pr-2">{r.row_number}</td>
                            <td className="px-2 py-1">
                              {r.product_id} / {r.lot_code}
                            </td>
                            <td className="px-2 py-1 text-right tabular-nums">
                              {r.quantity ?? "—"}
                            </td>
                            <td className="py-1 pl-2">
                              {r.status === "VALID" ? (
                                <span className="text-emerald-700">Hợp lệ</span>
                              ) : (
                                <span className="text-red-700">
                                  {r.error_message_vi}
                                </span>
                              )}
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                </div>
              ) : null}

              <div className="flex items-center justify-end gap-2 border-t border-border pt-3">
                <Button type="button" variant="outline" size="sm" onClick={onClose}>
                  Hủy
                </Button>
                <Button
                  type="button"
                  variant="outline"
                  size="sm"
                  disabled={submitting}
                  onClick={() => void handlePreviewCsv()}
                >
                  Kiểm tra hợp lệ
                </Button>
                <Button
                  type="button"
                  size="sm"
                  disabled={submitting || !csvPreview?.can_commit}
                  onClick={() => void handleCommitCsv()}
                >
                  {submitting ? "Đang nhập…" : "Xác nhận nhập lô"}
                </Button>
              </div>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
