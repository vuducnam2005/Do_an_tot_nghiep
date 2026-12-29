"use client";

import { useState } from "react";
import { Loader2 } from "lucide-react";
import { PersonAvatar } from "@/components/messaging/chat/chat-avatar";
import { EmptyNote, LoadError } from "@/components/shared/load-state";
import { Button } from "@/components/ui/button";
import { Dialog } from "@/components/ui/dialog";
import { FILTER_CONTROL, Segmented } from "@/components/ui/segmented";
import { Skeleton } from "@/components/ui/skeleton";
import {
  createGroupConversation,
  fetchMessagingDirectory,
  openDirectConversation,
} from "@/lib/api/messaging-client";
import { formatUserFacingError } from "@/lib/plain-language";
import { useRequest } from "@/lib/use-request";
import { cn } from "@/lib/utils";
import type { AuthUserPublic } from "@/types/auth";
import type { ConversationSummaryItem, DirectoryUserItem } from "@/types/messaging";

type Mode = "DIRECT" | "STORE_GROUP" | "EXEC_GROUP";

function matches(person: DirectoryUserItem, needle: string): boolean {
  const text = [person.display_name, person.username, ...person.location_names].join(" ");
  return text.toLocaleLowerCase("vi").includes(needle.trim().toLocaleLowerCase("vi"));
}

/** Write to one person, or start a group for one store or for the managers of the chain. */
export function NewChatDialog({
  user,
  onClose,
  onOpened,
}: {
  user: AuthUserPublic;
  onClose: () => void;
  onOpened: (conversation: ConversationSummaryItem) => void;
}) {
  const directory = useRequest("directory", fetchMessagingDirectory, "Chưa tải được danh bạ.");
  const [mode, setMode] = useState<Mode>("DIRECT");
  const [needle, setNeedle] = useState("");
  const [title, setTitle] = useState("");
  const [storeId, setStoreId] = useState("");
  const [chosen, setChosen] = useState<number[]>([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const people = directory.data?.items ?? [];
  const wholeChain = user.location_access_mode === "ALL_LOCATIONS";
  const stores = new Map<string, string>(
    (user.assigned_locations ?? []).map((place) => [place.location_id, place.location_name]),
  );
  if (wholeChain) {
    for (const person of people) {
      person.location_ids.forEach((id, index) => stores.set(id, person.location_names[index] ?? id));
    }
  }
  const store = storeId || [...stores.keys()][0] || "";
  const candidates = people.filter(
    (person) =>
      matches(person, needle) &&
      (mode !== "STORE_GROUP" ||
        person.location_access_mode === "ALL_LOCATIONS" ||
        person.location_ids.includes(store)),
  );

  const run = async (action: () => Promise<ConversationSummaryItem>) => {
    setBusy(true);
    setError(null);
    try {
      onOpened(await action());
    } catch (reason) {
      setError(formatUserFacingError(reason, "Chưa mở được cuộc trò chuyện."));
      setBusy(false);
    }
  };

  const isGroup = mode !== "DIRECT";
  return (
    <Dialog
      title="Cuộc trò chuyện mới"
      onClose={onClose}
      testId="new-chat"
      footer={
        isGroup ? (
          <div className="flex justify-end">
            <Button
              disabled={busy || title.trim().length < 2 || chosen.length === 0}
              onClick={() =>
                void run(() =>
                  createGroupConversation({
                    conversation_type: mode,
                    title: title.trim(),
                    location_id: mode === "STORE_GROUP" ? store : null,
                    member_user_ids: chosen,
                  }),
                )
              }
            >
              {busy ? <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" /> : null}
              Tạo nhóm{chosen.length > 0 ? ` (${chosen.length + 1} người)` : ""}
            </Button>
          </div>
        ) : undefined
      }
    >
      <div className="space-y-3">
        {directory.data?.can_manage_groups ? (
          <Segmented<Mode>
            label="Loại trò chuyện"
            value={mode}
            onChange={(next) => {
              setMode(next);
              setChosen([]);
            }}
            options={[
              { value: "DIRECT", label: "Nhắn riêng" },
              { value: "STORE_GROUP", label: "Nhóm cơ sở" },
              ...(wholeChain ? [{ value: "EXEC_GROUP" as const, label: "Nhóm điều hành" }] : []),
            ]}
          />
        ) : null}
        {isGroup ? (
          <div className="grid gap-2 sm:grid-cols-2">
            <input
              aria-label="Tên nhóm"
              placeholder="Tên nhóm"
              maxLength={120}
              className={cn(FILTER_CONTROL, "w-full placeholder:text-text-secondary")}
              value={title}
              onChange={(event) => setTitle(event.target.value)}
            />
            {mode === "STORE_GROUP" ? (
              <select
                aria-label="Cơ sở của nhóm"
                className={cn(FILTER_CONTROL, "w-full")}
                value={store}
                onChange={(event) => {
                  setStoreId(event.target.value);
                  setChosen([]);
                }}
              >
                {[...stores].map(([id, name]) => (
                  <option key={id} value={id}>
                    {name}
                  </option>
                ))}
              </select>
            ) : null}
          </div>
        ) : null}
        <input
          type="search"
          aria-label="Tìm người"
          placeholder="Tìm theo tên hoặc cơ sở"
          className={cn(FILTER_CONTROL, "w-full placeholder:text-text-secondary")}
          value={needle}
          onChange={(event) => setNeedle(event.target.value)}
        />
        {error ? <LoadError message={error} /> : null}
        {directory.error ? (
          <LoadError message={directory.error} onRetry={directory.reload} />
        ) : !directory.data ? (
          <Skeleton className="h-40 w-full rounded-xl" />
        ) : candidates.length === 0 ? (
          <EmptyNote title="Không tìm thấy người phù hợp" />
        ) : (
          <ul className="divide-y divide-border" data-testid="new-chat-people">
            {candidates.map((person) => {
              const picked = chosen.includes(person.user_id);
              return (
                <li key={person.user_id}>
                  <button
                    type="button"
                    disabled={busy}
                    aria-pressed={isGroup ? picked : undefined}
                    onClick={() => {
                      if (!isGroup) {
                        void run(() => openDirectConversation(person.user_id));
                        return;
                      }
                      setChosen((current) =>
                        picked
                          ? current.filter((id) => id !== person.user_id)
                          : [...current, person.user_id],
                      );
                    }}
                    className="flex w-full cursor-pointer items-center gap-3 rounded-lg px-2 py-2.5 text-left hover:bg-surface-subtle focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary disabled:opacity-60"
                  >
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
                        {[person.role_label_vi, person.location_names.join(", ")]
                          .filter(Boolean)
                          .join(" · ")}
                      </span>
                    </span>
                    {isGroup ? (
                      <span
                        aria-hidden="true"
                        className={cn(
                          "h-5 w-5 shrink-0 rounded-md border-2",
                          picked ? "border-primary bg-primary" : "border-border-strong",
                        )}
                      />
                    ) : null}
                  </button>
                </li>
              );
            })}
          </ul>
        )}
      </div>
    </Dialog>
  );
}
