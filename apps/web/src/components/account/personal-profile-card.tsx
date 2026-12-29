"use client";

import { useRef, useState, type ChangeEvent } from "react";
import { Camera, Loader2, Trash2 } from "lucide-react";
import { dispatchAccountProfileUpdated } from "@/components/account/account-profile-sync";
import { UserAvatar } from "@/components/account/user-avatar";
import { Panel } from "@/components/charts/chart-parts";
import { validateEmailInputVi } from "@/components/settings/identity-helpers";
import { getRoleBadgeVariant, getRoleLabel } from "@/components/settings/user-role-helpers";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { FormField, INPUT } from "@/components/ui/form-field";
import { FormNotice, type Notice } from "@/components/ui/form-notice";
import {
  ApiClientError,
  deleteIdentitySelfAvatar,
  updateIdentitySelfProfile,
  uploadIdentitySelfAvatar,
} from "@/lib/api/client";
import { formatUserFacingError } from "@/lib/plain-language";
import { cn } from "@/lib/utils";
import type { AuthUserPublic } from "@/types/auth";
import type { IdentityUserProfilePublic } from "@/types/identity";

const MAX_AVATAR_BYTES = 2 * 1024 * 1024;
const AVATAR_TYPES = new Set(["image/jpeg", "image/png", "image/webp"]);
const TOO_LARGE = "Ảnh đại diện không được vượt quá 2 MB.";
const WRONG_TYPE = "Ảnh đại diện cần là tệp JPG, PNG hoặc WebP.";

function describeProblem(error: unknown, fallback: string): string {
  if (error instanceof ApiClientError) {
    if (error.errorCode === "IDENTITY_EMAIL_TAKEN") {
      return "Email này đã được dùng cho tài khoản khác.";
    }
    if (error.errorCode === "AVATAR_TOO_LARGE") return TOO_LARGE;
    if (
      error.errorCode === "UNSUPPORTED_AVATAR_TYPE" ||
      error.errorCode === "FORBIDDEN_ACTIVE_CONTENT" ||
      error.errorCode === "CORRUPT_IMAGE"
    ) {
      return WRONG_TYPE;
    }
    if (error.errorCode === "VALIDATION_ERROR" && error.details?.[0]) {
      return formatUserFacingError({ message: error.details[0] }, fallback);
    }
  }
  return formatUserFacingError(error, fallback);
}

function describeScope(user: AuthUserPublic): string {
  if (user.role === "admin" || user.location_access_mode === "ALL_LOCATIONS") return "Toàn chuỗi";
  const names = user.assigned_locations?.map((place) => place.location_name) ?? [];
  return names.length > 0 ? names.join(", ") : "Chưa gán cơ sở";
}

