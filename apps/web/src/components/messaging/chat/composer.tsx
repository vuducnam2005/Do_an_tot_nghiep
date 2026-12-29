"use client";

import { useEffect, useRef, useState } from "react";
import { FileText, Loader2, Package, Paperclip, SendHorizontal, X } from "lucide-react";
import type { OutgoingMessage } from "@/components/messaging/chat/use-thread";
import { Button } from "@/components/ui/button";
import { pingTyping, uploadChatAttachment } from "@/lib/api/messaging-client";
import { formatFileSizeVi } from "@/lib/formatters/retail";
import { formatUserFacingError } from "@/lib/plain-language";
import { cn } from "@/lib/utils";
import type { AttachmentItem, BusinessCardType, MessageItem } from "@/types/messaging";

const MAX_FILES = 5;
const MAX_FILE_BYTES = 10 * 1024 * 1024;
const ACCEPT = ".jpg,.jpeg,.png,.webp,.pdf,.xlsx,.csv,.docx";
const TYPING_EVERY_MS = 4000;

/** Unsent text per conversation, kept while the app is open. */
const drafts = new Map<string, string>();

export interface AttachedCard {
  card_type: BusinessCardType;
  entity_id: string;
  label: string;
}

interface Upload {
  key: string;
  file: File;
  progress: number;
  attachment: AttachmentItem | null;
  error: string | null;
  abort: AbortController;
}

function Chip({
  icon,
  children,
  onRemove,
  label,
  bad,
}: {
  icon: React.ReactNode;
  children: React.ReactNode;
  onRemove: () => void;
  label: string;
  bad?: boolean;
}) {
  return (
    <span
      className={cn(
        "inline-flex max-w-full items-center gap-2 rounded-lg border py-1 pr-1 pl-2.5 text-sm",
        bad
          ? "border-danger-border bg-danger-bg text-danger-text"
          : "border-border bg-surface-subtle text-on-surface",
      )}
    >
      {icon}
      <span className="min-w-0 truncate">{children}</span>
      <button
        type="button"
        aria-label={label}
        onClick={onRemove}
        className="inline-flex h-7 w-7 shrink-0 cursor-pointer items-center justify-center rounded-md text-text-secondary hover:text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
      >
        <X className="h-4 w-4" aria-hidden="true" />
      </button>
    </span>
  );
}

