import type { AlertSeverity } from "@/types/alerts";

export type AlertPulseLevel = "none" | "critical" | "warning";

export interface AlertPulseSnapshot {
  unreadCount: number;
  unreadCriticalCount: number;
  unreadWarningCount: number;
  activeOpenCount: number;
  highestUnreadSeverity: AlertSeverity | null;
  latestUnreadAlertId: string | null;
  latestUnreadAlertAt: string | null;
}

export interface AlertPulseDecision {
  /** Signature of the highest-priority unread unacknowledged pulseable alert, or null if none. */
  signature: string | null;
  /** Whether a fresh pulse animation should be triggered right now. */
  shouldTrigger: boolean;
  /** Active severity level for the gentle pulse animation ("none" if stopped or already seen). */
  pulseLevel: AlertPulseLevel;
  /** Updated seen signature to persist so re-renders/navigation never restart the animation. */
  nextSeenSignature: string | null;
}

const PULSE_STORAGE_PREFIX = "rda.alert-pulse.seen.v1.";

export function buildAlertPulseSignature(
  snapshot: AlertPulseSnapshot | null | undefined,
): string | null {
  if (!snapshot || snapshot.unreadCount <= 0 || !snapshot.latestUnreadAlertId) {
    return null;
  }
  const sev = snapshot.highestUnreadSeverity;
  if (sev !== "CRITICAL" && sev !== "WARNING") {
    return null;
  }
  if (sev === "CRITICAL" && snapshot.unreadCriticalCount <= 0) {
    return null;
  }
  if (sev === "WARNING" && snapshot.unreadWarningCount <= 0) {
    return null;
  }
  return `${snapshot.latestUnreadAlertId}|${snapshot.latestUnreadAlertAt ?? ""}|${sev}`;
}

/**
 * Pure state-transition evaluator for gentle red alert pulse:
 * - Only triggers when a genuinely NEW unread unacknowledged CRITICAL/WARNING alert signature appears.
 * - Never restarts on re-render or navigation when the signature matches `prevSeenSignature`.
 * - Stops immediately (`pulseLevel: "none"`) once the alert is read, acknowledged, snoozed, or resolved.
 */
export function evaluateAlertPulseTransition(
  prevSeenSignature: string | null,
  snapshot: AlertPulseSnapshot | null | undefined,
): AlertPulseDecision {
  const sig = buildAlertPulseSignature(snapshot);
  if (!sig) {
    return {
      signature: null,
      shouldTrigger: false,
      pulseLevel: "none",
      nextSeenSignature: null,
    };
  }
  if (sig === prevSeenSignature) {
    return {
      signature: sig,
      shouldTrigger: false,
      pulseLevel: "none",
      nextSeenSignature: prevSeenSignature,
    };
  }
  const pulseLevel: AlertPulseLevel =
    snapshot?.highestUnreadSeverity === "CRITICAL" ? "critical" : "warning";
  return {
    signature: sig,
    shouldTrigger: true,
    pulseLevel,
    nextSeenSignature: sig,
  };
}

export function buildPulseStorageKey(
  userId: number,
  sourceNamespace: string,
): string {
  return `${PULSE_STORAGE_PREFIX}${userId}.${sourceNamespace || "default"}`;
}

export function readSeenPulseSignature(
  userId: number,
  sourceNamespace: string,
): string | null {
  if (typeof window === "undefined") {
    return null;
  }
  try {
    return window.sessionStorage.getItem(
      buildPulseStorageKey(userId, sourceNamespace),
    );
  } catch {
    return null;
  }
}

export function writeSeenPulseSignature(
  userId: number,
  sourceNamespace: string,
  signature: string | null,
): void {
  if (typeof window === "undefined") {
    return;
  }
  try {
    const key = buildPulseStorageKey(userId, sourceNamespace);
    if (!signature) {
      window.sessionStorage.removeItem(key);
    } else {
      window.sessionStorage.setItem(key, signature);
    }
  } catch {
    // Ignore storage quota/private mode errors.
  }
}

export function clearSeenPulseSignaturesForUser(userId?: number): void {
  if (typeof window === "undefined") {
    return;
  }
  try {
    const prefix =
      typeof userId === "number"
        ? `${PULSE_STORAGE_PREFIX}${userId}.`
        : PULSE_STORAGE_PREFIX;
    const keysToRemove: string[] = [];
    for (let i = 0; i < window.sessionStorage.length; i += 1) {
      const k = window.sessionStorage.key(i);
      if (k && k.startsWith(prefix)) {
        keysToRemove.push(k);
      }
    }
    for (const k of keysToRemove) {
      window.sessionStorage.removeItem(k);
    }
  } catch {
    // Ignore restricted sessionStorage environments.
  }
}
