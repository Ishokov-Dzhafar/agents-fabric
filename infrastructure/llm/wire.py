"""What every HTTP model driver shares: one bounded exchange and its failure mapping.

The transport is injected and holds the secret; nothing here sees, logs or echoes a key, a
request, or provider text. Errors carry closed facts only (see `errors.failure`).
"""
import json
import re

from application.agent import ErrorCategory
from infrastructure.llm.adapter import malformed
from infrastructure.llm.errors import classify, failure

MAX_WIRE = 1024 * 1024
SECONDS = re.compile(r"[0-9]+")


def retry_after(headers):
    """The Retry-After header (any letter case) as whole seconds; None unless a plain integer."""
    for name, value in headers.items() if isinstance(headers, dict) else ():
        if isinstance(name, str) and name.lower() == "retry-after":
            return int(value) if isinstance(value, str) and SECONDS.fullmatch(value) else None
    return None


def exchange(client, transport, timeout, **request):
    """One transport call (never retried) and its answer as a JSON object. A transport failure
    is UNAVAILABLE, a non-200 status maps by status alone (unknown ones are FORMAT), and an
    answer over 1 MiB or not a JSON object is FORMAT; the size is checked before parsing."""
    try:
        status, headers, body = transport(timeout=timeout, **request)
    except OSError:
        raise failure(client, None, None, ErrorCategory.UNAVAILABLE) from None
    if status != 200:
        error = failure(client, None, status, classify(status) or ErrorCategory.FORMAT)
        error.retry_after = retry_after(headers)
        raise error
    if len(body) > MAX_WIRE:
        raise malformed(f"{client} answer is over the size limit")
    try:
        data = json.loads(body)
    except ValueError:
        raise malformed(f"{client} answer is not JSON") from None
    if not isinstance(data, dict):
        raise malformed(f"{client} answer is not a JSON object")
    return data


def token_count(value):
    """A token count the provider reported; anything but a non-negative int is unknown (None)."""
    return value if type(value) is int and value >= 0 else None
