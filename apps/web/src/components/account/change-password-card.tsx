"use client";

import { useState, type FormEvent } from "react";
import { AlertTriangle, CheckCircle2, KeyRound, Loader2 } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { PasswordInput } from "@/components/ui/password-input";
import { ApiClientError, postAuthChangePassword } from "@/lib/api/client";
import { formatUserFacingError } from "@/lib/plain-language";

export interface ChangePasswordCardProps {
  idPrefix?: string;
  onPasswordChanged?: () => void;
}

function mapPasswordChangeError(error: unknown): string {
  if (error instanceof ApiClientError) {
    if (error.errorCode === "INVALID_CREDENTIALS") {
      return "Mật khẩu hiện tại không đúng.";
    }
    if (error.errorCode === "VALIDATION_ERROR" && error.details?.[0]) {
      return formatUserFacingError(
        { message: error.details[0] },
        "Mật khẩu mới phải có độ dài từ 12 đến 128 ký tự và khác mật khẩu hiện tại.",
      );
    }
    if (error.errorCode === "REQUEST_ORIGIN_REJECTED") {
      return "Không thể xác nhận yêu cầu. Vui lòng tải lại trang và thử lại.";
    }
  }
  return formatUserFacingError(
    error,
    "Không thể đổi mật khẩu lúc này. Vui lòng thử lại.",
  );
}

export function ChangePasswordCard({
  idPrefix = "account",
  onPasswordChanged,
}: ChangePasswordCardProps) {
  const [currentPassword, setCurrentPassword] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [errorMessage, setErrorMessage] = useState("");
  const [successMessage, setSuccessMessage] = useState("");

  const handleSubmit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (isSubmitting) {
      return;
    }

    setErrorMessage("");
    setSuccessMessage("");

    if (!currentPassword) {
      setErrorMessage("Vui lòng nhập mật khẩu hiện tại.");
      return;
    }
    if (newPassword.length < 12 || newPassword.length > 128) {
      setErrorMessage("Mật khẩu mới phải có độ dài từ 12 đến 128 ký tự.");
      return;
    }
    if (!newPassword.trim()) {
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
    try {
      await postAuthChangePassword({
        current_password: currentPassword,
        new_password: newPassword,
      });
      setCurrentPassword("");
      setNewPassword("");
      setConfirmPassword("");
      setSuccessMessage(
        "Đã đổi mật khẩu thành công. Các phiên đăng nhập cũ trên thiết bị khác đã được đăng xuất.",
      );
      onPasswordChanged?.();
    } catch (error) {
      setErrorMessage(mapPasswordChangeError(error));
    } finally {
      setIsSubmitting(false);
    }
  };

  return (
    <Card>
      <CardHeader className="pb-4">
        <CardTitle>Bảo mật &amp; Đổi mật khẩu</CardTitle>
        <p className="text-xs text-text-secondary">
          Khi đổi mật khẩu thành công, toàn bộ phiên đăng nhập trên các thiết bị khác sẽ tự động đăng xuất.
        </p>
      </CardHeader>
      <CardContent>
        <form
          onSubmit={(e) => void handleSubmit(e)}
          className="space-y-4"
          noValidate
        >
          {errorMessage ? (
            <div
              role="alert"
              data-testid="account-password-error"
              className="flex items-start gap-2 rounded-xl border border-danger-border bg-danger-bg px-3.5 py-2.5 text-xs text-danger-text"
            >
              <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
              <span>{errorMessage}</span>
            </div>
          ) : null}

          {successMessage ? (
            <div
              role="status"
              data-testid="account-password-success"
              className="flex items-start gap-2 rounded-xl border border-success-border bg-success-bg px-3.5 py-2.5 text-xs text-success-text"
            >
              <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
              <span>{successMessage}</span>
            </div>
          ) : null}

          <div className="space-y-3.5">
            <div className="space-y-1.5">
              <label
                htmlFor={`${idPrefix}-current-password`}
                className="block text-xs font-semibold text-on-surface"
              >
                Mật khẩu hiện tại
              </label>
              <PasswordInput
                id={`${idPrefix}-current-password`}
                data-testid="account-current-password"
                name="current_password"
                autoComplete="current-password"
                value={currentPassword}
                disabled={isSubmitting}
                onChange={(e) => {
                  setCurrentPassword(e.target.value);
                  if (errorMessage) setErrorMessage("");
                }}
                placeholder="Nhập mật khẩu đang dùng"
                className="h-10 w-full rounded-lg border border-border-strong bg-surface px-3 text-sm text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary disabled:opacity-60"
              />
            </div>

            <div className="space-y-1.5">
              <label
                htmlFor={`${idPrefix}-new-password`}
                className="block text-xs font-semibold text-on-surface"
              >
                Mật khẩu mới
              </label>
              <PasswordInput
                id={`${idPrefix}-new-password`}
                data-testid="account-new-password"
                name="new_password"
                autoComplete="new-password"
                value={newPassword}
                disabled={isSubmitting}
                onChange={(e) => {
                  setNewPassword(e.target.value);
                  if (errorMessage) setErrorMessage("");
                }}
                placeholder="Tối thiểu 12 ký tự"
                className="h-10 w-full rounded-lg border border-border-strong bg-surface px-3 text-sm text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary disabled:opacity-60"
              />
            </div>

            <div className="space-y-1.5">
              <label
                htmlFor={`${idPrefix}-confirm-password`}
                className="block text-xs font-semibold text-on-surface"
              >
                Nhập lại mật khẩu mới
              </label>
              <PasswordInput
                id={`${idPrefix}-confirm-password`}
                data-testid="account-confirm-password"
                name="confirm_password"
                autoComplete="new-password"
                value={confirmPassword}
                disabled={isSubmitting}
                onChange={(e) => {
                  setConfirmPassword(e.target.value);
                  if (errorMessage) setErrorMessage("");
                }}
                placeholder="Nhập lại mật khẩu mới"
                className="h-10 w-full rounded-lg border border-border-strong bg-surface px-3 text-sm text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary disabled:opacity-60"
              />
            </div>
          </div>

          <div className="flex justify-end border-t border-border pt-3">
            <Button
              type="submit"
              variant="primary"
              size="sm"
              disabled={isSubmitting}
              data-testid="account-change-password-btn"
            >
              {isSubmitting ? (
                <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
              ) : (
                <KeyRound className="h-4 w-4" aria-hidden="true" />
              )}
              <span>{isSubmitting ? "Đang cập nhật..." : "Cập nhật mật khẩu"}</span>
            </Button>
          </div>
        </form>
      </CardContent>
    </Card>
  );
}
