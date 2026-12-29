"use client";

import { useState } from "react";
import { Panel } from "@/components/charts/chart-parts";
import { ActionList } from "@/components/ops/action-list";
import { TOPIC } from "@/components/ops/ops-words";
import { EmptyNote, LoadError } from "@/components/shared/load-state";
import { SearchBox } from "@/components/shared/search-box";
import { Button } from "@/components/ui/button";
import { PillTabs } from "@/components/ui/pill-tabs";
import { Skeleton } from "@/components/ui/skeleton";
import { fetchOpsKeyData } from "@/lib/api/ops-client";
import { formatNumberVi } from "@/lib/formatters/retail";
import { useRealtimeDomains } from "@/lib/realtime/system-pulse-client";
import { useRequest } from "@/lib/use-request";
import type { ActionTopic } from "@/types/key-data";

const STEP = 20;
const TABS = [
  { id: "ALL", label: "Tất cả" },
  ...(Object.keys(TOPIC) as ActionTopic[]).map((id) => ({ id, label: TOPIC[id].label })),
] as const;

/** The latest hundred things people did that changed policies, stock, prices, money or accounts. */
export function ActionLogTab() {
  const key = useRequest("key", fetchOpsKeyData, "Chưa tải được nhật ký.");
  useRealtimeDomains(
    ["org_ops", "decisions_alerts", "inventory", "products_pricing", "purchasing_finance", "messages_directives"],
    () => key.reload({ silent: true }),
    { debounceMs: 350 },
  );
  const [topic, setTopic] = useState<ActionTopic | "ALL">("ALL");
  const [words, setWords] = useState<string | null>(null);
  const [shown, setShown] = useState(STEP);

  const wanted = (words ?? "").toLocaleLowerCase("vi");
  const found = (key.data?.recent_actions ?? []).filter(
    (action) =>
      (topic === "ALL" || action.topic === topic) &&
      (!wanted ||
        `${action.summary_vi} ${action.actor_name}`.toLocaleLowerCase("vi").includes(wanted)),
  );

  return (
    <div className="space-y-4" data-testid="ops-log">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <PillTabs
          label="Loại thao tác"
          tabs={TABS}
          active={topic}
          onSelect={(next) => {
            setTopic(next);
            setShown(STEP);
          }}
        />
        <SearchBox
          className="w-full sm:w-80"
          value={words}
          onCommit={(next) => {
            setWords(next);
            setShown(STEP);
          }}
          placeholder="Tìm người, cơ sở, mã chính sách"
        />
      </div>
      {key.error ? <LoadError message={key.error} onRetry={key.reload} /> : null}
      {key.data ? (
        <Panel
          title="Nhật ký quyết định và thao tác"
          note={`${formatNumberVi(found.length)} trong ${formatNumberVi(key.data.recent_actions.length)} thao tác gần nhất`}
        >
          {found.length > 0 ? (
            <ActionList actions={found.slice(0, shown)} />
          ) : (
            <EmptyNote title="Không có thao tác nào khớp" />
          )}
          {found.length > shown ? (
            <Button variant="outline" className="mt-3" onClick={() => setShown((value) => value + STEP)}>
              Xem thêm
            </Button>
          ) : null}
        </Panel>
      ) : key.error ? null : (
        <Skeleton className="h-96 rounded-xl" />
      )}
    </div>
  );
}
