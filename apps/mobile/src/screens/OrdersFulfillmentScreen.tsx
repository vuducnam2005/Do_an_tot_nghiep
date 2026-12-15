import React, { useCallback, useEffect, useState } from "react";
import { Pressable, ScrollView, StyleSheet, Text, TextInput, View } from "react-native";
import type { SharedMobileApiClient } from "../api/client";
import type { MobileCommerceOrderItem } from "../api/types";
import { MobileBadge, MobileCard, MobileSectionHeader } from "../components/UiPrimitives";
import { assertOnlineForWriteAction } from "../offline/cacheStore";
import { COLORS, RADIUS, SPACING, formatVnd } from "../theme/tokens";
import { sanitizeMobileErrorMessage } from "../utils/plainLanguage";

const FULFILLMENT_LABELS: Record<string, string> = {
  PENDING: "Chờ xử lý",
  PREPARING: "Đang chuẩn bị",
  TRANSFER_PENDING: "Đang điều chuyển",
  READY_FOR_PICKUP: "Sẵn sàng nhận tại quầy",
  PICKUP_OVERDUE: "Quá hạn nhận",
  READY_TO_SHIP: "Chờ giao vận",
  IN_TRANSIT: "Đang giao hàng",
  DELIVERED: "Đã giao",
  PICKED_UP: "Đã nhận hàng",
  DELIVERY_FAILED: "Giao thất bại",
  CANCELLED: "Đã hủy",
};

const PAYMENT_LABELS: Record<string, string> = {
  UNPAID: "Chưa thanh toán",
  PENDING: "Đang chờ xác nhận",
  PAID: "Đã thanh toán",
  FAILED: "Chưa thành công",
  REFUND_PENDING: "Chờ hoàn tiền",
  PARTIALLY_REFUNDED: "Hoàn một phần",
  REFUNDED: "Đã hoàn tiền",
};

export function OrdersFulfillmentScreen({
  client,
  permissions,
  isOffline,
  onMutated,
}: {
  client: SharedMobileApiClient;
  permissions: readonly string[];
  isOffline: boolean;
  onMutated: () => void;
}): React.JSX.Element {
  const canFulfill = permissions.includes("commerce_orders:fulfill");
  const [orders, setOrders] = useState<MobileCommerceOrderItem[]>([]);
  const [selectedOrder, setSelectedOrder] = useState<MobileCommerceOrderItem | null>(null);
  const [pickupCode, setPickupCode] = useState("");
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const loadOrders = useCallback(async () => {
    if (isOffline) {
      setLoading(false);
      return;
    }
    setLoading(true);
    setError(null);
    try {
      const res = await client.listCommerceOrders();
      setOrders(res.items);
    } catch (err) {
      setError(sanitizeMobileErrorMessage(err, "Không thể tải danh sách đơn trực tuyến."));
    } finally {
      setLoading(false);
    }
  }, [client, isOffline]);

  useEffect(() => {
    void loadOrders();
  }, [loadOrders]);

  const runAction = async (orderId: string, action: string) => {
    setError(null);
    setNotice(null);
    try {
      assertOnlineForWriteAction(isOffline, "cập nhật trạng thái đơn hàng");
      setBusy(true);
      await client.transitionCommerceOrder(orderId, action);
      setNotice("Đã cập nhật trạng thái xử lý đơn hàng.");
      await loadOrders();
      onMutated();
    } catch (err) {
      setError(sanitizeMobileErrorMessage(err, "Không thể chuyển trạng thái đơn hàng."));
    } finally {
      setBusy(false);
    }
  };

  const handleVerifyPickup = async (orderId: string) => {
    if (!pickupCode.trim()) return;
    setError(null);
    setNotice(null);
    try {
      assertOnlineForWriteAction(isOffline, "xác thực mã nhận hàng");
      setBusy(true);
      await client.verifyPickupCode(orderId, pickupCode);
      setPickupCode("");
      setSelectedOrder(null);
      setNotice("Đã xác thực mã nhận dùng một lần và hoàn tất bàn giao.");
      await loadOrders();
      onMutated();
    } catch (err) {
      setError(sanitizeMobileErrorMessage(err, "Mã nhận hàng chưa chính xác hoặc đã hết hạn."));
    } finally {
      setBusy(false);
    }
  };

  return (
    <ScrollView contentContainerStyle={styles.container}>
      <MobileCard>
        <MobileSectionHeader
          title="Đơn hàng trực tuyến"
          subtitle="Chỉ hiển thị đơn trong phạm vi chi nhánh được phân công"
        />
        <Text style={styles.noteText}>
          Các thao tác hoàn tiền, đối soát tài chính và chỉnh sửa nội dung website được thực hiện trên trang Quản lý website.
        </Text>
      </MobileCard>

      {isOffline ? (
        <MobileCard>
          <Text style={styles.noteText}>
            Đang ở chế độ ngoại tuyến. Không thể xác nhận thanh toán hoặc bàn giao đơn hàng khi chưa có kết nối máy chủ.
          </Text>
        </MobileCard>
      ) : null}

      {error ? (
        <View style={styles.errorBox}>
          <Text style={styles.errorText}>{error}</Text>
        </View>
      ) : null}
      {notice ? (
        <View style={styles.noticeBox}>
          <Text style={styles.noticeText}>{notice}</Text>
        </View>
      ) : null}

      {loading ? (
        <MobileCard>
          <Text style={styles.noteText}>Đang tải đơn hàng trực tuyến...</Text>
        </MobileCard>
      ) : orders.length === 0 ? (
        <MobileCard>
          <Text style={styles.noteText}>Chưa có đơn hàng trực tuyến nào trong phạm vi hiện tại.</Text>
        </MobileCard>
      ) : (
        orders.map((ord) => {
          const isSelected = selectedOrder?.order_id === ord.order_id;
          return (
            <MobileCard key={ord.order_id}>
              <Pressable onPress={() => setSelectedOrder(isSelected ? null : ord)}>
                <View style={styles.rowBetween}>
                  <Text style={styles.orderCode}>{ord.order_code}</Text>
                  <Text style={styles.orderAmount}>{formatVnd(ord.total_payable_vnd)}</Text>
                </View>
                <Text style={styles.metaText}>{ord.location_name}</Text>
                <View style={styles.badgeRow}>
                  <MobileBadge label={PAYMENT_LABELS[ord.payment_status] ?? "Đang cập nhật"} tone="secondary" />
                  <MobileBadge label={FULFILLMENT_LABELS[ord.fulfillment_status] ?? "Chờ xử lý"} tone="warning" />
                </View>
              </Pressable>

              {isSelected && canFulfill ? (
                <View style={styles.actionArea}>
                  <View style={styles.btnRow}>
                    <Pressable
                      disabled={busy || isOffline}
                      style={styles.secondaryBtn}
                      onPress={() => void runAction(ord.order_id, "START_PREPARING")}
                    >
                      <Text style={styles.secondaryBtnText}>Chuẩn bị</Text>
                    </Pressable>
                    <Pressable
                      disabled={busy || isOffline}
                      style={styles.primaryBtn}
                      onPress={() => void runAction(ord.order_id, "MARK_READY_FOR_PICKUP")}
                    >
                      <Text style={styles.primaryBtnText}>Sẵn sàng nhận</Text>
                    </Pressable>
                  </View>

                  <View style={styles.pickupBox}>
                    <Text style={styles.pickupLabel}>Xác thực mã nhận hàng một lần (trực tuyến)</Text>
                    <View style={styles.btnRow}>
                      <TextInput
                        value={pickupCode}
                        onChangeText={(t) => setPickupCode(t.toUpperCase())}
                        placeholder="Nhập mã 8 ký tự"
                        autoCapitalize="characters"
                        style={styles.input}
                      />
                      <Pressable
                        disabled={busy || isOffline}
                        style={styles.primaryBtn}
                        onPress={() => void handleVerifyPickup(ord.order_id)}
                      >
                        <Text style={styles.primaryBtnText}>Xác nhận</Text>
                      </Pressable>
                    </View>
                  </View>
                </View>
              ) : null}
            </MobileCard>
          );
        })
      )}
    </ScrollView>
  );
}

