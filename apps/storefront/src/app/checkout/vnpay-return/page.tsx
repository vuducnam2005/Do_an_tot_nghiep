"use client";

import { Suspense, useEffect, useState } from "react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { CheckCircle2, Clock, AlertTriangle } from "lucide-react";
import { sfFetch } from "@/lib/api";

interface ReturnStatus {
  signature_valid: boolean;
  provider_configured: boolean;
  confirmed_paid: boolean;
  order_id: string | null;
  order_code: string | null;
  order_payment_status: string | null;
  message_vi: string;
}

function VnpayReturnInner() {
  const params = useSearchParams();
  const [status, setStatus] = useState<ReturnStatus | null>(null);
  const [error, setError] = useState<string | null>(null);
  const queryStr = params.toString();

  useEffect(() => {
    let active = true;
    sfFetch<ReturnStatus>(`payments/vnpay/return-status?${queryStr}`)
      .then((res) => {
        if (active) setStatus(res);
      })
      .catch((e) => {
        if (active) setError(e instanceof Error ? e.message : "Không thể kiểm tra kết quả giao dịch.");
      });
    return () => {
      active = false;
    };
  }, [queryStr]);

  if (error) {
    return <div className="mx-auto max-w-lg rounded-2xl border border-red-200 bg-red-50 p-6 text-sm text-red-800">{error}</div>;
  }
  if (!status) {
    return <div className="py-12 text-center text-sm text-[#57534E]">Đang đối chiếu trạng thái giao dịch từ máy chủ…</div>;
  }

  return (
    <div className="mx-auto max-w-lg rounded-2xl border border-[#E7E5E4] bg-white p-8 text-center">
      {status.confirmed_paid ? (
        <CheckCircle2 className="mx-auto h-12 w-12 text-emerald-600" />
      ) : status.signature_valid ? (
        <Clock className="mx-auto h-12 w-12 text-amber-600" />
      ) : (
        <AlertTriangle className="mx-auto h-12 w-12 text-red-600" />
      )}
      <h1 className="mt-4 text-xl font-semibold">
        {status.confirmed_paid
          ? "Thanh toán đã được xác nhận"
          : status.signature_valid
            ? "Đang chờ xác nhận từ cổng thanh toán"
            : "Chưa thể xác nhận thanh toán"}
      </h1>
      <p className="mt-2 text-sm text-[#57534E]">{status.message_vi}</p>
      {status.order_code ? (
        <p className="mt-3 rounded-xl bg-[#FAFAF9] px-4 py-2 text-xs text-[#44403C]">
          Mã đơn hàng: <strong>{status.order_code}</strong>
        </p>
      ) : null}
      <div className="mt-6 flex flex-wrap justify-center gap-3">
        {status.order_id ? (
          <Link href={`/orders/${encodeURIComponent(status.order_id)}`} className="rounded-xl bg-[#0F766E] px-5 py-2 text-sm font-medium text-white">
            Xem chi tiết đơn hàng
          </Link>
        ) : null}
        <Link href="/orders" className="rounded-xl border border-[#D6D3D1] px-5 py-2 text-sm font-medium">
          Đơn của tôi
        </Link>
      </div>
    </div>
  );
}

export default function VnpayReturnPage() {
  return (
    <Suspense fallback={<div className="py-12 text-center text-sm text-[#57534E]">Đang tải kết quả…</div>}>
      <VnpayReturnInner />
    </Suspense>
  );
}
