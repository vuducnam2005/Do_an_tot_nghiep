"use client";

import {
  useCallback,
  useEffect,
  useId,
  useRef,
  useState,
  type KeyboardEvent as ReactKeyboardEvent,
} from "react";
import { createPortal } from "react-dom";
import { useRouter } from "next/navigation";
import { AlertTriangle, Loader2, LogOut, UserCog } from "lucide-react";
import { UserAvatar } from "@/components/account/user-avatar";
import { ThemeToggle } from "@/components/layout/theme-toggle";
import { cn } from "@/lib/utils";
import type { AuthUserPublic } from "@/types/auth";

export interface SidebarAccountMenuProps {
  user: AuthUserPublic;
  pathname: string;
  collapsed?: boolean;
  isMobileDrawer?: boolean;
  isLoggingOut: boolean;
  logoutError: string;
  onLogout: () => void;
  onNavigate?: () => void;
}

interface PopoverCoordinates {
  left: number;
  bottom: number;
  width: number;
}

function computePopoverCoords(
  trigger: HTMLButtonElement | null,
  collapsed: boolean,
): PopoverCoordinates | null {
  if (!trigger || typeof window === "undefined") {
    return null;
  }
  const rect = trigger.getBoundingClientRect();
  const viewportW = window.innerWidth;
  const viewportH = window.innerHeight;
  const margin = 8;

  if (collapsed) {
    const width = Math.min(220, viewportW - margin * 2);
    const preferredLeft = rect.right + 10;
    const left = Math.max(
      margin,
      Math.min(preferredLeft, viewportW - width - margin),
    );
    const bottom = Math.max(margin, viewportH - rect.bottom);
    return { left, bottom, width };
  }

  const width = Math.min(Math.max(rect.width, 212), viewportW - margin * 2);
  const left = Math.max(
    margin,
    Math.min(rect.left, viewportW - width - margin),
  );
  const bottom = Math.max(margin, viewportH - rect.top + 8);
  return { left, bottom, width };
}

