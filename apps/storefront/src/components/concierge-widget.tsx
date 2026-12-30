"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import {
  Headphones,
  Loader2,
  MapPin,
  Package,
  Plus,
  SendHorizontal,
  ShoppingBag,
  X,
} from "lucide-react";
import {
  formatVnd,
  storefrontMediaUrl,
  type ConciergeHistoryTurn,
  type ProductCardItem,
} from "@/lib/api";
import { snapshotFromProductCard } from "@/lib/guest-cart";
import { AiLuminaOrb, type AiLuminaOrbState } from "./ai-lumina-orb";
import { useCartMotion } from "./cart-motion-provider";
import { useStorefront } from "./storefront-provider";

const QUICK_CHIPS: readonly string[] = [
  "Món nào đắt nhất shop?",
  "Đang có ưu đãi gì?",
  "Bộ gội xả giảm rụng tóc",
  "Nấu mì Ý cho 2 người",
  "Đồ ăn sáng dưới 150k",
  "Đồ dùng chăm bé",
  "Nồi lẩu Thái gia đình",
];

interface ConciergeChatMessage {
  id: string;
  role: "user" | "assistant";
  text: string;
  products?: ProductCardItem[];
  streaming?: boolean;
  statusNote?: string | null;
  error?: boolean;
}

const WELCOME_MSG: ConciergeChatMessage = {
  id: "welcome",
  role: "assistant",
  text: "Chào bạn! Mình là Trợ lý Tư vấn Đi chợ. Bạn cứ hỏi về sản phẩm, giá, ưu đãi, cơ sở, giao hàng, hoặc cho mình biết món cần nấu và ngân sách — mình tìm ngay hàng đang còn tại chi nhánh giúp bạn nhé!",
};

