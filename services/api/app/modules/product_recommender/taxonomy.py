"""Deterministic Vietnamese Retail Product Sub-Type Taxonomy & Need-State Complementary Graph.

Maps every retail product (both base products and pack-size variants) into a fine-grained functional
`sub_type` (~52 groups) so Storefront Cross-Sell ("Thường mua kèm") and Similar ("Sản phẩm tương tự")
recommendations understand real shopping intent even for newly added cold-start products:
- Kem đánh răng -> Bàn chải / Bàn chải điện / Nước súc miệng / Chỉ nha khoa (Cross-Sell) + Kem đánh răng khác (Similar)
- Dầu gội -> Dầu xả / Kem ủ tóc / Lược gỡ rối / Máy sấy tóc / Sữa tắm / Khăn tắm (Cross-Sell) + Dầu gội khác (Similar)
- Mì Ý -> Xốt Pesto / Xốt cà chua / Dầu ô liu / Phô mai (Cross-Sell) + Mì Ý khác (Similar)
- Safety guardrails strictly forbid alcohol (18+) cross-sell on Mother & Baby / kids items.
"""

from __future__ import annotations

from dataclasses import dataclass
import re
import unicodedata


def _norm(text: str | None) -> str:
    if not text:
        return ""
    s = unicodedata.normalize("NFD", text.replace("đ", "d").replace("Đ", "D"))
    s = "".join(ch for ch in s if unicodedata.category(ch) != "Mn")
    s = re.sub(r"[^a-z0-9]+", " ", s.lower()).strip()
    return s


@dataclass(frozen=True)
class ComplementaryLink:
    target_sub_type: str
    weight: float          # 0.35 .. 1.00 strength of functional pairing
    reason_vi: str         # Natural, crisp Vietnamese shopper reason (never technical jargon)


def _phrase_matches(norm_text: str, phrase: str) -> bool:
    """Match phrase strictly on word boundaries so e.g. 'dau xa' never matches 'dau xanh' and 'u toc' never matches 'sieu toc'."""
    p = phrase.strip()
    if not p:
        return False
    return f" {p} " in f" {norm_text} "


