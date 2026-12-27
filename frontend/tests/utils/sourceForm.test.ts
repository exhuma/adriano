/**
 * Ensure the form of a source becomes the request for its kind: only
 * the settings of that kind, and a stored token that stays unless it is
 * replaced.
 */
import { describe, expect, it } from "vitest";

import { newSourceForm, sourceBody, sourceFormOf } from "@/utils/sourceForm";

import { managedSource } from "../support/spacePages";

/** A form in which the fields of every kind were filled. */
const filled = {
  ...newSourceForm(),
  name: "shop",
  url: " https://git.example.org/team/shop.git ",
  path: "doc/decisions",
  groups: "team/apps\n /team/tools/ \n\n",
  projects: "team/shop, team/web",
  folder: "team-docs",
  minutes: 10,
};
const url = "https://git.example.org/team/shop.git";
const path = "doc/decisions";

describe("sourceBody", () => {
  it.each([
    ["git" as const, { url, ref: null, path }],
    [
      "gitlab" as const,
      {
        url,
        ref: null,
        path,
        groups: ["team/apps", "team/tools"],
        projects: ["team/shop", "team/web"],
      },
    ],
    ["folder" as const, { folder: "team-docs", path }],
  ])("sends the settings of the kind %s only", (adapter, settings) => {
    expect(sourceBody({ ...filled, adapter })).toEqual({
      adapter,
      name: "shop",
      settings,
      credential: { kind: "none" },
      runner_id: null,
      interval_seconds: 600,
    });
  });

  it("sends the credential that was chosen", () => {
    const credentialFor = (change: object) =>
      sourceBody({ ...filled, token: "secret ", tokenName: "ro", ...change })
        .credential;

    expect(credentialFor({ credential: "stored" })).toEqual({
      kind: "stored",
      token: "secret",
    });
    expect(credentialFor({ credential: "runner" })).toEqual({
      kind: "runner",
      name: "ro",
    });
    // A folder needs none, whatever was chosen before for another kind.
    expect(
      credentialFor({ credential: "stored", adapter: "folder" }),
    ).toEqual({ kind: "none" });
  });

  it.each([
    [{ kind: "stored" as const, name: null }, null],
    [{ kind: "runner" as const, name: "ro" }, { kind: "runner", name: "ro" }],
  ])("changes nothing about %o by itself", (credential, sent) => {
    const source = managedSource({ credential, runner_id: "r-1" });

    expect(sourceBody(sourceFormOf(source))).toEqual({
      adapter: "git",
      name: source.name,
      settings: source.settings,
      credential: sent,
      runner_id: "r-1",
      interval_seconds: 300,
    });
  });
});
