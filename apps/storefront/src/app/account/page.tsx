"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { LogOut, MapPin, Plus, Trash2 } from "lucide-react";
import { sfFetch } from "@/lib/api";
import { useStorefront } from "@/components/storefront-provider";

interface AddressRow {
  address_id: string;
  label: string;
  recipient_name: string;
  recipient_phone: string;
  city_name: string;
  district_name: string;
  ward_name: string | null;
  street_address: string;
  is_default: boolean;
}

export default function AccountPage() {
  const router = useRouter();
  const { customer, authReady, logout } = useStorefront();
  const [addresses, setAddresses] = useState<AddressRow[]>([]);
  const [label, setLabel] = useState("Nhà riêng");
  const [recipientName, setRecipientName] = useState("");
  const [recipientPhone, setRecipientPhone] = useState("");
  const [cityName, setCityName] = useState("TP. Hồ Chí Minh");
  const [districtName, setDistrictName] = useState("");
  const [streetAddress, setStreetAddress] = useState("");
  const [curPw, setCurPw] = useState("");
  const [newPw, setNewPw] = useState("");
  const [notice, setNotice] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!customer) return;
    let active = true;
    sfFetch<AddressRow[]>("addresses")
      .then((rows) => {
        if (active) setAddresses(rows);
      })
      .catch(() => {});
    return () => {
      active = false;
    };
  }, [customer]);

  async function addAddress(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    setNotice(null);
    try {
      const created = await sfFetch<AddressRow>("addresses", {
        method: "POST",
        body: JSON.stringify({
          label,
          recipient_name: recipientName.trim(),
          recipient_phone: recipientPhone.trim(),
          city_name: cityName.trim(),
          district_name: districtName.trim(),
          street_address: streetAddress.trim(),
          is_default: addresses.length === 0,
        }),
      });
      setAddresses((prev) => [created, ...prev]);
      setRecipientName("");
      setRecipientPhone("");
      setDistrictName("");
      setStreetAddress("");
      setNotice("Đã lưu địa chỉ nhận hàng mới.");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Không thể thêm địa chỉ.");
    }
  }

  async function deleteAddress(id: string) {
    try {
      await sfFetch(`addresses/${encodeURIComponent(id)}`, { method: "DELETE" });
      setAddresses((prev) => prev.filter((a) => a.address_id !== id));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Không thể xóa địa chỉ.");
    }
  }

  async function changePw(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    setNotice(null);
    try {
      await sfFetch("auth/change-password", {
        method: "POST",
        body: JSON.stringify({ current_password: curPw, new_password: newPw }),
      });
      setCurPw("");
      setNewPw("");
      await logout();
      router.push("/login");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Không thể đổi mật khẩu.");
    }
  }

  if (!authReady) {
    return <div className="py-12 text-center text-sm text-[#57534E]">Đang tải thông tin tài khoản…</div>;
  }

  if (!customer) {
    return (
      <div className="mx-auto max-w-md rounded-2xl border border-[#E7E5E4] bg-white p-8 text-center">
        <p className="text-sm text-[#57534E]">Vui lòng đăng nhập để quản lý hồ sơ và sổ địa chỉ.</p>
        <Link href="/login?next=/account" className="mt-4 inline-flex rounded-xl bg-[#0F766E] px-5 py-2 text-sm font-medium text-white">
          Đăng nhập
        </Link>
      </div>
    );
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-[#E7E5E4] bg-white p-5">
        <div>
          <h1 className="text-xl font-semibold">{customer.full_name}</h1>
          <p className="text-sm text-[#57534E]">{customer.email} {customer.phone ? `· ${customer.phone}` : ""}</p>
        </div>
        <button
          type="button"
          onClick={() => void logout().then(() => router.push("/"))}
          className="inline-flex items-center gap-1.5 rounded-xl border border-[#D6D3D1] px-4 py-2 text-sm font-medium hover:bg-[#F5F5F4]"
        >
          <LogOut className="h-4 w-4" />
          Đăng xuất
        </button>
      </div>

      {error ? <div className="rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-800">{error}</div> : null}
      {notice ? <div className="rounded-xl border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm text-emerald-800">{notice}</div> : null}

      <div className="grid gap-6 lg:grid-cols-2">
        <section className="space-y-4 rounded-2xl border border-[#E7E5E4] bg-white p-5">
          <h2 className="flex items-center gap-2 text-base font-semibold">
            <MapPin className="h-4 w-4 text-[#0F766E]" />
            Sổ địa chỉ nhận hàng
          </h2>
          {addresses.length === 0 ? (
            <p className="text-xs text-[#57534E]">Chưa có địa chỉ nào được lưu.</p>
          ) : (
            <div className="space-y-2">
              {addresses.map((a) => (
                <div key={a.address_id} className="flex items-start justify-between gap-2 rounded-xl border border-[#E7E5E4] p-3 text-xs">
                  <div>
                    <p className="font-semibold">{a.label} — {a.recipient_name} ({a.recipient_phone})</p>
                    <p className="mt-0.5 text-[#57534E]">{a.street_address}, {a.district_name}, {a.city_name}</p>
                  </div>
                  <button
                    type="button"
                    aria-label="Xóa địa chỉ"
                    onClick={() => void deleteAddress(a.address_id)}
                    className="rounded-lg p-1.5 text-stone-500 hover:bg-red-50 hover:text-red-700"
                  >
                    <Trash2 className="h-4 w-4" />
                  </button>
                </div>
              ))}
            </div>
          )}

          <form onSubmit={(e) => void addAddress(e)} className="space-y-2.5 border-t border-[#E7E5E4] pt-4 text-xs">
            <p className="flex items-center gap-1 font-semibold"><Plus className="h-3.5 w-3.5" /> Thêm địa chỉ mới</p>
            <div className="grid grid-cols-2 gap-2">
              <input value={label} onChange={(e) => setLabel(e.target.value)} placeholder="Nhãn (Nhà riêng…)" className="rounded-lg border border-[#D6D3D1] px-2.5 py-2" required />
              <input value={recipientName} onChange={(e) => setRecipientName(e.target.value)} placeholder="Người nhận" className="rounded-lg border border-[#D6D3D1] px-2.5 py-2" required />
              <input value={recipientPhone} onChange={(e) => setRecipientPhone(e.target.value)} placeholder="Số điện thoại" className="rounded-lg border border-[#D6D3D1] px-2.5 py-2" required />
              <input value={districtName} onChange={(e) => setDistrictName(e.target.value)} placeholder="Quận/Huyện" className="rounded-lg border border-[#D6D3D1] px-2.5 py-2" required />
            </div>
            <input value={cityName} onChange={(e) => setCityName(e.target.value)} placeholder="Tỉnh/Thành phố" className="w-full rounded-lg border border-[#D6D3D1] px-2.5 py-2" required />
            <input value={streetAddress} onChange={(e) => setStreetAddress(e.target.value)} placeholder="Số nhà, tên đường" className="w-full rounded-lg border border-[#D6D3D1] px-2.5 py-2" required />
            <button type="submit" className="rounded-xl bg-[#0F766E] px-4 py-2 font-medium text-white hover:bg-[#115E59]">
              Lưu địa chỉ
            </button>
          </form>
        </section>

        <section className="rounded-2xl border border-[#E7E5E4] bg-white p-5">
          <h2 className="text-base font-semibold">Đổi mật khẩu</h2>
          <p className="mt-1 text-xs text-[#57534E]">Sau khi đổi mật khẩu, hệ thống sẽ đăng xuất để bạn đăng nhập lại an toàn.</p>
          <form onSubmit={(e) => void changePw(e)} className="mt-4 space-y-3 text-xs">
            <label className="block font-medium">
              Mật khẩu hiện tại
              <input type="password" required value={curPw} onChange={(e) => setCurPw(e.target.value)} className="mt-1 w-full rounded-lg border border-[#D6D3D1] px-3 py-2 text-sm" />
            </label>
            <label className="block font-medium">
              Mật khẩu mới (tối thiểu 8 ký tự)
              <input type="password" required minLength={8} value={newPw} onChange={(e) => setNewPw(e.target.value)} className="mt-1 w-full rounded-lg border border-[#D6D3D1] px-3 py-2 text-sm" />
            </label>
            <button type="submit" className="rounded-xl bg-[#1C1917] px-4 py-2 text-sm font-medium text-white">
              Cập nhật mật khẩu
            </button>
          </form>
        </section>
      </div>
    </div>
  );
}
