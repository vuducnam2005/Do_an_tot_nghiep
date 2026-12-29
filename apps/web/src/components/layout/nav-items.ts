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
  FileSpreadsheet,
  LayoutDashboard,
  Lightbulb,
  MessageSquare,
  Package,
  PackageCheck,
  RotateCcw,
  ShoppingCart,
  SlidersHorizontal,
  TrendingUp,
  Truck,
  UserCog,
  Warehouse,
} from "lucide-react";

export type NavSectionKey =
  | "dieu_hanh"
  | "kinh_doanh"
  | "phan_tich"
  | "tro_ly"
  | "quan_tri";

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
  section: NavSectionKey;
  requiredPermission?: string;
  requiredAnyPermissions?: readonly string[];
  subItems?: readonly NavSubItem[];
}

export const NAV_SECTIONS: readonly {
  key: NavSectionKey;
  label: string;
  defaultOpen?: boolean;
  hideHeader?: boolean;
}[] = [
  { key: "dieu_hanh", label: "Điều hành", defaultOpen: true, hideHeader: true },
  { key: "kinh_doanh", label: "Kinh doanh & Hàng hóa", defaultOpen: true },
  { key: "phan_tich", label: "Phân tích & Dự báo", defaultOpen: true },
  { key: "tro_ly", label: "Trợ lý thông minh", defaultOpen: true },
  { key: "quan_tri", label: "Quản trị", defaultOpen: true },
] as const;

/** Who may open the operations centre: head office for the system, a store manager for the store's own closing. */
export const OPERATIONS_PERMISSIONS = [
  "ops:view",
  "audit:view",
  "branch_closing:submit",
  "branch_closing:review",
  "branch_requests:approve",
  "branch_users:manage_own",
] as const;

export const NAV_ITEMS: readonly NavItem[] = [
  // Điều hành: xem kết quả, ra quyết định, truyền đạt
  {
    href: "/dashboard",
    label: "Tổng quan",
    pageTitle: "Tổng quan kinh doanh",
    description: "Doanh thu, lãi gộp từng cơ sở và việc cần quyết định ngay.",
    icon: LayoutDashboard,
    implemented: true,
    section: "dieu_hanh",
    requiredPermission: "dashboard:view",
  },
  {
    href: "/decisions",
    label: "Hỗ trợ quyết định",
    pageTitle: "Hỗ trợ quyết định",
    description: "Đề xuất nhập, điều chuyển, xả tồn và giá bán cho từng cơ sở.",
    icon: Lightbulb,
    implemented: true,
    section: "dieu_hanh",
    requiredPermission: "decisions:view",
  },
  {
    href: "/messages",
    label: "Trao đổi nội bộ",
    pageTitle: "Trao đổi nội bộ",
    description: "Tin nhắn và chính sách giữa chủ doanh nghiệp với quản lý cơ sở.",
    icon: MessageSquare,
    implemented: true,
    section: "dieu_hanh",
    requiredPermission: "messages:use",
  },

  // Kinh doanh & Hàng hóa
  {
    href: "/products",
    label: "Sản phẩm & Tồn kho",
    pageTitle: "Sản phẩm & Tồn kho",
    description: "Giá nhập, giá bán, lãi gộp và tồn kho tại từng cơ sở cùng Kho tổng.",
    icon: Package,
    implemented: true,
    section: "kinh_doanh",
    requiredPermission: "products:view",
  },
  {
    href: "/purchasing",
    label: "Nhập hàng & Chi phí",
    pageTitle: "Nhập hàng & Chi phí",
    description: "Nhập kho 1 bước, phiếu chi tiền nhập hàng, công nợ nhà cung cấp và dòng tiền thu – chi.",
    icon: Truck,
    implemented: true,
    section: "kinh_doanh",
    requiredPermission: "inventory:view",
  },
  {
    href: "/sales",
    label: "Đơn bán & Nhập liệu",
    pageTitle: "Đơn bán & Nhập liệu",
    description: "Ghi nhận đơn bán, nhập tệp bán hàng và tra cứu lịch sử đơn.",
    icon: ShoppingCart,
    implemented: true,
    section: "kinh_doanh",
    requiredPermission: "sales:view",
  },
  {
    href: "/orders",
    label: "Đơn hàng trực tuyến",
    pageTitle: "Quản lý đơn hàng trực tuyến",
    description: "Tiếp nhận đơn đã thanh toán, soạn đóng gói, bàn giao vận chuyển và theo dõi doanh thu theo cơ sở.",
    icon: PackageCheck,
    implemented: true,
    section: "kinh_doanh",
    requiredPermission: "commerce_orders:view",
  },

  // Phân tích & Dự báo
  {
    href: "/analytics",
    label: "Phân tích doanh thu",
    pageTitle: "Phân tích doanh thu",
    description: "Doanh thu, giá vốn và lãi lỗ theo kỳ, cơ sở và mặt hàng.",
    icon: BarChart3,
    implemented: true,
    section: "phan_tich",
    requiredPermission: "analytics:view",
  },
  {
    href: "/forecasting",
    label: "Dự báo nhu cầu",
    pageTitle: "Dự báo nhu cầu",
    description: "Doanh thu, sản lượng và số đơn dự kiến của toàn chuỗi và từng cơ sở.",
    icon: TrendingUp,
    implemented: true,
    section: "phan_tich",
    requiredPermission: "forecasting:view",
  },
  {
    href: "/advisor",
    label: "Cố vấn kinh doanh",
    pageTitle: "Cố vấn kinh doanh",
    description: "Sức bán, tồn kho, hạn dùng, lãi gộp và việc nên làm.",
    icon: Compass,
    implemented: true,
    section: "phan_tich",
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
    href: "/reports",
    label: "Báo cáo & Xuất tệp",
    pageTitle: "Báo cáo & Xuất tệp",
    description: "Báo cáo toàn chuỗi và từng cơ sở, xuất Excel.",
    icon: FileSpreadsheet,
    implemented: true,
    section: "phan_tich",
    requiredPermission: "analytics:view",
  },

  // Trợ lý thông minh
  {
    href: "/assistant",
    label: "Trợ lý AI",
    pageTitle: "Trợ lý AI",
    description: "Hỏi đáp tiếng Việt trên số liệu kinh doanh được phân quyền.",
    icon: Bot,
    implemented: true,
    section: "tro_ly",
    requiredPermission: "assistant:use",
  },

  // Quản trị
  {
    href: "/organization",
    label: "Chi nhánh & Cửa hàng",
    pageTitle: "Chi nhánh & Cửa hàng",
    description: "Người phụ trách, doanh thu, tồn kho và quyết định của từng cơ sở.",
    icon: Building2,
    implemented: true,
    section: "quan_tri",
    requiredPermission: "org:manage",
  },
  {
    href: "/settings",
    label: "Tài khoản & Phân quyền",
    pageTitle: "Tài khoản & Phân quyền",
    description: "Hồ sơ, mật khẩu, danh sách tài khoản và phiên đăng nhập.",
    icon: UserCog,
    implemented: true,
    section: "quan_tri",
  },
  {
    href: "/ops",
    label: "Vận hành & Đối soát",
    pageTitle: "Vận hành & Đối soát",
    description: "Tình trạng hệ thống, đối soát tồn kho, chốt sổ và thao tác quan trọng.",
    icon: Activity,
    implemented: true,
    section: "quan_tri",
    requiredAnyPermissions: OPERATIONS_PERMISSIONS,
  },
] as const;

