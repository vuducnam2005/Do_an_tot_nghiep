"use client";

import { useEffect, useState, type FormEvent } from "react";
import {
  AlertTriangle,
  ArrowLeft,
  ArrowRight,
  Bot,
  CheckCircle2,
  KeyRound,
  ListChecks,
  Loader2,
  Lock,
  ShieldCheck,
  TrendingUp,
  User,
  UserPlus,
} from "lucide-react";
import { LoginIllustration } from "@/components/auth/login-illustration";
import { BrandLogo } from "@/components/brand/brand-logo";
import { Button } from "@/components/ui/button";
import { PasswordInput } from "@/components/ui/password-input";
import {
  ApiClientError,
  fetchPublicAuthOptions,
  postAuthLogin,
  postMfaVerifyLogin,
  postRecoveryConfirm,
  postRecoveryRequest,
  postSelfRegister,
} from "@/lib/api/client";
import { sanitizeInternalRedirect } from "@/lib/auth/redirect";
import { formatUserFacingError } from "@/lib/plain-language";
import { useHydrated } from "@/lib/use-hydrated";
import type { PublicAuthOptionsResponse } from "@/types/identity";

const PLATFORM_PILLARS = [
  {
    icon: ListChecks,
    iconColor: "text-[#60A5FA]",
    title: "Quyết định theo cơ sở",
  },
  {
    icon: TrendingUp,
    iconColor: "text-[#2DD4BF]",
    title: "Dự báo nhu cầu",
  },
  {
    icon: Bot,
    iconColor: "text-[#FBBF24]",
    title: "Trợ lý AI",
  },
] as const;

type LoginCardMode = "login" | "mfa" | "recovery" | "register";

const INPUT_BASE_CLASS =
  "block h-10 w-full rounded-lg border border-border-strong bg-surface px-3.5 text-base sm:text-sm text-on-surface placeholder:text-text-muted transition-colors duration-150 hover:border-navy-700/50 focus-visible:border-primary focus-visible:outline-none focus-visible:ring-4 focus-visible:ring-primary/12 disabled:cursor-not-allowed disabled:bg-surface-subtle disabled:opacity-75";

const INPUT_COMPACT_CLASS =
  "block h-9 w-full rounded-lg border border-border-strong bg-surface px-3 text-base sm:text-sm text-on-surface placeholder:text-text-muted transition-colors duration-150 hover:border-navy-700/50 focus-visible:border-primary focus-visible:outline-none focus-visible:ring-4 focus-visible:ring-primary/12 disabled:cursor-not-allowed disabled:bg-surface-subtle disabled:opacity-75";

function mapLoginErrorMessage(error: unknown): string {
  if (!(error instanceof ApiClientError)) {
    return "Không thể hoàn tất xác thực. Vui lòng thử lại.";
  }

  switch (error.errorCode) {
    case "INVALID_CREDENTIALS":
      return "Thông tin đăng nhập hoặc mã xác thực không đúng.";
    case "MFA_VERIFICATION_FAILED":
    case "MFA_CODE_REPLAY_BLOCKED":
      return error.message || "Mã xác thực hai bước không đúng hoặc đã hết hạn.";
    case "RECOVERY_TOKEN_REUSED":
      return "Mã khôi phục này đã được sử dụng hoặc đã bị thu hồi.";
    case "REGISTRATION_DISABLED":
      return "Tài khoản mới do quản trị viên tạo. Hãy liên hệ quản trị viên.";
    case "AUTH_RATE_LIMITED":
      return "Bạn đã thử sai quá nhiều lần. Vui lòng đợi ít phút rồi thử lại.";
    case "VALIDATION_ERROR":
      return "Vui lòng kiểm tra lại định dạng thông tin vừa nhập.";
    case "AUTH_NOT_CONFIGURED":
    case "DATABASE_UNAVAILABLE":
    case "BACKEND_UNREACHABLE":
      return "Hệ thống tạm thời chưa sẵn sàng. Vui lòng thử lại sau.";
    case "REQUEST_ORIGIN_REJECTED":
      return "Không thể xác nhận yêu cầu. Vui lòng tải lại trang và thử lại.";
    default:
      return formatUserFacingError(error, "Không thể xác thực lúc này. Vui lòng thử lại.");
  }
}

