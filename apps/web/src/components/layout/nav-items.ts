import type { LucideIcon } from "lucide-react";
import {
  Activity,
  Banknote,
  BarChart3,
  Bot,
  Boxes,
  Building2,
  ClipboardCheck,
  Compass,
  Database,
  FileSpreadsheet,
  LayoutDashboard,
  Lightbulb,
  MessageSquare,
  Package,
  RotateCcw,
  Settings,
  ShieldCheck,
  ShoppingCart,
  SlidersHorizontal,
  TrendingUp,
  UserCog,
  Warehouse,
} from "lucide-react";

export type NavSectionKey =
  | "tong_quan"
  | "du_lieu_san_pham"
  | "phan_tich_bao_cao"
  | "du_bao_quyet_dinh"
  | "tro_ly_ai"
  | "quan_tri";

export type NavGroupKey = NavSectionKey;

export interface NavSubItem {
  href: string;
  tabKey: string;
  label: string;
  icon: LucideIcon;
  requiredPermission?: string;
  requiredAnyPermissions?: readonly string[];
}

export interface NavItem {
  href: string;
  label: string;
  pageTitle: string;
  description: string;
  icon: LucideIcon;
  implemented: boolean;
  group: NavGroupKey;
  section: NavSectionKey;
  requiredPermission?: string;
  requiredAnyPermissions?: readonly string[];
  subItems?: readonly NavSubItem[];
}

export const NAV_GROUPS: readonly { key: NavGroupKey; label: string }[] = [
  { key: "tong_quan", label: "Tổng quan" },
  { key: "du_lieu_san_pham", label: "Dữ liệu & Sản phẩm" },
  { key: "phan_tich_bao_cao", label: "Phân tích & Báo cáo" },
  { key: "du_bao_quyet_dinh", label: "Dự báo & Quyết định" },
  { key: "tro_ly_ai", label: "Trợ lý AI" },
  { key: "quan_tri", label: "Quản trị" },
] as const;

export const NAV_SECTIONS: readonly {
  key: NavSectionKey;
  label: string;
  group: NavGroupKey;
  defaultOpen?: boolean;
  hideHeader?: boolean;
}[] = [
  {
    key: "tong_quan",
    label: "Tổng quan",
    group: "tong_quan",
    defaultOpen: true,
    hideHeader: true,
  },
  {
    key: "du_lieu_san_pham",
    label: "Dữ liệu & Sản phẩm",
    group: "du_lieu_san_pham",
    defaultOpen: true,
  },
  {
    key: "phan_tich_bao_cao",
    label: "Phân tích & Báo cáo",
    group: "phan_tich_bao_cao",
    defaultOpen: true,
  },
  {
    key: "du_bao_quyet_dinh",
    label: "Dự báo & Quyết định",
    group: "du_bao_quyet_dinh",
    defaultOpen: true,
  },
  {
    key: "tro_ly_ai",
    label: "Trợ lý AI",
    group: "tro_ly_ai",
    defaultOpen: true,
  },
  {
    key: "quan_tri",
    label: "Quản trị",
    group: "quan_tri",
  },
] as const;

