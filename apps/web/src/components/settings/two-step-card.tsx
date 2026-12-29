"use client";

import { useState } from "react";
import { Loader2, ShieldCheck, ShieldOff } from "lucide-react";
import { Panel } from "@/components/charts/chart-parts";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { FormField, INPUT } from "@/components/ui/form-field";
import { FormNotice, type Notice } from "@/components/ui/form-notice";
import { PasswordInput } from "@/components/ui/password-input";
import { confirmMfaEnrollment, disableMfa, startMfaEnrollment } from "@/lib/api/client";
import { formatNumberVi } from "@/lib/formatters/retail";
import { formatUserFacingError } from "@/lib/plain-language";
import { cn } from "@/lib/utils";
import type { MfaEnrollStartResponse, MfaStatusPublic } from "@/types/identity";

/** A second code from the person's phone at sign-in: turn it on, or turn it off with the password. */
export function TwoStepCard({ mfa, onChanged }: { mfa: MfaStatusPublic; onChanged: () => void }) {
  const [setup, setSetup] = useState<MfaEnrollStartResponse | null>(null);
  const [turningOff, setTurningOff] = useState(false);
  const [spareCodes, setSpareCodes] = useState<string[] | null>(null);
  const [code, setCode] = useState("");
  const [password, setPassword] = useState("");
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState<Notice | null>(null);

  const run = async (work: () => Promise<void>, failed: string) => {
    if (busy) return;
    setBusy(true);
    setNotice(null);
    try {
      await work();
      setCode("");
      setPassword("");
    } catch (error) {
      setNotice({ good: false, text: formatUserFacingError(error, failed) });
    } finally {
      setBusy(false);
    }
  };

  const stop = () => {
    setSetup(null);
    setTurningOff(false);
    setCode("");
    setPassword("");
    setNotice(null);
  };

  const codeField = (id: string, label: string, help?: string) => (
    <FormField label={label} htmlFor={id} help={help}>
      <input
        id={id}
        data-testid={id}
        inputMode="numeric"
        autoComplete="one-time-code"
        maxLength={32}
        className={cn(INPUT, "tabular-nums")}
        value={code}
        onChange={(event) => {
          setCode(event.target.value);
          setNotice(null);
        }}
      />
    </FormField>
  );

  return (
    <Panel
      title="Xác thực 2 bước"
      note={
        mfa.is_enabled
          ? `Còn ${formatNumberVi(mfa.remaining_recovery_codes)} mã dự phòng`
          : "Đăng nhập cần thêm mã 6 số trên điện thoại của bạn"
      }
      actions={
        <Badge variant={mfa.is_enabled ? "success" : "neutral"}>
          {mfa.is_enabled ? "Đang bật" : "Chưa bật"}
        </Badge>
      }
    >
      <div className="space-y-4">
        {spareCodes ? (
          <div
            data-testid="mfa-backup-codes-banner"
            className="rounded-lg border border-warning-border bg-warning-bg p-3.5 text-sm text-warning-text"
          >
            <p className="font-semibold">Lưu lại các mã dự phòng này. Chúng chỉ hiện một lần.</p>
            <ul className="mt-2 grid grid-cols-2 gap-1.5">
              {spareCodes.map((value) => (
                <li
                  key={value}
                  className="rounded bg-surface px-2 py-1.5 text-center font-semibold text-on-surface tabular-nums select-all"
                >
                  {value}
                </li>
              ))}
            </ul>
            <div className="mt-3 flex justify-end">
              <Button size="sm" variant="outline" onClick={() => setSpareCodes(null)}>
                Tôi đã lưu
              </Button>
            </div>
          </div>
        ) : null}

        {setup ? (
          <form
            className="space-y-4"
            onSubmit={(event) => {
              event.preventDefault();
              void run(async () => {
                const result = await confirmMfaEnrollment({ code: code.trim() });
                setSetup(null);
                setSpareCodes(result.recovery_codes_once);
                setNotice({ good: true, text: "Đã bật xác thực 2 bước." });
                onChanged();
              }, "Mã chưa đúng. Vui lòng xem lại mã mới nhất trong ứng dụng.");
            }}
          >
            <ol className="list-decimal space-y-3 pl-5 text-sm text-text-secondary">
              <li>
                Mở ứng dụng xác thực trên điện thoại (Google Authenticator, Microsoft Authenticator),
                chọn thêm tài khoản và nhập khóa:
                <code className="mt-1.5 block rounded-lg bg-surface-subtle px-3 py-2 font-sans text-sm font-semibold break-all text-on-surface select-all">
                  {setup.manual_secret_base32}
                </code>
              </li>
              <li>Nhập mã 6 số mà ứng dụng vừa tạo.</li>
            </ol>
            {codeField("mfa-enroll-code-input", "Mã 6 số")}
            <FormNotice notice={notice} />
            <div className="flex justify-end gap-2">
              <Button variant="outline" onClick={stop}>
                Hủy
              </Button>
              <Button
                type="submit"
                disabled={busy || code.trim().length < 6}
                data-testid="mfa-enroll-confirm-btn"
              >
                {busy ? <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" /> : null}
                Bật xác thực
              </Button>
            </div>
          </form>
        ) : turningOff ? (
          <form
            className="space-y-4"
            onSubmit={(event) => {
              event.preventDefault();
              void run(async () => {
                await disableMfa({ current_password: password, code: code.trim() });
                setTurningOff(false);
                setNotice({ good: true, text: "Đã tắt xác thực 2 bước." });
                onChanged();
              }, "Mật khẩu hoặc mã chưa đúng.");
            }}
          >
            <FormField label="Mật khẩu hiện tại" htmlFor="mfa-off-password">
              <PasswordInput
                id="mfa-off-password"
                autoComplete="current-password"
                className={INPUT}
                value={password}
                onChange={(event) => setPassword(event.target.value)}
              />
            </FormField>
            {codeField("mfa-disable-code", "Mã xác thực", "Mã 6 số hoặc một mã dự phòng")}
            <FormNotice notice={notice} />
            <div className="flex justify-end gap-2">
              <Button variant="outline" onClick={stop}>
                Hủy
              </Button>
              <Button
                type="submit"
                disabled={busy || !password || code.trim().length < 6}
                data-testid="mfa-disable-btn"
              >
                {busy ? <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" /> : null}
                Tắt xác thực
              </Button>
            </div>
          </form>
        ) : (
          <>
            <FormNotice notice={notice} />
            <div className="flex justify-end">
              {mfa.is_enabled ? (
                <Button variant="outline" onClick={() => setTurningOff(true)}>
                  <ShieldOff className="h-4 w-4" aria-hidden="true" />
                  Tắt
                </Button>
              ) : (
                <Button
                  variant="outline"
                  disabled={busy}
                  data-testid="mfa-enroll-start-btn"
                  onClick={() =>
                    void run(
                      async () => setSetup(await startMfaEnrollment()),
                      "Chưa bắt đầu được. Vui lòng thử lại.",
                    )
                  }
                >
                  <ShieldCheck className="h-4 w-4" aria-hidden="true" />
                  Bật xác thực 2 bước
                </Button>
              )}
            </div>
          </>
        )}
      </div>
    </Panel>
  );
}