# Ordered classification rules: first match wins. Highly specific multi-word intents come FIRST.
# Each entry: (sub_type, display_group_vi, required_any_phrases, optional_category_hints)
_SUBTYPE_RULES: tuple[tuple[str, str, tuple[str, ...], tuple[str, ...]], ...] = (
    # --- 1. Oral Care (Chăm sóc răng miệng) ---
    ("ELECTRIC_TOOTHBRUSH", "Chăm sóc răng miệng", ("ban chai dien", "ban chai danh rang dien"), ()),
    ("TOOTHBRUSH", "Chăm sóc răng miệng", ("ban chai danh rang", "curaprox"), ()),
    ("TOOTHPASTE", "Chăm sóc răng miệng", ("kem danh rang",), ()),
    ("MOUTHWASH", "Chăm sóc răng miệng", ("nuoc suc mieng", "listerine", "colgate plax"), ()),
    ("DENTAL_FLOSS", "Chăm sóc răng miệng", ("chi nha khoa", "tam chi nha khoa"), ()),

    # --- 2. Hair & Bath Care (Chăm sóc tóc & cơ thể) ---
    ("PET_SHAMPOO", "Chăm sóc thú cưng", ("sua tam cho cho", "cho cho meo", "sos pet"), ("thu cung",)),
    ("BABY_BATH", "Chăm sóc bé", ("tam goi toan than", "tam goi tre em", "lactacyd baby", "top to toe"), ("me va be",)),
    ("HAIR_TREATMENT", "Chăm sóc tóc", ("kem u toc", "mat na u toc", "tinh dau duong toc", "dau duong toc"), ()),
    ("CONDITIONER", "Chăm sóc tóc", ("dau xa",), ()),
    ("SHAMPOO", "Chăm sóc tóc", ("dau goi",), ()),
    ("HAIR_BRUSH", "Chăm sóc tóc", ("luoc go roi", "wet brush"), ()),
    ("HAIR_DRYER", "Chăm sóc tóc", ("may say toc",), ()),
    ("BODY_WASH", "Chăm sóc cơ thể", ("sua tam", "xa phong cuc"), ()),
    ("BATH_TOWEL", "Đồ phòng tắm", ("khan tam",), ()),
    ("HAND_WASH", "Vệ sinh tay", ("rua tay",), ()),

    # --- 3. Men's Shaving & Personal Grooming ---
    ("SHAVING_FOAM", "Cạo râu nam giới", ("bot cao rau", "kem cao rau"), ()),
    ("SHAVING_RAZOR", "Cạo râu nam giới", ("dao cao rau",), ()),
    ("DEODORANT", "Chăm sóc cá nhân", ("lan khu mui", "xit khu mui"), ()),
    ("FEMININE_CARE", "Chăm sóc cá nhân", ("bang ve sinh",), ()),

    # --- 4. Facial Skincare (Chăm sóc da mặt) ---
    ("FACIAL_CLEANSER", "Chăm sóc da mặt", ("sua rua mat", "cetaphil"), ()),
    ("MAKEUP_REMOVER", "Chăm sóc da mặt", ("nuoc tay trang", "micellar"), ()),
    ("COTTON_PAD", "Chăm sóc da mặt", ("bong tay trang", "tam bong"), ()),
    ("FACIAL_TONER", "Chăm sóc da mặt", ("nuoc hoa hong", "klairs", "toner"), ()),
    ("SUNSCREEN", "Chăm sóc da mặt", ("chong nang", "anessa", "skin aqua"), ()),
    ("MOISTURIZER", "Chăm sóc da", ("kem duong am", "sua duong the", "cerave", "vaseline"), ()),
    ("LIP_BALM", "Chăm sóc môi", ("son duong", "lipice"), ()),
    ("FACE_TOWEL", "Chăm sóc da mặt", ("khan mat nen",), ()),

    # --- 5. Mother & Baby (Mẹ và Bé) — wipes & skin care MUST precede diaper brand names ---
    ("BABY_WIPES", "Vệ sinh cho bé", ("khan uot", "khan giay uot"), ()),
    ("BABY_SKIN_CARE", "Chăm sóc da bé", ("chong ham", "phan rom", "bepanthen"), ()),
    ("BABY_BOTTLE_CUP", "Đồ dùng ăn uống bé", ("binh sua", "binh tap uong"), ()),
    ("BABY_LAUNDRY", "Giặt xả cho bé", ("nuoc giat xa quan ao em be", "d nee"), ()),
    ("BABY_SNACK", "Ăn dặm cho bé", ("banh an dam", "gerber"), ()),
    ("BABY_DIAPER", "Tã bỉm cho bé", ("ta quan", "ta dan", "bim quan", "bim dan"), ("me va be",)),
    ("BABY_MILK", "Dinh dưỡng cho bé", ("sua bot", "growplus", "pediasure", "friso", "dielac", "optipro", "abbott grow"), ("me va be",)),

    # --- 6. Laundry & Dishwashing & Home Cleaning ---
    ("LAUNDRY_DETERGENT", "Giặt giũ quần áo", ("bot giat", "nuoc giat", "vien giat"), ()),
    ("FABRIC_SOFTENER", "Giặt giũ quần áo", ("nuoc xa vai",), ()),
    ("CLOSET_CARE", "Chăm sóc tủ đồ", ("hop hut am", "tui thom"), ()),
    ("LAUNDRY_ACCESSORY", "Phụ kiện giặt phơi", ("kep phoi", "moc treo quan ao"), ()),
    ("DISHWASH", "Rửa chén bát", ("nuoc rua chen",), ()),
    ("DISHWASH_TOOL", "Dụng cụ rửa chén", ("mieng rua chen", "co rua bat", "gang tay cao su", "khan lau bep", "khan lau da nang"), ()),
    ("PAPER_TISSUE", "Giấy gia dụng", ("giay ve sinh", "khan giay", "giay lau bep"), ()),
    ("HOME_CLEANING", "Vệ sinh nhà cửa", ("nuoc lau san", "nuoc lau kinh", "tay da nang", "tay bon cau", "vien treo bon cau", "bot thong cong", "xit phong", "diet con trung", "tui dung rac", "choi quet"), ()),

    # --- 7. Pet Care & Stationery (accessories BEFORE litter so "Xẻng xúc cát vệ sinh" is PET_ACCESSORY) ---
    ("PET_ACCESSORY", "Phụ kiện thú cưng", ("xeng xuc cat", "bat an doi cho meo"), ()),
    ("PET_DRY_FOOD", "Thức ăn thú cưng", ("thuc an hat cho cho", "thuc an hat cho meo"), ()),
    ("PET_WET_TREAT", "Đồ ăn vặt thú cưng", ("pate cho meo", "sup thuong cho meo", "xuong gam sach rang"), ()),
    ("CAT_LITTER", "Vệ sinh thú cưng", ("cat ve sinh",), ()),
    ("STATIONERY_STUDY", "Học tập & Văn phòng", ("vo ke ngang", "vo hoc sinh", "so tay", "but bi", "but da quang", "but long dau", "giay in a4", "may tinh bo tui", "den ban hoc", "bang keo"), ()),

    # --- 8. Italian Pasta & Sauces ---
    ("PASTA_SAUCE", "Xốt nấu mì Ý", ("xot pesto", "sot ca chua pasta", "sot ca chua nau mi y"), ()),
    ("PASTA_DRY", "Mì Ý & Nui", ("mi y soi dai", "mi y no", "spaghetti", "farfalle", "nui ong"), ()),
    ("OLIVE_OIL", "Dầu ăn cao cấp", ("dau o liu", "olive oil"), ()),

    # --- 9. Instant Noodles & Quick Meal Toppings ---
    ("INSTANT_NOODLE", "Mì & Thực phẩm ăn liền", ("mi an lien", "mi khoai tay", "mi hao hao", "mi ly", "mi to", "mi xao", "mi cay", "mi tuong den", "mi cung dinh", "mi udon", "mi omachi", "mi siukay", "mi koreno", "mi y xot bo bam", "pho bo an lien", "pho ga an lien", "pho bo ha noi", "bun gio heo", "bun bo hue", "hu tieu", "mien suon", "mien an lien", "banh da cua", "chao thit bam", "chao ly"), ("mi va thuc pham an lien",)),
    ("NOODLE_COOKWARE", "Dụng cụ nấu bếp", ("noi nau mi", "chao chong dinh", "keo nha bep", "bo thot", "dua tre", "muong canh", "ro nhua", "hop com", "hop nhua", "hop thuy tinh", "mang boc", "giay nen", "giay bac", "khay lam da"), ()),
    ("SAUSAGE_COLD_CUT", "Thịt nguội & Xúc xích", ("xuc xich", "cha lua", "ba roi xong khoi", "lap xuong"), ()),
    ("FRESH_EGG", "Thực phẩm tươi sạch", ("trung ga",), ()),
    ("FRESH_MUSHROOM", "Nấm & Rau tươi", ("nam kim cham", "nam dui ga"), ()),
    ("FRESH_SALAD_VEG", "Rau củ salad tươi", ("xa lach", "ca chua bi"), ()),
    ("FRESH_FRUIT", "Trái cây tươi", ("tao do envy", "kiwi vang", "bo sap tuoi", "nho xanh khong hat"), ()),
    ("FRESH_TOFU", "Thực phẩm sơ chế tươi", ("dau phu non",), ()),
    ("PICKLED_SIDE", "Đồ ăn kèm muối chua", ("kim chi", "cu cai vang", "dua chuot bao tu", "mang chua", "o liu den"), ()),
    ("FROZEN_HOTPOT_FRY", "Đồ đông lạnh & Thả lẩu", ("cha gio", "ha cao", "bo vien", "ca vien", "tom vien", "sui cao", "mandu", "ga ran", "dui ga chien", "khoai tay chien", "cha ca thac lac"), ()),
    ("ICE_CREAM", "Kem lạnh", ("kem oc que", "kem hop", "kem que"), ()),

    # --- 10. Breakfast, Bakery, Spreads, Dairy & Cereal (MILK_DRINK before CEREAL so "Sữa yến mạch" -> MILK_DRINK) ---
    ("BREAD_PASTRY", "Bánh mì & Bánh tươi", ("banh mi", "banh bao", "banh bong lan", "banh flan", "custas", "chocopie"), ()),
    ("SPREAD_CHEESE_BUTTER", "Bơ, Mứt & Phô mai", ("bo dau phong", "mut dau tay", "mut deo", "bo lat", "pho mai", "kem tuoi nau an"), ()),
    ("YOGURT_PROBIOTIC", "Sữa chua & Men sống", ("sua chua", "vang sua", "yakult", "betagen", "probi"), ()),
    ("CONDENSED_MILK", "Sữa đặc & Pha chế", ("sua dac", "coffee mate"), ()),
    ("MILK_DRINK", "Sữa uống hằng ngày", ("sua tuoi", "sua dau nanh", "sua hat", "sua hanh nhan", "sua yen mach", "sua lua mach", "milo", "sua trai cay", "ensure gold"), ()),
    ("CEREAL_GRANOLA", "Ngũ cốc & Ăn sáng", ("granola", "yen mach", "ngu coc", "hat chia", "diem mach"), ()),
    ("SNACK_BISCUIT", "Bánh kẹo & Ăn vặt", ("keo ngam",), ()),
    ("HONEY", "Mật ong & Dinh dưỡng", ("mat ong",), ()),

    # --- 11. Nuts, Dried Fruit & Regional Specialties ---
    ("ROASTED_NUTS_SEEDS", "Hạt dinh dưỡng", ("hanh nhan", "hat macca", "hat de cuoi", "hat oc cho", "hat dieu", "hat bi xanh", "hat huong duong", "hat dinh duong", "hat sen", "dau phong lac"), ()),
    ("DRIED_FRUIT", "Trái cây sấy", ("xoai say", "mit say", "chanh day say", "cha la kho", "nho kho", "tao do kho", "ky tu kho"), ()),
    ("VIET_SPECIALTY_SWEET", "Đặc sản quà biếu ngọt", ("banh pia", "keo dua", "me xung", "banh dau xanh", "o mai", "banh com"), ()),
    ("VIET_SPECIALTY_SAVORY", "Đặc sản ăn vặt mặn", ("trau gac bep", "muc rim me", "nem chua", "banh trang phoi suong", "kho ga", "com chay", "muc kho", "cha bong"), ()),

    # --- 12. Alcohol & Party Drinks (18+ guarded) ---
    ("ALCOHOL_PARTY", "Bia & Đồ uống tiệc", ("bia ", "strongbow", "soju", "chill cocktail"), ("bia do uong tiec",)),

    # --- 13. Tea, Coffee, Syrup & Drinkware ---
    ("TEA_BREWING", "Trà pha thưởng thức", ("tra o long", "tra hoa nhai", "tra hoa cuc", "tra atiso", "tra sen", "tra xanh thai nguyen", "tra moc cau", "tra ba tuoc", "dilmah", "lipton", "tra tui loc", "tra gung", "tra dao hoa tan", "tra chanh sa", "matcha", "tra sua tran chau"), ("tra va ca phe",)),
    ("COFFEE", "Cà phê", ("ca phe", "bot ca cao"), ()),
    ("SYRUP_MIXER", "Siro pha chế", ("siro pha che",), ()),
    ("DRINKWARE_APPLIANCE", "Đồ uống & Gia dụng nước", ("am dun nuoc", "binh loc nuoc", "binh giu nhiet", "binh nuoc the thao"), ()),

    # --- 14. Rice, Cooking Staples, Dry Foods & Canned ---
    ("RICE", "Gạo hằng ngày", ("gao trang", "gao thom", "gao lut", "gao nep", "gao st25", "gao nhat"), ()),
    ("COOKING_OIL", "Dầu ăn nấu nướng", ("dau dau nanh", "dau an", "dau me"), ()),
    ("FISH_SOY_SAUCE", "Nước mắm & Nước tương", ("nuoc mam", "nuoc tuong"), ()),
    ("DIPPING_SAUCE", "Xốt chấm & Tương", ("tuong ot", "tuong ca", "tuong den", "tuong cham", "sa te", "gochujang", "mayonnaise", "xot me rang", "mu tat", "muoi ot xanh", "mam tom", "mam ruoc", "xot chua ngot", "xot me chua ngot"), ()),
    ("COOKING_SAUCE_BASE", "Gia vị nấu & Lẩu", ("lau thai", "lau kim chi", "gia vi hoan chinh", "xot uop", "xot tieu den", "xot teriyaki", "vien ca ri", "bo kho", "dau hao", "giam gao", "gia vi nau pho", "gia vi nau bun"), ()),
    ("BASIC_SEASONING", "Gia vị thiết yếu", ("hat nem", "bot ngot", "muoi i ot", "muoi tom", "duong tinh luyen", "duong phen", "duong nau", "tieu den", "bot canh", "ngu vi huong", "bot nghe", "toi phi", "hanh phi"), ()),
    ("DRY_NOODLE_PANTRY", "Thực phẩm khô nấu ăn", ("bun kho", "bun gao lut", "pho kho", "mien dong", "mi trung", "banh da nem", "banh trang", "moc nhi", "nam huong", "nam dong co", "tom kho", "rong bien", "dau hu ky", "bot mi", "bot nang", "bot chien gion", "bot banh xeo", "dau xanh", "dau do", "dau den", "me trang", "me den"), ()),
    ("CANNED_PROTEIN", "Thực phẩm đóng hộp", ("ca nuc", "ca moi", "ca thu", "ca ngu", "thit heo xay", "spam", "pate", "thit bo ham", "thit heo ham", "bo kho dong hop", "dau trang", "ngo ngot", "nam rom", "sup kem nam", "trai cay nhiet doi", "dau ha lan", "chao bat bao", "hat sen nuoc duong", "vai thieu", "dao ngam"), ("do hop",)),

    # --- 15. Beverages, Snacks & Health ---
    ("RTD_BEVERAGE", "Đồ uống giải khát", ("kombucha", "nuoc ep", "nuoc dua", "nuoc ngot", "coca cola", "pepsi", "7up", "sprite", "fanta", "sting", "red bull", "number 1", "pocari", "revive", "aquafina", "lavie", "vinh hao", "tra xanh khong do", "tra chanh c2", "tra thao moc", "tra bi dao", "nha dam", "tea plus", "tra o long tea"), ("do uong",)),
    ("SNACK_BISCUIT", "Bánh kẹo & Ăn vặt", ("banh quy", "banh gao", "banh xop", "banh que", "banh phong tom", "snack", "pringles", "oreo", "kitkat", "keo ", "so co la", "pocky"), ("banh keo",)),
    ("HEALTH_WELLNESS", "Chăm sóc sức khỏe", ("yen sao", "nuoc cot ga", "hong sam", "dong trung", "omega 3", "berocca", "salonpas", "dau gio", "siro ho", "nhiet ke", "khau trang", "bang dan ca nhan", "nuoc muoi sinh ly", "bot san day"), ("suc khoe",)),
    ("HOME_ELECTRICAL", "Gia dụng điện nhỏ", ("pin tieu", "bong den", "o cam dien", "bat lua", "day du"), ()),
)

