import type { AuthUserPublic, UserRole } from "@/types/auth";

export const USER_ROLE_OPTIONS: readonly {
  value: UserRole;
  label: string;
  description: string;
  scopeSummary: string;
  requiresBranch: boolean;
}[] = [
  {
    value: "admin",
    label: "Quản trị hệ thống",
    description:
      "Toàn quyền toàn chuỗi: quản lý chi nhánh, tài khoản, đối soát chốt sổ, phê duyệt đề xuất và cấu hình hệ thống.",
    scopeSummary: "Toàn bộ chuỗi chi nhánh",
    requiresBranch: false,
  },
  {
    value: "branch_manager",
    label: "Quản lý chi nhánh",
    description:
      "Toàn quyền vận hành tại chi nhánh được gán: xem doanh thu, giá gốc, lợi nhuận, chốt sổ cuối ngày, gửi đề xuất và quản lý nhân viên chi nhánh.",
    scopeSummary: "Bắt buộc gán ít nhất 1 chi nhánh hoạt động",
    requiresBranch: true,
  },
  {
    value: "branch_staff",
    label: "Nhân viên chi nhánh",
    description:
      "Bán hàng và theo dõi tồn kho tại đúng chi nhánh được gán; ẩn giá vốn, lợi nhuận và không truy cập cài đặt hệ thống.",
    scopeSummary: "Bắt buộc gán ít nhất 1 chi nhánh hoạt động",
    requiresBranch: true,
  },
  {
    value: "manager",
    label: "Quản lý vận hành chuỗi",
    description:
      "Điều hành bán hàng, nhập dữ liệu, xem báo cáo và dùng trợ lý phân tích theo phạm vi được cấp.",
    scopeSummary: "Toàn chuỗi hoặc giới hạn chi nhánh",
    requiresBranch: false,
  },
  {
    value: "analyst",
    label: "Chuyên viên phân tích",
    description:
      "Xem tổng quan, phân tích chuyên sâu, báo cáo, dự báo và hỏi trợ lý phân tích trong phạm vi được cấp.",
    scopeSummary: "Toàn chuỗi hoặc giới hạn chi nhánh",
    requiresBranch: false,
  },
  {
    value: "viewer",
    label: "Người xem báo cáo",
    description:
      "Chỉ xem các màn hình báo cáo tổng hợp được cấp phép và tự quản lý tài khoản cá nhân.",
    scopeSummary: "Toàn chuỗi hoặc giới hạn chi nhánh",
    requiresBranch: false,
  },
] as const;

export function isBranchScopedRole(role: UserRole | string | undefined): boolean {
  return role === "branch_manager" || role === "branch_staff";
}

export function getRoleLabel(role: UserRole | string | undefined): string {
  switch (role) {
    case "admin":
      return "Quản trị hệ thống";
    case "branch_manager":
      return "Quản lý chi nhánh";
    case "branch_staff":
      return "Nhân viên chi nhánh";
    case "manager":
      return "Quản lý vận hành chuỗi";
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

export function getRoleScopeSummary(role: UserRole | string | undefined): string {
  const matched = USER_ROLE_OPTIONS.find((item) => item.value === role);
  return matched?.scopeSummary ?? "Theo phạm vi chi nhánh được phân công";
}

export function getRoleBadgeVariant(
  role: UserRole | string | undefined,
): "default" | "teal" | "warning" | "neutral" {
  switch (role) {
    case "admin":
      return "default";
    case "branch_manager":
    case "manager":
      return "teal";
    case "analyst":
      return "warning";
    case "branch_staff":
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
