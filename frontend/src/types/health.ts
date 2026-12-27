/**
 * Business-object type for `GET /healthz` (module-vue-vuetify
 * "Business-object typing"). Mirrors the backend's
 * `app/routers/health.py` response shape.
 */
export interface HealthPayload {
  /** `"ok"` when the app and its dependencies are healthy. */
  status: "ok" | "degraded";
  /** `"ok"` when the database is reachable. */
  database: "ok" | "unavailable";
  /** `"waiting"` when a sync has been waiting for a runner for
   *  minutes; `null` without a database. */
  runners?: "ok" | "waiting" | null;
  /** Running application version (`ADRIANO_VERSION`; `"dev"` when
   *  not set by the image build). */
  version?: string;
}
