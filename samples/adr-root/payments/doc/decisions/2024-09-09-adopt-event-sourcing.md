---
title: Adopt event sourcing for the ledger service
uuid: 487f840d-09ea-4ed6-8057-5bb673c198c6
decision-date: 2024-09-09
kind: decision
updates: [platform:113c10a5-faad-4877-bd44-9f9ff69dc2eb]
---
# Adopt event sourcing for the ledger service

## Decision

The ledger service stores an append-only event log as its system of
record; current balances are a derived projection.

## Consequences

Replays and audits read the event log directly. This record keeps an
obsolete `kind: decision` line on purpose: `kind` is no longer part
of the schema (a document is an erratum because it has
`erratum-for`, not because of `kind`), so this field now yields an
`obsolete_kind_field` warning instead of being read. The record is
otherwise a normal, valid decision.

The event log lives in the platform's PostgreSQL. The `updates` link
in the frontmatter is written `platform:113c10a5-...` (namespace, a
colon, the UUID) because its target is in another namespace; it adds
this use to the "Use PostgreSQL for the platform database" decision.
A reader who cannot read the `platform` namespace sees a placeholder
naming it instead of the title.
