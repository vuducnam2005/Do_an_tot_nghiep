"use client";

import { Megaphone, MessagesSquare } from "lucide-react";
import { useNotificationCenter } from "@/components/layout/notification-center-provider";
import { ChatRoom } from "@/components/messaging/chat/chat-room";
import { useMessagingRealtime } from "@/components/messaging/messaging-realtime-provider";
import { PolicyFeed } from "@/components/messaging/policies/policy-feed";
import { CountBadge } from "@/components/ui/count-badge";
import { useUrlParams } from "@/lib/use-url-params";
import { cn } from "@/lib/utils";
import type { AuthUserPublic } from "@/types/auth";

/** Everyday chat and head-office policies: two areas that never mix, each with its own unread count. */
export function MessagesView({
  user,
  canSeePolicies,
}: {
  user: AuthUserPublic;
  canSeePolicies: boolean;
}) {
  const [params, update] = useUrlParams();
  const { unreadMessagesCount } = useMessagingRealtime();
  const { summary } = useNotificationCenter();
  const active = canSeePolicies && params.get("tab") === "policies" ? "policies" : "chat";
  const hasOpenConversation = active === "chat" && Boolean(params.get("conversation"));

  const areas = [
    {
      id: "chat",
      label: "Nhắn tin & Trao đổi",
      short: "Nhắn tin",
      icon: MessagesSquare,
      count: unreadMessagesCount,
      countLabel: "tin nhắn chưa đọc",
    },
    {
      id: "policies",
      label: "Kế hoạch & Chính sách",
      short: "Chính sách",
      icon: Megaphone,
      count: summary?.policies?.unconfirmed_count ?? 0,
      countLabel: "chính sách chưa xác nhận",
    },
  ] as const;

  return (
    <div className="space-y-4">
      {canSeePolicies ? (
        <div
          role="tablist"
          aria-label="Trao đổi nội bộ"
          className={cn(
            "grid grid-cols-2 gap-2 sm:gap-3",
            hasOpenConversation ? "hidden lg:grid" : "grid",
          )}
        >
          {areas.map((area) => (
            <button
              key={area.id}
              type="button"
              role="tab"
              aria-selected={active === area.id}
              data-testid={`messages-tab-${area.id}`}
              onClick={() =>
                update({
                  tab: area.id === "chat" ? null : area.id,
                  show: null,
                  directive: null,
                  location_id: null,
                  page: null,
                  about: null,
                })
              }
              className={cn(
                "flex min-h-13 cursor-pointer items-center justify-center gap-2 rounded-xl border px-3 text-sm font-semibold transition-colors sm:text-base",
                "focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary",
                active === area.id
                  ? "border-transparent bg-[linear-gradient(120deg,#102a43,#1d44b8)] text-white"
                  : "border-border bg-surface text-text-secondary hover:border-primary hover:text-on-surface",
              )}
            >
              <area.icon className="h-5 w-5 shrink-0" aria-hidden="true" />
              <span className="sm:hidden">{area.short}</span>
              <span className="hidden sm:inline">{area.label}</span>
              <CountBadge
                count={area.count}
                label={area.countLabel}
                testId={`messages-tab-${area.id}-count`}
              />
            </button>
          ))}
        </div>
      ) : null}
      {active === "chat" ? (
        <ChatRoom user={user} compactTop={!canSeePolicies || hasOpenConversation} />
      ) : (
        <PolicyFeed />
      )}
    </div>
  );
}
