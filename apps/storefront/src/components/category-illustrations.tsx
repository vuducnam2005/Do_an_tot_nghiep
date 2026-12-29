import type { ReactNode } from "react";

export interface CategoryVisualSpec {
  tileBg: string;
  tileBorder: string;
  auraClass: string;
  shortLabel: string;
  imageSrc: string | null;
  group: "Thực phẩm & Nấu ăn" | "Sữa, Đồ uống & Ăn vặt" | "Chăm sóc & Gia đình";
  renderIcon: (className?: string) => ReactNode;
}

function CategoryPhotoIcon({
  src,
  className = "h-full w-full",
}: {
  src: string;
  className?: string;
}) {
  return (
    <img
      src={src}
      alt=""
      aria-hidden="true"
      width={256}
      height={256}
      loading="lazy"
      decoding="async"
      className={`${className} select-none object-contain`}
    />
  );
}

function DefaultBasketIllustration({ className = "h-10 w-10" }: { className?: string }) {
  return (
    <svg viewBox="0 0 48 48" fill="none" className={className} aria-hidden="true">
      <path d="M16 19L20 11M32 19L28 11" stroke="#15803D" strokeWidth="2" strokeLinecap="round" />
      <path d="M11 19H37L34.5 35.5C34.2 37.2 32.8 38.5 31.1 38.5H16.9C15.2 38.5 13.8 37.2 13.5 35.5L11 19Z" fill="#DCFCE7" stroke="#15803D" strokeWidth="1.9" strokeLinejoin="round" />
    </svg>
  );
}

function buildPhotoSpec(
  slug: string,
  shortLabel: string,
  group: CategoryVisualSpec["group"],
  tileBorder: string,
  auraClass = "from-[#86EFAC]/55 to-[#FDE68A]/35",
): CategoryVisualSpec {
  // Browsers keep these files for hours: raise the number whenever a picture changes.
  const imageSrc = `/images/categories/${slug}.webp?v=2`;
  return {
    tileBg: "product-media-stage overflow-hidden",
    tileBorder,
    auraClass,
    shortLabel,
    imageSrc,
    group,
    renderIcon: (c) => <CategoryPhotoIcon src={imageSrc} className={c} />,
  };
}

