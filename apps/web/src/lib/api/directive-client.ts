import { requestJson } from "@/lib/api/client";
import { toQuery } from "@/lib/api/query";
import type {
  Directive,
  DirectiveFilter,
  DirectiveList,
  IssueDirectivePayload,
} from "@/types/directives";

const BASE = "/api/v1/messages/directives";

export function fetchDirectives(
  query: {
    show?: DirectiveFilter;
    locationId?: string | null;
    /** Only this one, for a link that opens a single policy. */
    directiveId?: string | null;
    page?: number;
    pageSize?: number;
  },
  signal?: AbortSignal,
): Promise<DirectiveList> {
  return requestJson<DirectiveList>(
    `${BASE}${toQuery({
      show: query.show,
      location_id: query.locationId,
      directive_id: query.directiveId,
      page: query.page,
      page_size: query.pageSize,
    })}`,
    { signal, bypassCache: true },
  );
}

export function issueDirective(payload: IssueDirectivePayload): Promise<Directive> {
  return requestJson<Directive>(BASE, { method: "POST", body: payload });
}

export function confirmDirective(directiveId: string): Promise<Directive> {
  return requestJson<Directive>(`${BASE}/${encodeURIComponent(directiveId)}/confirm`, {
    method: "POST",
    body: {},
  });
}
