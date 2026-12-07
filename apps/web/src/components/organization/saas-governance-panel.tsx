"use client";

import { useCallback, useEffect, useState, type FormEvent } from "react";
import {
  Activity,
  AlertTriangle,
  CheckCircle2,
  ChevronDown,
  CreditCard,
  Download,
  Globe,
  Layers,
  Loader2,
  Lock,
  Palette,
  Receipt,
  RefreshCw,
  ShieldCheck,
} from "lucide-react";

import {
  formatVndCurrencyVi,
  mapBillingCycleLabel,
  mapBillingProviderLabel,
  mapDomainStatusBadge,
  mapInvoiceStatusBadge,
  mapPlanCodeLabel,
  mapSlaStatusBadge,
  mapSubscriptionStatusBadge,
} from "@/components/organization/saas-helpers";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import {
  downloadSaasInvoiceExport,
  fetchSaasWorkspace,
  meterAndIssueSaasInvoice,
  SAAS_CAPABILITIES_CHANGED_EVENT,
  updateSaasBillingProvider,
  updateSaasSubscription,
  updateTenantBranding,
  verifyDomainPolicy,
} from "@/lib/api/client";
import { formatDateTimeVi, formatDateVi, formatNumberVi } from "@/lib/formatters/retail";
import { formatUserFacingError } from "@/lib/plain-language";
import { cn } from "@/lib/utils";
import type { UserRole } from "@/types/auth";
import type {
  BillingCycle,
  BillingProviderCode,
  PlanCode,
  SaasWorkspaceResponse,
  TlsPolicyMode,
} from "@/types/saas";

function isAbortError(error: unknown): boolean {
  return error instanceof DOMException && error.name === "AbortError";
}

function triggerBrowserFileDownload(blob: Blob, filename: string): void {
  const url = URL.createObjectURL(blob);
  const anchor = document.createElement("a");
  anchor.href = url;
  anchor.download = filename;
  document.body.appendChild(anchor);
  anchor.click();
  anchor.remove();
  window.setTimeout(() => URL.revokeObjectURL(url), 1000);
}

