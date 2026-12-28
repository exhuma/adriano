/** Ensure a proposed short name has the form that the server accepts. */
import { expect, it } from "vitest";

import { shortNameOf } from "@/utils/shortName";

it.each([
  ["Équipe Plate-forme (EU)", "equipe-plate-forme-eu"],
  ["  Data & Analytics!", "data-analytics"],
  ["数据", ""],
  [`${"a".repeat(62)} b`, "a".repeat(62)],
])("proposes for %j the short name %j", (name, shortName) => {
  expect(shortNameOf(name)).toBe(shortName);
});
