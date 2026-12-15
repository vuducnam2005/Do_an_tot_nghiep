"use client";

import { Suspense, useEffect, useRef, useState } from "react";
import Link from "next/link";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import {
  AlertTriangle,
  Building2,
  ChevronDown,
  KeyRound,
  Loader2,
  LogOut,
  MapPin,
  Menu,
  MessageSquare,
  PanelLeftClose,
  PanelLeftOpen,
  Sparkles,
  X,
} from "lucide-react";
import { BrandLogo } from "@/components/brand/brand-logo";
import {
  getAiStatusHeaderBadge,
  getUserInitials,
} from "@/components/dashboard/dashboard-helpers";
import {
  API_STATUS_REFRESH_EVENT,
  ApiStatusBadge,
} from "@/components/layout/api-status-badge";
import { NotificationBellMenu } from "@/components/layout/notification-bell-menu";
import {
  MessagingRealtimeProvider,
  useMessagingRealtime,
} from "@/components/messaging/messaging-realtime-provider";
import {
  canUserAccessNavItem,
  getDefaultExpandedNavSections,
  getNavItemByPath,
  NAV_ITEMS,
  NAV_SECTIONS,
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
  fetchAiOperationalSummary,
  fetchAiStatus,
  fetchTenantContext,
  postAuthLogout,
  switchTenantContext,
  TENANT_CONTEXT_CHANGED_EVENT,
} from "@/lib/api/client";
import {
  clearAllClientRuntimeCaches,
  invalidateShellProbeCache,
  readShellProbeCache,
  runDeduplicatedShellProbe,
} from "@/lib/api/runtime-cache";
import { parseAdvisorTabParam } from "@/components/advisor/advisor-helpers";
import type { TenantContextResponse } from "@/types/tenant";
import { formatUserFacingError } from "@/lib/plain-language";
import { cn } from "@/lib/utils";
import type {
  AiOperationalSummaryResponse,
  AiProviderStatus,
} from "@/types/ai";
import type { AuthUserPublic } from "@/types/auth";

