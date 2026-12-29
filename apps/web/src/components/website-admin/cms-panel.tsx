"use client";

import { useCallback, useEffect, useState } from "react";
import {
  ArrowDown,
  ArrowUp,
  CheckCircle2,
  ChevronLeft,
  ChevronRight,
  Code2,
  Eye,
  FileText,
  ImagePlus,
  Loader2,
  Monitor,
  Plus,
  RotateCcw,
  Save,
  Smartphone,
  Trash2,
} from "lucide-react";
import { useRealtimeDomains } from "@/lib/realtime/system-pulse-client";
import { adminFetch, type AdminOverviewData, type AdminProductsResponse } from "./api";
import { CONTENT_TYPE_VI, formatDateTimeVi, labelOrFallback } from "./labels";

interface CmsVersionRow {
  content_id: string;
  content_key: string;
  content_type: string;
  location_id: string | null;
  version_number: number;
  status: string;
  title: string;
  payload: Record<string, unknown>;
  published_at: string | null;
  created_at: string;
}

interface StoreOption {
  location_id: string;
  location_name: string;
}

interface CmsHeroSlide {
  id: string;
  eyebrow: string;
  title: string;
  subtitle: string;
  cta_label: string;
  cta_href: string;
  secondary_cta_label: string;
  secondary_cta_href: string;
  desktop_image_url: string;
  mobile_image_url: string;
}

interface CmsPromoBanner {
  id: string;
  title: string;
  subtitle: string;
  cta_label: string;
  cta_href: string;
  tone: "mint" | "amber" | "sage";
  image_url: string;
}

const SECTION_META: { key: string; label: string }[] = [
  { key: "hero", label: "Ảnh bìa chính" },
  { key: "service_strip", label: "Dải thông tin phục vụ" },
  { key: "categories", label: "Danh mục nổi bật" },
  { key: "promo_banners", label: "Ba ảnh nhóm hàng phụ" },
  { key: "highlights", label: "Sản phẩm nổi bật / bán chạy" },
  { key: "promotions", label: "Khối ưu đãi / khám phá" },
  { key: "shelves", label: "Các kệ hàng theo danh mục" },
  { key: "brands", label: "Thương hiệu phân phối" },
  { key: "why_us", label: "Vì sao chọn cửa hàng" },
  { key: "branches", label: "Chi nhánh phục vụ" },
];

const FALLBACK_CATEGORIES = [
  "Gạo và ngũ cốc đóng gói",
  "Sữa và sản phẩm sữa",
  "Đồ uống",
  "Mì và thực phẩm ăn liền",
  "Gia vị",
  "Bánh kẹo",
  "Đồ hộp",
  "Chăm sóc cá nhân",
  "Vệ sinh gia đình",
  "Đồ dùng gia đình",
];

const DEFAULT_SHELF_CATEGORIES = [
  "Gạo và ngũ cốc đóng gói",
  "Sữa và sản phẩm sữa",
  "Đồ uống",
  "Mì và thực phẩm ăn liền",
];

const DESKTOP_BANNER_PRESETS = [
  { label: "Ảnh bìa Noel — Cây thông động & sản phẩm bán lẻ", value: "/images/banners/hero-noel-desktop.webp" },
  { label: "Ảnh bìa 1 — Bếp gia đình & gạo sữa", value: "/images/banners/hero-desktop-1.webp" },
];

const MOBILE_BANNER_PRESETS = [
  { label: "Điện thoại, Noel — Cây thông động & sản phẩm bán lẻ", value: "/images/banners/hero-noel-mobile.webp" },
  { label: "Điện thoại 1 — Hàng thiết yếu", value: "/images/banners/hero-mobile-1.webp" },
];

const SUB_BANNER_PRESETS = [
  { label: "Phụ 1 — Gạo & thực phẩm khô", value: "/images/banners/promo-essentials.webp" },
  { label: "Phụ 2 — Sữa & đồ uống", value: "/images/banners/promo-dairy-drinks.webp" },
  { label: "Phụ 3 — Chăm sóc & vệ sinh", value: "/images/banners/promo-home-care.webp" },
];

function buildDefaultSlides(): CmsHeroSlide[] {
  return [
    {
      id: "slide-1",
      eyebrow: "Hàng thiết yếu cho gia đình",
      title: "Mua sắm dễ dàng\nĐủ đầy mỗi ngày",
      subtitle:
        "Thực phẩm, đồ uống, gia vị và đồ dùng gia đình — giá bán rõ ràng, tồn kho cập nhật theo từng chi nhánh.",
      cta_label: "Mua sắm ngay",
      cta_href: "/products",
      secondary_cta_label: "Xem chi nhánh",
      secondary_cta_href: "/stores",
      desktop_image_url: "/images/banners/hero-desktop-1.webp",
      mobile_image_url: "/images/banners/hero-mobile-1.webp",
    },
    {
      id: "slide-noel-2026",
      eyebrow: "Mùa Giáng sinh · Hàng thiết yếu & quà tặng",
      title: "Giáng sinh đủ đầy\nSắm trọn giỏ hàng nhà",
      subtitle:
        "Bánh quy bơ, sô cô la, trà cà phê, gạo thơm và gia vị thiết yếu — kiểm tra sẵn hàng và đặt nhanh tại chi nhánh gần bạn.",
      cta_label: "Sắm quà & bánh kẹo",
      cta_href: `/products?category=${encodeURIComponent("Bánh kẹo")}`,
      secondary_cta_label: "Tất cả sản phẩm",
      secondary_cta_href: "/products",
      desktop_image_url: "/images/banners/hero-noel-desktop.webp",
      mobile_image_url: "/images/banners/hero-noel-mobile.webp",
    },
  ];
}

function buildDefaultPromoBanners(): CmsPromoBanner[] {
  return [
    {
      id: "sub-1",
      title: "Thực phẩm thiết yếu\nCho bữa ăn trọn vẹn",
      subtitle: "Gạo, ngũ cốc và nguyên liệu nấu ăn hằng ngày.",
      cta_label: "Mua ngay",
      cta_href: `/products?category=${encodeURIComponent("Gạo và ngũ cốc đóng gói")}`,
      tone: "mint",
      image_url: "/images/banners/promo-essentials.webp",
    },
    {
      id: "sub-2",
      title: "Sữa & Đồ uống\nDinh dưỡng mỗi ngày",
      subtitle: "Sữa tươi, sữa hạt, trà và nước giải khát tiện lợi.",
      cta_label: "Khám phá ngay",
      cta_href: `/products?category=${encodeURIComponent("Sữa và sản phẩm sữa")}`,
      tone: "amber",
      image_url: "/images/banners/promo-dairy-drinks.webp",
    },
    {
      id: "sub-3",
      title: "Chăm sóc & Vệ sinh\nSạch sẽ mỗi ngày",
      subtitle: "Nước giặt, nước rửa bát và chăm sóc cá nhân.",
      cta_label: "Xem nhóm hàng",
      cta_href: `/products?category=${encodeURIComponent("Vệ sinh gia đình")}`,
      tone: "sage",
      image_url: "/images/banners/promo-home-care.webp",
    },
  ];
}

function resolveAdminPreviewImg(raw: string | undefined): string {
  const s = (raw ?? "").trim();
  if (!s) return "";
  if (s.startsWith("/api/storefront/cms-media/")) {
    return s.replace("/api/storefront/cms-media/", "/api/v1/storefront/cms-media/");
  }
  return s;
}

function moveArrayItem<T>(list: T[], idx: number, dir: -1 | 1): T[] {
  const next = [...list];
  const target = idx + dir;
  if (target < 0 || target >= next.length) return next;
  [next[idx], next[target]] = [next[target], next[idx]];
  return next;
}

