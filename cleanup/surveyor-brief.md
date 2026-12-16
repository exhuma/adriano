# Surveyor brief (read-only except your findings file)

Repo: /home/exhuma/work/adriano (FastAPI + Postgres backend, Vue3/Vuetify frontend). Goal: find code volume
that the confirmed behaviours do not justify. Read cleanup/charter.md and cleanup/behaviours.md first.
Frozen: HTTP routes/payloads, catalog.yaml keys, DB schema, CLI flags. Do not propose changing them.
Tool leads (verify before reporting!): cleanup/tools/vulture.txt (min-conf 80 only), jscpd.txt, knip.txt.
Duplication is only 0.14% by exact clones, so look for LOGICAL duplication, speculative layers,
pass-through wrappers, needless defence, reinvention of stdlib/framework, dead code, stale compat code,
excess tests (redundant, mock-only, implementation-coupled), unused deps/config, restating comments/docs.
Ask: "if I wrote this today for the confirmed behaviours only, what would it look like?"
Similar code that changes for different reasons is NOT duplication; say so. Skip linter-level style.
Every finding needs file:line and the callers/usages you checked (incl. dynamic: routes, DI, templates, config, public exports).
Write cleanup/findings/<area>.yaml: list of {id, location, problem, evidence, proposed_change, loc_removed, loc_added,
test_coverage, kind(dead-code|dedupe|simplify|remove-layer|test-prune|dep|doc|other)}, plus keys
`large_but_justified` (list of {location, reason}) and `not_reviewed`. Do not edit anything else. Don't pad: quality over count.
Return at most 10 lines: finding count, estimated total LOC removable, top 3.
