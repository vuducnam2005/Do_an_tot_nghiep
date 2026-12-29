"use client";

import { SERVICE_LEVEL_OPTIONS } from "@/components/decisions/policy-helpers";
import { mapScopeModeLabelVi } from "@/components/replenishment/replenishment-helpers";
import { FilterBar, type FilterChip } from "@/components/ui/filter-bar";
import { HelpPopover } from "@/components/ui/popover";
import { FILTER_CONTROL, Segmented } from "@/components/ui/segmented";
import { cn } from "@/lib/utils";
import type {
  ReplenishmentHorizonDays,
  ReplenishmentScopeMode,
  ReplenishmentWorkspaceResponse,
  ServiceLevelCode,
} from "@/types/replenishment";

export interface ReplenishmentFilters {
  scopeMode: ReplenishmentScopeMode;
  locationId: string;
  category: string;
  horizonDays: ReplenishmentHorizonDays;
  serviceLevel: ServiceLevelCode;
  budgetCap: string;
  includeOpenDrafts: boolean;
  transferFirst: boolean;
}

export const DEFAULT_FILTERS: ReplenishmentFilters = {
  scopeMode: "LOCATION",
  locationId: "",
  category: "",
  horizonDays: 7,
  serviceLevel: "SL_90",
  budgetCap: "",
  includeOpenDrafts: true,
  transferFirst: true,
};

interface Props {
  workspace: ReplenishmentWorkspaceResponse | null;
  isBranchScoped: boolean;
  value: ReplenishmentFilters;
  onChange: (patch: Partial<ReplenishmentFilters>) => void;
}

const HORIZONS = ([7, 14, 30] as const).map((days) => ({ value: days, label: `${days} ngày` }));

function SafetyHelp() {
  return (
    <HelpPopover label="Cách tính mức an toàn">
      <p>
        Đệm an toàn = z × độ lệch bán mỗi ngày × √(số ngày chờ hàng), với z = 0,84 (80%), 1,28
        (90%), 1,64 (95%).
      </p>
      <p>Mức càng cao càng ít hết hàng, nhưng cần nhiều vốn hơn.</p>
    </HelpPopover>
  );
}

function MainFields({ workspace, value, onChange, stacked = false }: Props & { stacked?: boolean }) {
  const select = cn(FILTER_CONTROL, stacked ? "w-full" : "min-w-0 flex-1");
  const toOneStore = value.scopeMode === "CHAIN_SKU";
  return (
    <>
      <select
        aria-label={toOneStore ? "Nơi nhận hàng" : "Chi nhánh"}
        data-testid="rep-location-select"
        value={value.locationId}
        onChange={(event) => onChange({ locationId: event.target.value })}
        className={select}
      >
        {toOneStore ? null : <option value="">Tất cả chi nhánh</option>}
        {(workspace?.locations ?? []).map((item) => (
          <option key={item.location_id} value={item.location_id}>
            {item.location_name}
          </option>
        ))}
      </select>
      <select
        aria-label="Danh mục"
        data-testid="rep-category-select"
        value={value.category}
        onChange={(event) => onChange({ category: event.target.value })}
        className={select}
      >
        <option value="">Tất cả danh mục</option>
        {(workspace?.categories ?? []).map((name) => (
          <option key={name} value={name}>
            {name}
          </option>
        ))}
      </select>
      <div className={cn("flex items-center gap-1", stacked ? "w-full" : "min-w-0 flex-1")}>
        <select
          aria-label="Mức an toàn"
          data-testid="rep-service-level-select"
          value={value.serviceLevel}
          onChange={(event) => onChange({ serviceLevel: event.target.value as ServiceLevelCode })}
          className={cn(FILTER_CONTROL, "min-w-0 flex-1")}
        >
          {SERVICE_LEVEL_OPTIONS.map((option) => (
            <option key={option.value} value={option.value}>
              {option.label}
            </option>
          ))}
        </select>
        <SafetyHelp />
      </div>
      <Segmented
        label="Kỳ cần đủ hàng"
        options={HORIZONS}
        value={value.horizonDays}
        onChange={(horizonDays) => onChange({ horizonDays })}
        className={stacked ? "w-full" : undefined}
      />
    </>
  );
}

function AdvancedFields({ workspace, isBranchScoped, value, onChange }: Props) {
  const check = "flex cursor-pointer items-start gap-2 text-sm text-on-surface";
  return (
    <div className="space-y-3">
      {isBranchScoped ? null : (
        <label className="block space-y-1 text-xs font-medium text-text-secondary">
          Cách bù hàng
          <select
            data-testid="rep-scope-mode-select"
            value={value.scopeMode}
            onChange={(event) => {
              const scopeMode = event.target.value as ReplenishmentScopeMode;
              onChange({
                scopeMode,
                locationId:
                  scopeMode === "CHAIN_SKU"
                    ? value.locationId || workspace?.locations[0]?.location_id || ""
                    : "",
              });
            }}
            className={cn(FILTER_CONTROL, "w-full")}
          >
            <option value="LOCATION">{mapScopeModeLabelVi("LOCATION")}</option>
            <option value="CHAIN_SKU">{mapScopeModeLabelVi("CHAIN_SKU")}</option>
          </select>
        </label>
      )}
      <label className="block space-y-1 text-xs font-medium text-text-secondary">
        Tiền mua tối đa (đồng)
        <input
          data-testid="rep-budget-cap-input"
          type="text"
          inputMode="numeric"
          value={value.budgetCap}
          onChange={(event) => onChange({ budgetCap: event.target.value })}
          placeholder="Không giới hạn"
          className={cn(FILTER_CONTROL, "w-full tabular-nums placeholder:text-text-muted")}
        />
      </label>
      <label className={check}>
        <input
          type="checkbox"
          checked={value.includeOpenDrafts}
          onChange={(event) => onChange({ includeOpenDrafts: event.target.checked })}
          className="mt-0.5 h-4 w-4 accent-primary"
        />
        Trừ phần đã có phiếu nháp
      </label>
      <label className={check}>
        <input
          type="checkbox"
          checked={value.transferFirst}
          disabled={value.scopeMode === "CHAIN_SKU"}
          onChange={(event) => onChange({ transferFirst: event.target.checked })}
          className="mt-0.5 h-4 w-4 accent-primary"
        />
        Điều chuyển trước, mua sau
      </label>
    </div>
  );
}

export function ReplenishmentToolbar(props: Props) {
  const { value, onChange } = props;
  const chips: FilterChip[] = [];
  const chip = (key: string, label: string, reset: Partial<ReplenishmentFilters>) =>
    chips.push({ key, label, onClear: () => onChange(reset) });
  if (value.scopeMode === "CHAIN_SKU")
    chip("scope", "Mua về một nơi", { scopeMode: "LOCATION", locationId: "" });
  if (value.budgetCap.trim())
    chip("budget", `Tối đa ${value.budgetCap.trim()} đ`, { budgetCap: "" });
  if (!value.includeOpenDrafts)
    chip("drafts", "Không trừ phiếu nháp", { includeOpenDrafts: true });
  if (!value.transferFirst && value.scopeMode !== "CHAIN_SKU")
    chip("transfer", "Không điều chuyển", { transferFirst: true });

  return (
    <FilterBar
      testId="rep-filters"
      main={(stacked) => <MainFields {...props} stacked={stacked} />}
      advanced={<AdvancedFields {...props} />}
      chips={chips}
      activeCount={Number(Boolean(value.locationId)) + Number(Boolean(value.category))}
    />
  );
}
