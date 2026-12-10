"""HTTP timeouts stop real socket I/O within the request and deadline budgets (EC-15).

Seams: `infrastructure.llm.transport.make_transport(provider, env)` and the real
`ApiReviewerAgent` over `OpenAIChatAdapter`. `http.client.HTTPSConnection` is replaced by a
factory that records (host, timeout) and connects a plain `HTTPConnection` to a loopback server
which stalls or trickles; the TLS cases connect a real verifying `HTTPSConnection` to the same
server behind a throwaway self-signed certificate. The server force-closes every connection after
HOLD seconds, so no test can hang. Spec: one API request lasts at most 30 s and never past the
120 s deadline; HTTP connection/read timeouts stop I/O; a timeout is a transient (UNAVAILABLE)
failure.
"""
import http.client
import shutil
import socket
import ssl
import subprocess
import threading
import time
from unittest import mock

import pytest

from application.agent import AgentError, ErrorCategory
from infrastructure.llm import operation
from infrastructure.llm.api_reviewer import ApiReviewerAgent
from infrastructure.llm.openai_chat import OpenAIChatAdapter
from infrastructure.llm.transport import make_transport

URL = "https://api.openai.com/v1/chat/completions"
KEY = "sk-test-FAKE-timeout-0123456789"
ENV = {"OPENAI_API_KEY": KEY}
HOLD = 3.0
TICK = 0.05
HTTPS = http.client.HTTPSConnection
HEAD = (b"HTTP/1.1 200 OK\r\nContent-Type: application/json\r\nContent-Length: 1000\r\n"
        b"\r\n")


class Server:
    """Loopback HTTP server: counts connections, reads the request head, then behaves."""

    def __init__(self, behavior, tls=None):
        self.behavior, self.tls, self.connections, self.threads = behavior, tls, 0, []
        self.stop = threading.Event()
        self.listener = socket.socket()
        self.listener.bind(("127.0.0.1", 0))
        self.listener.listen()
        self.listener.settimeout(TICK)
        self.port = self.listener.getsockname()[1]
        self.threads.append(threading.Thread(target=self.accept, daemon=True))
        self.threads[0].start()

    def accept(self):
        while not self.stop.is_set():
            try:
                client, _ = self.listener.accept()
            except OSError:
                continue
            self.connections += 1
            handler = threading.Thread(target=self.handle, args=(client,), daemon=True)
            self.threads.append(handler)
            handler.start()

    def handle(self, client):
        if self.tls:  # the handshake here; the wrapped socket then stalls or trickles
            with client:
                client.settimeout(HOLD)
                try:
                    client = self.tls.wrap_socket(client, server_side=True)
                except OSError:
                    return
        ends = time.monotonic() + HOLD
        with client:
            client.settimeout(TICK)
            head = b""
            while b"\r\n\r\n" not in head and time.monotonic() < ends:
                try:
                    chunk = client.recv(4096)
                except TimeoutError:
                    continue
                except OSError:  # the client gave up: a TLS peer may see a reset
                    break
                if not chunk:
                    break
                head += chunk
            data = HEAD + b"x" * 1000 if self.behavior != "stall" else b""
            if self.behavior == "trickle_body":
                client.sendall(HEAD)
                data = b"x" * 1000
            for byte in data:
                if self.stop.wait(TICK) or time.monotonic() >= ends:
                    break
                try:
                    client.sendall(bytes([byte]))
                except OSError:
                    break
            while not self.stop.wait(TICK) and time.monotonic() < ends:
                pass

    def close(self):
        self.stop.set()
        self.listener.close()
        for thread in self.threads:
            thread.join(HOLD + 1)


@pytest.fixture(scope="module")
def certificate(tmp_path_factory):
    """A throwaway self-signed certificate and key for 127.0.0.1, made at test time."""
    openssl = shutil.which("openssl")
    if openssl is None:
        pytest.skip("the openssl CLI is not installed: no certificate for the TLS cases")
    folder = tmp_path_factory.mktemp("tls")
    cert, key = folder / "cert.pem", folder / "key.pem"
    subprocess.run(
        [openssl, "req", "-x509", "-newkey", "ec", "-pkeyopt", "ec_paramgen_curve:prime256v1",
         "-nodes", "-days", "1", "-subj", "/CN=127.0.0.1", "-addext", "subjectAltName=IP:127.0.0.1",
         "-keyout", str(key), "-out", str(cert)], check=True, capture_output=True)
    return cert, key


@pytest.fixture
def serve(monkeypatch, request):
    """serve(behavior, tls) -> (server, opened); `opened` records (host, timeout) per connection."""
    servers, opened = [], []

    def start(behavior, tls=False):
        server_tls = client_tls = None
        if tls:
            cert, key = request.getfixturevalue("certificate")
            server_tls = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
            server_tls.load_cert_chain(cert, key)
            client_tls = ssl.create_default_context(cafile=cert)  # verifies cert and hostname
        server = Server(behavior, server_tls)
        servers.append(server)

        def connection(host, port=None, timeout=None, **kwargs):
            opened.append((host, timeout))
            if client_tls:  # its __init__ looks HTTPSConnection up by name in http.client
                with mock.patch.object(http.client, "HTTPSConnection", HTTPS):
                    return HTTPS("127.0.0.1", server.port, timeout=timeout, context=client_tls)
            return http.client.HTTPConnection("127.0.0.1", server.port, timeout=timeout)

        monkeypatch.setattr(http.client, "HTTPSConnection", connection)
        return server, opened

    yield start
    for server in servers:
        server.close()


