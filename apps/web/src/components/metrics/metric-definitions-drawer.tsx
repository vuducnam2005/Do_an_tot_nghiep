"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import {
  AlertTriangle,
  BookOpen,
  CalendarDays,
  RefreshCw,
  ShieldCheck,
  X,
} from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { useDialogA11y } from "@/lib/a11y/use-dialog-a11y";
import { fetchMetricDefinitions } from "@/lib/api/client";
import { formatDateVi } from "@/lib/formatters/retail";
import { formatUserFacingError } from "@/lib/plain-language";
import type {
  MetricDefinitionsResponse,
  MetricGrain,
  MetricNullPolicy,
} from "@/types/metrics";

interface MetricDefinitionsDrawerProps {
  open: boolean;
  onClose: () => void;
}

const GRAIN_LABELS: Record<MetricGrain, string> = {
  day: "Theo ngày",
  week: "Theo tuần",
  month: "Theo tháng",
  year: "Theo năm",
};

const DIMENSION_LABELS: Record<string, string> = {
  date_range: "Khoảng thời gian",
  category: "Danh mục",
  product_id: "Sản phẩm",
  channel: "Kênh bán hàng",
  location_id: "Mã đơn vị / chi nhánh",
  store_id: "Mã cửa hàng",
};

function mapNullPolicyLabel(policy: MetricNullPolicy): string {
  if (policy === "NULL_WHEN_ZERO_DENOMINATOR") {
    return "Giữ trống nếu chưa phát sinh đơn hàng (không chia cho 0).";
  }
  return "Trả giá trị 0 khi phạm vi lọc chưa có giao dịch.";
}

