/**
 * Two-way URL sync for the search landing page's filters.
 *
 * Keeps `q`, the repeatable `namespace`, `source`, `project`, `state`, `needs_approval`,
 * `record_type`, `draft`, and `page` in the route's query string, so a search
 * is shareable by link and browser back/forward restores it
 * (module-ux-principles "Feedback & visibility of system status":
 * the URL is always an honest reflection of what is on screen).
 * Typing into the free-text field is debounced before it reaches the
 * URL -- and therefore before it triggers a new request -- while the
 * source/project/state/needs_approval/record_type/draft filters and
 * pagination apply immediately. Changing any filter other than
 * `page` resets pagination back to page 1.
 */
import { computed, ref, watch } from "vue";
import { useRoute } from "vue-router";
import type { LocationQuery } from "vue-router";

import {
  DEFAULT_DEBOUNCE_MS,
  readPage,
  readString,
  readStringList,
  useUrlQuerySync,
} from "@/composables/urlQuery";
import type {
  DraftFilter,
  RecordState,
  RecordTypeFilter,
  SearchSort,
} from "@/types/records";

/** The state filter: one of the two record states, or "all". */
export type StateFilter = RecordState | "";

/** Decisions only (the default, omitted from the URL), to avoid
 *  cluttering shared links with the common case. */
export const DEFAULT_RECORD_TYPE: RecordTypeFilter = "decision";

/** Drafts are shown with the rest by default (omitted from the URL). */
export const DEFAULT_DRAFT_FILTER: DraftFilter = "show";

const FILTER_KEYS = [
  "q",
  "namespace",
  "source",
  "project",
  "state",
  "needs_approval",
  "record_type",
  "draft",
  "sort",
  "page",
] as const;

function readBoolean(value: unknown): boolean {
  return value === "true";
}

/**
 * Normalise a raw `record_type` query value: an invalid or missing
 * value falls back to the default (decisions only), exactly like
 * {@link useSearchQuery} itself, so every reader of the URL agrees on
 * what counts as "the default" (SearchView's `committedParams` reads
 * this too, rather than re-validating the raw string itself).
 *
 * :param value: Raw `route.query.record_type` value.
 * :returns: A valid `RecordTypeFilter`, defaulting to `"decision"`.
 */
export function readRecordType(value: unknown): RecordTypeFilter {
  return value === "erratum" || value === "all" ? value : DEFAULT_RECORD_TYPE;
}

/**
 * Normalise a raw `draft` query value, which mirrors the API's own
 * `draft` parameter: `true` shows only drafts, `false` hides them, and
 * anything else (missing or invalid) shows them with the rest.
 *
 * :param value: Raw `route.query.draft` value.
 * :returns: The draft filter.
 */
export function readDraftFilter(value: unknown): DraftFilter {
  if (value === "true") {
    return "only";
  }
  return value === "false" ? "hide" : DEFAULT_DRAFT_FILTER;
}

/**
 * The API's `draft` parameter for a draft filter, also used as its URL
 * value.
 *
 * :param filter: The draft filter.
 * :returns: `true` for only drafts, `false` to hide them, `undefined`
 *     (omitted) to show them with the rest.
 */
export function draftParam(filter: DraftFilter): boolean | undefined {
  if (filter === "show") {
    return undefined;
  }
  return filter === "only";
}

/** The URL value of a draft filter: the API parameter as text. */
function draftQueryValue(filter: DraftFilter): string | undefined {
  const param = draftParam(filter);
  return param === undefined ? undefined : String(param);
}

/** The sort used when `sort` is omitted: `relevance` when a query is
 *  set, else `title`. The backend applies the same default,
 *  so omitting `sort` from the URL/request when it equals this never
 *  changes what is actually requested. */
export function defaultSort(hasQuery: boolean): SearchSort {
  return hasQuery ? "relevance" : "title";
}

