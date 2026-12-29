"use client";

import { Suspense, useCallback, useEffect, useRef, useState } from "react";
import Link from "next/link";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import {
  ChevronDown,
  ExternalLink,
  Globe,
  MapPin,
  Menu,
  MessageSquare,
  PanelLeftClose,
  PanelLeftOpen,
  X,
} from "lucide-react";
import { AiLuminaOrb } from "@/components/brand/ai-lumina-orb";
import {
  ACCOUNT_PROFILE_UPDATED_EVENT,
  clearAccountProfilePatches,
  getLatestAccountProfilePatch,
  type AccountProfileUpdateDetail,
} from "@/components/account/account-profile-sync";
import { UserAvatar } from "@/components/account/user-avatar";
import { BrandLogo } from "@/components/brand/brand-logo";
import {
  ApiStatusBadge,
} from "@/components/layout/api-status-badge";
import { ThemeToggle } from "@/components/layout/theme-toggle";
import { NotificationBellMenu } from "@/components/layout/notification-bell-menu";
import {
  clearNotificationCenterMemoryCache,
  NotificationCenterProvider,
  useNotificationCenter,
} from "@/components/layout/notification-center-provider";
import { countOpenDecisions } from "@/components/layout/notification-groups";
import { SidebarAccountMenu } from "@/components/layout/sidebar-account-menu";
import { CountBadge } from "@/components/ui/count-badge";
import {
  MessagingRealtimeProvider,
} from "@/components/messaging/messaging-realtime-provider";
import type { AlertPulseLevel } from "@/components/alerts/alert-pulse";
import type { NavigationNotificationSummaryResponse } from "@/types/alerts";
import {
  canUserAccessNavItem,
  getDefaultExpandedNavSections,
  getNavItemByPath,
  NAV_ITEMS,
  NAV_SECTIONS,
  WEBSITE_ADMIN_LAUNCHER,
  type NavItem,
  type NavSectionKey,
} from "@/components/layout/nav-items";
import {
  getRoleLabel,
  userHasPermission,
} from "@/components/settings/user-role-helpers";
import { Button } from "@/components/ui/button";
import {
  ApiClientError,
  AUTH_REDIRECT_EVENT,
  clearInFlightGetRequests,
  postAuthLogout,
} from "@/lib/api/client";
import {
  clearAllClientRuntimeCaches,
} from "@/lib/api/runtime-cache";
import { parseAdvisorTabParam } from "@/components/advisor/advisor-helpers";
import { formatNumberVi } from "@/lib/formatters/retail";
import { formatUserFacingError } from "@/lib/plain-language";
import { cn } from "@/lib/utils";
import type { AuthUserPublic } from "@/types/auth";

const SIDEBAR_SECTIONS_STORAGE_KEY = "rda.sidebar.expanded-sections.v4";

function isValidNavSectionKey(value: unknown): value is NavSectionKey {
  return (
    typeof value === "string" &&
    NAV_SECTIONS.some((section) => section.key === value)
  );
}

function writeStoredExpandedSections(sections: readonly NavSectionKey[]) {
  try {
    window.localStorage.setItem(
      SIDEBAR_SECTIONS_STORAGE_KEY,
      JSON.stringify(sections),
    );
  } catch {
    // Ignore storage write failures in private mode or restricted sandboxes.
  }
}

