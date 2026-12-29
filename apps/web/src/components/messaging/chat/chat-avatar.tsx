import { FileText, Store, UsersRound } from "lucide-react";
import { conversationTone, roleTone } from "@/components/messaging/chat/chat-look";
import { getUserInitials } from "@/lib/user-initials";
import { cn } from "@/lib/utils";
import type { ConversationSummaryItem } from "@/types/messaging";

function Face({
  tone,
  online,
  small,
  children,
}: {
  tone: string;
  online?: boolean;
  small?: boolean;
  children: React.ReactNode;
}) {
  return (
    <span className={cn(`tone-${tone}`, "relative inline-flex shrink-0")}>
      <span
        aria-hidden="true"
        className={cn(
          "inline-flex items-center justify-center rounded-full bg-[var(--tone-soft)] font-bold text-[var(--tone-text)] ring-1 ring-[var(--tone)]/30",
          small ? "h-8 w-8 text-xs" : "h-11 w-11 text-sm",
        )}
      >
        {children}
      </span>
      {online ? (
        <span
          className="absolute right-0 bottom-0 h-3 w-3 rounded-full border-2 border-surface bg-[#16a34a]"
          role="img"
          aria-label="Đang trực tuyến"
        />
      ) : null}
    </span>
  );
}

export function PersonAvatar({
  name,
  role,
  online,
  small,
}: {
  name: string;
  role: string | null | undefined;
  online?: boolean;
  small?: boolean;
}) {
  return (
    <Face tone={roleTone(role)} online={online} small={small}>
      {getUserInitials(name, "")}
    </Face>
  );
}

export function ConversationAvatar({ item }: { item: ConversationSummaryItem }) {
  const icon = "h-5 w-5";
  return (
    <Face tone={conversationTone(item)} online={item.peer_online}>
      {item.conversation_type === "DIRECT" ? (
        getUserInitials(item.title, "")
      ) : item.conversation_type === "STORE_GROUP" ? (
        <Store className={icon} />
      ) : item.conversation_type === "WORK_THREAD" ? (
        <FileText className={icon} />
      ) : (
        <UsersRound className={icon} />
      )}
    </Face>
  );
}
