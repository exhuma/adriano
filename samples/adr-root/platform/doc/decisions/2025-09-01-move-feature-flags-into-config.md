---
title: Move feature flags into the deployment configuration
uuid: 3cc2c64d-55e2-45a0-b9aa-8460fa8867a7
decision-date: 2025-09-01
draft: true
obsoletes: [a30833f1-df66-4fbc-afd8-9a10472e0ee1]
---
# Move feature flags into the deployment configuration

## Context

The feature-flag service is a runtime dependency that most teams use
for a handful of long-lived toggles only.

## Decision

Teams keep long-lived toggles in their deployment configuration and
stop using the feature-flag service. Short-lived rollout flags are
still to be discussed.

## Note

This sample is a draft (`draft: true`). Nobody can accept or reject
it, and its `obsoletes` link has no effect yet: "Use a feature-flag
service for staged rollouts" stays active. Remove the `draft` line
and poll again to see the link take effect.