/**
 * Normalise a raw `sort` query value against whether a query is set.
 *
 * An unknown or missing value falls back to {@link defaultSort}, and
 * `"relevance"` without a query gracefully falls back to `"title"`
 * ("relevance without q falls back to title") -- so a
 * stale or hand-edited URL (`sort=relevance` after `q` was removed)
 * never selects an option the sort `v-select` doesn't offer, exactly
 * like {@link readRecordType} does for `record_type`.
 *
 * :param value: Raw `route.query.sort` value.
 * :param hasQuery: Whether the free-text `q` filter is set.
 * :returns: A valid `SearchSort`.
 */
export function readSort(value: unknown, hasQuery: boolean): SearchSort {
  if (value === "relevance") {
    return hasQuery ? "relevance" : "title";
  }
  if (value === "title" || value === "recent") {
    return value;
  }
  return defaultSort(hasQuery);
}

/**
 * Normalise a raw `sort` URL value to an *explicit* choice, or
 * `null` when there is none -- missing, or not one of the three
 * valid literals (P11-R-02). `null` is the "no explicit choice yet"
 * state: {@link useSearchQuery}'s `sort` getter falls back to
 * {@link defaultSort} for it on every read, so the default tracks
 * `q` through ordinary reactivity (typing a query turns the
 * *default* into Relevance) instead of a concrete value computed
 * once at mount time and never revisited.
 *
 * :param value: Raw `route.query.sort` value.
 * :returns: The explicit sort literal, or `null` when none was set.
 */
export function readExplicitSort(value: unknown): SearchSort | null {
  if (value === "relevance" || value === "title" || value === "recent") {
    return value;
  }
  return null;
}

/** Options for {@link useSearchQuery}. */
export interface UseSearchQueryOptions {
  /** Debounce delay (ms) applied to the free-text `q` filter. */
  debounceMs?: number;
}

