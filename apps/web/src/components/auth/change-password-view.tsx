"use client";

import { useEffect, useState, type FormEvent } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import {
  AlertTriangle,
  ArrowLeft,
  KeyRound,
  Loader2,
  LogOut,
  ShieldAlert,
} from "lucide-react";
import { LoginIllustration } from "@/components/auth/login-illustration";
import { BrandLogo } from "@/components/brand/brand-logo";
import { getRoleLabel } from "@/components/settings/user-role-helpers";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { PasswordInput } from "@/components/ui/password-input";
import {
  ApiClientError,
  AUTH_REDIRECT_EVENT,
  postAuthChangePassword,
  postAuthLogout,
} from "@/lib/api/client";
import type { AuthUserPublic } from "@/types/auth";
import { formatUserFacingError } from "@/lib/plain-language";
import { useHydrated } from "@/lib/use-hydrated";

export interface ChangePasswordViewProps {
  user: AuthUserPublic;
}

function mapChangePasswordError(error: unknown): string {
  if (!(error instanceof ApiClientError)) {
    return "Không thể đổi mật khẩu lúc này. Vui lòng thử lại.";
  }

  switch (error.errorCode) {
    case "INVALID_CREDENTIALS":
      return "Mật khẩu hiện tại không đúng.";
    case "VALIDATION_ERROR": {
      const firstDetail = error.details?.[0];
      return firstDetail
        ? formatUserFacingError(
            { message: firstDetail },
            "Mật khẩu mới phải từ 12 ký tự trở lên và khác mật khẩu hiện tại.",
          )
        : "Mật khẩu mới phải từ 12 ký tự trở lên và khác mật khẩu hiện tại.";
    }
    case "AUTH_NOT_CONFIGURED":
    case "DATABASE_UNAVAILABLE":
    case "BACKEND_UNREACHABLE":
      return "Không thể kết nối lúc này. Mật khẩu chưa được thay đổi. Vui lòng thử lại.";
    case "REQUEST_ORIGIN_REJECTED":
      return "Không thể xác nhận yêu cầu. Vui lòng tải lại trang và thử lại.";
    default:
      return formatUserFacingError(error, "Không thể cập nhật mật khẩu. Vui lòng thử lại.");
  }
}