def send(timeout):
    return make_transport("openai", ENV)(
        url=URL, headers={"Content-Type": "application/json"}, body=b'{"a": 1}', timeout=timeout)


def failed_within(timeout, bound):
    began = time.monotonic()
    with pytest.raises(OSError) as raised:
        send(timeout)
    elapsed = time.monotonic() - began
    assert timeout <= elapsed < bound, elapsed
    assert str(raised.value) == "connection failed"
    assert raised.value.__cause__ is None and raised.value.__suppress_context__
    assert KEY not in str(raised.value) and KEY not in repr(raised.value)


@pytest.mark.parametrize("tls", [False, True], ids=["plain", "tls"])
def test_a_stalled_server_fails_the_transport_after_its_timeout(serve, tls):
    server, opened = serve("stall", tls)

    failed_within(0.2, 1.0)

    assert opened == [("api.openai.com", 0.2)]
    assert server.connections == 1


@pytest.mark.parametrize("tls", [False, True], ids=["plain", "tls"])
@pytest.mark.parametrize("behavior", ["trickle_body", "trickle_headers"])
def test_a_trickling_answer_is_cut_at_the_whole_request_timeout(serve, behavior, tls):
    server, opened = serve(behavior, tls)

    failed_within(0.2, 0.2 + 0.5)

    assert opened == [("api.openai.com", 0.2)]
    assert server.connections == 1


@pytest.mark.parametrize("tls", [False, True], ids=["plain", "tls"])
def test_a_connect_slower_than_the_timeout_still_ends_the_request_at_the_timeout(
        serve, monkeypatch, tls):
    """The timer fires before the socket exists; the trickling answer must not run unbounded."""
    server, opened = serve("trickle_headers", tls)
    patched = http.client.HTTPSConnection

    def slow(*args, **kwargs):
        connection = patched(*args, **kwargs)
        real_connect = connection.connect

        def connect():
            time.sleep(0.3)
            real_connect()

        connection.connect = connect
        return connection

    monkeypatch.setattr(http.client, "HTTPSConnection", slow)

    failed_within(0.2, 0.9)

    assert opened == [("api.openai.com", 0.2)]


@pytest.fixture
def project(tmp_path, monkeypatch):
    (tmp_path / "rules").mkdir()
    (tmp_path / "rules/global.md").write_text("G-RULES")
    monkeypatch.setenv("FACTORY_GLOBAL_AGENTS", str(tmp_path / "rules/global.md"))
    proj = tmp_path / "proj"
    for rel, text in {"AGENTS.md": "P-RULES", "app/core.py": "def f():\n    return 1\n",
                      "specs/feature.md": "# Spec\n", "tasks/001.md": "# Task\n"}.items():
        (proj / rel).parent.mkdir(parents=True, exist_ok=True)
        (proj / rel).write_text(text)
    return proj


def review(project, **agent):
    context = {"project": str(project), "spec_path": "specs/feature.md",
               "task": {"path": "tasks/001.md", "title": "Task one"}, "report": {"passed": 3},
               "mutation_score": 0.9, "changed_files": ["app/core.py"], "diff": "+added line\n"}
    adapter = OpenAIChatAdapter("gpt-test", make_transport("openai", ENV))
    with pytest.raises(AgentError) as failed:
        ApiReviewerAgent(adapter, **agent).run_agent("reviewer", "review", context)
    return failed.value


def test_near_the_deadline_the_request_timeout_is_the_remainder_and_ends_in_deadline(
        serve, project):
    server, opened = serve("stall")
    readings = []

    def clock():
        """0 at the start, then 119.75 s later and running in real time."""
        if not readings:
            readings.append(time.monotonic())
            return 0.0
        return 119.75 + time.monotonic() - readings[0]

    slept = []

    error = review(project, clock=clock, sleep=slept.append, jitter=lambda: 0.0)

    assert error.category is None and error.subtype == "deadline"
    [(host, timeout)] = opened
    assert host == "api.openai.com" and 0.2 < timeout <= 0.25
    assert server.connections == 1 and slept == []
    assert error.diagnostics["http_attempts"] == 1


def test_a_real_timeout_is_retried_twice_with_backoff_then_is_unavailable(
        serve, project, monkeypatch):
    monkeypatch.setattr(operation, "REQUEST_TIMEOUT", 0.2)
    server, opened = serve("stall")
    slept = []

    error = review(project, sleep=slept.append, jitter=lambda: 0.0)

    assert error.category is ErrorCategory.UNAVAILABLE
    assert slept == [1.0, 2.0]
    assert opened == [("api.openai.com", 0.2)] * 3
    assert server.connections == 3
    assert error.diagnostics["http_attempts"] == 3 and error.diagnostics["retries"] == 2
    assert error.diagnostics["backoff_durations"] == [1.0, 2.0]