/**
 * Working screens opened from a decision, a document or a product; they stay out of the sidebar.
 */
export const EXTENSION_ROUTE_ITEMS: readonly NavItem[] = [
  {
    href: "/inventory",
    label: "Sổ kho & Điều chuyển",
    pageTitle: "Sổ kho & Điều chuyển",
    description: "Theo dõi tồn kho theo địa điểm, nhập xuất, chuyển kho và kiểm kê.",
    icon: Warehouse,
    implemented: true,
    section: "kinh_doanh",
    requiredPermission: "inventory:view",
  },
  {
    href: "/finance",
    label: "Trả hàng & Lợi nhuận",
    pageTitle: "Trả hàng & Lợi nhuận gộp",
    description: "Đối soát phiếu khách trả hàng, giá vốn bình quân và lợi nhuận gộp.",
    icon: RotateCcw,
    implemented: true,
    section: "kinh_doanh",
    requiredPermission: "analytics:view",
  },
  {
    href: "/replenishment",
    label: "Đề xuất nhập hàng",
    pageTitle: "Đề xuất nhập hàng",
    description: "Lập kế hoạch bổ sung tồn kho, điều chuyển nội bộ và tạo bản nháp đặt mua.",
    icon: Boxes,
    implemented: true,
    section: "dieu_hanh",
    requiredPermission: "decisions:view",
  },
  {
    href: "/scenarios",
    label: "So sánh phương án",
    pageTitle: "So sánh phương án",
    description: "Mô phỏng thay đổi đơn giá, sản lượng và so sánh các phương án kinh doanh.",
    icon: SlidersHorizontal,
    implemented: true,
    section: "dieu_hanh",
    requiredPermission: "scenarios:view",
  },
] as const;

const ALL_ROUTE_ITEMS: readonly NavItem[] = [...NAV_ITEMS, ...EXTENSION_ROUTE_ITEMS];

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
 * Separate new-tab launcher for /website-admin.
 */
export const WEBSITE_ADMIN_LAUNCHER = {
  href: "/website-admin",
  label: "Quản lý trang bán hàng",
  description: "Mở khu quản trị bán hàng trực tuyến, đơn hàng, thanh toán và CSKH ở thẻ mới.",
  requiredPermission: "website_admin:view",
} as const;
