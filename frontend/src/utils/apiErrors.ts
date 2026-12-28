/**
 * Shared helpers for turning an `ApiError` into user-facing text,
 * for the authorization-specific cases every read/write view needs
 * to handle the same way (module-ux-principles "Write recovery
 * messages for humans").
 */
import { ApiError } from "@/api";

/**
 * Read the `detail` string out of an error body shaped
 * `{detail, code?}`, when present.
 *
 * :param error: An `ApiError` from a failed `api.*` call.
 * :returns: The server-provided detail, or `undefined`.
 */
export function errorDetail(error: ApiError): string | undefined {
  const data = error.data;
  if (typeof data === "object" && data !== null && "detail" in data) {
    const detail = (data as { detail?: unknown }).detail;
    return typeof detail === "string" ? detail : undefined;
  }
  return undefined;
}

/**
 * Whether *error* is a 403 from a missing permission.
 *
 * :param error: Caught value, typically from an `api.*` call.
 * :returns: `true` for an `ApiError` with `status === 403`.
 */
export function isForbidden(error: unknown): error is ApiError {
  return error instanceof ApiError && error.status === 403;
}

/**
 * A generic "no access" message naming the missing permission (the
 * backend's own `detail` already does this, e.g. "the 'read'
 * permission is required; ask an administrator for a role that
 * grants it") without naming any specific person.
 *
 * :param error: A 403 `ApiError` (see `isForbidden`).
 * :returns: The message to show.
 */
export function forbiddenText(error: ApiError): string {
  return (
    errorDetail(error) ??
    "You don't have permission to do this. Ask an administrator for a " +
      "role that grants it."
  );
}

/**
 * Text for a failed list/page load: the permission message on a 403,
 * the status number for any other API error, a plain retry hint
 * otherwise.
 *
 * :param error: Caught value from an `api.*` call.
 * :param subject: Sentence start naming what failed, without a
 *   trailing period (e.g. "The list could not be loaded").
 * :returns: The message to show.
 */
export function loadErrorText(error: unknown, subject: string): string {
  if (isForbidden(error)) {
    return forbiddenText(error);
  }
  const status = error instanceof ApiError ? ` (status ${error.status})` : "";
  return `${subject}${status}. Check your connection and try again.`;
}

/**
 * Heading for a failed load: "No access" on a 403, otherwise
 * "Couldn't load <subject>".
 *
 * :param error: Caught value from an `api.*` call.
 * :param subject: What failed, without article-leading capital (e.g.
 *   "this record", "source status").
 * :returns: The heading to show.
 */
export function loadErrorTitle(error: unknown, subject: string): string {
  return isForbidden(error) ? "No access" : `Couldn't load ${subject}`;
}

/**
 * Read the stable `code` string out of an error body shaped
 * `{detail, code, hint?}`, when present.
 *
 * :param error: An `ApiError` from a failed `api.*` call.
 * :returns: The server-provided code, or `undefined`.
 */
export function errorCode(error: ApiError): string | undefined {
  const data = error.data;
  if (typeof data === "object" && data !== null && "code" in data) {
    const code = (data as { code?: unknown }).code;
    return typeof code === "string" ? code : undefined;
  }
  return undefined;
}

/**
 * Read the `hint` string out of an error body shaped
 * `{detail, code, hint?}`, when present. The server's hints are
 * lowercase sentence fragments by convention ("sign in to see
 * more"); the first letter is upper-cased here so every place that
 * shows one reads it as a sentence.
 *
 * :param error: An `ApiError` from a failed `api.*` call.
 * :returns: The server-provided hint, capitalised, or `undefined`.
 */
export function errorHint(error: ApiError): string | undefined {
  const data = error.data;
  if (typeof data === "object" && data !== null && "hint" in data) {
    const hint = (data as { hint?: unknown }).hint;
    return typeof hint === "string"
      ? hint.charAt(0).toUpperCase() + hint.slice(1)
      : undefined;
  }
  return undefined;
}

/** Write *text* as a sentence: the server's messages are fragments. */
function asSentence(text: string): string {
  const sentence = text.charAt(0).toUpperCase() + text.slice(1);
  return /[.!?]$/.test(sentence) ? sentence : `${sentence}.`;
}

/**
 * What the server said about a refused change, for the person who
 * tried it.
 *
 * :param error: Caught value from an `api.*` call.
 * :returns: The server's reason as a sentence, else what to do next.
 */
export function refusalText(error: unknown): string {
  const detail = error instanceof ApiError ? errorDetail(error) : undefined;
  if (detail) {
    return asSentence(detail);
  }
  const status = error instanceof ApiError ? ` (status ${error.status})` : "";
  return `That didn't work${status}. Check your connection and try again.`;
}

/** Pydantic's words for a value of the wrong form: no help to a person. */
const TECHNICAL = /^(string|input|value) should /i;

/**
 * Split what the server says about a form into messages per field.
 *
 * The backend answers 422 with `field: message` parts, joined by `; `,
 * or with FastAPI's list of `{loc, msg}`.
 *
 * :param error: Caught value from an `api.*` call.
 * :param fields: The fields of the form, by their name at the server
 *     (the first part of `groups.0`).
 * :returns: The message of each field that the server names. A field
 *     whose value has the wrong form gets an empty message: the form
 *     knows better how to say it.
 */
export function fieldErrors(
  error: unknown,
  fields: readonly string[],
): Record<string, string> {
  if (!(error instanceof ApiError) || error.status !== 422) {
    return {};
  }
  const detail = (error.data as { detail?: unknown } | null)?.detail;
  const parts: [string, string][] = Array.isArray(detail)
    ? detail.map(({ loc, msg }) => [String(loc.at(-1)), String(msg)])
    : String(detail)
        .split("; ")
        .map((part) => {
          const [name, ...message] = part.split(": ");
          return [name!.split(".")[0]!, message.join(": ")];
        });
  return Object.fromEntries(
    parts
      .filter(([name, message]) => fields.includes(name) && message)
      .map(([name, message]) => [
        name,
        TECHNICAL.test(message) ? "" : asSentence(message),
      ]),
  );
}
