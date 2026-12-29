"use client";

import { useState } from "react";
import { Loader2 } from "lucide-react";
import { Panel } from "@/components/charts/chart-parts";
import { Button } from "@/components/ui/button";
import { FormField, INPUT } from "@/components/ui/form-field";
import { FormNotice, type Notice } from "@/components/ui/form-notice";
import { PasswordInput } from "@/components/ui/password-input";
import { ApiClientError, postAuthChangePassword } from "@/lib/api/client";
import { formatUserFacingError } from "@/lib/plain-language";

const EMPTY = { current: "", next: "", again: "" };

function findProblem(form: typeof EMPTY): string | null {
  if (!form.current) return "Vui lòng nhập mật khẩu hiện tại.";
  if (form.next.length < 12 || form.next.length > 128 || !form.next.trim()) {
    return "Mật khẩu mới cần từ 12 đến 128 ký tự.";
  }
  if (form.next === form.current) return "Mật khẩu mới phải khác mật khẩu hiện tại.";
  if (form.next !== form.again) return "Hai lần nhập mật khẩu mới chưa giống nhau.";
  return null;
}

function describeProblem(error: unknown): string {
  if (error instanceof ApiClientError) {
    if (error.errorCode === "INVALID_CREDENTIALS") return "Mật khẩu hiện tại không đúng.";
    if (error.errorCode === "VALIDATION_ERROR" && error.details?.[0]) {
      return formatUserFacingError(
        { message: error.details[0] },
        "Mật khẩu mới cần từ 12 đến 128 ký tự và khác mật khẩu hiện tại.",
      );
    }
    if (error.errorCode === "REQUEST_ORIGIN_REJECTED") {
      return "Chưa xác nhận được yêu cầu. Vui lòng tải lại trang rồi thử lại.";
    }
  }
  return formatUserFacingError(error, "Chưa đổi được mật khẩu. Vui lòng thử lại.");
}

export function ChangePasswordCard({ onPasswordChanged }: { onPasswordChanged?: () => void }) {
  const [form, setForm] = useState(EMPTY);
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState<Notice | null>(null);

  const fields = [
    {
      key: "current",
      label: "Mật khẩu hiện tại",
      autoComplete: "current-password",
      testId: "account-current-password",
    },
    {
      key: "next",
      label: "Mật khẩu mới",
      autoComplete: "new-password",
      testId: "account-new-password",
      help: "Từ 12 ký tự trở lên",
    },
    {
      key: "again",
      label: "Nhập lại mật khẩu mới",
      autoComplete: "new-password",
      testId: "account-confirm-password",
    },
  ] as const;

  const save = async () => {
    if (busy) return;
    const problem = findProblem(form);
    if (problem) {
      setNotice({ good: false, text: problem });
      return;
    }
    setBusy(true);
    setNotice(null);
    try {
      await postAuthChangePassword({ current_password: form.current, new_password: form.next });
      setForm(EMPTY);
      setNotice({ good: true, text: "Đã đổi mật khẩu. Các thiết bị khác đã được đăng xuất." });
      onPasswordChanged?.();
    } catch (error) {
      setNotice({ good: false, text: describeProblem(error) });
    } finally {
      setBusy(false);
    }
  };

  return (
    <Panel title="Đổi mật khẩu">
      <form
        noValidate
        className="space-y-4"
        onSubmit={(event) => {
          event.preventDefault();
          void save();
        }}
      >
        {fields.map((field) => (
          <FormField
            key={field.key}
            label={field.label}
            htmlFor={field.testId}
            help={"help" in field ? field.help : undefined}
          >
            <PasswordInput
              id={field.testId}
              data-testid={field.testId}
              autoComplete={field.autoComplete}
              className={INPUT}
              value={form[field.key]}
              onChange={(event) => {
                const { value } = event.target;
                setForm((current) => ({ ...current, [field.key]: value }));
                setNotice(null);
              }}
            />
          </FormField>
        ))}
        <FormNotice
          notice={notice}
          testId={notice?.good ? "account-password-success" : "account-password-error"}
        />
        <div className="flex justify-end">
          <Button type="submit" disabled={busy} data-testid="account-change-password-btn">
            {busy ? <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" /> : null}
            Đổi mật khẩu
          </Button>
        </div>
      </form>
    </Panel>
  );
}
