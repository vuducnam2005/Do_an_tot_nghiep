"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { classifyDecisionGovernanceError } from "@/components/decisions/decision-helpers";
import { fetchDecisionProposalDetail, fetchDecisionsWorkspace } from "@/lib/api/client";
import type {
  DecisionProposalDetailResponse,
  DecisionWorkspaceResponse,
} from "@/types/decisions-governance";

function isAbort(error: unknown): boolean {
  return error instanceof DOMException && error.name === "AbortError";
}

/** Proposal records of the chosen branch; loaded only while a screen that needs them is open. */
export function useDecisionWorkspace(locationId: string | null, enabled: boolean) {
  const [loaded, setLoaded] = useState<{
    locationId: string | null;
    workspace: DecisionWorkspaceResponse;
  } | null>(null);
  const [error, setError] = useState("");
  const requestRef = useRef<AbortController | null>(null);

  const load = useCallback(async () => {
    requestRef.current?.abort();
    const controller = new AbortController();
    requestRef.current = controller;
    try {
      const workspace = await fetchDecisionsWorkspace(locationId ?? "", controller.signal);
      if (requestRef.current !== controller) return;
      setLoaded({ locationId, workspace });
      setError("");
    } catch (failure) {
      if (isAbort(failure) || requestRef.current !== controller) return;
      setError(
        classifyDecisionGovernanceError(failure, "Không thể tải danh sách đề xuất và phê duyệt."),
      );
    }
  }, [locationId]);

  useEffect(() => {
    if (!enabled) return;
    const timer = window.setTimeout(() => void load(), 0);
    return () => {
      window.clearTimeout(timer);
      requestRef.current?.abort();
    };
  }, [enabled, load]);

  const workspace = loaded && loaded.locationId === locationId ? loaded.workspace : null;
  const status: "loading" | "ready" | "error" = error
    ? "error"
    : workspace
      ? "ready"
      : "loading";
  return { workspace, status, error, load };
}

export function useProposalDetail(proposalId: string | null) {
  const [loaded, setLoaded] = useState<{
    id: string;
    detail: DecisionProposalDetailResponse;
  } | null>(null);
  const [failure, setFailure] = useState<{ id: string; text: string } | null>(null);
  const [round, setRound] = useState(0);

  useEffect(() => {
    if (!proposalId) return;
    const controller = new AbortController();
    const timer = window.setTimeout(async () => {
      try {
        const detail = await fetchDecisionProposalDetail(proposalId, controller.signal);
        setLoaded({ id: proposalId, detail });
        setFailure(null);
      } catch (error) {
        if (isAbort(error)) return;
        setFailure({
          id: proposalId,
          text: classifyDecisionGovernanceError(
            error,
            "Không thể tải chi tiết đề xuất quyết định.",
          ),
        });
      }
    }, 0);
    return () => {
      window.clearTimeout(timer);
      controller.abort();
    };
  }, [proposalId, round]);

  const detail = loaded && loaded.id === proposalId ? loaded.detail : null;
  const error = failure && failure.id === proposalId ? failure.text : "";
  return {
    detail,
    error,
    loading: Boolean(proposalId) && !detail && !error,
    reload: useCallback(() => setRound((v) => v + 1), []),
    replace: (next: DecisionProposalDetailResponse) =>
      setLoaded({ id: next.proposal.proposal_id, detail: next }),
  };
}
