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
import type { DecisionProposalItem, DecisionWorkspaceResponse } from "../api/types";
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
import { getDecisionStatusLabelVi, sanitizeMobileErrorMessage } from "../utils/plainLanguage";

interface DecisionsScreenProps {
  client: SharedMobileApiClient;
  permissions: readonly string[];
  fallbackProposals: DecisionProposalItem[];
  highlightedProposalId: string | null;
  isOffline: boolean;
  onMutated: () => void;
}

export function DecisionsScreen({
  client,
  permissions,
  fallbackProposals,
  highlightedProposalId,
  isOffline,
  onMutated,
}: DecisionsScreenProps): React.JSX.Element {
  const [workspace, setWorkspace] = useState<DecisionWorkspaceResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [busyId, setBusyId] = useState<string | null>(null);
  const [noteText, setNoteText] = useState("Đã rà soát căn cứ số liệu trên ứng dụng di động.");
  const [error, setError] = useState<string | null>(null);
  const [feedback, setFeedback] = useState<string | null>(null);

  const canApprove = permissions.includes("decisions:approve");

  const loadWorkspace = useCallback(async () => {
    if (isOffline) return;
    setLoading(true);
    setError(null);
    try {
      const res = await client.getDecisionWorkspace();
      setWorkspace(res);
    } catch (err) {
      setError(sanitizeMobileErrorMessage(err, "Không thể tải danh sách đề xuất quyết định."));
    } finally {
      setLoading(false);
    }
  }, [client, isOffline]);

  useEffect(() => {
    void loadWorkspace();
  }, [loadWorkspace]);

  const proposals = workspace?.proposals ?? fallbackProposals;

  const handleDecision = async (proposal: DecisionProposalItem, decision: "APPROVE" | "REJECT") => {
    try {
      assertOnlineForWriteAction(
        isOffline,
        decision === "APPROVE" ? "phê duyệt đề xuất quyết định" : "từ chối đề xuất quyết định",
      );
      const cleanNote = noteText.trim();
      if (cleanNote.length < 5) {
        setError("Vui lòng nhập ghi chú tối thiểu 5 ký tự để lưu vết kiểm toán.");
        return;
      }
      setBusyId(proposal.proposal_id);
      setError(null);
      const idemKey = `mob-${proposal.proposal_id}-v${proposal.current_version}-${decision.toLowerCase()}`;
      if (decision === "APPROVE") {
        await client.approveDecisionProposal(
          proposal.proposal_id,
          proposal.current_version,
          idemKey,
          cleanNote,
        );
        setFeedback(`Đã phê duyệt đề xuất "${proposal.title}".`);
      } else {
        await client.rejectDecisionProposal(
          proposal.proposal_id,
          proposal.current_version,
          idemKey,
          cleanNote,
        );
        setFeedback(`Đã từ chối đề xuất "${proposal.title}".`);
      }
      await loadWorkspace();
      onMutated();
    } catch (err) {
      setError(sanitizeMobileErrorMessage(err, "Không thể cập nhật trạng thái đề xuất."));
    } finally {
      setBusyId(null);
    }
  };

  return (
    <ScrollView testID="mobile-decisions-screen" contentContainerStyle={styles.content}>
      <MobileCard>
        <MobileSectionHeader
          title="Đề xuất & phê duyệt quyết định"
          subtitle="Mọi quyết định kiểm soát theo phiên bản dữ liệu và không tự động thực thi khi ngoại tuyến"
          right={
            <MobileButton
              label="Làm mới"
              variant="outline"
              disabled={loading || isOffline}
              onPress={() => void loadWorkspace()}
            />
          }
        />

        {canApprove ? (
          <View>
            <Text style={styles.fieldLabel}>Ghi chú phê duyệt / từ chối</Text>
            <TextInput
              testID="mobile-input-decision-note"
              style={styles.input}
              value={noteText}
              onChangeText={setNoteText}
              placeholder="Nhập ghi chú căn cứ quyết định..."
              placeholderTextColor={COLORS.textMuted}
            />
          </View>
        ) : (
          <Text style={styles.readOnlyNote}>
            Tài khoản hiện tại có quyền xem danh sách đề xuất; thao tác phê duyệt dành cho quản lý hoặc quản trị viên.
          </Text>
        )}
      </MobileCard>

      {feedback ? (
        <MobileStateBanner tone="success" title="Đã lưu quyết định" message={feedback} />
      ) : null}
      {error ? (
        <MobileStateBanner tone="danger" title="Không thể thực hiện" message={error} />
      ) : null}

      {loading && proposals.length === 0 ? (
        <View style={styles.loadingWrap}>
          <ActivityIndicator size="large" color={COLORS.primary} />
        </View>
      ) : proposals.length === 0 ? (
        <MobileEmptyState
          title="Chưa có đề xuất quyết định nào"
          description="Các đề xuất được tạo từ màn hình Hỗ trợ quyết định hoặc Mô phỏng sẽ hiển thị tại đây để phê duyệt nhanh."
        />
      ) : (
        proposals.map((p) => {
          const isHighlighted = highlightedProposalId === p.proposal_id;
          const isPending = p.status === "PENDING_APPROVAL";
          return (
            <MobileCard
              key={p.proposal_id}
              testID={`mobile-decision-card-${p.proposal_id}`}
              style={isHighlighted ? styles.highlightedCard : undefined}
            >
              <View style={styles.badgeRow}>
                <MobileBadge
                  label={getDecisionStatusLabelVi(p.status)}
                  tone={
                    p.status === "APPROVED"
                      ? "success"
                      : isPending
                        ? "warning"
                        : p.status === "REJECTED"
                          ? "danger"
                          : "neutral"
                  }
                />
                <MobileBadge label={`Phiên bản ${p.current_version}`} tone="primary" />
                {p.is_evidence_stale ? (
                  <MobileBadge label="Cần làm mới số liệu" tone="danger" />
                ) : null}
              </View>
              <Text style={styles.title}>{p.title}</Text>
              <Text style={styles.summary}>{p.summary}</Text>
              <Text style={styles.meta}>
                Tạo lúc {formatDateTimeVi(p.created_at)}
                {p.assignee_display_name ? ` · Phụ trách: ${p.assignee_display_name}` : ""}
              </Text>
              {canApprove && isPending ? (
                <View style={styles.actionRow}>
                  <MobileButton
                    testID={`mobile-btn-approve-${p.proposal_id}`}
                    label="Phê duyệt"
                    variant="primary"
                    disabled={isOffline || p.is_evidence_stale || busyId === p.proposal_id}
                    loading={busyId === p.proposal_id}
                    onPress={() => void handleDecision(p, "APPROVE")}
                  />
                  <MobileButton
                    testID={`mobile-btn-reject-${p.proposal_id}`}
                    label="Từ chối"
                    variant="danger"
                    disabled={isOffline || busyId === p.proposal_id}
                    onPress={() => void handleDecision(p, "REJECT")}
                  />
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
  content: {
    padding: SPACING.lg,
    paddingBottom: 32,
  },
  fieldLabel: {
    fontSize: 12,
    fontWeight: "600",
    color: COLORS.onSurface,
    marginBottom: 6,
  },
  input: {
    minHeight: 40,
    borderRadius: RADIUS.md,
    borderWidth: 1,
    borderColor: COLORS.borderStrong,
    backgroundColor: COLORS.surface,
    paddingHorizontal: 12,
    fontSize: 13,
    color: COLORS.onSurface,
  },
  readOnlyNote: {
    fontSize: 12,
    color: COLORS.textMuted,
    lineHeight: 18,
  },
  loadingWrap: {
    paddingVertical: 40,
    alignItems: "center",
  },
  highlightedCard: {
    borderColor: COLORS.primary,
    borderWidth: 2,
  },
  badgeRow: {
    flexDirection: "row",
    flexWrap: "wrap",
    gap: 6,
    marginBottom: SPACING.sm,
  },
  title: {
    fontSize: 14,
    fontWeight: "700",
    color: COLORS.onSurface,
  },
  summary: {
    fontSize: 13,
    color: COLORS.textSecondary,
    lineHeight: 19,
    marginTop: 4,
  },
  meta: {
    fontSize: 11,
    color: COLORS.textMuted,
    marginTop: SPACING.sm,
  },
  actionRow: {
    flexDirection: "row",
    gap: SPACING.sm,
    marginTop: SPACING.md,
  },
});
