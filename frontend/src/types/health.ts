/**
 * Business-object type for `GET /healthz` (module-vue-vuetify
 * "Business-object typing"). Mirrors the backend's
 * `app/routers/health.py` response shape.
 */

/** Overall application health status. */
export type HealthStatus = "ok" | "degraded";

/** Database connectivity status as reported by `/healthz`. */
export type DatabaseStatus = "ok" | "unavailable";

/** Catalog configuration file status, as loaded at startup. */
export type ConfigFileStatus = "ok" | "missing" | "invalid" | "unknown";

/** Approval policy status across namespaces, as loaded at startup:
 *  `"problems"` when some namespace has no usable policy;
 *  `"unknown"` before start-up has finished. */
export type PolicyConfigStatus = "ok" | "problems" | "unknown";

/** Source registration sync status, as performed at startup. */
export type RegistrationsSyncStatus = "synced" | "skipped" | "failed" | "unknown";

/** Which token validators the backend has configured.
 *  `"unconfigured"`: every protected route answers 503 -- nobody can
 *  sign in at all. */
export type AuthStatus = "oidc" | "dev" | "oidc+dev" | "unconfigured" | "unknown";

/** Liveness of the ingest runners, summed over the namespaces that
 *  need one; `null` when it cannot be computed. */
export type RunnersStatus = "ok" | "stale" | "none";

/** Response body of `GET /healthz`. */
export interface HealthPayload {
  /** `"ok"` when the app and its dependencies are healthy. */
  status: HealthStatus;
  /** `"ok"` when the database is reachable. */
  database: DatabaseStatus;
  /** Status of the `catalog.yaml` file loaded at startup. */
  config?: ConfigFileStatus;
  /** Number of namespaces configured (never their ids); `"unknown"`
   *  before start-up has finished. */
  namespaces?: number | "unknown";
  /** Whether every namespace has a usable approval policy. */
  policies?: PolicyConfigStatus;
  /** Outcome of syncing source registrations at startup. */
  registrations?: RegistrationsSyncStatus;
  /** Liveness of the namespaces' ingest runners. */
  runners?: RunnersStatus | null;
  /** Which token validators are configured. `"unconfigured"` means
   *  no one can authenticate; the app shell shows a blocking
   *  explanation rather than a sign-in screen in that case. */
  auth?: AuthStatus;
  /** Running application version (`ADRIANO_VERSION`; `"dev"` when
   *  not set by the image build). */
  version?: string;
}
