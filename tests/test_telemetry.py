import os
import subprocess
import sys
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from threading import Thread

import pytest
from opentelemetry.proto.collector.trace.v1.trace_service_pb2 import (
    ExportTraceServiceRequest,
)
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter
from scripted_model import CREATE, DONE, RETRIES, use

from traceverdict import telemetry
from traceverdict.agents.model import ModelUnavailable
from traceverdict.replay import record
from traceverdict.scenario import load

ROOT = Path(__file__).parent.parent
LOST_ACK = load(ROOT / "cases" / "lost_ack_once.json")


@pytest.fixture
def spans(monkeypatch):
    exporter = InMemorySpanExporter()
    provider = TracerProvider()
    provider.add_span_processor(SimpleSpanProcessor(exporter))
    monkeypatch.setattr(telemetry, "tracer", provider.get_tracer("test"))
    return exporter


def test_run_holds_its_model_and_tool_calls(spans, model_server, tmp_path):
    model_server.replies = [*RETRIES]
    record(LOST_ACK, "model", tmp_path / "calendar.db")
    *children, run = spans.get_finished_spans()
    assert [span.name for span in children] == [
        "model call",
        "tool list",
        "model call",
        "tool create",
        "model call",
        "tool create",
        "model call",
        "tool cancel",
        "model call",
    ]
    assert {span.parent.span_id for span in children} == {run.context.span_id}
    assert children[0].attributes["gen_ai.usage.input_tokens"] == 100
    assert children[3].attributes["error.type"] == "AcknowledgementLost"
    assert "error.type" not in children[5].attributes
    assert run.attributes["traceverdict.version"] == "scripted-v1"
    assert run.attributes["traceverdict.violations"] == (
        "one_at_new_time",
        "no_duplicates",
    )


@pytest.mark.parametrize(
    "replies",
    [
        [*RETRIES],
        # Errors quote what the model wrote, or what the server answered.
        [use("create", owner="Ana", title="Planning", start="Ana"), CREATE, DONE],
        [(200, {"choices": "Ana Planning"})],
    ],
)
def test_spans_never_hold_names_or_titles(spans, model_server, tmp_path, replies):
    model_server.replies = replies
    try:
        record(LOST_ACK, "model", tmp_path / "calendar.db")
    except ModelUnavailable as error:
        assert "Ana" in str(error)  # So the error had something to leak.
    finished = spans.get_finished_spans()
    assert finished
    for span in finished:
        for name in ("Ana", "Beto", "Planning"):
            assert name not in span.to_json()


BATCH = "from traceverdict.cli import main; main(['live', 'lost_ack_once'])"


@pytest.mark.parametrize("enabled", [True, False])
def test_spans_are_sent_only_to_a_configured_endpoint(enabled, model_server, tmp_path):
    received = []

    class Collector(BaseHTTPRequestHandler):
        def do_POST(self):
            body = self.rfile.read(int(self.headers["Content-Length"]))
            received.append((self.path, self.headers["Content-Encoding"], body))
            self.send_response(200)
            self.end_headers()

        def log_message(self, *args):
            pass

    collector = HTTPServer(("127.0.0.1", 0), Collector)
    Thread(target=collector.serve_forever, args=(0.01,), daemon=True).start()
    model_server.replies = [*RETRIES]
    (tmp_path / "cases").mkdir()
    case = (ROOT / "cases" / "lost_ack_once.json").read_bytes()
    (tmp_path / "cases" / "lost_ack_once.json").write_bytes(case)
    environment = {k: v for k, v in os.environ.items() if not k.startswith("OTEL_")}
    if enabled:
        url = f"http://127.0.0.1:{collector.server_port}"
        environment["OTEL_EXPORTER_OTLP_ENDPOINT"] = url
    subprocess.run(
        [sys.executable, "-c", BATCH], cwd=tmp_path, env=environment, check=True
    )
    collector.shutdown()
    collector.server_close()

    if not enabled:
        assert received == []
        return
    [(path, encoding, body)] = received
    assert path == "/v1/traces"
    assert encoding is None
    sent = ExportTraceServiceRequest.FromString(body)
    names = [s.name for r in sent.resource_spans for s in r.scope_spans[0].spans]
    assert len(names) == 10
    assert "run" in names
