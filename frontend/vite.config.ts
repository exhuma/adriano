import { fileURLToPath, URL } from "node:url";

import vue from "@vitejs/plugin-vue";
import { defineConfig } from "vite";
import vuetify from "vite-plugin-vuetify";

// Dev-only proxy target for the FastAPI backend (backend on 8100, Vite
// dev server on 5173). Overridable so `task demo:ui` can point the same
// dev server at the docker-compose demo container (which serves the
// API and the SPA on one published port) instead.
const backendDevUrl =
  process.env.VITE_DEV_PROXY_TARGET ?? "http://localhost:8100";

// `changeOrigin` is spelled out because Vite turns it on for a target
// given as a plain string. The browser's `Host` has to reach the
// backend unchanged, or its CSRF check sees an `Origin` that does not
// match and refuses every sign-in and every other write.
const backend = { target: backendDevUrl, changeOrigin: false };

// https://vitejs.dev/config/
export default defineConfig({
  plugins: [vue(), vuetify({ autoImport: true })],
  resolve: {
    alias: {
      "@": fileURLToPath(new URL("./src", import.meta.url)),
      "@trellis": fileURLToPath(
        new URL("./vendor/vue-trellis/src", import.meta.url),
      ),
    },
  },
  server: {
    proxy: {
      "/api": backend,
      "/healthz": backend,
      // Backend-for-Frontend auth routes: sign-in redirect and
      // callback, session check, sign-out, and (dev only) dev login.
      // The backend is the OIDC client; the SPA has no
      // `/auth/callback` route of its own.
      "/auth": backend,
      // Runtime config (`window.__APP_CONFIG__`), rendered by the
      // backend, wins over the empty stub in `public/`.
      "/config.js": backend,
    },
  },
});
