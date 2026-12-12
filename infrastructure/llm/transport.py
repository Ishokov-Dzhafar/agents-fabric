"""The real HTTPS transport: a fixed host and path per provider, the key from the env mapping.

No redirect is followed, the answer is read up to 1 MiB + 1 byte, the whole request ends within
`timeout` (a timer shuts the socket down then, even while headers trickle; a connect that
outlasts it fails before the request is sent), and a connection failure becomes a bare OSError so
that the key can never travel in an exception. DNS resolution is not interrupted by the timer:
it is bounded only by the resolver, and the request then fails as expired.
"""
import contextlib
import http.client
import re
import socket
import threading

from application.agent import AgentError, ErrorCategory
from infrastructure.llm.errors import failure
from infrastructure.llm.gemini_api import SAFE_MODEL
from infrastructure.llm.wire import MAX_WIRE

# provider -> host, the pattern the whole path must match, the key variable, the key header
ENDPOINTS = {
    "openai": ("api.openai.com", re.compile(re.escape("/v1/chat/completions")), "OPENAI_API_KEY",
               lambda key: {"Authorization": f"Bearer {key}"}),
    "anthropic": ("api.anthropic.com", re.compile(re.escape("/v1/messages")),
                  "ANTHROPIC_API_KEY", lambda key: {"x-api-key": key}),
    "gemini": ("generativelanguage.googleapis.com",
               re.compile(f"/v1beta/models/{SAFE_MODEL.pattern}:generateContent"),
               "GEMINI_API_KEY", lambda key: {"x-goog-api-key": key}),
}


def _expire(connection, expired):
    """At the timeout: mark it and shut the raw socket down so that a blocked read returns."""
    expired.append(True)
    sock = connection.sock
    if sock is not None:
        with contextlib.suppress(OSError):  # already closed by the caller
            # the plain socket method: SSLSocket.shutdown would drop the TLS object under a reader
            socket.socket.shutdown(sock, socket.SHUT_RDWR)


def make_transport(provider, env):
    """The transport of `provider` ("openai", "anthropic" or "gemini"); AUTH error when its key is
    blank or holds a control character."""
    if not isinstance(provider, str) or provider not in ENDPOINTS:
        raise AgentError("the API provider is not supported", None, None, ErrorCategory.POLICY)
    host, allowed, variable, auth = ENDPOINTS[provider]
    key = env.get(variable)
    if not isinstance(key, str) or not key.strip() or any(c < " " or c == "\x7f" for c in key):
        raise failure("api", None, None, ErrorCategory.AUTH)
    secret = auth(key)

    def transport(*, url, headers, body, timeout):
        path = url[len(f"https://{host}"):] if isinstance(url, str) else ""
        if not (path and url.startswith(f"https://{host}") and allowed.fullmatch(path)):
            raise AgentError("the request url is not the provider endpoint", None, None,
                             ErrorCategory.POLICY)
        try:
            connection = http.client.HTTPSConnection(host, timeout=timeout)
            expired = []
            timer = threading.Timer(timeout, _expire, (connection, expired))
            timer.daemon = True
            timer.start()
            try:
                connection.connect()
                if expired:  # the timer fired before the socket existed
                    raise TimeoutError
                connection.request("POST", path, body=body, headers={**headers, **secret})
                response = connection.getresponse()
                answer = b""
                while len(answer) <= MAX_WIRE:
                    chunk = response.read(MAX_WIRE + 1 - len(answer))
                    if not chunk:
                        break
                    answer += chunk
                if expired:  # the answer may be cut short by the shutdown
                    raise TimeoutError
                return response.status, dict(response.getheaders()), answer
            finally:
                timer.cancel()
                connection.close()
        except (OSError, http.client.HTTPException):
            raise OSError("connection failed") from None

    return transport
