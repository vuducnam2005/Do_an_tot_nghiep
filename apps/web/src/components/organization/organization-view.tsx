"use client";

import { useCallback, useEffect, useMemo, useState, type FormEvent } from "react";
import Link from "next/link";
import {
  AlertTriangle,
  ArrowRight,
  Building2,
  CalendarDays,
  CheckCircle2,
  ChevronDown,
  ClipboardCheck,
  Clock,
  CreditCard,
  GitBranch,
  Globe,
  Loader2,
  MapPin,
  Plus,
  RefreshCw,
  Shield,
  ShieldCheck,
  Trash2,
  Users,
  Warehouse,
} from "lucide-react";
import {
  BranchClosingsPanel,
  BranchRequestsPanel,
} from "@/components/branch-ops/branch-ops-panels";
import { SaasGovernancePanel } from "@/components/organization/saas-governance-panel";
import { TenantGovernancePanel } from "@/components/organization/tenant-governance-panel";
import { getRoleLabel } from "@/components/settings/user-role-helpers";
import type { AuthUserPublic, UserRole } from "@/types/auth";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import {
  createOrgLocation,
  deleteOrgCalendarDay,
  fetchOrgCalendar,
  fetchOrgChannelMappings,
  fetchOrgLocations,
  fetchOrgMemberships,
  fetchOrgPreference,
  fetchOrgProfile,
  patchOrgLocation,
  patchOrgProfile,
  putOrgCalendarDay,
  putOrgChannelMapping,
  putOrgMemberships,
  putOrgPreference,
} from "@/lib/api/client";
import { formatDateTimeVi, formatDateVi } from "@/lib/formatters/retail";
import { formatUserFacingError } from "@/lib/plain-language";
import { cn } from "@/lib/utils";
import type {
  CalendarDayStatus,
  LocationAccessMode,
  LocationType,
  OrganizationProfileItem,
  OrgCalendarDayItem,
  OrgChannelMappingItem,
  OrgLocationItem,
  ReportingCalendarType,
  UserLocationMembershipView,
  UserOrgPreferenceResponse,
} from "@/types/organization";

export interface OrganizationViewProps {
  canManageOrg?: boolean;
  canManageUsers?: boolean;
  currentUserRole?: UserRole;
  currentUser?: AuthUserPublic | null;
}

type OrgTabKey = "locations" | "branch-ops" | "profile" | "access" | "tenant" | "saas";

const LOCATION_TYPE_LABELS: Readonly<Record<LocationType, string>> = {
  STORE: "Cửa hàng",
  WAREHOUSE: "Kho hàng",
  ONLINE: "Kênh trực tuyến",
  UNKNOWN: "Chưa gán đơn vị",
};

function formatTimezoneLabelVi(tz: string | null | undefined): string {
  const trimmed = (tz ?? "").trim();
  if (trimmed === "Asia/Ho_Chi_Minh") return "Giờ Việt Nam (GMT+7)";
  if (trimmed === "Asia/Bangkok") return "Giờ Đông Dương (GMT+7)";
  if (trimmed === "Asia/Singapore") return "Giờ Singapore (GMT+8)";
  if (trimmed === "UTC") return "Giờ chuẩn quốc tế (UTC)";
  return trimmed || "Giờ Việt Nam (GMT+7)";
}

function formatLocationDisplayName(loc: {
  location_name: string;
  location_code?: string | null;
  is_system_unknown?: boolean;
}): string {
  const code = (loc.location_code ?? "").trim();
  if (
    loc.is_system_unknown ||
    code.toUpperCase() === "UNKNOWN" ||
    loc.location_name.trim().toUpperCase() === "UNKNOWN"
  ) {
    return "Chưa gán đơn vị";
  }
  return loc.location_name;
}

function shouldShowLocationCodeSubtitle(loc: {
  location_name: string;
  location_code?: string | null;
  is_system_unknown?: boolean;
}): boolean {
  const code = (loc.location_code ?? "").trim();
  if (!code || loc.is_system_unknown || code.toUpperCase() === "UNKNOWN") {
    return false;
  }
  const normalizedCode = code.replace(/_/g, " ").toLowerCase();
  const normalizedName = loc.location_name.trim().toLowerCase();
  if (normalizedCode === normalizedName || code.includes("_")) {
    return false;
  }
  return true;
}

const DAY_STATUS_LABELS: Readonly<Record<CalendarDayStatus, string>> = {
  OPEN: "Mở cửa bình thường",
  CLOSED: "Đóng cửa cả ngày",
  HOLIDAY: "Ngày nghỉ lễ",
  HALF_DAY: "Mở nửa ngày",
};

const MAPPING_BASIS_LABELS: Readonly<Record<string, string>> = {
  UNVERIFIED_CHANNEL_ONLY: "Dữ liệu bán hàng chỉ ghi nhận tên kênh, chưa có mã cửa hàng vật lý",
  LEGACY_CHANNEL_NOT_STORE: "Kênh tổng hợp chưa gắn với cửa hàng cụ thể",
  EXACT_LOCATION_NAME: "Khớp trực tiếp tên đơn vị trong danh sách cửa hàng",
  MANUAL_ADMIN_VERIFIED: "Quản trị viên đã xác minh thủ công",
  MANUAL_ADMIN_RESET: "Đã chuyển lại trạng thái chờ đối chiếu",
};

function isAbortError(error: unknown): boolean {
  return error instanceof DOMException && error.name === "AbortError";
}

