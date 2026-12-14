"use client";

import {
  useCallback,
  useEffect,
  useMemo,
  useState,
  useSyncExternalStore,
} from "react";
import Link from "next/link";
import {
  Activity,
  AlertTriangle,
  ArrowRight,
  Bot,
  Building2,
  CalendarClock,
  CheckCircle2,
  ChevronDown,
  Info,
  Loader2,
  Lock,
  RefreshCw,
  Send,
  ShieldAlert,
  Sparkles,
  TrendingUp,
} from "lucide-react";
import {
  PolarAngleAxis,
  PolarGrid,
  PolarRadiusAxis,
  Radar,
  RadarChart,
  ResponsiveContainer,
  Tooltip,
} from "recharts";
import {
  clampScoreWidthPct,
  formatHealthScore,
  getHealthDataAvailabilityLabel,
  getHealthGradeMeta,
  HEALTH_WINDOW_OPTIONS,
  PILLAR_ORDER,
  PILLAR_SHORT_LABELS_VI,
} from "@/components/health/health-helpers";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import {
  fetchBusinessHealthOverview,
  postBusinessHealthAiDiagnosis,
} from "@/lib/api/client";
import {
  formatCurrency,
  formatDateTimeVi,
  formatDateVi,
} from "@/lib/formatters/retail";
import { formatUserFacingError } from "@/lib/plain-language";
import { cn } from "@/lib/utils";
import type {
  BusinessHealthAiDiagnosisResponse,
  BusinessHealthOverviewResponse,
  HealthWindowDays,
} from "@/types/health";

export interface BusinessHealthWorkspaceProps {
  initialLocationId?: string;
  initialWindowDays?: HealthWindowDays;
  canUseAi?: boolean;
  onLocationChange?: (locationId: string) => void;
}

function emptySubscribe(): () => void {
  return () => {};
}

function getDiagnosisBadgeMeta(result: BusinessHealthAiDiagnosisResponse): {
  label: string;
  variant: "success" | "warning" | "danger" | "neutral";
} {
  if (result.verification_status === "VERIFIED_GROUNDED") {
    return { label: "Số liệu khớp nguồn đối chiếu", variant: "success" };
  }
  if (result.verification_status === "NUMERIC_MISMATCH_BLOCKED") {
    return { label: "Đã chặn số liệu chưa khớp", variant: "danger" };
  }
  if (result.verification_status === "PARTIAL_UNVERIFIED") {
    return { label: "Nhận định định tính tham khảo", variant: "warning" };
  }
  return { label: "Chưa đủ dữ liệu kết luận", variant: "neutral" };
}