export function ConciergeWidget() {
  const pathname = usePathname();
  const { selectedLocationId, selectedStore, addToCart, showToast } = useStorefront();
  const { triggerFlyToCart, triggerCascadeFlyToCart } = useCartMotion();

  const [open, setOpen] = useState(false);
  const [compactFab, setCompactFab] = useState(false);
  const [fabHovered, setFabHovered] = useState(false);
  const [messages, setMessages] = useState<ConciergeChatMessage[]>([WELCOME_MSG]);
  const [draft, setDraft] = useState("");
  const [streaming, setStreaming] = useState(false);
  const [addingSku, setAddingSku] = useState<string | null>(null);
  const [addingSetMsgId, setAddingSetMsgId] = useState<string | null>(null);

  const listEndRef = useRef<HTMLDivElement | null>(null);
  const inputRef = useRef<HTMLInputElement | null>(null);
  const abortRef = useRef<AbortController | null>(null);

  const isPdp = pathname.startsWith("/products/") && pathname !== "/products";
  const hideBottomNav =
    pathname === "/cart" ||
    pathname === "/checkout" ||
    isPdp;

  // Hide mobile floating badge on transactional/auth/chat pages so VietQR, checkout CTAs, and forms are never obstructed
  const hideMobileFab =
    pathname === "/cart" ||
    pathname === "/checkout" ||
    pathname === "/login" ||
    pathname === "/register" ||
    pathname === "/support" ||
    pathname.startsWith("/orders/");

  const activeStreamingMsg = [...messages].reverse().find((m) => m.role === "assistant" && m.streaming);
  const headerOrbState: AiLuminaOrbState = activeStreamingMsg
    ? activeStreamingMsg.text.trim().length === 0
      ? "thinking"
      : "streaming"
    : "idle";

  // Auto-collapse FAB pill into a compact crystal jewel orb when scrolling deeply so Mobile content stays unobstructed
  useEffect(() => {
    const onScroll = () => {
      setCompactFab(window.scrollY > 240);
    };
    onScroll();
    window.addEventListener("scroll", onScroll, { passive: true });
    return () => window.removeEventListener("scroll", onScroll);
  }, []);

  useEffect(() => {
    if (!open) return;
    const onEsc = (e: KeyboardEvent) => {
      if (e.key === "Escape") setOpen(false);
    };
    document.addEventListener("keydown", onEsc);
    const focusTimer = window.setTimeout(() => inputRef.current?.focus(), 140);
    return () => {
      document.removeEventListener("keydown", onEsc);
      window.clearTimeout(focusTimer);
    };
  }, [open]);

  useEffect(() => {
    if (!open) return;
    listEndRef.current?.scrollIntoView({ behavior: "smooth", block: "end" });
  }, [messages, open]);

  useEffect(() => {
    return () => {
      abortRef.current?.abort();
    };
  }, []);

  const sendPrompt = useCallback(
    async (rawText: string) => {
      const cleaned = rawText.trim().slice(0, 500);
      if (cleaned.length < 2 || streaming) return;

      const history: ConciergeHistoryTurn[] = messages
        .filter((m) => m.id !== "welcome" && !m.error && m.text.trim().length > 0)
        .slice(-4)
        .map((m) => ({ role: m.role, content: m.text.slice(0, 450) }));

      const userId = `u_${Date.now()}`;
      const botId = `a_${Date.now() + 1}`;
      setDraft("");
      setStreaming(true);
      setMessages((prev) => [
        ...prev,
        { id: userId, role: "user", text: cleaned },
        {
          id: botId,
          role: "assistant",
          text: "",
          streaming: true,
          statusNote: "Đang kiểm tra tồn kho thực tế tại chi nhánh…",
        },
      ]);

      abortRef.current?.abort();
      const ctrl = new AbortController();
      abortRef.current = ctrl;

      try {
        const res = await fetch("/api/storefront/concierge/chat/stream", {
          method: "POST",
          credentials: "same-origin",
          headers: {
            "Content-Type": "application/json",
            Accept: "text/event-stream",
          },
          body: JSON.stringify({
            message: cleaned,
            location_id: selectedLocationId || null,
            history,
          }),
          signal: ctrl.signal,
        });

        if (!res.ok || !res.body) {
          let errMsg = "Trợ lý chọn hàng đang tạm bận. Bạn thử hỏi lại sau vài giây nhé.";
          try {
            const parsed = (await res.json()) as { message?: string };
            if (parsed?.message) errMsg = parsed.message;
          } catch {
            // Keep default friendly copy
          }
          setMessages((prev) =>
            prev.map((m) =>
              m.id === botId
                ? { ...m, text: errMsg, streaming: false, statusNote: null, error: true }
                : m,
            ),
          );
          setStreaming(false);
          return;
        }

        const reader = res.body.getReader();
        const decoder = new TextDecoder("utf-8");
        let buffer = "";
        let curEvent = "message";

        const processBlock = (block: string) => {
          const lines = block.split(/\r?\n/);
          let eventName = curEvent;
          const dataLines: string[] = [];
          for (const line of lines) {
            if (line.startsWith("event:")) {
              eventName = line.slice(6).trim();
            } else if (line.startsWith("data:")) {
              dataLines.push(line.slice(5).trim());
            }
          }
          curEvent = "message";
          if (!dataLines.length) return;
          let payload: Record<string, unknown>;
          try {
            payload = JSON.parse(dataLines.join("\n")) as Record<string, unknown>;
          } catch {
            return;
          }

          if (eventName === "status") {
            const note = typeof payload.message_vi === "string" ? payload.message_vi : null;
            setMessages((prev) =>
              prev.map((m) => (m.id === botId ? { ...m, statusNote: note } : m)),
            );
          } else if (eventName === "delta") {
            const piece = typeof payload.text === "string" ? payload.text : "";
            if (!piece) return;
            setMessages((prev) =>
              prev.map((m) =>
                m.id === botId ? { ...m, text: m.text + piece, statusNote: null } : m,
              ),
            );
          } else if (eventName === "products") {
            const items = Array.isArray(payload.items) ? (payload.items as ProductCardItem[]) : [];
            setMessages((prev) =>
              prev.map((m) => (m.id === botId ? { ...m, products: items } : m)),
            );
          } else if (eventName === "done") {
            setMessages((prev) =>
              prev.map((m) =>
                m.id === botId ? { ...m, streaming: false, statusNote: null } : m,
              ),
            );
          }
        };

        while (true) {
          const { done, value } = await reader.read();
          if (done) break;
          buffer += decoder.decode(value, { stream: true });
          const blocks = buffer.split(/\r?\n\r?\n/);
          buffer = blocks.pop() ?? "";
          for (const blk of blocks) {
            if (blk.trim()) processBlock(blk);
          }
        }
        if (buffer.trim()) {
          processBlock(buffer);
        }
        setMessages((prev) =>
          prev.map((m) => (m.id === botId ? { ...m, streaming: false, statusNote: null } : m)),
        );
      } catch (err) {
        if (err instanceof DOMException && err.name === "AbortError") return;
        setMessages((prev) =>
          prev.map((m) =>
            m.id === botId
              ? {
                  ...m,
                  text: "Kết nối trợ lý bị gián đoạn. Bạn thử gửi lại câu hỏi nhé.",
                  streaming: false,
                  statusNote: null,
                  error: true,
                }
              : m,
          ),
        );
      } finally {
        setStreaming(false);
      }
    },
    [messages, selectedLocationId, streaming],
  );

  const handleAddCard = async (
    card: ProductCardItem,
    buttonEl: HTMLButtonElement,
  ) => {
    if (addingSku) return;
    const imgUrl = storefrontMediaUrl(card.primary_image_url);
    const minQty = Math.max(1, card.min_order_qty || 1);
    const sourceEl = buttonEl.closest("[data-concierge-card]")?.querySelector("img") ?? buttonEl;
    const flight = triggerFlyToCart({
      imageUrl: imgUrl,
      sourceElement: sourceEl,
      fallbackText: card.product_name,
      deltaCount: minQty,
    });
    setAddingSku(card.sku);
    const res = await addToCart(card.sku, minQty, null, {
      snapshot: snapshotFromProductCard(card),
    });
    setAddingSku(null);
    if (!res.ok) {
      flight.releaseEarly();
    }
  };

  const handleAddSet = async (
    msgId: string,
    cards: ProductCardItem[],
    containerBtn: HTMLButtonElement,
  ) => {
    if (addingSetMsgId || cards.length === 0) return;
    const simpleCards = cards.filter((c) => !c.has_variants);
    if (simpleCards.length === 0) return;
    setAddingSetMsgId(msgId);
    const cardNodes = Array.from(
      containerBtn
        .closest("[data-concierge-products]")
        ?.querySelectorAll("[data-concierge-card]") ?? [],
    );
    const totalDelta = simpleCards.reduce((acc, c) => acc + Math.max(1, c.min_order_qty || 1), 0);
    const cascade = triggerCascadeFlyToCart(
      simpleCards.slice(0, 4).map((c, idx) => ({
        imageUrl: storefrontMediaUrl(c.primary_image_url),
        sourceElement:
          (cardNodes[idx]?.querySelector("img") as HTMLElement | null) ??
          (cardNodes[idx] as HTMLElement | null) ??
          containerBtn,
        fallbackText: c.product_name,
      })),
      totalDelta,
    );

    let added = 0;
    for (const c of simpleCards) {
      const res = await addToCart(c.sku, Math.max(1, c.min_order_qty || 1), null, {
        snapshot: snapshotFromProductCard(c),
        silentToast: true,
      });
      if (res.ok) added += 1;
    }
    setAddingSetMsgId(null);
    if (added > 0) {
      showToast(`Đã thêm ${added} món từ gợi ý vào giỏ hàng.`, "success");
    } else {
      cascade.releaseEarly();
    }
  };

  return (
    <>
      {/* Flagship 3D Pearl-Glass Smart Chat Concierge FAB (Compact 46x46 Emerald Badge on Mobile, Full Pill on Desktop) */}
      {!open ? (
        <button
          type="button"
          data-testid="sf-concierge-fab"
          aria-label="Mở Trợ lý AI tư vấn đi chợ"
          onClick={() => setOpen(true)}
          onMouseEnter={() => setFabHovered(true)}
          onMouseLeave={() => setFabHovered(false)}
          onFocus={() => setFabHovered(true)}
          onBlur={() => setFabHovered(false)}
          className={`fixed right-3.5 z-40 items-center justify-center rounded-full border transition-all duration-250 ease-out hover:-translate-y-0.5 active:scale-[0.96] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#15803D] focus-visible:ring-offset-2 md:right-5 ${
            hideMobileFab ? "hidden md:inline-flex" : "inline-flex"
          } ${
            isPdp
              ? "bottom-[82px] md:bottom-5"
              : hideBottomNav
                ? "bottom-4 md:bottom-5"
                : "bottom-[72px] md:bottom-5"
          } h-[46px] w-[46px] border-[#F5D076]/60 bg-[#0A311D] p-1 shadow-[0_12px_26px_-6px_rgba(7,35,22,0.52)] ${
            compactFab
              ? "md:h-[54px] md:w-[54px] md:border-[#F5D076]/55 md:bg-[#0A311D] md:p-1"
              : "md:h-[56px] md:w-auto md:gap-2.5 md:border-[#CBEAD6] md:bg-white/96 md:pl-1.5 md:pr-4 md:text-[#0E2419] md:shadow-[0_14px_34px_-8px_rgba(11,59,34,0.28)] md:hover:border-[#86EFAC] dark:md:border-[#2A4A39] dark:md:bg-[#13221B]/95 dark:md:text-[#F1F7F4]"
          }`}
        >
          <span className="relative inline-flex items-center justify-center">
            <AiLuminaOrb
              size="sm"
              state={fabHovered ? "hover" : "idle"}
              testId="sf-concierge-fab-orb"
            />
            <span
              aria-hidden="true"
              className="soft-breathe-dot absolute -right-0.5 -top-0.5 h-2.5 w-2.5 rounded-full bg-[#22C55E] ring-2 ring-[#0A311D] md:hidden"
            />
          </span>
          {!compactFab ? (
            <span className="hidden flex-col items-start text-left leading-none md:flex">
              <span className="flex items-center gap-1.5 text-[10px] font-bold text-[#15803D] dark:text-[#86EFAC]">
                <span
                  aria-hidden="true"
                  className="soft-breathe-dot h-1.5 w-1.5 rounded-full bg-[#16A34A] dark:bg-[#4ADE80]"
                />
                <span>Trợ lý AI trực tuyến</span>
              </span>
              <span className="mt-1 whitespace-nowrap text-[12.5px] font-extrabold tracking-tight text-[#0E2419] dark:text-white">
                Hỏi món &amp; Tư vấn ngay
              </span>
            </span>
          ) : null}
        </button>
      ) : null}

      {/* Frosted Glass Concierge Window (Desktop 408x576 popup / Mobile 85dvh bottom sheet) */}
      {open ? (
        <div className="fixed inset-0 z-50 flex items-end justify-end md:pointer-events-none md:p-5">
          {/* Mobile backdrop */}
          <div
            aria-hidden="true"
            onClick={() => setOpen(false)}
            className="sf-backdrop-fade-in fixed inset-0 bg-[#0E2419]/45 md:hidden"
          />

          <section
            role="dialog"
            aria-modal="true"
            aria-label="Trợ lý AI tư vấn đi chợ"
            data-testid="sf-concierge-dialog"
            className="sf-concierge-sheet-up md:sf-concierge-pop pointer-events-auto relative z-10 flex h-[85dvh] max-h-[85dvh] w-full flex-col overflow-hidden rounded-t-3xl border border-[#22643E]/35 bg-white/98 shadow-[0_24px_64px_-15px_rgba(7,29,19,0.45)] dark:border-[#2B4938] dark:bg-[#101A15]/98 md:h-[576px] md:max-h-[calc(100vh-40px)] md:w-[408px] md:rounded-3xl"
          >
            {/* Frosted Velvet Emerald Header with Living AiLuminaOrb */}
            <header className="relative flex items-center justify-between gap-2 overflow-hidden border-b border-[#22643E]/40 bg-gradient-to-r from-[#071D13] via-[#0D3B23] to-[#15803D] px-4 py-3 text-white">
              <div className="relative z-10 flex min-w-0 items-center gap-2.5">
                <AiLuminaOrb
                  size="sm"
                  state={headerOrbState}
                  testId="sf-concierge-header-orb"
                />
                <div className="min-w-0">
                  <div className="flex items-center gap-1.5">
                    <p className="truncate text-sm font-extrabold leading-tight text-white">
                      Trợ lý AI Đi chợ
                    </p>
                    <span className="inline-flex items-center gap-1 rounded-full bg-white/12 px-1.5 py-0.5 text-[9.5px] font-bold text-[#FDE68A] ring-1 ring-[#FDE68A]/30">
                      <span
                        aria-hidden="true"
                        className="soft-breathe-dot h-1.5 w-1.5 rounded-full bg-[#4ADE80]"
                      />
                      {headerOrbState === "thinking"
                        ? "Đang tìm"
                        : headerOrbState === "streaming"
                          ? "Đang viết"
                          : "Sẵn sàng"}
                    </span>
                  </div>
                  <p className="mt-0.5 flex items-center gap-1 truncate text-[11px] text-[#DCFCE7]">
                    <MapPin className="h-3 w-3 shrink-0 text-[#86EFAC]" aria-hidden="true" />
                    <span className="truncate">
                      {selectedStore?.location_name ?? "Kiểm tra tồn kho theo chi nhánh"}
                    </span>
                  </p>
                </div>
              </div>
              <div className="relative z-10 flex shrink-0 items-center gap-1">
                <Link
                  href="/support"
                  onClick={() => setOpen(false)}
                  title="Chuyển sang nhân viên CSKH"
                  className="inline-flex h-8 items-center gap-1 rounded-full bg-white/12 px-2.5 text-[11px] font-semibold text-[#ECFDF5] ring-1 ring-white/15 transition hover:bg-white/22"
                >
                  <Headphones className="h-3.5 w-3.5" aria-hidden="true" />
                  <span>CSKH</span>
                </Link>
                <button
                  type="button"
                  aria-label="Đóng Trợ lý AI đi chợ"
                  data-testid="sf-concierge-close"
                  onClick={() => setOpen(false)}
                  className="inline-flex h-9 w-9 items-center justify-center rounded-full bg-white/12 text-white ring-1 ring-white/15 transition hover:bg-white/22 md:h-8 md:w-8"
                >
                  <X className="h-4 w-4" aria-hidden="true" />
                </button>
              </div>
            </header>

            {/* Quick-Prompt Chips with Luminous Hover Rim */}
            <div className="no-scrollbar flex shrink-0 gap-1.5 overflow-x-auto border-b border-[#EDF4EF] bg-[#F7FAF8] px-3 py-2 dark:border-[#23342B] dark:bg-[#0E1713]">
              {QUICK_CHIPS.map((chip) => (
                <button
                  key={chip}
                  type="button"
                  disabled={streaming}
                  data-testid="sf-concierge-chip"
                  onClick={() => void sendPrompt(chip)}
                  className="shrink-0 rounded-full border border-[#CBEAD6] bg-white px-2.5 py-1 text-[11.5px] font-semibold text-[#0B5329] shadow-2xs transition duration-150 hover:-translate-y-0.5 hover:border-[#15803D] hover:bg-[#ECFDF5] hover:shadow-[0_4px_12px_-4px_rgba(21,128,61,0.35)] active:scale-[0.97] disabled:opacity-50 dark:border-[#2A4737] dark:bg-[#14221B] dark:text-[#BBF7D0] dark:hover:border-[#4ADE80] dark:hover:bg-[#193024]"
                >
                  {chip}
                </button>
              ))}
            </div>

            {/* Conversation Stream */}
            <div className="flex-1 space-y-3 overflow-y-auto px-3.5 py-3">
              {messages.map((msg) => {
                const msgOrbState: AiLuminaOrbState = msg.streaming
                  ? msg.text.trim().length === 0
                    ? "thinking"
                    : "streaming"
                  : "idle";

                return (
                  <div
                    key={msg.id}
                    className={`sf-msg-slide-up flex flex-col ${
                      msg.role === "user" ? "items-end" : "items-start"
                    }`}
                  >
                    {msg.role === "assistant" ? (
                      <div className="flex w-full items-start gap-2">
                        <AiLuminaOrb
                          size="xs"
                          state={msgOrbState}
                          className="mt-0.5"
                          testId={`sf-concierge-msg-orb-${msg.id}`}
                        />
                        <div
                          data-testid="sf-concierge-reply"
                          className={`max-w-[85%] whitespace-pre-line rounded-2xl rounded-tl-md px-3.5 py-2.5 text-[13px] leading-relaxed ${
                            msg.error
                              ? "border border-[#FECACA] bg-[#FEF2F2] text-[#B91C1C]"
                              : "border border-[#E3EDE7] bg-[#F7FAF8] text-[#0E2419] dark:border-[#24382E] dark:bg-[#15221C] dark:text-[#F1F7F4]"
                          }`}
                        >
                          {msg.text}
                          {msg.streaming && !msg.text ? (
                            <span className="inline-flex items-center gap-2 text-xs font-medium text-[#3E5649] dark:text-[#A7C4B4]">
                              <span>{msg.statusNote || "Đang phân tích nhu cầu của bạn…"}</span>
                            </span>
                          ) : null}
                        </div>
                      </div>
                    ) : (
                      <div
                        data-testid="sf-concierge-user-msg"
                        className="max-w-[85%] whitespace-pre-line rounded-2xl rounded-br-md bg-gradient-to-br from-[#15803D] to-[#0F766E] px-3.5 py-2.5 text-[13px] font-medium leading-relaxed text-white shadow-xs"
                      >
                        {msg.text}
                      </div>
                    )}

                    {/* Staggered Grounded Product Cards */}
                    {msg.role === "assistant" && msg.products && msg.products.length > 0 ? (
                      <div
                        data-concierge-products="true"
                        data-testid="sf-concierge-products"
                        className="mt-2 w-full space-y-2 pl-9"
                      >
                        <div className="space-y-1.5">
                          {msg.products.map((card, idx) => {
                            const imgUrl = storefrontMediaUrl(card.primary_image_url);
                            const isBusy = addingSku === card.sku;
                            const qtyAvail =
                              typeof card.branch_sellable_qty === "number"
                                ? card.branch_sellable_qty
                                : card.total_sellable_qty;
                            return (
                              <div
                                key={`${msg.id}-${card.sku}`}
                                data-concierge-card="true"
                                data-testid="sf-concierge-product-card"
                                style={{ animationDelay: `${idx * 60}ms` }}
                                className="sf-stagger-card flex items-center gap-2.5 rounded-2xl border border-[#DCECE2] bg-white p-2 shadow-2xs transition hover:border-[#86EFAC] dark:border-[#263C30] dark:bg-[#14211B]"
                              >
                                <Link
                                  href={`/products/${encodeURIComponent(card.slug)}`}
                                  onClick={() => setOpen(false)}
                                  className="product-media-stage flex h-14 w-14 shrink-0 items-center justify-center overflow-hidden rounded-xl border border-[#EDF4EF] bg-white p-1"
                                >
                                  {imgUrl ? (
                                    <img
                                      src={imgUrl}
                                      alt={card.product_name}
                                      className="h-full w-full object-contain"
                                    />
                                  ) : (
                                    <Package className="h-5 w-5 text-[#C7DDD0]" aria-hidden="true" />
                                  )}
                                </Link>
                                <div className="min-w-0 flex-1">
                                  <Link
                                    href={`/products/${encodeURIComponent(card.slug)}`}
                                    onClick={() => setOpen(false)}
                                    className="line-clamp-2 text-xs font-bold leading-snug text-[#0E2419] hover:text-[#15803D]"
                                  >
                                    {card.product_name}
                                  </Link>
                                  <div className="mt-0.5 flex flex-wrap items-baseline gap-1.5">
                                    <span className="text-xs font-extrabold text-[#15803D] tabular-nums">
                                      {formatVnd(card.selling_price_vnd)}
                                    </span>
                                    {card.original_price_vnd &&
                                    card.original_price_vnd > card.selling_price_vnd ? (
                                      <span className="text-[10.5px] text-[#8BA396] line-through tabular-nums">
                                        {formatVnd(card.original_price_vnd)}
                                      </span>
                                    ) : null}
                                    <span className="text-[10px] font-medium text-[#5D7367] tabular-nums">
                                      · Còn {qtyAvail}
                                    </span>
                                  </div>
                                </div>
                                {card.has_variants ? (
                                  <Link
                                    href={`/products/${encodeURIComponent(card.slug)}`}
                                    onClick={() => setOpen(false)}
                                    className="inline-flex h-8 shrink-0 items-center rounded-xl border border-[#15803D] bg-[#EAF6EE] px-2.5 text-[11px] font-bold text-[#0E6B38]"
                                  >
                                    Chọn
                                  </Link>
                                ) : (
                                  <button
                                    type="button"
                                    disabled={isBusy}
                                    data-testid="sf-concierge-card-add"
                                    aria-label={`Thêm ${card.product_name} vào giỏ`}
                                    onClick={(e) => void handleAddCard(card, e.currentTarget)}
                                    className="inline-flex h-8 shrink-0 items-center gap-1 rounded-xl bg-[#15803D] px-2.5 text-[11px] font-bold text-white transition hover:bg-[#126B32] active:scale-[0.95] disabled:opacity-60"
                                  >
                                    {isBusy ? (
                                      <Loader2 className="h-3 w-3 animate-spin" aria-hidden="true" />
                                    ) : (
                                      <Plus className="h-3 w-3" aria-hidden="true" />
                                    )}
                                    <span>Thêm</span>
                                  </button>
                                )}
                              </div>
                            );
                          })}
                        </div>

                        {msg.products.filter((p) => !p.has_variants).length >= 2 ? (
                          <button
                            type="button"
                            disabled={addingSetMsgId === msg.id}
                            data-testid="sf-concierge-add-all"
                            onClick={(e) => void handleAddSet(msg.id, msg.products ?? [], e.currentTarget)}
                            className="sf-btn-sheen inline-flex min-h-[36px] w-full items-center justify-center gap-1.5 rounded-xl border border-[#15803D] bg-[#ECFDF5] px-3 text-xs font-extrabold text-[#0B5329] transition hover:bg-[#15803D] hover:text-white active:scale-[0.97] disabled:opacity-60"
                          >
                            {addingSetMsgId === msg.id ? (
                              <Loader2 className="h-3.5 w-3.5 animate-spin" aria-hidden="true" />
                            ) : (
                              <ShoppingBag className="h-3.5 w-3.5" aria-hidden="true" />
                            )}
                            <span>
                              Thêm cả bộ gợi ý ({msg.products.filter((p) => !p.has_variants).length} món)
                            </span>
                          </button>
                        ) : null}
                      </div>
                    ) : null}
                  </div>
                );
              })}
              <div ref={listEndRef} />
            </div>

            {/* Composer */}
            <form
              onSubmit={(e) => {
                e.preventDefault();
                void sendPrompt(draft);
              }}
              className="flex shrink-0 items-center gap-2 border-t border-[#E3EDE7] bg-white px-3 pb-[calc(0.625rem+env(safe-area-inset-bottom))] pt-2.5 dark:border-[#23342B] dark:bg-[#101A15] md:py-2.5"
            >
              <input
                ref={inputRef}
                type="text"
                value={draft}
                maxLength={500}
                onChange={(e) => setDraft(e.target.value)}
                data-testid="sf-concierge-input"
                placeholder="VD: Bộ gội xả dưới 350k, nấu lẩu Thái…"
                className="h-10 min-w-0 flex-1 rounded-xl border border-[#C7DDD0] bg-[#F7FAF8] px-3 text-base font-medium text-[#0E2419] placeholder:text-xs placeholder:text-[#6B7F74] focus:border-[#15803D] focus:bg-white focus:outline-none md:text-xs dark:border-[#2A4235] dark:bg-[#16241D] dark:text-[#F1F7F4] dark:focus:bg-[#13201A]"
              />
              <button
                type="submit"
                disabled={streaming || draft.trim().length < 2}
                data-testid="sf-concierge-send"
                aria-label="Gửi câu hỏi tới Trợ lý AI đi chợ"
                className="inline-flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-gradient-to-br from-[#15803D] to-[#0F766E] text-white shadow-xs transition hover:brightness-105 active:scale-[0.95] disabled:opacity-45"
              >
                <SendHorizontal className="h-4 w-4" aria-hidden="true" />
              </button>
            </form>
          </section>
        </div>
      ) : null}
    </>
  );
}