export function SaasGovernancePanel({
  currentUserRole,
  onStatusBanner,
}: {
  currentUserRole: UserRole;
  onStatusBanner: (banner: { type: "success" | "error"; text: string }) => void;
}) {
  const isAdmin = currentUserRole === "admin";
  const [workspace, setWorkspace] = useState<SaasWorkspaceResponse | null>(null);
  const [isLoading, setIsLoading] = useState(true);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [busyAction, setBusyAction] = useState<string | null>(null);

  // Subscription state
  const [selectedPlan, setSelectedPlan] = useState<PlanCode>("STANDARD_LOCAL");
  const [selectedCycle, setSelectedCycle] = useState<BillingCycle>("MONTHLY");
  const [cancelAtEnd, setCancelAtEnd] = useState(false);

  // Metering invoice note
  const [invoiceNote, setInvoiceNote] = useState("");

  // Billing provider form
  const [providerCode, setProviderCode] = useState<BillingProviderCode>("UNCONFIGURED");
  const [providerEnabled, setProviderEnabled] = useState(false);
  const [checkoutUrl, setCheckoutUrl] = useState("");
  const [signingSecretInput, setSigningSecretInput] = useState("");
  const [liveModeDeclared, setLiveModeDeclared] = useState(false);

  // Brand & Domain form
  const [brandDisplayName, setBrandDisplayName] = useState("Bán Lẻ Thông Minh");
  const [brandTaglineVi, setBrandTaglineVi] = useState("Hiểu dữ liệu. Vững quyết định.");
  const [primaryHex, setPrimaryHex] = useState("#2457D6");
  const [secondaryHex, setSecondaryHex] = useState("#0F766E");
  const [accentHex, setAccentHex] = useState("#102A43");
  const [logoUrlInput, setLogoUrlInput] = useState("");
  const [reportHeaderFooterVi, setReportHeaderFooterVi] = useState("");
  const [customDomainInput, setCustomDomainInput] = useState("");
  const [tlsPolicyMode, setTlsPolicyMode] = useState<TlsPolicyMode>("MANAGED_TLS_REQUIRED");
  const [enforceBrandReports, setEnforceBrandReports] = useState(true);
  const [declaredTxtInput, setDeclaredTxtInput] = useState("");

  const syncFormState = useCallback((ws: SaasWorkspaceResponse) => {
    setSelectedPlan(ws.subscription.plan_code);
    setSelectedCycle(ws.subscription.billing_cycle);
    setCancelAtEnd(ws.subscription.cancel_at_period_end);

    setProviderCode(ws.billing_provider.provider_code);
    setProviderEnabled(ws.billing_provider.is_enabled);
    setCheckoutUrl(ws.billing_provider.checkout_endpoint_url ?? "");
    setSigningSecretInput("");
    setLiveModeDeclared(ws.billing_provider.live_mode_declared);

    setBrandDisplayName(ws.brand_domain.brand_display_name);
    setBrandTaglineVi(ws.brand_domain.brand_tagline_vi);
    setPrimaryHex(ws.brand_domain.primary_color_hex);
    setSecondaryHex(ws.brand_domain.secondary_color_hex);
    setAccentHex(ws.brand_domain.accent_color_hex);
    setLogoUrlInput(ws.brand_domain.logo_url ?? "");
    setReportHeaderFooterVi(ws.brand_domain.report_header_footer_vi ?? "");
    setCustomDomainInput(ws.brand_domain.custom_domain ?? "");
    setTlsPolicyMode(ws.brand_domain.tls_policy_mode);
    setEnforceBrandReports(ws.brand_domain.enforce_brand_on_reports);
    setDeclaredTxtInput(ws.brand_domain.domain_verification_token ?? "");
  }, []);

  const loadWorkspace = useCallback(
    async (signal?: AbortSignal) => {
      setIsLoading(true);
      setLoadError(null);
      try {
        const ws = await fetchSaasWorkspace(signal);
        setWorkspace(ws);
        syncFormState(ws);
      } catch (err) {
        if (isAbortError(err)) {
          return;
        }
        setLoadError(
          formatUserFacingError(
            err,
            "Không thể tải thông tin gói thuê bao, định mức sử dụng và thương hiệu.",
          ),
        );
      } finally {
        setIsLoading(false);
      }
    },
    [syncFormState],
  );

  useEffect(() => {
    const controller = new AbortController();
    const timer = window.setTimeout(() => {
      void loadWorkspace(controller.signal);
    }, 0);
    return () => {
      window.clearTimeout(timer);
      controller.abort();
    };
  }, [loadWorkspace]);

  const notifyCapabilityChange = () => {
    window.dispatchEvent(new CustomEvent(SAAS_CAPABILITIES_CHANGED_EVENT));
  };

  const handleSaveSubscription = async (event: FormEvent) => {
    event.preventDefault();
    if (!isAdmin) {
      return;
    }
    setBusyAction("subscription");
    try {
      const updated = await updateSaasSubscription({
        plan_code: selectedPlan,
        billing_cycle: selectedCycle,
        cancel_at_period_end: cancelAtEnd,
      });
      setWorkspace(updated);
      syncFormState(updated);
      notifyCapabilityChange();
      onStatusBanner({
        type: "success",
        text: `Đã cập nhật gói thuê bao sang ${mapPlanCodeLabel(updated.subscription.plan_code)} (${mapBillingCycleLabel(updated.subscription.billing_cycle)}).`,
      });
    } catch (err) {
      onStatusBanner({
        type: "error",
        text: formatUserFacingError(err, "Không thể cập nhật gói thuê bao lúc này."),
      });
    } finally {
      setBusyAction(null);
    }
  };

  const handleMeterAndInvoice = async () => {
    if (!isAdmin) {
      return;
    }
    setBusyAction("meter-invoice");
    try {
      const invoice = await meterAndIssueSaasInvoice(invoiceNote);
      setInvoiceNote("");
      await loadWorkspace();
      onStatusBanner({
        type: "success",
        text: `Đã chốt bảng kê ${invoice.invoice_number} (${formatVndCurrencyVi(invoice.total_amount_vnd)}).`,
      });
    } catch (err) {
      onStatusBanner({
        type: "error",
        text: formatUserFacingError(err, "Không thể lập bảng kê định lượng sử dụng."),
      });
    } finally {
      setBusyAction(null);
    }
  };

  const handleSaveProvider = async (event: FormEvent) => {
    event.preventDefault();
    if (!isAdmin) {
      return;
    }
    setBusyAction("billing-provider");
    try {
      await updateSaasBillingProvider({
        provider_code: providerCode,
        is_enabled: providerCode === "UNCONFIGURED" ? false : providerEnabled,
        checkout_endpoint_url: checkoutUrl.trim() || null,
        webhook_secret: signingSecretInput.trim() || null,
        live_mode_declared: liveModeDeclared,
      });
      setSigningSecretInput("");
      await loadWorkspace();
      onStatusBanner({
        type: "success",
        text: "Đã cập nhật cấu hình cổng thanh toán và khóa ký xác thực.",
      });
    } catch (err) {
      onStatusBanner({
        type: "error",
        text: formatUserFacingError(err, "Không thể lưu cấu hình cổng thanh toán."),
      });
    } finally {
      setBusyAction(null);
    }
  };

  const handleSaveBrandDomain = async (event: FormEvent) => {
    event.preventDefault();
    if (!isAdmin) {
      return;
    }
    setBusyAction("branding");
    try {
      await updateTenantBranding({
        brand_display_name: brandDisplayName,
        brand_tagline_vi: brandTaglineVi,
        primary_color_hex: primaryHex,
        secondary_color_hex: secondaryHex,
        accent_color_hex: accentHex,
        logo_url: logoUrlInput.trim() || null,
        report_header_footer_vi: reportHeaderFooterVi.trim() || null,
        custom_domain: customDomainInput.trim() || null,
        tls_policy_mode: tlsPolicyMode,
        enforce_brand_on_reports: enforceBrandReports,
      });
      await loadWorkspace();
      notifyCapabilityChange();
      onStatusBanner({
        type: "success",
        text: "Đã lưu thương hiệu hiển thị và chính sách tên miền cho tổ chức.",
      });
    } catch (err) {
      onStatusBanner({
        type: "error",
        text: formatUserFacingError(
          err,
          "Không thể lưu cấu hình thương hiệu hoặc tên miền riêng.",
        ),
      });
    } finally {
      setBusyAction(null);
    }
  };

  const handleVerifyDomain = async () => {
    if (!isAdmin) {
      return;
    }
    setBusyAction("verify-domain");
    try {
      const updatedBrand = await verifyDomainPolicy(declaredTxtInput);
      await loadWorkspace();
      notifyCapabilityChange();
      onStatusBanner({
        type: "success",
        text: updatedBrand.domain_honesty_note_vi,
      });
    } catch (err) {
      onStatusBanner({
        type: "error",
        text: formatUserFacingError(err, "Không thể kiểm tra đối chiếu tên miền."),
      });
    } finally {
      setBusyAction(null);
    }
  };

  const handleExportInvoice = async (invoiceId: string, invoiceNumber: string) => {
    setBusyAction(`export-${invoiceId}`);
    try {
      const { blob, filename } = await downloadSaasInvoiceExport(invoiceId, invoiceNumber);
      triggerBrowserFileDownload(blob, filename);
      onStatusBanner({
        type: "success",
        text: `Đã tải chi tiết bảng kê ${invoiceNumber}.`,
      });
    } catch (err) {
      onStatusBanner({
        type: "error",
        text: formatUserFacingError(err, "Không thể tải bảng kê chi phí."),
      });
    } finally {
      setBusyAction(null);
    }
  };

  if (isLoading) {
    return (
      <div className="space-y-4" aria-label="Đang tải cấu hình gói dịch vụ và thương hiệu">
        <Skeleton className="h-32 w-full rounded-xl" />
        <Skeleton className="h-64 w-full rounded-xl" />
        <Skeleton className="h-48 w-full rounded-xl" />
      </div>
    );
  }

  if (loadError || !workspace) {
    return (
      <Card className="border-danger-border bg-danger-bg text-danger-text">
        <CardContent className="flex flex-wrap items-center justify-between gap-4 py-6">
          <div className="flex items-start gap-3">
            <AlertTriangle className="mt-0.5 h-5 w-5 shrink-0 text-danger-text" />
            <div>
              <p className="text-sm font-semibold text-danger-text">
                Không thể tải phân mục gói thuê bao &amp; thương hiệu
              </p>
              <p className="mt-1 text-xs text-danger-text/90">
                {loadError ?? "Đã có lỗi xảy ra khi tải cấu hình dịch vụ tổ chức."}
              </p>
            </div>
          </div>
          <Button type="button" variant="outline" size="sm" onClick={() => void loadWorkspace()}>
            <RefreshCw className="mr-1.5 h-4 w-4" />
            Thử lại
          </Button>
        </CardContent>
      </Card>
    );
  }

  const sub = workspace.subscription;
  const subBadge = mapSubscriptionStatusBadge(sub.status);
  const domBadge = mapDomainStatusBadge(workspace.brand_domain.domain_status);
  const slaBadge = mapSlaStatusBadge(workspace.sla_monitoring.sla_status);
  const canManage = workspace.can_manage_saas && isAdmin;
  const canCustomBrand = workspace.entitlements.custom_branding;

  return (
    <div className="space-y-6" data-testid="saas-governance-panel">
      {/* 1. SUBSCRIPTION OVERVIEW & PLAN CATALOG */}
      <Card>
        <CardHeader className="flex flex-wrap items-start justify-between gap-3">
          <div>
            <CardTitle className="flex items-center gap-2 text-base font-semibold text-navy-900">
              <Layers className="h-4 w-4 text-primary" />
              Gói thuê bao &amp; Quyền lợi của {workspace.tenant_name}
            </CardTitle>
            <p className="mt-1 text-xs text-neutral-600">
              Chu kỳ hiện tại: {formatDateVi(sub.current_period_start)} –{" "}
              {formatDateVi(sub.current_period_end)} ·{" "}
              <span className="font-medium text-navy-900">
                {mapPlanCodeLabel(sub.plan_code)} ({mapBillingCycleLabel(sub.billing_cycle)})
              </span>
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <Badge variant={subBadge.variant}>{subBadge.label}</Badge>
            <Button
              type="button"
              size="sm"
              variant="outline"
              onClick={() => void loadWorkspace()}
            >
              <RefreshCw className="mr-1.5 h-3.5 w-3.5" />
              Làm mới
            </Button>
          </div>
        </CardHeader>
        <CardContent className="space-y-4">
          <div
            data-testid="saas-billing-truth-notice"
            className={cn(
              "flex items-start gap-2.5 rounded-xl border px-3.5 py-2.5 text-xs",
              sub.live_billing_verified
                ? "border-success-border bg-success-bg text-success-text"
                : "border-warning-border bg-warning-bg text-warning-text",
            )}
          >
            {sub.live_billing_verified ? (
              <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0" />
            ) : (
              <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" />
            )}
            <span>{sub.billing_truth_note_vi}</span>
          </div>

          <div className="grid grid-cols-1 gap-3 md:grid-cols-2 xl:grid-cols-4">
            {workspace.plans.map((plan) => {
              const isSelected = selectedPlan === plan.plan_code;
              const isActivePlan = sub.plan_code === plan.plan_code;
              return (
                <button
                  key={plan.plan_id}
                  type="button"
                  disabled={!canManage}
                  data-testid={`saas-plan-card-${plan.plan_code}`}
                  onClick={() => setSelectedPlan(plan.plan_code)}
                  className={cn(
                    "flex flex-col justify-between rounded-xl border p-4 text-left transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary disabled:cursor-default",
                    isSelected
                      ? "border-primary bg-primary/5 ring-1 ring-primary"
                      : "border-border bg-white hover:bg-surface-muted/60",
                  )}
                >
                  <div className="space-y-2">
                    <div className="flex items-center justify-between gap-2">
                      <span className="text-sm font-semibold text-navy-900">
                        {plan.plan_name_vi}
                      </span>
                      {isActivePlan ? (
                        <Badge variant="success">Đang dùng</Badge>
                      ) : null}
                    </div>
                    <p className="text-base font-bold text-primary tabular-nums">
                      {formatVndCurrencyVi(
                        selectedCycle === "YEARLY"
                          ? plan.yearly_price_vnd
                          : plan.monthly_price_vnd,
                      )}
                      <span className="text-xs font-normal text-neutral-500">
                        /{selectedCycle === "YEARLY" ? "năm" : "tháng"}
                      </span>
                    </p>
                    <p className="text-xs leading-relaxed text-neutral-600">
                      {plan.description_vi}
                    </p>
                  </div>

                  <div className="mt-3 space-y-1 border-t border-border pt-2.5 text-xs text-neutral-700">
                    <p>
                      Tối đa {formatNumberVi(plan.max_workspaces)} không gian ·{" "}
                      {formatNumberVi(plan.max_users)} thành viên
                    </p>
                    <p>
                      Thương hiệu riêng:{" "}
                      <strong className="text-navy-900">
                        {plan.entitlements.custom_branding ? "Có" : "Không"}
                      </strong>{" "}
                      · Lịch báo cáo:{" "}
                      <strong className="text-navy-900">
                        {plan.entitlements.scheduled_reports ? "Có" : "Không"}
                      </strong>
                    </p>
                    <p>
                      Mục tiêu sẵn sàng:{" "}
                      <strong className="tabular-nums">
                        {plan.sla_uptime_target_pct.toLocaleString("vi-VN", {
                          minimumFractionDigits: 2,
                          maximumFractionDigits: 2,
                        })}%
                      </strong>
                    </p>
                  </div>
                </button>
              );
            })}
          </div>

          {canManage ? (
            <form
              onSubmit={(e) => void handleSaveSubscription(e)}
              className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-border bg-surface-muted/50 px-4 py-3"
            >
              <div className="flex flex-wrap items-center gap-4 text-xs">
                <label className="flex items-center gap-2 font-medium text-navy-900">
                  <span>Chu kỳ:</span>
                  <div className="relative">
                    <select
                      aria-label="Chọn chu kỳ thanh toán"
                      value={selectedCycle}
                      onChange={(e) => setSelectedCycle(e.target.value as BillingCycle)}
                      className="h-8 appearance-none rounded-lg border border-border bg-white pl-2.5 pr-7 text-xs text-navy-900"
                    >
                      <option value="MONTHLY">Theo tháng</option>
                      <option value="YEARLY">Theo năm</option>
                    </select>
                    <ChevronDown
                      className="pointer-events-none absolute right-2 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-text-muted"
                      aria-hidden="true"
                    />
                  </div>
                </label>

                <label className="inline-flex items-center gap-2 text-neutral-700">
                  <input
                    type="checkbox"
                    checked={cancelAtEnd}
                    onChange={(e) => setCancelAtEnd(e.target.checked)}
                    className="h-4 w-4 rounded border-border text-primary"
                  />
                  <span>Ngừng gia hạn khi kết thúc chu kỳ hiện tại</span>
                </label>
              </div>

              <Button
                type="submit"
                size="sm"
                data-testid="saas-save-subscription-btn"
                disabled={busyAction === "subscription"}
              >
                {busyAction === "subscription" ? (
                  <Loader2 className="mr-1.5 h-4 w-4 animate-spin" />
                ) : null}
                Áp dụng gói {mapPlanCodeLabel(selectedPlan)}
              </Button>
            </form>
          ) : (
            <p className="text-xs text-neutral-500">
              Chỉ quản trị viên hệ thống mới có quyền thay đổi gói thuê bao hoặc cấu hình thanh toán.
            </p>
          )}
        </CardContent>
      </Card>

      {/* 2. METERED USAGE & VND INVOICING */}
      <Card>
        <CardHeader className="flex flex-wrap items-start justify-between gap-3">
          <div>
            <CardTitle className="flex items-center gap-2 text-base font-semibold text-navy-900">
              <Receipt className="h-4 w-4 text-secondary" />
              Định lượng sử dụng thật &amp; Bảng kê chi phí kỳ hiện tại
            </CardTitle>
            <p className="mt-1 text-xs text-neutral-600">
              Tổng hợp trực tiếp từ số lượng bản ghi phát sinh thực tế trong kỳ ({formatDateVi(workspace.usage_period_start)} – {formatDateVi(workspace.usage_period_end)}).
            </p>
          </div>
          <div className="text-right text-xs">
            <p className="text-neutral-500">Ước tính kỳ hiện tại</p>
            <p className="text-lg font-bold text-navy-900 tabular-nums" data-testid="saas-estimated-total-vnd">
              {formatVndCurrencyVi(workspace.estimated_total_vnd)}
            </p>
            <p className="text-[11px] text-neutral-500 tabular-nums">
              Gói cố định: {formatVndCurrencyVi(workspace.estimated_base_vnd)} · Vượt định mức:{" "}
              {formatVndCurrencyVi(workspace.estimated_usage_vnd)}
            </p>
          </div>
        </CardHeader>
        <CardContent className="space-y-5">
          <div className="overflow-x-auto">
            <table className="w-full min-w-[680px] border-collapse text-left text-xs">
              <thead>
                <tr className="border-b border-border text-neutral-500">
                  <th className="py-2 pr-3 font-medium">Chỉ tiêu sử dụng</th>
                  <th className="py-2 pr-3 text-right font-medium">Trong gói</th>
                  <th className="py-2 pr-3 text-right font-medium">Thực tế</th>
                  <th className="py-2 pr-3 text-right font-medium">Tính thêm</th>
                  <th className="py-2 pr-3 text-right font-medium">Đơn giá</th>
                  <th className="py-2 text-right font-medium">Thành tiền</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-border/70">
                {workspace.usage_lines.map((line) => (
                  <tr key={line.metric_code}>
                    <td className="py-2.5 pr-3">
                      <p className="font-medium text-navy-900">{line.metric_label_vi}</p>
                      <p className="text-[11px] text-neutral-500">{line.metering_source_note_vi}</p>
                    </td>
                    <td className="py-2.5 pr-3 text-right tabular-nums text-neutral-700">
                      {formatNumberVi(line.included_units)}
                    </td>
                    <td className="py-2.5 pr-3 text-right font-semibold tabular-nums text-navy-900">
                      {formatNumberVi(line.observed_units)}
                    </td>
                    <td className="py-2.5 pr-3 text-right tabular-nums text-neutral-700">
                      {formatNumberVi(line.billable_extra_units)}
                    </td>
                    <td className="py-2.5 pr-3 text-right tabular-nums text-neutral-700">
                      {formatVndCurrencyVi(line.unit_price_vnd)}
                    </td>
                    <td className="py-2.5 text-right font-semibold tabular-nums text-navy-900">
                      {formatVndCurrencyVi(line.amount_vnd)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          {canManage ? (
            <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-border bg-surface-muted/40 p-3">
              <input
                type="text"
                maxLength={240}
                value={invoiceNote}
                onChange={(e) => setInvoiceNote(e.target.value)}
                placeholder="Ghi chú kỳ lập bảng kê (không bắt buộc)"
                aria-label="Ghi chú kỳ lập bảng kê"
                className="h-9 min-w-[240px] flex-1 rounded-lg border border-border bg-white px-3 text-xs text-navy-900"
              />
              <Button
                type="button"
                size="sm"
                variant="primary"
                data-testid="saas-meter-invoice-btn"
                disabled={busyAction === "meter-invoice"}
                onClick={() => void handleMeterAndInvoice()}
              >
                {busyAction === "meter-invoice" ? (
                  <Loader2 className="mr-1.5 h-4 w-4 animate-spin" />
                ) : null}
                Chốt bảng kê chi phí kỳ hiện tại
              </Button>
            </div>
          ) : null}

          <div className="space-y-2">
            <h4 className="text-xs font-semibold text-navy-900">
              Danh sách bảng kê đã phát hành ({workspace.invoices.length})
            </h4>
            {workspace.invoices.length === 0 ? (
              <p className="rounded-xl border border-dashed border-border px-4 py-6 text-center text-xs text-neutral-500">
                Chưa có bảng kê chi phí nào được phát hành trong tổ chức hiện tại.
              </p>
            ) : (
              <div className="space-y-2">
                {workspace.invoices.map((inv) => {
                  const invBadge = mapInvoiceStatusBadge(inv.financial_status);
                  return (
                    <div
                      key={inv.invoice_id}
                      data-testid={`saas-invoice-row-${inv.invoice_number}`}
                      className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-border bg-white px-3.5 py-2.5 text-xs"
                    >
                      <div className="space-y-0.5">
                        <div className="flex flex-wrap items-center gap-2">
                          <span className="font-mono font-semibold text-navy-900">
                            {inv.invoice_number}
                          </span>
                          <Badge variant={invBadge.variant}>{invBadge.label}</Badge>
                          <span className="text-neutral-500">
                            {mapPlanCodeLabel(inv.plan_code)} ({mapBillingCycleLabel(inv.billing_cycle)})
                          </span>
                        </div>
                        <p className="text-[11px] text-neutral-500">
                          Phát hành: {formatDateTimeVi(inv.issued_at)}
                          {inv.provider_invoice_ref
                            ? ` · Mã đối chiếu thu hộ: ${inv.provider_invoice_ref}`
                            : ""}
                          {inv.notes_vi ? ` · ${inv.notes_vi}` : ""}
                        </p>
                      </div>

                      <div className="flex items-center gap-3">
                        <span className="text-sm font-bold text-navy-900 tabular-nums">
                          {formatVndCurrencyVi(inv.total_amount_vnd)}
                        </span>
                        <Button
                          type="button"
                          size="sm"
                          variant="outline"
                          disabled={busyAction === `export-${inv.invoice_id}`}
                          onClick={() =>
                            void handleExportInvoice(inv.invoice_id, inv.invoice_number)
                          }
                        >
                          <Download className="mr-1.5 h-3.5 w-3.5" />
                          Tải bảng kê
                        </Button>
                      </div>
                    </div>
                  );
                })}
              </div>
            )}
          </div>
        </CardContent>
      </Card>

      {/* 3. BILLING PROVIDER CONFIG & VERIFIED RECEIPT LOG */}
      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2 text-base font-semibold text-navy-900">
            <CreditCard className="h-4 w-4 text-primary" />
            Cổng thanh toán &amp; Đối soát xác nhận thu hộ
          </CardTitle>
          <p className="text-xs text-neutral-600">
            {workspace.billing_provider.honesty_disclosure_vi}
          </p>
        </CardHeader>
        <CardContent className="space-y-4">
          {canManage ? (
            <form
              onSubmit={(e) => void handleSaveProvider(e)}
              className="grid grid-cols-1 gap-3 rounded-xl border border-border bg-surface-muted/40 p-4 sm:grid-cols-2"
            >
              <label className="space-y-1 text-xs font-medium text-navy-900">
                <span>Nhà cung cấp cổng thanh toán</span>
                <div className="relative">
                  <select
                    aria-label="Nhà cung cấp cổng thanh toán"
                    value={providerCode}
                    onChange={(e) =>
                      setProviderCode(e.target.value as BillingProviderCode)
                    }
                    className="h-9 w-full appearance-none rounded-lg border border-border bg-white pl-2.5 pr-8 text-xs text-navy-900"
                  >
                    <option value="UNCONFIGURED">Chưa cấu hình (tắt thu tự động)</option>
                    <option value="VNPAY_SIGNED">Cổng thanh toán VNPay (ký xác thực)</option>
                    <option value="STRIPE_SIGNED">Cổng thanh toán Stripe (ký xác thực)</option>
                    <option value="CUSTOM_HMAC">Cổng thanh toán doanh nghiệp (ký riêng)</option>
                  </select>
                  <ChevronDown
                    className="pointer-events-none absolute right-2.5 top-1/2 h-4 w-4 -translate-y-1/2 text-text-muted"
                    aria-hidden="true"
                  />
                </div>
              </label>

              <label className="space-y-1 text-xs font-medium text-navy-900">
                <span>Trang cổng thanh toán ngoài (không bắt buộc)</span>
                <input
                  type="url"
                  maxLength={300}
                  value={checkoutUrl}
                  onChange={(e) => setCheckoutUrl(e.target.value)}
                  placeholder="https://pay.doanhnghiep.vn/checkout"
                  className="h-9 w-full rounded-lg border border-border bg-white px-3 text-xs text-navy-900"
                />
              </label>

              <label className="space-y-1 text-xs font-medium text-navy-900">
                <span>
                  Khóa bí mật ký xác thực{" "}
                  {workspace.billing_provider.secret_configured
                    ? `(đang lưu: ${workspace.billing_provider.webhook_secret_preview})`
                    : "(chưa cấu hình)"}
                </span>
                <input
                  type="password"
                  maxLength={256}
                  autoComplete="new-password"
                  value={signingSecretInput}
                  onChange={(e) => setSigningSecretInput(e.target.value)}
                  placeholder={
                    workspace.billing_provider.secret_configured
                      ? "Để trống để giữ nguyên khóa đã mã hóa"
                      : "Tối thiểu 16 ký tự"
                  }
                  className="h-9 w-full rounded-lg border border-border bg-white px-3 text-xs text-navy-900"
                />
              </label>

              <div className="flex flex-col justify-end gap-2 text-xs">
                <label className="inline-flex items-center gap-2 text-navy-900">
                  <input
                    type="checkbox"
                    disabled={providerCode === "UNCONFIGURED"}
                    checked={providerCode !== "UNCONFIGURED" && providerEnabled}
                    onChange={(e) => setProviderEnabled(e.target.checked)}
                    className="h-4 w-4 rounded border-border text-primary"
                  />
                  <span>Kích hoạt tiếp nhận xác nhận thanh toán có chữ ký</span>
                </label>

                <label className="inline-flex items-center gap-2 text-neutral-700">
                  <input
                    type="checkbox"
                    checked={liveModeDeclared}
                    onChange={(e) => setLiveModeDeclared(e.target.checked)}
                    className="h-4 w-4 rounded border-border text-primary"
                  />
                  <span>Đánh dấu dùng cho môi trường vận hành chính thức</span>
                </label>
              </div>

              <div className="sm:col-span-2 flex flex-wrap items-center justify-between gap-2 pt-1">
                <span className="text-[11px] text-neutral-600">
                  Trạng thái hiện tại: {mapBillingProviderLabel(workspace.billing_provider.provider_code)}
                </span>
                <Button
                  type="submit"
                  size="sm"
                  data-testid="saas-save-provider-btn"
                  disabled={busyAction === "billing-provider"}
                >
                  {busyAction === "billing-provider" ? (
                    <Loader2 className="mr-1.5 h-4 w-4 animate-spin" />
                  ) : null}
                  Lưu cấu hình cổng thanh toán
                </Button>
              </div>
            </form>
          ) : null}

          <div className="space-y-2">
            <h4 className="text-xs font-semibold text-navy-900">
              Nhật ký tiếp nhận thông báo từ cổng thu hộ ({workspace.webhook_events.length})
            </h4>
            {workspace.webhook_events.length === 0 ? (
              <p className="rounded-xl border border-dashed border-border px-4 py-5 text-center text-xs text-neutral-500">
                Chưa ghi nhận thông báo xác nhận thanh toán nào từ cổng thu hộ.
              </p>
            ) : (
              <div className="space-y-2">
                {workspace.webhook_events.map((ev) => (
                  <div
                    key={ev.event_log_id}
                    className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-border px-3 py-2 text-xs"
                  >
                    <div>
                      <p className="font-medium text-navy-900">{ev.summary_vi}</p>
                      <p
                        className="text-[11px] text-neutral-500 tabular-nums"
                        title={`Mã sự kiện đối soát: ${ev.provider_event_id}`}
                      >
                        Tiếp nhận lúc {formatDateTimeVi(ev.received_at)}
                      </p>
                    </div>
                    <Badge
                      variant={
                        ev.processing_status === "PROCESSED"
                          ? "success"
                          : ev.processing_status === "DUPLICATE_IGNORED"
                            ? "neutral"
                            : "danger"
                      }
                    >
                      {ev.processing_status === "PROCESSED"
                        ? "Đã xác nhận"
                        : ev.processing_status === "DUPLICATE_IGNORED"
                          ? "Bỏ qua trùng lặp"
                          : "Từ chối"}
                    </Badge>
                  </div>
                ))}
              </div>
            )}
          </div>
        </CardContent>
      </Card>

      {/* 4. WHITE-LABEL BRANDING, DOMAIN POLICY & SERVICE AVAILABILITY */}
      <div className="grid grid-cols-1 gap-6 xl:grid-cols-12">
        <Card className="xl:col-span-8">
          <CardHeader className="flex flex-wrap items-start justify-between gap-3">
            <div>
              <CardTitle className="flex items-center gap-2 text-base font-semibold text-navy-900">
                <Palette className="h-4 w-4 text-primary" />
                Thương hiệu hiển thị &amp; Tên miền riêng của tổ chức
              </CardTitle>
              <p className="mt-1 text-xs text-neutral-600">
                {workspace.brand_domain.domain_honesty_note_vi}
              </p>
            </div>
            <Badge variant={domBadge.variant}>{domBadge.label}</Badge>
          </CardHeader>
          <CardContent className="space-y-4">
            {!canCustomBrand ? (
              <div
                data-testid="saas-branding-locked-banner"
                className="flex items-start gap-2.5 rounded-xl border border-warning-border bg-warning-bg px-3.5 py-2.5 text-xs text-warning-text"
              >
                <Lock className="mt-0.5 h-4 w-4 shrink-0" />
                <span>
                  Gói {mapPlanCodeLabel(sub.plan_code)} chưa mở khóa tùy chỉnh thương hiệu riêng và tên miền tổ chức. Hãy chọn gói Chuyên nghiệp hoặc Doanh nghiệp ở phần trên để kích hoạt.
                </span>
              </div>
            ) : null}

            {/* Live Brand Strip Preview */}
            <div
              className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-border p-3 text-white"
              style={{ backgroundColor: accentHex }}
            >
              <div className="flex items-center gap-3">
                <span
                  className="inline-flex h-8 w-8 items-center justify-center rounded-lg text-xs font-bold text-white"
                  style={{ backgroundColor: primaryHex }}
                >
                  {brandDisplayName.trim().slice(0, 2).toUpperCase() || "RD"}
                </span>
                <div>
                  <p className="text-sm font-semibold">{brandDisplayName}</p>
                  <p className="text-[11px] opacity-85">{brandTaglineVi}</p>
                </div>
              </div>
              <span
                className="rounded-full px-2.5 py-0.5 text-[11px] font-semibold text-white"
                style={{ backgroundColor: secondaryHex }}
              >
                Xem trước tiêu đề tổ chức
              </span>
            </div>

            {canManage ? (
              <form onSubmit={(e) => void handleSaveBrandDomain(e)} className="space-y-3">
                <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                  <label className="space-y-1 text-xs font-medium text-navy-900">
                    <span>Tên thương hiệu hiển thị</span>
                    <input
                      type="text"
                      required
                      maxLength={120}
                      disabled={!canCustomBrand}
                      value={brandDisplayName}
                      onChange={(e) => setBrandDisplayName(e.target.value)}
                      data-testid="saas-brand-name-input"
                      className="h-9 w-full rounded-lg border border-border bg-white px-3 text-xs text-navy-900 disabled:bg-surface-muted"
                    />
                  </label>

                  <label className="space-y-1 text-xs font-medium text-navy-900">
                    <span>Khẩu hiệu ngắn gọn</span>
                    <input
                      type="text"
                      required
                      maxLength={160}
                      disabled={!canCustomBrand}
                      value={brandTaglineVi}
                      onChange={(e) => setBrandTaglineVi(e.target.value)}
                      className="h-9 w-full rounded-lg border border-border bg-white px-3 text-xs text-navy-900 disabled:bg-surface-muted"
                    />
                  </label>

                  <label className="space-y-1 text-xs font-medium text-navy-900">
                    <span>Màu chủ đạo</span>
                    <div className="flex items-center gap-2">
                      <input
                        type="color"
                        disabled={!canCustomBrand}
                        value={primaryHex}
                        onChange={(e) => setPrimaryHex(e.target.value.toUpperCase())}
                        className="h-9 w-12 cursor-pointer rounded border border-border bg-white p-0.5"
                      />
                      <input
                        type="text"
                        disabled={!canCustomBrand}
                        value={primaryHex}
                        onChange={(e) => setPrimaryHex(e.target.value.toUpperCase())}
                        className="h-9 flex-1 rounded-lg border border-border bg-white px-2.5 font-mono text-xs text-navy-900"
                      />
                    </div>
                  </label>

                  <label className="space-y-1 text-xs font-medium text-navy-900">
                    <span>Màu nhấn bổ trợ</span>
                    <div className="flex items-center gap-2">
                      <input
                        type="color"
                        disabled={!canCustomBrand}
                        value={secondaryHex}
                        onChange={(e) => setSecondaryHex(e.target.value.toUpperCase())}
                        className="h-9 w-12 cursor-pointer rounded border border-border bg-white p-0.5"
                      />
                      <input
                        type="text"
                        disabled={!canCustomBrand}
                        value={secondaryHex}
                        onChange={(e) => setSecondaryHex(e.target.value.toUpperCase())}
                        className="h-9 flex-1 rounded-lg border border-border bg-white px-2.5 font-mono text-xs text-navy-900"
                      />
                    </div>
                  </label>

                  <label className="space-y-1 text-xs font-medium text-navy-900">
                    <span>Liên kết biểu trưng (tùy chọn)</span>
                    <input
                      type="url"
                      maxLength={300}
                      disabled={!canCustomBrand}
                      value={logoUrlInput}
                      onChange={(e) => setLogoUrlInput(e.target.value)}
                      placeholder="https://cdn.doanhnghiep.vn/logo.png"
                      className="h-9 w-full rounded-lg border border-border bg-white px-3 text-xs text-navy-900 disabled:bg-surface-muted"
                    />
                  </label>

                  <label className="space-y-1 text-xs font-medium text-navy-900">
                    <span>Chú thích chân trang in báo cáo</span>
                    <input
                      type="text"
                      maxLength={200}
                      disabled={!canCustomBrand}
                      value={reportHeaderFooterVi}
                      onChange={(e) => setReportHeaderFooterVi(e.target.value)}
                      placeholder="Báo cáo quản trị nội bộ"
                      className="h-9 w-full rounded-lg border border-border bg-white px-3 text-xs text-navy-900 disabled:bg-surface-muted"
                    />
                  </label>

                  <label className="space-y-1 text-xs font-medium text-navy-900">
                    <span>Tên miền tùy chỉnh của tổ chức</span>
                    <input
                      type="text"
                      maxLength={160}
                      disabled={!canCustomBrand}
                      value={customDomainInput}
                      onChange={(e) => setCustomDomainInput(e.target.value)}
                      placeholder="phan-tich.congty.vn"
                      data-testid="saas-custom-domain-input"
                      className="h-9 w-full rounded-lg border border-border bg-white px-3 text-xs text-navy-900 disabled:bg-surface-muted"
                    />
                  </label>

                  <label className="space-y-1 text-xs font-medium text-navy-900">
                    <span>Chính sách chứng chỉ tên miền</span>
                    <div className="relative">
                      <select
                        aria-label="Chính sách chứng chỉ tên miền"
                        disabled={!canCustomBrand}
                        value={tlsPolicyMode}
                        onChange={(e) => setTlsPolicyMode(e.target.value as TlsPolicyMode)}
                        className="h-9 w-full appearance-none rounded-lg border border-border bg-white pl-2.5 pr-8 text-xs text-navy-900 disabled:bg-surface-muted"
                      >
                        <option value="MANAGED_TLS_REQUIRED">Yêu cầu chứng chỉ được quản lý</option>
                        <option value="LOCAL_DEV_HTTP">Môi trường thử nghiệm nội bộ</option>
                      </select>
                      <ChevronDown
                        className="pointer-events-none absolute right-2.5 top-1/2 h-4 w-4 -translate-y-1/2 text-text-muted"
                        aria-hidden="true"
                      />
                    </div>
                  </label>
                </div>

                <div className="flex flex-wrap items-center justify-between gap-3 pt-1">
                  <label className="inline-flex items-center gap-2 text-xs text-neutral-700">
                    <input
                      type="checkbox"
                      disabled={!canCustomBrand}
                      checked={enforceBrandReports}
                      onChange={(e) => setEnforceBrandReports(e.target.checked)}
                      className="h-4 w-4 rounded border-border text-primary"
                    />
                    <span>Hiển thị thương hiệu tổ chức trên trang in và đầu báo cáo</span>
                  </label>

                  <Button
                    type="submit"
                    size="sm"
                    data-testid="saas-save-branding-btn"
                    disabled={!canCustomBrand || busyAction === "branding"}
                  >
                    {busyAction === "branding" ? (
                      <Loader2 className="mr-1.5 h-4 w-4 animate-spin" />
                    ) : null}
                    Lưu thương hiệu &amp; tên miền
                  </Button>
                </div>
              </form>
            ) : null}

            {workspace.brand_domain.custom_domain && canCustomBrand ? (
              <div className="space-y-2 rounded-xl border border-border bg-surface-muted/40 p-3.5 text-xs">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <p className="flex items-center gap-1.5 font-semibold text-navy-900">
                    <Globe className="h-4 w-4 text-primary" />
                    Xác minh bản ghi tên miền: {workspace.brand_domain.custom_domain}
                  </p>
                  <Badge variant={workspace.brand_domain.tls_verified ? "success" : "warning"}>
                    {workspace.brand_domain.tls_verified
                      ? "Chứng chỉ bảo mật hoạt động"
                      : "Chứng chỉ bảo mật chưa cấp tự động cục bộ"}
                  </Badge>
                </div>
                {workspace.brand_domain.domain_verification_token ? (
                  <p className="text-neutral-700">
                    Giá trị bản ghi TXT cần khai báo:{" "}
                    <code className="rounded bg-white px-2 py-0.5 font-mono text-[11px] text-navy-900">
                      {workspace.brand_domain.domain_verification_token}
                    </code>
                  </p>
                ) : null}
                {canManage ? (
                  <div className="flex flex-wrap items-center gap-2 pt-1">
                    <input
                      type="text"
                      maxLength={180}
                      value={declaredTxtInput}
                      onChange={(e) => setDeclaredTxtInput(e.target.value)}
                      placeholder="Nhập chuỗi TXT đã khai báo để đối chiếu"
                      aria-label="Chuỗi xác minh bản ghi DNS TXT"
                      className="h-8 min-w-[220px] flex-1 rounded-lg border border-border bg-white px-2.5 font-mono text-xs text-navy-900"
                    />
                    <Button
                      type="button"
                      size="sm"
                      variant="outline"
                      data-testid="saas-verify-domain-btn"
                      disabled={busyAction === "verify-domain"}
                      onClick={() => void handleVerifyDomain()}
                    >
                      {busyAction === "verify-domain" ? (
                        <Loader2 className="mr-1.5 h-3.5 w-3.5 animate-spin" />
                      ) : (
                        <ShieldCheck className="mr-1.5 h-3.5 w-3.5" />
                      )}
                      Kiểm tra chính sách tên miền
                    </Button>
                  </div>
                ) : null}
              </div>
            ) : null}
          </CardContent>
        </Card>

        {/* TELEMETRY AVAILABILITY MONITOR */}
        <Card className="xl:col-span-4">
          <CardHeader>
            <CardTitle className="flex items-center gap-2 text-base font-semibold text-navy-900">
              <Activity className="h-4 w-4 text-secondary" />
              Mức độ sẵn sàng hệ thống
            </CardTitle>
            <p className="text-xs text-neutral-600">
              Đối chiếu ngưỡng cam kết của gói với số liệu đo lường vận hành thực tế.
            </p>
          </CardHeader>
          <CardContent className="space-y-4 text-xs">
            <div className="flex items-center justify-between gap-2">
              <span className="text-neutral-600">Trạng thái cam kết:</span>
              <Badge variant={slaBadge.variant}>{slaBadge.label}</Badge>
            </div>

            <div className="grid grid-cols-2 gap-3">
              <div className="rounded-xl border border-border bg-surface-muted/40 p-3">
                <p className="text-[11px] text-text-muted">Cam kết của gói</p>
                <p className="mt-1 text-base font-bold text-navy-900 tabular-nums">
                  {workspace.sla_monitoring.target_uptime_pct.toLocaleString("vi-VN", {
                    minimumFractionDigits: 2,
                    maximumFractionDigits: 2,
                  })}%
                </p>
              </div>
              <div className="rounded-xl border border-border bg-surface-muted/40 p-3">
                <p className="text-[11px] text-text-muted">Đo thực tế</p>
                <p className="mt-1 text-base font-bold text-navy-900 tabular-nums">
                  {workspace.sla_monitoring.observed_uptime_pct !== null
                    ? `${workspace.sla_monitoring.observed_uptime_pct.toLocaleString("vi-VN", {
                        minimumFractionDigits: 2,
                        maximumFractionDigits: 2,
                      })}%`
                    : "Chưa đủ dữ liệu"}
                </p>
              </div>
              <div className="rounded-xl border border-border bg-surface-muted/40 p-3">
                <p className="text-[11px] text-text-muted">Độ trễ mức 95% trung bình</p>
                <p className="mt-1 text-sm font-semibold text-navy-900 tabular-nums">
                  {workspace.sla_monitoring.avg_latency_p95_ms !== null
                    ? `${workspace.sla_monitoring.avg_latency_p95_ms.toLocaleString("vi-VN", {
                        minimumFractionDigits: 1,
                        maximumFractionDigits: 1,
                      })} ms`
                    : "—"}
                </p>
              </div>
              <div className="rounded-xl border border-border bg-surface-muted/40 p-3">
                <p className="text-[11px] text-neutral-500">Lượt ghi nhận</p>
                <p className="mt-1 text-sm font-semibold text-navy-900 tabular-nums">
                  {formatNumberVi(workspace.sla_monitoring.total_requests_observed)}
                </p>
              </div>
            </div>

            <p className="rounded-xl border border-border bg-white p-3 leading-relaxed text-neutral-600">
              {workspace.sla_monitoring.sla_note_vi}
            </p>
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
