import { describe, expect, it } from "vitest";

import { capitalizeHint } from "@/utils/hints";

describe("capitalizeHint", () => {
  it("upper-cases the first letter of a lowercase fragment", () => {
    expect(capitalizeHint("sign in to see more")).toBe("Sign in to see more");
  });

  it("leaves a capitalised hint and an empty string alone", () => {
    expect(capitalizeHint("Sign in")).toBe("Sign in");
    expect(capitalizeHint("")).toBe("");
  });
});
