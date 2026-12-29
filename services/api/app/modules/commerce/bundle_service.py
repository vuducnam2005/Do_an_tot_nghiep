"""Shoppable Retail Meal & Routine Bundles service (Chuyên trang Combo /combos).

Dynamically resolves 16 curated supermarket combos across 5 life-need groups against live published
catalog products, verified images, branch-aware sellable stock, and the canonical pricing engine.
Never exposes cost_price or margin. Strict semantic guards prevent mismatched pairings.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from sqlalchemy.orm import Session

from app.core.config import Settings
from app.modules.commerce.catalog_service import _hydrate_slice_photos
from app.modules.commerce.schemas import (
    BundleGroupCode,
    PublicBundleItem,
    PublicBundlesResponse,
    PublicProductCard,
    PublicShoppableBundle,
)
from app.modules.commerce.search_utils import CatalogSearchCache, normalize_vi
from app.modules.commerce.storefront_recommender import (
    _is_card_in_stock,
    _load_published_catalog_cards,
)
from app.modules.product_recommender.taxonomy import base_sku_of, classify_product_sub_type
from app.modules.sales.profiles import resolve_sales_source_profile

BUNDLE_CACHE = CatalogSearchCache(max_entries=64, ttl_seconds=60.0)

BUNDLE_GROUP_LABELS_VI: dict[BundleGroupCode, str] = {
    "MEAL_COOKING": "Bữa ăn & Nấu nướng",
    "BREAKFAST_DRINK": "Bữa sáng & Đồ uống",
    "PERSONAL_CARE": "Chăm sóc Cá nhân",
    "HOME_CARE": "Nhà cửa & Bếp sạch",
    "FAMILY_BABY_PET": "Gia đình & Bé yêu",
}


def invalidate_bundle_cache(source_namespace: str | None = None) -> None:
    if source_namespace:
        BUNDLE_CACHE.invalidate_namespace(source_namespace)
    else:
        BUNDLE_CACHE.clear()


@dataclass(frozen=True)
class _BundleSlotSpec:
    role_label_vi: str
    sub_types: tuple[str, ...]
    prefer_phrases: tuple[str, ...] = ()
    exclude_phrases: tuple[str, ...] = ()
    default_qty: int = 1
    require_prefer_match: bool = False


_HOTPOT_NOODLE_EXCLUDES: tuple[str, ...] = (
    "bot mi",
    "bot nang",
    "bot chien",
    "bot banh",
    "bot gao",
    "bot bap",
    "bot ngot",
    "bot nghe",
    "bot san",
    "banh trang",
    "banh da nem",
    "banh gao",
    "snack",
    "bim bim",
    "chao",
    "mi ly",
    "mi xao",
    "moc nhi",
    "nam huong",
    "nam dong co",
    "tom kho",
    "rong bien",
    "dau hu ky",
    "dau xanh",
    "dau do",
    "dau den",
    "me trang",
    "me den",
)

# Strictly block sweet wafers/biscuits/snacks/jams/peanut butter from savory pasta toppings!
_SAVORY_PASTA_TOPPING_EXCLUDES: tuple[str, ...] = (
    "banh xop",
    "nabati",
    "richeese",
    "snack",
    "bim bim",
    "keo",
    "banh quy",
    "ritz",
    "oishi",
    "sua chua",
    "mut",
    "dau phong",
    "skippy",
    "bonne maman",
    "trai cay",
    "chao",
    "vai thieu",
    "dao ngam",
    "hat sen",
    "lap xuong",
    "cha lua",
    "kem tuoi",
    "whipping",
)


def _phrase_in_norm(norm_name: str, phrase: str) -> bool:
    p = phrase.strip()
    if not p:
        return False
    return f" {p} " in f" {norm_name} "


@dataclass(frozen=True)
class _BundleRecipe:
    bundle_code: str
    title: str
    subtitle: str
    tag_vi: str
    group_code: BundleGroupCode
    accent_tone: Literal["emerald", "amber", "teal", "rose"]
    slots: tuple[_BundleSlotSpec, ...]


_BUNDLE_RECIPES: tuple[_BundleRecipe, ...] = (
    # =========================================================================
    # 1. MEAL_COOKING — Bữa ăn & Nấu nướng
    # =========================================================================
    _BundleRecipe(
        bundle_code="LAU_THAI_GIA_DINH",
        title="Nồi Lẩu Thái Chua Cay Gia Đình",
        subtitle="Đủ nước cốt lẩu chua cay, đồ viên thả lẩu, nấm tươi, bún nhúng và xốt chấm cho 4 người.",
        tag_vi="Bữa tối ấm cúng",
        group_code="MEAL_COOKING",
        accent_tone="rose",
        slots=(
            _BundleSlotSpec(
                "Nước cốt lẩu",
                ("COOKING_SAUCE_BASE",),
                ("lau thai", "lau kim chi", "lau"),
                ("bo kho", "thit kho", "tieu den", "uop", "giam", "dau hao"),
                require_prefer_match=True,
            ),
            _BundleSlotSpec(
                "Đồ viên thả lẩu",
                ("FROZEN_HOTPOT_FRY",),
                ("bo vien", "ca vien", "tom vien", "cha ca", "ha cao", "sui cao"),
                ("pringles", "khoai tay", "ga ran", "cha gio"),
            ),
            _BundleSlotSpec(
                "Nấm & đậu nhúng",
                ("FRESH_MUSHROOM", "FRESH_TOFU", "PICKLED_SIDE"),
                ("nam kim cham", "nam dui ga", "dau phu"),
                ("lau kim chi", "o liu", "dua chuot"),
            ),
            _BundleSlotSpec(
                "Bún / mì ăn lẩu",
                ("DRY_NOODLE_PANTRY", "INSTANT_NOODLE"),
                ("bun kho", "bun gao lut", "mien dong", "mien", "pho kho", "mi trung", "mi udon", "mi an lien", "mi goi", "mi khoai tay"),
                _HOTPOT_NOODLE_EXCLUDES,
                require_prefer_match=True,
            ),
            _BundleSlotSpec(
                "Xốt chấm đi kèm",
                ("DIPPING_SAUCE",),
                ("sa te", "muoi ot xanh", "tuong ot"),
                ("mayonnaise", "mu tat", "xot me rang", "tuong ca"),
            ),
        ),
    ),
    _BundleRecipe(
        bundle_code="BUA_MI_Y_CHUAN_VI",
        title="Bữa Mì Ý Chuẩn Vị Âu Tại Nhà",
        subtitle="Nấu nhanh trong 15 phút với mì Ý sợi chuẩn, xốt cà chua thơm lừng, dầu ô liu và topping mặn.",
        tag_vi="Bữa tối chuẩn Âu",
        group_code="MEAL_COOKING",
        accent_tone="amber",
        slots=(
            _BundleSlotSpec("Mì Ý sợi chuẩn", ("PASTA_DRY",), ("mi y", "spaghetti", "farfalle")),
            _BundleSlotSpec(
                "Xốt nấu mì Ý",
                ("PASTA_SAUCE", "DIPPING_SAUCE"),
                ("sot ca chua", "xot pesto", "pasta", "tuong ca"),
                ("mam tom", "mam ruoc", "muoi ot", "sa te", "gochujang", "ssamjang", "tuong ot", "mayonnaise"),
            ),
            _BundleSlotSpec("Dầu ô liu", ("OLIVE_OIL", "COOKING_OIL"), ("dau o liu", "olive"), ("dau me",)),
            _BundleSlotSpec(
                "Phô mai / thịt nguội",
                ("SAUSAGE_COLD_CUT", "SPREAD_CHEESE_BUTTER", "CANNED_PROTEIN", "FRESH_MUSHROOM"),
                ("xuc xich", "ba roi", "thit nguoi", "pho mai lat", "pho mai bao", "pho mai kem", "bo lat", "ca ngu ngam dau", "thit hop", "nam"),
                _SAVORY_PASTA_TOPPING_EXCLUDES,
                require_prefer_match=True,
            ),
        ),
    ),
    _BundleRecipe(
        bundle_code="MAM_COM_GIA_DINH_VIET",
        title="Mâm Cơm Gia Đình Chuẩn Vị Việt",
        subtitle="Trọn bộ nguyên liệu gian bếp Việt: gạo thơm dẻo, dầu ăn, nước mắm cốt, hạt nêm và món ăn kèm.",
        tag_vi="Cơm nhà đầm ấm",
        group_code="MEAL_COOKING",
        accent_tone="emerald",
        slots=(
            _BundleSlotSpec("Gạo thơm dẻo", ("RICE",), ("st25", "jasmine", "gao thom", "gao trang"), ("bun", "gao nep")),
            _BundleSlotSpec("Dầu ăn dinh dưỡng", ("COOKING_OIL",), ("dau dau nanh", "simply", "neptune", "tuong an", "dau an"), ("dau me",)),
            _BundleSlotSpec("Nước mắm cốt", ("FISH_SOY_SAUCE",), ("nuoc mam", "phu quoc", "nam ngu"), ("nuoc tuong",), require_prefer_match=True),
            _BundleSlotSpec(
                "Hạt nêm & gia vị",
                ("BASIC_SEASONING", "COOKING_SAUCE_BASE"),
                ("hat nem", "knorr", "thit kho", "dau hao", "bot canh"),
                ("nuoc nha dam", "duong", "ngu vi huong", "lau", "giam", "bo kho", "muoi"),
                require_prefer_match=True,
            ),
            _BundleSlotSpec(
                "Trứng sạch / đồ mặn",
                ("FRESH_EGG", "CANNED_PROTEIN", "PICKLED_SIDE"),
                ("trung ga", "ca nuc", "thit heo xay", "dua chuot", "kim chi"),
                ("trai cay", "vai thieu", "dao ngam", "hat sen", "chao bat bao", "lau"),
            ),
        ),
    ),
    _BundleRecipe(
        bundle_code="TIEC_CHIEN_GION_CUOI_TUAN",
        title="Tiệc Chiên Giòn & Đồ Ăn Nhẹ Cuối Tuần",
        subtitle="Quây quần xem phim cuối tuần cùng đồ chiên giòn nóng hổi, dầu chiên, tương chấm và nước giải khát.",
        tag_vi="Tiệc nhỏ tại nhà",
        group_code="MEAL_COOKING",
        accent_tone="amber",
        slots=(
            _BundleSlotSpec(
                "Đồ chiên giòn",
                ("FROZEN_HOTPOT_FRY", "SAUSAGE_COLD_CUT"),
                ("ga ran", "khoai tay chien", "cha gio", "ca vien", "xuc xich"),
                ("pringles", "bo vien", "cha lua", "lap xuong"),
                require_prefer_match=True,
            ),
            _BundleSlotSpec(
                "Dầu chiên / bột giòn",
                ("COOKING_OIL", "DRY_NOODLE_PANTRY"),
                ("bot chien gion", "dau an", "dau dau nanh", "neptune", "simply"),
                ("dau me", "snack", "banh gao", "dau xanh", "dau do", "dau den", "me trang", "me den", "moc nhi"),
                require_prefer_match=True,
            ),
            _BundleSlotSpec(
                "Tương ớt chấm",
                ("DIPPING_SAUCE",),
                ("tuong ot", "chinsu"),
                ("tuong ca", "mayonnaise", "mu tat", "mam tom", "mam ruoc", "sa te", "gochujang", "ssamjang", "xot me"),
                require_prefer_match=True,
            ),
            _BundleSlotSpec(
                "Tương cà / xốt chấm",
                ("DIPPING_SAUCE",),
                ("tuong ca", "mayonnaise", "xot chua ngot"),
                ("tuong ot", "mam tom", "mam ruoc", "sa te", "muoi ot"),
                require_prefer_match=True,
            ),
            _BundleSlotSpec(
                "Nước giải khát",
                ("RTD_BEVERAGE",),
                ("coca", "pepsi", "7up", "sprite", "tra chanh", "tra xanh", "nuoc ep", "kombucha"),
                ("nuoc khoang", "nuoc tinh khiet"),
            ),
        ),
    ),
    # =========================================================================
    # 2. BREAKFAST_DRINK — Bữa sáng & Đồ uống
    # =========================================================================
    _BundleRecipe(
        bundle_code="BUA_SANG_GRANOLA",
        title="Bữa Sáng Granola, Sữa Chua & Hạt Dinh Dưỡng",
        subtitle="Đủ dinh dưỡng buổi sáng nhanh gọn trong 3 phút với granola nướng giòn, sữa chua, mật ong và hạt.",
        tag_vi="Ăn sáng lành mạnh",
        group_code="BREAKFAST_DRINK",
        accent_tone="amber",
        slots=(
            _BundleSlotSpec("Ngũ cốc / Granola", ("CEREAL_GRANOLA",), ("granola", "yen mach"), ("banh quy", "hat chia", "diem mach", "koko krunch")),
            _BundleSlotSpec("Sữa chua ăn kèm", ("YOGURT_PROBIOTIC",), ("sua chua hy lap", "sua chua an", "sua chua"), ("yakult", "probi", "yomost", "sua chua uong", "vang sua")),
            _BundleSlotSpec("Mật ong tự nhiên", ("HONEY",), ("mat ong hoa rung", "mat ong"), ("hanh nhan", "banh", "keo"), require_prefer_match=True),
            _BundleSlotSpec("Sữa tươi / sữa hạt", ("MILK_DRINK",), ("sua hat", "sua tuoi", "sua yen mach", "sua hanh nhan"), ("ensure", "sua bot", "trai cay", "nutriboost")),
            _BundleSlotSpec("Hạt / trái cây sấy", ("ROASTED_NUTS_SEEDS", "DRIED_FRUIT", "FRESH_FRUIT"), ("hanh nhan", "hat dinh duong", "hat oc cho", "nho kho", "xoai say", "tao"), ("hat sen nuoc duong", "dau phong lac nhan song")),
        ),
    ),
    _BundleRecipe(
        bundle_code="GOC_PHA_CA_PHE_TRA",
        title="Góc Pha Cà Phê Sữa & Bánh Sáng Tỉnh Táo",
        subtitle="Khởi đầu ngày mới tỉnh táo với cà phê rang xay đậm vị, sữa đặc béo ngậy và bánh sáng ăn kèm.",
        tag_vi="Tỉnh táo mỗi sáng",
        group_code="BREAKFAST_DRINK",
        accent_tone="emerald",
        slots=(
            _BundleSlotSpec("Cà phê sáng", ("COFFEE",), ("ca phe rang xay", "ca phe hoa tan", "g7", "highlands", "trung nguyen", "ca phe"), ("dong lon", "lon", "uong lien", "bot ca cao")),
            _BundleSlotSpec("Sữa đặc pha chế", ("CONDENSED_MILK", "MILK_DRINK"), ("sua dac", "ong tho", "coffee mate"), ("ensure", "sua bot")),
            _BundleSlotSpec("Bánh ăn kèm", ("BREAD_PASTRY", "SNACK_BISCUIT"), ("banh mi hoa cuc", "banh bong lan", "banh quy bo", "banh mi"), ("keo", "snack", "banh bao", "banh flan", "phong tom")),
            _BundleSlotSpec(
                "Đường / Mật ong",
                ("BASIC_SEASONING", "HONEY"),
                ("duong tinh luyen", "duong nau", "duong phen", "mat ong"),
                ("muoi", "hat nem", "tieu", "bot ngot", "bot canh", "ngu vi huong", "nuoc nha dam", "hanh nhan"),
                require_prefer_match=True,
            ),
        ),
    ),
    _BundleRecipe(
        bundle_code="BAN_TRA_CHIEU_THU_GIAN",
        title="Bàn Trà Chiều Thư Giãn & Bánh Ngọt",
        subtitle="Tận hưởng buổi trà chiều dịu nhẹ cùng trà thơm, mật ong tự nhiên, bánh quy bơ và trái cây sấy.",
        tag_vi="Thưởng trà thư thái",
        group_code="BREAKFAST_DRINK",
        accent_tone="teal",
        slots=(
            _BundleSlotSpec(
                "Trà thưởng thức",
                ("TEA_BREWING",),
                ("tra o long la kho", "tra hoa nhai", "tra hoa cuc", "tra ba tuoc", "tra xanh tui loc", "tra den tui loc", "dilmah", "lipton"),
                ("chai", "tea+", "tra sua"),
                require_prefer_match=True,
            ),
            _BundleSlotSpec("Mật ong pha trà", ("HONEY",), ("mat ong hoa rung", "mat ong"), ("hanh nhan",), require_prefer_match=True),
            _BundleSlotSpec(
                "Bánh ngọt đãi khách",
                ("SNACK_BISCUIT", "VIET_SPECIALTY_SWEET", "BREAD_PASTRY"),
                ("banh quy bo", "danisa", "cosy", "banh dau xanh", "banh pia", "banh bong lan"),
                ("keo", "snack", "banh bao", "banh mi", "phong tom"),
            ),
            _BundleSlotSpec(
                "Hạt rang / trái cây sấy",
                ("DRIED_FRUIT", "ROASTED_NUTS_SEEDS"),
                ("xoai say", "cha la", "tao do kho", "hat macca", "hat de cuoi", "hat dieu"),
                ("hat sen nuoc duong", "dau phong lac nhan song"),
            ),
        ),
    ),
    _BundleRecipe(
        bundle_code="BUA_SANG_NHANH_GON",
        title="Bữa Sáng Nhanh Gọn Cho Ngày Bận Rộn",
        subtitle="Đủ năng lượng chỉ trong 5 phút với phở/mì cao cấp, xúc xích tiệt trùng, trứng sạch và sữa tươi.",
        tag_vi="Nhanh gọn 5 phút",
        group_code="BREAKFAST_DRINK",
        accent_tone="amber",
        slots=(
            _BundleSlotSpec("Mì / Phở ăn liền", ("INSTANT_NOODLE",), ("pho bo", "bun gio heo", "mi khoai tay", "omachi", "mi hao hao", "chao")),
            _BundleSlotSpec("Xúc xích ăn liền", ("SAUSAGE_COLD_CUT",), ("xuc xich tiet trung", "ponnie", "vissan", "xuc xich"), ("ba roi", "lap xuong", "cha lua")),
            _BundleSlotSpec("Trứng gà tươi", ("FRESH_EGG",), ("trung ga",)),
            _BundleSlotSpec("Sữa tươi tiệt trùng", ("MILK_DRINK",), ("sua tuoi tiet trung", "th true milk", "vinamilk"), ("ensure", "sua bot", "sua dau nanh", "trai cay")),
        ),
    ),
    # =========================================================================
    # 3. PERSONAL_CARE — Chăm sóc Cá nhân
    # =========================================================================
    _BundleRecipe(
        bundle_code="CHAM_SOC_RANG_MIENG",
        title="Trọn Bộ Chăm Sóc Răng Miệng Chuẩn Nha Khoa",
        subtitle="Đủ 4 bước chuẩn nha khoa: chải răng sạch sâu, làm sạch kẽ răng và súc miệng thơm mát dài lâu.",
        tag_vi="Chu trình mỗi ngày",
        group_code="PERSONAL_CARE",
        accent_tone="teal",
        slots=(
            _BundleSlotSpec("Kem đánh răng", ("TOOTHPASTE",), ("kem danh rang",)),
            _BundleSlotSpec("Bàn chải lông mềm", ("TOOTHBRUSH", "ELECTRIC_TOOTHBRUSH"), ("ban chai danh rang", "curaprox")),
            _BundleSlotSpec("Nước súc miệng", ("MOUTHWASH",), ("nuoc suc mieng",)),
            _BundleSlotSpec("Chỉ nha khoa", ("DENTAL_FLOSS",), ("chi nha khoa", "tam chi")),
        ),
    ),
    _BundleRecipe(
        bundle_code="GOI_XA_U_TOC_MUOT",
        title="Bộ Gội – Xả – Ủ Phục Hồi Tóc Mượt Chuẩn Salon",
        subtitle="Làm sạch da đầu, khóa ẩm mềm mượt, ủ dưỡng chuyên sâu và gỡ rối nhẹ nhàng cho mái tóc bồng bềnh.",
        tag_vi="Chăm sóc tóc chuẩn salon",
        group_code="PERSONAL_CARE",
        accent_tone="emerald",
        slots=(
            _BundleSlotSpec("Dầu gội chính", ("SHAMPOO",), ("dove", "pantene", "sunsilk", "nguyen xuan")),
            _BundleSlotSpec("Dầu xả khóa ẩm", ("CONDITIONER",), ("dove", "pantene", "sunsilk", "nguyen xuan")),
            _BundleSlotSpec("Kem ủ dưỡng sâu", ("HAIR_TREATMENT",), ("kem u toc", "mat na u")),
            _BundleSlotSpec("Lược gỡ rối", ("HAIR_BRUSH", "BATH_TOWEL", "BODY_WASH"), ("luoc go roi", "khan tam")),
        ),
    ),
    _BundleRecipe(
        bundle_code="DUONG_DA_SANG_MIN",
        title="Chu Trình Làm Sạch & Dưỡng Ẩm Da Sáng Mịn",
        subtitle="Làm sạch kép dịu nhẹ với nước tẩy trang, sữa rửa mặt, cân bằng ẩm và khóa ẩm mịn màng mỗi ngày.",
        tag_vi="Chăm sóc da dịu nhẹ",
        group_code="PERSONAL_CARE",
        accent_tone="teal",
        slots=(
            _BundleSlotSpec("Tẩy trang / bông tẩy trang", ("MAKEUP_REMOVER", "COTTON_PAD"), ("nuoc tay trang", "garnier", "bong tay trang")),
            _BundleSlotSpec("Sữa rửa mặt dịu nhẹ", ("FACIAL_CLEANSER",), ("sua rua mat", "cetaphil", "senka")),
            _BundleSlotSpec("Nước hoa hồng / sữa tắm", ("FACIAL_TONER", "BODY_WASH"), ("nuoc hoa hong", "klairs", "sua tam duong am", "dove"), ("xa phong cuc",)),
            _BundleSlotSpec("Dưỡng ẩm / dưỡng thể", ("MOISTURIZER", "SUNSCREEN"), ("kem duong am", "cerave", "sua duong the", "vaseline", "chong nang")),
        ),
    ),
    # =========================================================================
    # 4. HOME_CARE — Nhà cửa & Bếp sạch
    # =========================================================================
    _BundleRecipe(
        bundle_code="GIAT_XA_THOM_LAU",
        title="Bộ Giặt Xả Quần Áo Sạch Sâu & Thơm Lâu",
        subtitle="Giặt sạch vết bẩn cứng đầu, lưu hương mềm mại trên từng sợi vải và giữ tủ đồ luôn khô thoáng.",
        tag_vi="Quần áo ngát hương",
        group_code="HOME_CARE",
        accent_tone="emerald",
        slots=(
            _BundleSlotSpec("Nước giặt chuyên sâu", ("LAUNDRY_DETERGENT",), ("nuoc giat",), ("vien giat", "bot giat")),
            _BundleSlotSpec("Nước xả lưu hương", ("FABRIC_SOFTENER",), ("nuoc xa vai", "comfort", "downy", "hygiene")),
            _BundleSlotSpec("Chăm sóc tủ đồ", ("CLOSET_CARE", "LAUNDRY_DETERGENT"), ("tui thom", "hop hut am", "vien giat")),
            _BundleSlotSpec("Phụ kiện phơi đồ", ("LAUNDRY_ACCESSORY",), ("moc treo", "kep phoi")),
        ),
    ),
    _BundleRecipe(
        bundle_code="GIAN_BEP_SACH_BONG",
        title="Trọn Bộ Gian Bếp Sạch Bóng Tinh Tươm",
        subtitle="Giữ gian bếp luôn gọn sạch không dầu mỡ với nước rửa chén, miếng rửa, túi rác và nước lau bếp.",
        tag_vi="Bếp sạch tinh tươm",
        group_code="HOME_CARE",
        accent_tone="teal",
        slots=(
            _BundleSlotSpec("Nước rửa chén dịu nhẹ", ("DISHWASH",), ("nuoc rua chen", "sunlight", "my hao")),
            _BundleSlotSpec("Miếng rửa chén / khăn lau", ("DISHWASH_TOOL",), ("mieng rua chen", "khan lau", "co rua bat", "gang tay")),
            _BundleSlotSpec(
                "Túi đựng rác sinh hoạt",
                ("HOME_CLEANING",),
                ("tui dung rac",),
                ("lau san", "lau kinh", "bon cau", "thong cong", "xit phong", "tay da nang"),
                require_prefer_match=True,
            ),
            _BundleSlotSpec(
                "Nước lau bếp / giấy bếp",
                ("HOME_CLEANING", "PAPER_TISSUE"),
                ("tay da nang nha bep", "cif", "giay lau bep"),
                ("lau san", "lau kinh", "bon cau", "thong cong", "xit phong", "tui dung rac", "giay ve sinh"),
                require_prefer_match=True,
            ),
        ),
    ),
    _BundleRecipe(
        bundle_code="NHA_TAM_SAN_NHA_SACH_KHUAN",
        title="Bộ Chăm Sóc Nhà Tắm & Sàn Nhà Sạch Khuẩn",
        subtitle="Sàn nhà sáng bóng, phòng tắm sạch khuẩn và hương thơm dịu nhẹ cho không gian sống thư thái.",
        tag_vi="Nhà sạch thơm mát",
        group_code="HOME_CARE",
        accent_tone="emerald",
        slots=(
            _BundleSlotSpec(
                "Nước lau sàn ngát hương",
                ("HOME_CLEANING",),
                ("nuoc lau san", "sunlight"),
                ("tui dung rac", "lau kinh", "bon cau", "thong cong", "xit phong", "nha bep", "cif"),
                require_prefer_match=True,
            ),
            _BundleSlotSpec(
                "Tẩy rửa nhà tắm",
                ("HOME_CLEANING",),
                ("vien treo bon cau", "tay bon cau", "vim"),
                ("lau san", "tui dung rac", "xit phong", "nha bep", "thong cong"),
                require_prefer_match=True,
            ),
            _BundleSlotSpec(
                "Giấy vệ sinh lốc lớn",
                ("PAPER_TISSUE",),
                ("giay ve sinh", "pulppy", "bless you"),
                ("giay lau bep", "khan giay"),
                require_prefer_match=True,
            ),
            _BundleSlotSpec(
                "Xịt thơm phòng",
                ("HOME_CLEANING",),
                ("xit phong", "glade"),
                ("lau san", "tui dung rac", "bon cau", "thong cong", "nha bep", "lau kinh"),
                require_prefer_match=True,
            ),
        ),
    ),
    # =========================================================================
    # 5. FAMILY_BABY_PET — Gia đình & Bé yêu
    # =========================================================================
    _BundleRecipe(
        bundle_code="CHAM_SOC_BE_SO_SINH",
        title="Bộ Chăm Sóc Bé Yêu Toàn Diện An Tâm",
        subtitle="Dịu nhẹ an toàn cho làn da nhạy cảm của bé từ tắm gội toàn thân, khăn ướt tới giặt xả riêng.",
        tag_vi="Mẹ & Bé an tâm",
        group_code="FAMILY_BABY_PET",
        accent_tone="teal",
        slots=(
            _BundleSlotSpec("Tắm gội toàn thân bé", ("BABY_BATH",), ("tam goi", "top to toe", "lactacyd")),
            _BundleSlotSpec("Khăn ướt tinh khiết", ("BABY_WIPES",), ("khan uot", "khan giay uot")),
            _BundleSlotSpec("Bảo vệ da bé", ("BABY_SKIN_CARE",), ("chong ham", "bepanthen", "phan rom")),
            _BundleSlotSpec("Giặt xả quần áo bé", ("BABY_LAUNDRY",), ("d nee", "nuoc giat xa")),
        ),
    ),
    _BundleRecipe(
        bundle_code="CHAM_SOC_THU_CUNG",
        title="Bộ Chăm Sóc Thú Cưng Cưng Chiều",
        subtitle="Đủ thức ăn hạt giàu dinh dưỡng, pate thưởng, cát vệ sinh khử mùi và sữa tắm dưỡng lông cho thú cưng.",
        tag_vi="Chăm sóc thú cưng",
        group_code="FAMILY_BABY_PET",
        accent_tone="amber",
        slots=(
            _BundleSlotSpec("Thức ăn hạt chính", ("PET_DRY_FOOD",), ("thuc an hat cho meo", "whiskas", "me o", "thuc an hat")),
            _BundleSlotSpec("Pate / Súp thưởng", ("PET_WET_TREAT",), ("pate cho meo", "sup thuong", "xuong gam")),
            _BundleSlotSpec("Cát vệ sinh khử mùi", ("CAT_LITTER",), ("cat ve sinh",)),
            _BundleSlotSpec("Sữa tắm / phụ kiện", ("PET_SHAMPOO", "PET_ACCESSORY"), ("sua tam", "xeng xuc cat")),
        ),
    ),
)


def _candidate_score(
    card: PublicProductCard,
    *,
    norm_name: str,
    slot: _BundleSlotSpec,
) -> tuple[int, int, int, int, int, int]:
    """Higher tuple is better: no required variant, verified photo, phrase match, non-combo base SKU, promo, stock."""
    no_variant_rank = 0 if card.has_variants else 1
    photo_rank = 1 if card.photo_status == "OK" and bool(card.primary_image_url) else 0
    phrase_rank = 1 if (slot.prefer_phrases and any(_phrase_in_norm(norm_name, p) for p in slot.prefer_phrases)) else 0
    base_rank = 1 if "-V" not in card.sku and "combo" not in norm_name else 0
    stock_rank = min(card.branch_sellable_qty if card.branch_sellable_qty is not None else card.total_sellable_qty, 50)
    return (no_variant_rank, photo_rank, phrase_rank, base_rank, 1 if (card.promo_discount_pct or 0) > 0 else 0, stock_rank)


def list_shoppable_bundles(
    session: Session,
    *,
    settings: Settings,
    location_id: str | None = None,
) -> PublicBundlesResponse:
    ns = resolve_sales_source_profile(settings).source_namespace
    loc_key = (location_id or "").strip() or None
    cache_key = (ns, "bundles_v3", loc_key or "ALL")
    cached = BUNDLE_CACHE.get(cache_key)
    if cached is not None:
        return cached

    entries, resolved_loc_id = _load_published_catalog_cards(
        session,
        source_namespace=ns,
        location_id=loc_key,
    )
    has_selected_loc = resolved_loc_id is not None

    # Filter strictly to sellable, priced products and hydrate primary photos in one batch
    eligible_entries = [
        entry
        for entry in entries
        if entry[0].selling_price_vnd > 0
        and _is_card_in_stock(entry[0], has_selected_location=has_selected_loc)
    ]
    hydrated_cards = (
        _hydrate_slice_photos(session, ns=ns, sliced_entries=eligible_entries)
        if eligible_entries
        else []
    )
    pool: list[tuple[PublicProductCard, int, str, str]] = []
    for entry, card in zip(eligible_entries, hydrated_cards, strict=True):
        pid = entry[4]
        st, _grp = classify_product_sub_type(card.product_name, card.category)
        pool.append((card, pid, st, normalize_vi(card.product_name)))

    by_subtype: dict[str, list[tuple[PublicProductCard, str]]] = {}
    for card, _pid, st, norm_name in pool:
        by_subtype.setdefault(st, []).append((card, norm_name))

    bundles: list[PublicShoppableBundle] = []
    for recipe in _BUNDLE_RECIPES:
        picked_items: list[PublicBundleItem] = []
        used_base_skus: set[str] = set()
        for slot in recipe.slots:
            candidates: list[tuple[tuple[int, int, int, int, int, int], PublicProductCard]] = []
            for st_idx, st in enumerate(slot.sub_types):
                for card, norm_name in by_subtype.get(st, []):
                    b_sku = base_sku_of(card.sku)
                    if b_sku in used_base_skus:
                        continue
                    if slot.exclude_phrases and any(_phrase_in_norm(norm_name, ex) for ex in slot.exclude_phrases):
                        continue
                    if slot.require_prefer_match and slot.prefer_phrases:
                        if not any(_phrase_in_norm(norm_name, p) for p in slot.prefer_phrases):
                            continue
                    sc = _candidate_score(card, norm_name=norm_name, slot=slot)
                    # Favor earlier sub_types in the slot fallback list after no_variant/photo/phrase checks
                    candidates.append(((sc[0], sc[1], sc[2], -st_idx, sc[3], sc[4]), card))
            if not candidates:
                continue
            candidates.sort(key=lambda x: (x[0], -x[1].selling_price_vnd), reverse=True)
            best_card = candidates[0][1]
            used_base_skus.add(base_sku_of(best_card.sku))
            picked_items.append(
                PublicBundleItem(
                    card=best_card,
                    default_qty=slot.default_qty,
                    role_label_vi=slot.role_label_vi,
                )
            )
        # Only display bundles with >= 3 live available items
        if len(picked_items) < 3:
            continue
        total_price = sum(it.card.selling_price_vnd * it.default_qty for it in picked_items)
        original_total = sum(
            (it.card.original_price_vnd or it.card.selling_price_vnd) * it.default_qty
            for it in picked_items
        )
        savings = max(0, original_total - total_price)
        bundles.append(
            PublicShoppableBundle(
                bundle_code=recipe.bundle_code,
                title=recipe.title,
                subtitle=recipe.subtitle,
                tag_vi=recipe.tag_vi,
                group_code=recipe.group_code,
                group_label_vi=BUNDLE_GROUP_LABELS_VI[recipe.group_code],
                accent_tone=recipe.accent_tone,
                items=picked_items,
                total_price_vnd=total_price,
                original_total_vnd=original_total,
                savings_vnd=savings,
            )
        )

    resp = PublicBundlesResponse(location_id=resolved_loc_id, bundles=bundles)
    BUNDLE_CACHE.set(cache_key, resp)
    return resp
