"""The real transport for the Gemini API (E5 task 28): `make_transport("gemini", env)`.

Extends `infrastructure.llm.transport` with a third provider on the pattern of tests/
test_llm_transport.py (whose FakeResponse/Net helpers are reused). Provenance, read 2026-12-09:
https://ai.google.dev/api/generate-content (-> aistudio.google.com/api-reference/generate-content)
documents `POST /v1beta/models/{model}:generateContent`; the key goes in the `x-goog-api-key`
header (shown in the REST example of https://ai.google.dev/gemini-api/docs/structured-output,
which documents the sibling /v1beta/interactions endpoint, not generateContent: the same header
is assumed for generateContent, a reading to confirm in the task 32 real run), never in the URL.

Seam:
- `make_transport("gemini", env)`: key `env["GEMINI_API_KEY"]` (a mapping, never os.environ); a
  missing, blank or header-unsafe key (any control character, CR or LF) is an AUTH AgentError
  raised by `make_transport` itself, before any connection, without the key in its message.
- `transport(*, url, headers, body, timeout)`: `url` must be exactly
  `https://generativelanguage.googleapis.com/v1beta/models/<model>:generateContent` where
  `<model>` matches `[a-z0-9][a-z0-9.-]{0,63}` without "..". Anything else (another host, http, a
  port, userinfo, a query, a fragment, another method such as streamGenerateContent, another
  version, a trailing slash, an unsafe model) is a POLICY AgentError before any connection and
  without echoing the url. The connection goes to the fixed host, `POST` to the path of the url,
  with the caller's headers plus `x-goog-api-key: <key>`; no redirect is followed, the answer
  is read up to 1 MiB + 1 byte, a connection failure is a bare OSError.
"""
import http.client

import pytest
from test_llm_transport import FakeResponse, Net, lowered

from application.agent import AgentError, ErrorCategory
from infrastructure.llm.transport import make_transport

HOST = "generativelanguage.googleapis.com"
MODEL = "gemini-3.8-flash"
URL = f"https://{HOST}/v1beta/models/{MODEL}:generateContent"
KEY = "AIzaSy-FAKE-0123456789"
ENV = {"GEMINI_API_KEY": KEY, "OPENAI_API_KEY": "sk-other-openai",
       "ANTHROPIC_API_KEY": "sk-other-anthropic"}
MAX_WIRE = 1024 * 1024


def send(transport, url=URL, body=b'{"a": 1}', headers=None, timeout=12.5):
    return transport(url=url, headers=headers or {"content-type": "application/json"},
                     body=body, timeout=timeout)


def test_a_call_goes_to_the_fixed_host_and_path_with_the_goog_key_header_and_the_timeout(
        monkeypatch):
    net = Net(monkeypatch, FakeResponse(200, {"Content-Type": "application/json"}, b'{"x": 1}'))

    result = send(make_transport("gemini", ENV))

    assert result == (200, {"Content-Type": "application/json"}, b'{"x": 1}')
    [connection] = net.connections
    assert connection.host == HOST and connection.port in (None, 443)
    assert connection.timeout == 12.5
    [request] = connection.requests
    assert (request["method"], request["path"], request["body"]) == (
        "POST", f"/v1beta/models/{MODEL}:generateContent", b'{"a": 1}')
    assert lowered(request["headers"]) == {"content-type": "application/json",
                                           "x-goog-api-key": KEY}
    assert "?" not in request["path"] and KEY not in request["path"]


@pytest.mark.parametrize("model", ["gemini-2.5-flash-lite", "gemma-3-27b-it", "a", "x" * 64])
def test_the_model_of_the_url_is_the_model_of_the_path(monkeypatch, model):
    net = Net(monkeypatch)

    send(make_transport("gemini", ENV),
         url=f"https://{HOST}/v1beta/models/{model}:generateContent")

    assert net.connections[0].requests[0]["path"] == (
        f"/v1beta/models/{model}:generateContent")


