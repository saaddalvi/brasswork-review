"""A small stand-in for a model endpoint, on this machine, that remembers what it was sent."""

import json
import os
import shutil
import ssl
import subprocess
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from tests.helpers import read_jsonl, run_pipeline

GOOD_REPLY = {
    "tags": ["woodworking"],
    "summary": "Has made a stool and wants to build a table.",
    "suggested_areas": [{"area_id": "WOOD", "reason": "They want to build a table."}],
    "evidence": [],
    "questions_for_staff": ["How big should the table be?"],
    "needs_review": False,
    "review_reasons": [],
    "sensitive_matter": False,
}


class Answer:
    """What the fake endpoint sends back to one request."""

    def __init__(self, reply=None, *, content=None, body=None, status=200, headers=None, delay=0.0, trickle=0.0):
        if content is None:
            content = json.dumps(GOOD_REPLY if reply is None else reply)
        if body is None:
            body = json.dumps({"choices": [{"message": {"role": "assistant", "content": content}}]})
        self.body = body.encode("utf-8")
        self.status = status
        self.headers = headers or {}
        self.delay = delay
        self.trickle = trickle  # seconds before each byte of the body


class FakeModel:
    def __init__(self, tls: ssl.SSLContext | None = None):
        self.answers = [Answer()]  # given in turn; the last one repeats
        self.requests: list[dict] = []  # each with "path", "headers" and "body"
        fake = self

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                length = int(self.headers.get("Content-Length", 0))
                body = json.loads(self.rfile.read(length))
                fake.requests.append({"path": self.path, "headers": dict(self.headers), "body": body})
                answer = fake.answers[min(len(fake.requests), len(fake.answers)) - 1]
                time.sleep(answer.delay)
                try:
                    self.send_response(answer.status)
                    for name, value in answer.headers.items():
                        self.send_header(name, value)
                    self.send_header("Content-Length", str(len(answer.body)))
                    self.end_headers()
                    if not answer.trickle:
                        self.wfile.write(answer.body)
                    for byte in answer.body if answer.trickle else b"":
                        time.sleep(answer.trickle)
                        self.wfile.write(bytes([byte]))
                except OSError:
                    pass  # the pipeline stopped waiting

            def log_message(self, *arguments):
                pass

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.server.daemon_threads = True
        if tls:
            self.server.socket = tls.wrap_socket(self.server.socket, server_side=True)
        self.url = f"{'https' if tls else 'http'}://127.0.0.1:{self.server.server_port}/v1"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def close(self):
        self.server.shutdown()
        self.server.server_close()

    def sent(self, number=0):
        """The text of every message in one request, joined."""
        return "\n".join(message["content"] for message in self.requests[number]["body"]["messages"])


@pytest.fixture
def model():
    fake = FakeModel()
    yield fake
    fake.close()


@pytest.fixture
def untrusted_model(tmp_path):
    """A fake endpoint on HTTPS with a certificate that nothing vouches for, made for this test."""
    if not shutil.which("openssl"):
        pytest.skip("openssl is needed to make a certificate")
    key, certificate = tmp_path / "key.pem", tmp_path / "certificate.pem"
    subprocess.run(["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "1",
                    "-subj", "/CN=127.0.0.1", "-keyout", key, "-out", certificate],
                   check=True, capture_output=True)
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.load_cert_chain(certificate, key)
    fake = FakeModel(tls=context)
    yield fake
    fake.close()


def settings(url, **extra):
    """The environment with only the model settings given here, and no proxy in the way."""
    kept = {name: value for name, value in os.environ.items()
            if not name.startswith("LLM_") and not name.lower().endswith("_proxy")}
    return {**kept, "LLM_BASE_URL": url, "LLM_MODEL": "test-model", "LLM_API_KEY": "", **extra}


def run_with_model(tmp_path, model, lines, **extra):
    result = run_pipeline(tmp_path, lines, offline=False, env=settings(model.url, **extra))
    assert result.returncode == 0, result.stderr
    return read_jsonl(tmp_path, "drafts.jsonl")
