"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import {
  ArrowUpRight,
  Bell,
  BellOff,
  CheckCircle2,
  Download,
  FileText,
  Image as ImageIcon,
  Info,
  Loader2,
  Pin,
  Shield,
  Sparkles,
  UserMinus,
  UserPlus,
  Users,
  X,
} from "lucide-react";
import { BusinessCardBubble } from "@/components/messaging/business-card-bubble";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  fetchConversationMedia,
  manageConversationMembers,
  requestMessagingAiAssist,
  updateConversationPrefs,
} from "@/lib/api/messaging-client";
import { formatDateTimeVi } from "@/lib/formatters/retail";
import { formatUserFacingError } from "@/lib/plain-language";
import { cn } from "@/lib/utils";
import type { AuthUserPublic } from "@/types/auth";
import type {
  AttachmentItem,
  ConversationMediaResponse,
  ConversationSummaryItem,
  DirectoryUserItem,
  MessagingAiAssistResponse,
  MessagingAiMode,
  MessagingPolicyResponse,
} from "@/types/messaging";

function formatFileSize(bytes: number): string {
  if (bytes >= 1024 * 1024) {
    return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
  }
  if (bytes >= 1024) {
    return `${Math.round(bytes / 1024)} KB`;
  }
  return `${bytes} B`;
}

