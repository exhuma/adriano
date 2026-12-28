import { describe, expect, it } from "vitest";

import { ApiError } from "@/api";
import { errorHint, fieldErrors, loadErrorTitle } from "@/utils/apiErrors";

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

describe("fieldErrors", () => {
  const fields = ["url", "groups", "name"];
  const errorsOf = (detail: unknown, status = 422) =>
    fieldErrors(new ApiError(status, { detail }), fields);

  it("splits the server's text by field, the first part of a path", () => {
    expect(
      errorsOf("url: must start with https://; groups.0: not a group: a b"),
    ).toEqual({
      url: "Must start with https://.",
      groups: "Not a group: a b.",
    });
  });

  it("reads the list with which FastAPI refuses a body", () => {
    expect(errorsOf([{ loc: ["body", "name"], msg: "too long" }])).toEqual({
      name: "Too long.",
    });
  });

  it("leaves the wording to the form if the server's is technical", () => {
    expect(errorsOf("url: String should match pattern '^x$'")).toEqual({
      url: "",
    });
  });

  it("finds no field in other refusals", () => {
    expect(errorsOf("the space is full")).toEqual({});
    expect(errorsOf("slug: taken")).toEqual({});
    expect(errorsOf("name: taken", 409)).toEqual({});
  });
});
