"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";
import { Loader2, LogOut, Monitor, Smartphone } from "lucide-react";
import { Panel } from "@/components/charts/chart-parts";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { FormNotice, type Notice } from "@/components/ui/form-notice";
import { revokeOwnSession } from "@/lib/api/client";
import { formatDateTimeVi, formatNumberVi } from "@/lib/formatters/retail";
import { formatUserFacingError } from "@/lib/plain-language";
import type { IdentitySessionDeviceItem } from "@/types/identity";

const PHONE = /android|iphone|ios|ipad|điện thoại|mobile/i;

/** Every device this account is signed in on, with a way to sign each of them out. */
export function SessionsPanel({
  sessions,
  onChanged,
}: {
  sessions: readonly IdentitySessionDeviceItem[];
  onChanged: () => void;
}) {
  const router = useRouter();
  const [busy, setBusy] = useState<string | null>(null);
  const [notice, setNotice] = useState<Notice | null>(null);
  const ordered = [...sessions].sort(
    (a, b) =>
      Number(b.is_current) - Number(a.is_current) || b.last_seen_at.localeCompare(a.last_seen_at),
  );
  const others = ordered.filter((session) => !session.is_current);

  const signOut = async (targets: readonly IdentitySessionDeviceItem[], key: string) => {
    if (busy) return;
    setBusy(key);
    setNotice(null);
    try {
      for (const session of targets) {
        const result = await revokeOwnSession(session.session_id);
        if (result.revoked_current) {
          router.replace("/login");
          return;
        }
      }
      setNotice({
        good: true,
        text:
          targets.length === 1
            ? "Đã đăng xuất thiết bị."
            : `Đã đăng xuất ${formatNumberVi(targets.length)} thiết bị khác.`,
      });
    } catch (error) {
      setNotice({
        good: false,
        text: formatUserFacingError(error, "Chưa đăng xuất được thiết bị. Vui lòng thử lại."),
      });
    } finally {
      setBusy(null);
      onChanged();
    }
  };

  return (
    <Panel
      title="Phiên đăng nhập"
      note={`${formatNumberVi(sessions.length)} thiết bị đang đăng nhập`}
      actions={
        others.length > 0 ? (
          <Button
            variant="outline"
            disabled={busy !== null}
            data-testid="sessions-sign-out-others"
            onClick={() => void signOut(others, "others")}
          >
            {busy === "others" ? (
              <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
            ) : (
              <LogOut className="h-4 w-4" aria-hidden="true" />
            )}
            Đăng xuất thiết bị khác
          </Button>
        ) : null
      }
    >
      <FormNotice notice={notice} />
      <ul className="divide-y divide-border">
        {ordered.map((session) => {
          const Icon = PHONE.test(`${session.device_label} ${session.user_agent_summary ?? ""}`)
            ? Smartphone
            : Monitor;
          return (
            <li key={session.session_id} className="flex items-center gap-3 py-3">
              <span
                aria-hidden="true"
                className="flex h-10 w-10 shrink-0 items-center justify-center rounded-lg bg-surface-subtle text-text-secondary"
              >
                <Icon className="h-5 w-5" />
              </span>
              <div className="min-w-0 flex-1">
                <p className="flex flex-wrap items-center gap-2 text-sm font-semibold text-on-surface">
                  {session.device_label}
                  {session.is_current ? <Badge variant="success">Thiết bị này</Badge> : null}
                </p>
                <p className="text-[13px] text-text-secondary tabular-nums">
                  Hoạt động {formatDateTimeVi(session.last_seen_at)}
                  {session.client_ip ? ` · ${session.client_ip}` : ""}
                </p>
              </div>
              {session.is_current ? null : (
                <Button
                  size="sm"
                  variant="outline"
                  disabled={busy !== null}
                  aria-label={`Đăng xuất ${session.device_label}`}
                  onClick={() => void signOut([session], session.session_id)}
                >
                  {busy === session.session_id ? (
                    <Loader2 className="h-3.5 w-3.5 animate-spin" aria-hidden="true" />
                  ) : null}
                  Đăng xuất
                </Button>
              )}
            </li>
          );
        })}
      </ul>
    </Panel>
  );
}