export function ChangePasswordView({ user }: ChangePasswordViewProps) {
  const isHydrated = useHydrated();
  const router = useRouter();
  const [currentPassword, setCurrentPassword] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [isLoggingOut, setIsLoggingOut] = useState(false);
  const [errorMessage, setErrorMessage] = useState("");

  useEffect(() => {
    const handleAuthRedirect = (event: Event) => {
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

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!isHydrated || isSubmitting || isLoggingOut) {
      return;
    }

    if (currentPassword.length === 0) {
      setErrorMessage("Vui lòng nhập mật khẩu hiện tại.");
      return;
    }
    if (newPassword.length < 12 || newPassword.length > 128) {
      setErrorMessage("Mật khẩu mới phải có độ dài từ 12 đến 128 ký tự.");
      return;
    }
    if (newPassword.trim().length === 0) {
      setErrorMessage("Mật khẩu mới không được chỉ gồm khoảng trắng.");
      return;
    }
    if (newPassword === currentPassword) {
      setErrorMessage("Mật khẩu mới phải khác mật khẩu hiện tại.");
      return;
    }
    if (newPassword !== confirmPassword) {
      setErrorMessage("Mật khẩu xác nhận không khớp với mật khẩu mới.");
      return;
    }

    setIsSubmitting(true);
    setErrorMessage("");

    try {
      await postAuthChangePassword({
        current_password: currentPassword,
        new_password: newPassword,
      });
      window.location.replace("/dashboard");
    } catch (error) {
      setErrorMessage(mapChangePasswordError(error));
      setIsSubmitting(false);
    }
  }

  async function handleLogout() {
    if (isSubmitting || isLoggingOut) {
      return;
    }
    setIsLoggingOut(true);
    setErrorMessage("");
    try {
      await postAuthLogout();
      window.location.replace("/login");
    } catch (error) {
      if (error instanceof ApiClientError && error.status === 401) {
        window.location.replace("/login");
        return;
      }
      setErrorMessage(
        formatUserFacingError(
          error,
          "Không thể đăng xuất lúc này. Vui lòng thử lại.",
        ),
      );
      setIsLoggingOut(false);
    }
  }

  return (
    <div className="flex min-h-screen flex-col bg-neutral text-on-surface lg:grid lg:grid-cols-12">
      <header className="border-b border-navy-800 bg-navy-900 px-4 py-3 text-on-navy lg:hidden">
        <div className="mx-auto flex max-w-md items-center justify-between">
          <BrandLogo variant="dark" size="sm" showWordmark showSlogan />
        </div>
      </header>

      <aside className="relative hidden overflow-hidden bg-navy-900 text-on-navy lg:col-span-7 lg:flex lg:flex-col lg:justify-between lg:border-r lg:border-white/10 lg:px-10 lg:py-6 xl:px-14 xl:py-8">
        <div
          aria-hidden="true"
          className="pointer-events-none absolute inset-0"
          style={{
            backgroundImage:
              "radial-gradient(circle at 82% 24%, rgba(36, 87, 214, 0.24), transparent 48%), radial-gradient(circle at 14% 88%, rgba(15, 118, 110, 0.18), transparent 44%), radial-gradient(rgba(203, 213, 225, 0.13) 1px, transparent 1px)",
            backgroundSize: "100% 100%, 100% 100%, 24px 24px",
          }}
        />
        <div className="relative z-10 mx-auto flex h-full w-full max-w-[600px] flex-col justify-between gap-5 xl:gap-6">
          <div className="space-y-4 xl:space-y-5">
            <BrandLogo variant="dark" size="md" showWordmark showSlogan />
            <div className="max-w-xl space-y-2">
              <p className="text-xs font-semibold text-[#93C5FD]">
                Bảo mật tài khoản
              </p>
              <h2 className="text-[25px] font-bold leading-[1.2] tracking-tight text-white xl:text-[30px] xl:leading-tight">
                Thiết lập mật khẩu riêng trước khi phân tích dữ liệu.
              </h2>
              <p className="text-sm leading-relaxed text-on-navy-muted">
                Sau khi đổi mật khẩu thành công, các phiên đăng nhập trước đây sẽ
                tự động kết thúc để đảm bảo an toàn cho tài khoản của bạn.
              </p>
            </div>
            <LoginIllustration />
          </div>
          <p className="border-t border-white/10 pt-4 text-xs text-on-navy-muted">
            Phiên truy cập được bảo vệ riêng theo từng thành viên trong tổ chức.
          </p>
        </div>
      </aside>

      <main className="flex flex-1 items-center justify-center px-4 py-4 sm:px-8 sm:py-6 lg:col-span-5 lg:px-8 lg:py-6 xl:px-12">
        <div className="w-full max-w-[424px] rounded-2xl border border-border bg-surface p-5 shadow-[0_12px_32px_rgba(16,42,67,0.08)] sm:p-6">
          <div className="space-y-1.5">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <span className="text-xs font-semibold text-primary">
                Quản lý mật khẩu
              </span>
              <Badge variant={user.is_admin ? "default" : "neutral"}>
                {getRoleLabel(user.role)}
              </Badge>
            </div>
            <h1 className="text-[22px] font-bold tracking-tight text-navy-900 sm:text-2xl">
              {user.must_change_password
                ? "Đổi mật khẩu lần đầu"
                : "Đổi mật khẩu tài khoản"}
            </h1>
            <p className="text-xs text-text-secondary">
              Tài khoản đang đăng nhập:{" "}
              <strong className="font-semibold text-on-surface">
                {user.display_name}
              </strong>{" "}
              (<span className="font-mono">@{user.username}</span>)
            </p>
          </div>

          {user.must_change_password ? (
            <div
              role="status"
              className="mt-4 flex items-start gap-2.5 rounded-lg border border-warning-border bg-warning-bg px-3.5 py-3 text-xs leading-relaxed text-warning-text"
            >
              <ShieldAlert
                className="mt-0.5 h-4 w-4 shrink-0 text-warning-text"
                aria-hidden="true"
              />
              <div>
                <p className="font-semibold">
                  Bắt buộc đổi mật khẩu khởi tạo trước khi tiếp tục.
                </p>
                <p className="mt-0.5">
                  Các phân hệ phân tích và nghiệp vụ chỉ mở sau khi bạn
                  thiết lập mật khẩu mới từ 12 ký tự trở lên.
                </p>
              </div>
            </div>
          ) : null}

          {errorMessage ? (
            <div
              role="alert"
              aria-live="assertive"
              className="mt-4 flex items-start gap-2.5 rounded-lg border border-danger-border bg-danger-bg px-3.5 py-3 text-xs leading-relaxed text-danger-text"
            >
              <AlertTriangle
                className="mt-0.5 h-4 w-4 shrink-0 text-danger-text"
                aria-hidden="true"
              />
              <span>{errorMessage}</span>
            </div>
          ) : null}

          <form method="post" onSubmit={handleSubmit} className="mt-5 space-y-4" noValidate>
            <div>
              <label
                htmlFor="current-password"
                className="block text-xs font-medium text-text-secondary"
              >
                Mật khẩu hiện tại
              </label>
              <PasswordInput
                id="current-password"
                name="current_password"
                autoComplete="current-password"
                required
                aria-invalid={Boolean(errorMessage)}
                disabled={!isHydrated || isSubmitting || isLoggingOut}
                value={currentPassword}
                onChange={(event) => {
                  setCurrentPassword(event.target.value);
                  if (errorMessage) {
                    setErrorMessage("");
                  }
                }}
                placeholder="••••••••"
                wrapperClassName="mt-1.5"
                className="block h-10 w-full rounded-lg border border-border-strong bg-surface px-3 text-sm text-on-surface placeholder:text-text-muted focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary disabled:cursor-not-allowed disabled:bg-surface-subtle disabled:opacity-75"
              />
            </div>

            <div>
              <label
                htmlFor="new-password"
                className="block text-xs font-medium text-text-secondary"
              >
                Mật khẩu mới (tối thiểu 12 ký tự)
              </label>
              <PasswordInput
                id="new-password"
                name="new_password"
                autoComplete="new-password"
                required
                minLength={12}
                aria-invalid={Boolean(errorMessage)}
                disabled={!isHydrated || isSubmitting || isLoggingOut}
                value={newPassword}
                onChange={(event) => {
                  setNewPassword(event.target.value);
                  if (errorMessage) {
                    setErrorMessage("");
                  }
                }}
                placeholder="Tối thiểu 12 ký tự"
                wrapperClassName="mt-1.5"
                className="block h-10 w-full rounded-lg border border-border-strong bg-surface px-3 text-sm text-on-surface placeholder:text-text-muted focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary disabled:cursor-not-allowed disabled:bg-surface-subtle disabled:opacity-75"
              />
            </div>

            <div>
              <label
                htmlFor="confirm-password"
                className="block text-xs font-medium text-text-secondary"
              >
                Xác nhận mật khẩu mới
              </label>
              <PasswordInput
                id="confirm-password"
                name="confirm_password"
                autoComplete="new-password"
                required
                minLength={12}
                aria-invalid={Boolean(errorMessage)}
                disabled={!isHydrated || isSubmitting || isLoggingOut}
                value={confirmPassword}
                onChange={(event) => {
                  setConfirmPassword(event.target.value);
                  if (errorMessage) {
                    setErrorMessage("");
                  }
                }}
                placeholder="Nhập lại mật khẩu mới"
                wrapperClassName="mt-1.5"
                className="block h-10 w-full rounded-lg border border-border-strong bg-surface px-3 text-sm text-on-surface placeholder:text-text-muted focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary disabled:cursor-not-allowed disabled:bg-surface-subtle disabled:opacity-75"
              />
            </div>

            <Button
              type="submit"
              variant="primary"
              disabled={!isHydrated || isSubmitting || isLoggingOut}
              className="h-11 w-full text-sm font-semibold"
            >
              {isSubmitting ? (
                <>
                  <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
                  <span>Đang cập nhật mật khẩu...</span>
                </>
              ) : (
                <>
                  <KeyRound className="h-4 w-4" aria-hidden="true" />
                  <span>Cập nhật mật khẩu và tiếp tục</span>
                </>
              )}
            </Button>
          </form>

          <div className="mt-5 flex flex-wrap items-center justify-between gap-2 border-t border-border pt-4">
            {!user.must_change_password ? (
              <Link
                href="/dashboard"
                className="inline-flex items-center gap-1.5 rounded-lg px-2 py-1.5 text-xs font-medium text-text-secondary transition-colors hover:bg-neutral hover:text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
              >
                <ArrowLeft className="h-3.5 w-3.5" aria-hidden="true" />
                <span>Quay lại Tổng quan</span>
              </Link>
            ) : (
              <span className="text-xs text-text-muted">
                Cần đổi mật khẩu để tiếp tục sử dụng
              </span>
            )}

            <Button
              type="button"
              variant="outline"
              size="sm"
              disabled={isSubmitting || isLoggingOut}
              onClick={() => void handleLogout()}
            >
              {isLoggingOut ? (
                <>
                  <Loader2 className="h-3.5 w-3.5 animate-spin" aria-hidden="true" />
                  <span>Đang đăng xuất...</span>
                </>
              ) : (
                <>
                  <LogOut className="h-3.5 w-3.5" aria-hidden="true" />
                  <span>Đăng xuất</span>
                </>
              )}
            </Button>
          </div>
        </div>
      </main>
    </div>
  );
}
