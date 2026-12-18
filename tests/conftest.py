import json
import os
from http.server import BaseHTTPRequestHandler, HTTPServer
from threading import Thread
from uuid import uuid4

import psycopg
import pytest
from psycopg.conninfo import make_conninfo

from traceverdict.manifest import DEFAULT_URL


@pytest.fixture
def model_server(monkeypatch):
    """A local stand-in for the model server that sends scripted replies."""

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            body = self.rfile.read(int(self.headers["Content-Length"]))
            server.requests.append(json.loads(body))
            status, reply = server.replies.pop(0)
            if isinstance(reply, bytes):  # A server that does not speak HTTP.
                self.wfile.write(reply)
                return
            self.send_response(status)
            self.end_headers()
            self.wfile.write(json.dumps(reply).encode())

        def log_message(self, *args):
            pass

    server = HTTPServer(("127.0.0.1", 0), Handler)
    server.requests = []
    server.replies = []
    Thread(target=server.serve_forever, args=(0.01,), daemon=True).start()
    url = f"http://127.0.0.1:{server.server_port}/v1"
    monkeypatch.setenv("TRACEVERDICT_MODEL_URL", url)
    monkeypatch.setenv("TRACEVERDICT_MODEL", "scripted")
    yield server
    server.shutdown()
    server.server_close()


@pytest.fixture(scope="session")
def postgres():
    """An administrative connection; without a database these tests are skipped."""
    url = os.environ.get("TRACEVERDICT_DATABASE_URL")
    try:
        db = psycopg.connect(url or DEFAULT_URL, autocommit=True, connect_timeout=3)
    except psycopg.OperationalError:
        if url:  # Somebody configured a database, so its absence is a failure.
            raise
        pytest.skip("no PostgreSQL: docker compose --profile batch up -d")
    with db:
        yield db


@pytest.fixture
def manifest_database(postgres, monkeypatch):
    """Give the test its own schema, so saved batches are never touched."""
    schema = f"test_{uuid4().hex}"
    postgres.execute(f"CREATE SCHEMA {schema}")
    url = make_conninfo(
        os.environ.get("TRACEVERDICT_DATABASE_URL", DEFAULT_URL),
        options=f"-c search_path={schema}",
    )
    monkeypatch.setenv("TRACEVERDICT_DATABASE_URL", url)
    yield
    postgres.execute(f"DROP SCHEMA {schema} CASCADE")
