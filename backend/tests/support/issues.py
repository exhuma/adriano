"""Helpers for asserting on domain issues."""

from app.domain.issues import Issue, IssueCode


def codes(issues: tuple[Issue, ...]) -> list[IssueCode]:
    """
    List the codes of some issues.

    :param issues: Issues to inspect.
    :returns: Their codes in order.
    """
    return [issue.code for issue in issues]
