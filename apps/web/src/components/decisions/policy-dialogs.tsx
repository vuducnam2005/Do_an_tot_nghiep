"use client";

import {
  PolicyConfirmDialog,
  type PolicyConfirmOverrides,
} from "@/components/decisions/policy-confirm-dialog";
import { PolicyEvidenceDrawer } from "@/components/decisions/policy-evidence-drawer";
import type { PolicyCard, PolicyHorizon } from "@/types/policy-board";

export interface OpenPolicy {
  mode: "decide" | "evidence";
  card: PolicyCard;
  overrides?: PolicyConfirmOverrides;
}

/** The two windows a decision card opens. Used by the decision page and the overview. */
export function PolicyDialogs({
  open,
  horizonDays = 7,
  canApprove,
  canSubmit,
  onChange,
  onDone,
}: {
  open: OpenPolicy | null;
  horizonDays?: PolicyHorizon;
  canApprove: boolean;
  canSubmit: boolean;
  onChange: (next: OpenPolicy | null) => void;
  /** Runs after a decision was saved; the window stays open with the result. */
  onDone: () => void;
}) {
  if (!open) return null;
  if (open.mode === "decide") {
    return (
      <PolicyConfirmDialog
        key={`${open.card.card_id}:${JSON.stringify(open.overrides ?? {})}`}
        card={open.card}
        horizonDays={horizonDays}
        canApprove={canApprove}
        overrides={open.overrides}
        onClose={() => onChange(null)}
        onDone={() => {
          // Pin the card: the list behind reloads and may no longer contain it.
          onChange(open);
          onDone();
        }}
      />
    );
  }
  return (
    <PolicyEvidenceDrawer
      key={open.card.card_id}
      card={open.card}
      horizonDays={horizonDays}
      canApprove={canApprove}
      canSubmit={canSubmit}
      onClose={() => onChange(null)}
      onDecide={(card, overrides) => onChange({ mode: "decide", card, overrides })}
    />
  );
}
