"use client";

import { useRef, useState, type ChangeEvent, type FormEvent } from "react";
import {
  AlertTriangle,
  Camera,
  CheckCircle2,
  Loader2,
  Save,
  Trash2,
} from "lucide-react";
import { dispatchAccountProfileUpdated } from "@/components/account/account-profile-sync";
import { UserAvatar } from "@/components/account/user-avatar";
import { validateEmailInputVi } from "@/components/settings/identity-helpers";
import {
  getRoleBadgeVariant,
  getRoleLabel,
} from "@/components/settings/user-role-helpers";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import {
  ApiClientError,
  deleteIdentitySelfAvatar,
  updateIdentitySelfProfile,
  uploadIdentitySelfAvatar,
} from "@/lib/api/client";
import { formatDateTimeVi } from "@/lib/formatters/retail";
import { formatUserFacingError } from "@/lib/plain-language";
import type { AuthUserPublic } from "@/types/auth";
import type { IdentityUserProfilePublic } from "@/types/identity";

const MAX_AVATAR_BYTES = 2 * 1024 * 1024;
const ALLOWED_AVATAR_MIMES = new Set(["image/jpeg", "image/png", "image/webp"]);

export interface PersonalProfileCardProps {
  user: AuthUserPublic;
  profile: IdentityUserProfilePublic;
  onProfileSaved?: (updated: IdentityUserProfilePublic) => Promise<void> | void;
}

function mapProfileError(error: unknown, fallback: string): string {
  if (error instanceof ApiClientError) {
    if (error.errorCode === "IDENTITY_EMAIL_TAKEN") {
      return "Địa chỉ thư điện tử này đã được sử dụng cho tài khoản khác.";
    }
    if (error.errorCode === "AVATAR_TOO_LARGE") {
      return "Dung lượng ảnh đại diện không được vượt quá 2 MB.";
    }
    if (
      error.errorCode === "UNSUPPORTED_AVATAR_TYPE" ||
      error.errorCode === "FORBIDDEN_ACTIVE_CONTENT"
    ) {
      return "Ảnh đại diện chỉ hỗ trợ định dạng JPG, PNG hoặc WebP.";
    }
    if (error.errorCode === "CORRUPT_IMAGE") {
      return "Tệp ảnh bị lỗi hoặc không đúng định dạng JPG, PNG, WebP.";
    }
    if (error.errorCode === "VALIDATION_ERROR" && error.details?.[0]) {
      return formatUserFacingError({ message: error.details[0] }, fallback);
    }
  }
  return formatUserFacingError(error, fallback);
}

