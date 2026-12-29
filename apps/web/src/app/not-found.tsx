import Link from "next/link";
import { PlainPage } from "@/components/shared/plain-page";

export default function NotFoundPage() {
  return (
    <PlainPage title="Không tìm thấy trang">
      <p>Đường dẫn này không tồn tại hoặc đã được chuyển đi nơi khác.</p>
      <Link href="/" className="mt-5 inline-block font-medium text-primary underline underline-offset-4">
        Về trang chính
      </Link>
    </PlainPage>
  );
}