export function getCategoryVisual(categoryName: string): CategoryVisualSpec {
  const lower = categoryName.toLowerCase();
  if (lower.includes("quà tết") || lower.includes("đặc sản xuân") || lower.includes("tết")) {
    return buildPhotoSpec(
      "qua-tet-dac-san-xuan",
      "Quà Tết 2027",
      "Sữa, Đồ uống & Ăn vặt",
      "border-[#FCA5A5] dark:border-[#F87171]/55",
      "from-[#FCD34D]/80 to-[#EF4444]/40",
    );
  }
  if (lower.includes("trái cây sấy") || lower.includes("hạt dinh dưỡng")) {
    return buildPhotoSpec(
      "trai-cay-say-hat-dinh-duong",
      "Trái cây sấy & hạt",
      "Sữa, Đồ uống & Ăn vặt",
      "border-[#FDE68A] dark:border-[#F59E0B]/40",
      "from-[#FDE68A]/70 to-[#F59E0B]/35",
    );
  }
  if (lower.includes("thực phẩm tươi") || lower.includes("sơ chế")) {
    return buildPhotoSpec(
      "thuc-pham-tuoi-so-che",
      "Thực phẩm tươi",
      "Thực phẩm & Nấu ăn",
      "border-[#BBF7D0] dark:border-[#22C55E]/40",
      "from-[#86EFAC]/70 to-[#10B981]/35",
    );
  }
  if (lower.includes("đặc sản") || lower.includes("vùng miền")) {
    return buildPhotoSpec(
      "dac-san-vung-mien",
      "Đặc sản vùng miền",
      "Sữa, Đồ uống & Ăn vặt",
      "border-[#FED7AA] dark:border-[#EA580C]/40",
      "from-[#FDBA74]/65 to-[#EA580C]/30",
    );
  }
  if (lower.includes("đông lạnh") || lower.includes("chế biến")) {
    return buildPhotoSpec(
      "dong-lanh-che-bien",
      "Đông lạnh & chế biến",
      "Thực phẩm & Nấu ăn",
      "border-[#BAE6FD] dark:border-[#38BDF8]/40",
      "from-[#7DD3FC]/70 to-[#0EA5E9]/30",
    );
  }
  if (lower.includes("sữa chua") || lower.includes("phô mai") || lower.includes("bánh tươi")) {
    return buildPhotoSpec(
      "sua-chua-banh-tuoi",
      "Sữa chua & bánh tươi",
      "Sữa, Đồ uống & Ăn vặt",
      "border-[#FDE68A] dark:border-[#FBBF24]/40",
      "from-[#FEF08A]/70 to-[#F59E0B]/30",
    );
  }
  if (lower.includes("mẹ") || lower.includes("bé")) {
    return buildPhotoSpec(
      "me-va-be",
      "Mẹ & Bé",
      "Chăm sóc & Gia đình",
      "border-[#FBCFE8] dark:border-[#F472B6]/40",
      "from-[#F9A8D4]/70 to-[#EC4899]/30",
    );
  }
  if (lower.includes("xốt") || lower.includes("lẩu")) {
    return buildPhotoSpec(
      "xot-gia-vi-lau",
      "Xốt & gia vị lẩu",
      "Thực phẩm & Nấu ăn",
      "border-[#FECACA] dark:border-[#F87171]/40",
      "from-[#FCA5A5]/70 to-[#EF4444]/30",
    );
  }
  if (lower.includes("bia") || lower.includes("tiệc")) {
    return buildPhotoSpec(
      "bia-do-uong-tiec",
      "Bia & đồ uống tiệc",
      "Sữa, Đồ uống & Ăn vặt",
      "border-[#FCD34D] dark:border-[#FBBF24]/40",
      "from-[#FDE047]/70 to-[#D97706]/35",
    );
  }
  if (lower.includes("sức khỏe") || lower.includes("bổ sung")) {
    return buildPhotoSpec(
      "suc-khoe-bo-sung",
      "Sức khỏe & bổ sung",
      "Chăm sóc & Gia đình",
      "border-[#A7F3D0] dark:border-[#34D399]/40",
      "from-[#6EE7B7]/70 to-[#14B8A6]/35",
    );
  }
  if (lower.includes("thú cưng") || lower.includes("văn phòng")) {
    return buildPhotoSpec(
      "thu-cung-van-phong",
      "Thú cưng & văn phòng",
      "Chăm sóc & Gia đình",
      "border-[#DDD6FE] dark:border-[#A78BFA]/40",
      "from-[#C4B5FD]/70 to-[#8B5CF6]/30",
    );
  }
  if (lower.includes("bánh") || lower.includes("kẹo")) {
    return buildPhotoSpec(
      "banh-keo",
      "Bánh kẹo",
      "Sữa, Đồ uống & Ăn vặt",
      "border-[#FECDD3] dark:border-[#FB7185]/40",
      "from-[#FDA4AF]/70 to-[#F43F5E]/30",
    );
  }
  if (lower.includes("cá nhân")) {
    return buildPhotoSpec(
      "cham-soc-ca-nhan",
      "Chăm sóc cá nhân",
      "Chăm sóc & Gia đình",
      "border-[#BAE6FD] dark:border-[#38BDF8]/40",
      "from-[#7DD3FC]/70 to-[#38BDF8]/30",
    );
  }
  if (lower.includes("gia vị")) {
    return buildPhotoSpec(
      "gia-vi",
      "Gia vị",
      "Thực phẩm & Nấu ăn",
      "border-[#FED7AA] dark:border-[#FB923C]/40",
      "from-[#FDBA74]/70 to-[#F97316]/30",
    );
  }
  if (lower.includes("gạo") || lower.includes("ngũ cốc")) {
    return buildPhotoSpec(
      "gao-ngu-coc",
      "Gạo & ngũ cốc",
      "Thực phẩm & Nấu ăn",
      "border-[#FDE68A] dark:border-[#FACC15]/40",
      "from-[#FDE68A]/75 to-[#EAB308]/35",
    );
  }
  if (lower.includes("mì") || lower.includes("ăn liền")) {
    return buildPhotoSpec(
      "mi-an-lien",
      "Mì & ăn liền",
      "Thực phẩm & Nấu ăn",
      "border-[#D9F99D] dark:border-[#A3E635]/40",
      "from-[#BEF264]/70 to-[#84CC16]/35",
    );
  }
  if (lower.includes("sữa")) {
    return buildPhotoSpec(
      "sua-san-pham-sua",
      "Sữa & sản phẩm sữa",
      "Sữa, Đồ uống & Ăn vặt",
      "border-[#BFDBFE] dark:border-[#60A5FA]/40",
      "from-[#93C5FD]/70 to-[#3B82F6]/30",
    );
  }
  if (lower.includes("vệ sinh")) {
    return buildPhotoSpec(
      "ve-sinh-gia-dinh",
      "Vệ sinh gia đình",
      "Chăm sóc & Gia đình",
      "border-[#BBF7D0] dark:border-[#4ADE80]/40",
      "from-[#86EFAC]/70 to-[#22C55E]/35",
    );
  }
  if (lower.includes("gia dụng")) {
    return buildPhotoSpec(
      "do-dung-gia-dinh",
      "Đồ dùng gia đình",
      "Chăm sóc & Gia đình",
      "border-[#FED7AA] dark:border-[#FB923C]/40",
      "from-[#FDBA74]/70 to-[#EA580C]/30",
    );
  }
  if (lower.includes("hộp")) {
    return buildPhotoSpec(
      "do-hop",
      "Đồ hộp",
      "Thực phẩm & Nấu ăn",
      "border-[#FECDD3] dark:border-[#F87171]/40",
      "from-[#FCA5A5]/70 to-[#EF4444]/30",
    );
  }
  if (lower.includes("trà") || lower.includes("cà phê")) {
    return buildPhotoSpec(
      "tra-ca-phe",
      "Trà & cà phê",
      "Sữa, Đồ uống & Ăn vặt",
      "border-[#FDE0B6] dark:border-[#F59E0B]/40",
      "from-[#FCD34D]/70 to-[#B45309]/35",
    );
  }
  if (lower.includes("thực phẩm khô") || lower.includes("khô")) {
    return buildPhotoSpec(
      "thuc-pham-kho",
      "Thực phẩm khô",
      "Thực phẩm & Nấu ăn",
      "border-[#FEF08A] dark:border-[#EAB308]/40",
      "from-[#FEF08A]/70 to-[#CA8A04]/30",
    );
  }
  if (lower.includes("uống") || lower.includes("nước")) {
    return buildPhotoSpec(
      "do-uong",
      "Đồ uống",
      "Sữa, Đồ uống & Ăn vặt",
      "border-[#A5F3FC] dark:border-[#22D3EE]/40",
      "from-[#67E8F9]/70 to-[#06B6D4]/35",
    );
  }
  return {
    tileBg: "bg-[#F0FAF3] dark:bg-[#15803D]/20",
    tileBorder: "border-[#CBEBD6] dark:border-[#4ADE80]/40",
    auraClass: "from-[#86EFAC]/60 to-[#10B981]/30",
    shortLabel: categoryName,
    imageSrc: null,
    group: "Thực phẩm & Nấu ăn",
    renderIcon: (c) => <DefaultBasketIllustration className={c} />,
  };
}

export const CATEGORY_GROUPS: ReadonlyArray<CategoryVisualSpec["group"]> = [
  "Thực phẩm & Nấu ăn",
  "Sữa, Đồ uống & Ăn vặt",
  "Chăm sóc & Gia đình",
];