export const NAV_ITEMS: readonly NavItem[] = [
  // 1) Tổng quan & Trao đổi nội bộ (khu điều hướng chính phía trên)
  {
    href: "/dashboard",
    label: "Tổng quan",
    pageTitle: "Tổng quan kinh doanh",
    description: "Theo dõi doanh thu, đơn hàng, mặt hàng chủ lực và việc ưu tiên.",
    icon: LayoutDashboard,
    implemented: true,
    group: "tong_quan",
    section: "tong_quan",
    requiredPermission: "dashboard:view",
  },
  {
    href: "/messages",
    label: "Trao đổi nội bộ",
    pageTitle: "Trao đổi nội bộ",
    description:
      "Nhắn tin giữa chủ doanh nghiệp, quản lý và nhân viên cửa hàng kèm ảnh, tệp và thẻ công việc.",
    icon: MessageSquare,
    implemented: true,
    group: "tong_quan",
    section: "tong_quan",
    requiredPermission: "messages:use",
  },

  // 2) Dữ liệu & Sản phẩm
  {
    href: "/sales",
    label: "Đơn bán & Nhập liệu",
    pageTitle: "Đơn bán & Nhập liệu",
    description: "Nhập tệp bán hàng chuẩn hóa, ghi nhận đơn bán và tra cứu lịch sử đơn.",
    icon: Database,
    implemented: true,
    group: "du_lieu_san_pham",
    section: "du_lieu_san_pham",
    requiredPermission: "sales:view",
  },
  {
    href: "/data-quality",
    label: "Chất lượng dữ liệu",
    pageTitle: "Chất lượng dữ liệu",
    description: "Kiểm tra tính hợp lệ, độ mới dữ liệu và các bản ghi lỗi cần xử lý.",
    icon: ShieldCheck,
    implemented: true,
    group: "du_lieu_san_pham",
    section: "du_lieu_san_pham",
    requiredPermission: "data_quality:view",
  },
  {
    href: "/products",
    label: "Sản phẩm & Tồn kho",
    pageTitle: "Sản phẩm & Tồn kho",
    description: "Quản lý danh mục sản phẩm, bảng giá, giá vốn tham chiếu và tồn kho.",
    icon: Package,
    implemented: true,
    group: "du_lieu_san_pham",
    section: "du_lieu_san_pham",
    requiredPermission: "products:view",
  },

  // 3) Phân tích & Báo cáo
  {
    href: "/analytics",
    label: "Phân tích doanh thu",
    pageTitle: "Phân tích doanh thu",
    description: "Khám phá doanh thu theo kỳ, danh mục, sản phẩm, kênh bán và chi nhánh.",
    icon: BarChart3,
    implemented: true,
    group: "phan_tich_bao_cao",
    section: "phan_tich_bao_cao",
    requiredPermission: "analytics:view",
  },
  {
    href: "/reports",
    label: "Báo cáo & Xuất tệp",
    pageTitle: "Báo cáo & Xuất tệp",
    description: "Xem trước bảng số liệu theo bộ lọc, xuất Excel/CSV và in báo cáo.",
    icon: FileSpreadsheet,
    implemented: true,
    group: "phan_tich_bao_cao",
    section: "phan_tich_bao_cao",
    requiredPermission: "analytics:view",
  },

  // 4) Dự báo & Quyết định
  {
    href: "/advisor",
    label: "Cố vấn kinh doanh",
    pageTitle: "Cố vấn kinh doanh",
    description:
      "Đọc nhanh sức bán, tồn kho, hạn dùng, lãi gộp, việc ưu tiên và hỏi đáp AI có căn cứ.",
    icon: Compass,
    implemented: true,
    group: "du_bao_quyet_dinh",
    section: "du_bao_quyet_dinh",
    requiredPermission: "analytics:view",
    subItems: [
      {
        href: "/advisor",
        tabKey: "overview",
        label: "Tổng quan",
        icon: LayoutDashboard,
      },
      {
        href: "/advisor?advisor_tab=sales",
        tabKey: "sales",
        label: "Sức bán & xu hướng",
        icon: TrendingUp,
      },
      {
        href: "/advisor?advisor_tab=inventory",
        tabKey: "inventory",
        label: "Tồn kho & hạn dùng",
        icon: Boxes,
        requiredPermission: "inventory:view",
      },
      {
        href: "/advisor?advisor_tab=profit",
        tabKey: "profit",
        label: "Lãi gộp",
        icon: Banknote,
        requiredPermission: "finance:view_cost",
      },
      {
        href: "/advisor?advisor_tab=actions",
        tabKey: "actions",
        label: "Việc nên làm",
        icon: ClipboardCheck,
      },
    ],
  },
  {
    href: "/forecasting",
    label: "Dự báo nhu cầu",
    pageTitle: "Dự báo nhu cầu",
    description: "Dự báo doanh thu, sản lượng, đơn hàng kèm đánh giá sai số và khoảng tin cậy.",
    icon: TrendingUp,
    implemented: true,
    group: "du_bao_quyet_dinh",
    section: "du_bao_quyet_dinh",
    requiredPermission: "forecasting:view",
  },
  {
    href: "/decisions",
    label: "Hỗ trợ quyết định",
    pageTitle: "Hỗ trợ quyết định",
    description: "Cảnh báo tồn kho, biến động bất thường, hộp thư việc cần làm và phê duyệt đề xuất.",
    icon: Lightbulb,
    implemented: true,
    group: "du_bao_quyet_dinh",
    section: "du_bao_quyet_dinh",
    requiredPermission: "decisions:view",
  },

  // 5) Trợ lý AI
  {
    href: "/assistant",
    label: "Trợ lý phân tích",
    pageTitle: "Trợ lý phân tích",
    description: "Hỏi đáp tiếng Việt có dẫn chứng theo số liệu và quy chuẩn được phân quyền.",
    icon: Bot,
    implemented: true,
    group: "tro_ly_ai",
    section: "tro_ly_ai",
    requiredPermission: "assistant:use",
  },

  // 6) Quản trị
  {
    href: "/branch-ops",
    label: "Vận hành chi nhánh",
    pageTitle: "Vận hành chi nhánh",
    description: "Chốt sổ doanh thu cuối ngày, đề xuất vận hành 2 cấp và quản lý nhân viên chi nhánh.",
    icon: ClipboardCheck,
    implemented: true,
    group: "quan_tri",
    section: "quan_tri",
    requiredAnyPermissions: [
      "branch_closing:submit",
      "branch_closing:review",
      "branch_requests:approve",
      "branch_users:manage_own",
    ],
  },
  {
    href: "/settings",
    label: "Cài đặt & Tài khoản",
    pageTitle: "Cài đặt & Tài khoản",
    description: "Quản lý tài khoản cá nhân, phiên đăng nhập, thành viên và phân quyền.",
    icon: Settings,
    implemented: true,
    group: "quan_tri",
    section: "quan_tri",
  },
  {
    href: "/organization",
    label: "Chi nhánh & Cửa hàng",
    pageTitle: "Chi nhánh & Cửa hàng",
    description: "Quản lý đơn vị cửa hàng, kho hàng, ánh xạ kênh bán và tiện ích mở rộng.",
    icon: Building2,
    implemented: true,
    group: "quan_tri",
    section: "quan_tri",
    requiredPermission: "org:manage",
  },
  {
    href: "/audit",
    label: "Nhật ký & Sao lưu",
    pageTitle: "Nhật ký & Sao lưu",
    description: "Theo dõi nhật ký kiểm toán, rà soát quyền truy cập và sao lưu khôi phục.",
    icon: ShieldCheck,
    implemented: true,
    group: "quan_tri",
    section: "quan_tri",
    requiredPermission: "audit:view",
  },
  {
    href: "/ops",
    label: "Hệ thống & Dữ liệu nền",
    pageTitle: "Hệ thống & Dữ liệu nền",
    description: "Giám sát dịch vụ, tiến trình nền, kết nối nguồn và kho dữ liệu phân tích.",
    icon: Activity,
    implemented: true,
    group: "quan_tri",
    section: "quan_tri",
    requiredAnyPermissions: [
      "ops:view",
      "jobs:view",
      "sources:view",
      "lakehouse:view",
    ],
  },
] as const;

