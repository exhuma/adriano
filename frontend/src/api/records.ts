/**
 * Typed calls to the records/facets read API. Every call goes
 * through the shared `api` client (see `@/api`), which owns
 * authentication headers and error shaping; this module only builds
 * paths and query strings.
 */
import { api } from "@/api";
import { toQueryString } from "@/api/query";
import type { RecordDiffOut } from "@/types/approval";
import type {
  RecordDetail,
  SearchItem,
  SearchPage,
  SearchParams,
} from "@/types/records";
import type { FacetsOut } from "@/types/sources";
import { encodeRefPath, recordBase } from "@/utils/recordPaths";

export type { RecordDetail, SearchItem, SearchPage, SearchParams };

/**
 * Search the catalog with the phase 1 filters.
 *
 * :param params: Free text, source/project/state/record-type/draft
 *     filters, result order (`sort`; omitted for the server default --
 *     see `SearchParams.sort`), and pagination. `toQueryString` drops
 *     `sort` from the request whenever it is `undefined`, exactly
 *     like every other optional filter. It also drops `false`, so
 *     `draft` is sent as text: `draft=false` leaves drafts out.
 * :returns: The matching page of results.
 */
export function searchRecords(params: SearchParams): Promise<SearchPage> {
  const draft = params.draft === undefined ? undefined : String(params.draft);
  const query = toQueryString({ ...params, draft });
  return api.get<SearchPage>(`/api/v1/records${query}`);
}

/**
 * Fetch one ADR's detail page.
 *
 * :param namespace: The ADR's namespace id.
 * :param adrUuid: The ADR's UUID.
 * :param ref: A candidate's ref (slashes allowed); omitted for the
 *     ADR page, which shows the published row, else the newest
 *     candidate.
 * :returns: The detail payload.
 * :throws ApiError: With `status === 404` when the ADR (or the
 *     candidate at that ref) does not exist.
 */
export function getRecord(
  namespace: string,
  adrUuid: string,
  ref?: string,
): Promise<RecordDetail> {
  const base = `/api/v1${recordBase(namespace, adrUuid)}`;
  return api.get<RecordDetail>(
    ref === undefined ? base : `${base}/candidates/${encodeRefPath(ref)}`,
  );
}

/**
 * List sources and their projects, for the filter selects.
 *
 * :returns: The facets payload.
 */
export function getFacets(): Promise<FacetsOut> {
  return api.get<FacetsOut>("/api/v1/facets");
}

/** Digests to diff; omitted sides fall back to the server default. */
export interface DiffParams {
  /** A candidate's ref; omitted for the published row. */
  ref?: string;
  /** Base digest (query `from`); default: last decided, else previous. */
  from?: string;
  /** Target digest (query `to`); default: the current digest. */
  to?: string;
}

/**
 * Diff two stored snapshots of an ADR.
 *
 * :param namespace: The ADR's namespace id.
 * :param adrUuid: The ADR's UUID.
 * :param params: Optional row ref and base/target digests; only
 *     digests related to the ADR are accepted (404 `unknown_revision` otherwise).
 * :returns: The diff payload.
 */
export function getRecordDiff(
  namespace: string,
  adrUuid: string,
  params: DiffParams = {},
): Promise<RecordDiffOut> {
  const query = toQueryString({
    ref: params.ref,
    from: params.from,
    to: params.to,
  });
  return api.get<RecordDiffOut>(
    `/api/v1${recordBase(namespace, adrUuid)}/diff${query}`,
  );
}
