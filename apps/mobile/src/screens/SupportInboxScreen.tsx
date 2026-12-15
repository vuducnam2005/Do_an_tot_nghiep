import React, { useCallback, useEffect, useState } from "react";
import { Pressable, ScrollView, StyleSheet, Text, TextInput, View } from "react-native";
import type { SharedMobileApiClient } from "../api/client";
import type { MobileCskhTicketDetail, MobileCskhTicketSummary } from "../api/types";
import { MobileBadge, MobileCard, MobileSectionHeader } from "../components/UiPrimitives";
import { assertOnlineForWriteAction } from "../offline/cacheStore";
import { COLORS, RADIUS, SPACING } from "../theme/tokens";
import { sanitizeMobileErrorMessage } from "../utils/plainLanguage";

export function SupportInboxScreen({
  client,
  isOffline,
  onMutated,
}: {
  client: SharedMobileApiClient;
  isOffline: boolean;
  onMutated: () => void;
}): React.JSX.Element {
  const [tickets, setTickets] = useState<MobileCskhTicketSummary[]>([]);
  const [selected, setSelected] = useState<MobileCskhTicketDetail | null>(null);
  const [replyText, setReplyText] = useState("");
  const [visibility, setVisibility] = useState<"PUBLIC_THREAD" | "STAFF_INTERNAL_NOTE">("PUBLIC_THREAD");
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const loadTickets = useCallback(async () => {
    if (isOffline) {
      setLoading(false);
      return;
    }
    setLoading(true);
    try {
      const rows = await client.listCskhTickets();
      setTickets(rows);
    } catch (err) {
      setError(sanitizeMobileErrorMessage(err, "Không thể tải hộp thư hỗ trợ khách hàng."));
    } finally {
      setLoading(false);
    }
  }, [client, isOffline]);

  useEffect(() => {
    void loadTickets();
  }, [loadTickets]);

  const openTicket = async (id: string) => {
    setError(null);
    try {
      assertOnlineForWriteAction(isOffline, "mở hội thoại hỗ trợ khách hàng");
      const detail = await client.getCskhTicketDetail(id);
      setSelected(detail);
    } catch (err) {
      setError(sanitizeMobileErrorMessage(err, "Không thể mở hội thoại này."));
    }
  };

  const sendReply = async () => {
    if (!selected || !replyText.trim()) return;
    setError(null);
    try {
      assertOnlineForWriteAction(isOffline, "gửi phản hồi hỗ trợ khách hàng");
      setBusy(true);
      await client.sendCskhMessage(selected.conversation_id, replyText, visibility);
      setReplyText("");
      const updated = await client.getCskhTicketDetail(selected.conversation_id);
      setSelected(updated);
      onMutated();
    } catch (err) {
      setError(sanitizeMobileErrorMessage(err, "Không thể gửi phản hồi."));
    } finally {
      setBusy(false);
    }
  };

  return (
    <ScrollView contentContainerStyle={styles.container}>
      <MobileCard>
        <MobileSectionHeader
          title="Hỗ trợ khách hàng"
          subtitle="Tách biệt với trao đổi nội bộ nhân viên"
        />
        <Text style={styles.noteText}>
          Gửi và tải tệp đính kèm được hỗ trợ trên trang Quản lý website.
        </Text>
      </MobileCard>

      {error ? (
        <View style={styles.errorBox}>
          <Text style={styles.errorText}>{error}</Text>
        </View>
      ) : null}

      {selected ? (
        <MobileCard>
          <Pressable onPress={() => setSelected(null)}>
            <Text style={styles.backLink}>← Quay lại danh sách yêu cầu</Text>
          </Pressable>
          <Text style={styles.subject}>{selected.subject}</Text>
          <Text style={styles.metaText}>{selected.customer_display_name ?? "Khách hàng"} · {selected.location_name ?? "Chưa phân chi nhánh"}</Text>
          <View style={styles.msgList}>
            {selected.messages.map((m) => (
              <View
                key={m.message_id}
                style={[
                  styles.msgBubble,
                  m.visibility === "STAFF_INTERNAL_NOTE" ? styles.internalBubble : styles.publicBubble,
                ]}
              >
                <Text style={styles.msgSender}>
                  {m.sender_display_name}
                  {m.visibility === "STAFF_INTERNAL_NOTE" ? " (Ghi chú nội bộ)" : ""}
                </Text>
                <Text style={styles.msgBody}>{m.body_text}</Text>
              </View>
            ))}
          </View>
          <View style={styles.toggleRow}>
            <Pressable
              style={[styles.toggleBtn, visibility === "PUBLIC_THREAD" ? styles.toggleActive : undefined]}
              onPress={() => setVisibility("PUBLIC_THREAD")}
            >
              <Text style={styles.toggleText}>Phản hồi khách</Text>
            </Pressable>
            <Pressable
              style={[styles.toggleBtn, visibility === "STAFF_INTERNAL_NOTE" ? styles.toggleActiveWarn : undefined]}
              onPress={() => setVisibility("STAFF_INTERNAL_NOTE")}
            >
              <Text style={styles.toggleText}>Ghi chú nội bộ</Text>
            </Pressable>
          </View>
          <TextInput
            value={replyText}
            onChangeText={setReplyText}
            placeholder="Nhập nội dung..."
            multiline
            style={styles.input}
          />
          <Pressable
            disabled={busy || isOffline}
            style={styles.sendBtn}
            onPress={() => void sendReply()}
          >
            <Text style={styles.sendBtnText}>
              {visibility === "STAFF_INTERNAL_NOTE" ? "Lưu ghi chú nội bộ" : "Gửi phản hồi"}
            </Text>
          </Pressable>
        </MobileCard>
      ) : loading ? (
        <MobileCard>
          <Text style={styles.noteText}>Đang tải danh sách yêu cầu...</Text>
        </MobileCard>
      ) : tickets.length === 0 ? (
        <MobileCard>
          <Text style={styles.noteText}>Chưa có yêu cầu hỗ trợ nào trong phạm vi của bạn.</Text>
        </MobileCard>
      ) : (
        tickets.map((t) => (
          <MobileCard key={t.conversation_id}>
            <Pressable onPress={() => void openTicket(t.conversation_id)}>
              <View style={styles.rowBetween}>
                <Text style={styles.subject}>{t.subject}</Text>
                {t.unread_count > 0 ? <MobileBadge label={`${t.unread_count} mới`} tone="secondary" /> : null}
              </View>
              <Text style={styles.metaText}>{t.customer_display_name ?? "Khách hàng"} · {t.order_code ?? "Yêu cầu chung"}</Text>
            </Pressable>
          </MobileCard>
        ))
      )}
    </ScrollView>
  );
}

