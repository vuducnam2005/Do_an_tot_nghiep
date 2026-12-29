"""Generate canonical, non-overlapping 220-SKU extension list (`34` existing unpublished + `186` new SKUs -> `300` active total)."""

from __future__ import annotations

import json
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
PROD_120_PATH = Path(
    r"C:\Users\vuduc\.gemini\antigravity\brain\d905856b-58aa-4cea-98e8-1f5600fa861a\scratch\prod_120_skus.json"
)
OUT_PLAN_PATH = REPO_ROOT / "data" / "commerce" / "catalog_300_plan.json"

# (category, sku, product_name, unit, pack_spec, selling_price_vnd, cost_price_vnd, is_published_online, visual_desc)
NEW_SKUS: list[tuple[str, str, str, str, str, int, int, bool, str]] = [
    # --- 1. Đồ uống (14 new: 121..134; 13 published + 1 retail-only) ---
    ("Đồ uống", "DA22-P-0121", "Nước ép ổi hộp 330ml", "hộp", "Hộp 330 ml", 15000, 10500, True, "single unbranded aseptic beverage carton of pink guava juice with small guava illustration, zero text"),
    ("Đồ uống", "DA22-P-0122", "Nước ép dứa hộp 330ml", "hộp", "Hộp 330 ml", 15500, 10800, True, "single unbranded yellow pineapple juice tetrapak carton 330ml, minimal graphic, zero text"),
    ("Đồ uống", "DA22-P-0123", "Nước ép nho tím chai 350ml", "chai", "Chai 350 ml", 18000, 12600, True, "single clear PET bottle filled with deep purple grape juice, purple cap, unbranded zero text"),
    ("Đồ uống", "DA22-P-0124", "Nước dừa đóng hộp 330ml", "hộp", "Hộp 330 ml", 19000, 13200, True, "single white and teal beverage carton of coconut water with small green coconut graphic, zero text"),
    ("Đồ uống", "DA22-P-0125", "Trà đào đóng chai 450ml", "chai", "Chai 450 ml", 13500, 9400, True, "single 450ml amber-peach tea PET bottle with peach-orange cap, blank pastel label, zero text"),
    ("Đồ uống", "DA22-P-0126", "Trà bí đao lon 320ml", "lon", "Lon 320 ml", 10500, 7200, True, "single sleek 320ml muted green aluminum beverage can with winter melon tint, unbranded zero text"),
    ("Đồ uống", "DA22-P-0127", "Nước nha đam chai 500ml", "chai", "Chai 500 ml", 14500, 9900, True, "single 500ml transparent square bottle with pale green aloe vera cubes drink, green cap, zero text"),
    ("Đồ uống", "DA22-P-0128", "Nước chanh muối chai 355ml", "chai", "Chai 355 ml", 11500, 7800, True, "single 355ml glass-look clear bottle with cloudy salted lemonade beverage and yellow cap, zero text"),
    ("Đồ uống", "DA22-P-0129", "Sữa trái cây vị cam chai 300ml", "chai", "Chai 300 ml", 12500, 8600, True, "single 300ml wide-mouth bottle with creamy orange juice milk blend, orange cap, zero text"),
    ("Đồ uống", "DA22-P-0130", "Sữa trái cây vị dâu chai 300ml", "chai", "Chai 300 ml", 12500, 8600, True, "single 300ml wide-mouth bottle with creamy pastel strawberry milk beverage, pink cap, zero text"),
    ("Đồ uống", "DA22-P-0131", "Nước tinh khiết bình 5l", "bình", "Bình 5 lít", 28000, 19500, True, "single large 5-liter clear purified water jug with blue handle cap, unbranded zero text"),
    ("Đồ uống", "DA22-P-0132", "Nước khoáng lốc 6 chai 500ml", "lốc", "Lốc 6 chai x 500 ml", 58000, 41000, True, "clear shrink-wrapped six-pack of 500ml mineral water bottles with sky blue caps, zero text"),
    ("Đồ uống", "DA22-P-0133", "Nước tăng lực lon 250ml", "lon", "Lon 250 ml", 13000, 9100, True, "single slim 250ml gold and amber metallic energy drink aluminum can, unbranded zero text"),
    ("Đồ uống", "DA22-P-0134", "Nước tinh khiết thùng 24 chai 500ml", "thùng", "Thùng 24 chai", 118000, 84000, False, "sealed clean kraft corrugated case box of 24 water bottles with simple blue droplet icon, zero text"),

    # --- 2. Sữa và sản phẩm sữa (14 new: 135..148; 13 published + 1 retail-only) ---
    ("Sữa và sản phẩm sữa", "DA22-P-0135", "Sữa tươi vị dâu lốc 4 hộp 180ml", "lốc", "Lốc 4 hộp x 180 ml", 34000, 24500, True, "four-pack shrink-wrapped pink strawberry milk cartons with small berry motif, zero text"),
    ("Sữa và sản phẩm sữa", "DA22-P-0136", "Sữa tươi vị sô cô la lốc 4 hộp 180ml", "lốc", "Lốc 4 hộp x 180 ml", 34000, 24500, True, "four-pack shrink-wrapped cocoa brown chocolate milk cartons with straw side, zero text"),
    ("Sữa và sản phẩm sữa", "DA22-P-0137", "Sữa tươi có đường lốc 4 hộp 110ml", "lốc", "Lốc 4 hộp x 110 ml", 24000, 17200, True, "compact four-pack of small 110ml white-blue dairy milk cartons, minimal clean wrap, zero text"),
    ("Sữa và sản phẩm sữa", "DA22-P-0138", "Sữa hạnh nhân hộp 1l", "hộp", "Hộp 1 lít", 54000, 39000, True, "tall 1-liter beige-cream almond milk tetrapak carton with toasted almond motif, zero text"),
    ("Sữa và sản phẩm sữa", "DA22-P-0139", "Sữa óc chó đậu đen hộp 180ml", "hộp", "Hộp 180 ml", 13500, 9500, True, "single 180ml walnut black-bean milk pouch-brick carton in warm taupe and slate blue, zero text"),
    ("Sữa và sản phẩm sữa", "DA22-P-0140", "Sữa yến mạch hộp 1l", "hộp", "Hộp 1 lít", 58000, 42000, True, "tall 1-liter minimalist oat milk carton in soft ivory and sage green, zero text"),
    ("Sữa và sản phẩm sữa", "DA22-P-0141", "Sữa chua nha đam lốc 4 hộp 100g", "lốc", "Lốc 4 hộp x 100 g", 29000, 20800, True, "2x2 four-cup tray pack of white yogurt cups with fresh light-green foil lids, zero text"),
    ("Sữa và sản phẩm sữa", "DA22-P-0142", "Sữa chua nếp cẩm hộp 100g", "hộp", "Hộp 100 g", 11000, 7900, True, "single sealed yogurt cup with deep purple-white swirl accent on lid, zero text"),
    ("Sữa và sản phẩm sữa", "DA22-P-0143", "Váng sữa hương vani vỉ 4 hộp 55g", "vỉ", "Vỉ 4 hộp x 55 g", 48000, 35000, True, "four connected mini dessert custard dairy cups in warm yellow-cream tray, zero text"),
    ("Sữa và sản phẩm sữa", "DA22-P-0144", "Bơ lạt khối 200g", "hộp", "Khối 200 g", 49000, 35500, True, "neat foil-wrapped rectangular 200g unsalted butter block in pale cream and gold wrapper, zero text"),
    ("Sữa và sản phẩm sữa", "DA22-P-0145", "Kem tươi nấu ăn hộp 250ml", "hộp", "Hộp 250 ml", 46000, 33000, True, "compact 250ml gable-top white and sky-blue cooking whipping cream carton, zero text"),
    ("Sữa và sản phẩm sữa", "DA22-P-0146", "Sữa chua uống vị cam chai 400ml", "chai", "Chai 400 ml", 26000, 18500, True, "curvy 400ml opaque white yogurt drink bottle with bright orange cap and wave band, zero text"),
    ("Sữa và sản phẩm sữa", "DA22-P-0147", "Sữa đặc tuýp 165g", "tuýp", "Tuýp 165 g", 22000, 15800, True, "squeezable white and caramel-gold condensed milk tube 165g standing cap-down, zero text"),
    ("Sữa và sản phẩm sữa", "DA22-P-0148", "Sữa tươi không đường thùng 48 hộp 180ml", "thùng", "Thùng 48 hộp", 348000, 268000, False, "clean white and royal-blue cardboard bulk carton case for 48 milk boxes, zero text"),

    # --- 3. Bánh kẹo (13 new: 149..161; 12 published + 1 retail-only) ---
    ("Bánh kẹo", "DA22-P-0149", "Bánh quy kem sô cô la gói 137g", "gói", "Gói 137 g", 23000, 16500, True, "horizontal sealed flow-pack roll of dark cocoa sandwich cream cookies in blue wrap, zero text"),
    ("Bánh kẹo", "DA22-P-0150", "Bánh quy phô mai gói 140g", "gói", "Gói 140 g", 26000, 18500, True, "sealed golden-yellow cracker sleeve pouch showing crisp square cheese crackers, zero text"),
    ("Bánh kẹo", "DA22-P-0151", "Bánh gạo vị rong biển 111g", "gói", "Gói 111 g", 24000, 17200, True, "crispy rice cracker snack pouch in fresh mint-green foil with toasted cracker window, zero text"),
    ("Bánh kẹo", "DA22-P-0152", "Bánh quế cuộn kem hộp 120g", "hộp", "Hộp 120 g", 28000, 19800, True, "small upright cylindrical cocoa wafer roll tin in rich brown and gold matte finish, zero text"),
    ("Bánh kẹo", "DA22-P-0153", "Bánh quy mè giòn hộp 150g", "hộp", "Hộp 150 g", 31000, 22400, True, "tall slim matte kraft carton box of thin sesame biscuits, minimal illustration, zero text"),
    ("Bánh kẹo", "DA22-P-0154", "Sô cô la đen thanh 90g", "thanh", "Thanh 90 g", 39000, 27800, True, "rectangular 90g dark cacao chocolate bar wrapped in textured dark brown paper band, zero text"),
    ("Bánh kẹo", "DA22-P-0155", "Kẹo sô cô la nhân hạt hộp 150g", "hộp", "Hộp 150 g", 55000, 39500, True, "faceted hexagonal gold-accent gift box containing foil-wrapped hazelnut chocolate spheres, zero text"),
    ("Bánh kẹo", "DA22-P-0156", "Snack bắp phô mai gói 50g", "gói", "Gói 50 g", 11000, 7600, True, "puffed bright orange-yellow pillow snack bag for corn cheese puffs, unbranded zero text"),
    ("Bánh kẹo", "DA22-P-0157", "Khoai tây chiên ống 110g", "lon", "Ống 110 g", 34000, 24500, True, "tall cylindrical potato crisp canister in classic warm red with clear dome cap, zero text"),
    ("Bánh kẹo", "DA22-P-0158", "Bánh phồng tôm gói 200g", "gói", "Gói 200 g", 25000, 17800, True, "clear window retail pouch filled with pale ivory uncooked prawn cracker chips, coral trim, zero text"),
    ("Bánh kẹo", "DA22-P-0159", "Kẹo ngậm gừng mật ong gói 75g", "gói", "Gói 75 g", 19000, 13400, True, "standing zip pouch in amber and honey yellow with golden lozenges window, zero text"),
    ("Bánh kẹo", "DA22-P-0160", "Mứt dẻo trái cây hộp 200g", "hộp", "Hộp 200 g", 42000, 29800, True, "clear food-grade square pet tub holding colorful sugar-coated fruit jelly cubes, zero text"),
    ("Bánh kẹo", "DA22-P-0161", "Bánh quy bơ thiếc hộp lớn 681g", "hộp", "Hộp thiếc 681 g", 168000, 124000, False, "large round royal navy embossed butter cookie tin can on studio white, zero text"),

    # --- 4. Mì và thực phẩm ăn liền (14 new: 162..175; 12 published + 2 retail-only) ---
    ("Mì và thực phẩm ăn liền", "DA22-P-0162", "Mì cay kim chi gói 80g", "gói", "Gói 80 g", 9500, 6600, True, "single instant noodle pillow pack in bold crimson-orange matte film, unbranded zero text"),
    ("Mì và thực phẩm ăn liền", "DA22-P-0163", "Mì tương đen gói 140g", "gói", "Gói 140 g", 18500, 13200, True, "thick-noodle jajang pillow packet in olive-green and black matte foil, unbranded zero text"),
    ("Mì và thực phẩm ăn liền", "DA22-P-0164", "Mì lẩu thái tôm gói 75g", "gói", "Gói 75 g", 5800, 4100, True, "single hot-and-sour prawn noodle pack in bright coral red wrap, zero text"),
    ("Mì và thực phẩm ăn liền", "DA22-P-0165", "Mì udon tươi ăn liền gói 200g", "gói", "Gói 200 g", 27000, 19200, True, "vacuum-sealed white udon noodle pouch inside clean ivory paper sleeve wrapper, zero text"),
    ("Mì và thực phẩm ăn liền", "DA22-P-0166", "Hủ tiếu nam vang gói 70g", "gói", "Gói 70 g", 9800, 6900, True, "single rice-noodle hu tieu packet in teal and cream matte foil, zero text"),
    ("Mì và thực phẩm ăn liền", "DA22-P-0167", "Bún bò Huế ăn liền gói 75g", "gói", "Gói 75 g", 11000, 7800, True, "single instant vermicelli pack in royal purple and warm gold band, zero text"),
    ("Mì và thực phẩm ăn liền", "DA22-P-0168", "Phở gà ăn liền tô 68g", "tô", "Tô 68 g", 16000, 11400, True, "round paper soup bowl pack for chicken pho in soft golden yellow wrap, sealed lid, zero text"),
    ("Mì và thực phẩm ăn liền", "DA22-P-0169", "Miến sườn heo ăn liền gói 62g", "gói", "Gói 62 g", 10500, 7400, True, "single glass noodle packet in emerald green film with translucent noodle accent, zero text"),
    ("Mì và thực phẩm ăn liền", "DA22-P-0170", "Miến phú hương lốc 5 gói", "lốc", "Lốc 5 gói", 48000, 34500, True, "five-pack bundle sleeve of instant glass noodle packets in fresh mint and orange wrap, zero text"),
    ("Mì và thực phẩm ăn liền", "DA22-P-0171", "Cháo thịt bằm ăn liền lốc 4 gói 50g", "lốc", "Lốc 4 gói x 50 g", 24000, 17000, True, "compact multi-pack bundle of four savory rice porridge pouches in warm red-cream, zero text"),
    ("Mì và thực phẩm ăn liền", "DA22-P-0172", "Mì ý sốt cà chua ăn liền hộp 115g", "hộp", "Hộp 115 g", 29000, 20800, True, "microwave-safe square plastic meal tray of instant spaghetti inside red carton sleeve, zero text"),
    ("Mì và thực phẩm ăn liền", "DA22-P-0173", "Mì ly vị hải sản 65g", "ly", "Ly 65 g", 12500, 8800, True, "tapered instant cup noodle in ocean-blue and white matte finish with foil seal lid, zero text"),
    ("Mì và thực phẩm ăn liền", "DA22-P-0174", "Mì ăn liền thùng 30 gói 75g", "thùng", "Thùng 30 gói", 129000, 96000, False, "clean rectangular cardboard carton case of 30 instant noodle packs in warm orange-kraft, zero text"),
    ("Mì và thực phẩm ăn liền", "DA22-P-0175", "Phở ăn liền thùng 24 gói 70g", "thùng", "Thùng 24 gói", 185000, 138000, False, "clean white corrugated retail case of 24 pho packs with green ribbon accent, zero text"),

    # --- 5. Gạo và ngũ cốc đóng gói (13 new: 176..188; 11 published + 2 retail-only) ---
    ("Gạo và ngũ cốc đóng gói", "DA22-P-0176", "Gạo ST25 túi 5kg", "túi", "Túi 5 kg", 175000, 136000, True, "neat upright 5kg woven rice sack bag in forest green and cream with grain motif, zero text"),
    ("Gạo và ngũ cốc đóng gói", "DA22-P-0177", "Gạo Nhật hạt tròn túi 2kg", "túi", "Túi 2 kg", 72000, 54000, True, "upright vacuum-brick clear-window 2kg bag of short round white rice grains, indigo trim, zero text"),
    ("Gạo và ngũ cốc đóng gói", "DA22-P-0178", "Gạo lứt huyết rồng túi 1kg", "túi", "Túi 1 kg", 39000, 28500, True, "standing clear-window kraft paper pouch showing dark reddish-brown dragon rice, zero text"),
    ("Gạo và ngũ cốc đóng gói", "DA22-P-0179", "Gạo lứt đen túi 1kg", "túi", "Túi 1 kg", 48000, 35000, True, "standing matte charcoal-kraft clear-window zip pouch filled with dark black rice, zero text"),
    ("Gạo và ngũ cốc đóng gói", "DA22-P-0180", "Gạo nếp cái hoa vàng túi 2kg", "túi", "Túi 2 kg", 68000, 50000, True, "upright 2kg glutinous rice pillow pouch in traditional golden-yellow and ivory trim, zero text"),
    ("Gạo và ngũ cốc đóng gói", "DA22-P-0181", "Yến mạch cán vỡ lon thiếc 400g", "lon", "Hộp thiếc 400 g", 64000, 46000, True, "cylindrical oatmeal tin canister in warm beige and oatmeal brown with oat ear motif, zero text"),
    ("Gạo và ngũ cốc đóng gói", "DA22-P-0182", "Đậu đen xanh lòng túi 500g", "túi", "Túi 500 g", 34000, 24500, True, "standing clear zip bag filled with glossy small black beans, muted green header band, zero text"),
    ("Gạo và ngũ cốc đóng gói", "DA22-P-0183", "Đậu phộng lạc nhân túi 500g", "túi", "Túi 500 g", 38000, 27500, True, "vacuum-sealed clear 500g retail pouch packed with raw pinkish-tan shelled peanuts, zero text"),
    ("Gạo và ngũ cốc đóng gói", "DA22-P-0184", "Mè trắng rang sẵn lọ 150g", "lọ", "Lọ 150 g", 32000, 23000, True, "clear glass jar with wooden-style lid filled with toasted white sesame seeds, zero text"),
    ("Gạo và ngũ cốc đóng gói", "DA22-P-0185", "Mè đen nguyên hạt túi 250g", "túi", "Túi 250 g", 36000, 26000, True, "kraft clear-window stand-up zip pouch showing tiny glossy black sesame seeds, zero text"),
    ("Gạo và ngũ cốc đóng gói", "DA22-P-0186", "Hạt chia hữu cơ túi 250g", "túi", "Túi 250 g", 59000, 42000, True, "matte white stand-up resealable bag with small window showing chia seeds, sage leaf icon, zero text"),
    ("Gạo và ngũ cốc đóng gói", "DA22-P-0187", "Gạo thơm túi lớn 10kg", "bao", "Bao 10 kg", 265000, 210000, False, "heavy stitched 10kg woven rice sack in clean white and sage green weave, zero text"),
    ("Gạo và ngũ cốc đóng gói", "DA22-P-0188", "Gạo trắng bao 25kg", "bao", "Bao 25 kg", 460000, 385000, False, "sturdy stitched 25kg plain white-and-blue agricultural rice sack upright, zero text"),

    # --- 6. Gia vị (14 new: 189..202; 12 published + 2 retail-only) ---
    ("Gia vị", "DA22-P-0189", "Dầu hào chai thủy tinh 255g", "chai", "Chai 255 g", 24000, 17200, True, "narrow-neck glass condiment bottle filled with glossy dark brown oyster sauce, gold cap, zero text"),
    ("Gia vị", "DA22-P-0190", "Dầu mè thơm chai 150ml", "chai", "Chai 150 ml", 46000, 33000, True, "slim tall clear glass bottle with golden-amber toasted sesame oil and dark red cap, zero text"),
    ("Gia vị", "DA22-P-0191", "Sa tế tôm hũ thủy tinh 90g", "hũ", "Hũ 90 g", 22000, 15800, True, "small stout clear glass jar packed with bright red chili oil satay paste, gold lid, zero text"),
    ("Gia vị", "DA22-P-0192", "Sốt ướp thịt nướng chai 200g", "chai", "Chai 200 g", 29000, 20800, True, "squat dark sauce bottle of rich barbecue marinade with copper-orange blank label band, zero text"),
    ("Gia vị", "DA22-P-0193", "Sốt mayonnaise chai bóp 260g", "chai", "Chai 260 g", 34000, 24500, True, "inverted soft cream-white squeeze bottle for mayonnaise with bright red flip-top cap, zero text"),
    ("Gia vị", "DA22-P-0194", "Mù tạt vàng tuýp 100g", "tuýp", "Tuýp 100 g", 28000, 19800, True, "clean bright mustard-yellow aluminum condiment squeeze tube standing on black cap, zero text"),
    ("Gia vị", "DA22-P-0195", "Ngũ vị hương gói 10g", "gói", "Gói 10 g", 6000, 4200, True, "small flat warm ochre foil spice sachet for five-spice powder, minimal star anise outline, zero text"),
    ("Gia vị", "DA22-P-0196", "Bột nghệ nguyên chất lọ 100g", "lọ", "Lọ 100 g", 35000, 25000, True, "clear glass spice jar showing vibrant golden-yellow ground turmeric powder, white screw lid, zero text"),
    ("Gia vị", "DA22-P-0197", "Tỏi phi giòn lọ 100g", "lọ", "Lọ 100 g", 36000, 25500, True, "clear cylindrical PET jar packed with crispy golden-fried sliced garlic chips, black cap, zero text"),
    ("Gia vị", "DA22-P-0198", "Hành phi giòn hộp 120g", "hộp", "Hộp 120 g", 38000, 27000, True, "sealed clear food jar filled with golden crispy fried shallots, dark brown lid, zero text"),
    ("Gia vị", "DA22-P-0199", "Đường phèn túi 500g", "túi", "Túi 500 g", 26000, 18500, True, "translucent heavy retail pouch filled with pale golden natural rock sugar crystals, zero text"),
    ("Gia vị", "DA22-P-0200", "Đường nâu túi 500g", "túi", "Túi 500 g", 24000, 17000, True, "warm kraft-and-clear stand-up pouch showing moist rich golden-brown cane sugar, zero text"),
    ("Gia vị", "DA22-P-0201", "Dầu ăn can lớn 5l", "can", "Can 5 lít", 225000, 178000, False, "heavy translucent 5-liter plastic jerrycan filled with clear golden cooking oil, yellow cap, zero text"),
    ("Gia vị", "DA22-P-0202", "Nước mắm thùng 6 chai 500ml", "thùng", "Thùng 6 chai", 215000, 168000, False, "clean brown corrugated retail case of six fish sauce bottles, minimal drop motif, zero text"),

    # --- 7. Đồ hộp (13 new: 203..215; 12 published + 1 retail-only) ---
    ("Đồ hộp", "DA22-P-0203", "Cá mòi sốt cà chua hộp 155g", "hộp", "Hộp 155 g", 22000, 15800, True, "oval flat tin can wrapped in warm red-cream paper label showing sardine contour, zero text"),
    ("Đồ hộp", "DA22-P-0204", "Cá thu sốt cà hộp 175g", "hộp", "Hộp 175 g", 27000, 19200, True, "round low steel tin can in deep navy and crimson paper wrap with mackerel graphic, zero text"),
    ("Đồ hộp", "DA22-P-0205", "Thịt bò hầm đóng hộp 170g", "hộp", "Hộp 170 g", 44000, 32000, True, "sturdy cylindrical canned stew beef tin in burgundy and gold paper wrapper, zero text"),
    ("Đồ hộp", "DA22-P-0206", "Thịt heo hầm đậu hộp 180g", "hộp", "Hộp 180 g", 36000, 26000, True, "round tin can in warm terracotta paper wrap with ring-pull top lid, zero text"),
    ("Đồ hộp", "DA22-P-0207", "Bò kho đóng hộp 200g", "hộp", "Hộp 200 g", 46000, 33000, True, "canned beef stew tin in burnt orange and ivory wrap with easy-open tab lid, zero text"),
    ("Đồ hộp", "DA22-P-0208", "Hạt sen nước đường hộp 565g", "hộp", "Hộp 565 g", 42000, 30000, True, "tall steel dessert tin can in delicate pastel lotus-pink and mint wrap, zero text"),
    ("Đồ hộp", "DA22-P-0209", "Vải thiều ngâm đường hộp 565g", "hộp", "Hộp 565 g", 45000, 32500, True, "tall canned lychee tin in ruby red and white paper band with lychee silhouette, zero text"),
    ("Đồ hộp", "DA22-P-0210", "Đào ngâm hộp 820g", "hộp", "Hộp 820 g", 58000, 42000, True, "large 820g tall canned peach tin in sunny apricot-yellow paper band, zero text"),
    ("Đồ hộp", "DA22-P-0211", "Sốt cà chua pasta hũ 350g", "hũ", "Hũ 350 g", 49000, 35000, True, "clear glass jar filled with vibrant chunky red tomato basil pasta sauce, matte black lid, zero text"),
    ("Đồ hộp", "DA22-P-0212", "Kim chi cải thảo hũ 500g", "hũ", "Hũ 500 g", 54000, 39000, True, "clear wide-mouth pet jar packed with spicy red fermented napa kimchi, white seal cap, zero text"),
    ("Đồ hộp", "DA22-P-0213", "Măng chua ngâm lọ 450g", "lọ", "Lọ 450 g", 29000, 20500, True, "clear glass jar containing sliced pickled ivory bamboo shoots in brine, gold cap, zero text"),
    ("Đồ hộp", "DA22-P-0214", "Ô liu đen tách hạt lọ 240g", "lọ", "Lọ 240 g", 52000, 37500, True, "tall slim glass jar holding glossy pitted black olives in clear brine, dark olive lid, zero text"),
    ("Đồ hộp", "DA22-P-0215", "Cá hộp lốc 6 hộp 155g", "lốc", "Lốc 6 hộp x 155 g", 118000, 88000, False, "multi-pack sleeve wrapping six flat oval sardine tins together in clean red-kraft band, zero text"),

    # --- 8. Chăm sóc cá nhân (14 new: 216..229; 12 published + 2 retail-only) ---
    ("Chăm sóc cá nhân", "DA22-P-0216", "Dầu gội thảo dược chai 500ml", "chai", "Chai 500 ml", 115000, 84000, True, "500ml dark botanical-green pump bottle for herbal shampoo with minimal leaf shape, zero text"),
    ("Chăm sóc cá nhân", "DA22-P-0217", "Sữa rửa mặt tuýp 100g", "tuýp", "Tuýp 100 g", 68000, 48000, True, "clean mint-and-white 100g facial cleanser squeeze tube standing cap-down, zero text"),
    ("Chăm sóc cá nhân", "DA22-P-0218", "Nước tẩy trang chai 400ml", "chai", "Chai 400 ml", 125000, 90000, True, "400ml crystal-clear cylinder micellar water bottle with soft blush pink flip cap, zero text"),
    ("Chăm sóc cá nhân", "DA22-P-0219", "Kem chống nắng tuýp 50ml", "tuýp", "Tuýp 50 ml", 145000, 102000, True, "sleek 50ml warm yellow-ivory sunscreen squeeze bottle with orange cap, zero text"),
    ("Chăm sóc cá nhân", "DA22-P-0220", "Sữa dưỡng thể chai vòi 400ml", "chai", "Chai 400 ml", 118000, 85000, True, "400ml pearlescent cream pump bottle for body lotion in pale peach accent, zero text"),
    ("Chăm sóc cá nhân", "DA22-P-0221", "Dung dịch rửa tay khô chai 250ml", "chai", "Chai 250 ml", 49000, 34500, True, "250ml clear gel hand sanitizer pump dispenser bottle filled with pale teal clear gel, zero text"),
    ("Chăm sóc cá nhân", "DA22-P-0222", "Nước rửa tay chai vòi 500ml", "chai", "Chai 500 ml", 62000, 44000, True, "500ml rounded pearlescent milky green liquid hand soap pump bottle, zero text"),
    ("Chăm sóc cá nhân", "DA22-P-0223", "Chỉ nha khoa hộp 50m", "hộp", "Hộp 50 m", 34000, 23800, True, "pocket-size glossy white square dental floss dispenser case with mint flap, zero text"),
    ("Chăm sóc cá nhân", "DA22-P-0224", "Khăn mặt nén gói 20 viên", "gói", "Gói 20 viên", 39000, 27500, True, "matte clear-window pouch holding stacked small white coin compressed facial towels, zero text"),
    ("Chăm sóc cá nhân", "DA22-P-0225", "Băng vệ sinh ban ngày gói 8 miếng", "gói", "Gói 8 miếng", 24000, 17000, True, "compact sealed pastel sky-blue and white personal hygiene pad pack, clean floral motif, zero text"),
    ("Chăm sóc cá nhân", "DA22-P-0226", "Dầu gội sạch gàu chai 330ml", "chai", "Chai 330 ml", 88000, 63000, True, "330ml cool arctic-blue opaque shampoo bottle with white flip lid, zero text"),
    ("Chăm sóc cá nhân", "DA22-P-0227", "Sữa tắm thư giãn chai 500ml", "chai", "Chai 500 ml", 98000, 70000, True, "500ml pastel lavender opaque body wash bottle with smooth pump dispenser, zero text"),
    ("Chăm sóc cá nhân", "DA22-P-0228", "Bàn chải đánh răng hộp 4 chiếc", "hộp", "Hộp 4 chiếc", 64000, 44000, False, "retail blister card holding four assorted pastel-colored minimalist toothbrushes, zero text"),
    ("Chăm sóc cá nhân", "DA22-P-0229", "Sữa tắm túi nạp lại 900ml", "túi", "Túi 900 ml", 122000, 89000, False, "900ml spouted stand-up refill pouch in clean white and turquoise for body wash, zero text"),

    # --- 9. Vệ sinh gia đình (14 new: 230..243; 12 published + 2 retail-only) ---
    ("Vệ sinh gia đình", "DA22-P-0230", "Nước tẩy trang trí kính bình xịt 580ml", "chai", "Bình xịt 580 ml", 36000, 25500, True, "clear trigger spray bottle filled with sky-blue glass cleaner liquid, white spray head, zero text"),
    ("Vệ sinh gia đình", "DA22-P-0231", "Nước tẩy nhà bếp bình xịt 500ml", "chai", "Bình xịt 500 ml", 48000, 34000, True, "white opaque trigger spray bottle with fresh citrus-orange accent handle for kitchen degreaser, zero text"),
    ("Vệ sinh gia đình", "DA22-P-0232", "Xịt phòng hương sả chanh chai 280ml", "chai", "Chai 280 ml", 42000, 29500, True, "slim tall aluminum aerosol air freshener spray can in lime green and ivory matte finish, zero text"),
    ("Vệ sinh gia đình", "DA22-P-0233", "Viên treo bồn cầu vỉ 2 viên", "vỉ", "Vỉ 2 viên", 39000, 27500, True, "clean clear blister card containing two blue-green toilet rim block cages, zero text"),
    ("Vệ sinh gia đình", "DA22-P-0234", "Nước giặt cửa trước can 3.6l", "can", "Can 3.6 lít", 165000, 122000, True, "sturdy 3.6L ergonomic handle laundry detergent jug in cobalt-teal white finish, zero text"),
    ("Vệ sinh gia đình", "DA22-P-0235", "Nước xả vải túi 3.2l", "túi", "Túi 3.2 lít", 138000, 102000, True, "large spouted stand-up refill pouch in pastel violet-pink for fabric softener, zero text"),
    ("Vệ sinh gia đình", "DA22-P-0236", "Giấy lau bếp cuộn đôi 2 cuộn", "lốc", "Lốc 2 cuộn", 44000, 31500, True, "clear shrink-wrapped two-roll pack of thick embossed white kitchen paper towels, zero text"),
    ("Vệ sinh gia đình", "DA22-P-0237", "Khăn giấy rút lốc 3 gói 300 tờ", "lốc", "Lốc 3 gói", 52000, 37000, True, "bundled three-pack of soft white facial tissue pouches in mint pastel film, zero text"),
    ("Vệ sinh gia đình", "DA22-P-0238", "Nước rửa chén hương chanh túi 1.5l", "túi", "Túi 1.5 lít", 54000, 39000, True, "1.5L spouted refill pouch in bright lime yellow-green for dishwashing liquid, zero text"),
    ("Vệ sinh gia đình", "DA22-P-0239", "Túi thơm khử mùi tủ quần áo gói 3 túi", "gói", "Gói 3 túi", 38000, 26500, True, "set of three small linen-textured lavender wardrobe scent sachets in clean wrap, zero text"),
    ("Vệ sinh gia đình", "DA22-P-0240", "Bột thông cống lọ 300g", "lọ", "Lọ 300 g", 34000, 24000, True, "sturdy white child-safe screw-cap HDPE canister of drain cleaner powder with orange band, zero text"),
    ("Vệ sinh gia đình", "DA22-P-0241", "Cọ rửa bát cán dài chiếc", "chiếc", "Chiếc", 25000, 16800, True, "minimalist white-and-sage-green long-handle dishwashing brush standing upright, zero text"),
    ("Vệ sinh gia đình", "DA22-P-0242", "Giấy vệ sinh túi đại 12 cuộn", "túi", "Túi 12 cuộn", 98000, 72000, False, "tidy compact sealed wrap pack showing twelve white toilet tissue rolls with blue accent trim, zero text"),
    ("Vệ sinh gia đình", "DA22-P-0243", "Nước lau sàn can lớn 3.8l", "can", "Can 3.8 lít", 112000, 84000, False, "large 3.8-liter clear white handle jug filled with emerald floor cleaner liquid, zero text"),

    # --- 10. Đồ gia dụng nhỏ (13 new: 244..256; 11 published + 2 retail-only) ---
    ("Đồ gia dụng nhỏ", "DA22-P-0244", "Màng bọc thực phẩm cuộn 30cm x 30m", "hộp", "Hộp 30 m", 32000, 22500, True, "long slim white cardboard dispenser box for clear kitchen cling wrap with pale green edge, zero text"),
    ("Đồ gia dụng nhỏ", "DA22-P-0245", "Giấy nến nướng bánh cuộn 5m", "hộp", "Hộp 5 m", 28000, 19500, True, "slim matte kraft dispenser carton box containing unbleached parchment baking paper roll, zero text"),
    ("Đồ gia dụng nhỏ", "DA22-P-0246", "Giấy bạc bọc thực phẩm cuộn 5m", "hộp", "Hộp 5 m", 34000, 24000, True, "sleek silver-grey matte carton dispenser box for aluminum foil roll, zero text"),
    ("Đồ gia dụng nhỏ", "DA22-P-0247", "Kéo nhà bếp inox chiếc", "chiếc", "Chiếc", 49000, 34000, True, "pair of sturdy stainless steel kitchen shears with matte forest-green ergonomic handles, zero text"),
    ("Đồ gia dụng nhỏ", "DA22-P-0248", "Rổ nhựa rửa rau vừa chiếc", "chiếc", "Chiếc", 36000, 24800, True, "clean matte pastel-sage plastic kitchen colander basket with side handles, zero text"),
    ("Đồ gia dụng nhỏ", "DA22-P-0249", "Bình nước thể thao nhựa 750ml", "chiếc", "Chiếc 750 ml", 68000, 47000, True, "frosted translucent 750ml reusable tritan water bottle with charcoal flip lid and carry loop, zero text"),
    ("Đồ gia dụng nhỏ", "DA22-P-0250", "Hộp cơm giữ nhiệt 2 ngăn chiếc", "chiếc", "Chiếc", 145000, 102000, True, "sleek matte off-white and olive-green two-tier bento lunch box with silicone strap, zero text"),
    ("Đồ gia dụng nhỏ", "DA22-P-0251", "Đũa tre tự nhiên vỉ 10 đôi", "vỉ", "Vỉ 10 đôi", 42000, 29000, True, "tidy bundle sleeve holding ten pairs of smooth natural bamboo chopsticks, zero text"),
    ("Đồ gia dụng nhỏ", "DA22-P-0252", "Muỗng canh inox vỉ 3 chiếc", "vỉ", "Vỉ 3 chiếc", 45000, 31000, True, "set of three polished stainless steel soup spoons neatly aligned side by side, zero text"),
    ("Đồ gia dụng nhỏ", "DA22-P-0253", "Khay làm đá viên có nắp chiếc", "chiếc", "Chiếc", 32000, 22000, True, "soft pastel-blue silicone ice cube tray with matching fitted translucent lid, zero text"),
    ("Đồ gia dụng nhỏ", "DA22-P-0254", "Ổ cắm điện 3 chấu dây 3m", "chiếc", "Chiếc 3 m", 118000, 84000, True, "minimalist white 3-outlet surge power strip with coiled white cord, studio look, zero text"),
    ("Đồ gia dụng nhỏ", "DA22-P-0255", "Bộ hộp thực phẩm tủ lạnh 3 hộp", "bộ", "Bộ 3 hộp", 108000, 76000, False, "nested set of three clear glass food storage containers with locking mint silicone lids, zero text"),
    ("Đồ gia dụng nhỏ", "DA22-P-0256", "Chổi quét nhà kèm hốt rác bộ", "bộ", "Bộ 1 chổi 1 hốt", 135000, 96000, False, "minimalist cream-white upright broom and folding dustpan set standing neatly together, zero text"),

    # --- 11. Trà và cà phê (NEW category, 25 new: 257..281; 23 published + 2 retail-only) ---
    ("Trà và cà phê", "DA22-P-0257", "Cà phê hòa tan 3 trong 1 hộp 20 gói", "hộp", "Hộp 20 gói x 17 g", 68000, 48000, True, "upright warm espresso-brown paper carton box for 20 instant 3-in-1 coffee sachets, zero text"),
    ("Trà và cà phê", "DA22-P-0258", "Cà phê đen hòa tan hộp 15 gói", "hộp", "Hộp 15 gói x 2 g", 44000, 31000, True, "sleek matte black and copper-gold rectangular box of instant black coffee sticks, zero text"),
    ("Trà và cà phê", "DA22-P-0259", "Cà phê sữa đá hòa tan hộp 10 gói", "hộp", "Hộp 10 gói x 22 g", 49000, 35000, True, "vertical caramel-cream and brown retail carton box for iced milk coffee sachets, zero text"),
    ("Trà và cà phê", "DA22-P-0260", "Cà phê rang xay phin gói 250g", "gói", "Gói 250 g", 79000, 56000, True, "standing matte bronze foil gusset coffee bag 250g with roasted coffee bean motif, zero text"),
    ("Trà và cà phê", "DA22-P-0261", "Cà phê hạt Arabica rang mộc gói 250g", "gói", "Gói 250 g", 118000, 84000, True, "standing craft matte ivory coffee bag with degassing valve and subtle bean graphic, zero text"),
    ("Trà và cà phê", "DA22-P-0262", "Cà phê phin giấy nhỏ giọt hộp 10 gói", "hộp", "Hộp 10 gói", 95000, 68000, True, "minimalist charcoal box containing drip bag coffee sachets alongside small filter ear icon, zero text"),
    ("Trà và cà phê", "DA22-P-0263", "Cà phê muối hòa tan hộp 10 gói", "hộp", "Hộp 10 gói x 20 g", 54000, 38500, True, "vertical sea-foam and caramel-beige coffee box with cream foam cup motif, zero text"),
    ("Trà và cà phê", "DA22-P-0264", "Trà xanh túi lọc hộp 25 túi", "hộp", "Hộp 25 túi", 36000, 25500, True, "crisp square emerald-green and white cardboard tea bag box, tea leaf silhouette, zero text"),
    ("Trà và cà phê", "DA22-P-0265", "Trà đen túi lọc hộp 25 túi", "hộp", "Hộp 25 túi", 38000, 27000, True, "square warm amber-orange tea bag box with minimalist teacup outline, zero text"),
    ("Trà và cà phê", "DA22-P-0266", "Trà hoa nhài hộp giấy 100g", "hộp", "Hộp 100 g", 48000, 34000, True, "small upright cylindrical sage-and-white tea canister decorated with tiny white jasmine blossoms, zero text"),
    ("Trà và cà phê", "DA22-P-0267", "Trà ô long lá khô gói 100g", "gói", "Gói 100 g", 69000, 49000, True, "vacuum-sealed emerald-teal foil tea brick pouch inside clean paper band, zero text"),
    ("Trà và cà phê", "DA22-P-0268", "Trà hoa cúc khô lọ thủy tinh 50g", "lọ", "Lọ 50 g", 64000, 45000, True, "clear round glass apothecary jar filled with whole dried yellow chamomile blossoms, cork lid, zero text"),
    ("Trà và cà phê", "DA22-P-0269", "Trà gừng hòa tan hộp 10 gói", "hộp", "Hộp 10 gói x 15 g", 39000, 27500, True, "warm ginger-amber retail carton box showing minimal ginger root illustration, zero text"),
    ("Trà và cà phê", "DA22-P-0270", "Trà atiso túi lọc hộp 20 túi", "hộp", "Hộp 20 túi", 42000, 29500, True, "clean botanical purple-and-ivory artichoke tea box with simple bud illustration, zero text"),
    ("Trà và cà phê", "DA22-P-0271", "Trà đào hòa tan hộp 14 gói", "hộp", "Hộp 14 gói x 15 g", 46000, 32500, True, "pastel peach-orange rectangular instant fruit tea box with minimal sliced peach motif, zero text"),
    ("Trà và cà phê", "DA22-P-0272", "Trà chanh sả hòa tan hộp 12 gói", "hộp", "Hộp 12 gói x 15 g", 44000, 31000, True, "fresh citrus lime-yellow tea packet box with simple lemon and lemongrass stalk shape, zero text"),
    ("Trà và cà phê", "DA22-P-0273", "Bột trà xanh matcha túi zip 100g", "túi", "Túi 100 g", 78000, 55000, True, "small matte matcha-green stand-up foil zip pouch with bright green powder spoon accent, zero text"),
    ("Trà và cà phê", "DA22-P-0274", "Bột ca cao nguyên chất hộp 200g", "hộp", "Hộp 200 g", 74000, 52000, True, "matte deep cocoa-brown cylindrical cocoa powder tin canister with metallic lid, zero text"),
    ("Trà và cà phê", "DA22-P-0275", "Bột sô cô la pha sữa hộp 300g", "hộp", "Hộp 300 g", 62000, 44000, True, "smooth oval amber-brown and cream chocolate malt powder jar with flip lid, zero text"),
    ("Trà và cà phê", "DA22-P-0276", "Trà sữa hòa tan gói túi 5 gói", "túi", "Túi 5 gói x 22 g", 39000, 27500, True, "compact cream-caramel stand-up pouch holding milk tea sachets, minimal pearl tea outline, zero text"),
    ("Trà và cà phê", "DA22-P-0277", "Trà sen túi lọc hộp 20 túi", "hộp", "Hộp 20 túi", 45000, 32000, True, "serene pink lotus tea box on white background with delicate lotus petal graphic, zero text"),
    ("Trà và cà phê", "DA22-P-0278", "Bột kem béo pha cà phê lọ 400g", "lọ", "Lọ 400 g", 58000, 41000, True, "tall slim matte cream non-dairy creamer jar with golden cap, minimal swirl mark, zero text"),
    ("Trà và cà phê", "DA22-P-0279", "Cà phê rang xay Robusta gói 500g", "gói", "Gói 500 g", 132000, 96000, True, "500g deep espresso matte foil coffee pouch standing tall cleanly, zero text"),
    ("Trà và cà phê", "DA22-P-0280", "Cà phê hòa tan bịch lớn 50 gói", "túi", "Túi 50 gói", 148000, 110000, False, "large upright retail coffee bulk pouch in rich brown and gold film for 50 sticks, zero text"),
    ("Trà và cà phê", "DA22-P-0281", "Trà xanh thái nguyên hộp lớn 500g", "hộp", "Hộp 500 g", 195000, 145000, False, "tall dark-green tin tea caddy canister storing 500g loose green tea leaves, zero text"),

    # --- 12. Thực phẩm khô (NEW category, 25 new: 282..306; 23 published + 2 retail-only) ---
    ("Thực phẩm khô", "DA22-P-0282", "Mộc nhĩ khô gói 100g", "gói", "Gói 100 g", 28000, 19800, True, "clear retail zip pouch showing dried dark wood-ear mushrooms neatly packed, beige top band, zero text"),
    ("Thực phẩm khô", "DA22-P-0283", "Nấm hương khô gói 100g", "gói", "Gói 100 g", 48000, 34000, True, "clear stand-up pouch showing whole dried brown shiitake mushroom caps cleanly arranged, zero text"),
    ("Thực phẩm khô", "DA22-P-0284", "Tôm khô loại vừa hộp 100g", "hộp", "Hộp 100 g", 89000, 64000, True, "clear vacuum-sealed food tray tub filled with bright orange-pink dried shrimp, zero text"),
    ("Thực phẩm khô", "DA22-P-0285", "Rong biển nấu canh gói 50g", "gói", "Gói 50 g", 34000, 24000, True, "upright dark emerald zip pouch for dried wakame soup seaweed with subtle leaf silhouette, zero text"),
    ("Thực phẩm khô", "DA22-P-0286", "Lá rong biển cuộn cơm gói 10 lá", "gói", "Gói 10 lá", 36000, 25500, True, "flat square black-and-green resealable foil packet holding crisp sushi nori sheets, zero text"),
    ("Thực phẩm khô", "DA22-P-0287", "Miến dong khô truyền thống gói 300g", "gói", "Gói 300 g", 32000, 22500, True, "clear banded retail sleeve showing neatly folded translucent grey dried canna glass noodles, zero text"),
    ("Thực phẩm khô", "DA22-P-0288", "Bánh đa nem gói 30 lá 250g", "gói", "Gói 250 g", 24000, 17000, True, "flat round clear package holding stack of crisp translucent rice paper wrappers, zero text"),
    ("Thực phẩm khô", "DA22-P-0289", "Bún khô gạo tẻ gói 400g", "gói", "Gói 400 g", 26000, 18500, True, "clear window vertical bag displaying straight white dried rice vermicelli bundles, zero text"),
    ("Thực phẩm khô", "DA22-P-0290", "Phở khô sợi dẹt gói 400g", "gói", "Gói 400 g", 28000, 19800, True, "upright clear retail packet holding neatly folded flat white dried pho noodles, zero text"),
    ("Thực phẩm khô", "DA22-P-0291", "Mì trứng sợi tròn gói 300g", "gói", "Gói 300 g", 25000, 17800, True, "clear-window warm yellow package showing coiled nests of golden dried egg noodles, zero text"),
    ("Thực phẩm khô", "DA22-P-0292", "Nui ống vàng gói 400g", "gói", "Gói 400 g", 27000, 19200, True, "standing clear-window pouch filled with ribbed golden-yellow pasta macaroni tubes, zero text"),
    ("Thực phẩm khô", "DA22-P-0293", "Mì Ý sợi dài gói 500g", "gói", "Gói 500 g", 38000, 27000, True, "long slim clear-window navy-and-cream package filled with straight golden spaghetti sticks, zero text"),
    ("Thực phẩm khô", "DA22-P-0294", "Đậu hũ ky khô gói 150g", "gói", "Gói 150 g", 34000, 24000, True, "flat clear retail bag containing crisp folded golden dried tofu skin sheets, zero text"),
    ("Thực phẩm khô", "DA22-P-0295", "Hạt điều rang muối hộp 250g", "hộp", "Hộp 250 g", 84000, 60000, True, "clear cylindrical plastic pet jar filled with roasted whole ivory-golden cashews, bronze lid, zero text"),
    ("Thực phẩm khô", "DA22-P-0296", "Táo đỏ khô túi 250g", "túi", "Túi 250 g", 46000, 33000, True, "clear-window kraft stand-up zip pouch showing glossy dark red dried jujube fruits, zero text"),
    ("Thực phẩm khô", "DA22-P-0297", "Kỷ tử khô hũ 150g", "hũ", "Hũ 150 g", 58000, 41000, True, "clear small plastic spice jar packed with bright ruby-red dried goji berries, white cap, zero text"),
    ("Thực phẩm khô", "DA22-P-0298", "Hạt sen khô túi 250g", "túi", "Túi 250 g", 64000, 45000, True, "clear vacuum retail bag filled with round ivory dried lotus seeds, zero text"),
    ("Thực phẩm khô", "DA22-P-0299", "Chà bông heo hộp 100g", "hộp", "Hộp 100 g", 52000, 37000, True, "clear tamper-sealed deli jar filled with fluffy golden shredded pork floss, red lid, zero text"),
    ("Thực phẩm khô", "DA22-P-0300", "Khô gà lá chanh túi 150g", "túi", "Túi 150 g", 49000, 35000, True, "standing kraft clear-window pouch showing spiced shredded dried chicken and lime leaf flecks, zero text"),
    ("Thực phẩm khô", "DA22-P-0301", "Cơm cháy chà bông túi 200g", "túi", "Túi 200 g", 44000, 31000, True, "upright clear retail zip bag holding crispy golden rice crackers topped with pork floss, zero text"),
    ("Thực phẩm khô", "DA22-P-0302", "Nho khô vàng hộp 200g", "hộp", "Hộp 200 g", 45000, 32000, True, "compact rectangular warm-purple paper carton tub of golden sun-dried raisins, zero text"),
    ("Thực phẩm khô", "DA22-P-0303", "Bột chiên giòn gói 150g", "gói", "Gói 150 g", 11000, 7800, True, "standing cream-and-coral 150g crispy tempura batter flour retail packet, minimal tempura shape, zero text"),
    ("Thực phẩm khô", "DA22-P-0304", "Bột năng túi 400g", "túi", "Túi 400 g", 18000, 12800, True, "clean white and cobalt matte 400g tapioca starch pouch, minimal cassava root motif, zero text"),
    ("Thực phẩm khô", "DA22-P-0305", "Nấm đông cô khô túi lớn 500g", "túi", "Túi 500 g", 215000, 160000, False, "large clear bulk zip bag filled with thick-cap dried shiitake mushrooms, brown header seal, zero text"),
    ("Thực phẩm khô", "DA22-P-0306", "Mực khô loại vừa túi 300g", "túi", "Túi 300 g", 265000, 198000, False, "vacuum-sealed clear 300g flat pouch holding clean pale whole dried squid, zero text"),
]