/**
 * Operational & analytical extension routes kept accessible via contextual links
 * (not placed in the primary 6-group sidebar so daily thesis workflow stays focused).
 */
export const EXTENSION_ROUTE_ITEMS: readonly NavItem[] = [
  {
    href: "/inventory",
    label: "Sổ kho & Điều chuyển",
    pageTitle: "Sổ kho & Điều chuyển",
    description: "Theo dõi tồn kho theo địa điểm, nhập xuất, chuyển kho và kiểm kê.",
    icon: Warehouse,
    implemented: true,
    group: "du_lieu_san_pham",
    section: "du_lieu_san_pham",
    requiredPermission: "inventory:view",
  },
  {
    href: "/finance",
    label: "Trả hàng & Lợi nhuận",
    pageTitle: "Trả hàng & Lợi nhuận gộp",
    description: "Đối soát phiếu khách trả hàng, giá vốn bình quân và lợi nhuận gộp.",
    icon: RotateCcw,
    implemented: true,
    group: "du_lieu_san_pham",
    section: "du_lieu_san_pham",
    requiredPermission: "analytics:view",
  },
  {
    href: "/purchasing",
    label: "Mua hàng & Cung ứng",
    pageTitle: "Mua hàng & Nhà cung cấp",
    description: "Quản lý nhà cung cấp, đơn đặt mua, nhận hàng và trả hàng nhà cung cấp.",
    icon: ShoppingCart,
    implemented: true,
    group: "quan_tri",
    section: "quan_tri",
    requiredPermission: "inventory:view",
  },
  {
    href: "/replenishment",
    label: "Đề xuất nhập hàng",
    pageTitle: "Đề xuất nhập hàng",
    description: "Lập kế hoạch bổ sung tồn kho, điều chuyển nội bộ và tạo bản nháp đặt mua.",
    icon: Boxes,
    implemented: true,
    group: "du_bao_quyet_dinh",
    section: "du_bao_quyet_dinh",
    requiredPermission: "decisions:view",
  },
  {
    href: "/scenarios",
    label: "So sánh phương án",
    pageTitle: "So sánh phương án",
    description: "Mô phỏng thay đổi đơn giá, sản lượng và so sánh các phương án kinh doanh.",
    icon: SlidersHorizontal,
    implemented: true,
    group: "du_bao_quyet_dinh",
    section: "du_bao_quyet_dinh",
    requiredPermission: "scenarios:view",
  },
] as const;

