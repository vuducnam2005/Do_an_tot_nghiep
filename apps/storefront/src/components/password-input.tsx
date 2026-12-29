"use client";

import { useState, type InputHTMLAttributes } from "react";
import { Eye, EyeOff } from "lucide-react";

export interface StorefrontPasswordInputProps
  extends Omit<InputHTMLAttributes<HTMLInputElement>, "type"> {
  wrapperClassName?: string;
  toggleTestId?: string;
}

export function PasswordInput({
  className = "",
  wrapperClassName = "",
  toggleTestId,
  disabled,
  ...props
}: StorefrontPasswordInputProps) {
  const [visible, setVisible] = useState(false);

  return (
    <div className={`relative ${wrapperClassName}`.trim()}>
      <input
        {...props}
        type={visible ? "text" : "password"}
        disabled={disabled}
        className={`${className} pr-11`.trim()}
      />
      <button
        type="button"
        disabled={disabled}
        data-testid={toggleTestId}
        aria-label={visible ? "Ẩn mật khẩu" : "Hiện mật khẩu"}
        aria-pressed={visible}
        title={visible ? "Ẩn mật khẩu" : "Hiện mật khẩu"}
        onClick={() => setVisible((prev) => !prev)}
        className="absolute inset-y-1 right-1 flex w-9 cursor-pointer items-center justify-center rounded-lg text-[#5D7367] transition hover:bg-[#E9F7EE] hover:text-[#0E2419] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#15803D] disabled:cursor-not-allowed disabled:opacity-45 dark:text-[#9DB6A8] dark:hover:bg-[#1E3127] dark:hover:text-[#F1F7F4]"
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
