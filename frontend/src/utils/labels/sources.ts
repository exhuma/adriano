/**
 * How a source is doing, in words. See `index.ts`.
 */
import type {
  ManagedSourceOut,
  RunnerOut,
  SourceOut,
} from "@/types/sources";
import { formatRelativeTime } from "@/utils/dates";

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
    return "Waiting for a runner whose configuration lists this server or folder";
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

/**
 * Say where a source is read from.
 *
 * :param source: A source as its managers see it.
 * :returns: For example "https://git.example.org/app.git, main,
 *     subfolder doc".
 */
export function sourceAddress(source: ManagedSourceOut): string {
  const { url, groups, projects, folder, ref, path } = source.settings as {
    url?: string;
    groups?: string[];
    projects?: string[];
    folder?: string;
    ref?: string | null;
    path?: string;
  };
  return [
    url ?? folder,
    ...(groups ?? []),
    ...(projects ?? []),
    ref,
    path && `subfolder ${path}`,
  ]
    .filter(Boolean)
    .join(", ");
}

/**
 * Say whether a runner is there to work.
 *
 * :param runner: The runner.
 * :returns: Icon, label text and colour.
 */
export function runnerStatusLabel(runner: RunnerOut): StatusLabel {
  if (runner.online) {
    return { icon: "mdi-check-circle", text: "Online", color: "success" };
  }
  if (runner.last_seen_at === null) {
    return { icon: "mdi-timer-sand", text: "Never connected" };
  }
  return {
    icon: "mdi-close-circle",
    text: `Offline, last seen ${formatRelativeTime(runner.last_seen_at)}`,
    color: "warning",
  };
}
