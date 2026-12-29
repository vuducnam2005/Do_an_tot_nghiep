"use client";

import { useRef, useState } from "react";
import { AlertTriangle, CheckCircle2, Download, FileCheck2, Upload, X } from "lucide-react";
import { splitCostDeclarations } from "@/components/finance/cost-declaration-helpers";
import { MAX_XLSX_UPLOAD_BYTES, readBrowserFileAsBase64 } from "@/components/sales/sales-helpers";
import { Button } from "@/components/ui/button";
import { useDialogA11y } from "@/lib/a11y/use-dialog-a11y";
import { createCostDeclarations, downloadCostDeclarationTemplate, previewCostDeclarationFile } from "@/lib/api/client";
import { formatCurrency, formatNumberVi } from "@/lib/formatters/retail";
import { formatUserFacingError } from "@/lib/plain-language";
import type { CostDeclarationFilePreview, CostDeclarationFileRow, CreateCostDeclarationPayload } from "@/types/finance";
import type { OrgLocationItem } from "@/types/organization";

const FIELD =
  "h-9 w-full rounded-lg border border-border-strong bg-surface px-2.5 text-xs text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary";

interface CostDeclarationFileDrawerProps {
  locations: OrgLocationItem[];
  onClose: () => void;
  onChanged: () => void;
}

interface Progress {
  total: number;
  booked: number;
  refused: { row: string; message: string }[];
}

const formatCost = (value: string) => `${Number(value).toLocaleString("vi-VN", { maximumFractionDigits: 2 })} ₫`;

