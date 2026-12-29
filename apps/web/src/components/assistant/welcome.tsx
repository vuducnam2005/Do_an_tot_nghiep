"use client";

import { useState } from "react";
import { Lightbulb, PackageMinus, Scale, TrendingUp } from "lucide-react";
import type { LucideIcon } from "lucide-react";
import { AiLuminaOrb } from "@/components/brand/ai-lumina-orb";
import { cn } from "@/lib/utils";

export interface AssistantAccess {
  displayName: string;
  /** The store of an account that only sees one; null for the whole chain. */
  storeName: string | null;
  canSeeDecisions: boolean;
  canSeeProfit: boolean;
  canSeeForecast: boolean;
}

interface Suggestion {
  topic: string;
  question: string;
  icon: LucideIcon;
  tone: string;
}

function listSuggestions(access: AssistantAccess): Suggestion[] {
  const { storeName } = access;
  const suggestions: Suggestion[] = [];
  if (access.canSeeDecisions) {
    suggestions.push({
      topic: "Ra quyết định",
      question: storeName
        ? `${storeName} cần quyết định việc gì trước?`
        : "Việc nào ở các cơ sở cần quyết định trước?",
      icon: Lightbulb,
      tone: "tone-amber",
    });
  }
  suggestions.push({
    topic: access.canSeeProfit ? "Lãi lỗ chi nhánh" : "Doanh thu chi nhánh",
    question: storeName
      ? access.canSeeProfit
        ? `30 ngày qua ${storeName} lãi lỗ thế nào so với kỳ trước?`
        : `30 ngày qua ${storeName} bán được bao nhiêu so với kỳ trước?`
      : access.canSeeProfit
        ? "30 ngày qua từng cơ sở lãi lỗ thế nào, cơ sở nào lãi nhiều nhất?"
        : "30 ngày qua từng cơ sở bán được bao nhiêu?",
    icon: Scale,
    tone: "tone-green",
  });
  if (access.canSeeDecisions) {
    suggestions.push({
      topic: "Hàng sắp hết",
      question: storeName
        ? `Mặt hàng nào sắp hết ở ${storeName} và cần nhập ngay?`
        : "Mặt hàng nào sắp hết và cần nhập ngay?",
      icon: PackageMinus,
      tone: "tone-red",
    });
  }
  if (access.canSeeForecast) {
    suggestions.push({
      topic: "Dự báo nhu cầu",
      question: storeName
        ? `7 ngày tới ${storeName} dự kiến bán được bao nhiêu?`
        : "7 ngày tới doanh thu dự kiến bao nhiêu, ngày nào cao điểm?",
      icon: TrendingUp,
      tone: "tone-teal",
    });
  }
  return suggestions;
}

/** The start of a new conversation: centerpiece AiLuminaOrb, greeting, and four grounded suggestions. */
export function Welcome({
  access,
  onAsk,
}: {
  access: AssistantAccess;
  onAsk: (question: string) => void;
}) {
  const [orbHovered, setOrbHovered] = useState(false);

  return (
    <div
      className="mx-auto flex min-h-full w-full max-w-3xl flex-col justify-center py-4 sm:py-6"
      data-testid="assistant-welcome"
    >
      {/* Living Multidimensional Crystal AI Centerpiece */}
      <div className="mb-4 flex items-center gap-4">
        <div
          onMouseEnter={() => setOrbHovered(true)}
          onMouseLeave={() => setOrbHovered(false)}
          className="inline-flex cursor-pointer items-center justify-center rounded-full p-1"
        >
          <AiLuminaOrb
            size="hero"
            state={orbHovered ? "hover" : "idle"}
            testId="assistant-welcome-orb"
          />
        </div>
        <div className="min-w-0">
          <span className="inline-flex items-center gap-1.5 rounded-full border border-primary/25 bg-primary-soft/80 px-2.5 py-0.5 text-[11px] font-semibold text-primary">
            Trợ lý phân tích kinh doanh
          </span>
          <h2 className="mt-1.5 text-xl font-semibold text-balance text-on-surface sm:text-2xl">
            Xin chào {access.displayName},
          </h2>
        </div>
      </div>

      <p className="max-w-2xl text-base text-pretty text-text-secondary">
        {access.storeName
          ? "tôi có thể giúp bạn xem doanh thu, lãi lỗ và gợi ý việc cần làm nào của cơ sở hôm nay?"
          : "tôi có thể giúp bạn phân tích doanh thu, đối chiếu các cơ sở và gợi ý quyết định kinh doanh nào hôm nay?"}
      </p>
      <ul className="mt-5 grid gap-2 sm:mt-6 sm:grid-cols-2 sm:gap-3">
        {listSuggestions(access).map((item) => (
          <li key={item.topic} className="flex">
            <button
              type="button"
              data-testid="assistant-suggestion"
              onClick={() => onAsk(item.question)}
              className="group flex w-full cursor-pointer items-start gap-3 rounded-xl border border-border bg-surface p-3 text-left transition-all duration-200 hover:-translate-y-0.5 hover:border-primary hover:bg-surface-subtle hover:shadow-[0_10px_24px_-16px_rgba(36,87,214,0.38)] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary sm:p-4"
            >
              <span
                className={cn(
                  item.tone,
                  "inline-flex h-9 w-9 shrink-0 items-center justify-center rounded-lg bg-[var(--tone-soft)] text-[var(--tone-text)] transition-transform duration-200 group-hover:scale-105",
                )}
              >
                <item.icon className="h-5 w-5" aria-hidden="true" />
              </span>
              <span className="min-w-0">
                <span className="block text-sm font-semibold text-on-surface">{item.topic}</span>
                <span className="mt-0.5 block text-sm text-text-secondary">{item.question}</span>
              </span>
            </button>
          </li>
        ))}
      </ul>
    </div>
  );
}