export interface LoginViewProps {
  nextPath?: string;
  initialServiceUnavailable?: string | null;
}

export function LoginView({
  nextPath,
  initialServiceUnavailable = null,
}: LoginViewProps) {
  const isHydrated = useHydrated();
  const [mode, setMode] = useState<LoginCardMode>("login");
  const [publicOptions, setPublicOptions] = useState<PublicAuthOptionsResponse | null>(null);

  // Primary login state
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [errorMessage, setErrorMessage] = useState<string>(
    initialServiceUnavailable ?? "",
  );
  const [successMessage, setSuccessMessage] = useState("");

  // Step-2 MFA challenge state
  const [mfaUsername, setMfaUsername] = useState("");
  const [mfaCode, setMfaCode] = useState("");

  // Account recovery state
  const [recoveryIdentifier, setRecoveryIdentifier] = useState("");
  const [recoveryStep, setRecoveryStep] = useState<"request" | "confirm">("request");
  const [recUsername, setRecUsername] = useState("");
  const [recToken, setRecToken] = useState("");
  const [recNewPassword, setRecNewPassword] = useState("");
  const [recConfirmPassword, setRecConfirmPassword] = useState("");

  // Self registration state
  const [regUsername, setRegUsername] = useState("");
  const [regDisplayName, setRegDisplayName] = useState("");
  const [regEmail, setRegEmail] = useState("");
  const [regReason, setRegReason] = useState("");
  const [regPassword, setRegPassword] = useState("");

  const safeNextPath = sanitizeInternalRedirect(nextPath);

  useEffect(() => {
    const controller = new AbortController();
    fetchPublicAuthOptions(controller.signal)
      .then((res) => setPublicOptions(res))
      .catch(() => {
        // Keep public options optional so primary login never breaks when unauthenticated options fail.
      });
    return () => controller.abort();
  }, []);

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!isHydrated || isSubmitting) {
      return;
    }

    const trimmedUsername = username.trim();
    if (trimmedUsername.length < 3 || password.length === 0) {
      setErrorMessage("Vui lòng nhập đầy đủ tên đăng nhập và mật khẩu.");
      return;
    }

    setIsSubmitting(true);
    setErrorMessage("");
    setSuccessMessage("");

    try {
      const result = await postAuthLogin({
        username: trimmedUsername,
        password,
      });
      if ("mfa_required" in result && result.mfa_required) {
        setMfaUsername(result.username);
        setMfaCode("");
        setMode("mfa");
        setIsSubmitting(false);
        return;
      }
      if ("user" in result) {
        const destination = result.user.must_change_password
          ? "/change-password"
          : safeNextPath;
        window.location.replace(destination);
      }
    } catch (error) {
      setErrorMessage(mapLoginErrorMessage(error));
      setIsSubmitting(false);
    }
  }

  async function handleMfaSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!isHydrated || isSubmitting) {
      return;
    }
    if (mfaCode.trim().length < 6) {
      setErrorMessage("Vui lòng nhập mã xác thực 6 chữ số hoặc mã dự phòng.");
      return;
    }
    setIsSubmitting(true);
    setErrorMessage("");
    try {
      const session = await postMfaVerifyLogin(mfaCode.trim());
      const destination = session.user.must_change_password
        ? "/change-password"
        : safeNextPath;
      window.location.replace(destination);
    } catch (error) {
      setErrorMessage(mapLoginErrorMessage(error));
      setIsSubmitting(false);
    }
  }

  async function handleRecoveryRequest(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!isHydrated || isSubmitting) {
      return;
    }
    if (recoveryIdentifier.trim().length < 3) {
      setErrorMessage("Vui lòng nhập tên đăng nhập hoặc email.");
      return;
    }
    setIsSubmitting(true);
    setErrorMessage("");
    setSuccessMessage("");
    try {
      const res = await postRecoveryRequest(recoveryIdentifier.trim());
      setSuccessMessage(res.message_vi);
      setRecUsername(recoveryIdentifier.trim().includes("@") ? "" : recoveryIdentifier.trim());
      setRecoveryStep("confirm");
    } catch (error) {
      setErrorMessage(mapLoginErrorMessage(error));
    } finally {
      setIsSubmitting(false);
    }
  }

  async function handleRecoveryConfirm(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!isHydrated || isSubmitting) {
      return;
    }
    if (recUsername.trim().length < 3 || recToken.trim().length < 8) {
      setErrorMessage("Vui lòng nhập tên đăng nhập và mã khôi phục hợp lệ.");
      return;
    }
    if (recNewPassword.length < 12 || recNewPassword !== recConfirmPassword) {
      setErrorMessage("Mật khẩu mới phải từ 12 ký tự trở lên và khớp phần xác nhận.");
      return;
    }
    setIsSubmitting(true);
    setErrorMessage("");
    setSuccessMessage("");
    try {
      const res = await postRecoveryConfirm({
        username: recUsername.trim(),
        recovery_token: recToken.trim(),
        new_password: recNewPassword,
      });
      setMode("login");
      setPassword("");
      setRecToken("");
      setRecNewPassword("");
      setRecConfirmPassword("");
      setSuccessMessage(res.message_vi);
    } catch (error) {
      setErrorMessage(mapLoginErrorMessage(error));
    } finally {
      setIsSubmitting(false);
    }
  }

  async function handleRegisterSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!isHydrated || isSubmitting) {
      return;
    }
    if (
      regUsername.trim().length < 3 ||
      regDisplayName.trim().length === 0 ||
      regPassword.length < 12
    ) {
      setErrorMessage("Vui lòng nhập tên đăng nhập, tên hiển thị và mật khẩu tối thiểu 12 ký tự.");
      return;
    }
    setIsSubmitting(true);
    setErrorMessage("");
    setSuccessMessage("");
    try {
      const res = await postSelfRegister({
        username: regUsername.trim(),
        display_name: regDisplayName.trim(),
        email: regEmail.trim() || null,
        requested_reason: regReason.trim() || null,
        password: regPassword,
      });
      setSuccessMessage(res.message_vi);
      setRegPassword("");
      setMode("login");
    } catch (error) {
      setErrorMessage(mapLoginErrorMessage(error));
    } finally {
      setIsSubmitting(false);
    }
  }

  const registrationAllowed =
    publicOptions?.self_registration_mode === "APPROVAL_REQUIRED";

  return (
    <div className="flex min-h-screen flex-col bg-neutral text-on-surface lg:grid lg:grid-cols-12">
      {/* Compact brand header for mobile and tablet */}
      <header className="relative overflow-hidden bg-navy-900 px-4 py-3 text-on-navy lg:hidden">
        <div
          aria-hidden="true"
          className="pointer-events-none absolute inset-0 opacity-35"
          style={{
            backgroundImage:
              "radial-gradient(rgba(203, 213, 225, 0.22) 1px, transparent 1px)",
            backgroundSize: "20px 20px",
          }}
        />
        <div className="relative mx-auto flex max-w-[432px] items-center justify-between">
          <BrandLogo variant="dark" size="sm" showWordmark showSlogan />
        </div>
        <div
          aria-hidden="true"
          className="absolute inset-x-0 bottom-0 h-[2px] bg-gradient-to-r from-primary via-secondary to-tertiary/80"
        />
      </header>

      {/* Desktop Left Architectural Showcase */}
      <aside className="relative hidden overflow-hidden bg-navy-900 text-on-navy lg:col-span-7 lg:flex lg:flex-col lg:justify-between lg:border-r lg:border-white/10 lg:px-10 lg:py-6 xl:px-14 xl:py-8">
        {/* Subtle coordinate dot matrix & restrained depth lighting */}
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

            <div className="space-y-2">
              <h2 className="max-w-[24ch] text-balance text-[25px] font-bold leading-[1.2] tracking-[-0.025em] text-white xl:text-[30px] xl:leading-[1.18]">
                Từ số bán hằng ngày đến quyết định cho từng cơ sở.
              </h2>
              <p className="max-w-[54ch] text-pretty text-sm leading-relaxed text-on-navy-muted">
                Xem doanh thu, tồn kho và dự báo của cả chuỗi, rồi gửi chính sách
                xuống từng cơ sở.
              </p>
            </div>

            <LoginIllustration />
          </div>

          <div className="grid grid-cols-3 gap-3 border-t border-white/10 pt-4 xl:gap-4 xl:pt-5">
            {PLATFORM_PILLARS.map((item) => {
              const Icon = item.icon;
              return (
                <div key={item.title} className="flex items-center gap-2">
                  <div className="inline-flex h-7 w-7 shrink-0 items-center justify-center rounded-lg bg-white/[0.06] ring-1 ring-white/10">
                    <Icon
                      className={`h-3.5 w-3.5 ${item.iconColor}`}
                      aria-hidden="true"
                    />
                  </div>
                  <p className="text-[13px] font-semibold leading-snug text-white">
                    {item.title}
                  </p>
                </div>
              );
            })}
          </div>
        </div>
      </aside>

      {/* Right Authentication Portal */}
      <main className="relative flex flex-1 flex-col items-center justify-center px-4 py-4 sm:px-8 sm:py-6 lg:col-span-5 lg:px-8 lg:py-6 xl:px-12">
        {/* Subtle drafting grid behind authentication card */}
        <div
          aria-hidden="true"
          className="pointer-events-none absolute inset-0"
          style={{
            backgroundImage:
              "linear-gradient(to right, rgba(16, 42, 67, 0.032) 1px, transparent 1px), linear-gradient(to bottom, rgba(16, 42, 67, 0.032) 1px, transparent 1px)",
            backgroundSize: "32px 32px",
            maskImage:
              "radial-gradient(ellipse 75% 70% at 50% 45%, black 35%, transparent 100%)",
            WebkitMaskImage:
              "radial-gradient(ellipse 75% 70% at 50% 45%, black 35%, transparent 100%)",
          }}
        />

        <div className="relative z-10 w-full max-w-[424px]">
          <div className="overflow-hidden rounded-2xl border border-border bg-surface shadow-[0_20px_50px_-14px_rgba(16,42,67,0.12),0_4px_12px_rgba(16,42,67,0.04)]">
            {/* Retail Signal top accent bar */}
            <div
              aria-hidden="true"
              className="h-[3px] w-full bg-gradient-to-r from-navy-900 via-primary to-secondary"
            />

            <div className="p-5 sm:p-6">
              <div className="space-y-1.5">
                {mode !== "login" ? (
                  <div className="mb-2 inline-flex h-9 w-9 items-center justify-center rounded-xl bg-primary-soft text-primary">
                    {mode === "mfa" ? (
                      <KeyRound className="h-4.5 w-4.5" aria-hidden="true" />
                    ) : mode === "recovery" ? (
                      <ShieldCheck className="h-4.5 w-4.5" aria-hidden="true" />
                    ) : (
                      <UserPlus className="h-4.5 w-4.5" aria-hidden="true" />
                    )}
                  </div>
                ) : null}

                <h1 className="text-[22px] font-bold tracking-[-0.02em] text-navy-900 sm:text-2xl">
                  {mode === "mfa"
                    ? "Xác thực hai bước"
                    : mode === "recovery"
                      ? "Quên mật khẩu"
                      : mode === "register"
                        ? "Gửi yêu cầu tài khoản"
                        : "Đăng nhập"}
                </h1>
                <p className="text-[13px] leading-relaxed text-text-secondary">
                  {mode === "mfa"
                    ? `Nhập mã 6 số trong ứng dụng xác thực của tài khoản ${mfaUsername}, hoặc một mã dự phòng.`
                    : mode === "recovery"
                      ? "Gửi yêu cầu cho quản trị viên, nhận mã rồi đặt mật khẩu mới."
                      : mode === "register"
                        ? "Quản trị viên sẽ duyệt trước khi bạn đăng nhập được."
                        : "Dành cho ban điều hành và quản lý cơ sở."}
                </p>
              </div>

              {errorMessage ? (
                <div
                  role="alert"
                  aria-live="assertive"
                  data-testid="login-error-banner"
                  className="mt-4 flex items-start gap-2.5 rounded-xl border border-danger-border bg-danger-bg px-3.5 py-2.5 text-xs leading-relaxed text-danger-text"
                >
                  <AlertTriangle
                    className="mt-0.5 h-4 w-4 shrink-0 text-danger-text"
                    aria-hidden="true"
                  />
                  <span>{errorMessage}</span>
                </div>
              ) : null}

              {successMessage ? (
                <div
                  role="status"
                  data-testid="login-success-banner"
                  className="mt-4 flex items-start gap-2.5 rounded-xl border border-success-border bg-success-bg px-3.5 py-2.5 text-xs leading-relaxed text-success-text"
                >
                  <CheckCircle2
                    className="mt-0.5 h-4 w-4 shrink-0 text-success-text"
                    aria-hidden="true"
                  />
                  <span>{successMessage}</span>
                </div>
              ) : null}

              {mode === "login" ? (
                <>
                  <form
                    method="post"
                    onSubmit={handleSubmit}
                    className="mt-4 space-y-3.5"
                    noValidate
                  >
                    <div>
                      <label
                        htmlFor="login-username"
                        className="block text-[13px] font-medium text-on-surface"
                      >
                        Tên đăng nhập
                      </label>
                      <div className="group relative mt-1.5">
                        <span
                          aria-hidden="true"
                          className="pointer-events-none absolute inset-y-0 left-0 flex w-10 items-center justify-center text-text-muted transition-colors duration-150 group-focus-within:text-primary"
                        >
                          <User className="h-4 w-4" />
                        </span>
                        <input
                          id="login-username"
                          name="username"
                          type="text"
                          autoComplete="username"
                          required
                          aria-invalid={Boolean(errorMessage)}
                          disabled={!isHydrated || isSubmitting}
                          value={username}
                          onChange={(event) => {
                            setUsername(event.target.value);
                            if (errorMessage) {
                              setErrorMessage("");
                            }
                          }}
                          placeholder="Nhập tên đăng nhập"
                          className={`${INPUT_BASE_CLASS} pl-10`}
                        />
                      </div>
                    </div>

                    <div>
                      <div className="flex items-center justify-between gap-2">
                        <label
                          htmlFor="login-password"
                          className="text-[13px] font-medium text-on-surface"
                        >
                          Mật khẩu
                        </label>
                        <button
                          type="button"
                          data-testid="login-forgot-password-btn"
                          onClick={() => {
                            setErrorMessage("");
                            setSuccessMessage("");
                            setRecoveryStep("request");
                            setMode("recovery");
                          }}
                          className="cursor-pointer rounded text-xs font-medium text-primary transition-colors hover:text-primary-hover hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                        >
                          Quên mật khẩu?
                        </button>
                      </div>
                      <PasswordInput
                        id="login-password"
                        name="password"
                        autoComplete="current-password"
                        required
                        aria-invalid={Boolean(errorMessage)}
                        disabled={!isHydrated || isSubmitting}
                        value={password}
                        onChange={(event) => {
                          setPassword(event.target.value);
                          if (errorMessage) {
                            setErrorMessage("");
                          }
                        }}
                        placeholder="Nhập mật khẩu"
                        leadingIcon={<Lock className="h-4 w-4" />}
                        wrapperClassName="mt-1.5"
                        toggleTestId="login-password-toggle"
                        className={INPUT_BASE_CLASS}
                      />
                    </div>

                    <Button
                      type="submit"
                      variant="primary"
                      disabled={!isHydrated || isSubmitting}
                      className="group h-10 w-full rounded-lg text-sm font-semibold shadow-[0_8px_20px_-6px_rgba(36,87,214,0.45)] sm:h-11"
                    >
                      {isSubmitting ? (
                        <>
                          <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
                          <span>Đang xác thực...</span>
                        </>
                      ) : (
                        <>
                          <span>Đăng nhập</span>
                          <ArrowRight
                            className="h-4 w-4 transition-transform duration-150 group-hover:translate-x-0.5"
                            aria-hidden="true"
                          />
                        </>
                      )}
                    </Button>
                  </form>

                  {registrationAllowed ? (
                    <div className="mt-4 flex items-center justify-center gap-1.5 text-xs text-text-secondary">
                      <span>Chưa có tài khoản?</span>
                      <button
                        type="button"
                        data-testid="login-open-register-btn"
                        onClick={() => {
                          setErrorMessage("");
                          setSuccessMessage("");
                          setMode("register");
                        }}
                        className="inline-flex cursor-pointer items-center gap-1 rounded font-semibold text-secondary transition-colors hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                      >
                        <UserPlus className="h-3.5 w-3.5" aria-hidden="true" />
                        <span>Gửi yêu cầu</span>
                      </button>
                    </div>
                  ) : null}
                </>
              ) : null}

              {mode === "mfa" ? (
                <form
                  onSubmit={(e) => void handleMfaSubmit(e)}
                  className="mt-6 space-y-4"
                  noValidate
                >
                  <div>
                    <label
                      htmlFor="login-mfa-code"
                      className="block text-[13px] font-medium text-on-surface"
                    >
                      Mã xác thực 6 số hoặc mã dự phòng
                    </label>
                    <input
                      id="login-mfa-code"
                      data-testid="login-mfa-code"
                      type="text"
                      autoComplete="one-time-code"
                      aria-invalid={Boolean(errorMessage)}
                      value={mfaCode}
                      disabled={isSubmitting}
                      onChange={(e) => {
                        setMfaCode(e.target.value);
                        if (errorMessage) {
                          setErrorMessage("");
                        }
                      }}
                      placeholder="Ví dụ: 123456 hoặc ABCD-EFGH"
                      className={`${INPUT_BASE_CLASS} mt-1.5 font-mono tracking-wider`}
                    />
                  </div>

                  <Button
                    type="submit"
                    variant="primary"
                    disabled={isSubmitting}
                    data-testid="login-mfa-submit"
                    className="h-11 w-full rounded-lg text-sm font-semibold shadow-[0_8px_20px_-6px_rgba(36,87,214,0.45)]"
                  >
                    {isSubmitting ? (
                      <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
                    ) : (
                      <KeyRound className="h-4 w-4" aria-hidden="true" />
                    )}
                    <span>{isSubmitting ? "Đang kiểm tra..." : "Xác nhận và đăng nhập"}</span>
                  </Button>

                  <button
                    type="button"
                    onClick={() => {
                      setErrorMessage("");
                      setSuccessMessage("");
                      setMode("login");
                    }}
                    className="inline-flex cursor-pointer items-center gap-1.5 rounded text-xs font-medium text-text-secondary transition-colors hover:text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                  >
                    <ArrowLeft className="h-3.5 w-3.5" aria-hidden="true" />
                    <span>Quay lại bước mật khẩu</span>
                  </button>
                </form>
              ) : null}

              {mode === "recovery" ? (
                <div className="mt-6 space-y-4">
                  <div className="grid grid-cols-2 gap-1 rounded-lg bg-surface-subtle p-1">
                    <button
                      type="button"
                      onClick={() => setRecoveryStep("request")}
                      className={`cursor-pointer rounded-md px-3 py-1.5 text-xs font-semibold transition-colors ${
                        recoveryStep === "request"
                          ? "bg-surface text-primary shadow-xs"
                          : "text-text-secondary hover:text-on-surface"
                      }`}
                    >
                      1. Gửi yêu cầu
                    </button>
                    <button
                      type="button"
                      data-testid="recovery-step-confirm-tab"
                      onClick={() => setRecoveryStep("confirm")}
                      className={`cursor-pointer rounded-md px-3 py-1.5 text-xs font-semibold transition-colors ${
                        recoveryStep === "confirm"
                          ? "bg-surface text-primary shadow-xs"
                          : "text-text-secondary hover:text-on-surface"
                      }`}
                    >
                      2. Nhập mã khôi phục
                    </button>
                  </div>

                  {recoveryStep === "request" ? (
                    <form
                      onSubmit={(e) => void handleRecoveryRequest(e)}
                      className="space-y-4"
                      noValidate
                    >
                      <div>
                        <label
                          htmlFor="rec-identifier"
                          className="block text-[13px] font-medium text-on-surface"
                        >
                          Tên đăng nhập hoặc email
                        </label>
                        <input
                          id="rec-identifier"
                          data-testid="recovery-identifier-input"
                          type="text"
                          aria-invalid={Boolean(errorMessage)}
                          value={recoveryIdentifier}
                          onChange={(e) => setRecoveryIdentifier(e.target.value)}
                          placeholder="Nhập tên đăng nhập hoặc email"
                          className={`${INPUT_BASE_CLASS} mt-1.5`}
                        />
                      </div>
                      <Button
                        type="submit"
                        variant="primary"
                        disabled={isSubmitting}
                        data-testid="recovery-request-submit"
                        className="h-11 w-full rounded-lg text-sm font-semibold"
                      >
                        <span>Gửi yêu cầu</span>
                      </Button>
                    </form>
                  ) : (
                    <form
                      onSubmit={(e) => void handleRecoveryConfirm(e)}
                      className="space-y-3.5"
                      noValidate
                    >
                      <div>
                        <label
                          htmlFor="rec-username"
                          className="block text-[13px] font-medium text-on-surface"
                        >
                          Tên đăng nhập
                        </label>
                        <input
                          id="rec-username"
                          data-testid="recovery-username-input"
                          type="text"
                          aria-invalid={Boolean(errorMessage)}
                          value={recUsername}
                          onChange={(e) => setRecUsername(e.target.value)}
                          className={`${INPUT_COMPACT_CLASS} mt-1`}
                        />
                      </div>
                      <div>
                        <label
                          htmlFor="rec-token"
                          className="block text-[13px] font-medium text-on-surface"
                        >
                          Mã khôi phục dùng một lần
                        </label>
                        <input
                          id="rec-token"
                          data-testid="recovery-token-input"
                          type="text"
                          aria-invalid={Boolean(errorMessage)}
                          value={recToken}
                          onChange={(e) => setRecToken(e.target.value)}
                          placeholder="kp-xxxxxx-yyyyyy"
                          className={`${INPUT_COMPACT_CLASS} mt-1 font-mono`}
                        />
                      </div>
                      <div>
                        <label
                          htmlFor="rec-new-pw"
                          className="block text-[13px] font-medium text-on-surface"
                        >
                          Mật khẩu mới (tối thiểu 12 ký tự)
                        </label>
                        <PasswordInput
                          id="rec-new-pw"
                          data-testid="recovery-newpw-input"
                          aria-invalid={Boolean(errorMessage)}
                          value={recNewPassword}
                          onChange={(e) => setRecNewPassword(e.target.value)}
                          wrapperClassName="mt-1"
                          className={INPUT_COMPACT_CLASS}
                        />
                      </div>
                      <div>
                        <label
                          htmlFor="rec-conf-pw"
                          className="block text-[13px] font-medium text-on-surface"
                        >
                          Nhập lại mật khẩu mới
                        </label>
                        <PasswordInput
                          id="rec-conf-pw"
                          data-testid="recovery-confpw-input"
                          aria-invalid={Boolean(errorMessage)}
                          value={recConfirmPassword}
                          onChange={(e) => setRecConfirmPassword(e.target.value)}
                          wrapperClassName="mt-1"
                          className={INPUT_COMPACT_CLASS}
                        />
                      </div>
                      <Button
                        type="submit"
                        variant="primary"
                        disabled={isSubmitting}
                        data-testid="recovery-confirm-submit"
                        className="h-11 w-full rounded-lg text-sm font-semibold"
                      >
                        <span>Đặt mật khẩu mới</span>
                      </Button>
                    </form>
                  )}

                  <button
                    type="button"
                    onClick={() => {
                      setErrorMessage("");
                      setSuccessMessage("");
                      setMode("login");
                    }}
                    className="inline-flex cursor-pointer items-center gap-1.5 rounded text-xs font-medium text-text-secondary transition-colors hover:text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                  >
                    <ArrowLeft className="h-3.5 w-3.5" aria-hidden="true" />
                    <span>Quay lại đăng nhập</span>
                  </button>
                </div>
              ) : null}

              {mode === "register" ? (
                <form
                  onSubmit={(e) => void handleRegisterSubmit(e)}
                  className="mt-4 space-y-2.5"
                  noValidate
                >
                  <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-2">
                    <div>
                      <label
                        htmlFor="reg-username"
                        className="block text-xs font-medium text-on-surface"
                      >
                        Tên đăng nhập mong muốn
                      </label>
                      <input
                        id="reg-username"
                        type="text"
                        aria-invalid={Boolean(errorMessage)}
                        value={regUsername}
                        onChange={(e) => setRegUsername(e.target.value)}
                        className={`${INPUT_COMPACT_CLASS} mt-1`}
                      />
                    </div>
                    <div>
                      <label
                        htmlFor="reg-display"
                        className="block text-xs font-medium text-on-surface"
                      >
                        Tên hiển thị
                      </label>
                      <input
                        id="reg-display"
                        type="text"
                        aria-invalid={Boolean(errorMessage)}
                        value={regDisplayName}
                        onChange={(e) => setRegDisplayName(e.target.value)}
                        className={`${INPUT_COMPACT_CLASS} mt-1`}
                      />
                    </div>
                  </div>
                  <div>
                    <label
                      htmlFor="reg-email"
                      className="block text-xs font-medium text-on-surface"
                    >
                      Email công việc
                    </label>
                    <input
                      id="reg-email"
                      type="email"
                      aria-invalid={Boolean(errorMessage)}
                      value={regEmail}
                      onChange={(e) => setRegEmail(e.target.value)}
                      className={`${INPUT_COMPACT_CLASS} mt-1`}
                    />
                  </div>
                  <div>
                    <label
                      htmlFor="reg-reason"
                      className="block text-xs font-medium text-on-surface"
                    >
                      Lý do sử dụng
                    </label>
                    <input
                      id="reg-reason"
                      type="text"
                      aria-invalid={Boolean(errorMessage)}
                      value={regReason}
                      onChange={(e) => setRegReason(e.target.value)}
                      className={`${INPUT_COMPACT_CLASS} mt-1`}
                    />
                  </div>
                  <div>
                    <label
                      htmlFor="reg-pw"
                      className="block text-xs font-medium text-on-surface"
                    >
                      Mật khẩu (tối thiểu 12 ký tự)
                    </label>
                    <PasswordInput
                      id="reg-pw"
                      aria-invalid={Boolean(errorMessage)}
                      value={regPassword}
                      onChange={(e) => setRegPassword(e.target.value)}
                      wrapperClassName="mt-1"
                      className={INPUT_COMPACT_CLASS}
                    />
                  </div>
                  <Button
                    type="submit"
                    variant="primary"
                    disabled={isSubmitting}
                    className="h-10 w-full rounded-lg text-sm font-semibold"
                  >
                    <span>Gửi yêu cầu</span>
                  </Button>
                  <button
                    type="button"
                    onClick={() => {
                      setErrorMessage("");
                      setSuccessMessage("");
                      setMode("login");
                    }}
                    className="inline-flex cursor-pointer items-center gap-1.5 rounded text-xs font-medium text-text-secondary transition-colors hover:text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                  >
                    <ArrowLeft className="h-3.5 w-3.5" aria-hidden="true" />
                    <span>Quay lại đăng nhập</span>
                  </button>
                </form>
              ) : null}
            </div>

            {/* Clean security footer strip */}
            <div className="flex items-center justify-center gap-2 border-t border-border bg-neutral/60 px-5 py-2.5 text-center text-xs text-text-muted sm:px-6">
              <ShieldCheck className="h-3.5 w-3.5 shrink-0 text-secondary" aria-hidden="true" />
              <span>
                {registrationAllowed
                  ? "Không chia sẻ mật khẩu cho người khác."
                  : "Tài khoản do quản trị viên cấp."}
              </span>
            </div>
          </div>
        </div>
      </main>
    </div>
  );
}
