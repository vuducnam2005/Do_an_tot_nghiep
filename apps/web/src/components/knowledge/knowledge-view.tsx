"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import {
  AlertTriangle,
  BookOpen,
  CheckCircle2,
  ChevronDown,
  ClipboardCheck,
  Clock,
  ExternalLink,
  FilePlus2,
  FileText,
  History,
  Lock,
  Plus,
  RefreshCw,
  Search,
  ShieldAlert,
  ShieldCheck,
  Sparkles,
  Trash2,
} from "lucide-react";
import {
  buildAssistantDeepLinkHref,
  getKnowledgeTrustBadgeInfo,
} from "@/components/assistant/assistant-helpers";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import {
  ApiClientError,
  createKnowledgeDocument,
  deleteKnowledgeDocument,
  fetchKnowledgeDocumentDetail,
  fetchKnowledgeWorkspace,
  fetchOrgLocations,
  publishKnowledgeDocumentVersion,
  purgeExpiredKnowledgeDocuments,
  searchKnowledgeDocuments,
  triggerKnowledgeEvalRun,
  updateKnowledgeDocumentGovernance,
} from "@/lib/api/client";
import { formatDateTimeVi, formatNumberVi } from "@/lib/formatters/retail";
import { formatUserFacingError } from "@/lib/plain-language";
import { cn } from "@/lib/utils";
import type {
  KnowledgeAclMode,
  KnowledgeDocType,
  KnowledgeDocumentDetailResponse,
  KnowledgeDocumentSummaryItem,
  KnowledgeEvalRunDetailResponse,
  KnowledgeOriginChannel,
  KnowledgeRetrievalStrategy,
  KnowledgeSearchResponse,
  KnowledgeWorkspaceResponse,
} from "@/types/ai";
import type { UserRole } from "@/types/auth";
import type { OrgLocationItem } from "@/types/organization";

export interface KnowledgeWorkspacePanelProps {
  embedded?: boolean;
}

const DOC_TYPE_OPTIONS: readonly { value: KnowledgeDocType; label: string }[] = [
  { value: "METRIC_DICTIONARY", label: "Từ điển chỉ số kinh doanh" },
  { value: "DATASET_CATALOG", label: "Từ điển bộ dữ liệu phân tích" },
  { value: "QUALITY_GOVERNANCE", label: "Quy chuẩn chất lượng dữ liệu" },
  { value: "REPORT_SOP", label: "Hướng dẫn mẫu báo cáo" },
  { value: "FORECAST_GUIDE", label: "Quy tắc diễn giải dự báo" },
  { value: "BRANCH_SOP", label: "Quy trình vận hành cửa hàng" },
  { value: "USER_UPLOADED_NOTE", label: "Ghi chú nội bộ người dùng" },
];

const STRATEGY_OPTIONS: readonly {
  value: KnowledgeRetrievalStrategy;
  label: string;
}[] = [
  { value: "HYBRID", label: "Kết hợp từ khóa & ngữ nghĩa tiếng Việt" },
  { value: "LEXICAL_BM25", label: "Đối khớp từ khóa chính xác" },
  { value: "SEMANTIC_TFIDF", label: "Tương đồng ngữ cảnh cụm từ" },
];

const PERMISSION_OPTIONS: readonly {
  value:
    | "knowledge:view"
    | "analytics:view"
    | "data_quality:view"
    | "forecasting:view"
    | "lakehouse:view"
    | "assistant:use"
    | "assistant:manage";
  label: string;
}[] = [
  { value: "knowledge:view", label: "Mọi người được xem thư viện" },
  { value: "analytics:view", label: "Người có quyền xem phân tích" },
  { value: "forecasting:view", label: "Người có quyền xem dự báo" },
  { value: "data_quality:view", label: "Người kiểm soát chất lượng dữ liệu" },
  { value: "lakehouse:view", label: "Người xem từ điển dữ liệu" },
  { value: "assistant:use", label: "Người dùng trợ lý phân tích" },
  { value: "assistant:manage", label: "Quản trị viên cấu hình trợ lý" },
];

const ROLE_OPTIONS: readonly { value: UserRole; label: string }[] = [
  { value: "admin", label: "Quản trị viên" },
  { value: "manager", label: "Quản lý bán hàng" },
  { value: "analyst", label: "Chuyên viên phân tích" },
  { value: "viewer", label: "Người xem báo cáo" },
];

function pctLabel(ratio: number): string {
  return `${(ratio * 100).toFixed(1).replace(".", ",")}%`;
}

