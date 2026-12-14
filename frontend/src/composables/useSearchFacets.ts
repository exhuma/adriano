/**
 * Loads the catalog's search facets (sources and their projects) and
 * derives the `namespace`/`source`/`project` filter dropdown options,
 * the namespace ones from `/me` with the facets' counts added,
 * narrowing the project list to the current source when one is
 * selected. Extracted from `SearchView.vue`
 * along a
 * natural seam: "load facets and keep the filter options/selection
 * consistent with them" is one cohesive responsibility, independent
 * of fetching search results for the committed query.
 */
import { computed, onMounted, ref, watch, type Ref } from "vue";

import { getFacets } from "@/api/records";
import { useMe } from "@/composables/useMe";
import type { FacetsOut } from "@/types/sources";
import type { SelectOption } from "@/types/ui";

/** One labelled option for a `v-select`. */
export type FacetOption<T> = SelectOption<T>;

/**
 * :param source: The current `source` filter value.
 * :param project: The current `project` filter value; reset to `""`
 *     whenever it stops being a valid choice under `source`.
 * :returns: Whether loading the facets failed, and the derived
 *     source/project dropdown options.
 */
export function useSearchFacets(source: Ref<string>, project: Ref<string>) {
  const facets = ref<FacetsOut | null>(null);
  const facetsFailed = ref(false);

  onMounted(async () => {
    try {
      facets.value = await getFacets();
    } catch {
      facetsFailed.value = true;
    }
  });

  // The options and their titles come from `/me`, so the filter is
  // the same on every page; the facets only add a count to the options
  // they list (they count decision rows). Titles are shown, ids are the
  // values (and what the URL holds).
  const { visibleNamespaces } = useMe();
  const namespaceOptions = computed<FacetOption<string>[]>(() => {
    const counts = new Map(
      (facets.value?.namespaces ?? []).map((entry) => [entry.id, entry.count]),
    );
    return visibleNamespaces().map(({ id, title, publicOnly }) => ({
      title: counts.has(id) ? `${title} (${counts.get(id)})` : title,
      value: id,
      // A public namespace the caller cannot read shows published
      // records only; one subtitle prop marks it in the options.
      ...(publicOnly ? { props: { subtitle: "Public" } } : {}),
    }));
  });

  const sourceOptions = computed<FacetOption<string>[]>(() => {
    if (!facets.value) {
      return [];
    }
    return facets.value.sources.map((entry) => ({
      title: `${entry.source_id} (${entry.count})`,
      value: entry.source_id,
    }));
  });

  const projectOptions = computed<FacetOption<string>[]>(() => {
    if (!facets.value) {
      return [];
    }
    if (source.value) {
      const match = facets.value.sources.find(
        (entry) => entry.source_id === source.value,
      );
      return (match?.projects ?? []).map((entry) => ({
        title: `${entry.project} (${entry.count})`,
        value: entry.project,
      }));
    }
    const merged = new Map<string, number>();
    for (const entry of facets.value.sources) {
      for (const proj of entry.projects) {
        merged.set(proj.project, (merged.get(proj.project) ?? 0) + proj.count);
      }
    }
    return [...merged.entries()].map(([value, count]) => ({
      title: `${value} (${count})`,
      value,
    }));
  });

  // Changing the source narrows the project list; drop a project
  // that no longer belongs to it rather than silently keeping an
  // invisible filter active.
  watch(source, () => {
    if (project.value && !projectOptions.value.some((o) => o.value === project.value)) {
      project.value = "";
    }
  });

  return {
    facetsFailed,
    namespaceOptions,
    sourceOptions,
    projectOptions,
  };
}
