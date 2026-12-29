"use client";

import { useState } from "react";
import { UserPlus } from "lucide-react";
import { UserAvatar } from "@/components/account/user-avatar";
import {
  EditAccountDialog,
  NewAccountDialog,
  type PlaceOption,
} from "@/components/settings/account-dialog";
import { PendingRequests } from "@/components/settings/pending-requests";
import {
  getRoleBadgeVariant,
  getRoleLabel,
  USER_ROLE_OPTIONS,
} from "@/components/settings/user-role-helpers";
import { EmptyNote, LoadError } from "@/components/shared/load-state";
import { SearchBox } from "@/components/shared/search-box";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Pager } from "@/components/ui/pager";
import { FILTER_CONTROL } from "@/components/ui/segmented";
import { Skeleton } from "@/components/ui/skeleton";
import { fetchBranchStaff, fetchOrgLocations, fetchUsersDirectory } from "@/lib/api/client";
import { formatNumberVi, shortStoreName } from "@/lib/formatters/retail";
import { useRealtimeDomains } from "@/lib/realtime/system-pulse-client";
import { useRequest } from "@/lib/use-request";
import { useUrlParams } from "@/lib/use-url-params";
import { cn } from "@/lib/utils";
import type { AuthUserPublic, AuthUserSummary, UserRole } from "@/types/auth";

const PAGE_SIZE = 20;

function readRole(raw: string | null): UserRole | null {
  return USER_ROLE_OPTIONS.find((option) => option.value === raw)?.value ?? null;
}

function describeReach(account: AuthUserSummary): string {
  if (account.location_access_mode === "ALL_LOCATIONS" || account.role === "admin") return "Toàn chuỗi";
  const names = account.assigned_locations.map((place) => shortStoreName(place.location_name));
  if (names.length === 0) return "Chưa gán cơ sở";
  return names.length > 2 ? `${names.slice(0, 2).join(", ")} và ${names.length - 2} cơ sở khác` : names.join(", ");
}

function AccountState({ account }: { account: AuthUserSummary }) {
  if (!account.is_active) return <Badge variant="danger">Đã khóa</Badge>;
  if (account.must_change_password) return <Badge variant="warning">Chờ đổi mật khẩu</Badge>;
  return <Badge variant="success">Hoạt động</Badge>;
}

const COLUMNS = "lg:grid lg:grid-cols-[minmax(0,2.2fr)_minmax(0,1.5fr)_minmax(0,1.6fr)_9.5rem_5.5rem]";

