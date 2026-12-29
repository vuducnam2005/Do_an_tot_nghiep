"use client";

import { HORIZONS, METRICS, type ForecastTarget } from "@/components/forecasting/forecast-look";
import { StorePills } from "@/components/shared/store-pills";
import { FILTER_CONTROL, Segmented } from "@/components/ui/segmented";
import { cn } from "@/lib/utils";
import type { ScopedForecastChoicesResponse } from "@/types/forecasting";

/** Whole chain or one store first; a category or a single product sits behind one small select. */
export function ForecastScopeBar({
  target,
  choices,
  isScoped,
  productName,
  onChange,
}: {
  target: ForecastTarget;
  choices: ScopedForecastChoicesResponse | null;
  isScoped: boolean;
  /** Name of a product that was opened by a link and has no forecast yet. */
  productName: string | null;
  onChange: (changes: Partial<ForecastTarget>) => void;
}) {
  const branches = choices?.branches ?? [];
  const other =
    target.scopeType === "category"
      ? `category:${target.category}`
      : target.scopeType === "product"
        ? `product:${target.productId}`
        : "";
  const listed =
    target.scopeType === "category"
      ? choices?.categories.includes(target.category ?? "")
      : choices?.products.some((item) => item.product_id === target.productId);
  return (
    <div className="flex flex-wrap items-center gap-2" data-testid="forecast-scope">
      {isScoped ? null : (
        <Segmented
          label="Phạm vi dự báo"
          className="max-sm:w-full"
          options={[
            { value: "overall", label: "Toàn hệ thống (Tổng)", testId: "forecast-overall" },
            { value: "location", label: "Theo từng chi nhánh", testId: "forecast-branches" },
          ]}
          // Neither is pressed while a category or product is chosen
          value={target.scopeType as "overall" | "location"}
          onChange={(scopeType) =>
            onChange({
              scopeType,
              locationId: scopeType === "location" ? (branches[0]?.location_id ?? null) : null,
            })
          }
        />
      )}
      {isScoped || target.scopeType === "location" ? (
        <StorePills
          testId="forecast-stores"
          allLabel={null}
          stores={branches.map((item) => ({
            id: item.location_id,
            code: item.location_code,
            name: item.location_name,
          }))}
          value={target.locationId}
          locked={isScoped && branches.length === 1}
          onChange={(locationId) => onChange({ scopeType: "location", locationId })}
        />
      ) : null}
      <Segmented
        label="Chỉ tiêu"
        className="max-sm:w-full"
        options={METRICS.map((item) => ({
          value: item.value,
          label: item.label,
          testId: `forecast-metric-${item.value}`,
        }))}
        value={target.metric}
        onChange={(metric) => onChange({ metric })}
      />
      <Segmented
        label="Tầm nhìn"
        className="max-sm:w-full"
        options={HORIZONS.map((item) => ({
          value: item.value,
          label: item.label,
          testId: `forecast-days-${item.value}`,
        }))}
        value={target.horizon}
        onChange={(horizon) => onChange({ horizon })}
      />
      {isScoped ? null : (
        <select
          aria-label="Nhóm hàng hoặc sản phẩm"
          data-testid="forecast-other"
          value={other}
          onChange={(event) => {
            const [kind, ...rest] = event.target.value.split(":");
            const id = rest.join(":");
            onChange(
              kind === "category"
                ? { scopeType: "category", category: id }
                : kind === "product"
                  ? { scopeType: "product", productId: id }
                  : { scopeType: "overall" },
            );
          }}
          className={cn(
            FILTER_CONTROL,
            "w-full cursor-pointer truncate sm:w-60",
            other && "border-primary bg-primary-soft font-semibold text-primary",
          )}
        >
          <option value="">Nhóm hàng / Sản phẩm…</option>
          {other && !listed ? (
            <option value={other}>
              {target.scopeType === "category"
                ? target.category
                : (productName ?? "Mặt hàng đang xem")}
            </option>
          ) : null}
          <optgroup label="Nhóm hàng">
            {(choices?.categories ?? []).map((name) => (
              <option key={name} value={`category:${name}`}>
                {name}
              </option>
            ))}
          </optgroup>
          <optgroup label="Sản phẩm bán chạy">
            {(choices?.products ?? []).map((item) => (
              <option key={item.product_id} value={`product:${item.product_id}`}>
                {item.product_name}
              </option>
            ))}
          </optgroup>
        </select>
      )}
    </div>
  );
}
