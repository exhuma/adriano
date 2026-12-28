/**
 * When to show that something is busy (module-ux-principles "Delayed
 * progress indicators"): most answers come quickly, and an indicator
 * for each of them would only flicker.
 */
import { onScopeDispose, readonly, ref, watch, type Ref } from "vue";

/** How long to wait before an indicator appears. */
export const INDICATOR_DELAY_MS = 1000;

/** Shortest time an indicator stays, so that it does not flash. */
export const INDICATOR_MIN_VISIBLE_MS = 500;

/**
 * Delay an indicator, and keep it for a moment once it is shown.
 *
 * :param busy: Whether the work is going on.
 * :returns: Whether to show the indicator.
 */
export function useDelayedIndicator(busy: () => boolean): Readonly<Ref<boolean>> {
  const visible = ref(false);
  let shownAt = 0;
  let timer: ReturnType<typeof setTimeout> | undefined;

  function show(): void {
    visible.value = true;
    shownAt = Date.now();
  }

  function hide(): void {
    visible.value = false;
  }

  watch(
    busy,
    (isBusy) => {
      clearTimeout(timer);
      if (isBusy && !visible.value) {
        timer = setTimeout(show, INDICATOR_DELAY_MS);
      } else if (!isBusy && visible.value) {
        const left = shownAt + INDICATOR_MIN_VISIBLE_MS - Date.now();
        timer = setTimeout(hide, Math.max(0, left));
      }
    },
    { immediate: true },
  );

  onScopeDispose(() => clearTimeout(timer));
  return readonly(visible);
}
