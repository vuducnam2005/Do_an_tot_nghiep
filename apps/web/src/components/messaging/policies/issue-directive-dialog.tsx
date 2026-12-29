"use client";

import { useId, useState } from "react";
import { Loader2, Send } from "lucide-react";
import { CATEGORY_LOOK, PRIORITY_LABEL } from "@/components/messaging/policies/directive-look";
import { Button } from "@/components/ui/button";
import { Dialog } from "@/components/ui/dialog";
import { FILTER_CONTROL } from "@/components/ui/segmented";
import { issueDirective } from "@/lib/api/directive-client";
import { shortStoreName } from "@/lib/formatters/retail";
import { formatUserFacingError } from "@/lib/plain-language";
import { cn } from "@/lib/utils";
import type {
  Directive,
  DirectiveCategory,
  DirectivePriority,
  DirectiveStore,
} from "@/types/directives";

const CATEGORIES = Object.keys(CATEGORY_LOOK) as DirectiveCategory[];
const PRIORITIES: readonly { value: DirectivePriority; tone: string }[] = [
  { value: "URGENT", tone: "tone-red" },
  { value: "IMPORTANT", tone: "tone-amber" },
  { value: "ROUTINE", tone: "tone-slate" },
];

function Choice({
  chosen,
  tone,
  onClick,
  children,
}: {
  chosen: boolean;
  tone: string;
  onClick: () => void;
  children: React.ReactNode;
}) {
  return (
    <button
      type="button"
      aria-pressed={chosen}
      onClick={onClick}
      className={cn(
        tone,
        "min-h-10 cursor-pointer rounded-lg border px-3 py-1.5 text-sm font-medium transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary",
        chosen
          ? "border-[var(--tone)] bg-[var(--tone-soft)] font-semibold text-[var(--tone-text)]"
          : "border-border-strong bg-surface text-on-surface hover:border-[var(--tone)]",
      )}
    >
      {children}
    </button>
  );
}

function Field({
  label,
  htmlFor,
  children,
}: {
  label: string;
  htmlFor?: string;
  children: React.ReactNode;
}) {
  return (
    <div className="space-y-1.5">
      {htmlFor ? (
        <label htmlFor={htmlFor} className="block text-sm font-semibold text-on-surface">
          {label}
        </label>
      ) : (
        <p className="text-sm font-semibold text-on-surface">{label}</p>
      )}
      {children}
    </div>
  );
}

