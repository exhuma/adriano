/**
 * The sources and how they are doing, read again every few seconds
 * while a sync is queued or running, so its result appears by itself.
 */
import { onMounted, onUnmounted, ref } from "vue";

import { listSources, syncSource } from "@/api/sources";
import { withLoading } from "@/composables/useLoading";
import type { SourceOut } from "@/types/sources";
import { loadErrorText, loadErrorTitle } from "@/utils/apiErrors";

const REFRESH_MS = 3000;

export function useSources() {
  const state = ref<"loading" | "loaded" | "error">("loading");
  const loadError = ref({ title: "", text: "" });
  const syncError = ref<string | null>(null);
  const sources = ref<SourceOut[]>([]);
  let timer: ReturnType<typeof setTimeout> | undefined;
  let unmounted = false;

  /** Take over a new list; look again soon while a sync is under way. */
  function show(next: SourceOut[]): void {
    if (unmounted) {
      return;
    }
    sources.value = next;
    clearTimeout(timer);
    if (next.some((source) => source.activity !== "idle")) {
      timer = setTimeout(refresh, REFRESH_MS);
    }
  }

  /** Read the sources again without the loading state. */
  async function refresh(): Promise<void> {
    try {
      show(await listSources());
    } catch {
      // Keep what is shown, and try again.
      show(sources.value);
    }
  }

  async function load(): Promise<void> {
    state.value = "loading";
    try {
      show(await withLoading(() => listSources()));
      state.value = "loaded";
    } catch (error) {
      loadError.value = {
        title: loadErrorTitle(error, "the sources"),
        text: loadErrorText(error, "The sources could not be loaded"),
      };
      state.value = "error";
    }
  }

  /** Ask for a sync of *source*, then show that it is queued. */
  async function sync(source: SourceOut): Promise<void> {
    syncError.value = null;
    try {
      await syncSource(source);
      await refresh();
    } catch (error) {
      syncError.value = loadErrorText(
        error,
        `The sync of ${source.name} could not be started`,
      );
    }
  }

  onMounted(load);
  onUnmounted(() => {
    unmounted = true;
    clearTimeout(timer);
  });

  return { state, loadError, syncError, sources, load, sync };
}
