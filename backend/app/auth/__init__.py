"""
Authentication and authorization.

- :mod:`app.auth.sign_in` -- sign-in, sessions and agent tokens through
  the ``turnstile`` library, built from the settings.
- :mod:`app.auth.access` -- what a caller sees and may do per
  space, and reviewer eligibility.
- :mod:`app.auth.deps` -- the guards of the routes (``require_visible``,
  ``require_session``, ``require_person``, ``require_any``).
"""
