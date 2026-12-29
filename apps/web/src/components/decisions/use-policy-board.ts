"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { fetchPolicyBoard, type PolicyBoardQuery } from "@/lib/api/policy-client";
import { formatUserFacingError } from "@/lib/plain-language";
import type { PolicyBoardResponse } from "@/types/policy-board";

export type PolicyBoardFilters = Omit<PolicyBoardQuery, "page" | "pageSize">;

export interface PolicyBoardState {
  board: PolicyBoardResponse | null;
  status: "loading" | "ready" | "error";
  refreshing: boolean;
  loadingMore: boolean;
  error: string;
  reload: () => void;
  loadMore: () => void;
}

/** Loads the board for the current filters; older answers never replace newer ones. */
export function usePolicyBoard(filters: PolicyBoardFilters, pageSize = 12): PolicyBoardState {
  const scope = JSON.stringify(filters);
  const [loaded, setLoaded] = useState<{ scope: string; board: PolicyBoardResponse } | null>(null);
  const [failure, setFailure] = useState<{ scope: string; text: string } | null>(null);
  const [busy, setBusy] = useState(false);
  const [loadingMore, setLoadingMore] = useState(false);
  const [attempt, setAttempt] = useState(0);
  const requestRef = useRef<AbortController | null>(null);

  const load = useCallback(
    async (page: number) => {
      requestRef.current?.abort();
      const controller = new AbortController();
      requestRef.current = controller;
      if (page === 1) setBusy(true);
      else setLoadingMore(true);
      try {
        const board = await fetchPolicyBoard(
          { ...(JSON.parse(scope) as PolicyBoardFilters), page, pageSize },
          controller.signal,
        );
        if (requestRef.current !== controller) return;
        setFailure(null);
        setLoaded((previous) => {
          if (page === 1 || !previous || previous.scope !== scope) return { scope, board };
          const known = new Set(previous.board.cards.map((card) => card.card_id));
          const added = board.cards.filter((card) => !known.has(card.card_id));
          return { scope, board: { ...board, cards: [...previous.board.cards, ...added] } };
        });
      } catch (reason) {
        if (reason instanceof DOMException && reason.name === "AbortError") return;
        if (requestRef.current !== controller) return;
        setFailure({
          scope,
          text: formatUserFacingError(
            reason,
            "Chưa tải được danh sách cần quyết định. Vui lòng thử lại.",
          ),
        });
      } finally {
        if (requestRef.current === controller) {
          setBusy(false);
          setLoadingMore(false);
        }
      }
    },
    [pageSize, scope],
  );

  useEffect(() => {
    const timer = window.setTimeout(() => void load(1), 0);
    return () => {
      window.clearTimeout(timer);
      requestRef.current?.abort();
    };
  }, [attempt, load]);

  const board = loaded?.board ?? null;
  const current = loaded?.scope === scope;
  const failed = failure?.scope === scope && !busy;
  return {
    board,
    status: failed ? "error" : current ? "ready" : "loading",
    refreshing: busy,
    loadingMore,
    error: failed ? (failure?.text ?? "") : "",
    reload: useCallback(() => setAttempt((value) => value + 1), []),
    loadMore: () => {
      if (current && board && !busy && !loadingMore) void load(board.page + 1);
    },
  };
}