/** Khai giá vốn cho nhiều mặt hàng từ một tệp Excel: tải tệp mẫu, xem lại, rồi ghi từng phần. */
export function CostDeclarationFileDrawer({ locations, onClose, onChanged }: CostDeclarationFileDrawerProps) {
  const [locationId, setLocationId] = useState("");
  const [reason, setReason] = useState("");
  const [file, setFile] = useState<File | null>(null);
  const [preview, setPreview] = useState<CostDeclarationFilePreview | null>(null);
  const [waiting, setWaiting] = useState<CreateCostDeclarationPayload[][]>([]);
  const [progress, setProgress] = useState<Progress | null>(null);
  const [busy, setBusy] = useState<"template" | "preview" | "booking" | null>(null);
  const [error, setError] = useState("");
  const panelRef = useRef<HTMLDivElement | null>(null);
  const close = () => {
    if (busy !== "booking") onClose();
  };
  useDialogA11y(true, close, panelRef);

  const run = async (what: NonNullable<typeof busy>, failed: string, action: () => Promise<void>) => {
    if (busy) return;
    setBusy(what);
    setError("");
    try {
      await action();
    } catch (err) {
      setError(formatUserFacingError(err, failed));
    } finally {
      setBusy(null);
    }
  };

  /** Đổi tệp hoặc lý do thì kết quả kiểm tra cũ không còn đúng. */
  const edit = (change: () => void) => {
    setError("");
    setPreview(null);
    setProgress(null);
    setWaiting([]);
    change();
  };

  const download = () =>
    run("template", "Không tải được tệp mẫu.", async () => {
      const { blob, filename } = await downloadCostDeclarationTemplate(locationId || undefined);
      const url = URL.createObjectURL(blob);
      const link = document.createElement("a");
      link.href = url;
      link.download = filename;
      link.click();
      URL.revokeObjectURL(url);
    });

  const check = () => {
    if (!file) return setError("Hãy chọn tệp Excel đã điền giá vốn.");
    if (!file.name.toLowerCase().endsWith(".xlsx")) return setError("Chỉ nhận tệp Excel .xlsx.");
    if (file.size > MAX_XLSX_UPLOAD_BYTES) return setError("Tệp Excel không được vượt quá 1,5 MB.");
    if (reason.trim().length < 5) return setError("Hãy nhập lý do khai (tối thiểu 5 ký tự).");
    void run("preview", "Không đọc được tệp.", async () => {
      const next = await previewCostDeclarationFile({
        filename: file.name,
        file_content_base64: await readBrowserFileAsBase64(file),
        reason: reason.trim(),
      });
      setPreview(next);
      setProgress(null);
      setWaiting(splitCostDeclarations(next.entries));
    });
  };

  const book = () =>
    run("booking", "Chưa ghi xong. Bấm Ghi tiếp để ghi phần còn lại, phần đã ghi không bị ghi lại.", async () => {
      const now: Progress = progress ?? { total: preview?.entries.length ?? 0, booked: 0, refused: [] };
      setProgress({ ...now });
      try {
        for (let left = waiting; left.length > 0; left = left.slice(1)) {
          const { results } = await createCostDeclarations(left[0]);
          for (const result of results) {
            if (result.declaration_code) now.booked += 1;
            else now.refused.push({ row: result.idempotency_key.split("-").at(-1) ?? "", message: result.message });
          }
          setProgress({ ...now });
          setWaiting(left.slice(1));
        }
      } finally {
        if (now.booked > 0) onChanged();
      }
    });

  const finished = progress !== null && waiting.length === 0;
  const handled = progress ? progress.booked + progress.refused.length : 0;

  return (
    <div
      className="fixed inset-0 z-50 flex justify-end bg-slate-950/45 backdrop-blur-[1px]"
      role="dialog"
      aria-modal="true"
      aria-labelledby="cost-file-title"
      data-testid="cost-file-drawer"
      onClick={(event) => {
        if (event.target === event.currentTarget) close();
      }}
    >
      <div ref={panelRef} tabIndex={-1} className="flex h-full w-full max-w-2xl flex-col bg-surface shadow-xl">
        <header className="flex items-start justify-between gap-3 border-b border-border p-4">
          <div className="min-w-0">
            <h2 id="cost-file-title" className="text-base font-semibold text-on-surface">
              Khai giá vốn bằng tệp
            </h2>
            <p className="mt-0.5 text-xs text-text-secondary">
              Số tồn và các đơn đã bán giữ nguyên; đơn bán sau này tính lãi theo giá đã khai.
            </p>
          </div>
          <Button type="button" variant="ghost" size="sm" onClick={close} disabled={busy === "booking"} aria-label="Đóng">
            <X className="h-4 w-4" aria-hidden="true" />
          </Button>
        </header>

        <div className="flex-1 space-y-5 overflow-y-auto p-4 text-xs text-text-secondary">
          <section className="space-y-2" aria-labelledby="cost-file-get">
            <h3 id="cost-file-get" className="text-sm font-semibold text-on-surface">
              Tải danh sách hàng chưa có giá vốn
            </h3>
            <div className="flex flex-wrap items-end gap-2">
              <label className="block min-w-48 flex-1 space-y-1 font-medium">
                <span>Cửa hàng hoặc kho</span>
                <select
                  value={locationId}
                  disabled={busy !== null}
                  onChange={(e) => setLocationId(e.target.value)}
                  className={FIELD}
                >
                  <option value="">Tất cả</option>
                  {locations.map((loc) => (
                    <option key={loc.location_id} value={loc.location_id}>
                      {loc.location_name}
                    </option>
                  ))}
                </select>
              </label>
              <Button
                type="button"
                variant="outline"
                size="sm"
                className="h-9"
                disabled={busy !== null}
                onClick={() => void download()}
                data-testid="cost-file-template"
              >
                <Download className="h-4 w-4" aria-hidden="true" />
                <span>{busy === "template" ? "Đang tạo tệp..." : "Tải tệp Excel"}</span>
              </Button>
            </div>
            <p>Điền giá vốn, số chứng từ và ngày chứng từ. Dòng để trống giá vốn được bỏ qua.</p>
          </section>

          <form
            noValidate
            className="space-y-3 border-t border-border pt-4"
            onSubmit={(event) => {
              event.preventDefault();
              check();
            }}
          >
            <h3 className="text-sm font-semibold text-on-surface">Gửi tệp đã điền</h3>
            <label className="block space-y-1 font-medium">
              <span>Tệp Excel (.xlsx)</span>
              <input
                type="file"
                accept=".xlsx"
                disabled={busy !== null}
                onClick={(e) => {
                  // Trình duyệt bỏ qua khi chọn lại tệp cùng tên, nên xóa lựa chọn cũ để nhận được tệp vừa sửa.
                  e.currentTarget.value = "";
                  edit(() => setFile(null));
                }}
                onChange={(e) => {
                  const chosen = e.target.files?.[0] ?? null;
                  edit(() => setFile(chosen));
                }}
                className={`${FIELD} h-auto py-1.5 file:mr-3 file:rounded-md file:border-0 file:bg-surface-subtle file:px-2.5 file:py-1 file:text-xs file:font-medium file:text-on-surface`}
                data-testid="cost-file-input"
              />
            </label>
            <label className="block space-y-1 font-medium">
              <span>Lý do khai</span>
              <input
                type="text"
                maxLength={200}
                value={reason}
                disabled={busy !== null}
                onChange={(e) => edit(() => setReason(e.target.value))}
                className={FIELD}
                data-testid="cost-file-reason"
              />
            </label>
            {!preview ? (
              <Button type="submit" variant="primary" size="sm" disabled={busy !== null} data-testid="cost-file-check">
                <Upload className="h-4 w-4" aria-hidden="true" />
                <span>{busy === "preview" ? "Đang kiểm tra..." : "Kiểm tra tệp"}</span>
              </Button>
            ) : null}
          </form>

          {preview ? <PreviewResult preview={preview} /> : null}

          {progress ? (
            <section className="space-y-2" aria-live="polite" data-testid="cost-file-progress">
              <div
                role="progressbar"
                aria-label="Tiến độ ghi phiếu"
                aria-valuemin={0}
                aria-valuemax={progress.total}
                aria-valuenow={handled}
                className="h-2 overflow-hidden rounded-full bg-surface-subtle"
              >
                <div
                  className="h-full rounded-full bg-primary"
                  style={{ width: `${progress.total > 0 ? (handled / progress.total) * 100 : 0}%` }}
                />
              </div>
              <p className={finished ? "flex items-center gap-1.5 font-medium text-success-text" : ""}>
                {finished ? <CheckCircle2 className="h-4 w-4" aria-hidden="true" /> : null}
                <span>
                  Đã ghi {formatNumberVi(progress.booked)} / {formatNumberVi(progress.total)} phiếu
                  {progress.refused.length > 0 ? `, ${formatNumberVi(progress.refused.length)} dòng chưa ghi được` : ""}.
                </span>
              </p>
              {progress.refused.length > 0 ? (
                <div className="space-y-1 rounded-lg border border-warning-border bg-warning-bg p-3 text-warning-text">
                  <p>Tồn kho đã thay đổi sau khi kiểm tra. Chọn lại chính tệp này để khai phần còn thiếu.</p>
                  <ul className="max-h-40 space-y-1 overflow-y-auto">
                    {progress.refused.map((r) => (
                      <li key={r.row}>
                        Dòng {r.row}: {r.message}
                      </li>
                    ))}
                  </ul>
                </div>
              ) : null}
            </section>
          ) : null}

          {error ? (
            <p role="alert" className="rounded-lg border border-danger-border bg-danger-bg p-2.5 text-danger-text">
              {error}
            </p>
          ) : null}
        </div>

        {waiting.length > 0 || finished ? (
          <footer className="flex flex-wrap items-center justify-between gap-2 border-t border-border p-4 text-xs text-text-secondary">
            <p className="min-w-0 flex-1">
              {busy === "booking"
                ? "Giữ trang này mở đến khi ghi xong."
                : finished
                  ? "Phiếu nằm trong mục Khai giá của từng mặt hàng."
                  : "Phiếu khai nhầm phải hủy theo từng mặt hàng, và chỉ khi hàng đó chưa bán, nhập hoặc chuyển."}
            </p>
            {finished ? (
              <Button type="button" variant="primary" size="sm" onClick={onClose}>
                Xong
              </Button>
            ) : (
              <Button
                type="button"
                variant="primary"
                size="sm"
                disabled={busy !== null}
                onClick={() => void book()}
                data-testid="cost-file-book"
              >
                <FileCheck2 className="h-4 w-4" aria-hidden="true" />
                <span>
                  {busy === "booking"
                    ? "Đang ghi..."
                    : progress
                      ? "Ghi tiếp"
                      : `Ghi ${formatNumberVi(preview?.entries.length ?? 0)} phiếu`}
                </span>
              </Button>
            )}
          </footer>
        ) : null}
      </div>
    </div>
  );
}

