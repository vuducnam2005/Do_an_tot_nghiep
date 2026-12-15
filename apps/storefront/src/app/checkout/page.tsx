"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { ShieldCheck, AlertCircle, CheckCircle2, QrCode, CreditCard } from "lucide-react";
import { StorefrontApiError, formatVnd, sfFetch } from "@/lib/api";
import { useStorefront } from "@/components/storefront-provider";

interface PaymentMethodOption {
  code: "BANK_TRANSFER_MANUAL" | "VNPAY" | "SEPAY";
  label_vi: string;
  description_vi: string;
  enabled: boolean;
  requires_manual_verification: boolean;
  bank_info: {
    bank_short_name: string;
    bank_name: string;
    account_number: string;
    account_name: string;
  } | null;
}

interface PaymentMethodsResp {
  default_method: "BANK_TRANSFER_MANUAL" | "VNPAY" | "SEPAY" | null;
  methods: PaymentMethodOption[];
}

interface AddressRow {
  address_id: string;
  label: string;
  recipient_name: string;
  street_address: string;
  district_name: string;
  city_name: string;
  is_default: boolean;
}

interface PreviewResp {
  can_place_order: boolean;
  requires_payment_now: boolean;
  location_id: string;
  location_name: string;
  fulfillment_mode: string;
  lines: {
    product_sku: string;
    product_name: string;
    quantity: number;
    line_subtotal_vnd: number;
    line_discount_vnd: number;
    line_tax_vnd: number;
    line_net_vnd: number;
    sellable_qty: number;
    status: string;
    note_vi: string;
  }[];
  subtotal_vnd: number;
  discount_vnd: number;
  shipping_fee_vnd: number;
  tax_vnd: number;
  total_payable_vnd: number;
  coupon_applied: string | null;
  coupon_message_vi: string | null;
  blocking_reasons_vi: string[];
  alternative_branches: { location_id: string; location_name: string }[];
}

function createOrderIdempotencyKey(): string {
  return `ord_${Date.now()}_${Math.random().toString(36).slice(2, 10)}`;
}

function redirectToPaymentUrl(url: string): void {
  window.location.assign(url);
}

