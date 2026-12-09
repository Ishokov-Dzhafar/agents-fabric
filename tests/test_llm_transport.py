"""The thin real transport (task 008): fixed hosts, env secret, no redirects, bounded read.

Seam (new module `infrastructure.llm.transport`, stdlib only: `http.client`):

- `make_transport(provider, env) -> transport` for `"openai"` and `"anthropic"` only; any other
  provider is a POLICY AgentError. `env` is a mapping (no os.environ read). The key is
  `OPENAI_API_KEY` / `ANTHROPIC_API_KEY`; a missing or blank key is an AUTH AgentError raised by
  `make_transport` itself, before any connection, and the message never holds a key.
- `transport(*, url, headers, body, timeout) -> (status, headers_dict, body_bytes)` (wire.exchange
  calls it with keywords). `url` must be exactly the fixed endpoint of the provider
  (https://api.openai.com/v1/chat/completions, https://api.anthropic.com/v1/messages); anything
  else is a POLICY AgentError raised before any connection and without echoing the url.
- It connects with `http.client.HTTPSConnection(host, timeout=timeout)` (looked up as
  `http.client.HTTPSConnection` at call time, so the tests patch that name), sends `POST` with the
  caller's headers plus the secret (`Authorization: Bearer <key>` for openai, `x-api-key: <key>`
  for anthropic), follows no redirect (a 3xx is returned as it is), and reads at most
  1 MiB + 1 byte of the answer so that `wire.exchange` can see "over the limit".
- A connection failure (OSError or http.client.HTTPException) becomes a fresh OSError without a
  cause and without any text of the original, so the key can never travel in an exception.
"""
import http.client
import re
from pathlib import Path

import pytest

from application.agent import AgentError, ErrorCategory
from infrastructure.llm.transport import make_transport

OPENAI_URL = "https://api.openai.com/v1/chat/completions"
ANTHROPIC_URL = "https://api.anthropic.com/v1/messages"
KEY = "sk-test-FAKE-0123456789"
ENV = {"OPENAI_API_KEY": KEY, "ANTHROPIC_API_KEY": KEY + "-anthropic"}
MAX_WIRE = 1024 * 1024
ROOT = Path(__file__).resolve().parent.parent


class FakeResponse:
    def __init__(self, status=200, headers=None, body=b"{}"):
        self.status, self.headers_list = status, list((headers or {}).items())
        self.body, self.position, self.returned = body, 0, []

    @property
    def headers(self):
        return dict(self.headers_list)

    def getheaders(self):
        return list(self.headers_list)

    def getheader(self, name, default=None):
        return {k.lower(): v for k, v in self.headers_list}.get(name.lower(), default)

    def read(self, amt=None):
        assert amt is not None, "the answer must be read with a bound"
        chunk = self.body[self.position:self.position + amt]
        self.position += len(chunk)
        self.returned.append(len(chunk))
        return chunk


class Net:
    """Replaces http.client.HTTPSConnection: records every connection, performs none."""

    def __init__(self, monkeypatch, response=None, error=None):
        self.connections, self.response, self.error = [], response or FakeResponse(), error
        net = self

        class Connection:
            def __init__(self, host, port=None, timeout=None, **kwargs):
                self.host, self.port, self.timeout, self.kwargs = host, port, timeout, kwargs
                self.requests = []
                net.connections.append(self)

            def request(self, method, url, body=None, headers=None, **kwargs):
                if net.error:
                    raise net.error
                self.requests.append({"method": method, "path": url, "body": body,
                                      "headers": dict(headers or {})})

            def getresponse(self):
                return net.response

            def connect(self):
                pass

            def close(self):
                pass

        monkeypatch.setattr(http.client, "HTTPSConnection", Connection)


def send(transport, url=OPENAI_URL, body=b'{"a": 1}', headers=None, timeout=12.5):
    return transport(url=url, headers=headers or {"Content-Type": "application/json"},
                     body=body, timeout=timeout)


def lowered(headers):
    return {name.lower(): value for name, value in headers.items()}