export function PersonalProfileCard({
  user,
  profile,
  onProfileSaved,
}: PersonalProfileCardProps) {
  const fileInputRef = useRef<HTMLInputElement | null>(null);
  const profileSyncKey = `${profile.user_id}|${profile.display_name}|${profile.avatar_url ?? ""}|${profile.email ?? ""}|${profile.phone_masked ?? ""}|${profile.department ?? ""}|${profile.job_title ?? ""}|${profile.self_updated_at ?? ""}`;

  const [lastSyncKey, setLastSyncKey] = useState(profileSyncKey);
  const [displayName, setDisplayName] = useState(profile.display_name);
  const [email, setEmail] = useState(profile.email ?? "");
  const [phoneMasked, setPhoneMasked] = useState(profile.phone_masked ?? "");
  const [department, setDepartment] = useState(profile.department ?? "");
  const [jobTitle, setJobTitle] = useState(profile.job_title ?? "");
  const resolvedProfileAvatarUrl =
    "avatar_url" in profile ? (profile.avatar_url ?? null) : (user.avatar_url ?? null);
  const [avatarUrl, setAvatarUrl] = useState<string | null>(
    resolvedProfileAvatarUrl,
  );
  const [updatedAt, setUpdatedAt] = useState<string | null>(
    profile.self_updated_at ?? null,
  );

  if (profileSyncKey !== lastSyncKey) {
    setLastSyncKey(profileSyncKey);
    setDisplayName(profile.display_name);
    setEmail(profile.email ?? "");
    setPhoneMasked(profile.phone_masked ?? "");
    setDepartment(profile.department ?? "");
    setJobTitle(profile.job_title ?? "");
    setAvatarUrl(resolvedProfileAvatarUrl);
    setUpdatedAt(profile.self_updated_at ?? null);
  }

  const [isSavingProfile, setIsSavingProfile] = useState(false);
  const [isUpdatingAvatar, setIsUpdatingAvatar] = useState(false);
  const [errorMessage, setErrorMessage] = useState("");
  const [successMessage, setSuccessMessage] = useState("");

  const branchScopeLabel =
    user.role === "admin" || user.location_access_mode === "ALL_LOCATIONS"
      ? "Toàn bộ chi nhánh"
      : user.assigned_locations && user.assigned_locations.length > 0
        ? user.assigned_locations.map((loc) => loc.location_name).join(", ")
        : "Chưa gán chi nhánh";

  const handleAvatarFileChange = async (
    event: ChangeEvent<HTMLInputElement>,
  ) => {
    const file = event.target.files?.[0];
    event.target.value = "";
    if (!file || isUpdatingAvatar) {
      return;
    }

    setErrorMessage("");
    setSuccessMessage("");

    if (file.size <= 0) {
      setErrorMessage("Tệp ảnh đang trống. Vui lòng chọn ảnh khác.");
      return;
    }
    if (file.size > MAX_AVATAR_BYTES) {
      setErrorMessage("Dung lượng ảnh đại diện không được vượt quá 2 MB.");
      return;
    }
    if (file.type && !ALLOWED_AVATAR_MIMES.has(file.type.toLowerCase())) {
      setErrorMessage("Ảnh đại diện chỉ hỗ trợ định dạng JPG, PNG hoặc WebP.");
      return;
    }

    setIsUpdatingAvatar(true);
    try {
      const updated = await uploadIdentitySelfAvatar(file);
      const nextAvatar = updated.avatar_url ?? null;
      setAvatarUrl(nextAvatar);
      setUpdatedAt(updated.self_updated_at ?? null);
      setSuccessMessage("Đã cập nhật ảnh đại diện thành công.");
      dispatchAccountProfileUpdated({
        userId: user.id,
        display_name: updated.display_name,
        avatar_url: nextAvatar,
      });
      await onProfileSaved?.(updated);
    } catch (error) {
      setErrorMessage(
        mapProfileError(error, "Không thể cập nhật ảnh đại diện lúc này."),
      );
    } finally {
      setIsUpdatingAvatar(false);
    }
  };

  const handleDeleteAvatar = async () => {
    if (!avatarUrl || isUpdatingAvatar) {
      return;
    }
    setIsUpdatingAvatar(true);
    setErrorMessage("");
    setSuccessMessage("");
    try {
      const updated = await deleteIdentitySelfAvatar();
      setAvatarUrl(null);
      setUpdatedAt(updated.self_updated_at ?? null);
      setSuccessMessage("Đã gỡ ảnh đại diện.");
      dispatchAccountProfileUpdated({
        userId: user.id,
        display_name: updated.display_name,
        avatar_url: null,
      });
      await onProfileSaved?.(updated);
    } catch (error) {
      setErrorMessage(
        mapProfileError(error, "Không thể gỡ ảnh đại diện lúc này."),
      );
    } finally {
      setIsUpdatingAvatar(false);
    }
  };

  const handleSaveProfile = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (isSavingProfile || isUpdatingAvatar) {
      return;
    }

    const cleanedName = displayName.trim().replace(/\s+/g, " ");
    if (!cleanedName || cleanedName.length > 120) {
      setErrorMessage("Tên hiển thị phải có từ 1 đến 120 ký tự.");
      setSuccessMessage("");
      return;
    }

    const emailErr = validateEmailInputVi(email);
    if (emailErr) {
      setErrorMessage(emailErr);
      setSuccessMessage("");
      return;
    }

    if (phoneMasked.trim().length > 32) {
      setErrorMessage("Số điện thoại liên hệ không vượt quá 32 ký tự.");
      setSuccessMessage("");
      return;
    }
    if (department.trim().length > 80) {
      setErrorMessage("Phòng ban không vượt quá 80 ký tự.");
      setSuccessMessage("");
      return;
    }
    if (jobTitle.trim().length > 80) {
      setErrorMessage("Chức danh không vượt quá 80 ký tự.");
      setSuccessMessage("");
      return;
    }

    setIsSavingProfile(true);
    setErrorMessage("");
    setSuccessMessage("");
    try {
      const updated = await updateIdentitySelfProfile({
        display_name: cleanedName,
        email: email.trim() ? email.trim() : null,
        phone_masked: phoneMasked.trim() ? phoneMasked.trim() : null,
        department: department.trim() ? department.trim() : null,
        job_title: jobTitle.trim() ? jobTitle.trim() : null,
      });
      setDisplayName(updated.display_name);
      setEmail(updated.email ?? "");
      setPhoneMasked(updated.phone_masked ?? "");
      setDepartment(updated.department ?? "");
      setJobTitle(updated.job_title ?? "");
      setAvatarUrl(updated.avatar_url ?? null);
      setUpdatedAt(updated.self_updated_at ?? null);
      setSuccessMessage("Đã lưu thông tin cá nhân thành công.");
      dispatchAccountProfileUpdated({
        userId: user.id,
        display_name: updated.display_name,
        avatar_url: updated.avatar_url ?? null,
      });
      await onProfileSaved?.(updated);
    } catch (error) {
      setErrorMessage(
        mapProfileError(error, "Không thể cập nhật thông tin cá nhân."),
      );
    } finally {
      setIsSavingProfile(false);
    }
  };

  return (
    <Card>
      <CardHeader className="pb-4">
        <CardTitle>Thông tin cá nhân</CardTitle>
        <p className="text-xs text-text-secondary">
          Cập nhật ảnh đại diện, tên hiển thị và thông tin liên hệ của bạn.
        </p>
      </CardHeader>
      <CardContent className="space-y-5">
        {errorMessage ? (
          <div
            role="alert"
            data-testid="account-profile-error"
            className="flex items-start gap-2 rounded-xl border border-danger-border bg-danger-bg px-3.5 py-2.5 text-xs text-danger-text"
          >
            <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
            <span>{errorMessage}</span>
          </div>
        ) : null}

        {successMessage ? (
          <div
            role="status"
            data-testid="self-profile-saved-banner"
            className="flex items-start gap-2 rounded-xl border border-success-border bg-success-bg px-3.5 py-2.5 text-xs text-success-text"
          >
            <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
            <span>{successMessage}</span>
          </div>
        ) : null}

        {/* Avatar Section */}
        <div className="flex flex-col gap-4 rounded-xl border border-border bg-neutral/60 p-4 sm:flex-row sm:items-center sm:justify-between">
          <div className="flex items-center gap-3.5">
            <UserAvatar
              displayName={displayName || profile.display_name}
              username={profile.username}
              avatarUrl={avatarUrl}
              size="lg"
              tone="light"
            />
            <div className="min-w-0 space-y-1">
              <p className="truncate text-sm font-semibold text-on-surface">
                {displayName || profile.display_name}
              </p>
              <p className="text-xs text-text-muted">
                Ảnh JPG, PNG hoặc WebP, dung lượng tối đa 2 MB.
              </p>
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <input
              ref={fileInputRef}
              type="file"
              accept="image/jpeg,image/png,image/webp"
              onChange={(e) => void handleAvatarFileChange(e)}
              className="sr-only"
              data-testid="account-avatar-input"
              aria-label="Chọn ảnh đại diện"
            />
            <Button
              type="button"
              variant="outline"
              size="sm"
              disabled={isUpdatingAvatar || isSavingProfile}
              data-testid="account-avatar-upload-btn"
              onClick={() => fileInputRef.current?.click()}
            >
              {isUpdatingAvatar ? (
                <Loader2 className="h-3.5 w-3.5 animate-spin" aria-hidden="true" />
              ) : (
                <Camera className="h-3.5 w-3.5" aria-hidden="true" />
              )}
              <span>{avatarUrl ? "Đổi ảnh đại diện" : "Tải ảnh đại diện"}</span>
            </Button>

            {avatarUrl ? (
              <Button
                type="button"
                variant="ghost"
                size="sm"
                disabled={isUpdatingAvatar || isSavingProfile}
                data-testid="account-avatar-remove-btn"
                onClick={() => void handleDeleteAvatar()}
                className="text-danger-text hover:bg-danger-bg hover:text-danger-text"
              >
                <Trash2 className="h-3.5 w-3.5" aria-hidden="true" />
                <span>Gỡ ảnh</span>
              </Button>
            ) : null}
          </div>
        </div>

        {/* Read-only identity metadata */}
        <div className="grid grid-cols-1 gap-3 rounded-xl border border-border bg-surface-subtle/50 p-3.5 sm:grid-cols-3">
          <div className="min-w-0 space-y-0.5">
            <p className="text-[11px] font-medium text-text-muted">
              Tên đăng nhập (chỉ đọc)
            </p>
            <p
              data-testid="account-readonly-username"
              className="truncate font-mono text-xs font-semibold text-on-surface"
            >
              @{profile.username}
            </p>
          </div>
          <div className="min-w-0 space-y-0.5">
            <p className="text-[11px] font-medium text-text-muted">
              Vai trò (chỉ đọc)
            </p>
            <div data-testid="account-readonly-role">
              <Badge variant={getRoleBadgeVariant(profile.role)}>
                {getRoleLabel(profile.role)}
              </Badge>
            </div>
          </div>
          <div className="min-w-0 space-y-0.5">
            <p className="text-[11px] font-medium text-text-muted">
              Phạm vi chi nhánh (chỉ đọc)
            </p>
            <p
              title={branchScopeLabel}
              className="truncate text-xs font-medium text-on-surface"
            >
              {branchScopeLabel}
            </p>
          </div>
        </div>

        {/* Editable profile fields */}
        <form
          onSubmit={(e) => void handleSaveProfile(e)}
          className="space-y-4"
          noValidate
        >
          <div className="grid grid-cols-1 gap-3.5 sm:grid-cols-2">
            <div className="space-y-1.5 sm:col-span-2">
              <label
                htmlFor="prof-display"
                className="block text-xs font-semibold text-on-surface"
              >
                Tên hiển thị <span className="text-danger-text">*</span>
              </label>
              <input
                id="prof-display"
                data-testid="self-profile-display-name"
                type="text"
                required
                maxLength={120}
                value={displayName}
                disabled={isSavingProfile || isUpdatingAvatar}
                onChange={(e) => {
                  setDisplayName(e.target.value);
                  if (errorMessage) setErrorMessage("");
                }}
                placeholder="Nhập họ tên hiển thị"
                className="h-10 w-full rounded-lg border border-border-strong bg-surface px-3 text-sm text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary disabled:opacity-60"
              />
            </div>

            <div className="space-y-1.5">
              <label
                htmlFor="prof-email"
                className="block text-xs font-semibold text-on-surface"
              >
                Thư điện tử công việc
              </label>
              <input
                id="prof-email"
                data-testid="self-profile-email"
                type="email"
                maxLength={160}
                value={email}
                disabled={isSavingProfile || isUpdatingAvatar}
                onChange={(e) => {
                  setEmail(e.target.value);
                  if (errorMessage) setErrorMessage("");
                }}
                placeholder="ten@congty.vn"
                className="h-10 w-full rounded-lg border border-border-strong bg-surface px-3 text-sm text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary disabled:opacity-60"
              />
            </div>

            <div className="space-y-1.5">
              <label
                htmlFor="prof-phone"
                className="block text-xs font-semibold text-on-surface"
              >
                Số điện thoại liên hệ
              </label>
              <input
                id="prof-phone"
                data-testid="self-profile-phone"
                type="text"
                maxLength={32}
                value={phoneMasked}
                disabled={isSavingProfile || isUpdatingAvatar}
                onChange={(e) => setPhoneMasked(e.target.value)}
                placeholder="0901 234 567"
                className="h-10 w-full rounded-lg border border-border-strong bg-surface px-3 text-sm text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary disabled:opacity-60"
              />
            </div>

            <div className="space-y-1.5">
              <label
                htmlFor="prof-dept"
                className="block text-xs font-semibold text-on-surface"
              >
                Phòng ban
              </label>
              <input
                id="prof-dept"
                data-testid="self-profile-dept"
                type="text"
                maxLength={80}
                value={department}
                disabled={isSavingProfile || isUpdatingAvatar}
                onChange={(e) => setDepartment(e.target.value)}
                placeholder="Kinh doanh / Vận hành"
                className="h-10 w-full rounded-lg border border-border-strong bg-surface px-3 text-sm text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary disabled:opacity-60"
              />
            </div>

            <div className="space-y-1.5">
              <label
                htmlFor="prof-title"
                className="block text-xs font-semibold text-on-surface"
              >
                Chức danh
              </label>
              <input
                id="prof-title"
                data-testid="self-profile-job-title"
                type="text"
                maxLength={80}
                value={jobTitle}
                disabled={isSavingProfile || isUpdatingAvatar}
                onChange={(e) => setJobTitle(e.target.value)}
                placeholder="Quản lý cửa hàng"
                className="h-10 w-full rounded-lg border border-border-strong bg-surface px-3 text-sm text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary disabled:opacity-60"
              />
            </div>
          </div>

          <div className="flex flex-wrap items-center justify-between gap-2 border-t border-border pt-3">
            <span className="text-[11px] text-text-muted tabular-nums">
              {updatedAt
                ? `Cập nhật gần nhất: ${formatDateTimeVi(updatedAt)}`
                : "Chưa chỉnh sửa hồ sơ lần nào"}
            </span>
            <Button
              type="submit"
              variant="primary"
              size="sm"
              disabled={isSavingProfile || isUpdatingAvatar}
              data-testid="save-self-profile-btn"
            >
              {isSavingProfile ? (
                <Loader2 className="h-3.5 w-3.5 animate-spin" aria-hidden="true" />
              ) : (
                <Save className="h-3.5 w-3.5" aria-hidden="true" />
              )}
              <span>{isSavingProfile ? "Đang lưu..." : "Lưu thay đổi"}</span>
            </Button>
          </div>
        </form>
      </CardContent>
    </Card>
  );
}
