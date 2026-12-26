/**
 * Ensure the dev server passes the browser's Host header to the
 * backend. The backend compares it with the Origin and refuses the
 * dev sign-in and every other write when the two differ.
 */
import { createServer as createHttpServer } from "node:http";
import type { AddressInfo } from "node:net";

import { afterEach, expect, it, vi } from "vitest";
import { createServer } from "vite";

const cleanups: (() => unknown)[] = [];

afterEach(async () => {
  vi.unstubAllEnvs();
  for (const cleanup of cleanups.splice(0)) await cleanup();
});

it("passes the browser's Host header to the backend", async () => {
  const backend = createHttpServer((request, response) => {
    response.end(request.headers.host);
  });
  await new Promise<void>((done) => backend.listen(0, "127.0.0.1", done));
  cleanups.push(() => backend.close());
  const target = `http://127.0.0.1:${(backend.address() as AddressInfo).port}`;
  vi.stubEnv("VITE_DEV_PROXY_TARGET", target);
  const server = await createServer({
    configFile: "vite.config.ts",
    logLevel: "silent",
    optimizeDeps: { noDiscovery: true },
    server: { host: "127.0.0.1", port: 0, ws: false },
  });
  cleanups.push(() => server.close());
  await server.listen();
  const origin = `127.0.0.1:${(server.httpServer!.address() as AddressInfo).port}`;

  for (const path of ["/auth/dev/login", "/api/v1/me"]) {
    const response = await fetch(`http://${origin}${path}`, { method: "POST" });
    expect(await response.text()).toBe(origin);
  }
});
