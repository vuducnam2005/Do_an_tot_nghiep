import React, { useCallback, useEffect, useState } from "react";
import {
  ActivityIndicator,
  ScrollView,
  StyleSheet,
  Text,
  TextInput,
  View,
} from "react-native";
import type { SharedMobileApiClient } from "../api/client";
import type {
  AiProviderStatus,
  AssistantConversationDetailResponse,
  AssistantConversationSummaryItem,
} from "../api/types";
import {
  MobileBadge,
  MobileButton,
  MobileCard,
  MobileEmptyState,
  MobileSectionHeader,
  MobileStateBanner,
} from "../components/UiPrimitives";
import { assertOnlineForWriteAction } from "../offline/cacheStore";
import { COLORS, formatDateTimeVi, RADIUS, SPACING } from "../theme/tokens";
import { sanitizeMobileErrorMessage } from "../utils/plainLanguage";

interface AssistantScreenProps {
  client: SharedMobileApiClient;
  permissions: readonly string[];
  isOffline: boolean;
}

export function AssistantScreen({
  client,
  permissions,
  isOffline,
}: AssistantScreenProps): React.JSX.Element {
  const [aiStatus, setAiStatus] = useState<AiProviderStatus | null>(null);
  const [conversations, setConversations] = useState<AssistantConversationSummaryItem[]>([]);
  const [activeDetail, setActiveDetail] = useState<AssistantConversationDetailResponse | null>(null);
  const [question, setQuestion] = useState("");
  const [loading, setLoading] = useState(false);
  const [sending, setSending] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const canUse = permissions.includes("assistant:use");

  const loadState = useCallback(async () => {
    if (!canUse || isOffline) return;
    setLoading(true);
    setError(null);
    try {
      const [statusRes, listRes] = await Promise.all([
        client.getAiStatus(),
        client.listAssistantConversations(),
      ]);
      setAiStatus(statusRes);
      const list = listRes.items ?? [];
      setConversations(list);
      if (list.length > 0) {
        const detail = await client.getAssistantConversationDetail(list[0].conversation_id);
        setActiveDetail(detail);
      }
    } catch (err) {
      setError(sanitizeMobileErrorMessage(err, "Không thể kiểm tra trạng thái trợ lý phân tích."));
    } finally {
      setLoading(false);
    }
  }, [canUse, client, isOffline]);

  useEffect(() => {
    void loadState();
  }, [loadState]);

  const handleAsk = async () => {
    const cleanQ = question.trim();
    if (!cleanQ) return;
    try {
      assertOnlineForWriteAction(isOffline, "gửi câu hỏi cho trợ lý phân tích");
      setSending(true);
      setError(null);
      let convId = activeDetail?.conversation.conversation_id ?? conversations[0]?.conversation_id;
      if (!convId) {
        const created = await client.createAssistantConversation("Trao đổi nhanh trên di động");
        convId = created.conversation_id;
      }
      await client.sendAssistantTurn(convId, cleanQ);
      setQuestion("");
      const updated = await client.getAssistantConversationDetail(convId);
      setActiveDetail(updated);
    } catch (err) {
      setError(sanitizeMobileErrorMessage(err, "Không thể gửi câu hỏi tới trợ lý."));
    } finally {
      setSending(false);
    }
  };

  if (!canUse) {
    return (
      <ScrollView testID="mobile-assistant-screen" contentContainerStyle={styles.content}>
        <MobileCard>
          <MobileEmptyState
            title="Không có quyền sử dụng trợ lý phân tích"
            description="Tài khoản hiện tại chưa được cấp quyền truy cập trợ lý hỏi đáp số liệu."
          />
        </MobileCard>
      </ScrollView>
    );
  }

  return (
    <ScrollView testID="mobile-assistant-screen" contentContainerStyle={styles.content}>
      <MobileCard>
        <MobileSectionHeader
          title="Trợ lý phân tích có dẫn chứng"
          subtitle="Chỉ chạy khi bạn nhấn gửi câu hỏi; mọi con số được đối chiếu trực tiếp từ máy chủ"
          right={
            <MobileBadge
              label={
                isOffline
                  ? "Ngoại tuyến"
                  : aiStatus?.can_generate
                    ? "Sẵn sàng"
                    : "Chưa kích hoạt"
              }
              tone={isOffline ? "warning" : aiStatus?.can_generate ? "success" : "neutral"}
            />
          }
        />

        {aiStatus && !aiStatus.can_generate ? (
          <MobileStateBanner
            tone="warning"
            title="Trợ lý đang tạm dừng cấu hình"
            message={aiStatus.message}
          />
        ) : null}

        <TextInput
          testID="mobile-input-assistant-question"
          style={styles.input}
          multiline
          value={question}
          onChangeText={setQuestion}
          placeholder="Đặt câu hỏi về doanh thu, sản phẩm bán chạy hoặc cảnh báo kỳ hiện tại..."
          placeholderTextColor={COLORS.textMuted}
        />
        <MobileButton
          testID="mobile-btn-assistant-send"
          label="Gửi câu hỏi"
          loading={sending}
          disabled={isOffline || !question.trim() || !(aiStatus?.can_generate ?? false)}
          onPress={() => void handleAsk()}
        />
      </MobileCard>

      {error ? (
        <MobileStateBanner tone="danger" title="Không thể gửi câu hỏi" message={error} />
      ) : null}

      {loading ? (
        <View style={styles.loadingWrap}>
          <ActivityIndicator size="large" color={COLORS.primary} />
        </View>
      ) : !activeDetail || activeDetail.messages.length === 0 ? (
        <MobileEmptyState
          title="Chưa có lịch sử trao đổi"
          description="Câu hỏi bạn gửi sẽ được lưu theo tài khoản và đối chiếu trực tiếp với số liệu kinh doanh."
        />
      ) : (
        <MobileCard>
          <MobileSectionHeader
            title={activeDetail.conversation.title}
            subtitle={`${activeDetail.messages.length} tin nhắn`}
          />
          {activeDetail.messages.map((msg) => (
            <View
              key={msg.message_id}
              style={[
                styles.msgBubble,
                msg.role === "user" ? styles.userBubble : styles.assistantBubble,
              ]}
            >
              <Text style={styles.msgRole}>
                {msg.role === "user" ? "Bạn" : "Trợ lý phân tích"} · {formatDateTimeVi(msg.created_at)}
              </Text>
              <Text style={styles.msgBody}>{msg.content_text}</Text>
            </View>
          ))}
        </MobileCard>
      )}
    </ScrollView>
  );
}

const styles = StyleSheet.create({
  content: {
    padding: SPACING.lg,
    paddingBottom: 32,
  },
  input: {
    minHeight: 72,
    borderRadius: RADIUS.md,
    borderWidth: 1,
    borderColor: COLORS.borderStrong,
    backgroundColor: COLORS.surface,
    padding: 12,
    fontSize: 13,
    color: COLORS.onSurface,
    textAlignVertical: "top",
    marginBottom: SPACING.sm,
  },
  loadingWrap: {
    paddingVertical: 36,
    alignItems: "center",
  },
  msgBubble: {
    borderRadius: RADIUS.md,
    padding: SPACING.md,
    marginBottom: SPACING.sm,
    borderWidth: 1,
  },
  userBubble: {
    backgroundColor: COLORS.primarySoft,
    borderColor: "#C7DBFF",
  },
  assistantBubble: {
    backgroundColor: COLORS.neutral,
    borderColor: COLORS.border,
  },
  msgRole: {
    fontSize: 11,
    fontWeight: "600",
    color: COLORS.textMuted,
    marginBottom: 4,
  },
  msgBody: {
    fontSize: 13,
    color: COLORS.onSurface,
    lineHeight: 20,
  },
});
