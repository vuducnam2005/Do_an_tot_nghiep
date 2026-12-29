"use client";

import { AlertCircle, RotateCcw } from "lucide-react";
import Link from "next/link";

export default function StorefrontErrorPage({
  error,
  reset,
}: {
  error: Error & { digest?: string };
  reset: () => void;
}) {
  return (
    <div className="mx-auto max-w-lg rounded-2xl border border-[#FECACA] bg-white p-10 text-center">
      <AlertCircle className="mx-auto h-10 w-10 text-[#B91C1C]" aria-hidden="true" />
      <h1 className="mt-3 text-xl font-extrabold text-[#0E2419]">Đã xảy ra lỗi hiển thị</h1>
      <p className="mt-1.5 text-sm text-[#5D7367]">
        {error.message || "Không thể tải nội dung trang lúc này. Vui lòng thử lại."}
      </p>
      <div className="mt-5 flex justify-center gap-3">
        <button
          type="button"
          onClick={reset}
          className="inline-flex h-10 items-center gap-1.5 rounded-full bg-[#15803D] px-5 text-xs font-bold text-white hover:bg-[#126B32]"
        >
          <RotateCcw className="h-4 w-4" aria-hidden="true" />
          Thử lại
        </button>
        <Link
          href="/"
          className="inline-flex h-10 items-center rounded-full border border-[#C7DDD0] bg-white px-5 text-xs font-semibold text-[#0E2419] hover:border-[#15803D]"
        >
          Về trang chủ
        </Link>
      </div>
    </div>
  );
}
