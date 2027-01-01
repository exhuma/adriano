Common situations
=================

Short answers for situations that need more than one step.
The rule behind them: you never change an old decision.
You write a new one that says what holds from now on, as a new commit
does in version control.

.. _other-team-replaces-ours:

A decision of another team replaces ours
----------------------------------------

Team A and team B find out that a decision of team A should also replace
one of team B.
Often both decisions are old by then.
A link from team A's decision does not make team B's obsolete, because
each team decides about its own.
So team B writes a short new decision in its own space:

.. code-block:: markdown

   ---
   title: Follow team A for message formats
   uuid: 0b9c3f0e-5f0a-4a55-8a5e-3d1f6f6f7d11
   decision-date: 2026-12-30
   obsoletes: [70cba06c-46f1-4000-a088-0fe467a12a2c]
   ---
   # Follow team A for message formats

   ## Context

   Team A and we use the same message broker, with two formats.

   ## Decision

   We use the format of team A:
   [Use Avro for messages](https://adr.example.com/spaces/team-a/records/113c10a5-faad-4877-bd44-9f9ff69dc2eb).

   ## Consequences

   New services use Avro. The present ones change with their next
   release.

- ``obsoletes`` names **team B's own** old decision, which then shows
  "This decision is obsolete" with a link to the new one.
- The text links to the decision of team A.
  Copy the address from its page.
  People who cannot read that space get no further than the link, so
  write down what they need to know.

Team A changes nothing.

*Check:* the page of team B's old decision names the new one below the
title.

Our decision no longer holds, and nothing replaces it
-----------------------------------------------------

Write a new decision that says so and why, with the old one in
``obsoletes``.
Do not delete the old file: links to it would break, and nobody could
read why it was made.
