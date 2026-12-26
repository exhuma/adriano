/** Query-string building shared by the API modules. */

/** Build a query string from a params object, dropping empty and
 *  `false` values so the URL stays minimal. An array becomes a
 *  repeated parameter (`namespace=a&namespace=b`); an empty one is
 *  dropped. */
export function toQueryString(params: object): string {
  const search = new URLSearchParams();
  for (const [key, value] of Object.entries(params as Record<string, unknown>)) {
    if (value === undefined || value === null || value === "" || value === false) {
      continue;
    }
    if (Array.isArray(value)) {
      for (const item of value) {
        search.append(key, String(item));
      }
      continue;
    }
    search.set(key, String(value));
  }
  const text = search.toString();
  return text.length > 0 ? `?${text}` : "";
}
