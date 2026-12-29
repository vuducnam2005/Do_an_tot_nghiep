import { FILTER_CONTROL } from "@/components/ui/segmented";
import { cn } from "@/lib/utils";

export const INPUT = cn(FILTER_CONTROL, "w-full placeholder:text-text-secondary disabled:opacity-60");
export const TEXTAREA = cn(INPUT, "h-auto min-h-20 py-2 leading-6");

/** A label, its control and one short line underneath: help, or what is wrong. */
export function FormField({
  label,
  htmlFor,
  help,
  problem,
  className,
  children,
}: {
  label: string;
  /** The id of the control. Left out for a group of buttons. */
  htmlFor?: string;
  help?: React.ReactNode;
  problem?: string | null;
  className?: string;
  children: React.ReactNode;
}) {
  return (
    <div className={cn("min-w-0 space-y-1.5", className)}>
      {htmlFor ? (
        <label htmlFor={htmlFor} className="block text-sm font-semibold text-on-surface">
          {label}
        </label>
      ) : (
        <p className="text-sm font-semibold text-on-surface">{label}</p>
      )}
      {children}
      {problem ? (
        <p role="alert" className="text-[13px] text-danger-text">
          {problem}
        </p>
      ) : help ? (
        <p className="text-[13px] text-text-secondary">{help}</p>
      ) : null}
    </div>
  );
}

export function FormError({ children }: { children: string | null }) {
  if (!children) return null;
  return (
    <p role="alert" className="rounded-lg bg-danger-bg px-3 py-2 text-sm text-danger-text">
      {children}
    </p>
  );
}