export default function CheckoutPage() {
  const router = useRouter();
  const { customer, authReady, stores, selectedLocationId, setSelectedLocationId, refreshAuthAndCart } = useStorefront();
  const [locationId, setLocationId] = useState(selectedLocationId);
  const [mode, setMode] = useState<"PICKUP_IN_STOCK" | "TRANSFER_PICKUP" | "PREORDER_PICKUP" | "DELIVERY">("PICKUP_IN_STOCK");
  const [addresses, setAddresses] = useState<AddressRow[]>([]);
  const [addressId, setAddressId] = useState("");
  const [couponCode, setCouponCode] = useState("");
  const [customerNote, setCustomerNote] = useState("");
  const [invoiceRequested, setInvoiceRequested] = useState(false);
  const [invoiceCompany, setInvoiceCompany] = useState("");
  const [invoiceTaxCode, setInvoiceTaxCode] = useState("");
  const [invoiceEmail, setInvoiceEmail] = useState("");
  const [invoiceAddress, setInvoiceAddress] = useState("");
  const [preview, setPreview] = useState<PreviewResp | null>(null);
  const [previewing, setPreviewing] = useState(false);
  const [placing, setPlacing] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [paymentMethods, setPaymentMethods] = useState<PaymentMethodOption[]>([]);
  const [methodsLoading, setMethodsLoading] = useState(true);
  const [methodsError, setMethodsError] = useState<string | null>(null);
  const [selectedPaymentMethod, setSelectedPaymentMethod] = useState<string>("");

  const effectiveLoc = locationId || selectedLocationId || stores[0]?.location_id || "";
  const enabledPaymentMethods = paymentMethods.filter((m) => m.enabled);
  const chosenPaymentMethod =
    enabledPaymentMethods.find((m) => m.code === selectedPaymentMethod) ??
    enabledPaymentMethods[0] ??
    null;

  useEffect(() => {
    let active = true;
    sfFetch<PaymentMethodsResp>("payment-methods")
      .then((res) => {
        if (!active) return;
        setPaymentMethods(res.methods);
        const firstEnabled = res.default_method ?? res.methods.find((m) => m.enabled)?.code ?? "";
        setSelectedPaymentMethod((prev) =>
          res.methods.some((m) => m.enabled && m.code === prev) ? prev : firstEnabled,
        );
      })
      .catch((e) => {
        if (!active) return;
        setMethodsError(
          e instanceof Error ? e.message : "Không thể tải danh sách phương thức thanh toán.",
        );
      })
      .finally(() => {
        if (active) setMethodsLoading(false);
      });
    return () => {
      active = false;
    };
  }, []);

  useEffect(() => {
    if (!customer) return;
    let active = true;
    sfFetch<AddressRow[]>("addresses")
      .then((rows) => {
        if (!active) return;
        setAddresses(rows);
        const def = rows.find((r) => r.is_default) ?? rows[0];
        if (def) setAddressId((prev) => prev || def.address_id);
      })
      .catch(() => {});
    return () => {
      active = false;
    };
  }, [customer]);

  async function runPreview() {
    if (!effectiveLoc) return;
    setPreviewing(true);
    setError(null);
    try {
      const res = await sfFetch<PreviewResp>("checkout/preview", {
        method: "POST",
        body: JSON.stringify({
          location_id: effectiveLoc,
          fulfillment_mode: mode,
          address_id: mode === "DELIVERY" ? addressId || null : null,
          coupon_code: couponCode.trim() || null,
        }),
      });
      setPreview(res);
    } catch (e) {
      setPreview(null);
      setError(e instanceof Error ? e.message : "Không thể kiểm tra điều kiện đặt hàng.");
    } finally {
      setPreviewing(false);
    }
  }

  async function placeOrder() {
    if (!effectiveLoc) return;
    setPlacing(true);
    setError(null);
    try {
      const idempKey = createOrderIdempotencyKey();
      const methodToUse = chosenPaymentMethod?.code ?? null;
      const order = await sfFetch<{ order_id: string; order_status: string; selected_payment_method?: string }>(
        "checkout/orders",
        {
          method: "POST",
          body: JSON.stringify({
            location_id: effectiveLoc,
            fulfillment_mode: mode,
            address_id: mode === "DELIVERY" ? addressId || null : null,
            coupon_code: couponCode.trim() || null,
            customer_note: customerNote.trim() || null,
            idempotency_key: idempKey,
            payment_method: methodToUse,
            invoice_requested: invoiceRequested,
            invoice_company_name: invoiceRequested ? invoiceCompany.trim() || null : null,
            invoice_tax_code: invoiceRequested ? invoiceTaxCode.trim() || null : null,
            invoice_email: invoiceRequested ? invoiceEmail.trim() || null : null,
            invoice_address: invoiceRequested ? invoiceAddress.trim() || null : null,
          }),
        },
      );
      await refreshAuthAndCart();
      if (order.order_status === "AWAITING_PAYMENT") {
        const orderMethod = order.selected_payment_method ?? methodToUse;
        if (orderMethod === "BANK_TRANSFER_MANUAL") {
          try {
            await sfFetch(`orders/${encodeURIComponent(order.order_id)}/bank-transfer`, {
              method: "POST",
            });
          } catch {
            // Order detail view will offer explicit retry if instruction call fails.
          }
          router.push(`/orders/${encodeURIComponent(order.order_id)}`);
          return;
        }
        if (orderMethod === "VNPAY") {
          try {
            const att = await sfFetch<{ payment_url: string }>(
              `orders/${encodeURIComponent(order.order_id)}/payment-attempts`,
              { method: "POST", body: JSON.stringify({ env_mode: "sandbox" }) },
            );
            const parsedPay = new URL(att.payment_url);
            if (parsedPay.protocol !== "https:") {
              throw new Error("Đường dẫn cổng thanh toán không an toàn.");
            }
            redirectToPaymentUrl(parsedPay.toString());
            return;
          } catch (payErr) {
            if (payErr instanceof StorefrontApiError && payErr.status === 503) {
              router.push(`/orders/${encodeURIComponent(order.order_id)}?payment=pending_config`);
              return;
            }
            router.push(`/orders/${encodeURIComponent(order.order_id)}`);
            return;
          }
        }
      }
      router.push(`/orders/${encodeURIComponent(order.order_id)}`);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Đặt hàng không thành công.");
    } finally {
      setPlacing(false);
    }
  }

  if (!authReady) return <div className="py-12 text-center text-sm text-[#57534E]">Đang tải…</div>;
  if (!customer) {
    return (
      <div className="mx-auto max-w-md rounded-2xl border border-[#E7E5E4] bg-white p-8 text-center">
        <p className="text-sm text-[#57534E]">Vui lòng đăng nhập để đặt hàng và thanh toán trực tuyến.</p>
        <Link href="/login?next=/checkout" className="mt-4 inline-flex rounded-xl bg-[#0F766E] px-5 py-2 text-sm font-medium text-white">
          Đăng nhập
        </Link>
      </div>
    );
  }

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight">Xác nhận đặt hàng &amp; Thanh toán</h1>
        <p className="mt-1 text-sm text-[#57534E]">
          Mỗi đơn được xử lý bởi một chi nhánh duy nhất. Tổng tiền được tính và xác nhận trực tiếp từ hệ thống cửa hàng.
        </p>
      </div>

      {error ? <div className="rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-800">{error}</div> : null}

      <div className="grid gap-6 lg:grid-cols-3">
        <div className="space-y-5 lg:col-span-2">
          <section className="rounded-2xl border border-[#E7E5E4] bg-white p-5 space-y-4">
            <h2 className="text-base font-semibold">1. Chọn chi nhánh &amp; hình thức nhận hàng</h2>
            <label className="block text-xs font-medium">
              Chi nhánh xử lý
              <select
                value={effectiveLoc}
                onChange={(e) => {
                  setLocationId(e.target.value);
                  setSelectedLocationId(e.target.value);
                  setPreview(null);
                }}
                className="mt-1 w-full rounded-xl border border-[#D6D3D1] px-3 py-2 text-sm"
              >
                {stores.map((s) => (
                  <option key={s.location_id} value={s.location_id}>
                    {s.location_name} ({s.accepting_new_orders ? "Đang nhận đơn" : "Tạm ngưng đơn mới"})
                  </option>
                ))}
              </select>
            </label>

            <div className="grid gap-2.5 sm:grid-cols-2 text-xs">
              {(
                [
                  ["PICKUP_IN_STOCK", "Nhận tại quầy (hàng có sẵn)"],
                  ["TRANSFER_PICKUP", "Điều chuyển từ chi nhánh khác"],
                  ["PREORDER_PICKUP", "Đặt trước theo lịch hẹn"],
                  ["DELIVERY", "Giao hàng tận nơi"],
                ] as const
              ).map(([val, label]) => (
                <label
                  key={val}
                  className={`flex cursor-pointer items-center gap-2 rounded-xl border p-3 font-medium ${
                    mode === val ? "border-[#0F766E] bg-[#F0FDFA] text-[#115E59]" : "border-[#E7E5E4]"
                  }`}
                >
                  <input
                    type="radio"
                    checked={mode === val}
                    onChange={() => {
                      setMode(val);
                      setPreview(null);
                    }}
                  />
                  {label}
                </label>
              ))}
            </div>

            {mode === "DELIVERY" ? (
              <div className="space-y-2 rounded-xl border border-[#E7E5E4] bg-[#FAFAF9] p-3 text-xs">
                <p className="font-semibold">Chọn địa chỉ giao hàng</p>
                {addresses.length === 0 ? (
                  <p className="text-[#57534E]">
                    Bạn chưa có địa chỉ lưu sẵn.{" "}
                    <Link href="/account" className="font-medium text-[#0F766E] underline">
                      Thêm địa chỉ trong tài khoản
                    </Link>
                  </p>
                ) : (
                  <select
                    value={addressId}
                    onChange={(e) => {
                      setAddressId(e.target.value);
                      setPreview(null);
                    }}
                    className="w-full rounded-lg border border-[#D6D3D1] bg-white px-3 py-2 text-sm"
                  >
                    {addresses.map((a) => (
                      <option key={a.address_id} value={a.address_id}>
                        {a.label}: {a.recipient_name} — {a.street_address}, {a.district_name}
                      </option>
                    ))}
                  </select>
                )}
              </div>
            ) : null}
          </section>

          <section className="rounded-2xl border border-[#E7E5E4] bg-white p-5 space-y-3 text-xs">
            <h2 className="text-base font-semibold">2. Mã ưu đãi, ghi chú &amp; yêu cầu hóa đơn</h2>
            <div className="flex gap-2">
              <input
                value={couponCode}
                onChange={(e) => setCouponCode(e.target.value.toUpperCase())}
                placeholder="Nhập mã ưu đãi (nếu có)"
                className="flex-1 rounded-xl border border-[#D6D3D1] px-3 py-2 text-sm"
              />
              <button
                type="button"
                disabled={previewing || !effectiveLoc}
                onClick={() => void runPreview()}
                className="rounded-xl bg-[#1C1917] px-4 py-2 text-sm font-medium text-white disabled:opacity-50"
              >
                {previewing ? "Đang tính…" : "Kiểm tra tồn & giá"}
              </button>
            </div>

            <textarea
              rows={2}
              value={customerNote}
              onChange={(e) => setCustomerNote(e.target.value)}
              placeholder="Ghi chú cho cửa hàng (tùy chọn)"
              className="w-full rounded-xl border border-[#D6D3D1] px-3 py-2 text-sm"
            />

            <label className="flex items-center gap-2 font-medium text-[#44403C]">
              <input type="checkbox" checked={invoiceRequested} onChange={(e) => setInvoiceRequested(e.target.checked)} />
              Gửi yêu cầu thông tin hóa đơn (biên nhận đặt hàng chờ đối soát xuất hóa đơn)
            </label>
            {invoiceRequested ? (
              <div className="grid gap-2 sm:grid-cols-2">
                <input value={invoiceCompany} onChange={(e) => setInvoiceCompany(e.target.value)} placeholder="Tên đơn vị/công ty" className="rounded-lg border border-[#D6D3D1] px-3 py-2 text-sm" />
                <input value={invoiceTaxCode} onChange={(e) => setInvoiceTaxCode(e.target.value)} placeholder="Mã số thuế" className="rounded-lg border border-[#D6D3D1] px-3 py-2 text-sm" />
                <input value={invoiceEmail} onChange={(e) => setInvoiceEmail(e.target.value)} placeholder="Email nhận thông tin" className="rounded-lg border border-[#D6D3D1] px-3 py-2 text-sm" />
                <input value={invoiceAddress} onChange={(e) => setInvoiceAddress(e.target.value)} placeholder="Địa chỉ xuất hóa đơn" className="rounded-lg border border-[#D6D3D1] px-3 py-2 text-sm" />
              </div>
            ) : null}
          </section>

          {preview ? (
            <section className="rounded-2xl border border-[#E7E5E4] bg-white p-5 space-y-3 text-xs">
              <h2 className="text-base font-semibold">Chẩn đoán khả năng phục vụ tại {preview.location_name}</h2>
              {preview.blocking_reasons_vi.length > 0 ? (
                <div className="space-y-1 rounded-xl border border-amber-200 bg-amber-50 p-3 text-amber-900">
                  {preview.blocking_reasons_vi.map((r, i) => (
                    <p key={i} className="flex items-start gap-1.5"><AlertCircle className="mt-0.5 h-3.5 w-3.5 shrink-0" />{r}</p>
                  ))}
                  {preview.alternative_branches.length > 0 ? (
                    <div className="mt-2 flex flex-wrap gap-2">
                      {preview.alternative_branches.map((ab) => (
                        <button
                          key={ab.location_id}
                          type="button"
                          onClick={() => {
                            setLocationId(ab.location_id);
                            setPreview(null);
                          }}
                          className="rounded-lg bg-white px-2.5 py-1 font-medium text-[#0F766E] shadow-xs"
                        >
                          Đổi sang {ab.location_name}
                        </button>
                      ))}
                    </div>
                  ) : null}
                </div>
              ) : (
                <p className="flex items-center gap-1.5 rounded-xl bg-emerald-50 px-3 py-2 font-medium text-emerald-800">
                  <CheckCircle2 className="h-4 w-4" />
                  Đơn hàng đủ điều kiện đặt tại {preview.location_name}.
                </p>
              )}
              <ul className="divide-y divide-[#F5F5F4]">
                {preview.lines.map((l) => (
                  <li key={l.product_sku} className="flex items-start justify-between gap-2 py-2">
                    <div>
                      <p className="font-medium text-[#1C1917]">{l.product_name} × {l.quantity}</p>
                      <p className="text-[#57534E]">{l.note_vi}</p>
                    </div>
                    <span className="tabular-nums font-medium">{formatVnd(l.line_net_vnd)}</span>
                  </li>
                ))}
              </ul>
            </section>
          ) : null}
        </div>

        <aside className="h-fit space-y-4 rounded-2xl border border-[#E7E5E4] bg-white p-5">
          <h2 className="text-base font-semibold">Chi phí đơn hàng</h2>
          {!preview ? (
            <p className="text-xs text-[#57534E]">
              Nhấn <strong>Kiểm tra tồn &amp; giá</strong> để máy chủ tính chính xác phí vận chuyển, mã ưu đãi và thuế trước khi chốt đơn.
            </p>
          ) : (
            <dl className="space-y-2 text-sm">
              <div className="flex justify-between"><dt className="text-[#57534E]">Tạm tính</dt><dd className="tabular-nums">{formatVnd(preview.subtotal_vnd)}</dd></div>
              <div className="flex justify-between"><dt className="text-[#57534E]">Ưu đãi</dt><dd className="tabular-nums text-emerald-700">-{formatVnd(preview.discount_vnd)}</dd></div>
              <div className="flex justify-between"><dt className="text-[#57534E]">Phí giao hàng</dt><dd className="tabular-nums">{formatVnd(preview.shipping_fee_vnd)}</dd></div>
              <div className="flex justify-between"><dt className="text-[#57534E]">Thuế VAT</dt><dd className="tabular-nums">{formatVnd(preview.tax_vnd)}</dd></div>
              <div className="flex justify-between border-t border-[#E7E5E4] pt-2 text-base font-semibold">
                <dt>Tổng thanh toán</dt>
                <dd className="tabular-nums text-[#0F766E]">{formatVnd(preview.total_payable_vnd)}</dd>
              </div>
            </dl>
          )}
          <div className="space-y-2.5">
            <h3 className="text-xs font-semibold uppercase tracking-wide text-[#57534E]">
              Phương thức thanh toán
            </h3>
            {methodsLoading ? (
              <p className="rounded-xl bg-[#FAFAF9] p-3 text-xs text-[#57534E]">
                Đang tải phương thức thanh toán…
              </p>
            ) : methodsError ? (
              <p className="rounded-xl border border-red-200 bg-red-50 p-3 text-xs text-red-800">
                {methodsError}
              </p>
            ) : enabledPaymentMethods.length === 0 ? (
              <p className="rounded-xl border border-amber-200 bg-amber-50 p-3 text-xs text-amber-900">
                Hiện chưa có phương thức thanh toán sẵn sàng. Vui lòng thử lại sau.
              </p>
            ) : (
              <div className="space-y-2">
                {enabledPaymentMethods.map((m) => {
                  const active = chosenPaymentMethod?.code === m.code;
                  return (
                    <label
                      key={m.code}
                      className={`flex cursor-pointer items-start gap-2.5 rounded-xl border p-3 text-xs transition ${
                        active
                          ? "border-[#0F766E] bg-[#F0FDFA] text-[#115E59]"
                          : "border-[#E7E5E4] bg-white text-[#44403C]"
                      }`}
                    >
                      <input
                        type="radio"
                        name="payment_method"
                        className="mt-0.5"
                        checked={active}
                        onChange={() => setSelectedPaymentMethod(m.code)}
                      />
                      <span className="min-w-0 flex-1 space-y-0.5">
                        <span className="flex items-center gap-1.5 font-semibold">
                          {m.code === "BANK_TRANSFER_MANUAL" ? (
                            <QrCode className="h-3.5 w-3.5 shrink-0" />
                          ) : (
                            <CreditCard className="h-3.5 w-3.5 shrink-0" />
                          )}
                          {m.label_vi}
                        </span>
                        <span className="block text-[11px] leading-relaxed text-[#57534E]">
                          {m.description_vi}
                        </span>
                        {m.bank_info ? (
                          <span className="block pt-0.5 text-[11px] font-medium text-[#115E59]">
                            {m.bank_info.bank_short_name} · {m.bank_info.account_number} · {m.bank_info.account_name}
                          </span>
                        ) : null}
                      </span>
                    </label>
                  );
                })}
              </div>
            )}
          </div>
          <div className="rounded-xl bg-[#F0FDFA] p-3 text-xs text-[#115E59]">
            <p className="flex items-center gap-1.5 font-semibold">
              <ShieldCheck className="h-4 w-4 shrink-0" />
              Xác nhận thanh toán minh bạch
            </p>
            <p className="mt-1">
              {chosenPaymentMethod?.code === "BANK_TRANSFER_MANUAL"
                ? "Đơn hàng chỉ chuyển sang đã thanh toán sau khi cửa hàng đối chiếu và xác nhận đã nhận tiền."
                : "Đơn hàng chỉ xác nhận thanh toán khi hệ thống ghi nhận kết quả hợp lệ."}
            </p>
          </div>
          <button
            type="button"
            disabled={
              !preview ||
              !preview.can_place_order ||
              placing ||
              (preview.requires_payment_now && !chosenPaymentMethod)
            }
            onClick={() => void placeOrder()}
            className="w-full rounded-xl bg-[#0F766E] py-2.5 text-sm font-medium text-white hover:bg-[#115E59] disabled:opacity-40"
          >
            {placing
              ? "Đang tạo đơn hàng…"
              : !preview?.requires_payment_now
                ? "Gửi yêu cầu đặt trước"
                : chosenPaymentMethod?.code === "BANK_TRANSFER_MANUAL"
                  ? "Đặt hàng & Xem mã QR chuyển khoản"
                  : "Đặt hàng & Thanh toán VNPAY"}
          </button>
        </aside>
      </div>
    </div>
  );
}
