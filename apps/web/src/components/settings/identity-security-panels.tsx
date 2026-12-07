"use client";

import { useState, type FormEvent } from "react";
import {
  AlertTriangle,
  CheckCircle2,
  ChevronDown,
  KeyRound,
  Link2,
  Loader2,
  Lock,
  Save,
  ShieldAlert,
  ShieldCheck,
  Unlink,
  UserCheck,
} from "lucide-react";
import {
  getAbacActionLabelVi,
  getAbacDomainLabelVi,
  getAbacEffectMetaVi,
  getAccessRequestTypeLabelVi,
  getAccessStatusMetaVi,
  getRecoveryModeLabelVi,
  getSelfRegModeLabelVi,
  validateEmailInputVi,
} from "@/components/settings/identity-helpers";
import { getRoleLabel, USER_ROLE_OPTIONS } from "@/components/settings/user-role-helpers";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import {
  adminCreateSsoLink,
  confirmMfaEnrollment,
  createAbacPolicy,
  createAccessRequest,
  decideAccessRequest,
  decideRegistrationRequest,
  disableMfa,
  evaluateAbacPolicyTest,
  revokeAccessRequest,
  startMfaEnrollment,
  unlinkSsoProvider,
  updateAbacPolicy,
  updateIdentitySecurityPolicy,
  updateIdentitySelfProfile,
  upsertOidcProviderConfig,
} from "@/lib/api/client";
import { formatDateTimeVi, formatNumberVi } from "@/lib/formatters/retail";
import { formatUserFacingError } from "@/lib/plain-language";
import type { AuthUserPublic, UserRole } from "@/types/auth";
import type {
  AbacActionScope,
  AbacDomain,
  AbacEffect,
  AbacEvaluateResponse,
  AccessRequestType,
  IdentityAdminWorkspaceResponse,
  IdentityMeWorkspaceResponse,
  MfaEnrollStartResponse,
  OidcProviderKey,
  RecoveryMode,
  SafeRegistrableRole,
  SelfRegistrationMode,
} from "@/types/identity";

