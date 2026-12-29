import {
  parseAnswer,
  splitBold,
  type AnswerBlock,
  type ListItem,
} from "@/components/assistant/answer-format";
import { cn } from "@/lib/utils";

function Line({ text }: { text: string }) {
  return splitBold(text).map((part, index) =>
    part.bold ? (
      <strong key={index} className="font-semibold text-on-surface">
        {part.text}
      </strong>
    ) : (
      <span key={index}>{part.text}</span>
    ),
  );
}

function Items({ ordered, items }: { ordered: boolean; items: ListItem[] }) {
  const List = ordered ? "ol" : "ul";
  return (
    <List className={cn("space-y-1.5 pl-5", ordered ? "list-decimal" : "list-disc")}>
      {items.map((item, index) => (
        <li key={index} className="pl-0.5 marker:text-text-secondary">
          <Line text={item.text} />
          {item.children.length > 0 ? (
            <div className="mt-1.5">
              <Items ordered={false} items={item.children} />
            </div>
          ) : null}
        </li>
      ))}
    </List>
  );
}

function Table({ block }: { block: Extract<AnswerBlock, { kind: "table" }> }) {
  return (
    <div className="overflow-x-auto rounded-xl border border-border bg-surface">
      <table className="w-full text-sm tabular-nums">
        <thead className="bg-surface-subtle text-xs text-text-secondary">
          <tr>
            {block.head.map((cell, column) => (
              <th
                key={column}
                className={cn(
                  "px-3 py-2 font-semibold whitespace-nowrap",
                  block.right[column] ? "text-right" : "text-left",
                )}
              >
                <Line text={cell} />
              </th>
            ))}
          </tr>
        </thead>
        <tbody className="divide-y divide-border">
          {block.rows.map((row, index) => (
            <tr key={index}>
              {row.map((cell, column) => (
                <td
                  key={column}
                  className={cn(
                    "px-3 py-2 align-top text-on-surface",
                    block.right[column] ? "text-right whitespace-nowrap" : "min-w-32",
                  )}
                >
                  <Line text={cell} />
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

/** Text written by the assistant. Everything is shown as text: no links or markup of its own. */
export function AnswerText({ text }: { text: string }) {
  return (
    <div className="space-y-3 text-[15px] leading-7 text-on-surface">
      {parseAnswer(text).map((block, index) => {
        if (block.kind === "table") return <Table key={index} block={block} />;
        if (block.kind === "list") {
          return <Items key={index} ordered={block.ordered} items={block.items} />;
        }
        return (
          <p
            key={index}
            className={cn("whitespace-pre-line", block.kind === "heading" && "font-semibold")}
          >
            <Line text={block.text} />
          </p>
        );
      })}
    </div>
  );
}
