/**
 * Ensure index.html declares every CSS layer of Vuetify, in Vuetify's
 * order. A layer that is missing there (for example after an update)
 * gets its place from the stylesheet that happens to load first.
 */
import { readFileSync } from "node:fs";

import { expect, it } from "vitest";

it("declares Vuetify's CSS layers in Vuetify's order", () => {
  const styles = readFileSync("node_modules/vuetify/lib/styles/main.css", "utf8");
  const layers = [...styles.matchAll(/^@layer ([\w-]+)/gm)].map((m) => m[1]);
  const declared = /@layer ([^;]+);/.exec(readFileSync("index.html", "utf8"));

  expect(declared![1]!.split(/,\s*/)).toEqual([...new Set(layers)]);
});
