import { CircleCheck, TriangleAlert } from "lucide-react";
import { cn } from "@/lib/utils";

export interface Notice {
  good: boolean;
  text: string;
}

/** The answer to the last thing the person did on this page. */
export function FormNotice({ notice, testId }: { notice: Notice | null; testId?: string }) {
  if (!notice) return null;
  const Icon = notice.good ? CircleCheck : TriangleAlert;
  return (
    <p
      role={notice.good ? "status" : "alert"}
      data-testid={testId}
      className={cn(
        "flex items-start gap-2 rounded-lg border px-3 py-2.5 text-sm",
        notice.good
          ? "border-success-border bg-success-bg text-success-text"
          : "border-danger-border bg-danger-bg text-danger-text",
      )}
    >
      <Icon className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
      {notice.text}
    </p>
  );
}
