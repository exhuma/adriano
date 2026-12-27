import type { SearchItem, SearchPage } from "@/types/records";

/** A pending published decision; pass only the fields a test varies. */
export function searchItem(overrides: Partial<SearchItem> = {}): SearchItem {
  return {
    space: "platform",
    adr_uuid: "11111111-1111-1111-1111-111111111111",
    title: "Use PostgreSQL",
    source_id: "id-of-central",
    source: "central",
    project: "platform",
    path: "doc/decisions/x.md",
    ref: "main",
    kind: "published",
    record_kind: "decision",
    approval_state: "pending",
    approvable: true,
    issue_counts: { error: 0, warning: 0 },
    erratum_for_title: null,
    ...overrides,
  };
}

/** A single-page result for the given items. */
function pageOf(items: SearchItem[]): SearchPage {
  return { items, total: items.length, page: 1, page_size: 20 };
}

export const emptySearchPage: SearchPage = pageOf([]);
