"use client";

import { useId, useState } from "react";
import { Check, Copy, KeyRound, Loader2, Lock, LogOut, RefreshCw, Trash2, Unlock } from "lucide-react";
import {
  generateTemporaryPassword,
  isBranchScopedRole,
  USER_ROLE_OPTIONS,
} from "@/components/settings/user-role-helpers";
import { Button } from "@/components/ui/button";
import { Dialog } from "@/components/ui/dialog";
import { FormError, FormField, INPUT } from "@/components/ui/form-field";
import { FormNotice, type Notice } from "@/components/ui/form-notice";
import { Segmented } from "@/components/ui/segmented";
import {
  createBranchStaff,
  createMemberUser,
  deleteMemberUser,
  issueAdminRecoveryHandoff,
  revokeUserSessions,
  updateBranchStaff,
  updateMemberUser,
} from "@/lib/api/client";
import { formatDateTimeVi, formatNumberVi, shortStoreName } from "@/lib/formatters/retail";
import { formatUserFacingError } from "@/lib/plain-language";
import { cn } from "@/lib/utils";
import type { AuthUserSummary, UserRole } from "@/types/auth";

export interface PlaceOption {
  id: string;
  name: string;
}

function CopyButton({ text }: { text: string }) {
  const [copied, setCopied] = useState(false);
  return (
    <Button
      variant="outline"
      onClick={() => {
        navigator.clipboard.writeText(text).then(
          () => setCopied(true),
          () => setCopied(false),
        );
      }}
    >
      {copied ? (
        <Check className="h-4 w-4" aria-hidden="true" />
      ) : (
        <Copy className="h-4 w-4" aria-hidden="true" />
      )}
      {copied ? "Đã chép" : "Sao chép"}
    </Button>
  );
}

/** A secret that is shown this once: a new password or a recovery code. */
function OnceOnly({
  username,
  label,
  secret,
  note,
}: {
  username: string;
  label: string;
  secret: string;
  note: string;
}) {
  return (
    <div className="space-y-4" data-testid="account-once-secret">
      <dl className="divide-y divide-border rounded-xl border border-border">
        {[
          ["Tên đăng nhập", username],
          [label, secret],
        ].map(([name, value]) => (
          <div key={name} className="flex flex-wrap items-center justify-between gap-2 px-4 py-3">
            <dt className="text-sm text-text-secondary">{name}</dt>
            <dd className="text-base font-semibold break-all text-on-surface select-all">{value}</dd>
          </div>
        ))}
      </dl>
      <p className="rounded-lg bg-warning-bg px-3 py-2.5 text-sm text-warning-text">{note}</p>
      <div className="flex justify-end">
        <CopyButton text={`Tên đăng nhập: ${username}\n${label}: ${secret}`} />
      </div>
    </div>
  );
}

function PlaceChoice({
  places,
  chosen,
  onChange,
  single,
}: {
  places: readonly PlaceOption[];
  chosen: readonly string[];
  onChange: (next: string[]) => void;
  single: boolean;
}) {
  return (
    <div className="flex flex-wrap gap-2">
      {places.map((place) => {
        const on = chosen.includes(place.id);
        return (
          <button
            key={place.id}
            type="button"
            aria-pressed={on}
            onClick={() =>
              onChange(
                single ? [place.id] : on ? chosen.filter((id) => id !== place.id) : [...chosen, place.id],
              )
            }
            className={cn(
              "min-h-10 cursor-pointer rounded-lg border px-3 text-sm font-medium focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary",
              on
                ? "border-primary bg-primary-soft font-semibold text-primary"
                : "border-border-strong bg-surface text-on-surface hover:border-primary",
            )}
          >
            {shortStoreName(place.name)}
          </button>
        );
      })}
    </div>
  );
}

const USERNAME = /^[a-z0-9._@-]{3,64}$/;

