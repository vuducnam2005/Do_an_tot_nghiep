import assert from "node:assert/strict";
import test from "node:test";
import { buildProductSpecRows } from "../../src/lib/product-specs.ts";

test("buildProductSpecRows deduplicates Vietnamese aliases and preserves custom specs", () => {
  const rows = buildProductSpecRows({
    productName: "Gạo thơm Jasmine Hạt Ngọc Trời túi 5kg",
    brandName: "Lộc Trời",
    packSpec: "Túi 5 kg",
    unitLabel: "túi",
    category: "Gạo và ngũ cốc đóng gói",
    productCode: "SP-0052",
    specifications: {
      "Thương hiệu": "Lộc Trời",
      "Danh mục": "Gạo và ngũ cốc đóng gói",
      "Quy cách đóng gói": "Túi 5 kg",
      "Xuất xứ": "Việt Nam",
      "Bảo quản": "Nơi khô ráo, thoáng mát",
    },
    maxItems: 8,
  });

  const labels = rows.map((r) => r.label);
  assert.deepEqual(labels, [
    "Thương hiệu",
    "Quy cách",
    "Đơn vị bán",
    "Nhóm hàng",
    "Xuất xứ",
    "Bảo quản",
  ]);
  assert.equal(rows.find((r) => r.label === "Xuất xứ")?.value, "Việt Nam");
});

test("buildProductSpecRows prioritizes selected variant and falls back to code when sparse", () => {
  const rows = buildProductSpecRows({
    productName: "Nước suối Lavie",
    variantName: "Thùng 24 chai 500ml",
    sku: "DA22-P-0099",
    includeCode: true,
  });

  assert.equal(rows[0]?.label, "Phân loại");
  assert.equal(rows[0]?.value, "Thùng 24 chai 500ml");
  const codeRow = rows.find((r) => r.label === "Mã sản phẩm");
  assert.ok(codeRow);
  assert.equal(codeRow.value, "DA22-P-0099");
  assert.equal(codeRow.mono, true);
});
