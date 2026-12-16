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