# Visual studio descriptions for the 34 EXISTING ACTIVE unpublished SKUs (keep name/unit/price/category from DB)
EXISTING_34_VISUALS: dict[str, str] = {
    "DA22-P-0008": "single sleek 330ml lime-green aluminum soda can with sparkling citrus bubbles graphic, zero text",
    "DA22-P-0009": "single 500ml clear mineral water bottle with pale aqua tint and chrome-blue cap, zero text",
    "DA22-P-0012": "single 350ml amber herbal tea bottle in soft sage-beige wrap with herb leaf icon, zero text",
    "DA22-P-0020": "single 200ml warm beige aseptic soy milk tetrapak box with soybean graphic, zero text",
    "DA22-P-0023": "single matte cream and sky-blue 400g powdered milk tin can with scoop contour, zero text",
    "DA22-P-0024": "four-pack shrink sleeve holding 4 tiny probiotic fermented dairy bottles in cream and red, zero text",
    "DA22-P-0029": "standing cool mint-blue foil pouch filled with translucent green peppermint hard candies, zero text",
    "DA22-P-0032": "single sealed soft golden sponge cake flow-pack in warm yellow and cream wrapper, zero text",
    "DA22-P-0034": "compact emerald-green seaweed crispy snack packet with roasted nori sheet shape, zero text",
    "DA22-P-0035": "colorful matte pastel pillow pouch with clear window showing fruit gummy candies, zero text",
    "DA22-P-0043": "flat instant rice porridge packet in warm peach-cream wrap showing porcelain porridge bowl shape, zero text",
    "DA22-P-0046": "wide round red-and-gold sealed instant noodle bowl tub on studio white, zero text",
    "DA22-P-0048": "tall cup-style white and pastel-yellow porridge cup with snap lid, zero text",
    "DA22-P-0055": "upright colorful matte breakfast cereal carton box in sunny orange and cream, corn flake silhouette, zero text",
    "DA22-P-0056": "vertical warm grain-beige box for nutritional multigrain drink powder sachets, zero text",
    "DA22-P-0058": "standing clear-window retail pouch filled with vibrant split-or-whole green mung beans, zero text",
    "DA22-P-0059": "standing clear-window retail pouch filled with glossy small dark red adzuki beans, zero text",
    "DA22-P-0067": "neat 400g savory seasoning pouch in warm vermilion-red matte film with crystal salt outline, zero text",
    "DA22-P-0070": "single tall 500ml clear glass bottle of pale golden rice vinegar with burgundy cap, zero text",
    "DA22-P-0072": "compact 200g orange-and-ivory seasoning salt packet on studio white, zero text",
    "DA22-P-0080": "cylindrical steel canned soup tin in warm cream and sage label band, zero text",
    "DA22-P-0081": "clear glass jar packed with crisp sliced green pickled gherkins in clear brine, emerald cap, zero text",
    "DA22-P-0083": "round 400g steel tin can in fresh pea-green paper band showing green pea pod contour, zero text",
    "DA22-P-0084": "round 300g easy-open canned porridge tin in soft teal-ivory paper wrap, zero text",
    "DA22-P-0092": "retail blister card holding two clean charcoal-and-teal disposable razor handles, zero text",
    "DA22-P-0095": "compact inverted 50ml crisp white roll-on deodorant bottle with ocean blue cap, zero text",
    "DA22-P-0096": "clear cylindrical snap-lid storage box tightly packed with neat white cotton swabs, zero text",
    "DA22-P-0104": "three-pack stacked yellow-and-green dual-sided scouring kitchen sponges in clear wrap, zero text",
    "DA22-P-0105": "upright black perforated roll of 20 trash bags banded in clean lime paper wrap, zero text",
    "DA22-P-0108": "pair of textured powder-free pale mint rubber household cleaning gloves folded neatly, zero text",
    "DA22-P-0115": "clean translucent teal disposable flint pocket lighter standing upright, metallic top, zero text",
    "DA22-P-0116": "folded set of two waffle-weave sage-and-white cotton kitchen dish towels in kraft belly band, zero text",
    "DA22-P-0118": "clear perforated tear-off roll of food storage bags in tidy white-and-blue sleeve, zero text",
    "DA22-P-0120": "neat coiled roll of white woven polypropylene tying twine in clear shrink band, zero text",
}


