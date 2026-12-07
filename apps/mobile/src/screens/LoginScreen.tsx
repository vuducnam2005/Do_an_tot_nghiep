import React, { useState } from "react";
import {
  KeyboardAvoidingView,
  Platform,
  ScrollView,
  StyleSheet,
  Text,
  TextInput,
  View,
} from "react-native";
import type { MobileCompatibilityResponse } from "../api/types";
import type { BiometricCapabilities } from "../auth/biometrics";
import { SignalRLogo } from "../components/SignalRLogo";
import {
  MobileBadge,
  MobileButton,
  MobileCard,
  MobileStateBanner,
} from "../components/UiPrimitives";
import { COLORS, RADIUS, SPACING } from "../theme/tokens";

interface LoginScreenProps {
  serverUrl: string;
  onServerUrlChange: (url: string) => void;
  compatibility: MobileCompatibilityResponse | null;
  onCheckCompatibility: () => void;
  mfaChallengeActive?: boolean;
  mfaChallengeMessage: string | null;
  mustChangePasswordMode: boolean;
  biometricCaps: BiometricCapabilities;
  hasStoredSessionForBiometric: boolean;
  busy: boolean;
  errorMessage: string | null;
  infoMessage: string | null;
  onSubmitCredentials: (username: string, password: string) => void;
  onSubmitMfaCode: (code: string) => void;
  onCancelMfa: () => void;
  onSubmitPasswordChange: (currentPw: string, newPw: string) => void;
  onBiometricUnlock: () => void;
}

