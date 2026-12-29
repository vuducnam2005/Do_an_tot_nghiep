import assert from "node:assert/strict";
import test from "node:test";
import {
  conversationTone,
  formatDayLabel,
  formatListTime,
  mergeMessages,
  roleTone,
} from "../../src/components/messaging/chat/chat-look.ts";
import {
  describeReceipts,
  describeValidity,
  directiveTone,
} from "../../src/components/messaging/policies/directive-look.ts";
import { fromDigits, groupDigits, toMoney } from "../../src/components/ops/ops-words.ts";

const message = (seq, over = {}) => ({
  message_id: `mmsg_${seq}`,
  client_message_id: null,
  seq,
  ...over,
});

test("a message being sent never shows twice once the server has it", () => {
  const sending = message(0, {
    message_id: "local_1",
    client_message_id: "key-1",
    local_status: "SENDING",
  });
  const waiting = mergeMessages([message(1), sending], [message(2)]);
  assert.deepEqual(
    waiting.map((item) => item.message_id),
    ["mmsg_1", "mmsg_2", "local_1"],
  );
  const saved = mergeMessages(waiting, [message(3, { client_message_id: "key-1" })]);
  assert.deepEqual(
    saved.map((item) => item.message_id),
    ["mmsg_1", "mmsg_2", "mmsg_3"],
  );
});

test("a newer copy replaces the old one and the order follows the server", () => {
  const merged = mergeMessages(
    [message(2, { body_text: "cũ" }), message(3)],
    [message(2, { body_text: "mới" }), message(1)],
  );
  assert.deepEqual(
    merged.map((item) => item.seq),
    [1, 2, 3],
  );
  assert.equal(merged[1].body_text, "mới");
});

test("times read as a clock for today and as a date for anything older", () => {
  const today = new Date();
  today.setHours(9, 5, 0, 0);
  const yesterday = new Date(today);
  yesterday.setDate(today.getDate() - 1);
  assert.equal(formatListTime(null), "");
  assert.equal(formatListTime(today.toISOString()), "09:05");
  assert.match(formatListTime(yesterday.toISOString()), /^\d{2}\/\d{2}$/);
  assert.equal(formatDayLabel(today.toISOString()), "Hôm nay");
  assert.equal(formatDayLabel(yesterday.toISOString()), "Hôm qua");
});

test("a person keeps one colour everywhere", () => {
  assert.equal(roleTone("admin"), "blue");
  assert.equal(roleTone("branch_manager"), "violet");
  assert.equal(roleTone(null), "slate");
  assert.equal(
    conversationTone({
      conversation_type: "DIRECT",
      peer_user_id: 7,
      participants: [
        { user_id: 1, role: "admin" },
        { user_id: 7, role: "branch_manager" },
      ],
    }),
    "violet",
  );
});

test("a policy says who has confirmed and who has not", () => {
  const receipt = (location_name, acknowledged_at = null) => ({ location_name, acknowledged_at });
  const at = "2026-12-24T01:00:00Z";
  assert.equal(describeReceipts({ receipts: [] }), "");
  assert.equal(
    describeReceipts({ receipts: [receipt("Cơ sở Phố Xốm")] }),
    "Còn chờ: Cơ sở Phố Xốm",
  );
  assert.equal(
    describeReceipts({ receipts: [receipt("Cơ sở Phố Xốm", at)] }),
    "Đã xác nhận: Cơ sở Phố Xốm (08:00 24/12)",
  );
  assert.equal(
    describeReceipts({ receipts: [receipt("Cơ sở Phố Xốm", at), receipt("Cơ sở Cầu Giấy")] }),
    "1/2 Quản lý cơ sở đã xác nhận · Còn chờ: Cầu Giấy",
  );
  assert.equal(
    describeReceipts({ receipts: [receipt("Cơ sở A", at), receipt("Cơ sở B", at)] }),
    "2/2 Quản lý cơ sở đã xác nhận",
  );
  assert.equal(directiveTone({ priority: "URGENT", category: "PRICE_PROMO" }), "red");
  assert.equal(directiveTone({ priority: "ROUTINE", category: "PRICE_PROMO" }), "violet");
  assert.equal(
    describeValidity({ effective_from: "2026-12-24", effective_to: null }),
    "Từ 24/12/2026",
  );
  assert.equal(
    describeValidity({ effective_from: "2026-12-24", effective_to: "2026-12-31" }),
    "24/12/2026 – 31/12/2026",
  );
});

test("money typed at closing is grouped while typing and read back exactly", () => {
  assert.equal(groupDigits("1250000"), "1.250.000");
  assert.equal(groupDigits("00120"), "120");
  assert.equal(groupDigits("abc"), "");
  assert.equal(fromDigits("1.250.000 ₫"), 1_250_000);
  assert.equal(fromDigits(""), null);
  assert.equal(toMoney("60000.00"), 60_000);
  assert.equal(toMoney("không rõ"), 0);
  assert.equal(toMoney(null), 0);
});
