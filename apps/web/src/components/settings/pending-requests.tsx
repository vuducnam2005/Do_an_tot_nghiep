"use client";

import { useState } from "react";
import { Loader2 } from "lucide-react";
import { Panel } from "@/components/charts/chart-parts";
import { getRoleLabel } from "@/components/settings/user-role-helpers";
import { Button } from "@/components/ui/button";
import { FormNotice, type Notice } from "@/components/ui/form-notice";
import {
  decideAccessRequest,
  decideRegistrationRequest,
  fetchIdentityAdminWorkspace,
} from "@/lib/api/client";
import { formatDateTimeVi, formatNumberVi } from "@/lib/formatters/retail";
import { formatUserFacingError } from "@/lib/plain-language";
import { useRealtimeDomains } from "@/lib/realtime/system-pulse-client";
import { useRequest } from "@/lib/use-request";

interface Waiting {
  id: string;
  who: string;
  wants: string;
  reason: string | null;
  at: string;
  decide: (decision: "APPROVE" | "REJECT") => Promise<unknown>;
}

/** New accounts and wider access that people asked for. Draws nothing when nobody is waiting. */
export function PendingRequests({ onDecided }: { onDecided: () => void }) {
  const { data, reload } = useRequest(
    "waiting",
    fetchIdentityAdminWorkspace,
    "Chưa tải được yêu cầu chờ duyệt.",
  );
  useRealtimeDomains(["org_ops"], () => reload({ silent: true }), { debounceMs: 300 });
  const [busy, setBusy] = useState<string | null>(null);
  const [notice, setNotice] = useState<Notice | null>(null);

  const waiting: Waiting[] = [
    ...(data?.registration_requests ?? [])
      .filter((item) => item.status === "PENDING")
      .map((item) => ({
        id: item.request_id,
        who: `${item.display_name} (${item.username})`,
        wants: `xin mở tài khoản ${getRoleLabel(item.requested_role)}`,
        reason: item.requested_reason,
        at: item.created_at,
        decide: (decision: "APPROVE" | "REJECT") =>
          decideRegistrationRequest(item.request_id, {
            decision,
            assigned_role: decision === "APPROVE" ? item.requested_role : null,
          }),
      })),
    ...(data?.access_requests ?? [])
      .filter((item) => item.status === "PENDING")
      .map((item) => ({
        id: item.request_id,
        who: item.target_username,
        wants: item.requested_role
          ? `xin đổi vai trò thành ${getRoleLabel(item.requested_role)}`
          : item.requested_location_mode === "ALL_LOCATIONS"
            ? "xin xem toàn chuỗi"
            : "xin mở rộng quyền truy cập",
        reason: item.justification,
        at: item.created_at,
        decide: (decision: "APPROVE" | "REJECT") => decideAccessRequest(item.request_id, { decision }),
      })),
  ];

  if (waiting.length === 0 && !notice) return null;

  const answer = async (item: Waiting, decision: "APPROVE" | "REJECT") => {
    if (busy) return;
    setBusy(`${item.id}:${decision}`);
    setNotice(null);
    try {
      await item.decide(decision);
      setNotice({
        good: true,
        text: decision === "APPROVE" ? `Đã duyệt yêu cầu của ${item.who}.` : `Đã từ chối yêu cầu của ${item.who}.`,
      });
      onDecided();
    } catch (error) {
      setNotice({
        good: false,
        text: formatUserFacingError(error, "Chưa xử lý được yêu cầu. Vui lòng thử lại."),
      });
    } finally {
      setBusy(null);
      reload();
    }
  };

  return (
    <Panel title={`Chờ duyệt (${formatNumberVi(waiting.length)})`} testId="pending-requests">
      <FormNotice notice={notice} />
      <ul className="divide-y divide-border">
        {waiting.map((item) => (
          <li key={item.id} className="flex flex-wrap items-center justify-between gap-3 py-3">
            <div className="min-w-0 flex-1 basis-64">
              <p className="text-sm text-on-surface">
                <span className="font-semibold">{item.who}</span> {item.wants}
              </p>
              <p className="text-[13px] text-text-secondary">
                {formatDateTimeVi(item.at)}
                {item.reason ? ` · ${item.reason}` : ""}
              </p>
            </div>
            <div className="flex gap-2">
              {(["REJECT", "APPROVE"] as const).map((decision) => (
                <Button
                  key={decision}
                  variant={decision === "APPROVE" ? "primary" : "outline"}
                  disabled={busy !== null}
                  onClick={() => void answer(item, decision)}
                >
                  {busy === `${item.id}:${decision}` ? (
                    <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
                  ) : null}
                  {decision === "APPROVE" ? "Duyệt" : "Từ chối"}
                </Button>
              ))}
            </div>
          </li>
        ))}
      </ul>
    </Panel>
  );
}
