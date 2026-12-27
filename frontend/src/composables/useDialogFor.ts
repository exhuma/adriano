/**
 * A dialog that is about one item of a list.
 *
 * The item stays while the dialog closes, so that its text does not
 * change during the animation.
 */
import { ref, shallowRef } from "vue";

export function useDialogFor<T>() {
  const open = ref(false);
  const item = shallowRef<T>();

  /** Open the dialog for *next*. */
  function show(next: T): void {
    item.value = next;
    open.value = true;
  }

  return { open, item, show };
}
