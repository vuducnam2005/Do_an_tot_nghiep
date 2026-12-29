"use client";

import { useState, type InputHTMLAttributes, type ReactNode } from "react";
import { Eye, EyeOff } from "lucide-react";
import { cn } from "@/lib/utils";

export interface PasswordInputProps
  extends Omit<InputHTMLAttributes<HTMLInputElement>, "type"> {
  wrapperClassName?: string;
  toggleTestId?: string;
  leadingIcon?: ReactNode;
}

export function PasswordInput({
  className,
  wrapperClassName,
  toggleTestId,
  leadingIcon,
  disabled,
  ...props
}: PasswordInputProps) {
  const [visible, setVisible] = useState(false);

  return (
    <div className={cn("group relative", wrapperClassName)}>
      {leadingIcon ? (
        <span
          aria-hidden="true"
          className="pointer-events-none absolute inset-y-0 left-0 flex w-10 items-center justify-center text-text-muted transition-colors duration-150 group-focus-within:text-primary"
        >
          {leadingIcon}
        </span>
      ) : null}
      <input
        {...props}
        type={visible ? "text" : "password"}
        disabled={disabled}
        className={cn(
          className,
          leadingIcon ? "pl-10" : undefined,
          "pr-11",
        )}
      />
      <button
        type="button"
        disabled={disabled}
        data-testid={toggleTestId}
        aria-label={visible ? "Ẩn mật khẩu" : "Hiện mật khẩu"}
        aria-pressed={visible}
        title={visible ? "Ẩn mật khẩu" : "Hiện mật khẩu"}
        onClick={() => setVisible((prev) => !prev)}
        className="absolute inset-y-1 right-1 flex w-9 cursor-pointer items-center justify-center rounded-md text-text-secondary transition-colors duration-150 hover:bg-surface-subtle hover:text-navy-900 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary disabled:cursor-not-allowed disabled:opacity-45 dark:text-slate-300 dark:hover:bg-slate-700/70 dark:hover:text-white"
      >
        {visible ? (
          <EyeOff className="h-[18px] w-[18px]" aria-hidden="true" />
        ) : (
          <Eye className="h-[18px] w-[18px]" aria-hidden="true" />
        )}
      </button>
    </div>
  );
}
