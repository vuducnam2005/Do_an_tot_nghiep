"use client";

import { useEffect, useRef, useState } from "react";
import {
  AlertTriangle,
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

interface AdvisorAiPanelProps {
  open: boolean;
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
  onClose,
}: AdvisorAiPanelProps) {
  const [questionInput, setQuestionInput] = useState("");
  const [thread, setThread] = useState<AiThreadItem[]>([]);
  const [loading, setLoading] = useState(false);
  const [errorMsg, setErrorMsg] = useState("");
  const [lastFailedQuestion, setLastFailedQuestion] = useState("");
  const abortRef = useRef<AbortController | null>(null);
  const lastDispatchedPendingRef = useRef<string | null>(null);

  async function runAiQuestion(rawQuestion: string, forceRefresh = false) {
    const cleaned = rawQuestion.trim();
    if (cleaned.length < 3 || loading) return;

    abortRef.current?.abort();
    const ctrl = new AbortController();
    abortRef.current = ctrl;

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
      if (err instanceof DOMException && err.name === "AbortError") {
        return;
      }
      setErrorMsg(formatUserFacingError(err));
      setLastFailedQuestion(cleaned);
    } finally {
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
    <div
      className="fixed inset-0 z-50 flex justify-end bg-slate-950/40"
      role="dialog"
      aria-modal="true"
      aria-label="Trợ lý AI Cố vấn kinh doanh"
      data-testid="advisor-ai-panel"
      onClick={(e) => {
        if (e.target === e.currentTarget) onClose();
      }}
    >
      <div className="flex h-full w-full max-w-xl flex-col border-l border-border bg-surface shadow-2xl">
        {/* Header */}
        <div className="flex items-start justify-between gap-3 border-b border-border px-5 py-3.5">
          <div>
            <div className="flex items-center gap-1.5">
              <Sparkles className="h-4 w-4 text-primary" aria-hidden="true" />
              <h2 className="text-sm font-semibold text-on-surface">
                Trợ lý AI giải thích theo phạm vi đang xem
              </h2>
            </div>
            <p className="mt-0.5 text-[11px] text-text-secondary">
              Chỉ chạy khi bạn bấm hỏi • Mọi số liệu được đối chiếu với chứng cứ cùng bộ lọc
              {focusedProductName ? ` • Đang tập trung: ${focusedProductName}` : ""}
            </p>
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label="Đóng trợ lý AI"
            className="rounded-lg p-1.5 text-text-secondary hover:bg-neutral hover:text-on-surface"
          >
            <X className="h-4 w-4" aria-hidden="true" />
          </button>
        </div>

        {/* Preset Contextual Buttons */}
        <div className="border-b border-border bg-surface-subtle/50 px-5 py-3">
          <p className="mb-2 text-[11px] font-medium text-text-secondary">
            Câu hỏi gợi ý nhanh theo bối cảnh:
          </p>
          <div className="flex flex-wrap gap-1.5">
            {ADVISOR_AI_PRESETS.map((preset) => (
              <button
                key={preset.id}
                type="button"
                disabled={loading}
                onClick={() => void runAiQuestion(preset.question)}
                data-testid={`advisor-ai-preset-${preset.id}`}
                className="cursor-pointer rounded-full border border-border bg-surface px-2.5 py-1 text-[11px] font-medium text-on-surface transition-colors hover:border-primary/40 hover:bg-primary/5 disabled:opacity-50"
              >
                {preset.label}
              </button>
            ))}
          </div>
        </div>

        {/* Stale Context Warning when user changed filters after an answer */}
        {isStaleScope ? (
          <div
            className="flex items-center justify-between gap-2 border-b border-amber-200 bg-amber-50 px-5 py-2 text-xs text-amber-900"
            data-testid="advisor-ai-stale-banner"
          >
            <span>
              Bộ lọc hoặc chi nhánh vừa thay đổi — câu trả lời bên dưới thuộc phạm vi trước đó.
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
        <div className="flex-1 space-y-4 overflow-y-auto p-5 text-xs">
          {thread.length === 0 && !loading && !errorMsg ? (
            <div className="rounded-xl border border-dashed border-border p-6 text-center text-text-secondary">
              <p className="font-medium text-on-surface">
                Chọn một câu hỏi gợi ý ở trên hoặc nhập câu hỏi bên dưới
              </p>
              <p className="mt-1 leading-relaxed">
                Hệ thống không tự gọi AI khi mở trang hay chuyển tab. Khi bạn bấm gửi,
                trợ lý sẽ đọc đúng kỳ bán hàng, chi nhánh, tồn kho, lô hạn dùng và quyền xem giá vốn hiện tại.
              </p>
            </div>
          ) : null}

          {thread.map((item) => (
            <div key={item.id} className="space-y-2.5">
              <div className="ml-8 rounded-xl bg-primary px-3.5 py-2 text-white">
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
                      <ShieldCheck className="mr-1 h-3 w-3" aria-hidden="true" />
                      {item.response.verification_status === "VERIFIED_GROUNDED"
                        ? "Đã kiểm khớp số liệu"
                        : item.response.verification_status ===
                            "ABSTAINED_INSUFFICIENT_EVIDENCE"
                          ? "Không đủ căn cứ / ngoài quyền"
                          : "Đã hậu kiểm an toàn"}
                    </Badge>
                    {item.response.cache_hit ? (
                      <Badge variant="neutral">Dùng kết quả đã lưu cùng phạm vi</Badge>
                    ) : null}
                  </div>
                  <span className="text-[10px] text-text-muted">
                    {item.response.scope_summary_vi}
                  </span>
                </div>

                <p className="leading-relaxed text-on-surface">
                  {item.response.summary_vi}
                </p>

                {item.response.key_findings_vi.length > 0 ? (
                  <div className="space-y-1">
                    <p className="font-semibold text-on-surface">Phát hiện chính</p>
                    <ul className="space-y-1 text-text-secondary">
                      {item.response.key_findings_vi.map((f, idx) => (
                        <li key={idx} className="leading-relaxed">
                          • {f}
                        </li>
                      ))}
                    </ul>
                  </div>
                ) : null}

                {item.response.priority_actions_vi.length > 0 ? (
                  <div className="space-y-1 rounded-lg border border-emerald-200/70 bg-emerald-50/40 p-2.5">
                    <p className="flex items-center gap-1 font-semibold text-emerald-900">
                      <CheckCircle2 className="h-3.5 w-3.5" aria-hidden="true" />
                      <span>Gợi ý kiểm tra ưu tiên</span>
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

                {item.response.missing_data_notes_vi.length > 0 ? (
                  <div className="space-y-0.5 text-[11px] text-amber-800">
                    <p className="font-semibold">Dữ liệu còn thiếu / giới hạn:</p>
                    {item.response.missing_data_notes_vi.map((m, idx) => (
                      <p key={idx}>• {m}</p>
                    ))}
                  </div>
                ) : null}

                {item.response.citations.length > 0 ? (
                  <div className="space-y-1 border-t border-border pt-2">
                    <p className="text-[11px] font-medium text-text-secondary">
                      Căn cứ số liệu đính kèm:
                    </p>
                    <div className="space-y-1">
                      {item.response.citations.map((cit) => (
                        <div
                          key={cit.cite_id}
                          className="rounded-md bg-surface-subtle px-2 py-1 text-[11px] text-text-secondary"
                        >
                          <strong className="text-on-surface">
                            [{cit.cite_id}] {cit.source_tool_label_vi} — {cit.label_vi}:
                          </strong>{" "}
                          {cit.formatted_value}
                        </div>
                      ))}
                    </div>
                  </div>
                ) : null}

                <p className="text-[10px] leading-relaxed text-text-muted">
                  {item.response.verification_note_vi} {item.response.disclaimer_vi}
                </p>
              </div>
            </div>
          ))}

          {loading ? (
            <div className="flex items-center justify-between rounded-xl border border-border bg-surface-subtle/60 p-3.5 text-xs text-text-secondary">
              <div className="flex items-center gap-2">
                <Loader2 className="h-4 w-4 animate-spin text-primary" aria-hidden="true" />
                <span>Đang phân tích chứng cứ và đối chiếu số liệu…</span>
              </div>
              <Button
                size="sm"
                variant="outline"
                onClick={() => {
                  abortRef.current?.abort();
                  setLoading(false);
                }}
              >
                Hủy
              </Button>
            </div>
          ) : null}

          {errorMsg ? (
            <div className="space-y-2 rounded-xl border border-red-200 bg-red-50 p-3.5 text-xs text-red-800">
              <div className="flex items-start gap-2">
                <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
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
          className="flex items-center gap-2 border-t border-border p-3.5"
        >
          <input
            type="text"
            value={questionInput}
            onChange={(e) => setQuestionInput(e.target.value)}
            placeholder="Hỏi thêm về mặt hàng, tồn kho, hạn dùng hoặc biến động kỳ..."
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
    </div>
  );
}