export function Composer({
  conversationId,
  replyTo,
  editing,
  card,
  onClearReply,
  onClearCard,
  onPickCard,
  onStopEditing,
  onSaveEdit,
  onSend,
}: {
  conversationId: string;
  replyTo: MessageItem | null;
  editing: MessageItem | null;
  card: AttachedCard | null;
  onClearReply: () => void;
  onClearCard: () => void;
  onPickCard: () => void;
  onStopEditing: () => void;
  onSaveEdit: (text: string) => Promise<void>;
  onSend: (message: OutgoingMessage) => void;
}) {
  const [text, setText] = useState(() => editing?.body_text ?? drafts.get(conversationId) ?? "");
  const [uploads, setUploads] = useState<Upload[]>([]);
  const [notice, setNotice] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);
  const inputRef = useRef<HTMLTextAreaElement>(null);
  const fileRef = useRef<HTMLInputElement>(null);
  const lastPing = useRef(0);

  useEffect(() => {
    if (editing || replyTo || card) inputRef.current?.focus();
  }, [editing, replyTo, card]);

  useEffect(() => {
    const box = inputRef.current;
    if (!box) return;
    box.style.height = "auto";
    box.style.height = `${Math.min(box.scrollHeight, 160)}px`;
  }, [text]);

  const change = (next: string) => {
    setText(next);
    if (editing) return;
    drafts.set(conversationId, next);
    if (next.trim() && Date.now() - lastPing.current > TYPING_EVERY_MS) {
      lastPing.current = Date.now();
      void pingTyping(conversationId, true).catch(() => {});
    }
  };

  const patch = (key: string, changes: Partial<Upload>) =>
    setUploads((current) =>
      current.map((item) => (item.key === key ? { ...item, ...changes } : item)),
    );

  const addFiles = (files: File[]) => {
    if (files.length === 0 || editing) return;
    if (uploads.length + files.length > MAX_FILES) {
      setNotice(`Mỗi lần gửi tối đa ${MAX_FILES} tệp.`);
      return;
    }
    if (files.some((file) => file.size > MAX_FILE_BYTES)) {
      setNotice("Mỗi tệp không quá 10 MB.");
      return;
    }
    setNotice(null);
    for (const file of files) {
      const upload: Upload = {
        key: crypto.randomUUID(),
        file,
        progress: 0,
        attachment: null,
        error: null,
        abort: new AbortController(),
      };
      setUploads((current) => [...current, upload]);
      uploadChatAttachment(conversationId, file, {
        signal: upload.abort.signal,
        onProgress: (progress) => patch(upload.key, { progress }),
      }).then(
        (attachment) => patch(upload.key, { attachment }),
        (reason: unknown) => {
          if (upload.abort.signal.aborted) return;
          patch(upload.key, {
            error: formatUserFacingError(reason, "Chưa tải lên được tệp này."),
          });
        },
      );
    }
  };

  const uploading = uploads.some((item) => !item.attachment && !item.error);
  const attachments = uploads.flatMap((item) => (item.attachment ? [item.attachment] : []));
  const ready = editing
    ? text.trim().length > 0 && !saving
    : !uploading && (text.trim().length > 0 || attachments.length > 0 || card !== null);

  const submit = async () => {
    if (!ready) return;
    if (editing) {
      setSaving(true);
      try {
        await onSaveEdit(text.trim());
      } catch (reason) {
        setNotice(formatUserFacingError(reason, "Chưa sửa được tin nhắn."));
        setSaving(false);
      }
      return;
    }
    onSend({
      text: text.trim(),
      attachments,
      replyTo,
      card: card && { card_type: card.card_type, entity_id: card.entity_id },
    });
    setText("");
    drafts.delete(conversationId);
    setUploads([]);
    setNotice(null);
  };

  return (
    <div
      className="border-t border-border bg-surface p-2.5 sm:p-3"
      onDragOver={(event) => event.preventDefault()}
      onDrop={(event) => {
        event.preventDefault();
        addFiles([...event.dataTransfer.files]);
      }}
    >
      {replyTo || editing || card || uploads.length > 0 || notice ? (
        <div className="mb-2 flex flex-wrap items-center gap-2">
          {editing ? (
            <Chip
              icon={<span className="font-semibold">Đang sửa</span>}
              label="Hủy sửa tin nhắn"
              onRemove={onStopEditing}
            >
              {editing.body_text}
            </Chip>
          ) : null}
          {replyTo ? (
            <Chip
              icon={
                <span className="shrink-0 font-semibold">
                  Trả lời {replyTo.sender_display_name}
                </span>
              }
              label="Bỏ trả lời"
              onRemove={onClearReply}
            >
              {replyTo.body_text ?? "Tệp đính kèm"}
            </Chip>
          ) : null}
          {card ? (
            <Chip
              icon={<Package className="h-4 w-4 shrink-0 text-primary" aria-hidden="true" />}
              label="Bỏ thẻ đính kèm"
              onRemove={onClearCard}
            >
              {card.label}
            </Chip>
          ) : null}
          {uploads.map((item) => (
            <Chip
              key={item.key}
              bad={item.error !== null}
              icon={
                item.attachment || item.error ? (
                  <FileText className="h-4 w-4 shrink-0" aria-hidden="true" />
                ) : (
                  <Loader2 className="h-4 w-4 shrink-0 animate-spin" aria-hidden="true" />
                )
              }
              label={`Bỏ tệp ${item.file.name}`}
              onRemove={() => {
                item.abort.abort();
                setUploads((current) => current.filter((other) => other.key !== item.key));
              }}
            >
              {item.file.name}{" "}
              <span className="text-xs tabular-nums">
                {item.error ??
                  (item.attachment ? formatFileSizeVi(item.file.size) : `${item.progress}%`)}
              </span>
            </Chip>
          ))}
          {notice ? (
            <span role="alert" className="text-sm text-danger-text">
              {notice}
            </span>
          ) : null}
        </div>
      ) : null}

      <div className="flex items-end gap-1.5">
        {editing ? null : (
          <>
            <input
              ref={fileRef}
              type="file"
              multiple
              hidden
              accept={ACCEPT}
              onChange={(event) => {
                addFiles([...(event.target.files ?? [])]);
                event.target.value = "";
              }}
            />
            <Button
              variant="ghost"
              size="icon"
              className="h-11 w-11 shrink-0"
              aria-label="Đính kèm ảnh hoặc tệp"
              title="Đính kèm ảnh hoặc tệp"
              onClick={() => fileRef.current?.click()}
            >
              <Paperclip className="h-5 w-5" aria-hidden="true" />
            </Button>
            <Button
              variant="ghost"
              size="icon"
              className="h-11 w-11 shrink-0"
              aria-label="Đính kèm sản phẩm hoặc chứng từ"
              title="Đính kèm sản phẩm hoặc chứng từ"
              data-testid="chat-pick-card"
              onClick={onPickCard}
            >
              <Package className="h-5 w-5" aria-hidden="true" />
            </Button>
          </>
        )}
        <textarea
          ref={inputRef}
          rows={1}
          maxLength={4000}
          data-testid="chat-input"
          aria-label="Nội dung tin nhắn"
          placeholder="Nhập tin nhắn"
          value={text}
          onChange={(event) => change(event.target.value)}
          onPaste={(event) => {
            const files = [...event.clipboardData.files];
            if (files.length === 0) return;
            event.preventDefault();
            addFiles(files);
          }}
          onKeyDown={(event) => {
            // Vietnamese typing uses Enter to finish a word: only a plain Enter sends
            if (event.nativeEvent.isComposing || event.keyCode === 229) return;
            if (event.key === "Enter" && !event.shiftKey) {
              event.preventDefault();
              void submit();
            } else if (event.key === "Escape") {
              if (editing) onStopEditing();
              else onClearReply();
            }
          }}
          className="min-h-11 min-w-0 flex-1 resize-none rounded-xl border border-border-strong bg-surface px-3.5 py-2.5 text-[15px] leading-6 text-on-surface placeholder:text-text-secondary focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
        />
        <Button
          size="icon"
          className="h-11 w-11 shrink-0 rounded-xl"
          aria-label={editing ? "Lưu tin nhắn đã sửa" : "Gửi tin nhắn"}
          data-testid="chat-send"
          disabled={!ready}
          onClick={() => void submit()}
        >
          {saving ? (
            <Loader2 className="h-5 w-5 animate-spin" aria-hidden="true" />
          ) : (
            <SendHorizontal className="h-5 w-5" aria-hidden="true" />
          )}
        </Button>
      </div>
    </div>
  );
}