export function LoginScreen(props: LoginScreenProps): React.JSX.Element {
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [mfaCode, setMfaCode] = useState("");
  const [currentPassword, setCurrentPassword] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [showServerConfig, setShowServerConfig] = useState(false);

  return (
    <KeyboardAvoidingView
      style={styles.root}
      behavior={Platform.OS === "ios" ? "padding" : undefined}
    >
      <ScrollView contentContainerStyle={styles.scrollContent} keyboardShouldPersistTaps="handled">
        <View style={styles.heroPanel}>
          <View style={styles.brandRow}>
            <SignalRLogo size={38} variant="dark" />
            <View>
              <Text style={styles.brandName}>Retail Decision AI</Text>
              <Text style={styles.brandSlogan}>Hiểu dữ liệu. Vững quyết định.</Text>
            </View>
          </View>
          <Text style={styles.heroLead}>
            Ứng dụng di động điều hành bán lẻ kết nối trực tiếp cùng hệ thống máy chủ trung tâm.
          </Text>
          <View style={styles.heroBadgeRow}>
            <MobileBadge
              label={
                props.compatibility
                  ? `Tương thích chuẩn ${props.compatibility.api_contract_version}`
                  : "Chưa kiểm tra kết nối máy chủ"
              }
              tone={props.compatibility ? "success" : "warning"}
            />
          </View>
        </View>

        {props.errorMessage ? (
          <MobileStateBanner
            testID="mobile-login-error"
            tone="danger"
            title="Không thể hoàn tất đăng nhập"
            message={props.errorMessage}
          />
        ) : null}

        {props.infoMessage ? (
          <MobileStateBanner
            testID="mobile-login-info"
            tone="info"
            title="Thông báo phiên làm việc"
            message={props.infoMessage}
          />
        ) : null}

        {props.mustChangePasswordMode ? (
          <MobileCard testID="mobile-change-password-card">
            <Text style={styles.cardTitle}>Đổi mật khẩu lần đầu</Text>
            <Text style={styles.cardDesc}>
              Tài khoản yêu cầu đổi mật khẩu tối thiểu 12 ký tự trước khi truy cập dữ liệu kinh doanh.
            </Text>
            <Text style={styles.fieldLabel}>Mật khẩu hiện tại</Text>
            <TextInput
              testID="input-current-password"
              style={styles.input}
              secureTextEntry
              value={currentPassword}
              onChangeText={setCurrentPassword}
              placeholder="Nhập mật khẩu hiện tại"
              placeholderTextColor={COLORS.textMuted}
            />
            <Text style={styles.fieldLabel}>Mật khẩu mới (tối thiểu 12 ký tự)</Text>
            <TextInput
              testID="input-new-password"
              style={styles.input}
              secureTextEntry
              value={newPassword}
              onChangeText={setNewPassword}
              placeholder="Nhập mật khẩu mới"
              placeholderTextColor={COLORS.textMuted}
            />
            <MobileButton
              testID="btn-submit-change-password"
              label="Cập nhật mật khẩu"
              loading={props.busy}
              onPress={() => props.onSubmitPasswordChange(currentPassword, newPassword)}
            />
          </MobileCard>
        ) : props.mfaChallengeActive || Boolean(props.mfaChallengeMessage) ? (
          <MobileCard testID="mobile-mfa-card">
            <Text style={styles.cardTitle}>Xác thực hai bước</Text>
            <Text style={styles.cardDesc}>
              {props.mfaChallengeMessage?.trim() ||
                "Tài khoản yêu cầu xác thực hai bước. Vui lòng nhập mã 6 chữ số hoặc mã dự phòng để tiếp tục."}
            </Text>
            <Text style={styles.fieldLabel}>Mã xác thực 6 chữ số hoặc mã dự phòng</Text>
            <TextInput
              testID="input-mfa-code"
              style={styles.input}
              value={mfaCode}
              onChangeText={setMfaCode}
              autoCapitalize="none"
              placeholder="Nhập mã xác thực"
              placeholderTextColor={COLORS.textMuted}
            />
            <View style={styles.btnStack}>
              <MobileButton
                testID="btn-verify-mfa"
                label="Xác nhận đăng nhập"
                loading={props.busy}
                onPress={() => props.onSubmitMfaCode(mfaCode)}
              />
              <MobileButton
                label="Quay lại"
                variant="outline"
                disabled={props.busy}
                onPress={props.onCancelMfa}
              />
            </View>
          </MobileCard>
        ) : (
          <MobileCard testID="mobile-login-card">
            <Text style={styles.cardTitle}>Đăng nhập tài khoản</Text>
            <Text style={styles.cardDesc}>
              Phiên truy cập được lưu an toàn trong kho bảo mật thiết bị và kiểm chứng trực tiếp với máy chủ.
            </Text>

            <Text style={styles.fieldLabel}>Tên đăng nhập</Text>
            <TextInput
              testID="mobile-input-username"
              style={styles.input}
              value={username}
              onChangeText={setUsername}
              autoCapitalize="none"
              autoCorrect={false}
              placeholder="Nhập tên đăng nhập"
              placeholderTextColor={COLORS.textMuted}
            />

            <Text style={styles.fieldLabel}>Mật khẩu</Text>
            <TextInput
              testID="mobile-input-password"
              style={styles.input}
              secureTextEntry
              value={password}
              onChangeText={setPassword}
              placeholder="Nhập mật khẩu"
              placeholderTextColor={COLORS.textMuted}
            />

            <View style={styles.btnStack}>
              <MobileButton
                testID="mobile-btn-login"
                label="Đăng nhập"
                loading={props.busy}
                disabled={!username.trim() || !password}
                onPress={() => props.onSubmitCredentials(username, password)}
              />

              {props.hasStoredSessionForBiometric ? (
                <MobileButton
                  testID="mobile-btn-biometric-unlock"
                  label={`Mở khóa bằng ${props.biometricCaps.labelVi}`}
                  variant="secondary"
                  disabled={props.busy}
                  onPress={props.onBiometricUnlock}
                />
              ) : null}
            </View>

            <Text style={styles.securityFootnote}>
              {props.biometricCaps.labelVi}. Sinh trắc học không thể vượt qua lệnh thu hồi phiên từ máy chủ.
            </Text>
          </MobileCard>
        )}

        <MobileCard>
          <View style={styles.serverRow}>
            <View style={styles.serverLeft}>
              <Text style={styles.serverTitle}>Địa chỉ máy chủ doanh nghiệp</Text>
              <Text style={styles.serverSub} numberOfLines={1}>
                {props.serverUrl}
              </Text>
            </View>
            <MobileButton
              label={showServerConfig ? "Ẩn" : "Cấu hình"}
              variant="outline"
              onPress={() => setShowServerConfig((v) => !v)}
            />
          </View>
          {showServerConfig ? (
            <View style={styles.serverEditBox}>
              <TextInput
                testID="mobile-input-server-url"
                style={styles.input}
                value={props.serverUrl}
                onChangeText={props.onServerUrlChange}
                autoCapitalize="none"
                autoCorrect={false}
                placeholder="http://127.0.0.1:8000"
                placeholderTextColor={COLORS.textMuted}
              />
              <MobileButton
                testID="mobile-btn-check-compat"
                label="Kiểm tra tương thích máy chủ"
                variant="outline"
                loading={props.busy}
                onPress={props.onCheckCompatibility}
              />
            </View>
          ) : null}
        </MobileCard>
      </ScrollView>
    </KeyboardAvoidingView>
  );
}