export function IssueDirectiveDialog({
  stores,
  initialStoreId,
  onClose,
  onIssued,
}: {
  stores: readonly DirectiveStore[];
  initialStoreId: string | null;
  onClose: () => void;
  onIssued: (item: Directive) => void;
}) {
  const id = useId();
  // One key per opened form: pressing the button twice still sends one policy
  const [idempotencyKey] = useState(() => `web-${crypto.randomUUID()}`);
  const [category, setCategory] = useState<DirectiveCategory>("STOCK");
  const [priority, setPriority] = useState<DirectivePriority>("IMPORTANT");
  const [chosen, setChosen] = useState<string[]>(initialStoreId ? [initialStoreId] : []);
  const [title, setTitle] = useState("");
  const [metric, setMetric] = useState("");
  const [body, setBody] = useState("");
  const [from, setFrom] = useState("");
  const [to, setTo] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const ready = title.trim().length >= 5 && body.trim().length >= 5;
  const input = cn(FILTER_CONTROL, "w-full placeholder:text-text-secondary");

  const submit = async () => {
    if (!ready || busy) return;
    setBusy(true);
    setError(null);
    try {
      const everyStore = chosen.length === stores.length;
      onIssued(
        await issueDirective({
          category,
          priority,
          title: title.trim(),
          body_text: body.trim(),
          key_metric: metric.trim() || null,
          location_ids: everyStore ? [] : chosen,
          effective_from: from || null,
          effective_to: to || null,
          idempotency_key: idempotencyKey,
        }),
      );
    } catch (reason) {
      setError(formatUserFacingError(reason, "Chưa ban hành được. Vui lòng thử lại."));
      setBusy(false);
    }
  };

  return (
    <Dialog
      title="Ban hành Kế hoạch / Chính sách"
      onClose={onClose}
      size="lg"
      testId="issue-directive"
      footer={
        <div className="flex flex-wrap items-center justify-between gap-3">
          <p className="text-sm text-text-secondary">
            Gửi tới{" "}
            <span className="font-semibold text-on-surface">
              {chosen.length === 0 || chosen.length === stores.length
                ? `toàn bộ ${stores.length} cơ sở`
                : `${chosen.length} cơ sở`}
            </span>
          </p>
          <div className="flex gap-2">
            <Button variant="outline" onClick={onClose}>
              Hủy
            </Button>
            <Button
              disabled={!ready || busy}
              onClick={() => void submit()}
              data-testid="issue-directive-submit"
            >
              {busy ? (
                <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
              ) : (
                <Send className="h-4 w-4" aria-hidden="true" />
              )}
              Ban hành
            </Button>
          </div>
        </div>
      }
    >
      <div className="space-y-4">
        <Field label="Loại chính sách">
          <div className="flex flex-wrap gap-2">
            {CATEGORIES.map((value) => (
              <Choice
                key={value}
                tone={`tone-${CATEGORY_LOOK[value].tone}`}
                chosen={category === value}
                onClick={() => setCategory(value)}
              >
                {CATEGORY_LOOK[value].label}
              </Choice>
            ))}
          </div>
        </Field>
        <Field label="Phạm vi áp dụng">
          <div className="flex flex-wrap gap-2">
            <Choice tone="tone-blue" chosen={chosen.length === 0} onClick={() => setChosen([])}>
              Toàn chuỗi
            </Choice>
            {stores.map((store) => (
              <Choice
                key={store.location_id}
                tone="tone-blue"
                chosen={chosen.includes(store.location_id)}
                onClick={() =>
                  setChosen((current) =>
                    current.includes(store.location_id)
                      ? current.filter((value) => value !== store.location_id)
                      : [...current, store.location_id],
                  )
                }
              >
                {shortStoreName(store.location_name)}
              </Choice>
            ))}
          </div>
        </Field>
        <div className="grid gap-4 sm:grid-cols-2">
          <Field label="Mức độ ưu tiên">
            <div className="flex flex-wrap gap-2">
              {PRIORITIES.map((option) => (
                <Choice
                  key={option.value}
                  tone={option.tone}
                  chosen={priority === option.value}
                  onClick={() => setPriority(option.value)}
                >
                  {PRIORITY_LABEL[option.value]}
                </Choice>
              ))}
            </div>
          </Field>
          <Field label="Thời gian hiệu lực">
            <div className="flex items-center gap-1.5">
              <input
                type="date"
                aria-label="Có hiệu lực từ ngày"
                className={cn(FILTER_CONTROL, "min-w-0 flex-1 px-2 tabular-nums")}
                value={from}
                max={to || undefined}
                onChange={(event) => setFrom(event.target.value)}
              />
              <span className="text-text-secondary">–</span>
              <input
                type="date"
                aria-label="Có hiệu lực đến ngày"
                className={cn(FILTER_CONTROL, "min-w-0 flex-1 px-2 tabular-nums")}
                value={to}
                min={from || undefined}
                onChange={(event) => setTo(event.target.value)}
              />
            </div>
          </Field>
        </div>
        <Field label="Tiêu đề" htmlFor={`${id}-title`}>
          <input
            id={`${id}-title`}
            className={input}
            maxLength={180}
            value={title}
            placeholder="Ví dụ: Đẩy bán nước giải khát dịp cuối tuần"
            onChange={(event) => setTitle(event.target.value)}
          />
        </Field>
        <Field label="Chỉ số / Mục tiêu" htmlFor={`${id}-metric`}>
          <input
            id={`${id}-metric`}
            className={input}
            maxLength={200}
            value={metric}
            placeholder="Ví dụ: Doanh thu ≥ 25 triệu/tuần"
            onChange={(event) => setMetric(event.target.value)}
          />
        </Field>
        <Field label="Nội dung chỉ đạo" htmlFor={`${id}-body`}>
          <textarea
            id={`${id}-body`}
            rows={4}
            maxLength={4000}
            className={cn(input, "h-auto py-2 leading-6")}
            value={body}
            placeholder="Cơ sở cần làm gì, ai phụ trách, báo cáo lại khi nào"
            onChange={(event) => setBody(event.target.value)}
          />
        </Field>
        {error ? (
          <p role="alert" className="rounded-lg bg-danger-bg px-3 py-2 text-sm text-danger-text">
            {error}
          </p>
        ) : null}
      </div>
    </Dialog>
  );
}