function parseHomepagePayload(payload: Record<string, unknown> | undefined) {
  const defSlides = buildDefaultSlides();
  const defPromos = buildDefaultPromoBanners();
  const defOrder = SECTION_META.map((s) => s.key);
  if (!payload) {
    return {
      slides: defSlides,
      promoBanners: defPromos,
      sectionOrder: defOrder,
      hiddenSections: [] as string[],
      shelfCategories: DEFAULT_SHELF_CATEGORIES,
    };
  }

  let slides = defSlides;
  if (Array.isArray(payload.slides) && payload.slides.length > 0) {
    const parsed = payload.slides
      .filter((s): s is Record<string, unknown> => Boolean(s && typeof s === "object"))
      .map((s, idx) => ({
        id: typeof s.id === "string" && s.id.trim() ? s.id.trim() : `slide-${idx + 1}`,
        eyebrow: typeof s.eyebrow === "string" ? s.eyebrow : defSlides[idx % defSlides.length].eyebrow,
        title: typeof s.title === "string" && s.title.trim() ? s.title.trim() : defSlides[idx % defSlides.length].title,
        subtitle: typeof s.subtitle === "string" ? s.subtitle : defSlides[idx % defSlides.length].subtitle,
        cta_label: typeof s.cta_label === "string" && s.cta_label.trim() ? s.cta_label : "Mua sắm ngay",
        cta_href: typeof s.cta_href === "string" && s.cta_href.trim() ? s.cta_href : "/products",
        secondary_cta_label: typeof s.secondary_cta_label === "string" ? s.secondary_cta_label : "",
        secondary_cta_href: typeof s.secondary_cta_href === "string" ? s.secondary_cta_href : "/stores",
        desktop_image_url:
          typeof s.desktop_image_url === "string" && s.desktop_image_url.trim()
            ? s.desktop_image_url.trim()
            : defSlides[idx % defSlides.length].desktop_image_url,
        mobile_image_url:
          typeof s.mobile_image_url === "string" && s.mobile_image_url.trim()
            ? s.mobile_image_url.trim()
            : defSlides[idx % defSlides.length].mobile_image_url,
      }));
    if (parsed.length > 0) slides = parsed;
  } else if (typeof payload.hero_title === "string" && payload.hero_title.trim()) {
    const first = { ...defSlides[0] };
    first.title = payload.hero_title.trim();
    if (typeof payload.hero_subtitle === "string") first.subtitle = payload.hero_subtitle;
    if (typeof payload.cta_label === "string" && payload.cta_label.trim()) first.cta_label = payload.cta_label.trim();
    if (typeof payload.hero_image_url === "string" && payload.hero_image_url.trim()) {
      first.desktop_image_url =
        payload.hero_image_url === "/images/storefront-hero.webp"
          ? "/images/banners/hero-desktop-1.webp"
          : payload.hero_image_url.trim();
    }
    slides = [first, defSlides[1]];
  }

  let promoBanners = defPromos;
  if (Array.isArray(payload.promo_banners) && payload.promo_banners.length > 0) {
    promoBanners = payload.promo_banners
      .slice(0, 3)
      .filter((b): b is Record<string, unknown> => Boolean(b && typeof b === "object"))
      .map((b, idx) => {
        const d = defPromos[idx % defPromos.length];
        const rawTone = b.tone;
        const tone: "mint" | "amber" | "sage" =
          rawTone === "amber" || rawTone === "sage" ? rawTone : "mint";
        return {
          id: typeof b.id === "string" && b.id.trim() ? b.id : d.id,
          title: typeof b.title === "string" && b.title.trim() ? b.title : d.title,
          subtitle: typeof b.subtitle === "string" ? b.subtitle : d.subtitle,
          cta_label: typeof b.cta_label === "string" && b.cta_label.trim() ? b.cta_label : d.cta_label,
          cta_href: typeof b.cta_href === "string" && b.cta_href.trim() ? b.cta_href : d.cta_href,
          tone,
          image_url:
            typeof b.image_url === "string" && b.image_url.trim() ? b.image_url.trim() : d.image_url,
        };
      });
    while (promoBanners.length < 3) {
      promoBanners.push(defPromos[promoBanners.length]);
    }
  }

  const rawOrder = Array.isArray(payload.section_order)
    ? payload.section_order.filter((k): k is string => typeof k === "string" && defOrder.includes(k))
    : [];
  const sectionOrder = [...rawOrder, ...defOrder.filter((k) => !rawOrder.includes(k))];

  const hiddenSections = Array.isArray(payload.hidden_sections)
    ? payload.hidden_sections.filter((k): k is string => typeof k === "string")
    : [];

  const shelfCategories = Array.isArray(payload.shelf_categories)
    ? payload.shelf_categories.filter((c): c is string => typeof c === "string" && c.trim().length > 0)
    : DEFAULT_SHELF_CATEGORIES;

  return { slides, promoBanners, sectionOrder, hiddenSections, shelfCategories };
}

