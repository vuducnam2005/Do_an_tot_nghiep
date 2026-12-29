"use client";

import { useState } from "react";
import Link from "next/link";
import { CalendarClock, CircleCheck, Layers, PackageOpen, Plus, ShieldX, X } from "lucide-react";
import { describeExpiry } from "@/components/advisor/advisor-helpers";
import { LOAD_FAILED, type AdvisorScope } from "@/components/advisor/advisor-scope";
import type { AdvisorAccess } from "@/components/advisor/advisor-view";
import { LotForm } from "@/components/advisor/lot-form";
import { Panel } from "@/components/charts/chart-parts";
import { LevelColumns, type LevelColumn } from "@/components/charts/level-columns";
import { buildDecisionsHref } from "@/components/decisions/policy-helpers";
import { ProductThumb } from "@/components/products/product-thumb";
import { StoreChips, storesInView } from "@/components/products/stock-look";
import { FigureCard, FigureRow } from "@/components/shared/figure-card";
import { LoadError } from "@/components/shared/load-state";
import { Button } from "@/components/ui/button";
import { PillTabs } from "@/components/ui/pill-tabs";
import { Skeleton } from "@/components/ui/skeleton";
import {
  fetchAdvisorInventoryExpiry,
  postUpdateInventoryLotStatus,
} from "@/lib/api/advisor-client";
import { fetchProducts } from "@/lib/api/client";
import { formatDateVi, formatNumberVi } from "@/lib/formatters/retail";
import { formatUserFacingError } from "@/lib/plain-language";
import { useRealtimeDomains } from "@/lib/realtime/system-pulse-client";
import { useRequest } from "@/lib/use-request";
import { useUrlParams } from "@/lib/use-url-params";
import type {
  AdvisorCoverBucketKey,
  AdvisorInventoryExpiryResponse,
  InventoryLotItem,
} from "@/types/advisor";
import type { ProductListResponse } from "@/types/products";
import type { Tone } from "@/components/shared/figure-card";

const LIST_SIZE = 8;

const COVER_TONES: Record<AdvisorCoverBucketKey, Tone> = {
  EMPTY: "red",
  UNDER_7: "red",
  DAYS_7_14: "orange",
  DAYS_14_30: "teal",
  DAYS_30_60: "green",
  OVER_60: "amber",
};

/** The expiry windows of the answer, folded into the four that call for a different action. */
export function groupExpiry(data: Pick<AdvisorInventoryExpiryResponse, "expiry_windows">): {
  expired: number;
  week: number;
  month: number;
  later: number;
} {
  const lots = (key: string) =>
    data.expiry_windows?.find((item) => item.window_key === key)?.lots_count ?? 0;
  return {
    expired: lots("EXPIRED"),
    week: lots("DAYS_0_7"),
    month: lots("DAYS_8_14") + lots("DAYS_15_30"),
    later: lots("DAYS_GT_30"),
  };
}

type Work = "short" | "high" | "lots";

const ACTION =
  "inline-flex h-8 shrink-0 items-center rounded-lg border border-border-strong bg-surface px-3 text-xs font-semibold text-primary hover:bg-surface-subtle focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary";

function Calm({ children }: { children: React.ReactNode }) {
  return (
    <p className="flex items-center gap-2 py-6 text-sm text-text-secondary">
      <CircleCheck className="h-5 w-5 text-success-text" aria-hidden="true" />
      {children}
    </p>
  );
}

