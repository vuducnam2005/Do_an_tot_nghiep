import { requestJson } from "@/lib/api/client";
import type { OpsKeyData } from "@/types/key-data";
import type { StockReconciliationResponse } from "@/types/ops";

export function fetchOpsKeyData(signal?: AbortSignal): Promise<OpsKeyData> {
  return requestJson<OpsKeyData>("/api/v1/ops/key-data", { signal, bypassCache: true });
}

export function fetchStockCheck(signal?: AbortSignal): Promise<StockReconciliationResponse> {
  return requestJson<StockReconciliationResponse>("/api/v1/ops/stock-reconciliation", {
    signal,
    bypassCache: true,
  });
}

/** Queues a check of every stock figure against the stock ledger. */
export function startStockCheck(): Promise<unknown> {
  return requestJson("/api/v1/jobs", {
    method: "POST",
    body: { job_type: "STOCK_RECONCILIATION" },
  });
}
