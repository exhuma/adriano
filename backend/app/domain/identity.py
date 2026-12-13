"""
Identity of ADRs across namespaces.

A namespace id appears in URLs and in qualified links, so it is
restricted to lower-case letters, digits and hyphens (no ``:``).

Public API: :data:`NAMESPACE_PATTERN`.
"""

#: Allowed namespace ids: at most 63 characters, starting alphanumeric.
NAMESPACE_PATTERN = r"^[a-z0-9][a-z0-9-]{0,62}$"
