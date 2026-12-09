"""The real HTTPS transport: a fixed host and path per provider, the key from the env mapping.

No redirect is followed, the answer is read up to 1 MiB + 1 byte, and a connection failure
becomes a bare OSError so that the key can never travel in an exception.
"""
import http.client

from application.agent import AgentError, ErrorCategory
from infrastructure.llm.errors import failure
from infrastructure.llm.wire import MAX_WIRE

ENDPOINTS = {
    "openai": ("api.openai.com", "/v1/chat/completions", "OPENAI_API_KEY",
               lambda key: {"Authorization": f"Bearer {key}"}),
    "anthropic": ("api.anthropic.com", "/v1/messages", "ANTHROPIC_API_KEY",
                  lambda key: {"x-api-key": key}),
}


def make_transport(provider, env):
    """The transport of `provider` ("openai" or "anthropic"); AUTH error when its key is blank."""
    if not isinstance(provider, str) or provider not in ENDPOINTS:
        raise AgentError("the API provider is not supported", None, None, ErrorCategory.POLICY)
    host, path, variable, auth = ENDPOINTS[provider]
    key = env.get(variable)
    if not isinstance(key, str) or not key.strip():
        raise failure("api", None, None, ErrorCategory.AUTH)
    secret = auth(key)

    def transport(*, url, headers, body, timeout):
        if url != f"https://{host}{path}":
            raise AgentError("the request url is not the provider endpoint", None, None,
                             ErrorCategory.POLICY)
        try:
            connection = http.client.HTTPSConnection(host, timeout=timeout)
            try:
                connection.request("POST", path, body=body, headers={**headers, **secret})
                response = connection.getresponse()
                answer = b""
                while len(answer) <= MAX_WIRE:
                    chunk = response.read(MAX_WIRE + 1 - len(answer))
                    if not chunk:
                        break
                    answer += chunk
                return response.status, dict(response.getheaders()), answer
            finally:
                connection.close()
        except (OSError, http.client.HTTPException):
            raise OSError("connection failed") from None

    return transport
