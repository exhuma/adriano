"""
Authentication and authorization.

- :mod:`app.auth.sign_in` -- sign-in, sessions and agent tokens through
  the ``turnstile`` library, built from the settings.
- :mod:`app.auth.access` -- what a caller may read, operate and decide
  per namespace, and reviewer eligibility.
- :mod:`app.auth.deps` -- the guards of the routes (``require_visible``,
  ``require_session``, ``require_person``, ``require_any``).
- :mod:`app.auth.push` -- constant-time CI push-token checks for
  candidate intake (a separate scheme, never a session).
"""
