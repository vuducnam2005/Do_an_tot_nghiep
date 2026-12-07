"use client";

import Link from "next/link";
import { AlertTriangle, RefreshCw } from "lucide-react";
import { BrandLogo } from "@/components/brand/brand-logo";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";

import { formatUserFacingError } from "@/lib/plain-language";

export interface AuthServiceUnavailableProps {
  errorCode: string;
  message: string;
}

export function AuthServiceUnavailable({
  errorCode: _errorCode,
  message,
}: AuthServiceUnavailableProps) {
  void _errorCode;
  const safeMessage = formatUserFacingError(
    { message },
    "Không thể tải dữ liệu. Vui lòng thử lại.",
  );
  return (
    <div className="flex min-h-screen flex-col items-center justify-center bg-neutral px-4 py-10 text-on-surface">
      <div className="mb-6">
        <BrandLogo variant="light" size="md" showWordmark showSlogan />
      </div>

      <Card
        className="w-full max-w-lg border-danger-border bg-surface shadow-[0_12px_32px_rgba(16,42,67,0.08)]"
        role="alert"
        aria-live="assertive"
      >
        <CardContent className="space-y-4 p-6 sm:p-8">
          <div className="flex items-start gap-3">
            <div
              className="flex h-10 w-10 shrink-0 items-center justify-center rounded-lg bg-danger-bg text-danger-text ring-1 ring-danger-border"
              aria-hidden="true"
            >
              <AlertTriangle className="h-5 w-5" strokeWidth={1.75} />
            </div>
            <div className="space-y-1.5">
              <h1 className="text-lg font-semibold text-on-surface">
                Tạm thời không thể kiểm tra đăng nhập
              </h1>
              <p className="text-sm leading-relaxed text-text-secondary">
                {safeMessage}
              </p>
            </div>
          </div>

          <div className="rounded-lg border border-border bg-neutral p-3.5 text-xs leading-relaxed text-text-secondary">
            Hệ thống tạm khóa truy cập để bảo vệ dữ liệu của bạn. Vui lòng thử lại sau giây lát.
          </div>

          <div className="flex flex-wrap items-center gap-3 pt-1">
            <Button
              type="button"
              variant="primary"
              size="md"
              onClick={() => window.location.reload()}
            >
              <RefreshCw className="h-4 w-4" aria-hidden="true" />
              <span>Thử lại</span>
            </Button>
            <Link
              href="/login"
              className="inline-flex h-9 items-center justify-center rounded-lg border border-border-strong bg-surface px-3.5 text-sm font-medium text-on-surface transition-colors hover:bg-neutral focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
            >
              Về trang đăng nhập
            </Link>
          </div>
        </CardContent>
      </Card>
    </div>
  );
}
