import type { Tone } from "@/components/shared/figure-card";
import { formatNumberVi } from "@/lib/formatters/retail";
import { cn } from "@/lib/utils";
import type { ProductStoreStock, ProductSummaryItem } from "@/types/products";

type StoreLevel = Pick<ProductStoreStock, "units" | "is_short">;

export function stockTone(stock: StoreLevel): Tone {
  if (!stock.is_short) return stock.units > 0 ? "green" : "slate";
  return stock.units <= 0 ? "red" : "orange";
}

export function stockWord(stock: StoreLevel): string {
  if (!stock.is_short) return stock.units > 0 ? "Đủ hàng" : "Không bán tại đây";
  return stock.units <= 0 ? "Hết hàng" : "Sắp hết";
}

/** The stores a row speaks about: the one picked, or all of them. */
export function storesInView(item: ProductSummaryItem, storeId: string | null): ProductStoreStock[] {
  return storeId
    ? item.store_stock.filter((stock) => stock.location_id === storeId)
    : item.store_stock;
}

/** "PX: 42 · TDH: 8 · …": five stores at a glance, the short ones coloured. */
export function StoreChips({ stocks }: { stocks: readonly ProductStoreStock[] }) {
  return (
    <ul className="flex flex-wrap gap-1" aria-label="Tồn từng cơ sở">
      {stocks.map((stock) => (
        <li
          key={stock.location_id}
          title={`${stock.location_name}: ${formatNumberVi(stock.units)} (${stockWord(stock)})`}
          className={cn(
            `tone-${stock.is_short ? stockTone(stock) : "slate"}`,
            "rounded-md bg-[var(--tone-soft)] px-1.5 py-0.5 text-xs whitespace-nowrap text-[var(--tone-text)] tabular-nums",
            stock.is_short && "font-bold",
          )}
        >
          {stock.short_name}: {formatNumberVi(stock.units)}
        </li>
      ))}
    </ul>
  );
}

/** Says only what needs attention; nothing when every store in view has enough. */
export function StockAlert({ stocks }: { stocks: readonly ProductStoreStock[] }) {
  const short = stocks.filter((stock) => stock.is_short);
  if (short.length === 0) return null;
  const empty = short.filter((stock) => stock.units <= 0).length;
  const text =
    stocks.length === 1
      ? stockWord(short[0])
      : empty > 0
        ? `Hết tại ${empty} cơ sở`
        : `Sắp hết tại ${short.length} cơ sở`;
  return (
    <span
      className={cn(
        empty > 0 ? "tone-red" : "tone-orange",
        "inline-flex rounded-full bg-[var(--tone-soft)] px-2.5 py-0.5 text-xs font-semibold whitespace-nowrap text-[var(--tone-text)]",
      )}
    >
      {text}
    </span>
  );
}