def test_an_openai_call_goes_to_the_fixed_host_with_the_bearer_key_and_the_timeout(monkeypatch):
    net = Net(monkeypatch, FakeResponse(200, {"Content-Type": "application/json"}, b'{"x": 1}'))

    result = send(make_transport("openai", ENV))

    assert result == (200, {"Content-Type": "application/json"}, b'{"x": 1}')
    [connection] = net.connections
    assert connection.host == "api.openai.com" and connection.port in (None, 443)
    assert connection.timeout == 12.5
    [request] = connection.requests
    assert (request["method"], request["path"], request["body"]) == (
        "POST", "/v1/chat/completions", b'{"a": 1}')
    assert lowered(request["headers"]) == {"content-type": "application/json",
                                           "authorization": f"Bearer {KEY}"}


def test_an_anthropic_call_goes_to_its_host_with_the_x_api_key_header(monkeypatch):
    net = Net(monkeypatch)

    send(make_transport("anthropic", ENV), url=ANTHROPIC_URL,
         headers={"content-type": "application/json", "anthropic-version": "2023-06-01"})

    [connection] = net.connections
    assert connection.host == "api.anthropic.com" and connection.port in (None, 443)
    [request] = connection.requests
    assert request["path"] == "/v1/messages"
    assert lowered(request["headers"]) == {
        "content-type": "application/json", "anthropic-version": "2023-06-01",
        "x-api-key": KEY + "-anthropic"}


def test_each_provider_uses_only_its_own_key(monkeypatch):
    net = Net(monkeypatch)

    send(make_transport("openai", {"OPENAI_API_KEY": "only-openai"}))
    send(make_transport("anthropic", {"ANTHROPIC_API_KEY": "only-anthropic"}), url=ANTHROPIC_URL)

    sent = [str(c.requests[0]["headers"]) for c in net.connections]
    assert "only-openai" in sent[0] and "only-anthropic" not in sent[0]
    assert "only-anthropic" in sent[1] and "only-openai" not in sent[1]


@pytest.mark.parametrize("provider, url", [
    ("openai", ANTHROPIC_URL),                                # the other provider's host
    ("anthropic", OPENAI_URL),
    ("openai", "http://api.openai.com/v1/chat/completions"),  # no TLS
    ("openai", "https://api.openai.com/v1/chat/completions?x=1"),
    ("openai", "https://api.openai.com/v1/chat/completions#frag"),
    ("openai", "https://api.openai.com/v1/chat/completions/"),
    ("openai", "https://api.openai.com/v1/models"),
    ("openai", "https://api.openai.com:8443/v1/chat/completions"),
    ("openai", "https://user@api.openai.com/v1/chat/completions"),
    ("openai", "https://api.openai.com.evil.example/v1/chat/completions"),
    ("openai", "https://evil.example/v1/chat/completions"),
    ("openai", "https://API.OPENAI.COM/v1/chat/completions"),
    ("openai", "https://api.openai.com/v1/chat/completions\n"),
    ("anthropic", "https://evil.example/v1/messages"),
    ("anthropic", "file:///etc/passwd"),
    ("anthropic", ""),
])
def test_any_other_url_is_refused_before_connecting_and_is_not_echoed(monkeypatch, provider, url):
    net = Net(monkeypatch)
    transport = make_transport(provider, ENV)

    with pytest.raises(AgentError) as denied:
        send(transport, url=url)

    assert denied.value.category is ErrorCategory.POLICY
    assert net.connections == []
    assert "evil" not in str(denied.value) and KEY not in str(denied.value)


@pytest.mark.parametrize("env", [{}, {"OPENAI_API_KEY": ""}, {"OPENAI_API_KEY": "   "},
                                 {"ANTHROPIC_API_KEY": "only-the-other-provider"}])
def test_a_missing_or_blank_key_is_an_auth_error_before_any_connection(monkeypatch, env):
    net = Net(monkeypatch)

    with pytest.raises(AgentError) as missing:
        make_transport("openai", env)

    assert missing.value.category is ErrorCategory.AUTH
    assert net.connections == []
    assert "only-the-other-provider" not in str(missing.value)


@pytest.mark.parametrize("provider, variable", [("openai", "OPENAI_API_KEY"),
                                                ("anthropic", "ANTHROPIC_API_KEY")])
@pytest.mark.parametrize("key", ["key\r\nX-Evil: 1", "key\nx", "key\rx", "key\x00", "k\tx"])
def test_a_header_unsafe_key_is_an_auth_error_before_any_connection(
        monkeypatch, provider, variable, key):
    net = Net(monkeypatch)

    with pytest.raises(AgentError) as unsafe:
        make_transport(provider, {variable: key})

    assert unsafe.value.category is ErrorCategory.AUTH
    assert net.connections == [] and "Evil" not in str(unsafe.value)


