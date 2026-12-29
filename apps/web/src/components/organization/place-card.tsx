"use client";

import Link from "next/link";
import {
  ArrowRight,
  MapPin,
  Megaphone,
  MessageCircle,
  Pencil,
  Store,
  UserPlus,
  Warehouse,
} from "lucide-react";
import { UserAvatar } from "@/components/account/user-avatar";
import { ChangeBadge } from "@/components/shared/change-badge";
import { Button } from "@/components/ui/button";
import {
  formatCompactVnd,
  formatDateTimeVi,
  formatNumberVi,
  formatPercentVi,
} from "@/lib/formatters/retail";
import { cn } from "@/lib/utils";
import type { NetworkPerson, NetworkPlace } from "@/types/network";

export interface PlaceSales {
  revenue: number;
  growth: number | null;
}

export interface PlaceDecisions {
  waiting: number;
  urgent: number;
}

const ACTION =
  "inline-flex min-h-10 cursor-pointer items-center justify-center gap-2 rounded-lg px-3 text-sm font-semibold transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary focus-visible:ring-offset-2 disabled:pointer-events-none disabled:opacity-50";
const QUIET_ACTION = cn(
  ACTION,
  "flex-auto gap-1.5 px-2 whitespace-nowrap border border-border-strong bg-surface text-on-surface hover:border-primary hover:text-primary",
);

function Metric({
  label,
  value,
  note,
  tone,
}: {
  label: string;
  value: React.ReactNode;
  note?: React.ReactNode;
  tone?: string;
}) {
  return (
    <div className={cn("min-w-0 px-3 py-2.5 first:pl-0 last:pr-0", tone)}>
      <dt className="text-xs text-text-secondary">{label}</dt>
      <dd
        className={cn(
          "mt-0.5 text-lg leading-7 font-bold tracking-tight tabular-nums",
          tone ? "text-[var(--tone-text)]" : "text-on-surface",
        )}
      >
        {value}
      </dd>
      <dd className="flex min-h-5 items-center text-xs text-text-secondary tabular-nums">{note}</dd>
    </div>
  );
}

function describePresence(person: NetworkPerson): string {
  if (!person.is_active) return "Đã khóa";
  if (person.is_online) return "Đang trực tuyến";
  return person.last_seen_at
    ? `Hoạt động ${formatDateTimeVi(person.last_seen_at)}`
    : "Chưa đăng nhập";
}

function ManagerLine({
  person,
  onMessage,
}: {
  person: NetworkPerson;
  /** Only when a store has several managers; with one, the button of the card does this. */
  onMessage?: () => void;
}) {
  return (
    <div className="flex items-center gap-3">
      <span className="relative shrink-0">
        <UserAvatar displayName={person.display_name} username={person.username} size="md" tone="light" />
        {person.is_online ? (
          <span
            aria-hidden="true"
            className="tone-green absolute -right-0.5 -bottom-0.5 h-3 w-3 rounded-full border-2 border-surface bg-[var(--tone)]"
          />
        ) : null}
      </span>
      <div className="min-w-0 flex-1">
        <p className="truncate text-sm font-semibold text-on-surface">{person.display_name}</p>
        <p className="flex flex-wrap gap-x-2 text-[13px] text-text-secondary">
          <span>{person.username}</span>
          <span
            className={cn(
              !person.is_active && "font-semibold text-danger-text",
              person.is_online && "font-semibold text-success-text",
            )}
          >
            {describePresence(person)}
          </span>
        </p>
      </div>
      {onMessage && person.is_active ? (
        <button
          type="button"
          aria-label={`Nhắn tin cho ${person.display_name}`}
          title="Nhắn tin"
          onClick={onMessage}
          className="inline-flex h-10 w-10 shrink-0 cursor-pointer items-center justify-center rounded-lg text-text-secondary hover:bg-surface-subtle hover:text-primary focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
        >
          <MessageCircle className="h-5 w-5" aria-hidden="true" />
        </button>
      ) : null}
    </div>
  );
}