function PreviewResult({ preview }: { preview: CostDeclarationFilePreview }) {
  const skipped = [
    preview.unpriced_rows > 0 ? `${formatNumberVi(preview.unpriced_rows)} dòng chưa điền giá` : "",
    preview.already_costed_rows > 0 ? `${formatNumberVi(preview.already_costed_rows)} dòng đã có đủ giá vốn` : "",
  ].filter(Boolean);
  const usable = preview.error_rows === 0 && preview.entries.length > 0;
  return (
    <section className="space-y-3 border-t border-border pt-4" aria-labelledby="cost-file-result" data-testid="cost-file-result">
      <h3 id="cost-file-result" className="text-sm font-semibold text-on-surface">
        {preview.error_rows > 0
          ? `${formatNumberVi(preview.error_rows)} dòng cần sửa`
          : usable
            ? "Tệp dùng được"
            : "Không có dòng nào để khai"}
      </h3>
      {usable ? (
        <dl className="grid grid-cols-1 gap-3 rounded-lg border border-border p-3 sm:grid-cols-3">
          {[
            ["Mặt hàng", formatNumberVi(preview.products_count)],
            ["Số lượng", formatNumberVi(preview.total_units)],
            ["Tổng giá vốn", formatCurrency(Math.round(Number(preview.total_value)), "VND")],
          ].map(([label, value]) => (
            <div key={label}>
              <dt>{label}</dt>
              <dd className="text-sm font-semibold text-on-surface tabular-nums">{value}</dd>
            </div>
          ))}
        </dl>
      ) : null}
      {skipped.length > 0 ? <p>Bỏ qua {skipped.join(" và ")}.</p> : null}
      {preview.error_rows > 0 ? (
        <>
          <p>Sửa các dòng dưới đây trong tệp rồi chọn lại tệp. Chưa có gì được ghi.</p>
          <RowTable rows={preview.errors} total={preview.error_rows} last="Cần sửa" />
        </>
      ) : null}
      {usable && preview.above_selling_price_rows > 0 ? (
        <div className="space-y-2">
          <p className="flex items-start gap-1.5 text-warning-text">
            <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
            <span>
              {formatNumberVi(preview.above_selling_price_rows)} dòng có giá vốn cao hơn giá bán. Hãy đối chiếu lại chứng từ trước
              khi ghi.
            </span>
          </p>
          <RowTable rows={preview.above_selling_price} total={preview.above_selling_price_rows} last="So với giá bán" />
        </div>
      ) : null}
      {usable ? (
        <div className="space-y-2">
          <p>Các dòng đầu tiên, để đối chiếu với tệp:</p>
          <RowTable rows={preview.sample} total={preview.sample.length} />
        </div>
      ) : null}
    </section>
  );
}