/** Opens a new account. A store manager may only open one for the counter staff of their own store. */
export function NewAccountDialog({
  places,
  ownStaff,
  initialRole,
  initialPlaceId,
  onClose,
  onCreated,
}: {
  places: readonly PlaceOption[];
  ownStaff: boolean;
  initialRole: UserRole;
  initialPlaceId: string | null;
  onClose: () => void;
  onCreated: () => void;
}) {
  const id = useId();
  const [name, setName] = useState("");
  const [username, setUsername] = useState("");
  const [role, setRole] = useState<UserRole>(ownStaff ? "branch_staff" : initialRole);
  const [everywhere, setEverywhere] = useState(true);
  const [chosen, setChosen] = useState<string[]>(
    initialPlaceId ? [initialPlaceId] : ownStaff && places[0] ? [places[0].id] : [],
  );
  const [password, setPassword] = useState(() => generateTemporaryPassword());
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [created, setCreated] = useState<string | null>(null);

  const login = username.trim().toLowerCase();
  const loginProblem =
    login && !USERNAME.test(login) ? "Từ 3 ký tự, gồm chữ thường không dấu, số và . _ @ -" : null;
  const inStores = isBranchScopedRole(role);
  const needsPlace = inStores || (role !== "admin" && !everywhere);
  const ready =
    name.trim() !== "" &&
    USERNAME.test(login) &&
    password.length >= 12 &&
    (!needsPlace || chosen.length > 0);
  const chosenRole = USER_ROLE_OPTIONS.find((option) => option.value === role);

  const save = async () => {
    if (!ready || busy) return;
    setBusy(true);
    setError(null);
    try {
      if (ownStaff) {
        await createBranchStaff({
          username: login,
          display_name: name.trim(),
          temporary_password: password,
          location_id: chosen[0],
        });
      } else {
        await createMemberUser({
          username: login,
          display_name: name.trim(),
          role,
          temporary_password: password,
          location_access_mode: needsPlace ? "SCOPED" : "ALL_LOCATIONS",
          location_ids: needsPlace ? chosen : [],
        });
      }
      setCreated(login);
      onCreated();
    } catch (reason) {
      setError(formatUserFacingError(reason, "Chưa tạo được tài khoản. Vui lòng thử lại."));
    } finally {
      setBusy(false);
    }
  };

  return (
    <Dialog
      title={created ? "Đã tạo tài khoản" : ownStaff ? "Thêm nhân viên" : "Tạo tài khoản"}
      onClose={onClose}
      testId="new-account"
      footer={
        <div className="flex justify-end gap-2">
          {created ? (
            <Button onClick={onClose}>Xong</Button>
          ) : (
            <>
              <Button variant="outline" onClick={onClose}>
                Hủy
              </Button>
              <Button disabled={!ready || busy} onClick={() => void save()} data-testid="new-account-save">
                {busy ? <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" /> : null}
                Tạo tài khoản
              </Button>
            </>
          )}
        </div>
      }
    >
      {created ? (
        <OnceOnly
          username={created}
          label="Mật khẩu tạm"
          secret={password}
          note="Mật khẩu này chỉ hiện một lần. Người dùng sẽ đặt mật khẩu riêng ở lần đăng nhập đầu tiên."
        />
      ) : (
        <form
          className="space-y-4"
          onSubmit={(event) => {
            event.preventDefault();
            void save();
          }}
        >
          <div className="grid gap-4 sm:grid-cols-2">
            <FormField label="Họ tên" htmlFor={`${id}-name`}>
              <input
                id={`${id}-name`}
                className={INPUT}
                autoComplete="off"
                maxLength={120}
                value={name}
                onChange={(event) => setName(event.target.value)}
              />
            </FormField>
            <FormField label="Tên đăng nhập" htmlFor={`${id}-login`} problem={loginProblem}>
              <input
                id={`${id}-login`}
                className={INPUT}
                autoComplete="off"
                autoCapitalize="none"
                spellCheck={false}
                maxLength={64}
                value={username}
                onChange={(event) => setUsername(event.target.value)}
              />
            </FormField>
          </div>
          {ownStaff ? null : (
            <FormField label="Vai trò" htmlFor={`${id}-role`} help={chosenRole?.description}>
              <select
                id={`${id}-role`}
                className={INPUT}
                value={role}
                onChange={(event) => setRole(event.target.value as UserRole)}
              >
                {USER_ROLE_OPTIONS.map((option) => (
                  <option key={option.value} value={option.value}>
                    {option.label}
                  </option>
                ))}
              </select>
            </FormField>
          )}
          {!inStores && role !== "admin" ? (
            <FormField label="Phạm vi">
              <Segmented
                label="Phạm vi"
                className="w-fit"
                options={[
                  { value: "all", label: "Toàn chuỗi" },
                  { value: "some", label: "Một số cơ sở" },
                ]}
                value={everywhere ? "all" : "some"}
                onChange={(value) => setEverywhere(value === "all")}
              />
            </FormField>
          ) : null}
          {needsPlace && !(ownStaff && places.length === 1) ? (
            <FormField label="Cơ sở">
              <PlaceChoice places={places} chosen={chosen} onChange={setChosen} single={ownStaff} />
            </FormField>
          ) : null}
          <FormField label="Mật khẩu tạm" htmlFor={`${id}-password`} help="Từ 12 ký tự trở lên">
            <div className="flex gap-2">
              <input
                id={`${id}-password`}
                className={INPUT}
                autoComplete="off"
                spellCheck={false}
                maxLength={128}
                value={password}
                onChange={(event) => setPassword(event.target.value)}
              />
              <Button
                variant="outline"
                size="icon"
                className="h-10 w-10 shrink-0"
                aria-label="Tạo mật khẩu khác"
                title="Tạo mật khẩu khác"
                onClick={() => setPassword(generateTemporaryPassword())}
              >
                <RefreshCw className="h-4 w-4" aria-hidden="true" />
              </Button>
            </div>
          </FormField>
          <FormError>{error}</FormError>
        </form>
      )}
    </Dialog>
  );
}

/** One account: name, role, stores, and the actions that take effect at once. */
export function EditAccountDialog({
  account,
  places,
  ownStaff,
  isSelf,
  onClose,
  onChanged,
  onDeleted,
}: {
  account: AuthUserSummary;
  places: readonly PlaceOption[];
  ownStaff: boolean;
  isSelf: boolean;
  onClose: () => void;
  onChanged: () => void;
  onDeleted: () => void;
}) {
  const id = useId();
  const [name, setName] = useState(account.display_name);
  const [role, setRole] = useState<UserRole>(account.role);
  const [everywhere, setEverywhere] = useState(account.location_access_mode === "ALL_LOCATIONS");
  const [chosen, setChosen] = useState(account.assigned_locations.map((place) => place.location_id));
  const [active, setActive] = useState(account.is_active);
  const [asking, setAsking] = useState<"lock" | "delete" | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const [notice, setNotice] = useState<Notice | null>(null);
  const [recovery, setRecovery] = useState<{ code: string; until: string } | null>(null);

  const inStores = isBranchScopedRole(role);
  const needsPlace = inStores || (role !== "admin" && !everywhere);
  const reach = (value: UserRole, all: boolean, ids: readonly string[]) =>
    JSON.stringify([value, value === "admin" || (all && !isBranchScopedRole(value)) ? "all" : [...ids].sort()]);
  const reachChanged =
    reach(role, everywhere, chosen) !==
    reach(
      account.role,
      account.location_access_mode === "ALL_LOCATIONS",
      account.assigned_locations.map((place) => place.location_id),
    );
  const changed = reachChanged || name.trim() !== account.display_name;
  const ready = changed && name.trim() !== "" && (!needsPlace || chosen.length > 0);

  const run = async (key: string, work: () => Promise<string | null>, failed: string) => {
    if (busy) return;
    setBusy(key);
    setNotice(null);
    try {
      const done = await work();
      if (done) setNotice({ good: true, text: done });
      onChanged();
    } catch (reason) {
      setNotice({ good: false, text: formatUserFacingError(reason, failed) });
    } finally {
      setBusy(null);
    }
  };

  const save = () =>
    run(
      "save",
      async () => {
        if (ownStaff) {
          await updateBranchStaff(account.id, {
            display_name: name.trim(),
            ...(reachChanged ? { location_id: chosen[0] } : {}),
          });
        } else {
          await updateMemberUser(account.id, {
            display_name: name.trim(),
            ...(reachChanged
              ? {
                  role,
                  location_access_mode: needsPlace ? "SCOPED" : "ALL_LOCATIONS",
                  location_ids: needsPlace ? chosen : [],
                }
              : {}),
          });
        }
        onClose();
        return null;
      },
      "Chưa lưu được tài khoản. Vui lòng thử lại.",
    );

  const setLocked = (locked: boolean) =>
    run(
      "lock",
      async () => {
        const change = { is_active: !locked };
        await (ownStaff ? updateBranchStaff(account.id, change) : updateMemberUser(account.id, change));
        setActive(!locked);
        setAsking(null);
        return locked ? "Đã khóa tài khoản." : "Đã mở khóa tài khoản.";
      },
      "Chưa đổi được trạng thái tài khoản. Vui lòng thử lại.",
    );

  const remove = () =>
    run(
      "delete",
      async () => {
        await deleteMemberUser(account.id);
        onDeleted();
        onClose();
        return null;
      },
      "Chưa xóa được tài khoản. Vui lòng thử lại.",
    );

  const signOut = () =>
    run(
      "signout",
      async () => {
        await (ownStaff
          ? updateBranchStaff(account.id, { revoke_sessions: true })
          : revokeUserSessions(account.id));
        return "Đã đăng xuất tài khoản khỏi mọi thiết bị.";
      },
      "Chưa đăng xuất được tài khoản. Vui lòng thử lại.",
    );

  const giveCode = () =>
    run(
      "code",
      async () => {
        const result = await issueAdminRecoveryHandoff(account.id);
        setRecovery({ code: result.one_time_recovery_code, until: result.expires_at });
        return null;
      },
      "Chưa cấp được mã khôi phục. Vui lòng thử lại.",
    );

  return (
    <Dialog
      title={recovery ? "Mã khôi phục" : account.display_name}
      subtitle={recovery ? undefined : account.username}
      onClose={onClose}
      testId="edit-account"
      footer={
        <div className="flex justify-end gap-2">
          {recovery ? (
            <Button onClick={onClose}>Xong</Button>
          ) : (
            <>
              <Button variant="outline" onClick={onClose}>
                Đóng
              </Button>
              <Button
                disabled={!ready || busy !== null}
                onClick={() => void save()}
                data-testid="edit-account-save"
              >
                {busy === "save" ? <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" /> : null}
                Lưu thay đổi
              </Button>
            </>
          )}
        </div>
      }
    >
      {recovery ? (
        <OnceOnly
          username={account.username}
          label="Mã khôi phục"
          secret={recovery.code}
          note={`Mã chỉ hiện một lần và dùng được đến ${formatDateTimeVi(recovery.until)}. Người dùng chọn “Quên mật khẩu” ở trang đăng nhập để đặt mật khẩu mới.`}
        />
      ) : (
        <div className="space-y-4">
          <FormField label="Họ tên" htmlFor={`${id}-name`}>
            <input
              id={`${id}-name`}
              className={INPUT}
              maxLength={120}
              value={name}
              onChange={(event) => setName(event.target.value)}
            />
          </FormField>
          {ownStaff ? null : (
            <FormField
              label="Vai trò"
              htmlFor={`${id}-role`}
              help={USER_ROLE_OPTIONS.find((option) => option.value === role)?.description}
            >
              <select
                id={`${id}-role`}
                className={INPUT}
                value={role}
                disabled={isSelf}
                onChange={(event) => setRole(event.target.value as UserRole)}
              >
                {USER_ROLE_OPTIONS.map((option) => (
                  <option key={option.value} value={option.value}>
                    {option.label}
                  </option>
                ))}
              </select>
            </FormField>
          )}
          {!inStores && role !== "admin" ? (
            <FormField label="Phạm vi">
              <Segmented
                label="Phạm vi"
                className="w-fit"
                options={[
                  { value: "all", label: "Toàn chuỗi" },
                  { value: "some", label: "Một số cơ sở" },
                ]}
                value={everywhere ? "all" : "some"}
                onChange={(value) => setEverywhere(value === "all")}
              />
            </FormField>
          ) : null}
          {needsPlace && !(ownStaff && places.length === 1) ? (
            <FormField label="Cơ sở">
              <PlaceChoice places={places} chosen={chosen} onChange={setChosen} single={ownStaff} />
            </FormField>
          ) : null}
          {reachChanged && !isSelf ? (
            <p className="rounded-lg bg-warning-bg px-3 py-2.5 text-sm text-warning-text">
              Khi lưu, tài khoản sẽ được đăng xuất để nhận quyền mới.
            </p>
          ) : null}

          {isSelf ? null : (
            <div className="space-y-2 border-t border-border pt-4">
              <p className="text-sm text-text-secondary">
                {active ? "Đang hoạt động" : "Đã khóa"}
                {" · "}
                {formatNumberVi(account.active_sessions_count)} thiết bị đang đăng nhập
              </p>
              <div className="flex flex-wrap gap-2">
                <Button
                  variant="outline"
                  disabled={busy !== null || account.active_sessions_count === 0}
                  onClick={() => void signOut()}
                >
                  <LogOut className="h-4 w-4" aria-hidden="true" />
                  Đăng xuất mọi thiết bị
                </Button>
                {ownStaff ? null : (
                  <Button
                    variant="outline"
                    disabled={busy !== null || !active}
                    onClick={() => void giveCode()}
                    data-testid="edit-account-recovery"
                  >
                    <KeyRound className="h-4 w-4" aria-hidden="true" />
                    Cấp mã khôi phục
                  </Button>
                )}
                {!active ? (
                  <Button variant="outline" disabled={busy !== null} onClick={() => void setLocked(false)}>
                    <Unlock className="h-4 w-4" aria-hidden="true" />
                    Mở khóa
                  </Button>
                ) : asking === "lock" ? null : (
                  <Button
                    variant="outline"
                    disabled={busy !== null}
                    className="text-danger-text"
                    onClick={() => setAsking("lock")}
                    data-testid="edit-account-lock"
                  >
                    <Lock className="h-4 w-4" aria-hidden="true" />
                    Khóa tài khoản
                  </Button>
                )}
                {ownStaff || asking === "delete" ? null : (
                  <Button
                    variant="outline"
                    disabled={busy !== null}
                    className="text-danger-text"
                    onClick={() => setAsking("delete")}
                    data-testid="edit-account-delete"
                  >
                    <Trash2 className="h-4 w-4" aria-hidden="true" />
                    Xóa tài khoản
                  </Button>
                )}
              </div>
              {asking ? (
                <div className="flex flex-wrap items-center justify-between gap-3 rounded-lg bg-danger-bg px-3 py-2.5 text-sm text-danger-text">
                  <p className="min-w-0 flex-1 basis-56">
                    {asking === "lock"
                      ? `Khóa ${account.username}? Người này sẽ bị đăng xuất ngay.`
                      : `Xóa ${account.username}? Không khôi phục được. Đơn hàng, phiếu và tin nhắn người này đã tạo vẫn giữ nguyên.`}
                  </p>
                  <span className="flex gap-2">
                    <Button size="sm" variant="outline" disabled={busy !== null} onClick={() => setAsking(null)}>
                      Không
                    </Button>
                    <Button
                      size="sm"
                      variant="danger"
                      disabled={busy !== null}
                      onClick={() => void (asking === "lock" ? setLocked(true) : remove())}
                      data-testid={`edit-account-${asking}-confirm`}
                    >
                      {asking === "lock" ? "Khóa" : "Xóa"}
                    </Button>
                  </span>
                </div>
              ) : null}
            </div>
          )}
          <FormNotice notice={notice} />
        </div>
      )}
    </Dialog>
  );
}
