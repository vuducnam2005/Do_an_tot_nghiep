"use client";

import { useCallback, useEffect, useState, type FormEvent } from "react";
import { useRouter } from "next/navigation";
import {
  AlertTriangle,
  CheckCircle2,
  ChevronDown,
  ChevronLeft,
  ChevronRight,
  Clock,
  Eye,
  EyeOff,
  KeyRound,
  Laptop,
  Loader2,
  Lock,
  LogOut,
  MapPin,
  Plus,
  RefreshCw,
  Search,
  ShieldCheck,
  Unlock,
  UserCircle2,
  Users,
  Wand2,
  X,
} from "lucide-react";
import { BranchOwnStaffPanel } from "@/components/branch-ops/branch-ops-panels";
import { getAuthMethodLabelVi } from "@/components/settings/identity-helpers";
import {
  AccessRequestsPanel,
  AdminIdentityPoliciesPanel,
  SelfProfileAndMfaPanel,
} from "@/components/settings/identity-security-panels";
import {
  generateTemporaryPassword,
  getRoleBadgeVariant,
  getRoleDescription,
  getRoleLabel,
  getRoleScopeSummary,
  isBranchScopedRole,
  USER_ROLE_OPTIONS,
  userHasPermission,
} from "@/components/settings/user-role-helpers";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import {
  ApiClientError,
  createMemberUser,
  fetchIdentityAdminWorkspace,
  fetchIdentityMeWorkspace,
  fetchOrgLocations,
  fetchOwnSessions,
  fetchSaasCapabilities,
  fetchUsersDirectory,
  issueAdminRecoveryHandoff,
  postAuthChangePassword,
  revokeOwnSession,
  revokeUserSessions,
  updateMemberUser,
} from "@/lib/api/client";
import { formatDateTimeVi, formatNumberVi } from "@/lib/formatters/retail";
import { formatUserFacingError } from "@/lib/plain-language";
import { cn } from "@/lib/utils";
import type {
  AuthSessionItem,
  AuthUserPublic,
  AuthUserListResponse,
  AuthUserSummary,
  LocationAccessMode,
  UserRole,
} from "@/types/auth";
import type { OrgLocationItem } from "@/types/organization";
import type {
  AdminRecoveryHandoffResponse,
  IdentityAdminWorkspaceResponse,
  IdentityMeWorkspaceResponse,
  IdentitySessionDeviceItem,
} from "@/types/identity";
import type { SaasCapabilitiesResponse } from "@/types/saas";

function isIdentitySessionDeviceItem(
  item: AuthSessionItem | IdentitySessionDeviceItem,
): item is IdentitySessionDeviceItem {
  return "device_label" in item;
}

interface SettingsViewProps {
  user: AuthUserPublic;
}

type SettingsTab =
  | "account"
  | "sessions"
  | "requests"
  | "branch-staff"
  | "users"
  | "policies";

function formatSettingActionError(error: unknown, fallback: string): string {
  if (error instanceof ApiClientError) {
    if (error.errorCode === "LAST_ADMIN_PROTECTED") {
      return "Không thể khóa hoặc hạ quyền quản trị viên hoạt động cuối cùng.";
    }
    if (error.errorCode === "USERNAME_ALREADY_EXISTS") {
      return "Tên đăng nhập này đã tồn tại. Vui lòng chọn tên khác.";
    }
    if (error.errorCode === "INVALID_CREDENTIALS") {
      return "Mật khẩu hiện tại không đúng.";
    }
    if (error.errorCode === "ADMIN_REQUIRED" || error.errorCode === "ROLE_PERMISSION_DENIED") {
      return "Bạn không có quyền thực hiện thao tác này.";
    }
    if (error.errorCode === "VALIDATION_ERROR" && error.details?.[0]) {
      return formatUserFacingError({ message: error.details[0] }, fallback);
    }
  }
  return formatUserFacingError(error, fallback);
}