export function CmsPanel({ overview }: { overview: AdminOverviewData }) {
  const canChain = overview.capabilities.can_manage_chain;
  const [rows, setRows] = useState<CmsVersionRow[]>([]);
  const [stores, setStores] = useState<StoreOption[]>([]);
  const [categories, setCategories] = useState<string[]>(FALLBACK_CATEGORIES);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [uploadingSlot, setUploadingSlot] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const [mode, setMode] = useState<"structured" | "json">("structured");
  const [cmsType, setCmsType] = useState<"HOMEPAGE_BLOCKS" | "BRANCH_LOCAL_NOTICE">(
    canChain ? "HOMEPAGE_BLOCKS" : "BRANCH_LOCAL_NOTICE",
  );
  const [cmsKey, setCmsKey] = useState(canChain ? "homepage" : "");
  const [cmsTitle, setCmsTitle] = useState(
    canChain ? "Trang chủ bán hàng" : "Thông báo tại chi nhánh",
  );
  const [locationId, setLocationId] = useState("");

  // Structured HOMEPAGE_BLOCKS state
  const [slides, setSlides] = useState<CmsHeroSlide[]>(() => buildDefaultSlides());
  const [promoBanners, setPromoBanners] = useState<CmsPromoBanner[]>(() => buildDefaultPromoBanners());
  const [sectionOrder, setSectionOrder] = useState<string[]>(() => SECTION_META.map((s) => s.key));
  const [hiddenSections, setHiddenSections] = useState<string[]>([]);
  const [shelfCategories, setShelfCategories] = useState<string[]>(DEFAULT_SHELF_CATEGORIES);
  const [editorTab, setEditorTab] = useState<"hero" | "banners" | "layout">("hero");

  // Branch notice + JSON state
  const [noticeText, setNoticeText] = useState("");
  const [rawJson, setRawJson] = useState("");
  const [previewDoc, setPreviewDoc] = useState<CmsVersionRow | null>(null);
  const [previewViewport, setPreviewViewport] = useState<"desktop" | "mobile">("desktop");
  const [previewSlideIdx, setPreviewSlideIdx] = useState(0);
  const [mobileCmsPane, setMobileCmsPane] = useState<"edit" | "preview">("edit");

  const hydrateFromHomepageDoc = useCallback((doc: CmsVersionRow | undefined) => {
    const parsed = parseHomepagePayload(doc?.payload);
    setSlides(parsed.slides);
    setPromoBanners(parsed.promoBanners);
    setSectionOrder(parsed.sectionOrder);
    setHiddenSections(parsed.hiddenSections);
    setShelfCategories(parsed.shelfCategories);
  }, []);

  const loadData = useCallback(
    async (options?: { silent?: boolean }) => {
      if (!options?.silent) {
        setLoading(true);
        setError(null);
      }
      try {
        const [verRows, storeRows, prodMeta] = await Promise.all([
          adminFetch<CmsVersionRow[]>("/api/v1/commerce/admin/cms/versions"),
          adminFetch<StoreOption[]>("/api/v1/commerce/admin/stores").catch(() => []),
          adminFetch<AdminProductsResponse>(
            "/api/v1/commerce/admin/products?page=1&page_size=1",
          ).catch(() => null),
        ]);
        setRows(verRows);
        setStores(storeRows);
        if (prodMeta?.categories && prodMeta.categories.length > 0) {
          setCategories(prodMeta.categories);
        }
        if (!locationId && storeRows.length > 0) setLocationId(storeRows[0].location_id);
        if (!options?.silent) {
          const currentHome = verRows.find(
            (v) => v.content_key === "homepage" && v.status === "PUBLISHED",
          );
          hydrateFromHomepageDoc(currentHome);
        }
      } catch (e) {
        if (!options?.silent) {
          setError(
            e instanceof Error
              ? e.message
              : "Không thể tải danh sách phiên bản nội dung.",
          );
        }
      } finally {
        if (!options?.silent) {
          setLoading(false);
        }
      }
    },
    [hydrateFromHomepageDoc, locationId],
  );

  useRealtimeDomains(
    ["cms_storefront", "org_ops", "products_pricing"],
    useCallback(() => {
      if (saving || uploadingSlot) return;
      void loadData({ silent: true });
    }, [loadData, saving, uploadingSlot]),
  );

  useEffect(() => {
    let active = true;
    Promise.all([
      adminFetch<CmsVersionRow[]>("/api/v1/commerce/admin/cms/versions"),
      adminFetch<StoreOption[]>("/api/v1/commerce/admin/stores").catch(() => []),
      adminFetch<AdminProductsResponse>("/api/v1/commerce/admin/products?page=1&page_size=1").catch(
        () => null,
      ),
    ])
      .then(([verRows, storeRows, prodMeta]) => {
        if (!active) return;
        setRows(verRows);
        setStores(storeRows);
        if (prodMeta?.categories && prodMeta.categories.length > 0) {
          setCategories(prodMeta.categories);
        }
        if (storeRows.length > 0) setLocationId((prev) => prev || storeRows[0].location_id);
        const currentHome = verRows.find(
          (v) => v.content_key === "homepage" && v.status === "PUBLISHED",
        );
        hydrateFromHomepageDoc(currentHome);
        setError(null);
      })
      .catch((e) => {
        if (active) setError(e instanceof Error ? e.message : "Không thể tải danh sách phiên bản nội dung.");
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [hydrateFromHomepageDoc]);

  const linkChoices = [
    { label: "Tất cả sản phẩm (/products)", value: "/products" },
    { label: "Danh sách chi nhánh (/stores)", value: "/stores" },
    { label: "Sản phẩm yêu thích (/wishlist)", value: "/wishlist" },
    { label: "Hỗ trợ khách hàng (/support)", value: "/support" },
    ...categories.map((c) => ({
      label: `Danh mục: ${c}`,
      value: `/products?category=${encodeURIComponent(c)}`,
    })),
  ];

  async function uploadBannerFile(slotKey: string, file: File, onUploaded: (url: string) => void) {
    setUploadingSlot(slotKey);
    setError(null);
    try {
      const fd = new FormData();
      fd.append("file", file);
      const res = await adminFetch<{ url: string }>("/api/v1/commerce/admin/cms/banners/upload", {
        method: "POST",
        body: fd,
      });
      onUploaded(res.url);
      setNotice("Đã tải và tối ưu ảnh bìa thành công.");
    } catch (e) {
      setError(e instanceof Error ? e.message : "Không thể tải lên ảnh bìa.");
    } finally {
      setUploadingSlot(null);
    }
  }

  function buildPayload(): Record<string, unknown> | null {
    if (mode === "json") {
      try {
        const parsed = JSON.parse(rawJson) as unknown;
        if (!parsed || typeof parsed !== "object" || Array.isArray(parsed)) {
          throw new Error("NOT_OBJECT");
        }
        return parsed as Record<string, unknown>;
      } catch {
        setError("Nội dung sửa nâng cao chưa đúng định dạng.");
        return null;
      }
    }
    if (cmsType === "BRANCH_LOCAL_NOTICE" || !canChain) {
      if (!locationId) {
        setError("Vui lòng chọn chi nhánh áp dụng thông báo.");
        return null;
      }
      if (!noticeText.trim()) {
        setError("Vui lòng nhập nội dung thông báo chi nhánh.");
        return null;
      }
      return { notice_text: noticeText.trim() };
    }
    const first = slides[0] ?? buildDefaultSlides()[0];
    if (!first.title.trim()) {
      setError("Ảnh bìa chính đầu tiên phải có tiêu đề.");
      return null;
    }
    return {
      hero_title: first.title.trim(),
      hero_subtitle: first.subtitle.trim(),
      cta_label: first.cta_label.trim() || "Mua sắm ngay",
      hero_image_url: first.desktop_image_url.trim() || "/images/banners/hero-desktop-1.webp",
      slides: slides.map((s, idx) => ({
        id: s.id || `slide-${idx + 1}`,
        eyebrow: s.eyebrow.trim(),
        title: s.title.trim() || "Mua sắm dễ dàng\nĐủ đầy mỗi ngày",
        subtitle: s.subtitle.trim(),
        cta_label: s.cta_label.trim() || "Mua sắm ngay",
        cta_href: s.cta_href.trim() || "/products",
        ...(s.secondary_cta_label.trim()
          ? {
              secondary_cta_label: s.secondary_cta_label.trim(),
              secondary_cta_href: s.secondary_cta_href.trim() || "/stores",
            }
          : {}),
        desktop_image_url: s.desktop_image_url.trim() || "/images/banners/hero-desktop-1.webp",
        mobile_image_url: s.mobile_image_url.trim() || "/images/banners/hero-mobile-1.webp",
      })),
      promo_banners: promoBanners.map((b) => ({
        id: b.id,
        title: b.title.trim(),
        subtitle: b.subtitle.trim(),
        cta_label: b.cta_label.trim() || "Xem ngay",
        cta_href: b.cta_href.trim() || "/products",
        tone: b.tone,
        image_url: b.image_url.trim(),
      })),
      section_order: sectionOrder,
      hidden_sections: hiddenSections,
      shelf_categories: shelfCategories,
    };
  }

  async function saveDraft(andPublish: boolean) {
    setError(null);
    setNotice(null);
    const payloadObj = buildPayload();
    if (!payloadObj) return;
    const effectiveType = canChain ? cmsType : "BRANCH_LOCAL_NOTICE";
    const effectiveKey =
      effectiveType === "BRANCH_LOCAL_NOTICE"
        ? `branch-notice-${locationId.toLowerCase()}`
        : cmsKey.trim().toLowerCase() || "homepage";

    setSaving(true);
    try {
      const draft = await adminFetch<{ content_id: string; version_number: number }>(
        "/api/v1/commerce/admin/cms/drafts",
        {
          method: "POST",
          body: JSON.stringify({
            content_key: effectiveKey,
            content_type: effectiveType,
            location_id: effectiveType === "BRANCH_LOCAL_NOTICE" ? locationId : null,
            title: cmsTitle.trim() || "Bản cập nhật nội dung",
            payload: payloadObj,
          }),
        },
      );
      if (andPublish) {
        await adminFetch(
          `/api/v1/commerce/admin/cms/versions/${encodeURIComponent(draft.content_id)}/publish`,
          { method: "POST" },
        );
        setNotice(`Đã lưu và xuất bản phiên bản v${draft.version_number}.`);
      } else {
        setNotice(`Đã tạo bản nháp v${draft.version_number}.`);
      }
      await loadData();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Không thể lưu nội dung trang bán hàng.");
    } finally {
      setSaving(false);
    }
  }

  async function publishVersion(id: string) {
    setError(null);
    try {
      await adminFetch(`/api/v1/commerce/admin/cms/versions/${encodeURIComponent(id)}/publish`, {
        method: "POST",
      });
      setNotice("Đã xuất bản phiên bản nội dung.");
      await loadData();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Không thể xuất bản phiên bản.");
    }
  }

  async function rollbackVersion(id: string) {
    setError(null);
    try {
      await adminFetch(`/api/v1/commerce/admin/cms/versions/${encodeURIComponent(id)}/rollback`, {
        method: "POST",
      });
      setNotice("Đã khôi phục nội dung về phiên bản đã chọn.");
      await loadData();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Không thể khôi phục phiên bản.");
    }
  }

  const safePreviewSlideIdx = slides.length > 0 ? previewSlideIdx % slides.length : 0;
  const activePreviewSlide = slides[safePreviewSlideIdx] ?? buildDefaultSlides()[0];

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-[#E3EDE7] bg-white p-5">
        <div>
          <h2 className="flex items-center gap-2 text-base font-bold text-[#0E2419]">
            <FileText className="h-4 w-4 text-[#15803D]" aria-hidden="true" />
            Nội dung trang chủ &amp; thông báo chi nhánh
          </h2>
          <p className="mt-0.5 text-xs text-[#5D7367]">
            {canChain
              ? "Tùy chỉnh ảnh bìa, thứ tự khối trang chủ và xem trước trước khi xuất bản."
              : "Chỉnh sửa thông báo hiển thị tại chi nhánh phụ trách."}
          </p>
        </div>
        <div className="inline-flex rounded-xl border border-[#C7DDD0] bg-[#F7FAF8] p-0.5 text-xs font-semibold">
          <button
            type="button"
            onClick={() => setMode("structured")}
            className={`rounded-lg px-3 py-1.5 transition ${
              mode === "structured" ? "bg-white text-[#15803D] shadow-xs" : "text-[#5D7367]"
            }`}
          >
            Biểu mẫu trực quan
          </button>
          <button
            type="button"
            onClick={() => {
              const p = buildPayload();
              if (p) setRawJson(JSON.stringify(p, null, 2));
              setMode("json");
            }}
            className={`inline-flex items-center gap-1 rounded-lg px-3 py-1.5 transition ${
              mode === "json" ? "bg-white text-[#15803D] shadow-xs" : "text-[#5D7367]"
            }`}
          >
            <Code2 className="h-3.5 w-3.5" aria-hidden="true" />
            Sửa nâng cao
          </button>
        </div>
      </div>

      {error ? (
        <div className="rounded-xl border border-[#FECACA] bg-[#FEF2F2] px-4 py-3 text-xs font-medium text-[#B91C1C]">
          {error}
        </div>
      ) : null}
      {notice ? (
        <div className="flex items-center gap-1.5 rounded-xl border border-[#B7E4C7] bg-[#E9F7EE] px-4 py-3 text-xs font-medium text-[#15803D]">
          <CheckCircle2 className="h-4 w-4 shrink-0" aria-hidden="true" />
          {notice}
        </div>
      ) : null}

      {/* Mobile & Tablet (<1280px) Editor vs Live Preview Toggle */}
      <div className="grid grid-cols-2 gap-1 rounded-xl border border-[#C7DDD0] bg-[#F7FAF8] p-1 text-xs font-bold xl:hidden">
        <button
          type="button"
          onClick={() => setMobileCmsPane("edit")}
          className={`inline-flex min-h-[38px] items-center justify-center gap-1.5 rounded-lg transition ${
            mobileCmsPane === "edit" ? "bg-white text-[#15803D] shadow-xs" : "text-[#3E5649]"
          }`}
        >
          <FileText className="h-3.5 w-3.5" aria-hidden="true" />
          Soạn thảo nội dung
        </button>
        <button
          type="button"
          onClick={() => setMobileCmsPane("preview")}
          className={`inline-flex min-h-[38px] items-center justify-center gap-1.5 rounded-lg transition ${
            mobileCmsPane === "preview" ? "bg-white text-[#15803D] shadow-xs" : "text-[#3E5649]"
          }`}
        >
          <Eye className="h-3.5 w-3.5" aria-hidden="true" />
          Xem trước giao diện
        </button>
      </div>

      <div className="grid gap-5 xl:grid-cols-12">
        {/* Editor Column */}
        <section
          className={`space-y-4 rounded-2xl border border-[#E3EDE7] bg-white p-4 sm:p-5 xl:col-span-7 ${
            mobileCmsPane === "edit" ? "block" : "hidden xl:block"
          }`}
        >
          <div className="grid gap-3 sm:grid-cols-2">
            <label className="block text-xs font-semibold text-[#3E5649]">
              Loại nội dung
              <select
                value={canChain ? cmsType : "BRANCH_LOCAL_NOTICE"}
                onChange={(e) => {
                  const val = e.target.value as "HOMEPAGE_BLOCKS" | "BRANCH_LOCAL_NOTICE";
                  setCmsType(val);
                  if (val === "HOMEPAGE_BLOCKS") {
                    setCmsKey("homepage");
                    setCmsTitle("Trang chủ bán hàng");
                  } else {
                    setCmsTitle("Thông báo tại chi nhánh");
                  }
                }}
                className="mt-1 h-10 w-full rounded-xl border border-[#C7DDD0] bg-white px-3 text-base text-[#0E2419] focus:border-[#15803D] focus:outline-none sm:h-9 sm:text-xs"
              >
                {canChain ? <option value="HOMEPAGE_BLOCKS">Ảnh bìa &amp; bố cục trang chủ</option> : null}
                <option value="BRANCH_LOCAL_NOTICE">Thông báo riêng của chi nhánh</option>
              </select>
            </label>

            <label className="block text-xs font-semibold text-[#3E5649]">
              Tên phiên bản
              <input
                value={cmsTitle}
                onChange={(e) => setCmsTitle(e.target.value)}
                className="mt-1 h-10 w-full rounded-xl border border-[#C7DDD0] bg-white px-3 text-base text-[#0E2419] focus:border-[#15803D] focus:outline-none sm:h-9 sm:text-xs"
              />
            </label>
          </div>

          {(!canChain || cmsType === "BRANCH_LOCAL_NOTICE") ? (
            <label className="block text-xs font-semibold text-[#3E5649]">
              Chọn chi nhánh áp dụng
              <select
                value={locationId}
                onChange={(e) => setLocationId(e.target.value)}
                className="mt-1 h-10 w-full rounded-xl border border-[#C7DDD0] bg-white px-3 text-base text-[#0E2419] focus:border-[#15803D] focus:outline-none sm:h-9 sm:text-xs"
              >
                {stores.map((s) => (
                  <option key={s.location_id} value={s.location_id}>
                    {s.location_name}
                  </option>
                ))}
              </select>
            </label>
          ) : null}

          {mode === "structured" ? (
            canChain && cmsType === "HOMEPAGE_BLOCKS" ? (
              <div className="space-y-4">
                {/* Editor section tabs */}
                <div className="flex flex-wrap gap-1.5 border-b border-[#E3EDE7] pb-2.5 text-xs font-semibold">
                  {(
                    [
                      ["hero", `Ảnh bìa chính (${slides.length})`],
                      ["banners", "3 ảnh phụ"],
                      ["layout", "Thứ tự khối & Kệ hàng"],
                    ] as const
                  ).map(([k, lbl]) => (
                    <button
                      key={k}
                      type="button"
                      onClick={() => setEditorTab(k)}
                      className={`rounded-xl px-3 py-1.5 transition ${
                        editorTab === k
                          ? "bg-[#15803D] text-white"
                          : "bg-[#F7FAF8] text-[#3E5649] hover:bg-[#E9F7EE] hover:text-[#15803D]"
                      }`}
                    >
                      {lbl}
                    </button>
                  ))}
                </div>

                {editorTab === "hero" ? (
                  <div className="space-y-4">
                    {slides.map((sl, idx) => (
                      <div key={sl.id || idx} className="space-y-3 rounded-2xl border border-[#E3EDE7] bg-[#F7FAF8] p-4">
                        <div className="flex items-center justify-between gap-2">
                          <p className="text-xs font-extrabold text-[#0B5329]">Ảnh bìa #{idx + 1}</p>
                          <div className="flex items-center gap-1">
                            <button
                              type="button"
                              aria-label="Di chuyển ảnh bìa lên"
                              disabled={idx === 0}
                              onClick={() => setSlides((prev) => moveArrayItem(prev, idx, -1))}
                              className="rounded-lg border border-[#C7DDD0] bg-white p-1 text-[#3E5649] disabled:opacity-40"
                            >
                              <ArrowUp className="h-3.5 w-3.5" aria-hidden="true" />
                            </button>
                            <button
                              type="button"
                              aria-label="Di chuyển ảnh bìa xuống"
                              disabled={idx === slides.length - 1}
                              onClick={() => setSlides((prev) => moveArrayItem(prev, idx, 1))}
                              className="rounded-lg border border-[#C7DDD0] bg-white p-1 text-[#3E5649] disabled:opacity-40"
                            >
                              <ArrowDown className="h-3.5 w-3.5" aria-hidden="true" />
                            </button>
                            {slides.length > 1 ? (
                              <button
                                type="button"
                                aria-label="Xóa ảnh bìa"
                                onClick={() => setSlides((prev) => prev.filter((_, i) => i !== idx))}
                                className="rounded-lg border border-[#FECACA] bg-white p-1 text-[#B91C1C]"
                              >
                                <Trash2 className="h-3.5 w-3.5" aria-hidden="true" />
                              </button>
                            ) : null}
                          </div>
                        </div>

                        <div className="grid gap-2.5 sm:grid-cols-2">
                          <label className="block text-[11px] font-semibold text-[#3E5649]">
                            Nhãn nhỏ phía trên
                            <input
                              value={sl.eyebrow}
                              onChange={(e) =>
                                setSlides((prev) =>
                                  prev.map((row, i) => (i === idx ? { ...row, eyebrow: e.target.value } : row)),
                                )
                              }
                              className="mt-1 h-10 w-full rounded-lg border border-[#C7DDD0] bg-white px-2.5 text-base focus:border-[#15803D] focus:outline-none sm:h-8 sm:text-xs"
                            />
                          </label>
                          <label className="block text-[11px] font-semibold text-[#3E5649]">
                            Nút hành động chính
                            <input
                              value={sl.cta_label}
                              onChange={(e) =>
                                setSlides((prev) =>
                                  prev.map((row, i) => (i === idx ? { ...row, cta_label: e.target.value } : row)),
                                )
                              }
                              className="mt-1 h-10 w-full rounded-lg border border-[#C7DDD0] bg-white px-2.5 text-base focus:border-[#15803D] focus:outline-none sm:h-8 sm:text-xs"
                            />
                          </label>
                        </div>

                        <label className="block text-[11px] font-semibold text-[#3E5649]">
                          Tiêu đề ảnh bìa (hỗ trợ xuống dòng)
                          <textarea
                            rows={2}
                            value={sl.title}
                            onChange={(e) =>
                              setSlides((prev) =>
                                prev.map((row, i) => (i === idx ? { ...row, title: e.target.value } : row)),
                              )
                            }
                            className="mt-1 w-full rounded-lg border border-[#C7DDD0] bg-white px-2.5 py-1.5 text-base focus:border-[#15803D] focus:outline-none sm:text-xs"
                          />
                        </label>

                        <label className="block text-[11px] font-semibold text-[#3E5649]">
                          Mô tả ngắn
                          <textarea
                            rows={2}
                            value={sl.subtitle}
                            onChange={(e) =>
                              setSlides((prev) =>
                                prev.map((row, i) => (i === idx ? { ...row, subtitle: e.target.value } : row)),
                              )
                            }
                            className="mt-1 w-full rounded-lg border border-[#C7DDD0] bg-white px-2.5 py-1.5 text-base focus:border-[#15803D] focus:outline-none sm:text-xs"
                          />
                        </label>

                        <div className="grid gap-2.5 sm:grid-cols-2">
                          <label className="block text-[11px] font-semibold text-[#3E5649]">
                            Đích liên kết nút chính
                            <select
                              value={linkChoices.some((l) => l.value === sl.cta_href) ? sl.cta_href : "__custom"}
                              onChange={(e) => {
                                const val = e.target.value;
                                if (val !== "__custom") {
                                  setSlides((prev) =>
                                    prev.map((row, i) => (i === idx ? { ...row, cta_href: val } : row)),
                                  );
                                }
                              }}
                              className="mt-1 h-10 w-full rounded-lg border border-[#C7DDD0] bg-white px-2 text-base focus:border-[#15803D] focus:outline-none sm:h-8 sm:text-xs"
                            >
                              {linkChoices.map((ch) => (
                                <option key={ch.value} value={ch.value}>
                                  {ch.label}
                                </option>
                              ))}
                              <option value="__custom">Đường dẫn nội bộ khác</option>
                            </select>
                            <input
                              value={sl.cta_href}
                              onChange={(e) =>
                                setSlides((prev) =>
                                  prev.map((row, i) => (i === idx ? { ...row, cta_href: e.target.value } : row)),
                                )
                              }
                              className="mt-1 h-10 w-full rounded-lg border border-[#C7DDD0] bg-white px-2.5 font-mono text-base sm:h-8 sm:text-[11px]"
                            />
                          </label>

                          <label className="block text-[11px] font-semibold text-[#3E5649]">
                            Nút phụ (tùy chọn) &amp; liên kết
                            <input
                              value={sl.secondary_cta_label}
                              placeholder="Ví dụ: Xem chi nhánh"
                              onChange={(e) =>
                                setSlides((prev) =>
                                  prev.map((row, i) =>
                                    i === idx ? { ...row, secondary_cta_label: e.target.value } : row,
                                  ),
                                )
                              }
                              className="mt-1 h-10 w-full rounded-lg border border-[#C7DDD0] bg-white px-2.5 text-base sm:h-8 sm:text-xs"
                            />
                            <input
                              value={sl.secondary_cta_href}
                              placeholder="/stores"
                              onChange={(e) =>
                                setSlides((prev) =>
                                  prev.map((row, i) =>
                                    i === idx ? { ...row, secondary_cta_href: e.target.value } : row,
                                  ),
                                )
                              }
                              className="mt-1 h-10 w-full rounded-lg border border-[#C7DDD0] bg-white px-2.5 font-mono text-base sm:h-8 sm:text-[11px]"
                            />
                          </label>
                        </div>

                        {/* Separate Desktop & Mobile Banner Image Inputs + Upload */}
                        <div className="grid gap-3 pt-1 sm:grid-cols-2">
                          <div className="space-y-1.5 rounded-xl border border-[#DCECE2] bg-white p-2.5">
                            <span className="flex items-center gap-1 text-[11px] font-bold text-[#0E2419]">
                              <Monitor className="h-3.5 w-3.5 text-[#15803D]" aria-hidden="true" />
                              Ảnh bìa trên máy tính
                            </span>
                            <select
                              value={
                                DESKTOP_BANNER_PRESETS.some((p) => p.value === sl.desktop_image_url)
                                  ? sl.desktop_image_url
                                  : "__custom"
                              }
                              onChange={(e) => {
                                if (e.target.value !== "__custom") {
                                  setSlides((prev) =>
                                    prev.map((row, i) =>
                                      i === idx ? { ...row, desktop_image_url: e.target.value } : row,
                                    ),
                                  );
                                }
                              }}
                              className="h-10 w-full rounded-lg border border-[#C7DDD0] px-2 text-base sm:h-8 sm:text-[11px]"
                            >
                              {DESKTOP_BANNER_PRESETS.map((p) => (
                                <option key={p.value} value={p.value}>
                                  {p.label}
                                </option>
                              ))}
                              <option value="__custom">Ảnh tải lên / đường dẫn tùy chọn</option>
                            </select>
                            <div className="flex gap-1.5">
                              <input
                                value={sl.desktop_image_url}
                                onChange={(e) =>
                                  setSlides((prev) =>
                                    prev.map((row, i) =>
                                      i === idx ? { ...row, desktop_image_url: e.target.value } : row,
                                    ),
                                  )
                                }
                                className="h-10 min-w-0 flex-1 rounded-lg border border-[#C7DDD0] px-2 font-mono text-base sm:h-8 sm:text-[11px]"
                              />
                              <label className="inline-flex h-8 cursor-pointer items-center gap-1 rounded-lg bg-[#E9F7EE] px-2.5 text-[11px] font-semibold text-[#15803D] hover:bg-[#DCFCE7]">
                                {uploadingSlot === `hero-d-${idx}` ? (
                                  <Loader2 className="h-3.5 w-3.5 animate-spin" aria-hidden="true" />
                                ) : (
                                  <ImagePlus className="h-3.5 w-3.5" aria-hidden="true" />
                                )}
                                Tải lên
                                <input
                                  type="file"
                                  accept="image/jpeg,image/png,image/webp"
                                  className="hidden"
                                  onChange={(e) => {
                                    const f = e.target.files?.[0];
                                    if (f) {
                                      void uploadBannerFile(`hero-d-${idx}`, f, (url) => {
                                        setSlides((prev) =>
                                          prev.map((row, i) =>
                                            i === idx ? { ...row, desktop_image_url: url } : row,
                                          ),
                                        );
                                      });
                                    }
                                    e.target.value = "";
                                  }}
                                />
                              </label>
                            </div>
                          </div>

                          <div className="space-y-1.5 rounded-xl border border-[#DCECE2] bg-white p-2.5">
                            <span className="flex items-center gap-1 text-[11px] font-bold text-[#0E2419]">
                              <Smartphone className="h-3.5 w-3.5 text-[#15803D]" aria-hidden="true" />
                              Ảnh bìa riêng cho điện thoại
                            </span>
                            <select
                              value={
                                MOBILE_BANNER_PRESETS.some((p) => p.value === sl.mobile_image_url)
                                  ? sl.mobile_image_url
                                  : "__custom"
                              }
                              onChange={(e) => {
                                if (e.target.value !== "__custom") {
                                  setSlides((prev) =>
                                    prev.map((row, i) =>
                                      i === idx ? { ...row, mobile_image_url: e.target.value } : row,
                                    ),
                                  );
                                }
                              }}
                              className="h-10 w-full rounded-lg border border-[#C7DDD0] px-2 text-base sm:h-8 sm:text-[11px]"
                            >
                              {MOBILE_BANNER_PRESETS.map((p) => (
                                <option key={p.value} value={p.value}>
                                  {p.label}
                                </option>
                              ))}
                              <option value="__custom">Ảnh tải lên / đường dẫn tùy chọn</option>
                            </select>
                            <div className="flex gap-1.5">
                              <input
                                value={sl.mobile_image_url}
                                onChange={(e) =>
                                  setSlides((prev) =>
                                    prev.map((row, i) =>
                                      i === idx ? { ...row, mobile_image_url: e.target.value } : row,
                                    ),
                                  )
                                }
                                className="h-10 min-w-0 flex-1 rounded-lg border border-[#C7DDD0] px-2 font-mono text-base sm:h-8 sm:text-[11px]"
                              />
                              <label className="inline-flex h-8 cursor-pointer items-center gap-1 rounded-lg bg-[#E9F7EE] px-2.5 text-[11px] font-semibold text-[#15803D] hover:bg-[#DCFCE7]">
                                {uploadingSlot === `hero-m-${idx}` ? (
                                  <Loader2 className="h-3.5 w-3.5 animate-spin" aria-hidden="true" />
                                ) : (
                                  <ImagePlus className="h-3.5 w-3.5" aria-hidden="true" />
                                )}
                                Tải lên
                                <input
                                  type="file"
                                  accept="image/jpeg,image/png,image/webp"
                                  className="hidden"
                                  onChange={(e) => {
                                    const f = e.target.files?.[0];
                                    if (f) {
                                      void uploadBannerFile(`hero-m-${idx}`, f, (url) => {
                                        setSlides((prev) =>
                                          prev.map((row, i) =>
                                            i === idx ? { ...row, mobile_image_url: url } : row,
                                          ),
                                        );
                                      });
                                    }
                                    e.target.value = "";
                                  }}
                                />
                              </label>
                            </div>
                          </div>
                        </div>
                      </div>
                    ))}

                    {slides.length < 4 ? (
                      <button
                        type="button"
                        onClick={() =>
                          setSlides((prev) => [
                            ...prev,
                            {
                              ...buildDefaultSlides()[0],
                              id: `slide-${Date.now()}`,
                              eyebrow: "Khám phá nhóm hàng mới",
                              title: "Sản phẩm tiện ích\nGiá niêm yết minh bạch",
                            },
                          ])
                        }
                        className="inline-flex h-9 items-center gap-1.5 rounded-xl border border-dashed border-[#15803D] bg-[#E9F7EE]/50 px-3.5 text-xs font-bold text-[#15803D] hover:bg-[#E9F7EE]"
                      >
                        <Plus className="h-3.5 w-3.5" aria-hidden="true" />
                        Thêm ảnh bìa (tối đa 4)
                      </button>
                    ) : null}
                  </div>
                ) : editorTab === "banners" ? (
                  <div className="space-y-3">
                    {promoBanners.map((b, idx) => (
                      <div key={b.id} className="space-y-2.5 rounded-2xl border border-[#E3EDE7] bg-[#F7FAF8] p-3.5">
                        <div className="flex items-center justify-between gap-2">
                          <span className="text-xs font-extrabold text-[#0B5329]">Ảnh phụ #{idx + 1}</span>
                          <select
                            aria-label={`Tông màu ảnh phụ ${idx + 1}`}
                            value={b.tone}
                            onChange={(e) =>
                              setPromoBanners((prev) =>
                                prev.map((row, i) =>
                                  i === idx
                                    ? { ...row, tone: e.target.value as "mint" | "amber" | "sage" }
                                    : row,
                                ),
                              )
                            }
                            className="h-9 rounded-lg border border-[#C7DDD0] bg-white px-2 text-base font-semibold sm:h-7 sm:text-[11px]"
                          >
                            <option value="mint">Xanh bạc hà</option>
                            <option value="amber">Vàng ấm</option>
                            <option value="sage">Xanh lá nhạt</option>
                          </select>
                        </div>

                        <div className="grid gap-2 sm:grid-cols-2">
                          <input
                            value={b.title}
                            onChange={(e) =>
                              setPromoBanners((prev) =>
                                prev.map((row, i) => (i === idx ? { ...row, title: e.target.value } : row)),
                              )
                            }
                            placeholder="Tiêu đề ảnh phụ"
                            className="h-10 rounded-lg border border-[#C7DDD0] bg-white px-2.5 text-base sm:h-8 sm:text-xs"
                          />
                          <input
                            value={b.cta_label}
                            onChange={(e) =>
                              setPromoBanners((prev) =>
                                prev.map((row, i) => (i === idx ? { ...row, cta_label: e.target.value } : row)),
                              )
                            }
                            placeholder="Nhãn nút"
                            className="h-10 rounded-lg border border-[#C7DDD0] bg-white px-2.5 text-base sm:h-8 sm:text-xs"
                          />
                        </div>

                        <input
                          value={b.subtitle}
                          onChange={(e) =>
                            setPromoBanners((prev) =>
                              prev.map((row, i) => (i === idx ? { ...row, subtitle: e.target.value } : row)),
                            )
                          }
                          placeholder="Mô tả ngắn"
                          className="h-10 w-full rounded-lg border border-[#C7DDD0] bg-white px-2.5 text-base sm:h-8 sm:text-xs"
                        />

                        <div className="grid gap-2 sm:grid-cols-2">
                          <select
                            aria-label={`Liên kết ảnh phụ ${idx + 1}`}
                            value={linkChoices.some((l) => l.value === b.cta_href) ? b.cta_href : "/products"}
                            onChange={(e) =>
                              setPromoBanners((prev) =>
                                prev.map((row, i) => (i === idx ? { ...row, cta_href: e.target.value } : row)),
                              )
                            }
                            className="h-10 rounded-lg border border-[#C7DDD0] bg-white px-2 text-base sm:h-8 sm:text-xs"
                          >
                            {linkChoices.map((ch) => (
                              <option key={ch.value} value={ch.value}>
                                {ch.label}
                              </option>
                            ))}
                          </select>

                          <div className="flex gap-1.5">
                            <select
                              aria-label={`Chọn ảnh có sẵn cho ảnh phụ ${idx + 1}`}
                              value={
                                SUB_BANNER_PRESETS.some((p) => p.value === b.image_url) ? b.image_url : "__custom"
                              }
                              onChange={(e) => {
                                if (e.target.value !== "__custom") {
                                  setPromoBanners((prev) =>
                                    prev.map((row, i) =>
                                      i === idx ? { ...row, image_url: e.target.value } : row,
                                    ),
                                  );
                                }
                              }}
                              className="h-10 min-w-0 flex-1 rounded-lg border border-[#C7DDD0] bg-white px-2 text-base sm:h-8 sm:text-[11px]"
                            >
                              {SUB_BANNER_PRESETS.map((p) => (
                                <option key={p.value} value={p.value}>
                                  {p.label}
                                </option>
                              ))}
                              <option value="__custom">Ảnh tải lên</option>
                            </select>
                            <label className="inline-flex h-8 shrink-0 cursor-pointer items-center gap-1 rounded-lg bg-[#E9F7EE] px-2.5 text-[11px] font-semibold text-[#15803D]">
                              {uploadingSlot === `sub-${idx}` ? (
                                <Loader2 className="h-3.5 w-3.5 animate-spin" aria-hidden="true" />
                              ) : (
                                <ImagePlus className="h-3.5 w-3.5" aria-hidden="true" />
                              )}
                              Tải ảnh
                              <input
                                type="file"
                                accept="image/jpeg,image/png,image/webp"
                                className="hidden"
                                onChange={(e) => {
                                  const f = e.target.files?.[0];
                                  if (f) {
                                    void uploadBannerFile(`sub-${idx}`, f, (url) => {
                                      setPromoBanners((prev) =>
                                        prev.map((row, i) => (i === idx ? { ...row, image_url: url } : row)),
                                      );
                                    });
                                  }
                                  e.target.value = "";
                                }}
                              />
                            </label>
                          </div>
                        </div>
                      </div>
                    ))}
                  </div>
                ) : (
                  <div className="space-y-4">
                    <div>
                      <p className="text-xs font-extrabold text-[#0B5329]">Thứ tự &amp; ẩn/hiện các khối trang chủ</p>
                      <div className="mt-2 space-y-1.5">
                        {sectionOrder.map((key, idx) => {
                          const meta = SECTION_META.find((m) => m.key === key);
                          const isHidden = hiddenSections.includes(key);
                          return (
                            <div
                              key={key}
                              className="flex items-center justify-between gap-2 rounded-xl border border-[#E3EDE7] bg-[#F7FAF8] px-3 py-2 text-xs"
                            >
                              <label className="flex cursor-pointer items-center gap-2 font-medium text-[#0E2419]">
                                <input
                                  type="checkbox"
                                  checked={!isHidden}
                                  onChange={(e) =>
                                    setHiddenSections((prev) =>
                                      e.target.checked ? prev.filter((x) => x !== key) : [...prev, key],
                                    )
                                  }
                                  className="h-4 w-4 accent-[#15803D]"
                                />
                                <span>{meta?.label ?? key}</span>
                              </label>
                              <div className="flex items-center gap-1">
                                <button
                                  type="button"
                                  disabled={idx === 0}
                                  onClick={() => setSectionOrder((prev) => moveArrayItem(prev, idx, -1))}
                                  className="rounded-lg border border-[#C7DDD0] bg-white p-1 disabled:opacity-40"
                                >
                                  <ArrowUp className="h-3.5 w-3.5" aria-hidden="true" />
                                </button>
                                <button
                                  type="button"
                                  disabled={idx === sectionOrder.length - 1}
                                  onClick={() => setSectionOrder((prev) => moveArrayItem(prev, idx, 1))}
                                  className="rounded-lg border border-[#C7DDD0] bg-white p-1 disabled:opacity-40"
                                >
                                  <ArrowDown className="h-3.5 w-3.5" aria-hidden="true" />
                                </button>
                              </div>
                            </div>
                          );
                        })}
                      </div>
                    </div>

                    <div className="border-t border-[#E3EDE7] pt-3">
                      <p className="text-xs font-extrabold text-[#0B5329]">Các kệ sản phẩm theo danh mục trên trang chủ</p>
                      <div className="mt-2 grid grid-cols-2 gap-1.5">
                        {categories.map((cat) => {
                          const checked = shelfCategories.includes(cat);
                          return (
                            <label
                              key={cat}
                              className={`flex cursor-pointer items-center gap-2 rounded-xl border px-2.5 py-2 text-xs ${
                                checked ? "border-[#15803D] bg-[#E9F7EE] font-semibold text-[#0B5329]" : "border-[#E3EDE7] text-[#3E5649]"
                              }`}
                            >
                              <input
                                type="checkbox"
                                checked={checked}
                                onChange={(e) =>
                                  setShelfCategories((prev) =>
                                    e.target.checked ? [...prev, cat] : prev.filter((c) => c !== cat),
                                  )
                                }
                                className="h-4 w-4 accent-[#15803D]"
                              />
                              <span className="truncate">{cat}</span>
                            </label>
                          );
                        })}
                      </div>
                    </div>
                  </div>
                )}
              </div>
            ) : (
              <label className="block text-xs font-semibold text-[#3E5649]">
                Nội dung thông báo chi nhánh
                <textarea
                  rows={4}
                  value={noticeText}
                  onChange={(e) => setNoticeText(e.target.value)}
                  placeholder="Ví dụ: Nhận đơn trực tuyến trong giờ mở cửa, đối soát và giao theo lịch chi nhánh."
                  className="mt-1 w-full rounded-xl border border-[#C7DDD0] px-3 py-2 text-base focus:border-[#15803D] focus:outline-none sm:text-xs"
                />
              </label>
            )
          ) : (
            <label className="block text-xs font-semibold text-[#3E5649]">
              Cấu trúc JSON
              <textarea
                rows={12}
                value={rawJson}
                onChange={(e) => setRawJson(e.target.value)}
                className="mt-1 w-full rounded-xl border border-[#C7DDD0] bg-[#F7FAF8] p-3 font-mono text-xs focus:border-[#15803D] focus:outline-none"
              />
            </label>
          )}

          <div className="flex flex-wrap gap-2 border-t border-[#E3EDE7] pt-3">
            <button
              type="button"
              disabled={saving}
              onClick={() => void saveDraft(false)}
              className="inline-flex h-9 items-center gap-1.5 rounded-xl border border-[#C7DDD0] bg-white px-4 text-xs font-semibold text-[#0E2419] hover:bg-[#EFF8F2] disabled:opacity-50"
            >
              <Save className="h-3.5 w-3.5" aria-hidden="true" />
              Lưu bản nháp
            </button>
            <button
              type="button"
              disabled={saving}
              onClick={() => void saveDraft(true)}
              className="inline-flex h-9 items-center gap-1.5 rounded-xl bg-[#15803D] px-4 text-xs font-bold text-white hover:bg-[#126B32] disabled:opacity-50"
            >
              {saving ? (
                <Loader2 className="h-3.5 w-3.5 animate-spin" aria-hidden="true" />
              ) : (
                <CheckCircle2 className="h-3.5 w-3.5" aria-hidden="true" />
              )}
              Lưu &amp; xuất bản ngay
            </button>
          </div>
        </section>

        {/* Live Desktop / Mobile Preview Column */}
        <section
          className={`space-y-3 rounded-2xl border border-[#E3EDE7] bg-white p-4 sm:p-5 xl:col-span-5 ${
            mobileCmsPane === "preview" ? "block" : "hidden xl:block"
          }`}
        >
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h3 className="flex items-center gap-1.5 text-sm font-extrabold text-[#0E2419]">
              <Eye className="h-4 w-4 text-[#15803D]" aria-hidden="true" />
              Xem trước trước khi xuất bản
            </h3>
            {canChain && cmsType === "HOMEPAGE_BLOCKS" ? (
              <div className="inline-flex rounded-xl border border-[#C7DDD0] bg-[#F7FAF8] p-0.5 text-[11px] font-semibold">
                <button
                  type="button"
                  onClick={() => setPreviewViewport("desktop")}
                  className={`inline-flex items-center gap-1 rounded-lg px-2.5 py-1 ${
                    previewViewport === "desktop" ? "bg-white text-[#15803D] shadow-2xs" : "text-[#5D7367]"
                  }`}
                >
                  <Monitor className="h-3.5 w-3.5" aria-hidden="true" />
                  Máy tính
                </button>
                <button
                  type="button"
                  onClick={() => setPreviewViewport("mobile")}
                  className={`inline-flex items-center gap-1 rounded-lg px-2.5 py-1 ${
                    previewViewport === "mobile" ? "bg-white text-[#15803D] shadow-2xs" : "text-[#5D7367]"
                  }`}
                >
                  <Smartphone className="h-3.5 w-3.5" aria-hidden="true" />
                  Điện thoại
                </button>
              </div>
            ) : null}
          </div>

          {canChain && cmsType === "HOMEPAGE_BLOCKS" ? (
            previewViewport === "desktop" ? (
              <div className="space-y-3">
                <div className="relative flex min-h-[210px] overflow-hidden rounded-2xl border border-[#D6EAD9] bg-[#F2FAF4]">
                  {resolveAdminPreviewImg(activePreviewSlide.desktop_image_url) ? (
                    <img
                      src={resolveAdminPreviewImg(activePreviewSlide.desktop_image_url)}
                      alt={activePreviewSlide.title}
                      loading="lazy"
                      decoding="async"
                      className="absolute inset-0 h-full w-full object-cover object-right"
                    />
                  ) : null}
                  <div className="pointer-events-none absolute inset-y-0 left-0 w-[64%] bg-gradient-to-r from-[#F2FAF4]/95 via-[#F2FAF4]/75 to-transparent" />
                  <div className="relative z-10 flex w-[64%] flex-col justify-center p-4">
                    {activePreviewSlide.eyebrow ? (
                      <span className="w-fit rounded-full border border-[#B7E4C7] bg-white/95 px-2.5 py-0.5 text-[10px] font-semibold text-[#15803D]">
                        {activePreviewSlide.eyebrow}
                      </span>
                    ) : null}
                    <p className="mt-1.5 whitespace-pre-line text-base font-extrabold leading-tight text-[#0B5329]">
                      {activePreviewSlide.title}
                    </p>
                    <p className="mt-1 line-clamp-2 text-[11px] text-[#3E5649]">{activePreviewSlide.subtitle}</p>
                    <span className="mt-2.5 inline-flex h-7 w-fit items-center rounded-full bg-[#15803D] px-3 text-[11px] font-bold text-white">
                      {activePreviewSlide.cta_label || "Mua sắm ngay"}
                    </span>
                  </div>
                  {slides.length > 1 ? (
                    <div className="absolute bottom-2.5 right-2.5 z-10 flex items-center gap-1">
                      <button
                        type="button"
                        aria-label="Ảnh bìa trước"
                        onClick={() => setPreviewSlideIdx((i) => (i - 1 + slides.length) % slides.length)}
                        className="flex h-6 w-6 items-center justify-center rounded-full bg-white/95 text-[#0E2419] shadow-2xs"
                      >
                        <ChevronLeft className="h-3.5 w-3.5" aria-hidden="true" />
                      </button>
                      <button
                        type="button"
                        aria-label="Ảnh bìa sau"
                        onClick={() => setPreviewSlideIdx((i) => (i + 1) % slides.length)}
                        className="flex h-6 w-6 items-center justify-center rounded-full bg-white/95 text-[#0E2419] shadow-2xs"
                      >
                        <ChevronRight className="h-3.5 w-3.5" aria-hidden="true" />
                      </button>
                    </div>
                  ) : null}
                </div>

                <div className="grid grid-cols-3 gap-2">
                  {promoBanners.map((b) => (
                    <div key={b.id} className="relative overflow-hidden rounded-xl border border-[#DCECE2] bg-[#EFF8F2] p-2">
                      {resolveAdminPreviewImg(b.image_url) ? (
                        <img
                          src={resolveAdminPreviewImg(b.image_url)}
                          alt={b.title}
                          loading="lazy"
                          decoding="async"
                          className="h-14 w-full rounded-lg object-cover"
                        />
                      ) : null}
                      <p className="mt-1.5 line-clamp-2 text-[10.5px] font-bold leading-tight text-[#0B5329]">
                        {b.title.replace(/\n/g, " ")}
                      </p>
                    </div>
                  ))}
                </div>
              </div>
            ) : (
              <div className="mx-auto w-full max-w-[300px] overflow-hidden rounded-3xl border-2 border-[#DCECE2] bg-[#F7FAF8] shadow-sm">
                <div className="bg-gradient-to-b from-[#EDF8F0] to-[#F5FBF7] p-3.5">
                  <span className="inline-block rounded-full border border-[#B7E4C7] bg-white px-2 py-0.5 text-[10px] font-semibold text-[#15803D]">
                    {activePreviewSlide.eyebrow || "Hàng thiết yếu"}
                  </span>
                  <p className="mt-1.5 whitespace-pre-line text-sm font-extrabold leading-tight text-[#0B5329]">
                    {activePreviewSlide.title}
                  </p>
                  <p className="mt-1 line-clamp-2 text-[11px] text-[#3E5649]">{activePreviewSlide.subtitle}</p>
                  <span className="mt-2 inline-flex h-7 items-center rounded-full bg-[#15803D] px-3 text-[10px] font-bold text-white">
                    {activePreviewSlide.cta_label || "Mua sắm ngay"}
                  </span>
                </div>
                {resolveAdminPreviewImg(activePreviewSlide.mobile_image_url) ? (
                  <img
                    src={resolveAdminPreviewImg(activePreviewSlide.mobile_image_url)}
                    alt={activePreviewSlide.title}
                    loading="lazy"
                    decoding="async"
                    className="h-28 w-full object-cover object-bottom"
                  />
                ) : null}
              </div>
            )
          ) : (
            <div className="rounded-xl border border-[#FDE68A] bg-[#FFFBEB] p-4 text-xs text-[#92400E]">
              {noticeText.trim() || "Nội dung thông báo chi nhánh sẽ hiển thị tại đây."}
            </div>
          )}

          {previewDoc ? (
            <div className="rounded-xl border border-[#E3EDE7] bg-[#F7FAF8] p-3 text-xs">
              <p className="font-semibold text-[#0E2419]">
                Đang xem phiên bản v{previewDoc.version_number}: {previewDoc.title}
              </p>
              <pre className="mt-2 max-h-40 overflow-auto font-mono text-[11px] text-[#3E5649]">
                {JSON.stringify(previewDoc.payload, null, 2)}
              </pre>
            </div>
          ) : null}
        </section>
      </div>

      {/* Versions history */}
      <section className="rounded-2xl border border-[#E3EDE7] bg-white p-5">
        <h3 className="text-sm font-extrabold text-[#0E2419]">Lịch sử phiên bản</h3>
        {loading ? (
          <p className="mt-3 text-xs text-[#5D7367]">Đang tải lịch sử…</p>
        ) : rows.length === 0 ? (
          <p className="mt-3 text-xs text-[#5D7367]">Chưa có phiên bản nội dung nào được lưu.</p>
        ) : (
          <div className="mt-3 overflow-x-auto">
            <table className="w-full min-w-[640px] text-left text-xs">
              <thead className="border-b border-[#E3EDE7] text-[#5D7367]">
                <tr>
                  <th className="py-2 pr-3 font-semibold">Khóa</th>
                  <th className="py-2 pr-3 font-semibold">Loại</th>
                  <th className="py-2 pr-3 font-semibold">Phiên bản</th>
                  <th className="py-2 pr-3 font-semibold">Trạng thái</th>
                  <th className="py-2 pr-3 font-semibold">Cập nhật</th>
                  <th className="py-2 text-right font-semibold">Thao tác</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#EEF5F0]">
                {rows.map((v) => (
                  <tr key={v.content_id}>
                    <td className="py-2.5 pr-3 font-mono text-[11px] text-[#3E5649]">{v.content_key}</td>
                    <td className="py-2.5 pr-3 text-[#3E5649]">
                      {labelOrFallback(CONTENT_TYPE_VI, v.content_type)}
                    </td>
                    <td className="py-2.5 pr-3 font-semibold text-[#0E2419]">
                      v{v.version_number} · {v.title}
                    </td>
                    <td className="py-2.5 pr-3">
                      <span
                        className={`rounded-full px-2 py-0.5 text-[11px] font-semibold ${
                          v.status === "PUBLISHED"
                            ? "bg-[#DCFCE7] text-[#15803D]"
                            : v.status === "DRAFT"
                              ? "bg-[#FFFBEB] text-[#B45309]"
                              : "bg-[#F1F6F3] text-[#5D7367]"
                        }`}
                      >
                        {v.status === "PUBLISHED" ? "Đang dùng" : v.status === "DRAFT" ? "Bản nháp" : "Lưu trữ"}
                      </span>
                    </td>
                    <td className="py-2.5 pr-3 text-[#5D7367]">
                      {formatDateTimeVi(v.published_at ?? v.created_at)}
                    </td>
                    <td className="py-2.5 text-right">
                      <div className="inline-flex items-center gap-1.5">
                        <button
                          type="button"
                          onClick={() => setPreviewDoc(v)}
                          className="rounded-lg border border-[#C7DDD0] px-2.5 py-1 text-[11px] font-semibold text-[#3E5649] hover:bg-[#EFF8F2]"
                        >
                          Xem
                        </button>
                        {v.status === "DRAFT" ? (
                          <button
                            type="button"
                            onClick={() => void publishVersion(v.content_id)}
                            className="rounded-lg bg-[#15803D] px-2.5 py-1 text-[11px] font-semibold text-white hover:bg-[#126B32]"
                          >
                            Xuất bản
                          </button>
                        ) : v.status === "ARCHIVED" ? (
                          <button
                            type="button"
                            onClick={() => void rollbackVersion(v.content_id)}
                            className="inline-flex items-center gap-1 rounded-lg border border-[#C7DDD0] px-2.5 py-1 text-[11px] font-semibold text-[#0E2419] hover:bg-[#EFF8F2]"
                          >
                            <RotateCcw className="h-3 w-3" aria-hidden="true" />
                            Khôi phục
                          </button>
                        ) : null}
                      </div>
                    </td>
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
