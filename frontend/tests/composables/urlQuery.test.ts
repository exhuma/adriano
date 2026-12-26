/** Tests for the shared URL-query readers. */
import { describe, expect, it } from "vitest";

import {
  readOptionalList,
  readPage,
  readString,
  sameList,
} from "@/composables/urlQuery";

describe("readString", () => {
  it("Ensure strings pass through and anything else reads as empty", () => {
    expect(readString("a")).toBe("a");
    expect(readString(["a"])).toBe("");
    expect(readString(undefined)).toBe("");
    expect(readString(null)).toBe("");
  });
});

describe("readPage", () => {
  it("Ensure valid pages parse and invalid ones fall back to 1", () => {
    expect(readPage("3")).toBe(3);
    expect(readPage("0")).toBe(1);
    expect(readPage("-2")).toBe(1);
    expect(readPage("abc")).toBe(1);
    expect(readPage(undefined)).toBe(1);
  });
});

describe("readOptionalList", () => {
  it("reads repeated and single values as a list", () => {
    expect(readOptionalList(["a", "b"])).toEqual(["a", "b"]);
    expect(readOptionalList("a")).toEqual(["a"]);
  });

  it("reads a missing or empty value as undefined", () => {
    expect(readOptionalList(undefined)).toBeUndefined();
    expect(readOptionalList([])).toBeUndefined();
    expect(readOptionalList("")).toBeUndefined();
  });
});

describe("sameList", () => {
  it("is true for the same items in the same order", () => {
    expect(sameList(["a", "b"], ["a", "b"])).toBe(true);
    expect(sameList([], [])).toBe(true);
  });

  it("is false for another order, length or item", () => {
    expect(sameList(["a", "b"], ["b", "a"])).toBe(false);
    expect(sameList(["a"], ["a", "b"])).toBe(false);
    expect(sameList(["a"], ["b"])).toBe(false);
  });

  it("does not mistake a joined item for two", () => {
    expect(sameList(["a\u0000b"], ["a", "b"])).toBe(false);
  });
});
