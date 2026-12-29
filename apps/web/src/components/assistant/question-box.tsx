"use client";

import { useEffect, useRef, useState } from "react";
import { ArrowUp, Square } from "lucide-react";
import { Button } from "@/components/ui/button";

const LONGEST = 500;
const SHORTEST = 3;

/** Where the question is typed. It empties the moment the question is sent. */
export function QuestionBox({
  answering,
  onSend,
  onStop,
}: {
  answering: boolean;
  onSend: (question: string) => void;
  onStop: () => void;
}) {
  const [question, setQuestion] = useState("");
  const boxRef = useRef<HTMLTextAreaElement>(null);
  const ready = !answering && question.trim().length >= SHORTEST;

  useEffect(() => {
    // On a phone this would open the keyboard over the suggestions
    if (window.matchMedia("(min-width: 1024px)").matches) boxRef.current?.focus();
  }, []);

  useEffect(() => {
    const box = boxRef.current;
    if (!box) return;
    box.style.height = "auto";
    box.style.height = `${Math.min(box.scrollHeight, 168)}px`;
  }, [question]);

  const send = () => {
    if (!ready) return;
    const text = question.trim();
    setQuestion("");
    onSend(text);
  };

  return (
    <div className="mx-auto w-full max-w-3xl">
      <div className="flex items-end gap-2 rounded-2xl border border-border-strong bg-surface p-1.5 pl-4 focus-within:border-primary focus-within:ring-2 focus-within:ring-primary/25">
        <textarea
          ref={boxRef}
          id="assistant-question"
          rows={1}
          maxLength={LONGEST}
          aria-label="Câu hỏi cho trợ lý"
          placeholder="Nhập câu hỏi của bạn"
          data-testid="assistant-input"
          value={question}
          onChange={(event) => setQuestion(event.target.value)}
          onKeyDown={(event) => {
            // Vietnamese typing uses Enter to finish a word: only a plain Enter sends
            if (event.nativeEvent.isComposing || event.keyCode === 229) return;
            if (event.key === "Enter" && !event.shiftKey) {
              event.preventDefault();
              send();
            }
          }}
          className="min-h-10 min-w-0 flex-1 resize-none bg-transparent py-2 text-base leading-6 text-on-surface placeholder:text-text-secondary focus:outline-none sm:text-[15px]"
        />
        {answering ? (
          <Button
            variant="outline"
            className="h-10 shrink-0 rounded-xl"
            aria-label="Dừng trả lời"
            data-testid="assistant-stop"
            onClick={onStop}
          >
            <Square className="h-3.5 w-3.5 fill-current" aria-hidden="true" />
            <span className="max-sm:hidden">Dừng trả lời</span>
          </Button>
        ) : (
          <Button
            size="icon"
            className="h-10 w-10 shrink-0 rounded-xl"
            aria-label="Gửi câu hỏi"
            title="Gửi (Enter)"
            data-testid="assistant-send"
            disabled={!ready}
            onClick={send}
          >
            <ArrowUp className="h-5 w-5" aria-hidden="true" />
          </Button>
        )}
      </div>
      <p className="mt-1.5 text-center text-xs text-text-secondary">
        {question.length > LONGEST - 80
          ? `Còn ${LONGEST - question.length} ký tự`
          : "Trợ lý có thể nhầm, hãy xem lại trước khi quyết định."}
      </p>
    </div>
  );
}