export function SelfProfileAndMfaPanel({
  workspace,
  onReload,
}: {
  workspace: IdentityMeWorkspaceResponse;
  onReload: () => Promise<void>;
}) {
  const { profile, mfa, sso_links } = workspace;

  const [displayName, setDisplayName] = useState(profile.display_name);
  const [email, setEmail] = useState(profile.email ?? "");
  const [phoneMasked, setPhoneMasked] = useState(profile.phone_masked ?? "");
  const [department, setDepartment] = useState(profile.department ?? "");
  const [jobTitle, setJobTitle] = useState(profile.job_title ?? "");
  const [locale, setLocale] = useState<"vi-VN" | "en-US">(
    profile.preferred_locale === "en-US" ? "en-US" : "vi-VN",
  );
  const [timezoneVal, setTimezoneVal] = useState(profile.preferred_timezone);
  const [profileBusy, setProfileBusy] = useState(false);
  const [profileErr, setProfileErr] = useState("");
  const [profileOk, setProfileOk] = useState("");

  // MFA setup & disable
  const [mfaSetup, setMfaSetup] = useState<MfaEnrollStartResponse | null>(null);
  const [mfaVerifyCode, setMfaVerifyCode] = useState("");
  const [mfaLabel, setMfaLabel] = useState(mfa.factor_label || "Ứng dụng xác thực");
  const [backupCodesOnce, setBackupCodesOnce] = useState<string[] | null>(null);
  const [mfaDisPw, setMfaDisPw] = useState("");
  const [mfaDisCode, setMfaDisCode] = useState("");
  const [mfaBusy, setMfaBusy] = useState(false);
  const [mfaErr, setMfaErr] = useState("");
  const [mfaOk, setMfaOk] = useState("");

  const handleSaveProfile = async (e: FormEvent) => {
    e.preventDefault();
    const emailErr = validateEmailInputVi(email);
    if (emailErr) {
      setProfileErr(emailErr);
      return;
    }
    setProfileBusy(true);
    setProfileErr("");
    setProfileOk("");
    try {
      await updateIdentitySelfProfile({
        display_name: displayName.trim() || undefined,
        email: email.trim() || undefined,
        phone_masked: phoneMasked.trim() || undefined,
        department: department.trim() || undefined,
        job_title: jobTitle.trim() || undefined,
        preferred_locale: locale,
        preferred_timezone: timezoneVal.trim() || "Asia/Ho_Chi_Minh",
      });
      setProfileOk("Đã cập nhật hồ sơ cá nhân thành công.");
      await onReload();
    } catch (err) {
      setProfileErr(formatUserFacingError(err, "Không thể cập nhật hồ sơ cá nhân."));
    } finally {
      setProfileBusy(false);
    }
  };

  const handleStartMfa = async () => {
    setMfaBusy(true);
    setMfaErr("");
    setMfaOk("");
    try {
      const res = await startMfaEnrollment();
      setMfaSetup(res);
      setMfaVerifyCode("");
    } catch (err) {
      setMfaErr(formatUserFacingError(err, "Không thể khởi tạo xác thực hai bước."));
    } finally {
      setMfaBusy(false);
    }
  };

  const handleConfirmMfa = async (e: FormEvent) => {
    e.preventDefault();
    setMfaBusy(true);
    setMfaErr("");
    try {
      const res = await confirmMfaEnrollment({
        code: mfaVerifyCode.trim(),
        factor_label: mfaLabel.trim() || "Ứng dụng xác thực",
      });
      setMfaSetup(null);
      setMfaVerifyCode("");
      setBackupCodesOnce(res.recovery_codes_once);
      setMfaOk(res.notice_vi);
      await onReload();
    } catch (err) {
      setMfaErr(formatUserFacingError(err, "Mã 6 chữ số không đúng hoặc đã hết hạn."));
    } finally {
      setMfaBusy(false);
    }
  };

  const handleDisableMfa = async (e: FormEvent) => {
    e.preventDefault();
    setMfaBusy(true);
    setMfaErr("");
    setMfaOk("");
    try {
      const res = await disableMfa({
        current_password: mfaDisPw,
        code: mfaDisCode.trim(),
      });
      setMfaDisPw("");
      setMfaDisCode("");
      setBackupCodesOnce(null);
      setMfaOk(res.message_vi);
      await onReload();
    } catch (err) {
      setMfaErr(formatUserFacingError(err, "Không thể tắt xác thực hai bước lúc này."));
    } finally {
      setMfaBusy(false);
    }
  };

  const handleUnlinkSso = async (providerKey: OidcProviderKey) => {
    setMfaBusy(true);
    setMfaErr("");
    try {
      await unlinkSsoProvider(providerKey);
      setMfaOk("Đã gỡ liên kết đăng nhập ngoài.");
      await onReload();
    } catch (err) {
      setMfaErr(formatUserFacingError(err, "Không thể gỡ liên kết đăng nhập ngoài."));
    } finally {
      setMfaBusy(false);
    }
  };

  return (
    <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
      {/* Self-editable Profile Card */}
      <Card className="lg:col-span-6">
        <CardHeader>
          <CardTitle>Hồ sơ liên hệ &amp; Tùy chọn hiển thị</CardTitle>
          <p className="text-xs text-text-secondary">
            Cập nhật thông tin liên hệ, ngôn ngữ và múi giờ hiển thị của bạn. Vai trò và phạm vi truy cập được bảo vệ bởi quản trị viên.
          </p>
        </CardHeader>
        <CardContent>
          <form onSubmit={(e) => void handleSaveProfile(e)} className="space-y-3.5" noValidate>
            {profileErr ? (
              <div
                role="alert"
                className="flex items-start gap-2 rounded-xl border border-danger-border bg-danger-bg px-3.5 py-2.5 text-xs text-danger-text"
              >
                <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
                <span>{profileErr}</span>
              </div>
            ) : null}
            {profileOk ? (
              <div
                role="status"
                data-testid="self-profile-saved-banner"
                className="flex items-start gap-2 rounded-xl border border-success-border bg-success-bg px-3.5 py-2.5 text-xs text-success-text"
              >
                <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
                <span>{profileOk}</span>
              </div>
            ) : null}

            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
              <div className="space-y-1">
                <label htmlFor="prof-display" className="block text-xs font-semibold text-on-surface">
                  Tên hiển thị
                </label>
                <input
                  id="prof-display"
                  data-testid="self-profile-display-name"
                  type="text"
                  value={displayName}
                  disabled={profileBusy}
                  onChange={(e) => setDisplayName(e.target.value)}
                  className="h-9 w-full rounded-lg border border-border-strong bg-surface px-3 text-xs text-on-surface"
                />
              </div>
              <div className="space-y-1">
                <label htmlFor="prof-email" className="block text-xs font-semibold text-on-surface">
                  Thư điện tử công việc
                </label>
                <input
                  id="prof-email"
                  data-testid="self-profile-email"
                  type="email"
                  value={email}
                  disabled={profileBusy}
                  onChange={(e) => setEmail(e.target.value)}
                  placeholder="ten@congty.vn"
                  className="h-9 w-full rounded-lg border border-border-strong bg-surface px-3 text-xs text-on-surface"
                />
              </div>
              <div className="space-y-1">
                <label htmlFor="prof-phone" className="block text-xs font-semibold text-on-surface">
                  Số điện thoại (che một phần)
                </label>
                <input
                  id="prof-phone"
                  type="text"
                  value={phoneMasked}
                  disabled={profileBusy}
                  onChange={(e) => setPhoneMasked(e.target.value)}
                  placeholder="090***4567"
                  className="h-9 w-full rounded-lg border border-border-strong bg-surface px-3 text-xs text-on-surface"
                />
              </div>
              <div className="space-y-1">
                <label htmlFor="prof-dept" className="block text-xs font-semibold text-on-surface">
                  Phòng ban
                </label>
                <input
                  id="prof-dept"
                  data-testid="self-profile-dept"
                  type="text"
                  value={department}
                  disabled={profileBusy}
                  onChange={(e) => setDepartment(e.target.value)}
                  placeholder="Kinh doanh / Vận hành"
                  className="h-9 w-full rounded-lg border border-border-strong bg-surface px-3 text-xs text-on-surface"
                />
              </div>
              <div className="space-y-1">
                <label htmlFor="prof-title" className="block text-xs font-semibold text-on-surface">
                  Chức danh
                </label>
                <input
                  id="prof-title"
                  type="text"
                  value={jobTitle}
                  disabled={profileBusy}
                  onChange={(e) => setJobTitle(e.target.value)}
                  className="h-9 w-full rounded-lg border border-border-strong bg-surface px-3 text-xs text-on-surface"
                />
              </div>
              <div className="space-y-1">
                <label htmlFor="prof-locale" className="block text-xs font-semibold text-on-surface">
                  Ngôn ngữ &amp; Múi giờ
                </label>
                <div className="flex min-w-0 gap-2">
                  <div className="relative w-28 shrink-0">
                    <select
                      id="prof-locale"
                      value={locale}
                      onChange={(e) => setLocale(e.target.value as "vi-VN" | "en-US")}
                      className="h-9 w-full appearance-none rounded-lg border border-border-strong bg-surface pl-2.5 pr-7 text-xs text-on-surface"
                    >
                      <option value="vi-VN">Tiếng Việt</option>
                      <option value="en-US">English</option>
                    </select>
                    <ChevronDown
                      className="pointer-events-none absolute right-2 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-text-muted"
                      aria-hidden="true"
                    />
                  </div>
                  <div className="relative min-w-0 flex-1">
                    <select
                      aria-label="Múi giờ"
                      value={timezoneVal}
                      onChange={(e) => setTimezoneVal(e.target.value)}
                      className="h-9 w-full appearance-none rounded-lg border border-border-strong bg-surface pl-2.5 pr-7 text-xs text-on-surface"
                    >
                      <option value="Asia/Ho_Chi_Minh">Giờ Việt Nam (GMT+7)</option>
                      <option value="Asia/Bangkok">Giờ Đông Dương (GMT+7)</option>
                      <option value="Asia/Singapore">Giờ Singapore (GMT+8)</option>
                      <option value="UTC">Giờ chuẩn quốc tế (UTC)</option>
                      {!["Asia/Ho_Chi_Minh", "Asia/Bangkok", "Asia/Singapore", "UTC"].includes(
                        timezoneVal,
                      ) && timezoneVal ? (
                        <option value={timezoneVal}>{timezoneVal}</option>
                      ) : null}
                    </select>
                    <ChevronDown
                      className="pointer-events-none absolute right-2 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-text-muted"
                      aria-hidden="true"
                    />
                  </div>
                </div>
              </div>
            </div>

            <div className="flex flex-wrap items-center justify-between gap-2 pt-1">
              <span className="text-[11px] text-text-muted tabular-nums">
                {profile.self_updated_at
                  ? `Cập nhật gần nhất: ${formatDateTimeVi(profile.self_updated_at)}`
                  : "Chưa chỉnh sửa hồ sơ lần nào"}
              </span>
              <Button type="submit" variant="primary" size="sm" disabled={profileBusy} data-testid="save-self-profile-btn">
                {profileBusy ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Save className="h-3.5 w-3.5" />}
                <span>Lưu hồ sơ</span>
              </Button>
            </div>
          </form>
        </CardContent>
      </Card>

      {/* MFA Enrollment & External SSO Links */}
      <Card className="lg:col-span-6">
        <CardHeader className="flex flex-row items-start justify-between gap-2">
          <div>
            <CardTitle>Xác thực hai bước &amp; Liên kết đăng nhập</CardTitle>
            <p className="mt-1 text-xs text-text-secondary">
              Bảo vệ tài khoản bằng mã 6 số dùng theo thời gian thực và mã dự phòng một lần.
            </p>
          </div>
          <Badge variant={mfa.is_enabled ? "success" : mfa.required_by_org_policy ? "warning" : "neutral"} data-testid="mfa-status-badge">
            {mfa.is_enabled
              ? "Đã kích hoạt"
              : mfa.required_by_org_policy
                ? "Bắt buộc theo chính sách"
                : "Chưa bật"}
          </Badge>
        </CardHeader>
        <CardContent className="space-y-4">
          {mfaErr ? (
            <div role="alert" className="flex items-start gap-2 rounded-xl border border-danger-border bg-danger-bg px-3.5 py-2.5 text-xs text-danger-text">
              <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" />
              <span>{mfaErr}</span>
            </div>
          ) : null}
          {mfaOk ? (
            <div role="status" className="flex items-start gap-2 rounded-xl border border-success-border bg-success-bg px-3.5 py-2.5 text-xs text-success-text">
              <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0" />
              <span>{mfaOk}</span>
            </div>
          ) : null}

          {backupCodesOnce ? (
            <div
              role="status"
              data-testid="mfa-backup-codes-banner"
              className="space-y-2 rounded-xl border border-warning-border bg-warning-bg p-3.5 text-xs text-warning-text"
            >
              <p className="font-semibold">
                8 mã dự phòng dùng một lần (chỉ hiển thị duy nhất lần này):
              </p>
              <div className="grid grid-cols-2 gap-1.5 font-mono text-[11px] sm:grid-cols-4">
                {backupCodesOnce.map((code) => (
                  <span key={code} className="rounded border border-warning-border bg-surface px-2 py-1 text-center text-on-surface select-all">
                    {code}
                  </span>
                ))}
              </div>
              <Button type="button" size="sm" variant="outline" onClick={() => setBackupCodesOnce(null)}>
                Đã lưu lại mã dự phòng
              </Button>
            </div>
          ) : null}

          {!mfa.is_enabled && !mfaSetup ? (
            <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-border bg-neutral p-3.5 text-xs">
              <div className="space-y-0.5">
                <p className="font-semibold text-on-surface">Chưa bật bảo vệ hai lớp</p>
                <p className="text-text-secondary">
                  Khuyến nghị bật xác thực bằng ứng dụng để bảo vệ thao tác xuất báo cáo và phê duyệt.
                </p>
              </div>
              <Button
                type="button"
                variant="primary"
                size="sm"
                disabled={mfaBusy}
                data-testid="mfa-enroll-start-btn"
                onClick={() => void handleStartMfa()}
              >
                <ShieldCheck className="h-3.5 w-3.5" />
                <span>Thiết lập ngay</span>
              </Button>
            </div>
          ) : null}

          {mfaSetup ? (
            <form onSubmit={(e) => void handleConfirmMfa(e)} className="space-y-3 rounded-xl border border-primary/30 bg-primary-soft/30 p-3.5 text-xs">
              <p className="font-semibold text-on-surface">
                Bước 1: Nhập khóa thiết lập sau vào ứng dụng xác thực của bạn
              </p>
              <div className="rounded-lg border border-border bg-surface px-3 py-2 font-mono text-[11px] break-all text-on-surface select-all" data-testid="mfa-manual-secret">
                {mfaSetup.manual_secret_base32}
              </div>
              <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
                <div>
                  <label htmlFor="mfa-factor-label" className="block text-[11px] font-medium text-text-secondary">
                    Tên thiết bị xác thực
                  </label>
                  <input
                    id="mfa-factor-label"
                    type="text"
                    value={mfaLabel}
                    onChange={(e) => setMfaLabel(e.target.value)}
                    className="mt-1 h-9 w-full rounded-lg border border-border-strong bg-surface px-2.5 text-xs"
                  />
                </div>
                <div>
                  <label htmlFor="mfa-first-code" className="block text-[11px] font-medium text-text-secondary">
                    Bước 2: Nhập mã 6 chữ số để kích hoạt
                  </label>
                  <input
                    id="mfa-first-code"
                    data-testid="mfa-enroll-code-input"
                    type="text"
                    value={mfaVerifyCode}
                    onChange={(e) => setMfaVerifyCode(e.target.value)}
                    placeholder="123456"
                    className="mt-1 h-9 w-full rounded-lg border border-border-strong bg-surface px-2.5 font-mono text-xs"
                  />
                </div>
              </div>
              <div className="flex justify-end gap-2">
                <Button type="button" variant="ghost" size="sm" onClick={() => setMfaSetup(null)}>
                  Hủy
                </Button>
                <Button type="submit" variant="primary" size="sm" disabled={mfaBusy} data-testid="mfa-enroll-confirm-btn">
                  <span>Xác nhận kích hoạt</span>
                </Button>
              </div>
            </form>
          ) : null}

          {mfa.is_enabled ? (
            <form onSubmit={(e) => void handleDisableMfa(e)} className="space-y-3 rounded-xl border border-border bg-neutral/60 p-3.5 text-xs">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <span className="font-semibold text-on-surface">
                  Phương thức đang dùng: {mfa.factor_label}
                </span>
                <span className="text-text-secondary tabular-nums">
                  Mã dự phòng còn lại: {formatNumberVi(mfa.remaining_recovery_codes)}/8
                </span>
              </div>
              <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
                <input
                  type="password"
                  aria-label="Mật khẩu hiện tại để tắt bảo vệ hai lớp"
                  placeholder="Mật khẩu hiện tại"
                  value={mfaDisPw}
                  onChange={(e) => setMfaDisPw(e.target.value)}
                  className="h-9 rounded-lg border border-border-strong bg-surface px-2.5 text-xs"
                />
                <input
                  type="text"
                  aria-label="Mã 6 số hoặc mã dự phòng"
                  placeholder="Mã 6 số / dự phòng"
                  value={mfaDisCode}
                  onChange={(e) => setMfaDisCode(e.target.value)}
                  className="h-9 rounded-lg border border-border-strong bg-surface px-2.5 font-mono text-xs"
                />
              </div>
              <div className="flex justify-end">
                <Button type="submit" variant="outline" size="sm" disabled={mfaBusy} data-testid="mfa-disable-btn">
                  <Lock className="h-3.5 w-3.5" />
                  <span>Tắt bảo vệ hai lớp</span>
                </Button>
              </div>
            </form>
          ) : null}

          {/* Own External SSO Links */}
          <div className="space-y-2 border-t border-border pt-3 text-xs">
            <p className="font-semibold text-on-surface">Liên kết tài khoản ngoài</p>
            {sso_links.length === 0 ? (
              <p className="text-text-muted">Chưa liên kết với tài khoản Google hoặc Microsoft nào.</p>
            ) : (
              <div className="space-y-2">
                {sso_links.map((link) => (
                  <div
                    key={link.link_id}
                    className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-border bg-surface px-3 py-2"
                  >
                    <div>
                      <span className="font-semibold text-on-surface">{link.display_name}</span>
                      {link.external_email ? (
                        <span className="ml-2 text-text-secondary">{link.external_email}</span>
                      ) : null}
                    </div>
                    <Button
                      type="button"
                      size="sm"
                      variant="ghost"
                      disabled={mfaBusy}
                      onClick={() => void handleUnlinkSso(link.provider_key)}
                    >
                      <Unlink className="h-3.5 w-3.5" />
                      <span>Gỡ liên kết</span>
                    </Button>
                  </div>
                ))}
              </div>
            )}
          </div>
        </CardContent>
      </Card>
    </div>
  );
}