def main() -> int:
    existing = json.loads(PROD_120_PATH.read_text("utf-8"))
    by_sku = {r["sku"]: r for r in existing}
    existing_names_norm = {r["product_name"].strip().lower() for r in existing}

    unpub_34 = [r for r in existing if r["status"] == "ACTIVE" and not r["is_pub"]]
    assert len(unpub_34) == 34, f"Expected 34 unpublished active SKUs, got {len(unpub_34)}"
    assert len(NEW_SKUS) == 186, f"Expected 186 new SKUs, got {len(NEW_SKUS)}"

    all_220: list[dict] = []
    for r in sorted(unpub_34, key=lambda x: x["sku"]):
        sku = r["sku"]
        assert sku in EXISTING_34_VISUALS, f"Missing visual desc for {sku}"
        all_220.append(
            {
                "action": "PUBLISH_EXISTING",
                "category": r["category"],
                "sku": sku,
                "product_name": r["product_name"],
                "unit": r["unit"],
                "pack_spec": r["pack_spec"],
                "selling_price_vnd": int(float(r["selling_price"])),
                "cost_price_vnd": int(float(r["cost_price"])) if r["cost_price"] is not None else None,
                "is_published_online": True,
                "visual_desc": EXISTING_34_VISUALS[sku],
            }
        )

    seen_new_skus: set[str] = set()
    for cat, sku, name, unit, pack_spec, sell_vnd, cost_vnd, pub, vdesc in NEW_SKUS:
        assert sku not in by_sku, f"Collision with existing SKU {sku}"
        assert sku not in seen_new_skus, f"Duplicate new SKU {sku}"
        assert name.strip().lower() not in existing_names_norm, f"Duplicate product name: {name}"
        existing_names_norm.add(name.strip().lower())
        seen_new_skus.add(sku)
        all_220.append(
            {
                "action": "CREATE_NEW",
                "category": cat,
                "sku": sku,
                "product_name": name,
                "unit": unit,
                "pack_spec": pack_spec,
                "selling_price_vnd": sell_vnd,
                "cost_price_vnd": cost_vnd,
                "is_published_online": pub,
                "visual_desc": vdesc,
            }
        )

    pub_new = sum(1 for x in all_220 if x["action"] == "CREATE_NEW" and x["is_published_online"])
    retail_only_new = sum(1 for x in all_220 if x["action"] == "CREATE_NEW" and not x["is_published_online"])
    assert pub_new == 166 and retail_only_new == 20, f"Unexpected counts pub_new={pub_new}, retail_only={retail_only_new}"

    out = {
        "schema_version": "1.0",
        "data_classification": "DEMO_SYNTHETIC_DATA",
        "existing_active_published": 80,
        "existing_active_to_publish": 34,
        "new_active_published": pub_new,
        "new_active_retail_only": retail_only_new,
        "target_active_skus_total": 300,
        "target_published_online_total": 80 + 34 + pub_new,
        "items_to_prepare": all_220,
    }
    OUT_PLAN_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUT_PLAN_PATH.write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({k: v for k, v in out.items() if k != "items_to_prepare"}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
