"use client";

import { useEffect, useState } from "react";
import {
  ChevronLeft,
  ChevronRight,
  Download,
  FileText,
  Loader2,
  X,
  ZoomIn,
} from "lucide-react";

export interface CskhAttachmentItem {
  attachment_id: string;
  original_filename: string;
  detected_mime?: string;
  size_bytes?: number;
  has_thumbnail?: boolean;
}

export function formatFileSizeVi(bytes?: number): string {
  if (!bytes || !Number.isFinite(bytes) || bytes <= 0) return "";
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(0)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

export function isImageAttachment(att: CskhAttachmentItem): boolean {
  if (att.has_thumbnail) return true;
  if (att.detected_mime?.startsWith("image/")) return true;
  return /\.(?:jpe?g|png|webp)$/i.test(att.original_filename);
}

export function buildCustomerAttachmentUrls(attachmentId: string) {
  const safeId = encodeURIComponent(attachmentId);
  return {
    thumbnailUrl: `/api/storefront/cskh/attachments/${safeId}/thumbnail`,
    inlineUrl: `/api/storefront/cskh/attachments/${safeId}/download?inline=1`,
    downloadUrl: `/api/storefront/cskh/attachments/${safeId}/download`,
  };
}

export function CskhMediaLightbox({
  images,
  activeIndex,
  onClose,
  onChangeIndex,
}: {
  images: CskhAttachmentItem[];
  activeIndex: number;
  onClose: () => void;
  onChangeIndex: (nextIndex: number) => void;
}) {
  const [loadedId, setLoadedId] = useState<string | null>(null);
  const current = images[activeIndex];
  const currentId = current?.attachment_id ?? "";
  const imgLoaded = loadedId === currentId;

  useEffect(() => {
    if (!current) return;
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        e.preventDefault();
        onClose();
      } else if (e.key === "ArrowLeft" && images.length > 1) {
        e.preventDefault();
        onChangeIndex((activeIndex - 1 + images.length) % images.length);
      } else if (e.key === "ArrowRight" && images.length > 1) {
        e.preventDefault();
        onChangeIndex((activeIndex + 1) % images.length);
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [activeIndex, current, images.length, onChangeIndex, onClose]);

  if (!current) return null;
  const urls = buildCustomerAttachmentUrls(current.attachment_id);

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-label={`Xem ảnh đính kèm: ${current.original_filename}`}
      data-testid="cskh-lightbox-modal"
      className="fixed inset-0 z-[70] flex flex-col bg-[#081A10]/90 backdrop-blur-md"
      onClick={onClose}
    >
      {/* Top toolbar */}
      <div
        className="flex items-center justify-between gap-3 border-b border-white/10 bg-[#081A10]/70 px-4 py-3 text-white sm:px-6"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="min-w-0">
          <p className="truncate text-sm font-semibold">{current.original_filename}</p>
          <p className="text-xs text-emerald-100/75 tabular-nums">
            {images.length > 1 ? `Ảnh ${activeIndex + 1} / ${images.length}` : "Ảnh minh chứng"}
            {current.size_bytes ? ` · ${formatFileSizeVi(current.size_bytes)}` : ""}
          </p>
        </div>
        <div className="flex shrink-0 items-center gap-2">
          <a
            href={urls.downloadUrl}
            download={current.original_filename}
            className="inline-flex min-h-[38px] items-center gap-1.5 rounded-full border border-white/25 bg-white/10 px-3.5 py-1.5 text-xs font-semibold text-white transition hover:bg-white/20"
          >
            <Download className="h-3.5 w-3.5" aria-hidden="true" />
            <span>Tải ảnh về</span>
          </a>
          <button
            type="button"
            onClick={onClose}
            aria-label="Đóng cửa sổ xem ảnh"
            className="inline-flex h-9 w-9 cursor-pointer items-center justify-center rounded-full border border-white/25 bg-white/10 text-white transition hover:bg-white/20"
          >
            <X className="h-4 w-4" aria-hidden="true" />
          </button>
        </div>
      </div>

      {/* Main image stage */}
      <div className="relative flex flex-1 items-center justify-center overflow-hidden p-4 sm:p-8">
        {images.length > 1 ? (
          <button
            type="button"
            aria-label="Ảnh trước"
            onClick={(e) => {
              e.stopPropagation();
              onChangeIndex((activeIndex - 1 + images.length) % images.length);
            }}
            className="absolute left-3 z-10 inline-flex h-11 w-11 cursor-pointer items-center justify-center rounded-full border border-white/20 bg-black/45 text-white transition hover:bg-black/70 sm:left-6"
          >
            <ChevronLeft className="h-5 w-5" aria-hidden="true" />
          </button>
        ) : null}

        <div
          className="relative flex max-h-full max-w-full items-center justify-center"
          onClick={(e) => e.stopPropagation()}
        >
          {!imgLoaded ? (
            <div className="flex h-48 w-48 items-center justify-center rounded-2xl bg-white/10 text-white">
              <Loader2 className="h-6 w-6 animate-spin" aria-hidden="true" />
            </div>
          ) : null}
          {/* eslint-disable-next-line @next/next/no-img-element */}
          <img
            key={current.attachment_id}
            src={urls.inlineUrl}
            alt={current.original_filename}
            onLoad={() => setLoadedId(current.attachment_id)}
            className={`max-h-[78vh] max-w-[90vw] rounded-2xl object-contain shadow-2xl transition-opacity duration-200 ${
              imgLoaded ? "opacity-100" : "hidden"
            }`}
          />
        </div>

        {images.length > 1 ? (
          <button
            type="button"
            aria-label="Ảnh tiếp theo"
            onClick={(e) => {
              e.stopPropagation();
              onChangeIndex((activeIndex + 1) % images.length);
            }}
            className="absolute right-3 z-10 inline-flex h-11 w-11 cursor-pointer items-center justify-center rounded-full border border-white/20 bg-black/45 text-white transition hover:bg-black/70 sm:right-6"
          >
            <ChevronRight className="h-5 w-5" aria-hidden="true" />
          </button>
        ) : null}
      </div>

      {/* Thumbnail filmstrip for multi-image messages */}
      {images.length > 1 ? (
        <div
          className="flex items-center justify-center gap-2 overflow-x-auto border-t border-white/10 bg-[#081A10]/70 px-4 py-3"
          onClick={(e) => e.stopPropagation()}
        >
          {images.map((img, idx) => {
            const thumb = buildCustomerAttachmentUrls(img.attachment_id).thumbnailUrl;
            const active = idx === activeIndex;
            return (
              <button
                key={img.attachment_id}
                type="button"
                onClick={() => onChangeIndex(idx)}
                className={`h-14 w-14 shrink-0 cursor-pointer overflow-hidden rounded-xl border-2 transition ${
                  active ? "border-[#4ADE80] ring-2 ring-[#4ADE80]/40" : "border-white/20 opacity-65 hover:opacity-100"
                }`}
              >
                {/* eslint-disable-next-line @next/next/no-img-element */}
                <img src={thumb} alt={img.original_filename} className="h-full w-full object-cover" />
              </button>
            );
          })}
        </div>
      ) : null}
    </div>
  );
}

export function CskhAttachmentGallery({
  attachments,
  onOpenLightbox,
  bubbleTone = "light",
}: {
  attachments: CskhAttachmentItem[];
  onOpenLightbox: (images: CskhAttachmentItem[], index: number) => void;
  bubbleTone?: "emerald" | "light";
}) {
  if (attachments.length === 0) return null;
  const images = attachments.filter(isImageAttachment);
  const files = attachments.filter((a) => !isImageAttachment(a));

  return (
    <div className="mt-2.5 space-y-2">
      {images.length > 0 ? (
        <div
          className={
            images.length === 1
              ? "max-w-[260px]"
              : images.length === 2
                ? "grid max-w-[340px] grid-cols-2 gap-2"
                : "grid max-w-[380px] grid-cols-2 gap-2 sm:grid-cols-3"
          }
        >
          {images.map((img, idx) => {
            const urls = buildCustomerAttachmentUrls(img.attachment_id);
            return (
              <button
                key={img.attachment_id}
                type="button"
                onClick={() => onOpenLightbox(images, idx)}
                data-testid={`cskh-inline-image-${img.attachment_id}`}
                className={`group relative block w-full cursor-pointer overflow-hidden rounded-xl border transition focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#15803D] ${
                  bubbleTone === "emerald"
                    ? "border-emerald-200/80 bg-white"
                    : "border-[#DCECE2] bg-white"
                } ${images.length === 1 ? "aspect-[4/3]" : "aspect-square"}`}
              >
                {/* eslint-disable-next-line @next/next/no-img-element */}
                <img
                  src={urls.thumbnailUrl}
                  alt={img.original_filename}
                  loading="lazy"
                  className="h-full w-full object-cover transition duration-300 group-hover:scale-[1.03]"
                />
                <span className="pointer-events-none absolute inset-0 flex items-center justify-center bg-[#081A10]/0 opacity-0 transition group-hover:bg-[#081A10]/35 group-hover:opacity-100">
                  <span className="inline-flex h-8 w-8 items-center justify-center rounded-full bg-white/95 text-[#0B5329] shadow">
                    <ZoomIn className="h-4 w-4" aria-hidden="true" />
                  </span>
                </span>
              </button>
            );
          })}
        </div>
      ) : null}

      {files.length > 0 ? (
        <div className="space-y-1.5">
          {files.map((file) => {
            const urls = buildCustomerAttachmentUrls(file.attachment_id);
            return (
              <div
                key={file.attachment_id}
                className="flex items-center justify-between gap-2.5 rounded-xl border border-[#DCECE2] bg-white px-3 py-2 text-xs text-[#0E2419] shadow-2xs"
              >
                <div className="flex min-w-0 items-center gap-2.5">
                  <span className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-red-50 text-red-600">
                    <FileText className="h-4 w-4" aria-hidden="true" />
                  </span>
                  <div className="min-w-0">
                    <p className="truncate font-semibold text-[#0E2419]">{file.original_filename}</p>
                    <p className="text-[11px] text-[#5D7367] tabular-nums">
                      Tài liệu PDF{file.size_bytes ? ` · ${formatFileSizeVi(file.size_bytes)}` : ""}
                    </p>
                  </div>
                </div>
                <a
                  href={urls.downloadUrl}
                  download={file.original_filename}
                  className="inline-flex shrink-0 items-center gap-1 rounded-lg border border-[#C7DDD0] bg-[#F7FAF8] px-2.5 py-1.5 text-[11px] font-semibold text-[#0B5329] transition hover:border-[#15803D] hover:bg-[#E9F7EE]"
                >
                  <Download className="h-3.5 w-3.5" aria-hidden="true" />
                  <span>Tải về</span>
                </a>
              </div>
            );
          })}
        </div>
      ) : null}
    </div>
  );
}

export interface StagedAttachmentEntry {
  localKey: string;
  attachment_id?: string;
  original_filename: string;
  detected_mime?: string;
  size_bytes?: number;
  has_thumbnail?: boolean;
  uploading?: boolean;
}

export function CskhStagedAttachmentStrip({
  items,
  onRemove,
  onPreviewImage,
}: {
  items: StagedAttachmentEntry[];
  onRemove: (entry: StagedAttachmentEntry) => void;
  onPreviewImage?: (images: CskhAttachmentItem[], index: number) => void;
}) {
  if (items.length === 0) return null;
  const readyImages: CskhAttachmentItem[] = items
    .filter((i): i is StagedAttachmentEntry & { attachment_id: string } => Boolean(i.attachment_id && !i.uploading))
    .filter((i) => isImageAttachment({ ...i, attachment_id: i.attachment_id }))
    .map((i) => ({
      attachment_id: i.attachment_id,
      original_filename: i.original_filename,
      detected_mime: i.detected_mime,
      size_bytes: i.size_bytes,
      has_thumbnail: i.has_thumbnail,
    }));

  return (
    <div className="flex flex-wrap gap-2.5 pt-2" data-testid="cskh-staged-strip">
      {items.map((item) => {
        const isImg = item.attachment_id
          ? isImageAttachment({
              attachment_id: item.attachment_id,
              original_filename: item.original_filename,
              detected_mime: item.detected_mime,
              has_thumbnail: item.has_thumbnail,
            })
          : /\.(?:jpe?g|png|webp)$/i.test(item.original_filename);

        if (item.uploading) {
          return (
            <div
              key={item.localKey}
              className="flex h-20 w-20 flex-col items-center justify-center gap-1 rounded-xl border border-dashed border-[#86EFAC] bg-[#F0FDF4] p-2 text-center"
            >
              <Loader2 className="h-4 w-4 animate-spin text-[#15803D]" aria-hidden="true" />
              <span className="w-full truncate text-[10px] font-medium text-[#166534]">
                Đang tải…
              </span>
            </div>
          );
        }

        if (isImg && item.attachment_id) {
          const urls = buildCustomerAttachmentUrls(item.attachment_id);
          const readyIdx = readyImages.findIndex((r) => r.attachment_id === item.attachment_id);
          return (
            <div
              key={item.localKey}
              className="group relative h-20 w-20 overflow-hidden rounded-xl border border-[#C7DDD0] bg-white shadow-2xs"
            >
              <button
                type="button"
                onClick={() => {
                  if (onPreviewImage && readyIdx >= 0) {
                    onPreviewImage(readyImages, readyIdx);
                  }
                }}
                className="h-full w-full cursor-pointer"
                title={`Xem trước ${item.original_filename}`}
              >
                {/* eslint-disable-next-line @next/next/no-img-element */}
                <img
                  src={urls.thumbnailUrl}
                  alt={item.original_filename}
                  className="h-full w-full object-cover"
                />
              </button>
              {item.size_bytes ? (
                <span className="pointer-events-none absolute inset-x-0 bottom-0 bg-gradient-to-t from-black/70 to-transparent px-1.5 py-0.5 text-[9px] font-medium text-white tabular-nums">
                  {formatFileSizeVi(item.size_bytes)}
                </span>
              ) : null}
              <button
                type="button"
                onClick={() => onRemove(item)}
                aria-label={`Gỡ tệp ${item.original_filename}`}
                data-testid={`cskh-remove-staged-${item.attachment_id}`}
                className="absolute top-1 right-1 inline-flex h-5 w-5 cursor-pointer items-center justify-center rounded-full bg-[#0E2419]/80 text-white transition hover:bg-red-600"
              >
                <X className="h-3 w-3" aria-hidden="true" />
              </button>
            </div>
          );
        }

        return (
          <div
            key={item.localKey}
            className="relative flex h-20 max-w-[185px] items-center gap-2 rounded-xl border border-[#C7DDD0] bg-[#F7FAF8] px-2.5 pr-7 text-xs"
          >
            <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg bg-red-50 text-red-600">
              <FileText className="h-4 w-4" aria-hidden="true" />
            </span>
            <div className="min-w-0">
              <p className="truncate font-semibold text-[#0E2419]">{item.original_filename}</p>
              <p className="text-[10px] text-[#5D7367] tabular-nums">
                PDF{item.size_bytes ? ` · ${formatFileSizeVi(item.size_bytes)}` : ""}
              </p>
            </div>
            <button
              type="button"
              onClick={() => onRemove(item)}
              aria-label={`Gỡ tệp ${item.original_filename}`}
              data-testid={item.attachment_id ? `cskh-remove-staged-${item.attachment_id}` : undefined}
              className="absolute top-1.5 right-1.5 inline-flex h-5 w-5 cursor-pointer items-center justify-center rounded-full bg-[#0E2419]/15 text-[#0E2419] transition hover:bg-red-600 hover:text-white"
            >
              <X className="h-3 w-3" aria-hidden="true" />
            </button>
          </div>
        );
      })}
    </div>
  );
}
