"use client";

import { useState } from "react";
import {
  Check,
  CheckCheck,
  Clock3,
  CornerUpLeft,
  FileText,
  Pencil,
  RotateCcw,
  Undo2,
} from "lucide-react";
import { BusinessCardBubble } from "@/components/messaging/business-card-bubble";
import { PersonAvatar } from "@/components/messaging/chat/chat-avatar";
import { formatClock } from "@/components/messaging/chat/chat-look";
import { Dialog } from "@/components/ui/dialog";
import { formatFileSizeVi } from "@/lib/formatters/retail";
import { cn } from "@/lib/utils";
import type { AttachmentItem, MessageItem } from "@/types/messaging";

function Attachments({ files }: { files: readonly AttachmentItem[] }) {
  const [viewing, setViewing] = useState<AttachmentItem | null>(null);
  const images = files.filter((file) => file.file_kind === "IMAGE");
  const documents = files.filter((file) => file.file_kind !== "IMAGE");
  return (
    <>
      {images.length > 0 ? (
        <div className="mt-1 flex flex-wrap gap-1.5">
          {images.map((image) => (
            <button
              key={image.attachment_id}
              type="button"
              aria-label={`Xem ảnh ${image.original_filename}`}
              onClick={() => setViewing(image)}
              className="cursor-pointer overflow-hidden rounded-lg border border-border focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
            >
              {/* eslint-disable-next-line @next/next/no-img-element */}
              <img
                src={image.thumbnail_url ?? image.download_url}
                alt={image.original_filename}
                width={image.image_width ?? undefined}
                height={image.image_height ?? undefined}
                className="h-36 w-auto max-w-56 object-cover"
              />
            </button>
          ))}
        </div>
      ) : null}
      {documents.map((file) => (
        <a
          key={file.attachment_id}
          href={file.download_url}
          download={file.original_filename}
          className="mt-1 flex w-72 max-w-full items-center gap-2.5 rounded-xl border border-border bg-surface p-2.5 text-left hover:border-primary focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
        >
          <FileText className="h-7 w-7 shrink-0 text-primary" aria-hidden="true" />
          <span className="min-w-0">
            <span className="block truncate text-sm font-semibold text-on-surface">
              {file.original_filename}
            </span>
            <span className="text-xs text-text-secondary tabular-nums">
              {formatFileSizeVi(file.size_bytes)}
            </span>
          </span>
        </a>
      ))}
      {viewing ? (
        <Dialog
          title={viewing.original_filename}
          size="lg"
          onClose={() => setViewing(null)}
          footer={
            <a
              href={viewing.download_url}
              download={viewing.original_filename}
              className="text-sm font-semibold text-primary hover:underline"
            >
              Tải ảnh về máy
            </a>
          }
        >
          {/* eslint-disable-next-line @next/next/no-img-element */}
          <img
            src={viewing.download_url}
            alt={viewing.original_filename}
            className="mx-auto max-h-[70dvh] w-auto rounded-lg"
          />
        </Dialog>
      ) : null}
    </>
  );
}

function DeliveryMark({ message }: { message: MessageItem }) {
  if (message.local_status === "SENDING") {
    return <Clock3 className="h-3.5 w-3.5" aria-label="Đang gửi" />;
  }
  if (message.delivery_state === "READ") {
    return <CheckCheck className="h-3.5 w-3.5 text-primary" aria-label="Đã xem" />;
  }
  if (message.delivery_state === "DELIVERED") {
    return <CheckCheck className="h-3.5 w-3.5" aria-label="Đã nhận" />;
  }
  return <Check className="h-3.5 w-3.5" aria-label="Đã gửi" />;
}

function Action({
  label,
  onClick,
  children,
}: {
  label: string;
  onClick: () => void;
  children: React.ReactNode;
}) {
  return (
    <button
      type="button"
      aria-label={label}
      title={label}
      onClick={onClick}
      className="inline-flex h-8 w-8 cursor-pointer items-center justify-center rounded-lg text-text-secondary hover:bg-surface-subtle hover:text-on-surface focus-visible:opacity-100 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
    >
      {children}
    </button>
  );
}

