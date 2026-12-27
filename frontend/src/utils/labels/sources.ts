/**
 * How a source is doing, in words. See `index.ts`.
 */
import type { SourceOut } from "@/types/sources";

import type { StatusLabel } from "./shared";

/** Names of the kinds of source. */
const ADAPTERS: Record<string, string> = {
  git: "Git",
  gitlab: "GitLab",
  folder: "Folder",
};

/**
 * Name the kind of a source.
 *
 * :param adapter: `SourceOut.adapter`.
 * :returns: Its name.
 */
export function adapterLabel(adapter: string): string {
  return ADAPTERS[adapter] ?? adapter;
}

/**
 * Describe the result of a source's latest sync.
 *
 * :param source: The source.
 * :returns: Icon, label text and colour.
 */
export function sourceStatusLabel(source: SourceOut): StatusLabel {
  switch (source.last_status) {
    case "never":
      return { icon: "mdi-help-circle-outline", text: "Never synced" };
    case "ok":
      return { icon: "mdi-check-circle", text: "OK", color: "success" };
    case "partial":
      return { icon: "mdi-alert", text: "Problems", color: "warning" };
    case "failed":
      return { icon: "mdi-close-circle", text: "Failed", color: "error" };
  }
}

/**
 * Say what a source is doing, or that its records may be old.
 *
 * :param source: The source.
 * :returns: A short note, or `null` when there is nothing to add.
 */
export function sourceActivityText(source: SourceOut): string | null {
  if (source.waiting_for_runner) {
    return "Waiting for a runner that can read this source";
  }
  switch (source.activity) {
    case "queued":
      return "Sync queued";
    case "running":
      return "Syncing…";
    case "idle":
      return source.stale && source.last_success_at ? "Not up to date" : null;
  }
}
