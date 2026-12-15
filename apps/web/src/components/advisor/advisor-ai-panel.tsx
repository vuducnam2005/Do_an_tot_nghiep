"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import Link from "next/link";
import {
  AlertTriangle,
  ArrowUpRight,
  CheckCircle2,
  Loader2,
  RefreshCw,
  Send,
  ShieldCheck,
  Sparkles,
  X,
} from "lucide-react";
import { ADVISOR_AI_PRESETS } from "@/components/advisor/advisor-helpers";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { postAdvisorAiExplain } from "@/lib/api/advisor-client";
import { formatUserFacingError } from "@/lib/plain-language";
import type {
  AdvisorAiExplainResponse,
  AdvisorAiTurn,
  AdvisorTabKey,
} from "@/types/advisor";
import type { MetricCompareMode } from "@/types/metrics";

const AI_REQUEST_TIMEOUT_MS = 55_000;

interface AdvisorAiPanelProps {
  open: boolean;
  canViewCost: boolean;
  activeTab: AdvisorTabKey;
  periodDays: number;
  startDate: string;
  endDate: string;
  compareMode: MetricCompareMode;
  locationId: string;
  category: string;
  focusedProductId: string | null;
  focusedProductName: string | null;
  pendingQuestion: string | null;
  scopeSignature: string;
  onClearPendingQuestion: () => void;
  onNavigateLink?: (href: string) => void;
  onClose: () => void;
}

interface AiThreadItem {
  id: string;
  question: string;
  response: AdvisorAiExplainResponse;
  scopeSignatureAtRun: string;
}

