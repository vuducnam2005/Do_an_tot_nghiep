import type { AuthUserPublic, UserRole } from "@/types/auth";

export const USER_ROLE_OPTIONS: readonly {
  value: UserRole;
  label: string;
  description: string;
}[] = [
  {
    value: "admin",
    label: "Quản trị viên",
    description:
      "Quản lý tài khoản thành viên, phân quyền sử dụng và toàn bộ dữ liệu báo cáo.",
  },
  {
    value: "manager",
    label: "Quản lý bán hàng",
    description:
      "Xem báo cáo, dùng trợ lý phân tích và tải lên, xác nhận dữ liệu bán hàng mới.",
  },
  {
    value: "analyst",
    label: "Chuyên viên phân tích",
    description:
      "Xem báo cáo tổng quan, phân tích chi tiết, chất lượng dữ liệu, dự báo và hỏi trợ lý.",
  },
  {
    value: "viewer",
    label: "Người xem báo cáo",
    description:
      "Chỉ xem các màn hình báo cáo tổng hợp được cấp phép và tự quản lý tài khoản cá nhân.",
  },
] as const;

export function getRoleLabel(role: UserRole | string | undefined): string {
  switch (role) {
    case "admin":
      return "Quản trị viên";
    case "manager":
      return "Quản lý bán hàng";
    case "analyst":
      return "Chuyên viên phân tích";
    case "viewer":
      return "Người xem báo cáo";
    default:
      return "Thành viên";
  }
}

export function getRoleDescription(role: UserRole | string | undefined): string {
  const matched = USER_ROLE_OPTIONS.find((item) => item.value === role);
  return (
    matched?.description ??
    "Truy cập các phân hệ báo cáo phù hợp với vai trò được cấp."
  );
}

export function getRoleBadgeVariant(
  role: UserRole | string | undefined,
): "default" | "teal" | "warning" | "neutral" {
  switch (role) {
    case "admin":
      return "default";
    case "manager":
      return "teal";
    case "analyst":
      return "warning";
    default:
      return "neutral";
  }
}

export function userHasPermission(
  user: Pick<AuthUserPublic, "permissions" | "is_admin"> | null | undefined,
  permission: string,
): boolean {
  if (!user) {
    return false;
  }
  if (Array.isArray(user.permissions)) {
    return user.permissions.includes(permission);
  }
  return Boolean(user.is_admin);
}

const TEMP_PASSWORD_CHARSETS = [
  "ABCDEFGHJKLMNPQRSTUVWXYZ",
  "abcdefghijkmnpqrstuvwxyz",
  "23456789",
  "@#$%!&*",
] as const;

export function generateTemporaryPassword(length = 14): string {
  const safeLength = Math.max(12, Math.min(32, length));
  const allChars = TEMP_PASSWORD_CHARSETS.join("");
  const cryptoApi = globalThis.crypto;
  if (!cryptoApi?.getRandomValues) {
    throw new Error("Trình duyệt không hỗ trợ bộ sinh số ngẫu nhiên an toàn.");
  }

  const pickChar = (charset: string): string => {
    const buf = new Uint32Array(1);
    const limit = Math.floor(0x1_0000_0000 / charset.length) * charset.length;
    let value = 0;
    do {
      cryptoApi.getRandomValues(buf);
      value = buf[0];
    } while (value >= limit);
    return charset[value % charset.length];
  };

  const chars: string[] = [
    pickChar(TEMP_PASSWORD_CHARSETS[0]),
    pickChar(TEMP_PASSWORD_CHARSETS[1]),
    pickChar(TEMP_PASSWORD_CHARSETS[2]),
    pickChar(TEMP_PASSWORD_CHARSETS[3]),
  ];

  while (chars.length < safeLength) {
    chars.push(pickChar(allChars));
  }

  // Fisher-Yates shuffle using CSPRNG
  for (let i = chars.length - 1; i > 0; i -= 1) {
    const buf = new Uint32Array(1);
    const limit = Math.floor(0x1_0000_0000 / (i + 1)) * (i + 1);
    let value = 0;
    do {
      cryptoApi.getRandomValues(buf);
      value = buf[0];
    } while (value >= limit);
    const j = value % (i + 1);
    [chars[i], chars[j]] = [chars[j], chars[i]];
  }

  return chars.join("");
}