# Directed complementary graph: anchor sub_type -> ordered list of complementary sub_types with strength + Vietnamese reason
COMPLEMENTARY_NEED_GRAPH: dict[str, tuple[ComplementaryLink, ...]] = {
    # Oral care
    "TOOTHPASTE": (
        ComplementaryLink("TOOTHBRUSH", 1.00, "Dùng trọn bộ chăm sóc răng miệng"),
        ComplementaryLink("ELECTRIC_TOOTHBRUSH", 0.94, "Nâng cấp trải nghiệm chải răng sạch sâu"),
        ComplementaryLink("MOUTHWASH", 0.96, "Súc miệng thơm mát sau khi đánh răng"),
        ComplementaryLink("DENTAL_FLOSS", 0.90, "Làm sạch kẽ răng toàn diện"),
    ),
    "TOOTHBRUSH": (
        ComplementaryLink("TOOTHPASTE", 1.00, "Kết hợp kem đánh răng chuẩn bộ"),
        ComplementaryLink("MOUTHWASH", 0.94, "Chăm sóc răng miệng toàn diện"),
        ComplementaryLink("DENTAL_FLOSS", 0.90, "Làm sạch kẽ răng đi kèm"),
    ),
    "ELECTRIC_TOOTHBRUSH": (
        ComplementaryLink("TOOTHPASTE", 1.00, "Kem đánh răng đi kèm bàn chải điện"),
        ComplementaryLink("MOUTHWASH", 0.95, "Hoàn thiện chu trình răng miệng"),
        ComplementaryLink("DENTAL_FLOSS", 0.90, "Làm sạch sâu kẽ răng"),
    ),
    "MOUTHWASH": (
        ComplementaryLink("TOOTHPASTE", 0.98, "Dùng cùng kem đánh răng hằng ngày"),
        ComplementaryLink("TOOTHBRUSH", 0.94, "Kết hợp bàn chải sạch mảng bám"),
        ComplementaryLink("DENTAL_FLOSS", 0.92, "Bộ đôi làm sạch kẽ răng & khoang miệng"),
        ComplementaryLink("ELECTRIC_TOOTHBRUSH", 0.86, "Chăm sóc răng miệng chuẩn nha khoa"),
    ),
    "DENTAL_FLOSS": (
        ComplementaryLink("TOOTHPASTE", 0.96, "Bộ chăm sóc răng miệng hằng ngày"),
        ComplementaryLink("MOUTHWASH", 0.95, "Súc miệng sạch khuẩn sau dùng chỉ"),
        ComplementaryLink("TOOTHBRUSH", 0.92, "Bàn chải đi kèm bảo vệ nướu"),
    ),

    # Hair & Bath care
    "SHAMPOO": (
        ComplementaryLink("CONDITIONER", 1.00, "Cặp đôi gội – xả mượt tóc hoàn hảo"),
        ComplementaryLink("HAIR_TREATMENT", 0.94, "Ủ dưỡng tóc mềm mượt chuyên sâu"),
        ComplementaryLink("HAIR_BRUSH", 0.88, "Lược gỡ rối nhẹ nhàng sau khi gội"),
        ComplementaryLink("BODY_WASH", 0.86, "Sữa tắm mua kèm cho phòng tắm"),
        ComplementaryLink("HAIR_DRYER", 0.82, "Sấy khô nhanh bảo vệ tóc"),
        ComplementaryLink("BATH_TOWEL", 0.78, "Khăn tắm mềm mại dùng kèm"),
    ),
    "CONDITIONER": (
        ComplementaryLink("SHAMPOO", 1.00, "Dầu gội đồng bộ cho mái tóc khỏe"),
        ComplementaryLink("HAIR_TREATMENT", 0.92, "Dưỡng phục hồi tóc chuyên sâu"),
        ComplementaryLink("HAIR_BRUSH", 0.88, "Chải gỡ rối mượt tóc"),
        ComplementaryLink("HAIR_DRYER", 0.82, "Sấy tóc gọn nhẹ sau khi xả"),
        ComplementaryLink("BODY_WASH", 0.80, "Sữa tắm tiện mua cùng"),
    ),
    "HAIR_TREATMENT": (
        ComplementaryLink("SHAMPOO", 0.98, "Dầu gội làm sạch trước khi ủ tóc"),
        ComplementaryLink("CONDITIONER", 0.92, "Dầu xả khóa ẩm hằng ngày"),
        ComplementaryLink("HAIR_BRUSH", 0.88, "Lược gỡ rối hạn chế gãy rụng"),
        ComplementaryLink("HAIR_DRYER", 0.84, "Sấy tóc ion âm bảo vệ nếp"),
    ),
    "HAIR_BRUSH": (
        ComplementaryLink("SHAMPOO", 0.95, "Dầu gội chăm sóc tóc đi kèm"),
        ComplementaryLink("CONDITIONER", 0.94, "Dầu xả giúp tóc dễ chải hơn"),
        ComplementaryLink("HAIR_TREATMENT", 0.90, "Kem ủ dưỡng mượt tóc"),
        ComplementaryLink("HAIR_DRYER", 0.86, "Bộ đôi sấy – tạo kiểu gọn gàng"),
    ),
    "HAIR_DRYER": (
        ComplementaryLink("SHAMPOO", 0.92, "Dầu gội chăm sóc tóc đi kèm"),
        ComplementaryLink("CONDITIONER", 0.92, "Dầu xả dưỡng ẩm trước khi sấy"),
        ComplementaryLink("HAIR_BRUSH", 0.90, "Lược gỡ rối dùng cùng máy sấy"),
        ComplementaryLink("BATH_TOWEL", 0.84, "Khăn tắm thấm hút nhanh"),
    ),
    "BODY_WASH": (
        ComplementaryLink("SHAMPOO", 0.96, "Dầu gội mua kèm tiện lợi"),
        ComplementaryLink("CONDITIONER", 0.88, "Dầu xả cho trọn bộ phòng tắm"),
        ComplementaryLink("BATH_TOWEL", 0.92, "Khăn tắm sợi tre mềm mại"),
        ComplementaryLink("MOISTURIZER", 0.90, "Dưỡng ẩm da mịn sau khi tắm"),
        ComplementaryLink("HAND_WASH", 0.80, "Nước rửa tay bổ sung cho gia đình"),
    ),
    "BATH_TOWEL": (
        ComplementaryLink("BODY_WASH", 0.96, "Sữa tắm thơm mát dùng kèm"),
        ComplementaryLink("SHAMPOO", 0.92, "Dầu gội chăm sóc tóc"),
        ComplementaryLink("HAIR_DRYER", 0.86, "Máy sấy tóc nhanh khô"),
    ),

    # Shaving & Skincare
    "SHAVING_RAZOR": (
        ComplementaryLink("SHAVING_FOAM", 1.00, "Bọt cạo râu êm mượt không rát da"),
        ComplementaryLink("FACIAL_CLEANSER", 0.90, "Sữa rửa mặt làm sạch da sau cạo"),
        ComplementaryLink("DEODORANT", 0.88, "Lăn khử mùi nam giới mua kèm"),
        ComplementaryLink("SHAMPOO", 0.80, "Dầu gội nam chăm sóc cá nhân"),
    ),
    "SHAVING_FOAM": (
        ComplementaryLink("SHAVING_RAZOR", 1.00, "Dao cạo râu đồng bộ"),
        ComplementaryLink("FACIAL_CLEANSER", 0.88, "Làm sạch da dịu nhẹ"),
        ComplementaryLink("DEODORANT", 0.86, "Chăm sóc cá nhân hằng ngày"),
    ),
    "FACIAL_CLEANSER": (
        ComplementaryLink("MAKEUP_REMOVER", 0.98, "Làm sạch kép với nước tẩy trang"),
        ComplementaryLink("COTTON_PAD", 0.94, "Bông tẩy trang mềm mịn đi kèm"),
        ComplementaryLink("FACIAL_TONER", 0.96, "Cân bằng độ ẩm ngay sau rửa mặt"),
        ComplementaryLink("MOISTURIZER", 0.94, "Khóa ẩm phục hồi làn da"),
        ComplementaryLink("SUNSCREEN", 0.90, "Bảo vệ da ban ngày trọn bước"),
    ),
    "MAKEUP_REMOVER": (
        ComplementaryLink("COTTON_PAD", 1.00, "Bông tẩy trang không thể thiếu"),
        ComplementaryLink("FACIAL_CLEANSER", 0.98, "Rửa mặt sạch sâu bước tiếp theo"),
        ComplementaryLink("FACIAL_TONER", 0.92, "Cân bằng da sau tẩy trang"),
        ComplementaryLink("MOISTURIZER", 0.88, "Dưỡng ẩm dịu da"),
    ),
    "COTTON_PAD": (
        ComplementaryLink("MAKEUP_REMOVER", 1.00, "Nước tẩy trang dùng cùng bông"),
        ComplementaryLink("FACIAL_TONER", 0.96, "Nước hoa hồng thấm bông lau dịu nhẹ"),
        ComplementaryLink("FACIAL_CLEANSER", 0.90, "Sữa rửa mặt trọn bộ làm sạch"),
    ),
    "FACIAL_TONER": (
        ComplementaryLink("FACIAL_CLEANSER", 0.98, "Rửa mặt sạch trước bước toner"),
        ComplementaryLink("COTTON_PAD", 0.95, "Bông tẩy trang thấm nước hoa hồng"),
        ComplementaryLink("MOISTURIZER", 0.96, "Kem dưỡng khóa ẩm ngay sau đó"),
        ComplementaryLink("SUNSCREEN", 0.88, "Chống nắng bảo vệ da"),
    ),
    "MOISTURIZER": (
        ComplementaryLink("FACIAL_CLEANSER", 0.96, "Làm sạch dịu nhẹ trước khi dưỡng"),
        ComplementaryLink("FACIAL_TONER", 0.94, "Nước hoa hồng cấp ẩm đệm"),
        ComplementaryLink("SUNSCREEN", 0.92, "Chống nắng hoàn thiện chu trình sáng"),
        ComplementaryLink("LIP_BALM", 0.86, "Son dưỡng ẩm mềm môi"),
    ),
    "SUNSCREEN": (
        ComplementaryLink("MAKEUP_REMOVER", 0.98, "Tẩy trang sạch lớp chống nắng cuối ngày"),
        ComplementaryLink("FACIAL_CLEANSER", 0.95, "Sữa rửa mặt dịu nhẹ"),
        ComplementaryLink("MOISTURIZER", 0.90, "Dưỡng ẩm lót mịn da"),
        ComplementaryLink("LIP_BALM", 0.86, "Dưỡng môi chống khô nẻ"),
    ),
    "LIP_BALM": (
        ComplementaryLink("SUNSCREEN", 0.92, "Bảo vệ da & môi mỗi ngày"),
        ComplementaryLink("FACIAL_CLEANSER", 0.88, "Sữa rửa mặt chăm sóc da"),
        ComplementaryLink("MOISTURIZER", 0.90, "Dưỡng ẩm mềm mịn"),
    ),

    # Laundry & Cleaning
    "LAUNDRY_DETERGENT": (
        ComplementaryLink("FABRIC_SOFTENER", 1.00, "Nước xả thơm lâu mềm vải đi kèm"),
        ComplementaryLink("CLOSET_CARE", 0.90, "Giữ tủ quần áo luôn thơm khô thoáng"),
        ComplementaryLink("LAUNDRY_ACCESSORY", 0.84, "Móc & kẹp phơi đồ tiện lợi"),
    ),
    "FABRIC_SOFTENER": (
        ComplementaryLink("LAUNDRY_DETERGENT", 1.00, "Bột/Nước giặt sạch sâu đi kèm"),
        ComplementaryLink("CLOSET_CARE", 0.92, "Túi thơm & hút ẩm tủ đồ"),
        ComplementaryLink("LAUNDRY_ACCESSORY", 0.82, "Phụ kiện phơi quần áo"),
    ),
    "CLOSET_CARE": (
        ComplementaryLink("FABRIC_SOFTENER", 0.96, "Nước xả vải lưu hương đồng bộ"),
        ComplementaryLink("LAUNDRY_DETERGENT", 0.90, "Nước giặt sạch thơm"),
        ComplementaryLink("HOME_CLEANING", 0.82, "Chăm sóc nhà cửa sạch thơm"),
    ),
    "DISHWASH": (
        ComplementaryLink("DISHWASH_TOOL", 1.00, "Miếng rửa chén, cọ & găng tay đi kèm"),
        ComplementaryLink("PAPER_TISSUE", 0.88, "Giấy lau bếp thấm dầu tiện dụng"),
        ComplementaryLink("HOME_CLEANING", 0.84, "Tẩy bếp & lau sàn sạch bóng"),
    ),
    "DISHWASH_TOOL": (
        ComplementaryLink("DISHWASH", 1.00, "Nước rửa chén sạch dầu mỡ"),
        ComplementaryLink("PAPER_TISSUE", 0.86, "Giấy lau bếp đa năng"),
        ComplementaryLink("HOME_CLEANING", 0.82, "Vệ sinh gian bếp gọn sạch"),
    ),

    # Mother & Baby (strictly NO alcohol)
    "BABY_DIAPER": (
        ComplementaryLink("BABY_WIPES", 1.00, "Khăn ướt vệ sinh tiện lợi khi thay tã"),
        ComplementaryLink("BABY_SKIN_CARE", 0.96, "Kem chống hăm & phấn rôm bảo vệ da bé"),
        ComplementaryLink("BABY_BATH", 0.90, "Sữa tắm gội dịu nhẹ cho bé"),
        ComplementaryLink("BABY_LAUNDRY", 0.86, "Nước giặt xả chuyên dụng cho đồ em bé"),
    ),
    "BABY_MILK": (
        ComplementaryLink("BABY_BOTTLE_CUP", 0.98, "Bình sữa & bình tập uống cho bé"),
        ComplementaryLink("BABY_SNACK", 0.90, "Bánh ăn dặm bổ sung bữa phụ"),
        ComplementaryLink("BABY_WIPES", 0.86, "Khăn ướt an toàn lau miệng tay bé"),
        ComplementaryLink("BABY_DIAPER", 0.84, "Tã quần tiện mua chung cho bé"),
    ),
    "BABY_BOTTLE_CUP": (
        ComplementaryLink("BABY_MILK", 0.98, "Sữa dinh dưỡng cho bé"),
        ComplementaryLink("BABY_SNACK", 0.90, "Bánh ăn dặm cho bé"),
        ComplementaryLink("BABY_WIPES", 0.86, "Khăn ướt vệ sinh tiện lợi"),
    ),
    "BABY_SKIN_CARE": (
        ComplementaryLink("BABY_DIAPER", 0.98, "Tã quần mềm thoáng cho bé"),
        ComplementaryLink("BABY_WIPES", 0.96, "Khăn ướt không mùi an toàn"),
        ComplementaryLink("BABY_BATH", 0.92, "Sữa tắm gội dịu nhẹ hằng ngày"),
    ),
    "BABY_BATH": (
        ComplementaryLink("BABY_SKIN_CARE", 0.96, "Phấn rôm & kem dưỡng sau khi tắm"),
        ComplementaryLink("BABY_DIAPER", 0.90, "Tã quần khô thoáng cho bé"),
        ComplementaryLink("BABY_LAUNDRY", 0.88, "Nước giặt xả quần áo em bé"),
        ComplementaryLink("BABY_WIPES", 0.86, "Khăn ướt dịu nhẹ cho da bé"),
    ),

    # Pasta, Noodles, Fresh & Cooking
    "PASTA_DRY": (
        ComplementaryLink("PASTA_SAUCE", 1.00, "Xốt nấu mì Ý chuẩn vị đi kèm"),
        ComplementaryLink("OLIVE_OIL", 0.94, "Dầu ô liu giúp sợi mì bóng thơm"),
        ComplementaryLink("SPREAD_CHEESE_BUTTER", 0.88, "Phô mai & bơ tăng độ béo ngậy"),
        ComplementaryLink("SAUSAGE_COLD_CUT", 0.82, "Xúc xích / ba rọi ăn kèm mì Ý"),
    ),
    "PASTA_SAUCE": (
        ComplementaryLink("PASTA_DRY", 1.00, "Mì Ý sợi dài & nơ chuẩn bộ"),
        ComplementaryLink("OLIVE_OIL", 0.92, "Dầu ô liu nguyên chất nấu chuẩn Âu"),
        ComplementaryLink("SPREAD_CHEESE_BUTTER", 0.86, "Phô mai ăn kèm đậm đà"),
    ),
    "OLIVE_OIL": (
        ComplementaryLink("PASTA_DRY", 0.95, "Mì Ý chuẩn vị Địa Trung Hải"),
        ComplementaryLink("PASTA_SAUCE", 0.92, "Xốt cà chua & pesto đi kèm"),
        ComplementaryLink("FRESH_SALAD_VEG", 0.94, "Rau xà lách & cà chua bi trộn salad"),
    ),
    "INSTANT_NOODLE": (
        ComplementaryLink("SAUSAGE_COLD_CUT", 0.98, "Xúc xích ăn kèm mì thêm ngon"),
        ComplementaryLink("FRESH_EGG", 0.96, "Trứng gà tươi nấu mì đủ chất"),
        ComplementaryLink("PICKLED_SIDE", 0.92, "Kim chi & củ cải vàng chống ngán"),
        ComplementaryLink("FRESH_MUSHROOM", 0.88, "Nấm tươi nấu mì ngọt nước"),
        ComplementaryLink("NOODLE_COOKWARE", 0.80, "Nồi nấu mì nhỏ gọn tiện lợi"),
    ),
    "FRESH_SALAD_VEG": (
        ComplementaryLink("DIPPING_SAUCE", 0.98, "Xốt mè rang & mayonnaise trộn salad"),
        ComplementaryLink("OLIVE_OIL", 0.94, "Dầu ô liu trộn salad lành mạnh"),
        ComplementaryLink("FRESH_EGG", 0.88, "Trứng gà làm salad giàu đạm"),
        ComplementaryLink("FRESH_FRUIT", 0.86, "Bơ sáp, táo & trái cây ăn kèm"),
    ),
    "FRESH_MUSHROOM": (
        ComplementaryLink("COOKING_SAUCE_BASE", 0.98, "Nước cốt lẩu & gia vị nấu đi kèm"),
        ComplementaryLink("FROZEN_HOTPOT_FRY", 0.94, "Viên thả lẩu & đồ nhúng tươi ngon"),
        ComplementaryLink("FRESH_TOFU", 0.90, "Đậu phụ non ăn lẩu / nấu canh"),
        ComplementaryLink("INSTANT_NOODLE", 0.84, "Mì ăn kèm nồi lẩu nóng hổi"),
    ),
    "FRESH_TOFU": (
        ComplementaryLink("FRESH_MUSHROOM", 0.94, "Nấm tươi nấu canh & thả lẩu"),
        ComplementaryLink("COOKING_SAUCE_BASE", 0.92, "Nước lẩu & xốt kho vừa vị"),
        ComplementaryLink("FISH_SOY_SAUCE", 0.88, "Nước tương chấm đậu phụ non"),
    ),
    "FRESH_EGG": (
        ComplementaryLink("INSTANT_NOODLE", 0.94, "Mì gói nấu trứng bữa nhanh gọn"),
        ComplementaryLink("BREAD_PASTRY", 0.92, "Bánh mì ăn sáng kèm trứng ốp la"),
        ComplementaryLink("COOKING_OIL", 0.88, "Dầu ăn nấu nướng hằng ngày"),
        ComplementaryLink("SAUSAGE_COLD_CUT", 0.88, "Xúc xích cho bữa sáng đủ chất"),
    ),
    "FROZEN_HOTPOT_FRY": (
        ComplementaryLink("DIPPING_SAUCE", 0.98, "Tương ớt, tương cà & xốt chấm đậm vị"),
        ComplementaryLink("COOKING_SAUCE_BASE", 0.94, "Nước cốt lẩu Thái & Kim chi"),
        ComplementaryLink("FRESH_MUSHROOM", 0.90, "Nấm kim châm & nấm đùi gà nhúng lẩu"),
        ComplementaryLink("RTD_BEVERAGE", 0.82, "Đồ uống mát lạnh ăn kèm đồ chiên"),
    ),

    # Breakfast, Bread, Granola, Yogurt & Dairy
    "BREAD_PASTRY": (
        ComplementaryLink("SPREAD_CHEESE_BUTTER", 1.00, "Bơ đậu phộng, mứt dâu & phô mai quét bánh"),
        ComplementaryLink("MILK_DRINK", 0.95, "Sữa tươi cho bữa sáng trọn vẹn"),
        ComplementaryLink("COFFEE", 0.90, "Cà phê sáng đậm đà đi kèm"),
        ComplementaryLink("FRESH_EGG", 0.86, "Trứng gà kẹp bánh mì sáng"),
    ),
    "SPREAD_CHEESE_BUTTER": (
        ComplementaryLink("BREAD_PASTRY", 1.00, "Bánh mì hoa cúc & sandwich ăn kèm"),
        ComplementaryLink("CEREAL_GRANOLA", 0.86, "Ngũ cốc ăn sáng giàu năng lượng"),
        ComplementaryLink("MILK_DRINK", 0.86, "Sữa tươi cho bữa sáng gia đình"),
    ),
    "CEREAL_GRANOLA": (
        ComplementaryLink("YOGURT_PROBIOTIC", 1.00, "Sữa chua Hy Lạp trộn granola chuẩn ngon"),
        ComplementaryLink("MILK_DRINK", 0.98, "Sữa tươi & sữa hạt ăn kèm ngũ cốc"),
        ComplementaryLink("DRIED_FRUIT", 0.90, "Trái cây sấy & hạt bổ sung topping"),
        ComplementaryLink("HONEY", 0.90, "Mật ong rưới ngọt thanh tự nhiên"),
        ComplementaryLink("FRESH_FRUIT", 0.86, "Trái cây tươi ăn kèm bữa sáng lành mạnh"),
    ),
    "YOGURT_PROBIOTIC": (
        ComplementaryLink("CEREAL_GRANOLA", 0.98, "Granola & yến mạch trộn sữa chua"),
        ComplementaryLink("FRESH_FRUIT", 0.94, "Trái cây tươi ăn kèm sữa chua"),
        ComplementaryLink("DRIED_FRUIT", 0.90, "Trái cây sấy & nho khô làm topping"),
        ComplementaryLink("HONEY", 0.90, "Mật ong hoa rừng rưới thơm ngon"),
    ),
    "FRESH_FRUIT": (
        ComplementaryLink("YOGURT_PROBIOTIC", 0.96, "Sữa chua Hy Lạp trộn trái cây tươi"),
        ComplementaryLink("CEREAL_GRANOLA", 0.90, "Granola bữa sáng lành mạnh"),
        ComplementaryLink("ROASTED_NUTS_SEEDS", 0.88, "Hạt dinh dưỡng ăn phụ lành mạnh"),
    ),

    # Tea, Coffee, Nuts, Regional Specialties & Party Drinks
    "TEA_BREWING": (
        ComplementaryLink("VIET_SPECIALTY_SWEET", 1.00, "Bánh đậu xanh, bánh cốm & mứt thưởng trà"),
        ComplementaryLink("DRIED_FRUIT", 0.92, "Trái cây sấy nhâm nhi cùng trà nóng"),
        ComplementaryLink("HONEY", 0.90, "Mật ong pha trà ấm thanh cổ"),
        ComplementaryLink("DRINKWARE_APPLIANCE", 0.86, "Ấm siêu tốc & bình giữ nhiệt pha trà"),
    ),
    "COFFEE": (
        ComplementaryLink("CONDENSED_MILK", 0.98, "Sữa đặc & bột kem pha cà phê sữa chuẩn vị"),
        ComplementaryLink("BREAD_PASTRY", 0.94, "Bánh mì hoa cúc & bánh tươi dùng sáng"),
        ComplementaryLink("SNACK_BISCUIT", 0.88, "Bánh quy bơ nhâm nhi cùng cà phê"),
        ComplementaryLink("DRINKWARE_APPLIANCE", 0.86, "Bình giữ nhiệt & ấm đun siêu tốc"),
    ),
    "VIET_SPECIALTY_SWEET": (
        ComplementaryLink("TEA_BREWING", 1.00, "Trà Ô Long & trà sen thưởng bánh chuẩn vị"),
        ComplementaryLink("ROASTED_NUTS_SEEDS", 0.90, "Hạt dinh dưỡng ghép set quà biếu"),
        ComplementaryLink("DRIED_FRUIT", 0.88, "Trái cây sấy đãi khách ngày sum họp"),
    ),
    "VIET_SPECIALTY_SAVORY": (
        ComplementaryLink("RTD_BEVERAGE", 0.94, "Đồ uống giải khát & Kombucha ăn kèm"),
        ComplementaryLink("DIPPING_SAUCE", 0.92, "Tương ớt & muối ớt xanh chấm đậm đà"),
        ComplementaryLink("ROASTED_NUTS_SEEDS", 0.88, "Hạt rang giòn cho bàn tiệc nhẹ"),
        ComplementaryLink("ALCOHOL_PARTY", 0.86, "Bia ướp lạnh hợp vị món nhắm"),
    ),
    "ROASTED_NUTS_SEEDS": (
        ComplementaryLink("DRIED_FRUIT", 0.96, "Trái cây sấy kết hợp ăn vặt lành mạnh"),
        ComplementaryLink("YOGURT_PROBIOTIC", 0.90, "Sữa chua trộn hạt dinh dưỡng"),
        ComplementaryLink("TEA_BREWING", 0.90, "Trà thơm nhâm nhi cùng hạt rang"),
        ComplementaryLink("CEREAL_GRANOLA", 0.86, "Ngũ cốc ăn sáng giàu đạm"),
    ),
    "DRIED_FRUIT": (
        ComplementaryLink("ROASTED_NUTS_SEEDS", 0.98, "Hạt dinh dưỡng mix cùng trái cây sấy"),
        ComplementaryLink("TEA_BREWING", 0.94, "Trà nóng thưởng vị thanh ngọt"),
        ComplementaryLink("YOGURT_PROBIOTIC", 0.90, "Sữa chua ăn kèm hoa quả sấy"),
    ),
    "ALCOHOL_PARTY": (
        ComplementaryLink("VIET_SPECIALTY_SAVORY", 1.00, "Món nhắm đặc sản chuẩn vị buổi tiệc"),
        ComplementaryLink("ROASTED_NUTS_SEEDS", 0.96, "Hạt điều, hạt dẻ cười lai rai cùng bia"),
        ComplementaryLink("SNACK_BISCUIT", 0.90, "Snack khoai tây giòn rụm ăn kèm"),
        ComplementaryLink("SAUSAGE_COLD_CUT", 0.88, "Xúc xích & lạp xưởng tiệc nướng"),
    ),

    # Rice & Staples
    "RICE": (
        ComplementaryLink("COOKING_OIL", 0.96, "Dầu ăn nấu nướng cho bữa cơm nhà"),
        ComplementaryLink("FISH_SOY_SAUCE", 0.96, "Nước mắm & nước tương thiết yếu"),
        ComplementaryLink("BASIC_SEASONING", 0.92, "Hạt nêm & gia vị nêm nếm hằng ngày"),
        ComplementaryLink("CANNED_PROTEIN", 0.88, "Đồ hộp & thịt cá tiện ăn cùng cơm nóng"),
        ComplementaryLink("FRESH_EGG", 0.86, "Trứng gà tươi cho bữa cơm gia đình"),
    ),
    "COOKING_OIL": (
        ComplementaryLink("FISH_SOY_SAUCE", 0.96, "Nước mắm & nước tương trọn bộ bếp"),
        ComplementaryLink("BASIC_SEASONING", 0.96, "Hạt nêm, đường & gia vị nấu ăn"),
        ComplementaryLink("RICE", 0.90, "Gạo thơm dẻo mua kèm đi chợ"),
        ComplementaryLink("NOODLE_COOKWARE", 0.82, "Chảo chống dính & giấy thấm dầu"),
    ),
    "FISH_SOY_SAUCE": (
        ComplementaryLink("COOKING_OIL", 0.96, "Dầu ăn thiết yếu căn bếp"),
        ComplementaryLink("BASIC_SEASONING", 0.96, "Hạt nêm, muối & đường nấu ăn"),
        ComplementaryLink("DIPPING_SAUCE", 0.90, "Tương ớt & sa tế pha nước chấm"),
    ),

    # Pets & Stationery
    "PET_DRY_FOOD": (
        ComplementaryLink("PET_WET_TREAT", 1.00, "Pate & súp thưởng đổi bữa cho thú cưng"),
        ComplementaryLink("CAT_LITTER", 0.94, "Cát vệ sinh khử mùi tiện mua kèm"),
        ComplementaryLink("PET_ACCESSORY", 0.92, "Bát ăn đôi & xẻng xúc cát đồng bộ"),
        ComplementaryLink("PET_SHAMPOO", 0.88, "Sữa tắm dưỡng lông sạch thơm"),
    ),
    "PET_WET_TREAT": (
        ComplementaryLink("PET_DRY_FOOD", 1.00, "Thức ăn hạt bữa chính cho thú cưng"),
        ComplementaryLink("CAT_LITTER", 0.90, "Cát vệ sinh khử mùi hương táo"),
        ComplementaryLink("PET_ACCESSORY", 0.88, "Bát ăn & phụ kiện chăm sóc"),
        ComplementaryLink("PET_SHAMPOO", 0.86, "Sữa tắm khử mùi cho bé thú cưng"),
    ),
    "CAT_LITTER": (
        ComplementaryLink("PET_ACCESSORY", 1.00, "Xẻng xúc cát & bát ăn đôi tiện dụng"),
        ComplementaryLink("PET_DRY_FOOD", 0.94, "Thức ăn hạt cho mèo mua kèm"),
        ComplementaryLink("PET_WET_TREAT", 0.92, "Pate & súp thưởng mèo yêu thích"),
        ComplementaryLink("PET_SHAMPOO", 0.86, "Sữa tắm sạch thơm cho thú cưng"),
    ),
    "PET_ACCESSORY": (
        ComplementaryLink("CAT_LITTER", 1.00, "Cát vệ sinh khử mùi dùng cùng xẻng"),
        ComplementaryLink("PET_DRY_FOOD", 0.94, "Thức ăn hạt bữa chính"),
        ComplementaryLink("PET_WET_TREAT", 0.92, "Pate & súp thưởng đi kèm"),
    ),
    "PET_SHAMPOO": (
        ComplementaryLink("PET_DRY_FOOD", 0.94, "Thức ăn hạt dinh dưỡng cho chó mèo"),
        ComplementaryLink("PET_WET_TREAT", 0.92, "Súp thưởng & xương gặm sạch răng"),
        ComplementaryLink("CAT_LITTER", 0.88, "Cát vệ sinh khử mùi"),
    ),
    "STATIONERY_STUDY": (
        ComplementaryLink("STATIONERY_STUDY", 0.92, "Đồ dùng học tập & văn phòng đồng bộ"),
        ComplementaryLink("DRINKWARE_APPLIANCE", 0.82, "Bình giữ nhiệt mang đi học & làm việc"),
        ComplementaryLink("COFFEE", 0.78, "Cà phê tỉnh táo cho góc làm việc"),
    ),

    # Additional everyday personal care, baby, household, beverages & pantry staples
    "HAND_WASH": (
        ComplementaryLink("BODY_WASH", 0.94, "Sữa tắm diệt khuẩn chăm sóc gia đình"),
        ComplementaryLink("PAPER_TISSUE", 0.90, "Khăn giấy rút tiện lau tay hằng ngày"),
        ComplementaryLink("BATH_TOWEL", 0.84, "Khăn tắm & khăn dùng phòng tắm"),
        ComplementaryLink("DISHWASH", 0.82, "Nước rửa chén sạch dịu da tay"),
    ),
    "DEODORANT": (
        ComplementaryLink("BODY_WASH", 0.96, "Sữa tắm thơm mát dùng hằng ngày"),
        ComplementaryLink("SHAMPOO", 0.92, "Dầu gội chăm sóc cá nhân đồng bộ"),
        ComplementaryLink("SHAVING_RAZOR", 0.88, "Dao cạo râu tiện mua cùng"),
        ComplementaryLink("SHAVING_FOAM", 0.86, "Bọt cạo râu nam giới"),
    ),
    "FEMININE_CARE": (
        ComplementaryLink("BODY_WASH", 0.92, "Sữa tắm dịu nhẹ chăm sóc cơ thể"),
        ComplementaryLink("BABY_WIPES", 0.90, "Khăn ướt không mùi tiện mang theo"),
        ComplementaryLink("PAPER_TISSUE", 0.88, "Khăn giấy bỏ túi mềm mịn"),
        ComplementaryLink("FACIAL_CLEANSER", 0.82, "Sữa rửa mặt dịu nhẹ chăm sóc bản thân"),
    ),
    "FACE_TOWEL": (
        ComplementaryLink("FACIAL_CLEANSER", 0.98, "Sữa rửa mặt tạo bọt dùng cùng khăn mặt"),
        ComplementaryLink("MAKEUP_REMOVER", 0.94, "Nước tẩy trang làm sạch sâu"),
        ComplementaryLink("FACIAL_TONER", 0.90, "Nước hoa hồng cấp ẩm sau rửa mặt"),
        ComplementaryLink("MOISTURIZER", 0.86, "Kem dưỡng ẩm phục hồi da"),
    ),
    "BABY_WIPES": (
        ComplementaryLink("BABY_DIAPER", 0.98, "Tã quần cho bé dùng kèm khăn ướt"),
        ComplementaryLink("BABY_SKIN_CARE", 0.94, "Kem chống hăm & phấn rôm dịu da bé"),
        ComplementaryLink("BABY_BATH", 0.90, "Sữa tắm gội dịu nhẹ cho bé"),
        ComplementaryLink("BABY_LAUNDRY", 0.84, "Nước giặt xả chuyên dụng cho đồ bé"),
    ),
    "BABY_LAUNDRY": (
        ComplementaryLink("BABY_DIAPER", 0.94, "Tã quần mềm thoáng cho bé"),
        ComplementaryLink("BABY_BATH", 0.92, "Sữa tắm gội dịu nhẹ an toàn"),
        ComplementaryLink("BABY_WIPES", 0.90, "Khăn giấy ướt không mùi"),
        ComplementaryLink("BABY_SKIN_CARE", 0.86, "Chăm sóc da nhạy cảm của bé"),
    ),
    "BABY_SNACK": (
        ComplementaryLink("BABY_MILK", 0.96, "Sữa dinh dưỡng bữa chính cho bé"),
        ComplementaryLink("BABY_BOTTLE_CUP", 0.92, "Bình tập uống tiện lợi đi kèm"),
        ComplementaryLink("BABY_WIPES", 0.90, "Khăn ướt lau tay miệng sạch sẽ"),
    ),
    "LAUNDRY_ACCESSORY": (
        ComplementaryLink("LAUNDRY_DETERGENT", 0.96, "Nước giặt sạch thơm cho gia đình"),
        ComplementaryLink("FABRIC_SOFTENER", 0.94, "Nước xả lưu hương mềm vải"),
        ComplementaryLink("CLOSET_CARE", 0.88, "Hộp hút ẩm & túi thơm tủ quần áo"),
    ),
    "PAPER_TISSUE": (
        ComplementaryLink("HOME_CLEANING", 0.92, "Sản phẩm vệ sinh nhà cửa thiết yếu"),
        ComplementaryLink("HAND_WASH", 0.90, "Nước rửa tay bảo vệ gia đình"),
        ComplementaryLink("DISHWASH", 0.86, "Nước rửa chén dùng khu vực bếp"),
    ),
    "HOME_CLEANING": (
        ComplementaryLink("DISHWASH", 0.94, "Nước rửa chén sạch gọn căn bếp"),
        ComplementaryLink("DISHWASH_TOOL", 0.92, "Găng tay & khăn lau đa năng đi kèm"),
        ComplementaryLink("PAPER_TISSUE", 0.90, "Giấy lau bếp & giấy vệ sinh gia đình"),
        ComplementaryLink("LAUNDRY_DETERGENT", 0.84, "Nước giặt xả chăm sóc nhà cửa"),
    ),
    "NOODLE_COOKWARE": (
        ComplementaryLink("INSTANT_NOODLE", 0.94, "Mì gói & mì nấu tiện dùng với nồi"),
        ComplementaryLink("DISHWASH", 0.90, "Nước rửa chén vệ sinh dụng cụ bếp"),
        ComplementaryLink("DISHWASH_TOOL", 0.88, "Miếng rửa chén chống trầy"),
        ComplementaryLink("COOKING_OIL", 0.86, "Dầu ăn nấu nướng hằng ngày"),
    ),
    "SAUSAGE_COLD_CUT": (
        ComplementaryLink("INSTANT_NOODLE", 0.98, "Mì ăn liền nấu kèm xúc xích ngon miệng"),
        ComplementaryLink("DIPPING_SAUCE", 0.94, "Tương ớt & tương cà chấm đậm vị"),
        ComplementaryLink("BREAD_PASTRY", 0.90, "Bánh mì kẹp xúc xích bữa sáng nhanh"),
        ComplementaryLink("FRESH_EGG", 0.86, "Trứng gà tươi cho bữa ăn đủ chất"),
    ),
    "PICKLED_SIDE": (
        ComplementaryLink("INSTANT_NOODLE", 0.98, "Mì cay & mì gói ăn cùng kim chi chuẩn vị"),
        ComplementaryLink("COOKING_SAUCE_BASE", 0.92, "Nước cốt lẩu kim chi & gia vị nấu"),
        ComplementaryLink("RICE", 0.88, "Gạo thơm nấu cơm nóng ăn kèm"),
        ComplementaryLink("FROZEN_HOTPOT_FRY", 0.86, "Đồ chiên & thả lẩu chống ngán"),
    ),
    "ICE_CREAM": (
        ComplementaryLink("SNACK_BISCUIT", 0.92, "Bánh quy & đồ ăn vặt tráng miệng"),
        ComplementaryLink("RTD_BEVERAGE", 0.88, "Đồ uống giải khát ngày nóng"),
        ComplementaryLink("FRESH_FRUIT", 0.86, "Trái cây tươi ăn kèm tráng miệng"),
    ),
    "CONDENSED_MILK": (
        ComplementaryLink("COFFEE", 1.00, "Cà phê rang xay pha cà phê sữa chuẩn vị"),
        ComplementaryLink("BREAD_PASTRY", 0.94, "Bánh mì chấm sữa đặc bữa sáng quen thuộc"),
        ComplementaryLink("TEA_BREWING", 0.86, "Trà pha trà sữa thơm béo tại nhà"),
    ),
    "MILK_DRINK": (
        ComplementaryLink("CEREAL_GRANOLA", 0.96, "Ngũ cốc & granola ăn sáng cùng sữa"),
        ComplementaryLink("BREAD_PASTRY", 0.94, "Bánh mì & bánh tươi cho bữa sáng nhanh"),
        ComplementaryLink("SNACK_BISCUIT", 0.88, "Bánh quy ăn nhẹ bữa phụ"),
        ComplementaryLink("YOGURT_PROBIOTIC", 0.86, "Sữa chua bổ sung lợi khuẩn"),
    ),
    "HONEY": (
        ComplementaryLink("TEA_BREWING", 0.98, "Trà hoa cúc & trà gừng pha mật ong ấm"),
        ComplementaryLink("CEREAL_GRANOLA", 0.94, "Granola & yến mạch rưới mật ong"),
        ComplementaryLink("YOGURT_PROBIOTIC", 0.92, "Sữa chua Hy Lạp ăn kèm mật ong"),
        ComplementaryLink("HEALTH_WELLNESS", 0.84, "Bồi bổ sức khỏe gia đình"),
    ),
    "SYRUP_MIXER": (
        ComplementaryLink("TEA_BREWING", 0.98, "Trà nền pha trà đào, trà trái cây tại nhà"),
        ComplementaryLink("RTD_BEVERAGE", 0.90, "Nước giải khát & soda pha chế mát lạnh"),
        ComplementaryLink("DRINKWARE_APPLIANCE", 0.86, "Bình giữ nhiệt mang đồ uống đi làm"),
    ),
    "DRINKWARE_APPLIANCE": (
        ComplementaryLink("TEA_BREWING", 0.96, "Trà túi lọc & trà lá pha tiện lợi"),
        ComplementaryLink("COFFEE", 0.94, "Cà phê pha nóng mỗi sáng"),
        ComplementaryLink("HONEY", 0.84, "Mật ong pha nước ấm hằng ngày"),
    ),
    "DIPPING_SAUCE": (
        ComplementaryLink("FROZEN_HOTPOT_FRY", 0.98, "Chả giò, khoai tây chiên & viên thả lẩu chấm kèm"),
        ComplementaryLink("SAUSAGE_COLD_CUT", 0.94, "Xúc xích & chả lụa chấm tương ngon"),
        ComplementaryLink("INSTANT_NOODLE", 0.90, "Mì xào & mì trộn thêm vị cay đậm đà"),
        ComplementaryLink("FRESH_SALAD_VEG", 0.88, "Rau xà lách trộn xốt mè rang"),
    ),
    "COOKING_SAUCE_BASE": (
        ComplementaryLink("FRESH_MUSHROOM", 0.96, "Nấm tươi nhúng lẩu & xào đậm vị"),
        ComplementaryLink("FROZEN_HOTPOT_FRY", 0.96, "Viên thả lẩu & hải sản chế biến sẵn"),
        ComplementaryLink("DRY_NOODLE_PANTRY", 0.92, "Bún khô, phở khô & miến ăn kèm lẩu"),
        ComplementaryLink("COOKING_OIL", 0.88, "Dầu ăn nấu nướng căn bếp"),
    ),
    "BASIC_SEASONING": (
        ComplementaryLink("COOKING_OIL", 0.96, "Dầu ăn thiết yếu cho gian bếp"),
        ComplementaryLink("FISH_SOY_SAUCE", 0.96, "Nước mắm & nước tương nêm nếm hằng ngày"),
        ComplementaryLink("RICE", 0.90, "Gạo thơm cho bữa cơm gia đình"),
        ComplementaryLink("COOKING_SAUCE_BASE", 0.86, "Gia vị hoàn chỉnh nấu ăn nhanh gọn"),
    ),
    "DRY_NOODLE_PANTRY": (
        ComplementaryLink("COOKING_SAUCE_BASE", 0.96, "Gia vị nấu phở, bún & nước lẩu chuẩn vị"),
        ComplementaryLink("FISH_SOY_SAUCE", 0.92, "Nước mắm & nước tương pha chấm"),
        ComplementaryLink("DIPPING_SAUCE", 0.90, "Tương ớt & sa tế ăn kèm đậm đà"),
        ComplementaryLink("FRESH_MUSHROOM", 0.86, "Nấm tươi nấu nước dùng ngọt thanh"),
    ),
    "CANNED_PROTEIN": (
        ComplementaryLink("RICE", 0.96, "Gạo thơm ăn cùng cá hộp & thịt hộp nóng hổi"),
        ComplementaryLink("BREAD_PASTRY", 0.94, "Bánh mì ăn kèm pate & cá ngừ nhanh gọn"),
        ComplementaryLink("INSTANT_NOODLE", 0.90, "Mì ăn liền thêm đạm đầy đủ"),
        ComplementaryLink("PICKLED_SIDE", 0.84, "Dưa chuột & kim chi ăn kèm đỡ ngán"),
    ),
    "RTD_BEVERAGE": (
        ComplementaryLink("SNACK_BISCUIT", 0.96, "Snack & bánh quy nhâm nhi cực hợp"),
        ComplementaryLink("VIET_SPECIALTY_SAVORY", 0.92, "Khô gà, cơm cháy & đặc sản ăn vặt"),
        ComplementaryLink("ROASTED_NUTS_SEEDS", 0.88, "Hạt dinh dưỡng ăn phụ lành mạnh"),
        ComplementaryLink("INSTANT_NOODLE", 0.82, "Mì ly & mì xào bữa nhanh tiện lợi"),
    ),
    "SNACK_BISCUIT": (
        ComplementaryLink("RTD_BEVERAGE", 0.96, "Đồ uống mát lạnh dùng cùng bánh kẹo"),
        ComplementaryLink("MILK_DRINK", 0.92, "Sữa tươi & sữa hạt ăn nhẹ"),
        ComplementaryLink("TEA_BREWING", 0.88, "Trà thơm thưởng bánh buổi chiều"),
        ComplementaryLink("COFFEE", 0.84, "Cà phê nhâm nhi cùng bánh quy"),
    ),
    "HEALTH_WELLNESS": (
        ComplementaryLink("HONEY", 0.94, "Mật ong thiên nhiên tăng cường sức khỏe"),
        ComplementaryLink("TEA_BREWING", 0.90, "Trà thảo mộc thanh mát dễ uống"),
        ComplementaryLink("ROASTED_NUTS_SEEDS", 0.88, "Hạt dinh dưỡng bổ sung năng lượng sạch"),
        ComplementaryLink("MILK_DRINK", 0.86, "Sữa dinh dưỡng hằng ngày"),
    ),
    "HOME_ELECTRICAL": (
        ComplementaryLink("HOME_CLEANING", 0.90, "Đồ vệ sinh & chăm sóc nhà cửa"),
        ComplementaryLink("NOODLE_COOKWARE", 0.88, "Đồ gia dụng tiện ích cho gia đình"),
        ComplementaryLink("PAPER_TISSUE", 0.84, "Giấy gia dụng thiết yếu"),
    ),
}