export const ACCOUNT_ROUTE_ITEMS: readonly NavItem[] = [
  {
    href: "/account",
    label: "Quản lý tài khoản",
    pageTitle: "Quản lý tài khoản",
    description: "Cập nhật ảnh đại diện, thông tin cá nhân và mật khẩu tài khoản.",
    icon: UserCog,
    implemented: true,
    group: "tong_quan",
    section: "tong_quan",
  },
] as const;

const ALL_ROUTE_ITEMS: readonly NavItem[] = [
  ...NAV_ITEMS,
  ...EXTENSION_ROUTE_ITEMS,
  ...ACCOUNT_ROUTE_ITEMS,
];

export function canUserAccessNavItem(
  userPermissions: readonly string[],
  item: Pick<NavItem, "requiredPermission" | "requiredAnyPermissions">,
): boolean {
  if (item.requiredPermission && !userPermissions.includes(item.requiredPermission)) {
    return false;
  }
  if (
    item.requiredAnyPermissions &&
    item.requiredAnyPermissions.length > 0 &&
    !item.requiredAnyPermissions.some((perm) => userPermissions.includes(perm))
  ) {
    return false;
  }
  return true;
}

export function getNavItemByPath(pathname: string): NavItem {
  return (
    ALL_ROUTE_ITEMS.find(
      (item) => pathname === item.href || pathname.startsWith(`${item.href}/`),
    ) ?? NAV_ITEMS[0]
  );
}

export function getDefaultExpandedNavSections(
  pathname: string,
): NavSectionKey[] {
  const defaults = NAV_SECTIONS.filter((section) => section.defaultOpen).map(
    (section) => section.key,
  );
  const activeSection = getNavItemByPath(pathname).section;
  if (!defaults.includes(activeSection)) {
    defaults.push(activeSection);
  }
  return defaults;
}

/**
 * Separate new-tab launcher for /website-admin (kept outside NAV_ITEMS so the
 * core 16-item Retail dashboard navigation contract remains unchanged).
 */
export const WEBSITE_ADMIN_LAUNCHER = {
  href: "/website-admin",
  label: "Quản lý website",
  description: "Mở khu quản trị bán hàng trực tuyến, đơn hàng, thanh toán và CSKH ở thẻ mới.",
  requiredPermission: "website_admin:view",
} as const;
