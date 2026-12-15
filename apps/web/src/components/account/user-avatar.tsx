"use client";

import { useState } from "react";
import { getUserInitials } from "@/components/dashboard/dashboard-helpers";
import { cn } from "@/lib/utils";

export interface UserAvatarProps {
  displayName: string;
  username?: string;
  avatarUrl?: string | null;
  size?: "xs" | "sm" | "md" | "lg";
  tone?: "dark" | "light";
  className?: string;
}

const SIZE_CLASSES: Record<NonNullable<UserAvatarProps["size"]>, string> = {
  xs: "h-6 w-6 text-[10.5px]",
  sm: "h-8 w-8 text-[11.5px]",
  md: "h-10 w-10 text-xs",
  lg: "h-16 w-16 text-lg",
};

const TONE_CLASSES: Record<NonNullable<UserAvatarProps["tone"]>, string> = {
  dark: "bg-[#1D4068] text-[#DBEAFE] ring-1 ring-white/15",
  light: "bg-navy-900 text-white ring-1 ring-border",
};

export function UserAvatar({
  displayName,
  username = "",
  avatarUrl,
  size = "sm",
  tone = "dark",
  className,
}: UserAvatarProps) {
  const [failedUrl, setFailedUrl] = useState<string | null>(null);
  const cleanUrl = avatarUrl?.trim() || null;
  const showImage = Boolean(cleanUrl && failedUrl !== cleanUrl);
  const initials = getUserInitials(displayName, username);

  return (
    <span
      className={cn(
        "relative inline-flex shrink-0 items-center justify-center overflow-hidden rounded-full font-semibold select-none",
        SIZE_CLASSES[size],
        showImage ? "bg-navy-800/40 ring-1 ring-white/15" : TONE_CLASSES[tone],
        className,
      )}
      aria-hidden="true"
    >
      {showImage && cleanUrl ? (
        // eslint-disable-next-line @next/next/no-img-element
        <img
          src={cleanUrl}
          alt=""
          className="h-full w-full object-cover"
          onError={() => setFailedUrl(cleanUrl)}
        />
      ) : (
        <span>{initials}</span>
      )}
    </span>
  );
}