/** Everybody who may sign in. A store manager sees only the staff of their own store. */
export function AccountsPanel({ user, ownStaff }: { user: AuthUserPublic; ownStaff: boolean }) {
  const [params, update] = useUrlParams();
  const [editing, setEditing] = useState<AuthUserSummary | null>(null);
  const q = params.get("q");
  const role = readRole(params.get("role"));
  const placeId = params.get("location_id");
  const state = params.get("state");
  const page = Math.max(1, Number(params.get("page")) || 1);
  const creating = params.get("create") === "1";

  const directory = useRequest(
    JSON.stringify([ownStaff, q, role, placeId, state, page, creating]),
    async (signal) => {
      if (ownStaff) {
        const own = await fetchBranchStaff(signal);
        return { items: own.items, total: own.total, pages: 1 };
      }
      const all = await fetchUsersDirectory(
        {
          q: q ?? undefined,
          // While a new account is being opened, its role and store sit in the address too
          role: creating ? "" : (role ?? ""),
          locationId: creating ? undefined : (placeId ?? undefined),
          is_active: state === "active" ? true : state === "locked" ? false : null,
          page,
          pageSize: PAGE_SIZE,
        },
        signal,
      );
      return { items: all.items, total: all.total, pages: all.total_pages };
    },
    "Chưa tải được danh sách tài khoản.",
  );
  const network = useRequest(
    ownStaff ? null : "places",
    (signal) => fetchOrgLocations(false, signal),
    "Chưa tải được danh sách cơ sở.",
  );
  useRealtimeDomains(
    ["org_ops"],
    () => {
      directory.reload({ silent: true });
      network.reload({ silent: true });
    },
    { debounceMs: 300 },
  );
  const places: PlaceOption[] = ownStaff
    ? (user.assigned_locations ?? []).map((place) => ({ id: place.location_id, name: place.location_name }))
    : (network.data?.items ?? [])
        .filter((place) => !place.is_system_unknown)
        .map((place) => ({ id: place.location_id, name: place.location_name }));

  const items = directory.data?.items ?? [];
  const filtered = Boolean(q || role || placeId || state);
  const closeNew = () => update({ create: null, role: null, location_id: null });
  return (
    <div className="space-y-4">
      {ownStaff ? null : <PendingRequests onDecided={directory.reload} />}

      <div className="flex flex-wrap items-center gap-2">
        {ownStaff ? (
          <p className="mr-auto text-sm text-text-secondary">
            Nhân viên bán hàng của {places.map((place) => place.name).join(", ") || "cơ sở"}
          </p>
        ) : (
          <>
            <SearchBox
              value={q}
              onCommit={(next) => update({ q: next, page: null })}
              placeholder="Tìm theo tên hoặc tên đăng nhập"
              testId="accounts-search"
              className="w-full sm:w-72"
            />
            <select
              aria-label="Vai trò"
              className={cn(FILTER_CONTROL, "min-w-0 flex-1 basis-[45%] sm:flex-none sm:basis-auto")}
              value={role ?? ""}
              onChange={(event) => update({ role: event.target.value || null, page: null })}
            >
              <option value="">Mọi vai trò</option>
              {USER_ROLE_OPTIONS.map((option) => (
                <option key={option.value} value={option.value}>
                  {option.label}
                </option>
              ))}
            </select>
            <select
              aria-label="Cơ sở"
              className={cn(FILTER_CONTROL, "min-w-0 flex-1 basis-[45%] sm:flex-none sm:basis-auto")}
              value={placeId ?? ""}
              onChange={(event) => update({ location_id: event.target.value || null, page: null })}
            >
              <option value="">Mọi cơ sở</option>
              {places.map((place) => (
                <option key={place.id} value={place.id}>
                  {shortStoreName(place.name)}
                </option>
              ))}
            </select>
            <select
              aria-label="Trạng thái"
              className={cn(FILTER_CONTROL, "min-w-0 flex-1 basis-[45%] sm:flex-none sm:basis-auto")}
              value={state ?? ""}
              onChange={(event) => update({ state: event.target.value || null, page: null })}
            >
              <option value="">Mọi trạng thái</option>
              <option value="active">Hoạt động</option>
              <option value="locked">Đã khóa</option>
            </select>
          </>
        )}
        <Button
          className="h-10 max-sm:flex-1 max-sm:basis-[45%] sm:ml-auto"
          onClick={() => update({ create: "1" })}
          data-testid="accounts-new"
        >
          <UserPlus className="h-4 w-4" aria-hidden="true" />
          {ownStaff ? "Thêm nhân viên" : "Tạo tài khoản"}
        </Button>
      </div>

      {directory.error ? <LoadError message={directory.error} onRetry={directory.reload} /> : null}

      {!directory.data ? (
        directory.loading ? (
          <div className="space-y-2">
            {[0, 1, 2, 3, 4].map((item) => (
              <Skeleton key={item} className="h-16 rounded-xl" />
            ))}
          </div>
        ) : null
      ) : items.length === 0 ? (
        <EmptyNote title={filtered ? "Không có tài khoản phù hợp" : "Chưa có tài khoản nào"}>
          {filtered ? (
            <Button
              variant="outline"
              onClick={() => update({ q: null, role: null, location_id: null, state: null, page: null })}
            >
              Bỏ bộ lọc
            </Button>
          ) : null}
        </EmptyNote>
      ) : (
        <div className="rounded-xl border border-border bg-surface shadow-[0_1px_3px_rgba(16,42,67,0.05)]">
          <div
            aria-hidden="true"
            className={cn(
              COLUMNS,
              "hidden gap-4 border-b border-border px-5 py-2.5 text-[13px] font-semibold text-text-secondary",
            )}
          >
            <span>{formatNumberVi(directory.data.total)} tài khoản</span>
            <span>Vai trò</span>
            <span>Cơ sở</span>
            <span>Trạng thái</span>
            <span />
          </div>
          <ul className="divide-y divide-border" aria-busy={directory.loading}>
            {items.map((account) => (
              <li
                key={account.id}
                data-testid={`account-${account.username}`}
                className={cn(
                  COLUMNS,
                  "flex flex-wrap items-center gap-x-4 gap-y-2 px-4 py-3 sm:px-5",
                  !account.is_active && "bg-surface-subtle/60",
                )}
              >
                <div className="flex min-w-0 flex-1 items-center gap-3">
                  <UserAvatar
                    displayName={account.display_name}
                    username={account.username}
                    size="md"
                    tone="light"
                  />
                  <div className="min-w-0">
                    <p className="truncate text-sm font-semibold text-on-surface">
                      {account.display_name}
                      {account.id === user.id ? (
                        <span className="ml-1.5 font-normal text-text-secondary">(bạn)</span>
                      ) : null}
                    </p>
                    <p className="truncate text-[13px] text-text-secondary">{account.username}</p>
                  </div>
                </div>
                <div className="flex min-w-0 basis-full flex-wrap items-center gap-x-3 gap-y-1.5 max-lg:order-last lg:contents">
                  <span className="min-w-0">
                    <Badge variant={getRoleBadgeVariant(account.role)}>
                      {getRoleLabel(account.role)}
                    </Badge>
                  </span>
                  <span className="min-w-0 text-sm text-on-surface">{describeReach(account)}</span>
                  <span>
                    <AccountState account={account} />
                  </span>
                </div>
                <Button
                  size="sm"
                  variant="outline"
                  className="h-9 lg:ml-auto"
                  aria-label={`Sửa ${account.display_name}`}
                  onClick={() => setEditing(account)}
                >
                  Sửa
                </Button>
              </li>
            ))}
          </ul>
          <Pager
            page={page}
            pages={directory.data.pages}
            onPage={(next) => update({ page: next > 1 ? String(next) : null })}
          />
        </div>
      )}

      {creating && (ownStaff || network.data) ? (
        <NewAccountDialog
          places={places}
          ownStaff={ownStaff}
          initialRole={role ?? "branch_manager"}
          initialPlaceId={places.some((place) => place.id === placeId) ? placeId : null}
          onClose={closeNew}
          onCreated={directory.reload}
        />
      ) : null}
      {editing ? (
        <EditAccountDialog
          account={editing}
          places={places}
          ownStaff={ownStaff}
          isSelf={editing.id === user.id}
          onClose={() => setEditing(null)}
          onChanged={directory.reload}
          onDeleted={() => {
            // It was the only one left on this page
            if (items.length === 1 && page > 1) update({ page: page > 2 ? String(page - 1) : null });
          }}
        />
      ) : null}
    </div>
  );
}