# Safety guardrail: youth/baby/school groups NEVER receive 18+ alcohol cross-sell
YOUTH_SAFE_SUBTYPES: frozenset[str] = frozenset(
    {
        "BABY_DIAPER",
        "BABY_WIPES",
        "BABY_SKIN_CARE",
        "BABY_BOTTLE_CUP",
        "BABY_LAUNDRY",
        "BABY_SNACK",
        "BABY_MILK",
        "STATIONERY_STUDY",
        "HEALTH_WELLNESS",
    }
)


def classify_product_sub_type(
    product_name: str,
    category_name: str | None = None,
) -> tuple[str, str]:
    """Return `(sub_type_code, display_group_vi)` deterministically from product name and category."""
    norm_name = _norm(product_name)
    norm_cat = _norm(category_name)

    for sub_type, group_vi, phrases, cat_hints in _SUBTYPE_RULES:
        if cat_hints and norm_cat and not any(ch in norm_cat for ch in cat_hints):
            # If category hints exist and category is present but doesn't match, require explicit phrase match only when unambiguous
            if sub_type in ("PET_SHAMPOO", "BABY_BATH", "BABY_DIAPER", "BABY_MILK", "ALCOHOL_PARTY"):
                if not any(_phrase_matches(norm_name, p) for p in phrases):
                    continue
                if sub_type == "PET_SHAMPOO" and not any(_phrase_matches(norm_name, w) for w in ("cho", "meo", "pet")):
                    continue
                if sub_type == "BABY_DIAPER" and not any(_phrase_matches(norm_name, w) for w in ("ta", "bim")):
                    continue
                if sub_type == "BABY_MILK" and _phrase_matches(norm_name, "ensure"):
                    continue
            else:
                if not any(_phrase_matches(norm_name, p) for p in phrases):
                    continue
        if any(_phrase_matches(norm_name, p) for p in phrases):
            return sub_type, group_vi

    # Graceful category-level fallback when no phrase matched directly
    if "my" in norm_cat or "an lien" in norm_cat:
        return "INSTANT_NOODLE", "Mì & Thực phẩm ăn liền"
    if "sua chua" in norm_cat or "banh tuoi" in norm_cat:
        return "YOGURT_PROBIOTIC", "Sữa chua & Bánh tươi"
    if "sua" in norm_cat:
        return "MILK_DRINK", "Sữa uống hằng ngày"
    if "bia" in norm_cat:
        return "ALCOHOL_PARTY", "Bia & Đồ uống tiệc"
    if "do uong" in norm_cat:
        return "RTD_BEVERAGE", "Đồ uống giải khát"
    if "banh keo" in norm_cat:
        return "SNACK_BISCUIT", "Bánh kẹo & Ăn vặt"
    if "tra" in norm_cat or "ca phe" in norm_cat:
        return "TEA_BREWING", "Trà & Cà phê"
    if "gia vi" in norm_cat or "xot" in norm_cat:
        return "COOKING_SAUCE_BASE", "Gia vị & Xốt nấu ăn"
    if "gao" in norm_cat:
        return "RICE", "Gạo & Ngũ cốc"
    if "do hop" in norm_cat:
        return "CANNED_PROTEIN", "Thực phẩm đóng hộp"
    if "dong lanh" in norm_cat:
        return "FROZEN_HOTPOT_FRY", "Đồ đông lạnh & Chế biến"
    if "tuoi" in norm_cat:
        return "FRESH_FRUIT", "Thực phẩm tươi sạch"
    if "hat dinh duong" in norm_cat or "trai cay say" in norm_cat:
        return "ROASTED_NUTS_SEEDS", "Trái cây sấy & Hạt dinh dưỡng"
    if "dac san" in norm_cat:
        return "VIET_SPECIALTY_SWEET", "Đặc sản vùng miền"
    if "me va be" in norm_cat:
        return "BABY_SKIN_CARE", "Mẹ và Bé"
    if "thu cung" in norm_cat:
        return "PET_DRY_FOOD", "Thú cưng & Văn phòng"
    if "suc khoe" in norm_cat:
        return "HEALTH_WELLNESS", "Chăm sóc sức khỏe"
    if "ve sinh" in norm_cat:
        return "HOME_CLEANING", "Vệ sinh gia đình"
    if "gia dung" in norm_cat:
        return "NOODLE_COOKWARE", "Đồ gia dụng nhỏ"
    if "ca nhan" in norm_cat:
        return "BODY_WASH", "Chăm sóc cá nhân"
    return "GENERAL_RETAIL", "Hàng tiêu dùng"


def is_pair_safety_allowed(anchor_sub_type: str, target_sub_type: str) -> bool:
    """Block 18+ alcohol recommendations on baby/youth/school/health anchors."""
    if target_sub_type == "ALCOHOL_PARTY" and anchor_sub_type in YOUTH_SAFE_SUBTYPES:
        return False
    return True


def base_sku_of(external_product_id: str) -> str:
    """Strip pack-size variant suffix `-V01` so cross-sell never suggests another pack size of the exact same item."""
    return re.sub(r"-V\d{2}$", "", (external_product_id or "").strip())


def get_complementary_links(anchor_sub_type: str) -> tuple[ComplementaryLink, ...]:
    return COMPLEMENTARY_NEED_GRAPH.get(anchor_sub_type, ())