const styles = StyleSheet.create({
  container: { padding: SPACING.md, gap: SPACING.md, paddingBottom: 32 },
  rowBetween: { flexDirection: "row", justifyContent: "space-between", alignItems: "center", gap: 8 },
  subject: { fontSize: 14, fontWeight: "700", color: COLORS.onSurface, marginTop: 4 },
  metaText: { fontSize: 12, color: COLORS.textSecondary, marginTop: 2 },
  noteText: { fontSize: 12, color: COLORS.textSecondary, lineHeight: 18 },
  backLink: { fontSize: 12, fontWeight: "600", color: COLORS.secondary, marginBottom: 6 },
  msgList: { gap: 8, marginTop: 12, marginBottom: 12 },
  msgBubble: { borderRadius: RADIUS.sm, padding: 10 },
  publicBubble: { backgroundColor: "#F5F5F4" },
  internalBubble: { backgroundColor: "#FEF3C7" },
  msgSender: { fontSize: 11, fontWeight: "700", color: COLORS.onSurface },
  msgBody: { fontSize: 13, color: COLORS.onSurface, marginTop: 2 },
  toggleRow: { flexDirection: "row", gap: 8, marginBottom: 8 },
  toggleBtn: { borderWidth: 1, borderColor: COLORS.border, borderRadius: RADIUS.sm, paddingHorizontal: 10, paddingVertical: 6 },
  toggleActive: { backgroundColor: "#CCFBF1", borderColor: COLORS.secondary },
  toggleActiveWarn: { backgroundColor: "#FEF3C7", borderColor: "#D97706" },
  toggleText: { fontSize: 12, fontWeight: "600", color: COLORS.onSurface },
  input: {
    borderWidth: 1,
    borderColor: COLORS.border,
    borderRadius: RADIUS.sm,
    padding: 10,
    minHeight: 72,
    textAlignVertical: "top",
    backgroundColor: "#FFFFFF",
    marginBottom: 8,
  },
  sendBtn: { backgroundColor: COLORS.secondary, paddingVertical: 10, borderRadius: RADIUS.sm, alignItems: "center" },
  sendBtnText: { color: "#FFFFFF", fontSize: 13, fontWeight: "600" },
  errorBox: { backgroundColor: "#FEF2F2", borderRadius: RADIUS.md, padding: 12 },
  errorText: { color: "#991B1B", fontSize: 12 },
});
