"""Sort a client failure into an ErrorCategory by its structured markers, never by its text.

The failure messages built here hold closed facts only (a category, a short plain subtype, an
HTTP status): never the client's stdout, stderr or reply text, which may carry secrets.
"""
import re

from application.agent import AgentError, ErrorCategory

BY_STATUS = {
    429: ErrorCategory.LIMIT,
    500: ErrorCategory.UNAVAILABLE, 502: ErrorCategory.UNAVAILABLE,
    503: ErrorCategory.UNAVAILABLE, 504: ErrorCategory.UNAVAILABLE,
    529: ErrorCategory.UNAVAILABLE,
    401: ErrorCategory.AUTH, 403: ErrorCategory.AUTH,
    402: ErrorCategory.PAYMENT_REQUIRED,
    400: ErrorCategory.FORMAT, 413: ErrorCategory.FORMAT, 422: ErrorCategory.FORMAT,
}
SUBTYPE = re.compile(r"[a-z_]{1,40}")


def classify(status):
    """The category of an HTTP status code the client reported; None when it is not a known one."""
    return BY_STATUS.get(status) if type(status) is int else None


def failure(client, subtype, status):
    """The AgentError of a failed `client` call. Subtype and status are kept only if they are a
    short plain word and an HTTP status number; the category comes from the status alone."""
    subtype = subtype if isinstance(subtype, str) and SUBTYPE.fullmatch(subtype) else None
    status = status if type(status) is int and 100 <= status <= 599 else None
    category = classify(status)
    kind = f": {category}" if category else ""
    return AgentError(f"{client} failed{kind} (subtype={subtype or 'unknown'}, "
                      f"api_error_status={status})", subtype, status, category)