export function SettingsView({ user }: SettingsViewProps) {
  const router = useRouter();
  const canManageUsers = userHasPermission(user, "users:manage");
  const canManageOwnBranchStaff = userHasPermission(user, "branch_users:manage_own");
  const [activeTab, setActiveTab] = useState<SettingsTab>("account");

  // IDENTITY-68 personal & admin identity governance workspaces
  const [identityWs, setIdentityWs] = useState<IdentityMeWorkspaceResponse | null>(null);
  const [saasCaps, setSaasCaps] = useState<SaasCapabilitiesResponse | null>(null);
  const [adminIdentityWs, setAdminIdentityWs] = useState<IdentityAdminWorkspaceResponse | null>(null);
  const [recoveryHandoffOnce, setRecoveryHandoffOnce] =
    useState<AdminRecoveryHandoffResponse | null>(null);

  // Password change state (inline inside Tài khoản cá nhân)
  const [currentPassword, setCurrentPassword] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [isChangingPassword, setIsChangingPassword] = useState(false);
  const [passwordError, setPasswordError] = useState("");
  const [passwordSuccess, setPasswordSuccess] = useState("");

  // Personal sessions state
  const [sessionsStatus, setSessionsStatus] = useState<"loading" | "success" | "error">("loading");
  const [sessions, setSessions] = useState<AuthSessionItem[]>([]);
  const [sessionsError, setSessionsError] = useState("");
  const [sessionsNotice, setSessionsNotice] = useState("");
  const [revokingSessionId, setRevokingSessionId] = useState<string | null>(null);

  // Admin member directory state
  const [usersQueryInput, setUsersQueryInput] = useState("");
  const [usersQueryApplied, setUsersQueryApplied] = useState("");
  const [usersRoleFilter, setUsersRoleFilter] = useState<UserRole | "">("");
  const [usersLocationFilter, setUsersLocationFilter] = useState("");
  const [usersActiveFilter, setUsersActiveFilter] = useState<"all" | "active" | "locked">("all");
  const [usersPage, setUsersPage] = useState(1);
  const [usersStatus, setUsersStatus] = useState<"loading" | "success" | "error">("loading");
  const [usersData, setUsersData] = useState<AuthUserListResponse | null>(null);
  const [usersError, setUsersError] = useState("");
  const [usersActionError, setUsersActionError] = useState("");
  const [usersActionNotice, setUsersActionNotice] = useState("");
  const [busyUserId, setBusyUserId] = useState<number | null>(null);

  // Active branches for 1-step provisioning & quick branch reassignment
  const [activeBranches, setActiveBranches] = useState<OrgLocationItem[]>([]);
  const [editingBranchUserId, setEditingBranchUserId] = useState<number | null>(null);
  const [editBranchMode, setEditBranchMode] = useState<LocationAccessMode>("SCOPED");
  const [editBranchIds, setEditBranchIds] = useState<string[]>([]);

  // Create member dialog/panel state
  const [createOpen, setCreateOpen] = useState(false);
  const [newUsername, setNewUsername] = useState("");
  const [newDisplayName, setNewDisplayName] = useState("");
  const [newRole, setNewRole] = useState<UserRole>("branch_manager");
  const [newScopeMode, setNewScopeMode] = useState<LocationAccessMode>("SCOPED");
  const [newLocationIds, setNewLocationIds] = useState<string[]>([]);
  const [tempPassword, setTempPassword] = useState("");
  const [showTempPassword, setShowTempPassword] = useState(false);
  const [createError, setCreateError] = useState("");
  const [isCreatingUser, setIsCreatingUser] = useState(false);
  const [createdCredentialOnce, setCreatedCredentialOnce] = useState<{
    username: string;
    displayName: string;
    role: UserRole;
    temporaryPassword: string;
    branchNames: string[];
  } | null>(null);

  const loadSessions = useCallback(async (signal?: AbortSignal) => {
    setSessionsStatus("loading");
    setSessionsError("");
    try {
      const resp = await fetchOwnSessions(signal);
      setSessions(resp.items);
      setSessionsStatus("success");
    } catch (error) {
      if (error instanceof DOMException && error.name === "AbortError") {
        return;
      }
      setSessionsError(
        formatSettingActionError(
          error,
          "Không thể tải danh sách phiên đăng nhập. Vui lòng thử lại.",
        ),
      );
      setSessionsStatus("error");
    }
  }, []);

  const loadUsers = useCallback(
    async (signal?: AbortSignal) => {
      if (!canManageUsers) {
        return;
      }
      setUsersStatus("loading");
      setUsersError("");
      try {
        const resp = await fetchUsersDirectory(
          {
            q: usersQueryApplied,
            role: usersRoleFilter,
            locationId: usersLocationFilter,
            is_active:
              usersActiveFilter === "all"
                ? null
                : usersActiveFilter === "active",
            page: usersPage,
            pageSize: 10,
          },
          signal,
        );
        setUsersData(resp);
        setUsersStatus("success");
      } catch (error) {
        if (error instanceof DOMException && error.name === "AbortError") {
          return;
        }
        setUsersError(
          formatSettingActionError(
            error,
            "Không thể tải danh sách thành viên. Vui lòng thử lại.",
          ),
        );
        setUsersStatus("error");
      }
    },
    [
      canManageUsers,
      usersQueryApplied,
      usersRoleFilter,
      usersLocationFilter,
      usersActiveFilter,
      usersPage,
    ],
  );

  const loadIdentityWorkspaces = useCallback(
    async (signal?: AbortSignal) => {
      try {
        const [meWs, caps] = await Promise.all([
          fetchIdentityMeWorkspace(signal),
          fetchSaasCapabilities(signal).catch(() => null),
        ]);
        setIdentityWs(meWs);
        if (caps) {
          setSaasCaps(caps);
        }
        if (canManageUsers) {
          const admWs = await fetchIdentityAdminWorkspace(signal);
          setAdminIdentityWs(admWs);
        } else {
          setAdminIdentityWs(null);
        }
      } catch (error) {
        if (error instanceof DOMException && error.name === "AbortError") {
          return;
        }
      }
    },
    [canManageUsers],
  );

  const handleIdentityReload = useCallback(async () => {
    await Promise.all([loadIdentityWorkspaces(), loadSessions()]);
    router.refresh();
  }, [loadIdentityWorkspaces, loadSessions, router]);

  useEffect(() => {
    const controller = new AbortController();
    const timer = window.setTimeout(() => {
      void loadSessions(controller.signal);
      void loadIdentityWorkspaces(controller.signal);
    }, 0);
    return () => {
      window.clearTimeout(timer);
      controller.abort();
    };
  }, [loadIdentityWorkspaces, loadSessions]);

  useEffect(() => {
    if (!canManageUsers) {
      return;
    }
    const controller = new AbortController();
    const timer = window.setTimeout(() => {
      void loadUsers(controller.signal);
    }, 0);
    return () => {
      window.clearTimeout(timer);
      controller.abort();
    };
  }, [canManageUsers, loadUsers]);

  useEffect(() => {
    if (!canManageUsers) {
      return;
    }
    const controller = new AbortController();
    fetchOrgLocations(false, controller.signal)
      .then((res) => {
        const usable = res.items.filter(
          (loc) => !loc.is_system_unknown && loc.status === "ACTIVE",
        );
        setActiveBranches(usable);
      })
      .catch(() => {
        // Non-blocking lookup
      });
    return () => controller.abort();
  }, [canManageUsers]);

  useEffect(() => {
    if (!canManageUsers || typeof window === "undefined") {
      return;
    }
    const timer = window.setTimeout(() => {
      const params = new URLSearchParams(window.location.search);
      const tabParam = params.get("tab");
      const createParam = params.get("create");
      const locParam = params.get("location_id");
      if (tabParam === "users" || createParam === "1") {
        setActiveTab("users");
      }
      if (createParam === "1") {
        setCreateOpen(true);
        setNewRole("branch_manager");
        setNewScopeMode("SCOPED");
        if (locParam && locParam.trim()) {
          setNewLocationIds([locParam.trim()]);
        }
      }
    }, 0);
    return () => window.clearTimeout(timer);
  }, [canManageUsers]);

  const handleChangePassword = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (isChangingPassword) {
      return;
    }

    setPasswordError("");
    setPasswordSuccess("");

    if (!currentPassword) {
      setPasswordError("Vui lòng nhập mật khẩu hiện tại.");
      return;
    }
    if (newPassword.length < 12 || newPassword.length > 128) {
      setPasswordError("Mật khẩu mới phải có độ dài từ 12 đến 128 ký tự.");
      return;
    }
    if (!newPassword.trim()) {
      setPasswordError("Mật khẩu mới không được chỉ gồm khoảng trắng.");
      return;
    }
    if (newPassword === currentPassword) {
      setPasswordError("Mật khẩu mới phải khác mật khẩu hiện tại.");
      return;
    }
    if (newPassword !== confirmPassword) {
      setPasswordError("Xác nhận mật khẩu mới chưa khớp.");
      return;
    }

    setIsChangingPassword(true);
    try {
      await postAuthChangePassword({
        current_password: currentPassword,
        new_password: newPassword,
      });
      setCurrentPassword("");
      setNewPassword("");
      setConfirmPassword("");
      setPasswordSuccess(
        "Đã đổi mật khẩu thành công. Các phiên đăng nhập cũ đã được thu hồi.",
      );
      void loadSessions();
    } catch (error) {
      setPasswordError(
        formatSettingActionError(
          error,
          "Không thể đổi mật khẩu lúc này. Vui lòng thử lại.",
        ),
      );
    } finally {
      setIsChangingPassword(false);
    }
  };

  const handleRevokeOwnSession = async (sessionId: string) => {
    if (revokingSessionId) {
      return;
    }
    setRevokingSessionId(sessionId);
    setSessionsNotice("");
    setSessionsError("");
    try {
      const resp = await revokeOwnSession(sessionId);
      if (resp.revoked_current) {
        window.location.replace("/login");
        return;
      }
      setSessionsNotice("Đã thu hồi phiên đăng nhập được chọn.");
      await loadSessions();
    } catch (error) {
      setSessionsError(
        formatSettingActionError(
          error,
          "Không thể thu hồi phiên đăng nhập. Vui lòng thử lại.",
        ),
      );
    } finally {
      setRevokingSessionId(null);
    }
  };

  const handleUsersSearchSubmit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    setUsersPage(1);
    setUsersQueryApplied(usersQueryInput.trim());
  };

  const handleCreateUserSubmit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (!canManageUsers || isCreatingUser) {
      return;
    }

    setCreateError("");
    const normalizedUsername = newUsername.trim().toLowerCase();
    const cleanedDisplay = newDisplayName.trim();

    if (!/^[a-z0-9._@-]{3,64}$/.test(normalizedUsername)) {
      setCreateError(
        "Tên đăng nhập dài 3–64 ký tự, chỉ gồm chữ thường, số hoặc . _ @ -.",
      );
      return;
    }
    if (!cleanedDisplay || cleanedDisplay.length > 120) {
      setCreateError("Tên hiển thị phải dài từ 1 đến 120 ký tự.");
      return;
    }
    if (tempPassword.length < 12 || tempPassword.length > 128 || !tempPassword.trim()) {
      setCreateError("Mật khẩu tạm phải có từ 12 đến 128 ký tự.");
      return;
    }

    const effectiveScopeMode: LocationAccessMode =
      newRole === "admin"
        ? "ALL_LOCATIONS"
        : isBranchScopedRole(newRole)
          ? "SCOPED"
          : newScopeMode;
    if (effectiveScopeMode === "SCOPED" && newLocationIds.length === 0) {
      setCreateError(
        "Vui lòng chọn ít nhất một chi nhánh hoạt động để phân công cho tài khoản này.",
      );
      return;
    }

    setIsCreatingUser(true);
    try {
      const created = await createMemberUser({
        username: normalizedUsername,
        display_name: cleanedDisplay,
        role: newRole,
        temporary_password: tempPassword,
        location_access_mode: effectiveScopeMode,
        location_ids: effectiveScopeMode === "SCOPED" ? newLocationIds : [],
      });
      setCreatedCredentialOnce({
        username: created.username,
        displayName: created.display_name,
        role: created.role,
        temporaryPassword: tempPassword,
        branchNames: created.assigned_locations.map((loc) => loc.location_name),
      });
      setNewUsername("");
      setNewDisplayName("");
      setNewRole("branch_manager");
      setNewScopeMode("SCOPED");
      setNewLocationIds([]);
      setTempPassword("");
      setShowTempPassword(false);
      setCreateOpen(false);
      setUsersActionNotice(`Đã tạo tài khoản @${created.username} và phân công chi nhánh.`);
      setUsersActionError("");
      await loadUsers();
    } catch (error) {
      setCreateError(
        formatSettingActionError(
          error,
          "Không thể tạo tài khoản thành viên. Vui lòng thử lại.",
        ),
      );
    } finally {
      setIsCreatingUser(false);
    }
  };

  const handleOpenBranchEditor = (member: AuthUserSummary) => {
    setEditingBranchUserId(member.id);
    setEditBranchMode(
      isBranchScopedRole(member.role) ? "SCOPED" : member.location_access_mode,
    );
    setEditBranchIds(member.assigned_locations.map((loc) => loc.location_id));
    setUsersActionError("");
  };

  const handleSaveBranchAssignment = async (member: AuthUserSummary) => {
    if (!canManageUsers || busyUserId !== null) {
      return;
    }
    const modeToSave: LocationAccessMode =
      member.role === "admin"
        ? "ALL_LOCATIONS"
        : isBranchScopedRole(member.role)
          ? "SCOPED"
          : editBranchMode;
    if (modeToSave === "SCOPED" && editBranchIds.length === 0) {
      setUsersActionError(
        "Vui lòng chọn ít nhất một chi nhánh hoạt động cho tài khoản giới hạn chi nhánh.",
      );
      return;
    }
    setBusyUserId(member.id);
    setUsersActionError("");
    setUsersActionNotice("");
    try {
      await updateMemberUser(member.id, {
        location_access_mode: modeToSave,
        location_ids: modeToSave === "SCOPED" ? editBranchIds : [],
      });
      setEditingBranchUserId(null);
      setUsersActionNotice(
        `Đã cập nhật chi nhánh phụ trách cho @${member.username} và thu hồi các phiên đăng nhập cũ.`,
      );
      await loadUsers();
    } catch (error) {
      setUsersActionError(
        formatSettingActionError(
          error,
          "Không thể cập nhật phạm vi chi nhánh cho tài khoản này.",
        ),
      );
    } finally {
      setBusyUserId(null);
    }
  };

  const handleUpdateUserRole = async (member: AuthUserSummary, nextRole: UserRole) => {
    if (!canManageUsers || busyUserId !== null || member.role === nextRole) {
      return;
    }
    setBusyUserId(member.id);
    setUsersActionError("");
    setUsersActionNotice("");
    try {
      await updateMemberUser(member.id, { role: nextRole });
      setUsersActionNotice(
        `Đã cập nhật vai trò của @${member.username} sang ${getRoleLabel(nextRole)}.`,
      );
      await loadUsers();
    } catch (error) {
      setUsersActionError(
        formatSettingActionError(
          error,
          "Không thể thay đổi vai trò của tài khoản này.",
        ),
      );
    } finally {
      setBusyUserId(null);
    }
  };

  const handleToggleUserActive = async (member: AuthUserSummary) => {
    if (!canManageUsers || busyUserId !== null) {
      return;
    }
    setBusyUserId(member.id);
    setUsersActionError("");
    setUsersActionNotice("");
    const nextActive = !member.is_active;
    try {
      await updateMemberUser(member.id, { is_active: nextActive });
      if (!nextActive && member.id === user.id) {
        window.location.replace("/login");
        return;
      }
      setUsersActionNotice(
        nextActive
          ? `Đã mở khóa tài khoản @${member.username}.`
          : `Đã khóa tài khoản @${member.username} và thu hồi toàn bộ phiên đang hoạt động.`,
      );
      await loadUsers();
    } catch (error) {
      setUsersActionError(
        formatSettingActionError(
          error,
          "Không thể cập nhật trạng thái khóa/mở của tài khoản.",
        ),
      );
    } finally {
      setBusyUserId(null);
    }
  };

  const handleAdminRevokeSessions = async (member: AuthUserSummary) => {
    if (!canManageUsers || busyUserId !== null) {
      return;
    }
    setBusyUserId(member.id);
    setUsersActionError("");
    setUsersActionNotice("");
    try {
      const resp = await revokeUserSessions(member.id);
      if (resp.revoked_current) {
        window.location.replace("/login");
        return;
      }
      setUsersActionNotice(
        `Đã thu hồi ${formatNumberVi(resp.revoked_count)} phiên của @${member.username}.`,
      );
      await loadUsers();
    } catch (error) {
      setUsersActionError(
        formatSettingActionError(
          error,
          "Không thể thu hồi phiên của thành viên này.",
        ),
      );
    } finally {
      setBusyUserId(null);
    }
  };

  const handleIssueRecoveryHandoff = async (member: AuthUserSummary) => {
    if (!canManageUsers || busyUserId !== null) {
      return;
    }
    setBusyUserId(member.id);
    setUsersActionError("");
    setUsersActionNotice("");
    try {
      const issued = await issueAdminRecoveryHandoff(member.id);
      setRecoveryHandoffOnce(issued);
      setUsersActionNotice(
        `Đã cấp mã khôi phục một lần cho @${member.username}. Mã chỉ hiển thị một lần ngay bên trên.`,
      );
    } catch (error) {
      setUsersActionError(
        formatSettingActionError(
          error,
          "Không thể cấp mã khôi phục cho tài khoản này.",
        ),
      );
    } finally {
      setBusyUserId(null);
    }
  };

  return (
    <div className="space-y-5">
      {/* Unified 1-Line Tab & Role Context Bar */}
      <div className="flex flex-col gap-2.5 rounded-xl border border-border bg-surface p-2 xl:flex-row xl:items-center xl:justify-between">
        <div
          role="tablist"
          aria-label="Phân khu cài đặt tài khoản"
          className="flex items-center gap-1 overflow-x-auto"
        >
          <button
            type="button"
            role="tab"
            id="settings-tab-account"
            aria-selected={activeTab === "account"}
            onClick={() => setActiveTab("account")}
            className={cn(
              "inline-flex shrink-0 cursor-pointer items-center gap-1.5 whitespace-nowrap rounded-lg px-3 py-1.5 text-xs font-semibold transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary",
              activeTab === "account"
                ? "bg-primary text-white shadow-2xs"
                : "text-text-secondary hover:bg-neutral hover:text-on-surface",
            )}
          >
            <UserCircle2 className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
            <span>Tài khoản cá nhân</span>
          </button>

          <button
            type="button"
            role="tab"
            id="settings-tab-sessions"
            aria-selected={activeTab === "sessions"}
            onClick={() => setActiveTab("sessions")}
            className={cn(
              "inline-flex shrink-0 cursor-pointer items-center gap-1.5 whitespace-nowrap rounded-lg px-3 py-1.5 text-xs font-semibold transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary",
              activeTab === "sessions"
                ? "bg-primary text-white shadow-2xs"
                : "text-text-secondary hover:bg-neutral hover:text-on-surface",
            )}
          >
            <Laptop className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
            <span>Phiên đăng nhập</span>
          </button>

          <button
            type="button"
            role="tab"
            id="settings-tab-requests"
            aria-selected={activeTab === "requests"}
            onClick={() => setActiveTab("requests")}
            className={cn(
              "inline-flex shrink-0 cursor-pointer items-center gap-1.5 whitespace-nowrap rounded-lg px-3 py-1.5 text-xs font-semibold transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary",
              activeTab === "requests"
                ? "bg-primary text-white shadow-2xs"
                : "text-text-secondary hover:bg-neutral hover:text-on-surface",
            )}
          >
            <KeyRound className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
            <span>Yêu cầu quyền</span>
          </button>

          {canManageOwnBranchStaff ? (
            <button
              type="button"
              role="tab"
              id="settings-tab-branch-staff"
              aria-selected={activeTab === "branch-staff"}
              onClick={() => setActiveTab("branch-staff")}
              className={cn(
                "inline-flex shrink-0 cursor-pointer items-center gap-1.5 whitespace-nowrap rounded-lg px-3 py-1.5 text-xs font-semibold transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary",
                activeTab === "branch-staff"
                  ? "bg-primary text-white shadow-2xs"
                  : "text-text-secondary hover:bg-neutral hover:text-on-surface",
              )}
            >
              <Users className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
              <span>Nhân viên chi nhánh tôi</span>
            </button>
          ) : null}

          {canManageUsers ? (
            <>
              <button
                type="button"
                role="tab"
                id="settings-tab-users"
                aria-selected={activeTab === "users"}
                onClick={() => setActiveTab("users")}
                className={cn(
                  "inline-flex shrink-0 cursor-pointer items-center gap-1.5 whitespace-nowrap rounded-lg px-3 py-1.5 text-xs font-semibold transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary",
                  activeTab === "users"
                    ? "bg-primary text-white shadow-2xs"
                    : "text-text-secondary hover:bg-neutral hover:text-on-surface",
                )}
              >
                <Users className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
                <span>Quản lý thành viên</span>
              </button>
              <button
                type="button"
                role="tab"
                id="settings-tab-policies"
                aria-selected={activeTab === "policies"}
                onClick={() => setActiveTab("policies")}
                className={cn(
                  "inline-flex shrink-0 cursor-pointer items-center gap-1.5 whitespace-nowrap rounded-lg px-3 py-1.5 text-xs font-semibold transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary",
                  activeTab === "policies"
                    ? "bg-primary text-white shadow-2xs"
                    : "text-text-secondary hover:bg-neutral hover:text-on-surface",
                )}
              >
                <ShieldCheck className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
                <span>Liên kết &amp; Bảo mật</span>
              </button>
            </>
          ) : null}
        </div>

        <div className="flex flex-wrap items-center gap-2 px-1 text-xs text-text-secondary xl:shrink-0 xl:px-0">
          <Badge variant={getRoleBadgeVariant(user.role)} className="whitespace-nowrap">
            <ShieldCheck className="h-3 w-3" aria-hidden="true" />
            <span>{getRoleLabel(user.role)}</span>
          </Badge>
          <span className="text-xs text-text-secondary">
            {canManageUsers
              ? "Hồ sơ cá nhân, phân quyền thành viên & chính sách bảo mật"
              : "Hồ sơ cá nhân, phiên đăng nhập & đề xuất cấp quyền"}
          </span>
        </div>
      </div>

      {/* TAB 1: ACCOUNT & PASSWORD */}
      {activeTab === "account" ? (
        <div
          role="tabpanel"
          aria-labelledby="settings-tab-account"
          className="space-y-5"
        >
          {/* Compact Role & Capabilities Summary */}
          <Card>
            <CardContent className="grid grid-cols-1 gap-4 p-4 lg:grid-cols-12 lg:items-center">
              <div className="flex items-start gap-3 lg:col-span-6">
                <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-primary-soft text-primary">
                  <UserCircle2 className="h-5 w-5" aria-hidden="true" />
                </div>
                <div className="min-w-0 space-y-1">
                  <div className="flex flex-wrap items-center gap-2">
                    <p className="truncate text-sm font-semibold text-on-surface">
                      {user.display_name}
                    </p>
                    <span className="font-mono text-xs text-text-muted">
                      @{user.username}
                    </span>
                    <Badge variant={getRoleBadgeVariant(user.role)}>
                      {getRoleLabel(user.role)}
                    </Badge>
                  </div>
                  <p className="text-xs leading-relaxed text-text-secondary">
                    {getRoleDescription(user.role)}
                  </p>
                </div>
              </div>

              {saasCaps ? (
                <div
                  data-testid="settings-saas-capabilities-card"
                  className="space-y-2 rounded-xl border border-border bg-neutral/60 p-3 text-xs lg:col-span-6"
                >
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <p className="font-semibold text-on-surface">
                      {saasCaps.brand_display_name} · Không gian: {saasCaps.workspace_name}
                    </p>
                    <Badge variant="neutral">{saasCaps.plan_name_vi}</Badge>
                  </div>
                  <div className="flex flex-wrap gap-1.5 pt-0.5 text-[11px]">
                    {saasCaps.role_capabilities.slice(0, 6).map((item) => (
                      <span
                        key={item.capability_key}
                        className={cn(
                          "inline-flex items-center gap-1 rounded-md border px-2 py-0.5",
                          item.allowed
                            ? "border-success-border bg-success-bg/60 text-success-text"
                            : "border-border bg-surface text-text-muted",
                        )}
                      >
                        <span>{item.label_vi}:</span>
                        <strong>{item.allowed ? "Mở" : "Giới hạn"}</strong>
                      </span>
                    ))}
                  </div>
                </div>
              ) : null}
            </CardContent>
          </Card>

          {identityWs ? (
            <SelfProfileAndMfaPanel
              workspace={identityWs}
              onReload={handleIdentityReload}
            />
          ) : null}

          <Card>
            <CardHeader className="pb-3">
              <CardTitle>Đổi mật khẩu đăng nhập</CardTitle>
              <p className="text-xs text-text-secondary">
                Khi đổi mật khẩu thành công, toàn bộ phiên đăng nhập trên các thiết bị khác sẽ tự động đăng xuất.
              </p>
            </CardHeader>
            <CardContent>
              <form onSubmit={(e) => void handleChangePassword(e)} className="space-y-4" noValidate>
                {passwordError ? (
                  <div
                    role="alert"
                    className="flex items-start gap-2 rounded-xl border border-danger-border bg-danger-bg px-3.5 py-2.5 text-xs text-danger-text"
                  >
                    <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
                    <span>{passwordError}</span>
                  </div>
                ) : null}

                {passwordSuccess ? (
                  <div
                    role="status"
                    className="flex items-start gap-2 rounded-xl border border-success-border bg-success-bg px-3.5 py-2.5 text-xs text-success-text"
                  >
                    <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
                    <span>{passwordSuccess}</span>
                  </div>
                ) : null}

                <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
                  <div className="space-y-1.5">
                    <label
                      htmlFor="settings-current-password"
                      className="block text-xs font-semibold text-on-surface"
                    >
                      Mật khẩu hiện tại
                    </label>
                    <input
                      id="settings-current-password"
                      type="password"
                      autoComplete="current-password"
                      value={currentPassword}
                      disabled={isChangingPassword}
                      onChange={(e) => setCurrentPassword(e.target.value)}
                      placeholder="Nhập mật khẩu đang dùng"
                      className="h-9 w-full rounded-lg border border-border-strong bg-surface px-3 text-xs text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary disabled:opacity-60"
                    />
                  </div>

                  <div className="space-y-1.5">
                    <label
                      htmlFor="settings-new-password"
                      className="block text-xs font-semibold text-on-surface"
                    >
                      Mật khẩu mới
                    </label>
                    <input
                      id="settings-new-password"
                      type="password"
                      autoComplete="new-password"
                      value={newPassword}
                      disabled={isChangingPassword}
                      onChange={(e) => setNewPassword(e.target.value)}
                      placeholder="Tối thiểu 12 ký tự"
                      className="h-9 w-full rounded-lg border border-border-strong bg-surface px-3 text-xs text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary disabled:opacity-60"
                    />
                  </div>

                  <div className="space-y-1.5">
                    <label
                      htmlFor="settings-confirm-password"
                      className="block text-xs font-semibold text-on-surface"
                    >
                      Xác nhận mật khẩu mới
                    </label>
                    <input
                      id="settings-confirm-password"
                      type="password"
                      autoComplete="new-password"
                      value={confirmPassword}
                      disabled={isChangingPassword}
                      onChange={(e) => setConfirmPassword(e.target.value)}
                      placeholder="Nhập lại mật khẩu mới"
                      className="h-9 w-full rounded-lg border border-border-strong bg-surface px-3 text-xs text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary disabled:opacity-60"
                    />
                  </div>
                </div>

                <div className="flex justify-end">
                  <Button type="submit" variant="primary" size="sm" disabled={isChangingPassword}>
                    {isChangingPassword ? (
                      <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
                    ) : (
                      <KeyRound className="h-4 w-4" aria-hidden="true" />
                    )}
                    <span>{isChangingPassword ? "Đang cập nhật..." : "Cập nhật mật khẩu"}</span>
                  </Button>
                </div>
              </form>
            </CardContent>
          </Card>
        </div>
      ) : null}

      {/* TAB 2: PERSONAL SESSIONS */}
      {activeTab === "sessions" ? (
        <Card role="tabpanel" aria-labelledby="settings-tab-sessions">
          <CardHeader className="flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
            <div>
              <CardTitle>Phiên đăng nhập đang hoạt động</CardTitle>
              <p className="mt-1 text-xs text-text-secondary">
                Kiểm tra các phiên đang mở cho tài khoản của bạn và thu hồi khi cần thiết.
              </p>
            </div>
            <Button
              variant="outline"
              size="sm"
              onClick={() => void Promise.all([loadSessions(), loadIdentityWorkspaces()])}
              className="self-start sm:self-auto"
            >
              <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />
              <span>Làm mới</span>
            </Button>
          </CardHeader>
          <CardContent className="space-y-4">
            {sessionsNotice ? (
              <div
                role="status"
                className="flex items-center gap-2 rounded-xl border border-success-border bg-success-bg px-4 py-2.5 text-xs text-success-text"
              >
                <CheckCircle2 className="h-4 w-4 shrink-0" aria-hidden="true" />
                <span>{sessionsNotice}</span>
              </div>
            ) : null}

            {sessionsStatus === "loading" ? (
              <div className="space-y-3" aria-label="Đang tải phiên đăng nhập">
                <Skeleton className="h-12 w-full rounded-lg" />
                <Skeleton className="h-12 w-full rounded-lg" />
              </div>
            ) : sessionsStatus === "error" ? (
              <div
                role="alert"
                className="flex flex-col gap-3 rounded-xl border border-danger-border bg-danger-bg p-4 text-xs text-danger-text sm:flex-row sm:items-center sm:justify-between"
              >
                <div className="flex items-start gap-2">
                  <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
                  <span>{sessionsError}</span>
                </div>
                <Button variant="outline" size="sm" onClick={() => void loadSessions()}>
                  <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />
                  <span>Thử lại</span>
                </Button>
              </div>
            ) : sessions.length === 0 ? (
              <div className="rounded-xl border border-dashed border-border bg-neutral px-6 py-10 text-center text-xs text-text-secondary">
                Chưa có phiên đăng nhập nào đang hoạt động.
              </div>
            ) : (
              <div className="space-y-3">
                {identityWs?.session_policy ? (
                  <div className="rounded-xl border border-border bg-neutral px-3.5 py-2 text-xs text-text-secondary">
                    Chính sách phiên: tối đa{" "}
                    <strong className="text-on-surface">
                      {formatNumberVi(identityWs.session_policy.max_concurrent_sessions_per_user)}
                    </strong>{" "}
                    phiên đồng thời · Thời hạn tối đa{" "}
                    <strong className="text-on-surface">
                      {formatNumberVi(identityWs.session_policy.session_max_ttl_hours)}
                    </strong>{" "}
                    giờ
                    {identityWs.session_policy.lock_on_ip_change
                      ? " · Tự động khóa nếu đổi địa chỉ mạng"
                      : ""}
                    .
                  </div>
                ) : null}

                {(identityWs ? identityWs.sessions : sessions).map((item) => {
                  const enriched = isIdentitySessionDeviceItem(item) ? item : null;
                  return (
                    <div
                      key={item.session_id}
                      className="flex flex-col gap-3 rounded-xl border border-border bg-surface p-4 text-xs sm:flex-row sm:items-center sm:justify-between"
                    >
                      <div className="space-y-1.5">
                        <div className="flex flex-wrap items-center gap-2">
                          <Badge variant={item.is_current ? "teal" : "neutral"}>
                            {item.is_current ? "Phiên hiện tại" : "Phiên khác"}
                          </Badge>
                          {enriched ? (
                            <span className="font-semibold text-on-surface">
                              {enriched.device_label}
                            </span>
                          ) : null}
                          {enriched ? (
                            <Badge variant={enriched.mfa_verified ? "success" : "neutral"}>
                              {getAuthMethodLabelVi(enriched.auth_method)}
                            </Badge>
                          ) : null}
                          <span className="font-medium text-text-secondary">
                            Địa chỉ: {item.client_ip || "Nội bộ"}
                          </span>
                        </div>
                        <p className="flex flex-wrap items-center gap-2 text-text-secondary tabular-nums">
                          <span className="inline-flex items-center gap-1">
                            <Clock className="h-3.5 w-3.5" aria-hidden="true" />
                            Đăng nhập: {formatDateTimeVi(item.created_at)}
                          </span>
                          {enriched ? (
                            <>
                              <span aria-hidden="true">·</span>
                              <span>Hoạt động gần nhất: {formatDateTimeVi(enriched.last_seen_at)}</span>
                            </>
                          ) : null}
                          <span aria-hidden="true">·</span>
                          <span>Hết hạn: {formatDateTimeVi(item.expires_at)}</span>
                        </p>
                      </div>

                      <Button
                        variant="outline"
                        size="sm"
                        disabled={revokingSessionId !== null}
                        onClick={() => void handleRevokeOwnSession(item.session_id)}
                        className={cn(
                          "self-start sm:self-auto",
                          !item.is_current &&
                            "border-danger-border text-danger-text hover:bg-danger-bg",
                        )}
                      >
                        <LogOut className="h-3.5 w-3.5" aria-hidden="true" />
                        <span>
                          {item.is_current ? "Thu hồi & đăng xuất" : "Thu hồi phiên"}
                        </span>
                      </Button>
                    </div>
                  );
                })}
              </div>
            )}
          </CardContent>
        </Card>
      ) : null}

      {/* TAB 3: ADMIN USER MANAGEMENT */}
      {activeTab === "users" && canManageUsers ? (
        <div role="tabpanel" aria-labelledby="settings-tab-users" className="space-y-4">
          {recoveryHandoffOnce ? (
            <div
              role="status"
              data-testid="recovery-handoff-banner"
              className="space-y-3 rounded-xl border border-warning-border bg-warning-bg p-4 text-xs text-warning-text"
            >
              <div className="flex items-start justify-between gap-2">
                <div className="space-y-1">
                  <p className="text-sm font-semibold">
                    Đã cấp mã khôi phục dùng một lần cho @{recoveryHandoffOnce.username}
                  </p>
                  <p>
                    Gửi mã này trực tiếp cho thành viên để đặt lại mật khẩu tại màn hình đăng nhập. Mã có hiệu lực đến{" "}
                    {formatDateTimeVi(recoveryHandoffOnce.expires_at)} và chỉ hiển thị một lần.
                  </p>
                </div>
                <Button
                  variant="ghost"
                  size="icon"
                  aria-label="Đóng mã khôi phục"
                  onClick={() => setRecoveryHandoffOnce(null)}
                >
                  <X className="h-4 w-4" aria-hidden="true" />
                </Button>
              </div>
              <div className="rounded-lg border border-warning-border bg-surface px-3.5 py-2.5 text-on-surface">
                <span className="text-text-muted">Mã khôi phục một lần: </span>
                <code
                  data-testid="recovery-handoff-code"
                  className="font-mono font-semibold select-all"
                >
                  {recoveryHandoffOnce.one_time_recovery_code}
                </code>
              </div>
            </div>
          ) : null}

          {createdCredentialOnce ? (
            <div
              role="status"
              className="space-y-3 rounded-xl border border-warning-border bg-warning-bg p-4 text-xs text-warning-text"
            >
              <div className="flex items-start justify-between gap-2">
                <div className="space-y-1">
                  <p className="text-sm font-semibold">
                    Đã tạo tài khoản @{createdCredentialOnce.username} ({getRoleLabel(createdCredentialOnce.role)})
                    {createdCredentialOnce.branchNames.length > 0
                      ? ` · ${createdCredentialOnce.branchNames.join(", ")}`
                      : ""}
                  </p>
                  <p>
                    Mật khẩu tạm dưới đây chỉ hiển thị một lần. Thành viên bắt buộc đổi mật khẩu mới ngay trong lần đăng nhập đầu tiên.
                  </p>
                </div>
                <Button
                  variant="ghost"
                  size="icon"
                  aria-label="Đóng thông báo mật khẩu tạm"
                  onClick={() => setCreatedCredentialOnce(null)}
                >
                  <X className="h-4 w-4" aria-hidden="true" />
                </Button>
              </div>
              <div className="rounded-lg border border-warning-border bg-surface px-3.5 py-2.5 text-on-surface">
                <span className="text-text-muted">Mật khẩu tạm: </span>
                <code className="font-mono font-semibold select-all">
                  {createdCredentialOnce.temporaryPassword}
                </code>
              </div>
            </div>
          ) : null}

          <Card>
            <CardHeader className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
              <div>
                <CardTitle>Quản lý tài khoản thành viên</CardTitle>
                <p className="mt-1 text-xs text-text-secondary">
                  Tạo tài khoản mới, phân vai trò sử dụng, khóa hoặc thu hồi phiên đăng nhập khi cần thiết.
                </p>
              </div>
              <div className="flex flex-wrap items-center gap-2">
                <Button
                  variant="outline"
                  size="sm"
                  onClick={() => void loadUsers()}
                >
                  <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />
                  <span>Làm mới</span>
                </Button>
                <Button
                  variant="primary"
                  size="sm"
                  onClick={() => {
                    setCreateError("");
                    setCreateOpen((prev) => !prev);
                  }}
                >
                  <Plus className="h-4 w-4" aria-hidden="true" />
                  <span>{createOpen ? "Đóng biểu mẫu" : "Tạo thành viên mới"}</span>
                </Button>
              </div>
            </CardHeader>

            <CardContent className="space-y-5">
              {/* Provisioning Modal/Inline Card */}
              {createOpen ? (
                <form
                  onSubmit={(e) => void handleCreateUserSubmit(e)}
                  className="space-y-4 rounded-xl border border-[#C7D7FE] bg-neutral p-4 sm:p-5"
                  noValidate
                >
                  <div className="flex items-center justify-between gap-2">
                    <div>
                      <h3 className="text-sm font-semibold text-on-surface">
                        Tạo tài khoản thành viên mới
                      </h3>
                      <p className="mt-0.5 text-xs text-text-secondary">
                        Hệ thống chưa gửi thư điện tử tự động; mật khẩu tạm sẽ hiển thị một lần sau khi tạo để bạn gửi trực tiếp.
                      </p>
                    </div>
                    <Button
                      type="button"
                      variant="ghost"
                      size="icon"
                      aria-label="Đóng biểu mẫu tạo tài khoản"
                      onClick={() => setCreateOpen(false)}
                    >
                      <X className="h-4 w-4" aria-hidden="true" />
                    </Button>
                  </div>

                  {createError ? (
                    <div
                      role="alert"
                      className="flex items-start gap-2 rounded-lg border border-danger-border bg-danger-bg px-3 py-2 text-xs text-danger-text"
                    >
                      <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
                      <span>{createError}</span>
                    </div>
                  ) : null}

                  <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
                    <div className="space-y-1.5">
                      <label
                        htmlFor="create-user-username"
                        className="block text-xs font-semibold text-on-surface"
                      >
                        Tên đăng nhập
                      </label>
                      <input
                        id="create-user-username"
                        type="text"
                        value={newUsername}
                        disabled={isCreatingUser}
                        onChange={(e) => setNewUsername(e.target.value)}
                        placeholder="Ví dụ: quanly.cua.hang"
                        className="h-10 w-full rounded-lg border border-border-strong bg-surface px-3 text-sm text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                      />
                    </div>

                    <div className="space-y-1.5">
                      <label
                        htmlFor="create-user-display"
                        className="block text-xs font-semibold text-on-surface"
                      >
                        Tên hiển thị
                      </label>
                      <input
                        id="create-user-display"
                        type="text"
                        value={newDisplayName}
                        disabled={isCreatingUser}
                        onChange={(e) => setNewDisplayName(e.target.value)}
                        placeholder="Ví dụ: Nguyễn Văn A"
                        className="h-10 w-full rounded-lg border border-border-strong bg-surface px-3 text-sm text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                      />
                    </div>

                    <div className="space-y-1.5">
                      <label
                        htmlFor="create-user-role"
                        className="block text-xs font-semibold text-on-surface"
                      >
                        Vai trò
                      </label>
                      <div className="relative">
                        <select
                          id="create-user-role"
                          value={newRole}
                          disabled={isCreatingUser}
                          onChange={(e) => {
                            const nextRole = e.target.value as UserRole;
                            setNewRole(nextRole);
                            if (nextRole === "admin") {
                              setNewScopeMode("ALL_LOCATIONS");
                              setNewLocationIds([]);
                            } else if (isBranchScopedRole(nextRole)) {
                              setNewScopeMode("SCOPED");
                              if (newLocationIds.length === 0 && activeBranches[0]) {
                                setNewLocationIds([activeBranches[0].location_id]);
                              }
                            }
                          }}
                          className="h-10 w-full appearance-none rounded-lg border border-border-strong bg-surface pl-3 pr-8 text-sm text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                        >
                          {USER_ROLE_OPTIONS.map((opt) => (
                            <option key={opt.value} value={opt.value}>
                              {opt.label}
                            </option>
                          ))}
                        </select>
                        <ChevronDown
                          className="pointer-events-none absolute right-2.5 top-1/2 h-4 w-4 -translate-y-1/2 text-text-muted"
                          aria-hidden="true"
                        />
                      </div>
                      <div className="rounded-lg border border-border bg-surface px-3 py-2 text-[11px] leading-relaxed text-text-secondary">
                        <p className="font-semibold text-on-surface">
                          Phạm vi quyền: {getRoleScopeSummary(newRole)}
                        </p>
                        <p className="mt-0.5">{getRoleDescription(newRole)}</p>
                      </div>
                    </div>

                    <div className="space-y-1.5">
                      <label
                        htmlFor="create-user-password"
                        className="block text-xs font-semibold text-on-surface"
                      >
                        Mật khẩu tạm (tối thiểu 12 ký tự)
                      </label>
                      <div className="flex gap-2">
                        <div className="relative flex-1">
                          <input
                            id="create-user-password"
                            type={showTempPassword ? "text" : "password"}
                            value={tempPassword}
                            disabled={isCreatingUser}
                            onChange={(e) => setTempPassword(e.target.value)}
                            placeholder="Nhập hoặc tạo ngẫu nhiên"
                            className="h-10 w-full rounded-lg border border-border-strong bg-surface pr-9 pl-3 text-sm text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                          />
                          <button
                            type="button"
                            aria-label={showTempPassword ? "Ẩn mật khẩu tạm" : "Hiện mật khẩu tạm"}
                            onClick={() => setShowTempPassword((prev) => !prev)}
                            className="absolute inset-y-0 right-0 flex w-9 cursor-pointer items-center justify-center text-text-muted hover:text-on-surface"
                          >
                            {showTempPassword ? (
                              <EyeOff className="h-4 w-4" aria-hidden="true" />
                            ) : (
                              <Eye className="h-4 w-4" aria-hidden="true" />
                            )}
                          </button>
                        </div>
                        <Button
                          type="button"
                          variant="outline"
                          size="md"
                          disabled={isCreatingUser}
                          onClick={() => {
                            setTempPassword(generateTemporaryPassword(14));
                          }}
                        >
                          <Wand2 className="h-4 w-4" aria-hidden="true" />
                          <span>Tạo ngẫu nhiên</span>
                        </Button>
                      </div>
                    </div>
                  </div>

                  {/* Step-1 Branch Scope Assignment */}
                  {newRole !== "admin" ? (
                    <div className="space-y-2.5 rounded-xl border border-border bg-surface p-3.5 text-xs">
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <span className="flex items-center gap-1.5 font-semibold text-on-surface">
                          <MapPin className="h-3.5 w-3.5 text-primary" aria-hidden="true" />
                          <span>
                            {isBranchScopedRole(newRole)
                              ? "Chi nhánh phụ trách (bắt buộc chọn ít nhất 1 chi nhánh)"
                              : "Phạm vi chi nhánh được phép xem"}
                          </span>
                        </span>
                        {!isBranchScopedRole(newRole) ? (
                          <div className="flex items-center gap-3">
                            <label className="inline-flex cursor-pointer items-center gap-1.5">
                              <input
                                type="radio"
                                name="create-scope-mode"
                                checked={newScopeMode === "ALL_LOCATIONS"}
                                onChange={() => {
                                  setNewScopeMode("ALL_LOCATIONS");
                                  setNewLocationIds([]);
                                }}
                              />
                              <span>Toàn bộ chuỗi</span>
                            </label>
                            <label className="inline-flex cursor-pointer items-center gap-1.5">
                              <input
                                type="radio"
                                name="create-scope-mode"
                                checked={newScopeMode === "SCOPED"}
                                onChange={() => setNewScopeMode("SCOPED")}
                              />
                              <span>Giới hạn chi nhánh</span>
                            </label>
                          </div>
                        ) : (
                          <Badge variant="teal">Khóa chặt theo chi nhánh</Badge>
                        )}
                      </div>

                      {isBranchScopedRole(newRole) || newScopeMode === "SCOPED" ? (
                        activeBranches.length === 0 ? (
                          <p className="text-danger-text">
                            Chưa có chi nhánh hoạt động nào để gán. Vui lòng tạo chi nhánh tại mục Chi nhánh &amp; Cửa hàng trước.
                          </p>
                        ) : (
                          <div className="grid grid-cols-1 gap-2 sm:grid-cols-2 lg:grid-cols-3">
                            {activeBranches.map((branch) => {
                              const checked = newLocationIds.includes(branch.location_id);
                              return (
                                <label
                                  key={branch.location_id}
                                  className={cn(
                                    "flex cursor-pointer items-center gap-2 rounded-lg border px-3 py-2 transition-colors",
                                    checked
                                      ? "border-primary bg-primary-soft/60 text-on-surface"
                                      : "border-border bg-neutral/40 text-text-secondary hover:bg-neutral",
                                  )}
                                >
                                  <input
                                    type="checkbox"
                                    checked={checked}
                                    disabled={isCreatingUser}
                                    onChange={() =>
                                      setNewLocationIds((prev) =>
                                        prev.includes(branch.location_id)
                                          ? prev.filter((id) => id !== branch.location_id)
                                          : [...prev, branch.location_id],
                                      )
                                    }
                                  />
                                  <span className="truncate font-medium">
                                    {branch.location_name}
                                  </span>
                                </label>
                              );
                            })}
                          </div>
                        )
                      ) : (
                        <p className="text-text-muted">
                          Tài khoản này sẽ được phép xem dữ liệu của toàn bộ các chi nhánh hiện có.
                        </p>
                      )}
                    </div>
                  ) : null}

                  <div className="flex justify-end gap-2">
                    <Button
                      type="button"
                      variant="ghost"
                      size="md"
                      onClick={() => setCreateOpen(false)}
                    >
                      Hủy
                    </Button>
                    <Button type="submit" variant="primary" size="md" disabled={isCreatingUser}>
                      {isCreatingUser ? (
                        <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
                      ) : (
                        <Plus className="h-4 w-4" aria-hidden="true" />
                      )}
                      <span>{isCreatingUser ? "Đang tạo..." : "Xác nhận tạo tài khoản"}</span>
                    </Button>
                  </div>
                </form>
              ) : null}

              {/* Filter Bar */}
              <form
                onSubmit={handleUsersSearchSubmit}
                className="grid grid-cols-1 gap-3 rounded-xl border border-border bg-neutral p-3.5 sm:grid-cols-12"
              >
                <div className="relative sm:col-span-3">
                  <label htmlFor="users-search-input" className="sr-only">
                    Tìm theo tên đăng nhập hoặc tên hiển thị
                  </label>
                  <Search
                    className="pointer-events-none absolute top-1/2 left-3 h-4 w-4 -translate-y-1/2 text-text-muted"
                    aria-hidden="true"
                  />
                  <input
                    id="users-search-input"
                    type="text"
                    value={usersQueryInput}
                    onChange={(e) => setUsersQueryInput(e.target.value)}
                    placeholder="Tìm tên đăng nhập hoặc tên hiển thị..."
                    className="h-9 w-full rounded-lg border border-border-strong bg-surface pr-3 pl-9 text-xs text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                  />
                </div>

                <div className="relative sm:col-span-3">
                  <label htmlFor="users-role-filter" className="sr-only">
                    Lọc theo vai trò
                  </label>
                  <select
                    id="users-role-filter"
                    value={usersRoleFilter}
                    onChange={(e) => {
                      setUsersPage(1);
                      setUsersRoleFilter(e.target.value as UserRole | "");
                    }}
                    className="h-9 w-full appearance-none rounded-lg border border-border-strong bg-surface pl-2.5 pr-8 text-xs text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                  >
                    <option value="">Tất cả vai trò</option>
                    {USER_ROLE_OPTIONS.map((opt) => (
                      <option key={opt.value} value={opt.value}>
                        {opt.label}
                      </option>
                    ))}
                  </select>
                  <ChevronDown
                    className="pointer-events-none absolute right-2.5 top-1/2 h-4 w-4 -translate-y-1/2 text-text-muted"
                    aria-hidden="true"
                  />
                </div>

                <div className="relative sm:col-span-2">
                  <label htmlFor="users-location-filter" className="sr-only">
                    Lọc theo chi nhánh phụ trách
                  </label>
                  <select
                    id="users-location-filter"
                    value={usersLocationFilter}
                    onChange={(e) => {
                      setUsersPage(1);
                      setUsersLocationFilter(e.target.value);
                    }}
                    className="h-9 w-full appearance-none rounded-lg border border-border-strong bg-surface pl-2.5 pr-8 text-xs text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                  >
                    <option value="">Tất cả chi nhánh</option>
                    {activeBranches.map((branch) => (
                      <option key={branch.location_id} value={branch.location_id}>
                        {branch.location_name}
                      </option>
                    ))}
                  </select>
                  <ChevronDown
                    className="pointer-events-none absolute right-2.5 top-1/2 h-4 w-4 -translate-y-1/2 text-text-muted"
                    aria-hidden="true"
                  />
                </div>

                <div className="relative sm:col-span-2">
                  <label htmlFor="users-active-filter" className="sr-only">
                    Lọc theo trạng thái
                  </label>
                  <select
                    id="users-active-filter"
                    value={usersActiveFilter}
                    onChange={(e) => {
                      setUsersPage(1);
                      setUsersActiveFilter(
                        e.target.value as "all" | "active" | "locked",
                      );
                    }}
                    className="h-9 w-full appearance-none rounded-lg border border-border-strong bg-surface pl-2.5 pr-8 text-xs text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                  >
                    <option value="all">Mọi trạng thái</option>
                    <option value="active">Đang hoạt động</option>
                    <option value="locked">Đã khóa</option>
                  </select>
                  <ChevronDown
                    className="pointer-events-none absolute right-2.5 top-1/2 h-4 w-4 -translate-y-1/2 text-text-muted"
                    aria-hidden="true"
                  />
                </div>

                <div className="sm:col-span-2">
                  <Button type="submit" variant="outline" size="sm" className="h-9 w-full">
                    Tìm kiếm
                  </Button>
                </div>
              </form>

              {usersActionError ? (
                <div
                  role="alert"
                  className="flex items-start gap-2 rounded-xl border border-danger-border bg-danger-bg px-4 py-2.5 text-xs text-danger-text"
                >
                  <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
                  <span>{usersActionError}</span>
                </div>
              ) : null}

              {usersActionNotice ? (
                <div
                  role="status"
                  className="flex items-center gap-2 rounded-xl border border-success-border bg-success-bg px-4 py-2.5 text-xs text-success-text"
                >
                  <CheckCircle2 className="h-4 w-4 shrink-0" aria-hidden="true" />
                  <span>{usersActionNotice}</span>
                </div>
              ) : null}

              {usersStatus === "loading" ? (
                <div className="space-y-3" aria-label="Đang tải danh sách thành viên">
                  <Skeleton className="h-12 w-full rounded-lg" />
                  <Skeleton className="h-12 w-full rounded-lg" />
                </div>
              ) : usersStatus === "error" ? (
                <div
                  role="alert"
                  className="flex flex-col gap-3 rounded-xl border border-danger-border bg-danger-bg p-4 text-xs text-danger-text sm:flex-row sm:items-center sm:justify-between"
                >
                  <span>{usersError}</span>
                  <Button variant="outline" size="sm" onClick={() => void loadUsers()}>
                    <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />
                    <span>Thử lại</span>
                  </Button>
                </div>
              ) : usersData && usersData.items.length === 0 ? (
                <div className="rounded-xl border border-dashed border-border bg-neutral px-6 py-10 text-center text-xs text-text-secondary">
                  Không tìm thấy thành viên nào khớp điều kiện đang lọc.
                </div>
              ) : usersData ? (
                <div className="space-y-4">
                  {/* Desktop Table */}
                  <div className="hidden overflow-x-auto rounded-xl border border-border md:block">
                    <table className="w-full border-collapse text-left text-xs">
                      <thead className="bg-neutral font-semibold text-text-secondary">
                        <tr className="border-b border-border">
                          <th scope="col" className="py-3 px-4">
                            Thành viên
                          </th>
                          <th scope="col" className="py-3 px-3">
                            Vai trò
                          </th>
                          <th scope="col" className="py-3 px-3">
                            Chi nhánh phụ trách
                          </th>
                          <th scope="col" className="py-3 px-3">
                            Trạng thái
                          </th>
                          <th scope="col" className="py-3 px-3 text-right">
                            Phiên đang mở
                          </th>
                          <th scope="col" className="py-3 px-4 text-right">
                            Hành động
                          </th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-border bg-surface">
                        {usersData.items.map((member) => {
                          const isBusy = busyUserId === member.id;
                          return (
                            <tr key={member.id} className="hover:bg-neutral/60">
                              <td className="py-3 px-4">
                                <p className="font-semibold text-on-surface">
                                  {member.display_name}
                                  {member.id === user.id ? (
                                    <span className="ml-1.5 text-[11px] font-normal text-primary">
                                      (Bạn)
                                    </span>
                                  ) : null}
                                </p>
                                <p className="mt-0.5 flex flex-wrap items-center gap-1.5 font-mono text-[11px] text-text-muted">
                                  <span>@{member.username}</span>
                                  {member.must_change_password ? (
                                    <Badge variant="warning">Chờ đổi mật khẩu</Badge>
                                  ) : null}
                                </p>
                              </td>
                              <td className="py-3 px-3">
                                <label
                                  htmlFor={`member-role-${member.id}`}
                                  className="sr-only"
                                >
                                  Vai trò của {member.username}
                                </label>
                                <div className="relative inline-block">
                                  <select
                                    id={`member-role-${member.id}`}
                                    value={member.role}
                                    disabled={isBusy}
                                    onChange={(e) =>
                                      void handleUpdateUserRole(
                                        member,
                                        e.target.value as UserRole,
                                      )
                                    }
                                    className="h-8 appearance-none rounded-lg border border-border-strong bg-surface pl-2.5 pr-7 text-xs text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary disabled:opacity-50"
                                  >
                                    {USER_ROLE_OPTIONS.map((opt) => (
                                      <option key={opt.value} value={opt.value}>
                                        {opt.label}
                                      </option>
                                    ))}
                                  </select>
                                  <ChevronDown
                                    className="pointer-events-none absolute right-2 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-text-muted"
                                    aria-hidden="true"
                                  />
                                </div>
                              </td>
                              <td className="py-3 px-3">
                                {editingBranchUserId === member.id ? (
                                  <div className="min-w-[230px] space-y-2 rounded-lg border border-primary/30 bg-neutral p-2.5">
                                    {!isBranchScopedRole(member.role) &&
                                    member.role !== "admin" ? (
                                      <div className="flex gap-2 text-[11px]">
                                        <label className="inline-flex cursor-pointer items-center gap-1">
                                          <input
                                            type="radio"
                                            checked={editBranchMode === "ALL_LOCATIONS"}
                                            onChange={() => {
                                              setEditBranchMode("ALL_LOCATIONS");
                                              setEditBranchIds([]);
                                            }}
                                          />
                                          <span>Toàn chuỗi</span>
                                        </label>
                                        <label className="inline-flex cursor-pointer items-center gap-1">
                                          <input
                                            type="radio"
                                            checked={editBranchMode === "SCOPED"}
                                            onChange={() => setEditBranchMode("SCOPED")}
                                          />
                                          <span>Theo chi nhánh</span>
                                        </label>
                                      </div>
                                    ) : null}
                                    {editBranchMode === "SCOPED" ||
                                    isBranchScopedRole(member.role) ? (
                                      <div className="max-h-28 space-y-1 overflow-y-auto">
                                        {activeBranches.map((branch) => {
                                          const checked = editBranchIds.includes(
                                            branch.location_id,
                                          );
                                          return (
                                            <label
                                              key={branch.location_id}
                                              className="flex cursor-pointer items-center gap-1.5 text-[11px]"
                                            >
                                              <input
                                                type="checkbox"
                                                checked={checked}
                                                onChange={() =>
                                                  setEditBranchIds((prev) =>
                                                    prev.includes(branch.location_id)
                                                      ? prev.filter(
                                                          (id) =>
                                                            id !== branch.location_id,
                                                        )
                                                      : [...prev, branch.location_id],
                                                  )
                                                }
                                              />
                                              <span className="truncate">
                                                {branch.location_name}
                                              </span>
                                            </label>
                                          );
                                        })}
                                      </div>
                                    ) : null}
                                    <p className="text-[10px] leading-snug text-warning-text">
                                      Đổi chi nhánh sẽ tự động đăng xuất toàn bộ phiên cũ của tài khoản này.
                                    </p>
                                    <div className="flex items-center gap-1.5">
                                      <Button
                                        type="button"
                                        size="sm"
                                        variant="primary"
                                        disabled={isBusy}
                                        onClick={() =>
                                          void handleSaveBranchAssignment(member)
                                        }
                                      >
                                        Lưu
                                      </Button>
                                      <Button
                                        type="button"
                                        size="sm"
                                        variant="ghost"
                                        onClick={() => setEditingBranchUserId(null)}
                                      >
                                        Hủy
                                      </Button>
                                    </div>
                                  </div>
                                ) : (
                                  <div className="flex flex-wrap items-center gap-1.5">
                                    {member.location_access_mode === "ALL_LOCATIONS" ? (
                                      <Badge variant="neutral">Toàn bộ chuỗi</Badge>
                                    ) : member.assigned_locations.length > 0 ? (
                                      member.assigned_locations.map((loc) => (
                                        <Badge key={loc.location_id} variant="teal">
                                          {loc.location_name}
                                        </Badge>
                                      ))
                                    ) : (
                                      <Badge variant="warning">Chưa gán chi nhánh</Badge>
                                    )}
                                    {member.role !== "admin" ? (
                                      <button
                                        type="button"
                                        disabled={isBusy}
                                        onClick={() => handleOpenBranchEditor(member)}
                                        className="cursor-pointer text-[11px] font-medium text-primary hover:underline disabled:opacity-50"
                                      >
                                        Đổi chi nhánh
                                      </button>
                                    ) : null}
                                  </div>
                                )}
                              </td>
                              <td className="py-3 px-3">
                                <Badge variant={member.is_active ? "success" : "danger"}>
                                  {member.is_active ? "Đang hoạt động" : "Đã khóa"}
                                </Badge>
                              </td>
                              <td className="py-3 px-3 text-right tabular-nums text-on-surface">
                                {formatNumberVi(member.active_sessions_count)}
                              </td>
                              <td className="py-3 px-4 text-right">
                                <div className="flex flex-wrap items-center justify-end gap-1.5">
                                  <Button
                                    variant={member.is_active ? "outline" : "primary"}
                                    size="sm"
                                    disabled={isBusy}
                                    onClick={() => void handleToggleUserActive(member)}
                                  >
                                    {member.is_active ? (
                                      <>
                                        <Lock className="h-3.5 w-3.5" aria-hidden="true" />
                                        <span>Khóa</span>
                                      </>
                                    ) : (
                                      <>
                                        <Unlock className="h-3.5 w-3.5" aria-hidden="true" />
                                        <span>Mở khóa</span>
                                      </>
                                    )}
                                  </Button>
                                  <Button
                                    variant="outline"
                                    size="sm"
                                    disabled={isBusy || !member.is_active}
                                    data-testid={`issue-recovery-${member.username}`}
                                    onClick={() => void handleIssueRecoveryHandoff(member)}
                                  >
                                    <KeyRound className="h-3.5 w-3.5" aria-hidden="true" />
                                    <span>Cấp mã khôi phục</span>
                                  </Button>
                                  <Button
                                    variant="ghost"
                                    size="sm"
                                    disabled={
                                      isBusy || member.active_sessions_count === 0
                                    }
                                    onClick={() => void handleAdminRevokeSessions(member)}
                                  >
                                    <LogOut className="h-3.5 w-3.5" aria-hidden="true" />
                                    <span>Thu hồi phiên</span>
                                  </Button>
                                </div>
                              </td>
                            </tr>
                          );
                        })}
                      </tbody>
                    </table>
                  </div>

                  {/* Mobile Cards */}
                  <div className="space-y-3 md:hidden">
                    {usersData.items.map((member) => {
                      const isBusy = busyUserId === member.id;
                      return (
                        <div
                          key={member.id}
                          className="space-y-3 rounded-xl border border-border bg-surface p-3.5 text-xs"
                        >
                          <div className="flex items-start justify-between gap-2">
                            <div className="min-w-0">
                              <p className="truncate font-semibold text-on-surface">
                                {member.display_name}
                              </p>
                              <p className="font-mono text-[11px] text-text-muted">
                                @{member.username}
                              </p>
                            </div>
                            <Badge variant={member.is_active ? "success" : "danger"}>
                              {member.is_active ? "Đang hoạt động" : "Đã khóa"}
                            </Badge>
                          </div>

                          <div className="space-y-1">
                            <label
                              htmlFor={`member-role-mobile-${member.id}`}
                              className="block text-[11px] font-medium text-text-muted"
                            >
                              Vai trò
                            </label>
                            <div className="relative">
                              <select
                                id={`member-role-mobile-${member.id}`}
                                value={member.role}
                                disabled={isBusy}
                                onChange={(e) =>
                                  void handleUpdateUserRole(
                                    member,
                                    e.target.value as UserRole,
                                  )
                                }
                                className="h-9 w-full appearance-none rounded-lg border border-border-strong bg-surface pl-2.5 pr-8 text-xs text-on-surface"
                              >
                                {USER_ROLE_OPTIONS.map((opt) => (
                                  <option key={opt.value} value={opt.value}>
                                    {opt.label}
                                  </option>
                                ))}
                              </select>
                              <ChevronDown
                                className="pointer-events-none absolute right-2.5 top-1/2 h-4 w-4 -translate-y-1/2 text-text-muted"
                                aria-hidden="true"
                              />
                            </div>
                          </div>

                          <p className="text-text-secondary tabular-nums">
                            Phiên đang mở: {formatNumberVi(member.active_sessions_count)}
                          </p>

                          <div className="flex flex-wrap gap-2">
                            <Button
                              variant={member.is_active ? "outline" : "primary"}
                              size="sm"
                              disabled={isBusy}
                              onClick={() => void handleToggleUserActive(member)}
                            >
                              {member.is_active ? "Khóa tài khoản" : "Mở khóa"}
                            </Button>
                            <Button
                              variant="outline"
                              size="sm"
                              disabled={isBusy || !member.is_active}
                              onClick={() => void handleIssueRecoveryHandoff(member)}
                            >
                              Cấp mã khôi phục
                            </Button>
                            <Button
                              variant="ghost"
                              size="sm"
                              disabled={isBusy || member.active_sessions_count === 0}
                              onClick={() => void handleAdminRevokeSessions(member)}
                            >
                              Thu hồi phiên
                            </Button>
                          </div>
                        </div>
                      );
                    })}
                  </div>

                  {usersData.total_pages > 1 ? (
                    <div className="flex items-center justify-between gap-2 text-xs text-text-secondary">
                      <span className="tabular-nums">
                        Trang {usersData.page} / {usersData.total_pages} (tổng{" "}
                        {formatNumberVi(usersData.total)} tài khoản)
                      </span>
                      <div className="flex items-center gap-2">
                        <Button
                          variant="outline"
                          size="sm"
                          disabled={usersData.page <= 1}
                          onClick={() => setUsersPage((p) => Math.max(1, p - 1))}
                        >
                          <ChevronLeft className="h-3.5 w-3.5" aria-hidden="true" />
                          <span>Trước</span>
                        </Button>
                        <Button
                          variant="outline"
                          size="sm"
                          disabled={usersData.page >= usersData.total_pages}
                          onClick={() =>
                            setUsersPage((p) => Math.min(usersData.total_pages, p + 1))
                          }
                        >
                          <span>Sau</span>
                          <ChevronRight className="h-3.5 w-3.5" aria-hidden="true" />
                        </Button>
                      </div>
                    </div>
                  ) : null}
                </div>
              ) : null}
            </CardContent>
          </Card>
        </div>
      ) : null}

      {/* TAB 3B: BRANCH MANAGER OWN STAFF */}
      {activeTab === "branch-staff" && canManageOwnBranchStaff ? (
        <div role="tabpanel" aria-labelledby="settings-tab-branch-staff">
          <BranchOwnStaffPanel user={user} />
        </div>
      ) : null}

      {/* TAB 4: ACCESS REQUESTS */}
      {activeTab === "requests" ? (
        <div role="tabpanel" aria-labelledby="settings-tab-requests">
          {identityWs ? (
            <AccessRequestsPanel
              currentUser={user}
              workspace={identityWs}
              adminWorkspace={canManageUsers ? adminIdentityWs : null}
              onReload={handleIdentityReload}
            />
          ) : (
            <div className="space-y-3" aria-label="Đang tải yêu cầu quyền">
              <Skeleton className="h-32 w-full rounded-xl" />
              <Skeleton className="h-40 w-full rounded-xl" />
            </div>
          )}
        </div>
      ) : null}

      {/* TAB 5: ADMIN IDENTITY POLICIES, OIDC & ABAC */}
      {activeTab === "policies" && canManageUsers ? (
        <div role="tabpanel" aria-labelledby="settings-tab-policies">
          {adminIdentityWs ? (
            <AdminIdentityPoliciesPanel
              adminWorkspace={adminIdentityWs}
              onReload={handleIdentityReload}
            />
          ) : (
            <div className="space-y-3" aria-label="Đang tải cấu hình bảo mật">
              <Skeleton className="h-36 w-full rounded-xl" />
              <Skeleton className="h-48 w-full rounded-xl" />
            </div>
          )}
        </div>
      ) : null}
    </div>
  );
}
