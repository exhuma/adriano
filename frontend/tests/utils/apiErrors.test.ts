import { describe, expect, it } from "vitest";

import { ApiError } from "@/api";
import { errorHint, loadErrorTitle } from "@/utils/apiErrors";

describe("errorHint", () => {
  it("capitalises the first letter of the hint", () => {
    const error = new ApiError(404, { hint: "sign in to see more" });

    expect(errorHint(error)).toBe("Sign in to see more");
  });

  it("keeps a hint that is already capitalised or empty", () => {
    expect(errorHint(new ApiError(409, { hint: "Sign in" }))).toBe("Sign in");
    expect(errorHint(new ApiError(409, { hint: "" }))).toBe("");
  });

  it("returns undefined without a string hint", () => {
    expect(errorHint(new ApiError(404, null))).toBeUndefined();
    expect(errorHint(new ApiError(404, { detail: "x" }))).toBeUndefined();
    expect(errorHint(new ApiError(404, { hint: 3 }))).toBeUndefined();
  });
});

describe("loadErrorTitle", () => {
  it("says no access on a 403", () => {
    expect(loadErrorTitle(new ApiError(403, null), "this record")).toBe("No access");
  });

  it("names the subject for every other failure", () => {
    expect(loadErrorTitle(new ApiError(500, null), "this record")).toBe("Couldn't load this record");
    expect(loadErrorTitle(new TypeError("x"), "source status")).toBe("Couldn't load source status");
  });
});