export function PersonalProfileCard({
  user,
  profile,
  onProfileSaved,
}: {
  user: AuthUserPublic;
  profile: IdentityUserProfilePublic;
  onProfileSaved?: (updated: IdentityUserProfilePublic) => void;
}) {
  const fileRef = useRef<HTMLInputElement | null>(null);
  const [draft, setDraft] = useState({
    display_name: profile.display_name,
    email: profile.email ?? "",
    phone_masked: profile.phone_masked ?? "",
    department: profile.department ?? "",
    job_title: profile.job_title ?? "",
  });
  const [busy, setBusy] = useState<"save" | "avatar" | null>(null);
  const [notice, setNotice] = useState<Notice | null>(null);
  const avatarUrl = profile.avatar_url ?? null;

  const change = (field: keyof typeof draft) => (event: ChangeEvent<HTMLInputElement>) => {
    const { value } = event.target;
    setDraft((current) => ({ ...current, [field]: value }));
    setNotice(null);
  };

  const run = async (
    kind: "save" | "avatar",
    work: () => Promise<IdentityUserProfilePublic>,
    done: string,
    failed: string,
  ) => {
    if (busy) return;
    setBusy(kind);
    setNotice(null);
    try {
      const updated = await work();
      dispatchAccountProfileUpdated({
        userId: user.id,
        display_name: updated.display_name,
        avatar_url: updated.avatar_url ?? null,
      });
      onProfileSaved?.(updated);
      setNotice({ good: true, text: done });
    } catch (error) {
      setNotice({ good: false, text: describeProblem(error, failed) });
    } finally {
      setBusy(null);
    }
  };

  const chooseAvatar = (event: ChangeEvent<HTMLInputElement>) => {
    const file = event.target.files?.[0];
    event.target.value = "";
    if (!file) return;
    if (file.size === 0 || (file.type && !AVATAR_TYPES.has(file.type.toLowerCase()))) {
      setNotice({ good: false, text: WRONG_TYPE });
      return;
    }
    if (file.size > MAX_AVATAR_BYTES) {
      setNotice({ good: false, text: TOO_LARGE });
      return;
    }
    void run(
      "avatar",
      () => uploadIdentitySelfAvatar(file),
      "Đã đổi ảnh đại diện.",
      "Chưa đổi được ảnh đại diện. Vui lòng thử lại.",
    );
  };

  const save = () => {
    const name = draft.display_name.trim().replace(/\s+/g, " ");
    const problem = name ? validateEmailInputVi(draft.email) : "Vui lòng nhập tên hiển thị.";
    if (problem) {
      setNotice({ good: false, text: problem });
      return;
    }
    void run(
      "save",
      () =>
        updateIdentitySelfProfile({
          display_name: name,
          email: draft.email.trim() || null,
          phone_masked: draft.phone_masked.trim() || null,
          department: draft.department.trim() || null,
          job_title: draft.job_title.trim() || null,
        }),
      "Đã lưu hồ sơ.",
      "Chưa lưu được hồ sơ. Vui lòng thử lại.",
    );
  };

  return (
    <Panel title="Hồ sơ">
      <div className="flex flex-wrap items-center gap-4 border-b border-border pb-4">
        <UserAvatar
          displayName={profile.display_name}
          username={profile.username}
          avatarUrl={avatarUrl}
          size="lg"
          tone="light"
        />
        <div className="min-w-0 flex-1 basis-40 space-y-1">
          <p className="truncate text-base font-semibold text-on-surface">{profile.display_name}</p>
          <div className="flex flex-wrap items-center gap-2 text-sm text-text-secondary">
            <span data-testid="account-readonly-username">{profile.username}</span>
            <span data-testid="account-readonly-role">
              <Badge variant={getRoleBadgeVariant(profile.role)}>{getRoleLabel(profile.role)}</Badge>
            </span>
          </div>
          <p className="text-sm text-text-secondary">{describeScope(user)}</p>
        </div>
        <div className="flex gap-2">
          <input
            ref={fileRef}
            type="file"
            accept="image/jpeg,image/png,image/webp"
            onChange={chooseAvatar}
            className="sr-only"
            tabIndex={-1}
            data-testid="account-avatar-input"
            aria-label="Chọn ảnh đại diện"
          />
          <Button
            variant="outline"
            disabled={busy !== null}
            data-testid="account-avatar-upload-btn"
            onClick={() => fileRef.current?.click()}
          >
            {busy === "avatar" ? (
              <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
            ) : (
              <Camera className="h-4 w-4" aria-hidden="true" />
            )}
            Đổi ảnh
          </Button>
          {avatarUrl ? (
            <Button
              variant="ghost"
              size="icon"
              aria-label="Gỡ ảnh đại diện"
              title="Gỡ ảnh đại diện"
              disabled={busy !== null}
              data-testid="account-avatar-remove-btn"
              onClick={() =>
                void run(
                  "avatar",
                  () => deleteIdentitySelfAvatar(),
                  "Đã gỡ ảnh đại diện.",
                  "Chưa gỡ được ảnh đại diện. Vui lòng thử lại.",
                )
              }
            >
              <Trash2 className="h-4 w-4" aria-hidden="true" />
            </Button>
          ) : null}
        </div>
      </div>

      <form
        noValidate
        className="mt-4 space-y-4"
        onSubmit={(event) => {
          event.preventDefault();
          save();
        }}
      >
        <div className="grid gap-4 sm:grid-cols-2">
          <FormField label="Tên hiển thị" htmlFor="prof-display" className="sm:col-span-2">
            <input
              id="prof-display"
              data-testid="self-profile-display-name"
              autoComplete="name"
              className={INPUT}
              maxLength={120}
              value={draft.display_name}
              onChange={change("display_name")}
            />
          </FormField>
          <FormField label="Email" htmlFor="prof-email">
            <input
              id="prof-email"
              type="email"
              data-testid="self-profile-email"
              autoComplete="email"
              className={INPUT}
              maxLength={160}
              value={draft.email}
              onChange={change("email")}
            />
          </FormField>
          <FormField label="Số điện thoại" htmlFor="prof-phone">
            <input
              id="prof-phone"
              type="tel"
              data-testid="self-profile-phone"
              autoComplete="tel"
              className={cn(INPUT, "tabular-nums")}
              maxLength={32}
              value={draft.phone_masked}
              onChange={change("phone_masked")}
            />
          </FormField>
          <FormField label="Phòng ban" htmlFor="prof-dept">
            <input
              id="prof-dept"
              data-testid="self-profile-dept"
              className={INPUT}
              maxLength={80}
              value={draft.department}
              onChange={change("department")}
            />
          </FormField>
          <FormField label="Chức danh" htmlFor="prof-title">
            <input
              id="prof-title"
              data-testid="self-profile-job-title"
              autoComplete="organization-title"
              className={INPUT}
              maxLength={80}
              value={draft.job_title}
              onChange={change("job_title")}
            />
          </FormField>
        </div>
        <FormNotice
          notice={notice}
          testId={notice?.good ? "self-profile-saved-banner" : "account-profile-error"}
        />
        <div className="flex justify-end">
          <Button type="submit" disabled={busy !== null} data-testid="save-self-profile-btn">
            {busy === "save" ? <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" /> : null}
            Lưu hồ sơ
          </Button>
        </div>
      </form>
    </Panel>
  );
}
