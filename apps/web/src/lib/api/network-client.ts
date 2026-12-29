import { requestJson } from "@/lib/api/client";
import type { OrgNetwork } from "@/types/network";
import type {
  CreateOrgLocationPayload,
  OrgLocationItem,
  UpdateOrgLocationPayload,
} from "@/types/organization";

export function fetchOrgNetwork(signal?: AbortSignal): Promise<OrgNetwork> {
  return requestJson<OrgNetwork>("/api/v1/org/network", { signal, bypassCache: true });
}

export function createPlace(payload: CreateOrgLocationPayload): Promise<OrgLocationItem> {
  return requestJson<OrgLocationItem>("/api/v1/org/locations", { method: "POST", body: payload });
}

export function updatePlace(
  locationId: string,
  payload: UpdateOrgLocationPayload,
): Promise<OrgLocationItem> {
  return requestJson<OrgLocationItem>(`/api/v1/org/locations/${encodeURIComponent(locationId)}`, {
    method: "PATCH",
    body: payload,
  });
}