def test_only_the_gemini_key_is_used_and_no_bearer_header_is_added(monkeypatch):
    net = Net(monkeypatch)

    send(make_transport("gemini", ENV))

    sent = str(net.connections[0].requests[0]["headers"])
    assert "sk-other" not in sent and "authorization" not in sent.lower()


@pytest.mark.parametrize("url", [
    f"http://{HOST}/v1beta/models/{MODEL}:generateContent",                  # no TLS
    f"https://{HOST}/v1beta/models/{MODEL}:generateContent?key={KEY}",       # key in a query
    f"https://{HOST}/v1beta/models/{MODEL}:generateContent?alt=sse",
    f"https://{HOST}/v1beta/models/{MODEL}:generateContent#frag",
    f"https://{HOST}/v1beta/models/{MODEL}:generateContent/",
    f"https://{HOST}/v1beta/models/{MODEL}:streamGenerateContent",
    f"https://{HOST}/v1beta/models/{MODEL}:batchGenerateContent",
    f"https://{HOST}/v1beta/models/{MODEL}:countTokens",
    f"https://{HOST}/v1beta/models/{MODEL}",
    f"https://{HOST}/v1/models/{MODEL}:generateContent",                     # another version
    f"https://{HOST}/v1beta/tunedModels/{MODEL}:generateContent",
    f"https://{HOST}/v1beta/models/{MODEL}/../x:generateContent",
    f"https://{HOST}/v1beta/models/../{MODEL}:generateContent",
    f"https://{HOST}/v1beta/models/%2e%2e:generateContent",
    f"https://{HOST}/v1beta/models/:generateContent",
    f"https://{HOST}/v1beta/models/Gemini-Flash:generateContent",
    f"https://{HOST}/v1beta/models/gemini_flash:generateContent",
    f"https://{HOST}/v1beta/models/a..b:generateContent",
    f"https://{HOST}/v1beta/models/{'x' * 65}:generateContent",
    f"https://{HOST}/v1beta/models/gemini:flash:generateContent",
    f"https://{HOST}/v1beta/models/gemini/flash:generateContent",
    f"https://{HOST}/v1beta/models/{MODEL}:generateContent\n",
    f"https://{HOST}:8443/v1beta/models/{MODEL}:generateContent",
    f"https://user@{HOST}/v1beta/models/{MODEL}:generateContent",
    f"https://{HOST}.evil.example/v1beta/models/{MODEL}:generateContent",
    f"https://evil.example/v1beta/models/{MODEL}:generateContent",
    f"https://{HOST.upper()}/v1beta/models/{MODEL}:generateContent",
    f"https://aiplatform.googleapis.com/v1beta/models/{MODEL}:generateContent",
    "https://api.openai.com/v1/chat/completions",
    "https://api.anthropic.com/v1/messages",
    "file:///etc/passwd", ""])
def test_any_other_url_is_refused_before_connecting_and_is_not_echoed(monkeypatch, url):
    net = Net(monkeypatch)
    transport = make_transport("gemini", ENV)

    with pytest.raises(AgentError) as denied:
        send(transport, url=url)

    assert denied.value.category is ErrorCategory.POLICY
    assert net.connections == []
    assert "evil" not in str(denied.value) and KEY not in str(denied.value)


def test_the_gemini_url_is_refused_by_the_other_providers_and_theirs_is_not_widened(
        monkeypatch):
    net = Net(monkeypatch)

    for provider in ("openai", "anthropic"):
        with pytest.raises(AgentError) as denied:
            send(make_transport(provider, ENV), url=URL)
        assert denied.value.category is ErrorCategory.POLICY
    assert net.connections == []


@pytest.mark.parametrize("env", [
    {}, {"GEMINI_API_KEY": ""}, {"GEMINI_API_KEY": "   "}, {"GEMINI_API_KEY": None},
    {"GEMINI_API_KEY": 5}, {"OPENAI_API_KEY": "only-the-other-provider"},
    {"GOOGLE_API_KEY": "only-the-google-alias"}, {"GEMINI_API_KEY": "key\r\nX-Evil: 1"},
    {"GEMINI_API_KEY": "key\nx"}, {"GEMINI_API_KEY": "key\x00"}])
