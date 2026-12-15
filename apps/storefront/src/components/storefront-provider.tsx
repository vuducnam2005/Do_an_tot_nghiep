"use client";

import { createContext, useCallback, useContext, useEffect, useState, type ReactNode } from "react";
import { StorefrontApiError, sfFetch } from "@/lib/api";

export interface StorefrontCustomer {
  customer_id: string;
  email: string;
  full_name: string;
  phone: string | null;
  status: string;
}

export interface StoreItem {
  location_id: string;
  location_code: string;
  location_name: string;
  city_name: string | null;
  district_name: string | null;
  address_line: string | null;
  contact_phone: string | null;
  accepting_new_orders: boolean;
  pickup_enabled: boolean;
  delivery_enabled: boolean;
  open_time_hhmm: string;
  close_time_hhmm: string;
  order_cutoff_hhmm: string;
  prep_time_minutes: number;
  pickup_hold_hours: number;
  base_shipping_fee_vnd: number;
  free_shipping_threshold_vnd: number | null;
  delivery_districts: string[];
  local_notice_text: string | null;
  is_past_cutoff_today: boolean;
}

interface StorefrontCtx {
  customer: StorefrontCustomer | null;
  authReady: boolean;
  stores: StoreItem[];
  selectedLocationId: string;
  setSelectedLocationId: (id: string) => void;
  cartCount: number;
  refreshAuthAndCart: () => Promise<void>;
  logout: () => Promise<void>;
}

const Ctx = createContext<StorefrontCtx | null>(null);

export function StorefrontProvider({ children }: { children: ReactNode }) {
  const [customer, setCustomer] = useState<StorefrontCustomer | null>(null);
  const [authReady, setAuthReady] = useState(false);
  const [stores, setStores] = useState<StoreItem[]>([]);
  const [selectedLocationId, setSelectedLocationId] = useState("");
  const [cartCount, setCartCount] = useState(0);

  const refreshAuthAndCart = useCallback(async () => {
    try {
      const me = await sfFetch<StorefrontCustomer>("auth/me");
      setCustomer(me);
      try {
        const cart = await sfFetch<{ total_items_count: number; selected_location_id: string | null }>("cart");
        setCartCount(cart.total_items_count);
        if (cart.selected_location_id) setSelectedLocationId((prev) => prev || cart.selected_location_id || "");
      } catch {
        setCartCount(0);
      }
    } catch (e) {
      if (e instanceof StorefrontApiError && e.status === 401) {
        setCustomer(null);
        setCartCount(0);
      }
    } finally {
      setAuthReady(true);
    }
  }, []);

  useEffect(() => {
    let active = true;
    sfFetch<StoreItem[]>("stores")
      .then((rows) => {
        if (!active) return;
        setStores(rows);
        if (rows.length > 0) setSelectedLocationId((prev) => prev || rows[0].location_id);
      })
      .catch(() => {
        if (active) setStores([]);
      });
    sfFetch<StorefrontCustomer>("auth/me")
      .then((me) => {
        if (!active) return;
        setCustomer(me);
        return sfFetch<{ total_items_count: number; selected_location_id: string | null }>("cart")
          .then((cart) => {
            if (!active) return;
            setCartCount(cart.total_items_count);
            if (cart.selected_location_id) {
              setSelectedLocationId((prev) => prev || cart.selected_location_id || "");
            }
          })
          .catch(() => {
            if (active) setCartCount(0);
          });
      })
      .catch((e) => {
        if (!active) return;
        if (e instanceof StorefrontApiError && e.status === 401) {
          setCustomer(null);
          setCartCount(0);
        }
      })
      .finally(() => {
        if (active) setAuthReady(true);
      });
    return () => {
      active = false;
    };
  }, []);

  const logout = useCallback(async () => {
    try {
      await sfFetch("auth/logout", { method: "POST" });
    } finally {
      setCustomer(null);
      setCartCount(0);
    }
  }, []);

  return (
    <Ctx.Provider
      value={{
        customer,
        authReady,
        stores,
        selectedLocationId,
        setSelectedLocationId,
        cartCount,
        refreshAuthAndCart,
        logout,
      }}
    >
      {children}
    </Ctx.Provider>
  );
}

export function useStorefront(): StorefrontCtx {
  const ctx = useContext(Ctx);
  if (!ctx) throw new Error("useStorefront must be used inside StorefrontProvider");
  return ctx;
}
