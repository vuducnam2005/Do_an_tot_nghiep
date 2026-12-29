"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { ArrowUpRight, BadgeCheck, Check, Copy, RefreshCw } from "lucide-react";
import { listSources, withoutHalfMark } from "@/components/assistant/answer-format";
import { AnswerText } from "@/components/assistant/answer-text";
import type { Turn } from "@/components/assistant/use-chat";
import { AiLuminaOrb, type AiLuminaOrbState } from "@/components/brand/ai-lumina-orb";
import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils";
import type { AssistantMessageItem } from "@/types/ai";

/** Text arrives in lumps; this lets it appear at a steady pace instead. */
function useSteadyText(text: string, live: boolean): string {
  const [shown, setShown] = useState(live ? 0 : text.length);
  useEffect(() => {
    if (shown >= text.length) return;
    const calm = document.hidden || window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    const frame = requestAnimationFrame(() =>
      setShown((count) =>
        calm
          ? text.length
          : Math.min(text.length, count + Math.max(2, Math.ceil((text.length - count) / 16))),
      ),
    );
    return () => cancelAnimationFrame(frame);
  }, [shown, text]);
  return text.slice(0, shown);
}

export function QuestionBubble({ text }: { text: string }) {
  return (
    <div className="flex justify-end" data-testid="assistant-question">
      <p className="max-w-[85%] rounded-2xl rounded-br-md bg-primary px-4 py-2.5 text-[15px] leading-6 break-words whitespace-pre-wrap text-on-primary">
        <span className="sr-only">Bạn hỏi: </span>
        {text}
      </p>
    </div>
  );
}

function CopyButton({ text }: { text: string }) {
  const [copied, setCopied] = useState(false);
  useEffect(() => {
    if (!copied) return;
    const timer = setTimeout(() => setCopied(false), 2000);
    return () => clearTimeout(timer);
  }, [copied]);
  return (
    <button
      type="button"
      onClick={() =>
        navigator.clipboard.writeText(text.replaceAll("**", "")).then(
          () => setCopied(true),
          () => setCopied(false),
        )
      }
      className="inline-flex h-8 cursor-pointer items-center gap-1.5 rounded-lg px-2 font-medium hover:bg-surface-subtle hover:text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
    >
      {copied ? (
        <Check className="h-3.5 w-3.5" aria-hidden="true" />
      ) : (
        <Copy className="h-3.5 w-3.5" aria-hidden="true" />
      )}
      <span aria-live="polite">{copied ? "Đã chép" : "Sao chép"}</span>
    </button>
  );
}

/** Whether the figures were checked, and the screens they come from. */
function AnswerFooter({ message }: { message: AssistantMessageItem }) {
  return (
    <div className="mt-2 -ml-2 flex flex-wrap items-center gap-x-1 gap-y-1 text-xs text-text-secondary">
      {message.verification_status === "VERIFIED_GROUNDED" ? (
        <span className="tone-green inline-flex h-8 items-center gap-1 px-2 font-medium text-[var(--tone-text)]">
          <BadgeCheck className="h-4 w-4" aria-hidden="true" />
          Số liệu đã đối chiếu
        </span>
      ) : null}
      {listSources(message.citations).map((source) => (
        <Link
          key={source.href}
          href={source.href}
          prefetch={false}
          className="inline-flex h-8 items-center gap-1 rounded-lg px-2 font-medium text-primary hover:bg-surface-subtle focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
        >
          {source.label}
          <ArrowUpRight className="h-3.5 w-3.5" aria-hidden="true" />
        </Link>
      ))}
      <CopyButton text={message.content_text} />
    </div>
  );
}

function AnswerRow({
  children,
  busy = false,
  orbState = "idle",
}: {
  children: React.ReactNode;
  busy?: boolean;
  orbState?: AiLuminaOrbState;
}) {
  return (
    <div className="flex gap-3" data-testid="assistant-answer" aria-busy={busy}>
      <div className="mt-0.5 shrink-0">
        <AiLuminaOrb size="xs" state={orbState} testId="assistant-answer-orb" />
      </div>
      <div className="min-w-0 flex-1 sm:pt-0.5">
        <span className="sr-only">Trợ lý trả lời: </span>
        {children}
      </div>
    </div>
  );
}

/** An answer from an earlier visit. */
export function SavedAnswer({ message }: { message: AssistantMessageItem }) {
  return (
    <AnswerRow>
      <AnswerText text={message.content_text} />
      <AnswerFooter message={message} />
    </AnswerRow>
  );
}

function Waiting() {
  return (
    <p className="flex items-center gap-2.5 py-0.5 text-[15px] leading-7 text-text-secondary">
      <span className="flex gap-1" aria-hidden="true">
        {[0, 150, 300].map((delay) => (
          <span
            key={delay}
            style={{ animationDelay: `${delay}ms` }}
            className="h-2 w-2 rounded-full bg-primary motion-safe:animate-pulse"
          />
        ))}
      </span>
      Đang tra cứu số liệu...
    </p>
  );
}

export function FollowUps({
  questions,
  onAsk,
}: {
  questions: readonly string[];
  onAsk: (question: string) => void;
}) {
  if (questions.length === 0) return null;
  return (
    <div>
      <p className="text-xs font-semibold text-text-secondary">Hỏi tiếp</p>
      <ul className="mt-2 flex flex-wrap gap-2">
        {questions.slice(0, 3).map((question) => (
          <li key={question}>
            <button
              type="button"
              data-testid="assistant-follow-up"
              onClick={() => onAsk(question)}
              className="cursor-pointer rounded-xl border border-border bg-surface px-3 py-2 text-left text-sm text-on-surface transition-colors hover:border-primary hover:text-primary focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
            >
              {question}
            </button>
          </li>
        ))}
      </ul>
    </div>
  );
}

/** The answer to a question just asked: waiting, then the words as they come, then the finished text. */
export function LiveAnswer({
  turn,
  latest,
  onAsk,
}: {
  turn: Turn;
  latest: boolean;
  onAsk: (question: string) => void;
}) {
  const shown = useSteadyText(turn.answer, true);
  const arriving = turn.status === "looking" || turn.status === "writing";
  const complete = shown.length === turn.answer.length;
  const orbState: AiLuminaOrbState =
    turn.status === "looking" || (arriving && !turn.answer)
      ? "thinking"
      : arriving || !complete
        ? "streaming"
        : "idle";
  return (
    <AnswerRow busy={arriving} orbState={orbState}>
      {turn.answer ? (
        <AnswerText text={arriving || !complete ? withoutHalfMark(shown) : shown} />
      ) : arriving ? (
        <Waiting />
      ) : null}
      {turn.status === "stopped" ? (
        <p className={cn("text-sm text-text-secondary", turn.answer && "mt-2")}>Đã dừng trả lời.</p>
      ) : null}
      {turn.status === "failed" ? (
        <div
          role="alert"
          className={cn(
            "flex flex-wrap items-center gap-3 text-sm text-danger-text",
            turn.answer && "mt-2",
          )}
        >
          {turn.error}
          <Button size="sm" variant="outline" onClick={() => onAsk(turn.question)}>
            <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />
            Thử lại
          </Button>
        </div>
      ) : null}
      {turn.message && complete ? (
        <>
          <AnswerFooter message={turn.message} />
          {latest ? (
            <div className="mt-5">
              <FollowUps questions={turn.followUps} onAsk={onAsk} />
            </div>
          ) : null}
        </>
      ) : null}
    </AnswerRow>
  );
}
