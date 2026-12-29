"use client";

import { useCallback, useEffect, useState } from "react";
import {
  AlertCircle,
  Ban,
  CheckCircle2,
  Eye,
  Layers,
  Loader2,
  Pin,
  Plus,
  RefreshCw,
  Search,
  Sparkles,
  Trash2,
} from "lucide-react";
import { useRealtimeDomains } from "@/lib/realtime/system-pulse-client";
import { adminFetch, type AdminOverviewData } from "./api";
import { formatVnd } from "./labels";

interface AdminRecRuleItem {
  rule_id: string;
  rule_type: "BOOST_PAIR" | "BLOCK_PAIR";
  status: "ACTIVE" | "DISABLED";
  reason_note: string | null;
  anchor_product_id: string;
  anchor_sku: string;
  anchor_product_code: string | null;
  anchor_product_name: string;
  anchor_sub_type: string;
  anchor_need_group_vi: string;
  target_product_id: string;
  target_sku: string;
  target_product_code: string | null;
  target_product_name: string;
  target_sub_type: string;
  target_need_group_vi: string;
  created_at: string | null;
  updated_at: string | null;
}

interface AdminRecRulesResponse {
  items: AdminRecRuleItem[];
  total: number;
  active_boost_count: number;
  active_block_count: number;
}

interface PreviewRecCard {
  product_id: string;
  product_code?: string | null;
  sku: string;
  slug: string;
  product_name: string;
  category: string | null;
  selling_price_vnd: number;
  total_sellable_qty: number;
  recommendation_reason_vi: string;
  recommendation_source: string;
}

interface PreviewRecResponse {
  anchor_sku: string;
  anchor_slug: string;
  anchor_product_name: string;
  anchor_sub_type: string;
  anchor_need_group_vi: string;
  complementary_items: PreviewRecCard[];
  similar_items: PreviewRecCard[];
  engine_version: string;
}

const SAMPLE_ANCHORS: { label: string; ref: string }[] = [
  { label: "Kem đánh răng P/S", ref: "DA22-P-0089" },
  { label: "Dầu gội Dove", ref: "DA22-P-0485" },
  { label: "Mì Ý De Cecco", ref: "DA22-P-0541" },
  { label: "Tã quần Bobby", ref: "DA22-P-0337" },
];

const SOURCE_LABELS_VI: Record<string, string> = {
  MERCHANDISING_PIN: "Ghim thủ công",
  HYBRID_CO_PURCHASE: "Đồng mua & Công dụng",
  NEED_STATE_COMPLEMENT: "Đồ thị công dụng",
  SIMILAR_SUBTYPE: "Cùng công dụng",
  POPULAR_FALLBACK: "Phổ biến",
};