export function AccessRequestsPanel({
  currentUser,
  workspace,
  adminWorkspace,
  onReload,
}: {
  currentUser: AuthUserPublic;
  workspace: IdentityMeWorkspaceResponse;
  adminWorkspace: IdentityAdminWorkspaceResponse | null;
  onReload: () => Promise<void>;
}) {
  const canManage = Boolean(adminWorkspace);
  const items = adminWorkspace ? adminWorkspace.access_requests : workspace.my_access_requests;

  const [reqType, setReqType] = useState<AccessRequestType>("ROLE_ELEVATION");
  const [reqRole, setReqRole] = useState<"analyst" | "manager" | "viewer">("analyst");
  const [reqLocMode, setReqLocMode] = useState<"SCOPED" | "ALL_LOCATIONS">("ALL_LOCATIONS");
  const [justification, setJustification] = useState("");
  const [busy, setBusy] = useState(false);
  const [errMsg, setErrMsg] = useState("");
  const [okMsg, setOkMsg] = useState("");

  const handleSubmitRequest = async (e: FormEvent) => {
    e.preventDefault();
    if (justification.trim().length < 5) {
      setErrMsg("Vui lòng nhập lý do nghiệp vụ tối thiểu 5 ký tự.");
      return;
    }
    setBusy(true);
    setErrMsg("");
    setOkMsg("");
    try {
      await createAccessRequest({
        request_type: reqType,
        requested_role: reqType === "ROLE_ELEVATION" ? reqRole : null,
        requested_location_mode: reqType === "LOCATION_SCOPE" ? reqLocMode : null,
        requested_location_public_ids: [],
        justification: justification.trim(),
      });
      setJustification("");
      setOkMsg("Đã gửi yêu cầu cấp quyền chờ quản trị viên phê duyệt.");
      await onReload();
    } catch (err) {
      setErrMsg(formatUserFacingError(err, "Không thể gửi yêu cầu cấp quyền."));
    } finally {
      setBusy(false);
    }
  };

  const handleDecide = async (reqId: string, decision: "APPROVE" | "REJECT") => {
    setBusy(true);
    setErrMsg("");
    setOkMsg("");
    try {
      await decideAccessRequest(reqId, {
        decision,
        review_note: decision === "APPROVE" ? "Phê duyệt qua cổng quản trị" : "Từ chối theo chính sách quyền hạn",
      });
      setOkMsg(decision === "APPROVE" ? "Đã phê duyệt và cập nhật quyền hạn." : "Đã từ chối yêu cầu.");
      await onReload();
    } catch (err) {
      setErrMsg(formatUserFacingError(err, "Không thể xử lý yêu cầu cấp quyền."));
    } finally {
      setBusy(false);
    }
  };

  const handleRevoke = async (reqId: string) => {
    setBusy(true);
    setErrMsg("");
    setOkMsg("");
    try {
      await revokeAccessRequest(reqId, {
        review_note: "Thu hồi quyền hạn và phiên liên quan",
      });
      setOkMsg("Đã thu hồi quyền đã cấp và hủy phiên đang mở của tài khoản.");
      await onReload();
    } catch (err) {
      setErrMsg(formatUserFacingError(err, "Không thể thu hồi quyền đã cấp."));
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="space-y-5">
      <Card>
        <CardHeader>
          <CardTitle>Gửi yêu cầu cấp hoặc mở rộng quyền</CardTitle>
          <p className="text-xs text-text-secondary">
            {canManage
              ? "Gửi đề xuất thay đổi quyền hoặc xét duyệt yêu cầu từ các thành viên khác."
              : "Đề xuất nâng cấp vai trò hoặc mở rộng phạm vi đơn vị làm việc để quản trị viên phê duyệt."}
          </p>
        </CardHeader>
        <CardContent>
          <form onSubmit={(e) => void handleSubmitRequest(e)} className="space-y-3" noValidate>
            {errMsg ? (
              <div role="alert" className="flex items-start gap-2 rounded-xl border border-danger-border bg-danger-bg px-3.5 py-2.5 text-xs text-danger-text">
                <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" />
                <span>{errMsg}</span>
              </div>
            ) : null}
            {okMsg ? (
              <div role="status" className="flex items-start gap-2 rounded-xl border border-success-border bg-success-bg px-3.5 py-2.5 text-xs text-success-text">
                <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0" />
                <span>{okMsg}</span>
              </div>
            ) : null}

            <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
              <div>
                <label htmlFor="acrq-type" className="block text-xs font-semibold text-on-surface">
                  Loại yêu cầu
                </label>
                <div className="relative mt-1">
                  <select
                    id="acrq-type"
                    value={reqType}
                    onChange={(e) => setReqType(e.target.value as AccessRequestType)}
                    className="h-9 w-full appearance-none rounded-lg border border-border-strong bg-surface pl-2.5 pr-8 text-xs"
                  >
                    <option value="ROLE_ELEVATION">Nâng cấp vai trò</option>
                    <option value="LOCATION_SCOPE">Mở rộng phạm vi đơn vị</option>
                    <option value="ABAC_EXCEPTION">Ngoại lệ quy tắc truy cập</option>
                  </select>
                  <ChevronDown
                    className="pointer-events-none absolute right-2.5 top-1/2 h-4 w-4 -translate-y-1/2 text-text-muted"
                    aria-hidden="true"
                  />
                </div>
              </div>
              {reqType === "ROLE_ELEVATION" ? (
                <div>
                  <label htmlFor="acrq-role" className="block text-xs font-semibold text-on-surface">
                    Vai trò đề xuất
                  </label>
                  <div className="relative mt-1">
                    <select
                      id="acrq-role"
                      value={reqRole}
                      onChange={(e) => setReqRole(e.target.value as "analyst" | "manager" | "viewer")}
                      className="h-9 w-full appearance-none rounded-lg border border-border-strong bg-surface pl-2.5 pr-8 text-xs"
                    >
                      <option value="analyst">{getRoleLabel("analyst")}</option>
                      <option value="manager">{getRoleLabel("manager")}</option>
                      <option value="viewer">{getRoleLabel("viewer")}</option>
                    </select>
                    <ChevronDown
                      className="pointer-events-none absolute right-2.5 top-1/2 h-4 w-4 -translate-y-1/2 text-text-muted"
                      aria-hidden="true"
                    />
                  </div>
                </div>
              ) : reqType === "LOCATION_SCOPE" ? (
                <div>
                  <label htmlFor="acrq-locmode" className="block text-xs font-semibold text-on-surface">
                    Phạm vi đơn vị đề xuất
                  </label>
                  <div className="relative mt-1">
                    <select
                      id="acrq-locmode"
                      value={reqLocMode}
                      onChange={(e) => setReqLocMode(e.target.value as "SCOPED" | "ALL_LOCATIONS")}
                      className="h-9 w-full appearance-none rounded-lg border border-border-strong bg-surface pl-2.5 pr-8 text-xs"
                    >
                      <option value="ALL_LOCATIONS">Toàn bộ đơn vị</option>
                      <option value="SCOPED">Theo chi nhánh được gán</option>
                    </select>
                    <ChevronDown
                      className="pointer-events-none absolute right-2.5 top-1/2 h-4 w-4 -translate-y-1/2 text-text-muted"
                      aria-hidden="true"
                    />
                  </div>
                </div>
              ) : (
                <div className="flex items-end pb-1 text-xs text-text-muted">
                  Áp dụng kiểm tra ngoại lệ quy tắc.
                </div>
              )}

              <div>
                <label htmlFor="acrq-reason" className="block text-xs font-semibold text-on-surface">
                  Lý do nghiệp vụ
                </label>
                <input
                  id="acrq-reason"
                  data-testid="access-request-reason-input"
                  type="text"
                  value={justification}
                  onChange={(e) => setJustification(e.target.value)}
                  placeholder="Mô tả công việc cần quyền..."
                  className="mt-1 h-9 w-full rounded-lg border border-border-strong bg-surface px-3 text-xs"
                />
              </div>
            </div>
            <div className="flex justify-end">
              <Button type="submit" variant="primary" size="sm" disabled={busy} data-testid="submit-access-request-btn">
                <UserCheck className="h-3.5 w-3.5" />
                <span>Gửi yêu cầu</span>
              </Button>
            </div>
          </form>
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle>
            {canManage
              ? "Hàng đợi phê duyệt & Lịch sử yêu cầu quyền"
              : "Lịch sử yêu cầu quyền của bạn"}
          </CardTitle>
        </CardHeader>
        <CardContent>
          {items.length === 0 ? (
            <p className="rounded-xl border border-dashed border-border bg-neutral px-4 py-8 text-center text-xs text-text-secondary">
              Chưa có yêu cầu cấp hoặc mở rộng quyền nào.
            </p>
          ) : (
            <div className="space-y-3">
              {items.map((item) => {
                const st = getAccessStatusMetaVi(item.status);
                const isSelf =
                  item.requester_user_id === currentUser.id ||
                  item.target_user_id === currentUser.id;
                return (
                  <div
                    key={item.request_id}
                    className="flex flex-col gap-3 rounded-xl border border-border bg-surface p-3.5 text-xs sm:flex-row sm:items-center sm:justify-between"
                  >
                    <div className="space-y-1">
                      <div className="flex flex-wrap items-center gap-2">
                        <Badge variant={st.variant}>{st.label}</Badge>
                        <span className="font-semibold text-on-surface">
                          {getAccessRequestTypeLabelVi(item.request_type)}
                        </span>
                        <span className="font-mono text-[11px] text-text-muted">
                          @{item.target_username}
                        </span>
                        {item.requested_role ? (
                          <Badge variant="neutral">{getRoleLabel(item.requested_role)}</Badge>
                        ) : null}
                      </div>
                      <p className="text-text-secondary">{item.justification}</p>
                      <p className="text-[11px] text-text-muted tabular-nums">
                        Gửi lúc {formatDateTimeVi(item.created_at)}
                        {item.review_note ? ` · Ghi chú: ${item.review_note}` : ""}
                      </p>
                    </div>
                    {canManage ? (
                      <div className="flex flex-wrap gap-2">
                        {item.status === "PENDING" ? (
                          <>
                            <Button
                              type="button"
                              size="sm"
                              variant="primary"
                              disabled={busy || isSelf}
                              title={isSelf ? "Không thể tự duyệt yêu cầu của chính mình" : undefined}
                              data-testid={`approve-acrq-${item.request_id}`}
                              onClick={() => void handleDecide(item.request_id, "APPROVE")}
                            >
                              <span>{isSelf ? "Chờ quản trị viên khác" : "Phê duyệt"}</span>
                            </Button>
                            <Button
                              type="button"
                              size="sm"
                              variant="outline"
                              disabled={busy}
                              onClick={() => void handleDecide(item.request_id, "REJECT")}
                            >
                              <span>Từ chối</span>
                            </Button>
                          </>
                        ) : null}
                        {item.status === "APPROVED" ? (
                          <Button
                            type="button"
                            size="sm"
                            variant="outline"
                            disabled={busy}
                            data-testid={`revoke-acrq-${item.request_id}`}
                            onClick={() => void handleRevoke(item.request_id)}
                          >
                            <span>Thu hồi quyền</span>
                          </Button>
                        ) : null}
                      </div>
                    ) : null}
                  </div>
                );
              })}
            </div>
          )}
        </CardContent>
      </Card>
    </div>
  );
}

export function AdminIdentityPoliciesPanel({
  adminWorkspace,
  onReload,
}: {
  adminWorkspace: IdentityAdminWorkspaceResponse;
  onReload: () => Promise<void>;
}) {
  const { policy, oidc_providers, registration_requests, abac_policies } = adminWorkspace;

  const [selfRegMode, setSelfRegMode] = useState<SelfRegistrationMode>(policy.self_registration_mode);
  const [defaultRegRole, setDefaultRegRole] = useState<SafeRegistrableRole>(policy.default_registration_role);
  const [recoveryMode, setRecoveryMode] = useState<RecoveryMode>(policy.recovery_mode);
  const [recTtl, setRecTtl] = useState(policy.recovery_token_ttl_minutes);
  const [sesTtl, setSesTtl] = useState(policy.session_max_ttl_hours);
  const [maxConcurrent, setMaxConcurrent] = useState(policy.max_concurrent_sessions_per_user);
  const [mfaRoles, setMfaRoles] = useState<UserRole[]>(policy.require_mfa_for_roles);
  const [lockIp, setLockIp] = useState(policy.lock_on_ip_change);
  const [abacEnforced, setAbacEnforced] = useState(policy.abac_enforced);

  // ABAC form + evaluator state
  const [abacName, setAbacName] = useState("");
  const [abacEffect, setAbacEffect] = useState<AbacEffect>("DENY");
  const [abacRole, setAbacRole] = useState<UserRole | "">("");
  const [abacDomain, setAbacDomain] = useState<AbacDomain>("REPORTS_EXPORT");
  const [abacAction, setAbacAction] = useState<AbacActionScope>("EXPORT");
  const [abacRequireMfa, setAbacRequireMfa] = useState(true);
  const [abacDesc, setAbacDesc] = useState("");
  const [evalRes, setEvalRes] = useState<AbacEvaluateResponse | null>(null);

  // OIDC editor
  const [editingProvider, setEditingProvider] = useState<OidcProviderKey | null>(null);
  const [oidcClientId, setOidcClientId] = useState("");
  const [oidcSecret, setOidcSecret] = useState("");
  const [oidcRedirectUri, setOidcRedirectUri] = useState("http://127.0.0.1:3000/login");
  const [oidcEnabled, setOidcEnabled] = useState(false);

  // Explicit admin SSO link form
  const [ssoUserId, setSsoUserId] = useState("1");
  const [ssoProvider, setSsoProvider] = useState<OidcProviderKey>("google");
  const [ssoSubject, setSsoSubject] = useState("");

  const [busy, setBusy] = useState(false);
  const [errMsg, setErrMsg] = useState("");
  const [okMsg, setOkMsg] = useState("");

  const toggleMfaRole = (r: UserRole) => {
    setMfaRoles((prev) => (prev.includes(r) ? prev.filter((x) => x !== r) : [...prev, r]));
  };

  const handleSavePolicy = async (e: FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setErrMsg("");
    setOkMsg("");
    try {
      await updateIdentitySecurityPolicy({
        self_registration_mode: selfRegMode,
        default_registration_role: defaultRegRole,
        recovery_mode: recoveryMode,
        recovery_token_ttl_minutes: recTtl,
        session_max_ttl_hours: sesTtl,
        max_concurrent_sessions_per_user: maxConcurrent,
        require_mfa_for_roles: mfaRoles,
        lock_on_ip_change: lockIp,
        abac_enforced: abacEnforced,
      });
      setOkMsg("Đã lưu chính sách bảo mật tài khoản tổ chức.");
      await onReload();
    } catch (err) {
      setErrMsg(formatUserFacingError(err, "Không thể lưu chính sách bảo mật."));
    } finally {
      setBusy(false);
    }
  };

  const handleDecideReg = async (regId: string, decision: "APPROVE" | "REJECT") => {
    setBusy(true);
    setErrMsg("");
    setOkMsg("");
    try {
      await decideRegistrationRequest(regId, {
        decision,
        assigned_role: decision === "APPROVE" ? "viewer" : null,
      });
      setOkMsg(decision === "APPROVE" ? "Đã phê duyệt và kích hoạt tài khoản mới." : "Đã từ chối đơn đăng ký.");
      await onReload();
    } catch (err) {
      setErrMsg(formatUserFacingError(err, "Không thể xử lý đơn tự đăng ký."));
    } finally {
      setBusy(false);
    }
  };

  const handleSaveOidcProvider = async (e: FormEvent) => {
    e.preventDefault();
    if (!editingProvider) {
      return;
    }
    const existing = oidc_providers.find((p) => p.provider_key === editingProvider);
    if (!existing) {
      return;
    }
    setBusy(true);
    setErrMsg("");
    setOkMsg("");
    try {
      await upsertOidcProviderConfig(editingProvider, {
        display_name: existing.display_name,
        is_enabled: oidcEnabled,
        client_id: oidcClientId.trim(),
        client_secret: oidcSecret.trim() || null,
        issuer_url: existing.issuer_url,
        authorization_endpoint: existing.authorization_endpoint,
        token_endpoint: existing.token_endpoint,
        jwks_uri: existing.jwks_uri,
        redirect_uri: oidcRedirectUri.trim(),
        allowed_domains: existing.allowed_domains,
        auto_link_by_verified_email: existing.auto_link_by_verified_email,
      });
      setEditingProvider(null);
      setOidcSecret("");
      setOkMsg("Đã lưu cấu hình đăng nhập liên kết.");
      await onReload();
    } catch (err) {
      setErrMsg(formatUserFacingError(err, "Không thể cập nhật cấu hình đăng nhập liên kết."));
    } finally {
      setBusy(false);
    }
  };

  const handleCreateSsoLink = async (e: FormEvent) => {
    e.preventDefault();
    const uid = Number.parseInt(ssoUserId, 10);
    if (!Number.isFinite(uid) || uid < 1 || ssoSubject.trim().length < 2) {
      setErrMsg("Vui lòng nhập mã thành viên hợp lệ và định danh ngoài.");
      return;
    }
    setBusy(true);
    setErrMsg("");
    try {
      await adminCreateSsoLink({
        user_id: uid,
        provider_key: ssoProvider,
        subject_id: ssoSubject.trim(),
      });
      setSsoSubject("");
      setOkMsg("Đã gắn liên kết tài khoản ngoài cho thành viên.");
      await onReload();
    } catch (err) {
      setErrMsg(formatUserFacingError(err, "Không thể gắn liên kết tài khoản ngoài."));
    } finally {
      setBusy(false);
    }
  };

  const handleCreateAbac = async (e: FormEvent) => {
    e.preventDefault();
    if (abacName.trim().length < 3) {
      setErrMsg("Tên quy tắc phải từ 3 ký tự trở lên.");
      return;
    }
    setBusy(true);
    setErrMsg("");
    try {
      await createAbacPolicy({
        policy_name: abacName.trim(),
        effect: abacEffect,
        target_role: abacRole || null,
        resource_domain: abacDomain,
        action_scope: abacAction,
        condition_require_mfa: abacRequireMfa,
        priority: 20,
        is_active: true,
        description_vi: abacDesc.trim() || null,
      });
      setAbacName("");
      setAbacDesc("");
      setOkMsg("Đã tạo mới quy tắc kiểm soát theo thuộc tính.");
      await onReload();
    } catch (err) {
      setErrMsg(formatUserFacingError(err, "Không thể tạo quy tắc mới."));
    } finally {
      setBusy(false);
    }
  };

  const handleRunAbacEvalTest = async (mfaVerified: boolean) => {
    setBusy(true);
    setErrMsg("");
    try {
      const res = await evaluateAbacPolicyTest({
        role: "manager",
        location_access_mode: "ALL_LOCATIONS",
        mfa_verified: mfaVerified,
        resource_domain: abacDomain,
        action_scope: abacAction,
      });
      setEvalRes(res);
    } catch (err) {
      setErrMsg(formatUserFacingError(err, "Không thể kiểm tra quy tắc."));
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="space-y-6">
      {errMsg ? (
        <div role="alert" className="flex items-start gap-2 rounded-xl border border-danger-border bg-danger-bg px-4 py-2.5 text-xs text-danger-text">
          <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" />
          <span>{errMsg}</span>
        </div>
      ) : null}
      {okMsg ? (
        <div role="status" className="flex items-start gap-2 rounded-xl border border-success-border bg-success-bg px-4 py-2.5 text-xs text-success-text">
          <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0" />
          <span>{okMsg}</span>
        </div>
      ) : null}

      {/* 1. Org Policy */}
      <Card>
        <CardHeader>
          <CardTitle>Chính sách bảo mật tổ chức, tự đăng ký &amp; phiên</CardTitle>
          <p className="text-xs text-text-secondary">
            Chính sách hiện hành: {getSelfRegModeLabelVi(policy.self_registration_mode)} · {getRecoveryModeLabelVi(policy.recovery_mode)}
          </p>
        </CardHeader>
        <CardContent>
          <form onSubmit={(e) => void handleSavePolicy(e)} className="space-y-4 text-xs">
            <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
              <div>
                <label htmlFor="pol-selfreg" className="block font-semibold text-on-surface">
                  Chế độ tự đăng ký
                </label>
                <div className="relative mt-1">
                  <select
                    id="pol-selfreg"
                    data-testid="policy-selfreg-select"
                    value={selfRegMode}
                    onChange={(e) => setSelfRegMode(e.target.value as SelfRegistrationMode)}
                    className="h-9 w-full appearance-none rounded-lg border border-border-strong bg-surface pl-2.5 pr-8"
                  >
                    <option value="DISABLED_ADMIN_ONLY">Chỉ quản trị viên tạo tài khoản</option>
                    <option value="APPROVAL_REQUIRED">Cho phép gửi đơn chờ duyệt</option>
                  </select>
                  <ChevronDown
                    className="pointer-events-none absolute right-2.5 top-1/2 h-4 w-4 -translate-y-1/2 text-text-muted"
                    aria-hidden="true"
                  />
                </div>
              </div>
              <div>
                <label htmlFor="pol-regrole" className="block font-semibold text-on-surface">
                  Vai trò mặc định đơn đăng ký
                </label>
                <div className="relative mt-1">
                  <select
                    id="pol-regrole"
                    value={defaultRegRole}
                    onChange={(e) => setDefaultRegRole(e.target.value as SafeRegistrableRole)}
                    className="h-9 w-full appearance-none rounded-lg border border-border-strong bg-surface pl-2.5 pr-8"
                  >
                    <option value="viewer">Người xem báo cáo</option>
                    <option value="analyst">Chuyên viên phân tích</option>
                  </select>
                  <ChevronDown
                    className="pointer-events-none absolute right-2.5 top-1/2 h-4 w-4 -translate-y-1/2 text-text-muted"
                    aria-hidden="true"
                  />
                </div>
              </div>
              <div>
                <label htmlFor="pol-recmode" className="block font-semibold text-on-surface">
                  Kênh khôi phục mật khẩu
                </label>
                <div className="relative mt-1">
                  <select
                    id="pol-recmode"
                    value={recoveryMode}
                    onChange={(e) => setRecoveryMode(e.target.value as RecoveryMode)}
                    className="h-9 w-full appearance-none rounded-lg border border-border-strong bg-surface pl-2.5 pr-8"
                  >
                    <option value="CONTROLLED_ADMIN_HANDOFF">Quản trị viên cấp mã một lần</option>
                    <option value="SMTP_EMAIL_AND_ADMIN">Qua hộp thư cấu hình &amp; quản trị viên</option>
                  </select>
                  <ChevronDown
                    className="pointer-events-none absolute right-2.5 top-1/2 h-4 w-4 -translate-y-1/2 text-text-muted"
                    aria-hidden="true"
                  />
                </div>
              </div>
              <div>
                <label htmlFor="pol-recttl" className="block font-semibold text-on-surface">
                  Thời hạn mã khôi phục (phút)
                </label>
                <input
                  id="pol-recttl"
                  type="number"
                  min={5}
                  max={60}
                  value={recTtl}
                  onChange={(e) => setRecTtl(Number(e.target.value))}
                  className="mt-1 h-9 w-full rounded-lg border border-border-strong bg-surface px-2.5 tabular-nums"
                />
              </div>
              <div>
                <label htmlFor="pol-sesttl" className="block font-semibold text-on-surface">
                  Thời hạn phiên tối đa (giờ)
                </label>
                <input
                  id="pol-sesttl"
                  type="number"
                  min={1}
                  max={72}
                  value={sesTtl}
                  onChange={(e) => setSesTtl(Number(e.target.value))}
                  className="mt-1 h-9 w-full rounded-lg border border-border-strong bg-surface px-2.5 tabular-nums"
                />
              </div>
              <div>
                <label htmlFor="pol-maxses" className="block font-semibold text-on-surface">
                  Số phiên tối đa mỗi tài khoản
                </label>
                <input
                  id="pol-maxses"
                  data-testid="policy-max-sessions-input"
                  type="number"
                  min={1}
                  max={50}
                  value={maxConcurrent}
                  onChange={(e) => setMaxConcurrent(Number(e.target.value))}
                  className="mt-1 h-9 w-full rounded-lg border border-border-strong bg-surface px-2.5 tabular-nums"
                />
              </div>
            </div>

            <div className="flex flex-wrap gap-4 rounded-xl border border-border bg-neutral p-3">
              <div className="space-y-1">
                <p className="font-semibold text-on-surface">Vai trò bắt buộc bảo vệ hai lớp:</p>
                <div className="flex flex-wrap gap-3">
                  {USER_ROLE_OPTIONS.map((opt) => (
                    <label key={opt.value} className="inline-flex cursor-pointer items-center gap-1.5">
                      <input
                        type="checkbox"
                        checked={mfaRoles.includes(opt.value)}
                        onChange={() => toggleMfaRole(opt.value)}
                      />
                      <span>{opt.label}</span>
                    </label>
                  ))}
                </div>
              </div>
              <label className="inline-flex cursor-pointer items-center gap-1.5 self-end">
                <input
                  type="checkbox"
                  checked={lockIp}
                  onChange={(e) => setLockIp(e.target.checked)}
                />
                <span>Thu hồi phiên khi đổi địa chỉ mạng</span>
              </label>
              <label className="inline-flex cursor-pointer items-center gap-1.5 self-end">
                <input
                  type="checkbox"
                  checked={abacEnforced}
                  onChange={(e) => setAbacEnforced(e.target.checked)}
                />
                <span>Áp dụng kiểm tra thuộc tính khi xuất/xem nhạy cảm</span>
              </label>
            </div>

            <div className="flex justify-end">
              <Button type="submit" variant="primary" size="sm" disabled={busy} data-testid="save-identity-policy-btn">
                <Save className="h-3.5 w-3.5" />
                <span>Lưu chính sách tổ chức</span>
              </Button>
            </div>
          </form>
        </CardContent>
      </Card>

      {/* 2. Self-Registration Requests Queue */}
      {registration_requests.length > 0 ? (
        <Card>
          <CardHeader>
            <CardTitle>Đơn tự đăng ký chờ xét duyệt</CardTitle>
          </CardHeader>
          <CardContent className="space-y-2.5 text-xs">
            {registration_requests.map((reg) => (
              <div
                key={reg.request_id}
                className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-border bg-surface p-3"
              >
                <div>
                  <p className="font-semibold text-on-surface">
                    {reg.display_name} <span className="font-mono text-text-muted">@{reg.username}</span>
                  </p>
                  <p className="text-text-secondary">
                    {reg.email ? `${reg.email} · ` : ""}Trạng thái: {getAccessStatusMetaVi(reg.status).label}
                  </p>
                </div>
                {reg.status === "PENDING" ? (
                  <div className="flex gap-2">
                    <Button type="button" size="sm" variant="primary" disabled={busy} onClick={() => void handleDecideReg(reg.request_id, "APPROVE")}>
                      Phê duyệt
                    </Button>
                    <Button type="button" size="sm" variant="outline" disabled={busy} onClick={() => void handleDecideReg(reg.request_id, "REJECT")}>
                      Từ chối
                    </Button>
                  </div>
                ) : null}
              </div>
            ))}
          </CardContent>
        </Card>
      ) : null}

      {/* 3. OIDC Providers (Google & Microsoft) */}
      <Card>
        <CardHeader>
          <CardTitle>Nhà cung cấp đăng nhập liên kết (Google / Microsoft)</CardTitle>
          <p className="text-xs text-text-secondary">
            Bí mật kết nối được mã hóa an toàn và không hiển thị lại. Nếu chưa nhập thông tin máy chủ ngoài, trạng thái giữ nguyên Chưa cấu hình.
          </p>
        </CardHeader>
        <CardContent className="space-y-4 text-xs">
          <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
            {oidc_providers.map((prov) => (
              <div key={prov.provider_key} className="space-y-2 rounded-xl border border-border bg-neutral/50 p-3.5">
                <div className="flex items-center justify-between gap-2">
                  <span className="font-semibold text-on-surface">{prov.display_name}</span>
                  <Badge variant={prov.is_enabled && prov.configured ? "success" : "neutral"}>
                    {prov.is_enabled && prov.configured ? "Đang bật" : "Chưa cấu hình"}
                  </Badge>
                </div>
                <p className="text-text-secondary">
                  Mã định danh ứng dụng: {prov.client_id_preview || "Chưa thiết lập"}
                </p>
                <Button
                  type="button"
                  size="sm"
                  variant="outline"
                  onClick={() => {
                    setEditingProvider(prov.provider_key);
                    setOidcEnabled(prov.is_enabled);
                    setOidcRedirectUri(prov.redirect_uri || "http://127.0.0.1:3000/login");
                  }}
                >
                  <Link2 className="h-3.5 w-3.5" />
                  <span>Cấu hình</span>
                </Button>
              </div>
            ))}
          </div>

          {editingProvider ? (
            <form onSubmit={(e) => void handleSaveOidcProvider(e)} className="space-y-3 rounded-xl border border-primary/30 bg-primary-soft/20 p-3.5">
              <p className="font-semibold text-on-surface">
                Cấu hình đăng nhập liên kết ({editingProvider === "google" ? "Google Workspace" : "Microsoft Entra ID"})
              </p>
              <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                <div>
                  <label htmlFor="oidc-client-id" className="mb-1 block font-semibold text-on-surface">
                    Mã định danh ứng dụng
                  </label>
                  <input
                    id="oidc-client-id"
                    type="text"
                    placeholder="Nhập mã định danh từ nhà cung cấp..."
                    value={oidcClientId}
                    onChange={(e) => setOidcClientId(e.target.value)}
                    className="h-9 w-full rounded-lg border border-border-strong bg-surface px-2.5"
                  />
                </div>
                <div>
                  <label htmlFor="oidc-client-secret" className="mb-1 block font-semibold text-on-surface">
                    Khóa bí mật ứng dụng
                  </label>
                  <input
                    id="oidc-client-secret"
                    type="password"
                    placeholder="Để trống nếu giữ nguyên khóa hiện tại"
                    value={oidcSecret}
                    onChange={(e) => setOidcSecret(e.target.value)}
                    className="h-9 w-full rounded-lg border border-border-strong bg-surface px-2.5"
                  />
                </div>
                <div className="sm:col-span-2">
                  <label htmlFor="oidc-redirect-uri" className="mb-1 block font-semibold text-on-surface">
                    Địa chỉ quay về sau đăng nhập
                  </label>
                  <input
                    id="oidc-redirect-uri"
                    type="url"
                    placeholder="http://127.0.0.1:3000/login"
                    value={oidcRedirectUri}
                    onChange={(e) => setOidcRedirectUri(e.target.value)}
                    className="h-9 w-full rounded-lg border border-border-strong bg-surface px-2.5"
                  />
                </div>
              </div>
              <label className="inline-flex cursor-pointer items-center gap-2">
                <input
                  type="checkbox"
                  checked={oidcEnabled}
                  onChange={(e) => setOidcEnabled(e.target.checked)}
                />
                <span>Kích hoạt đăng nhập qua nhà cung cấp này</span>
              </label>
              <div className="flex justify-end gap-2">
                <Button type="button" size="sm" variant="ghost" onClick={() => setEditingProvider(null)}>
                  Đóng
                </Button>
                <Button type="submit" size="sm" variant="primary" disabled={busy}>
                  Lưu cấu hình
                </Button>
              </div>
            </form>
          ) : null}

          <form onSubmit={(e) => void handleCreateSsoLink(e)} className="grid grid-cols-1 items-end gap-2.5 border-t border-border pt-3 sm:grid-cols-4">
            <div>
              <label htmlFor="sso-user-id" className="mb-1 block font-semibold text-on-surface">
                Mã thành viên nội bộ
              </label>
              <input
                id="sso-user-id"
                type="number"
                min={1}
                value={ssoUserId}
                onChange={(e) => setSsoUserId(e.target.value)}
                placeholder="Ví dụ: 1"
                className="h-9 w-full rounded-lg border border-border-strong bg-surface px-2.5"
              />
            </div>
            <div>
              <label htmlFor="sso-provider" className="mb-1 block font-semibold text-on-surface">
                Nhà cung cấp liên kết
              </label>
              <div className="relative">
                <select
                  id="sso-provider"
                  value={ssoProvider}
                  onChange={(e) => setSsoProvider(e.target.value as OidcProviderKey)}
                  className="h-9 w-full appearance-none rounded-lg border border-border-strong bg-surface pl-2.5 pr-8"
                >
                  <option value="google">Google</option>
                  <option value="microsoft">Microsoft</option>
                </select>
                <ChevronDown
                  className="pointer-events-none absolute right-2.5 top-1/2 h-4 w-4 -translate-y-1/2 text-text-muted"
                  aria-hidden="true"
                />
              </div>
            </div>
            <div>
              <label htmlFor="sso-subject" className="mb-1 block font-semibold text-on-surface">
                Định danh tài khoản ngoài
              </label>
              <input
                id="sso-subject"
                type="text"
                value={ssoSubject}
                onChange={(e) => setSsoSubject(e.target.value)}
                placeholder="Nhập mã tài khoản ngoài..."
                className="h-9 w-full rounded-lg border border-border-strong bg-surface px-2.5"
              />
            </div>
            <Button type="submit" size="sm" variant="outline" disabled={busy}>
              Gắn liên kết ngoài
            </Button>
          </form>
        </CardContent>
      </Card>

      {/* 4. ABAC Policies & Simulator */}
      <Card>
        <CardHeader>
          <CardTitle>Quy tắc kiểm soát truy cập theo thuộc tính</CardTitle>
          <p className="text-xs text-text-secondary">
            Đánh giá tự động theo vai trò, phạm vi chi nhánh, trạng thái xác thực hai bước và khung giờ khi truy xuất dữ liệu nhạy cảm.
          </p>
        </CardHeader>
        <CardContent className="space-y-4 text-xs">
          <form onSubmit={(e) => void handleCreateAbac(e)} className="grid grid-cols-1 items-end gap-2.5 rounded-xl border border-border bg-neutral p-3.5 sm:grid-cols-6">
            <div className="sm:col-span-2">
              <label htmlFor="abac-policy-name" className="mb-1 block font-semibold text-on-surface">
                Tên quy tắc kiểm soát
              </label>
              <input
                id="abac-policy-name"
                type="text"
                data-testid="abac-policy-name-input"
                value={abacName}
                onChange={(e) => setAbacName(e.target.value)}
                placeholder="Ví dụ: Yêu cầu 2 lớp khi xuất nhật ký"
                className="h-9 w-full rounded-lg border border-border-strong bg-surface px-2.5"
              />
            </div>
            <div>
              <label htmlFor="abac-effect" className="mb-1 block font-semibold text-on-surface">
                Hiệu lực
              </label>
              <div className="relative">
                <select
                  id="abac-effect"
                  value={abacEffect}
                  onChange={(e) => setAbacEffect(e.target.value as AbacEffect)}
                  className="h-9 w-full appearance-none rounded-lg border border-border-strong bg-surface pl-2 pr-7"
                >
                  <option value="DENY">Chặn khi vi phạm</option>
                  <option value="ALLOW">Cho phép tường minh</option>
                </select>
                <ChevronDown
                  className="pointer-events-none absolute right-2 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-text-muted"
                  aria-hidden="true"
                />
              </div>
            </div>
            <div>
              <label htmlFor="abac-domain" className="mb-1 block font-semibold text-on-surface">
                Phân hệ áp dụng
              </label>
              <div className="relative">
                <select
                  id="abac-domain"
                  value={abacDomain}
                  onChange={(e) => setAbacDomain(e.target.value as AbacDomain)}
                  className="h-9 w-full appearance-none rounded-lg border border-border-strong bg-surface pl-2 pr-7"
                >
                  <option value="REPORTS_EXPORT">Xuất báo cáo &amp; nhật ký</option>
                  <option value="SENSITIVE_PII">Thông tin khách hàng</option>
                  <option value="FINANCE">Tài chính &amp; trả hàng</option>
                  <option value="ALL">Toàn bộ phân hệ</option>
                </select>
                <ChevronDown
                  className="pointer-events-none absolute right-2 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-text-muted"
                  aria-hidden="true"
                />
              </div>
            </div>
            <div>
              <label htmlFor="abac-action" className="mb-1 block font-semibold text-on-surface">
                Phạm vi thao tác
              </label>
              <div className="relative">
                <select
                  id="abac-action"
                  value={abacAction}
                  onChange={(e) => setAbacAction(e.target.value as AbacActionScope)}
                  className="h-9 w-full appearance-none rounded-lg border border-border-strong bg-surface pl-2 pr-7"
                >
                  <option value="EXPORT">Xuất tệp</option>
                  <option value="READ">Xem dữ liệu</option>
                  <option value="WRITE">Ghi / sửa</option>
                  <option value="ALL">Mọi thao tác</option>
                </select>
                <ChevronDown
                  className="pointer-events-none absolute right-2 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-text-muted"
                  aria-hidden="true"
                />
              </div>
            </div>
            <div>
              <label htmlFor="abac-role" className="mb-1 block font-semibold text-on-surface">
                Vai trò mục tiêu
              </label>
              <div className="relative">
                <select
                  id="abac-role"
                  value={abacRole}
                  onChange={(e) => setAbacRole(e.target.value as UserRole | "")}
                  className="h-9 w-full appearance-none rounded-lg border border-border-strong bg-surface pl-2 pr-7"
                >
                  <option value="">Mọi vai trò</option>
                  {USER_ROLE_OPTIONS.map((o) => (
                    <option key={o.value} value={o.value}>
                      {o.label}
                    </option>
                  ))}
                </select>
                <ChevronDown
                  className="pointer-events-none absolute right-2 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-text-muted"
                  aria-hidden="true"
                />
              </div>
            </div>
            <label className="inline-flex h-9 cursor-pointer items-center gap-1.5 sm:col-span-2">
              <input
                type="checkbox"
                checked={abacRequireMfa}
                onChange={(e) => setAbacRequireMfa(e.target.checked)}
              />
              <span>Yêu cầu đã xác thực hai bước</span>
            </label>
            <div className="sm:col-span-3">
              <label htmlFor="abac-desc" className="mb-1 block font-semibold text-on-surface">
                Thông báo giải thích cho người dùng
              </label>
              <input
                id="abac-desc"
                type="text"
                value={abacDesc}
                onChange={(e) => setAbacDesc(e.target.value)}
                placeholder="Thông báo hiển thị khi thao tác bị chặn..."
                className="h-9 w-full rounded-lg border border-border-strong bg-surface px-2.5"
              />
            </div>
            <Button type="submit" size="sm" variant="primary" disabled={busy} data-testid="create-abac-policy-btn">
              <KeyRound className="h-3.5 w-3.5" />
              <span>Thêm quy tắc</span>
            </Button>
          </form>

          <div className="flex flex-wrap items-center gap-2 rounded-xl border border-border bg-surface p-3">
            <span className="font-semibold text-on-surface">Kiểm tra đánh giá quy tắc ({getAbacDomainLabelVi(abacDomain)}):</span>
            <Button type="button" size="sm" variant="outline" disabled={busy} data-testid="eval-abac-no-mfa-btn" onClick={() => void handleRunAbacEvalTest(false)}>
              Thử chưa bật 2 lớp
            </Button>
            <Button type="button" size="sm" variant="outline" disabled={busy} data-testid="eval-abac-with-mfa-btn" onClick={() => void handleRunAbacEvalTest(true)}>
              Thử đã xác thực 2 lớp
            </Button>
            {evalRes ? (
              <Badge variant={evalRes.allowed ? "success" : "danger"} data-testid="abac-eval-result-badge">
                {evalRes.allowed ? "Được phép" : "Bị chặn"}: {evalRes.reason_vi}
              </Badge>
            ) : null}
          </div>

          {abac_policies.length === 0 ? (
            <p className="rounded-xl border border-dashed border-border bg-neutral px-4 py-6 text-center text-text-secondary">
              Chưa có quy tắc bổ sung nào ngoài kiểm soát vai trò mặc định.
            </p>
          ) : (
            <div className="space-y-2">
              {abac_policies.map((rule) => {
                const eff = getAbacEffectMetaVi(rule.effect);
                return (
                  <div key={rule.policy_id} className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-border bg-surface p-3">
                    <div className="space-y-0.5">
                      <div className="flex flex-wrap items-center gap-2">
                        <Badge variant={eff.variant}>{eff.label}</Badge>
                        <span className="font-semibold text-on-surface">{rule.policy_name}</span>
                        <Badge variant="neutral">
                          {getAbacDomainLabelVi(rule.resource_domain)} · {getAbacActionLabelVi(rule.action_scope)}
                        </Badge>
                        {rule.condition_require_mfa ? (
                          <Badge variant="warning">
                            <ShieldAlert className="h-3 w-3" /> Yêu cầu 2 lớp
                          </Badge>
                        ) : null}
                      </div>
                      {rule.description_vi ? <p className="text-text-secondary">{rule.description_vi}</p> : null}
                    </div>
                    <Button
                      type="button"
                      size="sm"
                      variant="outline"
                      disabled={busy}
                      onClick={() =>
                        void updateAbacPolicy(rule.policy_id, {
                          is_active: !rule.is_active,
                        }).then(onReload)
                      }
                    >
                      {rule.is_active ? "Tạm tắt" : "Kích hoạt lại"}
                    </Button>
                  </div>
                );
              })}
            </div>
          )}
        </CardContent>
      </Card>
    </div>
  );
}
