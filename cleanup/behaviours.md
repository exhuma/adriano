# Behaviours (draft, observed from openapi/ADRs/CLI; read from code only)

1. Search/list records with facets, filters, namespaces (GET /records, /facets)  -- keep
2. Record detail, candidate view, diff candidate vs published, errata   -- keep
3. Reviewer approval workflow: decisions on content digest, derived status, history -- keep
4. Push candidates via token (PUT/POST /candidates)                       -- keep
5. Pluggable sources: GitLab, filesystem; poll jobs + per-namespace ingest runner; Sources view -- keep
6. Not-indexed list/entry views                                           -- keep
7. Auth: OIDC resource server + BFF session login, fallback identity, dev-login bypass -- keep (dev bypass confirmed keep)
8. Public (anonymous) namespaces                                          -- keep
9. Multi-namespace + catalog.yaml single config, check-config CLI         -- keep
10. Extra CA certificates / TLS config                                    -- keep
11. Synthetic-data seeding CLI + bench harness -- keep behaviour, MOVE out of app/ (user decision; structural item)
