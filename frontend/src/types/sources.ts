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
/** Filter options for the search UI. */
export type FacetsOut = components["schemas"]["FacetsOut"];
