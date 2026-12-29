import assert from "node:assert/strict";
import test from "node:test";

import {
  listSources,
  parseAnswer,
  splitBold,
  withoutHalfMark,
} from "../../src/components/assistant/answer-format.ts";
import { createEventReader } from "../../src/lib/event-stream.ts";

const STREAM = [
  'event: status\ndata: {"stage":"analyzing","conversation_id":"aconv_1"}\n\n',
  ": dang xu ly\n\n",
  'event: delta\ndata: {"text":"Doanh thu "}\n\n',
  'event: delta\ndata: {"text":"**462.671.280 ₫**\\n\\nTốt"}\n\n',
  'event: done\ndata: {"follow_up_suggestions":[]}\n\n',
].join("");

test("events arrive whole, whatever the size of the pieces", () => {
  const read = (size) => {
    const events = [];
    const push = createEventReader((event) => events.push(event));
    for (let at = 0; at < STREAM.length; at += size) push(STREAM.slice(at, at + size));
    return events;
  };
  const whole = read(STREAM.length);
  assert.deepEqual(
    whole.map((event) => event.name),
    ["status", "delta", "delta", "done"],
  );
  assert.equal(whole[2].data.text, "**462.671.280 ₫**\n\nTốt");
  for (const size of [1, 3, 17, 64]) assert.deepEqual(read(size), whole);
});

test("Windows line ends are read too, and an unfinished event waits", () => {
  const events = [];
  const push = createEventReader((event) => events.push(event));
  push('event: delta\r\ndata: {"text":"a"}\r\n');
  assert.equal(events.length, 0);
  push("\r\n");
  assert.deepEqual(events, [{ name: "delta", data: { text: "a" } }]);
});

test("paragraphs, lists with a second level, and headings", () => {
  assert.deepEqual(
    parseAnswer(
      "### Tóm tắt\nDòng một\ndòng hai\n\n* **Phố Xốm**:\n    *   Nhập **7** thùng\n    * Chuyển 4\n* Cầu Giấy\n\nHết.",
    ),
    [
      { kind: "heading", text: "Tóm tắt" },
      { kind: "paragraph", text: "Dòng một\ndòng hai" },
      {
        kind: "list",
        ordered: false,
        items: [
          {
            text: "**Phố Xốm**:",
            children: [
              { text: "Nhập **7** thùng", children: [] },
              { text: "Chuyển 4", children: [] },
            ],
          },
          { text: "Cầu Giấy", children: [] },
        ],
      },
      { kind: "paragraph", text: "Hết." },
    ],
  );
  const [ordered] = parseAnswer("1. Một\n2. Hai");
  assert.equal(ordered.ordered, true);
  assert.equal(ordered.items.length, 2);
});

test("a figure at the start of a line is not a list", () => {
  assert.deepEqual(parseAnswer("20.939.800 ₫ là doanh thu"), [
    { kind: "paragraph", text: "20.939.800 ₫ là doanh thu" },
  ]);
});

const TABLE = [
  "| Cơ sở | Doanh thu | Biên |",
  "| :--- | :--- | ---: |",
  "| Cầu Giấy | **123.580.870 ₫** | 20,37% |",
  "| Phố Xốm | **46.591.800 ₫** | 21,42% |",
].join("\n");

test("figures of a table are lined up on the right", () => {
  assert.deepEqual(parseAnswer(`Kết quả:\n\n${TABLE}\n\nXong`)[1], {
    kind: "table",
    head: ["Cơ sở", "Doanh thu", "Biên"],
    rows: [
      ["Cầu Giấy", "**123.580.870 ₫**", "20,37%"],
      ["Phố Xốm", "**46.591.800 ₫**", "21,42%"],
    ],
    right: [false, true, true],
  });
});

test("no table bar or star is ever shown while the answer is being written", () => {
  const answer = `Doanh thu **462.671.280 ₫**.\n\n${TABLE}\n\n- Nhập **7** thùng\n- Xả hàng`;
  const visible = (blocks) =>
    blocks.flatMap((block) => {
      const items = (list) => list.flatMap((item) => [item.text, ...items(item.children)]);
      const texts =
        block.kind === "table"
          ? [...block.head, ...block.rows.flat()]
          : block.kind === "list"
            ? items(block.items)
            : [block.text];
      return texts.flatMap((text) => splitBold(text).map((part) => part.text));
    });
  for (let length = 1; length <= answer.length; length += 1) {
    for (const text of visible(parseAnswer(withoutHalfMark(answer.slice(0, length))))) {
      assert.doesNotMatch(text, /[*|]|:-/, `after ${length} characters: ${text}`);
    }
  }
});

test("bold text, links and code marks become plain words", () => {
  assert.deepEqual(splitBold("Còn **4 lon** ở `HN02`, xem [tại đây](https://example.com)"), [
    { text: "Còn ", bold: false },
    { text: "4 lon", bold: true },
    { text: " ở HN02, xem tại đây", bold: false },
  ]);
  assert.deepEqual(splitBold("đạt **46"), [
    { text: "đạt ", bold: false },
    { text: "46", bold: true },
  ]);
});

test("sources lead to known screens only, each once", () => {
  assert.deepEqual(
    listSources([
      { deep_link_href: "/decisions?location_id=loc_1&secret=1" },
      { deep_link_href: "/decisions" },
      { deep_link_href: "/analytics?start_date=2026-11-25&tab=branches" },
      { deep_link_href: "https://example.com/decisions" },
      { deep_link_href: "/data-quality" },
      { deep_link_href: "/forecasting?scope_type=overall&horizon=7" },
      { deep_link_href: "/reports?report_type=branch_profitability" },
    ]),
    [
      { href: "/decisions?location_id=loc_1", label: "Xem quyết định" },
      { href: "/analytics?tab=branches", label: "Xem phân tích" },
      { href: "/forecasting?scope_type=overall&horizon=7", label: "Xem dự báo" },
    ],
  );
});