function ProductWork({
  products,
  storeId,
  kind,
  canDecide,
}: {
  products: ProductListResponse;
  storeId: string | null;
  kind: "short" | "high";
  canDecide: boolean;
}) {
  if (products.items.length === 0) {
    return (
      <Calm>
        {kind === "short" ? "Không có mặt hàng nào sắp hết." : "Không có mặt hàng nào tồn quá cao."}
      </Calm>
    );
  }
  const list = new URLSearchParams({
    stock_level: kind === "short" ? "NEEDS_STOCK" : "HIGH_STOCK",
  });
  if (storeId) list.set("location_id", storeId);
  return (
    <>
      <ul className="divide-y divide-border">
        {products.items.map((item) => (
          <li key={item.product_id} className="flex flex-wrap items-center gap-3 py-3">
            <ProductThumb url={item.primary_thumbnail_url} alt="" />
            <span className="min-w-0 flex-1 basis-52">
              <span className="line-clamp-2 text-sm leading-5 font-semibold text-on-surface">
                {item.product_name}
              </span>
              <span className="mt-1 block">
                <StoreChips stocks={storesInView(item, storeId)} />
              </span>
            </span>
            {canDecide ? (
              <Link
                href={buildDecisionsHref({
                  locationId: storeId,
                  productId: item.external_product_id,
                })}
                className={ACTION}
              >
                {kind === "short" ? "Bổ sung hàng" : "Xả tồn"}
              </Link>
            ) : null}
          </li>
        ))}
      </ul>
      {products.total > products.items.length ? (
        <Link
          href={`/products?${list}`}
          className="mt-1 inline-block rounded text-sm font-semibold text-primary hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
        >
          Xem cả {formatNumberVi(products.total)} mặt hàng
        </Link>
      ) : null}
    </>
  );
}

type LotAction = "QUARANTINE" | "RELEASE";

function LotWork({
  lots,
  access,
  hasLots,
  onChanged,
}: {
  lots: readonly InventoryLotItem[];
  access: AdvisorAccess;
  hasLots: boolean;
  onChanged: (message: string) => void;
}) {
  const [busyId, setBusyId] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  async function change(lot: InventoryLotItem, action: LotAction) {
    setBusyId(lot.public_id);
    setError(null);
    try {
      // The note is kept in the stock log
      await postUpdateInventoryLotStatus(lot.public_id, {
        action,
        note:
          action === "QUARANTINE"
            ? `Cách ly lô ${lot.lot_code} để kiểm tra hạn dùng theo quy trình kho`
            : `Mở lại lô ${lot.lot_code} sau khi xác nhận còn hạn đạt chuẩn`,
      });
      onChanged(
        action === "QUARANTINE"
          ? `Đã cách ly lô ${lot.lot_code}.`
          : `Đã mở lại lô ${lot.lot_code}.`,
      );
    } catch (caught) {
      setError(formatUserFacingError(caught));
    } finally {
      setBusyId(null);
    }
  }

  if (lots.length === 0) {
    return (
      <Calm>
        {hasLots ? "Không có lô nào trong nhóm này." : "Chưa ghi nhận lô hàng và hạn dùng nào."}
      </Calm>
    );
  }
  return (
    <>
      {error ? <LoadError className="mb-2" message={error} /> : null}
      <ul className="divide-y divide-border">
        {lots.map((lot) => {
          const expiry = describeExpiry(lot.days_until_expiry);
          const isolated = lot.status === "QUARANTINED";
          return (
            <li key={lot.public_id} className="flex flex-wrap items-center gap-x-4 gap-y-2 py-3">
              <span className="min-w-0 flex-1 basis-60">
                <span className="line-clamp-2 text-sm leading-5 font-semibold text-on-surface">
                  {lot.product_name}
                </span>
                <span className="block text-xs text-text-secondary">
                  {lot.location_name} · Lô {lot.lot_code}
                  {lot.expiry_date ? ` · HSD ${formatDateVi(lot.expiry_date)}` : ""}
                </span>
              </span>
              <span className="text-sm font-bold text-on-surface tabular-nums">
                {formatNumberVi(lot.remaining_quantity)} {lot.unit}
              </span>
              <span
                className={`tone-${isolated ? "slate" : expiry.tone} rounded-full bg-[var(--tone-soft)] px-2.5 py-0.5 text-xs font-semibold whitespace-nowrap text-[var(--tone-text)]`}
              >
                {isolated ? "Đang cách ly" : expiry.text}
              </span>
              <span className="flex gap-2">
                {access.canAdjustStock ? (
                  <Button
                    size="sm"
                    variant="outline"
                    disabled={busyId === lot.public_id}
                    onClick={() => void change(lot, isolated ? "RELEASE" : "QUARANTINE")}
                  >
                    {isolated ? "Mở lại" : "Cách ly"}
                  </Button>
                ) : null}
                {access.canViewDecisions && !isolated ? (
                  <Link
                    href={buildDecisionsHref({
                      locationId: lot.location_id,
                      productId: lot.product_id,
                    })}
                    className={ACTION}
                  >
                    Xả tồn
                  </Link>
                ) : null}
              </span>
            </li>
          );
        })}
      </ul>
    </>
  );
}

