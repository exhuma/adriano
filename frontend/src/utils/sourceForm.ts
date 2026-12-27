/**
 * What the form of a source holds, and how it becomes a request.
 *
 * The form keeps the fields of every kind of source, so that switching
 * the kind loses nothing; only those of the chosen kind are sent. The
 * server checks the values.
 */
import type {
  ManagedSourceOut,
  SourceChangeIn,
  SourceIn,
} from "@/types/sources";

/** The kinds of source. */
export type Adapter = SourceIn["adapter"];

/** How the source is read; `keep` leaves the stored token as it is. */
export type CredentialChoice = "none" | "stored" | "runner" | "keep";

/** The fields of the form. */
export interface SourceForm {
  adapter: Adapter;
  name: string;
  url: string;
  ref: string;
  path: string;
  /** Groups and projects of GitLab, one per line. */
  groups: string;
  projects: string;
  folder: string;
  credential: CredentialChoice;
  /** A token to store. */
  token: string;
  /** Name of a token that a runner holds. */
  tokenName: string;
  /** `null`: any runner that can read it. */
  runnerId: string | null;
  minutes: number;
}

/** The names under which the server reports a wrong value. */
export const SOURCE_FIELDS = [
  "name",
  "url",
  "ref",
  "path",
  "groups",
  "projects",
  "folder",
  "source",
  "token",
  "token name",
  "interval_seconds",
];

/** What to say about a value of the wrong form. */
export const SOURCE_FORM_HINTS: Record<string, string> = {
  url: "Enter an address that starts with https://.",
  ref: "This is not the name of a branch or tag.",
  groups: "Write each group like in its address, such as team/apps.",
  projects: "Write each project like in its address, such as team/shop.",
  folder: "Enter the name of a folder.",
  token: "Enter the access token.",
  interval_seconds: "Between 1 minute and 30 days (43200 minutes).",
};

/** The form for a new source. */
export function newSourceForm(): SourceForm {
  return {
    adapter: "git",
    name: "",
    url: "",
    ref: "",
    path: "",
    groups: "",
    projects: "",
    folder: "",
    credential: "none",
    token: "",
    tokenName: "",
    runnerId: null,
    minutes: 5,
  };
}

/**
 * The form for changing *source*.
 *
 * :param source: The source as its managers see it, so without the
 *     value of a stored token.
 * :returns: The filled form.
 */
export function sourceFormOf(source: ManagedSourceOut): SourceForm {
  const { groups, projects, ref, ...texts } = source.settings as {
    groups?: string[];
    projects?: string[];
    ref?: string | null;
  } & Partial<Pick<SourceForm, "url" | "path" | "folder">>;
  return {
    ...newSourceForm(),
    ...texts,
    adapter: source.adapter as Adapter,
    name: source.name,
    ref: ref ?? "",
    groups: (groups ?? []).join("\n"),
    projects: (projects ?? []).join("\n"),
    credential:
      source.credential.kind === "stored" ? "keep" : source.credential.kind,
    tokenName: source.credential.name ?? "",
    runnerId: source.runner_id,
    minutes: source.interval_seconds / 60,
  };
}

function linesOf(text: string): string[] {
  return text
    .split(/[\n,]/)
    .map((line) => line.trim().replace(/^\/+|\/+$/g, ""))
    .filter(Boolean);
}

/** The settings of the chosen kind of source. */
function settingsOf(form: SourceForm): Record<string, unknown> {
  const path = form.path.trim();
  if (form.adapter === "folder") {
    return { folder: form.folder.trim(), path };
  }
  const common = { url: form.url.trim(), ref: form.ref.trim() || null, path };
  return form.adapter === "git"
    ? common
    : {
        ...common,
        groups: linesOf(form.groups),
        projects: linesOf(form.projects),
      };
}

/** The credential of the request; `null` keeps the present one. */
function credentialOf(form: SourceForm): SourceChangeIn["credential"] {
  if (form.adapter === "folder") {
    return { kind: "none" };
  }
  switch (form.credential) {
    case "keep":
      return null;
    case "stored":
      return { kind: "stored", token: form.token.trim() };
    case "runner":
      return { kind: "runner", name: form.tokenName.trim() };
    case "none":
      return { kind: "none" };
  }
}

/**
 * Build the request that saves the form.
 *
 * :param form: The filled form.
 * :returns: The body for a new source; without `adapter`, the one for
 *     a change.
 */
export function sourceBody(form: SourceForm): SourceIn {
  return {
    adapter: form.adapter,
    name: form.name,
    settings: settingsOf(form),
    credential: credentialOf(form),
    runner_id: form.runnerId,
    interval_seconds: Math.round(form.minutes * 60),
  };
}
