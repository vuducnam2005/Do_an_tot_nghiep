import type { CreateCostDeclarationPayload, UncostedStockLocation } from "@/types/finance";

export interface CostDeclarationForm {
  unitCost: string;
  evidence: string;
  evidenceDate: string;
  reason: string;
  lines: (UncostedStockLocation & { quantity: number })[];
}

/** Lỗi đầu tiên cần sửa trước khi gửi, hoặc null. Máy chủ vẫn kiểm tra lại toàn bộ. */
export function getCostDeclarationProblem(form: CostDeclarationForm): string | null {
  if (form.lines.length === 0) {
    return "Hãy chọn ít nhất một nơi còn hàng chưa có giá vốn.";
  }
  const wrong = form.lines.find((l) => !Number.isInteger(l.quantity) || l.quantity < 1 || l.quantity > l.uncosted_quantity);
  if (wrong) {
    return `Số lượng tại ${wrong.location_name} phải từ 1 đến ${wrong.uncosted_quantity.toLocaleString("vi-VN")}.`;
  }
  if (!/^\d+(\.\d{1,2})?$/.test(form.unitCost.trim()) || Number(form.unitCost) <= 0) {
    return "Giá vốn phải lớn hơn 0 và có tối đa 2 chữ số thập phân.";
  }
  if (!form.evidenceDate) {
    return "Hãy chọn ngày trên chứng từ.";
  }
  if (form.evidence.trim().length < 3) {
    return "Hãy nhập số hóa đơn hoặc phiếu nhập (tối thiểu 3 ký tự).";
  }
  if (form.reason.trim().length < 5) {
    return "Hãy nhập lý do khai (tối thiểu 5 ký tự).";
  }
  return null;
}

const MAX_ITEMS_PER_PART = 100;
const MAX_LINES_PER_PART = 1000;

/** Chia tệp thành từng phần nhỏ, để không phần nào giữ tồn kho của cả cửa hàng quá lâu. */
export function splitCostDeclarations(entries: CreateCostDeclarationPayload[]): CreateCostDeclarationPayload[][] {
  const parts: CreateCostDeclarationPayload[][] = [];
  let lines = 0;
  for (const entry of entries) {
    const part = parts.at(-1);
    if (part && part.length < MAX_ITEMS_PER_PART && lines + entry.lines.length <= MAX_LINES_PER_PART) {
      part.push(entry);
      lines += entry.lines.length;
    } else {
      parts.push([entry]);
      lines = entry.lines.length;
    }
  }
  return parts;
}