function SidebarNavSubItems({
  item,
  pathname,
  userPermissions,
  isMobileDrawer,
  isOpen,
  panelId,
  onNavigate,
}: {
  item: NavItem;
  pathname: string;
  userPermissions: readonly string[];
  isMobileDrawer: boolean;
  isOpen: boolean;
  panelId: string;
  onNavigate?: () => void;
}) {
  const searchParams = useSearchParams();
  const routeKey = `${pathname}?${searchParams.toString()}`;
  const [pushedTabOverride, setPushedTabOverride] = useState<{
    routeKey: string;
    tab: string;
  } | null>(null);
  const subListRef = useRef<HTMLDivElement | null>(null);

  const isOnParent =
    pathname === item.href || pathname.startsWith(`${item.href}/`);

  const resolveActiveTabFromLocation = useCallback((): string => {
    const pathSegment = pathname.startsWith(`${item.href}/`)
      ? pathname.slice(item.href.length + 1).split("/")[0]
      : null;
    if (pathSegment) {
      return parseAdvisorTabParam(pathSegment);
    }
    const qsTab =
      typeof window !== "undefined"
        ? new URLSearchParams(window.location.search).get("advisor_tab")
        : searchParams.get("advisor_tab");
    return parseAdvisorTabParam(qsTab ?? searchParams.get("advisor_tab"));
  }, [item.href, pathname, searchParams]);

  useEffect(() => {
    if (!isOnParent) return;
    const onTabSync = (ev: Event) => {
      const custom = ev as CustomEvent<{ tab?: string }>;
      const nextTab = custom.detail?.tab
        ? parseAdvisorTabParam(custom.detail.tab)
        : resolveActiveTabFromLocation();
      setPushedTabOverride({ routeKey, tab: nextTab });
    };
    const onPopState = () => {
      setPushedTabOverride({
        routeKey,
        tab: resolveActiveTabFromLocation(),
      });
    };
    window.addEventListener("advisor:tab-change", onTabSync);
    window.addEventListener("popstate", onPopState);
    return () => {
      window.removeEventListener("advisor:tab-change", onTabSync);
      window.removeEventListener("popstate", onPopState);
    };
  }, [isOnParent, resolveActiveTabFromLocation, routeKey]);

  if (!item.subItems || item.subItems.length === 0) {
    return null;
  }
  const visibleSubs = item.subItems.filter((sub) =>
    canUserAccessNavItem(userPermissions, sub),
  );
  if (visibleSubs.length === 0) {
    return null;
  }

  const activeAdvisorTab = isOnParent
    ? pushedTabOverride?.routeKey === routeKey
      ? pushedTabOverride.tab
      : resolveActiveTabFromLocation()
    : null;

  const handleSubClick = (
    e: React.MouseEvent<HTMLAnchorElement>,
    tabKey: string,
  ) => {
    if (isOnParent) {
      e.preventDefault();
      const nextSp = new URLSearchParams(window.location.search);
      if (tabKey === "overview") {
        nextSp.delete("advisor_tab");
      } else {
        nextSp.set("advisor_tab", tabKey);
      }
      const qs = nextSp.toString();
      const nextUrl = qs ? `${item.href}?${qs}` : item.href;
      if (`${window.location.pathname}${window.location.search}` !== nextUrl) {
        window.history.pushState(null, "", nextUrl);
      }
      setPushedTabOverride({ routeKey, tab: tabKey });
      window.dispatchEvent(
        new CustomEvent("advisor:tab-change", { detail: { tab: tabKey } }),
      );
      onNavigate?.();
    } else {
      onNavigate?.();
    }
  };

  const handleSubKeyDown = (
    e: React.KeyboardEvent<HTMLAnchorElement>,
    idx: number,
  ) => {
    if (!subListRef.current) return;
    const links = Array.from(
      subListRef.current.querySelectorAll<HTMLAnchorElement>("a[href]"),
    );
    if (links.length === 0) return;
    if (e.key === "ArrowDown") {
      e.preventDefault();
      links[(idx + 1) % links.length]?.focus();
    } else if (e.key === "ArrowUp") {
      e.preventDefault();
      links[(idx - 1 + links.length) % links.length]?.focus();
    } else if (e.key === "Home") {
      e.preventDefault();
      links[0]?.focus();
    } else if (e.key === "End") {
      e.preventDefault();
      links[links.length - 1]?.focus();
    }
  };

  return (
    <div
      id={panelId}
      role="group"
      aria-label={`Các mục chức năng của ${item.label}`}
      aria-hidden={!isOpen}
      inert={!isOpen ? true : undefined}
      className={cn(
        "grid transition-[grid-template-rows,opacity] duration-250 ease-[cubic-bezier(0.22,1,0.36,1)] motion-reduce:transition-none",
        isOpen ? "grid-rows-[1fr] opacity-100" : "grid-rows-[0fr] opacity-0",
      )}
    >
      <div className="overflow-hidden">
        <div
          ref={subListRef}
          className={cn(
            "mt-1.5 mb-2 ml-[19px] space-y-1 border-l border-white/15 pl-3 transition-transform duration-250 ease-[cubic-bezier(0.22,1,0.36,1)] motion-reduce:transition-none",
            isOpen ? "translate-y-0" : "-translate-y-1.5",
          )}
        >
          {visibleSubs.map((sub, idx) => {
            const SubIcon = sub.icon;
            const isSubActive = isOnParent && activeAdvisorTab === sub.tabKey;
            return (
              <Link
                key={sub.tabKey}
                href={sub.href}
                prefetch={false}
                tabIndex={isOpen ? 0 : -1}
                onClick={(e) => handleSubClick(e, sub.tabKey)}
                onKeyDown={(e) => handleSubKeyDown(e, idx)}
                data-testid={`sidebar-subtab-${sub.tabKey}`}
                aria-current={isSubActive ? "page" : undefined}
                style={{
                  transitionDelay: isOpen ? `${idx * 20}ms` : "0ms",
                }}
                className={cn(
                  "group relative flex items-center rounded-lg text-[13px] leading-5 transition-[opacity,transform,background-color,color] duration-200 ease-[cubic-bezier(0.22,1,0.36,1)] motion-reduce:transition-none focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#60A5FA] focus-visible:ring-offset-2 focus-visible:ring-offset-navy-900",
                  isOpen
                    ? "translate-y-0 opacity-100"
                    : "-translate-y-1 opacity-0",
                  isMobileDrawer
                    ? "min-h-[40px] gap-2.5 px-3 py-2"
                    : "min-h-[34px] gap-2.5 px-2.5 py-1.5",
                  isSubActive
                    ? "bg-[#1E4074] font-semibold text-white ring-1 ring-[#60A5FA]/35 shadow-2xs"
                    : "font-medium text-[#B4C6D8] hover:bg-white/[0.08] hover:text-white",
                )}
              >
                <span
                  aria-hidden="true"
                  className={cn(
                    "absolute -left-[15px] top-1/2 -translate-y-1/2 rounded-full transition-[background-color,box-shadow,transform,height] duration-200",
                    isSubActive
                      ? "h-4 w-1 bg-[#60A5FA] shadow-[0_0_8px_rgba(96,165,250,0.65)]"
                      : "h-1.5 w-1.5 bg-white/25 group-hover:bg-white/60",
                  )}
                />
                <SubIcon
                  className={cn(
                    "h-4 w-4 shrink-0 transition-colors duration-150",
                    isSubActive
                      ? "text-[#93C5FD]"
                      : "text-[#839EB8] group-hover:text-white",
                  )}
                  strokeWidth={isSubActive ? 2 : 1.75}
                  aria-hidden="true"
                />
                <span className="min-w-0 truncate">{sub.label}</span>
              </Link>
            );
          })}
        </div>
      </div>
    </div>
  );
}

interface SidebarContentProps {
  pathname: string;
  user: AuthUserPublic;
  collapsed?: boolean;
  isMobileDrawer?: boolean;
  expandedSections: readonly NavSectionKey[];
  onToggleSection: (sectionKey: NavSectionKey) => void;
  onToggleCollapse?: () => void;
  isLoggingOut: boolean;
  logoutError: string;
  unreadMessagesCount?: number;
  notificationSummary?: NavigationNotificationSummaryResponse | null;
  alertPulseLevel?: AlertPulseLevel;
  alertPulseKey?: string | null;
  onLogout: () => void;
  onNavigate?: () => void;
}