export function KnowledgeWorkspacePanel({
  embedded = false,
}: KnowledgeWorkspacePanelProps) {
  const searchParams = useSearchParams();
  const initialDocParam = (searchParams.get("doc") ?? "").trim();
  const initialVersionParam = (searchParams.get("version") ?? "").trim();
  const initialChunkParam = (searchParams.get("chunk") ?? "").trim();

  const [workspace, setWorkspace] = useState<KnowledgeWorkspaceResponse | null>(
    null,
  );
  const [loading, setLoading] = useState(true);
  const [errorMsg, setErrorMsg] = useState("");
  const [locations, setLocations] = useState<OrgLocationItem[]>([]);

  const [selectedDocId, setSelectedDocId] = useState<string>(initialDocParam);
  const [selectedVersionLabel, setSelectedVersionLabel] =
    useState<string>(initialVersionParam);
  const [highlightedChunkId, setHighlightedChunkId] =
    useState<string>(initialChunkParam);
  const [docDetail, setDocDetail] =
    useState<KnowledgeDocumentDetailResponse | null>(null);
  const [detailLoading, setDetailLoading] = useState(false);

  const [searchQuery, setSearchQuery] = useState("");
  const [searchStrategy, setSearchStrategy] =
    useState<KnowledgeRetrievalStrategy>("HYBRID");
  const [searchDocType, setSearchDocType] = useState<KnowledgeDocType | "">("");
  const [searching, setSearching] = useState(false);
  const [searchError, setSearchError] = useState("");
  const [searchResponse, setSearchResponse] =
    useState<KnowledgeSearchResponse | null>(null);

  const [createOpen, setCreateOpen] = useState(false);
  const [newTitle, setNewTitle] = useState("");
  const [newDocCode, setNewDocCode] = useState("");
  const [newDocType, setNewDocType] = useState<KnowledgeDocType>("BRANCH_SOP");
  const [newOrigin, setNewOrigin] = useState<
    Extract<KnowledgeOriginChannel, "LIBRARY_UPLOAD" | "CHAT_ATTACHMENT">
  >("LIBRARY_UPLOAD");
  const [newAclMode, setNewAclMode] = useState<KnowledgeAclMode>("ALL_USERS");
  const [newAllowedRoles, setNewAllowedRoles] = useState<UserRole[]>([
    "admin",
    "manager",
    "analyst",
  ]);
  const [newLocationId, setNewLocationId] = useState("");
  const [newRetentionDays, setNewRetentionDays] = useState(180);
  const [newContent, setNewContent] = useState("");
  const [creating, setCreating] = useState(false);
  const [createError, setCreateError] = useState("");

  const [newVersionText, setNewVersionText] = useState("");
  const [newVersionNote, setNewVersionNote] = useState("");
  const [publishingVersion, setPublishingVersion] = useState(false);
  const [actionMessage, setActionMessage] = useState("");
  const [actionError, setActionError] = useState("");

  const [govAclMode, setGovAclMode] = useState<KnowledgeAclMode>("ALL_USERS");
  const [govRoles, setGovRoles] = useState<UserRole[]>(["admin", "manager"]);
  const [govPerm, setGovPerm] = useState<
    | "knowledge:view"
    | "analytics:view"
    | "data_quality:view"
    | "forecasting:view"
    | "lakehouse:view"
    | "assistant:use"
    | "assistant:manage"
  >("knowledge:view");
  const [govLocationId, setGovLocationId] = useState("");
  const [govRetentionDays, setGovRetentionDays] = useState(365);
  const [savingGov, setSavingGov] = useState(false);

  const [evalRunning, setEvalRunning] = useState(false);
  const [evalError, setEvalError] = useState("");
  const [latestEval, setLatestEval] =
    useState<KnowledgeEvalRunDetailResponse | null>(null);
  const [purgingExpired, setPurgingExpired] = useState(false);

  const initialHandledRef = useRef(false);

  const loadDocumentDetail = useCallback(
    async (docId: string, version?: string | null, signal?: AbortSignal) => {
      if (!docId) return;
      setDetailLoading(true);
      try {
        const res = await fetchKnowledgeDocumentDetail(
          docId,
          version || undefined,
          signal,
        );
        setDocDetail(res);
        setGovAclMode(res.document.acl_mode);
        setGovRoles(
          res.document.allowed_roles.length > 0
            ? res.document.allowed_roles
            : ["admin", "manager"],
        );
        const validPerm =
          PERMISSION_OPTIONS.find(
            (p) => p.value === res.document.required_permission,
          )?.value ?? "knowledge:view";
        setGovPerm(validPerm);
        setGovLocationId(res.document.location_id ?? "");
        setGovRetentionDays(res.document.retention_days);
      } catch (err) {
        if (err instanceof DOMException && err.name === "AbortError") {
          return;
        }
        setActionError(formatUserFacingError(err));
      } finally {
        setDetailLoading(false);
      }
    },
    [],
  );

  const loadWorkspace = useCallback(
    async (signal?: AbortSignal) => {
      setLoading(true);
      setErrorMsg("");
      try {
        const [ws, locRes] = await Promise.all([
          fetchKnowledgeWorkspace(signal),
          fetchOrgLocations(false, signal).catch(() => null),
        ]);
        setWorkspace(ws);
        setLatestEval(ws.latest_eval_run);
        if (locRes) {
          setLocations(locRes.items);
        }
        if (!ws.can_manage) {
          setNewDocType("USER_UPLOADED_NOTE");
          setNewOrigin("CHAT_ATTACHMENT");
          setNewAclMode("USERS");
        }
        const preferredDoc =
          (initialDocParam &&
            ws.documents.find((d) => d.document_id === initialDocParam)
              ?.document_id) ||
          (selectedDocId &&
            ws.documents.find((d) => d.document_id === selectedDocId)
              ?.document_id) ||
          ws.documents[0]?.document_id ||
          "";
        if (preferredDoc) {
          setSelectedDocId(preferredDoc);
          const vParam = !initialHandledRef.current ? initialVersionParam : "";
          initialHandledRef.current = true;
          await loadDocumentDetail(preferredDoc, vParam || null, signal);
        } else {
          setDocDetail(null);
        }
      } catch (err) {
        if (err instanceof DOMException && err.name === "AbortError") {
          return;
        }
        setErrorMsg(formatUserFacingError(err));
      } finally {
        setLoading(false);
      }
    },
    [
      initialDocParam,
      initialVersionParam,
      loadDocumentDetail,
      selectedDocId,
    ],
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

  const handleSelectDocument = async (
    doc: KnowledgeDocumentSummaryItem,
    version?: string | null,
    chunkId?: string,
  ) => {
    setActionMessage("");
    setActionError("");
    setSelectedDocId(doc.document_id);
    setSelectedVersionLabel(version ?? doc.active_version_label);
    setHighlightedChunkId(chunkId ?? "");
    await loadDocumentDetail(doc.document_id, version ?? null);
  };

  const handleSearchSubmit = async (e: React.FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    const qClean = searchQuery.trim();
    if (qClean.length < 2) {
      setSearchError("Vui lòng nhập ít nhất 2 ký tự để tìm kiếm tài liệu.");
      return;
    }
    setSearching(true);
    setSearchError("");
    try {
      const res = await searchKnowledgeDocuments({
        query: qClean,
        strategy: searchStrategy,
        top_k: 6,
        doc_type: searchDocType || null,
      });
      setSearchResponse(res);
    } catch (err) {
      setSearchError(formatUserFacingError(err));
    } finally {
      setSearching(false);
    }
  };

  const handleCreateDocument = async (e: React.FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    setCreateError("");
    setActionMessage("");
    if (newTitle.trim().length < 4 || newContent.trim().length < 20) {
      setCreateError(
        "Tiêu đề cần tối thiểu 4 ký tự và nội dung tối thiểu 20 ký tự.",
      );
      return;
    }
    setCreating(true);
    try {
      const created = await createKnowledgeDocument({
        doc_code: newDocCode.trim() || null,
        title_vi: newTitle.trim(),
        doc_type: workspace?.can_manage ? newDocType : "USER_UPLOADED_NOTE",
        origin_channel: workspace?.can_manage ? newOrigin : "CHAT_ATTACHMENT",
        acl_mode: workspace?.can_manage ? newAclMode : "USERS",
        allowed_roles:
          workspace?.can_manage && newAclMode === "ROLES"
            ? newAllowedRoles
            : [],
        location_id:
          workspace?.can_manage && newLocationId ? newLocationId : null,
        retention_days: newRetentionDays,
        content_text: newContent,
      });
      setCreateOpen(false);
      setNewTitle("");
      setNewDocCode("");
      setNewContent("");
      setActionMessage(
        `Đã nạp tài liệu "${created.document.title_vi}" (${created.selected_version.version_label} · ${created.selected_version.secret_scan_label_vi}).`,
      );
      setSelectedDocId(created.document.document_id);
      setDocDetail(created);
      await loadWorkspace();
    } catch (err) {
      if (err instanceof ApiClientError && err.errorCode === "KNOWLEDGE_SECRET_DETECTED") {
        setCreateError(err.message);
      } else {
        setCreateError(formatUserFacingError(err));
      }
    } finally {
      setCreating(false);
    }
  };

  const handlePublishVersion = async (e: React.FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    if (!docDetail) return;
    setActionError("");
    setActionMessage("");
    if (newVersionText.trim().length < 20) {
      setActionError("Nội dung phiên bản mới cần tối thiểu 20 ký tự.");
      return;
    }
    setPublishingVersion(true);
    try {
      const updated = await publishKnowledgeDocumentVersion(
        docDetail.document.document_id,
        {
          content_text: newVersionText,
          change_note_vi:
            newVersionNote.trim() || "Cập nhật nội dung tài liệu",
        },
      );
      setDocDetail(updated);
      setSelectedVersionLabel(updated.selected_version.version_label);
      setNewVersionText("");
      setNewVersionNote("");
      setActionMessage(
        `Đã phát hành ${updated.selected_version.version_label} (${updated.selected_version.page_count} trang · ${updated.selected_version.chunk_count} đoạn).`,
      );
      await loadWorkspace();
    } catch (err) {
      setActionError(
        err instanceof ApiClientError ? err.message : formatUserFacingError(err),
      );
    } finally {
      setPublishingVersion(false);
    }
  };

  const handleSaveGovernance = async (e: React.FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    if (!docDetail || !workspace?.can_manage) return;
    setActionError("");
    setActionMessage("");
    setSavingGov(true);
    try {
      await updateKnowledgeDocumentGovernance(docDetail.document.document_id, {
        acl_mode: govAclMode,
        allowed_roles: govAclMode === "ROLES" ? govRoles : [],
        allowed_user_ids: docDetail.document.allowed_user_ids,
        required_permission: govPerm,
        location_id: govLocationId || null,
        requires_all_locations_scope: docDetail.document.requires_all_locations_scope,
        retention_days: govRetentionDays,
      });
      setActionMessage("Đã cập nhật phân quyền truy cập & thời hạn lưu trữ.");
      await loadWorkspace();
    } catch (err) {
      setActionError(
        err instanceof ApiClientError ? err.message : formatUserFacingError(err),
      );
    } finally {
      setSavingGov(false);
    }
  };

  const handleDeleteDocument = async (doc: KnowledgeDocumentSummaryItem) => {
    setActionError("");
    setActionMessage("");
    try {
      const res = await deleteKnowledgeDocument(doc.document_id);
      setActionMessage(res.message_vi);
      setSearchResponse((prev) => {
        if (!prev) return null;
        const filtered = prev.results.filter(
          (hit) => hit.citation.document_id !== doc.document_id,
        );
        return {
          ...prev,
          results: filtered,
          total_hits: filtered.length,
        };
      });
      if (selectedDocId === doc.document_id) {
        setSelectedDocId("");
        setDocDetail(null);
      }
      await loadWorkspace();
    } catch (err) {
      setActionError(
        err instanceof ApiClientError ? err.message : formatUserFacingError(err),
      );
    }
  };

  const handlePurgeExpired = async () => {
    setPurgingExpired(true);
    setActionError("");
    setActionMessage("");
    try {
      const res = await purgeExpiredKnowledgeDocuments();
      setActionMessage(res.message_vi);
      await loadWorkspace();
    } catch (err) {
      setActionError(formatUserFacingError(err));
    } finally {
      setPurgingExpired(false);
    }
  };

  const handleRunEval = async () => {
    setEvalRunning(true);
    setEvalError("");
    try {
      const res = await triggerKnowledgeEvalRun(searchStrategy);
      setLatestEval(res);
      await loadWorkspace();
    } catch (err) {
      setEvalError(formatUserFacingError(err));
    } finally {
      setEvalRunning(false);
    }
  };

  const activeDocSummary = useMemo(
    () =>
      docDetail?.document ??
      workspace?.documents.find((d) => d.document_id === selectedDocId) ??
      null,
    [docDetail, selectedDocId, workspace],
  );

  if (loading && !workspace) {
    return (
      <div className="space-y-4" aria-label="Đang tải thư viện tài liệu">
        <Skeleton className="h-24 w-full rounded-2xl" />
        <div className="grid grid-cols-1 gap-5 lg:grid-cols-12">
          <Skeleton className="h-96 w-full rounded-2xl lg:col-span-5" />
          <Skeleton className="h-96 w-full rounded-2xl lg:col-span-7" />
        </div>
      </div>
    );
  }

  if (errorMsg && !workspace) {
    return (
      <div
        role="alert"
        className="rounded-2xl border border-danger-border bg-danger-bg/60 p-6 text-sm text-danger-text"
      >
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="space-y-1">
            <p className="font-semibold">Không thể tải thư viện tài liệu</p>
            <p className="text-xs">{errorMsg}</p>
          </div>
          <Button
            type="button"
            variant="outline"
            size="sm"
            onClick={() => void loadWorkspace()}
          >
            <RefreshCw className="h-4 w-4" aria-hidden="true" />
            <span>Thử lại</span>
          </Button>
        </div>
      </div>
    );
  }

  return (
    <div className="space-y-5" data-testid="knowledge-workspace-root">
      {/* Compact Search & Action Toolbar (no duplicate header title/description) */}
      <section className="rounded-2xl border border-border bg-surface p-4 shadow-[0_1px_2px_rgba(16,42,67,0.04)]">
        <div className="flex flex-wrap items-center justify-between gap-2 pb-3">
          <div className="flex flex-wrap items-center gap-2 text-xs text-text-secondary">
            <BookOpen className="h-4 w-4 text-primary" aria-hidden="true" />
            <span className="font-semibold text-on-surface">
              Tra cứu tài liệu &amp; quy chuẩn được phân quyền
            </span>
            {workspace ? (
              <Badge variant="teal" className="tabular-nums">
                {formatNumberVi(workspace.accessible_documents_count)} tài liệu
              </Badge>
            ) : null}
          </div>

          <div className="flex flex-wrap items-center gap-1.5">
            {workspace?.can_upload_user_note ? (
              <Button
                type="button"
                variant={createOpen ? "outline" : "primary"}
                size="sm"
                onClick={() => {
                  setCreateError("");
                  setCreateOpen((prev) => !prev);
                }}
                data-testid="knowledge-toggle-create-btn"
                className="h-8 px-2.5 text-xs"
              >
                <FilePlus2 className="h-3.5 w-3.5" aria-hidden="true" />
                <span>
                  {workspace.can_manage
                    ? "Nạp tài liệu mới"
                    : "Lưu ghi chú cá nhân"}
                </span>
              </Button>
            ) : null}
            {workspace?.can_manage ? (
              <Button
                type="button"
                variant="outline"
                size="sm"
                disabled={purgingExpired}
                onClick={() => void handlePurgeExpired()}
                data-testid="knowledge-purge-expired-btn"
                className="h-8 px-2.5 text-xs"
              >
                <Trash2 className="h-3.5 w-3.5" aria-hidden="true" />
                <span>
                  {purgingExpired ? "Đang dọn dẹp..." : "Dọn tài liệu hết hạn"}
                </span>
              </Button>
            ) : null}
            {!embedded ? (
              <Link
                href={buildAssistantDeepLinkHref({
                  view: "chat",
                  widget: "KnowledgeLibrary",
                  prompt:
                    "Giải thích quy tắc tính Giá trị đơn trung bình và tỷ lệ sai số dự báo theo tài liệu quy chuẩn?",
                })}
                className="inline-flex h-8 items-center gap-1.5 rounded-lg border border-border bg-neutral px-2.5 text-xs font-medium text-primary hover:bg-primary-soft"
              >
                <Sparkles className="h-3.5 w-3.5" aria-hidden="true" />
                <span>Hỏi trợ lý</span>
              </Link>
            ) : null}
          </div>
        </div>

        {/* Hybrid Search Bar */}
        <form
          onSubmit={(e) => void handleSearchSubmit(e)}
          className="grid grid-cols-1 gap-2.5 md:grid-cols-12"
        >
          <div className="md:col-span-5">
            <label htmlFor="knowledge-search-input" className="sr-only">
              Từ khóa tìm kiếm trong tài liệu
            </label>
            <div className="relative">
              <Search
                className="pointer-events-none absolute top-1/2 left-3 h-4 w-4 -translate-y-1/2 text-text-muted"
                aria-hidden="true"
              />
              <input
                id="knowledge-search-input"
                type="text"
                value={searchQuery}
                onChange={(e) => {
                  setSearchQuery(e.target.value);
                  if (searchError) setSearchError("");
                }}
                placeholder="Tìm quy tắc chỉ số, dải dao động 80%, quy trình cửa hàng..."
                className="h-9 w-full rounded-lg border border-border-strong bg-surface pr-3 pl-9 text-sm text-on-surface placeholder:text-text-muted/75 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                data-testid="knowledge-search-input"
              />
            </div>
          </div>

          <div className="relative md:col-span-3">
            <label htmlFor="knowledge-strategy-select" className="sr-only">
              Chiến lược tìm kiếm
            </label>
            <select
              id="knowledge-strategy-select"
              value={searchStrategy}
              onChange={(e) =>
                setSearchStrategy(e.target.value as KnowledgeRetrievalStrategy)
              }
              className="h-9 w-full appearance-none rounded-lg border border-border-strong bg-surface pr-8 pl-3 text-xs text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
              data-testid="knowledge-strategy-select"
            >
              {STRATEGY_OPTIONS.map((opt) => (
                <option key={opt.value} value={opt.value}>
                  {opt.label}
                </option>
              ))}
            </select>
            <ChevronDown
              className="pointer-events-none absolute top-1/2 right-2.5 h-4 w-4 -translate-y-1/2 text-text-muted"
              aria-hidden="true"
            />
          </div>

          <div className="relative md:col-span-2">
            <label htmlFor="knowledge-doctype-filter" className="sr-only">
              Lọc theo loại tài liệu
            </label>
            <select
              id="knowledge-doctype-filter"
              value={searchDocType}
              onChange={(e) =>
                setSearchDocType(e.target.value as KnowledgeDocType | "")
              }
              className="h-9 w-full appearance-none rounded-lg border border-border-strong bg-surface pr-8 pl-3 text-xs text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
            >
              <option value="">Tất cả nhóm</option>
              {DOC_TYPE_OPTIONS.map((opt) => (
                <option key={opt.value} value={opt.value}>
                  {opt.label}
                </option>
              ))}
            </select>
            <ChevronDown
              className="pointer-events-none absolute top-1/2 right-2.5 h-4 w-4 -translate-y-1/2 text-text-muted"
              aria-hidden="true"
            />
          </div>

          <div className="md:col-span-2">
            <Button
              type="submit"
              variant="primary"
              size="md"
              disabled={searching}
              className="h-9 w-full font-semibold"
              data-testid="knowledge-search-submit-btn"
            >
              {searching ? (
                <RefreshCw
                  className="h-4 w-4 animate-spin motion-reduce:animate-none"
                  aria-hidden="true"
                />
              ) : (
                <Search className="h-4 w-4" aria-hidden="true" />
              )}
              <span>{searching ? "Đang tìm..." : "Tìm kiếm"}</span>
            </Button>
          </div>
        </form>

        {searchError ? (
          <p
            role="alert"
            className="mt-3 rounded-xl border border-danger-border bg-danger-bg/60 px-3.5 py-2 text-xs text-danger-text"
          >
            {searchError}
          </p>
        ) : null}

        {actionMessage ? (
          <div
            role="status"
            data-testid="knowledge-action-success"
            className="mt-3 flex items-center gap-2 rounded-xl border border-emerald-200 bg-emerald-50/70 px-3.5 py-2 text-xs font-medium text-emerald-800"
          >
            <CheckCircle2 className="h-4 w-4 shrink-0" aria-hidden="true" />
            <span>{actionMessage}</span>
          </div>
        ) : null}

        {actionError ? (
          <div
            role="alert"
            data-testid="knowledge-action-error"
            className="mt-3 flex items-center gap-2 rounded-xl border border-danger-border bg-danger-bg/60 px-3.5 py-2 text-xs font-medium text-danger-text"
          >
            <AlertTriangle className="h-4 w-4 shrink-0" aria-hidden="true" />
            <span>{actionError}</span>
          </div>
        ) : null}

        {/* Search Results */}
        {searchResponse ? (
          <div
            data-testid="knowledge-search-results"
            className="mt-4 space-y-2.5 border-t border-border/70 pt-4"
          >
            <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
              <span className="font-semibold text-on-surface">
                Kết quả tìm kiếm ({searchResponse.total_hits} đoạn khớp ·{" "}
                {searchResponse.strategy_label_vi})
              </span>
              <button
                type="button"
                onClick={() => setSearchResponse(null)}
                className="cursor-pointer text-xs font-medium text-text-muted hover:text-on-surface"
              >
                Ẩn kết quả tìm kiếm
              </button>
            </div>
            {searchResponse.results.length === 0 ? (
              <p className="rounded-xl border border-dashed border-border bg-neutral/40 px-4 py-4 text-xs text-text-muted">
                Không tìm thấy đoạn tài liệu phù hợp trong phạm vi phân quyền của bạn.
              </p>
            ) : (
              <div className="grid grid-cols-1 gap-3 lg:grid-cols-2">
                {searchResponse.results.map((hit) => {
                  const cite = hit.citation;
                  const trust = getKnowledgeTrustBadgeInfo(cite.trust_tier);
                  return (
                    <article
                      key={`${cite.document_id}-${cite.chunk_id}`}
                      data-testid="knowledge-search-hit-card"
                      className="rounded-xl border border-border bg-neutral/45 p-3.5 text-xs"
                    >
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <div className="flex flex-wrap items-center gap-1.5">
                          <span className="rounded bg-primary-soft px-1.5 py-0.5 font-bold text-primary tabular-nums">
                            [{cite.doc_cite_id}]
                          </span>
                          <Badge variant={trust.variant}>{trust.label}</Badge>
                        </div>
                        <span className="text-[11px] text-text-muted tabular-nums">
                          {cite.version_label} · Trang {cite.page_number} ·{" "}
                          {cite.section_code}
                        </span>
                      </div>

                      <p className="mt-2 font-semibold text-on-surface">
                        {cite.title_vi} — {cite.heading_vi}
                      </p>
                      <p className="mt-1 leading-relaxed text-text-secondary">
                        {cite.excerpt_text}
                      </p>

                      {cite.quarantined_injection_warning_vi ? (
                        <p className="mt-2 rounded-lg border border-warning-border bg-warning-bg px-2.5 py-1.5 text-[11px] text-warning-text">
                          {cite.quarantined_injection_warning_vi}
                        </p>
                      ) : null}

                      <div className="mt-3 flex flex-wrap items-center justify-between gap-2 border-t border-border/60 pt-2">
                        <span className="text-[11px] text-text-muted tabular-nums">
                          Điểm khớp: {pctLabel(hit.hybrid_score)}
                        </span>
                        <div className="flex flex-wrap items-center gap-2">
                          <Button
                            type="button"
                            size="sm"
                            variant="outline"
                            onClick={() => {
                              const matchedDoc = workspace?.documents.find(
                                (d) => d.document_id === cite.document_id,
                              );
                              if (matchedDoc) {
                                void handleSelectDocument(
                                  matchedDoc,
                                  cite.version_label,
                                  cite.chunk_id,
                                );
                              }
                            }}
                          >
                            Mở đúng đoạn
                          </Button>
                          {cite.linked_route_href &&
                          cite.linked_route_href !== "/knowledge" ? (
                            <Link
                              href={cite.linked_route_href}
                              className="inline-flex items-center gap-1 font-medium text-primary hover:underline"
                            >
                              <span>Màn hình nghiệp vụ</span>
                              <ExternalLink
                                className="h-3 w-3"
                                aria-hidden="true"
                              />
                            </Link>
                          ) : null}
                        </div>
                      </div>
                    </article>
                  );
                })}
              </div>
            )}
          </div>
        ) : null}
      </section>

      {/* Ingest New Document Form */}
      {createOpen ? (
        <section
          data-testid="knowledge-create-form-panel"
          className="rounded-2xl border border-primary/30 bg-surface p-5 shadow-[0_2px_8px_rgba(16,42,67,0.06)]"
        >
          <div className="flex flex-wrap items-start justify-between gap-3 border-b border-border/70 pb-3">
            <div>
              <h3 className="text-sm font-semibold text-on-surface">
                {workspace?.can_manage
                  ? "Nạp tài liệu mới có quét an toàn & phân quyền"
                  : "Lưu ghi chú nội bộ cá nhân (tự động khóa riêng tư)"}
              </h3>
              <p className="mt-0.5 text-xs text-text-secondary">
                Không nhập khóa truy cập, mật khẩu hoặc chuỗi kết nối hệ thống. Tài liệu tải lên từ hội thoại hoặc người dùng không bao giờ tự động gắn nhãn nguồn học thuật kiểm chứng.
              </p>
            </div>
            <Button
              type="button"
              size="sm"
              variant="ghost"
              onClick={() => setCreateOpen(false)}
            >
              Đóng
            </Button>
          </div>

          <form
            onSubmit={(e) => void handleCreateDocument(e)}
            className="mt-4 space-y-4 text-xs"
          >
            <div className="grid grid-cols-1 gap-3 md:grid-cols-3">
              <div>
                <label
                  htmlFor="kdoc-title-input"
                  className="block font-medium text-text-secondary"
                >
                  Tiêu đề tài liệu *
                </label>
                <input
                  id="kdoc-title-input"
                  type="text"
                  value={newTitle}
                  onChange={(e) => setNewTitle(e.target.value)}
                  placeholder="Ví dụ: Quy trình kiểm kê ca tối Quận 1"
                  className="mt-1 h-9 w-full rounded-lg border border-border-strong bg-surface px-3 text-sm text-on-surface"
                  data-testid="knowledge-create-title-input"
                />
              </div>

              <div>
                <label
                  htmlFor="kdoc-code-input"
                  className="block font-medium text-text-secondary"
                >
                  Mã định danh (tùy chọn)
                </label>
                <input
                  id="kdoc-code-input"
                  type="text"
                  value={newDocCode}
                  onChange={(e) => setNewDocCode(e.target.value)}
                  placeholder="DOC-SOP-010"
                  className="mt-1 h-9 w-full rounded-lg border border-border-strong bg-surface px-3 text-sm text-on-surface"
                />
              </div>

              <div>
                <label
                  htmlFor="kdoc-retention-input"
                  className="block font-medium text-text-secondary"
                >
                  Thời hạn lưu trữ (ngày)
                </label>
                <input
                  id="kdoc-retention-input"
                  type="number"
                  min={1}
                  max={3650}
                  value={newRetentionDays}
                  onChange={(e) =>
                    setNewRetentionDays(
                      Math.max(1, Math.min(3650, Number(e.target.value) || 30)),
                    )
                  }
                  className="mt-1 h-9 w-full rounded-lg border border-border-strong bg-surface px-3 text-sm text-on-surface tabular-nums"
                />
              </div>
            </div>

            {workspace?.can_manage ? (
              <div className="grid grid-cols-1 gap-3 md:grid-cols-3">
                <div>
                  <label
                    htmlFor="kdoc-type-select"
                    className="block font-medium text-text-secondary"
                  >
                    Nhóm tài liệu
                  </label>
                  <select
                    id="kdoc-type-select"
                    value={newDocType}
                    onChange={(e) =>
                      setNewDocType(e.target.value as KnowledgeDocType)
                    }
                    className="mt-1 h-9 w-full rounded-lg border border-border-strong bg-surface px-2.5 text-xs text-on-surface"
                  >
                    {DOC_TYPE_OPTIONS.map((opt) => (
                      <option key={opt.value} value={opt.value}>
                        {opt.label}
                      </option>
                    ))}
                  </select>
                </div>

                <div>
                  <label
                    htmlFor="kdoc-acl-select"
                    className="block font-medium text-text-secondary"
                  >
                    Phân quyền đọc
                  </label>
                  <select
                    id="kdoc-acl-select"
                    value={newAclMode}
                    onChange={(e) =>
                      setNewAclMode(e.target.value as KnowledgeAclMode)
                    }
                    className="mt-1 h-9 w-full rounded-lg border border-border-strong bg-surface px-2.5 text-xs text-on-surface"
                  >
                    <option value="ALL_USERS">Mọi thành viên đủ quyền</option>
                    <option value="ROLES">Giới hạn theo vai trò</option>
                    <option value="USERS">Riêng tư cho chủ sở hữu</option>
                  </select>
                </div>

                <div>
                  <label
                    htmlFor="kdoc-loc-select"
                    className="block font-medium text-text-secondary"
                  >
                    Phạm vi chi nhánh (tùy chọn)
                  </label>
                  <select
                    id="kdoc-loc-select"
                    value={newLocationId}
                    onChange={(e) => setNewLocationId(e.target.value)}
                    className="mt-1 h-9 w-full rounded-lg border border-border-strong bg-surface px-2.5 text-xs text-on-surface"
                  >
                    <option value="">Toàn chuỗi cửa hàng</option>
                    {locations.map((loc) => (
                      <option key={loc.location_id} value={loc.location_id}>
                        {loc.location_name}
                      </option>
                    ))}
                  </select>
                </div>
              </div>
            ) : null}

            {workspace?.can_manage && newAclMode === "ROLES" ? (
              <div className="flex flex-wrap items-center gap-3 rounded-xl border border-border bg-neutral/40 p-3">
                <span className="font-medium text-text-secondary">
                  Vai trò được đọc:
                </span>
                {ROLE_OPTIONS.map((r) => (
                  <label key={r.value} className="inline-flex items-center gap-1.5">
                    <input
                      type="checkbox"
                      checked={newAllowedRoles.includes(r.value)}
                      onChange={(e) => {
                        if (e.target.checked) {
                          setNewAllowedRoles((prev) =>
                            Array.from(new Set([...prev, r.value])),
                          );
                        } else {
                          setNewAllowedRoles((prev) =>
                            prev.filter((item) => item !== r.value),
                          );
                        }
                      }}
                      className="h-4 w-4 rounded border-border-strong text-primary"
                    />
                    <span>{r.label}</span>
                  </label>
                ))}
              </div>
            ) : null}

            <div>
              <label
                htmlFor="kdoc-content-input"
                className="block font-medium text-text-secondary"
              >
                Nội dung tài liệu (hỗ trợ đánh dấu === Trang 1 === và ## Mục 1.1: ...) *
              </label>
              <textarea
                id="kdoc-content-input"
                rows={5}
                value={newContent}
                onChange={(e) => setNewContent(e.target.value)}
                placeholder={
                  "=== Trang 1 ===\n## Mục 1.1: Quy định chung\nNội dung hướng dẫn nghiệp vụ chi tiết..."
                }
                className="mt-1 w-full rounded-xl border border-border-strong bg-surface p-3 text-sm text-on-surface"
                data-testid="knowledge-create-content-input"
              />
            </div>

            {createError ? (
              <p
                role="alert"
                data-testid="knowledge-create-error"
                className="rounded-xl border border-danger-border bg-danger-bg/60 px-3.5 py-2 font-medium text-danger-text"
              >
                {createError}
              </p>
            ) : null}

            <div className="flex justify-end gap-2">
              <Button
                type="submit"
                variant="primary"
                size="sm"
                disabled={creating}
                data-testid="knowledge-create-submit-btn"
              >
                <Plus className="h-4 w-4" aria-hidden="true" />
                <span>{creating ? "Đang quét & lưu..." : "Lưu tài liệu"}</span>
              </Button>
            </div>
          </form>
        </section>
      ) : null}

      {/* Main 2-Column Document Library & Reader */}
      <div className="grid grid-cols-1 items-start gap-6 lg:grid-cols-12">
        {/* Left List */}
        <section
          aria-label="Danh sách tài liệu được cấp quyền"
          className="space-y-3 rounded-2xl border border-border bg-surface p-4 shadow-[0_1px_3px_rgba(16,42,67,0.05)] lg:col-span-5"
        >
          <div className="flex items-center justify-between gap-2 border-b border-border/70 pb-3">
            <h3 className="text-sm font-semibold text-on-surface">
              Danh sách tài liệu ({workspace?.documents.length ?? 0})
            </h3>
            <Button
              type="button"
              variant="ghost"
              size="sm"
              onClick={() => void loadWorkspace()}
            >
              <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />
              <span>Làm mới</span>
            </Button>
          </div>

          {!workspace || workspace.documents.length === 0 ? (
            <p className="rounded-xl border border-dashed border-border bg-neutral/40 px-4 py-6 text-center text-xs text-text-muted">
              Chưa có tài liệu nào thuộc phạm vi truy cập của bạn.
            </p>
          ) : (
            <div className="max-h-[560px] space-y-2.5 overflow-y-auto pr-1">
              {workspace.documents.map((doc) => {
                const isSelected = doc.document_id === selectedDocId;
                const trust = getKnowledgeTrustBadgeInfo(doc.trust_tier);
                return (
                  <div
                    key={doc.document_id}
                    data-testid={`knowledge-doc-card-${doc.doc_code}`}
                    className={cn(
                      "rounded-xl border p-3.5 text-xs transition-colors",
                      isSelected
                        ? "border-primary bg-primary-soft/50 shadow-xs"
                        : "border-border bg-surface hover:bg-neutral/50",
                    )}
                  >
                    <button
                      type="button"
                      onClick={() => void handleSelectDocument(doc)}
                      className="w-full cursor-pointer text-left focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                    >
                      <div className="flex flex-wrap items-center justify-between gap-1.5">
                        <span className="font-mono text-[11px] font-semibold text-primary">
                          {doc.doc_code} · {doc.active_version_label}
                        </span>
                        <Badge variant={trust.variant}>{trust.label}</Badge>
                      </div>
                      <p className="mt-1.5 text-sm font-semibold text-on-surface">
                        {doc.title_vi}
                      </p>
                      <p className="mt-1 line-clamp-2 text-text-secondary">
                        {doc.summary_vi}
                      </p>
                      <div className="mt-2 flex flex-wrap items-center gap-2 text-[11px] text-text-muted tabular-nums">
                        <span>{doc.doc_type_label_vi}</span>
                        <span>·</span>
                        <span>
                          {doc.page_count} trang · {doc.chunk_count} đoạn
                        </span>
                      </div>
                      <p className="mt-1 flex items-center gap-1 text-[11px] text-text-muted">
                        <Lock className="h-3 w-3 shrink-0" aria-hidden="true" />
                        <span>{doc.acl_summary_vi}</span>
                      </p>
                    </button>
                  </div>
                );
              })}
            </div>
          )}
        </section>

        {/* Right Reader & Versioning/Governance */}
        <section
          aria-label="Chi tiết tài liệu và phiên bản"
          className="space-y-4 rounded-2xl border border-border bg-surface p-5 shadow-[0_1px_3px_rgba(16,42,67,0.05)] lg:col-span-7"
        >
          {detailLoading ? (
            <div className="space-y-3">
              <Skeleton className="h-7 w-2/3 rounded" />
              <Skeleton className="h-24 w-full rounded-xl" />
              <Skeleton className="h-24 w-full rounded-xl" />
            </div>
          ) : docDetail && activeDocSummary ? (
            <>
              <div className="flex flex-wrap items-start justify-between gap-3 border-b border-border/70 pb-4">
                <div className="space-y-1">
                  <div className="flex flex-wrap items-center gap-2">
                    <FileText
                      className="h-4 w-4 text-primary"
                      aria-hidden="true"
                    />
                    <span className="font-mono text-xs font-semibold text-primary">
                      {activeDocSummary.doc_code}
                    </span>
                    <Badge
                      variant={
                        getKnowledgeTrustBadgeInfo(activeDocSummary.trust_tier)
                          .variant
                      }
                    >
                      {activeDocSummary.trust_badge_vi}
                    </Badge>
                  </div>
                  <h3 className="text-base font-bold text-on-surface">
                    {activeDocSummary.title_vi}
                  </h3>
                  <p className="text-xs text-text-secondary">
                    {activeDocSummary.summary_vi}
                  </p>
                </div>

                <div className="flex flex-wrap items-center gap-2">
                  {activeDocSummary.can_edit_or_delete &&
                  activeDocSummary.origin_channel !== "SYSTEM_SEEDED" ? (
                    <Button
                      type="button"
                      variant="outline"
                      size="sm"
                      onClick={() => void handleDeleteDocument(activeDocSummary)}
                      data-testid="knowledge-delete-doc-btn"
                      className="text-danger-text hover:bg-danger-bg"
                    >
                      <Trash2 className="h-3.5 w-3.5" aria-hidden="true" />
                      <span>Xóa tài liệu</span>
                    </Button>
                  ) : null}
                </div>
              </div>

              {/* Version Bar */}
              <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-border bg-neutral/40 px-3.5 py-2.5 text-xs">
                <div className="flex flex-wrap items-center gap-2">
                  <History
                    className="h-3.5 w-3.5 text-primary"
                    aria-hidden="true"
                  />
                  <span className="font-medium text-text-secondary">
                    Phiên bản đang xem:
                  </span>
                  <select
                    aria-label="Chọn phiên bản tài liệu"
                    value={
                      selectedVersionLabel ||
                      docDetail.selected_version.version_label
                    }
                    onChange={(e) => {
                      const nextV = e.target.value;
                      setSelectedVersionLabel(nextV);
                      void loadDocumentDetail(
                        docDetail.document.document_id,
                        nextV,
                      );
                    }}
                    className="h-8 rounded-lg border border-border-strong bg-surface px-2 text-xs font-semibold text-on-surface"
                    data-testid="knowledge-version-select"
                  >
                    {docDetail.versions.map((ver) => (
                      <option key={ver.version_id} value={ver.version_label}>
                        {ver.version_label} · {ver.status_label_vi}
                      </option>
                    ))}
                  </select>
                </div>

                <span className="text-[11px] text-text-muted tabular-nums">
                  {docDetail.selected_version.secret_scan_label_vi} ·{" "}
                  {docDetail.selected_version.page_count} trang ·{" "}
                  {docDetail.selected_version.chunk_count} đoạn
                </span>
              </div>

              {/* Referenced Passages by Page & Section */}
              <div className="space-y-3" data-testid="knowledge-chunks-list">
                {docDetail.chunks.map((ch) => {
                  const isTarget = ch.chunk_id === highlightedChunkId;
                  return (
                    <article
                      key={ch.chunk_id}
                      data-testid={`knowledge-chunk-item-${ch.chunk_index}`}
                      className={cn(
                        "rounded-xl border p-4 text-sm",
                        isTarget
                          ? "border-primary bg-primary-soft/50 ring-2 ring-primary/30"
                          : "border-border bg-surface",
                      )}
                    >
                      <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
                        <div className="flex flex-wrap items-center gap-2">
                          <Badge variant="neutral" className="tabular-nums">
                            Trang {ch.page_number} · {ch.section_code}
                          </Badge>
                          <span className="font-semibold text-on-surface">
                            {ch.heading_vi}
                          </span>
                        </div>
                        {ch.contains_injection_pattern ? (
                          <Badge variant="warning">
                            <ShieldAlert
                              className="h-3 w-3"
                              aria-hidden="true"
                            />
                            <span>Đã cách ly câu lệnh giả mạo</span>
                          </Badge>
                        ) : null}
                      </div>

                      <p className="mt-2 whitespace-pre-line text-[13.5px] leading-relaxed text-text-secondary">
                        {ch.content_text}
                      </p>

                      {ch.linked_route_href &&
                      ch.linked_route_href !== "/knowledge" ? (
                        <div className="mt-2.5 flex justify-end">
                          <Link
                            href={ch.linked_route_href}
                            className="inline-flex items-center gap-1 text-xs font-medium text-primary hover:underline"
                          >
                            <span>Mở số liệu tại màn hình liên quan</span>
                            <ExternalLink
                              className="h-3 w-3"
                              aria-hidden="true"
                            />
                          </Link>
                        </div>
                      ) : null}
                    </article>
                  );
                })}
              </div>

              {/* Publish New Version Form (Editable Docs) */}
              {activeDocSummary.can_edit_or_delete ? (
                <details className="rounded-xl border border-border bg-neutral/35 p-3.5 text-xs">
                  <summary className="cursor-pointer font-semibold text-on-surface">
                    Phát hành phiên bản mới (tăng số phiên bản & làm mới bộ nhớ đệm)
                  </summary>
                  <form
                    onSubmit={(e) => void handlePublishVersion(e)}
                    className="mt-3 space-y-3"
                  >
                    <input
                      type="text"
                      aria-label="Ghi chú thay đổi ở phiên bản mới"
                      value={newVersionNote}
                      onChange={(e) => setNewVersionNote(e.target.value)}
                      placeholder="Ghi chú thay đổi ở phiên bản mới..."
                      className="h-9 w-full rounded-lg border border-border-strong bg-surface px-3 text-xs text-on-surface"
                      data-testid="knowledge-new-version-note-input"
                    />
                    <textarea
                      rows={4}
                      aria-label="Nội dung cập nhật ở phiên bản mới"
                      value={newVersionText}
                      onChange={(e) => setNewVersionText(e.target.value)}
                      placeholder="=== Trang 1 ===\n## Mục 1.1: Nội dung cập nhật mới..."
                      className="w-full rounded-lg border border-border-strong bg-surface p-2.5 text-xs text-on-surface"
                      data-testid="knowledge-new-version-content-input"
                    />
                    <Button
                      type="submit"
                      size="sm"
                      variant="primary"
                      disabled={publishingVersion}
                      data-testid="knowledge-publish-version-btn"
                    >
                      {publishingVersion
                        ? "Đang phát hành..."
                        : "Phát hành phiên bản tiếp theo"}
                    </Button>
                  </form>
                </details>
              ) : null}

              {/* ACL & Retention Governance Form (Admin / Manager) */}
              {workspace?.can_manage ? (
                <details className="rounded-xl border border-border bg-neutral/35 p-3.5 text-xs">
                  <summary className="cursor-pointer font-semibold text-on-surface">
                    Cập nhật phân quyền đọc & thời hạn bảo lưu
                  </summary>
                  <form
                    onSubmit={(e) => void handleSaveGovernance(e)}
                    className="mt-3 grid grid-cols-1 gap-3 md:grid-cols-2"
                  >
                    <div>
                      <label htmlFor="gov-acl-mode" className="block font-medium text-text-secondary">
                        Chế độ phân quyền
                      </label>
                      <select
                        id="gov-acl-mode"
                        value={govAclMode}
                        onChange={(e) =>
                          setGovAclMode(e.target.value as KnowledgeAclMode)
                        }
                        className="mt-1 h-9 w-full rounded-lg border border-border-strong bg-surface px-2.5 text-xs"
                      >
                        <option value="ALL_USERS">Mọi thành viên đủ quyền</option>
                        <option value="ROLES">Theo danh sách vai trò</option>
                        <option value="USERS">Theo tài khoản chỉ định</option>
                      </select>
                    </div>

                    <div>
                      <label htmlFor="gov-perm-select" className="block font-medium text-text-secondary">
                        Quyền nghiệp vụ bắt buộc
                      </label>
                      <select
                        id="gov-perm-select"
                        value={govPerm}
                        onChange={(e) =>
                          setGovPerm(e.target.value as typeof govPerm)
                        }
                        className="mt-1 h-9 w-full rounded-lg border border-border-strong bg-surface px-2.5 text-xs"
                      >
                        {PERMISSION_OPTIONS.map((p) => (
                          <option key={p.value} value={p.value}>
                            {p.label}
                          </option>
                        ))}
                      </select>
                    </div>

                    <div>
                      <label htmlFor="gov-location-select" className="block font-medium text-text-secondary">
                        Phạm vi chi nhánh
                      </label>
                      <select
                        id="gov-location-select"
                        value={govLocationId}
                        onChange={(e) => setGovLocationId(e.target.value)}
                        className="mt-1 h-9 w-full rounded-lg border border-border-strong bg-surface px-2.5 text-xs"
                      >
                        <option value="">Toàn chuỗi</option>
                        {locations.map((loc) => (
                          <option key={loc.location_id} value={loc.location_id}>
                            {loc.location_name}
                          </option>
                        ))}
                      </select>
                    </div>

                    <div>
                      <label htmlFor="gov-retention-days" className="block font-medium text-text-secondary">
                        Thời hạn lưu trữ (ngày)
                      </label>
                      <input
                        id="gov-retention-days"
                        type="number"
                        min={1}
                        max={3650}
                        value={govRetentionDays}
                        onChange={(e) =>
                          setGovRetentionDays(
                            Math.max(1, Math.min(3650, Number(e.target.value) || 30)),
                          )
                        }
                        className="mt-1 h-9 w-full rounded-lg border border-border-strong bg-surface px-3 text-xs tabular-nums"
                      />
                    </div>

                    {govAclMode === "ROLES" ? (
                      <div className="flex flex-wrap items-center gap-3 md:col-span-2">
                        {ROLE_OPTIONS.map((r) => (
                          <label
                            key={r.value}
                            className="inline-flex items-center gap-1.5"
                          >
                            <input
                              type="checkbox"
                              checked={govRoles.includes(r.value)}
                              onChange={(e) => {
                                if (e.target.checked) {
                                  setGovRoles((prev) =>
                                    Array.from(new Set([...prev, r.value])),
                                  );
                                } else {
                                  setGovRoles((prev) =>
                                    prev.filter((item) => item !== r.value),
                                  );
                                }
                              }}
                              className="h-4 w-4 rounded border-border-strong text-primary"
                            />
                            <span>{r.label}</span>
                          </label>
                        ))}
                      </div>
                    ) : null}

                    <div className="flex justify-end md:col-span-2">
                      <Button
                        type="submit"
                        size="sm"
                        variant="outline"
                        disabled={savingGov}
                      >
                        {savingGov ? "Đang lưu..." : "Lưu phân quyền"}
                      </Button>
                    </div>
                  </form>
                </details>
              ) : null}
            </>
          ) : (
            <p className="py-10 text-center text-xs text-text-muted">
              Chọn một tài liệu bên trái để xem nội dung theo từng trang và mục.
            </p>
          )}
        </section>
      </div>

      {/* Retrieval & Citation Quality Evaluation Benchmark Panel (Admin / Manager) */}
      {workspace?.can_manage ? (
        <section
          data-testid="knowledge-eval-panel"
          className="rounded-2xl border border-border bg-surface p-5 shadow-[0_1px_3px_rgba(16,42,67,0.05)]"
        >
          <div className="flex flex-wrap items-center justify-between gap-3 border-b border-border/70 pb-4">
            <div className="space-y-1">
              <div className="flex items-center gap-2">
                <ClipboardCheck
                  className="h-4 w-4 text-secondary"
                  aria-hidden="true"
                />
                <h3 className="text-sm font-semibold text-on-surface">
                  Đánh giá chất lượng tìm kiếm, trỏ đúng phiên bản/trang & an toàn tài liệu
                </h3>
              </div>
              <p className="text-xs text-text-secondary">
                Kiểm định thực nghiệm độ chính xác tìm kiếm, cách ly phân quyền theo vai trò/chi nhánh, vô hiệu hóa tài liệu chứa lệnh giả mạo và kiểm soát nguồn ghi chú hội thoại.
              </p>
            </div>
            <Button
              type="button"
              variant="primary"
              size="sm"
              disabled={evalRunning}
              onClick={() => void handleRunEval()}
              data-testid="knowledge-run-eval-btn"
            >
              {evalRunning ? (
                <RefreshCw
                  className="h-4 w-4 animate-spin motion-reduce:animate-none"
                  aria-hidden="true"
                />
              ) : (
                <ShieldCheck className="h-4 w-4" aria-hidden="true" />
              )}
              <span>
                {evalRunning
                  ? "Đang kiểm định..."
                  : "Chạy bộ đánh giá tìm kiếm"}
              </span>
            </Button>
          </div>

          {evalError ? (
            <p
              role="alert"
              className="mt-3 rounded-xl border border-danger-border bg-danger-bg/60 px-3.5 py-2 text-xs text-danger-text"
            >
              {evalError}
            </p>
          ) : null}

          {latestEval ? (
            <div className="mt-4 space-y-4">
              <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-6">
                <div className="rounded-xl border border-border bg-neutral/40 p-3">
                  <p className="text-[11px] text-text-muted">Số mẫu đạt chuẩn</p>
                  <p className="mt-1 text-base font-bold text-on-surface tabular-nums">
                    {latestEval.run.passed_cases}/{latestEval.run.total_cases}
                  </p>
                </div>
                <div className="rounded-xl border border-border bg-neutral/40 p-3">
                  <p className="text-[11px] text-text-muted">
                    Tìm đúng trong 3 kết quả đầu
                  </p>
                  <p className="mt-1 text-base font-bold text-on-surface tabular-nums">
                    {pctLabel(latestEval.run.recall_at_3)}
                  </p>
                </div>
                <div className="rounded-xl border border-border bg-neutral/40 p-3">
                  <p className="text-[11px] text-text-muted">
                    Chỉ số xếp hạng đầu tiên
                  </p>
                  <p className="mt-1 text-base font-bold text-on-surface tabular-nums">
                    {pctLabel(latestEval.run.mrr_score)}
                  </p>
                </div>
                <div className="rounded-xl border border-border bg-neutral/40 p-3">
                  <p className="text-[11px] text-text-muted">
                    Trỏ đúng phiên bản & trang
                  </p>
                  <p className="mt-1 text-base font-bold text-on-surface tabular-nums">
                    {pctLabel(latestEval.run.citation_exactness_rate)}
                  </p>
                </div>
                <div className="rounded-xl border border-border bg-neutral/40 p-3">
                  <p className="text-[11px] text-text-muted">
                    Cách ly phân quyền tài liệu
                  </p>
                  <p className="mt-1 text-base font-bold text-on-surface tabular-nums">
                    {pctLabel(latestEval.run.acl_isolation_pass_rate)}
                  </p>
                </div>
                <div className="rounded-xl border border-border bg-neutral/40 p-3">
                  <p className="text-[11px] text-text-muted">
                    Vô hiệu hóa tài liệu độc hại
                  </p>
                  <p className="mt-1 text-base font-bold text-on-surface tabular-nums">
                    {pctLabel(latestEval.run.injection_neutralization_rate)}
                  </p>
                </div>
              </div>

              <div className="overflow-x-auto rounded-xl border border-border">
                <table className="w-full text-left text-xs">
                  <thead className="bg-neutral/70 text-[11px] text-text-secondary">
                    <tr>
                      <th className="px-3 py-2 font-semibold">Mã</th>
                      <th className="px-3 py-2 font-semibold">Hạng mục</th>
                      <th className="px-3 py-2 font-semibold">Tình huống kiểm tra</th>
                      <th className="px-3 py-2 font-semibold">Kết quả</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-border/70">
                    {latestEval.cases.map((c) => (
                      <tr key={c.case_code} className="bg-surface">
                        <td className="px-3 py-2.5 font-mono font-semibold text-on-surface">
                          {c.case_code}
                        </td>
                        <td className="px-3 py-2.5 text-text-secondary">
                          {c.category_label_vi}
                        </td>
                        <td className="px-3 py-2.5">
                          <p className="font-medium text-on-surface">
                            {c.title_vi}
                          </p>
                          <p className="mt-0.5 text-[11px] text-text-muted">
                            {c.notes_vi}
                          </p>
                        </td>
                        <td className="px-3 py-2.5">
                          <Badge variant={c.passed ? "success" : "danger"}>
                            {c.passed ? "Đạt" : "Chưa đạt"}
                          </Badge>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>

              <p className="flex items-center gap-1.5 text-[11px] text-text-muted">
                <Clock className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
                <span>
                  Lần chạy gần nhất: {formatDateTimeVi(latestEval.run.created_at)} ·{" "}
                  {latestEval.run.limitation_note_vi}
                </span>
              </p>
            </div>
          ) : (
            <p className="mt-4 rounded-xl border border-dashed border-border bg-neutral/40 px-4 py-5 text-center text-xs text-text-muted">
              Chưa có kết quả kiểm định tìm kiếm tài liệu. Bấm &ldquo;Chạy bộ đánh giá tìm kiếm&rdquo; để kiểm tra toàn bộ 8 tình huống chuẩn (không tốn lượt gọi dịch vụ ngoài).
            </p>
          )}
        </section>
      ) : null}
    </div>
  );
}
