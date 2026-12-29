import test from "node:test";
import assert from "node:assert/strict";
import {
  DEFAULT_CATALOG_BATCH_SIZE,
  buildBuyNowCheckoutUrl,
  clampCatalogBatchSize,
  mergeUniqueByKey,
  safeReturnPath,
} from "../../src/lib/catalog-navigation.ts";

test("safeReturnPath allows valid relative Buy Now checkout URLs and blocks open redirects", () => {
  const buyNowUrl = "/checkout?mode=buy_now&sku=DA22-P-0001-V01&qty=1&location_id=loc-hn01";
  assert.equal(safeReturnPath(buyNowUrl), buyNowUrl);
  assert.equal(safeReturnPath(null, "/account"), "/account");
  assert.equal(safeReturnPath("", "/account"), "/account");
  assert.equal(safeReturnPath("https://evil.example/phish", "/"), "/");
  assert.equal(safeReturnPath("//evil.example/phish", "/"), "/");
  assert.equal(safeReturnPath("/\\evil.example", "/"), "/");
  assert.equal(safeReturnPath("/checkout\r\nSet-Cookie:a=1", "/"), "/");
  assert.equal(safeReturnPath("javascript:alert(1)", "/"), "/");
});

test("buildBuyNowCheckoutUrl preserves exact SKU, unit qty, optional variant and branch", () => {
  assert.equal(
    buildBuyNowCheckoutUrl({ sku: "DA22-P-0372-V08", qty: 1, locationId: "loc-1" }),
    "/checkout?mode=buy_now&sku=DA22-P-0372-V08&qty=1&location_id=loc-1",
  );
  assert.equal(
    buildBuyNowCheckoutUrl({ sku: "DA22-P-0372-V08", qty: 0, locationId: null }),
    "/checkout?mode=buy_now&sku=DA22-P-0372-V08&qty=1",
  );
  assert.equal(
    buildBuyNowCheckoutUrl({ sku: "SKU-VAR", qty: 2, variantId: "var-6pack", locationId: "loc-2" }),
    "/checkout?mode=buy_now&sku=SKU-VAR&qty=2&variant_id=var-6pack&location_id=loc-2",
  );
});

test("clampCatalogBatchSize defaults to 48 and accepts 24/48/72 only", () => {
  assert.equal(DEFAULT_CATALOG_BATCH_SIZE, 48);
  assert.equal(clampCatalogBatchSize(null), 48);
  assert.equal(clampCatalogBatchSize("24"), 24);
  assert.equal(clampCatalogBatchSize("48"), 48);
  assert.equal(clampCatalogBatchSize("72"), 72);
  assert.equal(clampCatalogBatchSize("9999"), 48);
  assert.equal(clampCatalogBatchSize("-5"), 48);
  assert.equal(clampCatalogBatchSize("abc"), 48);
});

test("mergeUniqueByKey appends incremental batches without dropping or duplicating SKUs", () => {
  const batch1 = [
    { sku: "SKU-1", name: "Item 1" },
    { sku: "SKU-2", name: "Item 2" },
    { sku: "SKU-3", name: "Item 3" },
  ];
  const batch2WithOverlap = [
    { sku: "SKU-2", name: "Item 2 duplicate" },
    { sku: "SKU-4", name: "Item 4" },
    { sku: "SKU-5", name: "Item 5" },
    { sku: "SKU-4", name: "Item 4 duplicate" },
  ];
  const merged = mergeUniqueByKey(batch1, batch2WithOverlap, (x) => x.sku);
  assert.deepEqual(
    merged.map((x) => x.sku),
    ["SKU-1", "SKU-2", "SKU-3", "SKU-4", "SKU-5"],
  );
  assert.equal(merged[1].name, "Item 2");
});
