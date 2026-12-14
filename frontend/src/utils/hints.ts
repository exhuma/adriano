/**
 * Capitalise the first letter of a server hint. The server's hints
 * are lowercase sentence fragments by convention ("sign in to see
 * more"); shown on their own they read as complete sentences.
 *
 * :param hint: A hint from an error body.
 * :returns: The hint with its first character upper-cased.
 */
export function capitalizeHint(hint: string): string {
  return hint.charAt(0).toUpperCase() + hint.slice(1);
}