export function OrganizationView({
  canManageOrg = false,
  canManageUsers = false,
  currentUserRole = "viewer",
  currentUser = null,
}: OrganizationViewProps) {
  const canReviewBranchOps =
    currentUserRole === "admin" ||
    Boolean(currentUser?.permissions.includes("branch_closing:review")) ||
    Boolean(currentUser?.permissions.includes("branch_requests:approve"));
  const canViewTenantGovernance =
    currentUserRole !== "viewer" &&
    (canManageOrg ||
      canManageUsers ||
      currentUserRole === "admin" ||
      currentUserRole === "manager");
  const [activeTab, setActiveTab] = useState<OrgTabKey>("locations");
  const [isLoading, setIsLoading] = useState<boolean>(true);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);
  const [bannerMessage, setBannerMessage] = useState<{
    type: "success" | "error";
    text: string;
  } | null>(null);

  const [profile, setProfile] = useState<OrganizationProfileItem | null>(null);
  const [locations, setLocations] = useState<OrgLocationItem[]>([]);
  const [accessMode, setAccessMode] = useState<LocationAccessMode>("SCOPED");
  const [preference, setPreference] = useState<UserOrgPreferenceResponse | null>(null);
  const [calendarDays, setCalendarDays] = useState<OrgCalendarDayItem[]>([]);
  const [mappings, setMappings] = useState<OrgChannelMappingItem[]>([]);
  const [members, setMembers] = useState<UserLocationMembershipView[]>([]);

  // Form states — Profile
  const [businessNameInput, setBusinessNameInput] = useState<string>("");
  const [timezoneInput, setTimezoneInput] = useState<string>("Asia/Ho_Chi_Minh");
  const [reportingCalInput, setReportingCalInput] =
    useState<ReportingCalendarType>("GREGORIAN");
  const [fiscalMonthInput, setFiscalMonthInput] = useState<number>(1);
  const [isSavingProfile, setIsSavingProfile] = useState<boolean>(false);

  // Form states — New Location
  const [showCreateLocation, setShowCreateLocation] = useState<boolean>(false);
  const [locCodeInput, setLocCodeInput] = useState<string>("");
  const [locNameInput, setLocNameInput] = useState<string>("");
  const [locTypeInput, setLocTypeInput] = useState<Exclude<LocationType, "UNKNOWN">>("STORE");
  const [locRegionInput, setLocRegionInput] = useState<string>("");
  const [locAddressInput, setLocAddressInput] = useState<string>("");
  const [isSavingLocation, setIsSavingLocation] = useState<boolean>(false);
  const [updatingLocationId, setUpdatingLocationId] = useState<string | null>(null);
  const [isSavingPreference, setIsSavingPreference] = useState<boolean>(false);

  // Form states — Calendar day
  const [calDateInput, setCalDateInput] = useState<string>("");
  const [calLocationInput, setCalLocationInput] = useState<string>("");
  const [calStatusInput, setCalStatusInput] = useState<CalendarDayStatus>("HOLIDAY");
  const [calLabelInput, setCalLabelInput] = useState<string>("");
  const [isSavingCalendar, setIsSavingCalendar] = useState<boolean>(false);
  const [deletingCalendarId, setDeletingCalendarId] = useState<string | null>(null);

  // Editing channel mapping
  const [mappingSelections, setMappingSelections] = useState<
    Record<string, { locationId: string; status: "VERIFIED" | "UNMAPPED" }>
  >({});
  const [savingMappingId, setSavingMappingId] = useState<string | null>(null);

  // Editing member scope access
  const [memberDrafts, setMemberDrafts] = useState<
    Record<number, { mode: LocationAccessMode; locationIds: string[] }>
  >({});
  const [savingUserId, setSavingUserId] = useState<number | null>(null);

  const loadAll = useCallback(
    async (signal?: AbortSignal) => {
      setIsLoading(true);
      setErrorMessage(null);
      try {
        const [profRes, locRes, prefRes, calRes, mapRes] = await Promise.all([
          fetchOrgProfile(signal),
          fetchOrgLocations(true, signal),
          fetchOrgPreference(signal),
          fetchOrgCalendar(null, signal),
          fetchOrgChannelMappings(signal),
        ]);

        if (signal?.aborted) {
          return;
        }

        setProfile(profRes);
        setBusinessNameInput(profRes.business_name);
        setTimezoneInput(profRes.default_timezone);
        setReportingCalInput(profRes.reporting_calendar);
        setFiscalMonthInput(profRes.fiscal_year_start_month);

        setLocations(locRes.items);
        setAccessMode(locRes.location_access_mode);
        setPreference(prefRes);
        setCalendarDays(calRes.items);
        setMappings(mapRes.items);

        const nextMapSel: Record<
          string,
          { locationId: string; status: "VERIFIED" | "UNMAPPED" }
        > = {};
        for (const item of mapRes.items) {
          nextMapSel[item.mapping_id] = {
            locationId: item.location_id,
            status: item.mapping_status === "VERIFIED" ? "VERIFIED" : "UNMAPPED",
          };
        }
        setMappingSelections(nextMapSel);

        if (canManageUsers) {
          const memRes = await fetchOrgMemberships(signal);
          if (!signal?.aborted) {
            setMembers(memRes.users);
            const drafts: Record<
              number,
              { mode: LocationAccessMode; locationIds: string[] }
            > = {};
            for (const user of memRes.users) {
              drafts[user.user_id] = {
                mode: user.location_access_mode,
                locationIds: [...user.location_ids],
              };
            }
            setMemberDrafts(drafts);
          }
        }
      } catch (error) {
        if (isAbortError(error)) {
          return;
        }
        setErrorMessage(formatUserFacingError(error));
      } finally {
        if (!signal?.aborted) {
          setIsLoading(false);
        }
      }
    },
    [canManageUsers],
  );

  useEffect(() => {
    const controller = new AbortController();
    const timer = window.setTimeout(() => {
      void loadAll(controller.signal);
    }, 0);
    return () => {
      window.clearTimeout(timer);
      controller.abort();
    };
  }, [loadAll]);

  const regularLocations = useMemo(
    () => locations.filter((item) => !item.is_system_unknown),
    [locations],
  );

  const activeRegularLocations = useMemo(
    () => regularLocations.filter((item) => item.status === "ACTIVE"),
    [regularLocations],
  );

  const unknownBucket = useMemo(
    () => locations.find((item) => item.is_system_unknown) ?? null,
    [locations],
  );

  const handleSelectPreference = async (selectedId: string | null) => {
    setIsSavingPreference(true);
    setBannerMessage(null);
    try {
      const updated = await putOrgPreference({ selected_location_id: selectedId });
      setPreference(updated);
      setBannerMessage({
        type: "success",
        text: selectedId
          ? `Đã đặt "${updated.selected_location_name ?? "Đơn vị"}" làm đơn vị làm việc mặc định.`
          : "Đã chuyển sang xem tổng hợp tất cả đơn vị được cấp quyền.",
      });
    } catch (error) {
      setBannerMessage({ type: "error", text: formatUserFacingError(error) });
    } finally {
      setIsSavingPreference(false);
    }
  };

  const handleCreateLocation = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    setIsSavingLocation(true);
    setBannerMessage(null);
    try {
      await createOrgLocation({
        location_code: locCodeInput.trim().toUpperCase(),
        location_name: locNameInput.trim(),
        location_type: locTypeInput,
        region_name: locRegionInput.trim() || null,
        address: locAddressInput.trim() || null,
      });
      setLocCodeInput("");
      setLocNameInput("");
      setLocRegionInput("");
      setLocAddressInput("");
      setShowCreateLocation(false);
      await loadAll();
      setBannerMessage({ type: "success", text: "Đã thêm đơn vị mới thành công." });
    } catch (error) {
      setBannerMessage({ type: "error", text: formatUserFacingError(error) });
    } finally {
      setIsSavingLocation(false);
    }
  };

  const handleToggleLocationStatus = async (loc: OrgLocationItem) => {
    const nextStatus = loc.status === "ACTIVE" ? "INACTIVE" : "ACTIVE";
    setUpdatingLocationId(loc.location_id);
    setBannerMessage(null);
    try {
      await patchOrgLocation(loc.location_id, { status: nextStatus });
      await loadAll();
      setBannerMessage({
        type: "success",
        text: `Đã cập nhật trạng thái cho "${loc.location_name}".`,
      });
    } catch (error) {
      setBannerMessage({ type: "error", text: formatUserFacingError(error) });
    } finally {
      setUpdatingLocationId(null);
    }
  };

  const handleSaveProfile = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    setIsSavingProfile(true);
    setBannerMessage(null);
    try {
      const updated = await patchOrgProfile({
        business_name: businessNameInput.trim(),
        default_timezone: timezoneInput.trim(),
        reporting_calendar: reportingCalInput,
        fiscal_year_start_month: fiscalMonthInput,
      });
      setProfile(updated);
      setBannerMessage({
        type: "success",
        text: "Đã lưu cấu hình doanh nghiệp và lịch chuẩn.",
      });
    } catch (error) {
      setBannerMessage({ type: "error", text: formatUserFacingError(error) });
    } finally {
      setIsSavingProfile(false);
    }
  };

  const handleUpsertCalendarDay = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (!calDateInput) {
      return;
    }
    setIsSavingCalendar(true);
    setBannerMessage(null);
    try {
      await putOrgCalendarDay({
        location_id: calLocationInput || null,
        calendar_date: calDateInput,
        day_status: calStatusInput,
        label: calLabelInput.trim() || null,
      });
      setCalDateInput("");
      setCalLabelInput("");
      await loadAll();
      setBannerMessage({
        type: "success",
        text: "Đã lưu ngày trên lịch kinh doanh.",
      });
    } catch (error) {
      setBannerMessage({ type: "error", text: formatUserFacingError(error) });
    } finally {
      setIsSavingCalendar(false);
    }
  };

  const handleDeleteCalendarDay = async (calendarId: string) => {
    setDeletingCalendarId(calendarId);
    setBannerMessage(null);
    try {
      await deleteOrgCalendarDay(calendarId);
      await loadAll();
      setBannerMessage({
        type: "success",
        text: "Đã xóa ngày đặc biệt khỏi lịch kinh doanh.",
      });
    } catch (error) {
      setBannerMessage({ type: "error", text: formatUserFacingError(error) });
    } finally {
      setDeletingCalendarId(null);
    }
  };

  const handleSaveMapping = async (mapping: OrgChannelMappingItem) => {
    const selection = mappingSelections[mapping.mapping_id];
    if (!selection) {
      return;
    }
    setSavingMappingId(mapping.mapping_id);
    setBannerMessage(null);
    try {
      const targetLocId =
        selection.status === "UNMAPPED" && unknownBucket
          ? unknownBucket.location_id
          : selection.locationId;
      await putOrgChannelMapping(mapping.mapping_id, {
        location_id: targetLocId,
        mapping_status: selection.status,
      });
      await loadAll();
      setBannerMessage({
        type: "success",
        text: `Đã cập nhật ánh xạ cho kênh "${mapping.legacy_channel}".`,
      });
    } catch (error) {
      setBannerMessage({ type: "error", text: formatUserFacingError(error) });
    } finally {
      setSavingMappingId(null);
    }
  };

  const handleToggleMemberLocation = (userId: number, locationId: string) => {
    setMemberDrafts((prev) => {
      const current = prev[userId] ?? { mode: "SCOPED", locationIds: [] };
      const exists = current.locationIds.includes(locationId);
      const nextIds = exists
        ? current.locationIds.filter((id) => id !== locationId)
        : [...current.locationIds, locationId];
      return {
        ...prev,
        [userId]: { ...current, locationIds: nextIds },
      };
    });
  };

  const handleSaveMembership = async (userId: number) => {
    const draft = memberDrafts[userId];
    if (!draft) {
      return;
    }
    setSavingUserId(userId);
    setBannerMessage(null);
    try {
      await putOrgMemberships(userId, {
        location_access_mode: draft.mode,
        location_ids: draft.mode === "ALL_LOCATIONS" ? [] : draft.locationIds,
      });
      await loadAll();
      setBannerMessage({
        type: "success",
        text: "Đã cập nhật phạm vi dữ liệu theo đơn vị cho thành viên.",
      });
    } catch (error) {
      setBannerMessage({ type: "error", text: formatUserFacingError(error) });
    } finally {
      setSavingUserId(null);
    }
  };

  if (isLoading && !profile) {
    return (
      <div className="space-y-6" aria-label="Đang tải cấu hình chi nhánh và cửa hàng">
        <Skeleton className="h-24 w-full rounded-xl" />
        <Skeleton className="h-12 w-80 rounded-lg" />
        <Skeleton className="h-72 w-full rounded-xl" />
      </div>
    );
  }

  if (errorMessage && !profile) {
    return (
      <Card className="border-danger-border bg-danger-bg text-danger-text">
        <CardContent className="flex flex-col gap-3 p-6 sm:flex-row sm:items-center sm:justify-between">
          <div className="flex items-start gap-3">
            <AlertTriangle className="mt-0.5 h-5 w-5 shrink-0 text-danger-text" />
            <div>
              <p className="text-sm font-semibold text-danger-text">
                Không thể tải danh sách đơn vị và cửa hàng
              </p>
              <p className="mt-1 text-sm text-danger-text/90">{errorMessage}</p>
            </div>
          </div>
          <Button
            type="button"
            variant="outline"
            size="sm"
            onClick={() => void loadAll()}
          >
            <RefreshCw className="mr-2 h-4 w-4" />
            Thử lại
          </Button>
        </CardContent>
      </Card>
    );
  }

  return (
    <div className="space-y-5">
      <div className="flex flex-col gap-2.5 rounded-xl border border-border bg-white p-2 xl:flex-row xl:items-center xl:justify-between">
        <div
          role="tablist"
          aria-label="Phân mục quản lý tổ chức"
          className="flex items-center gap-1 overflow-x-auto"
        >
          {[
            { key: "locations" as const, label: "Đơn vị & Kho hàng", icon: MapPin },
            ...(canReviewBranchOps && currentUser
              ? [
                  {
                    key: "branch-ops" as const,
                    label: "Chốt sổ & Duyệt đề xuất",
                    icon: ClipboardCheck,
                  },
                ]
              : []),
            { key: "profile" as const, label: "Lịch kinh doanh", icon: CalendarDays },
            { key: "access" as const, label: "Ánh xạ & Phân quyền", icon: Shield },
            ...(canViewTenantGovernance
              ? [
                  {
                    key: "tenant" as const,
                    label: "Quản trị tổ chức",
                    icon: ShieldCheck,
                  },
                  {
                    key: "saas" as const,
                    label: "Gói & Thương hiệu",
                    icon: CreditCard,
                  },
                ]
              : []),
          ].map((tab) => {
            const Icon = tab.icon;
            const active = activeTab === tab.key;
            return (
              <button
                key={tab.key}
                type="button"
                role="tab"
                aria-selected={active}
                onClick={() => setActiveTab(tab.key)}
                className={cn(
                  "inline-flex shrink-0 cursor-pointer items-center gap-1.5 whitespace-nowrap rounded-lg px-3 py-1.5 text-xs font-semibold transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary",
                  active
                    ? "bg-navy-900 text-white"
                    : "text-text-secondary hover:bg-surface-subtle hover:text-on-surface",
                )}
              >
                <Icon className="h-3.5 w-3.5 shrink-0" />
                <span>{tab.label}</span>
              </button>
            );
          })}
        </div>

        <div className="flex flex-wrap items-center gap-2 px-1 xl:shrink-0 xl:px-0">
          <Badge
            variant={accessMode === "ALL_LOCATIONS" ? "success" : "warning"}
            className="whitespace-nowrap"
            title={profile?.business_name ?? "Hệ thống bán lẻ"}
          >
            {preference?.selected_location_name
              ? `Đơn vị: ${preference.selected_location_name}`
              : accessMode === "ALL_LOCATIONS"
                ? "Phạm vi toàn hệ thống"
                : "Theo đơn vị được cấp"}
          </Badge>
          {preference?.selected_location_id ? (
            <Button
              type="button"
              variant="outline"
              size="sm"
              disabled={isSavingPreference}
              onClick={() => void handleSelectPreference(null)}
            >
              Xem tất cả đơn vị
            </Button>
          ) : null}
          <Button
            type="button"
            variant="outline"
            size="sm"
            disabled={isLoading}
            onClick={() => void loadAll()}
          >
            <RefreshCw
              className={cn("h-3.5 w-3.5", isLoading ? "animate-spin" : "")}
            />
            <span>Làm mới</span>
          </Button>
        </div>
      </div>

      {bannerMessage ? (
        <div
          role={bannerMessage.type === "error" ? "alert" : "status"}
          className={cn(
            "flex items-center gap-2 rounded-lg border px-4 py-3 text-sm",
            bannerMessage.type === "success"
              ? "border-success-border bg-success-bg text-success-text"
              : "border-danger-border bg-danger-bg text-danger-text",
          )}
        >
          {bannerMessage.type === "success" ? (
            <CheckCircle2 className="h-4 w-4 shrink-0 text-success-text" />
          ) : (
            <AlertTriangle className="h-4 w-4 shrink-0 text-danger-text" />
          )}
          <span>{bannerMessage.text}</span>
        </div>
      ) : null}

      {activeTab === "locations" ? (
        <div className="space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div>
              <h3 className="text-sm font-semibold text-navy-900">
                Danh sách cửa hàng, kho và kênh trực thuộc ({locations.length})
              </h3>
              <p className="text-xs text-neutral-500">
                Chọn một đơn vị làm việc mặc định để thu hẹp góc nhìn trên Tổng quan và các trang báo cáo.
              </p>
            </div>
            {canManageOrg ? (
              <Button
                type="button"
                size="sm"
                onClick={() => setShowCreateLocation((prev) => !prev)}
              >
                <Plus className="mr-1.5 h-4 w-4" />
                {showCreateLocation ? "Đóng biểu mẫu" : "Thêm đơn vị mới"}
              </Button>
            ) : null}
          </div>

          {showCreateLocation && canManageOrg ? (
            <Card className="border-primary/30 bg-primary/5">
              <CardHeader className="pb-3">
                <CardTitle className="text-sm font-semibold text-navy-900">
                  Khai báo cửa hàng hoặc kho hàng mới
                </CardTitle>
              </CardHeader>
              <CardContent>
                <form
                  onSubmit={(e) => void handleCreateLocation(e)}
                  className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-5"
                >
                  <label className="space-y-1 text-xs font-medium text-neutral-700">
                    <span>Mã đơn vị</span>
                    <input
                      type="text"
                      required
                      maxLength={64}
                      value={locCodeInput}
                      onChange={(e) => setLocCodeInput(e.target.value)}
                      placeholder="VD: CH_QUAN_1"
                      className="h-9 w-full rounded-lg border border-border bg-white px-3 text-sm text-navy-900 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                    />
                  </label>
                  <label className="space-y-1 text-xs font-medium text-neutral-700">
                    <span>Tên đơn vị</span>
                    <input
                      type="text"
                      required
                      maxLength={120}
                      value={locNameInput}
                      onChange={(e) => setLocNameInput(e.target.value)}
                      placeholder="VD: Cửa hàng Quận 1"
                      className="h-9 w-full rounded-lg border border-border bg-white px-3 text-sm text-navy-900 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                    />
                  </label>
                  <label className="space-y-1 text-xs font-medium text-neutral-700">
                    <span>Loại hình</span>
                    <div className="relative">
                      <select
                        value={locTypeInput}
                        onChange={(e) =>
                          setLocTypeInput(
                            e.target.value as Exclude<LocationType, "UNKNOWN">,
                          )
                        }
                        className="h-9 w-full appearance-none rounded-lg border border-border bg-white pl-2.5 pr-8 text-sm text-navy-900 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                      >
                        <option value="STORE">Cửa hàng</option>
                        <option value="WAREHOUSE">Kho hàng</option>
                        <option value="ONLINE">Kênh trực tuyến</option>
                      </select>
                      <ChevronDown
                        className="pointer-events-none absolute right-2.5 top-1/2 h-4 w-4 -translate-y-1/2 text-text-muted"
                        aria-hidden="true"
                      />
                    </div>
                  </label>
                  <label className="space-y-1 text-xs font-medium text-neutral-700">
                    <span>Khu vực</span>
                    <input
                      type="text"
                      maxLength={120}
                      value={locRegionInput}
                      onChange={(e) => setLocRegionInput(e.target.value)}
                      placeholder="VD: TP. Hồ Chí Minh"
                      className="h-9 w-full rounded-lg border border-border bg-white px-3 text-sm text-navy-900 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                    />
                  </label>
                  <div className="flex items-end gap-2">
                    <Button
                      type="submit"
                      size="sm"
                      disabled={isSavingLocation}
                      className="w-full"
                    >
                      {isSavingLocation ? (
                        <Loader2 className="mr-1.5 h-4 w-4 animate-spin" />
                      ) : null}
                      Lưu đơn vị
                    </Button>
                  </div>
                </form>
              </CardContent>
            </Card>
          ) : null}

          {locations.length === 0 ? (
            <Card>
              <CardContent className="p-8 text-center">
                <MapPin className="mx-auto h-8 w-8 text-text-muted" />
                <p className="mt-2 text-sm font-medium text-navy-900">
                  Tài khoản hiện chưa được gán đơn vị nào
                </p>
                <p className="mt-1 text-xs text-text-muted">
                  Liên hệ quản trị viên để được cấp quyền truy cập chi nhánh hoặc kho hàng.
                </p>
              </CardContent>
            </Card>
          ) : (
            <div className="grid grid-cols-1 gap-4 md:grid-cols-2 xl:grid-cols-3">
              {locations.map((loc) => {
                const isSelected = preference?.selected_location_id === loc.location_id;
                const Icon =
                  loc.location_type === "WAREHOUSE"
                    ? Warehouse
                    : loc.location_type === "ONLINE"
                      ? Globe
                      : Building2;
                return (
                  <Card
                    key={loc.location_id}
                    className={cn(
                      "border-border bg-white transition-shadow",
                      isSelected ? "ring-2 ring-primary" : "",
                    )}
                  >
                    <CardContent className="flex h-full flex-col justify-between gap-4 p-5">
                      <div className="space-y-2.5">
                        <div className="flex items-start justify-between gap-2">
                          <div className="flex items-center gap-2">
                            <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-surface-muted text-navy-900">
                              <Icon className="h-4 w-4" />
                            </div>
                            <div>
                              <p className="text-sm font-semibold text-navy-900">
                                {formatLocationDisplayName(loc)}
                              </p>
                              {shouldShowLocationCodeSubtitle(loc) ? (
                                <p className="font-mono text-xs text-text-muted">
                                  {loc.location_code}
                                </p>
                              ) : null}
                            </div>
                          </div>
                          <div className="flex flex-wrap items-center gap-1">
                            {loc.is_system_unknown ? (
                              <Badge variant="neutral">Hệ thống</Badge>
                            ) : (
                              <Badge
                                variant={
                                  loc.status === "ACTIVE" ? "success" : "warning"
                                }
                              >
                                {loc.status === "ACTIVE" ? "Hoạt động" : "Tạm ngưng"}
                              </Badge>
                            )}
                          </div>
                        </div>

                        <div className="flex flex-wrap gap-x-4 gap-y-1 text-xs text-neutral-600">
                          <span>Loại: {LOCATION_TYPE_LABELS[loc.location_type]}</span>
                          <span>Múi giờ: {formatTimezoneLabelVi(loc.timezone)}</span>
                          <span>Tiền tệ: {loc.currency}</span>
                        </div>
                        {loc.region_name ? (
                          <p className="text-xs text-neutral-500">
                            Khu vực: {loc.region_name}
                          </p>
                        ) : null}

                        {!loc.is_system_unknown && members.length > 0 ? (
                          <div className="space-y-1.5 rounded-lg border border-border/80 bg-neutral/50 p-2.5 text-[11px]">
                            <p className="flex items-center gap-1 font-semibold text-on-surface">
                              <Users className="h-3 w-3 text-primary" aria-hidden="true" />
                              <span>Tài khoản phụ trách chi nhánh</span>
                            </p>
                            {(() => {
                              const assignedToBranch = members.filter(
                                (m) =>
                                  m.location_access_mode === "SCOPED" &&
                                  m.location_ids.includes(loc.location_id),
                              );
                              if (assignedToBranch.length === 0) {
                                return (
                                  <p className="text-text-muted">
                                    Chưa có tài khoản riêng gán cho chi nhánh này.
                                  </p>
                                );
                              }
                              return (
                                <div className="flex flex-wrap gap-1.5">
                                  {assignedToBranch.map((m) => (
                                    <Badge key={m.user_id} variant="neutral">
                                      {m.display_name} ({getRoleLabel(m.role)})
                                    </Badge>
                                  ))}
                                </div>
                              );
                            })()}
                          </div>
                        ) : null}
                      </div>

                      <div className="flex flex-wrap items-center justify-between gap-2 border-t border-border pt-3">
                        <div className="flex flex-wrap items-center gap-1.5">
                          {!loc.is_system_unknown && loc.status === "ACTIVE" ? (
                            <Button
                              type="button"
                              size="sm"
                              variant={isSelected ? "primary" : "outline"}
                              disabled={isSavingPreference}
                              onClick={() =>
                                void handleSelectPreference(
                                  isSelected ? null : loc.location_id,
                                )
                              }
                            >
                              {isSelected ? "Đang chọn làm mặc định" : "Chọn làm việc"}
                            </Button>
                          ) : (
                            <span className="text-xs text-neutral-500">
                              {loc.is_system_unknown
                                ? "Nhóm tổng hợp đơn chưa gắn cửa hàng"
                                : "Đơn vị đang tạm ngưng"}
                            </span>
                          )}
                          {canManageUsers &&
                          !loc.is_system_unknown &&
                          loc.status === "ACTIVE" ? (
                            <Link
                              href={`/settings?tab=users&create=1&location_id=${encodeURIComponent(loc.location_id)}`}
                              className="inline-flex h-8 items-center gap-1 rounded-lg border border-primary/35 bg-primary-soft/60 px-2.5 text-xs font-semibold text-primary transition-colors hover:bg-primary-soft focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                            >
                              <Plus className="h-3.5 w-3.5" aria-hidden="true" />
                              <span>Tạo tài khoản cho chi nhánh này</span>
                            </Link>
                          ) : null}
                        </div>

                        {canManageOrg && !loc.is_system_unknown ? (
                          <Button
                            type="button"
                            size="sm"
                            variant="ghost"
                            disabled={updatingLocationId === loc.location_id}
                            onClick={() => void handleToggleLocationStatus(loc)}
                          >
                            {loc.status === "ACTIVE" ? "Tạm ngưng" : "Kích hoạt lại"}
                          </Button>
                        ) : null}
                      </div>
                    </CardContent>
                  </Card>
                );
              })}
            </div>
          )}
        </div>
      ) : null}

      {activeTab === "branch-ops" && canReviewBranchOps && currentUser ? (
        <div className="space-y-6">
          <BranchClosingsPanel
            user={currentUser}
            canSubmit={false}
            canReview={true}
          />
          <BranchRequestsPanel
            user={currentUser}
            canCreate={false}
            canApprove={true}
          />
        </div>
      ) : null}

      {activeTab === "profile" ? (
        <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
          <Card className="lg:col-span-5">
            <CardHeader>
              <CardTitle className="flex items-center gap-2 text-base font-semibold text-navy-900">
                <Clock className="h-4 w-4 text-primary" />
                Hồ sơ vận hành & chính sách chuẩn
              </CardTitle>
            </CardHeader>
            <CardContent className="space-y-4">
              {canManageOrg ? (
                <form
                  onSubmit={(e) => void handleSaveProfile(e)}
                  className="space-y-3"
                >
                  <label className="block space-y-1 text-xs font-medium text-neutral-700">
                    <span>Tên doanh nghiệp / chuỗi bán lẻ</span>
                    <input
                      type="text"
                      required
                      minLength={2}
                      maxLength={160}
                      value={businessNameInput}
                      onChange={(e) => setBusinessNameInput(e.target.value)}
                      className="h-9 w-full rounded-lg border border-border bg-white px-3 text-sm text-navy-900 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                    />
                  </label>
                  <label className="block space-y-1 text-xs font-medium text-neutral-700">
                    <span>Múi giờ chuẩn báo cáo</span>
                    <div className="relative">
                      <select
                        value={timezoneInput}
                        onChange={(e) => setTimezoneInput(e.target.value)}
                        className="h-9 w-full appearance-none rounded-lg border border-border bg-white pl-3 pr-8 text-sm text-navy-900 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                      >
                        <option value="Asia/Ho_Chi_Minh">
                          Giờ Việt Nam (GMT+7)
                        </option>
                        <option value="Asia/Bangkok">Giờ Đông Dương (GMT+7)</option>
                        <option value="Asia/Singapore">Giờ Singapore (GMT+8)</option>
                        <option value="UTC">Giờ chuẩn quốc tế (UTC)</option>
                      </select>
                      <ChevronDown
                        className="pointer-events-none absolute right-2.5 top-1/2 h-4 w-4 -translate-y-1/2 text-text-muted"
                        aria-hidden="true"
                      />
                    </div>
                  </label>
                  <div className="grid grid-cols-2 gap-3">
                    <label className="block space-y-1 text-xs font-medium text-neutral-700">
                      <span>Kiểu lịch báo cáo</span>
                      <div className="relative">
                        <select
                          value={reportingCalInput}
                          onChange={(e) =>
                            setReportingCalInput(
                              e.target.value as ReportingCalendarType,
                            )
                          }
                          className="h-9 w-full appearance-none rounded-lg border border-border bg-white pl-2.5 pr-8 text-sm text-navy-900 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                        >
                          <option value="GREGORIAN">Lịch dương chuẩn</option>
                          <option value="RETAIL_7DAY">Tuần bán lẻ 7 ngày</option>
                        </select>
                        <ChevronDown
                          className="pointer-events-none absolute right-2.5 top-1/2 h-4 w-4 -translate-y-1/2 text-text-muted"
                          aria-hidden="true"
                        />
                      </div>
                    </label>
                    <label className="block space-y-1 text-xs font-medium text-neutral-700">
                      <span>Tháng đầu năm tài chính</span>
                      <div className="relative">
                        <select
                          value={fiscalMonthInput}
                          onChange={(e) =>
                            setFiscalMonthInput(Number(e.target.value))
                          }
                          className="h-9 w-full appearance-none rounded-lg border border-border bg-white pl-2.5 pr-8 text-sm text-navy-900 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                        >
                          {Array.from({ length: 12 }, (_, idx) => idx + 1).map(
                            (month) => (
                              <option key={month} value={month}>
                                Tháng {month}
                              </option>
                            ),
                          )}
                        </select>
                        <ChevronDown
                          className="pointer-events-none absolute right-2.5 top-1/2 h-4 w-4 -translate-y-1/2 text-text-muted"
                          aria-hidden="true"
                        />
                      </div>
                    </label>
                  </div>
                  <div className="rounded-lg bg-surface-muted p-3 text-xs text-neutral-600">
                    <p className="font-semibold text-navy-900">
                      Tiền tệ mặc định: {profile?.default_currency ?? "VND"}
                    </p>
                    <p className="mt-1">{profile?.currency_policy_note}</p>
                  </div>
                  <Button type="submit" size="sm" disabled={isSavingProfile}>
                    {isSavingProfile ? (
                      <Loader2 className="mr-1.5 h-4 w-4 animate-spin" />
                    ) : null}
                    Lưu hồ sơ chuẩn
                  </Button>
                </form>
              ) : (
                <div className="space-y-2 text-sm text-neutral-700">
                  <p>
                    <span className="font-medium text-navy-900">Tên chuỗi:</span>{" "}
                    {profile?.business_name}
                  </p>
                  <p>
                    <span className="font-medium text-navy-900">Múi giờ:</span>{" "}
                    {formatTimezoneLabelVi(profile?.default_timezone)}
                  </p>
                  <p>
                    <span className="font-medium text-navy-900">Tiền tệ:</span>{" "}
                    {profile?.default_currency}
                  </p>
                  <p className="text-xs text-neutral-500">
                    {profile?.currency_policy_note}
                  </p>
                </div>
              )}
              {profile?.updated_at ? (
                <p className="text-xs text-text-muted tabular-nums">
                  Cập nhật lúc: {formatDateTimeVi(profile.updated_at)}
                </p>
              ) : null}
            </CardContent>
          </Card>

          <Card className="lg:col-span-7">
            <CardHeader>
              <CardTitle className="flex items-center gap-2 text-base font-semibold text-navy-900">
                <CalendarDays className="h-4 w-4 text-primary" />
                Lịch ngày nghỉ, lễ và ngoại lệ vận hành ({calendarDays.length})
              </CardTitle>
            </CardHeader>
            <CardContent className="space-y-4">
              {canManageOrg ? (
                <form
                  onSubmit={(e) => void handleUpsertCalendarDay(e)}
                  className="grid grid-cols-1 gap-3 rounded-lg border border-border bg-surface-muted/60 p-3 sm:grid-cols-2 xl:grid-cols-5"
                >
                  <label className="space-y-1 text-xs font-medium text-neutral-700">
                    <span>Ngày</span>
                    <input
                      type="date"
                      required
                      value={calDateInput}
                      onChange={(e) => setCalDateInput(e.target.value)}
                      className="h-9 w-full rounded-lg border border-border bg-white px-2.5 text-sm text-navy-900 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                    />
                  </label>
                  <label className="space-y-1 text-xs font-medium text-neutral-700">
                    <span>Áp dụng cho</span>
                    <div className="relative">
                      <select
                        value={calLocationInput}
                        onChange={(e) => setCalLocationInput(e.target.value)}
                        className="h-9 w-full appearance-none rounded-lg border border-border bg-white pl-2.5 pr-8 text-sm text-navy-900 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                      >
                        <option value="">Toàn hệ thống</option>
                        {activeRegularLocations.map((loc) => (
                          <option key={loc.location_id} value={loc.location_id}>
                            {loc.location_name}
                          </option>
                        ))}
                      </select>
                      <ChevronDown
                        className="pointer-events-none absolute right-2.5 top-1/2 h-4 w-4 -translate-y-1/2 text-text-muted"
                        aria-hidden="true"
                      />
                    </div>
                  </label>
                  <label className="space-y-1 text-xs font-medium text-neutral-700">
                    <span>Trạng thái</span>
                    <div className="relative">
                      <select
                        value={calStatusInput}
                        onChange={(e) =>
                          setCalStatusInput(e.target.value as CalendarDayStatus)
                        }
                        className="h-9 w-full appearance-none rounded-lg border border-border bg-white pl-2.5 pr-8 text-sm text-navy-900 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                      >
                        <option value="HOLIDAY">Ngày nghỉ lễ</option>
                        <option value="CLOSED">Đóng cửa cả ngày</option>
                        <option value="HALF_DAY">Mở nửa ngày</option>
                        <option value="OPEN">Mở cửa bình thường</option>
                      </select>
                      <ChevronDown
                        className="pointer-events-none absolute right-2.5 top-1/2 h-4 w-4 -translate-y-1/2 text-text-muted"
                        aria-hidden="true"
                      />
                    </div>
                  </label>
                  <div className="flex items-end gap-2 sm:col-span-2 xl:col-span-2">
                    <label className="min-w-0 flex-1 space-y-1 text-xs font-medium text-neutral-700">
                      <span>Ghi chú dịp lễ</span>
                      <input
                        type="text"
                        maxLength={120}
                        aria-label="Ghi chú dịp lễ"
                        value={calLabelInput}
                        onChange={(e) => setCalLabelInput(e.target.value)}
                        placeholder="Ghi chú dịp lễ"
                        className="h-9 w-full rounded-lg border border-border bg-white px-2.5 text-sm text-navy-900 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                      />
                    </label>
                    <Button type="submit" size="sm" disabled={isSavingCalendar}>
                      Lưu
                    </Button>
                  </div>
                </form>
              ) : null}

              {calendarDays.length === 0 ? (
                <p className="rounded-lg border border-dashed border-border p-6 text-center text-sm text-neutral-500">
                  Chưa có ngày nghỉ hoặc ngày vận hành đặc biệt nào được ghi nhận.
                </p>
              ) : (
                <div className="divide-y divide-border rounded-lg border border-border">
                  {calendarDays.map((day) => (
                    <div
                      key={day.calendar_id}
                      className="flex flex-wrap items-center justify-between gap-2 px-4 py-3 text-sm"
                    >
                      <div className="space-y-0.5">
                        <div className="flex flex-wrap items-center gap-2">
                          <span className="font-mono font-medium text-navy-900">
                            {formatDateVi(day.calendar_date)}
                          </span>
                          <Badge variant="neutral">
                            {DAY_STATUS_LABELS[day.day_status]}
                          </Badge>
                          <span className="text-xs text-neutral-500">
                            {day.location_name}
                          </span>
                        </div>
                        {day.label ? (
                          <p className="text-xs text-neutral-600">{day.label}</p>
                        ) : null}
                      </div>
                      {canManageOrg ? (
                        <Button
                          type="button"
                          size="sm"
                          variant="ghost"
                          disabled={deletingCalendarId === day.calendar_id}
                          onClick={() => void handleDeleteCalendarDay(day.calendar_id)}
                          aria-label={`Xóa ngày ${day.calendar_date}`}
                        >
                          <Trash2 className="h-4 w-4 text-neutral-500" />
                        </Button>
                      ) : null}
                    </div>
                  ))}
                </div>
              )}
            </CardContent>
          </Card>
        </div>
      ) : null}

      {activeTab === "access" ? (
        <div className="space-y-6">
          <Card>
            <CardHeader>
              <CardTitle className="flex items-center gap-2 text-base font-semibold text-navy-900">
                <GitBranch className="h-4 w-4 text-primary" />
                Ánh xạ kênh bán hàng lịch sử sang đơn vị tổ chức
              </CardTitle>
              <p className="text-xs text-neutral-500">
                Hệ thống không tự động gán các kênh chung (như &ldquo;Tại cửa hàng&rdquo;) vào một chi nhánh vật lý nếu dữ liệu đơn hàng không có mã cửa hàng xác thực.
              </p>
            </CardHeader>
            <CardContent>
              {mappings.length === 0 ? (
                <p className="text-sm text-neutral-500">
                  Chưa ghi nhận kênh bán hàng nào trong lịch sử giao dịch.
                </p>
              ) : (
                <div className="overflow-x-auto">
                  <table className="w-full min-w-[640px] text-left text-sm">
                    <thead>
                      <tr className="border-b border-border text-xs font-medium text-neutral-500">
                        <th className="py-2.5 pr-3">Kênh trong dữ liệu bán</th>
                        <th className="py-2.5 pr-3">Trạng thái</th>
                        <th className="py-2.5 pr-3">Đơn vị đích</th>
                        <th className="py-2.5 pr-3">Cơ sở đối chiếu</th>
                        {canManageOrg ? <th className="py-2.5 text-right">Lưu</th> : null}
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-border">
                      {mappings.map((mapping) => {
                        const sel = mappingSelections[mapping.mapping_id] ?? {
                          locationId: mapping.location_id,
                          status:
                            mapping.mapping_status === "VERIFIED"
                              ? "VERIFIED"
                              : "UNMAPPED",
                        };
                        return (
                          <tr key={mapping.mapping_id}>
                            <td className="py-3 pr-3 font-medium text-navy-900">
                              {mapping.legacy_channel}
                            </td>
                            <td className="py-3 pr-3">
                              {canManageOrg ? (
                                <div className="relative inline-block">
                                  <select
                                    aria-label={`Trạng thái ánh xạ kênh ${mapping.legacy_channel}`}
                                    value={sel.status}
                                    onChange={(e) =>
                                      setMappingSelections((prev) => ({
                                        ...prev,
                                        [mapping.mapping_id]: {
                                          ...sel,
                                          status: e.target.value as
                                            | "VERIFIED"
                                            | "UNMAPPED",
                                        },
                                      }))
                                    }
                                    className="h-8 appearance-none rounded-lg border border-border bg-white pl-2.5 pr-7 text-xs text-navy-900"
                                  >
                                    <option value="UNMAPPED">Chưa gán</option>
                                    <option value="VERIFIED">Đã xác minh</option>
                                  </select>
                                  <ChevronDown
                                    className="pointer-events-none absolute right-2 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-text-muted"
                                    aria-hidden="true"
                                  />
                                </div>
                              ) : (
                                <Badge
                                  variant={
                                    mapping.mapping_status === "VERIFIED"
                                      ? "success"
                                      : "warning"
                                  }
                                >
                                  {mapping.mapping_status === "VERIFIED"
                                    ? "Đã xác minh"
                                    : "Chưa gán"}
                                </Badge>
                              )}
                            </td>
                            <td className="py-3 pr-3">
                              {canManageOrg ? (
                                <div className="relative inline-block">
                                  <select
                                    aria-label={`Đơn vị đích cho kênh ${mapping.legacy_channel}`}
                                    value={sel.locationId}
                                    disabled={sel.status === "UNMAPPED"}
                                    onChange={(e) =>
                                      setMappingSelections((prev) => ({
                                        ...prev,
                                        [mapping.mapping_id]: {
                                          ...sel,
                                          locationId: e.target.value,
                                        },
                                      }))
                                    }
                                    className="h-8 appearance-none rounded-lg border border-border bg-white pl-2.5 pr-7 text-xs text-navy-900 disabled:bg-surface-muted disabled:text-text-muted"
                                  >
                                    {unknownBucket ? (
                                      <option value={unknownBucket.location_id}>
                                        {formatLocationDisplayName(unknownBucket)}
                                      </option>
                                    ) : null}
                                    {regularLocations.map((loc) => (
                                      <option
                                        key={loc.location_id}
                                        value={loc.location_id}
                                      >
                                        {formatLocationDisplayName(loc)}
                                      </option>
                                    ))}
                                  </select>
                                  <ChevronDown
                                    className="pointer-events-none absolute right-2 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-text-muted"
                                    aria-hidden="true"
                                  />
                                </div>
                              ) : (
                                <span>
                                  {mapping.location_name.trim().toUpperCase() === "UNKNOWN"
                                    ? "Chưa gán đơn vị"
                                    : mapping.location_name}
                                </span>
                              )}
                            </td>
                            <td className="py-3 pr-3 text-xs text-neutral-600">
                              {MAPPING_BASIS_LABELS[mapping.confidence_basis] ??
                                mapping.notes ??
                                "Cần rà soát"}
                            </td>
                            {canManageOrg ? (
                              <td className="py-3 text-right">
                                <Button
                                  type="button"
                                  size="sm"
                                  variant="outline"
                                  disabled={savingMappingId === mapping.mapping_id}
                                  onClick={() => void handleSaveMapping(mapping)}
                                >
                                  Lưu
                                </Button>
                              </td>
                            ) : null}
                          </tr>
                        );
                      })}
                    </tbody>
                  </table>
                </div>
              )}
            </CardContent>
          </Card>

          {canManageUsers ? (
            <Card>
              <CardHeader>
                <CardTitle className="flex items-center gap-2 text-base font-semibold text-navy-900">
                  <Users className="h-4 w-4 text-primary" />
                  Phạm vi truy cập theo đơn vị của thành viên
                </CardTitle>
                <p className="text-xs text-neutral-500">
                  Nguyên tắc từ chối mặc định: tài khoản ở chế độ giới hạn chưa được gán đơn vị nào sẽ không xem hoặc điều chỉnh được dữ liệu đơn vị khác.
                </p>
              </CardHeader>
              <CardContent className="space-y-4">
                {members.map((member) => {
                  const draft = memberDrafts[member.user_id] ?? {
                    mode: member.location_access_mode,
                    locationIds: member.location_ids,
                  };
                  return (
                    <div
                      key={member.user_id}
                      className="rounded-xl border border-border bg-white p-4"
                    >
                      <div className="flex flex-wrap items-center justify-between gap-3">
                        <div className="space-y-0.5">
                          <div className="flex flex-wrap items-center gap-2">
                            <span className="text-sm font-semibold text-navy-900">
                              {member.display_name}
                            </span>
                            <span className="font-mono text-xs text-neutral-500">
                              @{member.username}
                            </span>
                            <Badge variant="neutral">
                              {getRoleLabel(member.role)}
                            </Badge>
                          </div>
                          {draft.mode === "SCOPED" &&
                          draft.locationIds.length === 0 ? (
                            <p className="text-xs text-warning">
                              Chưa gán đơn vị nào — tài khoản sẽ bị chặn truy cập theo nguyên tắc mặc định.
                            </p>
                          ) : null}
                        </div>

                        <div className="flex flex-wrap items-center gap-2">
                          <div className="relative">
                            <select
                              aria-label={`Chế độ phạm vi cho ${member.username}`}
                              value={draft.mode}
                              disabled={member.role === "admin"}
                              onChange={(e) =>
                                setMemberDrafts((prev) => ({
                                  ...prev,
                                  [member.user_id]: {
                                    ...draft,
                                    mode: e.target.value as LocationAccessMode,
                                  },
                                }))
                              }
                              className="h-9 appearance-none rounded-lg border border-border bg-white pl-2.5 pr-8 text-sm text-navy-900 disabled:bg-surface-muted"
                            >
                              <option value="ALL_LOCATIONS">Toàn hệ thống</option>
                              <option value="SCOPED">Giới hạn theo đơn vị</option>
                            </select>
                            <ChevronDown
                              className="pointer-events-none absolute right-2.5 top-1/2 h-4 w-4 -translate-y-1/2 text-text-muted"
                              aria-hidden="true"
                            />
                          </div>
                          <Button
                            type="button"
                            size="sm"
                            disabled={
                              member.role === "admin" ||
                              savingUserId === member.user_id
                            }
                            onClick={() => void handleSaveMembership(member.user_id)}
                          >
                            {savingUserId === member.user_id ? (
                              <Loader2 className="mr-1.5 h-4 w-4 animate-spin" />
                            ) : null}
                            Lưu phạm vi
                          </Button>
                        </div>
                      </div>

                      {draft.mode === "SCOPED" ? (
                        <div className="mt-3 flex flex-wrap gap-2 border-t border-border pt-3">
                          {regularLocations.map((loc) => {
                            const checked = draft.locationIds.includes(
                              loc.location_id,
                            );
                            return (
                              <label
                                key={loc.location_id}
                                className={cn(
                                  "inline-flex cursor-pointer items-center gap-2 rounded-lg border px-3 py-1.5 text-xs font-medium transition-colors",
                                  checked
                                    ? "border-primary bg-primary/10 text-navy-900"
                                    : "border-border bg-surface-muted text-neutral-700",
                                )}
                              >
                                <input
                                  type="checkbox"
                                  checked={checked}
                                  onChange={() =>
                                    handleToggleMemberLocation(
                                      member.user_id,
                                      loc.location_id,
                                    )
                                  }
                                  className="h-3.5 w-3.5 rounded border-border text-primary"
                                />
                                <span>{loc.location_name}</span>
                              </label>
                            );
                          })}
                        </div>
                      ) : null}
                    </div>
                  );
                })}
              </CardContent>
            </Card>
          ) : null}
        </div>
      ) : null}

      {activeTab === "tenant" && canViewTenantGovernance ? (
        <TenantGovernancePanel
          currentUserRole={currentUserRole}
          onStatusBanner={setBannerMessage}
        />
      ) : null}

      {activeTab === "saas" && canViewTenantGovernance ? (
        <SaasGovernancePanel
          currentUserRole={currentUserRole}
          onStatusBanner={setBannerMessage}
        />
      ) : null}

      {canViewTenantGovernance ? (
        <Card className="border-border bg-surface">
          <CardHeader className="pb-2.5">
            <CardTitle className="text-sm font-semibold text-on-surface">
              Phân hệ vận hành mở rộng
            </CardTitle>
            <p className="text-xs text-text-secondary">
              Các màn hình nghiệp vụ chuyên sâu vẫn hoạt động đầy đủ nhưng được tách khỏi thanh điều hướng chính để giữ luồng phân tích &amp; ra quyết định gọn gàng.
            </p>
          </CardHeader>
          <CardContent className="grid grid-cols-1 gap-2.5 sm:grid-cols-2 lg:grid-cols-5">
            {[
              {
                href: "/inventory",
                label: "Sổ kho & Điều chuyển",
                hint: "Tồn kho theo chi nhánh, chuyển kho và kiểm kê",
              },
              {
                href: "/finance",
                label: "Trả hàng & Lợi nhuận",
                hint: "Phiếu trả hàng, giá vốn bình quân và lãi gộp",
              },
              {
                href: "/purchasing",
                label: "Mua hàng & Cung ứng",
                hint: "Nhà cung cấp, đơn đặt mua và nhận hàng",
              },
              {
                href: "/replenishment",
                label: "Đề xuất nhập hàng",
                hint: "Kế hoạch bổ sung tồn kho và bản nháp đặt mua",
              },
              {
                href: "/scenarios",
                label: "So sánh phương án",
                hint: "Mô phỏng thay đổi giá bán, sản lượng và biên lợi nhuận",
              },
            ].map((ext) => (
              <Link
                key={ext.href}
                href={ext.href}
                className="group flex flex-col justify-between rounded-xl border border-border bg-surface-subtle/40 p-3 text-xs transition-colors hover:border-primary/40 hover:bg-primary-soft/20 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
              >
                <div>
                  <p className="font-semibold text-on-surface group-hover:text-primary">
                    {ext.label}
                  </p>
                  <p className="mt-1 text-[11px] leading-relaxed text-text-secondary">
                    {ext.hint}
                  </p>
                </div>
                <span className="mt-2 inline-flex items-center gap-1 font-medium text-primary">
                  <span>Mở màn hình</span>
                  <ArrowRight className="h-3 w-3" aria-hidden="true" />
                </span>
              </Link>
            ))}
          </CardContent>
        </Card>
      ) : null}
    </div>
  );
}
