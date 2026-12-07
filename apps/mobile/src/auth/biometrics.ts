import type { MobileBiometricType, MobileBootstrapResponse } from "../api/types";
import type { SecureVaultAdapter } from "./secureStorage";

export interface BiometricHardwareAdapter {
  hasHardwareAsync(): Promise<boolean>;
  isEnrolledAsync(): Promise<boolean>;
  supportedAuthenticationTypesAsync(): Promise<number[]>;
  authenticateAsync(options: {
    promptMessage: string;
    cancelLabel: string;
    disableDeviceFallback?: boolean;
  }): Promise<{ success: boolean; error?: string }>;
}

export interface BiometricCapabilities {
  available: boolean;
  enrolled: boolean;
  biometricType: MobileBiometricType;
  labelVi: string;
}

export async function probeBiometricCapabilities(
  adapter: BiometricHardwareAdapter | null,
): Promise<BiometricCapabilities> {
  if (!adapter) {
    return {
      available: false,
      enrolled: false,
      biometricType: "NONE",
      labelVi: "Thiết bị hiện tại chưa hỗ trợ sinh trắc học",
    };
  }
  try {
    const hasHw = await adapter.hasHardwareAsync();
    const enrolled = hasHw ? await adapter.isEnrolledAsync() : false;
    if (!hasHw || !enrolled) {
      return {
        available: hasHw,
        enrolled: false,
        biometricType: "NONE",
        labelVi: hasHw
          ? "Chưa thiết lập Face ID hoặc vân tay trên thiết bị"
          : "Thiết bị hiện tại chưa hỗ trợ sinh trắc học",
      };
    }
    const types = await adapter.supportedAuthenticationTypesAsync();
    // Expo LocalAuthenticationType: 1 = FINGERPRINT, 2 = FACIAL_RECOGNITION, 3 = IRIS
    if (types.includes(2)) {
      return {
        available: true,
        enrolled: true,
        biometricType: "FACE_ID",
        labelVi: "Nhận diện khuôn mặt (Face ID)",
      };
    }
    if (types.includes(1)) {
      return {
        available: true,
        enrolled: true,
        biometricType: "TOUCH_ID",
        labelVi: "Cảm biến vân tay",
      };
    }
    return {
      available: true,
      enrolled: true,
      biometricType: "BIOMETRICS",
      labelVi: "Xác thực sinh trắc học",
    };
  } catch {
    return {
      available: false,
      enrolled: false,
      biometricType: "NONE",
      labelVi: "Không kiểm tra được sinh trắc học trên thiết bị",
    };
  }
}

export type BiometricUnlockOutcome =
  | {
      status: "UNLOCKED_AND_SERVER_VERIFIED";
      token: string;
      bootstrap: MobileBootstrapResponse;
    }
  | {
      status: "CANCELLED_OR_FAILED_LOCAL";
      messageVi: string;
    }
  | {
      status: "REVOKED_ON_SERVER";
      messageVi: string;
    }
  | {
      status: "NO_STORED_SESSION";
      messageVi: string;
    }
  | {
      status: "NETWORK_ERROR_REQUIRES_ONLINE_VERIFY";
      messageVi: string;
    };

/**
 * Security-critical invariant:
 * Local biometric unlock ONLY releases the sealed session token from SecureStore;
 * it MUST verify live session validity with the server before granting app access.
 * If the server returns 401 (revoked session / revoked device / password changed),
 * both SecureStore and offline cache are wiped immediately.
 */
export async function unlockWithBiometricsAndVerifyServerSession(params: {
  vault: SecureVaultAdapter;
  biometrics: BiometricHardwareAdapter | null;
  verifyWithServer: (token: string) => Promise<MobileBootstrapResponse>;
  onWipeSensitiveState: () => Promise<void> | void;
}): Promise<BiometricUnlockOutcome> {
  const storedToken = await params.vault.getToken();
  if (!storedToken) {
    return {
      status: "NO_STORED_SESSION",
      messageVi: "Chưa có phiên đăng nhập lưu an toàn trên thiết bị.",
    };
  }

  if (!params.biometrics) {
    return {
      status: "CANCELLED_OR_FAILED_LOCAL",
      messageVi: "Thiết bị chưa hỗ trợ mở khóa sinh trắc học. Vui lòng đăng nhập bằng mật khẩu.",
    };
  }

  const authRes = await params.biometrics.authenticateAsync({
    promptMessage: "Xác thực sinh trắc học để mở khóa Retail Decision AI",
    cancelLabel: "Dùng mật khẩu",
    disableDeviceFallback: false,
  });
  if (!authRes.success) {
    return {
      status: "CANCELLED_OR_FAILED_LOCAL",
      messageVi: "Đã hủy xác thực sinh trắc học. Bạn có thể đăng nhập bằng tài khoản và mật khẩu.",
    };
  }

  try {
    const bootstrap = await params.verifyWithServer(storedToken);
    if (!bootstrap.session_verified_live) {
      await params.vault.clearToken();
      await params.onWipeSensitiveState();
      return {
        status: "REVOKED_ON_SERVER",
        messageVi: "Phiên làm việc chưa được xác thực hiệu lực trên máy chủ.",
      };
    }
    return {
      status: "UNLOCKED_AND_SERVER_VERIFIED",
      token: storedToken,
      bootstrap,
    };
  } catch (err: unknown) {
    const status =
      typeof err === "object" && err !== null && "status" in err
        ? Number((err as { status: unknown }).status)
        : 0;
    if (status === 401 || status === 403) {
      await params.vault.clearToken();
      await params.onWipeSensitiveState();
      return {
        status: "REVOKED_ON_SERVER",
        messageVi:
          "Phiên hoặc thiết bị này đã bị thu hồi trên máy chủ. Mở khóa sinh trắc học đã bị vô hiệu hóa; vui lòng đăng nhập lại bằng mật khẩu.",
      };
    }
    return {
      status: "NETWORK_ERROR_REQUIRES_ONLINE_VERIFY",
      messageVi:
        "Không thể kiểm chứng trạng thái phiên với máy chủ do mất mạng. Cần kết nối mạng để mở khóa an toàn.",
    };
  }
}