const styles = StyleSheet.create({
  container: { padding: SPACING.md, gap: SPACING.md, paddingBottom: 32 },
  rowBetween: { flexDirection: "row", justifyContent: "space-between", alignItems: "center" },
  orderCode: { fontSize: 15, fontWeight: "700", color: COLORS.onSurface },
  orderAmount: { fontSize: 14, fontWeight: "700", color: COLORS.secondary },
  metaText: { fontSize: 12, color: COLORS.textSecondary, marginTop: 4 },
  noteText: { fontSize: 12, color: COLORS.textSecondary, lineHeight: 18 },
  badgeRow: { flexDirection: "row", flexWrap: "wrap", gap: 6, marginTop: 8 },
  actionArea: { marginTop: 12, paddingTop: 12, borderTopWidth: 1, borderTopColor: COLORS.border, gap: 10 },
  btnRow: { flexDirection: "row", gap: 8, alignItems: "center" },
  primaryBtn: { backgroundColor: COLORS.secondary, paddingHorizontal: 14, paddingVertical: 8, borderRadius: RADIUS.sm },
  primaryBtnText: { color: "#FFFFFF", fontSize: 12, fontWeight: "600" },
  secondaryBtn: { borderWidth: 1, borderColor: COLORS.border, paddingHorizontal: 14, paddingVertical: 8, borderRadius: RADIUS.sm },
  secondaryBtnText: { color: COLORS.onSurface, fontSize: 12, fontWeight: "600" },
  pickupBox: { gap: 6 },
  pickupLabel: { fontSize: 12, fontWeight: "600", color: COLORS.onSurface },
  input: {
    flex: 1,
    borderWidth: 1,
    borderColor: COLORS.border,
    borderRadius: RADIUS.sm,
    paddingHorizontal: 10,
    paddingVertical: 6,
    fontSize: 13,
    backgroundColor: "#FFFFFF",
  },
  errorBox: { backgroundColor: "#FEF2F2", borderRadius: RADIUS.md, padding: 12 },
  errorText: { color: "#991B1B", fontSize: 12 },
  noticeBox: { backgroundColor: "#ECFDF5", borderRadius: RADIUS.md, padding: 12 },
  noticeText: { color: "#065F46", fontSize: 12 },
});