export function AdvisorAiPanel({
  open,
  canViewCost,
  activeTab,
  periodDays,
  startDate,
  endDate,
  compareMode,
  locationId,
  category,
  focusedProductId,
  focusedProductName,
  pendingQuestion,
  scopeSignature,
  onClearPendingQuestion,
  onNavigateLink,
  onClose,
}: AdvisorAiPanelProps) {
  const [questionInput, setQuestionInput] = useState("");
  const [thread, setThread] = useState<AiThreadItem[]>([]);
  const [loading, setLoading] = useState(false);
  const [errorMsg, setErrorMsg] = useState("");
  const [lastFailedQuestion, setLastFailedQuestion] = useState("");
  const abortRef = useRef<AbortController | null>(null);
  const timeoutRef = useRef<number | null>(null);
  const timedOutRef = useRef(false);
  const lastDispatchedPendingRef = useRef<string | null>(null);

  const visiblePresets = useMemo(() => {
    const allowed = ADVISOR_AI_PRESETS.filter(
      (preset) => !preset.requiresCost || canViewCost,
    );
    return [...allowed].sort((a, b) => {
      const aMatch = a.tabHint === activeTab ? 0 : 1;
      const bMatch = b.tabHint === activeTab ? 0 : 1;
      return aMatch - bMatch;
    });
  }, [activeTab, canViewCost]);

  const clearTimer = () => {
    if (timeoutRef.current !== null) {
      window.clearTimeout(timeoutRef.current);
      timeoutRef.current = null;
    }
  };

  async function runAiQuestion(rawQuestion: string, forceRefresh = false) {
    const cleaned = rawQuestion.trim();
    if (cleaned.length < 3 || loading) return;

    abortRef.current?.abort();
    clearTimer();
    const ctrl = new AbortController();
    abortRef.current = ctrl;
    timedOutRef.current = false;

    timeoutRef.current = window.setTimeout(() => {
      timedOutRef.current = true;
      ctrl.abort();
    }, AI_REQUEST_TIMEOUT_MS);

    setLoading(true);
    setErrorMsg("");
    setLastFailedQuestion("");

    const history: AdvisorAiTurn[] = thread.slice(-3).flatMap((item) => [
      { role: "user" as const, content: item.question },
      { role: "assistant" as const, content: item.response.summary_vi },
    ]);

    try {
      const res = await postAdvisorAiExplain(
        {
          question: cleaned,
          active_tab: activeTab,
          period_days: periodDays,
          start_date: startDate || null,
          end_date: endDate || null,
          compare_mode: compareMode,
          location_id: locationId || null,
          category: category || null,
          product_id: focusedProductId || null,
          history,
          force_refresh: forceRefresh,
        },
        ctrl.signal,
      );
      setThread((prev) => [
        ...prev,
        {
          id: `${Date.now()}-${Math.random().toString(16).slice(2, 6)}`,
          question: cleaned,
          response: res,
          scopeSignatureAtRun: scopeSignature,
        },
      ]);
      setQuestionInput("");
    } catch (err) {
      if (timedOutRef.current) {
        setErrorMsg(
          "Trợ lý AI phản hồi lâu hơn dự kiến. Các bảng và biểu đồ bên cạnh vẫn sử dụng bình thường — bạn có thể bấm thử lại.",
        );
        setLastFailedQuestion(cleaned);
        return;
      }
      if (err instanceof DOMException && err.name === "AbortError") {
        return;
      }
      setErrorMsg(formatUserFacingError(err));
      setLastFailedQuestion(cleaned);
    } finally {
      clearTimer();
      setLoading(false);
    }
  }

  // Only triggers when user explicitly clicked a contextual AI button (never passive on page/tab open!)
  useEffect(() => {
    if (!open || !pendingQuestion) return;
    if (lastDispatchedPendingRef.current === pendingQuestion) return;
    lastDispatchedPendingRef.current = pendingQuestion;
    const q = pendingQuestion;
    void Promise.resolve().then(() => {
      onClearPendingQuestion();
      void runAiQuestion(q);
    });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [open, pendingQuestion]);

  useEffect(() => {
    return () => {
      clearTimer();
      abortRef.current?.abort();
    };
  }, []);

  useEffect(() => {
    if (!open) return;
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape") onClose();
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [open, onClose]);

  if (!open) return null;

  const latestItem = thread[thread.length - 1] ?? null;
  const isStaleScope =
    latestItem !== null && latestItem.scopeSignatureAtRun !== scopeSignature;

  return (
    <aside
      aria-label="Trợ lý AI Cố vấn kinh doanh"
      data-testid="advisor-ai-panel"
      className="max-xl:fixed max-xl:inset-0 max-xl:z-50 max-xl:flex max-xl:justify-end max-xl:bg-slate-950/40 xl:sticky xl:top-20 xl:w-[400px] xl:shrink-0"
      onClick={(e) => {
        if (e.target === e.currentTarget) onClose();
      }}
    >
      <div className="flex h-full w-full max-w-md flex-col border-l border-border bg-surface shadow-2xl xl:h-[calc(100vh-6.25rem)] xl:max-w-none xl:rounded-2xl xl:border xl:shadow-sm">
        {/* Header */}
        <div className="flex items-start justify-between gap-2 border-b border-border px-4 py-3">
          <div className="min-w-0">
            <div className="flex items-center gap-1.5">
              <Sparkles
                className="h-4 w-4 shrink-0 text-primary"
                aria-hidden="true"
              />
              <h2 className="truncate text-sm font-semibold text-on-surface">
                Trợ lý AI theo phạm vi đang xem
              </h2>
            </div>
            <p className="mt-0.5 text-[11px] leading-snug text-text-secondary">
              Chỉ trả lời khi bạn bấm hỏi • Giữ đúng kỳ, chi nhánh và quyền xem giá vốn
              {focusedProductName ? ` • Đang xem: ${focusedProductName}` : ""}
            </p>
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label="Đóng trợ lý AI"
            className="cursor-pointer rounded-lg p-1.5 text-text-secondary hover:bg-neutral hover:text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
          >
            <X className="h-4 w-4" aria-hidden="true" />
          </button>
        </div>

        {/* Preset Contextual Buttons */}
        <div className="border-b border-border bg-surface-subtle/50 px-4 py-2.5">
          <p className="mb-1.5 text-[11px] font-medium text-text-secondary">
            Câu hỏi gợi ý nhanh:
          </p>
          <div className="flex flex-wrap gap-1.5">
            {visiblePresets.map((preset) => (
              <button
                key={preset.id}
                type="button"
                disabled={loading}
                onClick={() => void runAiQuestion(preset.question)}
                data-testid={`advisor-ai-preset-${preset.id}`}
                className="cursor-pointer rounded-full border border-border bg-surface px-2.5 py-1 text-left text-[11px] font-medium text-on-surface transition-colors hover:border-primary/40 hover:bg-primary/5 disabled:opacity-50"
              >
                {preset.label}
              </button>
            ))}
          </div>
        </div>

        {/* Stale Context Warning when user changed filters after an answer */}
        {isStaleScope ? (
          <div
            className="flex flex-wrap items-center justify-between gap-2 border-b border-amber-200 bg-amber-50 px-4 py-2 text-xs text-amber-900"
            data-testid="advisor-ai-stale-banner"
          >
            <span>
              Bộ lọc vừa thay đổi — câu trả lời bên dưới thuộc phạm vi trước đó.
            </span>
            <Button
              size="sm"
              variant="outline"
              disabled={loading}
              onClick={() =>
                latestItem && void runAiQuestion(latestItem.question, true)
              }
            >
              <RefreshCw className="h-3 w-3" aria-hidden="true" />
              <span>Hỏi lại theo bộ lọc mới</span>
            </Button>
          </div>
        ) : null}

        {/* Conversation Body */}
        <div className="flex-1 space-y-4 overflow-y-auto p-4 text-xs">
          {thread.length === 0 && !loading && !errorMsg ? (
            <div className="rounded-xl border border-dashed border-border p-5 text-center text-text-secondary">
              <p className="font-medium text-on-surface">
                Chọn câu hỏi gợi ý ở trên hoặc nhập câu hỏi bên dưới
              </p>
              <p className="mt-1 leading-relaxed">
                Biểu đồ và bảng số liệu vẫn hiển thị song song để bạn đối chiếu trực tiếp.
                Mọi số liệu trợ lý nêu ra đều lấy từ dữ liệu thực tế trong phạm vi đang chọn.
              </p>
            </div>
          ) : null}

          {thread.map((item) => (
            <div key={item.id} className="space-y-2.5">
              <div className="ml-6 rounded-xl bg-primary px-3 py-2 text-white">
                <p className="font-medium">{item.question}</p>
              </div>

              <div
                className="space-y-3 rounded-xl border border-border bg-surface p-3.5 shadow-xs"
                data-testid="advisor-ai-answer-card"
              >
                <div className="flex flex-wrap items-center justify-between gap-1.5 border-b border-border pb-2">
                  <div className="flex flex-wrap items-center gap-1.5">
                    <Badge
                      variant={
                        item.response.verification_status === "VERIFIED_GROUNDED"
                          ? "success"
                          : item.response.verification_status ===
                              "ABSTAINED_INSUFFICIENT_EVIDENCE"
                            ? "warning"
                            : "teal"
                      }
                    >
                      <ShieldCheck
                        className="mr-1 h-3 w-3"
                        aria-hidden="true"
                      />
                      {item.response.verification_status === "VERIFIED_GROUNDED"
                        ? "Đã kiểm khớp số liệu"
                        : item.response.verification_status ===
                            "ABSTAINED_INSUFFICIENT_EVIDENCE"
                          ? "Không đủ căn cứ / ngoài quyền"
                          : "Đã đối chiếu an toàn"}
                    </Badge>
                    {item.response.cache_hit ? (
                      <Badge variant="neutral">Kết quả cùng phạm vi</Badge>
                    ) : null}
                  </div>
                  <span className="text-[10px] text-text-muted">
                    {item.response.scope_summary_vi}
                  </span>
                </div>

                {/* 1. Nhận định chính */}
                <div className="space-y-1">
                  <p className="text-[11px] font-semibold text-text-secondary">
                    1. Nhận định chính
                  </p>
                  <p className="leading-relaxed text-on-surface">
                    {item.response.summary_vi}
                  </p>
                </div>

                {/* 2. Số liệu làm căn cứ */}
                {item.response.key_findings_vi.length > 0 ? (
                  <div className="space-y-1">
                    <p className="text-[11px] font-semibold text-text-secondary">
                      2. Số liệu làm căn cứ
                    </p>
                    <ul className="space-y-1 text-text-secondary">
                      {item.response.key_findings_vi.map((f, idx) => (
                        <li key={idx} className="leading-relaxed">
                          • {f}
                        </li>
                      ))}
                    </ul>
                  </div>
                ) : null}

                {/* 3. Hành động nên cân nhắc */}
                {item.response.priority_actions_vi.length > 0 ? (
                  <div className="space-y-1 rounded-lg border border-emerald-200/70 bg-emerald-50/40 p-2.5">
                    <p className="flex items-center gap-1 font-semibold text-emerald-900">
                      <CheckCircle2
                        className="h-3.5 w-3.5"
                        aria-hidden="true"
                      />
                      <span>3. Hành động nên cân nhắc</span>
                    </p>
                    <ul className="space-y-1 text-emerald-950">
                      {item.response.priority_actions_vi.map((a, idx) => (
                        <li key={idx} className="leading-relaxed">
                          • {a}
                        </li>
                      ))}
                    </ul>
                  </div>
                ) : null}

                {/* 4. Điều kiện hoặc thông tin còn thiếu */}
                {item.response.missing_data_notes_vi.length > 0 ? (
                  <div className="space-y-0.5 rounded-lg border border-amber-200/70 bg-amber-50/50 p-2.5 text-[11px] text-amber-900">
                    <p className="font-semibold">
                      4. Điều kiện & thông tin còn thiếu
                    </p>
                    {item.response.missing_data_notes_vi.map((m, idx) => (
                      <p key={idx}>• {m}</p>
                    ))}
                  </div>
                ) : null}

                {/* 5. Căn cứ số liệu kèm link mở mục liên quan */}
                {item.response.citations.length > 0 ? (
                  <div className="space-y-1.5 border-t border-border pt-2">
                    <p className="text-[11px] font-semibold text-text-secondary">
                      Mở trực tiếp số liệu & danh sách liên quan:
                    </p>
                    <div className="space-y-1">
                      {item.response.citations.map((cit) => {
                        const isAdvisorHref =
                          cit.deep_link_href?.startsWith("/advisor") ?? false;
                        return (
                          <div
                            key={cit.cite_id}
                            className="flex items-center justify-between gap-2 rounded-md bg-surface-subtle px-2 py-1.5 text-[11px] text-text-secondary"
                          >
                            <div className="min-w-0">
                              <strong className="text-on-surface">
                                [{cit.cite_id}] {cit.label_vi}:
                              </strong>{" "}
                              <span className="tabular-nums">
                                {cit.formatted_value}
                              </span>
                            </div>
                            {cit.deep_link_href ? (
                              isAdvisorHref && onNavigateLink ? (
                                <button
                                  type="button"
                                  onClick={() =>
                                    onNavigateLink(cit.deep_link_href)
                                  }
                                  className="inline-flex shrink-0 cursor-pointer items-center gap-0.5 font-medium text-primary hover:underline"
                                >
                                  <span>Mở</span>
                                  <ArrowUpRight
                                    className="h-3 w-3"
                                    aria-hidden="true"
                                  />
                                </button>
                              ) : (
                                <Link
                                  href={cit.deep_link_href}
                                  className="inline-flex shrink-0 items-center gap-0.5 font-medium text-primary hover:underline"
                                >
                                  <span>Mở</span>
                                  <ArrowUpRight
                                    className="h-3 w-3"
                                    aria-hidden="true"
                                  />
                                </Link>
                              )
                            ) : null}
                          </div>
                        );
                      })}
                    </div>
                  </div>
                ) : null}

                <p className="text-[10px] leading-relaxed text-text-muted">
                  {item.response.verification_note_vi}{" "}
                  {item.response.disclaimer_vi}
                </p>
              </div>
            </div>
          ))}

          {loading ? (
            <div className="flex items-center justify-between gap-2 rounded-xl border border-border bg-surface-subtle/60 p-3 text-xs text-text-secondary">
              <div className="flex items-center gap-2">
                <Loader2
                  className="h-4 w-4 shrink-0 animate-spin text-primary"
                  aria-hidden="true"
                />
                <span>Đang đối chiếu số liệu trong phạm vi đang xem…</span>
              </div>
              <Button
                size="sm"
                variant="outline"
                onClick={() => {
                  clearTimer();
                  timedOutRef.current = false;
                  abortRef.current?.abort();
                  setLoading(false);
                }}
              >
                Hủy
              </Button>
            </div>
          ) : null}

          {errorMsg ? (
            <div className="space-y-2 rounded-xl border border-red-200 bg-red-50 p-3 text-xs text-red-800">
              <div className="flex items-start gap-2">
                <AlertTriangle
                  className="mt-0.5 h-4 w-4 shrink-0"
                  aria-hidden="true"
                />
                <span>{errorMsg}</span>
              </div>
              {lastFailedQuestion ? (
                <Button
                  size="sm"
                  variant="outline"
                  onClick={() => void runAiQuestion(lastFailedQuestion)}
                >
                  <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />
                  <span>Thử hỏi lại</span>
                </Button>
              ) : null}
            </div>
          ) : null}
        </div>

        {/* Input Footer */}
        <form
          onSubmit={(e) => {
            e.preventDefault();
            void runAiQuestion(questionInput);
          }}
          className="flex items-center gap-2 border-t border-border p-3"
        >
          <input
            type="text"
            value={questionInput}
            onChange={(e) => setQuestionInput(e.target.value)}
            placeholder="Hỏi về sức bán, tồn kho, hạn dùng, lãi gộp…"
            aria-label="Nhập câu hỏi cho trợ lý AI Cố vấn kinh doanh"
            className="h-9 flex-1 rounded-lg border border-border bg-surface px-3 text-xs text-on-surface focus:outline-none focus:ring-2 focus:ring-primary"
            disabled={loading}
            data-testid="advisor-ai-input"
          />
          <Button
            type="submit"
            size="sm"
            disabled={loading || questionInput.trim().length < 3}
            data-testid="advisor-ai-send-btn"
          >
            <Send className="h-3.5 w-3.5" aria-hidden="true" />
            <span>Hỏi</span>
          </Button>
        </form>
      </div>
    </aside>
  );
}
