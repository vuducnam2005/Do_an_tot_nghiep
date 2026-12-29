import { ShieldAlert } from "lucide-react";

/** Máy chủ đã bỏ các số liệu này khỏi phản hồi; dòng này chỉ giải thích vì sao ô bị trống. */
export function CostHiddenNotice({ hidden }: { hidden: string }) {
  return (
    <p
      role="note"
      data-testid="cost-hidden-notice"
      className="flex items-start gap-2 rounded-xl border border-border bg-surface px-3 py-2.5 text-sm text-text-secondary"
    >
      <ShieldAlert className="mt-0.5 h-4 w-4 shrink-0 text-warning-text" aria-hidden="true" />
      <span>Tài khoản này không có quyền xem giá vốn nên {hidden} được để trống.</span>
    </p>
  );
}