/** One store or warehouse: who runs it, how it is doing, and the two things head office does with it. */
export function PlaceCard({
  place,
  sales,
  decisions,
  chainStock,
  canManagePeople,
  onEdit,
  onMessage,
  onSendPolicy,
}: {
  place: NetworkPlace;
  /** Undefined while the figures load, null when there are none for this place. */
  sales: PlaceSales | null | undefined;
  decisions: PlaceDecisions | null | undefined;
  /** Units held by the whole chain, to show how much of it lies here. */
  chainStock: number;
  canManagePeople: boolean;
  onEdit: () => void;
  onMessage: (person: NetworkPerson) => void;
  onSendPolicy: () => void;
}) {
  const isStore = place.location_type === "STORE";
  const closed = place.status !== "ACTIVE";
  const Icon = isStore ? Store : Warehouse;
  const manager = place.managers.find((person) => person.is_active) ?? null;
  const waiting = decisions?.waiting ?? 0;
  const stockShare = chainStock > 0 ? (place.stock_units / chainStock) * 100 : 0;
  return (
    <article
      data-testid={`place-${place.location_code}`}
      aria-label={place.location_name}
      className={cn(
        "flex min-w-0 flex-col rounded-xl border border-border bg-surface p-4 shadow-[0_1px_3px_rgba(16,42,67,0.05)] sm:p-5",
        closed && "opacity-75",
      )}
    >
      <header className="flex items-start gap-3">
        <span
          aria-hidden="true"
          className={cn(
            isStore ? "tone-blue" : "tone-teal",
            "flex h-10 w-10 shrink-0 items-center justify-center rounded-lg bg-[var(--tone-soft)] text-[var(--tone-text)]",
          )}
        >
          <Icon className="h-5 w-5" />
        </span>
        <div className="min-w-0 flex-1">
          <h2 className="text-base leading-6 font-semibold text-on-surface">{place.location_name}</h2>
          <p className="text-[13px] font-medium text-text-secondary">
            {place.location_code === "ONLINE_STOREFRONT"
              ? "Kênh bán trực tuyến"
              : place.location_code.replaceAll("_", " ")}
            {closed ? <span className="ml-2 text-danger-text">Ngừng hoạt động</span> : null}
          </p>
        </div>
        <Button
          variant="ghost"
          size="icon"
          aria-label={`Sửa thông tin ${place.location_name}`}
          title="Sửa thông tin"
          onClick={onEdit}
          className="-mt-1 -mr-1 h-10 w-10"
        >
          <Pencil className="h-4 w-4" aria-hidden="true" />
        </Button>
      </header>

      <p className="mt-3 flex min-h-10 items-start gap-2 text-sm leading-5 text-text-secondary">
        <MapPin className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
        {place.address || (
          <button
            type="button"
            onClick={onEdit}
            className="cursor-pointer rounded font-medium text-primary hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
          >
            Thêm địa chỉ
          </button>
        )}
      </p>

      {isStore ? (
        <div className="mt-3 space-y-2 border-t border-border pt-3">
          {place.managers.length === 0 ? (
            <div className="flex min-h-10 items-center justify-between gap-3">
              <p className="text-sm font-medium text-text-secondary">Chưa có quản lý</p>
              {canManagePeople ? (
                <Link
                  href={`/settings?tab=users&create=1&role=branch_manager&location_id=${place.location_id}`}
                  className="inline-flex min-h-10 items-center gap-1.5 rounded-lg px-2 text-sm font-semibold text-primary hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                >
                  <UserPlus className="h-4 w-4" aria-hidden="true" />
                  Tạo tài khoản
                </Link>
              ) : null}
            </div>
          ) : (
            place.managers.map((person) => (
              <ManagerLine
                key={person.user_id}
                person={person}
                onMessage={place.managers.length > 1 ? () => onMessage(person) : undefined}
              />
            ))
          )}
        </div>
      ) : null}

      <dl
        className={cn(
          "mt-3 grid divide-x divide-border border-y border-border",
          isStore ? "grid-cols-3" : "grid-cols-2",
        )}
      >
        {isStore ? (
          <Metric
            label="Doanh thu"
            value={sales === undefined ? "…" : sales ? formatCompactVnd(sales.revenue) : "—"}
            note={sales ? <ChangeBadge value={sales.growth} /> : null}
          />
        ) : (
          <Metric label="Mặt hàng" value={formatNumberVi(place.stocked_products)} note="đang có hàng" />
        )}
        <Metric
          label="Tồn kho"
          value={formatNumberVi(place.stock_units)}
          note="sản phẩm"
        />
        {isStore ? (
          <Metric
            label="Quyết định"
            value={decisions === undefined ? "…" : formatNumberVi(waiting)}
            note={
              decisions?.urgent ? `${formatNumberVi(decisions.urgent)} việc gấp` : waiting > 0 ? "việc" : null
            }
            tone={decisions?.urgent ? "tone-red" : waiting > 0 ? "tone-amber" : undefined}
          />
        ) : null}
      </dl>

      {isStore ? (
        <>
          <p className="mt-3 text-[13px] text-text-secondary">
            {place.policies_running > 0
              ? `${formatNumberVi(place.policies_running)} chính sách đang chạy`
              : "Chưa có chính sách nào đang chạy"}
            {place.policies_unconfirmed > 0 ? (
              <>
                {" · "}
                <span className="font-semibold text-warning-text">
                  {formatNumberVi(place.policies_unconfirmed)} chưa xác nhận
                </span>
              </>
            ) : null}
          </p>
          <div className="mt-auto space-y-2 pt-3">
            <Link
              href={`/decisions?location_id=${place.location_id}`}
              data-testid={`place-decisions-${place.location_code}`}
              className={cn(ACTION, "w-full bg-primary text-on-primary hover:bg-primary-hover")}
            >
              Xem quyết định cơ sở
              <ArrowRight className="h-4 w-4" aria-hidden="true" />
            </Link>
            <div className="flex gap-2">
              <button
                type="button"
                disabled={closed}
                onClick={onSendPolicy}
                data-testid={`place-policy-${place.location_code}`}
                className={QUIET_ACTION}
              >
                <Megaphone className="h-4 w-4 shrink-0" aria-hidden="true" />
                Gửi chính sách
              </button>
              <button
                type="button"
                disabled={!manager}
                onClick={() => manager && onMessage(manager)}
                data-testid={`place-message-${place.location_code}`}
                className={QUIET_ACTION}
              >
                <MessageCircle className="h-4 w-4 shrink-0" aria-hidden="true" />
                Nhắn tin
              </button>
            </div>
          </div>
        </>
      ) : (
        <>
          <div className="tone-teal mt-4">
            <p className="flex justify-between gap-3 text-sm text-text-secondary">
              Phần tồn kho của chuỗi nằm tại đây
              <span className="font-semibold text-on-surface tabular-nums">
                {formatPercentVi(stockShare)}
              </span>
            </p>
            <div aria-hidden="true" className="mt-2 h-2 overflow-hidden rounded-full bg-surface-subtle">
              <div className="h-full rounded-full bg-[var(--tone)]" style={{ width: `${stockShare}%` }} />
            </div>
          </div>
          <div className="mt-auto space-y-2 pt-3">
            <Link
              href={`/inventory?location_id=${place.location_id}`}
              className={cn(ACTION, "w-full bg-primary text-on-primary hover:bg-primary-hover")}
            >
              Xem tồn kho
              <ArrowRight className="h-4 w-4" aria-hidden="true" />
            </Link>
            <Link href="/inventory?tab=transfers" className={cn(QUIET_ACTION, "w-full")}>
              Phiếu điều chuyển
            </Link>
          </div>
        </>
      )}
    </article>
  );
}