function SidebarContent({
  pathname,
  user,
  collapsed = false,
  isMobileDrawer = false,
  expandedSections,
  onToggleSection,
  onToggleCollapse,
  isLoggingOut,
  logoutError,
  unreadMessagesCount = 0,
  notificationSummary = null,
  alertPulseLevel = "none",
  alertPulseKey = null,
  onLogout,
  onNavigate,
}: SidebarContentProps) {
  const canOpenWebsiteAdmin = userHasPermission(
    user,
    WEBSITE_ADMIN_LAUNCHER.requiredPermission,
  );
  const webAdminCounts = notificationSummary?.website_admin;

  const getSidebarItemBadgeMeta = (
    href: string,
  ): {
    count: number;
    label: string;
    tone: "danger" | "critical" | "warning";
    pulse: AlertPulseLevel;
    tooltip: string;
    testId: string;
  } | null => {
    if (href === "/messages") {
      const directives = notificationSummary?.policies?.unconfirmed_count ?? 0;
      const parts = [
        directives > 0 ? `${formatNumberVi(directives)} chính sách chưa xác nhận` : null,
        unreadMessagesCount > 0
          ? `${formatNumberVi(unreadMessagesCount)} tin nhắn chưa đọc`
          : null,
      ].filter(Boolean);
      return parts.length === 0
        ? null
        : {
            count: unreadMessagesCount + directives,
            label: "mục chưa đọc",
            tone: directives > 0 ? "critical" : "danger",
            pulse: "none",
            tooltip: parts.join(" · "),
            testId: "sidebar-messages-unread-badge",
          };
    }

    if (href === "/decisions") {
      const open = countOpenDecisions(notificationSummary);
      const parts = [
        open.stockout > 0 ? `${formatNumberVi(open.stockout)} mặt hàng sắp hết` : null,
        open.surge > 0 ? `${formatNumberVi(open.surge)} mặt hàng sức mua tăng cao` : null,
        open.approvals > 0 ? `${formatNumberVi(open.approvals)} đề xuất chờ phê duyệt` : null,
      ].filter(Boolean);
      return open.total === 0
        ? null
        : {
            count: open.total,
            label: "quyết định cần xử lý",
            tone: open.stockout > 0 ? "critical" : "warning",
            pulse: alertPulseLevel,
            tooltip: parts.join(" · "),
            testId: "sidebar-decisions-badge",
          };
    }

    if (href === "/orders") {
      const pendingOrdersCount = webAdminCounts?.pending_orders_count ?? 0;
      return pendingOrdersCount === 0
        ? null
        : {
            count: pendingOrdersCount,
            label: "đơn hàng trực tuyến cần chuẩn bị",
            tone: "danger",
            pulse: "none",
            tooltip: `${formatNumberVi(pendingOrdersCount)} đơn hàng trực tuyến đã thanh toán chờ chuẩn bị & đóng gói`,
            testId: "sidebar-orders-pending-badge",
          };
    }

    if (href === "/ops") {
      const pending = notificationSummary?.branch_ops.can_view
        ? notificationSummary.branch_ops
        : null;
      const parts = [
        (pending?.pending_closings_count ?? 0) > 0
          ? `${pending?.pending_closings_count} phiếu chốt sổ chờ xử lý`
          : null,
        (pending?.pending_requests_count ?? 0) > 0
          ? `${pending?.pending_requests_count} yêu cầu của cơ sở chờ duyệt`
          : null,
      ].filter(Boolean);
      return !pending || pending.total_pending_count === 0
        ? null
        : {
            count: pending.total_pending_count,
            label: "việc vận hành chờ xử lý",
            tone: "danger",
            pulse: "none",
            tooltip: parts.join(" · "),
            testId: "sidebar-ops-pending-badge",
          };
    }

    return null;
  };

  const websiteAdminActionCount = webAdminCounts?.can_view
    ? webAdminCounts.total_actionable_count
    : 0;
  const websiteAdminTooltipParts: string[] = [];
  if ((webAdminCounts?.cskh_unread_messages_count ?? 0) > 0) {
    websiteAdminTooltipParts.push(
      `${webAdminCounts?.cskh_unread_messages_count} tin CSKH chưa đọc`,
    );
  }
  if ((webAdminCounts?.pending_bank_transfers_count ?? 0) > 0) {
    websiteAdminTooltipParts.push(
      `${webAdminCounts?.pending_bank_transfers_count} chuyển khoản chờ đối soát`,
    );
  }
  if ((webAdminCounts?.pending_orders_count ?? 0) > 0) {
    websiteAdminTooltipParts.push(
      `${webAdminCounts?.pending_orders_count} đơn hàng chờ xử lý`,
    );
  }
  const websiteAdminTooltip = websiteAdminTooltipParts.join(" · ");
  const [expandedParents, setExpandedParents] = useState<string[]>(() =>
    NAV_ITEMS.filter((item) => item.subItems && pathname.startsWith(item.href)).map(
      (item) => item.href,
    ),
  );
  const [prevPathForParents, setPrevPathForParents] = useState(pathname);
  if (pathname !== prevPathForParents) {
    setPrevPathForParents(pathname);
    const matchingParent = NAV_ITEMS.find(
      (i) =>
        i.subItems &&
        i.subItems.length > 0 &&
        (pathname === i.href || pathname.startsWith(`${i.href}/`)),
    );
    if (matchingParent && !expandedParents.includes(matchingParent.href)) {
      setExpandedParents((prev) => [...prev, matchingParent.href]);
    }
  }
  const toggleParentSubItems = (href: string) => {
    setExpandedParents((prev) =>
      prev.includes(href) ? prev.filter((x) => x !== href) : [...prev, href],
    );
  };

  return (
    <div className="flex h-full flex-col bg-navy-900 text-on-navy">
      <div
        className={cn(
          "flex h-14 shrink-0 items-center border-b border-white/10",
          collapsed
            ? "justify-center px-2"
            : isMobileDrawer
              ? "justify-between px-4 pr-14"
              : "justify-between px-3",
        )}
      >
        <Link
          href="/dashboard"
          onClick={onNavigate}
          title={collapsed ? "Bán Lẻ Thông Minh" : undefined}
          className="min-w-0 rounded-lg focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#60A5FA] focus-visible:ring-offset-2 focus-visible:ring-offset-navy-900"
        >
          <BrandLogo
            variant="dark"
            size={collapsed ? "sm" : "md"}
            showWordmark={!collapsed}
            className="gap-2.5"
          />
        </Link>

        {onToggleCollapse && !collapsed ? (
          <button
            type="button"
            onClick={onToggleCollapse}
            aria-label="Thu gọn thanh điều hướng"
            aria-expanded={true}
            title="Thu gọn thanh điều hướng"
            className="hidden h-7 w-7 shrink-0 cursor-pointer items-center justify-center rounded-md text-[#94A3B8] transition-colors duration-150 hover:bg-navy-800 hover:text-white focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#60A5FA] lg:inline-flex"
          >
            <PanelLeftClose className="h-4 w-4" aria-hidden="true" />
          </button>
        ) : null}
      </div>

      {onToggleCollapse && collapsed ? (
        <div className="hidden justify-center border-b border-white/10 py-1.5 lg:flex">
          <button
            type="button"
            onClick={onToggleCollapse}
            aria-label="Mở rộng thanh điều hướng"
            aria-expanded={false}
            title="Mở rộng thanh điều hướng"
            className="inline-flex h-7 w-7 cursor-pointer items-center justify-center rounded-md text-[#94A3B8] transition-colors duration-150 hover:bg-navy-800 hover:text-white focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#60A5FA]"
          >
            <PanelLeftOpen className="h-4 w-4" aria-hidden="true" />
          </button>
        </div>
      ) : null}

      <nav
        aria-label="Điều hướng chính"
        className={cn(
          "sidebar-scroll flex-1 overflow-y-auto py-3",
          isMobileDrawer ? "pb-8" : "pb-4",
          collapsed ? "space-y-2 px-2" : "space-y-1 px-2.5",
        )}
      >
        {NAV_SECTIONS.map((section, sectionIndex) => {
          const items = NAV_ITEMS.filter(
            (item) =>
              item.section === section.key &&
              canUserAccessNavItem(user.permissions, item),
          );
          const showWebsiteAdminInSection =
            section.key === "quan_tri" && canOpenWebsiteAdmin;
          if (items.length === 0 && !showWebsiteAdminInSection) {
            return null;
          }
          const hasActiveItem = items.some(
            (item) =>
              pathname === item.href || pathname.startsWith(`${item.href}/`),
          );
          const hideHeader = Boolean(section.hideHeader);
          const isExpanded =
            collapsed || hideHeader || expandedSections.includes(section.key);
          const buttonId = `sidebar-section-btn-${section.key}`;
          const panelId = `sidebar-section-panel-${section.key}`;

          return (
            <div
              key={section.key}
              className={cn(
                sectionIndex > 0 && !collapsed
                  ? "mt-3 border-t border-white/[0.08] pt-3"
                  : "",
              )}
            >
              {collapsed ? (
                sectionIndex > 0 ? (
                  <div
                    aria-hidden="true"
                    className="mx-1.5 my-1.5 border-t border-white/10"
                  />
                ) : null
              ) : hideHeader ? null : (
                <button
                  type="button"
                  id={buttonId}
                  aria-expanded={isExpanded}
                  aria-controls={panelId}
                  onClick={() => onToggleSection(section.key)}
                  className={cn(
                    "group mb-1 flex w-full cursor-pointer items-center justify-between gap-1.5 rounded-md px-2 text-left transition-colors duration-150 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#60A5FA] focus-visible:ring-offset-2 focus-visible:ring-offset-navy-900",
                    isMobileDrawer ? "py-1.5" : "py-1",
                    hasActiveItem && !isExpanded
                      ? "text-[#93C5FD]"
                      : "text-[#7D97B2] hover:text-[#BDD0E4]",
                  )}
                >
                  <span className="flex min-w-0 items-center gap-1.5">
                    {!isExpanded && hasActiveItem ? (
                      <span
                        aria-hidden="true"
                        className="h-1.5 w-1.5 shrink-0 rounded-full bg-[#60A5FA]"
                      />
                    ) : null}
                    <span className="truncate text-[11px] leading-4 font-semibold tracking-[0.02em]">
                      {section.label}
                    </span>
                  </span>
                  <ChevronDown
                    className={cn(
                      "h-3.5 w-3.5 shrink-0 text-[#5E7A96] transition-transform duration-200 ease-out motion-reduce:transition-none group-hover:text-[#9DB6D0]",
                      isExpanded ? "rotate-0" : "-rotate-90",
                    )}
                    aria-hidden="true"
                  />
                </button>
              )}
              <div
                id={collapsed || hideHeader ? undefined : panelId}
                role={collapsed || hideHeader ? undefined : "region"}
                aria-labelledby={collapsed || hideHeader ? undefined : buttonId}
                aria-hidden={!isExpanded}
                inert={!isExpanded ? true : undefined}
                className={cn(
                  "grid transition-[grid-template-rows,opacity] duration-250 ease-[cubic-bezier(0.22,1,0.36,1)] motion-reduce:transition-none",
                  isExpanded
                    ? "grid-rows-[1fr] opacity-100"
                    : "grid-rows-[0fr] opacity-0",
                )}
              >
                <div className="overflow-hidden">
                  <div
                    className={cn(
                      "space-y-0.5 transition-transform duration-250 ease-[cubic-bezier(0.22,1,0.36,1)] motion-reduce:transition-none",
                      isExpanded ? "translate-y-0" : "-translate-y-1.5",
                    )}
                  >
                    {items.map((item) => {
                      const Icon = item.icon;
                      const isActive =
                        pathname === item.href ||
                        pathname.startsWith(`${item.href}/`);
                      const hasSubItems = Boolean(
                        item.subItems && item.subItems.length > 0,
                      );
                      const isSubOpen = expandedParents.includes(item.href);
                      const subPanelId = `sidebar-subpanel-${item.href.replace(/^\//, "")}`;

                      return (
                        <div key={item.href}>
                          {hasSubItems && !collapsed ? (
                            <div
                              className={cn(
                                "group relative flex items-center rounded-lg transition-colors duration-150",
                                isActive
                                  ? "bg-white/[0.07] text-white"
                                  : "text-[#D6E2EE] hover:bg-white/[0.07] hover:text-white",
                              )}
                            >
                              <Link
                                href={item.href}
                                prefetch={false}
                                tabIndex={isExpanded ? 0 : -1}
                                onClick={() => {
                                  if (!isSubOpen) {
                                    toggleParentSubItems(item.href);
                                  }
                                  onNavigate?.();
                                }}
                                aria-current={isActive ? "page" : undefined}
                                data-testid={`sidebar-nav-${item.href.replace(/^\//, "")}`}
                                className={cn(
                                  "flex min-w-0 flex-1 items-center rounded-l-lg text-[13px] leading-5 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#60A5FA] focus-visible:ring-offset-2 focus-visible:ring-offset-navy-900",
                                  isMobileDrawer
                                    ? "min-h-[42px] gap-3 py-2.5 pr-1 pl-3"
                                    : "gap-2.5 py-[7px] pr-1 pl-2.5",
                                  isActive ? "font-semibold" : "font-medium",
                                )}
                              >
                                {item.href === "/assistant" ? (
                                  <AiLuminaOrb
                                    size="nav"
                                    state={isActive ? "hover" : "idle"}
                                    testId="sidebar-assistant-orb"
                                    className="shrink-0"
                                  />
                                ) : (
                                  <Icon
                                    className={cn(
                                      "h-4 w-4 shrink-0 transition-colors duration-150",
                                      isActive
                                        ? "text-[#60A5FA]"
                                        : "text-[#839EB8] group-hover:text-white",
                                    )}
                                    strokeWidth={isActive ? 2 : 1.75}
                                    aria-hidden="true"
                                  />
                                )}
                                <span className="min-w-0 truncate">{item.label}</span>
                              </Link>
                              <button
                                type="button"
                                tabIndex={isExpanded ? 0 : -1}
                                aria-expanded={isSubOpen}
                                aria-controls={subPanelId}
                                aria-label={
                                  isSubOpen
                                    ? `Thu gọn mục con của ${item.label}`
                                    : `Mở rộng mục con của ${item.label}`
                                }
                                data-testid={`sidebar-toggle-${item.href.replace(/^\//, "")}`}
                                onClick={() => toggleParentSubItems(item.href)}
                                className="mr-1 inline-flex h-7 w-7 shrink-0 cursor-pointer items-center justify-center rounded-md text-[#647F9C] transition-colors duration-150 hover:bg-white/10 hover:text-white focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#60A5FA]"
                              >
                                <ChevronDown
                                  className={cn(
                                    "h-3.5 w-3.5 transition-transform duration-200 ease-out motion-reduce:transition-none",
                                    isActive ? "text-[#93C5FD]" : "",
                                    isSubOpen ? "rotate-0" : "-rotate-90",
                                  )}
                                  aria-hidden="true"
                                />
                              </button>
                            </div>
                          ) : (() => {
                            const badgeMeta = getSidebarItemBadgeMeta(item.href);
                            const navTooltip = badgeMeta?.tooltip
                              ? `${item.label} — ${badgeMeta.tooltip}`
                              : item.label;
                            return (
                              <Link
                                href={item.href}
                                prefetch={false}
                                tabIndex={isExpanded ? 0 : -1}
                                onClick={onNavigate}
                                title={
                                  collapsed || badgeMeta?.tooltip
                                    ? navTooltip
                                    : undefined
                                }
                                aria-label={
                                  collapsed || badgeMeta?.tooltip
                                    ? navTooltip
                                    : undefined
                                }
                                aria-current={isActive ? "page" : undefined}
                                data-testid={`sidebar-nav-${item.href.replace(/^\//, "")}`}
                                data-alert-pulse={badgeMeta?.pulse ?? "none"}
                                className={cn(
                                  "group relative flex items-center rounded-lg text-[13px] leading-5 transition-colors duration-150 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#60A5FA] focus-visible:ring-offset-2 focus-visible:ring-offset-navy-900",
                                  collapsed
                                    ? "h-9 justify-center px-2"
                                    : isMobileDrawer
                                      ? "min-h-[42px] gap-3 px-3 py-2.5"
                                      : "gap-2.5 px-2.5 py-[7px]",
                                  isActive
                                    ? "bg-[#1D4068] font-semibold text-white shadow-xs ring-1 ring-[#60A5FA]/25"
                                    : "font-medium text-[#D6E2EE] hover:bg-white/[0.07] hover:text-white",
                                  badgeMeta?.pulse === "critical" && !isActive
                                    ? "border border-[#EF4444]/40 bg-[#DC2626]/12"
                                    : badgeMeta?.pulse === "warning" && !isActive
                                      ? "border border-[#F59E0B]/35 bg-[#D97706]/10"
                                      : "",
                                )}
                              >
                                {isActive ? (
                                  <span
                                    aria-hidden="true"
                                    className="absolute inset-y-1.5 left-0 w-[3px] rounded-r-full bg-[#60A5FA]"
                                  />
                                ) : null}
                                {item.href === "/assistant" ? (
                                  <AiLuminaOrb
                                    size="nav"
                                    state={isActive ? "hover" : "idle"}
                                    testId="sidebar-assistant-orb"
                                    className="shrink-0"
                                  />
                                ) : (
                                  <Icon
                                    className={cn(
                                      "h-4 w-4 shrink-0 transition-colors duration-150",
                                      isActive
                                        ? "text-[#60A5FA]"
                                        : "text-[#839EB8] group-hover:text-white",
                                    )}
                                    strokeWidth={isActive ? 2 : 1.75}
                                    aria-hidden="true"
                                  />
                                )}
                                {!collapsed ? (
                                  <span className="flex min-w-0 flex-1 items-center justify-between gap-1.5">
                                    <span className="min-w-0 truncate">
                                      {item.label}
                                    </span>
                                    {badgeMeta && badgeMeta.count > 0 ? (
                                      <CountBadge
                                        count={badgeMeta.count}
                                        label={badgeMeta.label}
                                        tone={badgeMeta.tone}
                                        size="sm"
                                        pulse={badgeMeta.pulse}
                                        pulseKey={alertPulseKey}
                                        decorative
                                        testId={badgeMeta.testId}
                                      />
                                    ) : null}
                                  </span>
                                ) : badgeMeta && badgeMeta.count > 0 ? (
                                  <CountBadge
                                    count={badgeMeta.count}
                                    label={badgeMeta.label}
                                    tone={badgeMeta.tone}
                                    size="icon"
                                    pulse={badgeMeta.pulse}
                                    pulseKey={alertPulseKey}
                                    decorative
                                    testId={`${badgeMeta.testId}-collapsed`}
                                    className="absolute -top-0.5 right-0.5"
                                  />
                                ) : null}
                              </Link>
                            );
                          })()}
                          {!collapsed && hasSubItems ? (
                            <Suspense fallback={null}>
                              <SidebarNavSubItems
                                item={item}
                                pathname={pathname}
                                userPermissions={user.permissions}
                                isMobileDrawer={isMobileDrawer}
                                isOpen={isSubOpen}
                                panelId={subPanelId}
                                onNavigate={onNavigate}
                              />
                            </Suspense>
                          ) : null}
                        </div>
                      );
                    })}

                    {showWebsiteAdminInSection ? (
                      <a
                        href={WEBSITE_ADMIN_LAUNCHER.href}
                        target="_blank"
                        rel="noopener noreferrer"
                        tabIndex={isExpanded ? 0 : -1}
                        onClick={onNavigate}
                        title={
                          websiteAdminTooltip
                            ? `${WEBSITE_ADMIN_LAUNCHER.label} — ${websiteAdminTooltip}`
                            : collapsed
                              ? WEBSITE_ADMIN_LAUNCHER.label
                              : WEBSITE_ADMIN_LAUNCHER.description
                        }
                        aria-label={
                          websiteAdminTooltip
                            ? `${WEBSITE_ADMIN_LAUNCHER.label} — ${websiteAdminTooltip}`
                            : collapsed
                              ? WEBSITE_ADMIN_LAUNCHER.label
                              : undefined
                        }
                        data-testid="sidebar-nav-website-admin"
                        className={cn(
                          "group relative flex items-center rounded-lg text-[13px] leading-5 font-medium text-[#D6E2EE] transition-colors duration-150 hover:bg-white/[0.07] hover:text-white focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#60A5FA] focus-visible:ring-offset-2 focus-visible:ring-offset-navy-900",
                          collapsed
                            ? "h-9 justify-center px-2"
                            : isMobileDrawer
                              ? "min-h-[42px] gap-3 px-3 py-2.5"
                              : "gap-2.5 px-2.5 py-[7px]",
                        )}
                      >
                        <Globe
                          className="h-4 w-4 shrink-0 text-[#839EB8] transition-colors duration-150 group-hover:text-white"
                          strokeWidth={1.75}
                          aria-hidden="true"
                        />
                        {!collapsed ? (
                          <span className="flex min-w-0 flex-1 items-center justify-between gap-1.5">
                            <span className="min-w-0 truncate">
                              {WEBSITE_ADMIN_LAUNCHER.label}
                            </span>
                            <span className="flex shrink-0 items-center gap-1.5">
                              {websiteAdminActionCount > 0 ? (
                                <CountBadge
                                  count={websiteAdminActionCount}
                                  label="mục quản trị trang bán hàng cần xử lý"
                                  tone="danger"
                                  size="sm"
                                  decorative
                                  testId="sidebar-website-admin-badge"
                                />
                              ) : null}
                              <ExternalLink
                                className="h-3 w-3 shrink-0 text-[#7D97B2] group-hover:text-[#BDD0E4]"
                                aria-hidden="true"
                              />
                            </span>
                          </span>
                        ) : websiteAdminActionCount > 0 ? (
                          <CountBadge
                            count={websiteAdminActionCount}
                            label="mục quản trị trang bán hàng cần xử lý"
                            tone="danger"
                            size="icon"
                            decorative
                            testId="sidebar-website-admin-badge-collapsed"
                            className="absolute -top-0.5 right-0.5"
                          />
                        ) : null}
                      </a>
                    ) : null}
                  </div>
                </div>
              </div>
            </div>
          );
        })}
      </nav>

      <SidebarAccountMenu
        user={user}
        pathname={pathname}
        collapsed={collapsed}
        isMobileDrawer={isMobileDrawer}
        isLoggingOut={isLoggingOut}
        logoutError={logoutError}
        onLogout={onLogout}
        onNavigate={onNavigate}
      />
    </div>
  );
}

