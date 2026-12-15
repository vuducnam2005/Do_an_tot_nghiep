"use client";

import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { Headphones, Paperclip, Send, Plus } from "lucide-react";
import { formatDateTimeVi, formatVnd, sfFetch } from "@/lib/api";
import { useStorefront } from "@/components/storefront-provider";

interface TicketSummary {
  conversation_id: string;
  subject: string;
  ticket_status: string;
  location_name: string | null;
  order_code: string | null;
  unread_count: number;
  last_message_at: string;
}

interface TicketDetail extends TicketSummary {
  messages: {
    message_id: string;
    sender_type: string;
    sender_display_name: string;
    body_text: string;
    order_card: { order_code: string; location_name: string; total_payable_vnd: number } | null;
    attachments: { attachment_id: string; original_filename: string }[];
    created_at: string;
  }[];
}

export default function SupportPage() {
  const { customer, authReady, stores } = useStorefront();
  const [tickets, setTickets] = useState<TicketSummary[]>([]);
  const [selected, setSelected] = useState<TicketDetail | null>(null);
  const [newSubject, setNewSubject] = useState("");
  const [newBody, setNewBody] = useState("");
  const [newLocId, setNewLocId] = useState("");
  const [replyText, setReplyText] = useState("");
  const [pendingAttIds, setPendingAttIds] = useState<string[]>([]);
  const [showCreate, setShowCreate] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const openTicket = useCallback(async (id: string) => {
    setError(null);
    try {
      const detail = await sfFetch<TicketDetail>(`cskh/tickets/${encodeURIComponent(id)}`);
      setSelected(detail);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Không thể mở hội thoại hỗ trợ.");
    }
  }, []);

  useEffect(() => {
    if (!customer) return;
    let active = true;
    sfFetch<TicketSummary[]>("cskh/tickets")
      .then((rows) => {
        if (active) setTickets(rows);
      })
      .catch(() => {});

    const es = new EventSource("/api/storefront/cskh/stream");
    es.addEventListener("message_created", () => {
      if (!active) return;
      void sfFetch<TicketSummary[]>("cskh/tickets").then((rows) => {
        if (active) setTickets(rows);
      });
    });
    return () => {
      active = false;
      es.close();
    };
  }, [customer]);

  async function createTicket(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    try {
      const created = await sfFetch<TicketDetail>("cskh/tickets", {
        method: "POST",
        body: JSON.stringify({
          subject: newSubject.trim(),
          message_text: newBody.trim(),
          location_id: newLocId || null,
        }),
      });
      setTickets((prev) => [created, ...prev]);
      setSelected(created);
      setNewSubject("");
      setNewBody("");
      setShowCreate(false);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Không thể tạo yêu cầu hỗ trợ.");
    }
  }

  async function sendReply() {
    if (!selected || (!replyText.trim() && pendingAttIds.length === 0)) return;
    setError(null);
    try {
      await sfFetch(`cskh/tickets/${encodeURIComponent(selected.conversation_id)}/messages`, {
        method: "POST",
        body: JSON.stringify({ body_text: replyText.trim(), attachment_ids: pendingAttIds }),
      });
      setReplyText("");
      setPendingAttIds([]);
      await openTicket(selected.conversation_id);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Không thể gửi tin nhắn.");
    }
  }

  async function uploadFile(file: File) {
    if (!selected) return;
    const fd = new FormData();
    fd.append("conversation_id", selected.conversation_id);
    fd.append("file", file);
    try {
      const res = await fetch("/api/storefront/cskh/attachments", { method: "POST", body: fd });
      const data = (await res.json().catch(() => null)) as { attachment_id?: string; message?: string } | null;
      if (!res.ok || !data?.attachment_id) throw new Error(data?.message ?? "Tải tệp thất bại.");
      setPendingAttIds((prev) => [...prev, data.attachment_id as string]);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Tải tệp thất bại.");
    }
  }

  if (!authReady) return <div className="py-12 text-center text-sm text-[#57534E]">Đang tải…</div>;
  if (!customer) {
    return (
      <div className="mx-auto max-w-md rounded-2xl border border-[#E7E5E4] bg-white p-8 text-center">
        <Headphones className="mx-auto h-10 w-10 text-[#0F766E]" />
        <p className="mt-3 text-sm text-[#57534E]">Vui lòng đăng nhập để trao đổi với bộ phận chăm sóc khách hàng.</p>
        <Link href="/login?next=/support" className="mt-4 inline-flex rounded-xl bg-[#0F766E] px-5 py-2 text-sm font-medium text-white">
          Đăng nhập
        </Link>
      </div>
    );
  }

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight">Hỗ trợ khách hàng</h1>
          <p className="text-sm text-[#57534E]">Gửi thắc mắc về đơn hàng, sản phẩm hoặc đổi trả trực tiếp tới cửa hàng.</p>
        </div>
        <button
          type="button"
          onClick={() => setShowCreate((v) => !v)}
          className="inline-flex items-center gap-1.5 rounded-xl bg-[#0F766E] px-4 py-2 text-sm font-medium text-white"
        >
          <Plus className="h-4 w-4" />
          Tạo yêu cầu mới
        </button>
      </div>

      {error ? <div className="rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-800">{error}</div> : null}

      {showCreate ? (
        <form onSubmit={(e) => void createTicket(e)} className="space-y-3 rounded-2xl border border-[#E7E5E4] bg-white p-5 text-xs">
          <div className="grid gap-3 sm:grid-cols-2">
            <input required minLength={3} value={newSubject} onChange={(e) => setNewSubject(e.target.value)} placeholder="Tiêu đề cần hỗ trợ" className="rounded-xl border border-[#D6D3D1] px-3 py-2 text-sm" />
            <select value={newLocId} onChange={(e) => setNewLocId(e.target.value)} className="rounded-xl border border-[#D6D3D1] px-3 py-2 text-sm">
              <option value="">Hàng chờ hỗ trợ chung</option>
              {stores.map((s) => (
                <option key={s.location_id} value={s.location_id}>{s.location_name}</option>
              ))}
            </select>
          </div>
          <textarea required rows={3} value={newBody} onChange={(e) => setNewBody(e.target.value)} placeholder="Mô tả chi tiết vấn đề cần hỗ trợ…" className="w-full rounded-xl border border-[#D6D3D1] px-3 py-2 text-sm" />
          <button type="submit" className="rounded-xl bg-[#0F766E] px-5 py-2 text-sm font-medium text-white">Gửi yêu cầu</button>
        </form>
      ) : null}

      <div className="grid gap-6 lg:grid-cols-3">
        <div className="space-y-2 rounded-2xl border border-[#E7E5E4] bg-white p-4">
          {tickets.length === 0 ? (
            <p className="py-8 text-center text-xs text-[#57534E]">Bạn chưa có yêu cầu hỗ trợ nào.</p>
          ) : (
            tickets.map((t) => (
              <button
                key={t.conversation_id}
                type="button"
                onClick={() => void openTicket(t.conversation_id)}
                className={`w-full rounded-xl border px-3 py-2.5 text-left text-xs ${
                  selected?.conversation_id === t.conversation_id ? "border-[#0F766E] bg-[#F0FDFA]" : "border-[#E7E5E4]"
                }`}
              >
                <p className="font-semibold text-[#1C1917]">{t.subject}</p>
                <p className="mt-0.5 text-[#78716C]">{t.location_name ?? "Chăm sóc khách hàng"} · {formatDateTimeVi(t.last_message_at)}</p>
              </button>
            ))
          )}
        </div>

        <div className="flex flex-col rounded-2xl border border-[#E7E5E4] bg-white p-5 lg:col-span-2">
          {!selected ? (
            <div className="py-16 text-center text-sm text-[#57534E]">Chọn một yêu cầu hỗ trợ để xem nội dung trao đổi.</div>
          ) : (
            <div className="flex h-full flex-col gap-4">
              <div className="border-b border-[#E7E5E4] pb-3">
                <h2 className="text-base font-semibold">{selected.subject}</h2>
                <p className="text-xs text-[#57534E]">{selected.location_name ?? "Bộ phận chăm sóc khách hàng"}</p>
              </div>
              <div className="max-h-[400px] flex-1 space-y-3 overflow-y-auto">
                {selected.messages.map((m) => (
                  <div key={m.message_id} className={`rounded-xl p-3 text-sm ${m.sender_type === "CUSTOMER" ? "ml-8 bg-[#F0FDFA] text-[#134E4A]" : "mr-8 bg-[#F5F5F4]"}`}>
                    <p className="text-[11px] font-semibold">{m.sender_display_name} · <span className="font-normal text-[#78716C]">{formatDateTimeVi(m.created_at)}</span></p>
                    <p className="mt-1 whitespace-pre-wrap">{m.body_text}</p>
                    {m.order_card ? (
                      <p className="mt-2 rounded-lg border border-[#E7E5E4] bg-white px-2.5 py-1.5 text-xs">
                        Đơn <strong>{m.order_card.order_code}</strong> · {formatVnd(m.order_card.total_payable_vnd)}
                      </p>
                    ) : null}
                    {m.attachments.length > 0 ? (
                      <div className="mt-2 flex flex-wrap gap-2 text-xs">
                        {m.attachments.map((att) => (
                          <a key={att.attachment_id} href={`/api/storefront/cskh/attachments/${att.attachment_id}/download`} className="rounded-lg border border-[#D6D3D1] bg-white px-2 py-1 underline">
                            {att.original_filename}
                          </a>
                        ))}
                      </div>
                    ) : null}
                  </div>
                ))}
              </div>
              <div className="space-y-2 border-t border-[#E7E5E4] pt-3">
                <textarea rows={2} value={replyText} onChange={(e) => setReplyText(e.target.value)} placeholder="Nhập nội dung trao đổi…" className="w-full rounded-xl border border-[#D6D3D1] px-3 py-2 text-sm" />
                <div className="flex items-center justify-between gap-2">
                  <label className="inline-flex cursor-pointer items-center gap-1.5 rounded-lg border border-[#D6D3D1] px-3 py-1.5 text-xs font-medium">
                    <Paperclip className="h-3.5 w-3.5" />
                    Đính kèm ({pendingAttIds.length})
                    <input
                      type="file"
                      accept="image/jpeg,image/png,image/webp,application/pdf"
                      className="hidden"
                      onChange={(e) => {
                        const f = e.target.files?.[0];
                        if (f) void uploadFile(f);
                        e.target.value = "";
                      }}
                    />
                  </label>
                  <button type="button" onClick={() => void sendReply()} className="inline-flex items-center gap-1.5 rounded-xl bg-[#0F766E] px-4 py-2 text-sm font-medium text-white">
                    <Send className="h-4 w-4" />
                    Gửi
                  </button>
                </div>
              </div>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