export function SidebarAccountMenu({
  user,
  pathname,
  collapsed = false,
  isMobileDrawer = false,
  isLoggingOut,
  logoutError,
  onLogout,
  onNavigate,
}: SidebarAccountMenuProps) {
  const router = useRouter();
  const menuId = useId();
  const triggerRef = useRef<HTMLButtonElement | null>(null);
  const menuRef = useRef<HTMLDivElement | null>(null);
  const accountItemRef = useRef<HTMLButtonElement | null>(null);
  const logoutItemRef = useRef<HTMLButtonElement | null>(null);

  const [open, setOpen] = useState(false);
  const [coords, setCoords] = useState<PopoverCoordinates | null>(null);
  const pendingFocusIndexRef = useRef<0 | 1 | null>(null);
  const shouldRestoreFocusRef = useRef(false);

  const isOnAccountPage = pathname === "/settings";

  const closeMenu = useCallback((restoreFocus: boolean) => {
    shouldRestoreFocusRef.current = restoreFocus;
    setOpen(false);
  }, []);

  const openMenu = useCallback(
    (focusIndex: 0 | 1 | null) => {
      pendingFocusIndexRef.current = focusIndex;
      setCoords(computePopoverCoords(triggerRef.current, collapsed));
      setOpen(true);
    },
    [collapsed],
  );

  useEffect(() => {
    if (!open) {
      if (shouldRestoreFocusRef.current) {
        shouldRestoreFocusRef.current = false;
        triggerRef.current?.focus();
      }
      return;
    }

    const focusIndex = pendingFocusIndexRef.current;
    pendingFocusIndexRef.current = null;
    if (focusIndex !== null) {
      const target =
        focusIndex === 1 ? logoutItemRef.current : accountItemRef.current;
      target?.focus();
    }

    const handlePointerDown = (event: PointerEvent) => {
      const target = event.target as Node | null;
      if (
        !target ||
        triggerRef.current?.contains(target) ||
        menuRef.current?.contains(target)
      ) {
        return;
      }
      closeMenu(false);
    };

    const handleKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        event.preventDefault();
        event.stopPropagation();
        closeMenu(true);
        return;
      }
      if (event.key === "Tab") {
        closeMenu(false);
      }
    };

    const handleViewportChange = () => {
      setCoords(computePopoverCoords(triggerRef.current, collapsed));
    };

    window.addEventListener("pointerdown", handlePointerDown, true);
    window.addEventListener("keydown", handleKeyDown, true);
    window.addEventListener("resize", handleViewportChange);
    window.addEventListener("scroll", handleViewportChange, true);
    return () => {
      window.removeEventListener("pointerdown", handlePointerDown, true);
      window.removeEventListener("keydown", handleKeyDown, true);
      window.removeEventListener("resize", handleViewportChange);
      window.removeEventListener("scroll", handleViewportChange, true);
    };
  }, [open, collapsed, closeMenu]);

  const handleTriggerKeyDown = (
    event: ReactKeyboardEvent<HTMLButtonElement>,
  ) => {
    if (event.key === "ArrowDown" || event.key === "Enter" || event.key === " ") {
      event.preventDefault();
      if (open) {
        closeMenu(true);
      } else {
        openMenu(0);
      }
      return;
    }
    if (event.key === "ArrowUp") {
      event.preventDefault();
      if (!open) {
        openMenu(1);
      }
    }
  };

  const handleMenuKeyDown = (event: ReactKeyboardEvent<HTMLDivElement>) => {
    const items = [accountItemRef.current, logoutItemRef.current].filter(
      (item): item is HTMLButtonElement => Boolean(item && !item.disabled),
    );
    if (items.length === 0) {
      return;
    }
    const currentIndex = items.findIndex(
      (item) => item === document.activeElement,
    );

    if (event.key === "ArrowDown") {
      event.preventDefault();
      const nextIndex =
        currentIndex < 0 ? 0 : (currentIndex + 1) % items.length;
      items[nextIndex]?.focus();
      return;
    }
    if (event.key === "ArrowUp") {
      event.preventDefault();
      const prevIndex =
        currentIndex <= 0 ? items.length - 1 : currentIndex - 1;
      items[prevIndex]?.focus();
      return;
    }
    if (event.key === "Home") {
      event.preventDefault();
      items[0]?.focus();
      return;
    }
    if (event.key === "End") {
      event.preventDefault();
      items[items.length - 1]?.focus();
    }
  };

  const handleOpenAccountPage = () => {
    closeMenu(false);
    onNavigate?.();
    router.push("/settings?tab=profile");
  };

  const handleTriggerLogout = () => {
    if (isLoggingOut) {
      return;
    }
    onLogout();
  };

  return (
    <div
      className={cn(
        "shrink-0 border-t border-white/10",
        collapsed ? "p-2" : "px-2 py-2",
      )}
    >
      {logoutError && !open ? (
        <div
          role="alert"
          title={logoutError}
          className={cn(
            "mb-2 flex items-start gap-1.5 rounded-lg border border-red-400/40 bg-red-950/75 text-[11px] leading-snug text-red-100",
            collapsed ? "justify-center p-1.5" : "px-2.5 py-1.5",
          )}
        >
          <AlertTriangle
            className="mt-0.5 h-3.5 w-3.5 shrink-0"
            aria-hidden="true"
          />
          {collapsed ? (
            <span className="sr-only">{logoutError}</span>
          ) : (
            <span>{logoutError}</span>
          )}
        </div>
      ) : null}

      <div className="flex items-center gap-2">
        <button
          ref={triggerRef}
          type="button"
          aria-haspopup="menu"
          aria-expanded={open}
          aria-controls={open ? menuId : undefined}
          aria-label={`Tài khoản ${user.display_name}`}
          title={user.display_name}
          data-testid="sidebar-account-menu-trigger"
          onClick={() => {
            if (open) {
              closeMenu(false);
            } else {
              openMenu(null);
            }
          }}
          onKeyDown={handleTriggerKeyDown}
          className={cn(
            "group flex w-full min-w-0 cursor-pointer items-center rounded-lg text-left transition-colors duration-150 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#60A5FA] focus-visible:ring-offset-2 focus-visible:ring-offset-navy-900",
            collapsed
              ? "mx-auto h-10 w-10 justify-center p-0"
              : isMobileDrawer
                ? "min-h-[44px] gap-2.5 px-2 py-2"
                : "gap-2.5 px-2 py-1.5",
            open
              ? "bg-white/[0.12] text-white ring-1 ring-white/15"
              : isOnAccountPage
                ? "bg-white/[0.08] text-white"
                : "text-[#E8F0F8] hover:bg-white/[0.07] hover:text-white",
          )}
        >
          <UserAvatar
            displayName={user.display_name}
            username={user.username}
            avatarUrl={user.avatar_url}
            size="sm"
            tone="dark"
          />
          {!collapsed ? (
            <span
              data-testid="sidebar-account-display-name"
              className="min-w-0 flex-1 truncate text-[13px] leading-5 font-medium text-white"
            >
              {user.display_name}
            </span>
          ) : null}
        </button>
        {/* The header has no room for this switch on a phone */}
        {isMobileDrawer ? (
          <ThemeToggle className="h-11 w-11 border-white/15 bg-white/[0.07] text-white hover:bg-white/15" />
        ) : null}
      </div>

      {open && coords && typeof document !== "undefined"
        ? createPortal(
            <div
              ref={menuRef}
              id={menuId}
              role="menu"
              aria-label="Tùy chọn tài khoản"
              data-testid="sidebar-account-menu-popover"
              onKeyDown={handleMenuKeyDown}
              style={{
                left: `${coords.left}px`,
                bottom: `${coords.bottom}px`,
                width: `${coords.width}px`,
              }}
              className="account-popover-enter fixed z-[70] origin-bottom rounded-xl border border-border bg-white p-1.5 text-on-surface shadow-[0_14px_36px_rgba(16,42,67,0.28)]"
            >
              {logoutError ? (
                <div
                  role="alert"
                  className="mb-1.5 flex items-start gap-1.5 rounded-lg border border-danger-border bg-danger-bg px-2.5 py-2 text-[11px] leading-snug text-danger-text"
                >
                  <AlertTriangle
                    className="mt-0.5 h-3.5 w-3.5 shrink-0"
                    aria-hidden="true"
                  />
                  <span>{logoutError}</span>
                </div>
              ) : null}

              <button
                ref={accountItemRef}
                type="button"
                role="menuitem"
                data-testid="sidebar-account-menu-manage"
                disabled={isLoggingOut}
                onClick={handleOpenAccountPage}
                className="flex w-full cursor-pointer items-center gap-2.5 rounded-lg px-2.5 py-2 text-left text-[13px] font-medium text-on-surface transition-colors duration-150 hover:bg-neutral focus-visible:bg-neutral focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary disabled:cursor-not-allowed disabled:opacity-50"
              >
                <UserCog
                  className="h-4 w-4 shrink-0 text-text-secondary"
                  aria-hidden="true"
                />
                <span className="truncate">Hồ sơ của tôi</span>
              </button>

              <div
                aria-hidden="true"
                className="my-1 border-t border-border/80"
              />

              <button
                ref={logoutItemRef}
                type="button"
                role="menuitem"
                data-testid="sidebar-account-menu-logout"
                disabled={isLoggingOut}
                onClick={handleTriggerLogout}
                className="flex w-full cursor-pointer items-center gap-2.5 rounded-lg px-2.5 py-2 text-left text-[13px] font-medium text-danger-text transition-colors duration-150 hover:bg-danger-bg focus-visible:bg-danger-bg focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-danger-text disabled:cursor-not-allowed disabled:opacity-60"
              >
                {isLoggingOut ? (
                  <Loader2
                    className="h-4 w-4 shrink-0 animate-spin"
                    aria-hidden="true"
                  />
                ) : (
                  <LogOut className="h-4 w-4 shrink-0" aria-hidden="true" />
                )}
                <span className="truncate">
                  {isLoggingOut ? "Đang đăng xuất..." : "Đăng xuất"}
                </span>
              </button>
            </div>,
            document.body,
          )
        : null}
    </div>
  );
}
