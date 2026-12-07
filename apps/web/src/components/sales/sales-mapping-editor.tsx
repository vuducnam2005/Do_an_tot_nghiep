"use client";

import { useState } from "react";
import {
  BookmarkPlus,
  CheckCircle2,
  Loader2,
  Sparkles,
  TableProperties,
} from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils";
import type {
  MappingProfileItem,
  SalesFormulaPolicy,
  SalesImportInspectResponse,
} from "@/types/sales";

interface SalesMappingEditorProps {
  inspectData: SalesImportInspectResponse;
  columnMapping: Record<string, string>;
  onColumnMappingChange: (nextMapping: Record<string, string>) => void;
  formulaPolicy: SalesFormulaPolicy;
  onFormulaPolicyChange: (nextPolicy: SalesFormulaPolicy) => void;
  onSheetChange: (nextSheet: string) => void;
  mappingProfiles: MappingProfileItem[];
  selectedProfileId: string;
  onApplyProfile: (profileId: string) => void;
  onSaveProfile: (profileName: string) => Promise<void>;
  onSuggestMapping: () => Promise<void>;
  isSuggestLoading: boolean;
  isSavingProfile: boolean;
  isSheetReloading: boolean;
  aiNoteMessage: string;
  aiConfidenceNotes: Record<string, string>;
  requiresAiConfirmation: boolean;
  aiConfirmed: boolean;
  onAiConfirmedChange: (checked: boolean) => void;
  disabled: boolean;
}