function RowTable({ rows, total, last }: { rows: CostDeclarationFileRow[]; total: number; last?: string }) {
  return (
    <div className="max-h-72 overflow-auto rounded-lg border border-border">
      <table className="w-full divide-y divide-border text-left">
        <thead className="sticky top-0 bg-surface-subtle">
          <tr>
            <th className="px-2.5 py-2 font-medium">Dòng</th>
            <th className="px-2.5 py-2 font-medium">Mặt hàng</th>
            {last !== "Cần sửa" ? (
              <>
                <th className="px-2.5 py-2 text-right font-medium">Số lượng</th>
                <th className="px-2.5 py-2 text-right font-medium">Giá vốn</th>
              </>
            ) : null}
            {last ? <th className="px-2.5 py-2 font-medium">{last}</th> : null}
          </tr>
        </thead>
        <tbody className="divide-y divide-border">
          {rows.map((row) => (
            <tr key={row.row_number} className="align-top">
              <td className="px-2.5 py-2 tabular-nums">{row.row_number}</td>
              <td className="px-2.5 py-2">
                <span className="block font-mono text-on-surface">{row.product_code || "Thiếu mã"}</span>
                <span className="block">{row.product_name}</span>
              </td>
              {last !== "Cần sửa" ? (
                <>
                  <td className="px-2.5 py-2 text-right tabular-nums">{formatNumberVi(row.units ?? 0)}</td>
                  <td className="px-2.5 py-2 text-right whitespace-nowrap text-on-surface tabular-nums">
                    {formatCost(row.unit_cost ?? "0")}
                  </td>
                </>
              ) : null}
              {last ? <td className="px-2.5 py-2">{row.message}</td> : null}
            </tr>
          ))}
        </tbody>
      </table>
      {total > rows.length ? (
        <p className="border-t border-border px-2.5 py-2">
          Đang hiện {formatNumberVi(rows.length)} trong {formatNumberVi(total)} dòng.
        </p>
      ) : null}
    </div>
  );
}
