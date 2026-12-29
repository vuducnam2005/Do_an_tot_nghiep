import Link from "next/link";
import { PackageSearch, ArrowLeft } from "lucide-react";

export default function NotFoundPage() {
  return (
    <div className="mx-auto max-w-lg rounded-2xl border border-[#E3EDE7] bg-white p-10 text-center">
      <PackageSearch className="mx-auto h-10 w-10 text-[#8BA396]" aria-hidden="true" />
      <h1 className="mt-3 text-xl font-extrabold text-[#0E2419]">Không tìm thấy trang</h1>
      <p className="mt-1.5 text-sm text-[#5D7367]">
        Sản phẩm hoặc đường dẫn bạn truy cập không tồn tại hoặc đã ngừng mở bán.
      </p>
      <div className="mt-5 flex justify-center gap-3">
        <Link
          href="/"
          className="inline-flex h-10 items-center gap-1.5 rounded-full bg-[#15803D] px-5 text-xs font-bold text-white hover:bg-[#126B32]"
        >
          <ArrowLeft className="h-4 w-4" aria-hidden="true" />
          Về trang chủ
        </Link>
        <Link
          href="/products"
          className="inline-flex h-10 items-center rounded-full border border-[#C7DDD0] bg-white px-5 text-xs font-semibold text-[#0E2419] hover:border-[#15803D]"
        >
          Xem sản phẩm
        </Link>
      </div>
    </div>
  );
}
