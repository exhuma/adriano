/**
 * Ensure the script for a push names the project as the records do, and
 * that no name can break out of its quotes.
 */
import { expect, it } from "vitest";

import { pushCommand } from "@/utils/snippets";

import { managedSource } from "../support/spacePages";

const git = (url: string) => managedSource({ settings: { url } });

it.each([
  [git("https://git.example.org/team/shop.git"), "'team/shop'"],
  [git("ssh://git@git.example.org:2222/team/shop/"), "'team/shop'"],
  [git("https://git.example.org/Büro team/shop"), "'Büro team/shop'"],
  [
    managedSource({ adapter: "folder", settings: { folder: "a'; rm b" } }),
    "'a'\\''; rm b'",
  ],
  [
    managedSource({ adapter: "gitlab", settings: { groups: ["team"] } }),
    '"$CI_PROJECT_PATH"',
  ],
])("names the project of a source", (source, project) => {
  expect(pushCommand(source)).toContain(`--arg project ${project} \\\n`);
});
