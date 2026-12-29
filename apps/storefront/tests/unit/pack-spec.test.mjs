import test from "node:test";
import assert from "node:assert/strict";
import { describeSoldPack, formatPackSpecDisplay } from "../../src/lib/pack-spec.ts";

test("single item shows volume/unit cleanly without pretending to be multipack", () => {
  const res = formatPackSpecDisplay({
    productName: "Bình nước thể thao nhựa Tritan LocknLock 750ml",
    packSpec: "Chiếc 750 ml",
    unit: "chiếc",
  });
  assert.equal(res.isMultiPack, false);
  assert.equal(res.quantityPerPackage, 1);
  assert.equal(res.badgeLabel, "Chiếc 750ml");
  assert.equal(res.priceUnitLabel, "chiếc");
});

test("set of 4 and combo of 10 show full pack unit next to price and volume in badge", () => {
  const set4 = formatPackSpecDisplay({
    productName: "Bình nước thể thao nhựa Tritan LocknLock 750ml (Bộ 4 chiếc)",
    packSpec: "Bộ 4 chiếc",
    unit: "bộ",
  });
  assert.equal(set4.isMultiPack, true);
  assert.equal(set4.quantityPerPackage, 4);
  assert.equal(set4.badgeLabel, "Bộ 4 chiếc · 750ml");
  assert.equal(set4.priceUnitLabel, "bộ 4 chiếc");

  const combo10 = formatPackSpecDisplay({
    productName: "Bình nước thể thao nhựa Tritan LocknLock 750ml (Combo 10 chiếc văn phòng)",
    packSpec: "Combo 10 chiếc",
    unit: "combo",
  });
  assert.equal(combo10.isMultiPack, true);
  assert.equal(combo10.quantityPerPackage, 10);
  assert.equal(combo10.badgeLabel, "Combo 10 chiếc · 750ml");
  assert.equal(combo10.priceUnitLabel, "combo 10 chiếc");
});

test("beverage 6-pack, 8-pack, and 24-can carton preserve exact quantity and volume", () => {
  const p6 = formatPackSpecDisplay({
    productName: "Nước tinh khiết Aquafina chai 500ml (Lốc 6 chai tiêu chuẩn)",
    packSpec: "Lốc 6 chai",
    unit: "lốc",
  });
  assert.equal(p6.isMultiPack, true);
  assert.equal(p6.quantityPerPackage, 6);
  assert.equal(p6.badgeLabel, "Lốc 6 chai · 500ml");
  assert.equal(p6.priceUnitLabel, "lốc 6 chai");

  const p8 = formatPackSpecDisplay({
    productName: "Nước tinh khiết Aquafina chai 500ml (Lốc 8 chai)",
    packSpec: "Lốc 8 chai",
    unit: "lốc",
  });
  assert.equal(p8.isMultiPack, true);
  assert.equal(p8.quantityPerPackage, 8);
  assert.equal(p8.badgeLabel, "Lốc 8 chai · 500ml");
  assert.equal(p8.priceUnitLabel, "lốc 8 chai");

  const c24 = formatPackSpecDisplay({
    productName: "Bia Heineken Silver lon cao 330ml (Thùng 24 lon chính hãng)",
    packSpec: "Thùng 24 lon",
    unit: "thùng",
  });
  assert.equal(c24.isMultiPack, true);
  assert.equal(c24.quantityPerPackage, 24);
  assert.equal(c24.badgeLabel, "Thùng 24 lon · 330ml");
  assert.equal(c24.priceUnitLabel, "thùng 24 lon");
});

test("rice 5kg combo 2 bags keeps weight clarity", () => {
  const rice2 = formatPackSpecDisplay({
    productName: "Gạo trắng thơm A An túi 5kg (Combo 2 túi tiết kiệm)",
    packSpec: "Combo 2 túi",
    unit: "combo",
  });
  assert.equal(rice2.isMultiPack, true);
  assert.equal(rice2.quantityPerPackage, 2);
  assert.equal(rice2.badgeLabel, "Combo 2 túi · 5kg");
  assert.equal(rice2.priceUnitLabel, "combo 2 túi");
});

test("Vietnamese multi-pack word 'gói' keeps space between quantity and 'gói'", () => {
  const omachi5 = formatPackSpecDisplay({
    productName: "Mì khoai tây Omachi Xốt Bò Hầm gói 80g (Lốc 5 gói tiện lợi)",
    packSpec: "Lốc 5 gói",
    unit: "lốc",
  });
  assert.equal(omachi5.badgeLabel, "Lốc 5 gói · 80g");
  assert.equal(omachi5.priceUnitLabel, "lốc 5 gói");

  const barona2 = formatPackSpecDisplay({
    productName: "Nước dùng hoàn chỉnh Barona Lẩu Thái gói 180g (Combo 2 gói tiết kiệm)",
    packSpec: "Combo 2 gói",
    unit: "combo",
  });
  assert.equal(barona2.badgeLabel, "Combo 2 gói · 180g");
  assert.equal(barona2.priceUnitLabel, "combo 2 gói");
});

test("a chosen pack is described by the pack, never by the spec of the single unit", () => {
  const carton = describeSoldPack({
    productName: "Cà phê rang xay 500g",
    packSpec: "500g",
    unit: "Thùng",
    variantName: "Thùng 24 gói",
  });
  assert.equal(carton.display.badgeLabel, "Thùng 24 gói");
  assert.equal(carton.display.priceUnitLabel, "thùng 24 gói");
  assert.equal(carton.packSpec, "Thùng 24 gói");
  assert.equal(carton.variantName, null);

  const flavour = describeSoldPack({
    productName: "Sữa chua 100g",
    packSpec: "100g",
    unit: "Hộp",
    variantName: "Vị dâu",
  });
  assert.equal(flavour.variantName, "Vị dâu");
  assert.equal(flavour.packSpec, "100g");
  assert.equal(flavour.display.priceUnitLabel, "hộp");

  const single = describeSoldPack({ productName: "Cà phê rang xay 500g", packSpec: "500g", unit: "Gói" });
  assert.equal(single.packSpec, "500g");
  assert.equal(single.display.priceUnitLabel, "gói");
});
