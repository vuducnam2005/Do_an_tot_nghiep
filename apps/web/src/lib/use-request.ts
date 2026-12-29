"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { recallAnswer, rememberAnswer } from "@/lib/api/runtime-cache";
import { formatUserFacingError } from "@/lib/plain-language";

export interface ReloadRequestOptions {
  /** Refreshes figures in the background without flipping `loading` to true or dimming mounted UI. */
  silent?: boolean;
}

export interface RequestState<T> {
  /** Stays on screen while newer figures load, so the page never jumps. */
  data: T | null;
  loading: boolean;
  error: string | null;
  reload: (options?: ReloadRequestOptions | unknown) => void;
}

function isSilentReloadOption(options: unknown): boolean {
  return Boolean(
    options &&
      typeof options === "object" &&
      "silent" in options &&
      (options as ReloadRequestOptions).silent === true,
  );
}

/**
 * Loads one thing for `key`; a new key cancels the older request. A null key loads nothing.
 * With `remember` (a name no other request uses) a page opened again shows its last figures at once while the
 * new ones load. Calling `reload({ silent: true })` updates figures in-place without flipping `loading`.
 */
export function useRequest<T>(
  key: string | null,
  load: (signal: AbortSignal) => Promise<T>,
  fallbackMessage: string,
  remember?: string,
): RequestState<T> {
  const [settled, setSettled] = useState<{
    ticket: string;
    data: T | null;
    error: string | null;
  } | null>(null);
  const [round, setRound] = useState(0);
  const latest = useRef({ load, fallbackMessage });
  const silentAbortRef = useRef<AbortController | null>(null);
  const activeTicketRef = useRef<string | null>(null);
  const activeMemoryRef = useRef<string | null>(null);
  const settledRef = useRef(settled);

  const ticket = key === null ? null : `${round}|${key}`;
  const memory = remember && key !== null ? `${remember}|${key}` : null;

  useEffect(() => {
    latest.current = { load, fallbackMessage };
    activeTicketRef.current = ticket;
    activeMemoryRef.current = memory;
    settledRef.current = settled;
  });

  useEffect(() => {
    silentAbortRef.current?.abort();
    silentAbortRef.current = null;
    if (ticket === null) return;
    const controller = new AbortController();
    latest.current.load(controller.signal).then(
      (data) => {
        if (controller.signal.aborted) return;
        if (memory) rememberAnswer(memory, data);
        setSettled({ ticket, data, error: null });
      },
      (reason: unknown) => {
        if (controller.signal.aborted) return;
        setSettled((previous) => ({
          ticket,
          data: (memory && recallAnswer<T>(memory)) || (previous?.data ?? null),
          error: formatUserFacingError(reason, latest.current.fallbackMessage),
        }));
      },
    );
    return () => {
      controller.abort();
      silentAbortRef.current?.abort();
      silentAbortRef.current = null;
    };
  }, [ticket, memory]);

  const reload = useCallback((options?: ReloadRequestOptions | unknown) => {
    if (isSilentReloadOption(options)) {
      const curTicket = activeTicketRef.current;
      const curSettled = settledRef.current;
      const curMemory = activeMemoryRef.current;
      if (curTicket !== null && curSettled?.ticket === curTicket && curSettled.data !== null) {
        silentAbortRef.current?.abort();
        const controller = new AbortController();
        silentAbortRef.current = controller;
        latest.current.load(controller.signal).then(
          (data) => {
            if (controller.signal.aborted || activeTicketRef.current !== curTicket) return;
            if (curMemory) rememberAnswer(curMemory, data);
            setSettled({ ticket: curTicket, data, error: null });
          },
          () => {
            // Keep existing settled figures untouched on transient background error.
          },
        );
        return;
      }
    }
    setRound((value) => value + 1);
  }, []);

  const current = settled?.ticket === ticket;
  return {
    data: (!current && memory && recallAnswer<T>(memory)) || (settled?.data ?? null),
    loading: ticket !== null && !current,
    error: current ? (settled?.error ?? null) : null,
    reload,
  };
}