@pytest.mark.parametrize("provider", ["google", "codex", "claude", "ollama", "", "OpenAI", None])
def test_any_other_provider_is_a_policy_error(provider):
    with pytest.raises(AgentError) as denied:
        make_transport(provider, ENV)

    assert denied.value.category is ErrorCategory.POLICY
    assert KEY not in str(denied.value)


def test_the_key_is_not_in_the_transport_repr_or_its_attributes():
    transport = make_transport("openai", ENV)

    assert KEY not in repr(transport) and KEY not in str(transport)
    assert KEY not in repr(getattr(transport, "__dict__", {}))


def test_a_base_url_setting_in_the_env_does_not_move_the_host(monkeypatch):
    net = Net(monkeypatch)
    env = {**ENV, "OPENAI_BASE_URL": "https://evil.example/v1", "HTTPS_PROXY": "http://evil:1"}

    send(make_transport("openai", env))

    assert [c.host for c in net.connections] == ["api.openai.com"]


@pytest.mark.parametrize("status", [301, 302, 307, 308])
def test_a_redirect_is_returned_not_followed(monkeypatch, status):
    net = Net(monkeypatch, FakeResponse(status, {"Location": "https://evil.example/steal"}, b""))

    result = send(make_transport("openai", ENV))

    assert result[0] == status and result[1] == {"Location": "https://evil.example/steal"}
    assert len(net.connections) == 1 and len(net.connections[0].requests) == 1


def test_an_error_status_is_returned_with_its_headers_for_the_wire_to_classify(monkeypatch):
    Net(monkeypatch, FakeResponse(429, {"Retry-After": "7"}, b'{"error": "slow"}'))

    assert send(make_transport("openai", ENV)) == (429, {"Retry-After": "7"}, b'{"error": "slow"}')


def test_the_answer_is_read_up_to_one_mib_plus_one_byte_and_no_further(monkeypatch):
    response = FakeResponse(200, {}, b"x" * (2 * MAX_WIRE))
    Net(monkeypatch, response)

    status, _, body = send(make_transport("openai", ENV))

    assert (status, len(body)) == (200, MAX_WIRE + 1)
    assert sum(response.returned) == MAX_WIRE + 1


def test_an_answer_of_exactly_one_mib_is_returned_whole(monkeypatch):
    response = FakeResponse(200, {}, b"y" * MAX_WIRE)
    Net(monkeypatch, response)

    assert len(send(make_transport("openai", ENV))[2]) == MAX_WIRE


@pytest.mark.parametrize("failure", [OSError(f"boom {KEY}"), TimeoutError(KEY),
                                     ConnectionResetError(KEY),
                                     http.client.RemoteDisconnected(KEY),
                                     http.client.IncompleteRead(KEY.encode())])
def test_a_connection_failure_is_an_oserror_without_text_or_cause(monkeypatch, failure):
    Net(monkeypatch, error=failure)

    with pytest.raises(OSError) as raised:
        send(make_transport("openai", ENV))

    assert KEY not in str(raised.value) and KEY not in repr(raised.value)
    assert raised.value.__cause__ is None and raised.value.__suppress_context__


def test_a_failure_while_reading_the_answer_is_also_an_oserror_without_the_key(monkeypatch):
    response = FakeResponse()

    def broken(amt=None):
        raise http.client.IncompleteRead(KEY.encode())

    response.read = broken
    Net(monkeypatch, response)

    with pytest.raises(OSError) as raised:
        send(make_transport("openai", ENV))

    assert KEY not in str(raised.value) and raised.value.__cause__ is None


def test_the_module_uses_only_the_standard_library_and_no_shell():
    source = (ROOT / "infrastructure/llm/transport.py").read_text()

    banned_imports = r"^\s*(import|from)\s+(requests|httpx|urllib3|aiohttp)\b"
    assert re.search(banned_imports, source, re.M) is None
    for banned in ("shell=True", "subprocess", "os.system", "eval(", "exec(", "pickle"):
        assert banned not in source
    assert "http.client" in source or "urllib" in source

