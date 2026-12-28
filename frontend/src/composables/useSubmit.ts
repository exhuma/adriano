/**
 * Sending a form or a change to the server: at most one request at a
 * time, and what the server said when it refused.
 */
import { ref } from "vue";

import { fieldErrors, refusalText } from "@/utils/apiErrors";

/**
 * State of one form.
 *
 * :param fields: The names under which the server reports a wrong
 *     value; see {@link fieldErrors}.
 * :param options: `hints` holds what to say about a field whose value
 *     has the wrong form, by the same names. `about` tells which field
 *     a message is about that names none.
 */
export function useSubmit(
  fields: readonly string[] = [],
  options: {
    hints?: Record<string, string>;
    about?: Record<string, RegExp>;
  } = {},
) {
  const busy = ref(false);
  /** Why it was refused, unless `errors` says it next to a field. */
  const error = ref<string | null>(null);
  /** Messages by field. */
  const errors = ref<Record<string, string>>({});

  /** Forget the refusal, for a fresh start. */
  function reset(): void {
    error.value = null;
    errors.value = {};
  }

  /** Say why the server refused, next to a field if it is about one. */
  function explain(caught: unknown): void {
    const named = Object.entries(fieldErrors(caught, fields));
    if (named.length) {
      errors.value = Object.fromEntries(
        named.map(([field, text]) => [
          field,
          text || (options.hints?.[field] ?? "This value is not valid."),
        ]),
      );
      return;
    }
    const text = refusalText(caught);
    const [field] =
      Object.entries(options.about ?? {}).find(([, words]) =>
        words.test(text),
      ) ?? [];
    if (field) {
      errors.value = { [field]: text };
    } else {
      error.value = text;
    }
  }

  /**
   * Run a request.
   *
   * :param send: Sends it, and handles the answer.
   * :returns: Whether it succeeded.
   */
  async function submit(send: () => Promise<void>): Promise<boolean> {
    if (busy.value) {
      return false;
    }
    busy.value = true;
    reset();
    try {
      await send();
      return true;
    } catch (caught) {
      explain(caught);
      return false;
    } finally {
      busy.value = false;
    }
  }

  return { busy, error, errors, reset, submit };
}
