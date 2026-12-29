"use client";

import { PlainPage } from "@/components/shared/plain-page";
import { Button } from "@/components/ui/button";

export default function ErrorPage({ reset }: { error: Error & { digest?: string }; reset: () => void }) {
  return (
    <PlainPage title="Trang này chưa mở được">
      <p>Dữ liệu của bạn không bị thay đổi. Hãy thử lại; nếu vẫn lỗi, tải lại trang.</p>
      <Button onClick={reset} className="mt-5">
        Thử lại
      </Button>
    </PlainPage>
  );
}