export function MessageBubble({
  message,
  mine,
  startsGroup,
  inGroupChat,
  canReply,
  onReply,
  onEdit,
  onRecall,
  onRetry,
}: {
  message: MessageItem;
  mine: boolean;
  /** First message of a run by the same person: shows the face and the name. */
  startsGroup: boolean;
  inGroupChat: boolean;
  canReply: boolean;
  onReply: () => void;
  onEdit: () => void;
  onRecall: () => void;
  onRetry: () => void;
}) {
  // A phone has no hover: a tap on the message shows what can be done with it
  const [tapped, setTapped] = useState(false);
  if (message.message_type === "SYSTEM_EVENT") {
    return <p className="py-1 text-center text-xs text-text-secondary">{message.body_text}</p>;
  }
  const failed = message.local_status === "FAILED";
  return (
    <div
      data-testid="chat-message"
      data-status={message.local_status}
      className={cn("group flex gap-2", mine && "flex-row-reverse", startsGroup ? "pt-3" : "pt-0.5")}
    >
      {mine ? null : (
        <span className="w-8 shrink-0">
          {startsGroup ? (
            <PersonAvatar name={message.sender_display_name} role={message.sender_role} small />
          ) : null}
        </span>
      )}
      <div
        onClick={() => setTapped((value) => !value)}
        className={cn(
          "flex max-w-[85%] min-w-0 flex-col sm:max-w-[70%]",
          mine ? "items-end" : "items-start",
        )}
      >
        {startsGroup && inGroupChat && !mine ? (
          <span className="mb-0.5 px-1 text-xs font-semibold text-text-secondary">
            {message.sender_display_name}
          </span>
        ) : null}
        {message.is_recalled ? (
          <p className="rounded-2xl border border-dashed border-border-strong px-3.5 py-2 text-sm text-text-secondary italic">
            Tin nhắn đã được thu hồi
          </p>
        ) : (
          <>
            {message.body_text ? (
              <div
                className={cn(
                  "min-w-0 rounded-2xl px-3.5 py-2 text-[15px] leading-6",
                  mine
                    ? "rounded-br-md bg-primary text-on-primary"
                    : "rounded-bl-md bg-surface-subtle text-on-surface",
                )}
              >
                {message.reply_to ? (
                  <p
                    className={cn(
                      "mb-1 line-clamp-2 border-l-2 pl-2 text-xs leading-5",
                      mine ? "border-on-primary/60" : "border-primary text-text-secondary",
                    )}
                  >
                    <span className="font-semibold">{message.reply_to.sender_display_name}: </span>
                    {message.reply_to.is_recalled ? "Tin đã thu hồi" : message.reply_to.body_excerpt}
                  </p>
                ) : null}
                <p className="break-words whitespace-pre-wrap">{message.body_text}</p>
              </div>
            ) : null}
            <Attachments files={message.attachments} />
            {message.business_card ? <BusinessCardBubble card={message.business_card} /> : null}
            {message.reactions.length > 0 ? (
              <p className="mt-1 flex gap-1 text-xs">
                {message.reactions.map((reaction) => (
                  <span
                    key={reaction.emoji}
                    title={reaction.reactor_names.join(", ")}
                    className="rounded-full border border-border bg-surface px-2 py-0.5 tabular-nums"
                  >
                    {reaction.emoji} {reaction.count}
                  </span>
                ))}
              </p>
            ) : null}
          </>
        )}
        <span className="mt-0.5 flex items-center gap-1 px-1 text-[11px] text-text-secondary tabular-nums">
          {message.is_edited && !message.is_recalled ? "Đã sửa · " : null}
          {formatClock(message.created_at)}
          {mine && !failed ? <DeliveryMark message={message} /> : null}
        </span>
        {failed ? (
          <button
            type="button"
            onClick={onRetry}
            className="mt-0.5 inline-flex cursor-pointer items-center gap-1 rounded px-1 text-xs font-semibold text-danger-text hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
          >
            <RotateCcw className="h-3.5 w-3.5" aria-hidden="true" />
            {message.local_error ?? "Chưa gửi được."} Gửi lại
          </button>
        ) : null}
      </div>
      {message.is_recalled || message.local_status ? null : (
        <div
          className={cn(
            "flex shrink-0 items-start pt-1 transition-opacity",
            tapped
              ? "sm:opacity-0 sm:group-focus-within:opacity-100 sm:group-hover:opacity-100"
              : "opacity-0 group-focus-within:opacity-100 group-hover:opacity-100 max-sm:hidden",
          )}
        >
          {canReply ? (
            <Action label="Trả lời" onClick={onReply}>
              <CornerUpLeft className="h-4 w-4" aria-hidden="true" />
            </Action>
          ) : null}
          {message.can_edit && message.body_text ? (
            <Action label="Sửa tin nhắn" onClick={onEdit}>
              <Pencil className="h-4 w-4" aria-hidden="true" />
            </Action>
          ) : null}
          {message.can_recall ? (
            <Action label="Thu hồi tin nhắn" onClick={onRecall}>
              <Undo2 className="h-4 w-4" aria-hidden="true" />
            </Action>
          ) : null}
        </div>
      )}
    </div>
  );
}
