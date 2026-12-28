/**
 * Golden pin of the fetch client's get/post paths and error mapping
 * (put/patch/delete deliberately not pinned).
 */
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import {
  api,
  ApiError,
  setAuthSuccessHandler,
  setUnauthorizedHandler,
} from "@/api";

describe("golden: api client", () => {
  const originalFetch = globalThis.fetch;
  const onUnauthorized = vi.fn();
  const onSuccess = vi.fn();

  beforeEach(() => {
    onUnauthorized.mockReset();
    onSuccess.mockReset();
    setUnauthorizedHandler(onUnauthorized);
    setAuthSuccessHandler(onSuccess);
  });
  afterEach(() => {
    globalThis.fetch = originalFetch;
  });

  function respond(body: string | null, status = 200) {
    const fetchMock = vi
      .fn()
      .mockImplementation(async () => new Response(body, { status }));
    globalThis.fetch = fetchMock as unknown as typeof fetch;
    return fetchMock;
  }

  it("GET sends same-origin credentials, no CSRF header, no body", async () => {
    const fetchMock = respond(JSON.stringify({ a: 1 }));
    expect(await api.get("/api/v1/x")).toEqual({ a: 1 });
    const [url, init] = fetchMock.mock.calls[0];
    expect(String(url).endsWith("/api/v1/x")).toBe(true);
    expect(init.method).toBe("GET");
    expect(init.credentials).toBe("same-origin");
    expect(init.headers).toEqual({});
    expect(init.body).toBeUndefined();
  });

  it("POST sends the CSRF header and a JSON body", async () => {
    const fetchMock = respond("{}");
    await api.post("/api/v1/y", { k: "v" });
    const [, init] = fetchMock.mock.calls[0];
    expect(init.method).toBe("POST");
    expect(init.headers).toEqual({
      "X-CSRF-Protection": "1",
      "Content-Type": "application/json",
    });
    expect(init.body).toBe('{"k":"v"}');
  });

  it("POST without a body sends CSRF but no content type", async () => {
    const fetchMock = respond("{}");
    await api.post("/api/v1/y");
    const [, init] = fetchMock.mock.calls[0];
    expect(init.headers).toEqual({ "X-CSRF-Protection": "1" });
    expect(init.body).toBeUndefined();
  });

  it("parses an empty body as null and non-JSON as text", async () => {
    respond(null);
    expect(await api.get("/e")).toBeNull();
    respond("plain text");
    expect(await api.get("/t")).toBe("plain text");
  });

  it("maps a non-2xx response to ApiError with status and parsed data", async () => {
    respond(JSON.stringify({ detail: "nope", code: "c" }), 403);
    const error = await api.get("/f").catch((e: unknown) => e);
    expect(error).toBeInstanceOf(ApiError);
    expect((error as ApiError).status).toBe(403);
    expect((error as ApiError).data).toEqual({ detail: "nope", code: "c" });
    expect((error as ApiError).message).toBe(
      "API request failed with status 403",
    );
    expect((error as ApiError).name).toBe("ApiError");
  });

  it("keeps a text error body as text", async () => {
    respond("Bad gateway", 502);
    await expect(api.get("/g")).rejects.toMatchObject({
      status: 502,
      data: "Bad gateway",
    });
  });

  it("calls the unauthorized handler on 401 and still throws", async () => {
    respond("{}", 401);
    await expect(api.get("/u")).rejects.toMatchObject({ status: 401 });
    expect(onUnauthorized).toHaveBeenCalledTimes(1);
    expect(onSuccess).not.toHaveBeenCalled();
  });

  it("calls the success handler on 2xx, not on other errors", async () => {
    respond("{}", 200);
    await api.get("/ok");
    expect(onSuccess).toHaveBeenCalledTimes(1);
    respond("{}", 500);
    await api.get("/bad").catch(() => {});
    expect(onSuccess).toHaveBeenCalledTimes(1);
    expect(onUnauthorized).not.toHaveBeenCalled();
  });

  it("does not special-case 403 (no unauthorized handler)", async () => {
    respond("{}", 403);
    await api.post("/c").catch(() => {});
    expect(onUnauthorized).not.toHaveBeenCalled();
  });

  it("trackAuth:false skips both handlers", async () => {
    respond("{}", 401);
    await api.get("/a", { trackAuth: false }).catch(() => {});
    respond("{}", 200);
    await api.post("/a", undefined, { trackAuth: false });
    expect(onUnauthorized).not.toHaveBeenCalled();
    expect(onSuccess).not.toHaveBeenCalled();
  });

  it("propagates a network failure unchanged (not an ApiError)", async () => {
    globalThis.fetch = vi
      .fn()
      .mockRejectedValue(new TypeError("Failed to fetch")) as unknown as typeof fetch;
    const error = await api.get("/n").catch((e: unknown) => e);
    expect(error).toBeInstanceOf(TypeError);
    expect(error).not.toBeInstanceOf(ApiError);
  });
});
