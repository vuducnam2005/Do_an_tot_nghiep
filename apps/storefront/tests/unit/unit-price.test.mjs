import test from "node:test";
import assert from "node:assert/strict";
import { computeUnitPriceDisplay } from "../../src/lib/unit-price.ts";

test("parses grams, milliliters, and liters accurately", () => {
  const g640 = computeUnitPriceDisplay({
    sellingPriceVnd: 158720,
    packSpec: "Chai 640g",
    productName: "Dầu Gội Phục Hồi Hư Tổn Dove chai 640g",
  });
  assert.ok(g640);
  assert.equal(g640.unitLabel, "100g");
  assert.equal(g640.perUnitVnd, 24800);
  assert.equal(g640.labelVi, "~24.800 ₫ / 100g");

  const ml500 = computeUnitPriceDisplay({
    sellingPriceVnd: 85000,
    packSpec: "Chai 500 ml",
  });
  assert.ok(ml500);
  assert.equal(ml500.unitLabel, "100ml");
  assert.equal(ml500.perUnitVnd, 17000);

  const l18 = computeUnitPriceDisplay({
    sellingPriceVnd: 144000,
    packSpec: "Chai 1.8L",
  });
  assert.ok(l18);
  assert.equal(l18.unitLabel, "100ml");
  assert.equal(l18.perUnitVnd, 8000);

  const l3 = computeUnitPriceDisplay({
    sellingPriceVnd: 189000,
    packSpec: "Can 3 lít",
  });
  assert.ok(l3);
  assert.equal(l3.unitLabel, "lít");
  assert.equal(l3.perUnitVnd, 63000);
});

test("parses multi-pack inner measure and multi-pack piece counts", () => {
  const locMilk = computeUnitPriceDisplay({
    sellingPriceVnd: 36000,
    packSpec: "Lốc 4 hộp x 180 ml",
  });
  assert.ok(locMilk);
  assert.equal(locMilk.unitLabel, "100ml");
  assert.equal(locMilk.perUnitVnd, 5000);

  const eggs = computeUnitPriceDisplay({
    sellingPriceVnd: 36000,
    packSpec: "Hộp 10 quả",
  });
  assert.ok(eggs);
  assert.equal(eggs.unitLabel, "quả");
  assert.equal(eggs.perUnitVnd, 3600);
  assert.equal(eggs.labelVi, "~3.600 ₫ / quả");

  const cans = computeUnitPriceDisplay({
    sellingPriceVnd: 66000,
    packSpec: "Lốc 6 lon",
  });
  assert.ok(cans);
  assert.equal(cans.unitLabel, "lon");
  assert.equal(cans.perUnitVnd, 11000);

  const comboTube = computeUnitPriceDisplay({
    sellingPriceVnd: 75000,
    packSpec: "Combo 3 tuýp",
    productName: "Kem đánh răng P/S Bảo Vệ 123 tuýp 100g (Combo 3 tuýp gia đình)",
  });
  assert.ok(comboTube);
  assert.equal(comboTube.unitLabel, "100g");
  assert.equal(comboTube.perUnitVnd, 25000);
});

test("returns null safely when quantity is absent, single piece, or too tiny", () => {
  assert.equal(
    computeUnitPriceDisplay({
      sellingPriceVnd: 45000,
      packSpec: "Chiếc",
      productName: "Lược gỡ rối đệm khí",
    }),
    null,
  );
  assert.equal(
    computeUnitPriceDisplay({
      sellingPriceVnd: 69000,
      packSpec: "Thỏi 4.3g",
      productName: "Son dưỡng môi LipIce 4.3g",
    }),
    null,
  );
  assert.equal(
    computeUnitPriceDisplay({
      sellingPriceVnd: 0,
      packSpec: "Chai 500ml",
    }),
    null,
  );
});