export function BusinessHealthWorkspace({
  initialLocationId = "",
  initialWindowDays = 30,
  canUseAi = false,
  onLocationChange,
}: BusinessHealthWorkspaceProps) {
  const isHydrated = useSyncExternalStore(
    emptySubscribe,
    () => true,
    () => false,
  );

  const [windowDays, setWindowDays] = useState<HealthWindowDays>(initialWindowDays);
  const [selectedLocationId, setSelectedLocationId] = useState<string>(initialLocationId);

  const [data, setData] = useState<BusinessHealthOverviewResponse | null>(null);
  const [loading, setLoading] = useState<boolean>(true);
  const [refreshing, setRefreshing] = useState<boolean>(false);
  const [errorMessage, setErrorMessage] = useState<string>("");

  const [aiLoading, setAiLoading] = useState<boolean>(false);
  const [aiError, setAiError] = useState<string>("");
  const [focusQuestion, setFocusQuestion] = useState<string>("");
  const [aiResult, setAiResult] = useState<BusinessHealthAiDiagnosisResponse | null>(null);
  const [aiScopeKey, setAiScopeKey] = useState<string>("");

  const [refreshTick, setRefreshTick] = useState<number>(0);

  const currentScopeKey = `${windowDays}|${selectedLocationId || "CHAIN"}`;

  useEffect(() => {
    const controller = new AbortController();
    let active = true;

    fetchBusinessHealthOverview(
      {
        window_days: windowDays,
        location_id: selectedLocationId || null,
      },
      controller.signal,
    )
      .then((res) => {
        if (!active) return;
        setData(res);
        setErrorMessage("");
      })
      .catch((err: unknown) => {
        if (!active || (err as { name?: string })?.name === "AbortError") {
          return;
        }
        setErrorMessage(
          formatUserFacingError(
            err,
            "Chưa tải được dữ liệu sức khỏe doanh nghiệp. Vui lòng thử lại.",
          ),
        );
      })
      .finally(() => {
        if (!active) return;
        setLoading(false);
        setRefreshing(false);
      });

    return () => {
      active = false;
      controller.abort();
    };
  }, [windowDays, selectedLocationId, refreshTick]);

  const handleManualRefresh = useCallback(() => {
    if (data !== null) {
      setRefreshing(true);
    } else {
      setLoading(true);
    }
    setErrorMessage("");
    setRefreshTick((prev) => prev + 1);
  }, [data]);

  const handleSelectLocation = (nextLocId: string) => {
    setRefreshing(data !== null);
    setSelectedLocationId(nextLocId);
    setAiError("");
    onLocationChange?.(nextLocId);
  };

  const handleSelectWindow = (nextWin: HealthWindowDays) => {
    setRefreshing(data !== null);
    setWindowDays(nextWin);
    setAiError("");
  };

  const handleRunAiDiagnosis = async (e?: React.FormEvent) => {
    if (e) {
      e.preventDefault();
    }
    if (!canUseAi || aiLoading) {
      return;
    }
    setAiLoading(true);
    setAiError("");
    try {
      const res = await postBusinessHealthAiDiagnosis({
        window_days: windowDays,
        location_id: selectedLocationId || null,
        focus_question: focusQuestion.trim() ? focusQuestion.trim() : null,
      });
      setAiResult(res);
      setAiScopeKey(currentScopeKey);
    } catch (err) {
      setAiError(
        formatUserFacingError(
          err,
          "Chưa thể thực hiện chẩn đoán sức khỏe bằng AI lúc này. Vui lòng thử lại sau.",
        ),
      );
    } finally {
      setAiLoading(false);
    }
  };

  const radarData = useMemo(() => {
    if (!data) return [];
    return data.pillars.map((p) => ({
      pillar: PILLAR_SHORT_LABELS_VI[p.pillar_key],
      fullLabel: p.label_vi,
      score: Number(p.score.toFixed(1)),
      weight: p.weight_pct,
    }));
  }, [data]);

  const isStaleAiResult =
    aiResult !== null && aiScopeKey !== "" && aiScopeKey !== currentScopeKey;

  if (loading && !data) {
    return (
      <div
        data-testid="business-health-workspace-loading"
        className="space-y-5"
        aria-label="Đang tải phân tích sức khỏe doanh nghiệp"
      >
        <Skeleton className="h-14 w-full rounded-xl" />
        <div className="grid grid-cols-1 gap-5 xl:grid-cols-12">
          <Skeleton className="h-80 rounded-xl xl:col-span-6" />
          <Skeleton className="h-80 rounded-xl xl:col-span-6" />
        </div>
        <div className="grid grid-cols-1 gap-4 md:grid-cols-2 xl:grid-cols-3">
          <Skeleton className="h-52 rounded-xl" />
          <Skeleton className="h-52 rounded-xl" />
          <Skeleton className="h-52 rounded-xl" />
        </div>
      </div>
    );
  }

  if (errorMessage && !data) {
    return (
      <Card
        data-testid="business-health-workspace-error"
        className="border-danger-border bg-danger-bg/70"
      >
        <CardContent className="flex flex-col items-start justify-between gap-3 p-5 sm:flex-row sm:items-center">
          <div className="flex items-start gap-2.5 text-sm text-danger-text">
            <AlertTriangle className="mt-0.5 h-5 w-5 shrink-0" aria-hidden="true" />
            <div>
              <p className="font-semibold">
                Không thể tải điểm sức khỏe doanh nghiệp
              </p>
              <p className="mt-0.5 text-xs">{errorMessage}</p>
            </div>
          </div>
          <Button
            type="button"
            variant="outline"
            size="sm"
            onClick={handleManualRefresh}
          >
            <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />
            <span>Thử tải lại</span>
          </Button>
        </CardContent>
      </Card>
    );
  }

  if (!data) {
    return null;
  }

  const gradeMeta = getHealthGradeMeta(data.health_grade);
  const canSwitchBranch = data.location_access_mode === "ALL_LOCATIONS";
  const periodText = data.effective_period
    ? `${formatDateVi(data.effective_period.start_date)} – ${formatDateVi(data.effective_period.end_date)}`
    : formatDateVi(data.as_of_date);
  const diagBadge = aiResult ? getDiagnosisBadgeMeta(aiResult) : null;

  return (
    <div
      data-testid="business-health-workspace"
      className={cn("space-y-6", refreshing && "opacity-75 transition-opacity")}
    >
      {/* Top Scope & Window Control Bar */}
      <Card className="border-border bg-surface shadow-xs">
        <CardContent className="flex flex-col gap-3 p-4 lg:flex-row lg:items-center lg:justify-between">
          <div className="flex flex-wrap items-center gap-3">
            <div className="flex items-center gap-2">
              <Building2 className="h-4 w-4 text-primary" aria-hidden="true" />
              {canSwitchBranch ? (
                <label className="flex items-center gap-2 text-xs font-medium text-text-secondary">
                  <span>Phạm vi đánh giá:</span>
                  <select
                    aria-label="Chọn phạm vi đánh giá sức khỏe"
                    data-testid="health-scope-select"
                    value={selectedLocationId}
                    onChange={(e) => handleSelectLocation(e.target.value)}
                    className="h-9 rounded-lg border border-border bg-surface px-2.5 text-xs font-medium text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                  >
                    <option value="">Toàn bộ chuỗi chi nhánh</option>
                    {data.available_branches.map((b) => (
                      <option key={b.location_id} value={b.location_id}>
                        {b.location_name}
                      </option>
                    ))}
                  </select>
                </label>
              ) : (
                <Badge
                  variant="default"
                  data-testid="health-locked-branch-badge"
                  className="gap-1.5 py-1"
                >
                  <Lock className="h-3 w-3" aria-hidden="true" />
                  <span>{data.scope_label_vi}</span>
                </Badge>
              )}
            </div>

            {canSwitchBranch && selectedLocationId ? (
              <Button
                type="button"
                variant="outline"
                size="sm"
                onClick={() => handleSelectLocation("")}
                className="h-8 text-xs"
              >
                Quay lại Toàn chuỗi
              </Button>
            ) : null}
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <div
              role="group"
              aria-label="Chọn cửa sổ phân tích sức khỏe"
              className="inline-flex rounded-lg border border-border bg-neutral/70 p-0.5"
            >
              {HEALTH_WINDOW_OPTIONS.map((opt) => (
                <button
                  key={opt.value}
                  type="button"
                  data-testid={`health-window-btn-${opt.value}`}
                  onClick={() => handleSelectWindow(opt.value)}
                  className={cn(
                    "cursor-pointer rounded-md px-3 py-1.5 text-xs font-medium transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary",
                    windowDays === opt.value
                      ? "bg-primary text-on-primary shadow-xs"
                      : "text-text-secondary hover:text-on-surface",
                  )}
                >
                  {opt.labelVi}
                </button>
              ))}
            </div>

            <Button
              type="button"
              variant="outline"
              size="sm"
              onClick={handleManualRefresh}
              disabled={refreshing}
              className="h-9 text-xs"
            >
              <RefreshCw
                className={cn("h-3.5 w-3.5", refreshing && "animate-spin")}
                aria-hidden="true"
              />
              <span>Làm mới</span>
            </Button>
          </div>
        </CardContent>
      </Card>

      {errorMessage ? (
        <div
          role="alert"
          className="rounded-xl border border-danger-border bg-danger-bg px-4 py-3 text-xs font-medium text-danger-text"
        >
          {errorMessage}
        </div>
      ) : null}

      {/* Top 2-Column Overview: Score + Radar Chart | Red Flags + Strengths */}
      <div className="grid grid-cols-1 gap-6 xl:grid-cols-12">
        {/* Left: Overall Score & 6-Pillar Radar Chart */}
        <Card className="border-border bg-surface shadow-xs xl:col-span-6">
          <CardHeader className="pb-3">
            <div className="flex flex-wrap items-start justify-between gap-3">
              <div>
                <CardTitle className="flex items-center gap-2 text-base font-semibold text-on-surface">
                  <Activity className="h-4 w-4 text-primary" aria-hidden="true" />
                  <span>Điểm sức khỏe tổng thể ({data.scope_label_vi})</span>
                </CardTitle>
                <CardDescription className="mt-1 text-xs">
                  Kỳ đối chiếu: {periodText} · Công thức minh bạch 6 trụ cột (
                  {data.formula_version})
                </CardDescription>
              </div>
              <Badge
                variant={gradeMeta.badgeVariant}
                data-testid="health-overall-grade"
                className="px-2.5 py-1 text-xs font-semibold"
              >
                {data.health_grade_label_vi}
              </Badge>
            </div>
          </CardHeader>
          <CardContent className="space-y-4">
            <div
              className={cn(
                "flex flex-col gap-3 rounded-xl border p-4 sm:flex-row sm:items-center sm:justify-between",
                gradeMeta.ringClass,
              )}
            >
              <div className="flex items-baseline gap-2 tabular-nums">
                <span
                  data-testid="health-overall-score"
                  className={cn(
                    "text-4xl font-bold tracking-tight",
                    gradeMeta.scoreTextClass,
                  )}
                >
                  {formatHealthScore(data.overall_score)}
                </span>
                <span className="whitespace-nowrap text-sm font-medium text-text-secondary">
                  / 100 điểm
                </span>
              </div>
              <p className="max-w-md text-xs leading-relaxed text-on-surface">
                {data.summary_vi}
              </p>
            </div>

            {/* 6-Pillar Recharts RadarChart */}
            <div
              data-testid="health-radar-chart"
              className="h-72 w-full rounded-xl border border-border/70 bg-neutral/35 p-2"
            >
              {isHydrated ? (
                <ResponsiveContainer width="100%" height="100%">
                  <RadarChart
                    cx="50%"
                    cy="50%"
                    outerRadius="72%"
                    data={radarData}
                  >
                    <PolarGrid stroke="#DCE5EF" />
                    <PolarAngleAxis
                      dataKey="pillar"
                      tick={{ fill: "#132238", fontSize: 12, fontWeight: 500 }}
                    />
                    <PolarRadiusAxis
                      angle={30}
                      domain={[0, 100]}
                      tick={{ fill: "#526177", fontSize: 10 }}
                      tickCount={5}
                    />
                    <Radar
                      name="Điểm trụ cột"
                      dataKey="score"
                      stroke="#2457D6"
                      strokeWidth={2}
                      fill="#2457D6"
                      fillOpacity={0.22}
                    />
                    <Tooltip
                      formatter={(value) => [`${Number(value).toFixed(1)} / 100 điểm`, "Điểm sức khỏe"]}
                      contentStyle={{
                        borderRadius: "10px",
                        borderColor: "#DCE5EF",
                        fontSize: "12px",
                      }}
                    />
                  </RadarChart>
                </ResponsiveContainer>
              ) : (
                <div className="flex h-full items-center justify-center text-xs text-text-muted">
                  Đang dựng biểu đồ radar 6 trụ cột...
                </div>
              )}
            </div>

            {/* Accessible data table fallback for RadarChart */}
            <details className="rounded-lg border border-border/70 bg-surface px-3 py-2 text-xs">
              <summary className="cursor-pointer font-medium text-text-secondary hover:text-on-surface">
                Xem bảng số liệu thay thế cho biểu đồ 6 trụ cột
              </summary>
              <div className="mt-2 overflow-x-auto">
                <table className="w-full text-left text-xs">
                  <thead>
                    <tr className="border-b border-border text-text-muted">
                      <th className="py-1.5 pr-3 font-medium">Trụ cột</th>
                      <th className="py-1.5 pr-3 font-medium">Trọng số</th>
                      <th className="py-1.5 pr-3 font-medium">Điểm</th>
                      <th className="py-1.5 font-medium">Trạng thái</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-border/60">
                    {data.pillars.map((p) => (
                      <tr key={p.pillar_key}>
                        <td className="py-1.5 pr-3 font-medium text-on-surface">
                          {p.label_vi}
                        </td>
                        <td className="py-1.5 pr-3 tabular-nums text-text-secondary">
                          {p.weight_pct}%
                        </td>
                        <td className="py-1.5 pr-3 font-semibold tabular-nums text-on-surface">
                          {formatHealthScore(p.score)}/100
                        </td>
                        <td className="py-1.5 text-text-secondary">
                          {p.status_label_vi}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </details>
          </CardContent>
        </Card>

        {/* Right: Red Flags & Strengths */}
        <div className="flex flex-col gap-5 xl:col-span-6">
          <Card className="border-border bg-surface shadow-xs">
            <CardHeader className="pb-3">
              <div className="flex items-center justify-between gap-2">
                <CardTitle className="flex items-center gap-2 text-sm font-semibold text-on-surface">
                  <ShieldAlert
                    className="h-4 w-4 text-danger-text"
                    aria-hidden="true"
                  />
                  <span>Tín hiệu rủi ro ưu tiên</span>
                </CardTitle>
                <Badge
                  variant={data.red_flags.length > 0 ? "warning" : "success"}
                >
                  {data.red_flags.length} tín hiệu
                </Badge>
              </div>
              <CardDescription className="text-xs">
                Các điểm nghẽn có thể ảnh hưởng doanh thu, biên lợi nhuận hoặc độ sẵn hàng
              </CardDescription>
            </CardHeader>
            <CardContent className="space-y-2.5">
              {data.red_flags.length === 0 ? (
                <div className="flex items-center gap-2.5 rounded-xl border border-success-border bg-success-bg/70 p-3.5 text-xs text-success-text">
                  <CheckCircle2 className="h-4 w-4 shrink-0" aria-hidden="true" />
                  <span>
                    Không phát hiện tín hiệu rủi ro nghiêm trọng trong cửa sổ{" "}
                    {data.window_days} ngày hiện tại.
                  </span>
                </div>
              ) : (
                data.red_flags.map((rf) => (
                  <div
                    key={rf.flag_id}
                    data-testid={`health-red-flag-${rf.flag_id}`}
                    className={cn(
                      "flex flex-col gap-2 rounded-xl border p-3 sm:flex-row sm:items-center sm:justify-between",
                      rf.severity === "HIGH"
                        ? "border-danger-border bg-danger-bg/55"
                        : "border-warning-border bg-warning-bg/60",
                    )}
                  >
                    <div className="min-w-0 space-y-1">
                      <div className="flex flex-wrap items-center gap-1.5">
                        <Badge
                          variant={rf.severity === "HIGH" ? "danger" : "warning"}
                        >
                          {rf.severity === "HIGH" ? "Ưu tiên cao" : "Cần theo dõi"}
                        </Badge>
                        <span className="text-xs font-semibold text-on-surface">
                          {rf.title_vi}
                        </span>
                      </div>
                      <p className="text-xs text-text-secondary">
                        {rf.evidence_vi}
                      </p>
                    </div>
                    <Link
                      href={rf.action_href}
                      className="inline-flex h-8 shrink-0 items-center gap-1.5 rounded-lg border border-border bg-surface px-3 text-xs font-medium text-on-surface transition-colors hover:border-border-strong hover:bg-neutral focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                    >
                      <span>{rf.action_label_vi}</span>
                      <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
                    </Link>
                  </div>
                ))
              )}
            </CardContent>
          </Card>

          <Card className="border-border bg-surface shadow-xs">
            <CardHeader className="pb-3">
              <CardTitle className="flex items-center gap-2 text-sm font-semibold text-on-surface">
                <TrendingUp className="h-4 w-4 text-secondary" aria-hidden="true" />
                <span>Điểm mạnh nền tảng</span>
              </CardTitle>
              <CardDescription className="text-xs">
                Các trụ cột đang vận hành vững chắc hỗ trợ tăng trưởng bền vững
              </CardDescription>
            </CardHeader>
            <CardContent className="space-y-2">
              {data.strengths.map((st, idx) => (
                <div
                  key={`${st.pillar_key}-${idx}`}
                  className="flex items-start gap-2.5 rounded-lg border border-success-border/70 bg-success-bg/45 px-3 py-2.5 text-xs"
                >
                  <CheckCircle2
                    className="mt-0.5 h-4 w-4 shrink-0 text-success-text"
                    aria-hidden="true"
                  />
                  <div>
                    <p className="font-semibold text-on-surface">{st.title_vi}</p>
                    <p className="mt-0.5 text-text-secondary">{st.evidence_vi}</p>
                  </div>
                </div>
              ))}
            </CardContent>
          </Card>
        </div>
      </div>

      {/* Middle: 6 Pillar Detail Cards */}
      <section aria-label="Chi tiết 6 trụ cột sức khỏe doanh nghiệp" className="space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <h2 className="text-base font-semibold text-on-surface">
              Chi tiết 6 trụ cột sức khỏe bán lẻ
            </h2>
            <p className="text-xs text-text-secondary">
              Tổng trọng số 100% · Tự động tái chuẩn hóa minh bạch khi chỉ số tùy chọn chưa có dữ liệu
            </p>
          </div>
          {data.cost_visibility === "RESTRICTED" ? (
            <Badge variant="neutral">
              Chi tiết giá vốn & biên lãi được ẩn theo quyền tài khoản
            </Badge>
          ) : null}
        </div>

        <div
          data-testid="health-pillars-grid"
          className="grid grid-cols-1 gap-4 md:grid-cols-2 xl:grid-cols-3"
        >
          {data.pillars.map((pillar) => {
            const pMeta = getHealthGradeMeta(pillar.status);
            return (
              <Card
                key={pillar.pillar_key}
                data-testid={`health-pillar-card-${pillar.pillar_key}`}
                className="flex flex-col justify-between border-border bg-surface shadow-xs"
              >
                <CardHeader className="space-y-2 pb-3">
                  <div className="flex items-start justify-between gap-2">
                    <div className="min-w-0">
                      <CardTitle className="text-sm font-semibold text-on-surface">
                        {pillar.label_vi}
                      </CardTitle>
                      <p className="mt-0.5 text-[11px] text-text-muted">
                        Trọng số {pillar.weight_pct}% ·{" "}
                        {getHealthDataAvailabilityLabel(pillar.data_availability)}
                      </p>
                    </div>
                    <Badge variant={pMeta.badgeVariant}>
                      {pillar.status_label_vi}
                    </Badge>
                  </div>

                  <div className="space-y-1.5">
                    <div className="flex items-baseline justify-between tabular-nums">
                      <span
                        className={cn(
                          "text-2xl font-bold",
                          pMeta.scoreTextClass,
                        )}
                      >
                        {formatHealthScore(pillar.score)}
                      </span>
                      <span className="text-xs text-text-muted">/ 100 điểm</span>
                    </div>
                    <div className="h-2 w-full overflow-hidden rounded-full bg-surface-subtle">
                      <div
                        className={cn("h-full rounded-full transition-all", pMeta.barClass)}
                        style={{ width: `${clampScoreWidthPct(pillar.score)}%` }}
                      />
                    </div>
                  </div>
                </CardHeader>

                <CardContent className="flex flex-1 flex-col justify-between space-y-3 pt-0">
                  <div className="space-y-2.5">
                    <p className="text-xs leading-relaxed text-text-secondary">
                      {pillar.summary_vi}
                    </p>
                    <div className="divide-y divide-border/70 rounded-lg border border-border/70 bg-neutral/40">
                      {pillar.metrics.map((m) => (
                        <div
                          key={m.key}
                          className="flex items-start justify-between gap-2 px-2.5 py-2 text-xs"
                        >
                          <div className="min-w-0">
                            <p className="font-medium text-on-surface">
                              {m.label_vi}
                            </p>
                            <p className="text-[11px] text-text-muted">
                              {m.benchmark_vi}
                            </p>
                          </div>
                          <span className="shrink-0 text-right font-semibold text-on-surface tabular-nums">
                            {m.formatted_value}
                          </span>
                        </div>
                      ))}
                    </div>
                  </div>

                  <details className="rounded-lg border border-border/70 bg-surface px-2.5 py-1.5 text-[11px] text-text-secondary">
                    <summary className="flex cursor-pointer items-center gap-1 font-medium text-text-secondary hover:text-on-surface">
                      <Info className="h-3.5 w-3.5 shrink-0 text-primary" aria-hidden="true" />
                      <span>Công thức chấm điểm minh bạch</span>
                    </summary>
                    <p className="mt-1.5 leading-relaxed">
                      {pillar.formula_note_vi}
                    </p>
                  </details>
                </CardContent>
              </Card>
            );
          })}
        </div>
      </section>

      {/* Branch Health Scorecard */}
      {data.branch_scorecard.length > 0 ? (
        <Card
          data-testid="branch-health-scorecard"
          className="border-border bg-surface shadow-xs"
        >
          <CardHeader className="pb-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div>
                <CardTitle className="flex items-center gap-2 text-base font-semibold text-on-surface">
                  <Building2 className="h-4 w-4 text-primary" aria-hidden="true" />
                  <span>Bảng chấm điểm sức khỏe các chi nhánh</span>
                </CardTitle>
                <CardDescription className="mt-0.5 text-xs">
                  {canSwitchBranch && data.scope_mode === "ALL_BRANCHES"
                    ? "Nhấn vào tên chi nhánh để lọc chi tiết 6 trụ cột và chạy chẩn đoán riêng cho chi nhánh đó."
                    : "Tổng hợp điểm sức khỏe 6 trụ cột trong phạm vi chi nhánh đang xem."}
                </CardDescription>
              </div>
              <Badge variant="neutral">
                {data.branch_scorecard.length} chi nhánh
              </Badge>
            </div>
          </CardHeader>
          <CardContent className="p-0">
            <div className="overflow-x-auto">
              <table className="w-full min-w-[820px] text-left text-xs">
                <thead>
                  <tr className="border-y border-border bg-neutral/60 text-text-secondary">
                    <th className="px-4 py-2.5 font-semibold">Chi nhánh</th>
                    <th className="px-3 py-2.5 font-semibold">Điểm tổng</th>
                    <th className="px-3 py-2.5 text-right font-semibold">
                      Doanh thu kỳ
                    </th>
                    {data.cost_visibility === "VISIBLE" ? (
                      <th className="px-3 py-2.5 text-right font-semibold">
                        Biên lãi
                      </th>
                    ) : null}
                    {PILLAR_ORDER.map((pk) => (
                      <th
                        key={pk}
                        className="px-2.5 py-2.5 text-right font-semibold"
                      >
                        {PILLAR_SHORT_LABELS_VI[pk]}
                      </th>
                    ))}
                    <th className="px-3 py-2.5 font-semibold">
                      Trụ cột yếu nhất
                    </th>
                    <th className="px-3 py-2.5 text-right font-semibold">
                      Rủi ro
                    </th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-border/70">
                  {data.branch_scorecard.map((b) => {
                    const bMeta = getHealthGradeMeta(b.health_grade);
                    const isSelected = selectedLocationId === b.location_id;
                    return (
                      <tr
                        key={b.location_id}
                        data-testid={`scorecard-row-${b.location_id}`}
                        className={cn(
                          "transition-colors hover:bg-primary-soft/35",
                          isSelected && "bg-primary-soft/50",
                        )}
                      >
                        <td className="px-4 py-3">
                          {canSwitchBranch ? (
                            <button
                              type="button"
                              onClick={() => handleSelectLocation(b.location_id)}
                              className="cursor-pointer text-left font-semibold text-primary hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary rounded"
                            >
                              {b.location_name}
                            </button>
                          ) : (
                            <span className="font-semibold text-on-surface">
                              {b.location_name}
                            </span>
                          )}
                          <p className="text-[11px] text-text-muted">
                            {b.location_code}
                          </p>
                        </td>
                        <td className="px-3 py-3">
                          <div className="flex items-center gap-2">
                            <span
                              className={cn(
                                "font-bold tabular-nums",
                                bMeta.scoreTextClass,
                              )}
                            >
                              {formatHealthScore(b.overall_score)}
                            </span>
                            <Badge variant={bMeta.badgeVariant}>
                              {b.health_grade_label_vi}
                            </Badge>
                          </div>
                        </td>
                        <td className="px-3 py-3 text-right font-medium text-on-surface tabular-nums">
                          {formatCurrency(b.revenue, "VND")}
                        </td>
                        {data.cost_visibility === "VISIBLE" ? (
                          <td className="px-3 py-3 text-right font-medium text-on-surface tabular-nums">
                            {b.gross_margin_pct !== null
                              ? `${b.gross_margin_pct.toFixed(2)}%`
                              : "—"}
                          </td>
                        ) : null}
                        {PILLAR_ORDER.map((pk) => {
                          const pVal = b.pillar_scores[pk] ?? 0;
                          return (
                            <td
                              key={pk}
                              className={cn(
                                "px-2.5 py-3 text-right tabular-nums",
                                pk === b.weakest_pillar_key
                                  ? "font-bold text-danger-text"
                                  : "text-on-surface",
                              )}
                            >
                              {formatHealthScore(pVal)}
                            </td>
                          );
                        })}
                        <td className="px-3 py-3 text-text-secondary">
                          <span className="font-medium text-on-surface">
                            {b.weakest_pillar_label_vi}
                          </span>{" "}
                          <span className="tabular-nums text-text-muted">
                            ({formatHealthScore(b.weakest_pillar_score)})
                          </span>
                        </td>
                        <td className="px-3 py-3 text-right">
                          <Badge
                            variant={b.red_flags_count > 0 ? "warning" : "success"}
                          >
                            {b.red_flags_count}
                          </Badge>
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          </CardContent>
        </Card>
      ) : null}

      {/* Bottom: On-Demand AI Business Health Diagnosis Panel */}
      <Card
        id="ai-diagnosis"
        data-testid="health-ai-diagnosis-panel"
        className="border-primary/25 bg-surface shadow-xs"
      >
        <CardHeader className="space-y-3 border-b border-border/70 pb-4">
          <div className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
            <div className="flex items-start gap-2.5">
              <div className="rounded-lg bg-primary-soft p-2 text-primary">
                <Bot className="h-5 w-5" aria-hidden="true" />
              </div>
              <div>
                <CardTitle className="text-base font-semibold text-on-surface">
                  AI Chẩn Đoán Sức Khỏe Doanh Nghiệp
                </CardTitle>
                <CardDescription className="mt-0.5 text-xs">
                  Chỉ kích hoạt khi bạn bấm nút chẩn đoán; phân tích trực tiếp 6 trụ cột, bảng điểm chi nhánh và đề xuất kế hoạch hành động 7 ngày – 30 ngày có đối chiếu dẫn chứng.
                </CardDescription>
              </div>
            </div>

            {canUseAi ? (
              <Button
                type="button"
                variant="primary"
                size="md"
                data-testid="run-health-ai-diagnosis-btn"
                onClick={() => void handleRunAiDiagnosis()}
                disabled={aiLoading}
                className="shrink-0"
              >
                {aiLoading ? (
                  <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
                ) : (
                  <Sparkles className="h-4 w-4" aria-hidden="true" />
                )}
                <span>
                  {aiLoading
                    ? "Đang chẩn đoán sức khỏe..."
                    : "Chạy chẩn đoán sức khỏe bằng AI"}
                </span>
              </Button>
            ) : null}
          </div>

          {canUseAi ? (
            <form
              onSubmit={(e) => void handleRunAiDiagnosis(e)}
              className="flex flex-col gap-2 sm:flex-row"
            >
              <input
                type="text"
                value={focusQuestion}
                onChange={(e) => setFocusQuestion(e.target.value)}
                maxLength={350}
                placeholder="Câu hỏi trọng tâm tùy chọn (ví dụ: Vì sao chi nhánh yếu nhất bị tụt điểm và cần làm gì trước?)"
                aria-label="Câu hỏi trọng tâm cho AI chẩn đoán sức khỏe"
                className="h-9 flex-1 rounded-lg border border-border bg-surface px-3 text-xs text-on-surface placeholder:text-text-muted focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
              />
              <Button
                type="submit"
                variant="outline"
                size="sm"
                disabled={aiLoading}
                className="h-9 shrink-0 text-xs"
              >
                <Send className="h-3.5 w-3.5" aria-hidden="true" />
                <span>Chẩn đoán theo câu hỏi</span>
              </Button>
            </form>
          ) : (
            <div className="rounded-lg border border-border bg-neutral/60 px-3.5 py-2.5 text-xs text-text-secondary">
              Tài khoản hiện tại có quyền theo dõi điểm sức khỏe định lượng 6 trụ cột; tính năng chẩn đoán AI yêu cầu quyền sử dụng Trợ lý AI.
            </div>
          )}
        </CardHeader>

        <CardContent className="space-y-4 pt-4">
          {aiError ? (
            <div
              role="alert"
              className="rounded-xl border border-danger-border bg-danger-bg px-4 py-3 text-xs font-medium text-danger-text"
            >
              {aiError}
            </div>
          ) : null}

          {aiLoading ? (
            <div className="space-y-3 py-2" aria-label="AI đang tổng hợp chẩn đoán">
              <Skeleton className="h-16 w-full rounded-xl" />
              <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
                <Skeleton className="h-28 rounded-xl" />
                <Skeleton className="h-28 rounded-xl" />
              </div>
            </div>
          ) : null}

          {!aiLoading && !aiResult ? (
            <div className="rounded-xl border border-dashed border-border-strong bg-neutral/40 px-5 py-6 text-center text-xs text-text-secondary">
              <Sparkles
                className="mx-auto h-6 w-6 text-primary/80"
                aria-hidden="true"
              />
              <p className="mt-2 font-medium text-on-surface">
                Sẵn sàng chẩn đoán sức khỏe cho phạm vi: {data.scope_label_vi} (
                {data.window_days} ngày)
              </p>
              <p className="mt-1">
                Nhấn nút &ldquo;Chạy chẩn đoán sức khỏe bằng AI&rdquo; ở góc trên để AI tổng hợp nguyên nhân gốc rễ, so sánh chi nhánh và lộ trình hành động 7 ngày – 30 ngày.
              </p>
            </div>
          ) : null}

          {!aiLoading && aiResult ? (
            <div
              data-testid="health-ai-diagnosis-result"
              className="space-y-4"
            >
              {isStaleAiResult ? (
                <div className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-warning-border bg-warning-bg px-3.5 py-2 text-xs text-warning-text">
                  <span>
                    Bạn vừa thay đổi chi nhánh hoặc cửa sổ thời gian. Hãy chạy lại chẩn đoán để khớp với bộ lọc mới.
                  </span>
                  <Button
                    type="button"
                    variant="outline"
                    size="sm"
                    onClick={() => void handleRunAiDiagnosis()}
                    className="h-7 bg-surface text-xs"
                  >
                    Cập nhật chẩn đoán
                  </Button>
                </div>
              ) : null}

              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="flex flex-wrap items-center gap-2">
                  {diagBadge ? (
                    <Badge
                      variant={diagBadge.variant}
                      data-testid="health-ai-verification-badge"
                    >
                      {diagBadge.label}
                    </Badge>
                  ) : null}
                  {aiResult.cached ? (
                    <Badge variant="neutral">Đọc từ bộ nhớ đệm khớp phiên</Badge>
                  ) : null}
                </div>
                <span className="text-[11px] text-text-muted tabular-nums">
                  Tạo lúc {formatDateTimeVi(aiResult.generated_at)}
                </span>
              </div>

              {/* Executive Diagnosis */}
              <div className="rounded-xl border border-primary/20 bg-primary-soft/45 p-4">
                <p className="text-xs font-semibold uppercase tracking-wide text-primary">
                  Chẩn đoán tổng thể
                </p>
                <p
                  data-testid="health-ai-executive-diagnosis"
                  className="mt-1.5 text-sm leading-relaxed text-on-surface"
                >
                  {aiResult.executive_diagnosis_vi}
                </p>
              </div>

              {/* Root Causes & Branch Comparison */}
              <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
                {aiResult.root_causes.length > 0 ? (
                  <div className="rounded-xl border border-border bg-neutral/35 p-4">
                    <h3 className="flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wide text-danger-text">
                      <AlertTriangle className="h-3.5 w-3.5" aria-hidden="true" />
                      <span>Nguyên nhân gốc rễ</span>
                    </h3>
                    <ul className="mt-2.5 space-y-2 text-xs leading-relaxed text-on-surface">
                      {aiResult.root_causes.map((item, idx) => (
                        <li key={idx} className="flex items-start gap-2">
                          <span className="mt-1.5 h-1.5 w-1.5 shrink-0 rounded-full bg-danger-text" />
                          <span>{item}</span>
                        </li>
                      ))}
                    </ul>
                  </div>
                ) : null}

                {aiResult.branch_comparison_notes.length > 0 ? (
                  <div className="rounded-xl border border-border bg-neutral/35 p-4">
                    <h3 className="flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wide text-primary">
                      <Building2 className="h-3.5 w-3.5" aria-hidden="true" />
                      <span>So sánh sức khỏe chi nhánh</span>
                    </h3>
                    <ul className="mt-2.5 space-y-2 text-xs leading-relaxed text-on-surface">
                      {aiResult.branch_comparison_notes.map((item, idx) => (
                        <li key={idx} className="flex items-start gap-2">
                          <span className="mt-1.5 h-1.5 w-1.5 shrink-0 rounded-full bg-primary" />
                          <span>{item}</span>
                        </li>
                      ))}
                    </ul>
                  </div>
                ) : null}
              </div>

              {/* 7-day & 30-day Action Plans */}
              <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
                {aiResult.action_plan_7d.length > 0 ? (
                  <div className="rounded-xl border border-secondary/25 bg-secondary-soft/45 p-4">
                    <h3 className="flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wide text-secondary">
                      <CalendarClock className="h-3.5 w-3.5" aria-hidden="true" />
                      <span>Kế hoạch ưu tiên 7 ngày</span>
                    </h3>
                    <ul className="mt-2.5 space-y-2 text-xs leading-relaxed text-on-surface">
                      {aiResult.action_plan_7d.map((item, idx) => (
                        <li key={idx} className="flex items-start gap-2">
                          <CheckCircle2
                            className="mt-0.5 h-3.5 w-3.5 shrink-0 text-secondary"
                            aria-hidden="true"
                          />
                          <span>{item}</span>
                        </li>
                      ))}
                    </ul>
                  </div>
                ) : null}

                {aiResult.action_plan_30d.length > 0 ? (
                  <div className="rounded-xl border border-border bg-surface p-4">
                    <h3 className="flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wide text-on-surface">
                      <TrendingUp className="h-3.5 w-3.5 text-primary" aria-hidden="true" />
                      <span>Kế hoạch củng cố 30 ngày</span>
                    </h3>
                    <ul className="mt-2.5 space-y-2 text-xs leading-relaxed text-on-surface">
                      {aiResult.action_plan_30d.map((item, idx) => (
                        <li key={idx} className="flex items-start gap-2">
                          <CheckCircle2
                            className="mt-0.5 h-3.5 w-3.5 shrink-0 text-primary"
                            aria-hidden="true"
                          />
                          <span>{item}</span>
                        </li>
                      ))}
                    </ul>
                  </div>
                ) : null}
              </div>

              {/* Grounded Citations */}
              {aiResult.citations.length > 0 ? (
                <details className="rounded-xl border border-border bg-neutral/40 px-3.5 py-2.5 text-xs">
                  <summary className="flex cursor-pointer items-center justify-between font-medium text-on-surface">
                    <span>
                      Nguồn số liệu đối chiếu ({aiResult.citations.length} trích dẫn)
                    </span>
                    <ChevronDown className="h-4 w-4 text-text-muted" aria-hidden="true" />
                  </summary>
                  <div className="mt-2.5 grid grid-cols-1 gap-2 sm:grid-cols-2">
                    {aiResult.citations.map((c) => (
                      <div
                        key={c.cite_id}
                        className="rounded-lg border border-border/70 bg-surface px-2.5 py-2 text-[11px]"
                      >
                        <div className="flex items-center justify-between gap-2">
                          <Badge variant="default">[{c.cite_id}]</Badge>
                          <span className="truncate font-semibold text-on-surface">
                            {c.label_vi}
                          </span>
                        </div>
                        <p className="mt-1 font-medium text-primary tabular-nums">
                          {c.formatted_value}
                        </p>
                      </div>
                    ))}
                  </div>
                </details>
              ) : null}

              <p className="text-[11px] leading-relaxed text-text-muted">
                {aiResult.verification_summary_vi} · {aiResult.disclaimer}
              </p>
            </div>
          ) : null}
        </CardContent>
      </Card>
    </div>
  );
}
