/**
 * Copying a text, with a short confirmation that also reaches assistive
 * technology.
 */
import { onBeforeUnmount, ref } from "vue";

const SHOWN_MS = 2000;

/** State of one copy button. */
export function useClipboard() {
  /** `failed`: the browser forbids it, for example without HTTPS. */
  const outcome = ref<"idle" | "copied" | "failed">("idle");
  let timer: ReturnType<typeof setTimeout> | undefined;

  /** Copy *text*; the confirmation goes away by itself. */
  async function copy(text: string): Promise<void> {
    clearTimeout(timer);
    try {
      await navigator.clipboard.writeText(text);
      outcome.value = "copied";
      timer = setTimeout(() => {
        outcome.value = "idle";
      }, SHOWN_MS);
    } catch {
      outcome.value = "failed";
    }
  }

  onBeforeUnmount(() => clearTimeout(timer));
  return { outcome, copy };
}
