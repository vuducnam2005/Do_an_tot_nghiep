import { AlertTriangle, CalendarCheck, CalendarClock } from "lucide-react";
import type { SaleDateProblem, SaleDateState } from "@/components/sales/sales-helpers";
import { formatDateVi } from "@/lib/formatters/retail";

interface SaleDateNoticeProps {
  /** Prefix of the element ids; the date input points at `${id}-status`. */
  id: string;
  state: SaleDateState;
  saleDate: string;
  businessDate: string;
  reason: string;
  onReasonChange: (value: string) => void;
  problem: SaleDateProblem | null;
  fixLabel: string;
  onFix: () => void;
  disabled?: boolean;
}

/** What the chosen sale date means, why it is refused, and the reason field when it lies in the past. */
export function SaleDateNotice({
  id,
  state,
  saleDate,
  businessDate,
  reason,
  onReasonChange,
  problem,
  fixLabel,
  onFix,
  disabled,
}: SaleDateNoticeProps) {
  if (!businessDate || !saleDate) {
    return null;
  }
  const refused = state === "future" || state === "denied";
  const Icon = state === "today" ? CalendarCheck : refused ? AlertTriangle : CalendarClock;
  const text = {
    today: `Hôm nay, ${formatDateVi(businessDate)} (giờ Việt Nam)`,
    future: "Không thể xác nhận đơn cho ngày trong tương lai. Đơn vẫn lưu nháp được.",
    denied: "Bạn không có quyền ghi lùi ngày bán.",
    allowed: `Ghi lùi ngày: doanh thu tính vào ${formatDateVi(saleDate)}, hàng vẫn xuất kho hôm nay.`,
  }[state];
  const dateProblem = problem?.field === "date" ? problem.message : null;
  const reasonProblem = problem?.field === "reason" ? problem.message : null;

  return (
    <div className="space-y-2 text-xs" data-testid={`${id}-notice`}>
      <div
        id={`${id}-status`}
        tabIndex={-1}
        role={refused || dateProblem ? "alert" : "status"}
        className={
          state === "today" && !dateProblem
            ? "flex items-center gap-1.5 text-text-secondary"
            : refused || dateProblem
              ? "flex flex-wrap items-center gap-x-2 gap-y-1 rounded-lg border border-danger-border bg-danger-bg px-2.5 py-2 text-danger-text"
              : "flex flex-wrap items-center gap-x-2 gap-y-1 rounded-lg border border-warning-border bg-warning-bg px-2.5 py-2 text-warning-text"
        }
      >
        <Icon className="h-4 w-4 shrink-0" aria-hidden="true" />
        <span className="min-w-0 flex-1">{refused ? text : (dateProblem ?? text)}</span>
        {state !== "today" ? (
          <button
            type="button"
            onClick={onFix}
            disabled={disabled}
            className="cursor-pointer rounded font-semibold underline underline-offset-2 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary disabled:opacity-50"
            data-testid={`${id}-fix`}
          >
            {fixLabel}
          </button>
        ) : null}
      </div>

      {state === "allowed" ? (
        <div>
          <label htmlFor={`${id}-reason`} className="mb-1 block font-medium text-text-secondary">
            Lý do ghi lùi ngày (bắt buộc)
          </label>
          <input
            id={`${id}-reason`}
            type="text"
            maxLength={200}
            required
            value={reason}
            disabled={disabled}
            onChange={(e) => onReasonChange(e.target.value)}
            placeholder="VD: Mất mạng chiều hôm qua nên nhập bù"
            aria-invalid={reasonProblem !== null}
            aria-describedby={reasonProblem ? `${id}-reason-error` : undefined}
            className="h-9 w-full scroll-mb-40 rounded-lg border border-border-strong bg-surface px-2.5 text-sm text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary aria-invalid:border-danger-text"
            data-testid={`${id}-reason`}
          />
          {reasonProblem ? (
            <p id={`${id}-reason-error`} role="alert" className="mt-1 text-danger-text">
              {reasonProblem}
            </p>
          ) : null}
        </div>
      ) : null}
    </div>
  );
}