/** Reactive filters kept in sync with the URL query string. */
export function useSearchQuery(options: UseSearchQueryOptions = {}) {
  const debounceMs = options.debounceMs ?? DEFAULT_DEBOUNCE_MS;
  const route = useRoute();

  const q = ref(readString(route.query.q));
  const namespaces = ref<string[]>(readStringList(route.query.namespace));
  const source = ref(readString(route.query.source));
  const project = ref(readString(route.query.project));
  const state = ref<StateFilter>(readString(route.query.state) as StateFilter);
  const needsApproval = ref(readBoolean(route.query.needs_approval));
  const recordType = ref<RecordTypeFilter>(readRecordType(route.query.record_type));
  const draft = ref<DraftFilter>(readDraftFilter(route.query.draft));
  // The user's last explicit sort choice, or `null` when none has
  // been made yet (P11-R-02) -- *not* a concrete `SearchSort` read
  // once at mount time, which would otherwise permanently shadow
  // `defaultSort`: typing a query from the landing page must turn
  // the *default* into Relevance, which only happens while no
  // explicit choice is on record. Exposed as the writable computed
  // `sort` below, which re-applies `readSort`'s
  // relevance-needs-a-query rule (or, with no explicit choice,
  // `defaultSort` directly) on every read -- so clearing the query
  // flips the *effective* value (and the select's display) straight
  // to "title" through normal reactivity, with no separate watcher
  // needed to keep the two in sync.
  const rawSort = ref<SearchSort | null>(
    readExplicitSort(route.query.sort),
  );
  const sort = computed<SearchSort>({
    get: () =>
      rawSort.value === null
        ? defaultSort(q.value !== "")
        : readSort(rawSort.value, q.value !== ""),
    set: (value) => {
      rawSort.value = value;
    },
  });
  const page = ref(readPage(route.query.page));

  // Restore filters on browser back/forward (or any external
  // navigation to this route with different query parameters). A
  // pending debounce from the field the user just left is discarded
  // so it cannot overwrite the state the user navigated to.
  function restoreFromQuery(query: LocationQuery): void {
    const nextQ = readString(query.q);
    const nextNamespaces = readStringList(query.namespace);
    const nextSource = readString(query.source);
    const nextProject = readString(query.project);
    const nextState = readString(query.state) as StateFilter;
    const nextNeedsApproval = readBoolean(query.needs_approval);
    const nextRecordType = readRecordType(query.record_type);
    const nextDraft = readDraftFilter(query.draft);
    // `readExplicitSort`, not `readSort`: a URL navigated to with
    // no `sort` param must restore "no explicit choice" (`null`),
    // not a concrete value locked in via the `sort` setter below
    // -- otherwise navigating back to a plain `?q=...` URL would
    // re-introduce the P11-R-02 lock-in bug this ref exists to
    // avoid. Assigned straight to `rawSort`, bypassing the `sort`
    // computed's setter (which only ever accepts a concrete
    // `SearchSort`, never `null`).
    const nextRawSort = readExplicitSort(query.sort);
    const nextPage = readPage(query.page);
    if (q.value !== nextQ) q.value = nextQ;
    if (namespaces.value.join("\u0000") !== nextNamespaces.join("\u0000")) {
      namespaces.value = nextNamespaces;
    }
    if (source.value !== nextSource) source.value = nextSource;
    if (project.value !== nextProject) project.value = nextProject;
    if (state.value !== nextState) state.value = nextState;
    if (needsApproval.value !== nextNeedsApproval) needsApproval.value = nextNeedsApproval;
    if (recordType.value !== nextRecordType) recordType.value = nextRecordType;
    if (draft.value !== nextDraft) draft.value = nextDraft;
    if (rawSort.value !== nextRawSort) rawSort.value = nextRawSort;
    if (page.value !== nextPage) page.value = nextPage;
  }

  const { applyFilterChange, clearFilters: clearUrlFilters } = useUrlQuerySync({
    keys: FILTER_KEYS,
    page,
    debounceMs,
    currentQuery: () => ({
      q: q.value || undefined,
      namespace: namespaces.value.length > 0 ? [...namespaces.value] : undefined,
      source: source.value || undefined,
      project: project.value || undefined,
      state: state.value || undefined,
      needs_approval: needsApproval.value ? "true" : undefined,
      record_type: recordType.value !== DEFAULT_RECORD_TYPE ? recordType.value : undefined,
      draft: draftQueryValue(draft.value),
      sort: sort.value !== defaultSort(q.value !== "") ? sort.value : undefined,
      page: page.value > 1 ? String(page.value) : undefined,
    }),
    restore: restoreFromQuery,
  });

  watch(q, () => applyFilterChange(true));
  // `rawSort`, not the `sort` computed, is the watch source: an
  // explicit sort selection (which mutates `rawSort`) applies right
  // away, like the other immediate filters, but `sort`'s own
  // relevance-needs-a-query fallback firing because `q` changed must
  // not jump the URL ahead of `q`'s own debounce -- it is picked up
  // naturally once that debounce commits and `currentQuery()` reads
  // the (by-then up to date) `sort.value` getter.
  watch([namespaces, source, project, state, needsApproval, recordType, draft, rawSort], () =>
    applyFilterChange(false),
  );

  /** Whether any filter (other than pagination) is currently set. */
  const hasActiveFilters = computed(
    () =>
      q.value !== "" ||
      namespaces.value.length > 0 ||
      source.value !== "" ||
      project.value !== "" ||
      state.value !== "" ||
      needsApproval.value ||
      recordType.value !== DEFAULT_RECORD_TYPE ||
      draft.value !== DEFAULT_DRAFT_FILTER,
  );

  /** Resets every filter and pagination to defaults and clears the URL. */
  function clearFilters(): void {
    clearUrlFilters(() => {
      q.value = "";
      namespaces.value = [];
      source.value = "";
      project.value = "";
      state.value = "";
      needsApproval.value = false;
      recordType.value = DEFAULT_RECORD_TYPE;
      draft.value = DEFAULT_DRAFT_FILTER;
      rawSort.value = null;
      page.value = 1;
    });
  }

  return {
    q,
    namespaces,
    source,
    project,
    state,
    needsApproval,
    recordType,
    draft,
    sort,
    page,
    hasActiveFilters,
    clearFilters,
  };
}