export function MetricDefinitionsDrawer({
  open,
  onClose,
}: MetricDefinitionsDrawerProps) {
  const [status, setStatus] = useState<"idle" | "loading" | "ready" | "error">(
    "idle",
  );
  const [data, setData] = useState<MetricDefinitionsResponse | null>(null);
  const [errorMessage, setErrorMessage] = useState("");
  const abortRef = useRef<AbortController | null>(null);
  const drawerRef = useRef<HTMLElement | null>(null);
  const closeBtnRef = useRef<HTMLButtonElement | null>(null);

  useDialogA11y(open, onClose, drawerRef);

  const loadDefinitions = useCallback(async () => {
    abortRef.current?.abort();
    const controller = new AbortController();
    abortRef.current = controller;

    try {
      const response = await fetchMetricDefinitions(controller.signal);
      if (controller.signal.aborted) {
        return;
      }
      setData(response);
      setErrorMessage("");
      setStatus("ready");
    } catch (error) {
      if (error instanceof DOMException && error.name === "AbortError") {
        return;
      }
      setErrorMessage(
        formatUserFacingError(
          error,
          "Không thể tải danh mục định nghĩa chỉ số lúc này.",
        ),
      );
      setStatus("error");
    }
  }, []);

  useEffect(() => {
    if (!open || data) {
      return;
    }

    const timer = window.setTimeout(() => {
      setStatus("loading");
      void loadDefinitions();
    }, 0);

    return () => {
      window.clearTimeout(timer);
    };
  }, [data, loadDefinitions, open]);

  useEffect(() => {
    return () => {
      abortRef.current?.abort();
    };
  }, []);

  if (!open) {
    return null;
  }

  return (
    <div
      className="fixed inset-0 z-50 flex justify-end"
      role="dialog"
      aria-modal="true"
      aria-label="Định nghĩa chỉ số kinh doanh"
    >
      <div
        className="fixed inset-0 bg-navy-900/45 backdrop-blur-[1px]"
        onClick={onClose}
      />

      <aside
        ref={drawerRef}
        tabIndex={-1}
        className="relative z-10 flex h-full w-full max-w-xl flex-col border-l border-border bg-surface shadow-2xl focus:outline-none"
      >
        <div className="flex items-start justify-between gap-3 border-b border-border px-5 py-4">
          <div className="flex items-start gap-2.5">
            <div
              className="mt-0.5 flex h-9 w-9 shrink-0 items-center justify-center rounded-lg bg-primary-soft text-primary"
              aria-hidden="true"
            >
              <BookOpen className="h-4.5 w-4.5" strokeWidth={1.75} />
            </div>
            <div>
              <h2 className="text-base font-semibold text-on-surface">
                Định nghĩa chỉ số kinh doanh
              </h2>
              <p className="mt-0.5 text-xs text-text-muted">
                Quy ước tính toán thống nhất trên Tổng quan, Phân tích, Báo cáo và Trợ lý phân tích
              </p>
            </div>
          </div>

          <Button
            ref={closeBtnRef}
            variant="ghost"
            size="icon"
            onClick={onClose}
            aria-label="Đóng bảng định nghĩa chỉ số"
            className="h-9 w-9 shrink-0"
          >
            <X className="h-4 w-4" aria-hidden="true" />
          </Button>
        </div>

        <div className="flex-1 space-y-4 overflow-y-auto px-5 py-4">
          {status === "loading" || (status === "idle" && !data) ? (
            <div className="space-y-3" aria-label="Đang tải định nghĩa chỉ số">
              <Skeleton className="h-20 w-full rounded-xl" />
              <Skeleton className="h-36 w-full rounded-xl" />
              <Skeleton className="h-36 w-full rounded-xl" />
            </div>
          ) : status === "error" ? (
            <div
              role="alert"
              className="rounded-xl border border-danger-border bg-danger-bg/60 p-4 text-xs text-danger-text"
            >
              <div className="flex items-start gap-2.5">
                <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
                <div className="space-y-2">
                  <p className="font-semibold">Không thể tải định nghĩa chỉ số</p>
                  <p>{errorMessage}</p>
                  <Button
                    variant="outline"
                    size="sm"
                    onClick={() => {
                      setStatus("loading");
                      void loadDefinitions();
                    }}
                  >
                    <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />
                    <span>Thử lại</span>
                  </Button>
                </div>
              </div>
            </div>
          ) : data ? (
            <>
              <div className="rounded-xl border border-border bg-neutral/70 p-3.5 text-xs text-text-secondary space-y-2">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span className="inline-flex items-center gap-1.5 font-medium text-on-surface">
                    <ShieldCheck className="h-4 w-4 text-secondary" aria-hidden="true" />
                    <span>Bộ quy ước phiên bản {data.registry_version}</span>
                  </span>
                  <Badge variant="default">Đơn vị tiền tệ: {data.currency_default}</Badge>
                </div>

                {data.available_date_range ? (
                  <p className="inline-flex items-center gap-1.5 tabular-nums">
                    <CalendarDays className="h-3.5 w-3.5 text-primary" aria-hidden="true" />
                    <span>
                      Khoảng dữ liệu hiện có:{" "}
                      <strong className="font-semibold text-on-surface">
                        {formatDateVi(data.available_date_range.start_date)} –{" "}
                        {formatDateVi(data.available_date_range.end_date)}
                      </strong>
                    </span>
                  </p>
                ) : null}

                {data.available_channels.length > 0 ? (
                  <p>
                    Kênh bán hàng khả dụng:{" "}
                    <span className="font-medium text-on-surface">
                      {data.available_channels.join(", ")}
                    </span>
                  </p>
                ) : null}
              </div>

              <div className="space-y-3">
                {data.definitions.map((item) => (
                  <article
                    key={item.metric_id}
                    className="rounded-xl border border-border bg-surface p-4 shadow-xs"
                  >
                    <div className="flex flex-wrap items-start justify-between gap-2">
                      <div>
                        <h3 className="text-sm font-semibold text-on-surface">
                          {item.display_name}
                        </h3>
                        <p className="mt-0.5 text-[11px] text-text-muted tabular-nums">
                          Phiên bản {item.version} · Hiệu lực từ{" "}
                          {formatDateVi(item.effective_date)}
                        </p>
                      </div>
                      <Badge variant="neutral">Đơn vị: {item.unit}</Badge>
                    </div>

                    <p className="mt-2.5 text-xs leading-relaxed text-text-secondary">
                      {item.description}
                    </p>

                    <div className="mt-3 space-y-1.5 rounded-lg border border-border/70 bg-neutral/50 p-3 text-xs">
                      <p>
                        <span className="font-medium text-on-surface">Cách tính: </span>
                        <span className="text-text-secondary">{item.formula_summary}</span>
                      </p>
                      <p>
                        <span className="font-medium text-on-surface">Khi không có dữ liệu: </span>
                        <span className="text-text-secondary">
                          {mapNullPolicyLabel(item.null_policy)}
                        </span>
                      </p>
                      <p>
                        <span className="font-medium text-on-surface">Phạm vi áp dụng: </span>
                        <span className="text-text-secondary">{item.scope_note}</span>
                      </p>
                    </div>

                    <div className="mt-2.5 flex flex-wrap gap-1.5">
                      {item.supported_grains.map((g) => (
                        <Badge key={g} variant="neutral">
                          {GRAIN_LABELS[g] ?? g}
                        </Badge>
                      ))}
                      {item.supported_dimensions.map((dim) => (
                        <Badge key={dim} variant="default">
                          {DIMENSION_LABELS[dim] ?? dim}
                        </Badge>
                      ))}
                    </div>
                  </article>
                ))}
              </div>
            </>
          ) : null}
        </div>
      </aside>
    </div>
  );
}
