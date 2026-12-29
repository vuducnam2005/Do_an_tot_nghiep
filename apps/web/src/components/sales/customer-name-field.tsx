interface CustomerNameFieldProps {
  id: string;
  value: string;
  onChange: (value: string) => void;
  required: boolean;
  problem: string | null;
}

/** Who the sale is for: optional when the money is in, needed when the customer still owes it. */
export function CustomerNameField({
  id,
  value,
  onChange,
  required,
  problem,
}: CustomerNameFieldProps) {
  return (
    <div>
      <label htmlFor={id} className="mb-1 block text-[11px] font-medium text-text-secondary">
        {required ? "Tên khách hàng *" : "Tên khách hàng (tùy chọn)"}
      </label>
      <input
        id={id}
        type="text"
        maxLength={120}
        value={value}
        onChange={(e) => onChange(e.target.value)}
        placeholder="VD: Chị Lan"
        required={required}
        aria-invalid={problem ? true : undefined}
        aria-describedby={problem ? `${id}-problem` : required ? `${id}-hint` : undefined}
        className={`h-9 w-full rounded-lg border bg-surface px-2.5 text-xs text-on-surface ${
          problem ? "border-danger-border" : "border-border-strong"
        }`}
        data-testid={id}
      />
      {problem ? (
        <p id={`${id}-problem`} role="alert" className="mt-1 text-[11px] text-danger-text">
          {problem}
        </p>
      ) : required ? (
        <p id={`${id}-hint`} className="mt-1 text-[11px] text-text-secondary">
          Cần tên để biết ai còn nợ khi thu tiền sau.
        </p>
      ) : null}
    </div>
  );
}
