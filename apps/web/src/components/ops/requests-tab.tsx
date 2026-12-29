"use client";

import { useState } from "react";
import { Plus } from "lucide-react";
import { RequestCard, type RequestStep } from "@/components/ops/request-card";
import { RequestDialog } from "@/components/ops/request-dialog";
import { RequestStepDialog } from "@/components/ops/request-step-dialog";
import { useWorkThread } from "@/components/ops/use-work-thread";
import { EmptyNote, LoadError } from "@/components/shared/load-state";
import { StorePills } from "@/components/shared/store-pills";
import { Button } from "@/components/ui/button";
import { FormNotice } from "@/components/ui/form-notice";
import { PillTabs } from "@/components/ui/pill-tabs";
import { Skeleton } from "@/components/ui/skeleton";
import { fetchBranchClosings, fetchBranchRequests } from "@/lib/api/client";
import { formatNumberVi } from "@/lib/formatters/retail";
import { useRealtimeDomains } from "@/lib/realtime/system-pulse-client";
import { useRequest } from "@/lib/use-request";
import { useUrlParams } from "@/lib/use-url-params";
import type { BranchOperationalRequestItem, BranchRequestStatus } from "@/types/branch-ops";

const SHOWS = ["ALL", "PENDING_APPROVAL", "APPROVED", "REJECTED"] as const;
type Show = (typeof SHOWS)[number];

/** What stores ask of head office, and what came of it. */
export function RequestsTab({
  username,
  canCreate,
  canApprove,
  canMessage,
}: {
  username: string;
  canCreate: boolean;
  canApprove: boolean;
  canMessage: boolean;
}) {
  const [params, update] = useUrlParams();
  const [writing, setWriting] = useState(false);
  const [stepping, setStepping] = useState<{ item: BranchOperationalRequestItem; step: RequestStep } | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const thread = useWorkThread("BRANCH_REQUEST");

  const linked = params.get("request_id");
  const asked = params.get("show") as Show | null;
  const show: Show = asked && SHOWS.includes(asked) ? asked : "ALL";
  const storeId = params.get("location_id");

  const book = useRequest(
    "stores",
    (signal) => fetchBranchClosings({ limit: 1 }, signal),
    "Chưa tải được danh sách cơ sở.",
  );
  const requests = useRequest(
    `${show}|${storeId ?? ""}`,
    (signal) =>
      fetchBranchRequests(
        {
          status: show === "ALL" ? "" : (show satisfies BranchRequestStatus),
          locationId: storeId ?? undefined,
          limit: 100,
        },
        signal,
      ),
    "Chưa tải được các đề xuất.",
  );
  useRealtimeDomains(
    ["org_ops", "decisions_alerts"],
    () => {
      book.reload({ silent: true });
      requests.reload({ silent: true });
    },
    { debounceMs: 300 },
  );
  const stores = book.data?.today_board ?? [];
  const data = requests.data;
  const counts: Record<Show, number | null> = {
    ALL: null,
    PENDING_APPROVAL: data?.pending_count ?? null,
    APPROVED: data?.approved_count ?? null,
    REJECTED: data?.rejected_count ?? null,
  };
  const names: Record<Show, string> = {
    ALL: "Tất cả",
    PENDING_APPROVAL: "Chờ duyệt",
    APPROVED: "Đã duyệt",
    REJECTED: "Đã từ chối",
  };

  const finish = (message: string) => {
    setWriting(false);
    setStepping(null);
    setNotice(message);
    requests.reload();
  };

  return (
    <div className="space-y-4" data-testid="ops-requests">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <PillTabs
          label="Trạng thái đề xuất"
          tabs={SHOWS.map((id) => ({
            id,
            label: counts[id] ? `${names[id]} (${formatNumberVi(counts[id])})` : names[id],
            testId: `request-show-${id}`,
          }))}
          active={show}
          onSelect={(next) => update({ show: next === "ALL" ? null : next, request_id: null })}
        />
        {canCreate ? (
          <Button
            className="h-10"
            disabled={!book.data || stores.length === 0}
            onClick={() => setWriting(true)}
            data-testid="request-new"
          >
            <Plus className="h-4 w-4" aria-hidden="true" />
            Gửi đề xuất
          </Button>
        ) : null}
      </div>
      {stores.length > 1 ? (
        <StorePills
          stores={stores.map((store) => ({
            id: store.location_id,
            code: store.location_code,
            name: store.location_name,
          }))}
          value={storeId}
          onChange={(next) => update({ location_id: next, request_id: null })}
        />
      ) : null}

      <FormNotice notice={notice ? { good: true, text: notice } : null} testId="request-notice" />
      {thread.problem ? <LoadError message={thread.problem} /> : null}
      {book.error ? <LoadError message={book.error} onRetry={book.reload} /> : null}
      {requests.error ? <LoadError message={requests.error} onRetry={requests.reload} /> : null}

      {data ? (
        data.items.length > 0 ? (
          <ul className="grid items-start gap-3 xl:grid-cols-2" aria-busy={requests.loading}>
            {data.items.map((item) => (
              <RequestCard
                key={item.request_id}
                item={item}
                username={username}
                canApprove={canApprove}
                highlighted={item.request_id === linked}
                opening={thread.opening === item.request_id}
                onStep={(step) => {
                  setNotice(null);
                  setStepping({ item, step });
                }}
                onMessage={canMessage ? () => void thread.open(item.request_id, item.title) : undefined}
              />
            ))}
          </ul>
        ) : (
          <EmptyNote title={show === "ALL" ? "Chưa có đề xuất nào" : "Không có đề xuất ở mục này"}>
            {canApprove
              ? "Khi cơ sở xin nhập hàng, điều chuyển hoặc đổi giá, đề xuất sẽ chờ bạn duyệt ở đây."
              : "Gửi đề xuất khi cần thêm hàng, điều chuyển hoặc đổi giá tại cơ sở."}
          </EmptyNote>
        )
      ) : requests.error ? null : (
        <div className="grid gap-3 xl:grid-cols-2">
          {[0, 1].map((item) => (
            <Skeleton key={item} className="h-52 rounded-xl" />
          ))}
        </div>
      )}

      {writing && book.data ? (
        <RequestDialog
          stores={stores}
          today={book.data.today_date}
          onClose={() => setWriting(false)}
          onSent={finish}
        />
      ) : null}
      {stepping ? (
        <RequestStepDialog
          item={stepping.item}
          step={stepping.step}
          onClose={() => setStepping(null)}
          onDone={finish}
        />
      ) : null}
    </div>
  );
}
