import { TOPIC } from "@/components/ops/ops-words";
import { ToneBadge } from "@/components/shared/tone-badge";
import { formatMomentVi } from "@/lib/formatters/retail";
import type { KeyAction } from "@/types/key-data";

/** Who did what, newest first. */
export function ActionList({ actions }: { actions: readonly KeyAction[] }) {
  return (
    <ul className="divide-y divide-border">
      {actions.map((action) => (
        <li key={action.event_id} className="flex flex-wrap items-start justify-between gap-x-4 gap-y-1.5 py-3">
          <div className="min-w-0 flex-1 basis-64">
            <p className="text-sm break-words text-on-surface">{action.summary_vi}</p>
            <p className="mt-0.5 text-[13px] text-text-secondary tabular-nums">
              {[formatMomentVi(action.created_at), action.actor_name].join(" · ")}
            </p>
          </div>
          <span className="flex shrink-0 gap-1.5">
            {action.succeeded ? null : <ToneBadge tone="red">Chưa thành công</ToneBadge>}
            <ToneBadge tone={TOPIC[action.topic].tone}>{TOPIC[action.topic].label}</ToneBadge>
          </span>
        </li>
      ))}
    </ul>
  );
}
