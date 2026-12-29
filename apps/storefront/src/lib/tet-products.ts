const TET_CATEGORIES = new Set(["quà tết & đặc sản xuân", "bánh kẹo", "bia & đồ uống tiệc"]);
const GIFT_CATEGORY = "quà tết & đặc sản xuân";
// Food and drink only: "hạt" and "trà" also appear in pet food, seasoning and diapers.
const TREAT_CATEGORIES = new Set([
  "trà và cà phê",
  "trái cây sấy & hạt dinh dưỡng",
  "đặc sản vùng miền việt nam",
  "thực phẩm khô",
]);
const TREAT_NAME = /^(trà|mứt|hạt|bánh chưng|bánh tét|giỏ quà|hộp quà)(?=\s)/u;

export type TetStamp = "🧧 Quà Xuân" | "✿ Lộc Tết";

/** The foil stamp a product earns, or `null` for everything that is not a Tet treat. */
export function tetStampFor(product: { product_name: string; category: string | null }): TetStamp | null {
  const category = (product.category ?? "").normalize("NFC").toLowerCase().trim();
  if (category === GIFT_CATEGORY) return "🧧 Quà Xuân";
  if (TET_CATEGORIES.has(category)) return "✿ Lộc Tết";
  const name = product.product_name.normalize("NFC").toLowerCase().trim();
  return TREAT_CATEGORIES.has(category) && TREAT_NAME.test(name) ? "✿ Lộc Tết" : null;
}
