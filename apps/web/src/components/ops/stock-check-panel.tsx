"use client";

import { useEffect, useState } from "react";
import { CircleCheck, RefreshCw, TriangleAlert } from "lucide-react";
import { Panel } from "@/components/charts/chart-parts";
import { LoadError } from "@/components/shared/load-state";
import { ToneBadge } from "@/components/shared/tone-badge";
import { Button } from "@/components/ui/button";
import { FormNotice, type Notice } from "@/components/ui/form-notice";
import { Skeleton } from "@/components/ui/skeleton";
import { startStockCheck } from "@/lib/api/ops-client";
import { formatMomentVi, formatNumberVi } from "@/lib/formatters/retail";
import { formatUserFacingError } from "@/lib/plain-language";
import type { RequestState } from "@/lib/use-request";
import { cn } from "@/lib/utils";
import type { StockReconciliationResponse } from "@/types/ops";

const NEXT_STEP: Readonly<Record<string, string>> = {
  LEDGER_VS_STOCK: "Báo quản trị viên tìm thao tác gây lệch. Kiểm kê không xóa được chỗ lệch này.",
  PRODUCT_TOTAL_VS_STOCK: "Tổng được tính lại khi sản phẩm có lần nhập hoặc xuất kế tiếp.",
  ORDERS_VS_ISSUES: "Mở đơn để xem hàng đã giao cho khách chưa.",
  LOTS_VS_STOCK: "Kiểm lại số lô và hạn dùng tại cơ sở.",
};

/** Whether the stock figures agree with the stock ledger, and a button that checks them again now. */
export function StockCheckPanel({ check }: { check: RequestState<StockReconciliationResponse> }) {
  const { data, error, reload } = check;
  const [starting, setStarting] = useState(false);
  const [notice, setNotice] = useState<Notice | null>(null);
  const running = starting || (data?.is_running ?? false);

  useEffect(() => {
    if (!data?.is_running) return;
    const timer = window.setTimeout(reload, 2000);
    return () => window.clearTimeout(timer);
  }, [data, reload]);

  const run = async () => {
    setStarting(true);
    setNotice(null);
    try {
      await startStockCheck();
      reload();
    } catch (reason) {
      setNotice({
        good: false,
        text: formatUserFacingError(reason, "Chưa bắt đầu đối soát được. Vui lòng thử lại."),
      });
    } finally {
      setStarting(false);
    }
  };

  const agrees = data !== null && data.checked_at !== null && data.issue_count === 0;
  const warning = data?.last_run_failed
    ? "Lần đối soát gần nhất chưa hoàn tất."
    : data?.is_overdue
      ? "Đã hơn một ngày chưa đối soát lại."
      : null;
  const Icon = agrees ? CircleCheck : TriangleAlert;

  return (
    <Panel
      title="Đối soát tồn kho"
      note="Tự chạy lúc 2 giờ sáng mỗi ngày"
      testId="stock-check-panel"
      actions={
        data?.can_run ? (
          <Button variant="outline" disabled={running} onClick={() => void run()} data-testid="stock-check-run">
            <RefreshCw className={cn("h-4 w-4", running && "animate-spin")} aria-hidden="true" />
            {running ? "Đang đối soát…" : "Đối soát ngay"}
          </Button>
        ) : null
      }
    >
      {error ? <LoadError message={error} onRetry={reload} /> : null}
      {data ? (
        <div className="space-y-3">
          <FormNotice notice={notice} />
          <div
            role="status"
            className={cn(
              agrees ? "tone-green" : data.checked_at ? "tone-red" : "tone-slate",
              "flex items-center gap-3 rounded-lg bg-[var(--tone-soft)] px-4 py-3",
            )}
          >
            <Icon className="h-6 w-6 shrink-0 text-[var(--tone-text)]" aria-hidden="true" />
            <div className="min-w-0">
              <p className="text-base font-bold text-[var(--tone-text)] tabular-nums">
                {!data.checked_at
                  ? "Chưa có kết quả đối soát"
                  : agrees
                    ? "0 chỗ lệch, số liệu kho khớp nhau"
                    : `${formatNumberVi(data.issue_count)} chỗ lệch cần xem`}
              </p>
              <p className="text-[13px] text-on-surface tabular-nums">
                {data.checked_at ? `Đối soát lúc ${formatMomentVi(data.checked_at)}. ` : ""}
                {warning}
              </p>
            </div>
          </div>
          <ul className="divide-y divide-border">
            {data.checks.map((item) => (
              <li key={item.key} className="py-2.5" data-testid={`stock-check-${item.key}`}>
                <div className="flex items-center justify-between gap-3">
                  <span className="min-w-0 text-sm text-on-surface">{item.title_vi}</span>
                  <ToneBadge tone={item.issue_count > 0 ? "red" : "green"}>
                    {item.issue_count > 0 ? `${formatNumberVi(item.issue_count)} chỗ lệch` : "Khớp"}
                  </ToneBadge>
                </div>
                {item.issue_count > 0 ? (
                  <div className="mt-2 rounded-lg border border-border px-3">
                    {NEXT_STEP[item.key] ? (
                      <p className="pt-2.5 text-[13px] text-text-secondary">{NEXT_STEP[item.key]}</p>
                    ) : null}
                    <ul className="divide-y divide-border">
                      {item.examples.map((example, index) => (
                        <li key={`${example.code}-${index}`} className="py-2.5 text-[13px]">
                          <p className="font-semibold text-on-surface">{example.name}</p>
                          <p className="text-text-secondary">
                            {[example.code, example.location].filter(Boolean).join(" · ")}
                          </p>
                          <p className="text-danger-text tabular-nums">
                            {example.problem_vi} Đúng ra {formatNumberVi(example.expected)}, đang ghi{" "}
                            {formatNumberVi(example.actual)}.
                          </p>
                        </li>
                      ))}
                    </ul>
                  </div>
                ) : null}
              </li>
            ))}
          </ul>
        </div>
      ) : error ? null : (
        <Skeleton className="h-56 rounded-lg" />
      )}
    </Panel>
  );
}
