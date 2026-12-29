import { requestJson } from "@/lib/api/client";
import { toQuery } from "@/lib/api/query";
import type {
  AutoOutcomeScoreboardResponse,
  ExecuteBatchRequest,
  ExecuteBatchResponse,
  OptimizeBatchResponse,
  PolicyAiAdviseRequest,
  PolicyBoardResponse,
  PolicyDecisionPayload,
  PolicyDecisionResponse,
  PolicyEvidenceResponse,
  PolicyGroup,
  PolicyHorizon,
  PolicyKind,
  PolicyLane,
  PolicyPipelineResponse,
  PolicyPriceRevertResponse,
  PolicyServiceLevel,
} from "@/types/policy-board";

const BASE = "/api/v1/decisions/policy-board";

export interface PolicyBoardQuery {
  locationId?: string | null;
  group?: PolicyGroup | null;
  lane?: PolicyLane | null;
  showMinor?: boolean;
  horizonDays?: PolicyHorizon;
  serviceLevel?: PolicyServiceLevel;
  q?: string | null;
  productId?: string | null;
  page?: number;
  pageSize?: number;
}

export function fetchPolicyBoard(
  query: PolicyBoardQuery,
  signal?: AbortSignal,
): Promise<PolicyBoardResponse> {
  return requestJson<PolicyBoardResponse>(
    `${BASE}${toQuery({
      location_id: query.locationId,
      group: query.group,
      lane: query.lane,
      show_minor: query.showMinor,
      horizon_days: query.horizonDays,
      service_level: query.serviceLevel,
      q: query.q,
      product_id: query.productId,
      page: query.page,
      page_size: query.pageSize,
    })}`,
    { signal },
  );
}

export function fetchPolicyEvidence(
  query: {
    kind: PolicyKind;
    productId: string;
    locationId: string | null;
    horizonDays: PolicyHorizon;
  },
  signal?: AbortSignal,
): Promise<PolicyEvidenceResponse> {
  return requestJson<PolicyEvidenceResponse>(
    `${BASE}/evidence${toQuery({
      kind: query.kind,
      product_id: query.productId,
      location_id: query.locationId,
      horizon_days: query.horizonDays,
    })}`,
    { signal },
  );
}

export function fetchPolicyPipeline(
  locationId: string | null,
  signal?: AbortSignal,
): Promise<PolicyPipelineResponse> {
  return requestJson<PolicyPipelineResponse>(
    `${BASE}/pipeline${toQuery({ location_id: locationId })}`,
    { signal },
  );
}

export function decidePolicy(
  mode: "approve" | "submit",
  payload: PolicyDecisionPayload,
): Promise<PolicyDecisionResponse> {
  return requestJson<PolicyDecisionResponse>(`${BASE}/${mode}`, {
    method: "POST",
    body: payload,
  });
}

export function revertPolicyPrice(payload: {
  price_audit_id: string;
  reason?: string;
}): Promise<PolicyPriceRevertResponse> {
  return requestJson<PolicyPriceRevertResponse>(`${BASE}/revert-price`, {
    method: "POST",
    body: payload,
  });
}

export function optimizePolicyBatch(payload: {
  budget_vnd: number;
  location_id?: string | null;
  horizon_days?: PolicyHorizon;
  service_level?: PolicyServiceLevel;
  include_zero_cost_actions?: boolean;
}): Promise<OptimizeBatchResponse> {
  return requestJson<OptimizeBatchResponse>(`${BASE}/optimize-batch`, {
    method: "POST",
    body: payload,
  });
}

export function executePolicyBatch(
  payload: ExecuteBatchRequest,
): Promise<ExecuteBatchResponse> {
  return requestJson<ExecuteBatchResponse>(`${BASE}/execute-batch`, {
    method: "POST",
    body: payload,
  });
}

export function fetchAutoOutcomes(
  query: { windowDays?: 7 | 30; locationId?: string | null },
  signal?: AbortSignal,
): Promise<AutoOutcomeScoreboardResponse> {
  return requestJson<AutoOutcomeScoreboardResponse>(
    `${BASE}/auto-outcomes${toQuery({
      window_days: query.windowDays ?? 30,
      location_id: query.locationId,
    })}`,
    { signal },
  );
}

export interface PolicyAiStreamCallbacks {
  onStatus?: (messageVi: string) => void;
  onDelta: (chunk: string) => void;
  onDone: (meta: {
    text: string;
    mode: string;
    verification_status: string;
  }) => void;
  onError: (message: string) => void;
}

/** Stream token-by-token grounded AI decision advice over Server-Sent Events. */
export async function streamPolicyAiAdvice(
  payload: PolicyAiAdviseRequest,
  callbacks: PolicyAiStreamCallbacks,
  signal?: AbortSignal,
): Promise<void> {
  const response = await fetch(`${BASE}/ai-advise/stream`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      Accept: "text/event-stream",
    },
    body: JSON.stringify(payload),
    signal,
  });
  if (!response.ok || !response.body) {
    const errPayload = (await response.json().catch(() => null)) as {
      message?: string;
    } | null;
    callbacks.onError(
      errPayload?.message ?? "Cố vấn AI tạm thời chưa phản hồi. Vui lòng thử lại.",
    );
    return;
  }

  const reader = response.body.getReader();
  const decoder = new TextDecoder("utf-8");
  let buffer = "";

  const processFrame = (frame: string) => {
    const lines = frame.split(/\r?\n/);
    let eventName = "message";
    const dataLines: string[] = [];
    for (const line of lines) {
      if (!line || line.startsWith(":")) continue;
      if (line.startsWith("event:")) {
        eventName = line.slice(6).trim();
      } else if (line.startsWith("data:")) {
        dataLines.push(line.slice(5).trim());
      }
    }
    if (dataLines.length === 0) return;
    let parsed: Record<string, unknown> = {};
    try {
      parsed = JSON.parse(dataLines.join("\n")) as Record<string, unknown>;
    } catch {
      return;
    }
    if (eventName === "status" && typeof parsed.message_vi === "string") {
      callbacks.onStatus?.(parsed.message_vi);
    } else if (eventName === "delta" && typeof parsed.text === "string") {
      callbacks.onDelta(parsed.text);
    } else if (eventName === "done") {
      callbacks.onDone({
        text: typeof parsed.text === "string" ? parsed.text : "",
        mode: typeof parsed.mode === "string" ? parsed.mode : "LLM_STREAM",
        verification_status:
          typeof parsed.verification_status === "string"
            ? parsed.verification_status
            : "UNVERIFIED_LLM_OUTPUT",
      });
    } else if (eventName === "error") {
      callbacks.onError(
        typeof parsed.message === "string"
          ? parsed.message
          : "Cố vấn AI chưa thể hoàn tất phân tích.",
      );
    }
  };

  while (true) {
    const { done, value } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });
    let splitIdx = buffer.indexOf("\n\n");
    while (splitIdx !== -1) {
      const frame = buffer.slice(0, splitIdx);
      buffer = buffer.slice(splitIdx + 2);
      processFrame(frame);
      splitIdx = buffer.indexOf("\n\n");
    }
  }
  if (buffer.trim()) {
    processFrame(buffer);
  }
}