export function RecommendationsPanel({ overview }: { overview: AdminOverviewData }) {
  const canManage = overview.capabilities.can_manage_chain;

  const [rulesData, setRulesData] = useState<AdminRecRulesResponse | null>(null);
  const [rulesLoading, setRulesLoading] = useState(true);
  const [rulesError, setRulesError] = useState<string | null>(null);

  const [previewRef, setPreviewRef] = useState("DA22-P-0089");
  const [preview, setPreview] = useState<PreviewRecResponse | null>(null);
  const [previewLoading, setPreviewLoading] = useState(false);
  const [previewError, setPreviewError] = useState<string | null>(null);

  const [anchorInput, setAnchorInput] = useState("");
  const [targetInput, setTargetInput] = useState("");
  const [ruleType, setRuleType] = useState<"BOOST_PAIR" | "BLOCK_PAIR">("BOOST_PAIR");
  const [reasonNote, setReasonNote] = useState("");
  const [saving, setSaving] = useState(false);
  const [actionMessage, setActionMessage] = useState<string | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);
  const [busyRuleId, setBusyRuleId] = useState<string | null>(null);

  const loadRules = useCallback(async (options?: { silent?: boolean }) => {
    if (!options?.silent) {
      setRulesLoading(true);
      setRulesError(null);
    }
    try {
      const data = await adminFetch<AdminRecRulesResponse>(
        "/api/v1/commerce/admin/recommendations/rules",
      );
      setRulesData(data);
    } catch (e) {
      if (!options?.silent) {
        setRulesError(
          e instanceof Error ? e.message : "Không thể tải danh sách quy tắc gợi ý.",
        );
      }
    } finally {
      if (!options?.silent) {
        setRulesLoading(false);
      }
    }
  }, []);

  const runPreview = useCallback(
    async (refValue: string, options?: { silent?: boolean }) => {
      const cleaned = refValue.trim();
      if (!cleaned) return;
      if (!options?.silent) {
        setPreviewLoading(true);
        setPreviewError(null);
      }
      try {
        const data = await adminFetch<PreviewRecResponse>(
          `/api/v1/commerce/admin/recommendations/preview?product_ref=${encodeURIComponent(cleaned)}&cross_sell_limit=8&similar_limit=6`,
        );
        setPreview(data);
      } catch (e) {
        if (!options?.silent) {
          setPreview(null);
          setPreviewError(
            e instanceof Error
              ? e.message
              : "Không tìm thấy sản phẩm để xem trước gợi ý.",
          );
        }
      } finally {
        if (!options?.silent) {
          setPreviewLoading(false);
        }
      }
    },
    [],
  );

  useRealtimeDomains(
    ["cms_storefront", "products_pricing", "inventory"],
    useCallback(() => {
      if (saving || busyRuleId) return;
      void loadRules({ silent: true });
      if (previewRef.trim()) {
        void runPreview(previewRef, { silent: true });
      }
    }, [busyRuleId, loadRules, previewRef, runPreview, saving]),
  );

  useEffect(() => {
    let active = true;
    adminFetch<AdminRecRulesResponse>("/api/v1/commerce/admin/recommendations/rules")
      .then((data) => {
        if (!active) return;
        setRulesData(data);
        setRulesError(null);
      })
      .catch((e) => {
        if (!active) return;
        setRulesError(e instanceof Error ? e.message : "Không thể tải danh sách quy tắc gợi ý.");
      })
      .finally(() => {
        if (active) setRulesLoading(false);
      });

    adminFetch<PreviewRecResponse>(
      `/api/v1/commerce/admin/recommendations/preview?product_ref=${encodeURIComponent("DA22-P-0089")}&cross_sell_limit=8&similar_limit=6`,
    )
      .then((data) => {
        if (!active) return;
        setPreview(data);
        setPreviewError(null);
      })
      .catch((e) => {
        if (!active) return;
        setPreview(null);
        setPreviewError(e instanceof Error ? e.message : "Không tìm thấy sản phẩm để xem trước gợi ý.");
      })
      .finally(() => {
        if (active) setPreviewLoading(false);
      });

    return () => {
      active = false;
    };
  }, []);

  const handleCreateRule = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!canManage) return;
    setActionError(null);
    setActionMessage(null);
    if (!anchorInput.trim() || !targetInput.trim()) {
      setActionError("Vui lòng nhập đầy đủ mã sản phẩm gốc và sản phẩm đích.");
      return;
    }
    setSaving(true);
    try {
      await adminFetch<AdminRecRuleItem>("/api/v1/commerce/admin/recommendations/rules", {
        method: "POST",
        body: JSON.stringify({
          anchor_product_ref: anchorInput.trim(),
          target_product_ref: targetInput.trim(),
          rule_type: ruleType,
          reason_note: reasonNote.trim() || null,
        }),
      });
      setActionMessage("Đã lưu quy tắc gợi ý mua kèm và cập nhật tức thì lên trang bán hàng.");
      setAnchorInput("");
      setTargetInput("");
      setReasonNote("");
      await loadRules();
      if (previewRef.trim()) {
        await runPreview(previewRef);
      }
    } catch (err) {
      setActionError(err instanceof Error ? err.message : "Không thể lưu quy tắc gợi ý.");
    } finally {
      setSaving(false);
    }
  };

  const handleToggleRule = async (rule: AdminRecRuleItem) => {
    if (!canManage || busyRuleId) return;
    setBusyRuleId(rule.rule_id);
    setActionError(null);
    try {
      const nextStatus = rule.status === "ACTIVE" ? "DISABLED" : "ACTIVE";
      await adminFetch<AdminRecRuleItem>(
        `/api/v1/commerce/admin/recommendations/rules/${encodeURIComponent(rule.rule_id)}`,
        {
          method: "PATCH",
          body: JSON.stringify({ status: nextStatus }),
        },
      );
      await loadRules();
      if (previewRef.trim()) await runPreview(previewRef);
    } catch (err) {
      setActionError(err instanceof Error ? err.message : "Không thể đổi trạng thái quy tắc.");
    } finally {
      setBusyRuleId(null);
    }
  };

  const handleDeleteRule = async (ruleId: string) => {
    if (!canManage || busyRuleId) return;
    setBusyRuleId(ruleId);
    setActionError(null);
    try {
      await adminFetch<{ deleted: boolean }>(
        `/api/v1/commerce/admin/recommendations/rules/${encodeURIComponent(ruleId)}`,
        { method: "DELETE" },
      );
      await loadRules();
      if (previewRef.trim()) await runPreview(previewRef);
    } catch (err) {
      setActionError(err instanceof Error ? err.message : "Không thể xóa quy tắc.");
    } finally {
      setBusyRuleId(null);
    }
  };

  return (
    <div className="space-y-5">
      {/* KPI summary */}
      <div className="grid gap-3 sm:grid-cols-3">
        <div className="rounded-2xl border border-[#E3EDE7] bg-white p-4">
          <p className="text-xs font-medium text-[#64748B]">Cơ chế gợi ý trên cửa hàng</p>
          <p className="mt-1 text-base font-extrabold text-[#0E2419]">Lai 3 tầng (Công dụng + Giỏ hàng + Quy tắc)</p>
          <p className="mt-0.5 text-[11px] text-[#15803D]">Tách biệt rõ Thường mua kèm &amp; Sản phẩm tương tự</p>
        </div>
        <div className="rounded-2xl border border-[#E3EDE7] bg-white p-4">
          <p className="text-xs font-medium text-[#64748B]">Cặp đang ghim ưu tiên</p>
          <p className="mt-1 text-2xl font-extrabold tabular-nums text-[#15803D]">
            {rulesData?.active_boost_count ?? 0}
          </p>
          <p className="mt-0.5 text-[11px] text-[#64748B]">Đẩy lên đầu kệ &ldquo;Thường mua kèm&rdquo;</p>
        </div>
        <div className="rounded-2xl border border-[#E3EDE7] bg-white p-4">
          <p className="text-xs font-medium text-[#64748B]">Cặp đang chặn ghép</p>
          <p className="mt-1 text-2xl font-extrabold tabular-nums text-[#B91C1C]">
            {rulesData?.active_block_count ?? 0}
          </p>
          <p className="mt-0.5 text-[11px] text-[#64748B]">Kèm rào chắn tự động đồ uống có cồn 18+</p>
        </div>
      </div>

      {/* Live Preview Tool */}
      <section className="rounded-2xl border border-[#E3EDE7] bg-white p-5">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h2 className="flex items-center gap-2 text-sm font-extrabold text-[#0E2419]">
              <Eye className="h-4 w-4 text-[#15803D]" aria-hidden="true" />
              Kiểm tra trực tiếp gợi ý hiển thị cho khách hàng
            </h2>
            <p className="mt-0.5 text-xs text-[#64748B]">
              Nhập mã sản phẩm (ví dụ DA22-P-0089, SP0001) hoặc đường dẫn trang sản phẩm để xem đúng danh sách đang phục vụ trên cửa hàng.
            </p>
          </div>
          <div className="flex flex-wrap gap-1.5">
            {SAMPLE_ANCHORS.map((sample) => (
              <button
                key={sample.ref}
                type="button"
                onClick={() => {
                  setPreviewRef(sample.ref);
                  void runPreview(sample.ref);
                }}
                className={`rounded-full border px-2.5 py-1 text-[11px] font-semibold transition ${
                  previewRef === sample.ref
                    ? "border-[#15803D] bg-[#E9F7EE] text-[#15803D]"
                    : "border-[#DCECE2] bg-[#F7FAF8] text-[#475569] hover:border-[#15803D]"
                }`}
              >
                {sample.label}
              </button>
            ))}
          </div>
        </div>

        <form
          onSubmit={(e) => {
            e.preventDefault();
            void runPreview(previewRef);
          }}
          className="mt-3 flex flex-wrap gap-2"
        >
          <div className="relative min-w-[240px] flex-1">
            <Search
              className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-[#64748B]"
              aria-hidden="true"
            />
            <input
              type="text"
              value={previewRef}
              onChange={(e) => setPreviewRef(e.target.value)}
              placeholder="Nhập mã sản phẩm hoặc đường dẫn…"
              className="h-10 w-full rounded-xl border border-[#CBD5E1] bg-white pl-9 pr-3 text-xs text-[#0E2419] focus:border-[#15803D] focus:outline-none"
            />
          </div>
          <button
            type="submit"
            disabled={previewLoading}
            className="inline-flex h-10 items-center gap-1.5 rounded-xl bg-[#15803D] px-4 text-xs font-bold text-white hover:bg-[#126B32] disabled:opacity-60"
          >
            {previewLoading ? (
              <Loader2 className="h-3.5 w-3.5 animate-spin" aria-hidden="true" />
            ) : (
              <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />
            )}
            Xem trước
          </button>
        </form>

        {previewError ? (
          <div className="mt-3 flex items-center gap-2 rounded-xl border border-[#FECACA] bg-[#FEF2F2] px-3 py-2 text-xs text-[#B91C1C]">
            <AlertCircle className="h-4 w-4 shrink-0" aria-hidden="true" />
            {previewError}
          </div>
        ) : null}

        {preview ? (
          <div className="mt-4 space-y-4">
            <div className="rounded-xl border border-[#DCECE2] bg-[#F4FAF6] px-3.5 py-2.5 text-xs">
              <span className="font-bold text-[#0E2419]">{preview.anchor_product_name}</span>{" "}
              <span className="font-mono text-[11px] text-[#64748B]">({preview.anchor_sku})</span> · Nhóm công dụng:{" "}
              <strong className="text-[#15803D]">{preview.anchor_need_group_vi}</strong>
            </div>

            <div className="grid gap-4 lg:grid-cols-2">
              <div className="rounded-xl border border-[#CBEAD6] bg-[#FAFEFB] p-3.5">
                <h3 className="flex items-center gap-1.5 text-xs font-extrabold text-[#0B5329]">
                  <Sparkles className="h-3.5 w-3.5 text-[#15803D]" aria-hidden="true" />
                  Thường mua kèm ({preview.complementary_items.length})
                </h3>
                {preview.complementary_items.length === 0 ? (
                  <p className="mt-2 text-xs text-[#64748B]">Chưa có sản phẩm mua kèm phù hợp còn hàng.</p>
                ) : (
                  <ul className="mt-2.5 space-y-2">
                    {preview.complementary_items.map((item) => (
                      <li
                        key={item.product_id}
                        className="flex items-start justify-between gap-2 rounded-lg border border-[#E3EDE7] bg-white px-2.5 py-2 text-xs"
                      >
                        <div className="min-w-0">
                          <p className="truncate font-semibold text-[#0E2419]">{item.product_name}</p>
                          <p className="mt-0.5 text-[11px] text-[#15803D]">{item.recommendation_reason_vi}</p>
                          <p className="mt-0.5 text-[10.5px] text-[#64748B]">
                            {item.product_code || item.sku} ·{" "}
                            {SOURCE_LABELS_VI[item.recommendation_source] ?? item.recommendation_source}
                          </p>
                        </div>
                        <span className="shrink-0 font-bold tabular-nums text-[#0B5329]">
                          {formatVnd(item.selling_price_vnd)}
                        </span>
                      </li>
                    ))}
                  </ul>
                )}
              </div>

              <div className="rounded-xl border border-[#E3EDE7] bg-[#F8FAFC] p-3.5">
                <h3 className="flex items-center gap-1.5 text-xs font-extrabold text-[#0E2419]">
                  <Layers className="h-3.5 w-3.5 text-[#15803D]" aria-hidden="true" />
                  Sản phẩm tương tự để so sánh ({preview.similar_items.length})
                </h3>
                {preview.similar_items.length === 0 ? (
                  <p className="mt-2 text-xs text-[#64748B]">Chưa có sản phẩm cùng công dụng khác đang còn hàng.</p>
                ) : (
                  <ul className="mt-2.5 space-y-2">
                    {preview.similar_items.map((item) => (
                      <li
                        key={item.product_id}
                        className="flex items-start justify-between gap-2 rounded-lg border border-[#E3EDE7] bg-white px-2.5 py-2 text-xs"
                      >
                        <div className="min-w-0">
                          <p className="truncate font-semibold text-[#0E2419]">{item.product_name}</p>
                          <p className="mt-0.5 text-[10.5px] text-[#64748B]">{item.product_code || item.sku}</p>
                        </div>
                        <span className="shrink-0 font-bold tabular-nums text-[#0E2419]">
                          {formatVnd(item.selling_price_vnd)}
                        </span>
                      </li>
                    ))}
                  </ul>
                )}
              </div>
            </div>
          </div>
        ) : null}
      </section>

      {/* Merchandising Override Rules */}
      <section className="rounded-2xl border border-[#E3EDE7] bg-white p-5">
        <h2 className="text-sm font-extrabold text-[#0E2419]">
          Quy tắc ghim ưu tiên &amp; chặn cặp sản phẩm
        </h2>
        <p className="mt-0.5 text-xs text-[#64748B]">
          Dùng để ghim cặp sản phẩm khuyến mãi hoặc mua theo bộ lên đầu kệ gợi ý hoặc loại trừ một cặp không mong muốn.
        </p>

        {canManage ? (
          <form onSubmit={handleCreateRule} className="mt-4 grid gap-2.5 rounded-xl border border-[#E3EDE7] bg-[#F7FAF8] p-3.5 md:grid-cols-12">
            <input
              type="text"
              value={anchorInput}
              onChange={(e) => setAnchorInput(e.target.value)}
              placeholder="Mã SP gốc (vd: DA22-P-0089)"
              className="h-9 rounded-lg border border-[#CBD5E1] bg-white px-3 text-xs text-[#0E2419] md:col-span-3"
            />
            <input
              type="text"
              value={targetInput}
              onChange={(e) => setTargetInput(e.target.value)}
              placeholder="Mã SP gợi ý (vd: DA22-P-0090)"
              className="h-9 rounded-lg border border-[#CBD5E1] bg-white px-3 text-xs text-[#0E2419] md:col-span-3"
            />
            <select
              aria-label="Loại quy tắc"
              value={ruleType}
              onChange={(e) => setRuleType(e.target.value as "BOOST_PAIR" | "BLOCK_PAIR")}
              className="h-9 rounded-lg border border-[#CBD5E1] bg-white px-2.5 text-xs font-semibold text-[#0E2419] md:col-span-2"
            >
              <option value="BOOST_PAIR">Ghim ưu tiên</option>
              <option value="BLOCK_PAIR">Chặn ghép cặp</option>
            </select>
            <input
              type="text"
              value={reasonNote}
              onChange={(e) => setReasonNote(e.target.value)}
              placeholder="Nhãn hiển thị cho khách (tuỳ chọn)"
              className="h-9 rounded-lg border border-[#CBD5E1] bg-white px-3 text-xs text-[#0E2419] md:col-span-3"
            />
            <button
              type="submit"
              disabled={saving}
              className="inline-flex h-9 items-center justify-center gap-1 rounded-lg bg-[#15803D] px-3 text-xs font-bold text-white hover:bg-[#126B32] disabled:opacity-60 md:col-span-1"
            >
              {saving ? <Loader2 className="h-3.5 w-3.5 animate-spin" aria-hidden="true" /> : <Plus className="h-3.5 w-3.5" aria-hidden="true" />}
              Lưu
            </button>
          </form>
        ) : null}

        {actionMessage ? (
          <div className="mt-3 flex items-center gap-2 rounded-xl border border-[#B7E4C7] bg-[#E9F7EE] px-3 py-2 text-xs font-medium text-[#15803D]">
            <CheckCircle2 className="h-4 w-4 shrink-0" aria-hidden="true" />
            {actionMessage}
          </div>
        ) : null}
        {actionError ? (
          <div className="mt-3 flex items-center gap-2 rounded-xl border border-[#FECACA] bg-[#FEF2F2] px-3 py-2 text-xs font-medium text-[#B91C1C]">
            <AlertCircle className="h-4 w-4 shrink-0" aria-hidden="true" />
            {actionError}
          </div>
        ) : null}

        {rulesLoading ? (
          <div className="mt-4 flex items-center gap-2 py-6 text-xs text-[#64748B]">
            <Loader2 className="h-4 w-4 animate-spin text-[#15803D]" aria-hidden="true" />
            Đang tải danh sách quy tắc…
          </div>
        ) : rulesError ? (
          <div className="mt-4 rounded-xl border border-[#FECACA] bg-[#FEF2F2] p-3 text-xs text-[#B91C1C]">
            {rulesError}
          </div>
        ) : !rulesData || rulesData.items.length === 0 ? (
          <p className="mt-4 rounded-xl border border-dashed border-[#CBD5E1] p-6 text-center text-xs text-[#64748B]">
            Chưa có quy tắc thủ công nào. Hệ thống đang vận hành tự động theo Đồ thị công dụng &amp; Dữ liệu đồng mua thực tế.
          </p>
        ) : (
          <div className="mt-4 overflow-x-auto">
            <table className="w-full min-w-[680px] border-collapse text-left text-xs">
              <thead>
                <tr className="border-b border-[#E3EDE7] text-[11px] font-bold text-[#64748B]">
                  <th className="py-2 pr-3">Loại</th>
                  <th className="py-2 pr-3">Sản phẩm gốc</th>
                  <th className="py-2 pr-3">Sản phẩm đích</th>
                  <th className="py-2 pr-3">Nhãn / Lý do</th>
                  <th className="py-2 pr-3">Trạng thái</th>
                  {canManage ? <th className="py-2 text-right">Thao tác</th> : null}
                </tr>
              </thead>
              <tbody className="divide-y divide-[#EEF5F0]">
                {rulesData.items.map((rule) => (
                  <tr key={rule.rule_id}>
                    <td className="py-2.5 pr-3">
                      <span
                        className={`inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-[11px] font-bold ${
                          rule.rule_type === "BOOST_PAIR"
                            ? "bg-[#E9F7EE] text-[#15803D]"
                            : "bg-[#FEF2F2] text-[#B91C1C]"
                        }`}
                      >
                        {rule.rule_type === "BOOST_PAIR" ? (
                          <Pin className="h-3 w-3" aria-hidden="true" />
                        ) : (
                          <Ban className="h-3 w-3" aria-hidden="true" />
                        )}
                        {rule.rule_type === "BOOST_PAIR" ? "Ghim" : "Chặn"}
                      </span>
                    </td>
                    <td className="py-2.5 pr-3">
                      <p className="font-semibold text-[#0E2419]">{rule.anchor_product_name}</p>
                      <p className="font-mono text-[10.5px] text-[#64748B]">{rule.anchor_product_code || rule.anchor_sku}</p>
                    </td>
                    <td className="py-2.5 pr-3">
                      <p className="font-semibold text-[#0E2419]">{rule.target_product_name}</p>
                      <p className="font-mono text-[10.5px] text-[#64748B]">{rule.target_product_code || rule.target_sku}</p>
                    </td>
                    <td className="py-2.5 pr-3 text-[#475569]">{rule.reason_note || "—"}</td>
                    <td className="py-2.5 pr-3">
                      <span
                        className={`rounded-full px-2 py-0.5 text-[11px] font-semibold ${
                          rule.status === "ACTIVE"
                            ? "bg-[#DCFCE7] text-[#15803D]"
                            : "bg-[#F1F5F9] text-[#64748B]"
                        }`}
                      >
                        {rule.status === "ACTIVE" ? "Đang áp dụng" : "Tạm tắt"}
                      </span>
                    </td>
                    {canManage ? (
                      <td className="py-2.5 text-right">
                        <div className="inline-flex items-center gap-1.5">
                          <button
                            type="button"
                            disabled={busyRuleId === rule.rule_id}
                            onClick={() => void handleToggleRule(rule)}
                            className="rounded-lg border border-[#CBD5E1] px-2.5 py-1 text-[11px] font-semibold text-[#334155] hover:border-[#15803D] hover:text-[#15803D]"
                          >
                            {rule.status === "ACTIVE" ? "Tắt" : "Bật"}
                          </button>
                          <button
                            type="button"
                            aria-label="Xóa quy tắc"
                            disabled={busyRuleId === rule.rule_id}
                            onClick={() => void handleDeleteRule(rule.rule_id)}
                            className="rounded-lg p-1.5 text-[#64748B] hover:bg-[#FEF2F2] hover:text-[#B91C1C]"
                          >
                            <Trash2 className="h-3.5 w-3.5" aria-hidden="true" />
                          </button>
                        </div>
                      </td>
                    ) : null}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </div>
  );
}
