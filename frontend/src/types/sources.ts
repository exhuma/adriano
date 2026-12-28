/**
 * Business-object types for the sources and the search facets,
 * derived from the generated OpenAPI schema (see
 * `scripts/gen-types.mjs`).
 */
import type { components } from "@/types/openapi";

/** How the latest sync of a source ended. */
export type SyncStatus = components["schemas"]["SyncStatus"];
/** How one source is doing. */
export type SourceOut = components["schemas"]["SourceOut"];
/** A source as the managers of its space see it. */
export type ManagedSourceOut = components["schemas"]["ManagedSourceOut"];
/** What a manager can change about a source. */
export type SourceChangeIn = components["schemas"]["SourceChangeIn"];
/** A new source. */
export type SourceIn = components["schemas"]["SourceIn"];
/** A push token, without its value. */
export type PushTokenOut = components["schemas"]["PushTokenOut"];
/** A new push token with its value. */
export type NewPushTokenOut = components["schemas"]["NewPushTokenOut"];
/** A runner and what it can read. */
export type RunnerOut = components["schemas"]["RunnerOut"];
/** A new runner with its token. */
export type NewRunnerOut = components["schemas"]["NewRunnerOut"];
/** Filter options for the search UI. */
export type FacetsOut = components["schemas"]["FacetsOut"];