const styles = StyleSheet.create({
  root: {
    flex: 1,
    backgroundColor: COLORS.neutral,
  },
  scrollContent: {
    padding: SPACING.lg,
    maxWidth: 520,
    width: "100%",
    alignSelf: "center",
    paddingBottom: 40,
  },
  heroPanel: {
    backgroundColor: COLORS.navy900,
    borderRadius: RADIUS.xl,
    padding: SPACING.xl,
    marginBottom: SPACING.lg,
  },
  brandRow: {
    flexDirection: "row",
    alignItems: "center",
    gap: SPACING.md,
    marginBottom: SPACING.md,
  },
  brandName: {
    fontSize: 20,
    fontWeight: "700",
    color: COLORS.onNavy,
  },
  brandSlogan: {
    fontSize: 12,
    color: COLORS.onNavyMuted,
    marginTop: 2,
  },
  heroLead: {
    fontSize: 13,
    lineHeight: 20,
    color: COLORS.onNavyMuted,
  },
  heroBadgeRow: {
    marginTop: SPACING.md,
  },
  cardTitle: {
    fontSize: 18,
    fontWeight: "700",
    color: COLORS.onSurface,
    marginBottom: 4,
  },
  cardDesc: {
    fontSize: 13,
    color: COLORS.textSecondary,
    lineHeight: 19,
    marginBottom: SPACING.md,
  },
  fieldLabel: {
    fontSize: 13,
    fontWeight: "600",
    color: COLORS.onSurface,
    marginBottom: 6,
    marginTop: SPACING.sm,
  },
  input: {
    minHeight: 42,
    borderRadius: RADIUS.md,
    borderWidth: 1,
    borderColor: COLORS.borderStrong,
    backgroundColor: COLORS.surface,
    paddingHorizontal: 12,
    fontSize: 14,
    color: COLORS.onSurface,
    marginBottom: SPACING.sm,
  },
  btnStack: {
    gap: SPACING.sm,
    marginTop: SPACING.sm,
  },
  securityFootnote: {
    fontSize: 11,
    color: COLORS.textMuted,
    marginTop: SPACING.md,
    lineHeight: 17,
  },
  serverRow: {
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "space-between",
    gap: SPACING.sm,
  },
  serverLeft: {
    flex: 1,
  },
  serverTitle: {
    fontSize: 13,
    fontWeight: "600",
    color: COLORS.onSurface,
  },
  serverSub: {
    fontSize: 12,
    color: COLORS.textMuted,
    marginTop: 2,
  },
  serverEditBox: {
    marginTop: SPACING.md,
  },
});