export function SalesMappingEditor({
  inspectData,
  columnMapping,
  onColumnMappingChange,
  formulaPolicy,
  onFormulaPolicyChange,
  onSheetChange,
  mappingProfiles,
  selectedProfileId,
  onApplyProfile,
  onSaveProfile,
  onSuggestMapping,
  isSuggestLoading,
  isSavingProfile,
  isSheetReloading,
  aiNoteMessage,
  aiConfidenceNotes,
  requiresAiConfirmation,
  aiConfirmed,
  onAiConfirmedChange,
  disabled,
}: SalesMappingEditorProps) {
  const [newProfileName, setNewProfileName] = useState("");
  const [profileLocalError, setProfileLocalError] = useState("");

  const assignedTargets = new Set(
    Object.values(columnMapping).filter((val) => val.trim().length > 0),
  );
  const missingRequired = inspectData.canonical_fields.filter(
    (spec) => spec.required && !assignedTargets.has(spec.field_name),
  );

  const handleCellMappingChange = (header: string, nextTarget: string) => {
    const next = { ...columnMapping };
    if (!nextTarget) {
      delete next[header];
    } else {
      for (const [existingHeader, existingTarget] of Object.entries(next)) {
        if (existingHeader !== header && existingTarget === nextTarget) {
          delete next[existingHeader];
        }
      }
      next[header] = nextTarget;
    }
    onColumnMappingChange(next);
  };

  const handleSaveClick = async () => {
    const trimmed = newProfileName.trim();
    if (trimmed.length < 2) {
      setProfileLocalError("Vui lòng nhập tên mẫu tối thiểu 2 ký tự.");
      return;
    }
    setProfileLocalError("");
    await onSaveProfile(trimmed);
    setNewProfileName("");
  };

  const firstSample = inspectData.sample_rows[0] ?? {};

  return (
    <div className="space-y-4 rounded-xl border border-[#C7D7FE] bg-surface p-4">
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-border pb-3">
        <div className="flex items-center gap-2">
          <TableProperties className="h-4 w-4 text-primary" aria-hidden="true" />
          <div>
            <h3 className="text-xs font-semibold text-on-surface">
              Cấu hình trang tính &amp; ghép cột dữ liệu
            </h3>
            <p className="text-[11px] text-text-muted">
              {inspectData.filename} ·{" "}
              {inspectData.file_format === "XLSX"
                ? "Bảng tính Excel (.xlsx)"
                : "Tệp phân tách dấu phẩy (.csv)"}{" "}
              · {inspectData.headers.length} cột tìm thấy
            </p>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <Button
            type="button"
            variant="outline"
            size="sm"
            disabled={disabled || isSuggestLoading}
            onClick={() => void onSuggestMapping()}
          >
            {isSuggestLoading ? (
              <Loader2 className="h-3.5 w-3.5 animate-spin" aria-hidden="true" />
            ) : (
              <Sparkles className="h-3.5 w-3.5 text-primary" aria-hidden="true" />
            )}
            <span>Gợi ý ghép cột</span>
          </Button>
        </div>
      </div>

      {/* Sheet, Formula Policy, and Saved Mapping Profiles */}
      <div className="grid grid-cols-1 gap-3 md:grid-cols-3">
        {inspectData.file_format === "XLSX" ? (
          <div className="space-y-1">
            <label
              htmlFor="sales-xlsx-sheet-select"
              className="block text-[11px] font-semibold text-on-surface"
            >
              Trang tính Excel
            </label>
            <select
              id="sales-xlsx-sheet-select"
              value={inspectData.selected_sheet_name ?? ""}
              disabled={disabled || isSheetReloading}
              onChange={(e) => onSheetChange(e.target.value)}
              className="h-9 w-full rounded-lg border border-border-strong bg-surface px-2.5 text-xs text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary disabled:opacity-60"
            >
              {inspectData.sheet_names.map((name) => (
                <option key={name} value={name}>
                  {name}
                </option>
              ))}
            </select>
          </div>
        ) : null}

        {inspectData.file_format === "XLSX" ? (
          <div className="space-y-1">
            <label
              htmlFor="sales-xlsx-formula-policy"
              className="block text-[11px] font-semibold text-on-surface"
            >
              Xử lý ô công thức Excel
            </label>
            <select
              id="sales-xlsx-formula-policy"
              value={formulaPolicy}
              disabled={disabled || isSheetReloading}
              onChange={(e) =>
                onFormulaPolicyChange(e.target.value as SalesFormulaPolicy)
              }
              className="h-9 w-full rounded-lg border border-border-strong bg-surface px-2.5 text-xs text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary disabled:opacity-60"
            >
              <option value="REJECT">Từ chối ô công thức (an toàn mặc định)</option>
              <option value="CACHED_VALUE_ONLY">
                Chỉ đọc kết quả đã lưu sẵn
              </option>
            </select>
          </div>
        ) : null}

        <div
          className={cn(
            "space-y-1",
            inspectData.file_format !== "XLSX" ? "md:col-span-3" : "",
          )}
        >
          <label
            htmlFor="sales-mapping-profile-select"
            className="block text-[11px] font-semibold text-on-surface"
          >
            Áp dụng mẫu ghép cột đã lưu
          </label>
          <select
            id="sales-mapping-profile-select"
            value={selectedProfileId}
            disabled={disabled}
            onChange={(e) => onApplyProfile(e.target.value)}
            className="h-9 w-full rounded-lg border border-border-strong bg-surface px-2.5 text-xs text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary disabled:opacity-60"
          >
            <option value="">-- Tự động ghép hoặc chỉnh thủ công --</option>
            {mappingProfiles.map((mp) => (
              <option key={mp.profile_id} value={mp.profile_id}>
                {mp.profile_name} ({mp.file_format === "XLSX" ? "Excel" : "CSV"})
              </option>
            ))}
          </select>
        </div>
      </div>

      {/* Required Fields Coverage Status */}
      <div className="flex flex-wrap items-center gap-1.5 text-[11px]">
        <span className="font-medium text-text-secondary">Trường bắt buộc:</span>
        {inspectData.canonical_fields
          .filter((spec) => spec.required)
          .map((spec) => {
            const isMapped = assignedTargets.has(spec.field_name);
            return (
              <Badge
                key={spec.field_name}
                variant={isMapped ? "success" : "danger"}
              >
                {spec.label}
              </Badge>
            );
          })}
      </div>

      {aiNoteMessage ? (
        <div
          role="status"
          className="space-y-2 rounded-lg border border-[#C7D7FE] bg-primary-soft px-3 py-2.5 text-xs text-on-surface"
        >
          <p className="font-medium text-primary">{aiNoteMessage}</p>
          {requiresAiConfirmation ? (
            <label
              htmlFor="sales-ai-mapping-confirm"
              className="flex cursor-pointer items-center gap-2 font-medium text-on-surface"
            >
              <input
                id="sales-ai-mapping-confirm"
                type="checkbox"
                checked={aiConfirmed}
                onChange={(e) => onAiConfirmedChange(e.target.checked)}
                className="h-4 w-4 rounded border-border-strong text-primary focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
              />
              <span>Tôi đã rà soát và xác nhận bảng ghép cột trên là chính xác</span>
            </label>
          ) : null}
        </div>
      ) : null}

      {/* Column Mapping Table */}
      <div className="max-h-72 overflow-x-auto rounded-lg border border-border">
        <table className="w-full border-collapse text-left text-xs">
          <thead className="sticky top-0 bg-neutral font-semibold text-text-secondary">
            <tr className="border-b border-border">
              <th scope="col" className="py-2 px-3">
                Cột trong tệp
              </th>
              <th scope="col" className="py-2 px-3">
                Giá trị dòng đầu
              </th>
              <th scope="col" className="py-2 px-3">
                Ghép vào trường hệ thống
              </th>
            </tr>
          </thead>
          <tbody className="divide-y divide-border bg-surface">
            {inspectData.headers.map((header) => {
              const selectedTarget = columnMapping[header] ?? "";
              const note = aiConfidenceNotes[header];
              return (
                <tr key={header}>
                  <td className="py-2 px-3 font-medium text-on-surface">
                    <span>{header}</span>
                    {note ? (
                      <p className="mt-0.5 text-[10px] font-normal text-primary">
                        {note}
                      </p>
                    ) : null}
                  </td>
                  <td className="max-w-[180px] truncate py-2 px-3 text-text-muted">
                    {firstSample[header] || "—"}
                  </td>
                  <td className="py-1.5 px-3">
                    <select
                      aria-label={`Ghép cột ${header}`}
                      value={selectedTarget}
                      disabled={disabled}
                      onChange={(e) =>
                        handleCellMappingChange(header, e.target.value)
                      }
                      className={cn(
                        "h-8 w-full min-w-[190px] rounded-md border bg-surface px-2 text-xs text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary disabled:opacity-60",
                        selectedTarget
                          ? "border-[#A7F3D0] bg-success-bg/40"
                          : "border-border-strong",
                      )}
                    >
                      <option value="">-- Bỏ qua cột này --</option>
                      {inspectData.canonical_fields.map((spec) => (
                        <option key={spec.field_name} value={spec.field_name}>
                          {spec.label}
                          {spec.required ? " *" : ""}
                        </option>
                      ))}
                    </select>
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>

      {/* Save Reusable Profile */}
      <div className="flex flex-col gap-2 rounded-lg border border-border bg-neutral/60 p-3 sm:flex-row sm:items-center sm:justify-between">
        <div className="flex flex-1 flex-wrap items-center gap-2">
          <input
            type="text"
            value={newProfileName}
            disabled={disabled || isSavingProfile}
            onChange={(e) => {
              setNewProfileName(e.target.value);
              setProfileLocalError("");
            }}
            placeholder="Tên mẫu ghép cột để dùng lại (vd: Tệp máy tính tiền)..."
            aria-label="Tên mẫu ghép cột mới"
            className="h-9 min-w-[220px] flex-1 rounded-lg border border-border-strong bg-surface px-3 text-xs text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary disabled:opacity-60"
          />
          <Button
            type="button"
            variant="outline"
            size="sm"
            disabled={
              disabled ||
              isSavingProfile ||
              missingRequired.length > 0 ||
              newProfileName.trim().length < 2
            }
            onClick={() => void handleSaveClick()}
          >
            {isSavingProfile ? (
              <Loader2 className="h-3.5 w-3.5 animate-spin" aria-hidden="true" />
            ) : (
              <BookmarkPlus className="h-3.5 w-3.5" aria-hidden="true" />
            )}
            <span>Lưu thành mẫu</span>
          </Button>
        </div>
        {missingRequired.length === 0 ? (
          <span className="inline-flex items-center gap-1 text-[11px] font-medium text-success-text">
            <CheckCircle2 className="h-3.5 w-3.5" aria-hidden="true" />
            <span>Đã ghép đủ trường bắt buộc</span>
          </span>
        ) : (
          <span className="text-[11px] font-medium text-danger-text">
            Còn thiếu {missingRequired.length} trường bắt buộc
          </span>
        )}
      </div>
      {profileLocalError ? (
        <p role="alert" className="text-xs text-danger-text">
          {profileLocalError}
        </p>
      ) : null}
    </div>
  );
}
