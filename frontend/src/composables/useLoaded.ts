/**
 * Something a page shows, read from the server: whether it is still
 * loading, why it could not be loaded, and how to read it again.
 */
import { onMounted, ref, shallowRef } from "vue";

import { ApiError } from "@/api";
import { withLoading } from "@/composables/useLoading";
import { loadErrorText, loadErrorTitle } from "@/utils/apiErrors";

/**
 * Load something when the component is mounted.
 *
 * :param read: Reads it.
 * :param subject: What it is, to end "Couldn't load ..." with.
 * :returns: The state. `load` starts over with the loading state;
 *     `refresh` keeps what is shown until the answer is there, and
 *     when there is none.
 */
export function useLoaded<T>(read: () => Promise<T>, subject: string) {
  const state = ref<"loading" | "loaded" | "error">("loading");
  const error = ref({ title: "", text: "", status: 0 });
  const data = shallowRef<T>();

  async function load(): Promise<void> {
    state.value = "loading";
    try {
      data.value = await withLoading(read);
      state.value = "loaded";
    } catch (caught) {
      error.value = {
        title: loadErrorTitle(caught, subject),
        text: loadErrorText(caught, "The server did not send it"),
        status: caught instanceof ApiError ? caught.status : 0,
      };
      state.value = "error";
    }
  }

  async function refresh(): Promise<void> {
    try {
      data.value = await read();
    } catch {
      // What is shown stays; the next attempt may succeed.
    }
  }

  onMounted(load);
  return { state, error, data, load, refresh };
}
