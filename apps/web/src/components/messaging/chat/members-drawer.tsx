"use client";

import { useState } from "react";
import { UserMinus, UserPlus } from "lucide-react";
import { PersonAvatar } from "@/components/messaging/chat/chat-avatar";
import { LoadError } from "@/components/shared/load-state";
import { Button } from "@/components/ui/button";
import { FILTER_CONTROL } from "@/components/ui/segmented";
import { SideDrawer } from "@/components/ui/side-drawer";
import { fetchMessagingDirectory, manageConversationMembers } from "@/lib/api/messaging-client";
import { formatUserFacingError } from "@/lib/plain-language";
import { useRequest } from "@/lib/use-request";
import { cn } from "@/lib/utils";
import type { ConversationSummaryItem } from "@/types/messaging";

export function MembersDrawer({
  conversation,
  onClose,
  onChanged,
}: {
  conversation: ConversationSummaryItem;
  onClose: () => void;
  onChanged: (next: ConversationSummaryItem) => void;
}) {
  const canManage = conversation.can_manage_members;
  const directory = useRequest(
    canManage ? "directory" : null,
    fetchMessagingDirectory,
    "Chưa tải được danh bạ.",
  );
  const [adding, setAdding] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const members = conversation.participants.filter((person) => person.is_active);
  const memberIds = new Set(members.map((person) => person.user_id));
  const others = (directory.data?.items ?? []).filter((person) => !memberIds.has(person.user_id));

  const change = async (payload: { add_user_ids?: number[]; remove_user_id?: number }) => {
    setBusy(true);
    setError(null);
    try {
      onChanged(await manageConversationMembers(conversation.conversation_id, payload));
      setAdding("");
    } catch (reason) {
      setError(formatUserFacingError(reason, "Chưa cập nhật được thành viên."));
    } finally {
      setBusy(false);
    }
  };

  return (
    <SideDrawer
      open
      title={conversation.title}
      subtitle={`${members.length} thành viên`}
      onClose={onClose}
    >
      <div className="space-y-3">
        {error ? <LoadError message={error} /> : null}
        {canManage ? (
          <div className="flex gap-2">
            <select
              aria-label="Chọn người để thêm"
              className={cn(FILTER_CONTROL, "min-w-0 flex-1")}
              value={adding}
              onChange={(event) => setAdding(event.target.value)}
            >
              <option value="">Thêm thành viên</option>
              {others.map((person) => (
                <option key={person.user_id} value={person.user_id}>
                  {person.display_name} – {person.location_names[0] ?? person.role_label_vi}
                </option>
              ))}
            </select>
            <Button
              className="h-10"
              disabled={!adding || busy}
              onClick={() => void change({ add_user_ids: [Number(adding)] })}
            >
              <UserPlus className="h-4 w-4" aria-hidden="true" />
              Thêm
            </Button>
          </div>
        ) : null}
        <ul className="divide-y divide-border">
          {members.map((person) => (
            <li key={person.user_id} className="flex items-center gap-3 py-2.5">
              <PersonAvatar
                name={person.display_name}
                role={person.role}
                online={person.is_online}
              />
              <span className="min-w-0 flex-1">
                <span className="block truncate text-sm font-semibold text-on-surface">
                  {person.display_name}
                </span>
                <span className="block truncate text-xs text-text-secondary">
                  {person.location_names.join(", ") || person.username}
                </span>
              </span>
              {canManage && person.member_role !== "OWNER" ? (
                <Button
                  variant="ghost"
                  size="icon"
                  disabled={busy}
                  aria-label={`Xóa ${person.display_name} khỏi nhóm`}
                  title="Xóa khỏi nhóm"
                  onClick={() => void change({ remove_user_id: person.user_id })}
                >
                  <UserMinus className="h-4 w-4" aria-hidden="true" />
                </Button>
              ) : null}
            </li>
          ))}
        </ul>
      </div>
    </SideDrawer>
  );
}