export function AppShell({
  user,
  children,
}: {
  user: AuthUserPublic;
  children: React.ReactNode;
}) {
  return (
    <MessagingRealtimeProvider key={user.id} user={user}>
      <NotificationCenterProvider key={user.id} user={user}>
        <AppShellInner user={user}>{children}</AppShellInner>
      </NotificationCenterProvider>
    </MessagingRealtimeProvider>
  );
}

function AppShellInner({
  user,
  children,
}: {
  user: AuthUserPublic;
  children: React.ReactNode;
}) {
  const {
    summary: notificationSummary,
    alertPulseLevel,
    alertPulseKey,
    unreadMessagesCount,
  } = useNotificationCenter();
  const pathname = usePathname();
  const router = useRouter();
  const [liveUser, setLiveUser] = useState<AuthUserPublic>(user);
  const userSyncKey = `${user.id}|${user.display_name}|${user.avatar_url ?? ""}|${user.role}`;
  const [prevUserSyncKey, setPrevUserSyncKey] = useState(userSyncKey);
  if (userSyncKey !== prevUserSyncKey) {
    setPrevUserSyncKey(userSyncKey);
    setLiveUser(user);
  }
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);
  const [sidebarCollapsed, setSidebarCollapsed] = useState(false);
  const [expandedSections, setExpandedSections] = useState<NavSectionKey[]>(
    () => getDefaultExpandedNavSections(pathname),
  );
  const [trackedPathname, setTrackedPathname] = useState(pathname);
  if (trackedPathname !== pathname) {
    setTrackedPathname(pathname);
    const activeSection = getNavItemByPath(pathname).section;
    setExpandedSections((prev) =>
      prev.includes(activeSection) ? prev : [...prev, activeSection],
    );
  }
  const [isLoggingOut, setIsLoggingOut] = useState(false);
  const [logoutError, setLogoutError] = useState("");

  const currentNav = getNavItemByPath(pathname);
  const CurrentNavIcon = currentNav.icon;
  const canUseAi = userHasPermission(user, "assistant:use");
  const canViewAlerts = userHasPermission(user, "alerts:view");
  const canUseMessages = userHasPermission(user, "messages:use");
  const unreadCommunication =
    unreadMessagesCount + (notificationSummary?.policies?.unconfirmed_count ?? 0);

  const menuTriggerRef = useRef<HTMLButtonElement | null>(null);
  const closeButtonRef = useRef<HTMLButtonElement | null>(null);
  const drawerRef = useRef<HTMLElement | null>(null);
  const wasOpenRef = useRef(false);
  const hasRestoredSectionsRef = useRef(false);

  const handleToggleSection = (sectionKey: NavSectionKey) => {
    setExpandedSections((prev) => {
      const next = prev.includes(sectionKey)
        ? prev.filter((item) => item !== sectionKey)
        : [...prev, sectionKey];
      writeStoredExpandedSections(next);
      return next;
    });
  };

  useEffect(() => {
    if (hasRestoredSectionsRef.current) {
      return;
    }
    hasRestoredSectionsRef.current = true;
    let active = true;
    void Promise.resolve().then(() => {
      if (!active) {
        return;
      }
      try {
        const raw = window.localStorage.getItem(SIDEBAR_SECTIONS_STORAGE_KEY);
        if (!raw) {
          return;
        }
        const parsed = JSON.parse(raw);
        if (!Array.isArray(parsed)) {
          return;
        }
        const valid = parsed.filter(isValidNavSectionKey);
        const activeSection = getNavItemByPath(pathname).section;
        const next = valid.includes(activeSection)
          ? valid
          : [...valid, activeSection];
        setExpandedSections(next);
      } catch {
        // Ignore corrupted storage entries and preserve default groups.
      }
    });
    return () => {
      active = false;
    };
  }, [pathname]);

  useEffect(() => {
    let active = true;
    const applyDetail = (detail: AccountProfileUpdateDetail | null) => {
      if (!active || !detail || detail.userId !== user.id) {
        return;
      }
      setLiveUser((prev) => ({
        ...prev,
        display_name:
          typeof detail.display_name === "string" && detail.display_name.trim()
            ? detail.display_name
            : prev.display_name,
        avatar_url:
          "avatar_url" in detail ? detail.avatar_url : prev.avatar_url,
      }));
    };

    void Promise.resolve().then(() => {
      applyDetail(getLatestAccountProfilePatch(user.id));
    });

    const handleProfileUpdated = (event: Event) => {
      const detail = (event as CustomEvent<AccountProfileUpdateDetail>).detail;
      applyDetail(detail ?? null);
    };
    window.addEventListener(ACCOUNT_PROFILE_UPDATED_EVENT, handleProfileUpdated);
    return () => {
      active = false;
      window.removeEventListener(
        ACCOUNT_PROFILE_UPDATED_EVENT,
        handleProfileUpdated,
      );
    };
  }, [user.id]);

  useEffect(() => {
    const handleAuthRedirect = (event: Event) => {
      clearAccountProfilePatches();
      clearAllClientRuntimeCaches();
      clearInFlightGetRequests();
      const target = (event as CustomEvent<{ target?: string }>).detail?.target;
      if (target) {
        router.replace(target);
        router.refresh();
      }
    };
    window.addEventListener(AUTH_REDIRECT_EVENT, handleAuthRedirect);
    return () => {
      window.removeEventListener(AUTH_REDIRECT_EVENT, handleAuthRedirect);
    };
  }, [router]);

  const handleLogout = async () => {
    if (isLoggingOut) {
      return;
    }
    setIsLoggingOut(true);
    setLogoutError("");

    try {
      await postAuthLogout();
      clearNotificationCenterMemoryCache();
      clearAccountProfilePatches();
      clearAllClientRuntimeCaches();
      clearInFlightGetRequests();
      window.location.replace("/login");
    } catch (error) {
      if (error instanceof ApiClientError && error.status === 401) {
        clearNotificationCenterMemoryCache();
        clearAccountProfilePatches();
        clearAllClientRuntimeCaches();
        window.location.replace("/login");
        return;
      }
      setLogoutError(
        formatUserFacingError(
          error,
          "Không thể đăng xuất lúc này. Vui lòng thử lại.",
        ),
      );
      setIsLoggingOut(false);
    }
  };

  useEffect(() => {
    if (mobileMenuOpen) {
      wasOpenRef.current = true;
      closeButtonRef.current?.focus();

      const handleKeyDown = (event: KeyboardEvent) => {
        if (event.key === "Escape") {
          event.preventDefault();
          setMobileMenuOpen(false);
          return;
        }
        if (event.key !== "Tab" || !drawerRef.current) {
          return;
        }
        const focusables = drawerRef.current.querySelectorAll<HTMLElement>(
          'a[href], button:not([disabled]), [tabindex]:not([tabindex="-1"])',
        );
        if (focusables.length === 0) {
          return;
        }
        const first = focusables[0];
        const last = focusables[focusables.length - 1];
        if (event.shiftKey && document.activeElement === first) {
          event.preventDefault();
          last.focus();
        } else if (!event.shiftKey && document.activeElement === last) {
          event.preventDefault();
          first.focus();
        }
      };

      window.addEventListener("keydown", handleKeyDown);
      return () => window.removeEventListener("keydown", handleKeyDown);
    }

    if (wasOpenRef.current) {
      wasOpenRef.current = false;
      menuTriggerRef.current?.focus();
    }
  }, [mobileMenuOpen]);

  return (
    <div
      className="group/shell min-h-screen bg-neutral text-on-surface"
      data-sidebar-collapsed={sidebarCollapsed ? "true" : "false"}
    >
      {/* Desktop Sidebar */}
      <aside
        className={cn(
          "fixed inset-y-0 left-0 z-30 hidden border-r border-navy-800 bg-navy-900 transition-[width] duration-150 motion-reduce:transition-none lg:block print:hidden",
          sidebarCollapsed ? "w-[68px]" : "w-[240px]",
        )}
      >
        <SidebarContent
          pathname={pathname}
          user={liveUser}
          collapsed={sidebarCollapsed}
          expandedSections={expandedSections}
          onToggleSection={handleToggleSection}
          onToggleCollapse={() => setSidebarCollapsed((prev) => !prev)}
          isLoggingOut={isLoggingOut}
          logoutError={logoutError}
          unreadMessagesCount={unreadMessagesCount}
          notificationSummary={notificationSummary}
          alertPulseLevel={alertPulseLevel}
          alertPulseKey={alertPulseKey}
          onLogout={() => void handleLogout()}
        />
      </aside>

      {/* Mobile Drawer */}
      {mobileMenuOpen ? (
        <div
          id="mobile-nav-drawer"
          className="fixed inset-0 z-50 lg:hidden print:hidden"
          role="dialog"
          aria-modal="true"
          aria-label="Thanh điều hướng"
        >
          <div
            className="fixed inset-0 bg-navy-900/50 backdrop-blur-[1px]"
            onClick={() => setMobileMenuOpen(false)}
          />
          <aside
            ref={drawerRef}
            className="relative z-10 flex h-full w-72 max-w-[85vw] flex-col border-r border-navy-800 bg-navy-900 shadow-2xl"
          >
            <div className="absolute top-2 right-2.5 z-20">
              <Button
                ref={closeButtonRef}
                variant="ghost"
                size="icon"
                className="h-10 w-10 text-white hover:bg-white/10 hover:text-white focus-visible:ring-[#60A5FA] focus-visible:ring-offset-navy-900"
                aria-label="Đóng thanh điều hướng"
                onClick={() => setMobileMenuOpen(false)}
              >
                <X className="h-5 w-5" aria-hidden="true" />
              </Button>
            </div>
            <SidebarContent
              pathname={pathname}
              user={liveUser}
              isMobileDrawer={true}
              expandedSections={expandedSections}
              onToggleSection={handleToggleSection}
              isLoggingOut={isLoggingOut}
              logoutError={logoutError}
              unreadMessagesCount={unreadMessagesCount}
              notificationSummary={notificationSummary}
              alertPulseLevel={alertPulseLevel}
              alertPulseKey={alertPulseKey}
              onLogout={() => void handleLogout()}
              onNavigate={() => setMobileMenuOpen(false)}
            />
          </aside>
        </div>
      ) : null}

      <div
        className={cn(
          "min-w-0 transition-[padding-left] duration-150 motion-reduce:transition-none print:pl-0",
          sidebarCollapsed ? "lg:pl-[68px]" : "lg:pl-[240px]",
        )}
      >
        <header className="sticky top-0 z-20 flex h-14 flex-nowrap items-center justify-between gap-2 border-b border-border bg-surface/95 px-3.5 backdrop-blur-xs sm:gap-3 sm:px-5 xl:px-7 print:hidden">
          <div className="flex min-w-0 flex-1 items-center gap-2 sm:gap-2.5">
            <Button
              ref={menuTriggerRef}
              variant="outline"
              size="icon"
              className="relative h-9 w-9 shrink-0 lg:hidden"
              aria-label="Mở thanh điều hướng"
              aria-expanded={mobileMenuOpen}
              aria-controls="mobile-nav-drawer"
              onClick={() => setMobileMenuOpen(true)}
            >
              <Menu className="h-5 w-5" aria-hidden="true" />
              {((notificationSummary?.branch_ops.total_pending_count ?? 0) > 0 ||
                (notificationSummary?.website_admin.total_actionable_count ?? 0) > 0) ? (
                <span
                  data-testid="mobile-nav-pending-dot"
                  aria-hidden="true"
                  className="absolute -top-0.5 -right-0.5 h-2.5 w-2.5 rounded-full bg-[var(--badge-count-bg)] ring-2 ring-surface"
                />
              ) : null}
            </Button>

            <div
              className="hidden h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-primary-soft text-primary sm:flex"
              aria-hidden="true"
            >
              {currentNav.href === "/assistant" ? (
                <AiLuminaOrb size="nav" state="idle" testId="header-title-assistant-orb" />
              ) : (
                <CurrentNavIcon className="h-4 w-4" strokeWidth={1.85} />
              )}
            </div>

            <div
              className="flex min-w-0 flex-1 items-baseline gap-2.5"
              title={currentNav.description}
            >
              <h1 className="line-clamp-2 text-[14.5px] leading-tight font-semibold tracking-tight text-on-surface sm:truncate sm:text-[17px] sm:leading-6 2xl:shrink-0">
                {currentNav.pageTitle}
              </h1>
              <span
                aria-hidden="true"
                className="hidden text-border-strong 2xl:inline"
              >
                ·
              </span>
              <p className="hidden min-w-0 flex-1 truncate text-xs text-text-muted 2xl:block">
                {currentNav.description}
              </p>
            </div>
          </div>

          <div className="flex shrink-0 flex-nowrap items-center gap-1.5 sm:gap-2">
            {user.location_access_mode === "SCOPED" &&
            user.assigned_locations &&
            user.assigned_locations.length > 0 ? (
              <div
                data-testid="header-scoped-branch-badge"
                title={user.assigned_locations
                  .map((loc) => loc.location_name)
                  .join(" · ")}
                className="hidden h-8 max-w-[220px] shrink-0 items-center gap-1.5 rounded-lg border border-primary/30 bg-primary-soft/80 px-2.5 text-xs font-semibold text-primary md:inline-flex sm:max-w-[280px]"
              >
                <MapPin className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
                <span className="truncate">
                  {user.assigned_locations[0].location_name}
                  {user.assigned_locations.length > 1
                    ? ` (+${user.assigned_locations.length - 1})`
                    : ""}
                </span>
              </div>
            ) : null}

            {canUseMessages ? (
              <Link
                href="/messages"
                prefetch={false}
                data-testid="header-messages-shortcut"
                aria-label={
                  unreadCommunication > 0
                    ? `Trao đổi nội bộ (${unreadCommunication} mục chưa đọc)`
                    : "Mở Trao đổi nội bộ"
                }
                title="Tin nhắn và chính sách giữa chủ doanh nghiệp với quản lý cơ sở"
                className={cn(
                  "relative inline-flex h-9 w-9 shrink-0 items-center justify-center gap-1.5 rounded-lg border px-0 text-xs font-medium whitespace-nowrap transition-colors duration-150 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary sm:h-8 lg:w-auto lg:px-2.5",
                  pathname === "/messages"
                    ? "border-teal-600/40 bg-teal-50 text-teal-800"
                    : "border-border bg-surface text-on-surface hover:border-teal-600/40 hover:bg-teal-50/50 hover:text-teal-800",
                )}
              >
                <MessageSquare
                  className="h-4 w-4 shrink-0 text-teal-700 sm:h-3.5 sm:w-3.5"
                  aria-hidden="true"
                />
                <span className="hidden lg:inline">Trao đổi</span>
                {unreadCommunication > 0 ? (
                  <CountBadge
                    count={unreadCommunication}
                    label="mục chưa đọc"
                    tone="danger"
                    size="xs"
                    decorative
                    testId="header-messages-unread-badge"
                    className="max-lg:absolute max-lg:-top-1 max-lg:-right-1"
                  />
                ) : null}
              </Link>
            ) : null}

            {canUseAi ? (
              <Link
                href="/assistant"
                prefetch={false}
                aria-label="Trợ lý AI"
                title="Trợ lý AI"
                data-testid="header-ai-shortcut"
                className={cn(
                  "group hidden h-8 w-8 shrink-0 items-center justify-center gap-1.5 rounded-lg border px-0 text-xs font-medium whitespace-nowrap transition-colors duration-150 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary sm:inline-flex lg:w-auto lg:px-2.5",
                  pathname === "/assistant"
                    ? "border-primary/35 bg-primary-soft text-primary"
                    : "border-border bg-surface text-on-surface hover:border-primary/35 hover:bg-primary-soft/50 hover:text-primary",
                )}
              >
                <AiLuminaOrb
                  size="nav"
                  state={pathname === "/assistant" ? "hover" : "idle"}
                  testId="header-ai-shortcut-orb"
                />
                <span className="hidden lg:inline">Trợ lý AI</span>
              </Link>
            ) : null}

            <ThemeToggle className="hidden h-8 w-8 sm:inline-flex" />

            <div className="hidden sm:block">
              <ApiStatusBadge />
            </div>

            <NotificationBellMenu
              canViewAlerts={canViewAlerts}
              userId={user.id}
            />

            <Link
              href="/settings?tab=profile"
              prefetch={false}
              data-testid="header-account-link"
              aria-label={`Tài khoản ${liveUser.display_name} (${getRoleLabel(liveUser.role)})`}
              className="inline-flex h-9 shrink-0 items-center gap-1.5 rounded-lg border border-border bg-neutral/60 px-2 text-xs transition-colors duration-150 hover:bg-surface-subtle focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary sm:h-8 lg:hidden"
            >
              <UserAvatar
                displayName={liveUser.display_name}
                username={liveUser.username}
                avatarUrl={liveUser.avatar_url}
                size="xs"
                tone="light"
              />
            </Link>
          </div>
        </header>

        <main className="mx-auto w-full min-w-0 max-w-[1560px] overflow-x-clip px-3.5 py-4 sm:px-5 sm:py-5 xl:px-7 print:max-w-none print:p-0">
          {children}
        </main>
      </div>
    </div>
  );
}