def test_a_missing_blank_or_header_unsafe_key_is_an_auth_error_before_any_connection(
        monkeypatch, env):
    net = Net(monkeypatch)

    with pytest.raises(AgentError) as missing:
        make_transport("gemini", env)

    assert missing.value.category is ErrorCategory.AUTH
    assert net.connections == []
    for value in env.values():
        if isinstance(value, str) and value.strip():
            assert value not in str(missing.value)


def test_the_key_is_not_in_the_transport_repr_or_its_attributes():
    transport = make_transport("gemini", ENV)

    assert KEY not in repr(transport) and KEY not in str(transport)
    assert KEY not in repr(getattr(transport, "__dict__", {}))


def test_base_url_proxy_and_alias_settings_in_the_env_do_not_move_the_host(monkeypatch):
    net = Net(monkeypatch)
    env = {**ENV, "GEMINI_BASE_URL": "https://evil.example/v1",
           "GOOGLE_GEMINI_BASE_URL": "https://evil.example/v1", "HTTPS_PROXY": "http://evil:1",
           "GOOGLE_API_KEY": "alias-key"}

    send(make_transport("gemini", env))

    assert [c.host for c in net.connections] == [HOST]
    assert "alias-key" not in str(net.connections[0].requests[0]["headers"])


@pytest.mark.parametrize("status", [301, 302, 307, 308])
def test_a_redirect_is_returned_not_followed(monkeypatch, status):
    net = Net(monkeypatch, FakeResponse(status, {"Location": "https://evil.example/steal"}, b""))

    result = send(make_transport("gemini", ENV))

    assert result[0] == status and result[1] == {"Location": "https://evil.example/steal"}
    assert len(net.connections) == 1 and len(net.connections[0].requests) == 1


def test_a_quota_status_is_returned_with_its_headers_for_the_wire_to_classify(monkeypatch):
    Net(monkeypatch, FakeResponse(429, {"Retry-After": "7"}, b'{"error": "RESOURCE_EXHAUSTED"}'))

    assert send(make_transport("gemini", ENV)) == (
        429, {"Retry-After": "7"}, b'{"error": "RESOURCE_EXHAUSTED"}')


def test_the_answer_is_read_up_to_one_mib_plus_one_byte_and_no_further(monkeypatch):
    response = FakeResponse(200, {}, b"x" * (2 * MAX_WIRE))
    Net(monkeypatch, response)

    status, _, body = send(make_transport("gemini", ENV))

    assert (status, len(body)) == (200, MAX_WIRE + 1)
    assert sum(response.returned) == MAX_WIRE + 1


@pytest.mark.parametrize("failure", [OSError(f"boom {KEY}"), TimeoutError(KEY),
                                     ConnectionResetError(KEY),
                                     http.client.RemoteDisconnected(KEY),
                                     http.client.IncompleteRead(KEY.encode())])
def test_a_connection_failure_is_an_oserror_without_text_or_cause(monkeypatch, failure):
    Net(monkeypatch, error=failure)

    with pytest.raises(OSError) as raised:
        send(make_transport("gemini", ENV))

    assert KEY not in str(raised.value) and KEY not in repr(raised.value)
    assert raised.value.__cause__ is None and raised.value.__suppress_context__


def test_a_failure_while_reading_the_answer_is_also_an_oserror_without_the_key(monkeypatch):
    response = FakeResponse()

    def broken(amt=None):
        raise http.client.IncompleteRead(KEY.encode())

    response.read = broken
    Net(monkeypatch, response)

    with pytest.raises(OSError) as raised:
        send(make_transport("gemini", ENV))

    assert KEY not in str(raised.value) and raised.value.__cause__ is None


@pytest.mark.parametrize("provider", ["Gemini", "gemini ", "google", "antigravity", "ollama", ""])
def test_only_the_exact_provider_name_selects_the_gemini_transport(provider):
    with pytest.raises(AgentError) as denied:
        make_transport(provider, ENV)

    assert denied.value.category is ErrorCategory.POLICY and KEY not in str(denied.value)
