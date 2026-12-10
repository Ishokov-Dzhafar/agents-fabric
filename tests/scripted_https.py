"""A scripted stand-in for `http.client.HTTPSConnection`, the seam of the real transport.

`infrastructure.llm.transport.make_transport` looks up `http.client.HTTPSConnection` at call time
(tests/test_llm_transport.py), so a test keeps the real transport, its key header and its bounded
read, and fakes only the connection:

    https = ScriptedHTTPS(monkeypatch, [(200, {}, {"choices": [...]}), build_reply])
    ...  # code that sends through make_transport("openai", env)
    https.requests[0]["headers"]["Authorization"]

Each new connection answers with the next item of `script`:

- `(status, headers, body)`: `body` is bytes, a str (sent as UTF-8) or any other JSON value
  (sent as `json.dumps(body)`);
- or a callable `build(request) -> (status, headers, body)` given the recorded request.

`requests` lists every request as `{"method", "url", "headers", "body", "timeout"}`: `url` is
`https://<host><path>`, `headers` what the transport sent (its key included), `body` the raw
bytes. A request with no script item left fails with an AssertionError, which the transport does
not turn into a connection error. Nothing touches the network.
"""
import http.client
import json


class _Response:
    def __init__(self, status, headers, body):
        self.status, self._headers, self._body = status, list(headers.items()), body

    def getheaders(self):
        return list(self._headers)

    def read(self, amt=None):
        chunk = self._body if amt is None else self._body[:amt]
        self._body = self._body[len(chunk):]
        return chunk


def _encode(body):
    if isinstance(body, bytes):
        return body
    return body.encode() if isinstance(body, str) else json.dumps(body).encode()


class ScriptedHTTPS:
    def __init__(self, monkeypatch, script):
        self.script, self.requests = list(script), []
        fake = self

        class Connection:
            def __init__(self, host, port=None, timeout=None, **kwargs):
                self.host, self.timeout, self.response = host, timeout, None
                self.sock = None

            def connect(self):
                pass

            def request(self, method, url, body=None, headers=None, **kwargs):
                if not fake.script:
                    raise AssertionError("ScriptedHTTPS: no scripted reply left")
                recorded = {"method": method, "url": f"https://{self.host}{url}",
                            "headers": dict(headers or {}), "body": body,
                            "timeout": self.timeout}
                fake.requests.append(recorded)
                item = fake.script.pop(0)
                status, headers_, answer = item(recorded) if callable(item) else item
                self.response = _Response(status, headers_, _encode(answer))

            def getresponse(self):
                return self.response

            def close(self):
                pass

        monkeypatch.setattr(http.client, "HTTPSConnection", Connection)