const SIDEBAR_SECTIONS_STORAGE_KEY = "rda.sidebar.expanded-sections.v3";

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
  if (!item.subItems || item.subItems.length === 0) {
    return null;
  }
  const visibleSubs = item.subItems.filter((sub) =>
    canUserAccessNavItem(userPermissions, sub),
  );
  if (visibleSubs.length === 0) {
    return null;
  }

  const isOnParent =
    pathname === item.href || pathname.startsWith(`${item.href}/`);
  const activeAdvisorTab = isOnParent
    ? parseAdvisorTabParam(searchParams.get("advisor_tab"))
    : null;

  const handleSubClick = (
    e: React.MouseEvent<HTMLAnchorElement>,
    tabKey: string,
  ) => {
    if (pathname === item.href) {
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
      onNavigate?.();
    } else {
      onNavigate?.();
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
          className={cn(
            "mt-1 mb-1.5 ml-[19px] space-y-0.5 border-l border-white/15 pl-2.5 transition-transform duration-250 ease-[cubic-bezier(0.22,1,0.36,1)] motion-reduce:transition-none",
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
                data-testid={`sidebar-subtab-${sub.tabKey}`}
                aria-current={isSubActive ? "page" : undefined}
                style={{
                  transitionDelay: isOpen ? `${idx * 24}ms` : "0ms",
                }}
                className={cn(
                  "group relative flex items-center rounded-md text-[12px] leading-4 transition-[opacity,transform,background-color,color] duration-200 ease-[cubic-bezier(0.22,1,0.36,1)] motion-reduce:transition-none focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#60A5FA] focus-visible:ring-offset-2 focus-visible:ring-offset-navy-900",
                  isOpen
                    ? "translate-y-0 opacity-100"
                    : "-translate-y-1 opacity-0",
                  isMobileDrawer
                    ? "min-h-[36px] gap-2.5 px-2.5 py-2"
                    : "gap-2 px-2 py-1.5",
                  isSubActive
                    ? "bg-[#1C3E66] font-medium text-white shadow-2xs"
                    : "font-normal text-[#9BB2CA] hover:bg-white/[0.06] hover:text-white",
                )}
              >
                <span
                  aria-hidden="true"
                  className={cn(
                    "absolute -left-[13px] top-1/2 h-1.5 w-1.5 -translate-y-1/2 rounded-full transition-[background-color,box-shadow,transform] duration-200",
                    isSubActive
                      ? "scale-110 bg-[#60A5FA] ring-2 ring-[#60A5FA]/30"
                      : "bg-white/20 group-hover:bg-white/50",
                  )}
                />
                <SubIcon
                  className={cn(
                    "h-3.5 w-3.5 shrink-0 transition-colors duration-150",
                    isSubActive
                      ? "text-[#60A5FA]"
                      : "text-[#6F8AA6] group-hover:text-[#CBD5E1]",
                  )}
                  strokeWidth={1.75}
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
  onLogout,
  onNavigate,
}: SidebarContentProps) {
  const userInitials = getUserInitials(user.display_name, user.username);
  const roleLabel = getRoleLabel(user.role);
  const [expandedParents, setExpandedParents] = useState<string[]>(() => [
    "/advisor",
  ]);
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
          "sidebar-scroll flex-1 overflow-y-auto py-3 pb-4",
          collapsed ? "space-y-2 px-2" : "space-y-1 px-2.5",
        )}
      >
        {NAV_SECTIONS.filter((s) => !s.pinToBottom).map((section, sectionIndex) => {
          const items = NAV_ITEMS.filter(
            (item) =>
              item.section === section.key &&
              !item.pinToBottom &&
              canUserAccessNavItem(user.permissions, item),
          );
          if (items.length === 0) {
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
                    <span className="truncate text-[10.5px] leading-4 font-bold tracking-[0.075em] uppercase">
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
                      const isTopAnchor = hideHeader;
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
                          ) : (
                            <Link
                              href={item.href}
                              prefetch={false}
                              tabIndex={isExpanded ? 0 : -1}
                              onClick={onNavigate}
                              title={collapsed ? item.label : undefined}
                              aria-label={collapsed ? item.label : undefined}
                              aria-current={isActive ? "page" : undefined}
                              data-testid={`sidebar-nav-${item.href.replace(/^\//, "")}`}
                              className={cn(
                                "group relative flex items-center rounded-lg leading-5 transition-colors duration-150 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#60A5FA] focus-visible:ring-offset-2 focus-visible:ring-offset-navy-900",
                                isTopAnchor ? "text-[13.5px]" : "text-[13px]",
                                collapsed
                                  ? "h-9 justify-center px-2"
                                  : isMobileDrawer
                                    ? "min-h-[42px] gap-3 px-3 py-2.5"
                                    : "gap-2.5 px-2.5 py-[7px]",
                                isActive
                                  ? "bg-[#1D4068] font-semibold text-white shadow-xs ring-1 ring-[#60A5FA]/25"
                                  : isTopAnchor
                                    ? "font-semibold text-[#E8F0F8] hover:bg-white/[0.08] hover:text-white"
                                    : "font-medium text-[#D6E2EE] hover:bg-white/[0.07] hover:text-white",
                              )}
                            >
                              {isActive ? (
                                <span
                                  aria-hidden="true"
                                  className="absolute inset-y-1.5 left-0 w-[3px] rounded-r-full bg-[#60A5FA]"
                                />
                              ) : null}
                              <Icon
                                className={cn(
                                  "h-4 w-4 shrink-0 transition-colors duration-150",
                                  isActive
                                    ? "text-[#60A5FA]"
                                    : isTopAnchor
                                      ? "text-[#93C5FD] group-hover:text-white"
                                      : "text-[#839EB8] group-hover:text-white",
                                )}
                                strokeWidth={isActive ? 2 : 1.75}
                                aria-hidden="true"
                              />
                              {!collapsed ? (
                                <span className="min-w-0 flex-1 truncate">
                                  {item.label}
                                </span>
                              ) : null}
                            </Link>
                          )}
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
                  </div>
                </div>
              </div>
            </div>
          );
        })}
      </nav>

      {/* Pinned bottom navigation item: Trao đổi nội bộ */}
      {(() => {
        const pinnedItems = NAV_ITEMS.filter(
          (item) =>
            item.pinToBottom && canUserAccessNavItem(user.permissions, item),
        );
        if (pinnedItems.length === 0) {
          return null;
        }
        return (
          <div
            aria-label="Kênh trao đổi nội bộ"
            className={cn(
              "shrink-0 border-t border-white/10 bg-[#0D2338]/75",
              collapsed ? "p-2" : "px-2.5 py-2",
            )}
          >
            {!collapsed ? (
              <p className="mb-1 px-2 text-[10px] leading-3.5 font-bold tracking-[0.08em] text-[#6B8AA8] uppercase">
                Kết nối nội bộ
              </p>
            ) : null}
            <div className="space-y-0.5">
              {pinnedItems.map((item) => {
                const Icon = item.icon;
                const isActive =
                  pathname === item.href ||
                  pathname.startsWith(`${item.href}/`);
                return (
                  <Link
                    key={item.href}
                    href={item.href}
                    prefetch={false}
                    onClick={onNavigate}
                    title={collapsed ? item.label : undefined}
                    aria-label={collapsed ? item.label : undefined}
                    aria-current={isActive ? "page" : undefined}
                    data-testid={`sidebar-nav-${item.href.replace(/^\//, "")}`}
                    className={cn(
                      "group relative flex items-center rounded-lg text-[13px] leading-5 transition-colors duration-150 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#2DD4BF] focus-visible:ring-offset-2 focus-visible:ring-offset-navy-900",
                      collapsed
                        ? "h-9 justify-center px-2"
                        : isMobileDrawer
                          ? "min-h-[42px] gap-3 px-3 py-2.5"
                          : "gap-2.5 px-2.5 py-2",
                      isActive
                        ? "bg-[#124152] font-semibold text-white shadow-xs ring-1 ring-[#2DD4BF]/35"
                        : "bg-white/[0.03] font-medium text-[#DCE8F4] hover:bg-white/[0.08] hover:text-white",
                    )}
                  >
                    {isActive ? (
                      <span
                        aria-hidden="true"
                        className="absolute inset-y-1.5 left-0 w-[3px] rounded-r-full bg-[#2DD4BF]"
                      />
                    ) : null}
                    <Icon
                      className={cn(
                        "h-4 w-4 shrink-0 transition-colors duration-150",
                        isActive
                          ? "text-[#2DD4BF]"
                          : "text-[#5EEAD4]/85 group-hover:text-[#2DD4BF]",
                      )}
                      strokeWidth={isActive ? 2 : 1.85}
                      aria-hidden="true"
                    />
                    {!collapsed ? (
                      <span className="flex min-w-0 flex-1 items-center justify-between gap-1.5">
                        <span className="min-w-0 truncate">{item.label}</span>
                        {item.href === "/messages" && unreadMessagesCount > 0 ? (
                          <span
                            data-testid="sidebar-messages-unread-badge"
                            className="inline-flex min-w-[18px] items-center justify-center rounded-full bg-[#EF4444] px-1.5 py-0.5 text-[10px] leading-none font-bold tabular-nums text-white"
                          >
                            {unreadMessagesCount > 99 ? "99+" : unreadMessagesCount}
                          </span>
                        ) : null}
                      </span>
                    ) : item.href === "/messages" && unreadMessagesCount > 0 ? (
                      <span
                        aria-label={`${unreadMessagesCount} tin nhắn chưa đọc`}
                        className="absolute top-1.5 right-1.5 h-2 w-2 rounded-full bg-[#EF4444]"
                      />
                    ) : null}
                  </Link>
                );
              })}
            </div>
          </div>
        );
      })()}

      <div
        className={cn(
          "shrink-0 border-t border-white/10",
          collapsed ? "space-y-1.5 p-2" : "space-y-2 px-2.5 py-2.5",
        )}
      >
        {collapsed ? (
          <div
            title={`${user.display_name} (${roleLabel})`}
            className="mx-auto flex h-8 w-8 items-center justify-center rounded-full border border-white/10 bg-navy-800 text-[11px] font-semibold text-[#93C5FD]"
          >
            <span aria-hidden="true">{userInitials}</span>
            <span className="sr-only">
              {user.display_name} ({roleLabel})
            </span>
          </div>
        ) : (
          <div className="rounded-lg border border-white/10 bg-white/[0.04] px-2.5 py-2">
            <div className="flex items-center gap-2">
              <span
                className="inline-flex h-7 w-7 shrink-0 items-center justify-center rounded-full bg-navy-800 text-[11px] font-semibold text-[#93C5FD]"
                aria-hidden="true"
              >
                {userInitials}
              </span>
              <div className="min-w-0 flex-1">
                <p
                  title={user.display_name}
                  className="truncate text-xs leading-4 font-semibold text-white"
                >
                  {user.display_name}
                </p>
                <p className="mt-0.5 truncate text-[10.5px] leading-4 text-[#94A3B8]">
                  <span className="font-medium text-[#93C5FD]">{roleLabel}</span>
                  <span aria-hidden="true" className="mx-1 text-white/25">
                    ·
                  </span>
                  <span className="font-mono text-[#CBD5E1]">
                    @{user.username}
                  </span>
                </p>
              </div>
            </div>
          </div>
        )}

        {logoutError ? (
          collapsed ? (
            <div
              role="alert"
              title={logoutError}
              aria-label={logoutError}
              className="flex items-center justify-center rounded-lg border border-red-400/40 bg-red-950/70 p-1.5 text-red-100"
            >
              <AlertTriangle className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
              <span className="sr-only">{logoutError}</span>
            </div>
          ) : (
            <div
              role="alert"
              className="flex items-start gap-2 rounded-lg border border-red-400/40 bg-red-950/70 px-2.5 py-1.5 text-[11px] leading-snug text-red-100"
            >
              <AlertTriangle className="mt-0.5 h-3.5 w-3.5 shrink-0" aria-hidden="true" />
              <span>{logoutError}</span>
            </div>
          )
        ) : null}

        <div
          className={cn(
            collapsed ? "flex flex-col gap-1.5" : "grid grid-cols-2 gap-1.5",
          )}
        >
          <Link
            href="/change-password"
            prefetch={false}
            onClick={onNavigate}
            title={collapsed ? "Đổi mật khẩu" : undefined}
            aria-label={collapsed ? "Đổi mật khẩu" : undefined}
            className={cn(
              "inline-flex items-center justify-center gap-1 rounded-lg border border-white/12 bg-white/[0.04] px-2 text-[11.5px] leading-4 font-medium text-on-navy-muted transition-colors duration-150 hover:bg-white/10 hover:text-white focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#60A5FA] focus-visible:ring-offset-2 focus-visible:ring-offset-navy-900",
              collapsed ? "h-8" : isMobileDrawer ? "min-h-[38px] py-2" : "py-1.5",
            )}
          >
            <KeyRound className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
            {!collapsed ? <span>Đổi mật khẩu</span> : null}
          </Link>

          <button
            type="button"
            disabled={isLoggingOut}
            onClick={onLogout}
            title={collapsed ? "Đăng xuất" : undefined}
            aria-label={collapsed ? "Đăng xuất" : undefined}
            className={cn(
              "inline-flex cursor-pointer items-center justify-center gap-1 rounded-lg border border-white/12 bg-white/[0.04] px-2 text-[11.5px] leading-4 font-medium text-on-navy-muted transition-colors duration-150 hover:bg-white/10 hover:text-white focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#60A5FA] focus-visible:ring-offset-2 focus-visible:ring-offset-navy-900 disabled:cursor-not-allowed disabled:opacity-60",
              collapsed ? "h-8" : isMobileDrawer ? "min-h-[38px] py-2" : "py-1.5",
            )}
          >
            {isLoggingOut ? (
              <Loader2 className="h-3.5 w-3.5 shrink-0 animate-spin" aria-hidden="true" />
            ) : (
              <LogOut className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
            )}
            {!collapsed ? (
              <span>{isLoggingOut ? "Đang thoát" : "Đăng xuất"}</span>
            ) : null}
          </button>
        </div>
      </div>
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
    <MessagingRealtimeProvider user={user}>
      <AppShellInner user={user}>{children}</AppShellInner>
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
  const { unreadMessagesCount } = useMessagingRealtime();
  const pathname = usePathname();
  const router = useRouter();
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
  const shellUserKey = `u:${user.id}`;
  const [aiStatus, setAiStatus] = useState<AiProviderStatus | null>(() =>
    readShellProbeCache<AiProviderStatus>(`${shellUserKey}:ai-status`),
  );
  const [aiOpSummary, setAiOpSummary] =
    useState<AiOperationalSummaryResponse | null>(() =>
      readShellProbeCache<AiOperationalSummaryResponse>(`${shellUserKey}:ai-op`),
    );
  const [tenantCtx, setTenantCtx] = useState<TenantContextResponse | null>(() =>
    readShellProbeCache<TenantContextResponse>(`${shellUserKey}:tenant`),
  );
  const [switchingTenant, setSwitchingTenant] = useState(false);

  const currentNav = getNavItemByPath(pathname);
  const CurrentNavIcon = currentNav.icon;
  const canUseAi = userHasPermission(user, "assistant:use");
  const canViewAlerts = userHasPermission(user, "alerts:view");
  const canUseMessages = userHasPermission(user, "messages:use");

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
    const handleAuthRedirect = (event: Event) => {
      clearAllClientRuntimeCaches();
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

  useEffect(() => {
    if (!canUseAi) {
      return;
    }
    let active = true;

    const loadAiStatus = async (force = false) => {
      if (!canUseAi) {
        return;
      }
      try {
        const [res, op] = await Promise.all([
          runDeduplicatedShellProbe(
            `${shellUserKey}:ai-status`,
            () => fetchAiStatus(),
            { force },
          ),
          runDeduplicatedShellProbe(
            `${shellUserKey}:ai-op`,
            () => fetchAiOperationalSummary(),
            { force },
          ).catch(() => null),
        ]);
        if (active) {
          setAiStatus(res);
          if (op) {
            setAiOpSummary(op);
          }
        }
      } catch {
        // Keep header non-blocking if AI readiness probe fails.
      }
    };

    void loadAiStatus(false);
    const handleRefresh = () => {
      invalidateShellProbeCache(`${shellUserKey}:ai-`);
      void loadAiStatus(true);
    };
    window.addEventListener(API_STATUS_REFRESH_EVENT, handleRefresh);
    return () => {
      active = false;
      window.removeEventListener(API_STATUS_REFRESH_EVENT, handleRefresh);
    };
  }, [canUseAi, shellUserKey]);

  useEffect(() => {
    let active = true;
    const loadTenant = async (force = false) => {
      try {
        const ctx = await runDeduplicatedShellProbe(
          `${shellUserKey}:tenant`,
          () => fetchTenantContext(),
          { force },
        );
        if (active) {
          setTenantCtx(ctx);
        }
      } catch {
        // Keep header non-blocking if tenant probe fails temporarily.
      }
    };
    void loadTenant(false);
    const onTenantChanged = (event: Event) => {
      clearAllClientRuntimeCaches();
      const next = (
        event as CustomEvent<{ context?: TenantContextResponse }>
      ).detail?.context;
      if (next) {
        setTenantCtx(next);
      } else {
        void loadTenant(true);
      }
    };
    window.addEventListener(TENANT_CONTEXT_CHANGED_EVENT, onTenantChanged);
    return () => {
      active = false;
      window.removeEventListener(TENANT_CONTEXT_CHANGED_EVENT, onTenantChanged);
    };
  }, [shellUserKey]);

  const handleHeaderSwitchTenant = async (nextTenantId: string) => {
    if (!nextTenantId || switchingTenant) {
      return;
    }
    setSwitchingTenant(true);
    try {
      const updated = await switchTenantContext({ tenant_id: nextTenantId });
      clearAllClientRuntimeCaches();
      setTenantCtx(updated);
      router.refresh();
    } catch {
      // Ignore header transient errors cleanly without crashing shell.
    } finally {
      setSwitchingTenant(false);
    }
  };

  const handleLogout = async () => {
    if (isLoggingOut) {
      return;
    }
    setIsLoggingOut(true);
    setLogoutError("");

    try {
      await postAuthLogout();
      clearAllClientRuntimeCaches();
      window.location.replace("/login");
    } catch (error) {
      if (error instanceof ApiClientError && error.status === 401) {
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

  const aiBadge = canUseAi
    ? getAiStatusHeaderBadge(aiStatus, aiOpSummary)
    : null;
  const userInitials = getUserInitials(user.display_name, user.username);

  return (
    <div className="min-h-screen bg-neutral text-on-surface">
      {/* Desktop Sidebar */}
      <aside
        className={cn(
          "fixed inset-y-0 left-0 z-30 hidden border-r border-navy-800 bg-navy-900 transition-[width] duration-150 motion-reduce:transition-none lg:block print:hidden",
          sidebarCollapsed ? "w-[68px]" : "w-[240px]",
        )}
      >
        <SidebarContent
          pathname={pathname}
          user={user}
          collapsed={sidebarCollapsed}
          expandedSections={expandedSections}
          onToggleSection={handleToggleSection}
          onToggleCollapse={() => setSidebarCollapsed((prev) => !prev)}
          isLoggingOut={isLoggingOut}
          logoutError={logoutError}
          unreadMessagesCount={unreadMessagesCount}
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
              user={user}
              isMobileDrawer={true}
              expandedSections={expandedSections}
              onToggleSection={handleToggleSection}
              isLoggingOut={isLoggingOut}
              logoutError={logoutError}
              unreadMessagesCount={unreadMessagesCount}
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
              className="h-9 w-9 shrink-0 lg:hidden"
              aria-label="Mở thanh điều hướng"
              aria-expanded={mobileMenuOpen}
              aria-controls="mobile-nav-drawer"
              onClick={() => setMobileMenuOpen(true)}
            >
              <Menu className="h-5 w-5" aria-hidden="true" />
            </Button>

            <div
              className="hidden h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-primary-soft text-primary sm:flex"
              aria-hidden="true"
            >
              <CurrentNavIcon className="h-4 w-4" strokeWidth={1.85} />
            </div>

            <div
              className="flex min-w-0 flex-1 items-baseline gap-2.5"
              title={currentNav.description}
            >
              <h1 className="truncate text-[15px] leading-6 font-semibold tracking-tight text-on-surface sm:text-[17px] 2xl:shrink-0">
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
                  Chi nhánh: {user.assigned_locations[0].location_name}
                  {user.assigned_locations.length > 1
                    ? ` (+${user.assigned_locations.length - 1})`
                    : ""}
                </span>
              </div>
            ) : null}

            {tenantCtx && tenantCtx.accessible_tenants.length > 1 ? (
              <div
                data-testid="header-tenant-switcher"
                title={`${tenantCtx.active_tenant.tenant_name} · ${tenantCtx.active_workspace.workspace_name}`}
                className="hidden h-8 max-w-full shrink-0 items-center gap-1.5 rounded-lg border border-border bg-surface-subtle/70 px-2.5 text-xs md:inline-flex"
              >
                <Building2
                  className="h-3.5 w-3.5 shrink-0 text-primary"
                  aria-hidden="true"
                />
                <select
                  aria-label="Chọn đơn vị tổ chức đang làm việc"
                  data-testid="header-tenant-select"
                  value={tenantCtx.active_tenant.tenant_id}
                  disabled={switchingTenant}
                  onChange={(e) => void handleHeaderSwitchTenant(e.target.value)}
                  className="max-w-[155px] truncate bg-transparent text-xs font-medium text-on-surface focus-visible:outline-none xl:max-w-[185px] 2xl:max-w-[215px]"
                >
                  {tenantCtx.accessible_tenants.map((t) => (
                    <option key={t.tenant_id} value={t.tenant_id}>
                      {t.tenant_name}
                    </option>
                  ))}
                </select>
              </div>
            ) : null}

            {canUseMessages ? (
              <Link
                href="/messages"
                prefetch={false}
                data-testid="header-messages-shortcut"
                aria-label={
                  unreadMessagesCount > 0
                    ? `Trao đổi nội bộ (${unreadMessagesCount} tin chưa đọc)`
                    : "Mở Trao đổi nội bộ"
                }
                title="Trao đổi nội bộ giữa chủ doanh nghiệp và cửa hàng"
                className={cn(
                  "relative inline-flex h-8 shrink-0 items-center gap-1.5 rounded-lg border px-2.5 text-xs font-medium whitespace-nowrap transition-colors duration-150 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary",
                  pathname === "/messages"
                    ? "border-teal-600/40 bg-teal-50 text-teal-800"
                    : "border-border bg-surface text-on-surface hover:border-teal-600/40 hover:bg-teal-50/50 hover:text-teal-800",
                )}
              >
                <MessageSquare
                  className="h-3.5 w-3.5 shrink-0 text-teal-700"
                  aria-hidden="true"
                />
                <span className="hidden sm:inline">Trao đổi</span>
                {unreadMessagesCount > 0 ? (
                  <span className="inline-flex min-w-[16px] items-center justify-center rounded-full bg-[#EF4444] px-1 text-[10px] leading-4 font-bold tabular-nums text-white">
                    {unreadMessagesCount > 99 ? "99+" : unreadMessagesCount}
                  </span>
                ) : null}
              </Link>
            ) : null}

            {canUseAi ? (
              <Link
                href="/assistant"
                prefetch={false}
                data-testid="header-ai-shortcut"
                aria-label={aiBadge ? aiBadge.ariaLabel : "Mở Trợ lý phân tích"}
                title={aiBadge ? aiBadge.ariaLabel : "Mở Trợ lý phân tích"}
                className={cn(
                  "hidden h-8 shrink-0 items-center gap-1.5 rounded-lg border px-2.5 text-xs font-medium whitespace-nowrap transition-colors duration-150 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary sm:inline-flex",
                  pathname === "/assistant"
                    ? "border-primary/35 bg-primary-soft text-primary"
                    : "border-border bg-surface text-on-surface hover:border-primary/35 hover:bg-primary-soft/50 hover:text-primary",
                )}
              >
                <Sparkles
                  className="h-3.5 w-3.5 shrink-0 text-primary"
                  aria-hidden="true"
                />
                <span>Trợ lý AI</span>
                {aiBadge ? (
                  <span
                    aria-hidden="true"
                    className={cn(
                      "h-1.5 w-1.5 shrink-0 rounded-full",
                      aiBadge.variant === "success"
                        ? "bg-[#10B981]"
                        : aiBadge.variant === "warning"
                          ? "bg-tertiary"
                          : "bg-[#94A3B8]",
                    )}
                  />
                ) : null}
              </Link>
            ) : null}

            <div className="hidden sm:block">
              <ApiStatusBadge />
            </div>

            <NotificationBellMenu
              canViewAlerts={canViewAlerts}
              userId={user.id}
            />

            <Link
              href="/settings"
              prefetch={false}
              aria-label={`Tài khoản ${user.display_name} (${getRoleLabel(user.role)})`}
              className="inline-flex h-9 shrink-0 items-center gap-1.5 rounded-lg border border-border bg-neutral/60 px-2 text-xs transition-colors duration-150 hover:bg-surface-subtle focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary sm:h-8"
            >
              <span
                className="inline-flex h-6 w-6 shrink-0 items-center justify-center rounded-full bg-navy-900 text-[11px] font-semibold text-white"
                aria-hidden="true"
              >
                {userInitials}
              </span>
              <span className="hidden max-w-[110px] truncate font-medium text-on-surface xl:inline 2xl:max-w-[140px]">
                {user.display_name}
              </span>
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