/** Whether there is enough to sell, whether too much sleeps, and which lots run out of time. */
export function StockTab({ scope, access }: { scope: AdvisorScope; access: AdvisorAccess }) {
  const [params, update] = useUrlParams();
  const search = params.get("q");
  const storeId = scope.locationId ?? null;
  const [picked, setPicked] = useState<Work | null>(null);
  const [lotForm, setLotForm] = useState(false);
  const [notice, setNotice] = useState<string | null>(null);
  const stock = useRequest(
    JSON.stringify([scope, search]),
    (signal) =>
      fetchAdvisorInventoryExpiry({ ...scope, search: search ?? undefined, pageSize: 1 }, signal),
    LOAD_FAILED,
    "advisor-stock",
  );
  const products = (level: "NEEDS_STOCK" | "HIGH_STOCK") => (signal: AbortSignal) =>
    fetchProducts(
      {
        stockLevel: level,
        sort: level === "NEEDS_STOCK" ? "stock_asc" : "stock_desc",
        locationId: scope.locationId,
        category: scope.category,
        q: search ?? undefined,
        pageSize: LIST_SIZE,
      },
      signal,
    );
  const productKey = JSON.stringify([scope.locationId, scope.category, search]);
  const short = useRequest(productKey, products("NEEDS_STOCK"), LOAD_FAILED, "advisor-short");
  const high = useRequest(productKey, products("HIGH_STOCK"), LOAD_FAILED, "advisor-high");

  const data = stock.data;
  const expiry = data ? groupExpiry(data) : null;
  const soon = expiry ? expiry.week + expiry.month : 0;
  const lots = (data?.urgent_lots ?? []).filter(
    (lot) => lot.days_until_expiry !== null && lot.days_until_expiry <= 30,
  );
  // Someone who followed a link to one lot should land on the lots
  const work: Work = picked ?? (search ? "lots" : "short");
  const error = stock.error ?? short.error ?? high.error;
  const cover: LevelColumn[] = (data?.cover_buckets ?? []).map((bucket) => ({
    id: bucket.key,
    label: bucket.label_vi,
    value: bucket.count,
    tone: COVER_TONES[bucket.key],
  }));
  const reloadAll = () => {
    stock.reload();
    short.reload();
    high.reload();
  };
  useRealtimeDomains(
    ["inventory", "products_pricing", "sales", "commerce_orders", "purchasing_finance", "promotions_vouchers"],
    () => {
      stock.reload({ silent: true });
      short.reload({ silent: true });
      high.reload({ silent: true });
    },
    { debounceMs: 300 },
  );

  return (
    <div className="space-y-4">
      {search ? (
        <button
          type="button"
          onClick={() => update({ q: null })}
          className="tone-blue inline-flex h-9 cursor-pointer items-center gap-1.5 rounded-lg border border-[var(--tone)] bg-[var(--tone-soft)] px-3 text-sm font-semibold text-[var(--tone-text)] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
        >
          Đang lọc: {search}
          <X className="h-4 w-4" aria-label="Bỏ lọc" />
        </button>
      ) : null}
      <FigureRow label="Sức khỏe tồn kho">
        <FigureCard
          testId="stock-short"
          label="Mặt hàng sắp thiếu / hết"
          tone="red"
          strong
          icon={PackageOpen}
          loading={!short.data && !short.error}
          value={short.data ? formatNumberVi(short.data.total) : "—"}
          note="Đã chạm mức tồn tối thiểu tại cơ sở"
        />
        <FigureCard
          testId="stock-high"
          label="Mặt hàng tồn đọng cao"
          tone="amber"
          strong
          icon={Layers}
          loading={!high.data && !high.error}
          value={high.data ? formatNumberVi(high.data.total) : "—"}
          note="Hơn 5 lần mức tồn tối thiểu"
        />
        <FigureCard
          testId="stock-soon"
          label="Lô cận hạn trong 30 ngày"
          tone="orange"
          strong
          icon={CalendarClock}
          loading={!expiry && !stock.error}
          value={expiry ? formatNumberVi(soon) : "—"}
          note={expiry ? `${formatNumberVi(expiry.week)} lô chỉ còn trong 7 ngày` : undefined}
        />
        <FigureCard
          testId="stock-expired"
          label="Lô quá hạn cần cách ly"
          tone={expiry?.expired ? "red" : "green"}
          strong
          icon={ShieldX}
          loading={!expiry && !stock.error}
          value={expiry ? formatNumberVi(expiry.expired) : "—"}
          note={expiry?.expired ? "Rút khỏi quầy ngay hôm nay" : "Không có lô nào quá hạn"}
        />
      </FigureRow>

      {error ? <LoadError message={error} onRetry={reloadAll} /> : null}
      <div className="grid gap-4 xl:grid-cols-2">
        <Panel
          testId="advisor-cover"
          title="Tồn đủ bán trong bao lâu"
          note="Số mặt hàng tại cơ sở, theo sức bán 30 ngày gần nhất"
        >
          {data ? (
            <>
              <LevelColumns label="Số mặt hàng theo số ngày đủ bán" columns={cover} />
              {data.unsold_store_products_count ? (
                <p className="mt-3 text-xs text-text-secondary">
                  {formatNumberVi(data.unsold_store_products_count)} lượt mặt hàng tại cơ sở chưa
                  bán trong 30 ngày nên chưa tính được.
                </p>
              ) : null}
            </>
          ) : (
            <Skeleton className="h-60 rounded-lg" />
          )}
        </Panel>
        <Panel testId="advisor-expiry" title="Hạn dùng của các lô hàng" note="Số lô còn hàng">
          {expiry ? (
            <LevelColumns
              label="Số lô theo hạn dùng"
              columns={[
                { id: "expired", label: "Đã quá hạn", value: expiry.expired, tone: "red" },
                { id: "week", label: "Trong 7 ngày", value: expiry.week, tone: "orange" },
                { id: "month", label: "8–30 ngày", value: expiry.month, tone: "amber" },
                { id: "later", label: "Còn hạn dài", value: expiry.later, tone: "green" },
              ]}
            />
          ) : (
            <Skeleton className="h-60 rounded-lg" />
          )}
        </Panel>
      </div>

      <Panel
        testId="advisor-stock-work"
        title="Cần hành động ngay"
        actions={
          access.canAdjustStock && data ? (
            <Button
              size="sm"
              variant="outline"
              onClick={() => setLotForm(true)}
              data-testid="lot-new"
            >
              <Plus className="h-4 w-4" aria-hidden="true" />
              Ghi nhận lô mới
            </Button>
          ) : undefined
        }
      >
        <PillTabs
          label="Nhóm cần xử lý"
          active={work}
          onSelect={setPicked}
          tabs={[
            { id: "short", label: `Sắp hết (${formatNumberVi(short.data?.total ?? 0)})` },
            { id: "high", label: `Tồn cao (${formatNumberVi(high.data?.total ?? 0)})` },
            {
              id: "lots",
              label: `Lô cận hạn (${formatNumberVi(lots.length)})`,
              testId: "work-lots",
            },
          ]}
        />
        {notice ? (
          <p
            role="status"
            className="mt-3 rounded-lg bg-success-bg px-3 py-2 text-sm text-success-text"
          >
            {notice}
          </p>
        ) : null}
        <div className="mt-2">
          {work === "lots" ? (
            data ? (
              <LotWork
                lots={lots}
                access={access}
                hasLots={data.has_lot_data}
                onChanged={(message) => {
                  setNotice(message);
                  stock.reload();
                }}
              />
            ) : (
              <Skeleton className="h-60 rounded-lg" />
            )
          ) : (work === "short" ? short.data : high.data) ? (
            <ProductWork
              products={(work === "short" ? short.data : high.data) as ProductListResponse}
              storeId={storeId}
              kind={work}
              canDecide={access.canViewDecisions}
            />
          ) : (
            <Skeleton className="h-60 rounded-lg" />
          )}
        </div>
      </Panel>
      {lotForm && data ? (
        <LotForm
          places={data.scope.available_branches}
          defaultPlaceId={storeId}
          onClose={() => setLotForm(false)}
          onSaved={(message) => {
            setLotForm(false);
            setPicked("lots");
            setNotice(message);
            stock.reload();
          }}
        />
      ) : null}
    </div>
  );
}
