import type { AssistantCitationItem } from "@/types/ai";

export interface ListItem {
  text: string;
  children: ListItem[];
}

export type AnswerBlock =
  | { kind: "paragraph" | "heading"; text: string }
  | { kind: "list"; ordered: boolean; items: ListItem[] }
  | { kind: "table"; head: string[]; rows: string[][]; right: boolean[] };

const LIST_LINE = /^(\s*)(?:([-*+•])|(\d{1,3})[.)])\s+(.*)$/;
const TABLE_RULE = /^[|\s:-]+$/;
const FIGURE = /^[+\-−]?\d/;

function splitRow(line: string): string[] {
  const inner = line.trim().replace(/^\|/, "").replace(/\|$/, "");
  return inner.split("|").map((cell) => cell.trim());
}

function readTable(lines: string[]): AnswerBlock {
  const rows = lines.filter((line) => !TABLE_RULE.test(line.trim())).map(splitRow);
  const [head = [], ...body] = rows;
  const right = head.map((_, column) => {
    const cells = body.map((row) => (row[column] ?? "").replaceAll("*", "")).filter(Boolean);
    return cells.length > 0 && cells.every((cell) => FIGURE.test(cell));
  });
  return {
    kind: "table",
    head,
    rows: body.map((row) => head.map((_, column) => row[column] ?? "")),
    right,
  };
}

/** The small part of Markdown the assistant writes: paragraphs, bold text, lists and tables. */
export function parseAnswer(text: string): AnswerBlock[] {
  const blocks: AnswerBlock[] = [];
  const lines = text.replaceAll("\r\n", "\n").split("\n");
  let open: "paragraph" | "list" | null = null;
  for (let index = 0; index < lines.length; index += 1) {
    const line = lines[index]!;
    const trimmed = line.trim();
    const last = blocks.at(-1);
    if (!trimmed) {
      if (open === "paragraph") open = null;
      continue;
    }
    if (/^(?:```|-{3,}$|\*{3,}$)/.test(trimmed)) {
      open = null;
      continue;
    }
    if (trimmed.startsWith("|")) {
      const table: string[] = [];
      while (index < lines.length && lines[index]!.trim().startsWith("|")) {
        table.push(lines[index]!);
        index += 1;
      }
      index -= 1;
      blocks.push(readTable(table));
      open = null;
      continue;
    }
    const heading = /^#{1,6}\s+(.*)$/.exec(trimmed);
    if (heading) {
      blocks.push({ kind: "heading", text: heading[1]!.replaceAll("**", "") });
      open = null;
      continue;
    }
    const item = LIST_LINE.exec(line);
    if (item) {
      const entry: ListItem = { text: item[4]!, children: [] };
      const nested = item[1]!.length >= 2;
      const ordered = item[3] !== undefined;
      if (open === "list" && last?.kind === "list" && (nested || last.ordered === ordered)) {
        const parent = last.items.at(-1);
        if (nested && parent) parent.children.push(entry);
        else last.items.push(entry);
      } else {
        blocks.push({ kind: "list", ordered, items: [entry] });
      }
      open = "list";
      continue;
    }
    if (open === "list" && last?.kind === "list" && /^\s{2,}/.test(line)) {
      const parent = last.items.at(-1)!;
      const target = parent.children.at(-1) ?? parent;
      target.text = `${target.text} ${trimmed}`;
      continue;
    }
    if (open === "paragraph" && last?.kind === "paragraph") {
      last.text = `${last.text}\n${trimmed}`;
      continue;
    }
    blocks.push({ kind: "paragraph", text: trimmed });
    open = "paragraph";
  }
  return blocks;
}

/** Bold and plain parts of a line. A bold mark that is not closed yet already counts as bold. */
export function splitBold(text: string): { text: string; bold: boolean }[] {
  return text
    .replace(/\[([^\]]+)\]\([^)]*\)/g, "$1")
    .replaceAll("`", "")
    .split("**")
    .map((part, index) => ({ text: part, bold: index % 2 === 1 }))
    .filter((part) => part.text.length > 0);
}

/** A mark cut in half at the end of what has arrived so far would show as a stray star. */
export function withoutHalfMark(text: string): string {
  return text.replace(/\n?[ \t]*[*|#`-]+[ \t]*$/, "");
}

const SOURCES: readonly { path: string; label: string; keep: readonly string[] }[] = [
  { path: "/decisions", label: "Xem quyết định", keep: ["location_id"] },
  { path: "/analytics", label: "Xem phân tích", keep: ["tab", "location_id"] },
  { path: "/reports", label: "Xem báo cáo", keep: ["location_id"] },
  { path: "/forecasting", label: "Xem dự báo", keep: ["scope_type", "horizon", "location_id"] },
  { path: "/advisor", label: "Xem cố vấn", keep: ["advisor_tab"] },
  { path: "/products", label: "Xem sản phẩm", keep: ["q"] },
];

/** The screens the figures of an answer come from, each once. */
export function listSources(
  citations: readonly Pick<AssistantCitationItem, "deep_link_href">[],
): { href: string; label: string }[] {
  const found: { href: string; label: string }[] = [];
  for (const { deep_link_href: href } of citations) {
    const [path, query = ""] = href.split("?");
    const source = SOURCES.find((item) => item.path === path);
    if (!source || found.some((item) => item.label === source.label)) continue;
    const from = new URLSearchParams(query);
    const kept = new URLSearchParams();
    for (const key of source.keep) {
      const value = from.get(key);
      if (value) kept.set(key, value);
    }
    const text = kept.toString();
    found.push({ href: text ? `${source.path}?${text}` : source.path, label: source.label });
  }
  return found.slice(0, 3);
}
