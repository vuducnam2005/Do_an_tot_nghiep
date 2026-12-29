"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { FileBarChart } from "lucide-react";
import { formatDateVi } from "@/lib/formatters/retail";
import { cn } from "@/lib/utils";
import type { OrderReportState, OrderReportStatus as Status } from "@/types/report-status";
import { adminFetch } from "./api";
import { formatVnd } from "./labels";

const TONE: Record<OrderReportState, string> = {
  NOT_COUNTED: "bg-[#F1F5F9] text-[#334155]",
  RECORDED: "bg-[#E9F7EE] text-[#0B5329]",
  UPDATING: "bg-blue-50 text-blue-800",
  UPDATED: "bg-[#E9F7EE] text-[#0B5329]",
  INCOMPLETE: "bg-amber-50 text-amber-900",
  FAILED: "bg-rose-50 text-rose-800",
};

function StateLabel({ state, label }: { state: OrderReportState; label: string }) {
  return (
    <span className={cn("rounded-full px-2 py-0.5 text-[11px] font-semibold whitespace-nowrap", TONE[state])}>
      {label}
    </span>
  );
}

/** Đơn này và các lần trả của nó đã vào báo cáo doanh thu tới đâu. Đặt key theo mã đơn và trạng thái đơn. */
export function OrderReportStatusCard({
  orderId,
  canOpenReturns,
}: {
  orderId: string;
  canOpenReturns: boolean;
}) {
  const [status, setStatus] = useState<Status | null>(null);
  const [failed, setFailed] = useState(false);
  const [tick, setTick] = useState(0);

  useEffect(() => {
    let active = true;
    let timer: number | null = null;
    adminFetch<{ report_status: Status }>(`/api/v1/commerce/admin/orders/${encodeURIComponent(orderId)}`)
      .then(({ report_status: next }) => {
        if (!active) return;
        setStatus(next);
        setFailed(false);
        const moving = [next, ...next.returns].some((item) => item.state === "UPDATING" || item.state === "INCOMPLETE");
        if (moving) timer = window.setTimeout(() => setTick((n) => n + 1), 5_000);
      })
      .catch(() => {
        if (active) setFailed(true);
      });
    return () => {
      active = false;
      if (timer !== null) window.clearTimeout(timer);
    };
  }, [orderId, tick]);

  return (
    <div className="rounded-xl border border-[#E3EDE7] p-3 text-xs" data-testid="order-report-status">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <p className="flex items-center gap-1.5 font-semibold text-[#44403C]">
          <FileBarChart className="h-3.5 w-3.5 text-[#15803D]" aria-hidden="true" />
          Báo cáo doanh thu
        </p>
        {status ? <StateLabel state={status.state} label={status.state_label_vi} /> : null}
      </div>
      {!status && !failed ? <p className="mt-1.5 text-[#475569]">Đang kiểm tra…</p> : null}
      {failed ? (
        <p className="mt-1.5 text-rose-700" role="alert">
          Chưa kiểm tra được đơn này đã vào báo cáo hay chưa.{" "}
          <button type="button" onClick={() => setTick((n) => n + 1)} className="font-semibold underline">
            Thử lại
          </button>
        </p>
      ) : null}
      {status?.sale_date ? (
        <p className="mt-1.5 text-[#475569] tabular-nums">Tính vào doanh thu ngày {formatDateVi(status.sale_date)}.</p>
      ) : null}
      {status?.state === "NOT_COUNTED" ? (
        <p className="mt-1.5 text-[#475569]">Đơn được tính sau khi hoàn tất giao nhận và đã thu tiền.</p>
      ) : null}
      {status && status.returns.length > 0 ? (
        <ul className="mt-2 space-y-1.5 border-t border-[#E3EDE7] pt-2">
          {status.returns.map((item) => (
            <li key={item.return_id} className="flex flex-wrap items-center justify-between gap-x-2 gap-y-1">
              <span className="text-[#334155] tabular-nums">
                {canOpenReturns ? (
                  <Link
                    href={`/finance?tab=returns&return_id=${encodeURIComponent(item.return_id)}`}
                    className="font-mono font-semibold text-[#15803D] hover:underline"
                  >
                    {item.return_code}
                  </Link>
                ) : (
                  <span className="font-mono font-semibold">{item.return_code}</span>
                )}{" "}
                · trả ngày {formatDateVi(item.return_date)} · giảm {formatVnd(item.returned_revenue_vnd)}
              </span>
              <StateLabel state={item.state} label={item.state_label_vi} />
            </li>
          ))}
        </ul>
      ) : null}
    </div>
  );
}