export function MessagingInfoPanel({
  conversation,
  user,
  directory,
  policy,
  onClose,
  onConversationUpdated,
  onOpenLightbox,
  onInsertDraft,
}: {
  conversation: ConversationSummaryItem;
  user: AuthUserPublic;
  directory: DirectoryUserItem[];
  policy: MessagingPolicyResponse | null;
  onClose: () => void;
  onConversationUpdated: (updated: ConversationSummaryItem) => void;
  onOpenLightbox: (images: AttachmentItem[], index: number) => void;
  onInsertDraft: (draft: string) => void;
}) {
  const [tab, setTab] = useState<"INFO" | "MEDIA" | "AI">("INFO");
  const [media, setMedia] = useState<ConversationMediaResponse | null>(null);
  const [mediaLoading, setMediaLoading] = useState(false);
  const [busyAction, setBusyAction] = useState(false);
  const [addUserId, setAddUserId] = useState("");
  const [err, setErr] = useState("");

  // On-demand AI state (NEVER called automatically!)
  const [aiBusy, setAiBusy] = useState(false);
  const [aiResult, setAiResult] = useState<MessagingAiAssistResponse | null>(null);
  const [aiError, setAiError] = useState("");

  const canUseAi = user.permissions.includes("assistant:use");

  const [prevConvId, setPrevConvId] = useState(conversation.conversation_id);
  if (conversation.conversation_id !== prevConvId) {
    setPrevConvId(conversation.conversation_id);
    setAiResult(null);
    setAiError("");
    setMedia(null);
  }

  useEffect(() => {
    if (tab !== "MEDIA") {
      return;
    }
    let active = true;
    fetchConversationMedia(conversation.conversation_id)
      .then((res) => {
        if (active) {
          setMedia(res);
        }
      })
      .catch(() => {
        if (active) {
          setMedia({ images: [], files: [], business_cards: [] });
        }
      })
      .finally(() => {
        if (active) {
          setMediaLoading(false);
        }
      });
    return () => {
      active = false;
    };
  }, [conversation.conversation_id, tab]);

  const handleTogglePref = async (patch: { is_pinned?: boolean; is_muted?: boolean }) => {
    setBusyAction(true);
    setErr("");
    try {
      const updated = await updateConversationPrefs(conversation.conversation_id, patch);
      onConversationUpdated(updated);
    } catch (e) {
      setErr(formatUserFacingError(e, "Không thể cập nhật tùy chọn hội thoại."));
    } finally {
      setBusyAction(false);
    }
  };

  const handleAddMember = async () => {
    if (!addUserId) {
      return;
    }
    setBusyAction(true);
    setErr("");
    try {
      const updated = await manageConversationMembers(conversation.conversation_id, {
        add_user_ids: [Number(addUserId)],
      });
      setAddUserId("");
      onConversationUpdated(updated);
    } catch (e) {
      setErr(formatUserFacingError(e, "Không thể thêm thành viên vào nhóm."));
    } finally {
      setBusyAction(false);
    }
  };

  const handleRemoveMember = async (targetUid: number) => {
    setBusyAction(true);
    setErr("");
    try {
      const updated = await manageConversationMembers(conversation.conversation_id, {
        remove_user_id: targetUid,
      });
      onConversationUpdated(updated);
    } catch (e) {
      setErr(formatUserFacingError(e, "Không thể gỡ thành viên khỏi nhóm."));
    } finally {
      setBusyAction(false);
    }
  };

  const handleRunAi = async (mode: MessagingAiMode) => {
    setAiBusy(true);
    setAiError("");
    try {
      const res = await requestMessagingAiAssist(conversation.conversation_id, {
        mode,
      });
      setAiResult(res);
    } catch (e) {
      setAiError(
        formatUserFacingError(e, "Trợ lý AI tạm thời chưa thể xử lý hội thoại này."),
      );
    } finally {
      setAiBusy(false);
    }
  };

  const existingMemberIds = new Set(conversation.participants.map((p) => p.user_id));
  const eligibleToAdd = directory.filter((u) => {
    if (existingMemberIds.has(u.user_id)) {
      return false;
    }
    if (conversation.conversation_type === "STORE_GROUP" && conversation.location_id) {
      const isCoord =
        u.role === "admin" ||
        (u.role === "manager" && u.location_access_mode === "ALL_LOCATIONS");
      return isCoord || u.location_ids.includes(conversation.location_id);
    }
    return true;
  });

  return (
    <aside
      aria-label="Thông tin hội thoại, tệp đính kèm và hỗ trợ AI"
      className="flex h-full w-full flex-col border-l border-border bg-surface lg:w-[320px] xl:w-[340px]"
    >
      <div className="flex items-center justify-between border-b border-border px-3.5 py-3">
        <div className="flex items-center gap-1">
          <button
            type="button"
            onClick={() => setTab("INFO")}
            className={cn(
              "cursor-pointer rounded-lg px-2.5 py-1.5 text-xs font-semibold",
              tab === "INFO"
                ? "bg-primary-soft text-primary"
                : "text-text-secondary hover:bg-neutral",
            )}
          >
            Thông tin
          </button>
          <button
            type="button"
            onClick={() => {
              setTab("MEDIA");
              setMediaLoading(true);
            }}
            className={cn(
              "cursor-pointer rounded-lg px-2.5 py-1.5 text-xs font-semibold",
              tab === "MEDIA"
                ? "bg-primary-soft text-primary"
                : "text-text-secondary hover:bg-neutral",
            )}
          >
            Ảnh &amp; Tệp
          </button>
          {canUseAi ? (
            <button
              type="button"
              onClick={() => setTab("AI")}
              className={cn(
                "inline-flex cursor-pointer items-center gap-1 rounded-lg px-2.5 py-1.5 text-xs font-semibold",
                tab === "AI"
                  ? "bg-primary-soft text-primary"
                  : "text-text-secondary hover:bg-neutral",
              )}
            >
              <Sparkles className="h-3 w-3" aria-hidden="true" />
              <span>AI</span>
            </button>
          ) : null}
        </div>
        <button
          type="button"
          onClick={onClose}
          aria-label="Đóng bảng thông tin"
          className="inline-flex h-8 w-8 cursor-pointer items-center justify-center rounded-lg text-text-muted hover:bg-neutral hover:text-on-surface"
        >
          <X className="h-4 w-4" aria-hidden="true" />
        </button>
      </div>

      <div className="flex-1 overflow-y-auto p-3.5 text-xs">
        {err ? (
          <div className="mb-3 rounded-lg border border-danger-border bg-danger-bg px-3 py-2 text-danger-text">
            {err}
          </div>
        ) : null}

        {tab === "INFO" ? (
          <div className="space-y-4">
            <div className="space-y-1">
              <p className="text-sm font-semibold text-on-surface">
                {conversation.title}
              </p>
              {conversation.subtitle ? (
                <p className="text-text-secondary">{conversation.subtitle}</p>
              ) : null}
              {conversation.description ? (
                <p className="rounded-lg bg-neutral/70 p-2.5 text-[11px] text-text-secondary">
                  {conversation.description}
                </p>
              ) : null}
              {conversation.work_entity_href ? (
                <Link
                  href={conversation.work_entity_href}
                  className="mt-1 inline-flex items-center gap-1 font-semibold text-primary hover:underline"
                >
                  <span>Mở đối tượng nghiệp vụ gắn kèm</span>
                  <ArrowUpRight className="h-3.5 w-3.5" aria-hidden="true" />
                </Link>
              ) : null}
            </div>

            <div className="grid grid-cols-2 gap-2">
              <Button
                type="button"
                size="sm"
                variant="outline"
                disabled={busyAction}
                onClick={() =>
                  void handleTogglePref({ is_pinned: !conversation.is_pinned })
                }
              >
                <Pin className="h-3.5 w-3.5" aria-hidden="true" />
                <span>{conversation.is_pinned ? "Bỏ ghim" : "Ghim lên đầu"}</span>
              </Button>
              <Button
                type="button"
                size="sm"
                variant="outline"
                disabled={busyAction}
                onClick={() =>
                  void handleTogglePref({ is_muted: !conversation.is_muted })
                }
              >
                {conversation.is_muted ? (
                  <Bell className="h-3.5 w-3.5" aria-hidden="true" />
                ) : (
                  <BellOff className="h-3.5 w-3.5" aria-hidden="true" />
                )}
                <span>{conversation.is_muted ? "Bật thông báo" : "Tắt thông báo"}</span>
              </Button>
            </div>

            {/* Members */}
            <div className="space-y-2 border-t border-border pt-3">
              <div className="flex items-center justify-between">
                <p className="flex items-center gap-1.5 font-semibold text-on-surface">
                  <Users className="h-3.5 w-3.5 text-primary" aria-hidden="true" />
                  <span>Thành viên ({conversation.participants.length})</span>
                </p>
                {conversation.conversation_type === "ANNOUNCEMENT" ? (
                  <Badge variant="teal">
                    Đã xác nhận {conversation.announcement_acked_count}/
                    {conversation.announcement_total_recipients}
                  </Badge>
                ) : null}
              </div>

              {conversation.can_manage_members && eligibleToAdd.length > 0 ? (
                <div className="flex items-center gap-1.5">
                  <select
                    aria-label="Chọn thành viên thêm vào nhóm"
                    value={addUserId}
                    onChange={(e) => setAddUserId(e.target.value)}
                    className="h-8 flex-1 rounded-lg border border-border-strong bg-surface px-2 text-xs text-on-surface"
                  >
                    <option value="">Chọn người thêm vào nhóm...</option>
                    {eligibleToAdd.map((u) => (
                      <option key={u.user_id} value={String(u.user_id)}>
                        {u.display_name} ({u.location_names[0] || u.role_label_vi})
                      </option>
                    ))}
                  </select>
                  <Button
                    type="button"
                    size="sm"
                    variant="primary"
                    disabled={!addUserId || busyAction}
                    onClick={() => void handleAddMember()}
                  >
                    <UserPlus className="h-3.5 w-3.5" aria-hidden="true" />
                  </Button>
                </div>
              ) : null}

              <div className="space-y-1.5">
                {conversation.participants.map((p) => (
                  <div
                    key={p.user_id}
                    className="flex items-center justify-between gap-2 rounded-lg border border-border/80 bg-neutral/40 px-2.5 py-2"
                  >
                    <div className="min-w-0">
                      <div className="flex items-center gap-1.5">
                        <span
                          className={cn(
                            "h-2 w-2 shrink-0 rounded-full",
                            p.is_online ? "bg-[#10B981]" : "bg-[#94A3B8]",
                          )}
                        />
                        <span className="truncate font-semibold text-on-surface">
                          {p.display_name}
                        </span>
                        {p.user_id === user.id ? (
                          <span className="text-[10px] text-text-muted">(Bạn)</span>
                        ) : null}
                      </div>
                      <p className="truncate text-[10.5px] text-text-muted">
                        @{p.username}
                        {p.location_names.length > 0
                          ? ` · ${p.location_names[0]}`
                          : ""}
                      </p>
                      {conversation.conversation_type === "ANNOUNCEMENT" &&
                      p.member_role === "READ_ONLY" ? (
                        <p className="mt-0.5 text-[10.5px]">
                          {conversation.last_seq > 0 &&
                          p.announcement_ack_seq >= conversation.last_seq ? (
                            <span className="inline-flex items-center gap-1 text-success-text">
                              <CheckCircle2 className="h-3 w-3" aria-hidden="true" />
                              Đã xác nhận đọc{" "}
                              {p.announcement_ack_at
                                ? `(${formatDateTimeVi(p.announcement_ack_at)})`
                                : ""}
                            </span>
                          ) : (
                            <span className="text-warning-text">Chưa xác nhận đọc</span>
                          )}
                        </p>
                      ) : null}
                    </div>
                    {conversation.can_manage_members &&
                    p.user_id !== user.id &&
                    p.member_role !== "OWNER" ? (
                      <button
                        type="button"
                        disabled={busyAction}
                        onClick={() => void handleRemoveMember(p.user_id)}
                        title="Gỡ khỏi nhóm"
                        aria-label={`Gỡ ${p.display_name} khỏi nhóm`}
                        className="inline-flex h-7 w-7 shrink-0 cursor-pointer items-center justify-center rounded-md text-text-muted hover:bg-danger-bg hover:text-danger-text"
                      >
                        <UserMinus className="h-3.5 w-3.5" aria-hidden="true" />
                      </button>
                    ) : null}
                  </div>
                ))}
              </div>
              <p className="text-[10.5px] text-text-muted">
                Thành viên mới được thêm chỉ xem tin nhắn kể từ thời điểm tham gia; người bị gỡ sẽ lập tức không thể xem tin hay tải tệp cũ.
              </p>
            </div>

            {policy ? (
              <div className="space-y-1 rounded-xl border border-border bg-neutral/50 p-3 text-[11px] text-text-secondary">
                <p className="flex items-center gap-1.5 font-semibold text-on-surface">
                  <Shield className="h-3.5 w-3.5 text-teal-700" aria-hidden="true" />
                  <span>Quy chuẩn bảo vệ trao đổi nội bộ</span>
                </p>
                <p>{policy.protection_summary_vi}</p>
              </div>
            ) : null}
          </div>
        ) : tab === "MEDIA" ? (
          <div className="space-y-4">
            {mediaLoading ? (
              <div className="flex items-center justify-center py-8 text-text-muted">
                <Loader2 className="mr-2 h-4 w-4 animate-spin" aria-hidden="true" />
                <span>Đang tải ảnh &amp; tệp...</span>
              </div>
            ) : !media ? null : (
              <>
                <div className="space-y-2">
                  <p className="flex items-center gap-1.5 font-semibold text-on-surface">
                    <ImageIcon className="h-3.5 w-3.5 text-primary" aria-hidden="true" />
                    <span>Ảnh ({media.images.length})</span>
                  </p>
                  {media.images.length === 0 ? (
                    <p className="text-[11px] text-text-muted">Chưa có hình ảnh nào.</p>
                  ) : (
                    <div className="grid grid-cols-3 gap-1.5">
                      {media.images.map((img, idx) => (
                        <button
                          key={img.attachment_id}
                          type="button"
                          onClick={() => onOpenLightbox(media.images, idx)}
                          className="aspect-square cursor-pointer overflow-hidden rounded-lg border border-border bg-neutral"
                        >
                          {/* eslint-disable-next-line @next/next/no-img-element */}
                          <img
                            src={img.thumbnail_url || img.download_url}
                            alt={img.original_filename}
                            loading="lazy"
                            className="h-full w-full object-cover"
                          />
                        </button>
                      ))}
                    </div>
                  )}
                </div>

                <div className="space-y-2 border-t border-border pt-3">
                  <p className="flex items-center gap-1.5 font-semibold text-on-surface">
                    <FileText className="h-3.5 w-3.5 text-primary" aria-hidden="true" />
                    <span>Tệp tài liệu ({media.files.length})</span>
                  </p>
                  {media.files.length === 0 ? (
                    <p className="text-[11px] text-text-muted">Chưa có tệp tài liệu nào.</p>
                  ) : (
                    <div className="space-y-1.5">
                      {media.files.map((f) => (
                        <a
                          key={f.attachment_id}
                          href={f.download_url}
                          download={f.original_filename}
                          className="flex items-center justify-between gap-2 rounded-lg border border-border px-2.5 py-2 hover:bg-neutral/70"
                        >
                          <div className="min-w-0">
                            <p className="truncate font-medium text-on-surface">
                              {f.original_filename}
                            </p>
                            <p className="text-[10.5px] text-text-muted">
                              {formatFileSize(f.size_bytes)} · {f.file_kind}
                            </p>
                          </div>
                          <Download className="h-3.5 w-3.5 shrink-0 text-primary" aria-hidden="true" />
                        </a>
                      ))}
                    </div>
                  )}
                </div>

                <div className="space-y-2 border-t border-border pt-3">
                  <p className="flex items-center gap-1.5 font-semibold text-on-surface">
                    <Info className="h-3.5 w-3.5 text-primary" aria-hidden="true" />
                    <span>Thẻ nghiệp vụ đã chia sẻ ({media.business_cards.length})</span>
                  </p>
                  {media.business_cards.length === 0 ? (
                    <p className="text-[11px] text-text-muted">Chưa chia sẻ thẻ công việc nào.</p>
                  ) : (
                    <div className="space-y-2">
                      {media.business_cards.map((m) =>
                        m.business_card ? (
                          <BusinessCardBubble
                            key={m.message_id}
                            card={m.business_card}
                            isMine={false}
                          />
                        ) : null,
                      )}
                    </div>
                  )}
                </div>
              </>
            )}
          </div>
        ) : (
          /* On-demand AI Helper Tab */
          <div className="space-y-3">
            <div className="rounded-xl border border-primary/25 bg-primary-soft/40 p-3 text-[11px] text-text-secondary">
              <p className="font-semibold text-primary">
                Trợ lý AI hỗ trợ theo yêu cầu (không chạy nền)
              </p>
              <p className="mt-1">
                Chỉ đọc các tin nhắn và thẻ nghiệp vụ mà tài khoản bạn được phép xem. AI không bao giờ tự gửi tin nhắn, tự giao việc hay tự phê duyệt.
              </p>
            </div>

            <div className="grid grid-cols-2 gap-1.5">
              <Button
                type="button"
                size="sm"
                variant="outline"
                disabled={aiBusy}
                onClick={() => void handleRunAi("SUMMARIZE")}
              >
                Tóm tắt trao đổi
              </Button>
              <Button
                type="button"
                size="sm"
                variant="outline"
                disabled={aiBusy}
                onClick={() => void handleRunAi("EXTRACT_TASKS")}
              >
                Trích việc cần làm
              </Button>
              <Button
                type="button"
                size="sm"
                variant="outline"
                disabled={aiBusy}
                onClick={() => void handleRunAi("DRAFT_REPLY")}
              >
                Soạn nháp trả lời
              </Button>
              <Button
                type="button"
                size="sm"
                variant="outline"
                disabled={aiBusy}
                onClick={() => void handleRunAi("EXPLAIN_CARD")}
              >
                Giải thích thẻ số liệu
              </Button>
            </div>

            {aiBusy ? (
              <div className="flex items-center gap-2 rounded-xl border border-border p-4 text-text-muted">
                <Loader2 className="h-4 w-4 animate-spin text-primary" aria-hidden="true" />
                <span>Đang tổng hợp nội dung hội thoại...</span>
              </div>
            ) : null}

            {aiError ? (
              <div className="rounded-lg border border-danger-border bg-danger-bg px-3 py-2 text-danger-text">
                {aiError}
              </div>
            ) : null}

            {aiResult ? (
              <div
                data-testid="messaging-ai-result"
                className="space-y-2.5 rounded-xl border border-primary/30 bg-surface p-3.5 shadow-2xs"
              >
                <div className="flex items-center justify-between gap-2">
                  <Badge variant="teal">Gợi ý từ AI</Badge>
                  {aiResult.cited_message_seqs.length > 0 ? (
                    <span className="text-[10.5px] text-text-muted">
                      Dẫn tin #{aiResult.cited_message_seqs.join(", #")}
                    </span>
                  ) : null}
                </div>
                <p className="text-[11px] font-medium text-primary">
                  {aiResult.ai_label_vi}
                </p>
                <p className="leading-relaxed text-on-surface">{aiResult.summary_vi}</p>
                {aiResult.items_vi.length > 0 ? (
                  <ul className="list-disc space-y-1 pl-4 text-text-secondary">
                    {aiResult.items_vi.map((it, idx) => (
                      <li key={idx}>{it}</li>
                    ))}
                  </ul>
                ) : null}
                {aiResult.draft_text_vi ? (
                  <div className="space-y-2 rounded-lg border border-border bg-neutral/60 p-2.5">
                    <p className="font-semibold text-on-surface">Bản nháp gợi ý:</p>
                    <p className="whitespace-pre-wrap text-text-secondary">
                      {aiResult.draft_text_vi}
                    </p>
                    <Button
                      type="button"
                      size="sm"
                      variant="primary"
                      onClick={() => onInsertDraft(aiResult.draft_text_vi || "")}
                    >
                      Chèn vào khung nhập (chưa gửi)
                    </Button>
                  </div>
                ) : null}
                {aiResult.limitations_vi.length > 0 ? (
                  <div className="border-t border-border pt-2 text-[10.5px] text-text-muted">
                    {aiResult.limitations_vi.map((lim, idx) => (
                      <p key={idx}>• {lim}</p>
                    ))}
                  </div>
                ) : null}
              </div>
            ) : null}
          </div>
        )}
      </div>
    </aside>
  );
}
